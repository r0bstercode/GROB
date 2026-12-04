"""Pruefpunkte vom 30.11.2026 (doku\\Pruefpunkte-2026-11-30.md): je Punkt ein Fall, den bisher kein Test festhielt.

Die Tests zu den Fehlern F1 bis F7 waren bis zum 30.11.2026 als @unittest.expectedFailure markiert. Die Fehler sind behoben
(Abschnitt "Behoben am 30.11.2026" im Prueftext); der Kommentar ueber jedem Test nennt den alten Fehler.

Die Waren ab Nummer 900200 sind erfunden und stehen im echten Marktstand der Proben (wie in test_rechenkorrekturen).
"""

import re
import unittest
from pathlib import Path
from unittest import mock

from handel import addon_export
from handel.auswertung import besuch, empfehlungen as em, investition, lager, marktdaten, raidkorb, rechnen, vorratskauf
from handel.fenster import karten, lagerseiten
from handel.sammler import preisdatei, tsm
from tests import hilfe
from tests.test_oeffentlich import STAND
from tests.test_rechenkorrekturen import Werkzeug

T = hilfe.DL_2 + 300
FLEISCH, GEWUERZ, BRATEN = 900201, 900202, 900210


# ---------------------------------------------------------------------------------------------------------------------
# Punkte 1, 2, 3, 4, 8, 12: Rechnungen auf dem Marktstand der Proben
# ---------------------------------------------------------------------------------------------------------------------

class Marktpunkte(Werkzeug):

    def haendlerware(self, item_id, name, preis):
        self.ware(item_id, name)
        with self.con:
            self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?,?)", (item_id, "i:%d" % item_id))
            self.con.execute("INSERT INTO item (item_nr, name, vendor_buy, erste_sichtung, letzte_sichtung) VALUES (?,?,?,?,?)", (item_id, name, preis, STAND, STAND))

    def _gold(self, kupfer):
        """Verfuegbares Gold fuer den Investitionsdurchlauf (S20/S21: Gold aller Charaktere minus Reserve 0)."""
        g = mock.patch("handel.auswertung.reserve.gold_kupfer", return_value=kupfer)
        g.start()
        self.addCleanup(g.stop)

    def kochen(self, zauber, name, produkt, zutaten):
        self.rezept(zauber, name, produkt, zutaten)
        self.konfig.werte["investition"]["rezepte"].append(name)

    def braten(self):
        """Der Fall aus test_investition: 24 Herstellungen fuer 2,88 g bei 3 g Budget."""
        self.ware(FLEISCH, "Testfleisch", min_=500, menge=1040)
        self.orderbuch(FLEISCH, [(500, 40), (800, 1000)])
        self.haendlerware(GEWUERZ, "Testgewuerz", 100)
        self.ware(BRATEN, "Testbraten", min_=3000, menge=1000, vpt=500.0, mv=3000)
        self.konfig.werte["investition"].update(rezepte=[])
        self._gold(30000)
        self.kochen(990201, "Testbraten", BRATEN, [(FLEISCH, 2), (GEWUERZ, 1)])
        return investition.durchlauf(self.con, self.konfig, self.jetzt)

    # --- Punkt 1: fehlende Pflichtzutat ------------------------------------------------------------------------------

    def krone(self):
        self.ware(900220, "Testkrone", min_=5000000)
        self.ware(900221, "Testbarren", min_=2000)
        self.orderbuch(900221, [(2000, 50)])
        self.ware(900222, "Testdiamant")                                  # teure Zutat, heute nicht angeboten, kein Haendler
        self.rezept(990220, "Testkrone", 900220, [(900221, 2), (900222, 2)])

    def test_p1_unvollstaendige_schmiedecharge_kommt_nicht_in_die_engine(self):
        self.krone()
        faelle = marktdaten.fall_schmied(self.con, self.konfig, self.jetzt, alle=True)
        self.assertEqual([(f["rezept"], f["urteil"], f["vorteil"]) for f in faelle], [("Testkrone", "unvollstaendig", None)])
        self.assertEqual(em._aus_schmiede(self.con, self.konfig, self.jetzt, faelle), [])
        self.geprueft()
        self.assertEqual(addon_export.schmiedefaelle(self.con, self.konfig, self.jetzt), [])

    # Fehler F1: marktdaten.pruefliste nimmt schmiede[0] auch dann, wenn kein Schmiedefall auswahlfaehig ist (unvollstaendig oder
    # lohnt nicht), und schreibt dessen Fehlmengen als "Zutat fuer ..." in die Pruefliste, die als empfehlungen/pruefen ins Addon geht.
    # Die Zeile fuer den Diamanten hat dabei weder Preisgrenze noch Gesamteinsatz (bis = 0, gesamt = 0).
    def test_p1_pruefliste_ohne_zutaten_einer_unvollstaendigen_charge(self):
        self.krone()
        self.geprueft()
        zeilen = [p for p in marktdaten.pruefliste(self.con, self.konfig, self.jetzt) if p["wofuer"].startswith("Zutat für Testkrone")]
        addon = [x for x in addon_export.pruefliste(self.con, self.konfig, self.jetzt) if x["wofuer"].startswith("Zutat für Testkrone")]
        self.assertEqual((zeilen, addon), ([], []))

    def test_p1_herstellchancen_ohne_preis_fuer_eine_zutat(self):
        self.ware(900230, "Testtrank", min_=30000, p10=30000, vpt=10.0, mv=30000)
        self.ware(900231, "Testkraut", min_=1000, p10=1000)
        self.ware(900232, "Testwurzel")                                   # ohne Preis
        self.rezept(990230, "Testtrank", 900230, [(900231, 1), (900232, 1)])
        self.assertNotIn(900230, [x["item_id"] for x in marktdaten.herstellchancen(self.con, self.konfig)])

    # --- Punkt 2: Stueckpreis, Menge und Gesamtbudget ----------------------------------------------------------------

    def test_p2_investition_menge_grenze_einsatz_und_handrechnung(self):
        d = self.braten()
        x = d["rezepte"][0]
        self.assertEqual((x["n"], x["kosten"]), (24, 40 * 500 + 8 * 800 + 24 * 100))
        self.assertLessEqual(x["kosten"], d["budget"])
        # Jede Zeile, die Gold ausgibt, traegt Grenze und Einsatz; Menge mal Grenze ist der Einsatz.
        for z in d["pruefzeilen"]:
            if z["grenze"] is not None:
                self.assertEqual(z["gesamt"], z["menge"] * z["grenze"])
        # Rueckkauf zum Zweck Handel heisst nie "kaufen" (Punkt 12)
        zeilen = em._aus_investition(self.con, self.konfig, self.jetzt, d)
        self.assertEqual(sorted(r["aktion"] for r in zeilen), ["herstellen", "pruefen"])
        for r in zeilen:
            if r["topf"]:
                self.assertEqual((r["topf"], r["grenze"] is not None, r["einsatz"] is not None), ("handel", True, True))

    # Fehler F2: Die Pruefzeile einer Zutat traegt als Gesamteinsatz Menge mal hoechste Preisstufe (48 x 8 s = 3,84 g), nicht den
    # wirklichen Einkauf (2,64 g). Die Engine misst den Topf Handel an diesem Wert: 3,84 g > 3 g Budget, die Zutat faellt
    # mit "Topf Handel voll" weg, die Zeile "herstellen" fuer dasselbe Rezept bleibt stehen.
    def test_p2_engine_streicht_keine_zutat_eines_gewaehlten_rezepts(self):
        d = self.braten()
        self.assertEqual([(p["item_id"], p["gesamt"]) for p in d["pruefzeilen"] if p["grenze"]], [(FLEISCH, 38400)])
        liste, weg, _ = em.ordne(em._aus_investition(self.con, self.konfig, self.jetzt, d), self.konfig, self.jetzt, budget=30000)
        herstellen = [r for r in liste if r["aktion"] == "herstellen" and r["item_id"] == BRATEN]
        zutat_weg = [r for r in weg if r["item_id"] == FLEISCH]
        self.assertFalse(herstellen and zutat_weg, "Herstellen bleibt, die Zutat fiel weg: %s" % [r["verdraengt_durch"] for r in zutat_weg])

    # Fehler F3: investition.durchlauf schneidet die Pruefzeilen nach sechs Zeilen ab (pruefzeilen=zeilen[:6]). Bei zwei gewaehlten
    # Rezepten mit je drei Zutaten vom AH bleiben vom zweiten zwei Zutaten ohne die dritte und ohne seine Produktzeile.
    def test_p2_pruefzeilen_halbieren_kein_rezept(self):
        self.zwei_rezepte()

    def zwei_rezepte(self):
        self.konfig.werte["investition"].update(rezepte=[])
        self._gold(10 ** 6)
        for r, produkt in enumerate((900241, 900242)):
            zutaten = []
            for j in range(3):
                i = 900250 + 10 * r + j
                self.ware(i, "Testzutat %d" % i, min_=100, menge=1000)
                self.orderbuch(i, [(100, 1000)])
                zutaten.append((i, 1))
            self.ware(produkt, "Testprodukt %d" % produkt, min_=50000, menge=1000, vpt=500.0, mv=50000)
            self.kochen(990240 + r, "Testprodukt %d" % produkt, produkt, zutaten)
        d = investition.durchlauf(self.con, self.konfig, self.jetzt)
        gewaehlt = [x["rezept"] for x in d["rezepte"] if x.get("status") == "gewaehlt"]
        self.assertEqual(len(gewaehlt), 2)
        for name in gewaehlt:
            zutaten = [p for p in d["pruefzeilen"] if p["wofuer"] == "Zutat für " + name]
            produkt = [p for p in d["pruefzeilen"] if p["grenze"] is None and p["name"] == name]
            self.assertIn((len(zutaten), len(produkt)), ((3, 1), (0, 0)), name)
        return d

    def test_p2_gewaehlte_rezepte_ohne_zeile_werden_gemeldet(self):
        """F3, Verbraucher Engine: Ein gewaehltes Rezept ohne Pruefzeilen verschwindet nicht still; die Engine nennt die Zahl."""
        d = self.zwei_rezepte()
        ohne = [x for x in d["rezepte"] if x.get("status") == "gewaehlt" and not x["pruefzeilen"]]
        self.assertEqual((d["ohne_zeilen"], d["ohne_zeilen_kosten"]), (1, ohne[0]["kosten"]))
        self.geprueft()
        roh, fehler = em.sammle(self.con, self.konfig, self.jetzt)
        self.assertTrue(any(f.startswith("Investition: 1 gewählte Rezepte") for f in fehler), fehler)
        # In der Engine steht nur das ganze erste Rezept: drei Zutaten und "herstellen", vom zweiten nichts
        inv = [r for r in roh if r["quelle"] == "investition"]
        self.assertEqual(sorted(r["aktion"] for r in inv), ["herstellen", "pruefen", "pruefen", "pruefen"])
        self.assertEqual({r["_rezept"] for r in inv}, {x["rezept"] for x in d["rezepte"] if x.get("pruefzeilen")})

    def test_p2_topf_handel_misst_den_wirklichen_einkauf(self):
        """F2: Der Topf Handel zaehlt die Zutat mit 2,64 g (Preisstufen), nicht mit 3,84 g; reicht das Budget nicht, faellt das
        ganze Rezept weg, auch "herstellen"."""
        d = self.braten()
        zeilen = em._aus_investition(self.con, self.konfig, self.jetzt, d)
        liste, weg, toepfe = em.ordne(zeilen, self.konfig, self.jetzt, budget=30000)
        self.assertEqual(sorted(r["aktion"] for r in liste), ["herstellen", "pruefen"])
        self.assertEqual(toepfe["handel"]["einsatz"], 40 * 500 + 8 * 800)
        self.assertEqual([r["einsatz"] for r in liste if r["aktion"] == "pruefen"], [38400])   # die Grenze fuer das Addon bleibt Menge x Grenze
        liste, weg, toepfe = em.ordne(zeilen, self.konfig, self.jetzt, budget=20000)
        self.assertEqual((liste, toepfe["handel"]["einsatz"]), ([], 0))
        self.assertEqual(sorted(r["aktion"] for r in weg), ["herstellen", "pruefen"])

    def test_p2_orderbuch_mit_weniger_stueck_als_gewuenscht(self):
        self.ware(900260, "Testerz", min_=500)
        self.orderbuch(900260, [(500, 3), (700, 2)])
        k = marktdaten.einkauf(self.con, self.m, self.zeile(900260), 10)
        self.assertEqual((k["gedeckt"], k["rest"], k["kupfer"], k["grenzpreis"]), (5, 5, 3 * 500 + 2 * 700, 700))
        self.assertIn("5 Stück nicht gedeckt", k["text"])

    # --- Punkt 3: alte Marktstaende ----------------------------------------------------------------------------------

    def test_p3_alter_marktstand_liefert_keine_handelszeilen_und_gueltig_bis(self):
        self.ware(900270, "Testschrott", min_=500, H=1000, menge=1000)
        self.orderbuch(900270, [(500, 1000)])
        self.geprueft()
        roh, fehler = em.sammle(self.con, self.konfig, self.jetzt)
        markt = [r for r in roh if r["quelle"] in ("investition", "schmiede", "pruefliste")]
        self.assertTrue(markt)
        for r in markt:
            self.assertEqual(r["gueltig_bis"], r["preisstand"] + marktdaten.ALT_AB, r["kennung"])
        alt = STAND + marktdaten.ALT_AB + 60
        roh, fehler = em.sammle(self.con, self.konfig, alt)
        self.assertEqual([r for r in roh if r["quelle"] in ("investition", "schmiede", "pruefliste")], [])
        self.assertTrue(any("älter als 150 Minuten" in f for f in fehler))
        self.assertEqual(addon_export.pruefliste(self.con, self.konfig, alt), [])

    # --- Punkt 4: Haendler und Preisstufen ---------------------------------------------------------------------------

    def test_p4_haendler_mit_preisstufen_und_ohne_vorratspruefung(self):
        self.ware(900280, "Testkohle", min_=5)
        self.orderbuch(900280, [(5, 1), (20, 9)])
        k = marktdaten.einkauf(self.con, self.m, self.zeile(900280), 10, haendler=10)
        self.assertEqual((k["kupfer"], k["ah_stueck"], k["haendler_stueck"]), (95, 1, 9))
        self.assertIn("Vorrat nicht geprüft", k["text"])                 # ob ein Haendler das Item wirklich fuehrt, prueft niemand
        # derselbe Fall im Einkaufszettel der Versorgung und in lager.einkauf
        self.assertEqual(vorratskauf._Stufen([(5, 1, 0), (20, 9, 0)], 10, 5).nimm(10), (10, 95, 10))
        self.assertEqual(lager.einkauf(10, 10, [(5, 1, 0), (20, 9, 0)])["kupfer"], 95)
        # Ohne Preisstufen zahlt im Zettel der Haendler alles, auch wenn das AH billiger waere (vorsichtig, nicht falsch)
        self.assertEqual(vorratskauf._Stufen(None, 10, 5).nimm(4), (4, 40, 10))

    # Fehler F7: Ohne angelegten Raid nimmt marktdaten.pruefliste den Beispielkorb aus [quellen] raidkorb_vorschlag ("Mengen sind
    # eine Annahme") und schickt ihn als "Raidkorb"-Pruefzeilen ins Addon. Die Engine laesst den Beispielkorb bewusst weg
    # (Versorgung ersetzt ihn). Am 30.11.: Greater Stoneshield Potion steht im Addon zweimal, mit 39 s 98 c und 47 s 95 c Grenze.
    def test_p12_beispielkorb_geht_nicht_als_pruefzeile_ins_addon(self):
        self.ware(900300, "Testschutztrank", min_=1000)
        self.orderbuch(900300, [(1000, 50)])
        self.konfig.werte["quellen"]["raidkorb_vorschlag"] = [["Testschutztrank", 5]]
        self.geprueft()
        self.assertTrue(marktdaten.fall_raidkorb(self.con, self.konfig, self.jetzt)["herkunft"].startswith("Vorschlag"))
        self.assertEqual([r for r in em._aus_pruefliste(self.con, self.konfig, self.jetzt, self.m, marktdaten.uebersicht(self.con, self.m))
                          if r["item_id"] == 900300], [])
        self.assertEqual([x for x in addon_export.pruefliste(self.con, self.konfig, self.jetzt) if x["item"] == 900300], [])

    def test_p12_angelegter_raid_bleibt_und_kein_item_zweimal_im_addon(self):
        """F7: Ein von Rob angelegter Raid geht weiter als Raidkorb-Zeile in die Pruefliste. Steht das Item aber im Einkaufszettel
        der Versorgung, bekommt es im Addon keine zweite Zeile mit eigener Grenze."""
        self.ware(900300, "Testschutztrank", min_=1000)
        self.orderbuch(900300, [(1000, 50)])
        r = raidkorb.lege_an(self.con, "Test", "2026-12-07", self.jetzt)
        raidkorb.setze_zeile(self.con, r, "i:900300", 5, jetzt=self.jetzt)
        self.geprueft()
        self.assertEqual([p["wofuer"] for p in marktdaten.pruefliste(self.con, self.konfig, self.jetzt) if p["item_id"] == 900300], ["Raidkorb"])
        self.assertEqual([x["bis"] for x in addon_export.pruefliste(self.con, self.konfig, self.jetzt) if x["item"] == 900300], [1000])
        zettel = dict(posten=[dict(item_id=900300, name="Testschutztrank", menge=5, grenze=999, kosten=4995)])
        d = addon_export.baue(self.con, self.konfig, self.jetzt, zettel=zettel)
        self.assertEqual([e["grenze"] for e in d["einkauf"] if e["id"] == 900300], [999])
        self.assertEqual([e for e in d["empfehlungen"] if e["item"] == 900300], [])

    # --- Punkt 8: Absatzschaetzung -----------------------------------------------------------------------------------

    def test_p8_absatz_ueber_dem_dreifachen_bestand_wird_verworfen(self):
        self.ware(900290, "Testkristall", min_=400, p10=407, median=620, menge=50, auktionen=50, mv=620, vpt=5000.0)
        liste, verworfen = marktdaten.chancen(self.con, self.konfig, self.jetzt)
        self.assertNotIn(900290, [c["item_id"] for c in liste])
        self.assertTrue(any(g.startswith("Absatz unglaubwürdig") for g in verworfen))


# ---------------------------------------------------------------------------------------------------------------------
# Punkt 5: Reservierungen auf allen Wegen
# ---------------------------------------------------------------------------------------------------------------------

class Reservierung(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("pruef")
        hilfe.einlesen(self.con, self.k, schritte=[(preisdatei, hilfe.PREIS_2, T, "a"), (tsm, hilfe.TSM_1, T, "t")])
        with self.con:
            for nr, (charakter, menge) in enumerate((("Anna-PvP", 12), ("Bert-PvP", 8)), 1):       # 20 Thorium Ore auf zwei Charakteren
                c = self.con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_mtime, bekannt_seit, plaetze) VALUES ('syndicator',?,?,?,?,1)",
                                     (charakter, "x%d" % nr, T, T))
                self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item_id, item, menge, gebunden) VALUES (?,1,'bank',10620,'i:10620',?,0)", (c.lastrowid, menge))
                self.con.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES ('syndicator',?,?,?,?)", (charakter, T, 10 ** 7, T))
            self.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16153,'Mining','Smelt Thorium','i:12359',1,1)")
            self.con.execute("INSERT INTO rezept_zutat VALUES (16153,'i:10620',1)")
        self.raid = raidkorb.lege_an(self.con, "Test", "2026-12-07", T)
        raidkorb.setze_zeile(self.con, self.raid, "i:10620", 20, jetzt=T)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def wege(self):
        markt, posten = lager.lagerliste(self.con, self.k, T)
        erz = {p["item"]: p for p in posten}["i:10620"]
        b = besuch.bewerte(self.con, self.k, T, posten, markt)
        eingestellt = sum(x["menge"] for c in b["charaktere"] for x in c["einstellungen"] + c["wartet"] if x["item"] == "i:10620")
        lagerzeilen = [r for r in em._aus_lager(self.con, self.k, T, markt, posten, lager.herstellen(self.con, self.k, markt)) if r["item"] == "i:10620"]
        aktionen = [a for a in lager.aktionen(posten, lager.herstellen(self.con, self.k, markt), 3) if a["daten"].get("item") == "i:10620"]
        return erz, eingestellt, lagerzeilen, aktionen

    def test_p5_raid_nimmt_alles_ohne_festlegung(self):
        erz, eingestellt, lagerzeilen, aktionen = self.wege()
        self.assertEqual((erz["markierung"], erz["raid"], eingestellt, lagerzeilen, aktionen), ("reserviert", 20, 0, [], []))
        self.assertEqual([x for x in lager.herstellen(self.con, self.k) if x["zauber"] == 16153], [])
        self.assertEqual(addon_export.urteile(self.con, self.k, *lager.lagerliste(self.con, self.k, T))[10620]["u"], "raid")

    # Fehler F4: lager.lagerliste setzt "reserviert" fuer einen ganz vom Raid (oder vom Mindestbestand der Versorgung) belegten
    # Posten nur, wenn es keine Festlegung gibt. Steht "verkaufen" fest, bleibt die Markierung "verkaufen", der Posten wird mit
    # dem ganzen Bestand (20) bewertet und erscheint in Besuch, Lager-Zeilen der Engine und "Jetzt", obwohl frei 0 ist.
    def test_p5_festlegung_verkaufen_hebt_die_raidreservierung_nicht_auf(self):
        karten.speichere_markierung(self.con, "i:10620", "verkaufen", T)
        erz, eingestellt, lagerzeilen, aktionen = self.wege()
        self.assertEqual((erz["markierung"], eingestellt, lagerzeilen, aktionen), ("reserviert", 0, [], []))
        self.assertEqual(addon_export.urteile(self.con, self.k, *lager.lagerliste(self.con, self.k, T))[10620]["u"], "raid")

    def test_p5_verkaufen_bei_teilreservierung_nur_der_freie_rest(self):
        """F4, Gegenprobe: Nimmt der Raid nur 15 von 20, bietet jeder Weg hoechstens die freien 5 an, auch mit "verkaufen"."""
        raidkorb.setze_zeile(self.con, self.raid, "i:10620", 15, jetzt=T)
        karten.speichere_markierung(self.con, "i:10620", "verkaufen", T)
        erz, eingestellt, lagerzeilen, aktionen = self.wege()
        self.assertEqual((erz["menge"], erz["reserviert"], erz["gesamt"]), (5, 15, 20))
        self.assertLessEqual(eingestellt, 5)
        self.assertTrue(all(r["menge"] <= 5 for r in lagerzeilen))


# ---------------------------------------------------------------------------------------------------------------------
# Punkt 6: Potenzial heisst nicht Gewinn
# ---------------------------------------------------------------------------------------------------------------------

class Worte(unittest.TestCase):
    # Fehler F5 (Wortwahl): Auf Lager > Kapital heisst ein unverkaufter Posten "mit Gewinn", wenn der heutige Preis den Einstand
    # mit 5 % Abstand deckt (positionen.py). Das ist ein Schaetzwert zum heutigen Preis, kein realisierter Gewinn.
    def test_p6_deckung_heisst_nicht_gewinn(self):
        self.assertNotIn("Gewinn", lagerseiten.DECKUNG_WORT["mit_gewinn"][0])

    # Fehler F5b (Wortwahl): Seite Analysen > Probe nennt den Modellwert eines Kandidaten "Gewinn, gesicherte Menge".
    def test_p6_probeseite_nennt_den_modellwert_nicht_gewinn(self):
        text = (Path(__file__).resolve().parent.parent / "handel" / "fenster" / "analyseseiten.py").read_text(encoding="utf-8")
        self.assertNotIn('("Gewinn, gesicherte Menge"', text)


# ---------------------------------------------------------------------------------------------------------------------
# Punkt 11: Addon ohne neues Abfragen in Schleife
# ---------------------------------------------------------------------------------------------------------------------

class AddonTakt(unittest.TestCase):
    QUELLE = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel"

    def test_p11_genau_zwei_onupdate_kein_timer_und_ein_dauertakt(self):
        """Stand 02.12.2026 (Paket 5, Fenster.lua mit seinem 5-s-Neuzeichnen entfiel): OnUpdate nur noch in Kern.lua (Warteschlange
        RH.Spaeter, kehrt bei leerer Schlange sofort zurueck). Kein C_Timer, kein Ticker. Einziger Dauertakt: Leiste.lua, 30 s."""
        texte = {p.name: p.read_text(encoding="utf8") for p in self.QUELLE.glob("*.lua")}
        onupdate = sorted(n for n, t in texte.items() for _ in re.finditer(r'SetScript\(\s*"OnUpdate"', t))
        self.assertEqual(onupdate, ["Kern.lua"])
        for n, t in texte.items():
            code = "\n".join(z.split("--")[0] for z in t.splitlines())
            self.assertNotRegex(code, r"C_Timer\s*\.\s*(After|NewTicker|NewTimer)|NewTicker", n)
            self.assertNotRegex(code, r"\b(PostAuction|StartAuction|PlaceAuctionBid|BuyoutAuction|TakeInboxMoney|TakeInboxItem|AutoLootMailItem|SendMail)\s*\(", n)
        self.assertRegex(texte["Leiste.lua"], r"local TAKT = 30\b")
        self.assertEqual(len(re.findall(r"RH\.Spaeter\(\s*TAKT\b", texte["Leiste.lua"])), 1)
        self.assertNotIn("Fenster.lua", texte)
        # Die Warteschlange in Kern.lua kehrt bei leerer Schlange sofort zurueck.
        kern = texte["Kern.lua"]
        self.assertRegex(kern[kern.index('SetScript("OnUpdate"'):][:400], r"if #RH\.zeitgeber == 0 then\s+return")
        self.assertIn("RH.zeitgeber", kern[kern.index('SetScript("OnUpdate"'):][:400])


# ---------------------------------------------------------------------------------------------------------------------
# Punkt 7: Gebuehren und Zahlen nach dem Kuerzen
# ---------------------------------------------------------------------------------------------------------------------

class Gebuehren(unittest.TestCase):
    def test_p7_messwerte_aus_dem_spiel(self):
        # Abrechnung A4: 1 g 50 s 95 c Preis, 7 s 54 c Provision (abgerundet), 5 s 87 c Gebuehr zurueck, 1 g 49 s 28 c ausgezahlt
        self.assertEqual(15095 - rechnen.netto_aus_brutto(15095), 754)
        self.assertEqual(rechnen.netto_aus_brutto(15095) + 587, 14928)
        # Einstellgebuehr: Savory Turtle Stew x20 (6 c Haendler) und Imbued Plate Helmet (1 g 17 s 50 c), 2 / 8 / 24 Stunden
        self.assertEqual([rechnen.gebuehr(6, 20, h) for h in (2, 8, 24)], [6, 24, 72])
        self.assertEqual([rechnen.gebuehr(11750, 1, h) for h in (2, 8, 24)], [587, 2350, 7050])
        # Thorium Bar am 30.11.: 107 Stueck zu 17 s 27 c, 8 Stunden, Haendler 6 s, Chance 0,93
        netto, d, verloren = rechnen.erwartetes_netto(107, 1727, 0.741, 600, 8)
        self.assertEqual((d, verloren, netto), (12840, 966, 184789 - 9239 - 966))

    # Fehler F6: empfehlungen._kuerze (Regeln 1 und 1b) aendert nur menge und grund. Die Zahlen je Zeile (_zahlen: erloes, gebuehr,
    # potenzial) stammen weiter von der ungekuerzten Menge; liste_mit_zahlen gibt sie so an Handeln > Verkaufen und Besuch.
    # Am echten Stand vom 30.11.: Thorium Bar 87 Stueck angezeigt, Erloes 17,46 g (fuer 107) statt 14,20 g.
    def test_p7_gekuerzte_zeile_traegt_ihre_eigenen_zahlen(self):
        k = hilfe.konfig()
        netto, d, _ = rechnen.erwartetes_netto(107, 1727, 0.741, 600, 8)
        r = em.neu("einstellen", "i:12359", "Thorium Bar", T, "besuch", "lager", "107 Stück für 17 s 27 c je Stück einstellen, 8 Std.", rang=em.VERKAUF,
                   menge=107, bestand=107)
        r["_wert"] = int(round(0.93 * (netto - 107 * 600)))
        r["_zahlen"] = dict(potenzial=r["_wert"], erloes=netto, gebuehr=d, preis=1727, laufzeit=8, chance=0.93, haendler=107 * 600)
        h = em.neu("herstellen", "i:12633", "Whitesoul Helm", T, "schmiede", "handel", "schmieden", rang=em.HERSTELLEN, menge=1)
        h["_zutaten"] = [("i:12359", 20)]
        with mock.patch.object(em, "sammle", return_value=([r, h], [])):
            daten, zahlen = em.liste_mit_zahlen(None, k, T)
        zeile = [x for x in daten["empfehlungen"] if x["aktion"] == "einstellen"][0]
        self.assertEqual(zeile["menge"], 87)
        richtig = rechnen.erwartetes_netto(87, 1727, 0.741, 600, 8)[0]
        self.assertEqual(richtig, 141951)
        self.assertEqual(zahlen[zeile["kennung"]]["erloes"], richtig)

    def test_p7_gekuerzte_zeile_grund_warum_und_zahlen(self):
        """F6, Verbraucher: Start- und Handelnseite zeigen Grund, Warum und Alternative der Zeile, die Arbeitsansicht die Zahlen.
        Nach dem Kuerzen gelten alle fuer 87 Stueck: Erloes 14,20 g, Gebuehr 1,04 g, Potenzial 8,35 g."""
        k = hilfe.konfig()
        netto, d, _ = rechnen.erwartetes_netto(107, 1727, 0.741, 600, 8)
        wert = int(round(0.93 * (netto - 107 * 600)))
        r = em.neu("einstellen", "i:12359", "Thorium Bar", T, "besuch", "lager", "107 Stück für 17 s 27 c je Stück einstellen, 8 Std.", rang=em.VERKAUF,
                   menge=107, bestand=107, alternative="Händler: alt", warum=em._einstellen_warum(netto, 107 * 600, 0.93, wert, d) + ["Preis am AH geprüft."])
        r["_wert"] = wert
        r["_zahlen"] = dict(potenzial=wert, erloes=netto, gebuehr=d, preis=1727, laufzeit=8, chance=0.93, haendler=107 * 600)
        h = em.neu("herstellen", "i:12633", "Whitesoul Helm", T, "schmiede", "handel", "schmieden", rang=em.HERSTELLEN, menge=1)
        h["_zutaten"] = [("i:12359", 20)]
        with mock.patch.object(em, "sammle", return_value=([r, h], [])):
            daten, zahlen = em.liste_mit_zahlen(None, k, T)
        zeile = [x for x in daten["empfehlungen"] if x["aktion"] == "einstellen"][0]
        z = zahlen[zeile["kennung"]]
        self.assertEqual((z["erloes"], z["gebuehr"], z["potenzial"], z["haendler"]), (141951, 10440, 83468, 87 * 600))
        self.assertTrue(zeile["grund"].startswith("87 Stück für"))
        self.assertEqual(zeile["warum"][:3], em._einstellen_warum(141951, 87 * 600, 0.93, 83468, 10440))
        self.assertEqual(zeile["alternative"], "Händler: " + em._geld(87 * 600))
        self.assertEqual(r["_zahlen"]["erloes"], netto)                   # die Quelle selbst bleibt unberuehrt

    def test_p7_gekuerzter_haendlerverkauf(self):
        """F6 fuer eine Zeile "zum Haendler" (Regel 1, Mindestbestand): Grund, Erloes und Potenzial fuer die gekuerzte Menge."""
        k = hilfe.konfig()
        r = em.neu("haendler", "i:2589", "Linen Cloth", T, "lager", "lager", "20 Stück zum Händler, bringt 2 s.", rang=em.VERKAUF, menge=20, bestand=20)
        r["_wert"] = 200
        r["_zahlen"] = dict(potenzial=200, erloes=200, haendler=200, ah_erwartet=150, frei=20)
        r["_basis"] = dict(H=10, chance=0.5, stueckpreis=9.0)
        v = em.neu("behalten", "i:2589", "Linen Cloth", T, "versorgung", "versorgung", "behalten", rang=em.REST + 40, menge=5, bestand=20)
        with mock.patch.object(em, "sammle", return_value=([r, v], [])):
            daten, zahlen = em.liste_mit_zahlen(None, k, T)
        zeile = [x for x in daten["empfehlungen"] if x["aktion"] == "haendler"][0]
        self.assertEqual((zeile["menge"], zeile["grund"]), (15, "15 Stück zum Händler, bringt %s." % em._geld(150)))
        z = zahlen[zeile["kennung"]]
        ah = rechnen.netto_aus_brutto(int(15 * 9.0)) - int(round(1.0 * rechnen.gebuehr(10, 15, 24)))
        self.assertEqual((z["potenzial"], z["erloes"], z["haendler"], z["ah_erwartet"], z["frei"]), (150, 150, 150, ah, 15))


if __name__ == "__main__":
    unittest.main()
