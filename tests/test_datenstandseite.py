"""Seite Datenstand (/datenstand, VT7f): Leerzustand, eigene und fremde Daten, ein Abgleich mit Ausnahme, Marktvergleich nur auf
Anforderung, lesende Verbindung (wie der Server), fehlende Tabellen."""

import json
import re
import unittest
from unittest import mock

from handel.daten import db as dbm
from handel.fenster import datenstandseiten as dss, seiten
from handel.sammler import charaktere, eigen_bestand, eigen_buch, eigen_rezepte, syndicator
from tests import hilfe
from tests.test_eigen_bestand import db_aus

T = 1796100000
JETZT = T + 3600


def text(html):
    """Sichtbarer Text der Seite (ohne Stil, Skript und Tags), Leerraum zusammengezogen."""
    h = re.sub(r"<style>.*?</style>|<script.*?</script>", "", html, flags=re.S)
    return " ".join(re.sub(r"<[^>]+>", " ", h).replace("&nbsp;", " ").split())


def zeile_von(html, kennung, anfang):
    """Der Text der Tabellenzeile, deren erste Zelle mit anfang beginnt, aus der Tabelle mit id=kennung."""
    teil = html.split("id='%s'" % kennung, 1)[1].split("</section>", 1)[0]
    for tr in re.findall(r"<tbody><tr>(.*?)</tr>", teil, flags=re.S) + re.findall(r"<tr>(.*?)</tr>", teil, flags=re.S):
        t = text(tr)
        if t.startswith(anfang):
            return t
    raise AssertionError("keine Zeile %r in %s" % (anfang, kennung))


class Basis(unittest.TestCase):
    def setUp(self):
        self.con, self.konfig, self.ordner = hilfe.neue_db("datenstandseite")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def seite(self, **q):
        return dss.seite_datenstand(self.con, self.konfig, JETZT, None, "", q)


class Leerzustand(Basis):
    def test_leere_datenbank(self):
        h = self.seite()
        t = text(h)
        self.assertIn("<h1>Datenstand</h1>", h)
        self.assertIn("0 von 8 voll", t)
        self.assertIn("Tipp:", t)
        # Prüfliste fürs Spiel: die Schritte und /reload
        self.assertIn("Die eigene Erfassung im Addon ist neu", t)
        for wort in ("Die Bank öffnen.", "Den Briefkasten öffnen.", "Reiter „Auktionen“", "Jedes Berufsfenster", "Beim Händler etwas verkaufen.", "/reload"):
            self.assertIn(wort, t)
        self.assertIn("noch kein Charakter bekannt", t)
        # Beweis: jedes Thema mit Leerzustand, keins als Fehler
        self.assertEqual(zeile_von(h, "datenstand-beweis", "Bestand").count("noch keine eigenen Daten"), 1)
        self.assertIn("noch keine eigenen Daten", zeile_von(h, "datenstand-beweis", "Gelernte Rezepte"))
        self.assertIn("noch keine eigenen Daten", zeile_von(h, "datenstand-beweis", "Buchhaltung"))
        self.assertIn("noch nicht eingelesen", zeile_von(h, "datenstand-beweis", "Items und alle Rezepte"))
        self.assertIn("nichts zu vergleichen", zeile_von(h, "datenstand-beweis", "Marktwerte ohne TSM"))
        self.assertNotIn("nicht verfügbar", t)
        self.assertNotIn("lässt sich gerade nicht", t)
        # Quellen: fremde Addons sind freiwillig, das eigene fehlt
        self.assertIn("nicht vorhanden", zeile_von(h, "datenstand-quellen", "Syndicator"))
        self.assertIn("noch nicht gesehen", zeile_von(h, "datenstand-quellen", "GROB"))
        # ohne Skript vollständig lesbar, keine fremden Skripte
        self.assertEqual(text(seiten.ohne_skript(h)), t)
        self.assertNotIn("<script src", h)

    def test_charakter_bekannt_aber_nichts_gesehen(self):
        with self.con:
            charaktere.merke(self.con, "Tom Eiche", "PvP", T, "syndicator")
            self.con.execute("INSERT INTO charakter_beruf (charakter, beruf, rang, max, quelle, zeit) VALUES ('Tom Eiche-PvP', 'Blacksmithing', 300, 300, 'fojji', ?)", (T,))
            self.con.execute("INSERT INTO charakter_beruf (charakter, beruf, rang, max, quelle, zeit) VALUES ('Tom Eiche-PvP', 'Fishing', 300, 300, 'fojji', ?)", (T,))
        h = self.seite()
        z = zeile_von(h, "datenstand-spiel", "Tom Eiche")
        self.assertEqual(z.count("offen"), 6)                     # Einloggen, Bank, Briefkasten, Auktionen, Berufsfenster, Händler
        self.assertIn("Schmiedekunst", z)
        self.assertNotIn("Angeln", z)                             # Sammelberuf ohne Fenster
        self.assertIn("Die Bank von Tom Eiche einmal öffnen", zeile_von(h, "datenstand-beweis", "Bestand"))
        self.assertIn("Berufsfenster Schmiedekunst", zeile_von(h, "datenstand-beweis", "Gelernte Rezepte"))
        self.assertIn("Mit Tom Eiche beim Händler", zeile_von(h, "datenstand-beweis", "Buchhaltung"))
        # der Tipp fuer die eigene Erfassung, wenn die Uebersicht keinen hat (alle Bereiche voll dank fremder Addons)
        u = dict(bereiche=[], zaehler={"voll": 0, "eingeschraenkt": 0, "noch_nicht": 0}, tipp=None, satz="")
        with mock.patch.object(dss.ds, "uebersicht", return_value=u):
            t = text(self.seite())
        self.assertIn("Tipp: Mit Tom Eiche: einloggen, Bank öffnen, Briefkasten öffnen, im Auktionshaus den Reiter Auktionen öffnen, …; danach /reload.", t)

    def test_fehlende_tabellen(self):
        with self.con:
            for t in ("charakter_beruf", "bestand", "bestand_aufnahme", "gold_stand", "addon_eintrag", "datei_version"):
                self.con.execute("DROP TABLE IF EXISTS %s" % t)
        t = text(self.seite())
        self.assertIn("Datenstand", t)
        self.assertIn("Ersetzt die eigene Erfassung", t)


class MitDaten(Basis):
    def setUp(self):
        super().setUp()
        with self.con:
            charaktere.merke(self.con, "Tom Eiche", "PvP", T, "syndicator")
            # Syndicator: Bank gleich, Taschen etwas anders
            fremd = [dict(ort="tasche", platz="1:1", item_id=2589, item="i:2589", menge=25), dict(ort="tasche", platz="1:2", item_id=6948, item="i:6948", menge=1),
                     dict(ort="bank", platz="1:1", item_id=2592, item="i:2592", menge=10)]
            syndicator.speichere_aufnahme(self.con, "syndicator", "Tom Eiche-PvP", fremd, None, T - 50, T)
            eigen_bestand.richte_ein(self.con)
            eigen_bestand.uebernimm(self.con, self.konfig, db_aus(), None, T, T + 10)
            # Buchhaltung: ein Händlerverkauf bei TSM und im Addon
            eigen_buch.richte_ein(self.con)
            for nr, (art, zeit, inhalt) in enumerate((("goldstand", T - 1000, dict(kupfer=5)),
                                                      ("haendler_verkauf", T + 4001, dict(item=2589, menge=5, kupfer=13, gesamt=65))), 1):
                self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit, generation) VALUES (?,?,?,?,?,?,?)",
                                 (nr, art, zeit, "Tom Eiche", json.dumps(inhalt), zeit, "g1"))
            self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, doppel, quantity, bekannt_seit) "
                             "VALUES ('PvP','verkauf','i:2589',5,13,'Merchant','Tom Eiche',?, 'Vendor',0,5,?)", (T + 4000, T + 4000))
            eigen_buch.baue(self.con, self.konfig, T + 10 ** 5)
            # Rezepte: ein Beruf, ein Rezept, das auch FojjiCore kennt
            eigen_rezepte.richte_ein(self.con)
            self.con.execute("INSERT INTO charakter_beruf (charakter, beruf, rang, max, quelle, zeit) VALUES ('Tom Eiche-PvP', 'Blacksmithing', 300, 300, 'fojji', ?)", (T,))
            self.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, bekannt_seit) VALUES (2660, 'Blacksmithing', 'Rough Sharpening Stone', 'i:2862', ?)", (T,))
            self.con.execute("INSERT INTO rezept_zutat (zauber, item, menge) VALUES (2660, 'i:2835', 1)")
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (2660, 'Tom--00B1C2D3', ?)", (T,))
            self.con.execute("INSERT INTO eigen_beruf (charakter, beruf, besitzer, rang, max, voll, fenster_zeit, uebernommen) "
                             "VALUES ('Tom Eiche-PvP', 'Blacksmithing', 'Tom--00B1C2D3', 300, 300, 1, ?, ?)", (T, T))
            self.con.execute("INSERT INTO eigen_rezept (besitzer, zauber, beruf, zutaten, zeit) VALUES ('Tom--00B1C2D3', 2660, 'Blacksmithing', ?, ?)",
                             (json.dumps({"i:2835": 1}), T))

    def test_urteile(self):
        h = self.seite()
        t = text(h)
        bestand = zeile_von(h, "datenstand-beweis", "Bestand")
        self.assertRegex(bestand, r"\d+ von \d+ Items gleich")
        self.assertIn("stimmt überein", zeile_von(h, "datenstand-beweis", "Gelernte Rezepte"))
        self.assertIn("stimmt überein", zeile_von(h, "datenstand-beweis", "Buchhaltung"))
        self.assertIn("Beispiele für Unterschiede", t)            # Aufklappzeile des Bestands
        self.assertIn("weicht ab", t)
        self.assertIn("stimmt", t)
        # Prüfliste: Tom Eiche hat alles außer nichts offen; Lager Dienst nur Taschen
        rob = zeile_von(h, "datenstand-spiel", "Tom Eiche")
        self.assertNotIn("offen", rob)
        liefer = zeile_von(h, "datenstand-spiel", "Lager Dienst")
        self.assertEqual(liefer.count("offen"), 3)                 # Briefkasten, Auktionen, Händler; die Bank ist im Beispiel gelesen (leer)
        self.assertNotIn("Die eigene Erfassung im Addon ist neu", t)
        self.assertIn("2 von 5 bestätigt", t)

    def test_lesende_verbindung_wie_der_server(self):
        self.con.close()
        self.con = dbm.verbinde(self.konfig.db_pfad, nur_lesen=True)
        h = self.seite()
        self.assertIn("stimmt überein", zeile_von(h, "datenstand-beweis", "Buchhaltung"))
        self.assertNotIn("nicht verfügbar", text(h))

    def test_abgleich_mit_ausnahme(self):
        with mock.patch.object(eigen_bestand, "abgleich", side_effect=RuntimeError("kaputt")):
            h = self.seite()
        bestand = zeile_von(h, "datenstand-beweis", "Bestand")
        self.assertIn("nicht verfügbar", bestand)
        self.assertIn("RuntimeError", bestand)
        self.assertIn("stimmt überein", zeile_von(h, "datenstand-beweis", "Buchhaltung"))     # die anderen Themen bleiben

    def test_uebersicht_und_quellen_mit_ausnahme(self):
        with mock.patch.object(dss.ds, "uebersicht", side_effect=ValueError("x")), \
                mock.patch.object(dss.abfragen, "quellen_zustand", side_effect=KeyError("y")):
            t = text(self.seite())
        self.assertIn("Die Übersicht lässt sich gerade nicht anzeigen (ValueError)", t)
        self.assertIn("Die Liste der Quellen lässt sich gerade nicht anzeigen (KeyError)", t)
        self.assertIn("Ersetzt die eigene Erfassung", t)


class Spieldaten(Basis):
    def test_spieldaten_gegen_tsm_und_fojji(self):
        from handel.sammler import spieldaten
        spieldaten.richte_ein(self.con)
        with self.con:
            self.con.execute("INSERT INTO spiel_item (item_id, name, max_stack, vendor_sell, quality, build) VALUES (2589, 'Linen Cloth', 20, 13, 1, '1')")
            self.con.execute("INSERT INTO spiel_item (item_id, name, max_stack, vendor_sell, quality, build) VALUES (2592, 'Wool Cloth', 20, 33, 1, '1')")
            for nr, (s, name, verkauf) in enumerate((("i:2589", "Linen Cloth", 13), ("i:2592", "Wool Cloth", 99)), 1):
                self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?, ?)", (nr, s))
                self.con.execute("INSERT INTO item (item_nr, name, max_stack, vendor_sell, quality, erste_sichtung, letzte_sichtung) VALUES (?,?,20,?,1,?,?)",
                                 (nr, name, verkauf, T, T))
            self.con.execute("INSERT INTO spiel_rezept (zauber, beruf, name, produkt, build) VALUES (2660, 'blacksmithing', 'Rough Sharpening Stone', 'i:2862', '1')")
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, bekannt_seit) VALUES (2660, 'blacksmithing', 'Rough Sharpening Stone', 'i:2862', ?)", (T,))
        h = self.seite()
        z = zeile_von(h, "datenstand-beweis", "Items und alle Rezepte")
        self.assertIn("Items 88 % gleich, Rezepte 100 % gleich", z)          # 7 von 8 Itemwerten gleich (ein Händlerpreis anders)
        self.assertIn("Items gegen TSM", text(h))


class Marktvergleich(Basis):
    ERGEBNIS = dict(items=3, groessen={"mv14": dict(n=3, median=1.05, p10=0.9, p90=1.2, in_10=0.67, in_25=1.0, faktor_2=1.0), "vpt": dict(n=0)},
                    vpt_rang=0.81, chance_gleich=(2, 3), chance_fehler=0.05, herkunft_ohne_tsm={"mv14": {"oeffentlich": 2, "fehlt": 1}})

    def test_nur_auf_anforderung(self):
        with mock.patch.object(dss, "_tsm_preise_da", return_value=True), \
                mock.patch.object(dss.marktquelle, "abgleich", return_value=self.ERGEBNIS) as ab:
            h = self.seite()
            self.assertEqual(ab.call_count, 0)
            self.assertIn("nicht gerechnet", zeile_von(h, "datenstand-beweis", "Marktwerte ohne TSM"))
            self.assertIn("/datenstand?markt=1", h)
            h = self.seite(markt="1")
            self.assertEqual(ab.call_count, 1)
        z = zeile_von(h, "datenstand-beweis", "Marktwerte ohne TSM")
        self.assertIn("Normalpreis: 100 % nah dran", z)
        self.assertIn("bei 2 von 3 Items gleich", z)
        self.assertIn("Woher die Werte ohne TSM kommen", text(h))
        self.assertNotIn('http-equiv="refresh"', h)               # die teure Rechnung laeuft nicht alle fuenf Minuten von selbst

    def test_ausnahme_im_marktvergleich(self):
        with mock.patch.object(dss, "_tsm_preise_da", return_value=True), \
                mock.patch.object(dss.marktquelle, "abgleich", side_effect=ZeroDivisionError()):
            h = self.seite(markt="1")
        self.assertIn("nicht verfügbar", zeile_von(h, "datenstand-beweis", "Marktwerte ohne TSM"))


if __name__ == "__main__":
    unittest.main()
