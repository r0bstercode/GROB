"""Eigene Rezepterfassung (VT7b): RobsHandelDB.berufe -> rezept, rezept_zutat, rezept_kann, charakter_beruf; FojjiCore nur noch Zusatz."""

import re
import unittest
from pathlib import Path

from handel.sammler import charaktere, eigen_rezepte, fojji, lua_tabelle
from tests import hilfe
from tests.test_addon import ohne_text

LUA = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel" / "Berufe.lua"
T = 1796100000

# So schreibt der Client die SavedVariables (gekuerzt). Schmiedekunst voll gelesen; Kochen mit einem Rezept ohne Zauber-ID (alte
# Schnittstelle), das ueber rezept_alle aufgeloest wird, und einem, das es dort nicht gibt; Bergbau nur der Rang (Fenster nie offen).
SV = '''
RobsHandelDB = {
["berufeWer"] = {
["Tom Eiche"] = { ["vorname"] = "Tom", ["realmRoh"] = "", ["realm"] = "PvP", ["guid"] = "00B1C2D3", ["zeit"] = 1796099000, ["raenge"] = 1796099000, },
},
["berufe"] = {
["Tom Eiche"] = {
["Blacksmithing"] = {
["linie"] = 164, ["rang"] = 300, ["max"] = 300, ["zeit"] = 1796099000, ["rzeit"] = 1796099500, ["voll"] = 1, ["vzeit"] = 1796099500, ["api"] = "neu",
["rezepte"] = {
{ ["zauber"] = 16153, ["name"] = "Thorium Bar", ["item"] = 12359, ["min"] = 1, ["max"] = 1, ["farbe"] = "grey", ["zutaten"] = { { 10620, 1 }, }, },
{ ["zauber"] = 9950, ["name"] = "Ornate Mithril Gloves", ["item"] = 7927, ["min"] = 1, ["max"] = 1, ["zutaten"] = { { 3860, 10 }, { 4338, 6 }, }, },
},
},
["Kochen"] = {
["linie"] = 185, ["rang"] = 290, ["max"] = 300, ["zeit"] = 1796099000, ["rzeit"] = 1796099600, ["voll"] = 1, ["api"] = "alt",
["rezepte"] = {
{ ["name"] = "Charred Wolf Meat", ["item"] = 2679, ["min"] = 1, ["max"] = 1, ["zutaten"] = { { 2672, 1 }, }, },
{ ["name"] = "Hausgericht", ["item"] = 99999, ["min"] = 2, ["max"] = 3, ["zutaten"] = { { 2672, 2 }, { 159, 1 }, }, },
},
},
["Mining"] = { ["linie"] = 186, ["rang"] = 275, ["max"] = 300, ["zeit"] = 1796099000, },
},
},
}
'''

FOJJI = '''
FojjiCoreDB = {
["professions"] = {
["Tom--00B1C2D3"] = {
["Blacksmithing"] = { ["rank"] = 300, ["max"] = 300, ["list"] = {
{ ["spell"] = 16153, ["name"] = "Thorium Bar", ["item"] = 12359, ["made"] = 1, ["reagents"] = { { 10620, 1 }, }, },
{ ["spell"] = 9950, ["name"] = "Ornate Mithril Gloves", ["item"] = 7927, ["made"] = 1, ["reagents"] = { { 3860, 10 }, { 4338, 5 }, }, },
{ ["spell"] = 3115, ["name"] = "Rough Sharpening Stone", ["item"] = 2862, ["made"] = 1, ["reagents"] = { { 2835, 1 }, }, },
}, },
},
},
["profSpecs"] = { ["Tom--00B1C2D3"] = { ["who"] = "Tom Eiche", }, },
}
'''


def db_aus(text=SV):
    return lua_tabelle.lies_globale(text)["RobsHandelDB"]


def stand(con):
    """Alles, was die Uebernahme schreibt, als vergleichbarer Schnappschuss."""
    aus = {}
    for t in ("rezept", "rezept_zutat", "rezept_kann", "charakter_beruf", "charakter", "eigen_beruf", "eigen_rezept"):
        aus[t] = sorted(tuple(z) for z in con.execute("SELECT * FROM %s" % t))
    return aus


class EigenRezepteTest(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("eigen_rezepte")
        with self.con:
            charaktere.merke(self.con, "Tom Eiche", "PvP", T - 1000, "syndicator")
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (2538,'cooking','Charred Wolf Meat','i:2679',1,1)")
            self.con.execute("INSERT INTO rezept_alle_zutat (zauber, item, menge) VALUES (2538,'i:2672',1)")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def uebernimm(self, db=None, jetzt=T):
        with self.con:
            return eigen_rezepte.uebernimm(self.con, self.k, db if db is not None else db_aus(), 1, jetzt, jetzt)

    def fojji(self, jetzt=T):
        return fojji.verarbeite(self.con, self.k, hilfe.gelesen(FOJJI.encode("utf8")), jetzt=jetzt, pfad="FojjiCore.lua")

    def test_uebernahme_ohne_fojji(self):
        hinweis = self.uebernimm()
        self.assertEqual(hinweis, "Berufe: 3 Berufe, 4 Rezepte (4 neue Rezepte, 4 neu gekonnt)")
        kann = {z[0]: z[1] for z in self.con.execute("SELECT zauber, charakter FROM rezept_kann")}
        self.assertEqual(set(kann.values()), {"Tom--00B1C2D3"})                          # derselbe Besitzer wie FojjiCore ihn schreibt
        self.assertIn(16153, kann)
        self.assertIn(2538, kann)                                                         # ohne Zauber-ID, ueber rezept_alle aufgeloest
        ersatz = [z for z in kann if z >= eigen_rezepte.ERSATZ_AB]
        self.assertEqual(len(ersatz), 1)                                                  # das unbekannte Gericht: Ersatzschluessel
        r = self.con.execute("SELECT beruf, name, produkt, ausbeute FROM rezept WHERE zauber=?", (ersatz[0],)).fetchone()
        self.assertEqual(tuple(r), ("Cooking", "Hausgericht", "i:99999", 2))             # Beruf ueber die Kennung 185, nicht "Kochen"
        self.assertEqual(dict(self.con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=9950").fetchall()), {"i:3860": 10, "i:4338": 6})
        berufe = {z["beruf"]: (z["rang"], z["max"], z["quelle"]) for z in self.con.execute("SELECT * FROM charakter_beruf WHERE charakter='Tom Eiche-PvP'")}
        self.assertEqual(berufe, {"Blacksmithing": (300, 300, "eigen"), "Cooking": (290, 300, "eigen"), "Mining": (275, 300, "eigen")})
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM charakter").fetchone()[0], 1)        # kein zweiter Charakter
        st = {z["beruf"]: (z["voll"], z["rezepte"], z["fenster_zeit"]) for z in self.con.execute("SELECT * FROM eigen_beruf")}
        self.assertEqual(st["Mining"], (0, 0, None))                                    # Fenster nie offen: nur der Rang
        self.assertEqual(st["Blacksmithing"], (1, 2, 1796099500))

    def test_ersatzschluessel_stabil_und_ohne_kollision(self):
        a = eigen_rezepte.ersatz_zauber("Cooking", "i:1", {"i:2": 1, "i:3": 2}, "x")
        self.assertEqual(a, eigen_rezepte.ersatz_zauber("cooking", "i:1", {"i:3": 2, "i:2": 1}, "anderer Name"))
        self.assertGreaterEqual(a, eigen_rezepte.ERSATZ_AB)
        self.assertNotEqual(a, eigen_rezepte.ersatz_zauber("Cooking", "i:1", {"i:2": 2}, "x"))

    def test_zweimal_dasselbe_aendert_nichts(self):
        self.uebernimm()
        vorher = stand(self.con)
        self.uebernimm(jetzt=T + 3600)
        self.assertEqual(stand(self.con), vorher)

    def test_mit_fojji_nichts_doppelt(self):
        self.fojji()
        kann_vorher = self.con.execute("SELECT COUNT(*) FROM rezept_kann").fetchone()[0]
        zutaten_fojji = dict(self.con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=9950").fetchall())
        self.uebernimm(jetzt=T + 10)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM rezept_kann WHERE zauber IN (16153, 9950, 3115)").fetchone()[0], kann_vorher)
        self.assertEqual(self.con.execute("SELECT COUNT(DISTINCT charakter) FROM rezept_kann").fetchone()[0], 1)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM charakter_beruf WHERE beruf='Blacksmithing'").fetchone()[0], 1)
        self.assertEqual({z[0] for z in self.con.execute("SELECT DISTINCT beruf FROM rezept")}, {"Blacksmithing", "Cooking"})
        # FojjiCore ist aktiv: dessen Zutaten bleiben stehen; der Unterschied zeigt sich im Abgleich
        self.assertEqual(dict(self.con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=9950").fetchall()), zutaten_fojji)
        a = eigen_rezepte.abgleich(self.con)
        schmied = [z for z in a["zeilen"] if z["besitzer"] == "Tom--00B1C2D3" and z["beruf"] == "Blacksmithing"][0]
        self.assertEqual(schmied["gleich"], 2)
        self.assertEqual([x["zauber"] for x in schmied["nur_fojji"]], [3115])          # Schleifstein: im eigenen Addon (noch) nicht gelesen
        self.assertEqual(schmied["nur_eigen"], [])
        self.assertEqual([x["zauber"] for x in schmied["zutaten_anders"]], [9950])
        self.assertEqual(schmied["charakter"], "Tom Eiche-PvP")
        kochen = [z for z in a["zeilen"] if z["beruf"] == "Cooking"][0]
        self.assertEqual(len(kochen["nur_eigen"]), 2)
        # FojjiCore danach noch einmal (neue Datei): weiterhin nichts doppelt
        vorher = stand(self.con)
        self.fojji(jetzt=T + 20)
        self.assertEqual(stand(self.con)["rezept_kann"], vorher["rezept_kann"])

    def test_ohne_fojji_ersetzt_neuere_lesung(self):
        self.uebernimm()
        db = db_aus(SV.replace("{ 4338, 6 }", "{ 4338, 7 }").replace('["rzeit"] = 1796099500', '["rzeit"] = %d' % (T + 500)))
        self.uebernimm(db, jetzt=T + 600)
        self.assertEqual(dict(self.con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=9950").fetchall()), {"i:3860": 10, "i:4338": 7})

    def test_unvollstaendige_liste_loescht_nichts(self):
        self.uebernimm()
        vorher = {tuple(z) for z in self.con.execute("SELECT zauber, charakter FROM rezept_kann")}
        teil = SV.replace('{ ["zauber"] = 9950, ["name"] = "Ornate Mithril Gloves", ["item"] = 7927, ["min"] = 1, ["max"] = 1, ["zutaten"] = { { 3860, 10 }, { 4338, 6 }, }, },', "")
        teil = teil.replace('["voll"] = 1, ["vzeit"] = 1796099500', '["voll"] = 0, ["vzeit"] = 1796099500')
        self.assertNotEqual(teil, SV)
        self.uebernimm(db_aus(teil), jetzt=T + 100)
        self.assertEqual({tuple(z) for z in self.con.execute("SELECT zauber, charakter FROM rezept_kann")}, vorher)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM rezept_zutat WHERE zauber=9950").fetchone()[0], 2)
        self.assertEqual(self.con.execute("SELECT voll FROM eigen_beruf WHERE beruf='Blacksmithing'").fetchone()[0], 0)

    def test_ohne_guid_gilt_der_charakterschluessel(self):
        db = db_aus(SV.replace('["guid"] = "00B1C2D3", ', ""))
        self.uebernimm(db)
        self.assertEqual({z[0] for z in self.con.execute("SELECT DISTINCT charakter FROM rezept_kann")}, {"Tom Eiche-PvP"})

    def test_ohne_berufe_nichts(self):
        self.assertIsNone(self.uebernimm({"eintraege": {}}))
        self.assertEqual(eigen_rezepte.abgleich(self.con)["zeilen"], [])

    def test_lua_aufbau(self):
        """Wie tests.test_addon fuer die Dateien der TOC (Berufe.lua steht dort erst nach dem Verdrahten)."""
        kern = ohne_text(LUA.read_text(encoding="utf8"))
        woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
        zahl = {w: woerter.count(w) for w in set(woerter)}
        self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0))
        self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0))
        self.assertEqual(zahl.get("do", 0), zahl.get("for", 0) + zahl.get("while", 0))
        for auf, zu in ("()", "{}", "[]"):
            self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")
        self.assertNotRegex(kern, r"\b(io|os|loadstring|dofile|require)\s*[.(]")
        for name in re.findall(r"\b([A-Z][A-Za-z]+DB)\b", kern):
            self.assertEqual(name, "RobsHandelDB")
        self.assertNotRegex(kern, r"\bSet(OnlyShow|ShowLearned|ShowUnlearned|RecipeFavorite)|ClearRecipeCategoryFilter|ExpandTradeSkillSubClass|CloseTradeSkill\b")
        self.assertIn("local NAME, RH = ...", kern)


if __name__ == "__main__":
    unittest.main()
