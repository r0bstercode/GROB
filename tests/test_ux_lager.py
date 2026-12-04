"""Bereich Lager (UX5; doku\\UX-Redesign-Plan-2026-11-30.md, 3.1 und 4.5): vier Reiter ueber denselben Daten, mit Hand gebauten Daten in
einer frischen Datenbank. Geprueft: jeder Reiter rendert (auch leer und mit unbekanntem Reiter), Charakter und Ort als Spalten und
Filter, der Grund der Reservierung als ein Wort, die Lagerhueter-Regel als Spalten, das gebundene Kapital ohne Satz je Zeile, die
messbaren Regeln (Wortfolgen, lange Textbloecke, ein Kopf je Tabelle, hoechstens fuenf Kacheln), dass jede Angabe der alten Seiten
Mein Zeug, Lagerhueter und Positionen noch erreichbar ist, das Maskieren, das Formular der Festlegung und die neuen Zahlenfelder."""

import collections
import copy
import datetime
import html as htmlm
import re
import time
import unittest

from handel import konfig as konfigm
from handel.auswertung import lagerhueter, positionen, raidkorb
from handel.fenster import lagerseiten, seiten
from tests import hilfe
from tests.test_cockpit import INFO, textbloecke, wiederholte_wortfolgen

TAG = 86400
J = int(time.mktime(datetime.datetime(2026, 11, 30, 12, 0).timetuple()))
JETZT = J + 6 * 3600
ROB, LIEF, BOES = "Tom Eiche-PvP", "Lager Dienst-PvP", "<i>Böse</i>-PvP"
TRANK, ERZ, STOFF, FISCH, BOESE, RING, DRAHT, VERSTEIGERT, GEBUNDEN = 50001, 50002, 50003, 50004, 50006, 50007, 50008, 50009, 50010
NAMEN = {TRANK: "Testtrank", ERZ: "Altes Erz", STOFF: "Staubiger Stoff", FISCH: "Frischer Fisch", BOESE: "<b>Böse</b> Ware", RING: "Lieblingsring",
         DRAHT: "Kurzer Draht", VERSTEIGERT: "Versteigertes Kraut", GEBUNDEN: "Seelengebundener Helm"}
KLASSE = {TRANK: 0, ERZ: 7, STOFF: 7, FISCH: 0, BOESE: 15, RING: 4, DRAHT: 7, VERSTEIGERT: 7, GEBUNDEN: 4}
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
TOKEN = "tok<'>"


def zellen(html):
    """(Spaltentitel, Klasse, Text) je Zelle aller Tabellen, ohne Kurzinfos und Aufklappzeilen."""
    s = re.sub(INFO, "", html, flags=re.S)
    s = re.sub(r"<tr class='detail'>.*?</tr>", "", s, flags=re.S)
    s = re.sub(r"<div class='icon[^']*'[^>]*>.*?</div>", "", s, flags=re.S)          # Platzhalter-Icon (Anfangsbuchstaben)
    aus = []
    for tab in re.findall(r"<table class='tab.*?</table>", s, flags=re.S):
        kopf = [htmlm.unescape(re.sub(r"<[^>]+>", "", k)).strip() for k in re.findall(r"<th scope='col'[^>]*>(.*?)</th>", tab, flags=re.S)]
        for tr in re.findall(r"<tr>(.*?)</tr>", tab, flags=re.S):
            tds = re.findall(r"<td(?: class='([^']*)')?(?: data-s='[^']*')?>(.*?)</td>", tr, flags=re.S)
            for (klasse, inhalt), titel in zip(tds, kopf):
                aus.append((titel, klasse, " ".join(htmlm.unescape(re.sub(r"<[^>]+>", " ", inhalt)).split())))
    return aus


def spalte(html, titel):
    return [t for k, _, t in zellen(html) if k == titel]


def sichtbar(html):
    return " ".join(textbloecke(html))


class Grundlage(unittest.TestCase):
    maxDiff = 2000
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("ux_lager")
        werte = copy.deepcopy(k.werte)
        werte["versorgung"]["frist"] = ""
        werte["versorgung"]["vorlage"] = "krieger-tank"          # Katalog versorgung.toml im Testordner (ohne Vorlage kein Vorrat)
        self.k = konfigm.Konfig(werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        self.realm = self.k["markt"]["tsm_realm"]
        with self.con:
            for nr, name in NAMEN.items():
                self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?,?)", (nr, "i:%d" % nr))
                self.con.execute("INSERT INTO item (item_nr, name, quality, max_stack, vendor_sell, vendor_buy, is_bop, class_id, erste_sichtung, letzte_sichtung) "
                                 "VALUES (?,?,1,20,100,NULL,0,?,?,?)", (nr, name, KLASSE[nr], J, J))

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def aufnahme(self, zeit, inhalt, charakter=ROB):
        """inhalt: [(nr, menge, ort, gebunden)]"""
        with self.con:
            a = self.con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_mtime, bekannt_seit, plaetze) VALUES ('syndicator',?,?,?,?,0)",
                                 (charakter, "x%d%s" % (zeit, charakter), zeit, zeit)).lastrowid
            for lfd, (nr, menge, ort, gebunden) in enumerate(inhalt):
                self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item_id, item, menge, gebunden) VALUES (?,?,?,?,?,?,?)",
                                 (a, lfd, ort, nr, "i:%d" % nr, menge, gebunden))

    def buchung(self, art, nr, menge, preis, zeit):
        with self.con:
            self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                             "VALUES (?,?,?,?,?,'Jemand','Tom Eiche',?,'Auction',?,?)", (self.realm, art, "i:%d" % nr, menge, preis, zeit, menge, zeit))

    def ende(self, nr, menge, zeit):
        with self.con:
            self.con.execute("INSERT INTO auktion_ende (realm, art, item, stack_size, player, time, quantity, bekannt_seit) VALUES (?,'abgelaufen',?,?,'Tom Eiche',?,?,?)",
                             (self.realm, "i:%d" % nr, menge, zeit, menge, zeit))

    def seite(self, reiter="", q=None, token=TOKEN):
        h = lagerseiten.seite_lager(self.con, self.k, JETZT, token, reiter, q or {})
        self.pruefe(h)
        return h

    def pruefe(self, h):
        """Was fuer jede Arbeitsansicht gilt (nach tests.test_cockpit.pruefe_seite, ohne die Regeln nur der Startseite)."""
        self.assertIn("<title>Lager</title>", h)
        self.assertNotIn("Traceback", h)
        self.assertNotRegex(h, r"(src|href|action)=[\"']?(https?:)?//")
        ohne = seiten.ohne_skript(h)
        self.assertNotIn("<script", ohne)
        self.assertNotRegex(ohne, r"\son\w+=|javascript:")
        self.assertNotIn(" style=", h)
        self.assertLessEqual(len(re.findall(r"<div class='kachel(?:\s[^']*)?'>", h)), 5)
        lang = [x for x in textbloecke(h) if len(x) > 200]
        self.assertLessEqual(len(lang), 1, "mehr als ein Textblock ueber 200 Zeichen: %r" % lang)
        for tab in re.findall(r"<table class='tab.*?</table>", h, flags=re.S):
            self.assertEqual(tab.count("<thead>"), 1)
            self.assertEqual(len(re.findall(r"<tr><th", tab)), 1, "genau eine Kopfzeile")
            self.assertNotIn("<th", tab[tab.index("</thead>"):])
        # keine Wortfolge in mehr als drei Textzellen; Charakternamen sind Werte (Filter), keine wiederholte Beschriftung
        text = [t for k, klasse, t in zellen(h) if not klasse and k != "Charakter"]
        self.assertEqual(wiederholte_wortfolgen(text), {}, "Wortfolge in mehr als drei Zellen")


class MitDaten(Grundlage):
    def setUp(self):
        super().setUp()
        (self.ordner / "versorgung.toml").write_text(KATALOG, encoding="utf8")
        voll = [(TRANK, 15, "tasche", 0), (ERZ, 20, "tasche", 0), (STOFF, 5, "tasche", 0), (RING, 1, "tasche", 0), (DRAHT, 4, "bank", 0)]
        self.aufnahme(J - 20 * TAG, voll)
        self.aufnahme(J - 2 * TAG, voll + [(FISCH, 3, "bank", 0), (BOESE, 1, "post", 0), (VERSTEIGERT, 2, "auktion", 0), (GEBUNDEN, 1, "tasche", 1)])
        self.aufnahme(J - 2 * TAG, [(STOFF, 3, "bank", 0)], charakter=LIEF)
        self.aufnahme(J - 2 * TAG, [(FISCH, 1, "tasche", 0)], charakter=BOES)
        self.buchung("verkauf", ERZ, 20, 400, J - 10 * TAG)
        for t in (9, 8, 7):
            self.ende(ERZ, 20, J - t * TAG)
        self.buchung("kauf", ERZ, 40, 300, J - 11 * TAG)
        self.buchung("verkauf", FISCH, 1, 500, J - 2 * TAG)
        with self.con:
            self.con.execute("INSERT INTO markierung (item, zustand, zeit) VALUES (?, 'behalten', ?)", ("i:%d" % RING, J))
            self.con.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES ('tsm',?,?,1234500,?)", (ROB, J, J))
        r = raidkorb.lege_an(self.con, "MC", "", J)
        raidkorb.setze_zeile(self.con, r, "i:%d" % DRAHT, 3, jetzt=J)

    # ---- jeder Reiter ----

    def test_jeder_reiter_rendert_und_unbekannt_ist_bestand(self):
        for r, titel in lagerseiten.REITER:
            h = self.seite(r)
            self.assertIn("<a class='an' href='%s' aria-current='page'>%s</a>" % (lagerseiten._href(r, {}).replace("&", "&amp;"), titel), h)
        self.assertEqual(self.seite("quatsch"), self.seite("bestand"))
        self.assertEqual(self.seite("", {"r": "lange"}), self.seite("lange"))

    def test_eine_tabellenform_vorn_gleich(self):
        for r, _ in lagerseiten.REITER:
            kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", self.seite(r))
            self.assertEqual(kopf[:4], ["Item", "Menge", "Charakter", "Ort"], r)
        self.assertEqual(re.findall(r"<th scope='col'[^>]*>([^<]+)", self.seite("bestand"))[4:],
                         ["frei", "reserviert", "Wert", "liegt seit", "Empfehlung"])

    # ---- Bestand ----

    def test_charakter_und_ort_als_spalten(self):
        h = self.seite("bestand")
        z = {x["Item"]: x for x in self._zeilen(h)}
        stoff = z["Staubiger Stoff"]
        self.assertEqual((stoff["Menge"], stoff["Charakter"], stoff["Ort"]), ("8", "2 Charaktere", "Taschen, Bank"))
        self.assertEqual((z["Altes Erz"]["Charakter"], z["Altes Erz"]["Ort"]), ("Tom Eiche", "Taschen"))
        self.assertIn("Lager Dienst, Bank 3 · Tom Eiche, Taschen 5", h)                       # die Orte unter ▸
        self.assertNotIn("Tom Eiche: ", sichtbar(h))                                             # kein "Tom Eiche: Bank 20" mehr in der Zeile
        self.assertEqual(z["Versteigertes Kraut"]["Ort"], "Auktion")
        self.assertNotIn("Seelengebundener Helm", h)                                             # ohne Filter nur Handelbares

    def _zeilen(self, h):
        """Je Tabellenzeile ein dict Spaltentitel -> Text."""
        aus = []
        for titel, _, text in zellen(h):
            if titel == "Item":
                aus.append({})
            aus[-1][titel] = text
        return aus

    def test_filter_ueber_die_adresse(self):
        namen = lambda h: [x["Item"] for x in self._zeilen(h)]
        self.assertEqual(sorted(namen(self.seite("bestand", {"c": LIEF}))), ["Staubiger Stoff"])
        h = self.seite("bestand", {"c": LIEF})
        self.assertEqual(spalte(h, "dort"), ["3"])                                               # die Menge an diesem Ort
        self.assertEqual(namen(self.seite("bestand", {"o": "auktion"})), ["Versteigertes Kraut"])
        self.assertEqual(sorted(namen(self.seite("bestand", {"o": "bank"}))), ["Frischer Fisch", "Kurzer Draht", "Staubiger Stoff"])
        self.assertEqual(namen(self.seite("bestand", {"h": "nein"})), ["Seelengebundener Helm"])
        self.assertEqual(sorted(namen(self.seite("bestand", {"res": "ja"}))), ["Kurzer Draht", "Lieblingsring", "Testtrank"])
        self.assertEqual(sorted(namen(self.seite("bestand", {"z": "eigen"}))), ["Kurzer Draht", "Lieblingsring", "Testtrank"])
        self.assertIn("Altes Erz", namen(self.seite("bestand", {"z": "handel"})))                # schon am AH verkauft
        self.assertEqual(sorted(namen(self.seite("bestand", {"k": "4"}))), ["Lieblingsring"])
        self.assertIn("Kategorie", self.seite("bestand"))
        # unbekannte Werte werden ignoriert, nichts bricht
        self.assertEqual(self.seite("bestand", {"c": "<x>", "o": "keller", "k": "abc", "h": "?", "e": "x"}), self.seite("bestand"))
        # Filterlinks behalten Reiter und die anderen Filter
        h = self.seite("lange", {"o": "bank"})
        self.assertIn("href='/lager?r=lange&amp;o=bank&amp;u=liegt'", h)
        self.assertIn("href='/lager?r=reserviert&amp;o=bank'", h)                                # Reiterwechsel behaelt Ort

    def test_empfehlung_ein_wort_grund_dahinter(self):
        h = self.seite("bestand")
        self.assertEqual(set(spalte(h, "Empfehlung")) - {"–"}, {"kein Preis keine Daten"})       # ohne Preisdatei: kein Preis, Beleg sichtbar
        self.assertIn("Kein Preis oder keine Verkaufszahlen in der Preisdatei. Selbst am AH prüfen.", h)   # der Grund: Kurzinfo und ▸
        self.assertNotIn("Selbst am AH prüfen", sichtbar(h))
        self.assertEqual([x["Empfehlung"] for x in self._zeilen(h) if x["Item"] == "Lieblingsring"], ["–"])   # ganz zurueckgehalten: keine Verkaufschance

    def test_kennzahlen(self):
        h = self.seite("bestand")
        kacheln = re.findall(r"<div class='kachel[^']*'><b>([^<]+)</b><span>([^<]+)</span>", h)
        self.assertEqual([k for k, _ in kacheln], ["Lagerwert", "davon frei", "reserviert", "Fürs AH", "Für den Händler"])
        werte = dict(kacheln)
        # Haendlerpreis 1 s je Stueck (kein Normalpreis): handelbar 15+20+8+1+4+4+1+2 = 55 Stueck
        self.assertEqual(werte["Lagerwert"], seiten.e(seiten.geld(55 * 100)))
        self.assertEqual(werte["reserviert"], seiten.e(seiten.geld((10 + 1 + 3) * 100)))

    # ---- Reserviert ----

    def test_reserviert_grund_als_wort(self):
        h = self.seite("reserviert")
        grund = {x["Item"]: x["Grund"] for x in self._zeilen(h)}
        self.assertEqual(grund, {"Testtrank": "Versorgung", "Kurzer Draht": "Raid", "Lieblingsring": "behalten"})
        z = {x["Item"]: x for x in self._zeilen(h)}
        self.assertEqual((z["Testtrank"]["frei"], z["Testtrank"]["reserviert"]), ("5", "10"))
        self.assertIn("Mindestbestand der Versorgung: 10 Stück (versorgung.toml).", h)
        self.assertIn("Offene Raidzettel: 3 Stück.", h)
        self.assertIn("Deine Festlegung „behalten“: alles bleibt im Lager.", h)
        self.assertNotIn("Mindestbestand der Versorgung", sichtbar(h))                           # die Erklaerung hinter Info
        self.assertEqual([x["Item"] for x in self._zeilen(self.seite("reserviert", {"g": "Raid"}))], ["Kurzer Draht"])

    def test_reserviert_leer(self):
        with self.con:
            self.con.execute("DELETE FROM markierung")
            self.con.execute("UPDATE liste_zeile SET geloescht=1")
        (self.ordner / "versorgung.toml").write_text("", encoding="utf8")
        self.assertIn("<p class='leer'>Nichts ist reserviert: Alles im Lager ist frei.</p>", self.seite("reserviert"))

    # ---- Liegt lange ----

    def test_liegt_lange_regel_als_spalten(self):
        h = self.seite("lange")
        kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", h)
        self.assertEqual(kopf[4:], ["Wert", "eingestellt", "verkauft", "abgelaufen", "Gebühren", "liegt seit", "Urteil", "Empfehlung"])
        z = {x["Item"]: x for x in self._zeilen(h)}
        erz = z["Altes Erz"]
        self.assertEqual((erz["eingestellt"], erz["verkauft"], erz["abgelaufen"], erz["Urteil"]), ("4", "1", "3", "Lagerhüter"))
        self.assertEqual(z["Staubiger Stoff"]["Urteil"], "Lagerhüter")
        self.assertEqual(z["Staubiger Stoff"]["liegt seit"], "≥ 20")
        self.assertEqual(z["Frischer Fisch"]["Urteil"], "läuft")
        self.assertEqual(z["Testtrank"]["Menge"], "5")                                           # teilweise reserviert: nur der freie Rest
        self.assertNotIn("Lieblingsring", z)                                                     # behalten: fehlt
        regel = "seit dem letzten eigenen Verkauf mindestens 3 Mal eingestellt und abgelaufen, oder nie eingestellt und seit mindestens 14 Tagen"
        self.assertEqual(h.count(regel), 1)                                                      # die Regel einmal, an der Kopfzeile
        self.assertNotIn(regel, sichtbar(h))
        self.assertIn("Liegt seit mindestens 20 Tagen im Lager und war nie eingestellt.", h)    # der Satz je Zeile: hinter Info
        self.assertNotIn("nie eingestellt", sichtbar(h).lower())
        self.assertEqual([x["Item"] for x in self._zeilen(self.seite("lange", {"u": "läuft"}))], ["Frischer Fisch"])

    # ---- Gebundenes Kapital ----

    def test_kapital_ohne_satz_je_zeile(self):
        d = lagerseiten.daten(self.con, self.k, JETZT)
        self.assertEqual([x["item"] for x in d["kapital"]], ["i:%d" % ERZ])
        basis = dict(d["kapital"][0])
        d["kapital"] = [dict(basis, item="i:%d" % n, name=NAMEN[n], aktion=a, text=t, einstand=10000, wert=w, differenz=w - 10000, tage=tg)
                        for n, a, t, w, tg in ((ERZ, "unter_einstand", "Zum heutigen Preis läge der Verkauf unter dem Einstand.", 8000, 3),
                                               (STOFF, "unter_einstand", "Zum heutigen Preis läge der Verkauf unter dem Einstand.", 7000, 4),
                                               (FISCH, "unter_einstand", "Zum heutigen Preis läge der Verkauf unter dem Einstand.", 6000, 5),
                                               (DRAHT, "unter_einstand", "Zum heutigen Preis läge der Verkauf unter dem Einstand.", 5000, 6),
                                               (TRANK, "mit_gewinn", "Zum heutigen Preis deckt der Verkauf Einstand, Provision und erwartete Gebühren mit mindestens 5 % Abstand.", 20000, 1),
                                               (RING, "raus", "Seit über 10 Tagen im Bestand und unter Einstand.", 1000, 12))]
        h = lagerseiten.seite_lager(self.con, self.k, JETZT, TOKEN, "kapital", {}, daten_=d)
        self.pruefe(h)
        z = {x["Item"]: x for x in self._zeilen(h)}
        self.assertEqual(z["Altes Erz"]["Urteil"], "unter Einstand")
        self.assertEqual(z["Altes Erz"]["Differenz"], seiten.geld(-2000))
        self.assertEqual(z["Testtrank"]["Urteil"], "über Einstand +5 %")          # Schaetzung zum heutigen Preis, kein Gewinn (F5)
        self.assertEqual(z["Lieblingsring"]["Urteil"], "alt, unter Einstand")
        self.assertNotIn("Zum heutigen Preis", sichtbar(h))
        self.assertIn("Zum heutigen Preis läge der Verkauf unter dem Einstand.", h)
        self.assertEqual(re.findall(r"<th scope='col'[^>]*>([^<]+)", h)[4:], ["Einstand", "Wert heute", "Differenz", "Urteil", "Tage"])
        self.assertIn("Einstand 6g 00s", h)                                                      # Summe im Kopf

    # ---- nichts geht verloren ----

    def test_alte_angaben_bleiben_erreichbar(self):
        d = lagerseiten.daten(self.con, self.k, JETZT)
        # die Fixtur hat keine Preisdatei: einen Posten und eine Position so rechnen lassen, als gaebe es Preise
        erz = next(x for x in d["bestand"] if x["name"] == "Altes Erz")
        erz["aktion"] = "ah"
        erz["p"] = dict(erz["p"], aktion="ah", regel=7, preis=1761, einstell_menge=5, laufzeit=8, netto=17970, netto_spanne=(16100, 17970, 19300),
                        vq=0.74, vpt=1699.1, n=144, H=100, haendler=2000, text="Ein Kupfer unter dem Mindestpreis der Preisdatei.")
        d["kapital"][0].update(preis=450, brutto=9000, deckung=8000, deckung_quote=1.125, wert=8500, differenz=2500)
        alles = "".join(lagerseiten.seite_lager(self.con, self.k, JETZT, TOKEN, r, {}, daten_=d) for r, _ in lagerseiten.REITER)
        for w in (
                # Mein Zeug
                "Je Posten gilt die erste zutreffende Regel", "Quote · je Tag · Auktionen", "Beim Händler", "Regel 7", "5 × 17s 61c, 8 h",
                "Erwartet am AH, ganzer Posten", "Spanne 1g 61s bis 1g 93s", "74 % · 1699,1 · 144", "Am AH einstellen",
                "Deine Festlegung:", "regionale Mittel je Auktionshaus (TSM)", "Kein Preis, selbst prüfen", "laufende Auktionen",
                # Lagerhueter
                "Lagerliste sagt", "Bezahlt", "Gebühren verloren", "Die Gebühren sind geschätzt mit 24 Stunden Laufzeit, weil TSM sie nicht bucht",
                "Seit dem letzten Verkauf 3 Mal eingestellt und abgelaufen.", "lag schon in der ersten Aufnahme",
                # Positionen
                "Für den Handel gekauft: nichts", "Ob ein Kauf für den Handel oder für dich selbst war, weiß das Programm nicht", "„alt“ ab 10 Tagen",
                "Einstand je Stück", "Preis heute je Stück", "Freies Gold: 123g 45s", "gelten die jüngsten Einkäufe als die verbliebenen",
                "Kein Preis in der Preisdatei."):
            self.assertTrue(w in alles, w)
        # die Kacheln der alten Lagerhueter-Seite (Zahl je Urteil) stehen an den Filtern; der Wert je Urteil im Kopf, wenn der Filter an ist
        n = collections.Counter(x["urteil"] for x in lagerhueter.liste(self.con, self.k, JETZT))
        for u in lagerhueter.URTEILE:
            self.assertIn(">%s %d</a>" % (u, n[u]), alles)
        # die Gruppen der alten Seite Mein Zeug (Zahl je Empfehlung) ebenso
        self.assertIn(">kein Preis %d</a>" % sum(1 for x in d["bestand"] if x["aktion"] == "pruefen"), alles)
        self.assertIn(">Einstellen 1</a>", alles)

    # ---- Formular, Maskieren ----

    def test_formular_festlegung(self):
        h = self.seite("bestand")
        formulare = re.findall(r"<form method='post' action='/markierung'>.*?</form>", h, flags=re.S)
        self.assertEqual(len(formulare), 7)                                                      # je handelbarem Posten im Lager (nicht in Auktion, nicht gebunden)
        f = formulare[0]
        self.assertIn("<input type='hidden' name='token' value='tok&lt;&#x27;&gt;'>", f)
        self.assertRegex(f, r"<input type='hidden' name='item' value='i:\d+'>")
        for w in ("verkaufen", "behalten", "reserviert"):
            self.assertIn("<button name='zustand' value='%s'>" % w, f)
        self.assertIn("name='menge'", f)
        self.assertIn("action='/markierung'", self.seite("reserviert"))
        self.assertNotIn("<form", self.seite("bestand", token=None))

    def test_maskiert(self):
        h = "".join(self.seite(r) for r, _ in lagerseiten.REITER) + self.seite("bestand", {"c": BOES})
        for roh in ("<b>Böse</b>", "<i>Böse</i>"):
            self.assertNotIn(roh, h)
        self.assertIn("&lt;b&gt;Böse&lt;/b&gt; Ware", h)
        self.assertIn("&lt;i&gt;Böse&lt;/i&gt;", h)

    # ---- Zahlen statt Saetze in den Rechenmodulen ----

    def test_neue_zahlenfelder(self):
        je = {x["name"]: x for x in lagerhueter.liste(self.con, self.k, JETZT)}
        self.assertEqual((je["Altes Erz"]["regel"], je["Altes Erz"]["tage_seit_verkauf"]), ("abgelaufen_nach_verkauf", 10))
        self.assertEqual((je["Staubiger Stoff"]["regel"], je["Staubiger Stoff"]["tage_seit_verkauf"]), ("nie_eingestellt_lange", None))
        self.assertEqual(je["Frischer Fisch"]["regel"], "verkauf_kuerzlich")
        self.assertTrue(all(x["regel"] in lagerhueter.REGELN for x in je.values()))
        pos = positionen.liste(self.con, self.k, JETZT)
        self.assertEqual((pos[0]["einstand_stueck"], pos[0]["differenz"], pos[0]["deckung_quote"]), (300, None, None))   # ohne Preis keine Differenz


class Leer(Grundlage):
    def test_leere_datenbank(self):
        for r, _ in lagerseiten.REITER:
            h = self.seite(r)
            self.assertIn("<p class='leer'>", h)
            self.assertNotIn("<div class='kachel", h)
            self.assertNotIn("Datenlage unvollständig", h)
        self.assertIn("Im Lager liegt nichts, oder es gibt noch keine Bestandsaufnahme (eigene Erfassung oder Syndicator).", self.seite("bestand"))
        self.assertIn("Keine offenen Einkäufe im Lager.", self.seite("kapital"))


if __name__ == "__main__":
    unittest.main()
