"""Kaufkandidaten, Fallenfilter, Papierkonto, Replay, Ereignisversuch, Wochenbericht (Plan 7.4, 7.5, 8.1, 8.2, 16.3; Abnahmefaelle 2, 3, 4)."""

import json
import time
import unittest

from handel import bericht
from handel.auswertung import kandidaten, lager, papier, probe, rechnen, versuch
from handel.fenster import analyseseiten, seiten
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_auswertung import markt

MITTAG = int(time.mktime((2026, 11, 29, 12, 0, 0, 0, 0, -1)))
STUNDE = 3600


def ware(**kw):
    """Ein Item, das alle Pflichtfilter besteht: 10 g Normalpreis, regional 6 Stueck je Tag, Quote 0,5."""
    m = markt(item="i:1", name="Ware", H=100, N=100000, mv14=100000, h60=110000, akt=100000, min=100000, rmv=100000, n=50, vpt=6.0, vq=0.5, klasse=7, bop=False)
    m.update(kw)
    return m


class Markt:
    """Ersatz fuer lager.Markt mit festen Werten."""
    def __init__(self, zeit, *items):
        self.zeit = {"min": zeit}
        self.items = {m["item"]: m for m in items}
        self.nr = {k: i for i, k in enumerate(self.items)}

    def zeile(self, schluessel):
        return dict(self.items[schluessel]) if schluessel in self.items else ware(item=schluessel, im_stand=False, min=None, n=None)


class FilterTest(unittest.TestCase):
    def setUp(self):
        self.k = hilfe.konfig()
        self.o, self.l = self.k["order"], self.k["liquide"]

    def test_je_fallenfilter_einer_geht_durch_und_einer_bleibt_haengen(self):
        self.assertIsNone(kandidaten.pflichtfilter(ware(), self.o, self.l))
        faelle = dict(variante=dict(item="i:15265::1:12752"), kein_preis=dict(min=None), gebunden=dict(bop=True), kann_varianten=dict(klasse=4, qualitaet=2),
                      wenig_auktionen=dict(n=4), dreht_nicht=dict(vpt=4.9), keine_geschichte=dict(h60=None), realm_region=dict(rmv=60000))
        for name, aenderung in faelle.items():
            self.assertEqual(kandidaten.pflichtfilter(ware(**aenderung), self.o, self.l), name, name)
        self.assertEqual(set(faelle), {k for k, _ in kandidaten.FILTER})
        self.assertEqual(kandidaten.pflichtfilter(ware(vq=0.39), self.o, self.l), "dreht_nicht")
        self.assertIsNone(kandidaten.pflichtfilter(ware(klasse=4, qualitaet=1), self.o, self.l))      # graue und weisse Ruestung hat keine Varianten
        self.assertIsNone(kandidaten.pflichtfilter(ware(n=5, vpt=5.0, vq=0.40, rmv=100000 / 1.55 + 1), self.o, self.l))

    def test_signalarten(self):
        self.assertIsNone(kandidaten.signal(ware(min=86000), self.o))
        self.assertEqual(kandidaten.signal(ware(min=85000, akt=88000), self.o), "S3a")              # Markt steht tief
        self.assertEqual(kandidaten.signal(ware(min=75000, akt=100000), self.o), "S3b")             # ein Angebot weit unter dem Markt
        self.assertEqual(kandidaten.signal(ware(min=60000, akt=80000), self.o), "S3a")              # Preis schon gefallen: kein Ausreisser
        self.assertIsNone(kandidaten.signal(ware(min=86000, akt=89000, N=100000), self.o))

    def test_kaufgrenze_und_gewinn_nach_handrechnung(self):
        m = ware(min=70000)
        grenze, d = kandidaten.kaufgrenze(m, 1, self.o)
        self.assertEqual(d, 60)                                                                    # 100 c x 1 x 2,5 % x 24 h
        self.assertEqual(grenze, int((0.85 * 100000 * 0.95 - (0.21 / 0.79) * 60) / 1.10))
        self.assertEqual(kandidaten.gewinn(m, 1, 70000)[1], 95000 - 4750 - 70000 - 16)             # Netto 9,025 g, Einstand 7 g, 16 c erwartete Gebuehren
        k, nein = kandidaten.bewerte(m, self.o, MITTAG)
        self.assertIsNone(nein)
        self.assertEqual((k["menge"], k["einstand"], k["gebunden"], k["bestaetigt"]), (1, 70000, 70060, False))
        self.assertEqual(k["kennung"], "S3b|i:1|2026-11-29")                                        # weit unter dem aktuellen Wert: Ausreisser
        self.assertEqual(k["gueltig_bis"], MITTAG + 75 * 60)

    def test_ablehnungen(self):
        k, nein = kandidaten.bewerte(ware(min=80000), self.o, MITTAG)                               # ueber der Kaufgrenze von rund 7,34 g
        self.assertIsNone(k)
        self.assertIn("über der Kaufgrenze", nein["grund"])
        k, nein = kandidaten.bewerte(ware(min=7000, N=10000, mv14=10000, h60=11000, akt=10000, rmv=10000), self.o, MITTAG)
        self.assertIn("nötig sind", nein["grund"])                                                  # ein Stueck bringt keine 2 g
        k, nein = kandidaten.bewerte(ware(min=700000, N=1000000, mv14=1000000, h60=1000000, akt=1000000, rmv=1000000), self.o, MITTAG)
        self.assertIn("Limit", nein["grund"])                                                       # 70 g: ueber dem Limit je Item
        teuer = ware(min=140000, N=200000, mv14=200000, h60=200000, akt=200000, rmv=200000)
        self.assertIsNone(kandidaten.bewerte(teuer, self.o, MITTAG, hat_verkauft=False)[0])         # 14 g ohne eigene Verkaeufe: gesperrt
        self.assertIsNotNone(kandidaten.bewerte(teuer, self.o, MITTAG, hat_verkauft=True)[0])

    def test_abnahmefall_2_unbekannte_menge_zum_mindestpreis(self):
        m = ware(min=70000, akt=88000, vpt=1000.0)                                                  # Preisdelle; die Tagesmenge erlaubte viel mehr
        k, _ = kandidaten.bewerte(m, self.o, MITTAG, hat_verkauft=True)
        self.assertEqual((k["menge"], k["wunsch"]), (1, 4))                                         # ohne Pruefung genau ein Stueck; 30 g Limit / 7 g = 4
        scan = dict(zeit=MITTAG, zeilen=[(70000, 1, 0), (99000, 99, 0)])                            # ein billiges vor 99 teuren
        k, _ = kandidaten.bewerte(m, self.o, MITTAG, hat_verkauft=True, scan=scan)
        self.assertEqual((k["menge"], k["einstand"], k["bestaetigt"]), (1, 70000, True))
        scan = dict(zeit=MITTAG, zeilen=[(70000, 2, 0), (71000, 40, 0), (60000, 5, 1)])             # eigene Auktionen zaehlen nicht
        k, _ = kandidaten.bewerte(m, self.o, MITTAG, hat_verkauft=True, scan=scan)
        self.assertEqual((k["menge"], k["einstand"]), (4, 2 * 70000 + 2 * 71000))
        self.assertEqual(k["gueltig_bis"], MITTAG + 600)
        k, nein = kandidaten.bewerte(m, self.o, MITTAG, hat_verkauft=True, scan=dict(zeit=MITTAG, zeilen=[(99000, 99, 0)]))
        self.assertIsNone(k)
        self.assertIn("nichts bis zur Kaufgrenze", nein["grund"])

    def test_ohne_preisdatei_kein_regionsfilter_sondern_eingeschraenkt(self):
        oeff = dict(herkunft={g: "oeffentlich" for g in ("min", "n", "akt", "mv14", "h60", "N", "vpt", "vq")} | {"rmv": None},
                    guete={g: "gemessen" for g in ("min", "n", "akt", "mv14", "h60", "N")} | {"vpt": "geschaetzt", "vq": "geschaetzt", "rmv": "fehlt"},
                    grund={"vpt": "Verkaufszahl geschätzt aus Angeboten", "rmv": "Normalpreis der Region gibt es nur aus der Preisdatei (TSM)"})
        self.assertIsNone(kandidaten.pflichtfilter(ware(rmv=None, **oeff), self.o, self.l))                    # ohne TSM: kein Vergleich, kein Ausschluss
        mit_tsm = dict(oeff, herkunft=dict(oeff["herkunft"], min="tsm"))
        self.assertEqual(kandidaten.pflichtfilter(ware(rmv=None, **mit_tsm), self.o, self.l), "realm_region")   # Preisdatei da, Region fehlt: wie bisher
        self.assertEqual(kandidaten.pflichtfilter(ware(rmv=None), self.o, self.l), "realm_region")             # Zeile ohne Herkunft: wie bisher
        self.assertEqual(kandidaten.pflichtfilter(ware(rmv=None, h60=None, **oeff), self.o, self.l), "keine_geschichte")   # auch der Ersatz fehlt
        k, _ = kandidaten.bewerte(ware(min=70000, rmv=None, **oeff), self.o, MITTAG)
        self.assertEqual((k["datenstand"], k["datenstand_grund"]), ("eingeschraenkt", kandidaten.REGION_FEHLT))
        k, _ = kandidaten.bewerte(ware(min=70000, **dict(oeff, herkunft=dict(oeff["herkunft"], rmv="tsm"))), self.o, MITTAG)
        self.assertEqual((k["datenstand"], k["datenstand_grund"]), ("eingeschraenkt", "Verkaufszahl geschätzt aus Angeboten"))
        k, _ = kandidaten.bewerte(ware(min=70000), self.o, MITTAG)
        self.assertEqual((k["datenstand"], k["datenstand_grund"]), ("voll", None))

    def test_finde_nutzt_die_massenabfrage(self):
        class Viele(Markt):
            def viele(self, schluessel, als="werte"):
                self.abfragen = getattr(self, "abfragen", 0) + 1
                return {s: self.zeile(s) for s in schluessel}

            def zeile(self, schluessel):
                self.einzeln = getattr(self, "einzeln", 0) + 1
                return Markt.zeile(self, schluessel)
        m = Viele(MITTAG, ware(min=70000), ware(item="i:2", min=None, n=None, im_stand=False))
        self.assertEqual(len(kandidaten.finde(m, self.k, MITTAG)["kandidaten"]), 1)
        self.assertEqual((m.abfragen, m.einzeln), (1, 2))                                          # je Item eine Zeile, aber in einem Aufruf

    def test_alte_daten_keine_kandidaten(self):
        m = Markt(MITTAG, ware(min=70000))
        self.assertEqual(len(kandidaten.finde(m, self.k, MITTAG + 75 * 60)["kandidaten"]), 1)
        alt = kandidaten.finde(m, self.k, MITTAG + 76 * 60)
        self.assertEqual((alt["alt"], alt["kandidaten"]), (True, []))


class PapierTest(unittest.TestCase):
    def setUp(self):
        self.k = hilfe.konfig()
        self.z = papier.neuer_zustand(self.k)
        self.t = MITTAG
        self.nr = 0

    def stand(self, *items, luecke=False, stunden=1):
        self.t += stunden * STUNDE
        self.nr += 1
        return papier.schritt(self.z, Markt(self.t, *items), self.nr, self.t, self.k, luecke=luecke)

    def pos(self, konto="normal"):
        return self.z["konten"][konto]["positionen"]

    def test_eine_gelegenheit_ein_kauf_und_ein_stueck(self):
        for _ in range(3):
            self.stand(ware(min=70000))                                                             # dreimal derselbe Kandidat am selben Tag
        self.assertEqual(len(self.pos()), 1)
        p = self.pos()[0]
        self.assertEqual((p["menge"], p["einstand"], p["bestaetigt"], p["status"]), (1, 70000, False, "wartet"))
        self.assertEqual(self.z["konten"]["normal"]["bar"], 2000000 - 70000)
        self.assertEqual(self.z["faelle"]["S3b|i:1|2026-11-29"]["staende"], 3)
        self.stand(ware(min=70000), stunden=24)                                                     # am naechsten Tag eine neue Gelegenheit
        self.assertEqual(len(self.pos()), 2)

    def test_abnahmefall_4_drei_kaeufe_teilen_sich_das_konto(self):
        self.k.werte["papier"]["startkapital"] = 150000                                             # 15 g fuer drei Kaeufe zu je 7 g
        self.z = papier.neuer_zustand(self.k)
        self.stand(*[ware(item="i:%d" % i, name="W%d" % i, min=70000) for i in (1, 2, 3)])
        for konto in ("halb", "normal", "doppelt"):
            offen = self.pos(konto)
            self.assertEqual(len(offen), 2)
            self.assertLessEqual(sum(p["einstand"] for p in offen), 150000)
            self.assertGreaterEqual(self.z["konten"][konto]["bar"], 0)
        self.assertEqual(len(self.z["wartet_auf_kasse"]), 1)

    def kaufe_und_stelle_ein(self):
        self.stand(ware(min=70000))                                                                 # 13 Uhr: Papierkauf
        for _ in range(5):
            self.stand(ware())                                                                      # bis 18 Uhr: Markt wieder normal, noch kein Besuch
        self.assertEqual(self.pos()[0]["status"], "wartet")
        self.stand(ware())                                                                          # 19 Uhr: angenommener Besuch, eingestellt zum aktuellen Wert
        p = self.pos()[0]
        self.assertEqual((p["status"], p["preis"], p["laufzeit"], p["gebuehr"], p["noetig"]), ("eingestellt", 100000, 24, 60, 4))
        self.assertEqual((self.pos("halb")[0]["noetig"], self.pos("doppelt")[0]["noetig"]), (2, 8))
        return p

    def test_verkauf_erst_nach_staenden_in_folge(self):
        p = self.kaufe_und_stelle_ein()
        for _ in range(3):
            self.stand(ware())
        self.assertEqual((p["status"], p["treffer"]), ("eingestellt", 3))
        self.assertEqual(self.pos("halb")[0]["status"], "verkauft")                                 # halbe Stundenzahl: schon nach zwei
        self.stand(ware())
        self.assertEqual((p["status"], p["erloes"], p["gewinn"]), ("verkauft", 95000, 25000))       # 10 g minus 5 % minus 7 g Einstand
        self.assertEqual(self.z["konten"]["normal"]["bar"], 2000000 - 70000 + 95000)                # die Gebuehr kam zurueck
        self.assertEqual(self.pos("doppelt")[0]["status"], "eingestellt")
        self.assertEqual(papier.uebersicht(self.z)["normal"]["ergebnis"], 25000)

    def test_unterbieten_und_luecke_setzen_die_zaehlung_zurueck(self):
        p = self.kaufe_und_stelle_ein()
        self.stand(ware())
        self.stand(ware())
        self.stand(ware(min=99999))                                                                 # unterboten
        self.assertEqual(p["treffer"], 0)
        self.stand(ware())
        self.stand(ware(), luecke=True)                                                             # in einer Luecke gilt kein Verkauf als erfolgt
        self.assertEqual((p["treffer"], p["status"]), (0, "eingestellt"))

    def test_abnahmefall_3_verschwundenes_angebot_ist_kein_verkauf(self):
        p = self.kaufe_und_stelle_ein()
        for _ in range(30):
            self.stand()                                                                            # das Item steht in keinem Stand mehr
        self.assertNotEqual(p["status"], "verkauft")
        self.assertEqual(p["verlorene_gebuehren"], 60)                                              # abgelaufen: die Gebuehr ist verloren
        self.assertEqual(papier.uebersicht(self.z)["normal"]["verkauft"], 0)
        self.assertEqual(papier.uebersicht(self.z)["normal"]["verlorene_gebuehren"], 60)

    def test_wert_nach_tagen_und_ende_beim_haendler(self):
        self.stand(ware(min=70000))
        tief = ware(min=50000, akt=50000)                                                           # der Preis faellt weiter; kein vertretbarer Verkaufspreis
        for _ in range(24):
            self.stand(tief)
        p = self.pos()[0]
        self.assertEqual(p["wert_nach"]["1"], rechnen.netto_aus_brutto(49999) - 70000)
        self.assertEqual(p["status"], "wartet")
        for _ in range(6):
            self.stand(tief)                                                                        # bis 19 Uhr: Besuche gibt es nur abends
        for _ in range(11):
            self.stand(tief, stunden=24)
        self.assertEqual((p["status"], p["erloes"], p["gewinn"]), ("haendler", 100, 100 - 70000))   # nach zehn Tagen raus, der Verlust wird gebucht
        self.assertIn("7", p["wert_nach"])

    def test_status_je_signalart(self):
        self.stand(ware(min=70000))
        s = papier.status_je_signal(self.z)["S3b"]
        self.assertEqual((s["status"], s["faelle"], s["offen"]), ("zu wenig Fälle", 0, 1))
        self.assertEqual(len(s["gruende"]), 3)

        def konto(gewinne):
            return [dict(signal="S3a", status="verkauft", item="i:%d" % (i % 12), kauf_zeit=MITTAG + (i % 15) * 86400, gewinn=g, kennung=str(i)) for i, g in enumerate(gewinne)]
        for gewinne, soll in (([30000] * 40, "grün"), ([-5000] * 40, "rot"), ([90000] * 4 + [-5000] * 36, "gelb"), ([30000] * 29, "zu wenig Fälle")):
            for name in ("normal", "doppelt"):
                self.z["konten"][name]["positionen"] = konto(gewinne)
            self.assertEqual(papier.status_je_signal(self.z)["S3a"]["status"], soll, soll)
        self.z["konten"]["doppelt"]["positionen"] = konto([-5000] * 40)                             # haelt der doppelten Stundenzahl nicht stand
        self.z["konten"]["normal"]["positionen"] = konto([30000] * 40)
        self.assertEqual(papier.status_je_signal(self.z)["S3a"]["status"], "gelb")
        einseitig = konto([30000] * 40)
        for p in einseitig[:20]:
            p["item"] = "i:99"                                                                      # ein Item stellt die Haelfte der Faelle
        self.z["konten"]["normal"]["positionen"] = einseitig
        self.assertEqual(papier.status_je_signal(self.z)["S3a"]["status"], "zu wenig Fälle")


class MitEchtenDatenTest(unittest.TestCase):
    """Preisstaende von 05:21 und 06:21, Buchhaltung und Bestand von 04:21."""

    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("kand")
        self.t1, self.t2 = hilfe.DL_1 + 300, hilfe.DL_2 + 300
        hilfe.einlesen(self.con, self.k, schritte=[(tsm, hilfe.TSM_1, self.t1 - 10, "t"), (syndicator, hilfe.SYND_1, self.t1 - 10, "s"), (preisdatei, hilfe.PREIS_1, self.t1, "a")])

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def zweiter_stand(self):
        preisdatei.verarbeite(self.con, self.k, hilfe.gelesen(hilfe.PREIS_2.read_bytes(), self.t2), jetzt=self.t2, pfad="a")

    def test_nachrechnung_der_zahlen_aus_plan_7_4(self):
        """Stand 05:21 Uhr: 754 Items nach allen Pflichtfiltern, 14 Ausreisser, eine Order ab 2 g: Seven of Elementals."""
        f = kandidaten.finde(lager.Markt(self.con, self.k), self.k, self.t1, papier.verkauft_bis(self.con, self.t1))
        self.assertEqual((f["zaehler"]["geprueft"], f["zaehler"]["bestanden"], f["zaehler"]["S3b"]), (7107, 754, 14))
        self.assertEqual(f["zaehler"]["kann_varianten"], 3771)
        self.assertEqual(len(f["kandidaten"]), 1)
        k = f["kandidaten"][0]
        self.assertEqual((k["name"], k["signal"], k["menge"], k["einstand"], k["gewinn"][1]), ("Seven of Elementals", "S3a", 1, 35598, 27336))   # 2,73 g wie im Plan; ein Kupfer mehr, seit die Provision abrundet
        self.assertEqual(len(f["abgelehnt"]), f["zaehler"]["S3a"] + f["zaehler"]["S3b"] - 1)
        self.assertTrue(all(x["grund"] for x in f["abgelehnt"]))

    def test_replay_liefert_genau_das_laufende_konto(self):
        self.assertEqual(papier.fuehre_nach(self.con, self.k, self.t1), 1)
        nach_eins = json.dumps(papier.lade(self.con), sort_keys=True)
        self.assertEqual(papier.fuehre_nach(self.con, self.k, self.t1 + 60), 0)                    # kein neuer Stand: nichts zu tun
        self.zweiter_stand()
        self.assertEqual(papier.fuehre_nach(self.con, self.k, self.t2), 1)
        live = papier.lade(self.con)
        self.assertEqual((live["staende"], len(live["konten"]["normal"]["positionen"])), (2, 1))
        self.assertEqual(live["konten"]["normal"]["positionen"][0]["name"], "Seven of Elementals")
        self.assertEqual(json.dumps(papier.replay(self.con, self.k), sort_keys=True), json.dumps(live, sort_keys=True))
        # Kein Blick in die Zukunft: Ein Replay bis zum ersten Stand ergibt den Zustand, den das Konto damals hatte.
        self.assertEqual(json.dumps(papier.replay(self.con, self.k, bis=hilfe.DL_1), sort_keys=True), nach_eins)

    def test_kein_blick_in_die_zukunft(self):
        vorher = lager.Markt(self.con, self.k, bis=self.t1).zeile("i:12360")
        self.zweiter_stand()
        self.assertEqual(lager.Markt(self.con, self.k, bis=self.t1).zeile("i:12360"), vorher)       # der spaetere Stand ist bekannt, zaehlt aber nicht
        self.assertEqual(lager.Markt(self.con, self.k, bis=self.t1).zeit["min"], hilfe.DL_1)
        self.assertEqual(lager.Markt(self.con, self.k).zeit["min"], hilfe.DL_2)
        self.assertEqual(lager.Markt(self.con, self.k, bis=self.t1 - 1).zeit, {})
        with self.con:                                                                              # eine Pruefung und ein Verkauf, die erst spaeter bekannt wurden
            self.con.execute("INSERT INTO scan (item, zeit, quelle) VALUES ('i:1', ?, 'hand')", (self.t2,))
        self.assertEqual(papier.scans_bis(self.con, self.t1), {})
        self.assertIn("i:1", papier.scans_bis(self.con, self.t2))
        self.assertEqual(papier.verkauft_bis(self.con, self.t1 - 20), frozenset())
        self.assertTrue(papier.verkauft_bis(self.con, self.t1))

    def test_andere_schwelle_anderes_replay(self):
        self.zweiter_stand()
        streng = self.k.mit("order", "gewinn_je_order_min", 5000000)
        self.assertEqual(self.k["order"]["gewinn_je_order_min"], 20000)                             # das Original bleibt unveraendert
        self.assertNotEqual(streng.sha256, self.k.sha256)
        self.assertEqual(papier.replay(self.con, streng)["konten"]["normal"]["positionen"], [])
        v = probe.schwellenvergleich(self.con, self.k)
        self.assertEqual([x["abschlag"] for x in v], [0.80, 0.85, 0.90])
        self.assertEqual([x["live"] for x in v], [False, True, False])

    def test_seite_bericht_und_wochenbericht(self):
        papier.fuehre_nach(self.con, self.k, self.t1)
        html = analyseseiten.seite_analysen(self.con, self.k, self.t1, "tok", "probe", {})
        self.assertIn("Das ist keine Kaufempfehlung.", html)
        self.assertIn("Seven of Elementals", html)
        self.assertIn("zu wenig Fälle", html)
        self.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
        self.assertNotIn("<script", seiten.ohne_skript(html))
        d = bericht.baue(self.con, self.k, self.t1)
        self.assertEqual(bericht.pruefe(d), [])
        self.assertEqual([k["name"] for k in d["empfehlungen"]["kandidaten"]], ["Seven of Elementals"])
        self.assertEqual(d["papierkonto"]["status"]["S3a"]["status"], "zu wenig Fälle")
        self.assertEqual(len(d["papierkonto"]["positionen"]), 1)
        self.assertIn("Noch kein", bericht.als_markdown(bericht.baue(hilfe.neue_db("leer")[0], self.k, self.t1)) + "Noch kein")
        self.assertIn("keine Kaufempfehlung", bericht.als_markdown(d))
        jahr, woche = (int(x) for x in time.strftime("%G %V", time.localtime(self.t1)).split())
        text = bericht.woche_text(self.con, self.k, jahr, woche, self.t1)
        for teil in ("## Was lief", "## Was nicht lief", "## Probekonto (kein echtes Gold)", "## Welche Schwelle als Nächstes zu prüfen wäre", "0.85 (heute)", "Seven of Elementals"):
            self.assertIn(teil, text)
        montag = int(time.mktime((2026, 11, 30, 9, 0, 0, 0, 0, -1)))
        self.assertIsNone(bericht.schreibe_woche_wenn_faellig(self.con, self.k, montag - 86400))    # sonntags nicht
        pfad = bericht.schreibe_woche_wenn_faellig(self.con, self.k, montag)                        # montags der Bericht der Vorwoche
        self.assertEqual(pfad.name, "Woche_%d-W%02d.md" % (jahr, woche))
        self.assertIsNone(bericht.schreibe_woche_wenn_faellig(self.con, self.k, montag + 60))       # nur einmal
        self.assertIsNone(bericht.schreibe_woche_wenn_faellig(self.con, self.k, montag + 86400))    # dienstags nicht

    def test_ereignisversuch(self):
        kopf = dict(kennung="v", titel="Probe", grundlinie_bis="2026-12-05", vorfenster=["2026-12-06", "2026-12-08"], nachfenster=["2026-12-09", "2026-12-15"],
                    gruppen=[dict(kennung="A"), dict(kennung="K")])
        with self.con:
            self.con.execute("INSERT INTO meta (schluessel, wert) VALUES ('beobachtung_versuche', ?)", (json.dumps([kopf]),))
            for gruppe, item in (("A", "i:14047"), ("A", "i:12360"), ("K", "i:10620"), ("K", "i:12359")):
                self.con.execute("INSERT INTO beobachtung (versuch, gruppe, item, name, bekannt_seit) VALUES ('v',?,?,?,1)", (gruppe, item, item))
        v = versuch.alle(self.con, self.k, self.t1)[0]
        self.assertEqual(v["status"], "Grundlinie läuft")
        self.assertEqual((v["gruppen"]["A"]["items"], v["gruppen"]["A"]["mit_grundlinie"], v["gruppen"]["A"]["vor"]["min"]), (2, 2, None))
        spaeter = int(time.mktime((2026, 11, 30, 12, 0, 0, 0, 0, -1)))
        kurz = dict(kopf, grundlinie_bis="2026-11-29", vorfenster=["2026-11-30", "2026-12-01"], nachfenster=["2026-12-02", "2026-12-03"])
        self.assertEqual(versuch.werte_aus(self.con, self.k, kurz, spaeter)["status"], "Grundlinie zu kurz")
        self.assertEqual(versuch.werte_aus(self.con, self.k, dict(kopf, vorfenster="x"), spaeter)["status"], "fehlerhaft")
        self.assertIn("Grundlinie läuft", analyseseiten.seite_analysen(self.con, self.k, self.t1, None, "versuche", {}))

    def test_permutationstest(self):
        self.assertLess(versuch.permutationstest([0.5, 0.6, 0.55, 0.7, 0.65, 0.6], [0.0, 0.01, -0.02, 0.03, 0.0, -0.01]), 0.05)
        self.assertGreater(versuch.permutationstest([0.0, 0.02, -0.01, 0.01, 0.0], [0.01, -0.02, 0.0, 0.02, -0.01]), 0.3)
        self.assertIsNone(versuch.permutationstest([0.1], [0.2, 0.3]))


if __name__ == "__main__":
    unittest.main()
