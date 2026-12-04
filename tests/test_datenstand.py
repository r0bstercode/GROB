"""Datenstand je Funktion (VT7f): Zustaende auf leerer und gefuellter Testdatenbank, Uebersicht mit dem einen Tipp,
Zustand und Rang von Empfehlungen (Abschnitt 10 Punkt 6)."""

import unittest

from handel.auswertung import datenstand as ds, marktquelle as mq
from tests import hilfe
from tests.test_marktquelle import T0, TAG, fuelle_tsm, kennzahl, oeff_markt, oeff_punkt, oeff_stand

BESTAND_TEIL = """CREATE TABLE IF NOT EXISTS bestand_teil (quelle TEXT NOT NULL, charakter TEXT NOT NULL, ort TEXT NOT NULL, zeit INTEGER NOT NULL,
  plaetze INTEGER NOT NULL, bekannt_seit INTEGER NOT NULL, PRIMARY KEY (quelle, charakter, ort)) WITHOUT ROWID"""


class Leer(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("datenstand_leer")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_alles_noch_nicht(self):
        d = ds.datenstand(self.con, self.k, jetzt=T0)
        self.assertEqual([n for n, _ in ds.FUNKTIONEN], list(d))
        for name, x in d.items():
            self.assertEqual(x["zustand"], ds.NOCH_NICHT, name)
            self.assertTrue(x["grund"], name)
            self.assertNotIn("Error", x["grund"], name)           # keine Ausnahme versteckt
        u = ds.uebersicht(self.con, self.k, jetzt=T0)
        self.assertEqual(u["zaehler"][ds.NOCH_NICHT], len(ds.FUNKTIONEN))
        self.assertEqual(u["tipp"]["funktion"], "preise")          # ohne Preise bringt nichts mehr
        self.assertIn("noch nicht da", u["satz"])

    def test_fehlende_tabellen_stoeren_nicht(self):
        self.con.execute("DROP TABLE scan_zeile")
        self.con.execute("DROP TABLE scan")
        self.con.execute("DROP TABLE runde")
        d = ds.datenstand(self.con, self.k, jetzt=T0)
        self.assertEqual(d["preise"]["zustand"], ds.NOCH_NICHT)
        self.assertEqual(d["gold_je_stunde"]["zustand"], ds.NOCH_NICHT)


class Gefuellt(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("datenstand_voll")
        c = self.con
        with c:
            c.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (100, 'i:100')")
            fuelle_tsm(c, T0 - 1800)
            mid = oeff_markt(c, self.k)
            for d in (3, 0):
                oeff_stand(c, mid, T0 - d * TAG - 600)
                oeff_punkt(c, mid, 100, T0 - d * TAG - 600, 8800)
            kennzahl(c, mid, 100, T0 - 600, 10500, 12100, 33.0)
            for name in ("Tom Eiche", "Tom Eichenlaub"):
                c.execute("INSERT INTO charakter (schluessel, name, quelle, bekannt_seit) VALUES (?, ?, 'eigen', ?)", (name + "-PvP", name, T0))
            c.execute(BESTAND_TEIL)
            for ch, ort in (("Tom Eiche-PvP", "tasche"), ("Tom Eiche-PvP", "bank"), ("Tom Eiche-PvP", "post"), ("Tom Eichenlaub-PvP", "tasche"), ("Tom Eichenlaub-PvP", "post")):
                c.execute("INSERT INTO bestand_teil VALUES ('eigen', ?, ?, ?, 0, ?)", (ch, ort, T0, T0))
            c.execute("INSERT INTO charakter_beruf (charakter, beruf, rang, quelle, zeit) VALUES ('Tom Eiche-PvP', 'Cooking', 300, 'eigen', ?)", (T0,))
            c.execute("INSERT INTO charakter_beruf (charakter, beruf, rang, quelle, zeit) VALUES ('Tom Eiche-PvP', 'Fishing', 300, 'eigen', ?)", (T0,))
            c.execute("INSERT INTO charakter_beruf (charakter, beruf, rang, quelle, zeit) VALUES ('Tom Eichenlaub-PvP', 'First Aid', 40, 'eigen', ?)", (T0,))
            c.execute("INSERT INTO rezept (zauber, beruf, name, bekannt_seit) VALUES (1, 'Cooking', 'Brot', ?)", (T0,))
            c.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (1, 'Tom Eiche-PvP', ?)", (T0,))
            for i in range(12):                    # zwei Items mit je sechs eigenen Verkaeufen
                c.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                          "VALUES ('PvP','verkauf',?,1,900,'x','Rob',?, 'Auction', 1, ?)", ("i:%d" % (100 + i % 2), T0 - 20 * TAG + i, T0))

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_mit_tsm(self):
        d = ds.datenstand(self.con, self.k, jetzt=T0)
        self.assertEqual(d["preise"]["zustand"], ds.VOLL)
        self.assertEqual(d["preisverlauf"]["zustand"], ds.VOLL)
        self.assertEqual(d["verkaufschance"]["zustand"], ds.VOLL)
        self.assertEqual(d["buchhaltung"]["zustand"], ds.VOLL)
        q = d["eigene_quote"]
        self.assertEqual((q["zustand"], q["fortschritt"]["wert"]), (ds.EINGESCHRAENKT, 2))
        b = d["bestaende"]
        self.assertEqual((b["zustand"], b["fortschritt"]["wert"], b["fortschritt"]["ziel"]), (ds.EINGESCHRAENKT, 5, 6))
        self.assertEqual(b["tipp"], "Die Bank von Tom Eichenlaub einmal öffnen.")
        r = d["rezepte"]
        self.assertEqual((r["zustand"], r["fortschritt"]["wert"], r["fortschritt"]["ziel"]), (ds.EINGESCHRAENKT, 1, 2))   # Angeln zaehlt nicht
        self.assertIn("First Aid", r["grund"])
        self.assertEqual(d["gold_je_stunde"]["zustand"], ds.NOCH_NICHT)
        self.assertIn("3 Runden", d["gold_je_stunde"]["grund"])
        u = ds.uebersicht(self.con, self.k, jetzt=T0)
        self.assertEqual(u["tipp"]["funktion"], "bestaende")

    def test_ohne_tsm_verkaufschance_geschaetzt(self):
        d = ds.datenstand(self.con, self.k, jetzt=T0, ohne_tsm=True)
        self.assertEqual(d["preise"]["zustand"], ds.VOLL)                    # Preise gibt es auch ohne TSM
        v = d["verkaufschance"]
        self.assertEqual(v["zustand"], ds.EINGESCHRAENKT)
        self.assertIn("TSM fehlt", v["grund"])
        p = d["preisverlauf"]
        self.assertEqual((p["zustand"], p["fortschritt"]["wert"]), (ds.EINGESCHRAENKT, 3))
        self.assertIn("3 von 14 Tagen", p["grund"])
        u = ds.uebersicht(self.con, self.k, jetzt=T0, ohne_tsm=True)
        self.assertEqual(u["tipp"]["funktion"], "verkaufschance")
        self.assertIn("TSM", u["tipp"]["text"])

    def test_alte_preise_eingeschraenkt(self):
        d = ds.datenstand(self.con, self.k, jetzt=T0 + 2 * TAG)
        self.assertEqual(d["preise"]["zustand"], ds.EINGESCHRAENKT)
        self.assertIn("alt", d["preise"]["grund"])


class Empfehlungen(unittest.TestCase):
    def test_zustand_aus_werten(self):
        g = lambda w: mq.Wert(w, "tsm", "gemessen", T0)
        voll = dict(min=g(1), N=g(2), vpt=g(3), vq=g(0.3))
        self.assertEqual(ds.zustand_aus_werten(voll), (ds.VOLL, None))
        geschaetzt = dict(voll, vpt=mq.Wert(3, "oeffentlich", "geschaetzt", T0, "Verkaufszahl geschätzt aus Angeboten: " + mq.GRUND_TSM_FEHLT))
        z, grund = ds.zustand_aus_werten(geschaetzt)
        self.assertEqual(z, ds.EINGESCHRAENKT)
        self.assertIn("TSM fehlt", grund)
        self.assertEqual(ds.zustand_aus_werten(dict(min=mq.FEHLT("kein Preis bekannt")))[0], ds.NOCH_NICHT)

    def test_eingeschraenkte_nicht_ueber_gleichwertige_volle(self):
        e = [dict(n="a", w=105, z=ds.EINGESCHRAENKT), dict(n="b", w=100, z=ds.VOLL), dict(n="c", w=96, z=ds.VOLL),
             dict(n="d", w=200, z=ds.EINGESCHRAENKT), dict(n="e", w=50, z=ds.VOLL)]
        aus = [x["n"] for x in ds.sortiere(e, wert=lambda x: x["w"], zustand=lambda x: x["z"])]
        self.assertEqual(aus, ["d", "b", "c", "a", "e"])      # d deutlich besser: bleibt vorn; a bleibt sichtbar


if __name__ == "__main__":
    unittest.main()
