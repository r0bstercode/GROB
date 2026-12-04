"""Rechenkorrekturen K1 bis K5 (Plan 12, "Rechenkorrekturen und Investitionsdurchlauf"), je mit dem Fall, der vorher falsch war.

K1  Eine Charge, der eine Pflichtzutat fehlt, bekommt keinen Vorteil und steht hinter allen vollstaendig gerechneten.
K2  Menge mal Stueckpreisgrenze uebersteigt nie den Gesamteinsatz; der Gesamteinsatz geht bis ins Addon.
K3  Ein Orderbuch von vor dem juengsten Marktstand heisst "erneut pruefen" und ist nur noch eine Schaetzung.
K4  Der Einkauf nimmt die billigen Stueck vom AH und den Rest vom Haendler.
K5  Angebotspreis und eigener Median stehen nebeneinander; widersprechen sie sich, heisst das Urteil "Verkaufspreis pruefen".

Die Waren sind erfunden (Item-Nummern ab 900001) und stehen im echten Marktstand der Proben.
"""

import unittest

from handel import addon_export
from handel.auswertung import importbericht, marktdaten
from handel.fenster import handelnseiten, seiten
from handel.sammler import oeffentlich
from tests.test_oeffentlich import Basis, STAND


class Werkzeug(Basis):
    """Der Marktstand der Proben und Bausteine fuer erfundene Waren, Orderbuecher, Rezepte und eigene Verkaeufe. Ohne eigene Tests."""

    def setUp(self):
        super().setUp()
        self.lauf()
        self.m = marktdaten.markt(self.con, self.konfig)
        self.zaehler = 0

    # --- Bausteine ---------------------------------------------------------------------------------------------------

    def ware(self, item_id, name, min_=None, p10=None, median=None, menge=100, auktionen=10, H=0, mv=None, vpt=None, trend=0.0, tage=14):
        """Eine Ware in den Stammdaten; mit min_ auch im juengsten Marktstand, mit mv auch mit Kennzahlen des Anbieters."""
        with self.con:
            self.con.execute("INSERT INTO oeff_item (item_id, name, quality, class_id, sell_price, bekannt_seit) VALUES (?,?,?,?,?,?)", (item_id, name, "COMMON", 7, H, STAND))
            if min_ is not None:
                self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, median_unit, mean_unit, menge, auktionen, herkunft, bekannt_seit) "
                                 "VALUES (?,?,'h',?,?,?,?,?,?,?,'uebersicht',?)", (self.m["id"], item_id, STAND, min_, p10 or min_, median or min_, median or min_, menge, auktionen, STAND))
            if mv is not None:
                self.con.execute("INSERT INTO oeff_kennzahl (markt_id, item_id, zeit, market_value, historical_value, trend_pct, days_seen, sold_per_day, bekannt_seit) "
                                 "VALUES (?,?,?,?,?,?,?,?,?)", (self.m["id"], item_id, STAND, mv, mv, trend, tage, vpt, STAND))

    def orderbuch(self, item_id, stufen, quellzeit=STAND):
        with self.con:
            nr = self.con.execute("INSERT INTO oeff_buch (markt_id, item_id, quellzeit, bekannt_seit, auktionen, menge, menge_gespeichert, abgeschnitten) VALUES (?,?,?,?,?,?,?,0)",
                                  (self.m["id"], item_id, quellzeit, quellzeit, len(stufen), sum(n for _, n in stufen), sum(n for _, n in stufen))).lastrowid
            for preis, n in stufen:
                self.con.execute("INSERT INTO oeff_buch_zeile (buch_id, preis, menge, auktionen, kurz) VALUES (?,?,?,1,0)", (nr, preis, n))

    def rezept(self, zauber, name, produkt, zutaten):
        with self.con:
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (?,?,?,?,1,?)", (zauber, "Blacksmithing", name, "i:%d" % produkt, STAND))
            for item, menge in zutaten:
                self.con.execute("INSERT INTO rezept_alle_zutat (zauber, item, menge) VALUES (?,?,?)", (zauber, "i:%d" % item, menge))
        self.konfig.werte["quellen"]["start_rezepte"] = list(self.konfig.werte["quellen"]["start_rezepte"]) + [name]

    def verkauft(self, item_id, preise):
        with self.con:
            for preis in preise:
                self.zaehler += 1
                self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, doppel, quantity, bekannt_seit) "
                                 "VALUES ('t','verkauf',?,1,?,'Kunde','Rob',?,'Auction',0,1,?)", ("i:%d" % item_id, preis, STAND - 86400 + self.zaehler, STAND))

    def zeile(self, item_id):
        return marktdaten.uebersicht(self.con, self.m)[item_id]

    def geprueft(self):
        with self.con:
            self.con.execute("UPDATE oeff_markt SET geprueft=?", (self.jetzt,))


class Korrekturen(Werkzeug):
    # --- K4 ----------------------------------------------------------------------------------------------------------

    def test_k4_billige_stueck_vom_ah_rest_vom_haendler(self):
        self.ware(900001, "Testkohle", min_=500)
        self.orderbuch(900001, [(500, 1), (2000, 9)])
        k = marktdaten.einkauf(self.con, self.m, self.zeile(900001), 10, haendler=1000)
        self.assertEqual(k["kupfer"], 9500)                               # 1 x 5 s vom AH, 9 x 10 s vom Haendler; vorher 1,85 g
        self.assertEqual((k["art"], k["ah_stueck"], k["haendler_stueck"], k["rest"], k["grenzpreis"]), ("gemischt", 1, 9, 0, 500))
        self.assertIn("9 Stück beim Händler", k["text"])
        # der Haendler ist nie teurer als das billigste Angebot: alles vom Haendler
        self.assertEqual(marktdaten.einkauf(self.con, self.m, self.zeile(900001), 10, haendler=400)["kupfer"], 4000)
        # ohne Haendler bleibt es beim Orderbuch
        k = marktdaten.einkauf(self.con, self.m, self.zeile(900001), 10)
        self.assertEqual((k["kupfer"], k["art"], k["haendler_stueck"]), (18500, "orderbuch", 0))
        # das Orderbuch reicht nicht: Der Haendler fuellt auf, ohne ihn bleibt ein Rest
        self.assertEqual(marktdaten.einkauf(self.con, self.m, self.zeile(900001), 15)["rest"], 5)
        k = marktdaten.einkauf(self.con, self.m, self.zeile(900001), 15, haendler=3000)
        self.assertEqual((k["kupfer"], k["rest"], k["haendler_stueck"]), (500 + 9 * 2000 + 5 * 3000, 0, 5))

    # --- K3 ----------------------------------------------------------------------------------------------------------

    def test_k3_orderbuch_von_vor_dem_marktstand_ist_eine_schaetzung(self):
        self.ware(900002, "Testerz", min_=500, H=1000)
        self.orderbuch(900002, [(500, 30), (700, 30)], quellzeit=STAND - 3600)
        self.assertTrue(marktdaten.buch(self.con, self.m, 900002)["alt"])
        k = marktdaten.einkauf(self.con, self.m, self.zeile(900002), 40)
        self.assertTrue(k["alt"] and k["geschaetzt"])
        self.assertIn("erneut prüfen", k["text"])
        chance = [c for c in marktdaten.chancen(self.con, self.konfig, self.jetzt)[0] if c["item_id"] == 900002][0]
        self.assertEqual((chance["sicher"], chance["beleg"]["orderbuch"], chance["beleg"]["orderbuch_alt"]), (False, False, True))
        self.orderbuch(900002, [(500, 30), (700, 30)])                    # ein Orderbuch zum juengsten Marktstand: wieder belegt
        self.assertFalse(marktdaten.buch(self.con, self.m, 900002)["alt"])
        k = marktdaten.einkauf(self.con, self.m, self.zeile(900002), 40)
        self.assertFalse(k["alt"] or k["geschaetzt"])
        self.assertNotIn("erneut prüfen", k["text"])
        chance = [c for c in marktdaten.chancen(self.con, self.konfig, self.jetzt)[0] if c["item_id"] == 900002][0]
        self.assertEqual((chance["sicher"], chance["beleg"]["orderbuch"]), (True, True))

    def test_k3_chancen_holen_ihr_orderbuch_zu_jedem_marktstand(self):
        item = self.con.execute("SELECT item_id FROM oeff_warteschlange ORDER BY item_id").fetchone()[0]
        with self.con:                                                    # ein Eintrag von Rang 4, Orderbuch eine Stunde aelter als der Marktstand
            self.con.execute("UPDATE oeff_warteschlange SET prio=4, buch_zeit=? WHERE item_id=?", (STAND - 3600, item))
        self.assertEqual([z[0]["item_id"] for z in oeffentlich.faellige(self.con, self.m, STAND, self.jetzt)], [])      # sonst erst nach 20 Stunden
        eilig = oeffentlich.faellige(self.con, self.m, STAND, self.jetzt, eilig={item})
        self.assertEqual([(z[0]["item_id"], z[3]) for z in eilig], [(item, True)])

    # --- K2 ----------------------------------------------------------------------------------------------------------

    def test_k2_menge_mal_stueckpreis_bleibt_im_gesamteinsatz(self):
        limit = int(self.konfig["order"]["einsatz_ohne_eigene_verkaeufe"])
        # wie Blue Power Crystal: billig, gaengig, deutlich unter dem Marktwert. Vorher: 245 Stueck (Limit durch das 10. Perzentil geteilt).
        self.ware(900003, "Testkristall", min_=400, p10=407, median=620, menge=5000, auktionen=50, mv=620, vpt=5000.0)
        # unter Haendlerwert mit tiefem Orderbuch. Vorher: alle 1000 Stueck, 50 g Einsatz.
        self.ware(900004, "Testschrott", min_=500, H=1000, menge=1000)
        self.orderbuch(900004, [(500, 1000)])
        liste, _ = marktdaten.chancen(self.con, self.konfig, self.jetzt)
        je_item = {c["item_id"]: c for c in liste}
        self.assertIn(900003, je_item)
        self.assertIn(900004, je_item)
        for c in liste:                                                   # gilt fuer jede Chance, auch die aus den echten Proben
            self.assertGreater(c["menge"], 0, c["name"])
            self.assertLessEqual(c["gesamt"], limit, c["name"])
            self.assertLessEqual(c["menge"] * c["kaufgrenze"], max(limit, c["kaufgrenze"]), c["name"])
            self.assertLessEqual(c["einsatz"], c["gesamt"], c["name"])
        k = je_item[900003]
        self.assertEqual(k["menge"], limit // k["kaufgrenze"])
        self.assertLess(k["menge"], limit // 407)                         # weniger als die alte Rechnung
        self.assertIn("zusammen höchstens", k["handlung"])
        s = je_item[900004]
        self.assertEqual((s["menge"], s["einsatz"]), (limit // 999, (limit // 999) * 500))

    def test_k2_gesamteinsatz_steht_in_pruefliste_und_addon(self):
        self.ware(900004, "Testschrott", min_=500, H=1000, menge=1000)
        self.orderbuch(900004, [(500, 1000)])
        self.geprueft()
        zeile = [p for p in marktdaten.pruefliste(self.con, self.konfig, self.jetzt) if p["item_id"] == 900004][0]
        self.assertEqual(zeile["gesamt"], zeile["menge"] * zeile["grenze"])
        eintrag = [x for x in addon_export.pruefliste(self.con, self.konfig, self.jetzt) if x["item"] == 900004][0]
        self.assertEqual((eintrag["menge"], eintrag["bis"], eintrag["gesamt"]), (zeile["menge"], zeile["grenze"], zeile["gesamt"]))
        self.assertIn("gesamt = %d" % zeile["gesamt"], addon_export.als_lua(dict(schema=1, empfehlungen=[eintrag])))
        html = handelnseiten.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {})
        self.assertIn("zusammen höchstens", html)

    # --- K1 ----------------------------------------------------------------------------------------------------------

    def test_k1_unvollstaendige_charge_bekommt_keinen_vorteil(self):
        self.ware(900010, "Testhelm", min_=100000)
        self.ware(900011, "Testbarren", min_=2000)
        self.orderbuch(900011, [(2000, 50)])
        self.rezept(990001, "Testhelm", 900010, [(900011, 10)])           # vollstaendig: 10 Barren zu 20 s
        self.ware(900020, "Testkrone", min_=5000000)
        self.ware(900021, "Testdiamant")                                  # teure Zutat, heute nicht angeboten
        self.rezept(990002, "Testkrone", 900020, [(900011, 2), (900021, 2)])
        faelle = marktdaten.fall_schmied(self.con, self.konfig, self.jetzt, alle=True)
        self.assertEqual([f["rezept"] for f in faelle], ["Testhelm", "Testkrone"])       # vorher stand die Krone mit rund 475 g "Vorteil" vorn
        helm, krone = faelle
        self.assertEqual((helm["vollstaendig"], helm["auswahl"], helm["urteil"]), (True, True, "lohnt"))
        self.assertEqual(helm["vorteil"], helm["erloes"]["markt"] - 20000)
        self.assertEqual((krone["vollstaendig"], krone["vorteil"], krone["vorteil_markt"], krone["auswahl"], krone["urteil"]), (False, None, None, False, "unvollstaendig"))
        self.assertEqual(krone["fehlend"], ["2 × Testdiamant"])
        self.assertEqual(krone["zukauf"], 4000)                           # die Teilkosten bleiben sichtbar
        self.geprueft()
        d = importbericht.baue(self.con, self.konfig, self.jetzt)
        self.assertIn("es fehlen 2 × Testdiamant", importbericht.bericht_md(d))
        html = handelnseiten.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {})
        # seit D-1 steht der Vorteil in der Aufklappzeile der Tabelle "Herstellen gegen Rohverkauf"
        self.assertIn("mit dem heutigen Angebotspreis %s" % seiten.geld(helm["vorteil"]), html)
        self.assertIn("<span class='t-gelb'>prüfen</span>", html)                         # die Krone bekommt keinen Vorteil
        self.assertIn("es fehlen 2 × Testdiamant", html)

    # --- K5 ----------------------------------------------------------------------------------------------------------

    def test_k5_zwei_verkaufspreise_und_verkaufspreis_pruefen(self):
        self.ware(900030, "Testbeinlinge", min_=100000)
        self.ware(900031, "Testplatte", min_=6000)
        self.orderbuch(900031, [(6000, 50)])
        self.rezept(990003, "Testbeinlinge", 900030, [(900031, 10)])      # Zutaten 6 g, Angebot 10 g
        self.verkauft(900030, [55000, 55000])
        f = marktdaten.fall_schmied(self.con, self.konfig, self.jetzt, alle=True)[0]
        self.assertEqual((f["vorteil_eigen"], f["urteil"], f["auswahl"]), (None, "lohnt", True))       # zwei eigene Verkaeufe sind noch kein zweiter Preis
        self.verkauft(900030, [55000])                                    # der dritte: Der eigene Median liegt unter den Kosten
        f = marktdaten.fall_schmied(self.con, self.konfig, self.jetzt, alle=True)[0]
        self.assertGreater(f["vorteil_markt"], 0)
        self.assertEqual(f["vorteil_eigen"], 55000 - 60000)
        self.assertEqual((f["urteil"], f["auswahl"]), ("verkaufspreis_pruefen", False))
        # ein bescheidenes, aber widerspruchsfreies Rezept steht davor
        self.ware(900040, "Testgurt", min_=70000)
        self.rezept(990004, "Testgurt", 900040, [(900031, 10)])
        self.assertEqual([x["rezept"] for x in marktdaten.fall_schmied(self.con, self.konfig, self.jetzt, alle=True)], ["Testgurt", "Testbeinlinge"])
        self.geprueft()
        d = importbericht.baue(self.con, self.konfig, self.jetzt)
        md = importbericht.bericht_md(d)
        self.assertIn("Verkaufspreis prüfen: Die beiden Preise widersprechen sich", md)
        self.assertIn("mit dem heutigen Angebotspreis **%s** · mit dem Median deiner eigenen Verkäufe **%s**" % (
            marktdaten.rechnen_geld(f["vorteil_markt"]), marktdaten.rechnen_geld(f["vorteil_eigen"])), md)
        self.assertNotIn("{{", md)                                        # im Bericht steht die Herkunft ausgeschrieben
        self.assertIn("(Orderbuch, 1 Preisstufe, Stand ", md)
        html = handelnseiten.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {})
        self.assertIn("<details class='herkunft'>", html)                 # im Fenster ist sie aufklappbar
        self.assertNotIn("{{", html)
        self.assertNotRegex(seiten.ohne_skript(html), r"<script")

    def test_k5_herstellchancen_mit_eigenem_median(self):
        self.ware(900050, "Testtrank", min_=30000, p10=30000, vpt=10.0, mv=30000)
        self.ware(900051, "Testkraut", min_=1000, p10=1000)
        self.rezept(990005, "Testtrank", 900050, [(900051, 10)])
        self.verkauft(900050, [8000, 8000, 8000])
        x = [h for h in marktdaten.herstellchancen(self.con, self.konfig) if h["rezept"] == "Testtrank"][0]
        self.assertGreater(x["spanne"], 0)
        self.assertEqual((x["spanne_eigen"], x["pruefen"]), (8000 - 10000, True))


if __name__ == "__main__":
    unittest.main()
