"""Cockpit C5 und C7: Wochenplan, Lagerhueter, Tagesabschluss, Merkliste und ihre Seiten, mit Hand gebauten Daten in einer frischen
Datenbank. Die Seiten sind seit D-1 (03.12.2026) die Arbeitsansichten Kalender › Woche und Ziele, Lager › Liegt lange und
Analysen › Tag; die alten Seiten sind entfernt. Geprueft: der leere Plan, Frist und Termin am richtigen Tag, ein Muster nur als "Vermutung", die Lagerhueter-Regel samt
ausgenommenem Vorrat, die Tagesbilanz, die Merkliste samt kaputter Datei, jede Seite mit und ohne Daten, das Maskieren von Namen."""

import copy
import datetime
import json
import time
import unittest
from unittest import mock

from handel import konfig as konfigm
from handel.auswertung import lagerhueter, merkliste, rechnen, tagesabschluss, wochenplan
from handel.fenster import analyseseiten, kalenderseiten, lagerseiten
from tests import hilfe

TAG = 86400
J = int(time.mktime(datetime.datetime(2026, 11, 30, 12, 0).timetuple()))     # Montag, 30.11.2026, 12 Uhr Ortszeit
JETZT = J + 6 * 3600
ROB = "Tom Eiche-PvP"
TRANK, ERZ, STOFF, FISCH, LEDER, BOESE, BEHALTEN, DRAHT, MUSTER, FREMD = 50001, 50002, 50003, 50004, 50005, 50006, 50007, 50008, 50009, 50010
NAMEN = {TRANK: "Testtrank", ERZ: "Altes Erz", STOFF: "Staubiger Stoff", FISCH: "Frischer Fisch", LEDER: "Neues Leder", BOESE: "<b>Böse</b> Ware",
         BEHALTEN: "Lieblingsring", DRAHT: "Kurzer Draht", MUSTER: "Sonntagskraut", FREMD: "Fremdes Kraut"}

KATALOG = """
[[profil]]
kennung = "raid"
name = "Raid"
rang = 1
einheit = "Abend"
einheiten_je_woche = 2

[[item]]
name = "Testtrank"
id = 50001
platz = "Kampftrank"
mindest = 10
ziel = 20
hoechst = 40
"""


class Grundlage(unittest.TestCase):
    """Frische Datenbank mit eigenem Einstellungsordner (merkliste.toml und versorgung.toml liegen neben einstellungen.toml)."""

    frist = ""

    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("planseiten")
        werte = copy.deepcopy(k.werte)
        werte["versorgung"]["frist"] = self.frist
        werte["versorgung"]["vorlage"] = "krieger-tank"          # Katalog versorgung.toml im Testordner (ohne Vorlage kein Vorrat)
        self.k = konfigm.Konfig(werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        self.realm = self.k["markt"]["tsm_realm"]
        with self.con:
            for nr, name in NAMEN.items():
                self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?,?)", (nr, "i:%d" % nr))
                self.con.execute("INSERT INTO item (item_nr, name, quality, max_stack, vendor_sell, vendor_buy, is_bop, erste_sichtung, letzte_sichtung) "
                                 "VALUES (?,?,1,20,100,?,0,?,?)", (nr, name, 250 if nr == ERZ else None, J, J))

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def schreibe(self, name, text):
        (self.ordner / name).write_text(text, encoding="utf8")

    def aufnahme(self, zeit, inhalt, charakter=ROB):
        with self.con:
            a = self.con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_mtime, bekannt_seit, plaetze) VALUES ('syndicator',?,?,?,?,0)",
                                 (charakter, "x%d" % zeit, zeit, zeit)).lastrowid
            for lfd, (nr, menge) in enumerate(inhalt.items()):
                self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item_id, item, menge, gebunden) VALUES (?,?,'tasche',?,?,?,0)", (a, lfd, nr, "i:%d" % nr, menge))

    def buchung(self, art, nr, menge, preis, zeit, quelle="Auction"):
        with self.con:
            self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                             "VALUES (?,?,?,?,?,'Jemand','Tom Eiche',?,?,?,?)", (self.realm, art, "i:%d" % nr, menge, preis, zeit, quelle, menge, zeit))

    def ende(self, nr, menge, zeit, art="abgelaufen"):
        with self.con:
            self.con.execute("INSERT INTO auktion_ende (realm, art, item, stack_size, player, time, quantity, bekannt_seit) VALUES (?,?,?,?,'Tom Eiche',?,?,?)",
                             (self.realm, art, "i:%d" % nr, menge, zeit, menge, zeit))

    def termin(self, kennung, beginn, titel, art="Raidöffnung", sicherheit="bestätigt", ende=""):
        with self.con:
            self.con.execute("INSERT INTO ereignis (kennung, fassung, art, titel, beginn, ende, uhrzeit, zeitzone, markt, quelle, abgerufen, sicherheit, betrifft, anmerkung, "
                             "inhalt, sha256, bekannt_seit) VALUES (?,1,?,?,?,?,'offen','offen','Forever-EU','Rob','2026-11-29',?,'','','{}','x',?)",
                             (kennung, art, titel, beginn, ende, sicherheit, J))


# ---------------------------------------------------------------------------
# Wochenplan
# ---------------------------------------------------------------------------

class WochenplanLeer(Grundlage):
    def test_leerer_plan_und_seite(self):
        p = wochenplan.plan(self.con, self.k, JETZT)
        self.assertEqual([d["tag"] for d in p], ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06"])
        self.assertEqual(p[0]["wochentag"], "Montag")
        self.assertTrue(all(d["eintraege"] == [] for d in p))
        h = kalenderseiten.seite_kalender(self.con, self.k, JETZT, None, "woche", {})
        self.assertIn("Diese Woche steht nichts fest.", h)
        self.assertNotIn("Vermutung,", h)
        self.assertNotIn("<form", h)
        self.assertNotIn("<button", h)


class Wochenplan(Grundlage):
    frist = "2026-12-03"

    def setUp(self):
        super().setUp()
        self.schreibe("versorgung.toml", KATALOG)
        self.aufnahme(J - TAG, {TRANK: 6, MUSTER: 3})
        self.termin("raid-1", "2026-12-02", "Raids öffnen <i>bald</i>")
        self.termin("abend-1", "2026-12-04", "Erster Raidabend", art="Raidabend", sicherheit="Vermutung")
        self.termin("spaeter", "2026-12-20", "Weit weg")
        # Oeffentliche Preise: 22 Tage, jede Stunde. Vier Sonntage (8.11. bis 29.11.); sonntags liegt das Kraut 30 % unter dem Ueblichen; das fremde Kraut genauso,
        # aber Rob hat und braucht es nicht.
        q = self.k["quellen"]
        with self.con:
            mid = self.con.execute("INSERT INTO oeff_markt (anbieter, schluessel, kennung, name, geprueft, bekannt_seit) VALUES ('foreverah','h','%s-%d-%d','Test',1,?)"
                                   % (q["region"], q["ruleset"], q["haus"]), (J,)).lastrowid
            beginn = int(time.mktime(datetime.date(2026, 11, 8).timetuple()))
            for nr in (MUSTER, FREMD):
                for h in range(22 * 24):
                    t = beginn + h * 3600
                    preis = 700 if time.localtime(t).tm_wday == 6 else 1000
                    self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, herkunft, bekannt_seit) VALUES (?,?,'h',?,?,'historie',?)",
                                     (mid, nr, t, preis, t))

    def test_frist_termin_und_muster(self):
        p = {d["tag"]: d["eintraege"] for d in wochenplan.plan(self.con, self.k, JETZT)}
        self.assertEqual(p["2026-11-30"], [])
        self.assertEqual(p["2026-12-01"], [])
        self.assertEqual([(x["art"], x["sicherheit"]) for x in p["2026-12-02"]], [("termin", "bestätigt")])
        self.assertEqual(p["2026-12-02"][0]["titel"], "Raids öffnen <i>bald</i>")
        f = p["2026-12-03"]
        self.assertEqual([(x["art"], x["titel"], x["sicherheit"]) for x in f], [("frist", "Mindestbestand bis 3.12.", "bestätigt")])
        self.assertIn("0 von 1 Posten gedeckt", f[0]["text"])
        self.assertEqual([(x["art"], x["sicherheit"]) for x in p["2026-12-04"]], [("raidabend", "Vermutung")])
        self.assertEqual(p["2026-12-05"], [])
        m = p["2026-12-06"]
        self.assertEqual([(x["art"], x["sicherheit"]) for x in m], [("muster", "Vermutung")])
        self.assertIn("Sonntagskraut", m[0]["titel"])
        self.assertIn("Vermutung, 4 Wochen Daten", m[0]["text"])
        self.assertNotIn("Fremdes Kraut", json.dumps(p, ensure_ascii=False))
        # Nichts davon ist eine Handlungsanweisung
        self.assertNotIn("prüfen", json.dumps([x["titel"] for d in p.values() for x in d], ensure_ascii=False))

    def test_seite_mit_daten(self):
        h = kalenderseiten.seite_kalender(self.con, self.k, JETZT, None, "woche", {})
        self.assertIn("Mindestbestand", h)
        self.assertIn("gedeckt sind 0 von 1 Posten", h)
        self.assertIn("Raids öffnen &lt;i&gt;bald&lt;/i&gt;", h)
        self.assertNotIn("<i>bald", h)
        self.assertIn("Vermutung aus 4 Wochen Daten", h)
        self.assertIn("Weit weg", h)                         # Ausblick nach der Woche
        self.assertNotIn("Diese Woche steht nichts fest.", h)

    def test_frist_ausserhalb_der_woche(self):
        self.k.werte["versorgung"]["frist"] = "2026-12-24"
        p = wochenplan.plan(self.con, self.k, JETZT)
        self.assertFalse(any(x["art"] == "frist" for d in p for x in d["eintraege"]))


# ---------------------------------------------------------------------------
# Lagerhueter
# ---------------------------------------------------------------------------

class Lagerhueter(Grundlage):
    def setUp(self):
        super().setUp()
        self.schreibe("versorgung.toml", KATALOG)
        voll = {TRANK: 6, ERZ: 20, STOFF: 5, LEDER: 2, BEHALTEN: 1}
        self.aufnahme(J - 20 * TAG, voll)
        self.aufnahme(J - 5 * TAG, {k: v for k, v in voll.items() if k != LEDER})
        self.aufnahme(J - 2 * TAG, {**voll, FISCH: 3, BOESE: 1})
        # Erz: einmal verkauft, danach dreimal abgelaufen
        self.buchung("verkauf", ERZ, 20, 400, J - 10 * TAG)
        for t in (9, 8, 7):
            self.ende(ERZ, 20, J - t * TAG)
        self.buchung("kauf", ERZ, 40, 300, J - 11 * TAG)       # 20 davon gingen mit dem Verkauf, 20 liegen noch
        # Fisch: vor zwei Tagen verkauft
        self.buchung("verkauf", FISCH, 1, 500, J - 2 * TAG)
        with self.con:
            self.con.execute("INSERT INTO markierung (item, zustand, zeit) VALUES (?, 'behalten', ?)", ("i:%d" % BEHALTEN, J))

    def test_regel_und_ausnahmen(self):
        liste = lagerhueter.liste(self.con, self.k, JETZT)
        je = {x["name"]: x for x in liste}
        self.assertNotIn("Testtrank", je)                      # ganz fuer die Versorgung reserviert
        self.assertNotIn("Lieblingsring", je)                  # als behalten festgelegt
        erz = je["Altes Erz"]
        self.assertEqual((erz["urteil"], erz["verkauft"], erz["abgelaufen"], erz["eingestellt"], erz["abgelaufen_seit_verkauf"]), ("Lagerhüter", 1, 3, 4, 3))
        self.assertEqual(erz["gebuehren_verloren"], 3 * rechnen.gebuehr(100, 20, 24))
        self.assertEqual((erz["einstand"], erz["menge"]), (6000, 20))
        self.assertEqual(erz["wert"], 20 * 100)                # kein Normalpreis: Haendlerpreis
        stoff = je["Staubiger Stoff"]
        self.assertEqual((stoff["urteil"], stoff["eingestellt"], stoff["seit_beginn"]), ("Lagerhüter", 0, True))
        self.assertAlmostEqual(stoff["seit_tagen"], (JETZT - (J - 20 * TAG)) / TAG)
        self.assertIn("mindestens 20 Tagen", stoff["text"])
        self.assertEqual(je["Frischer Fisch"]["urteil"], "läuft")
        leder = je["Neues Leder"]                              # unterbrochen: zaehlt ab dem Wiederauftauchen
        self.assertEqual((leder["urteil"], leder["seit_beginn"]), ("liegt", False))
        self.assertAlmostEqual(leder["seit_tagen"], (JETZT - (J - 2 * TAG)) / TAG)
        self.assertEqual(je["<b>Böse</b> Ware"]["urteil"], "liegt")
        self.assertEqual([x["urteil"] for x in liste], sorted((x["urteil"] for x in liste), key=lagerhueter.URTEILE.index))
        self.assertEqual(erz["empfehlung"]["aktion"], "pruefen")  # das Urteil der Lagerliste, unveraendert

    def test_teilweise_reserviert_zaehlt_nur_der_rest(self):
        self.aufnahme(J - TAG, {TRANK: 15})
        je = {x["name"]: x for x in lagerhueter.liste(self.con, self.k, JETZT)}
        self.assertEqual((je["Testtrank"]["menge"], je["Testtrank"]["reserviert"]), (5, 10))

    def test_seite(self):
        h = lagerseiten.seite_lager(self.con, self.k, JETZT, None, "lange", {})
        self.assertIn("Altes Erz", h)
        self.assertIn("&lt;b&gt;Böse&lt;/b&gt; Ware", h)
        self.assertNotIn("<b>Böse</b>", h)
        self.assertNotIn("Testtrank", h)
        self.assertNotIn("<form", h)
        d = lagerseiten.daten(self.con, self.k, JETZT)
        d["lange"] = []
        leer = lagerseiten.seite_lager(self.con, self.k, JETZT, None, "lange", {}, daten_=d)
        self.assertIn("Im freien Lager liegt nichts.", leer)


# ---------------------------------------------------------------------------
# Tagesabschluss
# ---------------------------------------------------------------------------

class Tagesabschluss(Grundlage):
    def setUp(self):
        super().setUp()
        self.schreibe("versorgung.toml", KATALOG)
        with self.con:
            self.con.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES ('tsm',?,?,1000000,?)", (ROB, J - TAG, J))
            self.con.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES ('tsm',?,?,1100000,?)", (ROB, J + 3600, J))
            self.con.execute("INSERT INTO gold_verlauf (charakter, minute, kupfer, bekannt_seit) VALUES ('Lager Dienst-PvP',?,500000,?)", ((J - 2 * TAG) // 60, J))
            self.con.execute("INSERT INTO gold_verlauf (charakter, minute, kupfer, bekannt_seit) VALUES ('Lager Dienst-PvP',?,450000,?)", ((J + 7200) // 60, J))
            self.con.execute("INSERT INTO geldbewegung (realm, art, typ, other_player, player, time, amount, bekannt_seit) VALUES (?,'ausgabe','Postage','x','Tom Eiche',?,30,?)",
                             (self.realm, J + 60, J))
            self.con.execute("INSERT INTO empfehlung (kennung, art, item, name, tag, erstmals, zuletzt, menge) VALUES (?,?,?,?,?,?,?,3)",
                             ("H|i:%d|2026-11-30" % STOFF, "haendler", "i:%d" % STOFF, "Staubiger Stoff", "2026-11-30", J, J))
            self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (1,'j',?,?,?,?)",
                             (J + 100, ROB, json.dumps({"e": "nutz", "l": TRANK}), J))
            self.con.execute("INSERT INTO vorrat_empfehlung (tag, item, name, regel, menge, grenze, kosten, preis, bekannt_seit) VALUES "
                             "('2026-11-30',?,'Testtrank','mindest',4,1200,4000,1000,?)", ("i:%d" % TRANK, J))
        self.buchung("verkauf", FISCH, 2, 9500, J + 600)
        self.buchung("verkauf", STOFF, 1, 300, J + 700, quelle="Vendor")
        self.buchung("kauf", TRANK, 5, 1000, J + 800)
        self.buchung("kauf", ERZ, 2, 500, J + 900)
        self.buchung("verkauf", FISCH, 1, 99999, J - TAG)        # gestern: zaehlt nicht
        self.ende(DRAHT, 4, J + 1000)

    def test_bilanz_geht_auf(self):
        a = tagesabschluss.abschluss(self.con, self.k, JETZT)
        self.assertEqual(a["tag"], "2026-11-30")
        g = a["gold"]
        self.assertEqual((g["anfang"], g["ende"], g["differenz"], g["ohne_anfang"]), (1500000, 1550000, 50000, []))
        self.assertEqual(g["differenz"], sum(c["differenz"] for c in g["je_charakter"]))
        v = a["verkauft"]
        self.assertEqual((v["anzahl"], v["stueck"], v["netto"], v["brutto"], v["provision"]), (1, 2, 19000, 20000, 1000))
        self.assertEqual(a["haendler_verkauf"]["kupfer"], 300)
        k = a["gekauft"]
        self.assertEqual((k["versorgung"]["kupfer"], k["andere"]["kupfer"], k["kupfer"]), (5000, 1000, 6000))
        self.assertEqual([x["name"] for x in k["versorgung"]["items"]], ["Testtrank"])
        self.assertEqual((a["gebuehren"]["abgelaufen"], a["gebuehren"]["kupfer"]), (1, rechnen.gebuehr(100, 4, 24)))
        self.assertEqual(a["geld"]["ausgaben"], 30)
        self.assertEqual(a["erklaert"], 19000 + 300 - 6000 - 30)
        self.assertEqual(a["rest"], 50000 - a["erklaert"])
        self.assertEqual([(z["name"], z["status"]) for z in a["empfehlungen"]["zeilen"]], [("Staubiger Stoff", "verkauft")])      # der Haendlerverkauf des Tages
        self.assertEqual([(z["item"], z["menge"], z["gekauft"]) for z in a["zettel"]], [("i:%d" % TRANK, 4, 5)])
        self.assertEqual([(x["name"], x["anzahl"]) for x in a["verbrauch"]], [("Testtrank", 1)])
        self.assertEqual(a["ungenutzt"], [])
        gestern = tagesabschluss.abschluss(self.con, self.k, JETZT, "2026-11-29")
        self.assertEqual((gestern["verkauft"]["netto"], gestern["gold"]["anfang"], gestern["gold"]["ende"]), (99999, 1500000, 1500000))
        self.assertEqual(gestern["gold"]["ohne_anfang"], [ROB])   # Tom Eiche: erster Stand erst an diesem Tag

    def test_seite(self):
        h = analyseseiten.seite_analysen(self.con, self.k, JETZT, None, "tag", {})
        for text in ("Montag 30.11.2026", "am Morgen 150g", "Erklärt durch Buchungen", "Einkaufszettel der Versorgung", "Testtrank", "Verbraucht"):
            self.assertIn(text, h)
        self.assertNotIn("Nicht genutzte Hinweise", h)
        self.assertIn("Sonntag 29.11.2026", analyseseiten.seite_analysen(self.con, self.k, JETZT, None, "tag", {"tag": "2026-11-29"}))


class TagesabschlussLeer(Grundlage):
    def test_leerer_tag(self):
        a = tagesabschluss.abschluss(self.con, self.k, JETZT)
        self.assertEqual((a["gold"]["differenz"], a["verkauft"]["anzahl"], a["rest"], a["runden"], a["verbrauch"]), (None, 0, None, [], []))
        self.assertIn("Für diesen Tag liegt nichts vor.", analyseseiten.seite_analysen(self.con, self.k, JETZT, None, "tag", {}))


# ---------------------------------------------------------------------------
# Merkliste
# ---------------------------------------------------------------------------

class Merkliste(Grundlage):
    def test_ohne_datei_und_mit_beispieldatei(self):
        d = merkliste.stand(self.con, self.k, JETZT)
        self.assertEqual(d["ziele"], [])
        self.assertTrue(d["fehler"] and "fehlt" in d["fehler"][0])
        h = kalenderseiten.seite_kalender(self.con, self.k, JETZT, None, "ziele", {})
        self.assertIn("Du hast noch keine Ziele eingetragen.", h)
        # Die ausgelieferte Datei hat keine aktiven Ziele und keine Fehler
        self.schreibe("merkliste.toml", (hilfe.HIER.parent / "merkliste.toml").read_text(encoding="utf8"))
        self.assertEqual(merkliste.stand(self.con, self.k, JETZT), dict(ziele=[], fehler=[], datei=str(self.ordner / "merkliste.toml")))

    def test_ziele(self):
        self.aufnahme(J, {TRANK: 6, ERZ: 20})
        with self.con:
            self.con.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES ('tsm',?,?,1100000,?)", (ROB, J, J))
        self.schreibe("merkliste.toml", """
[[ziel]]
kennung = "erz"
titel = "Erz für <script>alert(1)</script>"
art = "item"
item = "altes erz"
menge = 25
bis = "2026-12-05"

[[ziel]]
kennung = "trank"
titel = "Tränke"
art = "item"
item = "Testtrank"
menge = 4

[[ziel]]
kennung = "gold"
titel = "200 Gold"
art = "gold"
gold = 200

[[ziel]]
kennung = "alchemie"
titel = "Alchemie 300"
art = "beruf"
menge = 300
notiz = "langsam"

[[ziel]]
kennung = "kaputt"
titel = "Falsche Art"
art = "wunsch"

[[ziel]]
kennung = "unbekannt"
titel = "Gibt es nicht"
art = "item"
item = "Kein Solches Item"
menge = 1
""")
        d = merkliste.stand(self.con, self.k, JETZT)
        je = {x["kennung"]: x for x in d["ziele"]}
        self.assertEqual(sorted(je), ["alchemie", "erz", "gold", "trank", "unbekannt"])
        self.assertEqual(len(d["fehler"]), 1)
        self.assertIn("kaputt", d["fehler"][0])
        erz = je["erz"]
        self.assertEqual((erz["soll"], erz["ist"], erz["fehlt"], erz["kosten"], erz["bis"], erz["tage"]), (25, 20, 5, 5 * 250, "2026-12-05", 5))
        self.assertEqual(d["ziele"][0]["kennung"], "erz")       # mit Frist zuerst
        self.assertEqual((je["trank"]["ist"], je["trank"]["fehlt"], je["trank"]["kosten"]), (6, 0, 0))
        self.assertEqual((je["gold"]["soll"], je["gold"]["ist"], je["gold"]["fehlt"]), (2000000, 1100000, 900000))
        self.assertEqual((je["alchemie"]["soll"], je["alchemie"]["ist"], je["alchemie"]["fehlt"]), (300, None, None))
        self.assertEqual((je["unbekannt"]["ist"], je["unbekannt"]["kosten"]), (None, None))
        self.assertIn("kein Item namens", je["unbekannt"]["text"])
        h = kalenderseiten.seite_kalender(self.con, self.k, JETZT, None, "ziele", {})
        self.assertIn("&lt;script&gt;", h)
        self.assertNotIn("<script>", h)
        self.assertIn("erreicht", h)

    def test_kaputte_datei(self):
        self.schreibe("merkliste.toml", "[[ziel]\nkennung = ")
        d = merkliste.stand(self.con, self.k, JETZT)
        self.assertEqual(d["ziele"], [])
        self.assertEqual(len(d["fehler"]), 1)
        self.assertIn("nicht lesbar", d["fehler"][0])
        h = kalenderseiten.seite_kalender(self.con, self.k, JETZT, None, "ziele", {})
        self.assertIn("1 Hinweis zur Datei", h)
        (self.ordner / "merkliste.toml").write_bytes(b"titel = \"\xff\"")
        self.assertIn("UTF-8", merkliste.stand(self.con, self.k, JETZT)["fehler"][0])


class SeitenMitFertigenDaten(Grundlage):
    def test_leere_daten(self):
        woche = lambda: kalenderseiten.seite_kalender(self.con, self.k, JETZT, None, "woche", {})
        tage = [dict(tag="2026-11-30", wochentag="Montag", eintraege=[])]
        with mock.patch.object(kalenderseiten.wochenplan, "plan", return_value=tage):
            self.assertIn("Diese Woche steht nichts fest.", woche())
        voll = [dict(tag="2026-11-30", wochentag="Montag", eintraege=[dict(art="termin", titel="<b>x</b>", text="t", sicherheit="Vermutung", quelle="q")])]
        with mock.patch.object(kalenderseiten.wochenplan, "plan", return_value=voll):
            h = woche()
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", h)
        self.assertNotIn("<b>x</b>", h)
        self.assertIn("heute", h)
        with mock.patch.object(kalenderseiten.merkliste, "stand", return_value=dict(ziele=[], fehler=[], datei="")):
            self.assertIn("Du hast noch keine Ziele", kalenderseiten.seite_kalender(self.con, self.k, JETZT, None, "ziele", {}))


if __name__ == "__main__":
    unittest.main()
