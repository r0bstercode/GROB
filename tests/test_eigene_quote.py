"""Robs eigene Verkaufsquote, verlorene Einstellgebuehren, Tageszeitfenster und die Empfehlung "Schmieden".

Die eigene Quote kommt aus der TSM-Buchhaltung: verkaufte gegen abgelaufene Einstellungen eines Items. Ab fuenf Einstellungen
ersetzt sie die Verkaufschance aus der Klassentabelle. Die Waren sind erfunden und stehen im Marktstand der Proben.
"""

import time
import unittest
from pathlib import Path

from handel import addon_export
from handel.auswertung import importbericht, lager, marktdaten, rechnen
from tests.test_oeffentlich import STAND
from tests.test_rechenkorrekturen import Werkzeug


class EigeneQuote(Werkzeug):
    def setUp(self):
        super().setUp()
        self.realm = self.konfig["markt"]["tsm_realm"]
        self.lfd = 0

    def auktionen(self, item, verkauft, abgelaufen, preis=160000, stapel=1):
        """So viele verkaufte und abgelaufene Einstellungen eines Items in die Buchhaltung."""
        with self.con:
            for _ in range(verkauft):
                self.lfd += 1
                self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, doppel, quantity, bekannt_seit) "
                                 "VALUES (?,'verkauf',?,?,?,'Kunde','Rob',?,'Auction',0,?,?)", (self.realm, item, stapel, preis, STAND - 86400 + self.lfd, stapel, STAND))
            for _ in range(abgelaufen):
                self.lfd += 1
                self.con.execute("INSERT INTO auktion_ende (realm, art, item, stack_size, player, time, doppel, quantity, bekannt_seit) VALUES (?,'abgelaufen',?,?,'Rob',?,0,?,?)",
                                 (self.realm, item, stapel, STAND - 86400 + self.lfd, stapel, STAND))

    def test_eigene_chance_ist_geglaettet_und_braucht_fuenf_einstellungen(self):
        self.assertIsNone(rechnen.eigene_chance(2, 2))
        self.assertEqual(rechnen.eigene_chance(5, 5), 0.5)                # (5 + 1) / (10 + 2)
        self.assertEqual(rechnen.eigene_chance(3, 7), 4 / 12)
        self.assertLess(rechnen.eigene_chance(5, 0), 1)                   # fuenf von fuenf gilt nicht als sicher
        q = rechnen.Quote(0.73, 3, 7)
        self.assertEqual((float(q), q < 0.8, q >= 0.10), (0.73, True, True))             # als Zahl bleibt sie die regionale Quote
        self.assertEqual(rechnen.chance(q), 4 / 12)                       # die Verkaufschance kommt aus der eigenen Erfahrung
        self.assertAlmostEqual(rechnen.fehlversuche(q), 2.0)                  # zwei verlorene Einstellungen je Verkauf
        self.assertEqual(rechnen.chance(rechnen.Quote(0.73, 1, 1)), rechnen.chance(0.73))  # zu wenig eigene: weiter die Klassentabelle
        netto_eigen = rechnen.erwartetes_netto(1, 100000, q, 5000, 24)
        netto_klasse = rechnen.erwartetes_netto(1, 100000, 0.73, 5000, 24)
        self.assertEqual(netto_eigen[2], 2 * netto_eigen[1])              # verloren = R mal Gebuehr
        self.assertLess(netto_eigen[0], netto_klasse[0])

    def test_einstellungen_aus_der_buchhaltung(self):
        self.auktionen("i:900201", 5, 5)
        self.auktionen("i:900202::1:77", 1, 2)                            # eine Variante zaehlt auch bei ihrer Grundform
        self.auktionen("i:900203", 2, 1, stapel=20)                       # ein Stapel ist eine Einstellung
        with self.con:                                                    # abgebrochen zaehlt nicht, ein fremder Realm auch nicht
            self.con.execute("INSERT INTO auktion_ende (realm, art, item, stack_size, player, time, doppel, quantity, bekannt_seit) VALUES (?,'abgebrochen','i:900201',1,'Rob',1,0,1,1)", (self.realm,))
            self.con.execute("INSERT INTO auktion_ende (realm, art, item, stack_size, player, time, doppel, quantity, bekannt_seit) VALUES ('anderswo','abgelaufen','i:900201',1,'Rob',2,0,1,1)")
        e = lager.eigene_einstellungen(self.con, self.konfig)
        self.assertEqual((e["i:900201"], e["i:900202::1:77"], e["i:900202"], e["i:900203"]), ((5, 5), (1, 2), (1, 2), (2, 1)))
        self.assertEqual(lager.Markt(self.con, self.konfig).eigen["i:900201"], (5, 5))
        self.assertEqual(lager.Markt(self.con, self.konfig, bis=STAND).eigen, {})        # im Replay bleibt die eigene Erfahrung aussen vor

    def test_schmiederechnung_zieht_verlorene_gebuehren_ab(self):
        self.ware(900210, "Testhelm", min_=160000, H=20000)
        self.ware(900211, "Testbarren", min_=2000)
        self.orderbuch(900211, [(2000, 50)])
        self.rezept(990210, "Testhelm", 900210, [(900211, 10)])
        ohne = marktdaten.fall_schmied(self.con, self.konfig, self.jetzt, alle=True)[0]
        self.assertEqual((ohne["ablauf"]["p"], ohne["ablauf"]["verloren"]), (None, None))
        self.assertEqual(ohne["vorteil_markt"], ohne["erloes"]["markt"] - 20000)
        self.auktionen("i:900210", 3, 7)                                  # wie Robs Leggings: drei verkauft, sieben abgelaufen
        mit = marktdaten.fall_schmied(self.con, self.konfig, self.jetzt, alle=True)[0]
        gebuehr = rechnen.gebuehr(20000, 1, 24)                           # 60 % des Haendlerpreises fuer 24 Stunden
        self.assertEqual(gebuehr, 12000)
        self.assertEqual(mit["ablauf"], dict(verkauft=3, abgelaufen=7, p=4 / 12, verloren=24000))    # zwei Fehlversuche je Verkauf
        self.assertEqual(mit["vorteil_markt"], ohne["vorteil_markt"] - 24000)
        self.assertEqual(mit["vorteil_eigen"], 160000 - 20000 - 24000)    # mit dem eigenen Median, ebenfalls abzueglich
        text = importbericht.ablauf_text(mit["ablauf"])
        self.assertIn("3 von 10 verkauft, 7 abgelaufen", text)
        self.assertIn("33 % Verkaufschance", text)
        self.assertIn("2g 40s verlorene Einstellgebühren", text)
        self.geprueft()
        self.assertIn(text, importbericht.bericht_md(importbericht.baue(self.con, self.konfig, self.jetzt)))
        self.assertEqual(importbericht.ablauf_text(dict(verkauft=0, abgelaufen=0, p=None, verloren=None)), "")
        self.assertIn("zu wenig", importbericht.ablauf_text(dict(verkauft=1, abgelaufen=2, p=None, verloren=None)))

    def test_tageszeitfenster_nur_bei_echtem_muster(self):
        self.ware(900220, "Testflaute", min_=1000)
        self.ware(900221, "Testwelle", min_=1000)
        ortszeit = time.localtime(STAND)
        mitternacht = int(time.mktime((ortszeit.tm_year, ortszeit.tm_mon, ortszeit.tm_mday, 0, 0, 0, 0, 0, -1)))
        with self.con:
            for tag in range(1, 11):
                for stunde in range(24):
                    t = mitternacht - tag * 86400 + stunde * 3600
                    welle = 1300 if 12 <= stunde < 16 else 1000           # mittags 30 % teurer, jeden Tag
                    for item, preis in ((900220, 1000 + (stunde * 7 + tag * 3) % 20), (900221, welle)):
                        self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, median_unit, menge, auktionen, herkunft, bekannt_seit) "
                                         "VALUES (?,?,'h',?,?,?,?,100,10,'historie',?)", (self.m["id"], item, t, preis, preis, preis, STAND))
        self.assertEqual(marktdaten.zeitfenster(self.con, self.m, 900220), [])             # Rauschen ist kein Muster
        fenster = marktdaten.zeitfenster(self.con, self.m, 900221)
        self.assertEqual([f[0] for f in fenster if f[1] > 0], [12])                         # nur das Mittagsfenster liegt klar darueber
        self.assertGreaterEqual(dict((f[0], f[1]) for f in fenster)[12], marktdaten.MUSTER_PROZENT)
        export = addon_export.zeitfenster(self.con, self.konfig, [900220, 900221, None])
        self.assertNotIn(900220, export)
        self.assertEqual([x["von"] for x in export[900221] if x["pz"] > 0], [12])
        self.assertIn("von = 12", addon_export._lua({900221: export[900221]}))

    def test_schmieden_ersetzt_den_rohverkauf_der_zutat(self):
        posten = [dict(item="i:900231", name="Testbarren", aktion="ah", menge=107, gesamt=107, preis=1790, einstell_menge=107, laufzeit=8, regel=7, H=250, N=1900, raid=0,
                       markierung=None, reserviert=0),
                  dict(item="i:900232", name="Testsaphir", aktion="haendler", menge=1, gesamt=1, preis=None, einstell_menge=None, laufzeit=None, regel=3, H=500, N=900, raid=0,
                       markierung="behalten", reserviert=0)]
        fall = dict(rezept="Testhelm", vorteil=47700, auswahl=True, zutaten=[dict(item_id=900231, habe=20, bedarf=20), dict(item_id=900232, habe=1, bedarf=1),
                                                                             dict(item_id=900233, habe=0, bedarf=2)])
        echt = addon_export.schmiedefaelle
        try:
            addon_export.schmiedefaelle = lambda con, konfig, jetzt: [fall]
            markt = lager.Markt(self.con, self.konfig)
            ohne = addon_export.urteile(self.con, self.konfig, markt, posten)
            mit = addon_export.urteile(self.con, self.konfig, markt, posten, self.jetzt)
        finally:
            addon_export.schmiedefaelle = echt
        self.assertEqual(ohne[900231]["u"], "verkaufen")
        self.assertEqual(mit[900231], dict(u="schmieden", z=47700, w="20 für Testhelm, mehr als Rohverkauf"))
        self.assertEqual(mit[900232]["u"], "behalten")                    # was Rob festgelegt hat, bleibt
        self.assertNotIn(900233, mit)                                     # was er nicht hat, bekommt kein Urteil
        self.assertEqual(addon_export.schmiedefaelle(self.con, self.konfig, self.jetzt), [])           # ohne geprueften Markt keine Schmiedeempfehlung


    def test_einstand_aus_den_juengsten_ah_kaeufen(self):
        def kauf(item, stueck, preis, zeit, quelle="Auction"):
            with self.con:
                self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, doppel, quantity, bekannt_seit) "
                                 "VALUES (?,'kauf',?,1,?,'Wer','Rob',?,?,0,?,?)", (self.realm, item, preis, zeit, quelle, stueck, STAND))
        kauf("i:900240", 60, 299, STAND - 5 * 86400)                      # alt und billig
        kauf("i:900240", 431, 488, STAND - 3600)                          # heute und teuer
        kauf("i:900241", 3, 100, STAND - 3600, "Vendor")                  # Haendlerware zaehlt nicht
        e = lager.einstand_bestand(self.con, self.konfig, {"i:900240": 436, "i:900241": 3, "i:900242": 5})
        self.assertEqual(set(e), {"i:900240"})
        self.assertEqual(e["i:900240"], dict(stueck=436, kupfer=431 * 488 + 5 * 299, je_stueck=486))          # die juengsten zuerst, aufgerundet
        self.assertEqual(lager.einstand_bestand(self.con, self.konfig, {"i:900240": 100})["i:900240"]["kupfer"], 100 * 488)
        # mehr im Lager als gekauft: nur der gekaufte Teil hat einen Einstand
        self.assertEqual(lager.einstand_bestand(self.con, self.konfig, {"i:900240": 1000})["i:900240"]["stueck"], 491)
        # in der Empfehlung: e je Stueck, nb der Preis, ab dem nach 5 % Provision nichts verloren ist, v das Ergebnis gegen den Einstand
        posten = [dict(item="i:900240", name="Testfleisch", aktion="ah", menge=436, gesamt=436, preis=479, einstell_menge=436, laufzeit=8, regel=7, H=30, N=301, raid=0,
                       markierung=None, reserviert=0)]
        d = addon_export.urteile(self.con, self.konfig, lager.Markt(self.con, self.konfig), posten)[900240]
        self.assertEqual((d["u"], d["e"], d["nb"]), ("verkaufen", 486, 512))
        self.assertEqual(d["v"], 479 * 436 - (479 * 436 * 5) // 100 - (431 * 488 + 5 * 299))
        self.assertLess(d["v"], 0)
        posten[0].update(aktion="haendler", regel=3)
        self.assertEqual(addon_export.urteile(self.con, self.konfig, lager.Markt(self.con, self.konfig), posten)[900240]["v"], 30 * 436 - (431 * 488 + 5 * 299))
        tooltip = (Path(__file__).resolve().parent.parent / "addon" / "RobsHandel" / "Tooltip.lua").read_text(encoding="utf8")
        for feld in ("t.v", "t.nb", "t.e", "t.zeit"):
            self.assertIn(feld, tooltip)


if __name__ == "__main__":
    unittest.main()
