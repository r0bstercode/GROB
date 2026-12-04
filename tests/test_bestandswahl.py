"""Bestandswahl (VT7b): welche Aufnahme je Charakter gilt, wenn eigene Erfassung und Syndicator beide Bestand liefern."""

import unittest

from handel.auswertung import bestandswahl, besuch, kaufbelege, lager, lagerhueter, rundenerloes
from handel.auswertung.engine import fall
from tests import hilfe

ROB = "Tom Eiche-PvP"
ANNA = "Anna Berg-PvP"
T = 1796000000
STUNDE = 3600


class Basis(unittest.TestCase):
    def setUp(self):
        self.con, self.konfig, self.ordner = hilfe.neue_db("bestandswahl")
        self.nr = 0

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def aufnahme(self, quelle, charakter, zeit, inhalt, bekannt=None):
        """inhalt: {item: menge} (Taschen) oder {item: (menge, ort)} oder {item: (menge, ort, gebunden)}."""
        self.nr += 1
        with self.con:
            a = self.con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_mtime, bekannt_seit, plaetze) VALUES (?,?,?,?,?,?)",
                                 (quelle, charakter, "x%d" % self.nr, zeit, bekannt if bekannt is not None else zeit, len(inhalt))).lastrowid
            for i, (item, w) in enumerate(sorted(inhalt.items())):
                menge, ort, gebunden = (w, "tasche", 0) if isinstance(w, int) else (tuple(w) + (0,))[:3]
                self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, platz, item_id, item, menge, gebunden) VALUES (?,?,?,?,?,?,?,?)",
                                 (a, i, ort, str(i), int(item.split(":")[1]), item, menge, gebunden))
        return a

    def gold(self, quelle, charakter, zeit, kupfer, bekannt=None):
        with self.con:
            self.con.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES (?,?,?,?,?)",
                             (quelle, charakter, zeit, kupfer, bekannt if bekannt is not None else zeit))

    def alt_ids(self, bis=None):
        """Die bisherige feste Abfrage (nur Syndicator)."""
        if bis is None:
            return sorted(z[0] for z in self.con.execute("SELECT MAX(id) FROM bestand_aufnahme WHERE quelle='syndicator' GROUP BY charakter"))
        return sorted(z[0] for z in self.con.execute("SELECT MAX(id) FROM bestand_aufnahme WHERE quelle='syndicator' AND bekannt_seit<=? GROUP BY charakter", (bis,)))


class AktuellTest(Basis):
    def test_nur_syndicator_wie_bisher(self):
        self.aufnahme("syndicator", ROB, T, {"i:1": 5})
        self.aufnahme("syndicator", ANNA, T + 10, {"i:2": 3})
        self.aufnahme("syndicator", ROB, T + 100, {"i:1": 7}, bekannt=T + 200)
        self.aufnahme("syndicator", ROB, T + 50, {"i:1": 9}, bekannt=T + 300)     # Zeit der Datei aelter, aber spaeter gelesen: MAX(id) gilt
        self.aufnahme("tsm", ROB, T + 900, {"i:1": 99})                          # TSM-Bestand ist nie dabei
        self.assertEqual(bestandswahl.aktuelle_ids(self.con), self.alt_ids())
        for bis in (T - 1, T, T + 150, T + 250, T + 1000):
            self.assertEqual(bestandswahl.aktuelle_ids(self.con, bis), self.alt_ids(bis), bis)
        self.assertEqual(lager.bestand_je_item(self.con)["i:1"]["menge"], 9)
        self.assertEqual(bestandswahl.quelle_text(self.con), "Syndicator")

    def test_nur_eigen(self):
        self.aufnahme("eigen", ROB, T, {"i:1": 5})
        e2 = self.aufnahme("eigen", ROB, T + 100, {"i:1": 6, "i:3": (2, "bank")})
        e3 = self.aufnahme("eigen", ANNA, T + 50, {"i:2": 1})
        self.assertEqual(bestandswahl.aktuelle_ids(self.con), [e2, e3])
        b = lager.bestand_je_item(self.con)
        self.assertEqual(b["i:1"]["menge"], 6)
        self.assertEqual(b["i:3"]["orte"], {(ROB, "bank"): 2})
        self.assertEqual(bestandswahl.quelle_text(self.con), "eigener Erfassung")
        self.assertEqual(bestandswahl.juengster_lagerstand(self.con), T + 100)

    def test_beide_eigen_neuer(self):
        self.aufnahme("syndicator", ROB, T, {"i:1": 5})
        e = self.aufnahme("eigen", ROB, T + 60, {"i:1": 4})
        s = self.aufnahme("syndicator", ANNA, T + 500, {"i:2": 1})
        self.assertEqual(bestandswahl.aktuelle_ids(self.con), [e, s])
        self.assertEqual(lager.bestand_je_item(self.con)["i:1"]["menge"], 4)        # nicht 9: keine Doppelzaehlung
        self.assertEqual(bestandswahl.quelle_text(self.con), "eigener Erfassung und Syndicator")

    def test_beide_syndicator_neuer(self):
        self.aufnahme("eigen", ROB, T, {"i:1": 4})
        s = self.aufnahme("syndicator", ROB, T + 60, {"i:1": 5})
        self.assertEqual(bestandswahl.aktuelle_ids(self.con), [s])
        self.assertEqual(lager.bestand_je_item(self.con)["i:1"]["menge"], 5)
        self.assertEqual(fall.bestand(self.con, ["i:1"])["i:1"]["menge"], 5)

    def test_gleichstand_eigen(self):
        e = self.aufnahme("eigen", ROB, T, {"i:1": 4})
        self.aufnahme("syndicator", ROB, T, {"i:1": 5})
        self.assertEqual(bestandswahl.aktuelle_ids(self.con), [e])

    def test_stand_bis(self):
        s1 = self.aufnahme("syndicator", ROB, T, {"i:1": 5})
        e1 = self.aufnahme("eigen", ROB, T + 100, {"i:1": 6}, bekannt=T + 120)
        s2 = self.aufnahme("syndicator", ROB, T + 200, {"i:1": 7})
        self.assertEqual(bestandswahl.aktuelle_ids(self.con, T + 50), [s1])
        self.assertEqual(bestandswahl.aktuelle_ids(self.con, T + 110), [s1])         # die eigene war da noch nicht bekannt
        self.assertEqual(bestandswahl.aktuelle_ids(self.con, T + 150), [e1])
        self.assertEqual(bestandswahl.aktuelle_ids(self.con, T + 300), [s2])
        self.assertEqual(bestandswahl.aktuelle_ids(self.con, T - 1), [])
        self.assertEqual(bestandswahl.id_liste(self.con, T - 1), "(NULL)")
        self.assertEqual(fall.bestand(self.con, ["i:1"], T + 150)["i:1"]["menge"], 6)

    def test_stand_bis_spaetere_zeit_verliert(self):
        # Backtest: die erste Aufnahme jeder Quelle gilt als immer bekannt. Liegt ihre Zeit nach bis, verliert sie gegen eine davor.
        s = self.aufnahme("syndicator", ROB, T, {"i:1": 5}, bekannt=0)
        self.aufnahme("eigen", ROB, T + 1000, {"i:1": 6}, bekannt=0)
        self.assertEqual(bestandswahl.aktuelle_ids(self.con, T + 10), [s])

    def test_schluessel_ohne_realm(self):
        # Forever liefert im Spiel keinen Realm: "Tom Eiche" aus der eigenen Erfassung ist derselbe Charakter wie "Tom Eiche-PvP".
        self.aufnahme("syndicator", ROB, T, {"i:1": 5})
        e = self.aufnahme("eigen", "Tom Eiche", T + 10, {"i:1": 4})
        self.assertEqual(bestandswahl.aktuelle_ids(self.con), [e])
        self.assertEqual(lager.bestand_je_item(self.con)["i:1"]["menge"], 4)
        self.gold("syndicator", ROB, T, 100)
        self.gold("eigen", "Tom Eiche", T + 10, 200)
        self.assertEqual(bestandswahl.gold_je_charakter(self.con), {ROB: (200, T + 10)})

    def test_mehrdeutiger_name_bleibt_getrennt(self):
        self.aufnahme("syndicator", ROB, T, {"i:1": 5})
        self.aufnahme("syndicator", "Tom Eiche-Anderswo", T, {"i:1": 1})
        e = self.aufnahme("eigen", "Tom Eiche", T + 10, {"i:1": 4})
        self.assertIn(e, bestandswahl.aktuelle_ids(self.con))
        self.assertEqual(len(bestandswahl.aktuelle_ids(self.con)), 3)

    def test_lagerdatei_zeit(self):
        with self.con:
            self.con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis) VALUES ('syndicator','s','a',1,?,?,?,'ok')", (T, T, T))
            dv = self.con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis) VALUES ('addon','r','b',1,?,?,?,'ok')", (T + 50, T, T)).lastrowid
            self.con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis) VALUES ('addon','r','c',1,?,?,?,'ok')", (T + 90, T, T))
        self.assertEqual(bestandswahl.lagerdatei_zeit(self.con), T)                   # ohne eigene Aufnahme zaehlt nur Syndicator
        a = self.aufnahme("eigen", ROB, T + 50, {"i:1": 1})
        with self.con:
            self.con.execute("UPDATE bestand_aufnahme SET datei_version_id=? WHERE id=?", (dv, a))
        self.assertEqual(bestandswahl.lagerdatei_zeit(self.con), T + 90)


class GoldTest(Basis):
    def test_regel(self):
        self.gold("tsm", ROB, T + 500, 1)
        self.gold("syndicator", ROB, T, 2)
        self.gold("tsm", ANNA, T, 3)
        self.assertEqual(besuch.gold_je_charakter(self.con), {ROB: (1, T + 500), ANNA: (3, T)})    # wie bisher: der juengere Stand
        self.gold("eigen", ROB, T + 600, 4)
        self.gold("syndicator", ANNA, T + 10, 5)
        self.gold("eigen", ANNA, T + 10, 6)                                                       # Gleichstand: eigen
        self.assertEqual(besuch.gold_je_charakter(self.con), {ROB: (4, T + 600), ANNA: (6, T + 10)})
        self.assertEqual(fall.gold(self.con), (10, T + 600))
        self.assertEqual(fall.gold(self.con, T + 550), (1 + 6, T + 500))


class VerlaufTest(Basis):
    """Quellenwechsel im Verlauf: keine Schein-Zu- und -Abgaenge."""

    def baue(self):
        # Syndicator sieht die Bank (i:9), die eigene Erfassung noch nicht; die eigene sieht i:7, Syndicator nicht.
        self.s1 = self.aufnahme("syndicator", ROB, T, {"i:1": 5, "i:9": (3, "bank")})
        self.e1 = self.aufnahme("eigen", ROB, T + 1 * STUNDE, {"i:1": 5, "i:7": 1})
        self.s2 = self.aufnahme("syndicator", ROB, T + 2 * STUNDE, {"i:1": 4, "i:9": (3, "bank")})
        self.e2 = self.aufnahme("eigen", ROB, T + 3 * STUNDE, {"i:1": 4, "i:7": 1})

    def test_kette_ohne_hin_und_her(self):
        self.baue()
        v = bestandswahl.verlauf(self.con)
        self.assertEqual([a["id"] for a in v], [self.s1, self.e1, self.e2])          # s2 liegt nach dem Wechsel: faellt weg
        self.assertEqual([a["wechsel"] for a in v], [False, True, False])
        self.assertEqual(v[-1]["id"], bestandswahl.aktuelle_ids(self.con)[0])        # Ende = aktuell geltende Aufnahme

    def test_kette_endquelle_syndicator(self):
        self.baue()
        s3 = self.aufnahme("syndicator", ROB, T + 4 * STUNDE, {"i:1": 4, "i:9": (3, "bank")})
        v = bestandswahl.verlauf(self.con)
        self.assertEqual([a["id"] for a in v], [self.s1, self.s2, s3])              # Syndicator von Anfang an: kein Wechsel
        self.assertEqual([a["wechsel"] for a in v], [False, False, False])

    def test_nur_syndicator_verlauf_wie_bisher(self):
        a = self.aufnahme("syndicator", ROB, T, {"i:1": 5})
        b = self.aufnahme("syndicator", ANNA, T + 5, {"i:2": 5})
        c = self.aufnahme("syndicator", ROB, T + 10, {"i:1": 4})
        self.assertEqual([x["id"] for x in bestandswahl.verlauf(self.con)], [a, b, c])
        self.assertFalse(any(x["wechsel"] for x in bestandswahl.verlauf(self.con)))

    def test_liegt_seit_ohne_scheinbewegung(self):
        self.baue()
        seit = lagerhueter.liegt_seit(self.con)
        self.assertEqual(seit["i:1"], (T, True))                       # lag ununterbrochen da, der Wechsel unterbricht nichts
        self.assertEqual(seit["i:7"], (T + STUNDE, True))              # erst beim Wechsel aufgetaucht: Beginn unbekannt (mindestens)
        self.assertNotIn("i:9", seit)                                  # die eigene Erfassung sieht es nicht mehr: nicht im Lager

    def test_liegt_seit_wechsel_beendet_strecke_nicht(self):
        # i:5 liegt bei Syndicator, fehlt in der ersten eigenen Aufnahme (Bank nicht gesehen) und ist danach wieder da
        self.aufnahme("syndicator", ROB, T, {"i:5": (2, "bank")})
        self.aufnahme("eigen", ROB, T + STUNDE, {"i:1": 1})
        self.aufnahme("syndicator", ANNA, T + 2 * STUNDE, {"i:2": 1})
        self.aufnahme("eigen", ROB, T + 3 * STUNDE, {"i:1": 1, "i:5": (2, "bank")})
        seit = lagerhueter.liegt_seit(self.con)
        self.assertEqual(seit["i:5"][0], T + 3 * STUNDE)                # bei der naechsten Aufnahme fehlte es: neue Strecke ab Wiederkehr
        # Ohne weitere Aufnahme dazwischen bleibt die Strecke ueber den Wechsel bestehen
        self.tearDown()
        self.setUp()
        self.aufnahme("syndicator", ROB, T, {"i:5": (2, "bank")})
        self.aufnahme("eigen", ROB, T + STUNDE, {"i:1": 1})
        self.aufnahme("eigen", ROB, T + 3 * STUNDE, {"i:1": 1, "i:5": (2, "bank")})
        seit = lagerhueter.liegt_seit(self.con)
        self.assertEqual(seit["i:5"], (T, True))                       # kein Schein-Abgang beim Wechsel, kein Schein-Zugang danach

    def test_rundenerloes_wechsel_kein_abgang(self):
        los = [dict(runde=1, charakter="Tom Eiche", item="i:1", herkunft="angeln", menge=5, zeit=T + 10, beginn=T)]
        aufn = [dict(charakter=ROB, zeit=T - 10, bestand={}), dict(charakter=ROB, zeit=T + 100, bestand={"i:1": 2}, wechsel=True)]
        z = rundenerloes.zuordnen(los, [], aufn)
        self.assertEqual(z[(1, "i:1", "angeln")]["weg_stueck"], 0)      # Quellenwechsel: kein Abgang gezaehlt
        self.assertTrue(z[(1, "i:1", "angeln")]["geschaetzt"])
        aufn[1]["wechsel"] = False
        z = rundenerloes.zuordnen(los, [], aufn)
        self.assertEqual(z[(1, "i:1", "angeln")]["weg_stueck"], 3)      # ohne Wechsel wie bisher

    def test_rundenerloes_aus_datenbank_nimmt_kette(self):
        self.baue()
        with self.con:
            r = self.con.execute("INSERT INTO runde (quelle, quell_id, art, charakter, beginn, ende, bekannt_seit) VALUES ('test','1','angeln','Tom Eiche',?,?,?)",
                                 (T - 100, T - 50, T)).lastrowid
        runden = [(self.con.execute("SELECT * FROM runde WHERE id=?", (r,)).fetchone(),
                   [dict(item="i:1", herkunft="angeln", menge=5, erste=T - 90)])]
        z, _ = rundenerloes.aus_datenbank(self.con, runden, T + 5 * STUNDE)
        d = z[(r, "i:1", "angeln")]
        self.assertEqual(d["weg_stueck"], 1)                            # 5 -> 5 (Wechsel) -> 4: ein Stueck weg, nicht mehr

    def test_kaufbeleg_nur_je_quelle(self):
        # Vor dem Kauf: eigene Erfassung ohne Bank (0 Stueck i:9), Syndicator mit Bank (3). Nach dem Kauf zeigt Syndicator weiter 3.
        # Ein Vergleich ueber die Quellen hinweg (0 -> 3) waere ein Scheinzugang und ein falscher Nachweis.
        self.aufnahme("syndicator", ROB, T - 100, {"i:9": (3, "bank")})
        self.aufnahme("eigen", ROB, T - 50, {"i:1": 1})
        self.aufnahme("syndicator", ROB, T + 100, {"i:9": (3, "bank"), "i:1": 1})
        g = dict(charakter="Tom Eiche", item="i:9", menge=3, zeit=T)
        self.assertIsNone(kaufbelege._angekommen(self.con, g, T + 1000))
        e = self.aufnahme("eigen", ROB, T + 200, {"i:1": 1, "i:9": 3})          # die eigene Erfassung sieht die Ware ankommen
        self.assertEqual(kaufbelege._angekommen(self.con, g, T + 1000), T + 200)
        self.assertTrue(e)
        self.assertEqual(kaufbelege.letzte_nachweise(self.con, "Tom Eiche")["aufnahme"], T + 200)


if __name__ == "__main__":
    unittest.main()
