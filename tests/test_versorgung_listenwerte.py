"""Einkaufszettel und Vorrat rechnen mit den Zeilen der Vorratsliste des Profils (doku\\Ein-Fenster-Bestand-2026-12-02.md 2.3):
eine eingetragene Zahl (min/ziel/max) gilt statt der gerechneten, ein Grabstein nimmt das Item heraus, von Hand ergaenzte Items kommen
dazu. versorgung.stand, vorratskauf.zettel und listen.bedarf (listen._vorratszeilen) nennen dieselben Grenzen."""

import unittest

from handel.auswertung import listen, versorgung, vorlagen, vorratskauf
from tests.test_listen import TESTTRANK, Grundlage
from tests.test_versorgung import ELIXIR, T

TRANK = "i:13455"            # Greater Stoneshield Potion, Bestand 7, Katalog mindest 11 / ziel 22
JETZT = T + 60


class Listenwerte(Grundlage):
    def setUp(self):
        super().setUp()
        self.pid = vorlagen.lege_profil_an(self.con, self.k, "krieger-tank", T)
        self.l = self.con.execute("SELECT id FROM liste WHERE profil_id=?", (self.pid,)).fetchone()[0]

    def stand(self):
        return {i["schluessel"]: i for i in versorgung.stand(self.con, self.k, JETZT)["items"] if i["schluessel"]}

    def zettel(self):
        z = vorratskauf.zettel(self.con, self.k, JETZT)
        return {p["schluessel"]: p for p in z["posten"]}, {p["schluessel"]: p for p in z["warten"]}

    def test_ohne_abweichung_bleibt_der_katalog(self):
        i = self.stand()[TRANK]
        self.assertEqual((i["mindest"], i["ziel"]), (11, 22))
        self.assertEqual(self.zettel()[0][TRANK]["menge"], 15)

    def test_eingetragene_zahl_gilt_im_zettel(self):
        listen.setze_zeile(self.con, self.l, TRANK, T, min=10, ziel=10)
        i = self.stand()[TRANK]
        self.assertEqual((i["mindest"], i["ziel"], i["hoechst"]), (10, 10, 44))       # max nicht gesetzt: Katalogwert
        self.assertEqual(self.zettel()[0][TRANK]["menge"], 3)                          # Bestand 7, Ziel 10

    def test_grabstein_nimmt_das_item_heraus(self):
        z = listen.offene_zeile(self.con, self.l, ELIXIR)
        listen.loesche_zeile(self.con, z["id"], T)
        self.assertNotIn(ELIXIR, self.stand())
        posten, warten = self.zettel()
        self.assertNotIn(ELIXIR, posten)
        self.assertNotIn(ELIXIR, warten)

    def test_von_hand_ergaenztes_item_kommt_dazu(self):
        s = "i:%d" % TESTTRANK
        listen.setze_zeile(self.con, self.l, s, T, min=5)
        i = self.stand()[s]
        self.assertEqual((i["name"], i["mindest"], i["ziel"], i["hoechst"], i["bestand"]), ("Testtrank", 5, 5, 5, 0))
        posten, warten = self.zettel()
        self.assertIn(s, set(posten) | set(warten))                                    # kein Preis: es wartet, aber es fehlt nicht

    def test_stand_und_bedarf_nennen_dieselben_grenzen(self):
        listen.setze_zeile(self.con, self.l, TRANK, T, min=10, ziel=12, max=30)
        listen.loesche_zeile(self.con, listen.offene_zeile(self.con, self.l, ELIXIR)["id"], T)
        listen.setze_zeile(self.con, self.l, "i:%d" % TESTTRANK, T, min=2, ziel=6)
        vz = {v["item"]: (v["min"], v["ziel"], v["max"]) for v in listen._vorratszeilen(self.con, self.k, JETZT) if v["liste_id"] == self.l}
        st = {s: (i["mindest"], i["ziel"], i["hoechst"]) for s, i in self.stand().items()}
        self.assertEqual(st, vz)


if __name__ == "__main__":
    unittest.main()
