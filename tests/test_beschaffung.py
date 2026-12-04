"""Versorgung, Stufe V6: Stundenwert aus Runden, Wege kaufen / herstellen / herstellen lassen / farmen mit Urteil, Karte "Rezept oder
Beruf", Farm-Radar mit Marktdeckel und Eigenbedarf; die Zahlen auf den Arbeitsansichten Produktion › Kaufen oder herstellen,
Produktion › Rezept oder Beruf und Aktivitäten › Farm-Radar (die alte Seite "Beschaffung" ist seit D-1 entfernt).

Die Zahlen sind von Hand nachgerechnet (siehe Kommentare). Preise aus der Test-Preisdatei: Stoneshield 2067, Greater Strength 6000,
Thorium Ore 1611 (Haendler 250), Dense Stone 360 (Haendler 250), Dense Sharpening Stone 524, Stonescale Oil 163,
Recipe: Greater Stoneshield Potion 12097. Der eigene Markt (oeff_*) ist von Hand angelegt.
"""

import unittest

from handel import konfig as konfigm
from handel.auswertung import beschaffung, chargen, lager, rechnen, versorgung
from handel.fenster import aktivitaetenseiten, produktionseiten, seiten
from handel.sammler import oeffentlich, preisdatei, syndicator, tsm
from tests import hilfe

T = hilfe.DL_2 + 300
JETZT = T + 60
Q = JETZT - 600                    # Quellzeit des eigenen Marktstands
TRANK, STEIN, DENSE, THORIUM, OEL, JUJU = "i:13455", "i:12404", "i:12365", "i:10620", "i:13423", "i:12451"

KATALOG = """
[[profil]]
kennung = "raid"
name = "Raid"
rang = 1
einheit = "Abend"
einheiten_je_woche = 2

[[item]]
name = "Dense Sharpening Stone"
platz = "Waffenstein"
verbrauch = {raid = 6}

[[item]]
name = "Greater Stoneshield Potion"
platz = "Kampftrank"
verbrauch = {raid = 3}

[[item]]
name = "Elixir of Greater Strength"
platz = "Stärke"
ausschluss = "staerke"
verbrauch = {raid = 0}

[[item]]
name = "Juju Power"
id = 12451
platz = "Stärke"
ausschluss = "staerke"
herkunft = "farmen"
gebunden = true
verbrauch = {raid = 2}
"""


class Beschaffung(unittest.TestCase):
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("beschaffung")
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        hilfe.einlesen(self.con, self.k, T)
        (self.ordner / "versorgung.toml").write_text(KATALOG, encoding="utf8")
        self.nr = 0
        with self.con:
            # Rob kann den Schleifstein (Schmiedekunst); Stoneshield gibt es nur in der Rezeptliste aller Berufe.
            self.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16641,'Blacksmithing','Dense Sharpening Stone',?,1,?)", (STEIN, T))
            self.con.execute("INSERT INTO rezept_zutat (zauber, item, menge) VALUES (16641,?,1)", (DENSE,))
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (16641,'Rob--00B1C2D3',?)", (T,))
            for zauber, beruf, name, produkt, fert in ((17570, "alchemy", "Greater Stoneshield Potion", TRANK, 280), (16641, "blacksmithing", "Dense Sharpening Stone", STEIN, 200)):
                self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, bekannt_seit) VALUES (?,?,?,?,1,?,?)", (zauber, beruf, name, produkt, fert, T))
            self.con.executemany("INSERT INTO rezept_alle_zutat (zauber, item, menge) VALUES (17570,?,1)", [(OEL,), (THORIUM,)])
            # Eigener Markt: Thorium heute 1500 (der Markt nimmt nur 5 am Tag), Dense Stone 400 (100 am Tag); Thorium zur Zeit der Runden 1000.
            mid = self.con.execute("INSERT INTO oeff_markt (anbieter, schluessel, kennung, name, geprueft, bekannt_seit) VALUES (?,?,?,?,?,?)",
                                   (oeffentlich.ANBIETER, "eu-2-113", "eu-2-113", "Test", T, T)).lastrowid
            self.con.execute("INSERT INTO oeff_stand (markt_id, quellzeit, bekannt_seit, items, vollstaendig, methode) VALUES (?,?,?,2,1,'test')", (mid, Q, Q))
            # Seit 1.12.2026 zaehlt zuerst die Marktquelle (TSM Region), die Zahl des Marktanbieters nur noch als Rueckfall und geteilt
            # durch 6,6 (sie zaehlt Umlisten mit). Damit der Marktdeckel hier weiter greift: TSM hat fuer Thorium keine Verkaufszahl,
            # der Anbieter meldet 33 am Tag, geeicht also 5.
            self.con.execute("UPDATE preis_tag SET region_sold_per_day_t=NULL WHERE item_nr=(SELECT nr FROM item_schluessel WHERE schluessel=?)", (THORIUM,))
            for nr, p10, vpt in ((10620, 1500, 5.0 * 6.6), (12365, 400, 100.0)):
                self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, herkunft, bekannt_seit) VALUES (?,?,'h',?,?,?,'uebersicht',?)",
                                 (mid, nr, Q, p10, p10, Q))
                self.con.execute("INSERT INTO oeff_kennzahl (markt_id, item_id, zeit, sold_per_day, bekannt_seit) VALUES (?,?,?,?,?)", (mid, nr, Q, vpt, Q))
            self.mid = mid
        self.markt = lager.Markt(self.con, self.k)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def runde(self, art, zone, beginn, dauer, muenzen=0, beute=()):
        self.nr += 1
        with self.con:
            r = self.con.execute(
                "INSERT INTO runde (quelle, quell_id, art, charakter, zone, beginn, ende, letzte_aktivitaet, aktiv_s, muenzen, bekannt_seit) VALUES ('robshandel',?,?,?,?,?,?,?,?,?,?)",
                ("t%d" % self.nr, art, "Tom Eiche", zone, beginn, beginn + dauer, beginn + dauer, dauer, muenzen, beginn)).lastrowid
            for item, n in beute:
                self.con.execute("INSERT INTO runde_item (runde_id, item, herkunft, menge, erste, letzte) VALUES (?,?,?,?,?,?)", (r, item, art, n, beginn + 10, beginn + dauer))
        return r

    def bergbau(self, n=3, ab=0):
        """n Runden Bergbau in Winterspring, je 20 Minuten, ohne Ueberlappung: 10.000 Kupfer Muenzen, 20 Thorium, 10 Dense Stone."""
        for i in range(ab, ab + n):
            b = T - 86400 + i * 3000
            self.runde("bergbau", "Winterspring", b, 1200, 10000, ((THORIUM, 20), (DENSE, 10)))
            with self.con:
                self.con.execute("INSERT OR IGNORE INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, herkunft, bekannt_seit) "
                                 "VALUES (?,10620,'h',?,1000,1000,'historie',?)", (self.mid, b - 600, Q))

    def angeln(self):
        """Eine halbe Stunde Angeln in Azshara mit 6 Juju Power (gebunden, ohne Preis)."""
        self.runde("angeln", "Azshara", T - 3 * 3600, 1800, 0, ((JUJU, 6),))

    def je(self, liste):
        return {x["name"]: x for x in liste}

    def weg(self, x, art):
        return next(w for w in x["wege"] if w["art"] == art)

    # --- Stundenwert ---------------------------------------------------------------------------------------------------

    def test_stundenwert_und_drei_runden(self):
        self.bergbau(2)
        s = beschaffung.gold_je_stunde(self.con, self.k, JETZT)
        self.assertEqual((s["wert"], s["runden"]), (None, 2))
        self.assertIn("zu wenig Runden: 2 von 3", s["quelle"])
        self.runde("bergbau", "Winterspring", T - 7200, 120, 99999)              # zwei Minuten: zaehlt nicht
        self.assertIsNone(beschaffung.gold_je_stunde(self.con, self.k, JETZT)["wert"])
        self.bergbau(1, ab=2)
        self.angeln()
        s = beschaffung.gold_je_stunde(self.con, self.k, JETZT)
        # Je Bergbaurunde: Muenzen 10.000 + Thorium 20 x 1500 nach Provision (28.500) + Dense 10 x 400 nach Provision (3.800) = 42.300.
        # Vier gewertete Runden: 3 x 42.300 Bergbau + 0 Angeln in 3 x 1.200 + 1.800 s.
        self.assertEqual(s["runden"], 4)
        self.assertEqual(s["wert"], int(3 * 42300 * 3600 / 5400))                # 84.600 Kupfer je Stunde
        self.assertEqual(s["je_art"]["bergbau"], dict(wert=126900, runden=3))
        self.assertEqual(s["je_art"]["angeln"], dict(wert=None, runden=1))       # eine Runde ist keine Aussage
        self.assertAlmostEqual(s["stunden"], 1.5)
        self.assertIn("4 gewerteten Runden", s["quelle"])

    # --- Wege und Urteil -----------------------------------------------------------------------------------------------

    def test_wege_mit_gemessenem_stundenwert(self):
        self.bergbau(3)
        self.angeln()
        w = self.je(beschaffung.wege(self.con, self.k, JETZT))
        self.assertEqual(sorted(w), ["Dense Sharpening Stone", "Greater Stoneshield Potion", "Juju Power"])     # Greater Strength: kein Verbrauch
        st = w["Dense Sharpening Stone"]
        self.assertEqual(st["je_woche"], 12.0)
        kaufen = self.weg(st, "kaufen")
        self.assertEqual((kaufen["kosten_je_woche"], kaufen["kosten_je_stueck"], kaufen["beleg"]), (12 * 524, 524, "geschätzt"))
        her = self.weg(st, "herstellen")
        p = chargen.plan(self.con, self.k, self.markt, 16641, 12, JETZT, lager.freier_bestand(self.con, self.k))
        self.assertEqual((her["kosten_je_woche"], her["zeit_je_woche_min"], her["beleg"]), (p["alternativ"] + p["zukauf"], None, "geschätzt"))
        self.assertIn("Rob kann das Rezept", her["text"])
        self.assertFalse(any(x["art"] == "herstellen lassen" for x in st["wege"]))      # Rob kann es selbst
        farm = self.weg(st, "farmen")
        # 30 Dense Stone je Stunde in Winterspring, 12 gebraucht: 24 Minuten; keine weitere Zutat
        self.assertEqual((farm["kosten_je_woche"], farm["beleg"], farm["ueber"]), (0, "gemessen", "Dense Stone"))
        self.assertAlmostEqual(farm["zeit_je_woche_min"], 24.0)
        # Beifang: Winterspring heute 62.275 je Stunde (siehe Radar) minus Dense Stone 11.400 = 50.875
        self.assertEqual(farm["beifang_je_stunde"], 50875)
        self.assertEqual(beschaffung._gesamt(farm, 84600), int(round(0.4 * (84600 - 50875))))
        self.assertEqual(st["urteil"], "herstellen")
        self.assertTrue(st["grund"].startswith("Selbst herstellen: 12 Stück je Woche kosten "))
        self.assertIn("Farmen bräuchte 24 Min. je Woche, und eine Stunde deiner Zeit bringt dir sonst 8g 46s", st["grund"])
        self.assertIn("Kaufen: 12 Stück je Woche kosten 62s 88c", st["grund"])

        t = w["Greater Stoneshield Potion"]
        lassen = self.weg(t, "herstellen lassen")
        self.assertEqual((lassen["kosten_je_woche"], lassen["beleg"]), (6 * (163 + 1611), "Vermutung"))     # nur die Zutaten
        self.assertIn("spart gegenüber Kaufen %s je Woche" % beschaffung._geld(6 * 2067 - 6 * 1774), lassen["text"])
        f = self.weg(t, "farmen")                       # ueber Thorium Ore, aber herstellen muesste ein anderer
        self.assertEqual((f["beleg"], f["ueber"], f["kosten_je_woche"]), ("Vermutung", "Thorium Ore", 6 * 163))
        self.assertAlmostEqual(f["zeit_je_woche_min"], 6.0)          # 60 Thorium je Stunde, 6 gebraucht
        self.assertEqual(t["urteil"], "kaufen")                       # die billigeren Wege sind nicht belegt
        self.assertIn("Herstellen lassen wäre mit", t["grund"])
        self.assertIn("ist aber nicht belegt", t["grund"])

        j = w["Juju Power"]                              # gebunden: kein Kaufweg; eine Runde Angeln ist kein Beleg
        self.assertEqual([x["art"] for x in j["wege"]], ["farmen"])
        self.assertEqual((j["wege"][0]["beleg"], j["urteil"]), ("Vermutung", "offen"))
        self.assertAlmostEqual(j["wege"][0]["zeit_je_woche_min"], 20.0)   # 12 je Stunde, 4 gebraucht

    def test_wege_ohne_stundenwert_und_ohne_runden(self):
        w = self.je(beschaffung.wege(self.con, self.k, JETZT))
        st = w["Dense Sharpening Stone"]
        self.assertFalse(any(x["art"] == "farmen" for x in st["wege"]))     # keine Runde, Herkunft AH
        self.assertEqual(st["urteil"], "herstellen")
        self.assertIn("Verglichen wird nur Gold; deine Zeit ist noch nicht bewertet (zu wenig Runden: 0 von 3", st["grund"])
        j = w["Juju Power"]
        self.assertEqual((j["urteil"], j["wege"][0]["text"]), ("offen", "noch nicht gemessen: Keine Runde hat dieses Item gebracht."))
        self.assertEqual((j["wege"][0]["kosten_je_woche"], j["wege"][0]["zeit_je_woche_min"]), (None, None))
        self.assertIn("Farmen ist noch nicht gemessen", j["grund"])

    def test_urteil_rechnung_in_worten(self):
        stunde = dict(quelle="zu wenig Runden: 1 von 3 gewertet")
        kaufen = dict(art="kaufen", kosten_je_stueck=160, kosten_je_woche=20000, zeit_je_woche_min=None, beleg="gemessen", text="")
        farm = dict(art="farmen", kosten_je_stueck=0, kosten_je_woche=0, zeit_je_woche_min=60.0, beleg="gemessen", text="", ort="Angeln in Azshara", beifang_je_stunde=0)
        u, g = beschaffung._urteil([kaufen, farm], 125, 220000, stunde)
        self.assertEqual((u, g), ("kaufen", "Kaufen: 125 Stück je Woche kosten 2g 00s; Farmen bräuchte 60 Min. je Woche, und eine Stunde deiner Zeit bringt dir sonst 22g 00s."))
        u, g = beschaffung._urteil([kaufen, farm], 125, 10000, stunde)        # die Stunde ist nur 1 g wert: farmen
        self.assertEqual(u, "farmen")
        self.assertTrue(g.startswith("Farmen: 60 Min. je Woche (Angeln in Azshara); eine Stunde deiner Zeit bringt dir sonst 1g 00s. Zusammen 1g 00s je Woche."))
        self.assertIn("Kaufen: 125 Stück je Woche kosten 2g 00s.", g)
        u, g = beschaffung._urteil([kaufen, farm], 125, None, stunde)         # ohne Stundenwert: nur Gold, Farmen bleibt draussen
        self.assertEqual(u, "kaufen")
        self.assertIn("Farmen (60 Min. je Woche) ist nicht mitgerechnet: Deine Zeit ist noch nicht bewertet (zu wenig Runden: 1 von 3 gewertet), verglichen wird nur Gold.", g)
        lassen = dict(art="herstellen lassen", kosten_je_stueck=40, kosten_je_woche=5000, zeit_je_woche_min=None, beleg="Vermutung", text="")
        u, g = beschaffung._urteil([kaufen, lassen], 125, 220000, stunde)
        self.assertEqual(u, "kaufen")
        self.assertIn("Herstellen lassen wäre mit 50s je Woche billiger, ist aber nicht belegt.", g)
        u, g = beschaffung._urteil([lassen], 125, 220000, stunde)             # nur Vermutungen: kein Urteil
        self.assertEqual(u, "offen")
        self.assertIn("nicht belegt", g)
        u, g = beschaffung._urteil([farm], 125, None, stunde)
        self.assertEqual(u, "offen")
        self.assertIn("Deine Zeit ist noch nicht bewertet", g)

    # --- Rezept oder Beruf ---------------------------------------------------------------------------------------------

    def test_rezept_lohnt_mit_amortisation(self):
        r = beschaffung.rezept_lohnt(self.con, self.k, JETZT)
        self.assertEqual([x["name"] for x in r["items"]], ["Greater Stoneshield Potion"])     # den Schleifstein kann Rob, Juju hat kein Rezept
        x = r["items"][0]
        # Kaufpreis 2067, Zutaten 163 + 1611 = 1774: spart 293 je Stueck, 6 je Woche = 1758; Rezept 12097 -> 6,88 Wochen
        self.assertEqual((x["beruf"], x["fertigkeit"], x["ersparnis_je_stueck"], x["je_woche"], x["ersparnis_je_woche"]), ("alchemy", 280, 293, 6.0, 1758))
        self.assertEqual((x["rezept_item"]["name"], x["rezept_preis"]), ("Recipe: Greater Stoneshield Potion", 12097))
        self.assertAlmostEqual(x["amortisation_wochen"], 12097 / 1758)
        text = " ".join(x["hinweise"])
        self.assertIn("Nicht eingerechnet: Alchemie auf 280 zu bringen (Zeit und Material), ein Labor", text)
        self.assertIn("Charakterstufe", text)
        self.assertIn("Keiner deiner Charaktere hat Alchemie", text)
        b = r["berufe"][0]
        self.assertEqual((b["name"], b["fertigkeit"], b["ersparnis_je_woche"], b["rezepte_preis"]), ("Alchemie", 280, 1758, 12097))
        self.assertTrue(b["satz"].startswith("Alchemie auf 280 würde dir bei deinem Verbrauch je Woche 17s 58c sparen; die Rezepte dafür kosten zusammen 1g 21s, "
                                             "das ist nach 6,9 Wochen bezahlt."))
        # Ein Charakter mit Alchemie: der Hinweis nennt ihn; ohne gelesenes Rezeptbuch: "nicht bekannt"
        with self.con:
            self.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (2330,'Alchemy','Minor Healing Potion','i:118',1,?)", (T,))
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (2330,'Liefer--1234',?)", (T,))
        x = beschaffung.rezept_lohnt(self.con, self.k, JETZT)["items"][0]
        self.assertIn("Liefer hat Alchemie (Fertigkeit nicht bekannt)", " ".join(x["hinweise"]))
        self.assertEqual(x["charaktere"], ["Liefer"])
        with self.con:
            self.con.execute("DELETE FROM rezept_kann")
        r = beschaffung.rezept_lohnt(self.con, self.k, JETZT)
        self.assertIn("Welche Berufe deine Charaktere haben: nicht bekannt.", r["items"][0]["hinweise"])
        self.assertEqual(sorted(x["name"] for x in r["items"]), ["Dense Sharpening Stone", "Greater Stoneshield Potion"])   # jetzt kann keiner den Stein

    # --- Farm-Radar ----------------------------------------------------------------------------------------------------

    def test_radar_marktdeckel_und_eigenbedarf(self):
        self.bergbau(3)
        self.angeln()
        r = {z["zone"]: z for z in beschaffung.farmradar(self.con, self.k, JETZT)}
        w = r["Winterspring"]
        h = self.markt.zeile(THORIUM)["H"]
        self.assertEqual(h, 250)
        # 60 Thorium je Stunde, der Markt nimmt 5 am Tag: 5 x 1500 nach Provision = 7.125, 55 x 250 Haendler = 13.750.
        # 30 Dense Stone je Stunde, ungedeckelt: 30 x 400 nach Provision = 11.400. Muenzen 30.000 je Stunde.
        self.assertEqual((w["runden"], w["muenzen_je_stunde"], w["absetzbar_je_stunde"], w["eigenbedarf_je_stunde"]), (3, 30000, 7125 + 13750 + 11400, 0))
        self.assertEqual(w["gold_je_stunde_heute"], 30000 + 7125 + 13750 + 11400)
        self.assertEqual([(g["name"], g["markt_je_tag"], g["quelle"]) for g in w["gedeckelt"]], [("Thorium Ore", 5.0, beschaffung.GEEICHT)])
        # Damals: Thorium 20 x 1000 nach Provision = 19.000 je Runde, Dense Stone ohne alten Preis zum heutigen (3.800), Muenzen 10.000
        self.assertEqual(w["gold_je_stunde_damals"], 3 * (19000 + 3800 + 10000))
        self.assertEqual((w["urteil"], w["absatz_quelle"]), ("kein Vergleich", "%s, TSM Region" % beschaffung.GEEICHT))
        self.assertIn("Thorium Ore: 60 je Stunde gefarmt, der Markt nimmt am Tag nur 5", w["grund"])
        # Azshara: 12 Juju je Stunde, gebunden. Eigenbedarf 4 je Woche zum Preis von Greater Strength (6000), der Rest bringt nichts.
        a = r["Azshara"]
        self.assertEqual((a["eigenbedarf_je_stunde"], a["absetzbar_je_stunde"], a["gold_je_stunde_heute"]), (4 * 6000, 0, 24000))
        self.assertEqual((a["urteil"], a["runden"]), ("zu wenig Runden", 1))
        self.assertIn("Erst 1 gewertete Runde; ab 3 gibt es ein Urteil", a["grund"])
        self.assertEqual([z["zone"] for z in beschaffung.farmradar(self.con, self.k, JETZT)], ["Winterspring", "Azshara"])
        # Zwei Orte mit genug Runden: eine Rangfolge
        for i in range(3):
            self.runde("bergbau", "Moonglade", T - 20000 + i * 1300, 1200, 2000)
        r = beschaffung.farmradar(self.con, self.k, JETZT)
        self.assertEqual([(z["zone"], z["urteil"]) for z in r], [("Winterspring", "am meisten"), ("Moonglade", "weniger"), ("Azshara", "zu wenig Runden")])
        self.assertIn("weniger je Stunde als Winterspring", r[1]["grund"])

    def test_radar_unter_drei_runden_kein_urteil(self):
        self.bergbau(2)
        r = beschaffung.farmradar(self.con, self.k, JETZT)
        self.assertEqual([(z["zone"], z["urteil"], z["runden"]) for z in r], [("Winterspring", "zu wenig Runden", 2)])
        self.assertIsNotNone(r[0]["gold_je_stunde_heute"])           # gerechnet wird trotzdem, nur ohne Urteil
        with self.con:
            self.con.execute("DELETE FROM runde_item")
            self.con.execute("DELETE FROM runde")
        self.assertEqual(beschaffung.farmradar(self.con, self.k, JETZT), [])

    # --- Seite ---------------------------------------------------------------------------------------------------------

    def test_seite_aus_der_datenbank(self):
        """Seit D-1 auf den Arbeitsansichten: dieselben Zahlen wie auf der alten Seite Beschaffung."""
        self.bergbau(3)
        self.angeln()
        h = "".join(produktionseiten.seite_produktion(self.con, self.k, JETZT, None, r, {}) for r in ("wege", "beruf"))
        for teil in ("Deine Stunde 8g 46s", "Dense Sharpening Stone", "Recipe: Greater Stoneshield Potion"):
            self.assertIn(teil, h)
        radar = aktivitaetenseiten.seite_aktivitaeten(self.con, self.k, JETZT, None, "radar", {})
        for teil in ("Winterspring", "zu wenig Runden"):
            self.assertIn(teil, radar)
        for verboten in ("<form", "<button", "<script"):
            self.assertNotIn(verboten, seiten.ohne_skript(h + radar))

    def test_absatz_reihenfolge(self):
        """Marktquelle zuerst (TSM), dann die Zahl des Marktanbieters geteilt durch 6,6; nie mehr die rohe Zahl."""
        u = {12365: dict(vpt=100.0), 10620: dict(vpt=33.0)}
        self.assertEqual(beschaffung._absatz(self.markt, u, DENSE), (self.markt.zeile(DENSE)["vpt"], "TSM Region"))   # TSM hat eine Zahl: sie gilt
        stueck, quelle = beschaffung._absatz(self.markt, u, THORIUM)                                                  # TSM hat keine: geeicht
        self.assertAlmostEqual(stueck, 5.0)
        self.assertEqual(quelle, beschaffung.GEEICHT)
        self.assertEqual(beschaffung._absatz(self.markt, {}, THORIUM), (None, None))


if __name__ == "__main__":
    unittest.main()
