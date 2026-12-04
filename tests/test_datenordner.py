"""VT1 Datenordner und VT2 Datenvertrag: Daten.lua liegt in Interface\\AddOns\\RobsHandelDaten, nicht mehr im Addon-Ordner.

Geprueft: Kopierschritt (neu, Uebernahme einer alten Daten.lua mit unveraendertem Inhalt, zweimal installieren aendert nichts,
WoW laeuft waehrend der Installation, ein alter Sammler schrieb weiter an die alte Stelle, Unbekanntes bricht ab), das Ziel
des Exports je Lage, die Felder des Vertrags, der Datenstand im Export und, ohne Lua-Interpreter, der Aufbau der Pruefung in Kern.lua.
"""

import os
import re
import shutil
import unittest
from unittest import mock

import handel
from handel import addon_export, addon_installation, schranke
from handel.auswertung import datenstand
from handel.sammler import lua_tabelle, preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_addon import MIT_DATENORDNER, QUELLE, T, konfig_mit_spiel, ohne_text
from tests.test_auftraege_addon import engine, modul_als, satz

ALTE_TOC = """## Interface: 16001
## Title: RobsHandel
## Version: 0.25.1
## SavedVariables: RobsHandelDB
## OptionalDeps: Titan

Daten.lua
Kern.lua
"""
# Eine Daten.lua, wie 0.25.1 sie hat: mit Windows-Zeilenenden und Umlaut, damit "Inhalt unveraendert" etwas heisst.
ALTE_DATEN = "RobsHandelDaten = {\r\n  schema = 1,\r\n  erzeugt = 1796120000,\r\n  quittung = 41,\r\n  empfehlungen = { { name = \"Trank für dich\" } },\r\n}\r\n".encode("utf8")


def bild(ordner):
    """Alle Dateien eines Ordners mit Inhalt und Aenderungszeit, um "nichts veraendert" zu pruefen."""
    if not ordner.is_dir():
        return None
    return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(ordner.iterdir())}


class Grundlage(unittest.TestCase):
    def setUp(self):
        self.ordner = hilfe.neuer_ordner("datenordner")
        self.k = konfig_mit_spiel(self.ordner)
        self.ziel, self.dziel = self.k.addon_ordner, self.k.addon_daten_ordner
        self.quelle = hilfe.addon_momentaufnahme(self, self.ordner)      # nicht addon\RobsHandel selbst: parallele Aenderungen

    def tearDown(self):
        shutil.rmtree(self.ordner, ignore_errors=True)

    def alte_installation(self):
        """Der Addon-Ordner, wie 0.25.1 ihn hinterlaesst: alle Dateien, die alte TOC mit Daten.lua darin, die Daten.lua des Programms."""
        self.ziel.mkdir()
        for name in addon_installation.toc_dateien():
            shutil.copyfile(self.quelle / name, self.ziel / name)
        (self.ziel / "RobsHandel.toc").write_text(ALTE_TOC, encoding="utf8")
        (self.ziel / "Daten.lua").write_bytes(ALTE_DATEN)


@MIT_DATENORDNER
class Kopierschritt(Grundlage):
    def test_neue_installation(self):
        plan = addon_installation.installiere(self.k, jetzt=T, wow_laeuft=False)
        self.assertIsNone(plan["fehler"])
        self.assertTrue(plan["daten_anlegen"] and plan["neustart"])
        self.assertFalse(plan["alte_daten"] or plan["alte_daten_entfernt"] or plan["alte_daten_bleibt"])
        self.assertEqual(sorted(bild(self.dziel)), ["Daten.lua", "RobsHandelDaten.toc"])
        leer = lua_tabelle.lies_datei_bytes((self.dziel / "Daten.lua").read_bytes())["RobsHandelDaten"]
        self.assertEqual(leer["erzeugt"], 0)
        self.assertFalse((self.ziel / "Daten.lua").exists())
        self.assertEqual(addon_installation.daten_datei(self.k), self.dziel / "Daten.lua")

    def test_uebernahme_der_alten_daten(self):
        self.alte_installation()
        self.assertEqual(addon_installation.daten_datei(self.k), self.ziel / "Daten.lua")
        plan = addon_installation.plane(self.k)
        self.assertIsNone(plan["fehler"])
        self.assertTrue(plan["daten_uebernehmen"] and plan["alte_daten"] and plan["neustart"])
        self.assertFalse(plan["daten_anlegen"])
        self.assertIn(("RobsHandel.toc", "geändert"), plan["kopieren"])
        plan = addon_installation.installiere(self.k, jetzt=T, wow_laeuft=False)
        self.assertEqual((self.dziel / "Daten.lua").read_bytes(), ALTE_DATEN)                       # Inhalt unveraendert, Byte fuer Byte
        self.assertTrue(plan["alte_daten_entfernt"])
        self.assertFalse((self.ziel / "Daten.lua").exists() or (self.ziel / "Daten.lua.neu").exists())
        self.assertNotIn("Daten.lua", addon_installation.toc_dateien(self.ziel))
        self.assertEqual(addon_installation.daten_datei(self.k), self.dziel / "Daten.lua")
        self.assertEqual(addon_export.exportziele(self.k), [("datenordner", self.dziel)])
        # Zweimal installieren aendert nichts.
        vorher = (bild(self.ziel), bild(self.dziel))
        plan = addon_installation.installiere(self.k, jetzt=T + 1, wow_laeuft=False)
        self.assertIsNone(plan["fehler"])
        self.assertEqual((plan["kopieren"], plan["daten_kopieren"], plan["entfernen"], plan["daten_anlegen"], plan["daten_uebernehmen"], plan["alte_daten"], plan["neustart"]),
                         ([], [], [], False, False, False, False))
        self.assertEqual((bild(self.ziel), bild(self.dziel)), vorher)

    def test_wow_laeuft_waehrend_der_installation(self):
        """Ein laufender Client kennt die neue TOC erst nach dem Neustart; /reload laedt weiter die alte Daten.lua. Sie bleibt, und der
        Export schreibt beide Stellen gleich, bis der naechste Kopierschritt bei geschlossenem Spiel sie wegraeumt."""
        self.alte_installation()
        plan = addon_installation.installiere(self.k, jetzt=T, wow_laeuft=True)
        self.assertTrue(plan["alte_daten_bleibt"])
        self.assertFalse(plan["alte_daten_entfernt"])
        self.assertEqual((self.ziel / "Daten.lua").read_bytes(), ALTE_DATEN)
        self.assertEqual((self.dziel / "Daten.lua").read_bytes(), ALTE_DATEN)
        self.assertEqual(addon_export.exportziele(self.k), [("datenordner", self.dziel), ("addon", self.ziel)])
        # Ein Export schreibt beide Stellen mit demselben Inhalt.
        roh = b"RobsHandelDaten = { schema = 2, erzeugt = 5 }\n"
        with mock.patch.object(addon_export, "baue", return_value={}), mock.patch.object(addon_export, "als_lua", return_value=roh.decode()):
            con, _, ordner = hilfe.neue_db("datenordner_export")
            try:
                pfad = addon_export.schreibe(con, self.k, T + 10)
            finally:
                hilfe.raeume_auf(con, ordner)
        self.assertEqual(pfad, self.dziel.resolve() / "Daten.lua")
        self.assertEqual((self.dziel / "Daten.lua").read_bytes(), roh)
        self.assertEqual((self.ziel / "Daten.lua").read_bytes(), roh)
        # Jetzt mit geschlossenem Spiel: nichts mehr zu uebernehmen (gleicher Inhalt), die alte wird entfernt, die neue bleibt.
        os.utime(self.ziel / "Daten.lua", (T + 100, T + 100))
        plan = addon_installation.installiere(self.k, jetzt=T + 20, wow_laeuft=False)
        self.assertFalse(plan["daten_uebernehmen"])
        self.assertTrue(plan["alte_daten_entfernt"])
        self.assertFalse((self.ziel / "Daten.lua").exists())
        self.assertEqual((self.dziel / "Daten.lua").read_bytes(), roh)
        self.assertEqual(addon_export.exportziele(self.k), [("datenordner", self.dziel)])

    def test_alter_sammler_schrieb_weiter_an_die_alte_stelle(self):
        """Lief nach der Installation noch ein Sammler alter Fassung, liegt im Addon-Ordner wieder eine neuere Daten.lua. Der naechste
        Kopierschritt uebernimmt sie, statt sie wegzuwerfen."""
        addon_installation.installiere(self.k, jetzt=T, wow_laeuft=False)
        (self.dziel / "Daten.lua").write_bytes(b"RobsHandelDaten = { schema = 1, erzeugt = 1 }\n")
        os.utime(self.dziel / "Daten.lua", (T, T))
        (self.ziel / "Daten.lua").write_bytes(ALTE_DATEN)
        os.utime(self.ziel / "Daten.lua", (T + 60, T + 60))
        plan = addon_installation.installiere(self.k, jetzt=T + 70, wow_laeuft=False)
        self.assertTrue(plan["daten_uebernehmen"] and plan["alte_daten_entfernt"])
        self.assertEqual((self.dziel / "Daten.lua").read_bytes(), ALTE_DATEN)
        self.assertFalse((self.ziel / "Daten.lua").exists())

    def test_unbekanntes_im_datenordner_bricht_ab(self):
        addon_installation.installiere(self.k, wow_laeuft=False)
        (self.dziel / "Fremd.lua").write_bytes(b"-- nicht von uns\n")
        (self.ziel / "Kern.lua").write_bytes(b"-- alt\n")
        vorher = (bild(self.ziel), bild(self.dziel))
        plan = addon_installation.installiere(self.k, wow_laeuft=False)
        self.assertIn("RobsHandelDaten\\Fremd.lua", plan["fehler"])
        self.assertEqual((bild(self.ziel), bild(self.dziel)), vorher)                               # nichts veraendert
        (self.dziel / "Fremd.lua").unlink()
        (self.dziel / "Unter").mkdir()
        self.assertIn("Unter", addon_installation.plane(self.k)["fehler"])

    def test_unbekanntes_im_addon_ordner_bricht_ab_auch_bei_alter_installation(self):
        self.alte_installation()
        (self.ziel / "Fremd.lua").write_bytes(b"-- nicht von uns\n")
        plan = addon_installation.installiere(self.k, wow_laeuft=False)
        self.assertIn("Fremd.lua", plan["fehler"])
        self.assertFalse(self.dziel.exists())                                                        # auch der Datenordner nicht angelegt
        self.assertEqual((self.ziel / "Daten.lua").read_bytes(), ALTE_DATEN)
        self.assertEqual((self.ziel / "RobsHandel.toc").read_text(encoding="utf8"), ALTE_TOC)

    def test_schranke_laesst_nur_den_datenordner_zu(self):
        addons = self.ziel.parent
        for fremd in (addons / "RobsHandel", addons / "TradeSkillMaster_AppHelper", addons, self.ordner / "RobsHandelDaten", addons / "RobsHandelDaten" / "Unter"):
            with self.assertRaises(schranke.SchreibSperre, msg=str(fremd)):
                schranke.schreibe_datenordner(fremd, "Daten.lua", b"x", anlegen=True)
        with self.assertRaises(schranke.SchreibSperre):
            schranke.schreibe_datenordner(self.dziel, "Daten.lua", b"x")                            # fehlt: das laufende Tool legt ihn nicht an
        for name in ("Kern.lua", "..\\RobsHandel\\Kern.lua", "Daten.lua.neu", "x.exe"):
            with self.assertRaises(schranke.SchreibSperre, msg=name):
                schranke.schreibe_datenordner(self.dziel, name, b"x", anlegen=True)
        self.assertFalse(self.dziel.exists())
        self.alte_installation()
        with self.assertRaises(schranke.SchreibSperre):
            schranke.entferne_alte_addon_daten(self.ziel)                                           # erst, wenn der Datenordner eine hat
        self.assertTrue((self.ziel / "Daten.lua").exists())


class Exportziel(Grundlage):
    def test_je_lage(self):
        self.assertEqual(addon_export.exportziele(self.k), [])                                      # nichts installiert
        self.alte_installation()
        self.assertEqual(addon_export.exportziele(self.k), [("addon", self.ziel)])                 # 0.25.1: wie bisher
        (self.ziel / "Daten.lua").unlink()
        self.assertEqual(addon_export.exportziele(self.k), [("addon", self.ziel)])                 # die alte TOC laedt sie noch: anlegen ist richtig
        (self.ziel / "RobsHandel.toc").write_bytes((self.quelle / "RobsHandel.toc").read_bytes())
        self.assertEqual(addon_export.exportziele(self.k), [])                                      # neue TOC, Datenordner fehlt: niemand wuerde sie lesen
        if not addon_installation.schranke_kennt_datenordner():
            self.skipTest("Schreibschranke kennt den Datenordner noch nicht (VT1)")
        self.dziel.mkdir()
        (self.dziel / "RobsHandelDaten.toc").write_bytes(b"## Interface: 16001\n\nDaten.lua\n")
        self.assertEqual(addon_export.exportziele(self.k), [("datenordner", self.dziel)])
        (self.ziel / "Daten.lua").write_bytes(ALTE_DATEN)
        self.assertEqual(addon_export.exportziele(self.k), [("datenordner", self.dziel), ("addon", self.ziel)])


class Vertrag(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, _, cls.ordner = hilfe.neue_db("datenvertrag")
        cls.k = konfig_mit_spiel(cls.ordner)
        hilfe.einlesen(cls.con, cls.k, T)
        cls.d = addon_export.baue(cls.con, cls.k, T)

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def test_felder_des_vertrags(self):
        zurueck = lua_tabelle.lies_globale(addon_export.als_lua(self.d))["RobsHandelDaten"]
        self.assertEqual((zurueck["schema"], zurueck["erzeugt"], zurueck["tool"], zurueck["addon_ab"], zurueck["herkunft"]),
                         (2, T, handel.VERSION, addon_export.ADDON_AB, "companion"))
        self.assertRegex(zurueck["addon_ab"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(zurueck["listen"]["schema"], 1)                                            # der Listenblock behaelt seine eigene Schemaversion

    def test_datenstand_im_export(self):
        u = datenstand.uebersicht(self.con, self.k, T)
        s = self.d["datenstand"]
        self.assertEqual(s["satz"], u["satz"])
        self.assertEqual([b["n"] for b in s["bereiche"]], [b["titel"] for b in u["bereiche"]][:addon_export.MAX_BEREICHE])
        for b, roh in zip(s["bereiche"], u["bereiche"]):
            self.assertIn(b["z"], ("voll", "eingeschraenkt", "noch_nicht"))
            self.assertEqual(b["z"], roh["zustand"])
            if b["z"] == "voll":
                self.assertNotIn("g", b)
            elif roh["grund"]:
                self.assertEqual(b["g"], roh["grund"][:120])
        self.assertEqual(s.get("tipp"), (u["tipp"] or {}).get("text"))
        zurueck = lua_tabelle.lies_globale(addon_export.als_lua(self.d))["RobsHandelDaten"]["datenstand"]
        self.assertEqual(len(zurueck["bereiche"]), len(s["bereiche"]))

    def test_datenstand_begrenzt(self):
        viele = dict(satz="S" * 300, tipp=dict(text="T" * 300), bereiche=[dict(titel="Bereich %d" % i, zustand="eingeschraenkt", grund="G" * 500) for i in range(15)]
                     + [dict(titel="Voll", zustand="voll", grund="egal")])
        with mock.patch.object(datenstand, "uebersicht", return_value=viele):
            s = addon_export.datenstandblock(self.con, self.k, T)
        self.assertEqual(len(s["bereiche"]), 10)
        self.assertTrue(all(len(b["g"]) == 120 for b in s["bereiche"]))
        self.assertEqual((len(s["satz"]), len(s["tipp"])), (160, 160))
        with mock.patch.object(datenstand, "uebersicht", return_value=dict(satz="x", tipp=None, bereiche=[dict(titel="Voll", zustand="voll", grund="egal")])):
            s = addon_export.datenstandblock(self.con, self.k, T)
        self.assertEqual(s, dict(satz="x", bereiche=[dict(n="Voll", z="voll")]))                    # kein tipp, kein g bei voll

    def test_fehler_beim_datenstand_verhindert_den_export_nicht(self):
        with mock.patch.object(datenstand, "uebersicht", side_effect=RuntimeError("kaputt")):
            d = addon_export.baue(self.con, self.k, T)
        self.assertNotIn("datenstand", d)
        self.assertEqual({k: v for k, v in d.items() if k != "datenstand"}, {k: v for k, v in self.d.items() if k != "datenstand"})
        with mock.patch.object(datenstand, "uebersicht", return_value="Unsinn"):
            self.assertIsNone(addon_export.datenstandblock(self.con, self.k, T))

    def test_ds_und_dg_je_zeile(self):
        lang = "Verkaufszahl geschätzt, weil " + "x" * 200
        saetze = [satz(2553, rang=1, datenstand="voll", datenstand_grund=None),
                  satz(2554, rang=2, datenstand="eingeschraenkt", datenstand_grund="Verkaufszahl geschätzt (TSM fehlt)"),
                  satz(2555, rang=3, datenstand="noch_nicht", datenstand_grund=None),
                  satz(2556, rang=4, datenstand="eingeschraenkt", datenstand_grund=lang),
                  satz(2557, rang=5)]                                                               # ohne Angabe (Engine von vor VT7f)
        with modul_als("empfehlungen", engine(saetze)):
            a, _ = addon_export.auftragsliste(self.con, self.k, T)
        je = {z["item"]: z for z in a}
        self.assertFalse({"ds", "dg"} & set(je[2553]))
        self.assertEqual((je[2554]["ds"], je[2554]["dg"]), ("eingeschraenkt", "Verkaufszahl geschätzt (TSM fehlt)"))
        self.assertEqual(je[2555]["ds"], "noch_nicht")
        self.assertNotIn("dg", je[2555])
        self.assertEqual(je[2556]["dg"], lang[:120])
        self.assertFalse({"ds", "dg"} & set(je[2557]))
        self.assertEqual(addon_export.datenstand_felder(dict(datenstand=5)), {})
        self.assertEqual(addon_export.datenstand_felder(dict(datenstand="eingeschraenkt", datenstand_grund="Region fehlt")), dict(ds="eingeschraenkt", dg="Region fehlt"))
        # Pruefzeilen des Probekontos tragen ihn ebenso, wenn sie einen haben.
        for e in self.d["empfehlungen"]:
            if "ds" in e:
                self.assertIn(e["ds"], ("eingeschraenkt", "noch_nicht"))
                self.assertLessEqual(len(e.get("dg", "")), 120)


class KernPrueftDenVertrag(unittest.TestCase):
    """Ohne Lua-Interpreter: der Aufbau der Pruefung in Kern.lua."""

    def setUp(self):
        self.roh = (QUELLE / "Kern.lua").read_text(encoding="utf8")
        self.kern = ohne_text(self.roh)

    def test_lage_und_texte(self):
        self.assertIn('RH.datenLage = "fehlt"', self.roh)                                           # gilt schon vor dem Laden
        texte = dict(re.findall(r'(?m)^  (ok|zu_alt|zu_neu|fehlt) = "([^"]+)",$', self.roh))
        self.assertEqual(set(texte), {"ok", "zu_alt", "zu_neu", "fehlt"})
        self.assertTrue(all(len(t) <= 140 for t in texte.values()))
        pruefe = self.roh[self.roh.index("function RH.PruefeDatenLage()"):self.roh.index("local function RichteEin()")]
        for lage in ("zu_neu", "fehlt", "zu_alt"):
            self.assertIn('lage = "%s"' % lage, pruefe)
        self.assertIn("RH.VergleicheVersion(d.addon_ab, RH.version) > 0", pruefe)
        self.assertIn("RH.datenLageText = RH.DATEN_LAGE_TEXT[lage]", pruefe)
        self.assertIn("local ALT_AB = 120 * 60", (QUELLE / "Leiste.lua").read_text(encoding="utf8"))   # dieselbe Grenze wie die Leiste
        self.assertIn("RH.DATEN_ALT_AB = 120 * 60", self.roh)

    def test_schema_vor_dem_lesen(self):
        self.assertIn("RH.SCHEMA_BIS = %d" % addon_export.SCHEMA, self.roh)                         # das Addon versteht, was das Programm schreibt
        richte = self.roh[self.roh.index("local function RichteEin()"):]
        self.assertLess(richte.index("> RH.SCHEMA_BIS"), richte.index("type(daten.empfehlungen) ~= \"table\""))
        self.assertLess(richte.index("RH.daten = daten"), richte.index("RH.PruefeDatenLage()"))
        self.assertIn("(tonumber(daten.schema) or 1)", richte)                                     # Pakete ohne schema gelten als 1
        self.assertNotRegex(self.kern, r"(?m)^\s*RobsHandelDaten\s*=")                             # Kern liest das Paket nur

    def test_versionsvergleich_je_teil_als_zahl(self):
        v = self.roh[self.roh.index("local function VersionTeile(v)"):self.roh.index("function RH.PruefeDatenLage()")]
        self.assertIn('string.gmatch(tostring(v or ""), "[^%.]+")', v)
        self.assertIn('tonumber(string.match(teil, "^%d+")) or 0', v)
        self.assertIn("math.max(#ta, #tb)", v)
        self.assertNotRegex(ohne_text(v), r"\ba\s*[<>]\s*b\b")                                     # kein Vergleich der Texte selbst


if __name__ == "__main__":
    unittest.main()
