"""Rezepte aller Berufe, Herstellen mit Zukauf, Eichung der Preisschaetzung (Plan 7.4, 16.2, Meilenstein 6)."""

import unittest

from handel import konfig as konfigm
from handel.auswertung import bilanz, lager, rechnen
from handel.fenster import analyseseiten, marktansicht, produktionseiten
from handel.sammler import preisdatei, rezeptdatei, syndicator, tsm
from tests import hilfe

T = hilfe.DL_2 + 300

# Probedatei im Aufbau der Rezeptdatei, die rezeptdatei.lies beim Nutzer liest. Kopf, Build, Namen und Nummern sind erfunden;
# nur der Aufbau der Zeilen (s, n, i, k, m, b, cost, c, rg, src) entspricht dem, was der Leser erwartet.
BUILD = "0.9.0.4711"
KOPF = '''local Probe = BeispielNS
local D = {}
D.build = "%s"
D.profs = {
    { slug = "mining", id = 9001, name = "Probe", top = 100 },
}
D.recipes = {
''' % BUILD
BEISPIEL = KOPF + '''    ["blacksmithing"] = {
        {s=900101,n="Probeaxt",i=900201,k={255,270,285,300},m="b",b=900301,rg={900401,20,900402,6,900403,10,900404,4,900405,4}},
        {s=900102,n="Probeschleifstein",i=900202,k={120,130,140,150},m="t",cost=2500,rg={900406,1}},
        {s=99,n="Ohne \\"Produkt\\"",k={1,1,1,1},m="t",rg={900406,1,900406,2}},
    },
    ["mining"] = {
        {s=900103,n="Probebarren",i=900207,k={200,200,200,200},m="t",cost=1500,rg={900408,1}},
        {s=3,n="Doppelte Ausbeute",i=900207,k={200,200,200,200},m="t",c=2,rg={900408,3},src={{"quest",nil,"x"}}},
    },
}
'''


def viele(n=120):
    return KOPF + '    ["mining"] = {\n' + "".join('        {s=%d,n="R%d",i=12359,k={1,1,1,1},m="t",rg={10620,1}},\n' % (1000 + i, i) for i in range(n)) + "    },\n}\n"


class LeserTest(unittest.TestCase):
    def test_zeilen(self):
        r, build = rezeptdatei.lies(BEISPIEL)
        self.assertEqual((len(r), build), (5, BUILD))
        je = {x["zauber"]: x for x in r}
        self.assertEqual(je[900101], dict(zauber=900101, beruf="blacksmithing", name="Probeaxt", produkt="i:900201", ausbeute=1, fertigkeit=255,
                                          gelb=270, gruen=285, grau=300, herkunft="unbekannt", rezept_item="i:900301", lernkosten=None, lern_hinweis=None,
                                          zutaten={"i:900401": 20, "i:900402": 6, "i:900403": 10, "i:900404": 4, "i:900405": 4}))
        self.assertEqual((je[900102]["herkunft"], je[900102]["lernkosten"]), ("lehrer", 2500))
        self.assertEqual((je[99]["produkt"], je[99]["name"], je[99]["zutaten"]), (None, 'Ohne "Produkt"', {"i:900406": 3}))      # gleiche Zutat zweimal: Summe
        self.assertEqual((je[3]["ausbeute"], je[3]["beruf"], je[3]["herkunft"]), (2, "mining", "lehrer"))
        self.assertEqual(rezeptdatei.lies("irgendwas\n{s=1,n=\"x\"}\n"), ([], None))                # ohne Berufsblock zaehlt nichts

    def test_echte_datei(self):
        try:
            pfad = konfigm.lade().rezeptdatei
        except konfigm.KonfigFehlt:
            self.skipTest("Keine einstellungen.toml (frischer Checkout)")
        if not pfad.exists():
            self.skipTest("Recipes.lua nicht vorhanden")
        r, build = rezeptdatei.lies(pfad.read_text(encoding="utf8"))
        self.assertGreaterEqual(len(r), 2000)
        self.assertTrue(build)
        self.assertEqual(len({x["zauber"] for x in r}), len(r))
        self.assertTrue(all(x["zutaten"] for x in r))
        self.assertEqual({x["zauber"]: x for x in r}[16153]["zutaten"], {"i:10620": 1})


class MitEchtenDatenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("rezepte")
        hilfe.einlesen(cls.con, cls.k, T)
        with cls.con:
            cls.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16153,'Mining','Smelt Thorium','i:12359',1,1)")
            cls.con.execute("INSERT INTO rezept_zutat VALUES (16153,'i:10620',1)")
            cls.con.execute("INSERT INTO rezept_kann VALUES (16153,'Rob',1)")
            cls.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (1252364,'Blacksmithing','Thorium Poleaxe','i:250615',1,1)")
            cls.con.executemany("INSERT INTO rezept_zutat VALUES (1252364,?,?)", [("i:12359", 20), ("i:251291", 6), ("i:249726", 10), ("i:12803", 4), ("i:8170", 4)])

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def test_einlesen_und_beziehungen(self):
        e = rezeptdatei.verarbeite(self.con, self.k, hilfe.gelesen(BEISPIEL.encode("utf8"), T), jetzt=T, pfad="r")
        self.assertEqual(e["ergebnis"], "abgewiesen")                                              # fuenf Rezepte: vermutlich anderer Aufbau
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM rezept_alle").fetchone()[0], 0)
        # Zauber 16153 steht in rezept_kann (setUpClass); der Name in der Probedatei ist erfunden.
        gross = viele().replace('    ["mining"] = {\n', '    ["mining"] = {\n        {s=16153,n="Probe Schmelzen",i=12359,k={1,1,1,1},m="t",rg={10620,1}},\n', 1)
        self.assertEqual(rezeptdatei.verarbeite(self.con, self.k, hilfe.gelesen(gross.encode("utf8"), T), jetzt=T, pfad="r")["ergebnis"], "ok")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM rezept_alle").fetchone()[0], 121)
        her, drin = rezeptdatei.beziehungen(self.con, "i:12359")                                    # Thorium Bar
        self.assertEqual(len(her), 121)
        self.assertEqual([(r["name"], r["kann"]) for r in her if r["zauber"] == 16153], [("Probe Schmelzen", True)])
        her, drin = rezeptdatei.beziehungen(self.con, "i:10620")                                    # Thorium Ore steckt in allen
        self.assertEqual((her, len(drin), drin[0]["menge"]), ([], 121, 1))
        # Eine neue Fassung ersetzt die alte; das erste Sehen bleibt.
        rezeptdatei.verarbeite(self.con, self.k, hilfe.gelesen(viele(110).encode("utf8"), T + 9), jetzt=T + 9, pfad="r")
        self.assertEqual(tuple(self.con.execute("SELECT COUNT(*), MIN(bekannt_seit), MAX(bekannt_seit) FROM rezept_alle").fetchone()), (110, T, T))
        html = marktansicht.seite_item(self.con, self.k, T, "tok", "", {"s": "i:10620"})
        self.assertIn("<h2>Rezepte</h2>", html)                                                   # seit D-1 Block "Rezepte" der Item-Seite
        self.assertIn("Steckt in 110 Rezepten", html)

    def test_herstellen_mit_zukauf_thorium_poleaxe(self):
        """Referenzfall aus Plan 7.4: Marge bei Zukauf = Netto des Produkts minus Kaufpreis aller Zutaten."""
        markt = lager.Markt(self.con, self.k)
        liste = {x["zauber"]: x for x in lager.herstellen_mit_zukauf(self.con, self.k, markt, T)}
        x = liste[1252364]
        prod = markt.zeile("i:250615")
        self.assertEqual(x["netto"], rechnen.erwartetes_netto(1, prod["N"] * 0.95, prod["vq"], prod["H"], 24)[0])
        self.assertEqual(x["kosten"], sum(t["preis"] * t["menge"] for t in x["teile"]))
        self.assertEqual(x["kosten"], sum((markt.zeile(i)["HE"] or markt.zeile(i)["min"]) * n for i, n in (("i:12359", 20), ("i:251291", 6), ("i:249726", 10), ("i:12803", 4), ("i:8170", 4))))
        self.assertEqual(x["marge"], x["netto"] - x["kosten"])
        self.assertEqual(x["erfuellt"], x["marge"] >= max(10000, x["kosten"] // 10) and prod["vq"] >= 0.25 and prod["vpt"] >= 1)
        self.assertEqual(liste[16153]["teile"][0]["weg"], "AH, Mindestpreis der Preisdatei")
        # Mit einer Pruefung am AH zaehlt deren billigster fremder Preis.
        with self.con:
            c = self.con.execute("INSERT INTO scan (item, zeit, quelle) VALUES ('i:10620', ?, 'hand')", (T,))
            self.con.executemany("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,?,?,?,?)", [(c.lastrowid, 0, 1, 5, 1), (c.lastrowid, 1, 1777, 40, 0)])
        erz = {x["zauber"]: x for x in lager.herstellen_mit_zukauf(self.con, self.k, markt, T + 60)}[16153]
        self.assertEqual((erz["kosten"], erz["teile"][0]["weg"]), (1777, "AH, geprüft"))
        html = produktionseiten.seite_produktion(self.con, self.k, T, "tok", "rezepte", {})
        self.assertIn("Mit gekauften Zutaten: nur Auskunft, keine Empfehlung", html)              # seit D-1 Produktion › Rezepte

    def test_eichung_an_echten_verkaeufen(self):
        markt = lager.Markt(self.con, self.k)
        zeilen, zus = bilanz.eichung(self.con, "PvP", markt)
        self.assertGreater(zus["items"], 50)
        axt = {z["item"]: z for z in zeilen}["i:250615"]                                            # Thorium Poleaxe: 16 Stueck fuer 246,94 g netto
        self.assertEqual((axt["stueck"], round(axt["erzielt"] * 16)), (16, 2469447))
        self.assertEqual(axt["schaetzung"], rechnen.netto_aus_brutto(int(markt.zeile("i:250615")["N"] * 0.95)))
        self.assertAlmostEqual(axt["abweichung"], axt["schaetzung"] / axt["erzielt"] - 1)
        self.assertTrue(all("::" not in z["item"] and z["stueck"] >= 5 for z in zeilen))
        self.assertLess(zus["gewichtet"], 0.10)                                                     # Abnahme M6: im Mittel hoechstens 10 %, nach Erloes gewichtet
        self.assertTrue(0.80 <= zus["faktor_unten"] <= zus["faktor_mitte"] <= zus["faktor_oben"] <= 1.15)
        html = analyseseiten.seite_analysen(self.con, self.k, T, "tok", "bilanz", {})
        self.assertIn("Wie gut trifft die Preisschätzung?", html)


if __name__ == "__main__":
    unittest.main()
