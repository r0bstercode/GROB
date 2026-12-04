"""GROB "Ein Fenster": Abschnitt kaufliste (handel\\grobexport\\kaufliste.py). Zusammenfuehren je Item (Vorrat = Maximum, Wunsch und
Wette addiert, jeder Teil mit eigenem Limit und ok), Preisstufen und Kosten aus dem neuesten Orderbuch (nie die ganze Menge zum
billigsten Preis), eigener Scan gegen oeffentliches Orderbuch (das neuere gilt, Zeit bz), ohne Preis -> teil, Wunsch ueber dem Limit
-> warten, Budget und Lua-Ausgabe."""

import unittest

from handel import addon_export as ae, grobexport
from handel.auswertung import listen
from handel.grobexport import kaufliste as kl
from handel.sammler import oeffentlich
from tests import hilfe

T = 1796000000
ITEM = 13463


def teil(art, offen, limit, gruppe=None, l=None, rang=None):
    return dict(art=art, l=l, n="Liste %s" % l, zweck=None, offen=offen, limit=limit, gruppe=gruppe or ("max" if art == "vorrat" else "add"), rang=rang)


class Rechnung(unittest.TestCase):
    def test_drei_von_zehn_unter_dem_limit(self):
        stufen = [(100, 2), (150, 1), (200, 5), (300, 10)]
        self.assertEqual(kl.verteile(stufen, [(10, 150)]), (3, 2 * 100 + 150))
        z = kl.rechne_zeile(ITEM, "Dreamfoil", 1, [teil("vorrat", 10, 150, l=1)], stufen, 100, "markt", T)
        self.assertEqual((z["bedarf"], z["unter"], z["kosten"], z["limit"], z["preis"]), (10, 3, 350, 150, 100))
        self.assertNotEqual(z["kosten"], 10 * 100)                       # nie die ganze Menge zum billigsten Preis
        self.assertEqual(z["stufen"], [dict(p=100, m=2), dict(p=150, m=1), dict(p=200, m=5), dict(p=300, m=10)])

    def test_stufen_hoechstens_sechs_und_nur_bis_zum_bedarf(self):
        stufen = [(100 + i, 1) for i in range(20)]
        self.assertEqual(len(kl.anzeige_stufen(stufen, 50)), kl.MAX_STUFEN)
        self.assertEqual(kl.anzeige_stufen([(100, 5), (110, 5), (120, 5)], 6), [dict(p=100, m=5), dict(p=110, m=5)])

    def test_vorrat_maximum_wunsch_addiert_eigene_limits(self):
        stufen = [(1000, 500)]
        tt = [teil("vorrat", 20, 3000, l=1, rang=6), teil("vorrat", 15, 2500, l=3, rang=6), teil("wunsch", 100, 2000, l=5), teil("wunsch", 30, 1500, l=7)]
        z = kl.rechne_zeile(ITEM, "X", 1, tt, stufen, 1000)
        self.assertEqual(z["bedarf"], 20 + 100 + 30)                     # max(20, 15) + 100 + 30
        self.assertEqual(len(z["teile"]), 4)
        self.assertEqual({t["l"]: (t["offen"], t["limit"], t["ok"]) for t in z["teile"]},
                         {1: (20, 3000, True), 3: (15, 2500, True), 5: (100, 2000, True), 7: (30, 1500, True)})
        self.assertEqual([t["l"] for t in z["teile"]][:2], [1, 3])     # nach Rang, ohne Rang zuletzt
        self.assertEqual((z["unter"], z["kosten"], z["limit"]), (150, 150000, 3000))

    def test_nur_ein_limit_erfuellt(self):
        # Vorrat bis 4000 ok, Wunsch bis 3000 nicht: Limit der Zeile = Limit des ok-Teils, unter/kosten nur fuer den ok-Teil.
        z = kl.rechne_zeile(ITEM, "X", 1, [teil("vorrat", 5, 4000, l=1), teil("wunsch", 100, 3000, l=5)], [(3500, 200)], 3500)
        ok = {t["art"]: t["ok"] for t in z["teile"]}
        self.assertEqual(ok, dict(vorrat=True, wunsch=False))
        self.assertEqual((z["bedarf"], z["limit"], z["unter"], z["kosten"]), (105, 4000, 5, 17500))
        self.assertFalse(z["_nur_wunsch_ueber"])

    def test_kleines_limit_nimmt_zuerst_die_billigen_stufen(self):
        # Wunsch bis 1100 (10 Stueck), Vorrat bis 2000 (10 Stueck): beide bekommen, was ihr Limit erlaubt.
        z = kl.rechne_zeile(ITEM, "X", 1, [teil("vorrat", 10, 2000, l=1), teil("wunsch", 10, 1100, l=5)], [(1000, 10), (1500, 10), (2500, 10)], 1000)
        self.assertEqual((z["unter"], z["kosten"]), (20, 10 * 1000 + 10 * 1500))

    def test_wunsch_ohne_limit_ist_nicht_ok(self):
        z = kl.rechne_zeile(ITEM, "X", 1, [teil("wunsch", 4, None, l=5)], [(100, 9)], 100)
        self.assertFalse(z["teile"][0]["ok"])
        self.assertTrue(z["_nur_wunsch_ueber"])
        self.assertEqual(z["unter"], 0)

    def test_ohne_orderbuch_keine_kosten(self):
        z = kl.rechne_zeile(ITEM, "X", 1, [teil("vorrat", 4, 500, l=1)], [], 400)
        self.assertNotIn("kosten", z)
        self.assertNotIn("unter", z)
        self.assertIsNone(kl.rechne_zeile(ITEM, "X", 1, [teil("vorrat", 0, 500, l=1)], [], 400))


class MitDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("kaufliste")
        q = self.k["quellen"]
        with self.con:
            self.mid = self.con.execute("INSERT INTO oeff_markt (anbieter, schluessel, kennung, name, geprueft, bekannt_seit) VALUES (?,?,?,?,?,?)",
                                        (oeffentlich.ANBIETER, "x", "%s-%d-%d" % (q["region"], q["ruleset"], q["haus"]), "Test", T, T)).lastrowid
        self.m = dict(id=self.mid)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def buch(self, item, zeit, stufen):
        with self.con:
            nr = self.con.execute("INSERT INTO oeff_buch (markt_id, item_id, quellzeit, bekannt_seit, auktionen, menge, menge_gespeichert, abgeschnitten) "
                                  "VALUES (?,?,?,?,?,?,?,0)", (self.mid, item, zeit, zeit, len(stufen), sum(n for _, n in stufen), sum(n for _, n in stufen))).lastrowid
            for p, n in stufen:
                self.con.execute("INSERT INTO oeff_buch_zeile (buch_id, preis, menge, auktionen, kurz) VALUES (?,?,?,1,0)", (nr, p, n))

    def scan(self, item, zeit, zeilen):
        with self.con:
            sid = self.con.execute("INSERT INTO scan (item, zeit, quelle, bekannt_seit) VALUES (?,?,?,?)", ("i:%d" % item, zeit, "addon", zeit)).lastrowid
            for i, (p, n, eigene) in enumerate(zeilen):
                self.con.execute("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,?,?,?,?)", (sid, i, p, n, eigene))

    def test_neueres_orderbuch_gilt_und_traegt_seine_zeit(self):
        self.buch(ITEM, T - 6 * 3600, [(500, 3), (600, 4)])
        self.scan(ITEM, T - 9 * 3600, [(400, 9, 0)])                   # alter Scan: das oeffentliche Buch ist neuer
        self.assertEqual(kl.orderbuch(self.con, self.m, "i:%d" % ITEM), ([(500, 3), (600, 4)], "markt", T - 6 * 3600))
        self.scan(ITEM, T - 60, [(450, 2, 1), (480, 5, 0), (480, 1, 0)])  # neuer Scan: eigene Auktionen zaehlen nicht, gleiche Preise zusammen
        self.assertEqual(kl.orderbuch(self.con, self.m, "i:%d" % ITEM), ([(480, 6)], "scan", T - 60))
        self.assertEqual(kl.orderbuch(self.con, None, "i:999"), ([], None, None))

    def wunsch(self, item, menge, zielpreis):
        l = listen.lege_liste_an(self.con, "wunsch", "Rohstoffe", T, zweck="wette")
        listen.setze_zeile(self.con, l, "i:%d" % item, T, menge=menge, zielpreis=zielpreis)
        return l

    def test_wunsch_ueber_dem_limit_wartet_und_ohne_preis_ist_teilsumme(self):
        l = self.wunsch(ITEM, 50, 1900)
        self.buch(ITEM, T - 60, [(2057, 80)])
        self.wunsch(8846, 10, 7000)
        self.buch(8846, T - 60, [(4398, 3), (5000, 20)])
        engine = dict(empfehlungen=[dict(aktion="kaufen", item="i:9999", name="Ohne Preis", menge=3, grenze=100, topf="handel", zweck="handel",
                                         quelle="engine", rang=80, kennung="kaufen|i:9999|x", bezahlbar=False, kurz="Engine, Wette")],
                      budget=dict(verfuegbar=900000, reserve=500000, zurueckgestellt=[dict(kennung="kaufen|i:9999|x", fehlt=250)]))
        k = kl.baue(self.con, self.k, T, engine=engine, zettel=dict(posten=[]))
        warten = {z["item"]: z for z in k["warten"]}
        zeilen = {z["item"]: z for z in k["zeilen"]}
        w = warten[ITEM]
        self.assertEqual((w["bedarf"], w["preis"], w["limit"], w["unter"], w["kosten"], w["warum"]), (50, 2057, 1900, 0, 0, "wartet: Preis über Limit"))
        self.assertEqual(w["teile"], [dict(art="wunsch", l=l, n="Rohstoffe", zweck="wette", offen=50, limit=1900, ok=False)])
        g = zeilen[8846]
        self.assertEqual((g["bedarf"], g["unter"], g["kosten"], g["bq"], g["bz"]), (10, 10, 3 * 4398 + 7 * 5000, "markt", T - 60))
        o = zeilen[9999]
        self.assertEqual((o["bez"], o["kid"], o["rang"], o["teile"][0]["art"]), (False, "kaufen|i:9999|x", 80, "wette"))
        self.assertEqual(o["zgrund"], "Kauf würde eiserne Reserve anbrechen (Rang 80, fehlt 2s 50c)")     # S21, Reserve 50 g
        self.assertNotIn("kosten", o)
        self.assertEqual((k["summe"], k["teil"], k["gold"], k["reserve"], k["stand"]), (g["kosten"], True, 900000, 500000, T))
        self.assertNotIn(ITEM, zeilen)
        ae._lua(k)                                                      # laesst sich als Lua schreiben

    def test_vorrat_und_wunsch_auf_einem_item_eine_zeile(self):
        l = self.wunsch(ITEM, 100, 3000)
        self.buch(ITEM, T - 60, [(3500, 200)])
        zettel = dict(posten=[dict(schluessel="i:%d" % ITEM, name="Dreamfoil", qualitaet=1, menge=5, grenze=4000, kurz="Mindestbestand")])
        engine = dict(empfehlungen=[dict(aktion="kaufen", item="i:%d" % ITEM, name="Dreamfoil", menge=5, grenze=4000, topf="versorgung", zweck="versorgung",
                                         quelle="versorgung", rang=3, kennung="kaufen|i:%d|t" % ITEM, bezahlbar=True, kurz="Mindestbestand")])
        k = kl.baue(self.con, self.k, T, engine=engine, zettel=zettel)
        self.assertEqual(len(k["zeilen"]), 1)
        z = k["zeilen"][0]
        self.assertEqual((z["bedarf"], z["limit"], z["unter"], z["kosten"], z["rang"], z["bez"]), (105, 4000, 5, 17500, 3, True))
        self.assertEqual([(t["art"], t["offen"], t["limit"], t["ok"]) for t in z["teile"]], [("vorrat", 5, 4000, True), ("wunsch", 100, 3000, False)])
        self.assertEqual(z["teile"][1]["l"], l)
        self.assertNotIn("warten", k)

    def test_hoechstens_120_zeilen(self):
        engine = dict(empfehlungen=[dict(aktion="kaufen", item="i:%d" % (1000 + i), name="I%d" % i, menge=1, grenze=10, topf="handel", zweck="handel",
                                         quelle="engine", rang=i, kennung="k%d" % i) for i in range(150)])
        k = kl.baue(self.con, self.k, T, engine=engine, zettel={})
        self.assertEqual(len(k["zeilen"]), kl.MAX_ZEILEN)
        self.assertEqual([z["rang"] for z in k["zeilen"]][:3], [0, 1, 2])


class ZettelAusEngine(unittest.TestCase):
    def test_menge_vor_dem_zusammenlegen(self):
        gewinner = dict(aktion="kaufen", quelle="versorgung", item="i:1", name="A", menge=100, grenze=50, kurz="Mindestbestand",
                        warum=["Bestand 0.", "Zusammengelegt mit kaufen|i:1|w (versorgung): Menge von 5 auf 100."])
        verlierer = dict(aktion="kaufen", quelle="versorgung", item="i:2", name="B", menge=7, grenze=60)
        ersetzt = dict(aktion="kaufen", quelle="versorgung", item="i:3", name="C", menge=9, grenze=70)
        engine = dict(empfehlungen=[gewinner, dict(aktion="kaufen", quelle="listen", item="i:2", menge=30)], verdraengt=[verlierer, ersetzt])
        p = {x["schluessel"]: (x["menge"], x["grenze"]) for x in kl.zettel_aus_engine(engine)["posten"]}
        self.assertEqual(p, {"i:1": (5, 50), "i:2": (7, 60)})          # i:3 hat die Engine anders entschieden


class Anmeldung(unittest.TestCase):
    def test_abschnitt_steht_immer_da(self):
        con, k, ordner = hilfe.neue_db("kaufliste_leer")
        try:
            a = kl.abschnitte(con, k, T, dict(markt=None))
        finally:
            hilfe.raeume_auf(con, ordner)
        self.assertEqual((a["kaufliste"]["stand"], a["kaufliste"]["summe"]), (T, 0))
        self.assertNotIn("zeilen", a["kaufliste"])

    def test_modul_und_budget(self):
        self.assertIn("kaufliste", grobexport.MODULE)
        self.assertEqual(grobexport.budgets()["kaufliste"], kl.BUDGET["kaufliste"])
        self.assertEqual(ae.ABSCHNITT_BUDGET["kaufliste"], kl.BUDGET["kaufliste"])


if __name__ == "__main__":
    unittest.main()
