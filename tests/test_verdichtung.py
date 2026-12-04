"""Speicherplatz (01.12.2026): Sicherungen vor einem Umbau laufen ab (sicherung.weg_vor), alte Stundenwerte werden verdichtet
(handel\\daten\\verdichtung.py)."""

import time
import unittest

from handel import konfig as konfigm, sicherung
from handel.daten import db as dbm, verdichtung
from tests import hilfe

TAG = 86400
JETZT = 1796083200 + 12 * 3600          # 01.12.2026 12:00 UTC


class UmbauSicherungTest(unittest.TestCase):
    def test_weg_vor(self):
        alt, neu = JETZT - 20 * TAG, JETZT - 2 * TAG
        namen = ["handel-2026-11-29.sqlite",
                 "handel-vor-umbau-%d.sqlite" % alt, "handel-vor-umbau-%d.sqlite" % (alt + 60), "handel-vor-umbau-%d.sqlite" % neu,
                 "handel-vor-listen-%d.sqlite" % alt,                       # die einzige ihrer Art: bleibt trotz Alter
                 "handel-vor-belege-%d.sqlite" % (alt - TAG), "handel-vor-belege-%d.sqlite" % alt]
        self.assertEqual(sicherung.weg_vor(namen, JETZT, 14),
                         {"handel-vor-umbau-%d.sqlite" % alt, "handel-vor-umbau-%d.sqlite" % (alt + 60), "handel-vor-belege-%d.sqlite" % (alt - TAG)})
        self.assertEqual(sicherung.weg_vor(namen, JETZT, 30), set())
        # 0 Tage: nur die juengste jeder Art bleibt (umbau 2 weg, belege 1 weg, listen keine)
        self.assertEqual(len(sicherung.weg_vor(namen, JETZT, 0)), 3)
        # behalte laesst Namen ohne Datum stehen; erst weg_vor nimmt die alten Umbau-Sicherungen heraus
        self.assertTrue(set(namen[1:]) <= sicherung.behalte(namen, 3))

    def test_sichere_raeumt_alte_umbau_sicherungen(self):
        con, k, ordner = hilfe.neue_db("vor_umbau")
        try:
            o = sicherung.ordner(k)
            o.mkdir(parents=True, exist_ok=True)
            alt = ["handel-vor-umbau-%d.sqlite" % (JETZT - 30 * TAG), "handel-vor-umbau-%d.sqlite" % (JETZT - 20 * TAG)]
            jung = ["handel-vor-umbau-%d.sqlite" % (JETZT - 3 * TAG), "handel-vor-listen-%d.sqlite" % (JETZT - 40 * TAG)]
            for n in alt + jung:
                (o / n).write_bytes(b"x")
            sicherung.sichere(con, k, JETZT)
            da = {p.name for p in sicherung.vorhandene(k)}
            self.assertEqual(da, set(jung) | {sicherung.name_fuer(JETZT)})
            # mit laengerer Frist bleibt alles
            (o / alt[1]).write_bytes(b"x")
            k["sicherung"]["umbau_tage"] = 60
            sicherung.sichere(con, k, JETZT + TAG)
            self.assertIn(alt[1], {p.name for p in sicherung.vorhandene(k)})
        finally:
            hilfe.raeume_auf(con, ordner)

    def test_einstellungen(self):
        k = konfigm.aus_text(hilfe.beispiel_text())
        self.assertEqual(k["sicherung"]["umbau_tage"], 14)
        self.assertEqual((k["verdichtung"]["an"], k["verdichtung"]["tage"]), (True, 90))
        self.assertEqual(konfigm.STANDARD["verdichtung"], {"an": True, "tage": 90})
        self.assertEqual(konfigm.aus_text(hilfe.grund_text() + "[verdichtung]\ntage = 75\n")["verdichtung"]["tage"], 75)
        with self.assertRaisesRegex(konfigm.KonfigFehler, r"\[verdichtung\] tage"):
            konfigm.aus_text(hilfe.grund_text() + "[verdichtung]\ntage = 30\n")
        with self.assertRaisesRegex(konfigm.KonfigFehler, "umbau_tage"):
            konfigm.aus_text(hilfe.grund_text() + "[sicherung]\numbau_tage = -1\n")


class VerdichtungTest(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("verdichtung")
        self.g = verdichtung.grenze(self.k, JETZT)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def punkt(self, item, zeit, aufl="h", herkunft="uebersicht", min_unit=10, p10=20, menge=100, bekannt=None):
        self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, median_unit, mean_unit, menge, auktionen, "
                         "herkunft, bekannt_seit) VALUES (1,?,?,?,?,?,?,?,?,?,?,?)",
                         (item, aufl, zeit, min_unit, p10, p10 + 5, p10 + 7, menge, 3, herkunft, bekannt or zeit + 60))

    def kennzahl(self, item, zeit, mv):
        self.con.execute("INSERT INTO oeff_kennzahl (markt_id, item_id, zeit, market_value, bekannt_seit) VALUES (1,?,?,?,?)", (item, zeit, mv, zeit + 60))

    def zeilen(self, sql, *p):
        return [tuple(z) for z in self.con.execute(sql, p)]

    def test_fenster_und_grenze(self):
        self.assertEqual(verdichtung.fenster_tage(self.k), 90)
        self.assertEqual(self.g % TAG, 0)
        self.assertTrue(JETZT - 91 * TAG < self.g <= JETZT - 90 * TAG)
        self.k["versorgung"]["vergleich_tage"] = 200          # ein laengeres Preislage-Fenster verlaengert die Frist
        self.assertEqual(verdichtung.fenster_tage(self.k), 202)

    def test_nichts_alt_genug(self):
        with self.con:
            for h in range(48):
                self.punkt(7, self.g + h * 3600)
            self.kennzahl(7, self.g + 10, 5)
            self.kennzahl(7, self.g + 20, 6)
        vorher = self.con.total_changes
        self.assertEqual(verdichtung.verdichte(self.con, self.k, JETZT), dict(grenze=self.g, tageswerte=0, stundenpunkte=0, kennzahlen=0))
        self.assertEqual(self.con.total_changes, vorher)

    def test_verdichtet_alte_stunden(self):
        tag1, tag2 = self.g - 2 * TAG, self.g - TAG
        with self.con:
            for h in range(24):
                self.punkt(7, tag1 + h * 3600, min_unit=100 - h, p10=200 + h, menge=10 + h, bekannt=tag1 + h * 3600 + 30)
                self.punkt(7, tag2 + h * 3600, min_unit=50, p10=60)
                self.punkt(8, tag2 + h * 3600, min_unit=1, p10=2)          # Item des Vergleichskorbs
                self.punkt(7, self.g + h * 3600, min_unit=5, p10=6)       # im Fenster: bleibt
            self.punkt(7, tag2, aufl="d", herkunft="historie", min_unit=49, p10=61)   # Tageswert des Anbieters hat Vorrang
            self.con.execute("INSERT INTO vgl_schlange (markt_id, item_id) VALUES (2, 8)")
        e = verdichtung.verdichte(self.con, self.k, JETZT)
        self.assertEqual((e["stundenpunkte"], e["tageswerte"]), (48, 1))
        d = self.zeilen("SELECT zeit, min_unit, p10_unit, median_unit, mean_unit, menge, auktionen, herkunft, bekannt_seit FROM oeff_preis "
                        "WHERE item_id=7 AND aufloesung='d' ORDER BY zeit")
        # Tag 1: billigstes Angebot des Tages, sonst gerundetes Mittel (200..223 -> 211,5 -> 212), bekannt mit dem letzten Punkt
        self.assertEqual(d[0], (tag1, 77, 212, 217, 219, 22, 3, "verdichtet", tag1 + 23 * 3600 + 30))
        self.assertEqual(d[1], (tag2, 49, 61, 66, 68, 100, 3, "historie", tag2 + 60))
        self.assertEqual(self.zeilen("SELECT COUNT(*), MIN(zeit) FROM oeff_preis WHERE item_id=7 AND aufloesung='h'"), [(24, self.g)])
        self.assertEqual(self.zeilen("SELECT COUNT(*) FROM oeff_preis WHERE item_id=8 AND aufloesung='h'"), [(24,)])
        self.assertEqual(self.zeilen("SELECT COUNT(*) FROM oeff_preis WHERE item_id=8 AND aufloesung='d'"), [(0,)])
        # ein zweiter Lauf findet nichts mehr
        self.assertEqual(verdichtung.verdichte(self.con, self.k, JETZT), dict(grenze=self.g, tageswerte=0, stundenpunkte=0, kennzahlen=0))

    def test_kennzahlen_letzte_je_tag(self):
        tag1 = self.g - 3 * TAG
        with self.con:
            for i, t in enumerate((tag1 + 100, tag1 + 5000, tag1 + 80000, tag1 + TAG + 10, self.g + 10, self.g + 20)):
                self.kennzahl(7, t, i)
            self.kennzahl(9, tag1 + 50, 99)                     # einzige Zeile eines Items: bleibt
        e = verdichtung.verdichte(self.con, self.k, JETZT)
        self.assertEqual(e["kennzahlen"], 2)
        self.assertEqual(self.zeilen("SELECT item_id, zeit, market_value FROM oeff_kennzahl ORDER BY item_id, zeit"),
                         [(7, tag1 + 80000, 2), (7, tag1 + TAG + 10, 3), (7, self.g + 10, 4), (7, self.g + 20, 5), (9, tag1 + 50, 99)])

    def test_andere_tabellen_bleiben(self):
        alt = self.g - 10 * TAG
        with self.con:
            self.punkt(7, alt)
            self.con.execute("INSERT INTO oeff_buch (id, markt_id, item_id, quellzeit, bekannt_seit, menge_gespeichert, abgeschnitten) VALUES (1,1,7,?,?,1,0)",
                             (alt, alt))
            self.con.execute("INSERT INTO oeff_buch_zeile (buch_id, preis, menge, auktionen) VALUES (1, 10, 1, 1)")
            self.con.execute("INSERT INTO vgl_preis (markt_id, item_id, zeit, min_unit, herkunft, bekannt_seit) VALUES (2, 7, ?, 1, 'korb', ?)", (alt, alt))
        self.assertEqual(verdichtung.verdichte(self.con, self.k, JETZT)["stundenpunkte"], 0)   # Item 7 liegt jetzt im Vergleichskorb
        for t in ("oeff_buch", "oeff_buch_zeile", "vgl_preis"):
            self.assertEqual(self.zeilen("SELECT COUNT(*) FROM %s" % t), [(1,)])

    def test_einmal_am_tag_nach_der_sicherung(self):
        with self.con:
            self.punkt(7, self.g - TAG)
            self.punkt(7, self.g - TAG + 3600)
        self.assertIsNone(verdichtung.lauf_wenn_faellig(self.con, self.k, JETZT))           # Sicherung des Tages fehlt noch
        self.assertEqual(self.zeilen("SELECT COUNT(*) FROM oeff_preis WHERE aufloesung='h'"), [(2,)])
        sicherung.sichere(self.con, self.k, JETZT)
        self.k["verdichtung"]["an"] = False
        self.assertIsNone(verdichtung.lauf_wenn_faellig(self.con, self.k, JETZT))
        self.k["verdichtung"]["an"] = True
        self.assertEqual(verdichtung.lauf_wenn_faellig(self.con, self.k, JETZT)["stundenpunkte"], 2)
        self.assertEqual(dbm.meta_lies(self.con, verdichtung.META), time.strftime("%Y-%m-%d", time.localtime(JETZT)))
        self.assertIsNone(verdichtung.lauf_wenn_faellig(self.con, self.k, JETZT + 60))      # heute schon gelaufen

    def test_im_takt_haelt_nie_an(self):
        self.assertIsNone(verdichtung.im_takt(self.con, self.k, dbm.jetzt(), 600))          # zu frueh nach dem Start
        self.con.execute("DROP TABLE meta")                                                  # erzwingt einen Fehler
        self.assertIsNone(verdichtung.im_takt(self.con, self.k, 0, 600))


if __name__ == "__main__":
    unittest.main()
