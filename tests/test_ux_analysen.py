"""Bereiche Aktivitaeten, Analysen und System (UX6; doku\\UX-Redesign-Plan-2026-11-30.md, 3.1).

/aktivitaeten  Runden, Farm-Radar                                (aktivitaetenseiten.seite_aktivitaeten)
/analysen      Bilanz, Tag, Historie, Probekonto, Versuche        (analyseseiten.seite_analysen)
/system        Status, Import, Addon                             (analyseseiten.seite_system)

Geprueft: jeder Reiter baut sich (volle und leere Datenbank, unbekannter Reiter -> erster); die messbaren Regeln einer
Arbeitsansicht (Wortfolgen in Textzellen, lange Textbloecke, eine Kopfzeile je Tabelle, hoechstens fuenf Kacheln, keine Stile,
keine fremden Adressen); die Formulare zum Verbinden und Teilen von Runden tragen Token und Endpunkt wie bisher; was die alten
Seiten /aktivitaeten, /bilanz, /abschluss, /historie, /probe, /status, /import und Versuch/Beobachtung von /termine zeigten,
steht noch im HTML; Offenes heisst nie "Gewinn"; Maskieren.
"""

import html as htmlm
import re
import unittest
from unittest import mock

from handel import konfig as konfigm
from handel.auswertung import aktivitaet, bilanz, empfehlungen as em, historie, lager, probe, tagesabschluss
from handel.fenster import aktivitaetenseiten, analyseseiten, seiten
from handel.sammler import addon, handdateien, preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_cockpit import INFO, KATALOG_RAID, wiederholte_wortfolgen
from tests.test_journal import T0, ablauf, lua

PROJEKT = hilfe.HIER.parent
T = hilfe.DL_2 + 300
JETZT = T0 + 20000             # nach den Runden aus test_journal.ablauf
TEILFEHLER = "lässt sich gerade nicht berechnen"
SEITEN = [("aktivitaeten", r, aktivitaetenseiten.seite_aktivitaeten) for r, _ in aktivitaetenseiten.REITER] + \
         [("analysen", r, analyseseiten.seite_analysen) for r, _ in analyseseiten.ANALYSEN] + \
         [("system", r, analyseseiten.seite_system) for r, _ in analyseseiten.SYSTEM]


# ---------------------------------------------------------------------------
# Hilfen: Aufklappzeilen und Aufklappbloecke enthalten hier selbst Tabellen; daher ausgeglichen entfernen, nicht mit .*?
# ---------------------------------------------------------------------------

def ohne_block(s, anfang, tag):
    """Entfernt jeden Block, der mit dem Text anfang beginnt, bis zu seinem passenden Ende-Tag (Verschachtelung mitgezaehlt)."""
    while True:
        i = s.find(anfang)
        if i < 0:
            return s
        tiefe, j = 0, i
        muster = re.compile(r"<%s\b|</%s>" % (tag, tag))
        for m in muster.finditer(s, i):
            tiefe += 1 if m.group(0) != "</%s>" % tag else -1
            if tiefe == 0:
                j = m.end()
                break
        else:
            return s[:i]
        s = s[:i] + s[j:]


def ohne_verborgenes(html):
    s = html[html.index("<body"):] if "<body" in html else html
    s = re.sub(r"<(script|style|title)\b.*?</\1>", "", s, flags=re.S)
    s = re.sub(INFO, "", s, flags=re.S)
    s = ohne_block(s, "<tr class='detail'>", "tr")
    return ohne_block(s, "<details class='detail'", "details")


def textbloecke(html):
    s = re.sub(r"<(/?)(p|div|li|td|th|h1|h2|h3|caption|section|table|tr|ul|ol|nav|footer|small|b|dl|dt|dd)\b[^>]*>", "\n", ohne_verborgenes(html))
    s = htmlm.unescape(re.sub(r"<[^>]+>", "", s))
    return [" ".join(x.split()) for x in s.split("\n") if x.strip()]


def tabellen(html):
    """Jede Tabelle (ausgeglichen) mit ihrem Inhalt."""
    aus, pos = [], 0
    while True:
        i = html.find("<table class='tab", pos)
        if i < 0:
            return aus
        tiefe = 0
        for m in re.compile(r"<table\b|</table>").finditer(html, i):
            tiefe += 1 if m.group(0) != "</table>" else -1
            if tiefe == 0:
                ende = m.end()
                break
        aus.append(html[i:ende])
        pos = i + 1


def text_zellen_je_tabelle(html):
    """Je Tabelle die Textzellen (td ohne Klasse) ihrer eigenen Zeilen, ohne Kurzinfo und ohne Aufklappzeilen."""
    aus = []
    for t in tabellen(html):
        innen = t[len("<table"):]
        innen = ohne_block(innen, "<table class='tab", "table")         # verschachtelte Tabellen zaehlen fuer sich
        innen = ohne_block(innen, "<tr class='detail'>", "tr")
        innen = re.sub(INFO, "", innen, flags=re.S)
        aus.append([htmlm.unescape(re.sub(r"<[^>]+>", " ", z)) for z in re.findall(r"<td>(.*?)</td>", innen, flags=re.S)])
    return aus


def kacheln(html):
    return re.findall(r"<div class='kachel(?:\s[^']*)?'>", html)


def pruefe(test, html, titel, kacheln_hoechstens=5, wortfolgen=True):
    """Die messbaren Regeln einer Arbeitsansicht."""
    test.assertIn("<title>%s · " % titel, html)
    test.assertNotIn("Traceback", html)
    test.assertNotIn(TEILFEHLER, html)
    test.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
    ohne = seiten.ohne_skript(html)
    test.assertNotIn("<script", ohne)
    test.assertNotRegex(ohne, r"\son\w+=|javascript:")
    test.assertNotIn(" style=", html)
    lang = [x for x in textbloecke(html) if len(x) > 200]
    test.assertLessEqual(len(lang), 1, "mehr als ein Textblock ueber 200 Zeichen: %r" % lang)
    for t in tabellen(html):
        eigen = ohne_block(t[len("<table"):], "<table class='tab", "table")
        test.assertEqual(eigen.count("<thead>"), 1, "genau ein Kopf je Tabelle")
        kopf = eigen[eigen.index("<thead>"):eigen.index("</thead>")]
        test.assertEqual(kopf.count("<tr>"), 1, "genau eine Kopfzeile je Tabelle")
        test.assertNotIn("<th", ohne_block(eigen[eigen.index("</thead>"):], "<tr class='detail'>", "tr"))
    if wortfolgen:
        for zellen in text_zellen_je_tabelle(html):
            test.assertEqual(wiederholte_wortfolgen(zellen), {}, "Wortfolge in mehr als drei Zellen einer Tabelle")
    test.assertLessEqual(len(kacheln(html)), kacheln_hoechstens)
    sichtbar = " ".join(textbloecke(html))
    test.assertNotRegex(sichtbar, r"\b(Gewinn|gewinn) offen für", "die alte Wiederholung steht nur noch am Info-Zeichen")


# ---------------------------------------------------------------------------
# Datenbank mit allem: Preisstand, Buchhaltung, Lager, Runden aus dem Journal, Historie, Beobachtungsliste
# ---------------------------------------------------------------------------

class Grundlage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, k, cls.ordner = hilfe.neue_db("ux_analysen")
        cls.k = konfigm.Konfig(k.werte, "test", cls.ordner / "einstellungen.toml", cls.ordner)
        cls.k.werte["versorgung"] = dict(konfigm.STANDARD["versorgung"], frist="")
        hilfe.einlesen(cls.con, cls.k, T)
        (cls.ordner / "versorgung.toml").write_text(KATALOG_RAID, encoding="utf8")
        historie.halte_fest(cls.con, cls.k, T)
        historie.halte_fest_liste(cls.con, cls.k, T, em.liste(cls.con, cls.k, T))
        handdateien.verarbeite_beobachtung(cls.con, cls.k, hilfe.gelesen((PROJEKT / "beobachtung.toml").read_bytes()), jetzt=T)
        addon.verarbeite(cls.con, cls.k, hilfe.gelesen(lua(ablauf())), jetzt=JETZT)

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def analysen(self, reiter, q=None, jetzt=T):
        html = analyseseiten.seite_analysen(self.con, self.k, jetzt, "tok", reiter, q)
        pruefe(self, html, "Analysen")
        return html

    def system(self, reiter, q=None, jetzt=T):
        html = analyseseiten.seite_system(self.con, self.k, jetzt, "tok", reiter, q)
        pruefe(self, html, "System", wortfolgen=reiter != "status")     # Meldungen und Dateinamen sind Protokolltext
        return html

    def aktivitaeten(self, reiter, q=None, jetzt=JETZT):
        html = aktivitaetenseiten.seite_aktivitaeten(self.con, self.k, jetzt, "tok", reiter, q)
        pruefe(self, html, "Aktivitäten")
        return html


class JederReiter(Grundlage):
    def test_jeder_reiter_baut_sich(self):
        for bereich, reiter, f in SEITEN:
            with self.subTest(bereich=bereich, reiter=reiter):
                html = f(self.con, self.k, JETZT if bereich == "aktivitaeten" else T, "tok", reiter, {})
                self.assertNotIn(TEILFEHLER, html)

    def test_unbekannter_reiter_ist_der_erste(self):
        self.assertIn("<title>Analysen · Bilanz", analyseseiten.seite_analysen(self.con, self.k, T, "tok", "gibtsnicht"))
        self.assertIn("<title>System · Status", analyseseiten.seite_system(self.con, self.k, T, "tok", ""))
        self.assertIn("<title>Aktivitäten · Runden", aktivitaetenseiten.seite_aktivitaeten(self.con, self.k, JETZT, "tok", "<x>"))

    def test_reiter_als_adresse(self):
        html = self.analysen("historie")
        for k, _ in analyseseiten.ANALYSEN:
            self.assertIn("href='/analysen?r=%s'" % k, html)
        html = self.system("import")
        for k, _ in analyseseiten.SYSTEM:
            self.assertIn("href='/system?r=%s'" % k, html)

    def test_ein_teil_faellt_einzeln_aus(self):
        with mock.patch.object(bilanz, "eichung", side_effect=RuntimeError("kaputt")), mock.patch.object(analyseseiten.protokoll, "fehler"):
            html = analyseseiten.seite_analysen(self.con, self.k, T, "tok", "bilanz")
        self.assertIn(TEILFEHLER, html)
        self.assertIn("Je Item", html)
        with mock.patch.object(probe, "lage", side_effect=RuntimeError("kaputt")), mock.patch.object(analyseseiten.protokoll, "fehler"):
            html = analyseseiten.seite_analysen(self.con, self.k, T, "tok", "probe")
        self.assertIn(TEILFEHLER, html)
        self.assertIn("<title>Analysen · Probekonto", html)


class Bilanz(Grundlage):
    def test_spalten_und_kennzahlen(self):
        html = self.analysen("bilanz")
        for kopf in ("Item", "gekauft", "Einstand", "verkauft", "Erlös", "realisiert", "offen (Stück)", "offener Wert"):
            self.assertIn(">%s<" % kopf, html)
        for k in ("Realisiert", "Erlös am AH, netto", "AH-Provision", "Gebühren verloren", "Restbestand, Potenzial"):
            self.assertIn(k, html)
        self.assertNotRegex(" ".join(textbloecke(html)), r"Potenzial[^.]*Gewinn|offener Gewinn")

    def test_alte_bilanz_vollstaendig(self):
        """Was /bilanz zeigte: je Item Gewinn oder "Gewinn offen" mit Stueck und Erloes, Restbestand, Summen, Wochen, Eichung."""
        realm = self.k["markt"]["tsm_realm"]
        markt = lager.Markt(self.con, self.k)
        alle = bilanz.je_item(self.con, realm, markt)
        s = bilanz.summen(alle)
        html = self.analysen("bilanz", {"zeige": "alle", "n": "alle"})
        self.assertIn(seiten.geld(s["gewinn"]), html)
        self.assertIn(seiten.geld(s["erloes_ah"]), html)
        self.assertIn(seiten.geld(s["offen_erloes"], "kurz"), html)
        self.assertIn(seiten.geld(s["rest_einstand"], "kurz"), html)
        for z in alle:
            self.assertIn(htmlm.escape(z["name"], quote=True), html)
            if z["offen"]:
                self.assertIn("Gewinn offen für %s Stück" % seiten.zahl(z["offen_stueck"]), html)
        self.assertIn("Je Woche", html)
        self.assertIn("Trennung nach Flippen", html)

    def test_auswahl(self):
        html = self.analysen("bilanz", {"zeige": "ohne-einstand"})
        self.assertIn("ohne Einstand", html)
        self.assertIn("<title>Analysen · Bilanz", self.analysen("bilanz", {"zeige": "<script>"}))

    def test_summen_neue_felder(self):
        realm = self.k["markt"]["tsm_realm"]
        alle = bilanz.je_item(self.con, realm, lager.Markt(self.con, self.k))
        s = bilanz.summen(alle)
        for k in ("gewinn", "erloes_ah", "offen_erloes", "rest_einstand", "provision_geschaetzt", "rest_stueck", "rest_wert"):
            self.assertIn(k, s)
        self.assertEqual(bilanz.provision_aus_netto(9500), 500)


class Tag(Grundlage):
    def test_tagesabschluss_mit_tagwahl(self):
        a = tagesabschluss.abschluss(self.con, self.k, T, None)
        html = self.analysen("tag")
        self.assertIn("Tagesabschluss", html)
        self.assertIn("href='/analysen?r=tag&amp;tag=", html)
        if a["gold"]["ende"] is not None:
            self.assertIn(seiten.geld(a["gold"]["ende"]), html)
        if a["verkauft"]["anzahl"]:
            self.assertIn(seiten.geld(a["verkauft"]["netto"]), html)
        for x in a["verkauft"]["items"]:
            self.assertIn(htmlm.escape(x["name"], quote=True), html)
        for x in a["zettel"]:
            self.assertIn(htmlm.escape(x["name"], quote=True), html)
        if a["ungenutzt"]:
            self.assertIn("Nachrechnung", html)

    def test_tag_aus_der_adresse(self):
        html = self.analysen("tag", {"tag": "2026-11-28"})
        self.assertIn("28.11.2026", html)
        for falsch in ("2026-13-45", "<b>", "2099-01-01"):
            self.assertIn("<title>Analysen · Tag", self.analysen("tag", {"tag": falsch}))


class Historie(Grundlage):
    def test_spalten_filter_und_details(self):
        zeilen = historie.liste(self.con, self.k, T)
        self.assertTrue(zeilen)
        html = self.analysen("historie")
        for kopf in ("Zeit", "Aktion", "Item", "Menge", "Grenze", "Charakter", "Ausgang", "gesehen"):
            self.assertIn(">%s<" % kopf, html)
        for gruppe in ("Aktion", "Ausgang", "Zeitraum"):
            self.assertIn(gruppe, html)
        # alte Seite: Grund, Alternative, Datenstand, Regelfassung, Warum je Zeile
        for z in zeilen:
            self.assertIn(htmlm.escape(z["name"] or z["item"], quote=True), html)
            if z.get("grund"):
                self.assertIn(htmlm.escape(z["grund"], quote=True), html)
            if z.get("regel"):
                self.assertIn(z["regel"], html)
        self.assertIn("So wird zugeordnet", html)

    def test_filter_wirkt(self):
        zeilen = historie.liste(self.con, self.k, T)
        art = zeilen[0]["art"]
        html = self.analysen("historie", {"a": art})
        anderer = [z for z in zeilen if z["art"] != art]
        if anderer:
            self.assertLess(html.count("<tr class='detail'>"), len(zeilen))


class Probekonto(Grundlage):
    def test_eine_tabelle_und_regeln_hinter_info(self):
        l = probe.lage(self.con, self.k, T)
        html = self.analysen("probe", {"zeige": "alle"})
        for kopf in ("Signal", "Item", "Kaufgrenze", "Mindestpreis", "Menge", "Ergebnis", "Stand"):
            self.assertIn(">%s<" % kopf, html)
        self.assertIn("Das ist keine Kaufempfehlung", html)
        self.assertIn("python -m handel replay", html)
        self.assertIn("Auswertung 2", html)
        self.assertIn("Auswertung 3", html)
        for x in l["funde"]["kandidaten"] + l["funde"]["abgelehnt"]:
            self.assertIn(htmlm.escape(x["name"], quote=True), html)
        for x in l["funde"]["abgelehnt"]:
            self.assertIn(htmlm.escape(x["grund"], quote=True), html)
        self.analysen("probe")
        self.analysen("probe", {"zeige": "abgelehnt"})


class Versuche(Grundlage):
    def test_versuch_und_beobachtung(self):
        html = self.analysen("versuche")
        for kopf in ("Item", "Gruppe", "Preis vorher", "Preis jetzt", "Änderung"):
            self.assertIn(">%s<" % kopf, html)
        self.assertIn("Hypothese und Methode", html)
        self.assertIn("Permutationstest", html)
        for x in ("Beobachtete Items", "Davon angeboten", "Schon selbst verkauft"):
            self.assertIn(x, html)
        for name in [r[0] for r in self.con.execute("SELECT name FROM beobachtung WHERE entfernt_seit IS NULL LIMIT 10")]:
            self.assertIn(htmlm.escape(name, quote=True), html)
        self.assertIn("Grundlinie", html)


class System(Grundlage):
    def test_status(self):
        html = self.system("status")
        for x in ("Sammler", "Neuester Stundenstand", "Quellen: Alter und Zustand", "Lücken", "Speicher und Sicherung", "Bestand und Gold", "Meldungen",
                  "Buchhaltung aus TSM", "AUCTIONDB_NON_COMMODITY_DATA", "TradeSkillMaster.lua"):
            self.assertIn(x, html)
        for z in self.con.execute("SELECT DISTINCT charakter FROM bestand_aufnahme"):
            self.assertIn(htmlm.escape(z[0], quote=True), html)

    def test_import_und_addon(self):
        self.assertIn("Noch nichts importiert", self.system("import"))
        html = self.system("addon")
        for x in ("Addon-Ordner", "Daten.lua", "Fassung im Projekt", "Was das Addon geliefert hat"):
            self.assertIn(x, html)


class Aktivitaeten(Grundlage):
    def test_runden_tabelle_und_formulare(self):
        html = self.aktivitaeten("runden")
        for kopf in ("Datum", "Tätigkeit", "Zone", "Dauer", "Ertrag (geschätzt)", "realisiert", "Gold je Stunde"):
            self.assertIn(">%s<" % kopf, html)
        # die alte Seite: Ort, Nebenfund, Faenge, Muenzgold, beide Korrekturknoepfe
        for text in ("Blackrock Depths", "Dungeon", "4g 20s", "4 Bergbaustück als Nebenfund", "17 Fänge", "an der längsten Pause teilen", "mit der vorigen Runde verbinden"):
            self.assertIn(text, html)
        formulare = re.findall(r"<form\b.*?</form>", html, flags=re.S)
        self.assertTrue(formulare)
        for f in formulare:
            self.assertIn("method='post'", f)
            self.assertIn("action='/runde_korrektur'", f)
            self.assertIn("name='token' value='tok'", f)
            self.assertIn("name='charakter'", f)
            self.assertRegex(f, r"name='art' value='(verbinden|teilen|zone)'")
            self.assertRegex(f, r"<button name='nr' value='\d+'>")

    def test_filter(self):
        nur = self.aktivitaeten("runden", {"a": "dungeon"})
        self.assertIn("Blackrock Depths", nur)
        self.assertNotIn("17 Fänge", nur)

    def test_radar(self):
        html = self.aktivitaeten("radar")
        for kopf in ("Ort", "Runden", "je Stunde heute", "damals", "absetzbar", "Eigenbedarf", "Urteil"):
            self.assertIn(">%s<" % kopf, html)


class Maskieren(Grundlage):
    def test_fremder_text_wird_maskiert(self):
        boese = "<script>alert(1)</script>"
        with self.con:
            self.con.execute("INSERT INTO zustand (zeit, stufe, quelle, text) VALUES (?, 'warnung', 'test', ?)", (T, boese))
            self.con.execute("UPDATE empfehlung SET grund=?, charakter=? WHERE id=(SELECT MIN(id) FROM empfehlung)", (boese, boese))
        try:
            for html in (self.system("status"), self.analysen("historie")):
                self.assertNotIn(boese, html)
                self.assertIn(htmlm.escape(boese, quote=True), html)
            for q in ({"a": boese}, {"s": boese, "t": boese, "z": boese}):
                self.assertNotIn(boese, analyseseiten.seite_analysen(self.con, self.k, T, "tok", "historie", q))
            self.assertNotIn(boese, analyseseiten.seite_analysen(self.con, self.k, T, "tok", "tag", {"tag": boese}))
            self.assertNotIn(boese, aktivitaetenseiten.seite_aktivitaeten(self.con, self.k, JETZT, boese, "runden", {"z": boese, "c": boese}))
        finally:
            with self.con:
                self.con.execute("DELETE FROM zustand WHERE quelle='test'")


class LeereDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("ux_analysen_leer")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_jeder_reiter_leer(self):
        for bereich, reiter, f in SEITEN:
            with self.subTest(bereich=bereich, reiter=reiter):
                html = f(self.con, self.k, T, "tok", reiter, None)
                self.assertNotIn(TEILFEHLER, html)
                self.assertNotIn("Traceback", html)
                self.assertNotIn(" style=", html)
        self.assertIn("Noch keine Buchhaltung", analyseseiten.seite_analysen(self.con, self.k, T, "tok", "bilanz"))
        self.assertIn("Noch keine Runde", aktivitaetenseiten.seite_aktivitaeten(self.con, self.k, T, "tok", "runden"))


if __name__ == "__main__":
    unittest.main()
