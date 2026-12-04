"""GS3: Daten.lua mit Groessenbudgets, Kuerzen bei Ueberlauf und gepackten Abschnitten (Schema 3, Schalter aus).

Belegt: Schalter aus = Ausgabe Byte fuer Byte wie bisher (Schema 2, addon_ab 0.26.0); Groesse je Abschnitt unter dem Budget;
Kuerzen in der festen Reihenfolge mit Vermerk im Datenstand; RH1 packen und entpacken (Python-Referenz) ueber den Lua-Leser
zurueck; gemeinsame Faelle fuer den Lua-Entpacker; Entpacken.lua ohne globale Namen.
"""

import re
from pathlib import Path
import subprocess
import unittest

from handel import addon_export
from handel.sammler import lua_tabelle
from tests import hilfe
from tests.test_addon import QUELLE, T, konfig_mit_spiel

PROJEKT = QUELLE.parent.parent
FAELLE = PROJEKT / "tests" / "daten" / "entpacken_faelle.lua"
PRUEFER = PROJEKT / "tests" / "daten" / "pruefe_entpacken.lua"


class MitDaten(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, _, cls.ordner = hilfe.neue_db("daten_schema3")
        cls.k = konfig_mit_spiel(cls.ordner)
        hilfe.einlesen(cls.con, cls.k, T)
        cls.d = addon_export.baue(cls.con, cls.k, T)

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def test_schalter_aus_ist_byte_gleich(self):
        self.assertFalse(addon_export.GEPACKT)
        roh, bericht = addon_export.paket(self.d)
        self.assertEqual(roh, addon_export.als_lua(self.d).encode("utf8"))
        self.assertEqual((bericht["schema"], bericht["gepackt"], bericht["gekuerzt"], bericht["warnungen"]), (2, [], [], []))
        zurueck = lua_tabelle.lies_globale(roh.decode("utf8"))["RobsHandelDaten"]
        self.assertEqual((zurueck["schema"], zurueck["addon_ab"]), (2, "0.26.0"))
        self.assertNotIn("gepackt", zurueck)
        self.assertFalse(any(isinstance(v, str) and v.startswith("RH1,") for v in zurueck.values()))

    def test_bericht_je_abschnitt_unter_budget(self):
        _, b = addon_export.paket(self.d)
        self.assertEqual(set(b["abschnitte"]), set(self.d))
        self.assertLessEqual(b["gesamt"], addon_export.BUDGET_WEICH)
        self.assertLessEqual(b["konstanten"], addon_export.KONSTANTEN_HART)
        for name, a in b["abschnitte"].items():
            self.assertLessEqual(a["bytes"], a["budget"], name)
        # Die Zeilen der Abschnitte plus Kopf und Rahmen ergeben genau die Datei.
        rahmen = len(addon_export.als_lua({"x": [1]}).encode("utf8")) - len("  x = {\n    1,\n  },\n")
        self.assertEqual(sum(a["bytes"] for a in b["abschnitte"].values()) + rahmen, b["gesamt"])
        # Budgets zusammen unter dem Ziel der ganzen Datei.
        self.assertLessEqual(sum(addon_export.ABSCHNITT_BUDGET.values()), addon_export.BUDGET_WEICH)

    def test_schreibe_merkt_den_bericht(self):
        roh = addon_export._paket_mit_meldung(self.con, self.d, T)
        self.assertEqual(roh, addon_export.als_lua(self.d).encode("utf8"))
        self.assertEqual(addon_export.LETZTER_BERICHT["gesamt"], len(roh))

    def test_gepackt_schema3_und_rueckweg(self):
        roh, b = addon_export.paket(self.d, gepackt=True)
        zurueck = lua_tabelle.lies_globale(roh.decode("utf8"))["RobsHandelDaten"]
        if not b["gepackt"]:
            self.skipTest("Testdaten ohne packbaren Abschnitt")
        self.assertEqual((zurueck["schema"], zurueck["addon_ab"]), (3, addon_export.ADDON_AB_GEPACKT))
        self.assertEqual(sorted(zurueck["gepackt"].values()) if isinstance(zurueck["gepackt"], dict) else sorted(zurueck["gepackt"]), sorted(b["gepackt"]))
        for name in b["gepackt"]:
            self.assertIsInstance(zurueck[name], str)
            # Rueckweg: wie das ungepackte Paket mit dem Lua-Leser gelesen.
            ungepackt = lua_tabelle.lies_globale(addon_export.als_lua({name: self.d[name]}))["RobsHandelDaten"][name]
            self.assertEqual(_als_lua_tabelle(addon_export.entpacke(zurueck[name])), ungepackt, name)
        self.assertLess(b["gesamt"], len(addon_export.als_lua(self.d).encode("utf8")))
        self.assertLess(b["konstanten"], addon_export.paket(self.d)[1]["konstanten"])

    def test_kuerzen_bei_ueberlauf(self):
        voll = addon_export.paket(self.d)[1]["gesamt"]
        roh, b = addon_export.paket(self.d, hart=voll - 1)
        self.assertIsNotNone(roh)
        self.assertLess(len(roh), voll)
        self.assertTrue(b["gekuerzt"])
        reihenfolge = [n for g in addon_export.KUERZEN_REIHENFOLGE for n in g]
        self.assertEqual(b["gekuerzt"], sorted(b["gekuerzt"], key=reihenfolge.index))
        zurueck = lua_tabelle.lies_globale(roh.decode("utf8"))["RobsHandelDaten"]
        stand = zurueck["datenstand"]
        self.assertEqual(sorted(stand["gekuerzt"].values()), sorted(b["gekuerzt"]))
        self.assertEqual(list(stand["bereiche"].values())[-1]["n"], "Daten.lua")
        self.assertEqual(sum(1 for x in stand["bereiche"].values() if x["n"] == "Daten.lua"), 1)
        self.assertEqual(zurueck["quittung"], self.d["quittung"])
        self.assertEqual(lua_tabelle.lies_globale(addon_export.als_lua({"l": self.d["listen"]}))["RobsHandelDaten"]["l"], zurueck["listen"])
        self.assertEqual(self.d.get("datenstand", {}).get("gekuerzt"), None)          # das Original bleibt unberuehrt

    def test_zu_gross_wird_nicht_geschrieben(self):
        roh, b = addon_export.paket(self.d, hart=100)
        self.assertIsNone(roh)
        self.assertIn("nicht geschrieben", " ".join(b["warnungen"]))

    def test_konstanten_grenze_kuerzt_auch(self):
        _, b = addon_export.paket(self.d, konstanten_hart=10)
        self.assertTrue(b["gekuerzt"])

    def test_weiches_budget_warnt_nur(self):
        roh, b = addon_export.paket(self.d, weich=10)
        self.assertEqual(roh, addon_export.als_lua(self.d).encode("utf8"))
        self.assertTrue(any("Ziel" in w for w in b["warnungen"]))


def _als_lua_tabelle(wert):
    """Wie der Lua-Leser eine Python-Liste liefert (Tabelle mit 1..n), damit beide Seiten vergleichbar sind."""
    if isinstance(wert, list):
        return {i + 1: _als_lua_tabelle(x) for i, x in enumerate(wert)}
    if isinstance(wert, dict):
        return {k: _als_lua_tabelle(v) for k, v in wert.items()}
    return wert


class Packen(unittest.TestCase):
    def test_testfaelle_hin_und_zurueck(self):
        for name, wert in addon_export.entpacken_testfaelle():
            text = addon_export.packe_abschnitt(wert)
            self.assertIsNotNone(text, name)
            self.assertTrue(text.startswith("RH1,"), name)
            self.assertEqual(addon_export.entpacke(text), wert, name)
            self.assertNotIn("\n", text)

    def test_sonderzeichen_maskiert(self):
        text = addon_export.packe_abschnitt({1: dict(w="a|b,c;d:e~f%g")})
        self.assertEqual(text.split("|", 1)[1], "1,a%7Cb%2Cc%3Bd%3Ae%7Ef%25g")

    def test_nicht_packbar_bleibt_ungepackt(self):
        for wert in ({}, [], {1: dict(a=1), "x": dict(a=2)}, {1: dict(a=1), 2: dict(a="x")}, {1: dict(a=[1, 2])},
                     {1: dict(a=float("inf"))}, {1: dict(a=None)}, [dict(o=[dict(x=[1])])], {1: 5}, "RH1,l", [dict(o=[dict()])]):
            self.assertIsNone(addon_export.packe_abschnitt(wert), repr(wert))

    def test_packe_ohne_packbares_bleibt_schema2(self):
        d = dict(schema=2, addon_ab="0.26.0", tooltip={}, listen=dict(schema=1))
        aus, namen = addon_export.packe(d)
        self.assertEqual((aus, namen), (d, []))

    def test_entpacke_lehnt_unsinn_ab(self):
        for text in ("", "RH2,l", "RH1,x", "RH1"):
            with self.assertRaises(ValueError):
                addon_export.entpacke(text)

    def test_gemeinsame_faelle_sind_aktuell(self):
        self.assertEqual(FAELLE.read_text(encoding="utf8"), addon_export.entpacken_testfaelle_lua())
        faelle = lua_tabelle.lies_globale(FAELLE.read_text(encoding="utf8"))["ENTPACKEN_FAELLE"]
        self.assertEqual(len(faelle), len(addon_export.entpacken_testfaelle()))
        for f in faelle.values():
            self.assertEqual(_als_lua_tabelle(addon_export.entpacke(f["text"])), f["soll"], f["name"])


def _lua51():
    """Lua-5.1-Interpreter aus der zentralen Suche in test_lua_syntax (GROB_LUA51/GROB_LUA, PATH, %USERPROFILE%\\Tools\\lua51)."""
    from tests.test_lua_syntax import lua_interpreter
    return lua_interpreter()


class LuaEntpacker(unittest.TestCase):
    def test_entpacken_lua_ohne_globale_namen(self):
        text = (QUELLE / "Entpacken.lua").read_text(encoding="utf8")
        self.assertIn("local _, RH = ...", text)
        for zeile in text.splitlines():
            m = re.match(r"^(?:function\s+([\w.:]+)|([A-Za-z_][\w.]*)\s*=[^=])", zeile)
            if m:
                self.assertTrue((m.group(1) or m.group(2)).startswith("RH."), zeile)
        self.assertNotIn("CreateFrame", text)
        self.assertNotIn("loadstring", text)
        for f in ("RH.Entpacke", "RH.Abschnitt", "RH.IstGepackt"):
            self.assertIn("function %s(" % f, text)

    def test_addon_0_26_liest_schema3_nicht(self):
        """Das installierte Addon (SCHEMA_BIS = 2) verwirft ein Paket mit schema 3 als "zu_neu", statt an Zeichenketten zu scheitern."""
        kern = (QUELLE / "Kern.lua").read_text(encoding="utf8")
        self.assertIn("RH.SCHEMA_BIS = 2", kern)
        self.assertIn("(tonumber(daten.schema) or 1) > RH.SCHEMA_BIS", kern)
        self.assertGreater(addon_export.SCHEMA_GEPACKT, 2)
        self.assertEqual(addon_export.SCHEMA, 2)

    @unittest.skipUnless(_lua51(), "kein Lua-Interpreter (Rob installiert Lua 5.1)")
    def test_lua_entpacker_gegen_gemeinsame_faelle(self):
        r = subprocess.run([_lua51(), str(PRUEFER), str(QUELLE / "Entpacken.lua"), str(FAELLE)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
