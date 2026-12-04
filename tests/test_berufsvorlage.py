"""Listen-Vorlage "Für Beruf leveln einkaufen" (doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md, S4 mit Robs Klarstellung zu
S20/S21): Rezeptbesitzer bei gleichem Vornamen, Zwischenprodukte, Ziele bis 300 / +100 / naechster Lehrer-Rang, wie weit ein
Gold-Budget reicht (nie ueber dem Verfuegbaren), Vorschau, Anlegen mit Budget und Rezeptzeilen, Budgetstand aus Kaufbelegen,
Rest neu rechnen bei steigendem Skill, Seite und Liste."""

import json
import unittest
from unittest import mock

from handel.auswertung import berufleveln as bl, listen
from handel.fenster import listenseiten as ls
from handel.sammler import charaktere
from tests import hilfe
from tests.test_berufleveln import BILLIG, Basis, REZEPT_ITEM
from tests import test_listenseiten as tls
from tests.test_versorgung import ERZ, T

LAGE = "handel.auswertung.reserve.lage"


def lage(verfuegbar, gold=None, reserve=0):
    return mock.patch(LAGE, create=True, return_value=dict(gold=gold if gold is not None else verfuegbar + reserve, reserve=reserve, verfuegbar=verfuegbar))


class Besitzer(unittest.TestCase):
    """FojjiCore nennt 'Tom Eiche' und 'Tom Eichenlaub' beide 'Tom': die Rezepte gehoeren dem, der die Berufe hat."""

    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("berufsvorlage_besitzer")
        with self.con:
            for zauber, beruf in ((7001, "mining"), (7002, "alchemy"), (7003, "first-aid"), (7004, "first-aid")):
                self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, bekannt_seit) VALUES (?,?,?,?,1,1,?)",
                                 (zauber, beruf, "R%d" % zauber, "i:%d" % zauber, T))
            self.stein = charaktere.merke(self.con, "Tom Eiche", "PvP", T, "test")
            self.grab = charaktere.merke(self.con, "Tom Eichenlaub", "PvP", T, "test")
            for c, b in ((self.stein, "Mining"), (self.stein, "First Aid"), (self.grab, "Alchemy"), (self.grab, "First Aid")):
                charaktere.merke_beruf(self.con, c, b, 10, 75, "test", T)
            self.con.executemany("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (?,?,?)",
                                 [(7001, "Tom--A", T), (7003, "Tom--A", T), (7002, "Tom--B", T), (7004, "Tom--B", T)])

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_zuordnung_ueber_die_berufe(self):
        self.assertEqual(bl.rezeptbesitzer(self.con), {"Tom--A": self.stein, "Tom--B": self.grab})
        self.assertEqual(bl.bekannte(self.con, self.grab, "first-aid"), {7004})        # frueher: beide, weil beide "Tom" heissen
        self.assertEqual(bl.bekannte(self.con, self.stein, "First Aid"), {7003})
        self.assertEqual(bl.bekannte(self.con, self.grab, "mining"), set())

    def test_mehrdeutig_zaehlt_fuer_keinen(self):
        with self.con:
            charaktere.merke_beruf(self.con, self.grab, "Mining", 10, 75, "test", T)
        self.assertIsNone(bl.rezeptbesitzer(self.con)["Tom--A"])         # beide haben Mining und Erste Hilfe
        self.assertEqual(bl.bekannte(self.con, self.stein, "mining"), set())


class Rechnung(Basis):
    def test_zwischenprodukt_wird_nicht_noch_einmal_gekauft(self):
        r1 = dict(zauber=1, produkt="i:2", ausbeute=1, zutaten=[("i:1", 2)])            # Ballen aus Stoff
        r2 = dict(zauber=2, produkt="i:3", ausbeute=1, zutaten=[("i:2", 1), ("i:9", 1)])  # braucht den Ballen
        aus = dict(schritte=[dict(rezept=r1, herstellungen=dict(erwartet=5)), dict(rezept=r2, herstellungen=dict(erwartet=8))])
        bedarf, produkte = bl._bedarf(aus, "erwartet")
        self.assertEqual(bedarf, {"i:1": 10, "i:2": 3, "i:9": 8})
        self.assertEqual(produkte, {"i:3": 8})                                         # verbrauchte Ballen sind kein Produkt mehr

    def test_ziele(self):
        self.assertEqual([bl.ziel_bis(z, 38) for z in ("300", "plus100", "rang")], [300, 138, 75])
        self.assertEqual([bl.ziel_bis(z, 75) for z in ("plus100", "rang")], [175, 150])
        self.assertEqual([bl.ziel_bis(z, 250) for z in ("plus100", "rang")], [300, 300])

    def test_rang_hinweis(self):
        # Welle 5: Raenge mit vermuteter Charakterstufe, Rangkosten als nicht eingerechnet benannt
        e = self.rechne(55, 85)
        self.assertTrue(any("Ränge (vermutet): Geselle ab 75 (Level 10)" in h and "Rangkosten beim Lehrer nicht eingerechnet" in h
                            for h in e["hinweise"]), e["hinweise"])
        self.assertEqual([r["ab"] for r in e["raenge"]], [75])
        self.assertFalse(any("Ränge" in h for h in self.rechne(1, 60)["hinweise"]))
        self.assertFalse(any("Tool" in h for h in e["hinweise"]))

    def test_gold_budget_reicht_bis(self):
        voll = self.rechne(1, 80)
        for budget in (voll["kosten"]["erwartet"] // 3, voll["kosten"]["erwartet"] // 2, self.rechne(1, 40)["kosten"]["erwartet"]):
            r = bl.reicht_bis(self.con, self.k, self.markt, "alchemy", 1, self.c, T, budget, oben=80, voll=voll)
            self.assertFalse(r["ganz"])
            self.assertLessEqual(r["erg"]["kosten"]["erwartet"], budget)
            self.assertEqual(r["erg"]["bis"], r["bis"])
            self.assertGreater(self.rechne(1, r["bis"] + 1)["kosten"]["erwartet"], budget)      # einen Punkt weiter passt es nicht mehr
            self.assertLessEqual(r["schlecht"], r["bis"])
            self.assertGreaterEqual(r["gut"], r["bis"])
        r = bl.reicht_bis(self.con, self.k, self.markt, "alchemy", 1, self.c, T, 10 ** 9, oben=80, voll=voll)
        self.assertEqual((r["bis"], r["ganz"]), (80, True))
        r = bl.reicht_bis(self.con, self.k, self.markt, "alchemy", 1, self.c, T, 0, oben=80, voll=voll)
        self.assertEqual(r["erg"]["kosten"]["erwartet"], 0)          # ohne Gold nur so weit, wie das eigene Erz reicht

    def test_vorschau_spalten_und_gold(self):
        with lage(10 ** 9):
            v = bl.vorschau(self.con, self.k, self.markt, self.c, "alchemy", T, "rang")
        self.assertEqual([(s["ziel"], s["bis"]) for s in v["spalten"]], [("300", 300), ("plus100", 101), ("rang", 75)])
        self.assertIs(v["gewaehlt"], v["spalten"][2])
        s = v["spalten"][2]
        self.assertEqual(s["kosten"], s["erg"]["kosten"])
        self.assertEqual(s["mats"] + s["erg"]["rezepte_ah"], s["erg"]["zukauf"])
        self.assertGreaterEqual(s["rueckverkauf"], 0)
        # Gold-Budget ueber dem Verfuegbaren: gekuerzt, und die Vorschau sagt es
        with lage(500, gold=1500, reserve=1000):
            v = bl.vorschau(self.con, self.k, self.markt, self.c, "alchemy", T, "gold", budget=10 ** 6)
        self.assertEqual(v["budget"], 500)
        self.assertTrue(any("größer als dein verfügbares Gold" in h for h in v["hinweise"]))
        self.assertEqual(v["gewaehlt"]["ziel"], "gold")
        self.assertLessEqual(v["gewaehlt"]["kosten"]["erwartet"], 500)
        # Ziel-Skill teurer als das Verfuegbare: gleich in der Vorschau
        with lage(1):
            v = bl.vorschau(self.con, self.k, self.markt, self.c, "alchemy", T, "300")
        self.assertTrue(any("reicht dafür nicht" in h for h in v["hinweise"]))
        # schon am Ziel
        with self.con:
            charaktere.merke_beruf(self.con, self.c, "Alchemy", 300, 300, "test", T)
        self.assertIn("nichts mehr zu leveln", bl.vorschau(self.con, self.k, self.markt, self.c, "alchemy", T)["hinweise"][0])


class Liste(Basis):
    def lege_an(self, budget=None, bis=30):
        erg = self.rechne(1, bis)
        return erg, bl.speichere(self.con, erg, bl.zeilen_aus(erg), T, ziel="gold" if budget else "300", budget=budget)

    def kauf(self, item, menge, kupfer, zeit=T + 10, kennung="tsm:1"):
        with self.con:
            self.con.execute("INSERT INTO kauf_beleg (kennung, charakter, item, zeit, menge, kupfer, zustand, quellen, geaendert) VALUES (?,?,?,?,?,?,?,?,?)",
                             (kennung, "Rob", item, zeit, menge, kupfer, "bestaetigt", json.dumps({}), zeit))

    def test_anlegen_mit_budget_und_rezeptzeile(self):
        with self.con:
            self.preis(REZEPT_ITEM, 500, 1)                     # das Beute-Rezept ist im AH zu haben und lohnt
        erg, lid = self.lege_an(budget=50000)
        v = listen.vorhaben(self.con, lid)
        self.assertEqual((v["art"], v["beruf"], v["von"], v["bis"], v["budget"], v["ziel"]), ("beruf", "alchemy", 1, 30, 50000, "gold"))
        self.assertEqual(v["vorschau"], erg["kosten"]["erwartet"])
        l = self.con.execute("SELECT * FROM liste WHERE id=?", (lid,)).fetchone()
        self.assertEqual((l["zweck"], l["art"]), ("beruf", "wagen"))
        self.assertIn("für 5g", l["name"])
        zz = {z["item"]: z for z in listen.zeilen(self.con, lid)}
        self.assertTrue(zz[REZEPT_ITEM]["notiz"].startswith("Rezept kaufen"))
        self.assertEqual(listen.budget_stand(self.con, lid, T), dict(budget=50000, ausgegeben=0, frei=50000, ueber=False))
        # Ein Kauf fuer die Liste zaehlt als ausgegeben; das Feld fuer Daten.lua steht bereit
        self.kauf(REZEPT_ITEM, 1, 500)
        self.assertEqual(listen.budget_stand(self.con, lid, T + 20)["ausgegeben"], 500)
        self.assertEqual(listen.budget_export(self.con, lid, T + 20), dict(budget=50000, ausgegeben=500))
        # ohne Budget: keine Felder
        _, ohne = self.lege_an(bis=20)
        self.assertIsNone(listen.budget_stand(self.con, ohne, T))
        self.assertEqual(listen.budget_export(self.con, ohne, T), {})

    def test_bedarf_ohne_die_eigene_liste(self):
        _, lid = self.lege_an()
        mit = listen.bedarf(self.con, self.k, T).get(ERZ, {}).get("zusatz", 0)
        ohne = listen.bedarf(self.con, self.k, T, ohne_liste=lid).get(ERZ, {}).get("zusatz", 0)
        self.assertEqual(mit - ohne, sum(z["menge"] + z["aus_lager"] for z in listen.zeilen(self.con, lid) if z["item"] == ERZ))

    def test_rest_neu_bei_steigendem_skill(self):
        erg, lid = self.lege_an(bis=60)
        erz = {z["item"]: z for z in listen.zeilen(self.con, lid)}[ERZ]
        self.kauf(ERZ, 5, 500)
        with self.con:
            charaktere.merke_beruf(self.con, self.c, "Alchemy", 20, 75, "test", T + 30)
        r = bl.rest_neu(self.con, self.k, self.markt, lid, T + 40)
        self.assertEqual((r["von"], r["bis"], r["fertig"]), (20, 60, False))
        neu = {z["item"]: z for z in listen.zeilen(self.con, lid)}
        rest = next(w for w in r["erg"]["wagen"] if w["item"] == ERZ)
        self.assertEqual(neu[ERZ]["menge"], 5 + rest["fehlt"])                    # Gekauftes bleibt der Zeile, dazu was jetzt fehlt
        self.assertLessEqual(neu[ERZ]["menge"] + neu[ERZ]["aus_lager"], erz["menge"] + erz["aus_lager"])
        self.assertEqual(listen.zuteilung(self.con, T + 40)[neu[ERZ]["id"]]["gekauft"], 5)
        v = listen.vorhaben(self.con, lid)
        self.assertEqual((v["von_neu"], v["rest"]), (20, r["erg"]["kosten"]["erwartet"]))
        with self.con:
            charaktere.merke_beruf(self.con, self.c, "Alchemy", 60, 75, "test", T + 50)
        self.assertTrue(bl.rest_neu(self.con, self.k, self.markt, lid, T + 60)["fertig"])
        with self.assertRaises(ValueError):
            bl.rest_neu(self.con, self.k, self.markt, self.wagen("ohne"), T)


class Seite(Basis):
    seite, pruefe, post = tls.Seiten.seite, tls.Seiten.pruefe, tls.Seiten.post

    def bc(self):
        return "%s|alchemy" % self.c

    def test_uebersicht_fuehrt_zur_vorlage(self):
        self.assertIn("Für Beruf leveln einkaufen", self.seite())
        html = self.seite("beruf")
        self.assertIn("<option value='%s'>Rob · Alchemie 1/75</option>" % self.bc(), html)
        self.assertIn("Welcher Charakter und welcher Beruf", html)

    def test_vorschau_und_anlegen(self):
        with lage(10 ** 7):
            html = self.seite("beruf", bc=self.bc(), zl="rang")
        for wort in ("Vorschau", "bis 300 (1 → 300)", "+100 (1 → 101)", "bis zum nächsten Lehrer-Rang (1 → 75) ✓", "Rückverkauf der Produkte (vorsichtig)",
                     "Mats kaufen (erwartet)", "Davon schon im Lager", "Rezepte kaufen/lernen", "Spanne gut … schlecht", "Schritte", "Liste anlegen",
                     "Verfügbar:"):
            self.assertIn(wort, html)
        with lage(3000, gold=5000, reserve=2000):
            html = self.seite("beruf", bc=self.bc(), zl="gold", gb="10g")
            self.assertIn("größer als dein verfügbares Gold", html)
            self.assertRegex(html, r"30s reichen etwa bis Skill \d+ \(Spanne \d+ bis \d+, je nach Glück\)")
            self.assertIn("wie viel Gold willst du ausgeben", self.seite("beruf", bc=self.bc(), zl="gold"))
            q = self.post("/profil_vorschau", bv="anlegen", bc=self.bc(), zl="gold", gb="10g", name="")
        lid = int(q["l"])
        self.assertIn("Budget 30s", q["m"])
        self.assertEqual(listen.vorhaben(self.con, lid)["budget"], 3000)
        html = self.seite(l=str(lid))
        for wort in ("Budget", "Ausgegeben", "Frei", "Vorschau war", "Rest neu rechnen", "Skill "):
            self.assertIn(wort, html)
        with self.con:
            charaktere.merke_beruf(self.con, self.c, "Alchemy", 10, 75, "test", T)
        q = self.post("/profil_vorschau", bv="rest", rest=str(lid))
        self.assertIn("Rest ab Skill 10 neu gerechnet", q["m"])
        self.assertIn("Rest zuletzt neu gerechnet", self.seite(l=str(lid)))

    def test_ohne_budget_klare_meldung(self):
        art, wert = ls.verarbeite(
            self.con, self.k, "/profil_vorschau", {k: [v] for k, v in dict(token="tok", bv="anlegen", bc=self.bc(), zl="gold").items()}, T, "tok")
        self.assertEqual(art, "seite")
        self.assertIn("Nicht gespeichert: Gold-Budget", wert)



class HandelOhneDeckel(Basis):
    def test_handel_grenze_ist_das_verfuegbare(self):
        empf = [dict(kennung="h", aktion="kaufen", topf="handel", einsatz=50000)]
        self.k.werte["investition"] = dict(self.k.werte["investition"], budget_kupfer=1000)      # alter fester Deckel zaehlt nicht mehr
        self.k.werte["budget"] = dict(self.k.werte.get("budget") or {}, eiserne_reserve_kupfer=20000)
        b = listen.budget(self.k, empf, 100000)
        self.assertEqual((b["reserve"], b["verfuegbar"], b["toepfe"]["handel"]["grenze"], b["toepfe"]["handel"]["ueber"]), (20000, 80000, 80000, False))
        self.assertIsNone(listen.budget(self.k, empf, None)["toepfe"]["handel"]["grenze"])     # ohne Goldstand keine Grenze


if __name__ == "__main__":
    unittest.main()
