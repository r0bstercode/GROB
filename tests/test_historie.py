"""Entscheidungshistorie (Review 2): Empfehlungen festhalten, Ausgang aus Addon und Buchhaltung zuordnen, Seite."""

import json
import unittest
import urllib.request

from handel.auswertung import historie
from handel.fenster import analyseseiten, seiten, server
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe

T = hilfe.DL_2 + 300
TAG = 86400


class HistorieTest(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("hist")
        hilfe.einlesen(self.con, self.k, T)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def zeilen(self, art=None):
        return [dict(z) for z in self.con.execute("SELECT * FROM empfehlung WHERE (? IS NULL OR art=?) ORDER BY id", (art, art))]

    def test_eine_zeile_je_empfehlung_und_tag(self):
        neu = historie.halte_fest(self.con, self.k, T)
        self.assertGreater(neu, 0)
        alle = self.zeilen()
        self.assertEqual(len(alle), neu)
        self.assertEqual(len({z["kennung"] for z in alle}), neu)
        self.assertTrue({"einstellen", "haendler"} <= {z["art"] for z in alle})
        for z in alle:                                                       # Zeitpunkt, Datenstand und Fassung der Regeln stehen an jeder Zeile
            self.assertEqual((z["erstmals"], z["zuletzt"], z["gesehen"], z["regel"]), (T, T, 1, self.k.sha256[:12]))
            self.assertTrue(z["datenstand"] and z["datenstand"] <= T)
            self.assertTrue(z["alternative"])
        e = self.zeilen("einstellen")[0]
        self.assertTrue(e["charakter"] and e["menge"] > 0 and e["preis"] > 0 and e["erwartet"] > 0 and e["netto"] > 0)
        self.assertEqual(e["kennung"].split("|")[0], "E")
        # Zehn Minuten spaeter: keine neue Zeile, die alten Werte bleiben, nur "zuletzt" und "gesehen" zaehlen weiter.
        self.assertEqual(historie.halte_fest(self.con, self.k, T + 600), 0)
        danach = self.zeilen("einstellen")[0]
        self.assertEqual((danach["erstmals"], danach["zuletzt"], danach["gesehen"], danach["preis"]), (T, T + 600, 2, e["preis"]))
        # Am naechsten Tag gibt es fuer dieselbe Empfehlung eine neue Zeile.
        self.assertEqual(historie.halte_fest(self.con, self.k, T + TAG), neu)
        self.assertEqual(len(self.zeilen()), 2 * neu)

    def test_ausgang_aus_addon_und_buchhaltung(self):
        historie.halte_fest(self.con, self.k, T)
        e = self.zeilen("einstellen")[0]
        h = self.zeilen("haendler")[0]
        nummer = int(e["item"].split(":")[1])
        with self.con:
            self.con.execute("INSERT INTO addon_eintrag (nr, zeit, charakter, art, inhalt, bekannt_seit) VALUES (1, ?, ?, 'einstellung', ?, 0)",
                             (T + 900, e["charakter"], json.dumps(dict(item=nummer, menge=e["menge"], laufzeit=3, stueck=e["preis"], abgebucht=5))))
            self.con.execute("INSERT INTO addon_eintrag (nr, zeit, charakter, art, inhalt, bekannt_seit) VALUES (2, ?, 'Jemand Anders', 'einstellung', ?, 0)",
                             (T + 900, json.dumps(dict(item=nummer, menge=99, laufzeit=3, stueck=1))))
            for zeit, menge, quelle, item, wer in ((T + 3600, 2, "Auction", e["item"], e["charakter"]), (T - 60, 7, "Auction", e["item"], e["charakter"]),      # vor der Empfehlung: zaehlt nicht
                                                   (T + 5 * TAG, 3, "Auction", e["item"], e["charakter"]),                                              # nach vier Tagen: zaehlt nicht
                                                   (T + 3600, 4, "Auction", e["item"], "Jemand Anders"), (T + 7200, h["menge"], "Vendor", h["item"], "Tom Eiche")):
                self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) VALUES (?, 'verkauf', ?, 1, 1000, 'x', ?, ?, ?, ?, ?)",
                                 (self.k["markt"]["tsm_realm"], item, wer, zeit, quelle, menge, zeit))
        liste = {z["kennung"]: z for z in historie.liste(self.con, self.k, T + 2 * TAG)}
        z = liste[e["kennung"]]
        self.assertEqual((z["eingestellt"], z["ausgefuehrt"], z["verkauft"], z["erloes"], z["status"]), (e["menge"], T + 900, 2, 2000, "verkauft"))
        self.assertEqual((liste[h["kennung"]]["verkauft"], liste[h["kennung"]]["status"]), (h["menge"], "verkauft"))
        andere = [x for x in liste.values() if x["art"] == "einstellen" and x["kennung"] != e["kennung"]]
        self.assertTrue(all(x["status"] == "offen" and not x["verkauft"] for x in andere))
        s = historie.summen(list(liste.values()))
        self.assertEqual((s["verkauft"], s["stueck"], s["erzielt"]), (1, 2, 2000))
        self.assertEqual(s["erwartet"], e["netto"] * 2 // e["menge"])
        # Nach vier Tagen ohne Einstellung und Verkauf heisst es "nicht ausgefuehrt".
        spaet = {x["kennung"]: x for x in historie.liste(self.con, self.k, T + 5 * TAG)}
        self.assertTrue(all(spaet[x["kennung"]]["status"] == "nicht ausgeführt" for x in andere))
        self.assertEqual(spaet[e["kennung"]]["status"], "verkauft")

    def test_jede_buchung_zaehlt_nur_einmal(self):
        historie.halte_fest(self.con, self.k, T)
        historie.halte_fest(self.con, self.k, T + TAG)
        erste, zweite = [z for z in self.zeilen("einstellen") if z["item"] == self.zeilen("einstellen")[0]["item"]][:2]
        with self.con:
            self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) VALUES (?, 'verkauf', ?, 1, 500, 'x', ?, ?, 'Auction', 1, ?)",
                             (self.k["markt"]["tsm_realm"], erste["item"], erste["charakter"], T + TAG + 60, T + TAG + 60))
        liste = {z["kennung"]: z for z in historie.liste(self.con, self.k, T + TAG + 120)}
        self.assertEqual((liste[erste["kennung"]]["verkauft"], liste[zweite["kennung"]]["verkauft"]), (0, 1))          # bei der juengsten Empfehlung davor

    def test_uebersprungenes_steht_da(self):
        with self.con:
            self.con.execute("INSERT INTO empfehlung (kennung, art, item, name, tag, erstmals, zuletzt, grund, alternative) VALUES ('X|i:1|a', 'halten', 'i:1', 'Ding', 'a', ?, ?, 'Preis unter dem Üblichen', 'Händler')", (T, T))
            self.con.execute("INSERT INTO empfehlung (kennung, art, item, name, charakter, tag, erstmals, zuletzt, menge, preis, erwartet, netto) VALUES ('E|i:1|b|Rob', 'einstellen', 'i:1', 'Ding', 'Rob', 'b', ?, ?, 1, 10, 5, 9)",
                             (T + TAG, T + TAG))
        liste = {z["kennung"]: z for z in historie.liste(self.con, self.k, T + TAG + 60)}
        self.assertEqual((liste["X|i:1|a"]["status"], liste["X|i:1|a"]["spaeter"]), ("später empfohlen", T + TAG))
        self.assertEqual(historie.summen(list(liste.values()))["uebersprungen"], 1)

    def test_seite(self):
        leer = analyseseiten.seite_analysen(self.con, self.k, T, "tok", "historie", {})
        self.assertIn("Noch nichts festgehalten", leer)
        historie.halte_fest(self.con, self.k, T)
        html = analyseseiten.seite_analysen(self.con, self.k, T + 60, "tok", "historie", {})
        # seit D-1 Analysen › Historie: Überschrift ist der Tabellentitel, die Erklärung steht in der Kurzinfo
        for teil in ("<title>Analysen · Historie</title>", "Empfohlen und was daraus wurde", "Am AH einstellen", "Zum Händler", "So wird zugeordnet", "nicht nach einzelner Auktion", "nicht beobachtet",
                     self.k.sha256[:12], "Kaufsignale stehen nicht hier", "class='kacheln'"):
            self.assertIn(teil, html, teil)
        self.assertNotIn("<form", html)
        self.assertEqual((seiten.ALT_NAV["historie"], seiten.ALT_ADRESSEN["/historie"]), ("analysen", "/analysen?r=historie"))    # seit UX6 ein Reiter der Analysen
        srv = server.starte(self.k, port=0)
        try:
            self.assertEqual(urllib.request.urlopen("http://127.0.0.1:%d/historie" % srv.server_address[1], timeout=20).status, 200)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
