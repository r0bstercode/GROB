"""Installer GROB-Setup.exe (IN1, bau\\grob_setup.py): installieren, aktualisieren, entfernen, laufendes GROB beenden.

Kein Test aendert etwas an Windows: Registry und Verknuepfungen im Startmenue/Desktop sind Attrappen, installiert wird in
tests\\tmp. Echt ausgefuehrt werden nur harmlose Dinge: eine .lnk-Datei in einem Testordner, die Liste der laufenden Prozesse
(nur lesen) und ein kleiner Python-Prozess, der eine Sammler-Sperre im Testordner haelt.

Die gebaute bau\\dist\\GROB-Setup.exe prueft der Test nur mit GROB_SETUP_PROBE=1 (dauert einige Sekunden): installieren in einen
Testordner, GROB-Konsole.exe ohne Befehl, zweiter Lauf, entfernen.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tests import hilfe

PROJEKT = Path(__file__).resolve().parent.parent
BAU = PROJEKT / "bau"

_spec = importlib.util.spec_from_file_location("grob_setup", BAU / "grob_setup.py")
gs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gs)


class RegistryAttrappe:
    def __init__(self, autostart=None):
        self.eintrag = {}
        self.autostart = autostart
        self.geloescht = False

    def schreibe_deinstallation(self, werte):
        self.eintrag = dict(werte)

    def lies_deinstallation(self):
        return dict(self.eintrag)

    def loesche_deinstallation(self):
        self.eintrag = {}
        self.geloescht = True

    def lies_autostart(self):
        return self.autostart

    def loesche_autostart(self):
        self.autostart = None


class VerknuepfungAttrappe:
    def __init__(self):
        self.da = set()
        self.wege = []

    def lege_an(self, wo, ziel):
        self.da.add(wo)
        self.wege.append(("an", wo, str(ziel)))

    def entferne(self, wo):
        self.da.discard(wo)
        self.wege.append(("weg", wo))


def kein_stopp(ziel, log=None):
    return False


V1 = {
    "GROB.exe": b"fenster 1", "GROB-Companion.exe": b"sammler 1", "GROB-Konsole.exe": b"konsole 1",
    "GROB-Deinstallation.exe": b"weg 1", "versorgung.toml": b"# katalog 1\n", "einstellungen.beispiel.toml": b"# beispiel 1\n",
    "addon/RobsHandel/Grob.lua": b"-- 1", "addon/RobsHandel/Alt.lua": b"-- alt", "handel/grob.ico": b"ico",
}
V2 = dict(V1, **{"GROB.exe": b"fenster 2", "versorgung.toml": b"# katalog 2\n", "einstellungen.beispiel.toml": b"# beispiel 2\n",
                 "addon/RobsHandel/Grob.lua": b"-- 2", "addon/RobsHandel/Neu.lua": b"-- neu"})
del V2["addon/RobsHandel/Alt.lua"]


class Basis(unittest.TestCase):
    def ordner(self, name="installer"):
        o = hilfe.neuer_ordner(name)
        self.addCleanup(shutil.rmtree, o, True)
        return o

    def paket(self, inhalt, ordner=None):
        ordner = ordner or self.ordner("paket")
        pfad = ordner / ("paket%d.zip" % len(list(ordner.glob("*.zip"))))
        with zipfile.ZipFile(pfad, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for name, daten in inhalt.items():
                z.writestr(name, daten)
        return pfad

    def installiere(self, ziel, inhalt, **k):
        k.setdefault("registry", RegistryAttrappe())
        k.setdefault("verknuepfung", VerknuepfungAttrappe())
        k.setdefault("stopper", kein_stopp)
        return gs.installiere(self.paket(inhalt), ziel, version=k.pop("version", "1.0"), log=lambda t: None, **k)


class Regeln(unittest.TestCase):
    def test_geschuetzt(self):
        for rel in ("daten/handel.sqlite", "daten", "Daten/x", "berichte/Stand.md", "einstellungen.toml", "Einstellungen.TOML"):
            self.assertTrue(gs.geschuetzt(rel), rel)
        for rel in ("GROB.exe", "addon/daten/x.lua", "versorgung.toml", "handel/einstellungen.toml"):
            self.assertFalse(gs.geschuetzt(rel), rel)

    def test_vorlage_nur_toml_im_programmordner(self):
        self.assertTrue(gs.ist_vorlage("versorgung.toml"))
        self.assertFalse(gs.ist_vorlage("addon/x.toml"))
        self.assertFalse(gs.ist_vorlage("GROB.exe"))

    def test_sichere_namen(self):
        for rel in ("../x", "/x", "C:/x", "a\\b", ""):
            self.assertFalse(gs._sicherer_name(rel), rel)
        self.assertTrue(gs._sicherer_name("addon/RobsHandel/Grob.lua"))

    def test_standard_ziel_im_benutzerprofil(self):
        self.assertEqual(gs.standard_ziel({"LOCALAPPDATA": r"C:\Users\x\AppData\Local"}), Path(r"C:\Users\x\AppData\Local\GROB"))


class Installieren(Basis):
    def test_neu(self):
        ziel = self.ordner() / "GROB"
        reg, lnk = RegistryAttrappe(), VerknuepfungAttrappe()
        r = self.installiere(ziel, V1, registry=reg, verknuepfung=lnk, version="0.34.0")
        self.assertFalse(r["update"])
        for name, daten in V1.items():
            self.assertEqual((ziel / name).read_bytes(), daten, name)
        m = gs.lies_manifest(ziel)
        self.assertEqual(sorted(m["dateien"]), sorted(V1))
        self.assertEqual(m["version"], "0.34.0")
        self.assertFalse(m["desktop"])
        self.assertEqual(reg.eintrag["DisplayName"], "GROB")
        self.assertEqual(reg.eintrag["DisplayVersion"], "0.34.0")
        self.assertEqual(reg.eintrag["InstallLocation"], str(ziel))
        self.assertEqual(reg.eintrag["UninstallString"], '"%s"' % (ziel / "GROB-Deinstallation.exe"))
        self.assertIn("--still", reg.eintrag["QuietUninstallString"])
        self.assertEqual(reg.eintrag["NoModify"], 1)
        self.assertEqual(lnk.da, {"startmenue"})
        self.assertFalse(list(ziel.rglob("*.grobneu")))

    def test_desktop_auf_wunsch_und_gemerkt(self):
        ziel = self.ordner() / "GROB"
        lnk = VerknuepfungAttrappe()
        self.installiere(ziel, V1, desktop=True, verknuepfung=lnk)
        self.assertEqual(lnk.da, {"startmenue", "desktop"})
        lnk2 = VerknuepfungAttrappe()
        self.installiere(ziel, V2, verknuepfung=lnk2)                 # desktop=None: wie beim letzten Mal
        self.assertEqual(lnk2.da, {"startmenue", "desktop"})
        lnk3 = VerknuepfungAttrappe()
        self.installiere(ziel, V2, desktop=False, verknuepfung=lnk3)
        self.assertIn(("weg", "desktop"), lnk3.wege)

    def test_update_laesst_nutzerdaten_stehen(self):
        ziel = self.ordner() / "GROB"
        self.installiere(ziel, V1)
        (ziel / "einstellungen.toml").write_text("[pfade]\nwow = 'x'\n", encoding="utf8")
        (ziel / "daten").mkdir()
        (ziel / "daten" / "handel.sqlite").write_bytes(b"db")
        (ziel / "berichte").mkdir()
        (ziel / "berichte" / "Stand.md").write_text("stand", encoding="utf8")
        (ziel / "merkliste.toml").write_text("# meine liste", encoding="utf8")
        (ziel / "versorgung.toml").write_bytes(b"# mein katalog\n")              # Vorlage von Hand geaendert
        r = self.installiere(ziel, V2)
        self.assertTrue(r["update"])
        self.assertEqual((ziel / "einstellungen.toml").read_text(encoding="utf8"), "[pfade]\nwow = 'x'\n")
        self.assertEqual((ziel / "daten" / "handel.sqlite").read_bytes(), b"db")
        self.assertEqual((ziel / "berichte" / "Stand.md").read_text(encoding="utf8"), "stand")
        self.assertEqual((ziel / "merkliste.toml").read_text(encoding="utf8"), "# meine liste")
        self.assertEqual((ziel / "versorgung.toml").read_bytes(), b"# mein katalog\n")
        self.assertEqual((ziel / "versorgung.toml.neu").read_bytes(), b"# katalog 2\n")
        self.assertEqual(r["behalten"], ["versorgung.toml"])
        self.assertEqual((ziel / "einstellungen.beispiel.toml").read_bytes(), b"# beispiel 2\n")   # unveraendert: ersetzt
        self.assertEqual((ziel / "GROB.exe").read_bytes(), b"fenster 2")
        self.assertFalse((ziel / "addon/RobsHandel/Alt.lua").exists())
        self.assertTrue((ziel / "addon/RobsHandel/Neu.lua").exists())
        self.assertEqual(r["entfernt"], ["addon/RobsHandel/Alt.lua"])
        # dritter Lauf: der Hinweis .neu wird neu bestimmt, die Aenderung des Nutzers bleibt
        r3 = self.installiere(ziel, V2)
        self.assertEqual(r3["behalten"], ["versorgung.toml"])
        self.assertEqual((ziel / "versorgung.toml").read_bytes(), b"# mein katalog\n")

    def test_unveraenderte_vorlage_wird_ersetzt(self):
        ziel = self.ordner() / "GROB"
        self.installiere(ziel, V1)
        r = self.installiere(ziel, V2)
        self.assertEqual(r["behalten"], [])
        self.assertEqual((ziel / "versorgung.toml").read_bytes(), b"# katalog 2\n")
        self.assertFalse((ziel / "versorgung.toml.neu").exists())

    def test_paket_ueberschreibt_nie_nutzerdaten(self):
        ziel = self.ordner() / "GROB"
        self.installiere(ziel, V1)
        (ziel / "einstellungen.toml").write_text("meins", encoding="utf8")
        self.installiere(ziel, dict(V2, **{"einstellungen.toml": b"fremd", "daten/handel.sqlite": b"fremd"}))
        self.assertEqual((ziel / "einstellungen.toml").read_text(encoding="utf8"), "meins")
        self.assertFalse((ziel / "daten").exists())
        self.assertNotIn("einstellungen.toml", gs.lies_manifest(ziel)["dateien"])

    def test_beschaedigtes_paket(self):
        ziel = self.ordner() / "GROB"
        with self.assertRaises(gs.SetupFehler):
            self.installiere(ziel, {"../boese.exe": b"x"})
        self.assertFalse((ziel.parent / "boese.exe").exists())

    def test_nur_in_leeren_oder_eigenen_ordner(self):
        fremd = self.ordner()
        (fremd / "Brief.docx").write_bytes(b"x")
        with self.assertRaises(gs.SetupFehler):
            self.installiere(fremd, V1)
        self.assertEqual([p.name for p in fremd.iterdir()], ["Brief.docx"])
        with self.assertRaises(gs.SetupFehler):
            gs.pruefe_ziel(Path("C:\\"))
        with self.assertRaises(gs.SetupFehler):
            gs.pruefe_ziel(Path("relativ"))
        nur_exe = self.ordner()                                   # irgendeine GROB.exe reicht nicht
        (nur_exe / "GROB.exe").write_bytes(b"x")
        (nur_exe / "Foto.jpg").write_bytes(b"x")
        with self.assertRaises(gs.SetupFehler):
            gs.pruefe_ziel(nur_exe)
        kopiert = self.ordner()                                   # von Hand kopiertes Paket: darf ueberschrieben werden
        for name in ("GROB.exe", "GROB-Companion.exe", "GROB-Konsole.exe", "python312.dll"):
            (kopiert / name).write_bytes(b"alt")
        (kopiert / "versorgung.toml").write_bytes(b"# unbekannt\n")
        r = self.installiere(kopiert, V1)
        self.assertEqual((kopiert / "GROB.exe").read_bytes(), b"fenster 1")
        self.assertEqual(r["behalten"], ["versorgung.toml"])     # Herkunft unbekannt: bleibt, neue Fassung daneben

    def test_stopper_vor_dem_kopieren(self):
        ziel = self.ordner() / "GROB"
        self.installiere(ziel, V1)
        reihenfolge = []

        def stopper(z, log=None):
            reihenfolge.append(("stopp", (ziel / "GROB.exe").read_bytes()))
            return True
        r = self.installiere(ziel, V2, stopper=stopper)
        self.assertEqual(reihenfolge, [("stopp", b"fenster 1")])
        self.assertTrue(r["sammler_lief"])


class Entfernen(Basis):
    def vorbereitet(self):
        ziel = self.ordner() / "GROB"
        self.installiere(ziel, V1)
        self.installiere(ziel, V1)
        (ziel / "einstellungen.toml").write_text("x", encoding="utf8")
        (ziel / "daten").mkdir()
        (ziel / "daten" / "handel.sqlite").write_bytes(b"db")
        (ziel / "merkliste.toml").write_text("m", encoding="utf8")
        (ziel / "versorgung.toml").write_bytes(b"# mein katalog\n")
        self.installiere(ziel, V2)                                     # legt versorgung.toml.neu an
        return ziel

    def test_daten_bleiben(self):
        ziel = self.vorbereitet()
        reg = RegistryAttrappe(autostart='"%s" lauf' % (ziel / "GROB-Companion.exe"))
        reg.eintrag = {"InstallLocation": str(ziel)}
        lnk = VerknuepfungAttrappe()
        r = gs.deinstalliere(ziel, daten_behalten=True, registry=reg, verknuepfung=lnk, log=lambda t: None, stopper=kein_stopp)
        self.assertEqual(sorted(str(p.relative_to(ziel)).replace("\\", "/") for p in ziel.rglob("*")),
                         ["daten", "daten/handel.sqlite", "einstellungen.toml", "grob-installation.json", "merkliste.toml",
                          "versorgung.toml"])
        rest = gs.lies_manifest(ziel)
        self.assertTrue(rest["entfernt"])
        self.assertEqual(rest["dateien"], {})
        self.assertFalse(gs.installiert(rest))
        self.assertEqual(r["behalten"], ["versorgung.toml"])
        self.assertTrue(reg.geloescht)
        self.assertIsNone(reg.autostart)
        self.assertIn(("weg", "startmenue"), lnk.wege)
        self.assertIn(("weg", "desktop"), lnk.wege)
        with self.assertRaises(gs.SetupFehler):                       # zweimal entfernen: keine Installation mehr
            gs.deinstalliere(ziel, registry=reg, verknuepfung=lnk, log=lambda t: None, stopper=kein_stopp)

    def test_alles_loeschen(self):
        ziel = self.vorbereitet()
        gs.deinstalliere(ziel, daten_behalten=False, registry=RegistryAttrappe(), verknuepfung=VerknuepfungAttrappe(),
                         log=lambda t: None, stopper=kein_stopp)
        self.assertFalse(ziel.exists())

    def test_fremder_eintrag_und_fremder_autostart_bleiben(self):
        ziel = self.vorbereitet()
        reg = RegistryAttrappe(autostart=r'"C:\Users\x\Projekte\WoWTrader\pythonw.exe" -m handel lauf')
        reg.eintrag = {"InstallLocation": r"C:\anderswo\GROB"}
        gs.deinstalliere(ziel, registry=reg, verknuepfung=VerknuepfungAttrappe(), log=lambda t: None, stopper=kein_stopp)
        self.assertFalse(reg.geloescht)
        self.assertIsNotNone(reg.autostart)

    def test_entfernen_mit_daten_dann_neu_installieren(self):
        ziel = self.vorbereitet()
        gs.deinstalliere(ziel, daten_behalten=True, registry=RegistryAttrappe(), verknuepfung=VerknuepfungAttrappe(),
                         log=lambda t: None, stopper=kein_stopp)
        gs.pruefe_ziel(ziel)                                         # Rest-Manifest: Ordner wird wieder angenommen
        r = self.installiere(ziel, V2)
        self.assertFalse(r["update"])
        self.assertEqual((ziel / "daten" / "handel.sqlite").read_bytes(), b"db")
        self.assertEqual((ziel / "einstellungen.toml").read_text(encoding="utf8"), "x")
        self.assertEqual((ziel / "versorgung.toml").read_bytes(), b"# mein katalog\n")
        self.assertEqual((ziel / "GROB.exe").read_bytes(), b"fenster 2")
        self.assertTrue(gs.installiert(gs.lies_manifest(ziel)))

    @unittest.skipUnless(os.name == "nt", "nur Windows")
    def test_alles_loeschen_folgt_keiner_junction(self):
        ziel = self.vorbereitet()
        fremd = self.ordner("fremd")
        (fremd / "fremd.txt").write_text("bleibt", encoding="utf8")
        for verweis in (ziel / "daten" / "verweis", ziel / "oben"):
            subprocess.run(["cmd", "/c", "mklink", "/J", str(verweis), str(fremd)], check=True, capture_output=True)
            self.assertTrue(gs._ist_verweis(verweis))
        gs.deinstalliere(ziel, daten_behalten=False, registry=RegistryAttrappe(), verknuepfung=VerknuepfungAttrappe(),
                         log=lambda t: None, stopper=kein_stopp)
        self.assertFalse(ziel.exists())
        self.assertEqual((fremd / "fremd.txt").read_text(encoding="utf8"), "bleibt")

    def test_alles_loeschen_im_uebernommenen_ordner(self):
        o = self.ordner()
        for name in ("GROB.exe", "GROB-Companion.exe", "GROB-Konsole.exe", "python312.dll"):
            (o / name).write_bytes(b"alt")
        (o / "Brief.docx").write_bytes(b"fremd")
        (o / "Fotos").mkdir()
        (o / "Fotos" / "a.jpg").write_bytes(b"fremd")
        self.installiere(o, V1)
        self.assertTrue(gs.lies_manifest(o)["uebernommen"])
        self.installiere(o, V2)                                      # bleibt uebernommen
        self.assertTrue(gs.lies_manifest(o)["uebernommen"])
        (o / "daten").mkdir()
        (o / "daten" / "handel.sqlite").write_bytes(b"db")
        (o / "einstellungen.toml").write_text("x", encoding="utf8")
        (o / "merkliste.toml").write_text("m", encoding="utf8")
        gs.deinstalliere(o, daten_behalten=False, registry=RegistryAttrappe(), verknuepfung=VerknuepfungAttrappe(),
                         log=lambda t: None, stopper=kein_stopp)
        self.assertEqual(sorted(str(p.relative_to(o)).replace("\\", "/") for p in o.rglob("*")),
                         ["Brief.docx", "Fotos", "Fotos/a.jpg", "python312.dll"])

    def test_autostart_nur_ganzer_ordner(self):
        self.assertTrue(gs.zeigt_in_ordner(r'"C:\Users\x\AppData\Local\GROB\GROB-Companion.exe" lauf',
                                           r"C:\Users\x\AppData\Local\GROB"))
        self.assertTrue(gs.zeigt_in_ordner(r'"c:/users/x/appdata/local/grob/GROB-Companion.exe" lauf',
                                           "C:\\Users\\x\\AppData\\Local\\GROB\\"))
        self.assertFalse(gs.zeigt_in_ordner(r'"C:\Users\x\AppData\Local\GROB2\GROB-Companion.exe" lauf',
                                            r"C:\Users\x\AppData\Local\GROB"))
        self.assertFalse(gs.zeigt_in_ordner(None, r"C:\x"))

    def test_nur_mit_manifest(self):
        o = self.ordner()
        (o / "wichtig.txt").write_text("x", encoding="utf8")
        with self.assertRaises(gs.SetupFehler):
            gs.deinstalliere(o, daten_behalten=False, registry=RegistryAttrappe(), verknuepfung=VerknuepfungAttrappe(),
                             log=lambda t: None, stopper=kein_stopp)
        self.assertTrue((o / "wichtig.txt").exists())

    def test_frage_standard_behalten(self):
        antworten = iter([gs.JA, gs.JA])
        self.assertIs(gs.frage_deinstallation("x", frage=lambda t, a: next(antworten)), True)
        antworten = iter([gs.JA, gs.NEIN])
        self.assertIs(gs.frage_deinstallation("x", frage=lambda t, a: next(antworten)), False)
        antworten = iter([gs.JA, gs.ABBRECHEN])
        self.assertIsNone(gs.frage_deinstallation("x", frage=lambda t, a: next(antworten)))
        self.assertIsNone(gs.frage_deinstallation("x", frage=lambda t, a: gs.NEIN))
        arten = []
        gs.frage_deinstallation("x", frage=lambda t, a: arten.append(a) or gs.JA)
        self.assertEqual(arten[1] & 0xF00, 0)                      # erster Knopf (Ja = behalten) ist der Standard


SAMMLER = r"""
import msvcrt, os, sys, time
daten = sys.argv[1]
f = open(os.path.join(daten, "sammler.sperre"), "a+b"); f.seek(0)
msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
open(os.path.join(daten, "bereit"), "w").close()
ende = time.time() + 30
while time.time() < ende:
    if sys.argv[2] == "hoert" and os.path.exists(os.path.join(daten, "stopp.anforderung")):
        break
    time.sleep(0.1)
"""


class GrobBeenden(Basis):
    def sammler(self, ziel, art="hoert"):
        daten = ziel / "daten"
        daten.mkdir(parents=True)
        p = subprocess.Popen([sys.executable, "-c", SAMMLER, str(daten), art], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def weg():
            if p.poll() is None:
                p.kill()
            p.wait(10)
        self.addCleanup(weg)
        ende = time.time() + 10
        while not (daten / "bereit").exists() and time.time() < ende:
            time.sleep(0.05)
        self.assertTrue(gs.sperre_gehalten(daten / "sammler.sperre"))
        return p

    def test_sammler_wird_sauber_beendet(self):
        ziel = self.ordner()
        p = self.sammler(ziel)
        lief = gs.stoppe_grob(ziel, log=lambda t: None, programme=lambda z: [])
        self.assertTrue(lief)
        p.wait(10)
        self.assertEqual(p.returncode, 0)
        self.assertFalse((ziel / "daten" / "stopp.anforderung").exists())
        self.assertFalse(gs.stoppe_grob(ziel, log=lambda t: None, programme=lambda z: []))     # laeuft nicht mehr

    def test_sammler_hoert_nicht(self):
        ziel = self.ordner()
        self.sammler(ziel, art="taub")
        with self.assertRaises(gs.SetupFehler):
            gs.stoppe_grob(ziel, log=lambda t: None, programme=lambda z: [], sammler_warten=0.5)
        self.assertFalse((ziel / "daten" / "stopp.anforderung").exists())     # sonst hoerte der Sammler spaeter doch auf

    def test_fenster_erst_schliessen_dann_beenden(self):
        ziel = self.ordner()
        offen = {7: str(ziel / "GROB.exe"), 8: str(ziel / "GROB-Konsole.exe")}
        geschlossen, beendet = [], []

        def schliesse(pid):
            geschlossen.append(pid)
            offen.pop(7, None)                                     # das Fenster geht auf WM_CLOSE zu, die Konsole nicht

        def beende(pid):
            beendet.append(pid)
            offen.pop(pid, None)
        uhr = iter(range(0, 1000)).__next__
        gs.stoppe_grob(ziel, log=lambda t: None, programme=lambda z: list(offen.items()), schliesse=schliesse,
                       beende=beende, schlaf=lambda s: None, uhr=lambda: float(uhr()))
        self.assertEqual(sorted(geschlossen), [7, 8])
        self.assertEqual(beendet, [8])

    def test_prozessliste_liest_nur(self):
        exe = Path(sys.executable)
        funde = gs.laufende_programme(exe.parent, namen=(exe.name,), ausser=())
        self.assertIn(os.getpid(), [pid for pid, _ in funde])
        self.assertEqual(gs.laufende_programme(self.ordner()), [])

    def test_sperre_ohne_datei(self):
        self.assertFalse(gs.sperre_gehalten(self.ordner() / "daten" / "sammler.sperre"))


class Verknuepfung(Basis):
    @unittest.skipUnless(os.name == "nt", "nur Windows")
    def test_lnk_datei_im_testordner(self):
        o = self.ordner()
        (o / "GROB.exe").write_bytes(b"x")
        gs.erzeuge_verknuepfung(o / "GROB.lnk", o / "GROB.exe", o, o / "GROB.exe", "GROB", gs.APP_KENNUNG)
        daten = (o / "GROB.lnk").read_bytes()
        self.assertEqual(daten[:4], b"L\x00\x00\x00")
        self.assertIn("GROB.exe".encode("utf-16-le"), daten)
        self.assertIn(gs.APP_KENNUNG.encode("utf-16-le"), daten)

    def test_app_kennung_wie_programmfenster(self):
        from handel import programmfenster
        self.assertEqual(gs.APP_KENNUNG, programmfenster.APP_KENNUNG)

    def test_namen_wie_im_programm(self):
        from handel import autostart
        self.assertEqual((gs.RUN_NAME, gs.RUN), (autostart.NAME, autostart.RUN))
        quelle = (PROJEKT / "handel" / "dienst.py").read_text(encoding="utf8")
        self.assertIn('"%s"' % gs.SAMMLER_SPERRE, quelle)
        self.assertIn('"%s"' % gs.STOPP_DATEI, quelle)


class Befehlszeile(Basis):
    def lauf(self, *argv, **k):
        k.setdefault("stopper", kein_stopp)
        with mock.patch.object(gs, "Registry", side_effect=AssertionError("Registry")), \
                mock.patch.object(gs, "Verknuepfungen", side_effect=AssertionError("Verknuepfungen")):
            return gs.main(list(argv), **k)

    def test_still_installieren_und_entfernen(self):
        o = self.ordner()
        paket = self.paket(V1)
        (paket.with_name("paket.json")).write_text(json.dumps({"version": "0.34.0"}), encoding="utf8")
        ziel = o / "GROB"
        gestartet = []
        prot = o / "setup.log"
        schalter = ["--ziel", str(ziel), "--ohne-registry", "--ohne-verknuepfung", "--still", "--protokoll", str(prot)]
        self.assertEqual(self.lauf("--paket", str(paket), *schalter, starter=lambda *a, **k: gestartet.append((a, k))), 0)
        self.assertEqual(gestartet, [])                                     # --still startet nichts
        self.assertEqual(gs.lies_manifest(ziel)["version"], "0.34.0")
        self.assertIn("GROB ist installiert", prot.read_text(encoding="utf8"))
        (ziel / "einstellungen.toml").write_text("x", encoding="utf8")
        self.assertEqual(self.lauf("--paket", str(paket), *schalter, "--starten", starter=lambda *a, **k: gestartet.append(
            (a, k)), stopper=lambda z, log=None: True), 0)
        self.assertEqual([k.get("programm") for a, k in gestartet], ["GROB-Companion.exe", None])   # Sammler lief: wieder an
        gestartet.clear()
        self.assertEqual(self.lauf("--paket", str(paket), *schalter, starter=lambda *a, **k: gestartet.append((a, k)),
                                   stopper=lambda z, log=None: True), 0)
        self.assertEqual([k.get("programm") for a, k in gestartet], ["GROB-Companion.exe"])   # ohne --starten: nur der Sammler
        self.assertEqual(self.lauf("--deinstallieren", *schalter), 0)
        self.assertEqual(sorted(p.name for p in ziel.iterdir()), ["einstellungen.toml", "grob-installation.json"])
        self.assertEqual(self.lauf("--deinstallieren", "--daten-loeschen", *schalter), 1)      # keine Installation mehr
        self.assertIn("Fehler", prot.read_text(encoding="utf8"))

    def test_update_mit_addon_und_sammler(self):
        """Update ueber eine Installation, deren Programm das Addon schon ins Spiel kopiert hat: alte Fassung erkannt, Sammler
        beendet und danach wieder gestartet, Daten bleiben, das Addon wird ueber das neue Programm kopiert (vor dem Neustart)."""
        o = self.ordner()
        ziel = o / "GROB"
        prot = o / "setup.log"
        schalter = ["--ziel", str(ziel), "--ohne-registry", "--ohne-verknuepfung", "--still", "--protokoll", str(prot)]
        p1 = self.paket(V1, o)
        (p1.with_name("paket.json")).write_text(json.dumps({"version": "0.34.0"}), encoding="utf8")
        reihenfolge = []

        def addon(z, log=None):
            reihenfolge.append(("addon", (Path(z) / "GROB.exe").read_bytes()))
            return True, "Das Addon im Spiel ist aktualisiert; im Spiel genügt /reload."

        def starter(*a, **k):
            reihenfolge.append(("start", k.get("programm")))
        self.assertEqual(self.lauf("--paket", str(p1), *schalter, addon=addon, starter=starter), 0)
        self.assertEqual(reihenfolge, [])                                      # erste Installation: Addon macht die Einrichtung
        (ziel / "einstellungen.toml").write_text("# meins\n", encoding="utf8")
        (ziel / "daten").mkdir()
        (ziel / "daten" / "handel.sqlite").write_bytes(b"db")
        (ziel / "daten" / "addon_installation.json").write_text("[]", encoding="utf8")
        neu_ordner = self.ordner("paket2")
        p2 = self.paket(V2, neu_ordner)
        (p2.with_name("paket.json")).write_text(json.dumps({"version": "0.38.0"}), encoding="utf8")
        self.assertEqual(self.lauf("--paket", str(p2), *schalter, addon=addon, starter=starter,
                                   stopper=lambda z, log=None: True), 0)
        self.assertEqual(reihenfolge, [("addon", b"fenster 2"), ("start", "GROB-Companion.exe")])   # neues Programm, dann Sammler
        self.assertEqual((ziel / "einstellungen.toml").read_text(encoding="utf8"), "# meins\n")
        self.assertEqual((ziel / "daten" / "handel.sqlite").read_bytes(), b"db")
        self.assertEqual(gs.lies_manifest(ziel)["version"], "0.38.0")
        log = prot.read_text(encoding="utf8")
        self.assertIn("GROB ist von 0.34.0 auf 0.38.0 aktualisiert. Deine Daten und Einstellungen sind geblieben.", log)
        self.assertIn("im Spiel genügt /reload", log)
        reihenfolge.clear()
        self.assertEqual(self.lauf("--paket", str(p2), *schalter, "--ohne-addon", addon=addon, starter=starter), 0)
        self.assertEqual(reihenfolge, [])                                      # --ohne-addon, Sammler lief nicht
        self.assertIn("GROB ist aktualisiert. Deine Daten", prot.read_text(encoding="utf8"))   # gleiche Fassung
        # ein Fehler im Addon-Schritt kostet nur diesen Schritt
        self.assertEqual(self.lauf("--paket", str(p2), *schalter, addon=lambda z, log=None: 1 / 0, starter=starter), 0)
        self.assertIn("Das Addon im Spiel wurde nicht aktualisiert", prot.read_text(encoding="utf8"))

    def test_update_ohne_addon_im_spiel(self):
        o = self.ordner()
        ziel = o / "GROB"
        schalter = ["--ziel", str(ziel), "--ohne-registry", "--ohne-verknuepfung", "--still", "--protokoll", str(o / "setup.log")]
        p = self.paket(V1, o)
        aufrufe = []
        addon = lambda z, log=None: aufrufe.append(z) or (True, "")
        self.assertEqual(self.lauf("--paket", str(p), *schalter, addon=addon), 0)
        (ziel / "einstellungen.toml").write_text("x", encoding="utf8")
        self.assertEqual(self.lauf("--paket", str(p), *schalter, addon=addon), 0)
        self.assertEqual(aufrufe, [])                                          # Programm hat das Addon nie kopiert: nichts

    def test_aus_dem_quelltext_ohne_paket(self):
        with mock.patch("builtins.print"):
            self.assertEqual(self.lauf("--still", "--ziel", str(self.ordner())), 1)

    def test_start_ohne_erbe_des_installers(self):
        aufrufe = []
        with mock.patch.dict(os.environ, {"TCL_LIBRARY": "x"}):
            gs.starte_grob(Path("C:/z/GROB"), popen=lambda befehl, **k: aufrufe.append((befehl, k)))
        befehl, k = aufrufe[0]
        self.assertEqual(befehl, [str(Path("C:/z/GROB") / "GROB.exe")])
        self.assertEqual(k["cwd"], str(Path("C:/z/GROB")))
        self.assertEqual(k["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        self.assertNotIn("TCL_LIBRARY", k["env"])


class Lauf:
    def __init__(self, code, text):
        self.returncode, self.stdout = code, text.encode("utf8")


class AddonImSpiel(Basis):
    def lauf(self, code=0, text="", fehler=None):
        aufrufe = []

        def ausfuehren(befehl, **k):
            aufrufe.append((befehl, k))
            if fehler:
                raise fehler
            return Lauf(code, text)
        zeilen = []
        ok, satz = gs.aktualisiere_addon(Path("C:/z/GROB"), log=zeilen.append, ausfuehren=ausfuehren)
        return ok, satz, aufrufe, zeilen

    def test_befehl_des_neuen_programms(self):
        ok, satz, aufrufe, zeilen = self.lauf(0, "Installiert: 3 Dateien kopiert, 0 entfernt.\nNur geaenderte Dateien: Im Spiel genuegt /reload.\n")
        befehl, k = aufrufe[0]
        self.assertEqual(befehl, [str(Path("C:/z/GROB") / "GROB-Konsole.exe"), "addon", "installieren"])
        self.assertEqual(k["cwd"], str(Path("C:/z/GROB")))
        self.assertEqual(k["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        self.assertTrue(k["capture_output"])
        self.assertTrue(ok)
        self.assertIn("/reload", satz)
        self.assertIn("  Installiert: 3 Dateien kopiert, 0 entfernt.", zeilen)                 # Ausgabe im Protokoll

    def test_meldungen(self):
        ok, satz, _, _ = self.lauf(0, "Neue Dateien: Das Spiel sieht sie erst nach einem Neustart des Clients.\n")
        self.assertTrue(ok)
        self.assertIn("ganz neu starten", satz)
        ok, satz, _, _ = self.lauf(0, "Installiert: 0 Dateien kopiert, 0 entfernt.\n")
        self.assertEqual((ok, satz), (True, "Das Addon im Spiel ist auf dem neuen Stand."))
        ok, satz, _, _ = self.lauf(1, "ABBRUCH: WoW laeuft, und es kommen neue Dateien dazu. Bitte WoW beenden und noch einmal versuchen.\n")
        self.assertFalse(ok)
        self.assertIn("weil WoW läuft", satz)
        self.assertIn("Setup noch einmal starten", satz)
        ok, satz, _, _ = self.lauf(1, "Quelle: x\nABBRUCH: Im Zielordner liegt etwas, das nicht von diesem Kopierschritt stammt: x.lua.\n")
        self.assertFalse(ok)
        self.assertIn("(Im Zielordner liegt etwas", satz)
        ok, satz, _, _ = self.lauf(fehler=FileNotFoundError("GROB-Konsole.exe"))
        self.assertFalse(ok)
        self.assertIn("Setup noch einmal starten", satz)

    def test_nur_wenn_das_programm_es_schon_kopiert_hat(self):
        o = self.ordner()
        self.assertFalse(gs.addon_war_installiert(o))
        (o / "daten").mkdir()
        (o / "daten" / "addon_installation.json").write_text("[]", encoding="utf8")
        self.assertFalse(gs.addon_war_installiert(o))                            # ohne Einstellungen kein Spielordner
        (o / "einstellungen.toml").write_text("x", encoding="utf8")
        self.assertTrue(gs.addon_war_installiert(o))

    def test_protokoll_name_wie_im_programm(self):
        quelle = (PROJEKT / "handel" / "addon_installation.py").read_text(encoding="utf8")
        self.assertIn('konfig.daten / "%s"' % gs.ADDON_PROTOKOLL, quelle)
        cli = (PROJEKT / "handel" / "__main__.py").read_text(encoding="utf8")
        for satz in ("ABBRUCH: WoW laeuft", "nach einem Neustart des Clients", "Im Spiel genuegt /reload"):
            self.assertIn(satz, cli)                                             # darauf achtet aktualisiere_addon

    def test_texte_fuer_das_update(self):
        self.assertEqual(gs.aenderung_text("0.34.0", "0.38.0"), "Aktualisieren von 0.34.0 auf 0.38.0")
        self.assertEqual(gs.aenderung_text("0.38.0", "0.38.0"), "GROB 0.38.0 neu installieren")
        self.assertEqual(gs.aenderung_text("0.38.0", "0.34.9"), "Zurück von 0.38.0 auf die ältere Fassung 0.34.9")
        self.assertEqual(gs.aenderung_text("0.34.10", "0.34.9"), "Zurück von 0.34.10 auf die ältere Fassung 0.34.9")
        self.assertEqual(gs.aenderung_text("", "0.38.0"), "GROB aktualisieren auf 0.38.0")
        self.assertEqual(gs.aenderung_text("x", "0.38.0"), "Aktualisieren von x auf 0.38.0")
        self.assertIn("Daten bleiben erhalten", gs.update_text(False))
        self.assertNotIn("Addon", gs.update_text(False))
        self.assertIn("das Addon im Spiel wird neu kopiert", gs.update_text(True))
        self.assertIn("WoW vorher beenden", gs.update_text(True))


class Bau(unittest.TestCase):
    def test_bauplan(self):
        spec = (BAU / "GROB-Setup.spec").read_text(encoding="utf8")
        self.assertIn('name="GROB-Setup"', spec)                   # fester Dateiname fuer .../latest/download/GROB-Setup.exe
        self.assertIn('name="GROB-Deinstallation"', spec)
        self.assertIn("version=versionsinfo(", spec)
        self.assertIn('"tkinter"', spec)                           # Deinstallation ohne tkinter
        cmd = (BAU / "baue.cmd").read_text(encoding="utf8")
        self.assertLess(cmd.index("GROB-Companion.spec"), cmd.index("GROB-Setup.spec"))
        self.assertEqual(gs.DEINSTALLATION, "GROB-Deinstallation.exe")

    def test_kein_companion_in_texten(self):
        """Sichtbare Texte sagen "GROB"/"Programm" (O12); "Companion" nur im Dateinamen GROB-Companion.exe."""
        quelle = (BAU / "grob_setup.py").read_text(encoding="utf8")
        import ast
        for k in ast.walk(ast.parse(quelle)):
            if isinstance(k, ast.Constant) and isinstance(k.value, str) and "companion" in k.value.lower():
                self.assertIn("GROB-Companion.exe", k.value)
                self.assertNotIn("companion", k.value.replace("GROB-Companion.exe", "").lower(), k.value)


SETUP_EXE = Path(os.environ.get("GROB_SETUP_EXE") or (BAU / "dist" / "GROB-Setup.exe"))   # GROB_SETUP_EXE: anderswo gebaut


@unittest.skipUnless(os.environ.get("GROB_SETUP_PROBE") == "1" and SETUP_EXE.is_file(),
                     "GROB_SETUP_PROBE=1 und gebaute bau\\dist\\GROB-Setup.exe (oder GROB_SETUP_EXE)")
class GebauteSetupExe(Basis):
    """Echte GROB-Setup.exe, aber nur mit den Test-Schaltern in einen Testordner (keine Registry, keine Verknuepfung)."""

    def test_update_bringt_addon_ins_test_spiel(self):
        """Update ueber eine Installation, deren Programm das Addon in einen Test-Spielordner kopiert hat: das Setup kopiert es mit
        dem neuen Programm neu (geaenderte Datei: geht auch, wenn gerade ein echtes WoW laeuft). Nie Robs Spielordner."""
        o = self.ordner("setupexe_addon")
        ziel, spiel = o / "GROB", o / "spiel" / "_forever_"
        (spiel / "WTF").mkdir(parents=True)
        (spiel / "Interface" / "AddOns").mkdir(parents=True)
        prot = o / "setup.log"
        schalter = ["--ziel", str(ziel), "--ohne-registry", "--ohne-verknuepfung", "--still", "--protokoll", str(prot)]
        self.assertEqual(subprocess.run([str(SETUP_EXE)] + schalter, timeout=300).returncode, 0, prot.read_text(encoding="utf8"))
        (ziel / "einstellungen.toml").write_text(hilfe.grund_text(wow=str(spiel).replace("\\", "/"), account="TEST"), encoding="utf8")
        erst = subprocess.run([str(ziel / "GROB-Konsole.exe"), "addon", "installieren"], cwd=str(ziel), capture_output=True, timeout=120)
        if erst.returncode != 0 and b"WoW laeuft" in erst.stdout:
            self.skipTest("ein echtes WoW laeuft: der erste Kopierschritt (neue Dateien) wartet darauf")
        self.assertEqual(erst.returncode, 0, erst.stdout.decode("utf8", "replace"))
        kern = spiel / "Interface" / "AddOns" / "RobsHandel" / "Kern.lua"
        self.assertTrue(kern.is_file())
        self.assertTrue((ziel / "daten" / "addon_installation.json").is_file())
        kern.write_text("-- alt\n", encoding="utf8")                              # wie ein Addon der vorigen Fassung
        self.assertEqual(subprocess.run([str(SETUP_EXE)] + schalter, timeout=300).returncode, 0, prot.read_text(encoding="utf8"))
        self.assertEqual(kern.read_bytes().replace(b"\r\n", b"\n"),
                         (ziel / "addon" / "RobsHandel" / "Kern.lua").read_bytes().replace(b"\r\n", b"\n"))
        log = prot.read_text(encoding="utf8")
        self.assertIn("Bringe das Addon im Spiel auf den neuen Stand", log)
        self.assertIn("Das Addon im Spiel ist aktualisiert", log)

    def test_installieren_aktualisieren_entfernen(self):
        o = self.ordner("setupexe")
        ziel = o / "GROB"
        prot = o / "setup.log"
        schalter = ["--ziel", str(ziel), "--ohne-registry", "--ohne-verknuepfung", "--still", "--protokoll", str(prot)]
        exe = str(SETUP_EXE)
        self.assertEqual(subprocess.run([exe] + schalter, timeout=300).returncode, 0, prot.read_text(encoding="utf8"))
        for name in ("GROB.exe", "GROB-Companion.exe", "GROB-Konsole.exe", "GROB-Deinstallation.exe", "python312.dll",
                     "handel/grob.ico", "addon/RobsHandel/RobsHandel.toc"):
            self.assertTrue((ziel / name).is_file(), name)
        hilfe_text = subprocess.run([str(ziel / "GROB-Konsole.exe")], cwd=str(ziel), capture_output=True, timeout=60)
        self.assertIn(b"einrichten", hilfe_text.stdout)                        # Befehlsuebersicht: das Paket laeuft
        (ziel / "einstellungen.toml").write_text("# meins\n", encoding="utf8")
        (ziel / "daten").mkdir()
        (ziel / "daten" / "handel.sqlite").write_bytes(b"db")
        self.assertEqual(subprocess.run([exe] + schalter, timeout=300).returncode, 0)
        self.assertEqual((ziel / "einstellungen.toml").read_text(encoding="utf8"), "# meins\n")
        self.assertEqual((ziel / "daten" / "handel.sqlite").read_bytes(), b"db")
        self.assertEqual(subprocess.run([exe, "--deinstallieren"] + schalter, timeout=300).returncode, 0)
        self.assertEqual(sorted(p.name for p in ziel.iterdir()), ["daten", "einstellungen.toml", "grob-installation.json"])
        self.assertEqual(subprocess.run([exe, "--deinstallieren", "--daten-loeschen", "--ziel", str(ziel)] + schalter[2:],
                                        timeout=300).returncode, 1)             # keine Installation mehr da


if __name__ == "__main__":
    unittest.main()
