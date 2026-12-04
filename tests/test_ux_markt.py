"""UX3, Bereich Markt (doku\\UX-Redesign-Plan-2026-11-30.md, 3.1 und 3.2): Arbeitsansicht /markt mit den Reitern Suche und Ganzes AH,
und die gemeinsame Item-Seite /item. Messbare Regeln je Seite, alte Inhalte noch vorhanden, Filter und Seiten ueber die Adresse,
Maskierung, leere Datenbank, Formulare mit Token und Ziel."""

import copy
import html as htmlm
import re
import unittest
from html.parser import HTMLParser
from unittest import mock

from handel import konfig as konfigm, netz
from handel.auswertung import marktdaten, vorratskauf
from handel.fenster import marktansicht, seiten
from handel.sammler import oeffentlich, preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_cockpit import KATALOG_RAID, textbloecke, wiederholte_wortfolgen
from tests.test_oeffentlich import STAND, Attrappe, probe

JETZT = STAND + 600


# ---------------------------------------------------------------------------
# Messbare Regeln
# ---------------------------------------------------------------------------

class _Tabellen(HTMLParser):
    """Je Tabelle (auch verschachtelt): Zahl der Zeilen mit Kopfzellen und die Textzellen (td ohne Klasse, ohne Kurzinfo, ohne
    Aufklappzeile). Aktion, Item, Zahl, Betrag und Zustand haben eine Klasse und zaehlen nicht (wie test_cockpit.text_zellen)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tabellen, self.stapel, self.spans = [], [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "span":
            self.spans.append("info" in (a.get("class") or "").split())
        if tag == "table":
            t = dict(kennung=a.get("id"), kopf=0, zellen=[], tr=None, th=False, zelle=None)
            self.stapel.append(t)
            self.tabellen.append(t)
            return
        if not self.stapel:
            return
        t = self.stapel[-1]
        if tag == "tr":
            t["tr"], t["th"] = a.get("class"), False
        elif tag == "th" and not t["th"]:
            t["th"] = True
            t["kopf"] += 1
        elif tag == "td" and t["tr"] != "detail" and "class" not in a:
            t["zelle"] = []

    def handle_endtag(self, tag):
        if tag == "span" and self.spans:
            self.spans.pop()
        if not self.stapel:
            return
        t = self.stapel[-1]
        if tag == "td" and t["zelle"] is not None:
            t["zellen"].append(" ".join("".join(t["zelle"]).split()))
            t["zelle"] = None
        elif tag == "table":
            self.stapel.pop()

    def handle_data(self, data):
        if self.stapel and self.stapel[-1]["zelle"] is not None and not any(self.spans):
            self.stapel[-1]["zelle"].append(data)


def tabellen(html):
    p = _Tabellen()
    p.feed(html)
    return p.tabellen


def pruefe(test, html, titel=None):
    """Regeln fuer jede Seite des Bereichs (UX-Auftrag, Plan 6): Rahmen, keine fremden Adressen, ohne Skript lesbar, keine Stilangaben,
    hoechstens ein Textblock ueber 200 Zeichen ausserhalb von Kurzinfo und Aufklappen, keine Wortfolge in mehr als drei Textzellen
    einer Tabelle, jede Tabelle mit genau einer Kopfzeile, hoechstens fuenf Kacheln."""
    if titel:
        test.assertIn("<title>%s</title>" % titel, html)
    test.assertNotIn("Traceback", html)
    # einzige erlaubte fremde Adresse: der Link "Auf Wowhead ansehen" der Itemseite (S18; nur ein Klick, nichts wird geladen)
    test.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//(?!www\.wowhead\.com/forever/item=\d+')")
    ohne = seiten.ohne_skript(html)
    test.assertNotIn("<script", ohne)
    test.assertNotRegex(ohne, r"\son\w+=|javascript:")
    test.assertNotIn(" style=", html)
    lang = [x for x in textbloecke(html) if len(x) > 200]
    test.assertLessEqual(len(lang), 1, lang)
    for t in tabellen(html):
        test.assertEqual(t["kopf"], 1, "Tabelle %s: Kopfzeilen" % t["kennung"])
        test.assertEqual(wiederholte_wortfolgen(t["zellen"]), {}, "Tabelle %s: Wortfolge in mehr als drei Zellen" % t["kennung"])
    test.assertLessEqual(len(re.findall(r"<div class='kachel(?:\s[^']*)?'>", html)), 5)


def sichtbar(html):
    return htmlm.unescape(re.sub(r"<[^>]+>", " ", html))


def ah_zeilen(html):
    """Zeilen der Tabelle marktweit: (Name, verkauft je Tag, Kategorie aus der Aufklappzeile). Jede Zeile ist ein eigenes tbody."""
    teil = html[html.index("id='marktweit'"):]
    teil = teil[:teil.index("</table>")]
    aus = []
    for z in teil.split("<tbody>")[1:]:
        name = htmlm.unescape(re.search(r"href='/item\?s=i:\d+'>([^<]+)</a>", z).group(1))
        vpt = re.findall(r"<td class='z' data-s='([^']*)'", z)[3]
        kat = re.search(r"<dt>Kategorie</dt><dd>([^<]*)", z)
        aus.append((name, float(vpt or 0), htmlm.unescape(kat.group(1)) if kat else ""))
    return aus


# ---------------------------------------------------------------------------
# Daten: Preisdatei, Buchhaltung, Lager, Katalog und oeffentliche Proben (Forever AH vom 29.11.2026)
# ---------------------------------------------------------------------------

class Grundlage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, k, cls.ordner = hilfe.neue_db("ux_markt")
        werte = copy.deepcopy(k.werte)
        werte["schalter"]["oeffentliche_quellen"] = True
        namen = [r["item"]["name"] for r in probe("market.json")["rows"][:3]]
        werte["quellen"].update(start_items=namen, start_rezepte=[], raidkorb_vorschlag=[])
        werte["versorgung"] = dict(konfigm.STANDARD["versorgung"], frist="2026-12-07")
        cls.k = konfigm.Konfig(werte, "test-ux-markt", cls.ordner / "einstellungen.toml", cls.ordner)
        T = hilfe.DL_2 + 300
        hilfe.einlesen(cls.con, cls.k, T)
        (cls.ordner / "versorgung.toml").write_text(KATALOG_RAID, encoding="utf8")
        alt = (netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND)
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = Attrappe(), (lambda s: None), 0.0
        try:
            oeffentlich.lauf(cls.con, cls.k, jetzt=JETZT)
        finally:
            netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = alt
        # Die Attrappe liefert Stundenverlauf und Orderbuch fuer jedes Item der Warteschlange. "Mage-Eye" Blunderbuss hat dazu eine
        # Kennzahl (Marktwert, also die Modell-Linie); Greater Stoneshield Potion liegt im Lager und steht im Katalog der Versorgung.
        cls.oeff, cls.lager = "i:3041", "i:13455"
        cls.item = cls.oeff

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def markt(self, reiter="", **q):
        html = marktansicht.seite_markt(self.con, self.k, JETZT, "tok", reiter, {k: str(v) for k, v in q.items()})
        pruefe(self, html, "Markt")
        return html

    def item_seite(self, s=None, **q):
        q = dict({"s": s or self.item}, **{k: str(v) for k, v in q.items()})
        html = marktansicht.seite_item(self.con, self.k, JETZT, "tok", "", q)
        pruefe(self, html)
        return html


class Markt(Grundlage):
    def test_jeder_reiter_rendert(self):
        for r in ("", "suche", "ah", "unbekannt"):
            with self.subTest(reiter=r):
                html = self.markt(r)
                self.assertEqual(html.count("<nav class='reiter'"), 1)
                aktiv = "Ganzes AH" if r == "ah" else "Suche"
                self.assertRegex(html, r"<a class='an' href='[^']*' aria-current='page'>%s</a>" % aktiv)
        self.assertIn("id='marktweit'", self.markt("ah"))
        self.assertIn("id='markt'", self.markt())

    def test_spalten_und_betrifft(self):
        html = self.markt()
        kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", html[html.index("id='markt'"):])
        self.assertEqual(kopf[:7], ["Item", "Preis", "gegen 14 Tage", "Angebot", "verkauft je Tag", "eigener Bestand", "betrifft dich"])
        self.assertIn("Was dich betrifft", html)
        self.assertIn("<td class='s'>im Lager</td>", html)
        self.assertIn("<td class='s'>Eigenbedarf</td>", html)                 # Katalog der Versorgung
        self.assertIn("sortierbar", html)
        self.assertIn("data-tabelle='markt'", html)                          # Filterfeld (Skript)

    def test_suche_ohne_skript(self):
        html = self.markt(q="Thorium")
        self.assertIn("<form method='get' action='/markt'", html)
        self.assertIn("name='q' value='Thorium'", html)
        self.assertIn("Treffer für „Thorium“", html)
        self.assertIn(">Thorium Bar</a>", html)
        self.assertNotIn(">Runecloth</a>", html)
        html = self.markt(q="gibtesnicht")
        self.assertIn("Nichts gefunden. Gesucht wird im englischen Itemnamen", html)

    def test_ganzes_ah_filter_sortierung_seiten(self):
        u = marktdaten.uebersicht(self.con, marktdaten.markt(self.con, self.k))
        with mock.patch.object(marktansicht, "SEITE_ZEILEN", 10):
            html = self.markt("ah")
            self.assertEqual(html[html.index("id='marktweit'"):].count("<tbody>"), 10)
            self.assertIn("Zeilen 1–10 von %d" % len(u), sichtbar(html))
            self.assertIn("href='/markt?r=ah&amp;p=2'>nächste →</a>", html)
            html2 = self.markt("ah", p=2)
            self.assertIn("Zeilen 11–20", sichtbar(html2))
            self.assertIn("← vorige", html2)
            html = self.markt("ah", o="name")
            namen = re.findall(r"<a class='q\d' href='/item\?s=i:\d+'>([^<]+)</a>", html[html.index("id='marktweit'"):])
            self.assertEqual(namen, sorted(namen, key=str.lower))
            self.assertIn("aria-current='true'>Name</a>", html)
        html = self.markt("ah", k="Weapon")
        z = ah_zeilen(html)
        self.assertTrue(z)
        self.assertTrue(all(k.startswith("Weapon") for _, _, k in z), z)
        self.assertIn("aria-current='true'>Weapon</a>", html)
        html = self.markt("ah", u=20)
        z = ah_zeilen(html)
        self.assertTrue(z)
        self.assertTrue(all(v >= 20 for _, v, _ in z), z)
        self.assertLess(len(z), len(ah_zeilen(self.markt("ah"))))
        html = self.markt("ah", b=1)
        self.assertNotIn("<td class='s'></td>", html)
        self.assertIn("aria-current='true'>nur mich</a>", html)
        # alte Adresse /marktweit?o=menge
        self.assertIn("aria-current='true'>Angebot</a>", self.markt("ah", o="menge"))

    def test_gegen_14_tage_wie_preislage(self):
        m = marktdaten.markt(self.con, self.k)
        for jetzt in (JETZT, JETZT + 4 * 86400):
            mi = marktansicht.mitten(self.con, self.k, m, jetzt, [3041])[3041]
            pl = vorratskauf.preislage(self.con, self.k, 3041, jetzt, m)
            self.assertEqual(mi, (pl["mitte"], pl["tage"]))
            self.assertGreaterEqual(pl["tage"], 3)
        html = self.markt(q="Mage-Eye")
        zeile = html[html.index(">&quot;Mage-Eye&quot; Blunderbuss</a>"):]
        zeile = zeile[:zeile.index("</tr>")]
        self.assertRegex(zeile, r"<td class='z' data-s='-?[\d.]+'>(<span class='t-\w+'>)?[+−±]\d+ %")

    def test_alte_inhalte_markt(self):
        """Was /markt (Suche) und /marktweit zeigten, steht noch auf der Seite: als Spalte, in der Aufklappzeile oder unter Quellen."""
        html = self.markt(q="Greater Stoneshield")
        t = sichtbar(html)
        m = self.markt_zeile(self.lager)
        for fakt in ("Normalpreis", "Preisdatei: aktueller Wert", "aktueller Wert gegen normal", "Regionaler Marktwert", "Preisdatei: Auktionen",
                     "Regionale Verkaufsquote", "Regional verkauft je Tag", "Im Lager", "„Gegen normal“ ist keine Kaufempfehlung",
                     "der kleinere aus Marktwert über 14 Tage und Wert über 60 Tage", seiten.geld(m["N"]), seiten.geld(m["akt"])):
            self.assertIn(fakt, t, fakt)
        html = self.markt("ah")
        t = sichtbar(html)
        for fakt in ("■ 10. Perzentil", "■ Median", "◇ Marktwert", "10. Perzentil gegen Marktwert", "■ Auktionen", "◇ verkauft je Tag", "Händler zahlt",
                     "Items angeboten", "Gelistete Stück", "Angebotswert", "Unter Marktwert", "Gegen TSM geprüft", "Zufallsverzauberung", "Forever AH",
                     "Grüner Händlerpreis", "eu-2-113"):
            self.assertIn(fakt, t, fakt)

    def markt_zeile(self, s):
        from handel.auswertung import lager
        return lager.Markt(self.con, self.k).zeile(s)

    def test_maskiert(self):
        html = self.markt(q="<script>x</script>")
        self.assertNotIn("<script>x", html)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;", html)
        html = self.markt("ah", k="<b>")
        self.assertNotIn("<b>'", html)
        self.assertNotIn("value='<b>'", html)

    def test_ohne_skript_vollstaendig(self):
        html = self.markt("ah")
        ohne = seiten.ohne_skript(html)
        self.assertEqual(html.count("<script"), 1)
        for teil in ("<details>", "■ Median", "Quellen und Methode", "<form method='get' action='/markt'"):
            self.assertIn(teil, ohne)

    def test_teil_faellt_einzeln_aus(self):
        from handel.auswertung import empfehlungen
        with mock.patch.object(empfehlungen, "liste", side_effect=RuntimeError("kaputt")), mock.patch.object(marktansicht.protokoll, "fehler") as log:
            html = self.markt()
        self.assertIn("Markt: Teil 'Empfehlungen' nicht gebaut", [c.args[0] for c in log.call_args_list])
        self.assertIn("<td class='s'>im Lager</td>", html)


class Item(Grundlage):
    def test_rendert_mit_allen_bloecken(self):
        html = self.item_seite()
        self.assertIn("<title>&quot;Mage-Eye&quot; Blunderbuss</title>", html)
        for kennung in ("verlauf", "preisdatei", "angebot", "preisstufen", "tageszeit", "bestand-block", "preislage", "eingaben", "stundenstaende"):
            self.assertIn("id='%s'" % kennung, html, kennung)
        k = re.findall(r"<div class='kachel[^']*'><b>([^<]+)</b>", html)
        self.assertEqual(k, ["Preis jetzt", "gegen 14 Tage", "Bestand", "frei", "reserviert"])
        html = self.item_seite(self.lager)
        for kennung in ("empfehlungen", "bestand", "posten", "einstand", "versorgung"):
            self.assertIn("id='%s'" % kennung, html, kennung)
        self.assertLess(html.index("id='verlauf'"), html.index("id='bestand-block'"))

    def test_alte_inhalte_item(self):
        """Was die alte Itemseite zeigte, steht noch da (Plan 3.2: alles bleibt). Oeffentliche Daten an einem Item, Lager an einem anderen."""
        html = self.item_seite(n=40)
        t = sichtbar(html)
        for fakt in ("class='goldbild preisgraph'", "40 Stück", "<svg class=\"spark\""):    # S3: Preis je Tag statt Stundenpunkte
            self.assertIn(fakt, html, fakt)
        for fakt in ("Normalpreis", "Zahl der Auktionen", "Preis je Tag", "Mindestpreis", "Stundenpunkte", "Preisstufen für 40 Stück", "Orderbuch vom",
                     "Preise aus dem AH eintippen", "Rücksprache", "Claude fragen", "Stundenstände", "Lage:", "Auktionshaus", "Tageszeit",
                     "Gelbe Linie: Termin aus dem Kalender", "Ein Verkaufspunkt, der zu einer Charge gehört", "Mitte der letzten Tage"):
            self.assertIn(fakt, t, fakt)
        t = sichtbar(self.item_seite(self.lager))
        for fakt in ("Dein Posten", "Deine Festlegung", "Lagerregel", "Sicherheit", "Einstand", "Mindest · Ziel · Höchst", "Verbrauch je Abend",
                     "Beleg im Katalog", "Tom Eiche", "Bank", "Tasche"):
            self.assertIn(fakt, t, fakt)

    def test_zeitraum_ueber_die_adresse(self):
        html = self.item_seite()
        self.assertIn("aria-current='true'>alles</a>", html)
        self.assertIn("href='/item?s=i%3A3041&amp;z=7t'>7 Tage</a>", html)
        kurz = self.item_seite(z="24h")
        self.assertIn("aria-current='true'>24 h</a>", kurz)
        # S3: Der Zeitraum gilt dem stuendlichen Verlauf darunter (zugeklappt); mit gewaehltem Zeitraum steht er offen.
        self.assertNotIn("<details class='detail' open><summary>Stündlich", html)
        self.assertIn("<details class='detail' open><summary>Stündlich", kurz)
        self.assertIn("aria-current='true'>alles</a>", self.item_seite(z="quatsch"))

    def test_grosser_preisgraph_14_und_30_tage(self):
        """S3: ein grosser Graph Preis je Tag, Umschalter 14/30 ueber die Adresse (pt), kein stuendlicher oeffentlicher Graph daneben."""
        html = self.item_seite()
        self.assertEqual(html.count("class='goldbild preisgraph'"), 1)
        self.assertNotIn('class="beobachtung"', html)                      # der alte stuendliche Verlauf ist ersetzt
        self.assertIn("<ol class='tage n14'>", html)
        self.assertIn("aria-current='true'>14 Tage</a>", html)
        self.assertIn("href='/item?s=i%3A3041&amp;pt=30'>30 Tage</a>", html)
        lang = self.item_seite(pt=30)
        self.assertIn("<ol class='tage n30'>", lang)
        self.assertIn("aria-current='true'>30 Tage</a>", lang)
        self.assertIn("name='pt' value='30'", lang)                          # die Menge der Preisstufen behaelt den Zeitraum
        self.assertIn("<ol class='tage n14'>", self.item_seite(pt="quatsch"))

    def test_formulare_mit_token_und_ziel(self):
        html = self.item_seite(self.lager)
        for ziel in ("/markierung", "/pruefung", "/frage"):
            form = re.search(r"<form method='post' action='%s'>(.*?)</form>" % ziel, html, flags=re.S)
            self.assertIsNotNone(form, ziel)
            self.assertIn("<input type='hidden' name='token' value='tok'>", form.group(1))
            self.assertIn("<input type='hidden' name='item' value='i:13455'>", form.group(1))
        self.assertIn("name='zustand' value='reserviert'", html)
        self.assertIn("name='menge'", html)
        self.assertIn("<textarea name='zeilen'", html)
        html = self.item_seite()
        self.assertRegex(html, r"(?s)<form method='get' action='/item'><input type='hidden' name='s' value='i:3041'>.*?name='n'")

    def test_meldung_und_maskierung(self):
        html = self.item_seite(m="<b>Festlegung</b> gespeichert")
        self.assertIn("&lt;b&gt;Festlegung&lt;/b&gt; gespeichert", html)
        self.assertNotIn("<b>Festlegung</b>", html)
        self.assertNotIn('"Mage-Eye" Blunderbuss<', html)                         # Itemname mit Anfuehrungszeichen
        html = marktansicht.seite_item(self.con, self.k, JETZT, "tok", "", {"s": "<script>"})
        self.assertNotIn("<script>", seiten.ohne_skript(html))
        self.assertIn("Kein Item angegeben", html)

    def test_empfehlungen_mit_vollem_grund(self):
        from handel.auswertung import empfehlungen as em
        r = em.neu("einstellen", self.lager, "Greater Stoneshield Potion", JETZT, "besuch", "lager", "Ein sehr langer Grund. " * 15, menge=20,
                   grenze=1500, warum=["Erste Rechenzeile.", "Zweite Rechenzeile."], beleg="gemessen")
        d = dict(fehler=[], empfehlungen=[dict(em._sauber(r), rang=1)], verdraengt=[], toepfe={}, erzeugt=JETZT)
        with mock.patch.object(em, "liste", return_value=d):
            html = self.item_seite(self.lager)
        teil = html[html.index("id='empfehlungen'"):]
        teil = teil[:teil.index("</table>")]
        self.assertIn("<td class='a'>Einstellen</td>", teil)
        detail = teil[teil.index("<tr class='detail'>"):]
        for w in ("Ein sehr langer Grund.", "Erste Rechenzeile.", "Zweite Rechenzeile."):
            self.assertIn(w, detail)

    def test_unbekanntes_item_und_jeder_block_faellt_einzeln_aus(self):
        html = self.item_seite("i:999999")
        self.assertIn("Nicht im handelbaren Lager.", html)
        kaputt = mock.Mock(side_effect=RuntimeError("kaputt"))
        with mock.patch.object(marktansicht, "_block_tageszeit", kaputt), mock.patch.object(marktansicht.protokoll, "fehler") as log:
            html = self.item_seite()
        self.assertIn("Markt: Teil 'Tageszeit' nicht gebaut", [c.args[0] for c in log.call_args_list])
        self.assertNotIn("id='tageszeit'", html)
        self.assertIn("id='verlauf'", html)


class FrischeDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("ux_markt_leer")
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_leer(self):
        for r in ("suche", "ah"):
            html = marktansicht.seite_markt(self.con, self.k, JETZT, "tok", r, {})
            pruefe(self, html, "Markt")
            self.assertIn("<p class='leer'>", html)
        self.assertIn("Noch keine öffentlichen Marktdaten", marktansicht.seite_markt(self.con, self.k, JETZT, "tok", "ah", {}))
        html = marktansicht.seite_item(self.con, self.k, JETZT, "tok", "", {"s": "i:12359"})
        pruefe(self, html)
        self.assertIn("Nicht im handelbaren Lager.", html)
        self.assertIn("<form method='post' action='/pruefung'>", html)


if __name__ == "__main__":
    unittest.main()
