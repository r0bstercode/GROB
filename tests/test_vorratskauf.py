"""Versorgung, Stufe V4: Preislage gegen den eigenen Verlauf, Einkaufszettel nach den Regeln mindest, billig, günstig, horten,
Frist, Tiefe und Preisgrenze aus dem Orderbuch, Warten bei teurem Preis, gefarmte Items, Festhalten und Verlauf, Einstellungen.

Markt: je Item ein erfundener Verlauf (vier Stundenpunkte je Tag, abwechselnd 9,50 s und 10,50 s; Mitte 10 s), ein Punkt von heute
und ein Orderbuch zu diesem Punkt."""

import datetime
import time
import unittest

from handel import konfig as konfigm
from handel.auswertung import lager, versorgung, vorratskauf
from handel.sammler import oeffentlich, preisdatei, syndicator, tsm
from tests import hilfe

T = hilfe.DL_2 + 300            # 29.11.2026, 06:26 Ortszeit
JETZT = T + 60
TRANK, ELIXIR, ERZ, STEIN, FLASK = 13455, 9206, 10620, 12404, 13510      # im Lager: 7, 16, 77, 38, 0

KATALOG = """
[[profil]]
kennung = "raid"
rang = 1
einheit = "Abend"
einheiten_je_woche = 2

[[item]]
name = "Greater Stoneshield Potion"
platz = "Kampftrank"
mindest = 10
ziel = 20
hoechst = 40

[[item]]
name = "Elixir of Greater Strength"
platz = "Stärke"
mindest = 10
ziel = 29
hoechst = 40

[[item]]
name = "Thorium Ore"
platz = "Spezial"
mindest = 20
ziel = 50
hoechst = 100

[[item]]
name = "Dense Sharpening Stone"
platz = "Waffenstein"
herkunft = "farmen"
mindest = 50
ziel = 60
hoechst = 80

[[item]]
name = "Juju Power"
id = 12451
platz = "Stärke"
herkunft = "farmen"
gebunden = true
mindest = 5
ziel = 10
hoechst = 10

[[item]]
name = "Flask of the Titans"
platz = "Flask"
mindest = 0
ziel = 0
hoechst = 8
"""


def mitternacht(tage_zurueck):
    return int(time.mktime((datetime.date.fromtimestamp(JETZT) - datetime.timedelta(days=tage_zurueck)).timetuple()))


class Zettel(unittest.TestCase):
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("vorratskauf")
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        self.k.werte["versorgung"] = dict(konfigm.STANDARD["versorgung"], frist="")
        hilfe.einlesen(self.con, self.k, T)
        (self.ordner / "versorgung.toml").write_text(KATALOG, encoding="utf8")
        with self.con:
            self.mid = self.con.execute("INSERT INTO oeff_markt (anbieter, schluessel, kennung, name, geprueft, bekannt_seit) VALUES (?,?,?,?,?,?)",
                                        (oeffentlich.ANBIETER, "eu-2-113", "eu-2-113", "Test", T, T)).lastrowid
        self.markt = lager.Markt(self.con, self.k)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def verlauf(self, item_id, heute, buch=None, tage=14, preise=(950, 1050)):
        """tage Tage Verlauf vor heute (je Tag vier Stundenpunkte, Tagespreis abwechselnd aus preise), ein Punkt heute, ein Orderbuch dazu."""
        with self.con:
            for d in range(1, tage + 1):
                for stunde in (10, 12, 14, 16):
                    self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, herkunft, bekannt_seit) VALUES (?,?,'h',?,?,'historie',?)",
                                     (self.mid, item_id, mitternacht(d) + stunde * 3600, preise[d % len(preise)], T))
            jetzt_punkt = JETZT - 600
            self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, herkunft, bekannt_seit) VALUES (?,?,'h',?,?,'uebersicht',?)",
                             (self.mid, item_id, jetzt_punkt, heute, T))
            if buch is not None:
                nr = self.con.execute("INSERT INTO oeff_buch (markt_id, item_id, quellzeit, bekannt_seit, auktionen, menge, menge_gespeichert, abgeschnitten) "
                                      "VALUES (?,?,?,?,?,?,?,0)", (self.mid, item_id, jetzt_punkt, T, len(buch), sum(n for _, n in buch), sum(n for _, n in buch))).lastrowid
                for preis, n in buch:
                    self.con.execute("INSERT INTO oeff_buch_zeile (buch_id, preis, menge, auktionen, kurz) VALUES (?,?,?,1,0)", (nr, preis, n))

    def zettel(self):
        s = versorgung.stand(self.con, self.k, JETZT, self.markt)
        return vorratskauf.zettel(self.con, self.k, JETZT, s)

    def posten(self, z):
        return {p["name"]: p for p in z["posten"]}

    def warten(self, z):
        return {p["name"]: p for p in z["warten"]}

    # --- Preislage ---------------------------------------------------------------------------------------------------

    def test_preislage(self):
        self.verlauf(TRANK, 1150)
        pl = vorratskauf.preislage(self.con, self.k, TRANK, JETZT)
        self.assertEqual((pl["preis"], pl["mitte"], pl["tage"], pl["zustand"], pl["perzentil"]), (1150, 1000, 14, "teuer", 100.0))
        self.assertAlmostEqual(pl["abstand"], 0.15)
        self.assertEqual(pl["hort_grenze"], 950)                 # 10 % von 56 Stundenpreisen: der 6. kleinste
        self.assertEqual(vorratskauf.preislage(self.con, self.k, ELIXIR, JETZT)["zustand"], "zu wenig Daten")      # kein Verlauf
        self.verlauf(ELIXIR, 1000, tage=2)
        pl = vorratskauf.preislage(self.con, self.k, ELIXIR, JETZT)
        self.assertEqual((pl["tage"], pl["zustand"], pl["perzentil"]), (2, "zu wenig Daten", 50.0))
        self.verlauf(ERZ, 1040)                                  # 4 % ueber der Mitte: normal; unter 5 % darunter auch
        self.assertEqual(vorratskauf.preislage(self.con, self.k, ERZ, JETZT)["zustand"], "normal")
        # heute zaehlt nicht zur Mitte: ein billiger Punkt von heute frueh aendert sie nicht
        with self.con:
            self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, herkunft, bekannt_seit) VALUES (?,?,'h',?,?,'historie',?)",
                             (self.mid, ERZ, mitternacht(0) + 60, 10, T))
        self.assertEqual(vorratskauf.preislage(self.con, self.k, ERZ, JETZT)["mitte"], 1000)

    # --- Regeln ------------------------------------------------------------------------------------------------------

    def test_mindest_und_billig_in_einer_zeile(self):
        self.verlauf(TRANK, 1000, buch=[(1000, 5), (1010, 100)])
        z = self.zettel()
        p = self.posten(z)["Greater Stoneshield Potion"]
        # 7 da: 3 bis Mindest 10, dann 10 bis Ziel 20; 5 zu 10 s, 8 zu 10,10 s
        self.assertEqual((p["regel"], p["menge"], p["grenze"], p["kosten"], p["zustand_preis"]), ("mindest", 13, 1010, 5 * 1000 + 8 * 1010, "normal"))
        self.assertEqual((p["tiefe"], p["geprueft"], p["preis"], p["mitte"], p["tage"]), (dict(menge=105, naechster=None), JETZT - 600, 1000, 1000, 14))
        self.assertEqual((p["bestand"], p["mindest"], p["ziel"], p["hoechst"], p["zustand"], p["item_id"], p["schluessel"]), (7, 10, 20, 40, "unter Mindest", TRANK, "i:13455"))
        for teil in ("Bestand 7, Mindestbestand 10: 3 Stück", "dazu 10 Stück bis zum Ziel 20", "nur 1g 01s kostet", "(normal)"):
            self.assertIn(teil, p["grund"])
        # Das Elixier (ohne Verlauf, Preis aus der TSM-Preisdatei) fuellt sich billig bis zum Ziel auf und steht mit auf dem Zettel.
        self.assertEqual([(x["name"], x["regel"], x["zustand_preis"], x["geprueft"]) for x in z["posten"]],
                         [("Greater Stoneshield Potion", "mindest", "normal", JETZT - 600), ("Elixir of Greater Strength", "billig", "zu wenig Daten", None)])
        self.assertEqual(z["summe"], dict(kosten=sum(x["kosten"] for x in z["posten"]), posten=2, stueck=13 + 13, gold=z["summe"]["gold"]))
        self.assertGreater(z["summe"]["gold"], 0)
        # Teurer als die Grenze fuer sofort: nur bis Mindest, der Rest wartet (und steht im Grund)
        self.k.werte["versorgung"]["billig_grenze_kupfer"] = 5000
        p = self.posten(self.zettel())["Greater Stoneshield Potion"]
        self.assertEqual((p["regel"], p["menge"], p["kosten"], p["grenze"]), ("mindest", 3, 3000, 1000))
        self.assertIn("die übrigen 10 Stück bis zum Ziel 20 warten", p["grund"])

    def test_teuer_wartet_ohne_nahe_frist(self):
        self.verlauf(TRANK, 1150, buch=[(1150, 50)])
        z = self.zettel()
        self.assertEqual(z["frist"], dict(datum=None, tage=None))
        self.assertNotIn("Greater Stoneshield Potion", self.posten(z))
        w = self.warten(z)["Greater Stoneshield Potion"]
        self.assertEqual((w["regel"], w["menge"], w["kosten"], w["zustand_preis"], w["grenze"]), ("warten", 0, 0, "teuer", 1099))
        self.assertIn("15 % über der Mitte der letzten 14 Tage", w["grund"])
        self.assertIn("keine Frist", w["grund"])
        self.assertEqual(w["tiefe"], dict(menge=0, naechster=1150))
        # Frist in 30 Tagen: weiter warten
        self.k.werte["versorgung"]["frist"] = str(datetime.date.fromtimestamp(JETZT) + datetime.timedelta(days=30))
        z = self.zettel()
        self.assertAlmostEqual(z["frist"]["tage"], (mitternacht(-31) - JETZT) / 86400)
        self.assertIn("sind es 30 Tage", self.warten(z)["Greater Stoneshield Potion"]["grund"])
        # Frist in 9 Tagen: Sicherheit vor Preis, nur bis Mindest; der Teil bis zum Ziel wartet
        self.k.werte["versorgung"]["frist"] = str(datetime.date.fromtimestamp(JETZT) + datetime.timedelta(days=9))
        z = self.zettel()
        p = self.posten(z)["Greater Stoneshield Potion"]
        self.assertEqual((p["regel"], p["menge"], p["grenze"], p["kosten"]), ("mindest", 3, 1150, 3450))
        for teil in ("obwohl der Preis 15 % über der Mitte der letzten 14 Tage liegt (teuer)", "bis zur Frist am", "sind es 9 Tage",
                     "die übrigen 10 Stück bis zum Ziel 20 warten, weil der Preis teuer ist"):
            self.assertIn(teil, p["grund"])
        self.assertNotIn("Greater Stoneshield Potion", self.warten(z))
        # Frist vorbei: weiter bis Mindest kaufen, dazu ein Hinweis
        self.k.werte["versorgung"]["frist"] = str(datetime.date.fromtimestamp(JETZT) - datetime.timedelta(days=1))
        z = self.zettel()
        self.assertLess(z["frist"]["tage"], 0)
        self.assertEqual(self.posten(z)["Greater Stoneshield Potion"]["menge"], 3)
        self.assertIn("ist vorbei", " ".join(z["fehler"]))

    def test_ohne_nahe_frist_nur_stufen_unter_teuer(self):
        # Heute normal, aber das Orderbuch hat nur 2 Stueck unter der Teuer-Grenze (10,99 s)
        self.verlauf(TRANK, 1000, buch=[(1000, 2), (1200, 50)])
        self.k.werte["versorgung"]["billig_grenze_kupfer"] = 0
        p = self.posten(self.zettel())["Greater Stoneshield Potion"]
        self.assertEqual((p["menge"], p["grenze"], p["tiefe"]), (2, 1000, dict(menge=2, naechster=1200)))
        self.assertIn("1 weitere Stück liegen bis 10s 99c je Stück nicht im AH", p["grund"])

    def test_guenstig_bis_zur_guenstig_grenze(self):
        self.verlauf(ELIXIR, 900, buch=[(900, 4), (940, 10), (960, 50)], preise=(850, 1150))      # Mitte 10 s, die Haelfte der Stunden lag tiefer
        self.k.werte["versorgung"]["billig_grenze_kupfer"] = 1000
        z = self.zettel()
        p = self.posten(z)["Elixir of Greater Strength"]
        # 16 da, Mindest 10 gedeckt; 13 bis Ziel 29, nur Stufen bis 9,50 s (5 % unter der Mitte)
        self.assertEqual((p["regel"], p["menge"], p["grenze"], p["kosten"], p["zustand_preis"]), ("günstig", 13, 940, 4 * 900 + 9 * 940, "günstig"))
        self.assertEqual(p["tiefe"], dict(menge=14, naechster=960))
        self.assertIn("weil der Preis 10 % unter der Mitte der letzten 14 Tage liegt (günstig)", p["grund"])
        self.assertAlmostEqual(p["abstand"], -0.10)
        # bei normalem Preis wartet derselbe Teil, mit der Grenze, ab der er gekauft wuerde
        self.setUp_neu(ELIXIR, 1000, [(1000, 50)])
        w = self.warten(self.zettel())["Elixir of Greater Strength"]
        self.assertEqual((w["regel"], w["grenze"], w["zustand_preis"]), ("warten", 950, "normal"))
        self.assertIn("mehr als die Grenze für sofort", w["grund"])
        self.assertIn("bis 9s 50c je Stück", w["grund"])

    def setUp_neu(self, item_id, heute, buch):
        with self.con:
            self.con.execute("DELETE FROM oeff_preis WHERE item_id=?", (item_id,))
            self.con.execute("DELETE FROM oeff_buch_zeile WHERE buch_id IN (SELECT id FROM oeff_buch WHERE item_id=?)", (item_id,))
            self.con.execute("DELETE FROM oeff_buch WHERE item_id=?", (item_id,))
        self.verlauf(item_id, heute, buch)

    def test_horten_nur_im_untersten_zehntel(self):
        self.verlauf(ERZ, 800, buch=[(800, 10), (900, 10), (1000, 100)])
        p = self.posten(self.zettel())["Thorium Ore"]
        # 77 da, Ziel 50 gedeckt; bis Hoechst 100 fehlen 23, nur Stufen bis 9,50 s (Hortgrenze)
        self.assertEqual((p["regel"], p["menge"], p["grenze"], p["kosten"]), ("horten", 20, 900, 17000))
        self.assertIn("über das Ziel hinaus bis zum Höchstbestand 100", p["grund"])
        self.assertIn("kein Stundenpreis niedriger war", p["grund"])
        self.assertNotIn("Flask of the Titans", self.posten(self.zettel()))           # Ziel 0: nie horten
        # zu kurzer Verlauf: kein Horten, und gedeckt heisst auch nicht warten
        self.setUp_neu(ERZ, 800, [(800, 10)])
        with self.con:
            self.con.execute("DELETE FROM oeff_preis WHERE item_id=? AND zeit<?", (ERZ, mitternacht(6)))
        z = self.zettel()
        self.assertEqual(vorratskauf.preislage(self.con, self.k, ERZ, JETZT)["tage"], 6)
        self.assertNotIn("Thorium Ore", self.posten(z))
        self.assertNotIn("Thorium Ore", self.warten(z))

    def test_gefarmt_und_gebunden_nur_unter_mindest_im_warten(self):
        self.verlauf(STEIN, 100, buch=[(100, 500)])          # billig zu haben, wird aber gefarmt
        z = self.zettel()
        w = self.warten(z)
        self.assertNotIn("Dense Sharpening Stone", self.posten(z))
        self.assertEqual((w["Dense Sharpening Stone"]["regel"], w["Dense Sharpening Stone"]["menge"]), ("warten", 0))
        self.assertIn("wird gefarmt, nicht gekauft; Bestand 38, Mindestbestand 50", w["Dense Sharpening Stone"]["grund"])
        self.assertIn("wird gefarmt", w["Juju Power"]["grund"])
        self.assertEqual([x["name"] for x in z["warten"]], ["Dense Sharpening Stone", "Juju Power"])
        # ueber dem Mindestbestand: nicht gelistet
        (self.ordner / "versorgung.toml").write_text(KATALOG.replace("mindest = 50", "mindest = 30"), encoding="utf8")
        self.assertNotIn("Dense Sharpening Stone", self.warten(self.zettel()))

    def test_ohne_orderbuch_geschaetzt(self):
        self.verlauf(TRANK, 1000)
        p = self.posten(self.zettel())["Greater Stoneshield Potion"]
        self.assertEqual((p["menge"], p["kosten"], p["grenze"], p["geprueft"], p["tiefe"]), (13, 13000, 1000, None, dict(menge=None, naechster=None)))
        # ohne oeffentliche Marktdaten: Preis aus der TSM-Preisdatei, Zustand zu wenig Daten
        with self.con:
            self.con.execute("DELETE FROM oeff_markt")
        z = self.zettel()
        p = self.posten(z)["Greater Stoneshield Potion"]
        self.assertEqual((p["preis"], p["zustand_preis"], p["regel"]), (self.markt.zeile("i:13455")["min"], "zu wenig Daten", "mindest"))
        self.assertIn("Keine öffentlichen Marktdaten", " ".join(z["fehler"]))
        self.assertIn("es gibt erst 0 Tage Preisverlauf", p["grund"])

    def test_reihenfolge_regel_dann_kosten(self):
        self.verlauf(TRANK, 1000, buch=[(1000, 100)])        # mindest
        self.verlauf(ELIXIR, 900, buch=[(900, 100)])         # guenstig (billig ab hier ausgeschaltet)
        self.verlauf(ERZ, 800, buch=[(800, 100)])            # horten
        self.k.werte["versorgung"]["billig_grenze_kupfer"] = 0
        self.assertEqual([(p["name"], p["regel"]) for p in self.zettel()["posten"]],
                         [("Greater Stoneshield Potion", "mindest"), ("Elixir of Greater Strength", "günstig"), ("Thorium Ore", "horten")])

    # --- Festhalten ---------------------------------------------------------------------------------------------------

    def test_halte_einmal_je_tag_und_verlauf(self):
        self.verlauf(TRANK, 1000, buch=[(1000, 5), (1010, 100)])
        z = self.zettel()
        z["posten"] = [x for x in z["posten"] if x["schluessel"] == "i:13455"]
        self.assertEqual(vorratskauf.halte(self.con, z, JETZT), 1)
        self.assertEqual(vorratskauf.halte(self.con, z, JETZT + 60), 0)
        z["posten"][0]["menge"] = 99
        self.assertEqual(vorratskauf.halte(self.con, z, JETZT + 120), 0)                 # die erste Zeile des Tages gilt
        r = self.con.execute("SELECT * FROM vorrat_empfehlung").fetchall()
        self.assertEqual([(x["item"], x["regel"], x["menge"], x["grenze"], x["preis"], x["mitte"], x["zustand_preis"], x["bekannt_seit"]) for x in r],
                         [("i:13455", "mindest", 13, 1010, 1000, 1000, "normal", JETZT)])
        self.assertEqual(vorratskauf.halte(self.con, z, JETZT + 86400), 1)               # naechster Tag
        self.assertEqual(vorratskauf.halte(self.con, dict(posten=[]), JETZT), 0)
        # Kaeufe laut TSM-Buchhaltung ab Beginn des Tages
        with self.con:
            for zeit, menge in ((mitternacht(0) - 60, 50), (JETZT + 300, 13), (JETZT + 86400 + 10, 2)):
                self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, doppel, quantity, bekannt_seit) "
                                 "VALUES (?,'kauf','i:13455',1,1005,'X','Rob',?,'Auction',0,?,?)", (self.k["markt"]["tsm_realm"], zeit, menge, JETZT))
        v = vorratskauf.verlauf(self.con, self.k, JETZT + 86400 + 100)
        self.assertEqual([(x["tag"], x["gekauft"]["stueck"], x["gekauft"]["kupfer"], x["gekauft"]["buchungen"]) for x in v],
                         [(vorratskauf._tag(JETZT + 86400), 2, 2010, 1), (vorratskauf._tag(JETZT), 15, 15075, 2)])
        # Datenbank ohne die Tabelle: verlauf leer, halte zieht das Schema nach
        with self.con:
            self.con.execute("DROP TABLE vorrat_empfehlung")
        self.assertEqual(vorratskauf.verlauf(self.con, self.k, JETZT), [])
        self.assertEqual(vorratskauf.halte(self.con, z, JETZT), 1)


class Einstellungen(unittest.TestCase):
    TEXT = hilfe.grund_text("C:/x", "A")

    def test_standard_und_echte_datei(self):
        k = konfigm.aus_text(self.TEXT)
        self.assertEqual(k["versorgung"], dict(frist="", vorlage="", frist_nah_tage=10, billig_grenze_kupfer=100000, guenstig_unter=0.05, teuer_ueber=0.10,
                                               vergleich_tage=14, hort_perzentil=10, hort_mindesttage=7))       # keine Frist als Vorgabe
        self.assertEqual(konfigm.aus_text(self.TEXT + "[versorgung]\nfrist = '2026-12-07'\n")["versorgung"]["frist"], "2026-12-07")
        vorlage = konfigm.aus_text(hilfe.beispiel_text())          # die Vorlage fuer neue Nutzer, nicht Robs einstellungen.toml
        self.assertEqual((vorlage["versorgung"]["frist"], vorlage["versorgung"]["billig_grenze_kupfer"]), ("", 100000))

    def test_fehler(self):
        for zeile, teil in (("frist = '7.12.2026'", "frist muss ein Datum"), ("frist = '2026-02-30'", "frist muss ein Datum"), ("frist = 20261207", "frist muss"),
                            ("frist_nah_tage = -1", "frist_nah_tage"), ("billig_grenze_kupfer = 1.5", "billig_grenze_kupfer"), ("guenstig_unter = 2", "guenstig_unter"),
                            ("teuer_ueber = true", "teuer_ueber"), ("vergleich_tage = 2", "vergleich_tage"), ("hort_perzentil = 101", "hort_perzentil"),
                            ("hort_mindesttage = 0", "hort_mindesttage")):
            with self.assertRaises(konfigm.KonfigFehler, msg=zeile) as f:
                konfigm.aus_text(self.TEXT + "[versorgung]\n" + zeile + "\n")
            self.assertIn(teil, str(f.exception))
            self.assertIn("[versorgung]", str(f.exception))


if __name__ == "__main__":
    unittest.main()
