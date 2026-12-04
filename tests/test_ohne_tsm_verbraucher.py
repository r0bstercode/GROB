"""Paket C ohne TSM (VT7f, doku\\Autonomie-Marktquelle-2026-12-01.md Abschnitt 6): Kandidaten, Marktuebersicht und gemeinsame
Empfehlungen laufen ohne Preisdatei, nur mit der oeffentlichen Marktquelle, und sagen, was eingeschraenkt ist.

Grundlage sind die echten Antworten von Forever AH unter tests\\daten\\oeffentlich (wie tests.test_oeffentlich), dazu Bestand und
Buchhaltung der Testdateien. Eine Preisdatei (TSM AppData) wird nie verarbeitet.
"""

import unittest

from handel.auswertung import datenstand, empfehlungen as em, kandidaten, lager, marktdaten, papier
from handel.sammler import syndicator, tsm
from tests import hilfe
from tests.test_vorratskauf import KATALOG
from tests.test_oeffentlich import STAND, Basis

ZUSTAENDE = {datenstand.VOLL, datenstand.EINGESCHRAENKT, datenstand.NOCH_NICHT}


class OhneTsm(Basis):
    def setUp(self):
        super().setUp()
        hilfe.feste_uhr(self, self.jetzt)            # feste Testdaten (29.11.2026): Alter der Staende nicht gegen die echte Uhr
        self.lauf()                                                       # oeffentlicher Marktstand mit 60 Items und drei Historien
        syndicator.verarbeite(self.con, self.konfig, hilfe.gelesen(hilfe.SYND_1.read_bytes(), self.jetzt), jetzt=self.jetzt, pfad="s")
        tsm.verarbeite(self.con, self.konfig, hilfe.gelesen(hilfe.TSM_1.read_bytes(), self.jetzt), jetzt=self.jetzt, pfad="t")   # nur Buchhaltung
        (self.ordner / "versorgung.toml").write_text(KATALOG, encoding="utf8")
        with self.con:                                                    # Ankerpruefung bestanden (sonst fehlen Chancen und Investition)
            self.con.execute("UPDATE oeff_markt SET geprueft=1")
            # Der Sammler stempelt bekannt_seit mit der Uhr, der Test spielt am 29.11.2026: so, als waere alles um jetzt angekommen
            for t in ("oeff_stand", "oeff_preis", "oeff_kennzahl", "oeff_item", "oeff_buch"):
                self.con.execute("UPDATE %s SET bekannt_seit=?" % t, (self.jetzt,))
        self.konfig.werte["markt"]["ohne_tsm"] = True
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM stand").fetchone()[0], 0)      # keine Preisdatei

    def test_marktuebersicht_sieht_den_ganzen_stand(self):
        m = marktdaten.markt(self.con, self.konfig)
        self.assertEqual(len(marktdaten.uebersicht(self.con, m)), 60)

    def test_kandidaten_ohne_regionsvergleich(self):
        mk = lager.Markt(self.con, self.konfig, jetzt=self.jetzt)   # feste Testdaten: Alter gegen self.jetzt, nicht die Uhr
        self.assertEqual(mk.zeit.get("min"), STAND)
        f = kandidaten.finde(mk, self.konfig, self.jetzt, papier.verkauft_bis(self.con, self.jetzt), papier.scans_bis(self.con, self.jetzt))
        self.assertFalse(f["alt"])
        self.assertGreater(f["zaehler"]["geprueft"], 0)
        self.assertNotIn("realm_region", f["zaehler"])                    # ohne TSM faellt kein Item am fehlenden Regionswert heraus
        for k in f["kandidaten"] + f["abgelehnt"]:
            self.assertEqual((k["datenstand"], k["datenstand_grund"]), (datenstand.EINGESCHRAENKT, kandidaten.REGION_FEHLT))

    def test_empfehlungen_ohne_tsm_ohne_ausnahme_und_mit_datenstand(self):
        d = em.liste(self.con, self.konfig, self.jetzt)
        self.assertFalse([f for f in d["fehler"] if "Datenstand" in f or "ausgefallen" in f], d["fehler"])
        liste = d["empfehlungen"]
        self.assertTrue(liste)
        for r in liste + d["verdraengt"]:
            self.assertIn(r["datenstand"], ZUSTAENDE, r["kennung"])
            if r["datenstand"] != datenstand.VOLL:
                self.assertTrue(r["datenstand_grund"], r["kennung"])
        # Wer Verkaufszahlen braucht, ist ohne TSM nie voll: sie sind immer geschaetzt
        verkauf = [r for r in liste if r["aktion"] in ("einstellen", "haendler")]
        self.assertTrue(verkauf)
        self.assertTrue(all(r["datenstand"] != datenstand.VOLL for r in verkauf), [(r["kennung"], r["datenstand"]) for r in verkauf])

    def test_datenstand_einer_zeile_aus_der_oeffentlichen_quelle(self):
        m = marktdaten.markt(self.con, self.konfig)
        item = "i:%d" % min(i for i, d in marktdaten.uebersicht(self.con, m).items() if d["min"])
        roh = [em.neu("einstellen", item, "x", self.jetzt, "besuch", "lager", "x"), em.neu("kaufen", item, "x", self.jetzt, "versorgung", "versorgung", "x", topf="versorgung"),
               em.neu("einstellen", "i:1", "nirgends", self.jetzt, "besuch", "lager", "x")]
        em._datenstand(self.con, self.konfig, roh, self.jetzt)
        self.assertEqual(roh[0]["datenstand"], datenstand.EINGESCHRAENKT)            # Verkaufszahlen ohne TSM: geschaetzt
        self.assertIn("TSM fehlt", roh[0]["datenstand_grund"])
        self.assertIn(roh[1]["datenstand"], (datenstand.VOLL, datenstand.EINGESCHRAENKT))   # Kauf braucht nur Preise
        self.assertNotIn("Verkauf", roh[1]["datenstand_grund"] or "")
        self.assertEqual(roh[2]["datenstand"], datenstand.NOCH_NICHT)                # kein Preis aus keiner Quelle


if __name__ == "__main__":
    unittest.main()
