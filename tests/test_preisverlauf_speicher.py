"""Zwischenspeicher des Preisverlaufs (handel\\auswertung\\preisverlauf.py): je Zeitraum ein Speicher, 14 Tage aus 30 geschnitten,
ein neuer Marktstand leert alles, vorwaermen fuellt 14 Tage fuer alle Items mit Stundenwerten (der Dienst nach einem neuen Stand)."""

import unittest
from unittest import mock

from handel.auswertung import preisverlauf as pv
from tests.test_preisverlauf import JETZT, KONFIG, M, db, stand, stunde


def daten():
    con = db()
    for nr in (7, 8, 9):
        for tag in range(0, 25):
            stunde(con, nr, tag, 3, 1000 * nr + tag)
            stunde(con, nr, tag, 4, 1000 * nr + 2 * tag)
    stand(con, JETZT - 600)
    stunde(con, 7, 0, 14, 7777, herkunft="uebersicht")
    return con


class Speicher(unittest.TestCase):
    def setUp(self):
        pv._SPEICHER.clear()
        pv._GEWAERMT = (None, 0)

    def tw(self, con, nummern, tage):
        return pv.tageswerte(con, KONFIG, JETZT, nummern, tage=tage, m=M)

    def test_dreissig_leert_vierzehn_nicht(self):
        con = daten()
        self.tw(con, [7, 8], 14)
        with mock.patch.object(pv, "_rechne", wraps=pv._rechne) as r:
            self.tw(con, [7], 30)
            self.assertEqual(r.call_count, 1)
            self.tw(con, [7, 8], 14)                     # 14 Tage liegen noch: keine neue Rechnung
            self.assertEqual(r.call_count, 1)

    def test_vierzehn_aus_dreissig_geschnitten_gleich_wie_gerechnet(self):
        con = daten()
        lang = self.tw(con, [9], 30)
        with mock.patch.object(pv, "_rechne", wraps=pv._rechne) as r:
            geschnitten = self.tw(con, [9], 14)
            self.assertEqual(r.call_count, 0)
        pv._SPEICHER.clear()
        gerechnet = self.tw(con, [9], 14)
        self.assertEqual(geschnitten, gerechnet)
        self.assertEqual(len(lang[9]["normal"]), 30)
        self.assertEqual(geschnitten[9]["normal"], lang[9]["normal"][-14:])
        self.assertEqual(geschnitten[9]["mitte"], lang[9]["mitte"])

    def test_neuer_stand_leert(self):
        con = daten()
        self.tw(con, [7], 14)
        stand(con, JETZT - 60)
        with mock.patch.object(pv, "_rechne", wraps=pv._rechne) as r:
            self.tw(con, [7], 14)
            self.assertEqual(r.call_count, 1)

    def test_vorwaermen_fuellt_alle_items_einmal(self):
        con = daten()
        with mock.patch.object(pv.marktdaten, "markt", return_value=M):
            self.assertEqual(pv.vorwaermen(con, KONFIG, JETZT), 3)
            with mock.patch.object(pv, "_rechne", wraps=pv._rechne) as r:
                self.assertEqual(pv.vorwaermen(con, KONFIG, JETZT), 3)      # derselbe Stand: nichts zu tun
                v = self.tw(con, [7, 8, 9], 14)
                self.assertEqual(r.call_count, 0)
        self.assertEqual(v[7]["preis"], 7777)

    def test_vorwaermen_scheitert_leise(self):
        with mock.patch.object(pv.marktdaten, "markt", side_effect=RuntimeError("kaputt")), mock.patch("handel.protokoll.fehler") as f:
            self.assertEqual(pv.vorwaermen(None, KONFIG, JETZT), 0)
            f.assert_called_once()


if __name__ == "__main__":
    unittest.main()
