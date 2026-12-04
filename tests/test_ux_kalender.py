"""Bereich Kalender (UX4; doku\\UX-Redesign-Plan-2026-11-30.md, 3.1 und 4.3): /kalender mit den Reitern Woche, Termine, Ziele.

Geprueft: jeder Reiter baut sich (auch mit leerer Datenbank und unbekanntem Reiter); der Reset-Termin steht als eine Zeile
"Raidreset · vermutet · Uhrzeit offen · betrifft Verbrauchsgüter" mit dem Satz aus kurz am Info-Zeichen; kurz kommt ueber den Weg
des Sammlers (handdateien -> Tabelle ereignis, Spalte inhalt) an; Muster nur als "vermutet" mit Wochen; Versuch und Beobachtung
stehen nicht hier, nur ein Verweis; die messbaren Regeln (Wortfolgen in Zellen, lange Textbloecke, ein Kopf je Tabelle); jede
Information der alten Seiten /termine, /woche und /merkliste ist noch im HTML; Maskieren.
"""

import copy
import datetime
import re
import time
import tomllib
import unittest
from unittest import mock

from handel import konfig as konfigm
from handel.auswertung import wochenplan
from handel.fenster import kalenderseiten, seiten
from handel.sammler import handdateien
from tests import hilfe
from tests.test_cockpit import INFO, textbloecke, text_zellen, wiederholte_wortfolgen

PROJEKT = hilfe.HIER.parent
TAG = 86400


def zeit(jahr, monat, tag, stunde=12):
    return int(time.mktime(datetime.datetime(jahr, monat, tag, stunde, 0).timetuple()))


MONTAG_30 = zeit(2026, 11, 30)          # Montag 30.11.2026
MONTAG_14 = zeit(2026, 12, 14)          # Montag 14.12.2026: der Reset am Mittwoch 16.12. liegt in der Woche
MUSTER, FREMD, TRANK = 50009, 50010, 50001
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


def woche_eintraege(html):
    """Die Eintraege der sieben Tagesspalten (li in ul in ol.woche)."""
    if "<ol class='woche'>" not in html:
        return []
    teil = html[html.index("<ol class='woche'>"):]
    teil = teil[:teil.index("</ol>")]
    return re.findall(r"<li>(.*?)</li>", teil, flags=re.S)


def ohne_info(html):
    return re.sub(INFO, "", html, flags=re.S)


def pruefe_arbeitsansicht(test, html):
    """Die messbaren Regeln einer Arbeitsansicht (aus test_cockpit.pruefe_seite, soweit sie passen, und dem Auftrag UX3-UX6)."""
    test.assertIn("<title>Kalender · ", html)
    test.assertNotIn("Traceback", html)
    test.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
    ohne = seiten.ohne_skript(html)
    test.assertNotIn("<script", ohne)
    test.assertNotRegex(ohne, r"\son\w+=|javascript:")
    test.assertNotIn("<form", html)                                   # die alten Seiten hatten keine Formulare
    test.assertNotIn("<button", html)
    test.assertNotIn(" style=", html)
    test.assertEqual(wiederholte_wortfolgen(text_zellen(html)), {}, "Wortfolge in mehr als drei Zellen")
    lang = [x for x in textbloecke(html) if len(x) > 200]
    test.assertLessEqual(len(lang), 1, "mehr als ein Textblock ueber 200 Zeichen: %r" % lang)
    for tabelle in re.findall(r"<table class='tab[^>]*>(.*?)</table>", html, flags=re.S):
        test.assertEqual(tabelle.count("<thead>"), 1)
        kopf = tabelle[tabelle.index("<thead>"):tabelle.index("</thead>")]
        test.assertEqual(kopf.count("<tr>"), 1, "genau eine Kopfzeile je Tabelle")
        test.assertNotIn("<th", tabelle[tabelle.index("</thead>"):])
    for li in woche_eintraege(html):                                   # ein Termin ist eine Zeile: kein Umbruch, kein Absatz
        test.assertNotRegex(li, r"<(br|p|div|ul|table)\b")
        test.assertLessEqual(len(re.sub(r"<[^>]+>", "", ohne_info(li))), 110)


class Grundlage(unittest.TestCase):
    frist = ""

    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("ux_kalender")
        werte = copy.deepcopy(k.werte)
        werte["versorgung"]["frist"] = self.frist
        werte["versorgung"]["vorlage"] = "krieger-tank"          # Katalog versorgung.toml im Testordner (ohne Vorlage kein Vorrat)
        self.k = konfigm.Konfig(werte, "test", self.ordner / "einstellungen.toml", self.ordner)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def schreibe(self, name, text):
        (self.ordner / name).write_text(text, encoding="utf8")

    def echter_kalender(self, jetzt=1000):
        """ereignisse.toml und beobachtung.toml aus dem Projekt ueber den Weg des Sammlers (handdateien)."""
        hilfe.braucht(PROJEKT / "ereignisse.toml", PROJEKT / "beobachtung.toml")
        for datei, f in (("ereignisse.toml", handdateien.verarbeite_ereignisse), ("beobachtung.toml", handdateien.verarbeite_beobachtung)):
            self.assertEqual(f(self.con, self.k, hilfe.gelesen((PROJEKT / datei).read_bytes()), jetzt=jetzt)["ergebnis"], "ok")

    def termin(self, kennung, beginn, titel, art="Raidöffnung", sicherheit="bestätigt", ende="", quelle="Rob", inhalt="{}", uhrzeit="offen", anmerkung=""):
        with self.con:
            self.con.execute("INSERT INTO ereignis (kennung, fassung, art, titel, beginn, ende, uhrzeit, zeitzone, markt, quelle, abgerufen, sicherheit, betrifft, "
                             "anmerkung, inhalt, sha256, bekannt_seit) VALUES (?,1,?,?,?,?,?,'offen','Forever-EU',?,'2026-11-29',?,'',?,?,'x',?)",
                             (kennung, art, titel, beginn, ende, uhrzeit, quelle, sicherheit, anmerkung, inhalt, MONTAG_30 - 3 * TAG))

    def seite(self, reiter="", jetzt=MONTAG_30, q=None):
        html = kalenderseiten.seite_kalender(self.con, self.k, jetzt, "tok", reiter, q)
        pruefe_arbeitsansicht(self, html)
        return html


# ---------------------------------------------------------------------------
# ereignisse.toml und der Weg von kurz
# ---------------------------------------------------------------------------

class Ereignisdatei(Grundlage):
    def test_jeder_eintrag_hat_kurz_und_der_kopf_erklaert_es(self):
        text = (PROJEKT / "ereignisse.toml").read_text(encoding="utf8")
        self.assertRegex(text, r"(?m)^#\s+kurz\s+ein einfacher Satz")
        for e in tomllib.loads(text)["ereignis"]:
            self.assertTrue(e.get("kurz"), e["kennung"])
            self.assertLessEqual(len(e["kurz"]), 160)
            self.assertNotIn("Gruppe", e["kurz"])                      # keine Entwicklernotiz im Satz fuer Laien
        reset = next(e for e in tomllib.loads(text)["ereignis"] if e["art"] == "Reset")
        self.assertEqual(reset["kurz"], "Blizzard plant wöchentliche Resets. Wochentag und Uhrzeit sind nicht offiziell bestätigt. "
                                        "Mittwoch ist derzeit eine Community-Hypothese.")

    def test_kurz_kommt_ohne_schemaaenderung_ueber_den_sammler_an(self):
        self.echter_kalender()
        je = {x["kennung"]: x for _, _, x in wochenplan.kalender(self.con)}
        self.assertIn("Community-Hypothese", je["raidreset-2026-12-16"]["kurz"])
        self.assertIn("Barrow Deeps", je["raidoeffnung-2026-12-09"]["kurz"])
        self.assertEqual(je["raidreset-2026-12-16"]["betrifft_gruppen"], ["Verbrauchsgüter", "Zutaten", "Schmied", "Eigener Vorrat"])   # ohne Vergleichsgruppe K
        self.assertEqual(je["raidreset-2026-12-16"]["betrifft_kurz"], "Verbrauchsgüter")
        self.assertIsNone(je["raidreset-2026-12-16"]["uhrzeit"])
        cols = [z[1] for z in self.con.execute("PRAGMA table_info(ereignis)")]
        self.assertNotIn("kurz", cols)

    def test_ohne_kurz_steht_der_titel_am_info_zeichen(self):
        self.termin("ohne", "2026-12-02", "Ein Termin ohne Satz")
        html = self.seite()
        self.assertIn("<span class='info-text' role='tooltip'>Ein Termin ohne Satz</span>", html)


# ---------------------------------------------------------------------------
# Reiter Woche
# ---------------------------------------------------------------------------

class Woche(Grundlage):
    def test_reset_ist_eine_zeile_mit_kurzinfo(self):
        self.echter_kalender()
        html = self.seite(jetzt=MONTAG_14)
        tage = re.findall(r"<div class='tag'><b>(\w+)</b>", html)
        self.assertEqual(tage, ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"])            # heute zuerst, sieben Spalten
        self.assertIn("<li class='heute'><div class='tag'><b>Mo</b>14.12. · heute</div>", html)
        reset = [li for li in woche_eintraege(html) if "Raidreset" in li]
        self.assertEqual(len(reset), 1)
        sicht = re.sub(r"<[^>]+>", "", ohne_info(reset[0]))
        self.assertEqual(sicht, "Raidreset · vermutet · Uhrzeit offen · betrifft Verbrauchsgüter")
        self.assertIn("Blizzard plant wöchentliche Resets. Wochentag und Uhrzeit sind nicht offiziell bestätigt. Mittwoch ist derzeit eine "
                      "Community-Hypothese.", reset[0])
        self.assertNotIn("Belegt ist nur", reset[0])                     # die Quellenlage steht nicht in der Woche
        # Mittwoch, 3. Spalte
        mittwoch = html[html.index("<b>Mi</b>16.12."):]
        self.assertLess(mittwoch.index("Raidreset"), mittwoch.index("<b>Do</b>"))

    def test_danach_drei_wochen_als_tabelle(self):
        self.echter_kalender()
        html = self.seite()
        danach = html[html.index("id='danach'"):]
        danach = danach[:danach.index("</table>")]
        self.assertEqual(re.findall(r"<th scope='col'[^>]*>([^<]+)", danach), ["Tag", "Termin", "Art", "Uhrzeit", "betrifft"])
        self.assertIn("Mi 9.12.", danach)
        self.assertIn("Raidöffnung", danach)
        self.assertIn("Mi 16.12.", danach)
        self.assertIn("<span class='beleg'>vermutet</span>", danach)
        self.assertIn("<span class='beleg'>bestätigt</span>", danach)
        self.assertIn(">offen<", danach)
        self.assertIn("Diese Woche steht nichts fest.", html)              # die Woche selbst ist leer: ein Satz
        self.assertNotIn("<ol class='woche'>", html)

    def test_leere_woche_ist_ein_satz(self):
        html = self.seite()
        self.assertIn("<p class='leer'>Diese Woche steht nichts fest.</p>", html)
        self.assertIn("<p class='leer'>In den drei Wochen danach steht nichts fest.</p>", html)
        self.assertNotIn("Marktversuch", html)                              # ohne Versuch kein Verweis

    def test_versuch_nur_als_verweis(self):
        self.echter_kalender()
        for reiter in ("woche", "termine"):
            html = self.seite(reiter)
            self.assertIn("<a class='weiter' href='/analysen?r=versuche'>Marktversuch zur Raidöffnung → Analysen</a>", html)
            for weg in ("Beobachtungsliste", "Vorfenster", "Grundlinie", "Auswertung:", "Permutationstest", "Beobachtete Items", "Gruppe A",
                        "Elixir of the Mongoose"):
                self.assertNotIn(weg, html)

    def test_eigener_termin_und_mehrtaegig(self):
        self.termin("abend", "2026-12-02", "Erster Raidabend", art="Raidabend", uhrzeit="20:00")
        self.termin("woche-lang", "2026-11-28", "Schlachtfeld-Wochenende", art="Schlachtfeld-Wochenende", ende="2026-12-01", quelle="https://x.example/")
        html = self.seite()
        zeilen = [re.sub(r"<[^>]+>", "", ohne_info(li)) for li in woche_eintraege(html)]
        self.assertIn("Erster Raidabend · eigener Termin · 20:00", zeilen)
        self.assertEqual(zeilen.count("Schlachtfeld-Wochenende · bestätigt · Uhrzeit offen"), 2)   # laeuft am 30.11. und 1.12.


class WocheMitMustern(Grundlage):
    frist = "2026-12-03"

    def setUp(self):
        super().setUp()
        self.schreibe("versorgung.toml", KATALOG)
        J = MONTAG_30
        with self.con:
            for nr, name in ((TRANK, "Testtrank"), (MUSTER, "Sonntagskraut"), (FREMD, "Fremdes Kraut")):
                self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?,?)", (nr, "i:%d" % nr))
                self.con.execute("INSERT INTO item (item_nr, name, quality, max_stack, vendor_sell, vendor_buy, is_bop, erste_sichtung, letzte_sichtung) "
                                 "VALUES (?,?,1,20,100,NULL,0,?,?)", (nr, name, J, J))
            a = self.con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_mtime, bekannt_seit, plaetze) VALUES ('syndicator','Tom Eiche-PvP','x',?,?,0)",
                                 (J - TAG, J - TAG)).lastrowid
            for lfd, (nr, menge) in enumerate({TRANK: 6, MUSTER: 3}.items()):
                self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item_id, item, menge, gebunden) VALUES (?,?,'tasche',?,?,?,0)", (a, lfd, nr, "i:%d" % nr, menge))
            q = self.k["quellen"]
            mid = self.con.execute("INSERT INTO oeff_markt (anbieter, schluessel, kennung, name, geprueft, bekannt_seit) VALUES ('foreverah','h','%s-%d-%d','Test',1,?)"
                                   % (q["region"], q["ruleset"], q["haus"]), (J,)).lastrowid
            beginn = int(time.mktime(datetime.date(2026, 11, 8).timetuple()))
            for nr in (MUSTER, FREMD):
                for h in range(22 * 24):
                    t = beginn + h * 3600
                    self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, herkunft, bekannt_seit) VALUES (?,?,'h',?,?,'historie',?)",
                                     (mid, nr, t, 700 if time.localtime(t).tm_wday == 6 else 1000, t))

    def test_muster_nur_vermutet_mit_wochen_und_frist_als_geplante_aktion(self):
        html = self.seite()
        zeilen = {re.sub(r"<[^>]+>", "", ohne_info(li)): li for li in woche_eintraege(html)}
        muster = [z for z in zeilen if z.startswith("Sonntagskraut")]
        self.assertEqual(muster, ["Sonntagskraut billiger · Preisfenster · vermutet, 4 Wochen · betrifft Lager"])
        self.assertIn("An 4 Sonntagen lag der billigste Preis im Mittel 30 % unter dem Üblichen; das ist eine Vermutung aus 4 Wochen Daten.", zeilen[muster[0]])
        frist = [z for z in zeilen if z.startswith("Mindestbestand")]
        self.assertEqual(frist, ["Mindestbestand · geplante Aktion · betrifft Versorgung"])
        self.assertIn("gedeckt sind 0 von 1 Posten", zeilen[frist[0]])
        self.assertFalse(any("Fremdes Kraut" in z for z in zeilen))
        woche = html[html.index("<ol class='woche'>"):html.index("</ol>")]
        for handlung in ("kaufen", "Kaufen", "verkaufen", "einstellen", "prüfen"):
            self.assertNotIn(handlung, ohne_info(woche))                # ein Muster ist nie eine Handlung

    def test_hoechstens_drei_preisfenster_je_tag(self):
        viele = [dict(art="muster", herkunft="wochentag", titel="X%d" % i, text="t", sicherheit="Vermutung", quelle="q", name="Kraut %d" % i, prozent=-10,
                      wochen=3, kurz="k", uhrzeit=None, betrifft_kurz="Lager") for i in range(5)]
        plan = [dict(tag=(datetime.date(2026, 11, 30) + datetime.timedelta(days=i)).isoformat(), wochentag="", eintraege=viele if i == 0 else [])
                for i in range(28)]
        with mock.patch.object(wochenplan, "plan", return_value=plan):
            html = self.seite()
        self.assertEqual(len([li for li in woche_eintraege(html) if "Preisfenster ·" in li or "Preisfenster</span> ·" in li]), 3)
        self.assertIn("<a href='/kalender?r=termine&amp;a=preisfenster'>+2 Preisfenster</a>", html)

    def test_termine_zeigt_preisfenster_mit_text_und_quelle(self):
        html = self.seite("termine", q={"a": "preisfenster"})
        self.assertIn("Sonntagskraut billiger", html)
        self.assertIn("Vermutung, 4 Wochen Daten", html)                     # der alte Satz der Woche, aufgeklappt
        self.assertIn("Belastbar wäre ein Wochentag erst nach acht Wochen", html)
        self.assertIn("Preisverlauf Forever AH, Regel der Wochentage (Investition)", html)
        self.assertNotIn("Mindestbestand bis 3.12.", html)                     # gefiltert
        html = self.seite("termine", q={"a": "fristen"})
        self.assertIn("Mindestbestand bis 3.12.", html)
        self.assertIn("Mindestbestand: 0 von 1 Posten gedeckt.", html)
        self.assertNotIn("Sonntagskraut", html)


# ---------------------------------------------------------------------------
# Reiter Termine
# ---------------------------------------------------------------------------

class Termine(Grundlage):
    def test_eine_tabelle_mit_allem_aus_der_alten_seite(self):
        self.echter_kalender(jetzt=MONTAG_30 - 2 * TAG)
        html = self.seite("termine")
        self.assertEqual(html.count("<table class='tab"), 1)
        kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", html)
        self.assertEqual(kopf, ["Datum", "Uhrzeit", "Titel", "Art", "Sicherheit", "betrifft"])
        self.assertIn("class='tab sortierbar'", html)
        self.assertIn("data-tabelle='termine'", html)                       # Textfilter
        self.assertIn("2 im Kalender, 2 kommen noch", html)
        self.assertIn("Kalender gelesen 28.11.", html)
        zeilen = re.findall(r"<tbody><tr>(.*?)</tr><tr class='detail'>(.*?)</tr>", html, flags=re.S)
        self.assertEqual(len(zeilen), 2)
        reset_zeile, reset_detail = zeilen[1]
        self.assertIn("Mi 16.12.", reset_zeile)
        self.assertIn("<td class='s'><span class='beleg'>vermutet</span></td>", reset_zeile)
        self.assertIn("<td>Reset</td>", reset_zeile)
        self.assertIn("<td>Verbrauchsgüter</td>", reset_zeile)
        # alles, was /termine zeigte, ist eine Stufe tiefer noch da
        for fakt in ("Belegt ist nur: Blizzard plant, alle Raids wöchentlich zurückzusetzen", "Community-Hypothese", "Gruppe K",
                     "https://news.blizzard.com/en-us/article/24303009/", "2026-11-29", "Forever-EU", "offen, offen", "Vermutung",
                     "Verbrauchsgüter, Zutaten, Schmied", "raid-2026-12-09", "Bekannt seit", "Erster wöchentlicher Raid-Reset nach der Öffnung (Wochentag vermutet)"):
            self.assertIn(fakt, reset_detail)
        self.assertIn("Die Adresse der Quelle wird nicht abgerufen.", html)
        self.assertIn("Keine Empfehlung stützt sich darauf.", html)
        self.assertIn("Raids öffnen: Barrow Deeps (10 Spieler), Hyjal Summit (20), Onyxia&#x27;s Lair (40)", zeilen[0][1])
        self.assertIn("weder Jahr noch Uhrzeit noch Zeitzone", zeilen[0][1])
        self.assertNotIn("Fassung</dt>", html)                               # erste Fassung: nichts zu sagen

    def test_neue_fassung_und_vergangene_termine(self):
        self.echter_kalender(jetzt=1000)
        roh = (PROJEKT / "ereignisse.toml").read_bytes().replace('uhrzeit = "offen"'.encode(), 'uhrzeit = "09:00"'.encode(), 1)
        handdateien.verarbeite_ereignisse(self.con, self.k, hilfe.gelesen(roh), jetzt=2000)
        self.termin("alt", "2026-11-20", "Vorbei")
        html = self.seite("termine")
        self.assertIn("<dt>Fassung</dt><dd>2 seit", html)
        self.assertIn(">09:00<", html)
        self.assertTrue(re.search(r"<tbody class='leise'><tr><td data-s='2026-11-20'>Fr 20.11.</td>", html))     # vergangen: grau und unten
        self.assertTrue(html.index("Fr 20.11.") > html.index("Mi 16.12."))
        self.assertIn("3 im Kalender, 2 kommen noch", html)

    def test_unbekannter_filter_zeigt_alles(self):
        self.termin("a", "2026-12-02", "Eins")
        html = self.seite("termine", q={"a": "<x>"})
        self.assertIn("Eins", html)
        self.assertIn("<a class='an' href='/kalender?r=termine' aria-current='true'>alle</a>", html)


# ---------------------------------------------------------------------------
# Reiter Ziele
# ---------------------------------------------------------------------------

class Ziele(Grundlage):
    def test_ziele_als_tabelle(self):
        with self.con:
            self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?,?)", (TRANK, "i:%d" % TRANK))
            self.con.execute("INSERT INTO item (item_nr, name, quality, max_stack, vendor_sell, vendor_buy, is_bop, erste_sichtung, letzte_sichtung) "
                             "VALUES (?,?,1,20,100,NULL,0,?,?)", (TRANK, "Testtrank", MONTAG_30, MONTAG_30))
        self.schreibe("merkliste.toml", """
[[ziel]]
kennung = "trank"
titel = "Vier Tränke"
art = "item"
item = "Testtrank"
menge = 4
bis = "2026-12-09"
notiz = "für den ersten Abend"

[[ziel]]
kennung = "gold"
titel = "Tausend Gold"
art = "gold"
gold = 1000

[[ziel]]
kennung = "alchemie"
titel = "Alchemie auf 300"
art = "beruf"
menge = 300
bis = "2026-11-20"

[[ziel]]
kennung = "kaputt"
titel = "Ohne Art"
""")
        html = self.seite("ziele")
        kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", html)
        self.assertEqual(kopf, ["Ziel", "Soll", "Ist", "fehlt", "kostet", "bis", "Tage"])
        self.assertIn("Ziele trägst du in <code>merkliste.toml</code> im Projektordner ein.", html)
        self.assertIn("1 Hinweis zur Datei", html)
        self.assertIn("Ziel kaputt: art muss einer von", html)
        trank = re.search(r"<tr><td><b>Vier Tränke</b>(.*?)</tr><tr class='detail'>(.*?)</tr>", html, flags=re.S)
        self.assertIn("für den ersten Abend", trank.group(1))                # Notiz am Info-Zeichen
        self.assertIn("<td class='z' data-s='4'>4</td><td class='z' data-s='0'>0</td><td class='z' data-s='4'>4</td>", trank.group(1))
        self.assertIn("Mi 9.12.", trank.group(1))
        self.assertIn("<td class='z' data-s='9'>9</td>", trank.group(1))
        self.assertIn("0 von 4 Stück liegen bei dir, 4 fehlen.", trank.group(2))
        self.assertIn("href='/item?s=i:50001'", trank.group(2))
        self.assertIn("1.000g 00s", html)                                      # Gold ueber geld
        self.assertIn("Den Stand kennt das Programm nicht; du hakst ihn selbst ab.", html)
        self.assertIn("<span class='t-rot'>vorbei</span>", html)
        for fakt in ("auch Gebundenes", "billigsten Quelle", "Das Programm trägt dort nichts ein"):
            self.assertIn(fakt, html)

    def test_keine_ziele_ein_satz(self):
        html = self.seite("ziele")
        self.assertIn("<p class='leer'>Du hast noch keine Ziele eingetragen.</p>", html)
        self.assertIn("Die Datei merkliste.toml fehlt", html)


# ---------------------------------------------------------------------------
# Alles zusammen
# ---------------------------------------------------------------------------

class Seite(Grundlage):
    def test_jeder_reiter_und_unbekannter_reiter(self):
        for r, titel in (("", "Woche"), ("woche", "Woche"), ("termine", "Termine"), ("ziele", "Ziele"), ("<x>", "Woche")):
            html = self.seite(r)
            self.assertIn("<title>Kalender · %s</title>" % titel, html)
            self.assertIn("<h1>Kalender</h1>", html)
            self.assertRegex(html, r"<a class='an' href='[^']*' aria-current='page'>%s</a>" % titel)
        self.assertIn("href='/kalender?r=termine'", html)
        self.assertIn("href='/kalender?r=ziele'", html)
        self.assertIn('<meta http-equiv="refresh" content="300">', html)

    def test_leere_datenbank_ohne_tabellen_der_handdateien(self):
        with self.con:
            self.con.execute("DROP TABLE ereignis")
        for r in ("woche", "termine", "ziele"):
            html = self.seite(r)
            self.assertNotIn("ließ sich nicht anzeigen", html)

    def test_ein_kaputter_teil_bricht_die_seite_nicht(self):
        with mock.patch.object(wochenplan, "plan", side_effect=RuntimeError("x")), mock.patch("handel.protokoll.fehler"):
            html = self.seite("woche")
        self.assertIn("Woche ließ sich nicht anzeigen; der Fehler steht im Protokoll.", html)

    def test_maskiert(self):
        self.termin("boese", "2026-12-02", "Raids öffnen <i>bald</i>", inhalt='{"weitere": {"kurz": "<script>x</script>"}}', anmerkung="<b>fett</b>",
                    quelle="<img src=x>")
        self.schreibe("merkliste.toml", '[[ziel]]\nkennung = "x"\ntitel = "<b>Ziel</b>"\nart = "text"\nnotiz = "<u>n</u>"\n')
        roh = ""
        for r in ("woche", "termine", "ziele"):
            roh += self.seite(r)
        for boese in ("<i>bald", "<script>x", "<b>fett", "<img src=x>", "<b>Ziel", "<u>n"):
            self.assertNotIn(boese, roh)
        for gut in ("&lt;i&gt;bald&lt;/i&gt;", "&lt;script&gt;x&lt;/script&gt;", "&lt;b&gt;fett&lt;/b&gt;", "&lt;img src=x&gt;", "&lt;b&gt;Ziel&lt;/b&gt;"):
            self.assertIn(gut, roh)

    def test_alte_woche_bleibt_erreichbar(self):
        """Was /woche ausser Mustern zeigte: Einleitung und Regel der acht Wochen (Kurzinfo), Danach-Ausblick, Tage ohne Eintrag."""
        self.echter_kalender()
        html = self.seite()
        for fakt in ("Hier steht nur, was feststeht: Termine aus deinem Kalender, Fristen und Raidabende.",
                     "Ein Wochentag gilt erst nach acht Wochen Preisverlauf als belastbar", "Raidöffnung", "Raidreset"):
            self.assertIn(fakt, html)


if __name__ == "__main__":
    unittest.main()
