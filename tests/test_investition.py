"""Investitionsdurchlauf (Plan 12, Stufe 2): mit festem Budget und leerem Inventar von der Kasse bis zum noetigen Verkaufspreis.

Die Waren sind erfunden und stehen im echten Marktstand der Proben. Fleisch gibt es am AH in zwei Preisstufen (40 Stueck zu 5 s,
danach 8 s), Gewuerz nur beim Haendler (1 s).
"""

import unittest
from unittest import mock

from handel import konfig as konfigm
from handel.auswertung import importbericht, investition, marktdaten
from handel.fenster import handelnseiten, seiten
from handel.sammler import oeffentlich
from tests import hilfe
from tests.test_oeffentlich import STAND
from tests.test_rechenkorrekturen import Werkzeug

FLEISCH, GEWUERZ, BRATEN, SPIESS, SUPPE = 900101, 900102, 900110, 900120, 900130


class Durchlauf(Werkzeug):
    def setUp(self):
        super().setUp()
        self.ware(FLEISCH, "Testfleisch", min_=500, menge=1040)
        self.orderbuch(FLEISCH, [(500, 40), (800, 1000)])
        self.ware(GEWUERZ, "Testgewuerz")
        with self.con:
            self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?,?)", (GEWUERZ, "i:%d" % GEWUERZ))
            self.con.execute("INSERT INTO item (item_nr, name, vendor_buy, erste_sichtung, letzte_sichtung) VALUES (?,?,?,?,?)", (GEWUERZ, "Testgewuerz", 100, STAND, STAND))
        self.konfig.werte["investition"].update(rezepte=[])
        g = mock.patch("handel.auswertung.reserve.gold_kupfer", return_value=30000)            # verfuegbar 3 g (S20/S21: Gold aller Charaktere minus Reserve 0)
        g.start()
        self.addCleanup(g.stop)

    def kochen(self, zauber, name, produkt, zutaten):
        self.rezept(zauber, name, produkt, zutaten)
        self.konfig.werte["investition"]["rezepte"].append(name)

    def lauf_inv(self, **kw):
        return investition.durchlauf(self.con, self.konfig, self.jetzt, **kw)

    def test_von_der_kasse_bis_zum_mindestpreis(self):
        self.ware(BRATEN, "Testbraten", min_=3000, menge=1000, vpt=500.0, mv=3000)
        self.kochen(990101, "Testbraten", BRATEN, [(FLEISCH, 2), (GEWUERZ, 1)])
        d = self.lauf_inv()
        x = d["rezepte"][0]
        # 24 Herstellungen: 40 Fleisch zu 5 s, 8 zu 8 s, 24 Gewuerz zu 1 s = 2,88 g. Die 25. kaeme auf 3,05 g und passt nicht in 3 g.
        self.assertEqual((x["n"], x["stueck"], x["kosten"], x["begrenzt_durch"]), (24, 24, 28800, "budget"))
        self.assertEqual((x["einstand"], x["mindestpreis"]), (1200, 1263))                   # 12 s 63 c minus 5 % Provision (63 c) = 12 s
        self.assertEqual(x["ueberschuss_markt"], 2999 * 24 - (2999 * 24 * 5) // 100 - 28800)
        self.assertEqual((x["urteil"], x["status"], x["auswahl"]), ("lohnt", "gewaehlt", True))
        self.assertEqual((d["gebunden"], d["frei"]), (28800, 1200))
        fleisch, gewuerz = x["teile"]
        self.assertEqual((fleisch["ah_stueck"], fleisch["haendler_stueck"], fleisch["kupfer"], fleisch["grenzpreis"]), (48, 0, 26400, 800))
        self.assertEqual((gewuerz["ah_stueck"], gewuerz["haendler_stueck"], gewuerz["kupfer"]), (0, 24, 2400))
        # Pruefzeilen: nur was vom AH kommt, mit Gesamteinsatz; dazu der Verkaufspreis des Produkts
        self.assertEqual([(p["item_id"], p["menge"], p["grenze"], p["gesamt"]) for p in d["pruefzeilen"]], [(FLEISCH, 48, 800, 38400), (BRATEN, 24, None, None)])
        self.assertIn("mindestens 12s 63c", d["pruefzeilen"][1]["hinweis"])
        self.assertEqual(marktdaten.pruefliste(self.con, self.konfig, self.jetzt)[:2], d["pruefzeilen"])       # sie stehen vorn in der Pruefliste
        self.assertIn("mindestens 12s 63c je Stück", x["satz"])
        self.assertEqual(x["verlust_hoechstens"], 28800)                  # der Haendler zahlt fuer das Produkt nichts

    def test_mindestpreis_deckt_die_provision(self):
        for einstand in (1, 19, 20, 100, 1200, 1401, 99999):
            p = investition.mindestpreis(einstand)
            self.assertGreaterEqual(p - (p * 5) // 100, einstand)
            self.assertLess((p - 1) - ((p - 1) * 5) // 100, einstand)

    def test_was_nicht_aufgeht_bekommt_kein_budget(self):
        self.ware(SUPPE, "Testsuppe", min_=1000, menge=1000, vpt=500.0, mv=1000)
        self.kochen(990103, "Testsuppe", SUPPE, [(FLEISCH, 2), (GEWUERZ, 1)])             # ein Stueck kostet 11 s, das Angebot steht bei 10 s
        d = self.lauf_inv()
        x = d["rezepte"][0]
        self.assertEqual((x["urteil"], x["status"], x["auswahl"]), ("lohnt_nicht", "nicht_gewaehlt", False))
        self.assertLess(x["ueberschuss_markt"], 0)
        self.assertEqual((d["gebunden"], d["frei"], d["pruefzeilen"]), (0, 30000, []))
        self.assertRegex(x["satz"], r"Verkaufspreis um \d+ % steigt oder die Zutaten um \d+ % billiger")

    def test_zwei_rezepte_teilen_budget_und_preisstufen(self):
        self.ware(BRATEN, "Testbraten", min_=3000, menge=100, vpt=500.0, mv=3000)          # nur 100 gelistet: vorsichtig hoechstens 10 Stueck
        self.kochen(990101, "Testbraten", BRATEN, [(FLEISCH, 2), (GEWUERZ, 1)])
        self.ware(SPIESS, "Testspiess", min_=2500, menge=1000, vpt=500.0, mv=2500)
        self.kochen(990102, "Testspiess", SPIESS, [(FLEISCH, 2)])
        allein = self.lauf_inv(rezepte=["Testspiess"])["rezepte"][0]
        self.assertEqual((allein["n"], allein["kosten"]), (26, 29600))                     # fuer sich: 40 Fleisch zu 5 s, 12 zu 8 s
        d = self.lauf_inv()
        braten, spiess = d["rezepte"]
        self.assertEqual((braten["rezept"], braten["n"], braten["kosten"], braten["begrenzt_durch"]), ("Testbraten", 10, 11000, "absatz"))
        # der Spiess bekommt, was uebrig ist: 1,9 g, und vom billigen Fleisch nur noch 20 Stueck
        self.assertEqual((spiess["rezept"], spiess["status"], spiess["n"], spiess["kosten"], spiess["budget"]), ("Testspiess", "gewaehlt", 15, 18000, 19000))
        self.assertEqual(spiess["teile"][0]["kupfer"], 20 * 500 + 10 * 800)
        self.assertEqual((d["gebunden"], d["frei"]), (29000, 1000))
        self.assertLessEqual(sum(p["gesamt"] or 0 for p in d["pruefzeilen"] if p["item_id"] == FLEISCH) and d["gebunden"], d["budget"])
        # ist das Budget nach dem ersten vergeben, wartet der zweite
        d = self.lauf_inv(budget=11500)
        self.assertEqual([(x["rezept"], x["status"]) for x in d["rezepte"]], [("Testbraten", "gewaehlt"), ("Testspiess", "wartet")])

    def test_unvollstaendig_und_unbekannt(self):
        self.ware(900140, "Testtrueffel")                                 # nicht angeboten, kein Haendler
        self.ware(BRATEN, "Testbraten", min_=3000, menge=1000, vpt=500.0)
        self.kochen(990104, "Testbraten", BRATEN, [(FLEISCH, 2), (900140, 1)])
        self.konfig.werte["investition"]["rezepte"].append("Gibt es nicht")
        d = self.lauf_inv()
        je = {x["rezept"]: x for x in d["rezepte"]}
        self.assertEqual((je["Testbraten"]["urteil"], je["Testbraten"]["fehlend"], je["Testbraten"]["n"]), ("unvollstaendig", ["1 × Testtrueffel"], 0))
        self.assertEqual(je["Gibt es nicht"]["urteil"], "unbekannt")
        self.assertEqual(d["pruefzeilen"], [])
        self.assertIsNone(self.lauf_inv(rezepte=[]))

    def test_freitage_werden_gezaehlt(self):
        self.ware(BRATEN, "Testbraten", min_=3000)
        self.assertEqual(investition.beobachtete_tage(self.con, self.m, BRATEN), (1, 0))   # der Marktstand der Proben ist ein Sonntag
        with self.con:
            for tage in (2, 9):                                           # Freitag, 27.11. und 20.11.2026
                self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, herkunft, bekannt_seit) VALUES (?,?,'h',?,3000,'historie',?)",
                                 (self.m["id"], BRATEN, STAND - tage * 86400, STAND))
        self.assertEqual(investition.beobachtete_tage(self.con, self.m, BRATEN), (3, 2))

    def test_seite_bericht_und_sammler(self):
        self.ware(BRATEN, "Testbraten", min_=3000, menge=1000, vpt=500.0, mv=3000)
        self.kochen(990101, "Testbraten", BRATEN, [(FLEISCH, 2), (GEWUERZ, 1)])
        self.ware(SUPPE, "Testsuppe", min_=1000, menge=1000, vpt=500.0, mv=1000)
        self.kochen(990103, "Testsuppe", SUPPE, [(FLEISCH, 2), (GEWUERZ, 1)])
        html = handelnseiten.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {})
        self.assertIn("Investitionsdurchlauf", html)                                      # seit D-1 Tabelle in Handeln › Chancen
        self.assertIn("Verfügbar 3g 00s", html)
        self.assertLess(html.index("Testbraten"), html.index("Testsuppe"))               # was aufgeht, steht vorn
        self.assertIn("<span class='t-gruen'>lohnt</span>", html)                         # seit D-1 statt grüner Karte
        self.assertIn("<span class='leise'>lohnt nicht</span>", html)
        self.assertIn("3g 96s", html)                                                     # Überschuss des Bratens
        self.assertIn("24 beim Händler", html)
        self.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
        self.assertNotRegex(seiten.ohne_skript(html), r"<script")
        d = importbericht.baue(self.con, self.konfig, self.jetzt)
        md = importbericht.bericht_md(d)
        self.assertIn("## Investitionsdurchlauf: 3g 00s Budget", md)
        self.assertLess(md.index("## Investitionsdurchlauf"), md.index("## Fall 1"))
        importbericht.schreibe(self.con, self.konfig, self.jetzt)                         # auch als JSON darstellbar
        # der Sammler holt Produkt und Zutaten mit Rang 1
        liste, fehlt = oeffentlich.kandidaten(self.con, self.konfig)
        self.assertEqual((liste[BRATEN][0], liste[FLEISCH][0], liste[GEWUERZ][0]), (1, 1, 1))

    def test_einstellungen(self):
        text = hilfe.grund_text() + "[investition]\n"
        k = konfigm.aus_text(text + "budget_kupfer = 300000\nrezepte = ['Savory Stag Sliders']\n")
        self.assertEqual((k["investition"]["budget_kupfer"], k["investition"]["rezepte"]), (300000, ["Savory Stag Sliders"]))
        self.assertEqual(konfigm.aus_text(hilfe.grund_text())["investition"]["rezepte"], [])
        self.assertTrue(k.hinweise)                                       # budget_kupfer ist veraltet: geduldet, mit Hinweis
        konfigm.aus_text(text + "budget_kupfer = 0\n")                    # S20/S21: auch ein unbrauchbarer alter Wert scheitert nicht
        for falsch in ("rezepte = 'Savory Stag Sliders'\n", "rezepte = [1]\n"):
            with self.assertRaises(konfigm.KonfigFehler):
                konfigm.aus_text(text + falsch)


if __name__ == "__main__":
    unittest.main()
