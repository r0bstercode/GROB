"""Markt-Radar der Uebersicht (S17): ausblenden, nicht mehr beobachten, zurueckholen (handel\\auswertung\\radarwahl.py), die
Handelsware-Schwelle, der Block auf der Seite (karten._block_radar) und die Eingabe /radar. Die Kachel "Handelsgold frei" ist weg (S20)."""

import json
import re
import shutil
import unittest
from unittest import mock

from handel.auswertung import radarwahl
from handel.fenster import karten
from handel.sammler import handdateien
from tests import hilfe

T = 1796300000

BEOBACHTUNG = """﻿# Beobachtungsliste (Kommentar bleibt)

[[versuch]]
kennung = "raid-2026-12-09"
ereignis = "raidoeffnung-2026-12-09"
titel = "Test"

[[versuch.gruppe]]
kennung = "A"
name = "Verbrauchsgueter"
items = [
  ["i:13452", "Elixir of the Mongoose"],
  ["i:2901", "Chef's Knife"],   # Kommentar hinter der Zeile
  ["i:13444", "Major Mana Potion"],
]

[[versuch.gruppe]]
kennung = "B"
name = "Zutaten"
items = [
  "i:2901",
  ["i:8846", "Gromsblood"],
]
"""


class Wahl(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("radarwahl")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def spiel(self, nr, item, zeit, art=None):
        with self.con:
            self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (?,?,?,?,?,?)",
                             (nr, art or radarwahl.ART_SPIEL, zeit, "Rob", json.dumps(dict(item=item)), zeit))

    def test_im_spiel_zurueckgeholt(self):
        self.spiel(8, 13444, T)                               # Rechtsklick
        self.spiel(9, 13444, T + 5, radarwahl.ART_SPIEL_EIN)  # "zurückholen" unten in der Radar-Karte
        self.assertEqual(radarwahl.ausgeblendet(self.con), set())
        self.assertEqual(radarwahl.liste(self.con), [])
        # gleiche Sekunde: die Reihenfolge des Einlesens entscheidet
        self.spiel(10, 6049, T + 7)
        self.spiel(11, 6049, T + 7, radarwahl.ART_SPIEL_EIN)
        self.spiel(12, 20424, T + 8, radarwahl.ART_SPIEL_EIN)
        self.spiel(13, 20424, T + 8)
        self.assertEqual(radarwahl.ausgeblendet(self.con), {20424})
        # auch was auf der Seite ausgeblendet wurde, holt ein spaeteres radar_ein zurueck (und umgekehrt die Seite ein spaeteres)
        radarwahl.setze(self.con, 2901, True, T + 9, "Chef's Knife")
        self.spiel(14, 2901, T + 10, radarwahl.ART_SPIEL_EIN)
        self.assertEqual(radarwahl.ausgeblendet(self.con), {20424})
        radarwahl.setze(self.con, 2901, True, T + 11)
        self.assertEqual(radarwahl.ausgeblendet(self.con), {20424, 2901})

    def test_seite_und_spiel_die_juengste_wahl_gilt(self):
        self.assertEqual(radarwahl.ausgeblendet(self.con), set())
        radarwahl.setze(self.con, 2901, True, T, "Chef's Knife")
        self.spiel(8, 13444, T + 10)                          # im Spiel per Rechtsklick
        self.assertEqual(radarwahl.ausgeblendet(self.con), {2901, 13444})
        liste = radarwahl.liste(self.con)
        self.assertEqual([(x["item"], x["quelle"], x["name"]) for x in liste], [(13444, "spiel", ""), (2901, "seite", "Chef's Knife")])
        # auf der Seite zurueckgeholt (spaeter als der Rechtsklick): wieder da; ein noch spaeterer Rechtsklick blendet wieder aus
        radarwahl.setze(self.con, 13444, False, T + 20)
        self.assertEqual(radarwahl.ausgeblendet(self.con), {2901})
        self.spiel(9, 13444, T + 30)
        self.assertEqual(radarwahl.ausgeblendet(self.con), {2901, 13444})
        # kaputte Eintraege stoeren nicht
        with self.con:
            self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (10,?,?,?,?,?)",
                             (radarwahl.ART_SPIEL, T, "Rob", "{kaputt", T))
            self.con.execute("UPDATE meta SET wert='[1,2]' WHERE schluessel=?", (radarwahl.META,))
        self.assertEqual(radarwahl.ausgeblendet(self.con), {13444})

    def test_verarbeite(self):
        with mock.patch.object(type(self.k), "beobachtung", new=property(lambda s: self.ordner / "beobachtung.toml")):
            (self.ordner / "beobachtung.toml").write_bytes(BEOBACHTUNG.encode("utf-8"))
            text = radarwahl.verarbeite(self.con, self.k, "i:2901", "beobachten", "Chef's Knife", T)
            self.assertIn("Aus beobachtung.toml gestrichen.", text)
            roh = (self.ordner / "beobachtung.toml").read_bytes()
            self.assertTrue(roh.startswith(b"\xef\xbb\xbf"))                      # BOM bleibt
            neu = roh.decode("utf-8-sig")
            self.assertNotIn("i:2901", neu)
            self.assertIn("# Beobachtungsliste (Kommentar bleibt)", neu)
            _, zeilen = handdateien.lies_beobachtung(neu)
            self.assertEqual(sorted(z[2] for z in zeilen), ["i:13444", "i:13452", "i:8846"])
            self.assertIn("stand es nicht", radarwahl.verarbeite(self.con, self.k, "i:13510", "beobachten", "", T + 1))
            self.assertEqual(radarwahl.ausgeblendet(self.con), {2901, 13510})
            self.assertEqual(radarwahl.liste(self.con)[1]["art"], "beobachten")
            self.assertIn("Wieder im Markt-Radar", radarwahl.verarbeite(self.con, self.k, "i:2901", "zurueck", "Chef's Knife", T + 2))
            self.assertEqual(radarwahl.ausgeblendet(self.con), {13510})
            # ohne Datei: nur ausgeblendet
            (self.ordner / "beobachtung.toml").unlink()
            self.assertIn("stand es nicht", radarwahl.verarbeite(self.con, self.k, "i:8846", "beobachten", "Gromsblood", T + 3))
        for falsch in (("p:123", "aus"), ("i:0", "aus"), ("i:5", "loeschen")):
            with self.assertRaises(ValueError):
                radarwahl.verarbeite(self.con, self.k, falsch[0], falsch[1], "", T)

    def test_streichen_nur_eindeutige_zeilen(self):
        neu, weg = radarwahl.streiche_beobachtung(BEOBACHTUNG, 2901)
        self.assertEqual(weg, 2)
        self.assertNotIn("Chef", neu)
        self.assertEqual(radarwahl.streiche_beobachtung(BEOBACHTUNG, 999), (BEOBACHTUNG, 0))
        with self.assertRaises(ValueError):
            radarwahl.streiche_beobachtung('items = [["i:1", "a"], ["i:2", "b"]]\n', 2)
        # eine Zeile, die nicht streichbar ist: ausgeblendet wird trotzdem, die Datei bleibt
        with mock.patch.object(type(self.k), "beobachtung", new=property(lambda s: self.ordner / "beobachtung.toml")):
            text = '[[versuch]]\nkennung = "v"\n[[versuch.gruppe]]\nkennung = "A"\nitems = [["i:1", "a"], ["i:2", "b"]]\n'
            (self.ordner / "beobachtung.toml").write_text(text, encoding="utf8")
            meldung = radarwahl.verarbeite(self.con, self.k, "i:2", "beobachten", "b", T)
            self.assertIn("Nicht aus beobachtung.toml gestrichen", meldung)
            self.assertEqual((self.ordner / "beobachtung.toml").read_text(encoding="utf8"), text)
            self.assertEqual(radarwahl.ausgeblendet(self.con), {2})

    def test_handelsware(self):
        with self.con:
            for nr, stapel in ((2901, 1), (13452, 20), (8846, 20)):
                self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?, ?)", (nr + 100000, "i:%d" % nr))
                self.con.execute("INSERT INTO item (item_nr, name, max_stack, vendor_sell, erste_sichtung, letzte_sichtung) VALUES (?,?,?,1,?,?)",
                                 (nr + 100000, "x", stapel, T, T))
        # Einzelstueck faellt weg, zu wenig Umsatz faellt weg, ohne Angaben bleibt es
        self.assertEqual(radarwahl.handelsware(self.con, {2901: 500.0, 13452: 287.0, 8846: 4.9, 777: None}), {13452, 777})
        self.assertEqual(radarwahl.handelsware(self.con, {}), set())
        self.assertEqual(radarwahl.MIN_VERKAUFT_JE_TAG, 5.0)


class Seite(unittest.TestCase):
    RADAR = [dict(schluessel="i:%d" % i, name="Item %d" % i, qualitaet=1, aenderung=0.1 * i, wort="Lagerware", kauf=False, rang=3) for i in (1, 2)]

    def test_hover_knopf_und_ausgeblendet(self):
        aus = [dict(item=2901, schluessel="i:2901", name="Chef's Knife", zeit=T, art="beobachten", quelle="seite"),
               dict(item=7, schluessel="i:7", name="", zeit=T, art="aus", quelle="spiel")]
        html = karten._block_radar(hilfe.konfig(), None, self.RADAR, "tok", aus)
        self.assertEqual(html.count("<details class='radar-wahl'>"), 2)
        self.assertEqual(html.count("<button name='was' value='aus'"), 2)
        self.assertEqual(html.count("<button name='was' value='beobachten'"), 2)
        self.assertIn("<input type='hidden' name='token' value='tok'><input type='hidden' name='item' value='i:1'>", html)
        self.assertIn("<summary>Ausgeblendet (2)</summary>", html)
        self.assertEqual(html.count("<button name='was' value='zurueck'"), 2)
        self.assertIn("nicht mehr beobachten", html)
        self.assertIn("im Spiel ausgeblendet", html)
        self.assertIn("Chef&#x27;s Knife", html)
        self.assertEqual(set(re.findall(r"action='([^']*)'", html)), {"/radar"})
        # nur Ausgeblendetes, kein Radar: der Block steht trotzdem, mit dem Satz statt der Tabelle
        nur = karten._block_radar(hilfe.konfig(), None, [], "tok", aus[:1])
        self.assertIn("Nichts, das dich betrifft", nur)
        self.assertIn("Ausgeblendet (1)", nur)
        self.assertEqual(karten._block_radar(hilfe.konfig(), None, [], "tok", []), "")
        # ohne Token (Export, Muster): keine Knoepfe
        self.assertNotIn("<form", karten._block_radar(hilfe.konfig(), None, self.RADAR))

    def test_kein_handelsgold_mehr(self):
        self.assertFalse(hasattr(karten, "_kachel_handel"))
        self.assertNotIn("Handelsgold", karten.seite_jetzt.__code__.co_consts)


class Eingabe(unittest.TestCase):
    """Die Eingabe /radar am Server: mit Token, schreibt die Wahl, leitet zur Uebersicht."""

    def test_post(self):
        import http.client
        import urllib.parse
        from handel.fenster import server as serverm
        con, k, ordner = hilfe.neue_db("radar_post")
        con.close()
        s = serverm.starte(k, port=0)
        try:
            port = s.server_address[1]
            for token, erwartet in (("falsch", 403), (s.token, 303)):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                body = urllib.parse.urlencode(dict(token=token, item="i:2901", was="aus", name="Chef's Knife"))
                c.request("POST", "/radar", body, {"Content-Type": "application/x-www-form-urlencoded", "Host": "127.0.0.1:%d" % port})
                r = c.getresponse()
                self.assertEqual(r.status, erwartet)
                if erwartet == 303:
                    self.assertEqual(r.getheader("Location"), "/")
                c.close()
            from handel.daten import db as dbm
            con = dbm.verbinde(k.db_pfad, nur_lesen=True)
            try:
                self.assertEqual(radarwahl.ausgeblendet(con), {2901})
            finally:
                con.close()
        finally:
            s.shutdown()
            s.server_close()
            shutil.rmtree(ordner, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
