"""Paket D (Autonomie, doku\\Autonomie-Marktquelle-2026-12-01.md Abschnitt 6): Anzeige und Rueckblicke ohne TSM.

Mit TSM bleiben die Texte wie bisher ("unser AH, je Stueck, TSM"). Ohne TSM nennen sie die Herkunft (Marktanbieter, deine Pruefung,
eigene Verkaeufe) und die Guete ("geschaetzt", Grund als Titeltext). Der Preisverlauf kommt dann aus den Stundenpunkten des
Marktanbieters; Probekonto und Versuch sagen "Noch nicht: braucht die TSM-Preisdatei"; Stand.md laeuft und nennt die Quelle.
"""

import datetime
import time
import unittest
from unittest import mock

from handel import abfragen, bericht
from handel.auswertung import lager, papier, versuch
from handel.fenster import analyseseiten, karten, marktansicht
from tests import hilfe
from tests.test_marktquelle import REALM, fuelle_tsm, kennzahl, oeff_markt, oeff_punkt, oeff_stand

JETZT = int(time.time())        # lager.Markt rechnet die Frische gegen die Uhr
TAG = 86400


def posten(zeile, menge=5):
    p = lager.bewerte_posten(zeile, menge)
    p.update(orte={("Rob-Realm", "tasche"): menge}, verkaeufe=(0, 0))
    return p


class Grundlage(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("anzeige_herkunft")
        with self.con:
            for nr in (100, 200):
                self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?, ?)", (nr, "i:%d" % nr))
                self.con.execute("INSERT INTO item (item_nr, name, vendor_sell, erste_sichtung, letzte_sichtung) VALUES (?, ?, 100, ?, ?)",
                                 (nr, "Ding %d" % nr, JETZT, JETZT))
            self.mid = oeff_markt(self.con, self.k)
        self.fehler = []
        self.wache = mock.patch("handel.protokoll.fehler", side_effect=lambda *a, **k: self.fehler.append(a))
        self.wache.start()

    def tearDown(self):
        self.wache.stop()
        hilfe.raeume_auf(self.con, self.ordner)

    def oeffentlich(self, stunden=30):
        """Stundenpunkte und Kennzahl des Marktanbieters fuer i:100 (juengster Stand vor 10 Minuten)."""
        with self.con:
            oeff_stand(self.con, self.mid, JETZT - 600)
            for h in range(stunden):
                oeff_punkt(self.con, self.mid, 100, JETZT - 600 - h * 3600, 8800 + h, menge=20, p10=9100)
            kennzahl(self.con, self.mid, 100, JETZT - 600, 10500, 12100, 33.0, tage=3)

    def ohne_tsm(self):
        self.k["markt"]["ohne_tsm"] = True


class Herkunft(Grundlage):
    def test_woerter_und_alte_zeilen(self):
        self.assertEqual(abfragen.herkunft({"min": 5}, "min"), ("TSM", False, None))          # alte Form gilt als TSM
        z = dict(herkunft={"min": "oeffentlich", "vpt": "eigen", "n": None, "akt": "tsm"}, guete={"min": "geschaetzt", "vpt": "geschaetzt", "akt": "geschaetzt"},
                 grund={"min": "Marktstand ist 4 Stunden alt", "akt": "Preisdatei (TSM) ist 8 Stunden alt"})
        self.assertEqual(abfragen.herkunft(z, "min"), ("Marktanbieter", True, "Marktstand ist 4 Stunden alt"))
        self.assertEqual(abfragen.herkunft(z, "vpt")[0], "eigene Verkäufe")
        self.assertEqual(abfragen.herkunft(z, "akt"), ("TSM", False, "Preisdatei (TSM) ist 8 Stunden alt"))   # alter TSM-Stand: kein Zusatz
        self.assertEqual(abfragen.herkunft(z, "n")[0], "TSM")
        self.assertIsNone(abfragen.herkunft(z, "n", tsm_da=False)[0])
        self.assertEqual(abfragen.herkunft_text(z, "min"), "Marktanbieter, geschätzt")
        self.assertEqual(abfragen.herkunft_text(dict(herkunft={"min": "scan"}, guete={"min": "gemessen"}), "min"), "deine Prüfung")

    def test_warum_mit_tsm_wie_bisher(self):
        with self.con:
            fuelle_tsm(self.con, JETZT - 1800)
        markt = lager.Markt(self.con, self.k)
        html = karten.warum(posten(markt.zeile("i:100")), markt, JETZT)
        self.assertEqual(html.count("unser AH, je Stück, TSM"), 3)
        self.assertIn("Region, Mittel je Auktionshaus, Stück", html)
        self.assertNotIn("Marktanbieter", html)
        self.assertNotIn("geschätzt", html)
        # seit D-1 ohne karten.evidenz_text (Satz der alten Aktionskarte); die Herkunft der Verkaufszahl kommt aus abfragen.herkunft_text
        self.assertEqual(abfragen.herkunft_text(posten(markt.zeile("i:100")), "vpt"), "TSM")

    def test_warum_ohne_tsm_nennt_herkunft_und_guete(self):
        self.oeffentlich()
        self.ohne_tsm()
        markt = lager.Markt(self.con, self.k)
        z = markt.zeile("i:100")
        self.assertEqual(z["herkunft"]["min"], "oeffentlich")
        html = karten.warum(posten(z), markt, JETZT)
        self.assertNotIn("je Stück, TSM<", html)
        self.assertIn("unser AH, je Stück, Marktanbieter", html)
        self.assertIn("unser AH, je Stück, Marktanbieter, <span title='Wert des Marktanbieters, auf TSM geeicht", html)
        self.assertIn("<span title='Verkaufszahl geschätzt aus Angeboten", html)            # Grund als Titeltext
        self.assertEqual(abfragen.herkunft_text(posten(z), "vpt", False), "Marktanbieter, geschätzt")   # seit D-1 statt karten.evidenz_text
        self.assertNotIn("Region, Mittel je Auktionshaus", html)


class Verlauf(Grundlage):
    def test_ohne_tsm_staende_aus_dem_marktanbieter(self):
        self.oeffentlich(stunden=5)
        for konfig in (None, self.k):
            reihe = abfragen.verlauf(self.con, REALM, "i:100", konfig=konfig)
            self.assertEqual(len(reihe), 5)
            self.assertEqual([r["min"] for r in reihe], [8804, 8803, 8802, 8801, 8800])
            self.assertEqual(set(reihe[0]), {"zeit", "stand_id", "ausgewertet", "da", "min", "n", "akt", "quelle"})
            self.assertEqual((reihe[-1]["akt"], reihe[-1]["n"], reihe[-1]["quelle"]), (9100, 20, "oeffentlich"))
        self.assertEqual(abfragen.lage(reihe)["status"], "angeboten")
        self.assertEqual(abfragen.verlauf(self.con, REALM, "i:200"), [])
        self.assertEqual(abfragen.verlauf(self.con, REALM, "p:5:1"), [])

    def test_mit_tsm_staenden_wie_bisher(self):
        self.oeffentlich(stunden=5)
        with self.con:
            fuelle_tsm(self.con, JETZT - 1800)
        reihe = abfragen.verlauf(self.con, REALM, "i:100", konfig=self.k)
        self.assertEqual(len(reihe), 1)
        self.assertNotIn("quelle", reihe[0])
        self.assertEqual(reihe[0]["min"], 9000)


class Rueckblicke(Grundlage):
    def test_probekonto_und_versuch_noch_nicht(self):
        self.oeffentlich()
        self.assertFalse(papier.bereit(self.con, self.k))
        html = analyseseiten.seite_analysen(self.con, self.k, JETZT, "tok", "probe", {})
        self.assertIn("Noch nicht: braucht die TSM-Preisdatei.", html)
        with self.con:
            self.con.execute("INSERT INTO beobachtung (versuch, gruppe, item, name, bekannt_seit) VALUES ('v1', 'A', 'i:100', 'Ding 100', ?)", (JETZT,))
        kopf = dict(kennung="v1", titel="Raid", grundlinie_bis="2026-12-05", vorfenster=["2026-12-06", "2026-12-08"], nachfenster=["2026-12-09", "2026-12-15"])
        v = versuch.werte_aus(self.con, self.k, kopf, JETZT)
        self.assertEqual(v["status"], "noch nicht")
        self.assertIn("Braucht die TSM-Preisdatei", v["text"])
        with self.con:
            fuelle_tsm(self.con, JETZT - 1800)
        self.assertTrue(papier.bereit(self.con, self.k))
        self.assertNotEqual(versuch.werte_aus(self.con, self.k, kopf, JETZT)["status"], "noch nicht")

    def test_stand_ohne_tsm_laeuft_und_nennt_die_quelle(self):
        self.oeffentlich()
        for ohne in (False, True):
            self.k["markt"]["ohne_tsm"] = ohne
            d = bericht.baue(self.con, self.k, JETZT)
            self.assertEqual(bericht.pruefe(d), [])
            self.assertFalse(d["papierkonto"]["bereit"])
            self.assertNotIn("TSM-App", str(d["felder"]))
            md = bericht.als_markdown(d)
            self.assertIn("Quelle der Preise: ", md)
            self.assertIn("Noch nicht: braucht die TSM-Preisdatei.", md)
            jahr, kw, _ = datetime.date.fromtimestamp(JETZT).isocalendar()
            woche = bericht.woche_text(self.con, self.k, jahr, kw, JETZT)
            self.assertIn("Noch nicht: braucht die TSM-Preisdatei.", woche)
            self.assertIn("Stundenpunkte des Marktanbieters", bericht.frage_text(self.con, self.k, "i:100", JETZT))
        self.assertIn("Marktanbieter", d["kopf"]["preisquelle"])

    def test_stand_mit_tsm_ohne_neue_zeilen(self):
        with self.con:
            fuelle_tsm(self.con, JETZT - 1800)
        d = bericht.baue(self.con, self.k, JETZT)
        self.assertTrue(d["papierkonto"]["bereit"])
        self.assertIs(d["felder"], bericht.FELDER)
        md = bericht.als_markdown(d)
        self.assertNotIn("Quelle der Preise", md)
        self.assertNotIn("Noch nicht", md)


class Seiten(Grundlage):
    def test_markt_und_item_ohne_tsm(self):
        self.oeffentlich()
        self.ohne_tsm()
        item = marktansicht.seite_item(self.con, self.k, JETZT, "tok", "", {"s": "i:100"})
        self.assertIn("Marktwerte", item)
        self.assertIn("Stundenpunkte des Marktanbieters", item)
        self.assertNotIn("Preisdatei (TSM)", item)
        self.assertNotIn("Aktueller Wert (TSM)", item)
        markt = marktansicht.seite_markt(self.con, self.k, JETZT, "tok", "suche", {"q": "Ding"})
        self.assertIn("Mindestpreis (Marktanbieter", markt)
        self.assertNotIn("Preisdatei: Mindestpreis", markt)
        self.assertNotIn("nicht gegen TSM geprüft: keine Hinweise", markt)
        self.assertIn("Ohne TSM-Preisdatei", markt)
        self.assertEqual(self.fehler, [])                 # kein Teil der Seiten ist ausgefallen

    def test_markt_mit_tsm_wie_bisher(self):
        self.oeffentlich()
        with self.con:
            fuelle_tsm(self.con, JETZT - 1800)
        markt = marktansicht.seite_markt(self.con, self.k, JETZT, "tok", "suche", {"q": "Ding"})
        self.assertIn("Preisdatei: Mindestpreis", markt)
        self.assertIn("Preisdatei (TSM): Mindestpreis", markt)
        item = marktansicht.seite_item(self.con, self.k, JETZT, "tok", "", {"s": "i:100"})
        self.assertIn("Preisdatei (TSM)", item)
        self.assertNotIn("Stundenpunkte des Marktanbieters", item)
        self.assertEqual(self.fehler, [])


if __name__ == "__main__":
    unittest.main()
