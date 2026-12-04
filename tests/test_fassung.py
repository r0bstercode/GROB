"""EINE Fassung fuer Programm und Addon (gemeinsame Versionsnummer seit 0.38.0): handel.VERSION ist der oberste Eintrag mit
Nummer in handel\\aenderungen.py und muss mit RH.version in Kern.lua und ## Version in RobsHandel.toc uebereinstimmen. Dieselbe
Zahl nutzen Kopf der Uebersicht (Seite und Spiel), daten\\lauf.json, Herzschlag, Update-Pruefung und Installer.

Beim Hochzaehlen aendern sich: addon\\RobsHandel\\Kern.lua (RH.version), addon\\RobsHandel\\RobsHandel.toc (## Version), der neue
oberste Eintrag in handel\\aenderungen.py und die Tests mit fester Nummer. Dieser Test sagt, wenn eine Stelle fehlt.
"""

import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import handel
from handel import addon_installation, aenderungen, kopfdaten, updatepruefung

PROJEKT = Path(__file__).resolve().parent.parent
ADDON = PROJEKT / "addon" / "RobsHandel"


class EineFassung(unittest.TestCase):
    def test_kern_toc_und_programm_gleich(self):
        kern = re.search(r'(?m)^RH\.version = "([^"]+)"$', (ADDON / "Kern.lua").read_text(encoding="utf8")).group(1)
        toc = addon_installation.toc_version(ADDON)
        self.assertEqual((handel.VERSION, kern, toc), (handel.VERSION,) * 3,
                         "Fassung hochzaehlen: Kern.lua, RobsHandel.toc und der oberste Eintrag in handel\\aenderungen.py")
        self.assertRegex(handel.VERSION, r"^\d+\.\d+\.\d+$")

    def test_aus_den_aenderungen(self):
        oben = next(x[0] for x in aenderungen.AENDERUNGEN if x[0])
        self.assertEqual(handel.VERSION, oben)
        self.assertFalse(re.search(r'(?m)^VERSION = "', (PROJEKT / "handel" / "__init__.py").read_text(encoding="utf8")),
                         "keine zweite, von Hand gepflegte Nummer")

    def test_eintrag_ohne_nummer_wird_uebersprungen(self):
        with mock.patch.object(aenderungen, "AENDERUNGEN", ((None, "05.12.2026", ("x",)), ("0.39.0", "05.12.2026", ("y",)))):
            self.assertEqual(handel._fassung(), "0.39.0")
        with mock.patch.object(aenderungen, "AENDERUNGEN", ()):
            self.assertEqual(handel._fassung(), "0.0.0")

    def test_kein_importkreis(self):
        """aenderungen.py laedt nichts aus dem Paket; ein frischer Prozess, der zuerst handel.aenderungen laedt, kommt ohne Fehler aus."""
        quelle = (PROJEKT / "handel" / "aenderungen.py").read_text(encoding="utf8")
        self.assertNotRegex(quelle, r"(?m)^\s*(from|import)\s")
        r = subprocess.run([sys.executable, "-c", "import handel.aenderungen, handel; print(handel.VERSION)"], cwd=str(PROJEKT),
                           capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, handel.VERSION), r.stderr)

    def test_alle_nutzen_dieselbe_zahl(self):
        self.assertEqual(updatepruefung.eigene_fassung(), handel.VERSION)
        self.assertEqual(kopfdaten.VERSION, handel.VERSION)
        dienst = (PROJEKT / "handel" / "dienst.py").read_text(encoding="utf8")
        self.assertIn("from . import VERSION,", dienst)                          # lauf.json, Tabelle lauf, Meldung beim Start
        self.assertIn("version=VERSION", dienst)
        status = (PROJEKT / "handel" / "sammlerstatus.py").read_text(encoding="utf8")
        self.assertIn('info["version"] = VERSION', status)                       # Herzschlag

    def test_installer_nimmt_handel_version(self):
        spec = (PROJEKT / "bau" / "GROB-Setup.spec").read_text(encoding="utf8")
        self.assertIn("VERSION = handel.VERSION", spec)
        self.assertIn("if TOC_VERSION != VERSION:", spec)                         # Bau bricht bei zwei Nummern ab
        self.assertIn("json.dump(dict(version=VERSION, programm=PROGRAMM_VERSION), f)", spec)
        self.assertIn("PROGRAMM_VERSION = VERSION", spec)


if __name__ == "__main__":
    unittest.main()
