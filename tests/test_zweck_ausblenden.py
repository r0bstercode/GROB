"""Wahl "Wofuer nutzt du GROB?" mit Wirkung (Welle 7): "nur Ordnung" blendet auf der Seite den Handelsteil aus.

Geprueft an der laufenden Seite (server.starte) und an den Seitenfunktionen: ohne Wahl alles wie bisher; mit "ordnung" fehlen Reiter
und Karten, die Adressen antworten weiter und zeigen oben den Hinweis mit dem Link zur Einrichtung. Dazu: die eine Stelle
begruessung.zeigt (auch mit einer Wahl im Spiel, RobsHandel.lua) und der Link "Einrichtung" unter System.
"""

import re
import unittest
import urllib.request

from handel import begruessung
from handel.fenster import analyseseiten, handelnseiten, karten, produktionseiten, seiten, server
from tests import hilfe

T = hilfe.DL_2 + 300
HINWEIS = "Ausgeblendet, weil du GROB nur für Ordnung nutzt"


def reiter_titel(html):
    """Die Titel der Reiterleiste einer Seite."""
    m = re.search(r"<nav class='reiter'[^>]*>(.*?)</nav>", html, re.S)
    return [re.sub(r"<span[^>]*>.*?</span>|<[^>]+>", "", t).strip() for t in re.findall(r"<a [^>]*>(.*?)</a>", m.group(1))] if m else []


def zeile(aktion, item, topf=None, zweck="versorgung", **mehr):
    """Eine Zeile im gemeinsamen Format der Empfehlungen (empfehlungen.neu)."""
    from handel.auswertung import empfehlungen
    return empfehlungen.neu(aktion, item, "Item %s" % item, T, "engine", zweck, "Grund.", topf=topf, menge=1, **mehr)


class Grundlage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("zweck_aus")
        hilfe.einlesen(cls.con, cls.k, T)
        with cls.con:                                                                  # ein Rezept, damit Produktion › Rezepte eine Tabelle hat
            cls.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16153,'Mining','Smelt Thorium','i:12359',1,1)")
            cls.con.execute("INSERT INTO rezept_zutat VALUES (16153,'i:10620',1)")
        from handel.auswertung import radarwahl
        radarwahl.setze(cls.con, 2770, True, T, name="Copper Ore")                    # damit das Markt-Radar als Block dasteht

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def setUp(self):
        with self.con:
            self.con.execute("DELETE FROM meta WHERE schluessel=?", (begruessung.META_ZWECK,))

    def waehle(self, zweck):
        begruessung.merke_zweck(self.con, zweck, T)


class EineStelle(Grundlage):
    def test_ohne_wahl_und_bei_handel_alles_sichtbar(self):
        self.assertTrue(begruessung.zeigt(self.k, self.con, "handel"))
        self.assertTrue(begruessung.zeigt())                                       # ohne alles: sichtbar
        self.waehle("handel")
        self.assertTrue(begruessung.zeigt(self.k, self.con, "handel"))
        self.waehle("ordnung")
        self.assertFalse(begruessung.zeigt(self.k, self.con, "handel"))
        with self.assertRaises(ValueError):
            begruessung.zeigt(self.k, self.con, "lager")

    def test_kaputte_verbindung_heisst_alles_sichtbar(self):
        class Kaputt:
            def execute(self, *a):
                raise RuntimeError("weg")
        self.assertTrue(begruessung.zeigt(self.k, Kaputt(), "handel"))

    def test_wahl_im_spiel_zaehlt_und_wird_einmal_gelesen(self):
        sv = hilfe.neuer_ordner("zweck_sv")
        self.addCleanup(__import__("shutil").rmtree, sv, True)
        (sv / "RobsHandel.lua").write_text('RobsHandelDB = { ["begruessung"] = { ["v"] = 1, ["zweck"] = "ordnung", ["zweckZeit"] = %d } }\n' % (T + 10),
                                           encoding="utf8")

        class K:
            sv_ordner = sv
        self.assertFalse(begruessung.zeigt(K(), self.con, "handel"))
        self.waehle("handel")                                                       # Seite aelter (T) als das Spiel (T + 10)
        self.assertFalse(begruessung.zeigt(K(), self.con, "handel"))
        begruessung.merke_zweck(self.con, "handel", T + 20)
        self.assertTrue(begruessung.zeigt(K(), self.con, "handel"))
        gelesen = []
        echt = begruessung.vorschlag
        begruessung.vorschlag = lambda *a, **kw: gelesen.append(1) or echt(*a, **kw)
        try:
            for _ in range(3):
                begruessung.zeigt(K(), self.con, "handel")
        finally:
            begruessung.vorschlag = echt
        self.assertEqual(gelesen, [])                                               # unveraenderte Datei: aus dem Puffer

    def test_handelszeile(self):
        self.assertTrue(begruessung.handelszeile(zeile("kaufen", "i:1", topf="handel")))
        self.assertTrue(begruessung.handelszeile(zeile("herstellen", "i:2", zweck="handel")))
        self.assertTrue(begruessung.handelszeile(zeile("pruefen", "i:3", topf="handel")))
        self.assertFalse(begruessung.handelszeile(zeile("kaufen", "i:4", topf="versorgung")))
        self.assertFalse(begruessung.handelszeile(zeile("einstellen", "i:5", zweck="lager")))
        self.assertFalse(begruessung.handelszeile(None))


class Navigation(unittest.TestCase):
    def test_einrichtung_unter_system(self):
        unter = dict((k, u) for k, _, u in seiten.BEREICHE)["system"]
        self.assertEqual([n for _, _, n in unter], ["System", "Datenstand", "Einrichtung", "Muster"])
        html = seiten.rahmen("x", "", nav="einrichtung")
        self.assertIn('<a class="an" href="/einrichtung">Einrichtung</a>', html)
        self.assertIn('<a class="system an" href="/system">System</a>', html)               # der Bereich System ist aktiv
        self.assertNotIn("/einrichtung", seiten.rahmen("x", "", nav="jetzt").split("</nav>")[0])

    def test_hinweis(self):
        h = seiten.ausgeblendet_hinweis()
        self.assertIn(HINWEIS, h)
        self.assertIn("href='/einrichtung#zweck'", h)
        self.assertIn("ändern unter Einrichtung", h)


class Seiten(Grundlage):
    """Die Seitenfunktionen mit und ohne die Wahl "ordnung"."""

    def daten(self):
        liste = [zeile("kaufen", "i:12359", topf="versorgung"), zeile("kaufen", "i:10620", topf="handel", zweck="handel"),
                 zeile("herstellen", "i:12655", zweck="handel"), zeile("einstellen", "i:2770", zweck="lager")]
        return dict(empfehlungen=liste, verdraengt=[], toepfe={"versorgung": {"einsatz": 1}, "handel": {"einsatz": 2, "grenze": 3}}, erzeugt=T, fehler=[])

    def test_handeln(self):
        d = self.daten()
        html = handelnseiten.seite_handeln(self.con, self.k, T, "tok", "alle", {}, daten=(d, {}))
        self.assertEqual(reiter_titel(html), ["Alle", "Kaufen", "Verkaufen", "Herstellen", "Prüfen", "Chancen"])
        self.assertIn("i:10620", html)
        self.assertNotIn(HINWEIS, html)
        self.waehle("ordnung")
        html = handelnseiten.seite_handeln(self.con, self.k, T, "tok", "alle", {}, daten=(d, {}))
        self.assertEqual(reiter_titel(html), ["Alle", "Verkaufen", "Prüfen"])
        self.assertNotIn(HINWEIS, html)
        self.assertNotIn("i:10620", html)                                            # Kaufchance fehlt in "Alle"
        self.assertNotIn("i:12655", html)
        self.assertNotIn("· Handel", html)
        self.assertIn(">Versorgung<", html)
        self.assertEqual(len(d["empfehlungen"]), 4)                                   # die Eingabe bleibt unveraendert
        for r in ("kaufen", "herstellen", "chancen"):
            with self.subTest(r):
                html = handelnseiten.seite_handeln(self.con, self.k, T, "tok", r, {}, daten=(d, {}))
                self.assertIn(HINWEIS, html)
                self.assertIn(dict(handelnseiten.REITER)[r], reiter_titel(html))      # der aufgerufene Reiter steht da
        self.assertIn("i:10620", handelnseiten.seite_handeln(self.con, self.k, T, "tok", "kaufen", {}, daten=(d, {})))

    def test_uebersicht(self):
        d = self.daten()
        html = karten.seite_jetzt(self.con, self.k, T, "tok", daten=d)
        self.assertIn("<h2>Markt-Radar", html)
        self.assertIn("· Handel", html)
        self.assertIn("Item i:10620", html)                                              # die Kaufchance steht unter "Heute handeln"
        self.waehle("ordnung")
        html = karten.seite_jetzt(self.con, self.k, T, "tok", daten=d)
        self.assertNotIn("<h2>Markt-Radar", html)
        self.assertNotIn("Item i:10620", html)
        self.assertIn("Item i:12359", html)                                              # Versorgungskauf bleibt
        self.assertIn("Versorgung", html)
        self.assertNotIn("· Handel", html)                                                # der Handelstopf fehlt unter "Heute handeln"
        self.assertIn("Heute handeln", html)
        self.assertIn("Versorgung", html)

    def test_analysen(self):
        html = analyseseiten.seite_analysen(self.con, self.k, T, "tok", "bilanz", {})
        self.assertIn("Erfolgsquote", reiter_titel(html))
        self.waehle("ordnung")
        html = analyseseiten.seite_analysen(self.con, self.k, T, "tok", "bilanz", {})
        self.assertNotIn("Erfolgsquote", reiter_titel(html))
        self.assertIn("Zeitstrahl", html)                                              # Unterseite der Leiste bleibt
        html = analyseseiten.seite_analysen(self.con, self.k, T, "tok", "erfolg", {})
        self.assertIn(HINWEIS, html)
        self.assertIn("Erfolgsquote", reiter_titel(html))

    def test_produktion(self):
        html = produktionseiten.seite_produktion(self.con, self.k, T, "tok", "rezepte", {})
        self.assertIn("Rezepte · Handel", html)
        self.assertIn("<b>Lohnt</b>", html)
        self.waehle("ordnung")
        html = produktionseiten.seite_produktion(self.con, self.k, T, "tok", "rezepte", {})
        self.assertIn("Rezepte · Eigenbedarf", html)
        self.assertNotIn("<b>Lohnt</b>", html)
        self.assertNotIn("Mit gekauften Zutaten", html)
        self.assertNotIn(HINWEIS, html)
        html = produktionseiten.seite_produktion(self.con, self.k, T, "tok", "rezepte", {"zweck": "handel"})
        self.assertIn(HINWEIS, html)
        self.assertIn("Rezepte · Handel", html)
        self.assertIn("<b>Lohnt</b>", html)
        self.assertIn("Chargen", reiter_titel(html))                                   # die Reiter der Produktion bleiben


class LaufendeSeite(Grundlage):
    """Die Seite im Server: jede Adresse antwortet, mit und ohne Wahl."""

    ADRESSEN = ("/", "/handeln", "/handeln?r=kaufen", "/handeln?r=herstellen", "/handeln?r=chancen", "/chancen", "/analysen", "/analysen?r=erfolg",
                "/produktion", "/produktion?zweck=handel", "/lager", "/listen", "/versorgung", "/datenstand", "/einrichtung", "/zeitstrahl", "/system")

    def hole(self, basis, pfad):
        r = urllib.request.urlopen(basis + pfad, timeout=60)
        self.assertEqual(r.status, 200, pfad)
        return r.read().decode("utf8")

    def test_mit_und_ohne_wahl(self):
        srv = server.starte(self.k, port=0)
        try:
            basis = "http://127.0.0.1:%d" % srv.server_address[1]
            ohne = {p: self.hole(basis, p) for p in self.ADRESSEN}
            self.waehle("ordnung")
            mit = {p: self.hole(basis, p) for p in self.ADRESSEN}
        finally:
            srv.shutdown()
            srv.server_close()
        for p in self.ADRESSEN:
            self.assertNotIn(HINWEIS, ohne[p], p)
        for p in ("/handeln?r=kaufen", "/handeln?r=herstellen", "/handeln?r=chancen", "/chancen", "/analysen?r=erfolg", "/produktion?zweck=handel"):
            self.assertIn(HINWEIS, mit[p], p)
        for p in ("/", "/handeln", "/analysen", "/produktion", "/lager", "/listen", "/versorgung", "/datenstand", "/einrichtung", "/zeitstrahl", "/system"):
            self.assertNotIn(HINWEIS, mit[p], p)
        self.assertEqual(reiter_titel(ohne["/handeln"])[:2], ["Alle", "Kaufen"])
        self.assertEqual(reiter_titel(mit["/handeln"]), ["Alle", "Verkaufen", "Prüfen"])
        self.assertNotIn("Erfolgsquote", reiter_titel(mit["/analysen"]))
        self.assertIn("Rezepte · Eigenbedarf", mit["/produktion"])
        self.assertIn('href="/einrichtung">Einrichtung</a>', mit["/system"])
        self.assertIn('<a class="an" href="/einrichtung">Einrichtung</a>', mit["/einrichtung"])
        self.assertIn("Gilt: <b>Ordnung", mit["/einrichtung"])


if __name__ == "__main__":
    unittest.main()
