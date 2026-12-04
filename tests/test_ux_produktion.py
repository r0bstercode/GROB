"""Bereich "Produktion" (UX5; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 3.1 und 6): vier Reiter Rezepte, Chargen, Kaufen oder
herstellen, Rezept oder Beruf. Messbare Regeln einer Arbeitsansicht (wie tests.test_cockpit.pruefe_seite, angepasst), alte Inhalte von
/herstellen, /chargen und /beschaffung noch erreichbar, Filter, Formulare mit Schluessel und Ziel, Maskierung, leere Datenbank."""

import collections
import html as htmlm
import re
import unittest
from html.parser import HTMLParser

from handel import konfig as konfigm
from handel.auswertung import chargen, lager
from handel.fenster import produktionseiten as ps, seiten
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_beschaffung import KATALOG

T = hilfe.DL_2 + 300
JETZT = T + 60
AXT, AXT_REZEPT = "i:250615", 1252364            # Thorium Poleaxe
ERZ, BARREN = "i:10620", "i:12359"
STEIN, DENSE, TRANK, OEL = "i:12404", "i:12365", "i:13455", "i:13423"


# ---- Hilfen fuer die messbaren Regeln. Aufklappzeilen enthalten eigene Tabellen; darum wird ausgeschnitten, nicht per Regex ----

class _Sichtbar(HTMLParser):
    """Text, den man sieht, ohne etwas zu oeffnen: ohne Skript, Stil, Titel, Kurzinfos, Aufklappzeilen und Aufklappbereiche.
    Liefert Bloecke (getrennt an Block-Elementen) und die Zellen sichtbarer Textspalten (td ohne Klasse)."""
    BLOCK = {"p", "div", "li", "td", "th", "h1", "h2", "h3", "caption", "section", "table", "tr", "ul", "ol", "nav", "footer", "small", "b", "dt", "dd"}
    LEER = {"br", "img", "input", "meta", "link", "hr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stapel, self.versteckt, self.teile, self.zellen, self.zelle = [], 0, [], [], None

    def _verbirgt(self, tag, a):
        k = a.get("class") or ""
        return tag in ("script", "style", "title") or (tag == "tr" and k == "detail") or (tag == "span" and k == "info") \
            or (tag == "details" and "detail" in k.split()) or (tag == "nav" and not k)

    def handle_starttag(self, tag, attrs):
        if tag in self.LEER:
            return
        a = dict(attrs)
        v = self._verbirgt(tag, a)
        self.stapel.append((tag, v))
        self.versteckt += v
        if not self.versteckt:
            if tag in self.BLOCK:
                self.teile.append("\n")
            if tag == "td" and not a.get("class"):
                self.zelle = []

    def handle_endtag(self, tag):
        if tag in self.LEER:
            return
        while self.stapel:
            t, v = self.stapel.pop()
            self.versteckt -= v
            if t == tag:
                break
        if not self.versteckt and tag in self.BLOCK:
            self.teile.append("\n")
        if tag == "td" and self.zelle is not None and not self.versteckt:
            self.zellen.append(" ".join("".join(self.zelle).split()))
            self.zelle = None

    def handle_data(self, d):
        if not self.versteckt:
            self.teile.append(d)
            if self.zelle is not None:
                self.zelle.append(d)


def sichtbar(html):
    p = _Sichtbar()
    p.feed(html[html.index("<body"):])
    bloecke = [" ".join(x.split()) for x in "".join(p.teile).split("\n") if x.strip()]
    return bloecke, p.zellen


def wiederholte_wortfolgen(zellen, hoechstens=3):
    je = collections.Counter()
    for z in zellen:
        paare = set()
        for teil in re.split(r"[·,;:()]", z):
            w = re.findall(r"[A-Za-zÄÖÜäöüß]+", teil)
            paare |= {(a.lower(), b.lower()) for a, b in zip(w, w[1:])}
        je.update(paare)
    return {p: n for p, n in je.items() if n > hoechstens}


def tabellen(html):
    """Jede Tabelle (auch verschachtelte) mit der Zahl ihrer Kopfzeilen (Zeilen mit th)."""
    aus = []
    for m in re.finditer(r"<table\b", html):
        tiefe, kopf = 0, 0
        for t in re.finditer(r"<table\b|</table>|<tr\b[^>]*>\s*<th\b", html[m.start():]):
            if t.group(0).startswith("<table"):
                tiefe += 1
            elif t.group(0) == "</table>":
                tiefe -= 1
                if tiefe == 0:
                    break
            elif tiefe == 1:
                kopf += 1
        aus.append(kopf)
    return aus


def kacheln(html):
    return re.findall(r"<div class='kachel(?:\s[^']*)?'>", html)


def pruefe_seite(test, html, titel):
    """Was fuer jeden Reiter gilt: Rahmen, keine fremden Adressen, ohne Skript lesbar, keine eigenen Stile, die messbaren Regeln."""
    test.assertIn("<title>Produktion · %s</title>" % titel, html)
    test.assertNotIn("Traceback", html)
    test.assertNotIn("lässt sich gerade nicht berechnen", html)
    test.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
    ohne = seiten.ohne_skript(html)
    test.assertNotIn("<script", ohne)
    test.assertNotRegex(ohne, r"\son\w+=|javascript:")
    test.assertNotIn(" style=", html)
    bloecke, zellen = sichtbar(html)
    test.assertLessEqual(len([b for b in bloecke if len(b) > 200]), 1, "mehr als ein Textblock ueber 200 Zeichen")
    test.assertEqual(wiederholte_wortfolgen(zellen), {}, "Wortfolge in mehr als drei Zellen")
    test.assertTrue(all(n == 1 for n in tabellen(html)), "jede Tabelle hat genau eine Kopfzeile: %s" % tabellen(html))
    test.assertLessEqual(len(kacheln(html)), 5)
    test.assertIn("class='reiter'", html)
    return bloecke


class Grundlage(unittest.TestCase):
    """Datenbank mit Preisstand, Buchhaltung, Lager, Rezepten (Thorium Poleaxe, Smelt Thorium, Dense Sharpening Stone; Stoneshield nur in der
    Rezeptliste aller Berufe) und dem Versorgungskatalog aus test_beschaffung."""

    @classmethod
    def setUpClass(cls):
        cls.con, k, cls.ordner = hilfe.neue_db("ux_produktion")
        cls.k = konfigm.Konfig(k.werte, "test", cls.ordner / "einstellungen.toml", cls.ordner)
        hilfe.einlesen(cls.con, cls.k, T)
        (cls.ordner / "versorgung.toml").write_text(KATALOG, encoding="utf8")
        with cls.con:
            c = cls.con
            c.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (?,'Blacksmithing','Thorium Poleaxe',?,1,1)", (AXT_REZEPT, AXT))
            c.executemany("INSERT INTO rezept_zutat VALUES (?,?,?)", [(AXT_REZEPT, i, n) for i, n in ((BARREN, 20), ("i:251291", 6), ("i:249726", 10), ("i:12803", 4), ("i:8170", 4))])
            c.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16153,'Mining','Smelt Thorium',?,1,1)", (BARREN,))
            c.execute("INSERT INTO rezept_zutat VALUES (16153,?,1)", (ERZ,))
            c.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16641,'Blacksmithing','Dense Sharpening Stone',?,1,?)", (STEIN, T))
            c.execute("INSERT INTO rezept_zutat (zauber, item, menge) VALUES (16641,?,1)", (DENSE,))
            for zauber, wer in ((AXT_REZEPT, "Rob--00B1C2D3"), (16153, "Rob--00B1C2D3"), (16641, "Rob--00B1C2D3"), (16641, "Rob--00E5F6A7")):
                c.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (?,?,?)", (zauber, wer, T))
            for zauber, beruf, name, produkt, fert in ((17570, "alchemy", "Greater Stoneshield Potion", TRANK, 280), (16641, "blacksmithing", "Dense Sharpening Stone", STEIN, 200)):
                c.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, bekannt_seit) VALUES (?,?,?,?,1,?,?)", (zauber, beruf, name, produkt, fert, T))
            c.executemany("INSERT INTO rezept_alle_zutat (zauber, item, menge) VALUES (17570,?,1)", [(OEL,), (ERZ,)])
            # Die 16 eigenen Verkaeufe der Axt kommen aus der Test-Buchhaltung (TSM_1): Ausgangsdaten fuer "Charge anlegen".

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def seite(self, reiter="", q=None, token="tok", con=None):
        return ps.seite_produktion(con or self.con, self.k, JETZT, token, reiter, q or {})


class Reiter(Grundlage):
    def test_jeder_reiter_rendert(self):
        for r, titel in ps.REITER:
            html = self.seite(r)
            pruefe_seite(self, html, titel)
            self.assertIn("aria-current='page'>%s</a>" % titel, html)
        self.assertIn("<title>Produktion · Rezepte</title>", self.seite("gibt-es-nicht"))       # unbekannt: der erste Reiter
        self.assertIn("href='/produktion?r=chargen'", self.seite())

    def test_rezepte_eine_tabelle(self):
        html = self.seite()
        self.assertEqual(html.count("<table class='tab sortierbar' id='rezepte'>"), 1)
        kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", html[html.index("id='rezepte'"):])[:8]
        self.assertEqual(kopf, ["Produkt", "Kosten", "Erlös nach Abzug", "Potenzial", "Menge", "fehlt", "Urteil", "Beleg"])
        self.assertIn("Thorium Poleaxe", html)
        self.assertIn("Dense Sharpening Stone", html)
        for wort in re.findall(r"<td class='s' data-s='([^']*)'><span class='[^']*'>", html):
            self.assertIn(wort, ("lohnt", "lohnt nicht", "Verkaufspreis prüfen", "zu klein"))
        # Rechnung im Aufklappen: Zutaten mit Preisen, beide Verkaufspreise, verlorene Gebuehren, Mindestpreis
        for teil in ("Angebot heute", "Eigene Verkäufe", "Mitte ", "verlorene Gebühren", "Verkauf lohnt ab", "Mindestpreis der Preisdatei",
                     "davon selbst hergestellt", "Smelt Thorium", "Alles gekauft"):
            self.assertTrue(teil in html, teil)

    def test_rezepte_filter(self):
        alle = self.seite()
        self.assertIn("Thorium Poleaxe", alle)
        nur_bergbau = self.seite(q={"beruf": "mining"})
        self.assertNotIn(">Thorium Poleaxe<", nur_bergbau)
        self.assertIn(">Thorium Bar<", nur_bergbau)
        zweiter = self.seite(q={"char": "Rob--00E5F6A7"})
        z = zweiter[zweiter.index("id='rezepte'"):]
        self.assertIn("Dense Sharpening Stone", z)
        self.assertNotIn(">Thorium Poleaxe<", z)
        self.assertIn("Rob (00E5)", zweiter)                                    # zwei Charaktere namens Rob: unterscheidbar
        eigen = self.seite(q={"zweck": "eigen"})
        kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", eigen[eigen.index("id='rezepte'"):])[:5]
        self.assertEqual(kopf, ["Produkt", "Herstellung", "AH-Kauf", "Ersparnis", "Aktion"])
        e = eigen[eigen.index("id='rezepte'"):]
        self.assertIn("Dense Sharpening Stone", e)                               # im Versorgungskatalog
        self.assertNotIn(">Thorium Poleaxe<", e)
        hoch = self.seite(q={"min": "20"})
        self.assertNotIn("<td class='z' data-s='-", hoch[hoch.index("id='rezepte'"):] if "id='rezepte'" in hoch else "")
        herstellbar = self.seite(q={"herstellbar": "1"})
        self.assertNotIn(">Thorium Poleaxe<", herstellbar[herstellbar.index("id='rezepte'"):] if "id='rezepte'" in herstellbar else "")
        unbekannt = self.seite(q={"bekannt": "0", "beruf": "alchemy"})
        self.assertIn("Greater Stoneshield Potion", unbekannt)
        self.assertIn("<tbody class='leise'>", unbekannt)                        # unbekannte Rezepte grau
        self.assertIn("href='/produktion?beruf=mining'", alle)

    def test_chargen_und_formulare(self):
        html = self.seite("chargen")
        self.assertIn("Noch keine Charge angelegt.", html)
        form = re.search(r"<form method='post' action='/charge'>.*?</form>", html, flags=re.S).group(0)
        for teil in ("name='token' value='tok'", "name='item' value='%s'" % AXT, "name='zauber' value='%d'" % AXT_REZEPT, "name='anzahl'", "<button>"):
            self.assertIn(teil, form)
        nr = chargen.lege_an(self.con, self.k, AXT_REZEPT, 2, T)
        try:
            html = self.seite("chargen", {"m": "Charge %d angelegt. <b>" % nr})
            pruefe_seite(self, html, "Chargen")
            self.assertIn("Charge %d angelegt. &lt;b&gt;" % nr, html)
            t = html[html.index("id='chargen'"):]
            kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", t)[:6]
            self.assertEqual(kopf, ["Produkt", "Menge", "Einsatz", "Erlös bisher", "Stand", "Datum"])
            self.assertIn(">offen<", t)
            storno = re.search(r"<form method='post' action='/charge_storno'>.*?</form>", t, flags=re.S).group(0)
            for teil in ("name='token' value='tok'", "name='nummer' value='%d'" % nr, "name='item' value='%s'" % AXT):
                self.assertIn(teil, storno)
            for teil in ("Erwartet beim Anlegen", "Zutaten damals", "Rest, gebunden", "gekauft (Einstand aus der TSM-Buchhaltung)"):
                self.assertTrue(teil in t, teil)
            chargen.storniere(self.con, nr, T + 5)
            html = self.seite("chargen")
            self.assertIn(">storniert<", html)
            self.assertNotIn("action='/charge_storno'", html)
            self.assertNotIn("<form", self.seite("chargen", token=None))           # ohne Schluessel keine Formulare
        finally:
            with self.con:
                self.con.execute("DELETE FROM charge_zutat")
                self.con.execute("DELETE FROM charge")

    def test_wege_nebeneinander(self):
        html = self.seite("wege")
        t = html[html.index("id='wege'"):]
        kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", t)[:7]
        self.assertEqual(kopf, ["Item", "je Woche", "Kaufen", "Herstellen", "Herstellen lassen", "Farmen", "Urteil"])
        self.assertIn("Deine Stunde: noch nicht bewertet", html)
        self.assertEqual(html.count("Deine Stunde"), 1)
        self.assertIn("<span class='beleg'>vermutet</span>", t)                  # Herstellen lassen ist immer eine Vermutung
        self.assertIn("gebunden", t)                                             # Juju Power: kein Kaufweg
        self.assertIn("Rob kann das Rezept", t)                                  # der Rechensatz im Aufklappen
        self.assertNotIn("Farm-Radar</h2>", html)                                 # gehoert zu Aktivitaeten
        self.assertIn("href='/aktivitaeten'", html)

    def test_wege_von_hand(self):
        daten = dict(stunde=dict(wert=220000, runden=5, stunden=2.5, quelle="gemessen: aus 5 Runden", je_art={"angeln": dict(wert=None, runden=1)}),
                     fehler=["Juju Might: Item unbekannt."],
                     wege=[dict(item_id=13422, name="Stonescale Eel", qualitaet=1, je_woche=125, gebunden=False, urteil="kaufen", grund="Kaufen: 125 Stück je Woche kosten 2,00 g.",
                                wege=[dict(art="kaufen", kosten_je_woche=20000, zeit_je_woche_min=None, beleg="gemessen", text="125 Stück kosten 2,00 g."),
                                      dict(art="farmen", kosten_je_woche=0, zeit_je_woche_min=150, beleg="Vermutung", text="erst 1 Runde")])])
        html = ps._reiter_wege(None, self.k, JETZT, "tok", {}, daten=daten)
        for teil in ("Deine Stunde 22g 00s", "2g 00s", "2,5 Std.", "vermutet", "Juju Might: Item unbekannt.", "Datenlage unvollständig", "Angeln je Stunde –"):
            self.assertTrue(teil in html, teil)

    def test_rezept_oder_beruf(self):
        html = self.seite("beruf")
        t = html[html.index("id='beruf'"):]
        kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", t)[:5]
        self.assertEqual(kopf, ["Rezept", "Beruf", "Ersparnis je Woche", "Rezeptpreis", "bezahlt in Wochen"])
        self.assertIn("Recipe: Greater Stoneshield Potion", t)
        self.assertIn("Alchemie 280", t)
        vor = html[:html.index("id='beruf'")]
        self.assertEqual(vor.count("Labor"), 1)                                   # der Vorbehalt einmal an der Ueberschrift
        self.assertIn("<div class='kachel gruen'><b>Alchemie 280</b>", html)        # je Beruf eine Kennzahl
        self.assertIn("Keiner deiner Charaktere hat Alchemie", t)                  # die Hinweise je Zeile im Aufklappen


class AlteInhalte(Grundlage):
    """Nichts geht verloren: Was /herstellen, /chargen und /beschaffung zeigten, steht noch irgendwo im HTML der neuen Reiter."""

    def alles(self):
        return "".join(self.seite(r, q) for r, q in (("rezepte", {}), ("rezepte", {"zweck": "eigen"}), ("chargen", {}), ("wege", {}), ("beruf", {})))

    def test_herstellen(self):
        h = self.alles()
        for fakt in ("Rezepte bekannt", "Aus dem Lager herstellbar", "Mit gekauften Zutaten im Plus", "nur Auskunft, keine Empfehlung",
                     "Nicht geprüft wird, ob das Rezept eine besondere Schmiede braucht", "mindestens 1 g und 10 %", "im Probekonto",
                     "Menge × 0,95 × Normalpreis", "Zutaten, die es nur beim Händler gibt, zählen mit ihrem Einkaufspreis", "Quote", "Tom Eiche: Bank"):
            self.assertTrue(fakt in h, fakt)

    def test_chargen(self):
        h = self.alles()
        for fakt in ("Bisher verkauft", "16 Stück in 16 Buchungen", "Ein weiteres Stück", "davon selbst hergestellt", "Charge anlegen",
                     "Noch keine Charge angelegt.", "klein anfangen", "Geldüberschuss", "Mehr als Rohverkauf", "Post holen und /reload",
                     "weil ihr Einstand unbekannt ist", "hält die Rechnung von diesem Augenblick fest"):
            self.assertTrue(fakt in h, fakt)

    def test_beschaffung(self):
        h = self.alles()
        for fakt in ("Rob kann das Rezept", "Herstellen lassen", "ob jemand in deiner Gilde das Rezept kann", "Recipe: Greater Stoneshield Potion",
                     "Nicht eingerechnet", "Labor", "Charakterstufe", "mindestens drei gewertete Runden", "wird nie empfohlen", "Orderbuch"):
            self.assertTrue(fakt in h, fakt)


class Grenzfaelle(Grundlage):
    def test_maskiert(self):
        with self.con:
            self.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (99,'<b>Beruf</b>','<script>x</script>',?,1,1)", (STEIN,))
            self.con.execute("INSERT INTO rezept_zutat VALUES (99,?,2)", (DENSE,))
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (99,'<i>Rob</i>--1',1)")
        try:
            for q in ({}, {"char": "<i>Rob</i>--1"}, {"beruf": "<b>x</b>", "min": "<s>", "zweck": "<u>"}):
                html = seiten.ohne_skript(self.seite(q=q))
                for roh in ("<script>x", "<b>Beruf", "<i>Rob", "<b>x</b>", "<s>", "<u>"):
                    self.assertFalse(roh in html, roh)
            html = self.seite()
            self.assertTrue("&lt;script&gt;x&lt;/script&gt;" in html)
            self.assertTrue("&lt;i&gt;Rob&lt;/i&gt;" in html)
        finally:
            with self.con:
                self.con.execute("DELETE FROM rezept_kann WHERE zauber=99")
                self.con.execute("DELETE FROM rezept_zutat WHERE zauber=99")
                self.con.execute("DELETE FROM rezept WHERE zauber=99")

    def test_leere_datenbank(self):
        con, k, ordner = hilfe.neue_db("ux_produktion_leer")
        try:
            k = konfigm.Konfig(k.werte, "test", ordner / "einstellungen.toml", ordner)
            for r, titel in ps.REITER:
                html = ps.seite_produktion(con, k, JETZT, "tok", r, {})
                pruefe_seite(self, html, titel)
                self.assertIn("<p class='leer'>", html)
        finally:
            hilfe.raeume_auf(con, ordner)


if __name__ == "__main__":
    unittest.main()
