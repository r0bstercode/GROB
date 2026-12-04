"""Aktivitaetsjournal, Stufe 2: Haendler- und AH-Erloese je Runde (auswertung.rundenerloes, aktivitaet.runden, Seite Aktivitaeten).

Die reine Zuordnung wird mit kleinen Listen geprueft, die Rechnung ueber die Datenbank mit Runden, Buchungen und Syndicator-Aufnahmen,
die direkt in den Tabellen stehen. Ohne Preisstaende in der Testdatenbank ist der Schaetzwert der Haendlerpreis aus der Itemtabelle.
"""

import unittest

from handel.auswertung import aktivitaet, rundenerloes
from handel.fenster import aktivitaetenseiten
from tests import hilfe

T = 1796063000
ROB, ALT = "Tom Eiche", "Lager Dienst"


def los(runde, item="i:13535", menge=1, zeit=T + 100, beginn=T, charakter=ROB, herkunft="loot"):
    return dict(runde=runde, charakter=charakter, item=item, herkunft=herkunft, menge=menge, zeit=zeit, beginn=beginn)


def verkauf(nr, zeit, menge=1, preis=19896, item="i:13535", quelle="Vendor", spieler=ROB, art="verkauf"):
    return dict(id=nr, art=art, source=quelle, player=spieler, item=item, quantity=menge, price=preis, time=zeit)


def aufnahme(zeit, bestand, charakter=ROB + "-PvP"):
    return dict(charakter=charakter, zeit=zeit, bestand=bestand)


class Zuordnung(unittest.TestCase):
    """Die Regel als reine Funktion."""

    def test_gebundener_loot_beim_haendler_voll_zugeordnet(self):
        z = rundenerloes.zuordnen([los(1)], [verkauf(1, T + 9000)], [aufnahme(T - 900, {})])
        d = z[(1, "i:13535", "loot")]
        self.assertEqual((d["haendler_stueck"], d["haendler"], d["ah_stueck"], d["ah"], d["weg_stueck"]), (1, 19896, 0, 0, 0))
        self.assertFalse(d["geschaetzt"])                     # Bestand vor der Runde bekannt (0), keine anderen Stuecke: belegt

    def test_fifo_ueber_zwei_runden(self):
        lose = [los(1, "i:14047", 10, T + 100), los(2, "i:14047", 10, T + 5000, beginn=T + 4000)]
        z = rundenerloes.zuordnen(lose, [verkauf(1, T + 9000, 15, 400, "i:14047")], [aufnahme(T - 900, {})])
        self.assertEqual((z[(1, "i:14047", "loot")]["haendler_stueck"], z[(2, "i:14047", "loot")]["haendler_stueck"]), (10, 5))
        self.assertEqual(z[(2, "i:14047", "loot")]["haendler"], 2000)
        self.assertTrue(z[(1, "i:14047", "loot")]["geschaetzt"])        # beim Verkauf lagen Stuecke beider Runden da: Regel, kein Beleg

    def test_vorbesitz_wird_zuerst_verkauft_und_nicht_zugeordnet(self):
        z = rundenerloes.zuordnen([los(1, "i:14047", 10)], [verkauf(1, T + 9000, 12, 400, "i:14047")], [aufnahme(T - 900, {"i:14047": 5})])
        d = z[(1, "i:14047", "loot")]
        self.assertEqual((d["haendler_stueck"], d["haendler"]), (7, 2800))     # 5 eigene zuerst, dann 7 aus der Runde

    def test_ah_verkauf_netto_wie_gebucht(self):
        z = rundenerloes.zuordnen([los(1, "i:12811", 2)], [verkauf(1, T + 9000, 2, 73234, "i:12811", "Auction")], [aufnahme(T - 900, {})])
        d = z[(1, "i:12811", "loot")]
        self.assertEqual((d["ah_stueck"], d["ah"], d["haendler"]), (2, 146468, 0))

    def test_verkauf_vor_dem_loot_zaehlt_nicht(self):
        z = rundenerloes.zuordnen([los(1)], [verkauf(1, T + 50)], [aufnahme(T - 900, {})])
        self.assertEqual(z[(1, "i:13535", "loot")]["haendler_stueck"], 0)

    def test_verkauf_eines_anderen_charakters_zaehlt_nicht(self):
        z = rundenerloes.zuordnen([los(1)], [verkauf(1, T + 9000, spieler=ALT)], [aufnahme(T - 900, {})])
        self.assertEqual(z[(1, "i:13535", "loot")]["haendler_stueck"], 0)

    def test_ohne_aufnahme_vor_der_runde_geschaetzt(self):
        z = rundenerloes.zuordnen([los(1)], [verkauf(1, T + 9000)], [])
        self.assertEqual(z[(1, "i:13535", "loot")]["haendler_stueck"], 1)
        self.assertTrue(z[(1, "i:13535", "loot")]["geschaetzt"])

    def test_verschwundene_stuecke_sind_weg_nicht_verkauft(self):
        z = rundenerloes.zuordnen([los(1, "i:3947", 2)], [], [aufnahme(T - 900, {}), aufnahme(T + 9000, {})])
        d = z[(1, "i:3947", "loot")]
        self.assertEqual((d["weg_stueck"], d["haendler_stueck"]), (2, 0))

    def test_aufnahme_waehrend_der_runde_zaehlt_nicht(self):
        z = rundenerloes.zuordnen([los(1, "i:14047", 10)], [verkauf(1, T + 9000, 10, 400, "i:14047")],
                                  [aufnahme(T - 900, {}), aufnahme(T + 50, {"i:14047": 3})], spannen={ROB: [(T, T + 8000)]})
        self.assertEqual(z[(1, "i:14047", "loot")]["haendler_stueck"], 10)

    def test_neu_rechnen_ist_stabil(self):
        lose = [los(1, "i:14047", 10), los(2, "i:14047", 10, T + 5000, beginn=T + 4000), los(2)]
        b = [verkauf(1, T + 9000, 15, 400, "i:14047"), verkauf(2, T + 9100), verkauf(3, T + 9200, 3, 450, "i:14047", "Auction")]
        a = [aufnahme(T - 900, {"i:14047": 2})]
        self.assertEqual(rundenerloes.zuordnen(lose, b, a), rundenerloes.zuordnen(list(reversed(lose)), list(reversed(b)), a))


class Schaetzwert(unittest.TestCase):
    class Markt:
        def zeile(self, item):
            return dict(H=19896, N=300000, name=item)

    def test_gebunden_nur_zum_haendlerpreis(self):
        u = {13535: dict(p10=250000, H=19896)}
        self.assertEqual(aktivitaet.wert("i:13535", 1, u, self.Markt())[1], "ah")
        self.assertEqual(aktivitaet.wert("i:13535", 1, u, self.Markt(), gebunden=True), (19896, "haendler", 19896))


class Datenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("stufe2")
        c = self.con
        with c:
            for nr, (s, name, h, q) in enumerate((("i:13535", "Coldtouch Phantom Wraps", 19896, 3), ("i:18734", "Pale Moon Cloak", 16452, 3),
                                                  ("i:14047", "Runecloth", 400, 1)), 1):
                c.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?,?)", (nr, s))
                c.execute("INSERT INTO item (item_nr, name, vendor_sell, quality, erste_sichtung, letzte_sichtung) VALUES (?,?,?,?,?,?)", (nr, name, h, q, T, T))
            rid = c.execute("INSERT INTO runde (quelle, quell_id, art, charakter, zone, beginn, ende, letzte_aktivitaet, aktiv_s, stueck, muenzen, bekannt_seit) "
                            "VALUES ('robshandel','x','dungeon',?,'Stratholme',?,?,?,8400,12,91803,?)", (ROB, T, T + 8400, T + 8400, T)).lastrowid
            for item, menge in (("i:13535", 1), ("i:18734", 1), ("i:14047", 10)):
                c.execute("INSERT INTO runde_item (runde_id, item, herkunft, menge, beobachtungen, erste, letzte) VALUES (?,?,?,?,1,?,?)", (rid, item, "loot", menge, T + 100, T + 200))
            self._aufnahme(T - 900, [])
            self._aufnahme(T + 9500, [("i:18734", 1, 1), ("i:14047", 4, 0)])
            for nr, (item, menge, preis, quelle, zeit) in enumerate((("i:13535", 1, 19896, "Vendor", T + 9000), ("i:14047", 6, 380, "Auction", T + 9100))):
                c.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                          "VALUES ('PvP','verkauf',?,?,?,'x',?,?,?,?,?)", (item, menge, preis, ROB, zeit, quelle, menge, zeit))
        self.rid = rid

    def _aufnahme(self, zeit, zeilen):
        aid = self.con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_mtime, bekannt_seit, plaetze) VALUES ('syndicator',?,?,?,?,?)",
                               (ROB + "-PvP", "h%d" % zeit, zeit, zeit, len(zeilen))).lastrowid
        for lfd, (item, menge, gb) in enumerate(zeilen):
            self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item, menge, gebunden) VALUES (?,?,'tasche',?,?,?)", (aid, lfd, item, menge, gb))

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def runde(self):
        return next(r for r in aktivitaet.runden(self.con, self.k, T + 10000) if r["id"] == self.rid)

    def test_aufteilung_je_runde_und_item(self):
        r = self.runde()
        self.assertEqual((r["realisiert_muenzen"], r["realisiert_haendler"], r["realisiert_ah"], r["realisiert"]), (91803, 19896, 2280, 91803 + 19896 + 2280))
        self.assertEqual((r["verkauft_stueck"], r["offen_stueck"]), (7, 5))
        i = {x["item"]: x for x in r["items"]}
        self.assertEqual((i["i:13535"]["haendler_stueck"], i["i:13535"]["offen_stueck"], i["i:13535"]["geschaetzt"]), (1, 0, False))
        self.assertEqual((i["i:14047"]["ah_stueck"], i["i:14047"]["realisiert_ah"], i["i:14047"]["offen_stueck"]), (6, 2280, 4))
        self.assertEqual(r["muenzen"], 91803)                                  # das Muenzgold bleibt unter seinem alten Namen

    def test_offener_wert_gebunden_zum_haendlerpreis(self):
        i = {x["item"]: x for x in self.runde()["items"]}["i:18734"]
        self.assertTrue(i["gebunden"])
        self.assertEqual((i["bewertung"], i["offen_stueck"], i["offen_wert"]), ("haendler", 1, 16452))

    def test_neu_rechnen_gibt_dasselbe(self):
        self.assertEqual(self.runde(), self.runde())

    def test_seite_zeigt_aufteilung(self):
        html = aktivitaetenseiten.seite_aktivitaeten(self.con, self.k, T + 10000, "tok", "runden", {})
        for text in (">realisiert<", "Münzen 9g 18s · Händler 1g 99s · AH 22s 80c", ">verkauft<", ">AH netto<", ">offen, geschätzt<", "Noch offen"):
            self.assertIn(text, html)


if __name__ == "__main__":
    unittest.main()
