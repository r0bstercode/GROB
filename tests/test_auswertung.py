"""Rechenkern, Lagerverkauf, Herstellen, Bilanz und die Eingaben im Fenster (Plan 7.2, 7.4, 7.7; Abnahmefaelle 1 und 2)."""

import unittest
import urllib.error
import urllib.parse
import urllib.request

from handel.auswertung import bilanz, lager, rechnen
from handel.fenster import analyseseiten, karten, lagerseiten, marktansicht, produktionseiten, seiten, server
from handel.sammler import fojji, preisdatei, syndicator, tsm
from tests import hilfe

T = hilfe.DL_2 + 300


class GebuehrTest(unittest.TestCase):
    def test_sieben_messwerte_aus_dem_spiel(self):
        """doku\\Erkundung.md: Haendlerpreis, Menge, Laufzeit, Gebuehr im Foto."""
        for h, menge, stunden, foto in ((6, 20, 2, 6), (6, 20, 8, 24), (6, 20, 24, 72),
                                        (11750, 1, 2, 587), (11750, 1, 8, 2350), (11750, 1, 24, 7050), (2, 1, 8, 1)):
            self.assertEqual(rechnen.gebuehr(h, menge, stunden), foto, (h, menge, stunden))

    def test_mindestgebuehr_und_laufzeiten(self):
        self.assertEqual(rechnen.gebuehr(0, 5, 24), 1)
        with self.assertRaises(ValueError):
            rechnen.gebuehr(100, 1, 12)

    def test_verkaufschance(self):
        self.assertEqual([rechnen.chance(v) for v in (0.03, 0.10, 0.249, 0.25, 0.40, 0.60, 0.99)], [0.17, 0.45, 0.45, 0.67, 0.79, 0.93, 0.93])
        self.assertAlmostEqual(rechnen.fehlversuche(0.5), 0.21 / 0.79)

    def test_erwartetes_netto_handrechnung(self):
        # 20 Stueck zu 1 s, Haendler 10 c, Quote 0,5: brutto 2000, Provision 100, D = 10*20*0,6 = 120, R*D = 0,2658*120 = 32
        self.assertEqual(rechnen.erwartetes_netto(20, 100, 0.5, 10, 24), (1900 - 32, 120, 32))
        self.assertEqual(rechnen.netto_aus_brutto(101), 96)     # die Provision wird auf ganze Kupfer abgerundet
        # Beleg A4, Abrechnung vom 29.11.2026: 1 g 50 s 95 c Preis, 7 s 54 c Provision, 5 s 87 c Gebuehr zurueck, 1 g 49 s 28 c ausgezahlt
        self.assertEqual(rechnen.netto_aus_brutto(15095), 15095 - 754)
        self.assertEqual(rechnen.netto_aus_brutto(15095) + 587, 14928)
        self.assertEqual(rechnen.gebuehr(11750, 1, 2), 587)
        self.assertEqual(rechnen.laufzeit(20, 100, 0.5, 10), 24)
        self.assertEqual(rechnen.laufzeit(1, 20000, 0.5, 11750), 8)   # Gebuehr fuer 24 h ueber 10 % des Erloeses


class AbrechnungTest(unittest.TestCase):
    """Abnahmefall 1: 20 Stueck zu 18 s gekauft, zu 26 s verkauft, 5 % Provision, 10 s verlorene Gebuehr = 1 g 24 s."""

    def test_vom_brutto_und_vom_netto_gleich(self):
        a = rechnen.Posten()
        a.kaufe(20, 20 * 1800)
        a.verliere_gebuehr(1000)
        a.verkaufe_brutto(20, 20 * 2600)
        b = rechnen.Posten()
        b.kaufe(20, 20 * 1800)
        b.verliere_gebuehr(1000)
        b.verkaufe_netto(20, 20 * 2470)        # so bucht TSM: 24 s 70 c je Stueck
        self.assertEqual(a.erloes, 49400)
        self.assertEqual(a.realisierter_gewinn, 12400)
        self.assertEqual(b.realisierter_gewinn, 12400)
        self.assertEqual((a.bestand, a.einstand_bestand, a.gewinn_offen), (0, 0, False))

    def test_teilverkauf_bucht_nur_den_einstand_der_verkauften(self):
        p = rechnen.Posten()
        p.kaufe(20, 20 * 1800)
        p.verliere_gebuehr(1000)
        p.verkaufe_netto(8, 8 * 2470)
        self.assertEqual(p.einstand_verkauft, 14400)
        self.assertEqual(p.realisierter_gewinn, 19760 - 14400 - 1000)     # 43 s 60 c
        self.assertEqual((p.bestand, p.einstand_bestand), (12, 21600))

    def test_mehrere_einkaeufe_aeltester_zuerst(self):
        p = rechnen.Posten()
        p.kaufe(10, 1000)
        p.kaufe(10, 3000)
        p.verkaufe_netto(15, 6000)
        self.assertEqual(p.einstand_verkauft, 1000 + 1500)
        self.assertEqual((p.bestand, p.einstand_bestand), (5, 1500))

    def test_unbekannter_einstand_bleibt_offen(self):
        p = rechnen.Posten()
        p.kaufe(5, 500)
        p.verkaufe_netto(8, 1600)
        self.assertTrue(p.gewinn_offen)
        self.assertEqual((p.verkauft_ohne_einstand, p.erloes_ohne_einstand), (3, 600))
        self.assertEqual(p.realisierter_gewinn, 1000 - 500)       # nur die fuenf Stueck mit bekanntem Einkauf


class OrdermengeTest(unittest.TestCase):
    """Abnahmefall 2: ein billiges Stueck vor 99 teuren ergibt eine Order ueber ein Stueck oder eine Ablehnung, nie ueber 100."""

    def test_ein_billiges_vor_99_teuren(self):
        buch = [(1000, 1), (5000, 99)]
        self.assertEqual(rechnen.kaufbare_menge(buch, 1200, 100), 1)
        self.assertEqual(rechnen.kaufbare_menge(buch, 900, 100), 0)
        self.assertEqual(rechnen.kaufbare_menge(buch, 5000, 100), 100)

    def test_ohne_pruefung_nur_ein_stueck(self):
        self.assertEqual(rechnen.kaufbare_menge(None, 10 ** 9, 100), 1)

    def test_arcanite_bar_orderbuch_vom_foto(self):
        buch = [(390079, 2), (394479, 5)]
        self.assertEqual(rechnen.kaufbare_menge(buch, 390079, 20), 2)


def markt(**kw):
    m = dict(item="i:1", name="Ding", qualitaet=1, stapel=20, H=100, HE=None, min=1000, n=50, akt=1000, mv14=1000, h60=1100, rmv=1000,
             vpt=40.0, vq=0.5, N=1000, im_stand=True)
    m.update(kw)
    return m


class LagerRegelTest(unittest.TestCase):
    def test_regel_2_kein_preis(self):
        self.assertEqual(lager.bewerte_posten(markt(N=None), 10)["regel"], 2)
        self.assertEqual(lager.bewerte_posten(markt(vq=None), 10)["regel"], 2)

    def test_regel_3_haendler_schlaegt_ah(self):
        p = lager.bewerte_posten(markt(H=950), 10)
        self.assertEqual((p["regel"], p["aktion"], p["haendler"]), (3, "haendler", 9500))

    def test_regel_4_mithril_plate_bracers_quote_0_03(self):
        p = lager.bewerte_posten(markt(vq=0.03, N=50000, mv14=50000, akt=50000, H=1000), 1)
        self.assertIn(p["aktion"], ("haendler", "haendler_oder_behalten"))
        p = lager.bewerte_posten(markt(vq=0.03, H=1), 100)
        self.assertEqual((p["regel"], p["aktion"]), (4, "haendler_oder_behalten"))

    def test_regel_5_kleiner_posten(self):
        self.assertEqual(lager.bewerte_posten(markt(H=1), 1)["regel"], 5)

    def test_regel_6_halten_bei_niedrigem_preis(self):
        p = lager.bewerte_posten(markt(akt=800, min=800, H=1), 10)
        self.assertEqual((p["regel"], p["aktion"]), (6, "halten"))
        self.assertEqual(lager.bewerte_posten(markt(akt=800, min=800, H=1, vq=0.3), 10)["aktion"], "ah_pruefen")

    def test_regel_7_ah_mit_preis_menge_laufzeit(self):
        p = lager.bewerte_posten(markt(H=1), 30)
        self.assertEqual((p["regel"], p["aktion"]), (7, "ah"))
        self.assertEqual(p["preis"], 1000)                 # akt, weil kein billigeres Angebot bekannt ist
        self.assertEqual(p["einstell_menge"], 10)          # hoechstens 25 % der regionalen Tagesmenge
        self.assertEqual(p["laufzeit"], 24)
        self.assertEqual(p["netto_einstellung"], rechnen.erwartetes_netto(10, 1000, 0.5, 1, 24)[0])

    def test_preis_unter_bekanntem_mindestpreis(self):
        self.assertEqual(lager.bewerte_posten(markt(H=1, min=950, akt=1000), 10)["preis"], 949)
        p = lager.bewerte_posten(markt(H=1, min=300, akt=1000), 10)        # ein Ausreisser weit unten: erst nachsehen
        self.assertEqual((p["aktion"], p["preis"]), ("ah_pruefen", None))

    def test_mit_pruefung_ein_kupfer_unter_dem_billigsten_fremden(self):
        scan = dict(zeit=1, zeilen=[(980, 5, 0), (990, 40, 0), (500, 3, 1)])      # die eigene Auktion zaehlt nicht
        p = lager.bewerte_posten(markt(H=1), 10, scan)
        self.assertEqual((p["aktion"], p["preis"]), ("ah", 979))
        p = lager.bewerte_posten(markt(H=1), 10, dict(zeit=1, zeilen=[(2000, 5, 0)]))
        self.assertEqual(p["preis"], 1500)                 # ueberteuertes Einzelangebot: gekappt bei 150 % des Normalpreises
        p = lager.bewerte_posten(markt(H=1), 10, dict(zeit=1, zeilen=[(1200, 5, 0)]))
        self.assertEqual(p["preis"], 1199)                 # der Markt steht hoeher als ueblich: knapp darunter, nicht darunter weg
        p = lager.bewerte_posten(markt(H=1), 10, dict(zeit=1, zeilen=[(500, 3, 1)]))
        self.assertEqual(p["preis"], 1020)                 # kein fremdes Angebot: oberer Rand des Ueblichen
        p = lager.bewerte_posten(markt(H=1), 10, dict(zeit=1, zeilen=[(700, 5, 0)]))
        self.assertEqual((p["aktion"], p["preis"]), ("halten", None))       # unter der Untergrenze: nicht unterbieten

    def test_hoechstens_drei_aktionen_und_festlegungen(self):
        posten = []
        for i in range(6):
            p = lager.bewerte_posten(markt(item="i:%d" % i, H=1, N=1000 + i * 100, mv14=1000 + i * 100, akt=1000 + i * 100, min=None), 10)
            p["markierung"] = "behalten" if i == 5 else None
            posten.append(p)
        a = lager.aktionen(posten, [], 3)
        self.assertEqual([x["daten"]["item"] for x in a], ["i:4", "i:3", "i:2"])   # i:5 ist behalten

    def test_handeingabe(self):
        self.assertEqual(lager.lies_orderbuch("39g 0s 79c 2\n39g44s79c x 5\n\n0,26 40\n12 1 stück"), [(2600, 40), (120000, 1), (390079, 2), (394479, 5)])
        self.assertEqual(lager.lies_preis("395000c"), 395000)
        for kaputt in ("", "abc 3", "1g", "1g 200s 3", "1g 0"):
            with self.assertRaises(ValueError, msg=kaputt):
                lager.lies_orderbuch(kaputt)


class MitEchtenDatenTest(unittest.TestCase):
    """Bestand von 04:21, Preisstand von 06:21, Buchhaltung von 04:21."""

    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("ausw")
        hilfe.einlesen(cls.con, cls.k, T)
        with cls.con:
            cls.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16153,'Mining','Smelt Thorium','i:12359',1,1)")
            cls.con.execute("INSERT INTO rezept_zutat VALUES (16153,'i:10620',1)")
            cls.con.execute("INSERT INTO rezept_kann VALUES (16153,'Rob',1)")

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def test_lagerliste_deckt_den_handelbaren_bestand(self):
        markt_, posten = lager.lagerliste(self.con, self.k, T)
        self.assertEqual((len(posten), sum(p["menge"] for p in posten)), (89, 1158))
        self.assertTrue(all(p["regel"] in (2, 3, 4, 5, 6, 7) for p in posten))
        erz = {p["item"]: p for p in posten}["i:10620"]            # Thorium Ore
        self.assertEqual((erz["menge"], erz["H"], erz["evidenz"]), (77, 250, "lokal angeboten"))
        self.assertEqual(erz["netto"], rechnen.erwartetes_netto(77, erz["N"] * 0.95, erz["vq"], 250, 24)[0])
        akt = lager.aktionen(posten, lager.herstellen(self.con, self.k, markt_), 3)
        self.assertLessEqual(len(akt), 3)
        self.assertEqual(len({a["daten"].get("item", a["daten"].get("zauber")) for a in akt}), len(akt))

    def test_thorium_roh_oder_verarbeiten(self):
        # Ein anderer Test dieser Klasse legt das Erz als "behalten" fest; hier zaehlt der ganze Bestand.
        r = [x for x in lager.herstellen(self.con, self.k, bestand=lager.bestand_je_item(self.con)) if x["zauber"] == 16153][0]
        self.assertEqual((r["mal"], r["stueck"], r["kauf"]), (77, 77, 0))
        self.assertEqual(r["vorteil"], r["netto"] - r["aufgegeben"])
        self.assertEqual(r["teile"][0]["menge"], 77)
        self.assertEqual(r["lohnt"], r["vorteil"] >= max(10000, r["aufgegeben"] // 10) and r["produkt"]["vq"] >= 0.25 and r["produkt"]["vpt"] >= 1)

    def test_bilanz_stimmt_mit_tsm_auf_den_kupfer(self):
        z = bilanz.je_item(self.con, "PvP", lager.Markt(self.con, self.k))
        s = bilanz.summen(z)
        soll = tsm.buchungssummen(self.con, "PvP")
        self.assertEqual(s["erloes_ah"], soll[("verkauf", "Auction")]["kupfer"])
        self.assertEqual(s["erloes_haendler"], soll[("verkauf", "Vendor")]["kupfer"])
        self.assertEqual(s["einkauf"], soll[("kauf", "Auction")]["kupfer"] + soll[("kauf", "Vendor")]["kupfer"])
        # jeder Kupfer Erloes ist entweder einem Einkauf zugeordnet oder als offen ausgewiesen
        self.assertEqual(s["erloes_ah"] + s["erloes_haendler"], s["gewinn"] + s["einstand_verkauft"] + s["offen_erloes"])
        self.assertEqual(s["einkauf"], s["einstand_verkauft"] + s["rest_einstand"])

    def test_fojji_rezepte(self):
        text = ('FojjiCoreDB = {\n["professions"] = {\n["Rob--1"] = {\n["Mining"] = {\n["rank"] = 300,\n["list"] = {\n{\n["spell"] = 99001,\n["name"] = "Test",\n'
                '["item"] = 12359,\n["made"] = 2,\n["reagents"] = {\n{\n10620, -- [1]\n3, -- [2]\n}, -- [1]\n},\n}, -- [1]\n},\n},\n},\n},\n}\n').encode()
        e = fojji.verarbeite(self.con, self.k, hilfe.gelesen(text), jetzt=T, pfad="f")
        self.assertEqual(e["ergebnis"], "ok")
        self.assertEqual(tuple(self.con.execute("SELECT beruf, name, produkt, ausbeute FROM rezept WHERE zauber=99001").fetchone()), ("Mining", "Test", "i:12359", 2))
        self.assertEqual(self.con.execute("SELECT menge FROM rezept_zutat WHERE zauber=99001 AND item='i:10620'").fetchone()[0], 3)
        self.assertEqual(fojji.verarbeite(self.con, self.k, hilfe.gelesen(b"FojjiCoreDB = {\n}\n"), jetzt=T, pfad="f")["ergebnis"], "abgewiesen")

    def test_seiten_und_eingaben(self):
        # seit D-1: Zeug, Herstellen und Bilanz sind die Reiter Lager › Bestand, Produktion › Rezepte und Analysen › Bilanz
        for html in (karten.seite_jetzt(self.con, self.k, T, "tok"), lagerseiten.seite_lager(self.con, self.k, T, "tok", "bestand", {}),
                     produktionseiten.seite_produktion(self.con, self.k, T, "tok", "rezepte", {}), analyseseiten.seite_analysen(self.con, self.k, T, "tok", "bilanz", {})):
            self.assertNotRegex(html, r"(src|href)=[\"']?(https?:)?//")
            self.assertNotIn("<script", seiten.ohne_skript(html))
        jetzt_html = karten.seite_jetzt(self.con, self.k, T, "tok")
        # Seit dem Cockpit (C4) zeigt die Startseite die Liste der Engine statt der drei Aktionskarten; die Karten stehen unter /besuch und /zeit.
        # Seit UX2 ist diese Liste die eine Tabelle "Heute handeln" (je Zeile ein tbody mit Aufklappzeile).
        handeln = jetzt_html[jetzt_html.index("id='handeln'"):].split("</table>")[0]
        self.assertGreaterEqual(handeln.count("<td class='a'>"), 1)
        self.assertLessEqual(handeln.count("<td class='a'>"), karten.HOECHSTENS_ZEILEN)
        # seit D-1 heisst die Rezepttabelle der Item-Seite ohne Fragezeichen "Roh verkaufen oder verarbeiten"
        self.assertIn("Roh verkaufen oder verarbeiten</span>", marktansicht.seite_item(self.con, self.k, T, "tok", "", {"s": "i:10620"}))
        srv = server.starte(self.k, port=0)
        try:
            basis = "http://127.0.0.1:%d" % srv.server_address[1]

            def sende(pfad, **felder):
                req = urllib.request.Request(basis + pfad, data=urllib.parse.urlencode(felder).encode(), method="POST")
                return urllib.request.urlopen(req, timeout=10)
            for pfad in ("/", "/zeug", "/herstellen", "/bilanz", "/status", "/item?s=i:10620"):
                self.assertEqual(urllib.request.urlopen(basis + pfad, timeout=10).status, 200, pfad)
            # ohne gueltiges Kennzeichen der Seite wird nichts gespeichert
            with self.assertRaises(urllib.error.HTTPError) as c:
                sende("/pruefung", token="falsch", item="i:10620", zeilen="15s 20")
            self.assertEqual(c.exception.code, 403)
            self.assertEqual(self.con.execute("SELECT COUNT(*) FROM scan").fetchone()[0], 0)
            r = sende("/pruefung", token=srv.token, item="i:10620", zeilen="16s 40\n18s 200")
            self.assertIn("2 Preisstufen", r.read().decode("utf8"))
            self.assertEqual([tuple(z) for z in self.con.execute("SELECT preis, menge FROM scan_zeile ORDER BY lfd")], [(1600, 40), (1800, 200)])
            sende("/pruefung", token=srv.token, item="i:10620", zeilen="quatsch")
            self.assertEqual(self.con.execute("SELECT COUNT(*) FROM scan").fetchone()[0], 1)
            erz = {p["item"]: p for p in lager.lagerliste(self.con, self.k, int(__import__("time").time()))[1]}["i:10620"]
            self.assertEqual((erz["aktion"], erz["preis"]), ("ah", 1599))
            sende("/markierung", token=srv.token, item="i:10620", zustand="behalten")
            self.assertEqual(lager.markierungen(self.con)["i:10620"], "behalten")
            sende("/markierung", token=srv.token, item="i:10620", zustand="loeschen")
            self.assertEqual(lager.markierungen(self.con)["i:10620"], "behalten")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
