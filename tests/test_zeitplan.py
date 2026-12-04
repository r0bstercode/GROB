"""„Ich habe 5 / 15 / 30 Minuten“ (Review 2, dritter Ausbau): Bausteine, Auswahl nach Gold je Minute, Seite."""

import unittest
import urllib.request

from handel.auswertung import besuch, lager, zeitplan
from handel.fenster import handelnseiten, seiten, server
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe

T = hilfe.DL_2 + 300
K = {"besuch": dict(schwelle_kupfer_je_minute=5000, mindestwert_kupfer=30000, minuten_wechsel=1.0, minuten_post=1.0, minuten_scan=0.5, minuten_je_einstellung=0.5,
                    minuten_haendler=2.0, sekunden_je_herstellung=6.0)}


def posten_ah(item, wert):
    return dict(item=item, name=item, qualitaet=1, menge=1, preis=100, laufzeit=24, netto=wert, gebuehr=1, haendler=0, chance=1.0, wert=wert, geprueft=False)


def lage(**charaktere):
    return dict(charaktere=[dict(name=n, einstellungen=e) for n, e in charaktere.items()])


class RechnungTest(unittest.TestCase):
    def test_ah_gang_nimmt_so_viele_posten_wie_passen(self):
        b = lage(Rob=[posten_ah("a", 50000), posten_ah("b", 30000), posten_ah("c", 20000), posten_ah("d", 10000)])
        bausteine = zeitplan.bloecke(K, b, [], [])
        self.assertEqual([(x["art"], x["sockel"], len(x["teile"])) for x in bausteine], [("ah", 2.5, 4)])
        p = zeitplan.plan(bausteine, 3.5, 5000)                                    # 2,5 Sockel + zwei Posten zu 0,5
        self.assertEqual([t["item"] for t in p["schritte"][0]["teile"]], ["a", "b"])          # die wertvollsten zuerst
        self.assertEqual((p["wert"], p["gebraucht"], p["je_minute"]), (80000, 3.5, 22857))
        self.assertEqual([d["grund"] for d in p["draussen"]], ["2 weitere Posten passen nicht mehr in die Zeit"])
        self.assertEqual(zeitplan.plan(bausteine, 2.9, 5000)["schritte"], [])                  # nicht einmal ein Posten passt
        voll = zeitplan.plan(bausteine, 30, 5000)
        self.assertEqual((len(voll["schritte"][0]["teile"]), voll["gebraucht"], voll["draussen"]), (4, 4.5, []))

    def test_reihenfolge_nach_gold_je_minute_und_schwelle(self):
        b = lage(Rob=[posten_ah("a", 60000)], Twink=[posten_ah("b", 9000)])
        haendler = [dict(item="h", name="h", qualitaet=0, menge=5, aktion="haendler", markierung=None, haendler=30000, orte={})]
        behalten = [dict(item="x", name="x", qualitaet=0, menge=5, aktion="haendler", markierung="behalten", haendler=90000, orte={})]
        bausteine = zeitplan.bloecke(K, b, haendler + behalten, [])
        self.assertEqual(sorted(x["art"] for x in bausteine), ["ah", "ah", "haendler"])
        self.assertEqual([x["wert"] for x in bausteine if x["art"] == "haendler"], [30000])    # Behaltenes geht nicht zum Haendler
        p = zeitplan.plan(bausteine, 30, 5000)
        # Rob: 60000 in 3 min = 20000 je Minute; Haendler: 30000 in 2 min = 15000; Twink: 9000 in 3 min = 3000, unter der Schwelle.
        self.assertEqual([(s["art"], s["je_minute"]) for s in p["schritte"]], [("ah", 20000), ("haendler", 15000)])
        self.assertEqual([(d["art"], d["grund"]) for d in p["draussen"]], [("ah", "unter der Schwelle")])
        self.assertEqual((p["wert"], p["gebraucht"]), (90000, 5.0))
        knapp = zeitplan.plan(bausteine, 2, 5000)                                              # nur der Haendler passt
        self.assertEqual([s["art"] for s in knapp["schritte"]], ["haendler"])
        self.assertIn("passt nicht mehr in die Zeit", [d["grund"] for d in knapp["draussen"]])
        self.assertEqual(len(zeitplan.plan(bausteine, 30, 0)["schritte"]), 3)                  # ohne Schwelle kommt alles hinein

    def test_verarbeitung_hat_nur_vorrang_wenn_sie_je_minute_lohnt(self):
        b = lage(Rob=[posten_ah("erz", 20000)])

        def rezept(mal, vorteil):
            return [dict(lohnt=True, vorteil=vorteil, mal=mal, stueck=mal, rezept="Schmelzen", beruf="Mining", produkt=dict(name="Barren", item="barren"), kann=["Rob-PvP"],
                         teile=[dict(item="erz", haendler=1)])]
        lohnt = zeitplan.bloecke(K, b, [], rezept(10, 50000))                                  # 10 x 6 s + 0,5 min = 1,5 min, 33333 je Minute
        self.assertEqual([(x["art"], x.get("minuten")) for x in lohnt], [("verarbeiten", 1.5)])          # das Erz wird verarbeitet, nicht roh verkauft
        zaeh = zeitplan.bloecke(K, b, [], rezept(100, 50000))                                  # 10,5 min, 4762 je Minute: unter der Schwelle
        self.assertEqual(sorted(x["art"] for x in zaeh), ["ah", "verarbeiten"])                # das Erz bleibt im Gang ans AH
        p = zeitplan.plan(zaeh, 30, 5000)
        self.assertEqual([s["art"] for s in p["schritte"]], ["ah"])
        self.assertEqual([(d["art"], d["grund"]) for d in p["draussen"]], [("verarbeiten", "unter der Schwelle")])
        self.assertEqual(zeitplan.bloecke(K, b, [], [dict(rezept(1, 0)[0], lohnt=False)])[0]["art"], "ah")


class SeiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("zeit")
        hilfe.einlesen(cls.con, cls.k, T)

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def test_plaene_aus_echten_dateien(self):
        markt, posten = lager.lagerliste(self.con, self.k, T)
        b = besuch.bewerte(self.con, self.k, T, posten, markt)
        plaene, bausteine = zeitplan.alle_plaene(self.k, b, posten, lager.herstellen(self.con, self.k, markt))
        self.assertEqual([p["minuten"] for p in plaene], [5, 15, 30])
        self.assertTrue(bausteine)
        schwelle = self.k["besuch"]["schwelle_kupfer_je_minute"]
        for p in plaene:
            self.assertLessEqual(p["gebraucht"], p["minuten"] + 1e-6)                          # kein Plan ueberzieht
            self.assertEqual(p["wert"], sum(s["wert"] for s in p["schritte"]))
            for s in p["schritte"]:
                self.assertGreaterEqual(s["wert"] / s["minuten"], schwelle)
        self.assertLessEqual(plaene[0]["wert"], plaene[1]["wert"])                             # mehr Zeit bringt nie weniger
        self.assertLessEqual(plaene[1]["wert"], plaene[2]["wert"])
        # Kein Item steht in einem Plan zweimal.
        for p in plaene:
            items = [t["item"] for s in p["schritte"] if s["art"] != "verarbeiten" for t in s["teile"]]
            self.assertEqual(len(items), len(set(items)))

    def test_seite(self):
        html = handelnseiten.seite_handeln(self.con, self.k, T, "tok", "alle", {"t": "15"})
        # seit D-1 Handeln mit Zeitfilter: ein Plan je Wahl (5/15/30 min als Filter statt drei Karten nebeneinander)
        for teil in ("href='/handeln?t=5'>5 min</a>", "aria-current='true'>15 min</a>", "href='/handeln?t=30'>30 min</a>", "<b>Plan 15 Minuten</b>", "von 15 Minuten",
                     "Was hier nicht mitgerechnet ist", "Angeln und Mining", "Nicht bewertbar",
                     "<a href='/probe'>Kaufen und teurer verkaufen</a></dt><dd>Gesperrt, bis das Probekonto", "Womit gerechnet wird",
                     "Geschätzt aus <code>einstellungen.toml</code>", "eine Faustregel", "Gekauft wird nichts"):
            self.assertIn(teil, html, teil)
        self.assertNotIn("<form", html)                                                        # die Seite zeigt nur an
        self.assertEqual((seiten.ALT_NAV["zeit"], seiten.ALT_ADRESSEN["/zeit"]), ("handeln", "/handeln?t=15"))                 # seit UX3 ein Filter der Ansicht Handeln
        leiste = html[html.index('<div class="bereiche">'):html.index("</nav>")]
        self.assertIn('<a class="an" href="/handeln">Handeln</a>', leiste)          # die alte Seite steht jetzt im Bereich Handeln
        srv = server.starte(self.k, port=0)
        try:
            r = urllib.request.urlopen("http://127.0.0.1:%d/zeit" % srv.server_address[1], timeout=20)
            self.assertEqual(r.status, 200)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_zeiten_stehen_in_der_konfiguration(self):
        self.assertEqual((self.k["besuch"]["minuten_haendler"], self.k["besuch"]["sekunden_je_herstellung"]), (2.0, 3.0))
        text = (hilfe.HIER.parent / "einstellungen.toml").read_text(encoding="utf8")
        self.assertIn("minuten_haendler = 2.0", text)
        self.assertIn("sekunden_je_herstellung = 3.0", text)


if __name__ == "__main__":
    unittest.main()
