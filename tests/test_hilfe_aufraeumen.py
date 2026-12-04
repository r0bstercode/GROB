"""tests\\tmp waechst nicht mehr (Welle 5): hilfe raeumt am Ende jedes Testprozesses die eigenen Ordner weg und beim Laden die
Ordner beendeter frueherer Laeufe. Siehe den Abschnitt "Aufraeumen von tests\\tmp" in tests\\hilfe.py."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests import hilfe

PROJEKT = Path(__file__).resolve().parent.parent


def _toter_pid():
    """Nummer eines Prozesses, der gerade beendet wurde."""
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


class Aufraeumen(unittest.TestCase):
    def test_prozess_lebt(self):
        import os
        self.assertTrue(hilfe._prozess_lebt(os.getpid()))
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            self.assertTrue(hilfe._prozess_lebt(p.pid))
            import time
            self.assertTrue(hilfe._prozess_lebt(p.pid, time.time() + 60))
            if os.name == "nt":
                # Nummer neu vergeben: der Ordner ist eine Stunde alt, der Prozess mit dieser Nummer gerade erst gestartet
                self.assertFalse(hilfe._prozess_lebt(p.pid, time.time() - 3600))
        finally:
            p.kill()
            p.wait()
        self.assertFalse(hilfe._prozess_lebt(p.pid))

    def test_nur_ordner_beendeter_laeufe(self):
        tmp = Path(tempfile.mkdtemp(prefix="grob_hilfe_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        import os
        tot, lebt = _toter_pid(), os.getpid()
        for name in ("leer_%d_3" % tot, "ohne_lagerwert_%d_12" % tot, "leer_%d_4" % lebt, "kein_muster", "x_%d" % tot):
            (tmp / name).mkdir()
            (tmp / name / "handel.sqlite").write_bytes(b"x")
        (tmp / "laufzeiten.json").write_text("{}", encoding="utf8")
        self.assertEqual(sorted(e.name for e in hilfe.ordner_frueherer_laeufe(tmp)),
                         sorted(["leer_%d_3" % tot, "ohne_lagerwert_%d_12" % tot]))
        self.assertEqual(hilfe.raeume_fruehere_laeufe(tmp), 2)
        self.assertEqual(sorted(e.name for e in tmp.iterdir()),
                         sorted(["leer_%d_4" % lebt, "kein_muster", "x_%d" % tot, "laufzeiten.json"]))

    def test_prozessende_raeumt_eigene_ordner_auch_mit_offener_datenbank(self):
        """Ein Testprozess, der seine Ordner liegen laesst und Verbindungen offen haelt (wie frueher test_kopf_uebersicht und
        test_kandidaten), hinterlaesst nichts unter tests\\tmp."""
        code = ("import sqlite3\n"
                "from tests import hilfe\n"
                "con, k, o = hilfe.neue_db('aufraeumprobe')\n"
                "con.execute('CREATE TABLE IF NOT EXISTS probe (a)'); con.commit()\n"
                "o2 = hilfe.neuer_ordner('aufraeumprobe')\n"
                "c2 = sqlite3.connect(str(o2 / 'x.sqlite')); c2.execute('CREATE TABLE t (a)'); c2.commit()\n"
                "verwaist = sqlite3.connect(str(o2 / 'y.sqlite')); verwaist.execute('CREATE TABLE t (a)'); del verwaist\n"
                "print(o); print(o2)\n")
        r = subprocess.run([sys.executable, "-c", code], cwd=PROJEKT, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        ordner = [Path(z) for z in r.stdout.split("\n") if z.strip()]
        self.assertEqual(len(ordner), 2, r.stdout)
        for o in ordner:
            self.assertEqual(o.parent, hilfe.TMP)
            self.assertFalse(o.exists(), o)


if __name__ == "__main__":
    unittest.main()
