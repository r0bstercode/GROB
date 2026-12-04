"""FishFry-Sitzungen als Runden, festgehaltene Chancen und die Pruefliste fuer das Addon.

tests\\daten\\FishFry_2026-11-29.lua ist der Sitzungs- und Zaehlerteil einer echten FishFry.lua; Charaktername und -kennung sind ersetzt.
"""

import json
import unittest

from handel import addon_export, konfig as konfigm, netz
from handel.auswertung import aktivitaet, importbericht, marktdaten
from handel.fenster import aktivitaetenseiten
from handel.sammler import fishfry, lua_tabelle, oeffentlich
from tests import hilfe
from tests.test_oeffentlich import Basis, STAND

FISHFRY = hilfe.DATEN / "FishFry_2026-11-29.lua"


class FishFry(unittest.TestCase):
    def setUp(self):
        self.con, self.konfig, self.ordner = hilfe.neue_db("fishfry")
        self.daten = FISHFRY.read_bytes()

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def zeilen(self):
        return {t: self.con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in ("runde", "runde_item", "fang_gesamt")}

    def test_sitzung_wird_runde_und_zweiter_import_aendert_nichts(self):
        e = fishfry.verarbeite(self.con, self.konfig, hilfe.gelesen(self.daten), jetzt=1795980000)
        self.assertEqual(e["ergebnis"], "ok")
        self.assertEqual(self.zeilen(), dict(runde=1, runde_item=22, fang_gesamt=54))
        r = self.con.execute("SELECT * FROM runde").fetchone()
        self.assertEqual((r["art"], r["charakter"], r["zone"], r["auswuerfe"], r["faenge"], r["stueck"], r["aktiv_s"], r["start_durch"]),
                         ("angeln", "Testangler", "Azshara", 140, 99, 190, 2300, "manual"))
        self.assertEqual(self.con.execute("SELECT SUM(menge) FROM runde_item").fetchone()[0], 190)       # die Beute ist genau die gemeldete Stueckzahl
        self.assertEqual(fishfry.verarbeite(self.con, self.konfig, hilfe.gelesen(self.daten))["ergebnis"], "bekannt")
        # dieselbe Sitzung in einer anders gespeicherten Datei (anderer Hashwert): keine zweite Runde, keine doppelte Beute
        e = fishfry.verarbeite(self.con, self.konfig, hilfe.gelesen(self.daten + b"\n-- spaeter gespeichert\n"), jetzt=1795990000)
        self.assertEqual(e["hinweis"], "1 Sitzungen (0 neu, 0 geaendert), Gesamtzaehler fuer 54 Items")
        self.assertEqual(self.zeilen(), dict(runde=1, runde_item=22, fang_gesamt=54))
        self.assertIsNone(self.con.execute("SELECT geaendert FROM runde").fetchone()[0])

    def test_wachsende_sitzung_ersetzt_ihre_beute(self):
        fishfry.verarbeite(self.con, self.konfig, hilfe.gelesen(self.daten), jetzt=1795980000)
        spaeter = self.daten.replace(b'["caughtQuantity"] = 190', b'["caughtQuantity"] = 195').replace(b'["quantity"] = 45,', b'["quantity"] = 50,')
        self.assertNotEqual(spaeter, self.daten)
        e = fishfry.verarbeite(self.con, self.konfig, hilfe.gelesen(spaeter), jetzt=1795990000)
        self.assertIn("0 neu, 1 geaendert", e["hinweis"])
        self.assertEqual(self.zeilen()["runde"], 1)
        self.assertEqual(self.con.execute("SELECT SUM(menge) FROM runde_item").fetchone()[0], 195)
        self.assertEqual(self.con.execute("SELECT geaendert FROM runde").fetchone()[0], 1795990000)

    def test_variante_im_schluessel(self):
        self.assertEqual(fishfry.schluessel("|cnIQ2:|Hitem:9928::::::::60:1491:::1:12751::::::|h[Brigade Breastplate of the Bandit]|h|r", 9928), "i:9928::1:12751")
        self.assertEqual(fishfry.schluessel("|cnIQ1:|Hitem:13422::::::::60:1491:::::::::|h[Stonescale Eel]|h|r", 13422), "i:13422")
        self.assertEqual(fishfry.schluessel(None, 13422), "i:13422")
        fishfry.verarbeite(self.con, self.konfig, hilfe.gelesen(self.daten))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM runde_item WHERE item LIKE '%::%'").fetchone()[0], 2)

    def test_fremder_aufbau_wird_abgewiesen(self):
        e = fishfry.verarbeite(self.con, self.konfig, hilfe.gelesen(b'FishFryDB = { ["bar"] = 1 }\n'))
        self.assertEqual(e["ergebnis"], "abgewiesen")
        self.assertEqual(self.zeilen()["runde"], 0)

    def test_auswertung_und_seite(self):
        fishfry.verarbeite(self.con, self.konfig, hilfe.gelesen(self.daten))
        r = aktivitaet.runden(self.con, self.konfig, 1795990000)
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["dauer_s"], r[0]["spanne_s"], len(r[0]["items"])), (2300, 5059, 22))
        self.assertEqual(r[0]["wert"], 0)                                 # ohne Preise in der Testdatenbank bleibt der Wert offen statt erfunden
        self.assertEqual(r[0]["unbekannt"], 22)
        a = aktivitaet.ausserhalb(self.con)
        self.assertEqual((a["faenge_gesamt"], a["stueck_in_runden"]), (890, 190))
        self.assertGreater(a["stueck_gesamt"], 190)                       # Faenge ohne gestartete Sitzung haben keine Runde
        html = aktivitaetenseiten.seite_aktivitaeten(self.con, self.konfig, 1795990000, "t", "runden", {})
        self.assertIn("Azshara", html)
        self.assertIn("ohne gestartete Sitzung", html)
        self.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
        con2, k2, ordner2 = hilfe.neue_db("leer")
        try:
            self.assertIn("Noch keine Runde", aktivitaetenseiten.seite_aktivitaeten(con2, k2, 1795990000, "t", "runden", {}))
        finally:
            hilfe.raeume_auf(con2, ordner2)

    def test_zeit_wird_einmal_gezaehlt(self):
        self.assertEqual(aktivitaet.einmal_gezaehlt([(0, 100), (50, 150), (300, 400), (None, 5), (10, 10)]), 250)
        self.assertEqual(aktivitaet.einmal_gezaehlt([(0, 100), (20, 30)]), 100)

    def test_wert_nimmt_den_hoeheren_aus_haendler_und_ah(self):
        class Markt:
            def zeile(self, item):
                return dict(H=100, N=None, name=item)
        u = {5: dict(p10=200, H=100), 6: dict(p10=50, H=100)}
        self.assertEqual(aktivitaet.wert("i:5", 10, u, Markt()), (1900, "ah", 200))               # 10 x 200 minus 5 % Provision
        self.assertEqual(aktivitaet.wert("i:6", 10, u, Markt()), (1000, "haendler", 100))
        self.assertEqual(aktivitaet.wert("i:5::1:77", 10, u, Markt()), (1000, "haendler", 100))   # Variante: der AH-Preis gilt fuer sie nicht


class HinweiseUndPruefliste(Basis):
    """Auf dem Marktstand der Proben. Die Ankerpruefung gilt hier als bestanden (in der Testdatenbank gibt es keinen TSM-Stand)."""

    def bestanden(self):
        self.lauf()
        with self.con:
            self.con.execute("UPDATE oeff_markt SET geprueft=?", (self.jetzt,))

    def test_ungeprueft_wird_nichts_festgehalten_und_nichts_exportiert(self):
        self.lauf()
        self.assertEqual(marktdaten.halte_chancen(self.con, self.konfig, self.jetzt), 0)
        self.assertEqual(addon_export.pruefliste(self.con, self.konfig, self.jetzt), [])

    def test_chancen_festhalten_ist_wiederholbar(self):
        self.bestanden()
        liste, _ = marktdaten.chancen(self.con, self.konfig, self.jetzt)
        n = marktdaten.halte_chancen(self.con, self.konfig, self.jetzt)
        self.assertEqual(n, min(10, len(liste)))
        vorher = [tuple(z) for z in self.con.execute("SELECT * FROM oeff_chance ORDER BY id")]
        self.assertEqual(marktdaten.halte_chancen(self.con, self.konfig, self.jetzt + 60), 0)       # derselbe Marktstand: keine neue Zeile, nichts geaendert
        self.assertEqual([tuple(z) for z in self.con.execute("SELECT * FROM oeff_chance ORDER BY id")], vorher)
        for a in marktdaten.chancen_ausgang(self.con, self.konfig, self.jetzt):
            self.assertEqual((a["status"], a["ergebnis"]), ("ohne_daten", None))                    # ohne spaeteren Stand gibt es keinen Ausgang
        self.assertIn("Historische Simulation", "\n".join(importbericht.ausgang_md(marktdaten.chancen_ausgang(self.con, self.konfig, self.jetzt)))
                      if vorher else "Historische Simulation")

    def test_ausgang_aus_spaeteren_staenden(self):
        self.bestanden()
        m = marktdaten.markt(self.con, self.konfig)
        item = self.con.execute("SELECT item_id FROM oeff_warteschlange").fetchone()[0]

        def hinweis(art, quellzeit, kaufgrenze, ziel):
            with self.con:
                self.con.execute("DELETE FROM oeff_chance")
                self.con.execute("INSERT INTO oeff_chance (markt_id, item_id, tag, art, name, quellzeit, bekannt_seit, zuletzt, menge, kaufgrenze, einsatz, gold, ziel, min_unit, orderbuch, methode) "
                                 "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (m["id"], item, "2026-11-20", art, "Testware", quellzeit, quellzeit, quellzeit, 10, kaufgrenze, 10000, 5000, ziel, 900, 1, "t"))
            return marktdaten.chancen_ausgang(self.con, self.konfig, self.jetzt)[0]
        punkte = marktdaten.reihe(self.con, m, item, "h")
        start = punkte[10]["zeit"]
        spaeter = [p for p in punkte if start + 600 < p["zeit"] <= start + 72 * 3600]
        hoch, tief = max(p["min"] for p in spaeter), min(p["min"] for p in spaeter)
        a = hinweis("duenn", start, spaeter[0]["min"], hoch)                # Ziel = der hoechste spaetere Mindestpreis: wird erreicht
        self.assertEqual((a["status"], a["noch_da"]), ("erreicht", True))
        self.assertEqual(a["ergebnis"], hoch * 10 - (hoch * 10 * 5) // 100 - 10000)                  # zum Ziel, nach Provision, minus Einsatz
        a = hinweis("duenn", start, tief - 1, hoch + 1)                     # Ziel ueber allem, was kam: verfehlt, bewertet zum letzten Preis
        self.assertEqual((a["status"], a["noch_da"]), ("verfehlt", False))
        self.assertEqual(a["ergebnis"], spaeter[-1]["min"] * 10 - (spaeter[-1]["min"] * 10 * 5) // 100 - 10000)
        a = hinweis("duenn", self.jetzt - 7200, 1, 10**9)                   # noch keine 72 Stunden alt, Ziel bisher nicht erreicht
        self.assertEqual((a["status"], a["ergebnis"]), ("offen", None))

    def test_pruefliste_geht_als_pruefen_ins_addon(self):
        self.bestanden()
        liste = addon_export.pruefliste(self.con, self.konfig, self.jetzt)
        erwartet = marktdaten.pruefliste(self.con, self.konfig, self.jetzt)
        self.assertEqual([e["item"] for e in liste], [p["item_id"] for p in erwartet][:addon_export.MAX_PRUEFEN])
        for e in liste:
            self.assertEqual(e["aktion"], "pruefen")                        # nachsehen; eine Aktion "kaufen" gibt es nicht
            self.assertGreaterEqual(e["bis"], 0)
            self.assertGreater(e["menge"], 0)
        zurueck = lua_tabelle.lies_globale(addon_export.als_lua(dict(schema=1, empfehlungen=liste)))["RobsHandelDaten"]
        self.assertEqual(len(zurueck["empfehlungen"] or {}), len(liste))
        self.assertEqual(addon_export.pruefliste(self.con, self.konfig, self.jetzt, schon={e["item"] for e in liste}), [])
        # ein zu alter Marktstand liefert keine Liste: Menge und Grenze waeren dann irrefuehrend
        self.assertEqual(addon_export.pruefliste(self.con, self.konfig, self.jetzt + marktdaten.ALT_AB + 3600), [])


if __name__ == "__main__":
    unittest.main()
