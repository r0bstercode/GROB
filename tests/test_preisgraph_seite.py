"""Preisgraphen auf der Seite (S3 Teil 2): kleine Graphen in den Itemzeilen (bausteine.item setzt eine Marke, bausteine.fuelle_sparks
fuellt sie mit einem Aufruf von preisverlauf.tageswerte je Seite, server.mit_sparks haengt das an jede Seite), Zeilenkennung
(Sprungziel /chargen#c<N>), Stil (Clientfarben D-G2, .preis-spark). Der grosse Graph der Item-Seite steht in tests\\test_ux_markt.py
(Item.test_grosser_preisgraph_14_und_30_tage).
"""

import re
import unittest
import urllib.request
from unittest import mock

from handel.auswertung import preisverlauf as pv
from handel.fenster import bausteine as b, seiten, server
from tests import hilfe
from tests.test_preisverlauf import JETZT, KONFIG, M, db, stand, stunde


def verlauf(werte, lage="normal", preis=None):
    return dict(normal=list(werte), lage=lage, preis=preis)


def seite(*zeilen, vorn=""):
    """Eine kleine Seite: vorn (z. B. eine Ueberschrift mit Item) und eine Tabelle mit den Itemzeilen."""
    tab = b.tabelle([b.spalte("Item", "item"), b.spalte("Menge", "zahl")], [b.zeile(z, 1) for z in zeilen])
    return vorn + tab


class Marke(unittest.TestCase):
    def test_nur_items_mit_nummer_bekommen_eine_marke(self):
        self.assertIn("</a><!--ps:12359--></span>", b.item(None, "i:12359", "Thorium Bar", 1))
        self.assertIn("<!--ps:19019-->", b.item(None, "i:19019::bonus", "Thunderfury", 5))       # Varianten zaehlen zur Grundform
        self.assertNotIn("<!--ps:", b.item(None, "p:1234", "Haustier", 1))
        self.assertNotIn("<!--ps:", b.item(None, "i:12359", "Thorium Bar", 1, link=False))
        self.assertNotIn("<!--ps:", b.item(None, None, "Ohne Schluessel"))

    def test_nummern_nur_aus_tabellen_ohne_doppelte(self):
        h = seite(b.item(None, "i:3", "C", 1), b.item(None, "i:1", "A", 1), b.item(None, "i:3", "C", 1), vorn="<h2>%s</h2>" % b.item(None, "i:9", "X", 1))
        self.assertEqual(b.spark_nummern(h), [3, 1])


class Fuellen(unittest.TestCase):
    def test_marke_wird_graph_draussen_faellt_sie_weg(self):
        h = seite(b.item(None, "i:1", "A", 1), b.item(None, "i:2", "B", 1), b.item(None, "i:4", "D", 1), vorn="<h2>%s</h2>" % b.item(None, "i:3", "C", 1))
        aus = b.fuelle_sparks(h, None, KONFIG, JETZT, verlauf={1: verlauf([100, 110, 120]), 2: verlauf([None, 50]), 3: verlauf([1, 2])})
        self.assertNotIn("<!--ps:", aus)
        self.assertEqual(aus.count("class='preis-spark'"), 2)                  # Item 1 mit Linie, Item 2 als leerer Platzhalter (ein Wert)
        self.assertIn("A</a><svg class='preis-spark' width='64' height='18'", aus)
        self.assertIn("14 Tage: zu wenig Verlauf", aus)
        self.assertIn("<h2><span class='item'><div class='icon r1 klein' title='kein Bild'>C</div><span class='q1'>C</span></span></h2>"
                      .replace("<span class='q1'>C</span>", "<a class='q1' href='/item?s=i:3'>C</a>"), aus)   # Ueberschrift: kein Graph
        self.assertIn(">D</a></span>", aus)                                     # Item ohne Verlauf (z. B. ohne Marktdaten): nichts

    def test_verschachtelte_tabelle_zaehlt_als_tabelle(self):
        innen = "<table class='x'><tr><td>innen</td></tr></table>"
        h = "<table class='tab'><tr><td>%s</td><td>%s</td></tr></table>" % (innen, b.item(None, "i:5", "E", 1))
        aus = b.fuelle_sparks(h, None, KONFIG, JETZT, verlauf={5: verlauf([1, 2, 3])})
        self.assertIn("E</a><svg class='preis-spark'", aus)

    def test_ohne_marke_unveraendert_und_ohne_abfrage(self):
        h = seite(b.item(None, "p:1", "Haustier", 1))
        with mock.patch.object(pv, "tageswerte") as tw:
            self.assertIs(b.fuelle_sparks(h, None, KONFIG, JETZT), h)
        tw.assert_not_called()

    def test_ein_aufruf_je_seite_mit_echter_rechnung(self):
        pv._SPEICHER.clear()
        con = db()
        stand(con, JETZT - 600)
        for tag in range(1, 8):
            stunde(con, 7, tag, 3, 1000 - tag * 20)                  # Item 7: steigt zu heute hin
            stunde(con, 8, tag, 3, 500)
        stunde(con, 7, 0, 3, 700, herkunft="uebersicht")
        orig = pv.tageswerte
        aufrufe = []

        def tw(con_, konfig, jetzt, nummern, tage=pv.TAGE_LANG, **kw):
            aufrufe.append((list(nummern), tage))
            return orig(con_, konfig, jetzt, nummern, tage=tage, m=M)
        zeilen = [b.item(None, "i:%d" % nr, "Item %d" % nr, 1) for nr in (7, 8, 7, 99)]
        with mock.patch.object(pv, "tageswerte", side_effect=tw):
            aus = b.fuelle_sparks(seite(*zeilen), con, KONFIG, JETZT)
        self.assertEqual(aufrufe, [([7, 8, 99], 14)])                           # einmal, alle Items, 14 Tage
        self.assertEqual(aus.count("class='preis-spark'"), 4)
        self.assertEqual(aus.count("<polyline"), 3)                             # 99 ohne Werte: leerer Platzhalter
        self.assertIn("14 Tage: von 7s bis 9s 80c, heute 7s", aus)

    def test_hoechstens_so_viele_items(self):
        zeilen = [b.item(None, "i:%d" % nr, "I%d" % nr, 1) for nr in range(1, 6)]
        with mock.patch.object(b, "SPARK_HOECHSTENS", 3):
            aus = b.fuelle_sparks(seite(*zeilen), None, KONFIG, JETZT, verlauf={nr: verlauf([1, 2]) for nr in range(1, 6)})
        self.assertEqual(aus.count("class='preis-spark'"), 3)
        self.assertNotIn("<!--ps:", aus)

    def test_fehler_kostet_nur_die_graphen(self):
        h = seite(b.item(None, "i:1", "A", 1))
        with mock.patch.object(pv, "tageswerte", side_effect=RuntimeError("kaputt")), mock.patch("handel.protokoll.fehler"):
            aus = b.fuelle_sparks(h, None, KONFIG, JETZT)
        self.assertNotIn("<!--ps:", aus)
        self.assertNotIn("preis-spark", aus)
        with mock.patch.object(b, "fuelle_sparks", side_effect=RuntimeError("kaputt")), mock.patch("handel.protokoll.fehler"):
            self.assertEqual(server.mit_sparks(h, None, KONFIG, JETZT), h)


class Server(unittest.TestCase):
    def test_jede_seite_geht_durch_fuelle_sparks(self):
        con, k, ordner = hilfe.neue_db("preisgraph_seite")
        srv = server.starte(k, port=0)
        gesehen = []
        echt = b.fuelle_sparks

        def merke(html, *a, **kw):
            gesehen.append(len(html))
            return echt(html, *a, **kw)
        try:
            with mock.patch.object(b, "fuelle_sparks", side_effect=merke):
                for pfad in ("/", "/lager", "/markt", "/item?s=i:12359"):
                    self.assertEqual(urllib.request.urlopen("http://127.0.0.1:%d%s" % (srv.server_address[1], pfad), timeout=60).status, 200, pfad)
            self.assertEqual(len(gesehen), 4)
        finally:
            srv.shutdown()
            srv.server_close()
            hilfe.raeume_auf(con, ordner)


class Zeile(unittest.TestCase):
    def test_kennung_als_sprungziel(self):
        ohne = b.tabelle([("A", "text")], [b.zeile("x", kennung="c3"), b.zeile("y")])
        self.assertIn("<tr id='c3'><td>x</td></tr><tr><td>y</td></tr>", ohne)
        mit = b.tabelle([("A", "text")], [b.zeile("x", kennung="c4", detail="mehr"), b.zeile("y")])
        self.assertIn("<tbody id='c4'><tr><td>x</td>", mit)


class Stil(unittest.TestCase):
    def test_clientfarben_und_bildrand(self):
        client = {2: "1eff00", 3: "0070dd", 4: "a335ee", 5: "ff8000"}
        for q, farbe in client.items():
            self.assertIn(".q%d{color:#%s}" % (q, farbe), seiten.STIL)
            self.assertIn(".r%d{border-color:#%s}" % (q, farbe), seiten.STIL)    # Bildrand in derselben Farbe
        self.assertIn(".r1{border-color:#8c8c8c}", seiten.STIL)                  # q1: grauer Rand bleibt

    def test_preis_spark_in_tabellen_mittig(self):
        self.assertRegex(seiten.STIL, r"\.tab \.preis-spark\{vertical-align:middle[;}]")


if __name__ == "__main__":
    unittest.main()
