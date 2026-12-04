"""Wahl nach Kostenstrategie (CA5): je wahl_gruppe ein Item, drei Strategien, Klasse und Zone, Preise aus der Datenbank."""

import copy
import unittest

from handel import konfig as konfigm
from handel.auswertung import buffwahl, lager
from handel.sammler import preisdatei, tsm
from tests import hilfe

PROFILE = [dict(kennung="raid", name="Raid", rang=1, einheit="Abend", einheiten_je_woche=1),
           dict(kennung="dungeon", name="Dungeon", rang=2, einheit="Run", einheiten_je_woche=3)]


def item(id, name, rang, dauer=60, gruppe="nahkampf/Flask", verbrauch=None, **mehr):
    """Ein Katalogeintrag wie nach versorgung.pruefe und dem Aufklappen der Pakete."""
    e = dict(name=name, id=id, platz="Flask", wirkung={}, dauer_min=dauer, ausschluss=gruppe, cooldown=None, nach_tod="verloren",
             im_raid="ja", herkunft="ah", gebunden=False, beleg="vermutet", quelle="", mindest=None, ziel=None, hoechst=None,
             geprueft=False, aus_katalog=True, wahl_gruppe=gruppe, wahl_rang=rang,
             verbrauch=verbrauch if verbrauch is not None else ({"dungeon": 1} if rang == 0 else {"raid": 0, "dungeon": 0}))
    e.update(mehr)
    return e


def katalog(*items):
    stein = dict(name="Dense Sharpening Stone", id=12404, platz="Waffenstein", wirkung={}, dauer_min=30, verbrauch={"raid": 4},
                 ausschluss=None, nach_tod="bleibt", im_raid="ja")
    return dict(allgemein={}, profile=copy.deepcopy(PROFILE), items=list(items) + [stein], fehler=[], plaetze=["Flask", "Waffenstein"])


# Drei Flasks: A stark und teuer, B einen Rang dahinter, C zwei Raenge dahinter. Preise je Stunde: A 100, B 60, C 48.
A, B, C = 1001, 1002, 1003
PREISE = {A: 200, B: 60, C: 24}


def drei():
    return katalog(item(A, "Flask A", 0, dauer=120), item(B, "Flask B", 1, dauer=60), item(C, "Flask C", 2, dauer=30))


class WaehleTest(unittest.TestCase):
    def test_jede_strategie_waehlt_anders(self):
        # maximum: A (Rang 0). sparsam: C (48 je Stunde). preis-leistung mit Aufschlag 0,5: A 100, B 60 x 1,5 = 90, C 48 x 2 = 96 -> B.
        self.assertEqual(buffwahl.AUFSCHLAG_JE_RANG, 0.5)
        k = drei()
        vorher = copy.deepcopy(k)
        aus = {s: buffwahl.waehle(k, PREISE, s) for s in buffwahl.STRATEGIEN}
        self.assertEqual(k, vorher)                                    # Eingabe unveraendert
        self.assertEqual({s: [g["gewaehlt_id"] for g in e["gruende"]] for s, e in aus.items()},
                         {"maximum": [A], "sparsam": [C], "preis-leistung": [B]})
        for s, e in aus.items():
            je = {x["id"]: x["verbrauch"] for x in e["katalog"]["items"]}
            wahl = e["gruende"][0]["gewaehlt_id"]
            for i in (A, B, C):                                        # genau einer traegt den Verbrauch von Rang 0
                self.assertEqual(je[i], {"dungeon": 1} if i == wahl else {"raid": 0, "dungeon": 0}, (s, i))
            self.assertEqual(je[12404], {"raid": 4})                   # ohne wahl_gruppe unveraendert
            self.assertEqual(e["katalog"]["items"][3], vorher["items"][3])
        self.assertIn("stärkste passende Wahl", aus["maximum"]["gruende"][0]["text"])
        self.assertIn("am wenigsten", aus["sparsam"]["gruende"][0]["text"])
        self.assertIn("je Stunde Wirkung am wenigsten kostet (48c)", aus["sparsam"]["gruende"][0]["text"])
        self.assertIn("deutlich billiger", aus["preis-leistung"]["gruende"][0]["text"])
        self.assertTrue(aus["maximum"]["gruende"][0]["text"].startswith("nahkampf/Flask: Flask A, "))

    def test_aufschlag_ist_einstellbar(self):
        alt = buffwahl.AUFSCHLAG_JE_RANG
        try:
            buffwahl.AUFSCHLAG_JE_RANG = 0.0                           # nur der Preis zaehlt: wie sparsam
            self.assertEqual(buffwahl.waehle(drei(), PREISE, "preis-leistung")["gruende"][0]["gewaehlt_id"], C)
            buffwahl.AUFSCHLAG_JE_RANG = 2.0                           # B 180, C 240: A bleibt
            self.assertEqual(buffwahl.waehle(drei(), PREISE, "preis-leistung")["gruende"][0]["gewaehlt_id"], A)
        finally:
            buffwahl.AUFSCHLAG_JE_RANG = alt

    def test_eigener_bestand_als_preis_null(self):
        p = {**PREISE, B: 0}
        self.assertEqual(buffwahl.waehle(drei(), p, "sparsam")["gruende"][0]["gewaehlt_id"], B)
        self.assertEqual(buffwahl.waehle(drei(), p, "preis-leistung")["gruende"][0]["gewaehlt_id"], B)
        self.assertEqual(buffwahl.waehle(drei(), p, "maximum")["gruende"][0]["gewaehlt_id"], A)

    def test_ohne_preis(self):
        # Kein Preis: nach Rang, mit Hinweis
        e = buffwahl.waehle(drei(), {}, "sparsam")
        self.assertEqual(e["gruende"][0]["gewaehlt_id"], A)
        self.assertIn("kein", e["gruende"][0]["text"].lower())
        # Teilweise ohne Preis: nur die bepreisten werden verglichen, die anderen genannt
        e = buffwahl.waehle(drei(), {A: 200, B: None}, "preis-leistung")
        self.assertEqual(e["gruende"][0]["gewaehlt_id"], A)
        self.assertIn("ohne Preis", e["gruende"][0]["text"])
        self.assertIn("Flask B", e["gruende"][0]["text"])
        self.assertIn("Flask C", e["gruende"][0]["text"])

    def test_ohne_wirkdauer_je_stueck(self):
        k = katalog(item(1, "Trank teuer", 0, dauer=0, gruppe="t/Trank"), item(2, "Trank billig", 1, dauer=0, gruppe="t/Trank"))
        e = buffwahl.waehle(k, {1: 500, 2: 300}, "sparsam")
        self.assertEqual(e["gruende"][0]["gewaehlt_id"], 2)
        self.assertIn("je Stück", e["gruende"][0]["text"])
        # preis-leistung: 300 x 1,5 = 450 < 500 -> der billige
        self.assertEqual(buffwahl.waehle(k, {1: 500, 2: 300}, "preis-leistung")["gruende"][0]["gewaehlt_id"], 2)
        self.assertEqual(buffwahl.waehle(k, {1: 500, 2: 400}, "preis-leistung")["gruende"][0]["gewaehlt_id"], 1)

    def test_klasse_schliesst_aus(self):
        k = katalog(item(A, "Flask A", 0, nur_klasse=["PALADIN"]), item(B, "Flask B", 1), item(C, "Flask C", 2))
        e = buffwahl.waehle(k, PREISE, "maximum", klasse="ROGUE")
        self.assertEqual(e["gruende"][0]["gewaehlt_id"], B)
        self.assertIn("nicht für diese Klasse: Flask A", e["gruende"][0]["text"])
        je = {x["id"]: x["verbrauch"] for x in e["katalog"]["items"]}
        self.assertEqual((je[A], je[B]), ({"raid": 0, "dungeon": 0}, {"dungeon": 1}))
        self.assertEqual(buffwahl.waehle(k, PREISE, "maximum", klasse="PALADIN")["gruende"][0]["gewaehlt_id"], A)
        self.assertEqual(buffwahl.waehle(k, PREISE, "maximum")["gruende"][0]["gewaehlt_id"], A)   # ohne Klasse kein Ausschluss
        # Keine passende Wahl: niemand bekommt Verbrauch
        k = katalog(item(A, "Flask A", 0, nur_klasse=["PALADIN"]), item(B, "Flask B", 1, nur_klasse=["PALADIN"]))
        e = buffwahl.waehle(k, PREISE, "maximum", klasse="ROGUE")
        self.assertIsNone(e["gruende"][0]["gewaehlt_id"])
        self.assertTrue(all(not any(x["verbrauch"].values()) for x in e["katalog"]["items"] if x.get("wahl_gruppe")))
        self.assertIn("Keine Wahl passt", e["gruende"][0]["text"])

    def test_zone_stuft_herab(self):
        k = katalog(item(A, "Flask A", 0, wirkt_nur_in=["Barrow Deeps"]), item(B, "Flask B", 1), item(C, "Flask C", 2))
        self.assertEqual(buffwahl.waehle(k, PREISE, "maximum", zone="Barrow Deeps")["gruende"][0]["gewaehlt_id"], A)
        e = buffwahl.waehle(k, PREISE, "maximum", zone="Hyjal Summit")
        self.assertEqual(e["gruende"][0]["gewaehlt_id"], B)
        self.assertIn("bestimmten Gebieten", e["gruende"][0]["text"])
        self.assertEqual(buffwahl.waehle(k, PREISE, "maximum")["gruende"][0]["gewaehlt_id"], B)      # Zone unbekannt
        # Nur Notloesungen uebrig: die wird genommen, mit Hinweis
        k = katalog(item(A, "Flask A", 0, wirkt_nur_in=["Barrow Deeps"]), item(B, "Flask B", 1, wirkt_nur_in=["Barrow Deeps"]))
        e = buffwahl.waehle(k, {A: 200, B: 60}, "sparsam", zone="Mount Hyjal")
        self.assertEqual(e["gruende"][0]["gewaehlt_id"], B)
        self.assertIn("wirkt nur in Barrow Deeps", e["gruende"][0]["text"])

    def test_verbrauch_ohne_hauptaktivitaet_und_mehrere_gruppen(self):
        # Rang 0 ohne Angabe (Abendregel): die Wahl bekommt {}, die anderen Nullen fuer alle Aktivitaeten.
        k = katalog(item(A, "Flask A", 0, verbrauch={}), item(B, "Flask B", 1),
                    item(7, "Elixier X", 0, gruppe="nahkampf/Elixier", verbrauch={"raid": 2, "dungeon": 1}),
                    item(8, "Elixier Y", 1, gruppe="nahkampf/Elixier"))
        e = buffwahl.waehle(k, {A: 200, B: 60, 7: 50, 8: 10}, "sparsam")
        self.assertEqual([(g["wahl_gruppe"], g["gewaehlt_id"]) for g in e["gruende"]], [("nahkampf/Flask", B), ("nahkampf/Elixier", 8)])
        je = {x["id"]: x["verbrauch"] for x in e["katalog"]["items"]}
        self.assertEqual(je, {A: {"raid": 0, "dungeon": 0}, B: {}, 7: {"raid": 0, "dungeon": 0}, 8: {"raid": 2, "dungeon": 1}, 12404: {"raid": 4}})

    def test_unbekannte_strategie(self):
        with self.assertRaises(ValueError):
            buffwahl.waehle(drei(), PREISE, "teuer")


class PreiseFuerTest(unittest.TestCase):
    T = hilfe.DL_2 + 300

    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("buffwahl")
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        hilfe.einlesen(self.con, self.k, schritte=[(preisdatei, hilfe.PREIS_2, self.T, "a"), (tsm, hilfe.TSM_1, self.T, "t")])

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_preise_wie_versorgung(self):
        markt = lager.Markt(self.con, self.k)
        trank, elixier = markt.zeile("i:13455"), markt.zeile("i:9206")
        self.assertTrue(trank["min"] and elixier["min"])
        # Eine Pruefung am AH, billiger als der Mindestpreis: sie gilt (wie in versorgung.stand)
        sid = self.con.execute("INSERT INTO scan (item, zeit, quelle, bekannt_seit) VALUES ('i:9206', ?, 'hand', ?)", (self.T, self.T)).lastrowid
        self.con.execute("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,1,?,5,0)", (sid, elixier["min"] - 1))
        p = buffwahl.preise_fuer(self.con, self.k, [13455, 9206, 99999999, 13455], self.T + 60)
        self.assertEqual(p, {13455: trank["min"], 9206: elixier["min"] - 1, 99999999: None})
        self.assertEqual(buffwahl.preise_fuer(self.con, self.k, [], self.T), {})
        # Pruefung abgelaufen: wieder der Mindestpreis
        self.assertEqual(buffwahl.preise_fuer(self.con, self.k, [9206], self.T + 2 * 3600, markt)[9206], elixier["min"])


if __name__ == "__main__":
    unittest.main()
