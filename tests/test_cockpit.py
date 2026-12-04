"""Startseite als Dashboard (UX2; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitt 4.1; vorher Cockpit C4): Kennzahlen, "Heute handeln"
aus der Liste der Engine, Woche, Versorgung, Markt-Radar, Gold, Leiste; jeder Teil faellt einzeln aus; messbare Regeln (Textbloecke,
Wiederholungen, Zeilen, Kacheln, Betraege nur ueber geld). Historie der gemeinsamen Empfehlungen: Festhalten, keine doppelten Zeilen,
Ausgang, Umbau alter Datenbanken. Regel "Verarbeiten vor Rohverkauf" in der Engine."""

import collections
import datetime
import html as htmlm
import json
import re
import sqlite3
import time
import unittest
from unittest import mock

from handel import konfig as konfigm
from handel.auswertung import beschaffung, besuch, empfehlungen as em, historie, lager, tagesabschluss, verbrauch, versorgung, wochenplan
from handel.daten import db as dbm
from handel.fenster import analyseseiten, karten, seiten
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_vorratskauf import KATALOG

T = hilfe.DL_2 + 300            # 29.11.2026, 06:26 Ortszeit
G = 10000
# Katalog wie beim Einkaufszettel, dazu ein Raidverbrauch, damit die Kachel "Raid" etwas zu sagen hat (7 im Lager, 2 je Abend)
KATALOG_RAID = KATALOG.replace('name = "Greater Stoneshield Potion"\n', 'name = "Greater Stoneshield Potion"\nverbrauch = {raid = 2}\n', 1)
AUF, ZU = "‹", "›"    # Marken um jeden Betrag aus geld (Test "Betraege nur ueber geld")
BETRAG = re.compile(r"\d[\d.,]*\s?(?:g|s|c)\b")        # neue ("12g 05s") und alte ("12,05 g") Schreibweise
GELD = r"\d[\d.]*[gsc](?: \d\d[sc])*"                  # ein Betrag nach der Geldregel
INFO = r"<span class='info' [^>]*><span aria-hidden='true'>i</span><span class='info-text'[^>]*>.*?</span></span>"   # Kurzinfo samt Zeichen


def rec(aktion, item, name, rang=em.REST, quelle="versorgung", zweck="versorgung", grund="Ein Satz.", **kw):
    return em.neu(aktion, item, name, T, quelle, zweck, grund, rang=rang, **kw)


def daten(roh, fehler=(), versorgung_=0, handel_=0):
    """Hand gemachte Liste der Engine im Format von empfehlungen.liste."""
    liste = [dict(em._sauber(r), rang=i) for i, r in enumerate(roh, 1)]
    return dict(fehler=list(fehler), empfehlungen=liste, verdraengt=[], erzeugt=T,
                toepfe=dict(versorgung=dict(einsatz=versorgung_), handel=dict(einsatz=handel_, grenze=300 * G)))


def alle_gruppen():
    return [rec("kaufen", "i:13510", "Flask of the Titans", rang=em.FRIST, topf="versorgung", menge=4, zielbestand=4, bestand=0, grenze=25 * G, einsatz=100 * G,
                frist="2026-12-07", beleg="gemessen", grund="Der Grund steht hier.", warum=["Bestand 0 · Mindest 4.", "Regel: mindest.", "dritte Zeile"]),
            rec("farmen", "i:12451", "Juju Power", rang=em.FRIST, menge=5, zielbestand=5, bestand=0),
            rec("einstellen", "i:12359", "Thorium Bar", rang=em.VERKAUF, quelle="besuch", zweck="lager", charakter="Rob", menge=20, grenze=1500, beleg="gemessen"),
            rec("haendler", "i:1", "Golem Heart", rang=em.VERKAUF, quelle="lager", zweck="lager", menge=2),
            rec("herstellen", "i:12633", "Whitesoul Helm", rang=em.HERSTELLEN, quelle="schmiede", zweck="handel", menge=1),
            rec("pruefen", "i:12655", "Enchanted Thorium Bar", rang=em.HANDEL, quelle="schmiede", zweck="handel", topf="handel", menge=4, grenze=G, einsatz=4 * G),
            rec("behalten", "i:12404", "Dense Sharpening Stone", rang=em.REST + 40, menge=12)]


# ---- Hilfen fuer die messbaren Regeln ----

def _ohne_verborgenes(html):
    """Die Seite ohne Skript, Stil, Kurzinfos und Aufklappzeilen: was man sieht, ohne etwas zu oeffnen."""
    s = html[html.index("<body"):]
    s = re.sub(r"<(script|style|title)\b.*?</\1>", "", s, flags=re.S)
    s = re.sub(INFO, "", s, flags=re.S)
    s = re.sub(r"<tr class='detail'>.*?</tr>", "", s, flags=re.S)
    return re.sub(r"<details class='detail'.*?</details>", "", s, flags=re.S)


def textbloecke(html):
    """Sichtbare Textbloecke: Text zwischen Block-Elementen (Absatz, Zelle, Listenpunkt, Kachel, Ueberschrift)."""
    s = re.sub(r"<(/?)(p|div|li|td|th|h1|h2|h3|caption|section|table|tr|ul|ol|nav|footer|small|b)\b[^>]*>", "\n", _ohne_verborgenes(html))
    s = htmlm.unescape(re.sub(r"<[^>]+>", "", s))
    return [" ".join(x.split()) for x in s.split("\n") if x.strip()]


def text_zellen(html):
    """Inhalte der Textspalten aller Tabellen (td ohne Klasse), ohne Kurzinfo. Aktion, Item, Zahl, Betrag und Zustand sind
    feste Woerter oder Namen und zaehlen nicht."""
    s = re.sub(INFO, "", html, flags=re.S)
    s = re.sub(r"<tr class='detail'>.*?</tr>", "", s, flags=re.S)
    return [htmlm.unescape(re.sub(r"<[^>]+>", " ", z)) for z in re.findall(r"<td>(.*?)</td>", s, flags=re.S)]


def wiederholte_wortfolgen(zellen, hoechstens=3):
    """Wortfolgen aus zwei Woertern (je Stichwort, getrennt an · , ; : ( )), die in mehr als hoechstens Zellen stehen."""
    je = collections.Counter()
    for z in zellen:
        paare = set()
        for teil in re.split(r"[·,;:()]", z):
            w = re.findall(r"[A-Za-zÄÖÜäöüß]+", teil)
            paare |= {(a.lower(), b.lower()) for a, b in zip(w, w[1:])}
        je.update(paare)
    return {p: n for p, n in je.items() if n > hoechstens}


def handeln_tabelle(html):
    if "id='handeln'" not in html:
        return ""
    t = html[html.index("id='handeln'"):]
    return t[:t.index("</table>")]


def handlungszeilen(html):
    t = handeln_tabelle(html)
    if not t:
        return []
    return [z for z in re.findall(r"<tbody(?: class='leise')?><tr>(.*?)</tr>", t, flags=re.S)] or re.findall(r"<tr>(<td class='a'.*?)</tr>", t, flags=re.S)


def kacheln(html):
    return re.findall(r"<div class='kachel(?:\s[^']*)?'>", html)


class Grundlage(unittest.TestCase):
    """Datenbank mit Preisstand, Buchhaltung und Lager; eigener Einstellungsordner (versorgung.toml liegt daneben)."""
    katalog = True

    @classmethod
    def setUpClass(cls):
        cls.con, k, cls.ordner = hilfe.neue_db("cockpit")
        cls.k = konfigm.Konfig(k.werte, "test", cls.ordner / "einstellungen.toml", cls.ordner)
        cls.k.werte["versorgung"] = dict(konfigm.STANDARD["versorgung"], frist="2026-12-07")
        hilfe.einlesen(cls.con, cls.k, T)
        if cls.katalog:
            (cls.ordner / "versorgung.toml").write_text(KATALOG_RAID, encoding="utf8")

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def seite(self, d=None, jetzt=T):
        html = karten.seite_jetzt(self.con, self.k, jetzt, "tok", daten=d)
        pruefe_seite(self, html)
        return html


def pruefe_seite(test, html):
    """Was fuer jede Startseite gilt: Rahmen, keine fremden Adressen, ohne Skript lesbar, nur Anzeige, und die messbaren Regeln."""
    test.assertIn("<title>Übersicht</title>", html)
    test.assertNotIn("Traceback", html)
    test.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
    ohne = seiten.ohne_skript(html)
    test.assertNotIn("<script", ohne)
    test.assertNotRegex(ohne, r"\son\w+=|javascript:")
    # nur Anzeige; einzige Eingabe ist das Markt-Radar (S17): ausblenden, nicht mehr beobachten, zurueckholen (Formulare an /radar)
    test.assertEqual(html.count("<form"), html.count("<form method='post' action='/radar'>"))
    test.assertEqual(html.count("<button"), html.count("<button name='was' value='"))
    test.assertNotIn(" style=", html)
    lang = [b for b in textbloecke(html) if len(b) > 120]
    test.assertEqual(lang, [], "Textblock ueber 120 Zeichen")
    test.assertEqual(wiederholte_wortfolgen(text_zellen(html)), {}, "Wortfolge in mehr als drei Zellen")
    test.assertLessEqual(len(handlungszeilen(html)), karten.HOECHSTENS_ZEILEN)
    test.assertLessEqual(len(kacheln(html)), 6)                                   # fuenf Kacheln (UX2) plus Lagerwert (S7, Robs Wunsch 03.12.2026)


class Seite(Grundlage):
    def test_heute_handeln_eine_tabelle(self):
        html = self.seite(daten(alle_gruppen(), versorgung_=12 * G, handel_=3 * G))
        self.assertEqual(html.count("id='handeln'"), 1)
        zeilen = handlungszeilen(html)
        self.assertEqual([re.search(r"<td class='a'>([^<]+)", z).group(1) for z in zeilen],
                         ["Kaufen", "Farmen", "Einstellen", "Zum Händler", "Herstellen"])               # Prüfen ist die vierte Gruppe, Behalten keine Handlung
        kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", html[html.index("id='handeln'"):])[:6]
        self.assertEqual(kopf, ["Aktion", "Item", "Menge", "Grenze", "Zweck", "Zustand"])
        self.assertIn("<a class='weiter' href='/empfehlungen'>Alle 7 Aktionen →</a>", html)
        self.assertIn("Gold dafür: Versorgung 12g 00s eingeplant", html)
        self.assertIn("Handel 3g 00s von 300g 00s", html)
        flask = zeilen[0]
        self.assertIn("<td class='z' data-s='4'>4</td>", flask)
        self.assertIn("≤ 25g 00s", flask)
        self.assertIn("<span class='beleg'>gemessen</span>", flask)
        self.assertIn("Versorgung<span class='info'", flask)                                          # kurz, der Grund am Info-Zeichen
        self.assertIn("Der Grund steht hier.", flask)
        teil = html[html.index("id='handeln'"):]
        detail = teil[teil.index("<tr class='detail'>"):teil.index("</tr>", teil.index("<tr class='detail'>"))]
        for w in ("Bestand 0 · Mindest 4.", "Regel: mindest.", "dritte Zeile", "Zielbestand", "Höchsteinsatz", "100g 00s", "Frist", "7.12."):
            self.assertIn(w, detail)                                                                      # nichts geht verloren: alles unter ▸
        self.assertIn("Frist Versorgung 7.12.", teil[:teil.index("</caption>")])                     # die Frist einmal im Kopf
        self.assertIn("≥ 15s", html)                                                                  # Einstellen: Mindestpreis
        self.assertIn("<dt>Charakter</dt><dd>Rob</dd>", html)
        self.assertIn("class='q", flask)
        self.assertIn("class='icon", flask)

    def test_pruefen_erscheint_wenn_es_zu_den_drei_gehoert(self):
        html = self.seite(daten([r for r in alle_gruppen() if r["aktion"] in ("pruefen", "herstellen")]))
        self.assertEqual([re.search(r"<td class='a'>([^<]+)", z).group(1) for z in handlungszeilen(html)], ["Herstellen", "Nachsehen"])

    def test_hoechstens_acht_zeilen(self):
        roh = [rec("kaufen", "i:%d" % (100 + i), "Posten %d" % i, rang=em.AUFFUELLEN, topf="versorgung", menge=1, grenze=G, einsatz=G) for i in range(12)]
        html = self.seite(daten(roh))
        self.assertEqual(len(handlungszeilen(html)), karten.HOECHSTENS_ZEILEN)
        self.assertIn("Alle 12 Aktionen", html)
        html = self.seite(daten(roh + alle_gruppen()[2:5]))
        z = handlungszeilen(html)
        self.assertEqual(len(z), 8)                                                                       # reihum je Gruppe eine Zeile
        self.assertEqual([sum(">Posten " in x for x in z), sum("Thorium Bar" in x or "Golem Heart" in x for x in z), sum("Whitesoul Helm" in x for x in z)], [5, 2, 1])

    def test_veraltete_und_erledigte_zeilen_grau_und_unten(self):
        alt = rec("einstellen", "i:12359", "Thorium Bar", rang=em.VERKAUF, quelle="besuch", zweck="lager", menge=20, grenze=1500, gueltig_bis=T - 60)
        frisch = rec("haendler", "i:1", "Golem Heart", rang=em.VERKAUF, quelle="lager", zweck="lager", menge=2, gueltig_bis=T + 3600)
        html = self.seite(daten([alt, frisch]))
        z = re.findall(r"<tbody( class='leise')?><tr>(.*?)</tr>", handeln_tabelle(html), flags=re.S)
        self.assertEqual([(grau, "Thorium Bar" in x) for grau, x in z], [("", False), (" class='leise'", True)])
        self.assertIn("<span class='beleg warn'>veraltet</span>", z[1][1])
        self.assertEqual(html.count(">veraltet<"), 1)
        with mock.patch.object(em, "ausgang", side_effect=lambda con, k, j, r: "erledigt" if r["item"] == "i:1" else "offen"):
            html = self.seite(daten([frisch, rec("einstellen", "i:5", "Neu", rang=em.VERKAUF, quelle="besuch", zweck="lager", menge=1, grenze=100)]))
        z = re.findall(r"<tbody( class='leise')?><tr>(.*?)</tr>", handeln_tabelle(html), flags=re.S)
        self.assertEqual([(grau, "Golem Heart" in x) for grau, x in z], [("", False), (" class='leise'", True)])
        self.assertIn("✓ erledigt", z[1][1])

    def test_nichts_zu_tun_ist_ein_satz(self):
        for roh in ([], [rec("behalten", "i:12404", "Dense Sharpening Stone", menge=12)]):
            html = self.seite(daten(roh))
            self.assertIn("<p class='leer'>Nichts zu tun. Weiterspielen.</p>", html)
            self.assertEqual(handlungszeilen(html), [])

    def test_maskiert(self):
        r = rec("kaufen", "i:5", "<b>Flask & Co</b>", topf="versorgung", menge=1, grenze=G, einsatz=G, charakter="<i>Rob</i>", grund="<script>x</script>",
                warum=["<img src=x>"], beleg="<u>gemessen</u>", frist="<b>", kurz="<em>kurz</em>")
        html = self.seite(daten([r], fehler=["Quelle <X> ausgefallen"]))
        for roh in ("<b>Flask", "<i>Rob", "<script>x", "<img src=x>", "<u>gemessen", "Quelle <X>", "<em>kurz"):
            self.assertNotIn(roh, html)
        self.assertIn("&lt;b&gt;Flask &amp; Co&lt;/b&gt;", html)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;", html)
        self.assertIn("Quelle &lt;X&gt; ausgefallen", html)                                            # Hinweise der Engine: Kurzinfo "Datenlage unvollständig"
        self.assertIn("<span class='info-wort'>Datenlage unvollständig</span>", html)

    def test_kacheln_ohne_saetze(self):
        html = self.seite(daten([], handel_=46 * G))
        k = html[html.index("<div class='kacheln'>"):html.index("<div class='dash'>")]
        self.assertEqual(len(kacheln(k)), 5)                                                             # S20: ohne "Handelsgold frei"
        self.assertIn("<b>Gold, alle Charaktere</b>", k)
        self.assertRegex(k, r"<small>heute ([+-]%s|unverändert)</small>" % GELD)
        self.assertNotIn("Handelsgold", k)
        self.assertRegex(k, r"<b>Lagerwert</b><span>%s</span><small>davon frei %s</small>" % (GELD, GELD))       # S7, ohne gestern: nur frei
        self.assertIn("<b>Posten gedeckt</b><span>2 von 5</span>", k)                                       # Plan 12, Punkt 3: keine Prozentzahl
        self.assertIn("<small>Rest 1g 25s, 1 ohne Preis</small>", k)
        self.assertNotIn("%", k)
        self.assertIn("<b>Raid</b><span>reicht für 3,5 Abende</span><small>knapp: Greater Stoneshield Potion</small>", k)
        self.assertIn("<b>Nächster Termin</b><span>in 8 Tagen</span><small>Mindestbestand bis 7.12.</small>", k)
        for text in re.findall(r"<(?:span|small)>([^<]*)</", k):
            self.assertNotRegex(text, r"[a-zäöüß]\.\s*$")                                              # keine Saetze
        self.assertNotIn("Eine Stunde deiner Zeit", html)                                               # die Stunde steht in der Leiste
        with mock.patch.object(beschaffung, "gold_je_stunde", return_value=dict(wert=12 * G, runden=4, quelle="x")):
            html = self.seite(daten([]))
        self.assertIn("<a href='/aktivitaeten'>Deine Stunde</a> <b>12g 00s</b>", html)
        self.assertIn("Gemessen an 4 eigenen Runden.", html)

    def test_naechster_termin_vermutet(self):
        plan = [dict(tag="2026-11-%02d" % (29 + i) if i < 2 else "2026-12-%02d" % (i - 1), wochentag="", eintraege=[]) for i in range(7)]
        plan[2]["eintraege"] = [dict(art="raidabend", titel="Erster Raidabend", text="", sicherheit="Vermutung", quelle="Termine")]
        with mock.patch.object(wochenplan, "plan", return_value=plan):
            html = self.seite(daten([]))
        self.assertIn("<b>Nächster Termin</b><span>in 2 Tagen</span><small>Erster Raidabend · vermutet</small>", html)

    def test_woche(self):
        html = self.seite(daten([]))
        self.assertIn("<h2>Diese Woche <a class='weiter' href='/woche'>Woche →</a></h2>", html)
        self.assertIn("<p class='leer'>Diese Woche steht nichts fest.</p>", html)                       # Frist in 8 Tagen: ausserhalb
        plan = [dict(tag="2026-11-29", wochentag="Sonntag", eintraege=[dict(art="muster", titel="Muster %d mit einem recht langen Titel" % i, text="Text %d" % i,
                                                                           sicherheit="Vermutung", quelle="") for i in range(4)]
                     + [dict(art="termin", titel="Raidöffnung", text="", sicherheit="bestätigt", quelle="")])]
        plan += [dict(tag="2026-11-30", wochentag="Montag", eintraege=[dict(art="muster", titel="Muster X", text="", sicherheit="Vermutung", quelle="")]),
                 dict(tag="2026-12-01", wochentag="Dienstag", eintraege=[dict(art="muster", titel="Muster Y", text="", sicherheit="Vermutung", quelle="")])]
        with mock.patch.object(wochenplan, "plan", return_value=plan):
            html = self.seite(daten([]))
        w = html[html.index("<ol class='woche'>"):html.index("</ol>")]
        self.assertEqual(w.count("<li class="), 3)
        self.assertEqual(w.count("<li class='heute'>"), 1)
        heute = w.split("<li class=")[1]
        self.assertLess(heute.index("Raidöffnung"), heute.index("Muster 0"))                          # Feststehendes zuerst
        self.assertIn("<a href='/woche'>+3 weitere</a>", heute)                                        # hoechstens zwei je Tag
        self.assertIn("<span class='beleg'>vermutet</span>", heute)
        self.assertNotIn("vermutet", heute[:heute.index("Muster 0")])                                   # bestätigt: kein "vermutet"
        self.assertEqual(len(re.findall(r"Muster \w+(?: mit)?", re.sub(r"<span class='info-text'.*?</span></span>", "", w, flags=re.S))), 2)   # Muster hoechstens zwei
        self.assertIn("Muster 0 mit einem recht langen Titel. Text 0", w)                               # voller Titel in der Kurzinfo

    def test_taschencheck_nur_vor_dem_raid(self):
        tasche = [dict(item_id=1, name="Flask of the Titans", fehlt=2, text="Für einen Abend fehlen 2 Flask of the Titans in den Taschen.", charakter="Rob"),
                  dict(item_id=2, name="Juju Power", fehlt=0, text="Genug in den Taschen.", charakter="Rob")]
        with mock.patch.object(verbrauch, "fuer_taschen", return_value=tasche):
            self.assertNotIn("Taschencheck", self.seite(daten([])))                                      # Frist in 8 Tagen
            html = self.seite(daten([]), jetzt=T + 6 * 86400)                                             # 5.12.: Frist am 7.12. ist zwei Tage weg
        self.assertIn("Taschencheck Rob: 1 Posten fehlt für einen Abend", html)
        self.assertIn("fehlen 2 Flask of the Titans", html)
        self.assertNotIn("Genug in den Taschen", html)
        self.assertIn("<a class='weiter' href='/verbrauch'>Verbrauch →</a>", html)

    def test_versorgung_balken_und_knappste_drei(self):
        html = self.seite(daten([]))
        v = html[html.index("<h2>Versorgung"):]
        v = v[:v.index("</section>")]
        self.assertIn("<a class='weiter' href='/versorgung'>", v)
        self.assertEqual(v.count("<svg"), 1)                                                            # ein Profil, ein Balken
        self.assertIn("reicht für 3,5 Abende", v)
        self.assertIn("Unter Mindestbestand: 3 von 5 Posten", v)
        z = re.findall(r"<tr><td class='i'>(.*?)</tr>", v, flags=re.S)
        self.assertEqual(len(z), 3)
        self.assertIn("Juju Power", z[0])                                                               # Bestand 0: am knappsten
        self.assertIn("<span class='beleg warn'>keine Daten</span>", z[0])                              # gebunden, kein Preis
        self.assertIn("62s 01c", v)

    def test_markt_radar_faellt_ohne_daten_weg_und_zeigt_sonst_fuenf(self):
        html = self.seite(daten([]))
        self.assertNotIn("Markt-Radar", html)
        radar = [dict(schluessel="i:%d" % i, name="Item %d" % i, qualitaet=1, aenderung=(-1) ** i * 0.1 * i, wort="Eigenbedarf", kauf=True, rang=2) for i in range(1, 6)]
        with mock.patch.object(karten, "_radar", return_value=radar):
            html = self.seite(daten([]))
        r = html[html.index("<h2>Markt-Radar"):]
        r = r[:r.index("</section>")]
        self.assertEqual(len(re.findall(r"<tr><td class='i'>", r)), 5)
        self.assertIn("Mindestpreis heute gegen vor 7 Tagen", r)                                        # der Vergleich einmal im Kopf
        self.assertIn("<span class='t-gruen'>−10 %</span>", r)                                          # faellt, was man kauft: gut
        self.assertIn("<span class='t-rot'>+20 %</span>", r)

    def test_gold_diagramm_nur_ab_zwei_tagen(self):
        html = self.seite(daten([]))
        self.assertIn("<h2>Gold, 7 Tage", html)
        self.assertRegex(html, r"<div class='goldbild'><p class='legende'>.*?</p><svg")                  # S7: Legende mit Endwerten, dann der Graph
        with mock.patch.object(karten, "_gold_tage", return_value=([(T, 100 * G, datetime.date(2026, 11, 29))], 1)):
            self.assertNotIn("Gold, 7 Tage", self.seite(daten([])))

    def test_leiste_statt_lager_auf_einen_blick(self):
        html = self.seite(daten([]))
        self.assertNotIn("Dein Lager auf einen Blick", html)
        leiste = html[html.index("<ul class='leiste'>"):]
        leiste = leiste[:leiste.index("</ul>")]
        for teil in ("<a href='/besuch'>Besuch am AH</a> <b>+", "<a href='/zeug'>Fürs AH im Lager</a>", "<a href='/zeug'>Für den Händler</a>",
                     "<a href='/status'>Stand</a> Preise ", "Lager ", "Buchhaltung ", "class='punkt "):
            self.assertIn(teil, leiste)
        self.assertIn("bei /reload", leiste)

    def test_betraege_nur_ueber_geld(self):
        echt = seiten.geld

        def markiert(k, art="regel"):
            return AUF + echt(k, art) + ZU
        radar = [dict(schluessel="i:1", name="Item", qualitaet=1, aenderung=0.2, wort="Einkauf", kauf=True, rang=0)]
        with mock.patch.object(seiten, "geld", markiert), mock.patch.object(karten, "geld", markiert), mock.patch.object(karten, "_radar", return_value=radar), \
                mock.patch.object(beschaffung, "gold_je_stunde", return_value=dict(wert=12 * G, runden=4, quelle="x")):
            for d in (daten(alle_gruppen(), versorgung_=12 * G, handel_=3 * G), None):
                html = karten.seite_jetzt(self.con, self.k, T, "tok", daten=d)
                sichtbar = " ".join(textbloecke(html))
                self.assertIn(AUF, sichtbar)
                rest = re.sub("%s.*?%s" % (AUF, ZU), "", sichtbar)
                self.assertEqual(BETRAG.findall(rest), [])

    def test_ohne_skript_vollstaendig(self):
        html = self.seite(daten(alle_gruppen()))
        ohne = seiten.ohne_skript(html)
        self.assertEqual(html.count("<script"), 1)
        for teil in ("Der Grund steht hier.", "dritte Zeile", "<details>", "Alle 7 Aktionen"):
            self.assertIn(teil, ohne)

    def test_echte_engine(self):
        html = self.seite()
        self.assertTrue(handlungszeilen(html))
        self.assertIn("Gold dafür: Versorgung", html)
        self.assertIn("<span class='beleg", html)

    def test_jeder_teil_faellt_einzeln_aus(self):
        kaputt = mock.Mock(side_effect=RuntimeError("kaputt"))
        bald = T + 6 * 86400
        tasche = [dict(item_id=1, name="Flask", fehlt=1, text="Es fehlt 1 Flask.", charakter="Rob")]
        faelle = [(tagesabschluss, "_gold", "Gold", "<b>Gold, alle Charaktere</b>", T),
                  (versorgung, "stand", "Versorgung", "<b>Posten gedeckt</b>", T),
                  (beschaffung, "gold_je_stunde", "Stunde", None, T),
                  (em, "liste", "Empfehlungen", "id='handeln'", T),
                  (wochenplan, "plan", "Woche", "<h2>Diese Woche", T),
                  (verbrauch, "fuer_taschen", "Taschencheck", "Taschencheck", bald),
                  (besuch, "bewerte", "Besuch", "<a href='/besuch'>", T),
                  (karten, "_radar", "Markt-Radar", None, T),
                  (karten, "_gold_tage", "Gold", "<h2>Gold, 7 Tage", T),
                  (lager, "lagerliste", "Lager", "<a href='/zeug'>", T)]
        for modul, name, teil, zeichen, jetzt in faelle:
            with self.subTest(teil=teil), mock.patch.object(verbrauch, "fuer_taschen", return_value=tasche):
                if zeichen:
                    self.assertIn(zeichen, karten.seite_jetzt(self.con, self.k, jetzt, "tok"))                       # vorher da
                with mock.patch.object(modul, name, kaputt), mock.patch.object(karten.protokoll, "fehler") as log:
                    html = self.seite(jetzt=jetzt)
                if zeichen:
                    self.assertNotIn(zeichen, html)
                self.assertIn("Jetzt: Teil '%s' nicht gebaut" % teil, [c.args[0] for c in log.call_args_list])
                self.assertIn("<h2>Diese Woche" if teil != "Woche" else "id='handeln'", html)               # der Rest steht noch da
        with mock.patch.object(lager, "lagerliste", kaputt):
            self.assertIn("<b>Keine Daten.</b>", self.seite())


class Radar(unittest.TestCase):
    """Markt-Radar aus oeff_preis: nur Items, die Rob betreffen, Median der letzten 24 Stunden gegen dieselben vor 7 Tagen."""

    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("cockpit_radar")
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        (self.ordner / "versorgung.toml").write_text(KATALOG, encoding="utf8")
        hilfe.einlesen(self.con, self.k, T)                 # Stammdaten: Item-Nummern
        q = self.k["quellen"]
        with self.con:
            mid = self.con.execute("INSERT INTO oeff_markt (anbieter, schluessel, kennung, name, geprueft, bekannt_seit) VALUES ('foreverah','h','%s-%d-%d','Test',1,?)"
                                   % (q["region"], q["ruleset"], q["haus"]), (T,)).lastrowid
            # 13455 Greater Stoneshield (Katalog): +30 %; 9206 Elixir (Katalog): +2 % (zu wenig); 777 (fremd): +80 %
            for nr, alt, neu in ((13455, 1000, 1300), (9206, 1000, 1020), (777, 1000, 1800)):
                for h in range(8 * 24 + 1):
                    t = T - 8 * 86400 + h * 3600
                    self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, herkunft, bekannt_seit) VALUES (?,?,'h',?,?,'historie',?)",
                                     (mid, nr, t, neu if t > T - 86400 else alt, t))

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_nur_was_rob_betrifft(self):
        stand = versorgung.stand(self.con, self.k, T)
        r = karten._radar(self.con, self.k, T, stand, [], [])
        self.assertEqual([(x["schluessel"], round(x["aenderung"], 2), x["wort"]) for x in r], [("i:13455", 0.3, "Eigenbedarf")])
        verkauf = dict(em._sauber(rec("einstellen", "i:777", "Fremd", quelle="besuch", zweck="lager", menge=1)), item_id=777)
        r = karten._radar(self.con, self.k, T, stand, [], [verkauf])
        self.assertEqual([(x["schluessel"], x["wort"], x["kauf"]) for x in r], [("i:777", "Verkauf", False), ("i:13455", "Eigenbedarf", True)])
        html = karten._block_radar(self.k, None, r)
        self.assertIn("<span class='t-gruen'>+80 %</span>", html)                                      # steigt, was man verkauft: gut
        self.assertIn("<span class='t-rot'>+30 %</span>", html)


class OhneKatalog(Grundlage):
    katalog = False

    def test_ohne_katalog(self):
        html = self.seite()
        self.assertNotIn("<b>Posten gedeckt</b>", html)
        self.assertNotIn("<b>Raid</b>", html)
        self.assertNotIn("<h2>Versorgung", html)
        self.assertIn("id='handeln'", html)
        self.assertIn("<ul class='leiste'>", html)


class FrischeDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("cockpit_leer")
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner).mit("versorgung", "vorlage", "krieger-tank")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_leer_mit_und_ohne_katalog(self):
        for katalog in (False, True):
            if katalog:
                (self.ordner / "versorgung.toml").write_text(KATALOG, encoding="utf8")
            html = karten.seite_jetzt(self.con, self.k, T, "tok")
            pruefe_seite(self, html)
            self.assertEqual(html.count("<p class='banner rot'><b>Keine Daten.</b>"), 1)
            self.assertNotIn("Besuch am AH", html)
            self.assertIn("<h2>Diese Woche", html)
            self.assertIn("Preise fehlen", html)
            self.assertEqual("<b>Posten gedeckt</b>" in html, katalog)


# ---------------------------------------------------------------------------
# Historie
# ---------------------------------------------------------------------------

class Historie(unittest.TestCase):
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("cockpit_historie")
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        self.k.werte["versorgung"] = dict(konfigm.STANDARD["versorgung"], frist="")
        hilfe.einlesen(self.con, self.k, T)
        (self.ordner / "versorgung.toml").write_text(KATALOG, encoding="utf8")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def zeilen(self):
        return [dict(z) for z in self.con.execute("SELECT * FROM empfehlung ORDER BY id")]

    def test_festhalten_ohne_doppelte_zeilen(self):
        d = em.liste(self.con, self.k, T)
        alt = historie.halte_fest(self.con, self.k, T)
        vorher = {z["kennung"] for z in self.zeilen()}
        neu = historie.halte_fest_liste(self.con, self.k, T, d)
        z = self.zeilen()
        self.assertEqual(len({x["kennung"] for x in z}), len(z))
        self.assertEqual(len(z), alt + neu)
        # Einstellen aus dem Besuch steckt in der Zeile von halte_fest (E|...), nicht in einer zweiten
        self.assertFalse([x for x in z if x["kennung"].startswith(("einstellen|", "haendler|"))])
        e = [x for x in z if x["art"] == "einstellen"]
        self.assertTrue(e)
        self.assertTrue(all(x["kennung"] in vorher for x in e))
        self.assertTrue(any(x["quelle"] == "besuch" and x["zweck"] == "lager" for x in e))
        kauf = [x for x in z if x["art"] == "kaufen"]
        self.assertTrue(kauf)
        k = kauf[0]
        self.assertEqual((k["quelle"], k["zweck"], k["topf"]), ("versorgung", "versorgung", "versorgung"))
        self.assertIsNotNone(k["grenze"])
        self.assertIsNotNone(k["einsatz"])
        self.assertIsNotNone(k["gueltig_bis"])
        self.assertIsInstance(json.loads(k["warum"]), list)
        self.assertEqual(len([x for x in z if x["kennung"] in {r["kennung"] for r in d["empfehlungen"]}]), neu)
        # spaeter am selben Tag: keine neue Zeile, "zuletzt" und "gesehen" laufen weiter, die Werte vom ersten Mal bleiben
        historie.halte_fest(self.con, self.k, T + 600)
        self.assertEqual(historie.halte_fest_liste(self.con, self.k, T + 600, em.liste(self.con, self.k, T + 600)), 0)
        z2 = {x["kennung"]: x for x in self.zeilen()}
        self.assertEqual(len(z2), len(z))
        self.assertEqual((z2[k["kennung"]]["gesehen"], z2[k["kennung"]]["zuletzt"], z2[k["kennung"]]["erstmals"]), (2, T + 600, T))
        self.assertTrue(all(z2[x["kennung"]]["gesehen"] == 2 for x in e))                                               # nur halte_fest zaehlt diese
        # andere Reihenfolge: erst die Liste, dann halte_fest -> auch keine doppelte Zeile
        with self.con:
            self.con.execute("DELETE FROM empfehlung")
        historie.halte_fest_liste(self.con, self.k, T, d)
        historie.halte_fest(self.con, self.k, T)
        z3 = self.zeilen()
        self.assertEqual(len({x["kennung"] for x in z3}), len(z3))
        self.assertEqual(len(z3), len(z))

    def test_ausgang_kauf_hat_zielbestand_erreicht(self):
        # Seit P2 (Profile-Listen-Plan, Abschnitt 6) bestaetigt ein erreichter Zielbestand allein keinen Kauf mehr: erledigt ist
        # eine Kaufzeile erst, wenn ein Beleg (TSM, Kaeufer-Abrechnung, Kaufereignis) die Menge zeigt.
        bestand = versorgung.bestand_alle(self.con, {"i:10620"})["i:10620"]["menge"]                                    # Thorium Ore im Lager
        self.assertGreater(bestand, 0)
        r = rec("kaufen", "i:10620", "Thorium Ore", rang=em.AUFFUELLEN, topf="versorgung", menge=5, zielbestand=bestand, bestand=bestand - 5, grenze=G, einsatz=5 * G)
        offen = rec("kaufen", "i:777", "Nichts", rang=em.AUFFUELLEN, topf="versorgung", menge=5, zielbestand=5, bestand=0, grenze=G, einsatz=5 * G)
        bauen = rec("herstellen", "i:12633", "Whitesoul Helm", rang=em.HERSTELLEN, quelle="schmiede", zweck="handel", menge=1)
        self.assertEqual(historie.halte_fest_liste(self.con, self.k, T, daten([r, offen, bauen])), 3)
        je = {z["kennung"]: z for z in historie.liste(self.con, self.k, T + 60)}
        self.assertEqual(je[r["kennung"]]["status"], "offen")                                                        # nur Bestand: kein Beleg
        with self.con:
            self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (9001,'kauf_ok',?,'Tom Eiche',?,?)",
                             (T + 10, '{"item": 10620, "kupfer": 500, "menge": 5}', T + 10))
        from handel.auswertung import kaufbelege
        kaufbelege.abgleichen(self.con, self.k, T + 30)
        je = {z["kennung"]: z for z in historie.liste(self.con, self.k, T + 60)}
        self.assertEqual(je[r["kennung"]]["status"], "erledigt")
        self.assertEqual(je[offen["kennung"]]["status"], "offen")
        self.assertEqual(je[bauen["kennung"]]["art"], "herstellen")                                                    # keine Zeile von halte_fest: eigene Zeile
        spaet = {z["kennung"]: z for z in historie.liste(self.con, self.k, offen["gueltig_bis"] + 1)}
        self.assertEqual(spaet[offen["kennung"]]["status"], "verfallen")
        html = analyseseiten.seite_analysen(self.con, self.k, T + 60, "tok", "historie", {})
        self.assertIn("<span class='zustand gruen'>erledigt</span>", html)                           # seit D-1 Analysen › Historie, Zustand als Marke
        self.assertIn("<td class='a'>Kaufen</td>", html)
        self.assertNotIn("Traceback", html)

    def test_herstellen_aus_dem_lager_geht_in_die_zeile_von_halte_fest(self):
        with self.con:
            self.con.execute("INSERT INTO empfehlung (kennung, art, item, name, tag, erstmals, zuletzt) VALUES ('R|16153|t', 'verarbeiten', 'i:12359', 'Smelt Thorium', ?, ?, ?)",
                             (em._tag(T), T, T))
        r = rec("herstellen", "i:12359", "Thorium Bar", rang=em.HERSTELLEN, quelle="lager", zweck="lager", menge=5, beleg="geschätzt")
        self.assertEqual(historie.halte_fest_liste(self.con, self.k, T + 60, daten([r])), 0)
        z = self.zeilen()
        self.assertEqual(len(z), 1)
        self.assertEqual((z[0]["quelle"], z[0]["beleg"], z[0]["zuletzt"]), ("lager", "geschätzt", T + 60))


class Umbau(unittest.TestCase):
    """Eine Datenbank mit der alten Tabelle empfehlung bekommt die neuen Spalten; alte Zeilen bleiben, die Seite laeuft."""
    ALT = """CREATE TABLE empfehlung (id INTEGER PRIMARY KEY, kennung TEXT NOT NULL UNIQUE, art TEXT NOT NULL, item TEXT NOT NULL, name TEXT, charakter TEXT,
             tag TEXT NOT NULL, erstmals INTEGER NOT NULL, zuletzt INTEGER NOT NULL, gesehen INTEGER NOT NULL DEFAULT 1, datenstand INTEGER, regel TEXT,
             menge INTEGER, preis INTEGER, erwartet INTEGER, netto INTEGER, alternative TEXT, alternative_kupfer INTEGER, grund TEXT)"""

    def setUp(self):
        self.con = None
        self.ordner = hilfe.neuer_ordner("cockpit_umbau")
        self.k = hilfe.konfig(self.ordner)
        roh = sqlite3.connect(str(self.k.db_pfad))
        with roh:
            roh.execute(self.ALT)
            roh.execute("INSERT INTO empfehlung (kennung, art, item, name, charakter, tag, erstmals, zuletzt, menge, preis) VALUES ('E|i:1|t|Rob','einstellen','i:1','Ding','Rob','t',?,?,3,100)", (T, T))
        roh.close()

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_neue_spalten_auf_alter_tabelle(self):
        self.con = dbm.oeffne(self.k.db_pfad)
        spalten = {z[1] for z in self.con.execute("PRAGMA table_info(empfehlung)")}
        self.assertTrue({n for n, _ in dbm.EMPFEHLUNG_NEU} <= spalten)
        alt = dict(self.con.execute("SELECT * FROM empfehlung").fetchone())
        self.assertEqual((alt["kennung"], alt["menge"], alt["quelle"], alt["warum"]), ("E|i:1|t|Rob", 3, None, None))
        self.con.close()
        self.con = dbm.oeffne(self.k.db_pfad)                                                                         # zweites Oeffnen aendert nichts
        self.assertEqual(len([z for z in self.con.execute("PRAGMA table_info(empfehlung)")]), len(spalten))
        self.assertEqual(historie.halte_fest_liste(self.con, self.k, T, daten([rec("kaufen", "i:2", "Neu", topf="versorgung", menge=1, grenze=G, einsatz=G)])), 1)
        self.assertEqual(len(historie.liste(self.con, self.k, T + 60)), 2)
        f = dbm.oeffne(self.ordner / "frisch.sqlite")
        frisch = {z[1] for z in f.execute("PRAGMA table_info(empfehlung)")}
        f.close()
        self.assertEqual(frisch, spalten)                                                                            # frisch angelegt: dieselben Spalten


# ---------------------------------------------------------------------------
# Engine: Verarbeiten vor Rohverkauf
# ---------------------------------------------------------------------------

class VerarbeitenVorRohverkauf(unittest.TestCase):
    def setUp(self):
        self.k = hilfe.konfig()

    def herstellen(self, item, zutaten, quelle="schmiede"):
        h = rec("herstellen", item, "Whitesoul Helm", rang=em.HERSTELLEN, quelle=quelle, zweck="handel", menge=1)
        h["_zutaten"] = zutaten
        return h

    def test_verkauf_wird_kleiner_oder_faellt_weg(self):
        roh = [rec("einstellen", "i:12359", "Thorium Bar", rang=em.VERKAUF, quelle="besuch", zweck="lager", grund="107 Stück für 17 s je Stück einstellen, 8 Std.",
                   menge=107, bestand=107, charakter="Rob"),
               rec("haendler", "i:12655", "Truesilver Bar", rang=em.VERKAUF, quelle="lager", zweck="lager", grund="4 Stück zum Händler.", menge=4, bestand=4),
               rec("pruefen", "i:3", "Stag Meat", rang=em.REST, quelle="lager", zweck="lager", menge=10, bestand=10),
               rec("einstellen", "i:4", "Anderes", rang=em.VERKAUF, quelle="besuch", zweck="lager", menge=5, bestand=5),
               self.herstellen("i:12633", [("i:12359", 20), ("i:12655", 4)]),
               self.herstellen("i:9", [("i:3", 10)], quelle="lager")]
        liste, weg, _ = em.ordne(roh, self.k, T)
        je = {(r["aktion"], r["item"]): r for r in liste}
        bar = je[("einstellen", "i:12359")]
        self.assertEqual(bar["menge"], 87)
        self.assertEqual(bar["grund"], "87 Stück für 17 s je Stück einstellen, 8 Std.")
        self.assertIn("Menge von 107 auf 87 gekürzt: 20 Stück braucht Whitesoul Helm.", bar["warum"])
        self.assertNotIn(("haendler", "i:12655"), je)
        self.assertNotIn(("pruefen", "i:3"), je)
        self.assertEqual(je[("einstellen", "i:4")]["menge"], 5)
        self.assertIn(("herstellen", "i:12633"), je)
        self.assertEqual(sorted((r["item"], r["menge"]) for r in weg), [("i:12359", 20), ("i:12655", 4), ("i:3", 10)])
        self.assertTrue(all(r["verdraengt_durch"].startswith("Verarbeiten geht vor") for r in weg))
        for r in liste:
            self.assertEqual(set(r), set(em.FELDER))                                                                  # 26 Felder, nichts dazu
        self.assertFalse([w for w in weg[0]["warum"] if "gekürzt" in w])                                             # der verdraengte Teil traegt die Kuerzung nicht

    def test_mit_mindestbestand_und_ohne_herstellzeile(self):
        reserve = rec("behalten", "i:5", "Stein", rang=em.REST + 40, menge=5, zielbestand=5, bestand=10)
        verkauf = rec("einstellen", "i:5", "Stein", rang=em.VERKAUF, quelle="besuch", zweck="lager", menge=10, bestand=10)
        liste, _, _ = em.ordne([reserve, verkauf, self.herstellen("i:9", [("i:5", 3)])], self.k, T)
        self.assertEqual([r["menge"] for r in liste if r["aktion"] == "einstellen"], [2])                            # 10 - 5 Mindestbestand - 3 fuers Herstellen
        # Faellt die Herstellung selbst weg (ihre Zutat ist Mindestbestand), bleibt der Verkauf, soweit Regel 1 ihn laesst
        liste, weg, _ = em.ordne([reserve, verkauf, self.herstellen("i:9", [("i:5", 8)])], self.k, T)
        self.assertEqual([r["menge"] for r in liste if r["aktion"] == "einstellen"], [5])
        self.assertEqual([r["aktion"] for r in weg], ["herstellen"])
        liste, weg, _ = em.ordne([verkauf], self.k, T)
        self.assertEqual((liste[0]["menge"], weg), (10, []))


if __name__ == "__main__":
    unittest.main()
