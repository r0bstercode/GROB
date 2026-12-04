"""Arbeitsansicht Handeln (UX3; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 3.1 und 4.2): Reiter Alle, Kaufen, Verkaufen,
Herstellen, Pruefen, Chancen; Filter ueber die Adresse; Zeitplan und AH-Besuch als Ansichten derselben Tabelle. Messbare Regeln
(Kopfzeilen, Textbloecke, wiederholte Wortfolgen, keine Formulare, maskiert, leere Datenbank) und: Was die alten Seiten /empfehlungen,
/zeit, /besuch und /chancen zeigten, steht noch im HTML (in Zeile, Kurzinfo oder Aufklappzeile)."""

import collections
import html as htmlm
import re
import unittest
from html.parser import HTMLParser
from unittest import mock

from handel.auswertung import besuch, empfehlungen as em, importbericht, investition, lager, zeitplan
from handel.fenster import handelnseiten as hs, seiten
from tests import hilfe
from tests.test_cockpit import G, T, Grundlage, alle_gruppen, daten, rec
from tests.test_oeffentlich import STAND
from tests.test_rechenkorrekturen import Werkzeug

REITER = [k for k, _ in hs.REITER]


# ---- messbare Regeln ----

class _Sicht(HTMLParser):
    """Was man sieht, ohne etwas zu oeffnen: ohne Kopf, Skript, Stil, Hauptleiste, Kurzinfos, Aufklappzeilen und den Inhalt
    geschlossener <details> (deren summary zaehlt). Dazu die sichtbaren Textzellen (td ohne Klasse) und die Kopfzeilen je Tabelle."""
    BLOCK = {"p", "div", "li", "td", "th", "h1", "h2", "h3", "caption", "section", "table", "tr", "ul", "ol", "nav", "footer", "small", "b", "summary", "dt", "dd"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stapel, self.verborgen, self.summary = [], 0, 0
        self.bloecke, self.zellen, self.zelle = [""], [], None
        self.tabellen = []                                  # je Tabelle die Zahl der Zeilen mit th

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        klasse = (a.get("class") or "").split()
        if tag == "br":
            self.bloecke.append("")
            return
        if tag in ("img", "input", "meta", "link", "rect", "path"):
            return
        weg = (tag in ("script", "style", "head", "title") or (tag == "span" and "info" in klasse) or (tag == "tr" and "detail" in klasse)
               or (tag == "nav" and "reiter" not in klasse))
        if tag == "details":
            weg = "offen"
        self.stapel.append((tag, weg))
        if weg:
            self.verborgen += 1
        if tag == "summary" and self.verborgen == 1 and any(w == "offen" for _, w in self.stapel):
            self.summary += 1
        if tag in self.BLOCK:
            self.bloecke.append("")
        if tag == "table":
            self.tabellen.append(0)
        if tag == "tr" and self.tabellen is not None:
            self._tr_th = False
        if tag == "th" and self.tabellen and not getattr(self, "_tr_th", True):
            self._tr_th = True
            self.tabellen[-1] += 1
        if tag == "td" and not self.verborgen and not klasse:
            self.zelle = []

    def handle_endtag(self, tag):
        if tag == "td" and self.zelle is not None:
            self.zellen.append(" ".join("".join(self.zelle).split()))
            self.zelle = None
        while self.stapel:
            t, w = self.stapel.pop()
            if t == "summary" and self.summary:
                self.summary -= 1
            if w:
                self.verborgen -= 1
            if t == tag:
                break
        if tag in self.BLOCK:
            self.bloecke.append("")

    def handle_data(self, data):
        if self.verborgen and not self.summary:
            return
        self.bloecke[-1] += data
        if self.zelle is not None:
            self.zelle.append(data)


def sicht(html):
    p = _Sicht()
    p.feed(html[html.index("<body"):])
    p.close()
    return [" ".join(b.split()) for b in p.bloecke if b.strip()], p.zellen, p.tabellen


def woerter(html):
    return sum(len(b.split()) for b in sicht(html)[0])


def wiederholt(zellen, hoechstens=3):
    je = collections.Counter()
    for z in zellen:
        paare = set()
        for teil in re.split(r"[·,;:()]", z):
            w = re.findall(r"[A-Za-zÄÖÜäöüß]+", teil)
            paare |= {(a.lower(), b.lower()) for a, b in zip(w, w[1:])}
        je.update(paare)
    return {p: n for p, n in je.items() if n > hoechstens}


def text(html):
    """Der ganze Text des HTML (auch Kurzinfos und Aufklappzeilen), ohne Tags, entmaskiert."""
    return " ".join(htmlm.unescape(re.sub(r"<[^>]+>", " ", html)).split())


def pruefe_seite(test, html, titel="Handeln"):
    """Was fuer jede Seite von Handeln gilt."""
    test.assertIn("<title>%s" % titel, html)
    test.assertNotIn("Traceback", html)
    test.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
    ohne = seiten.ohne_skript(html)
    test.assertNotIn("<script", ohne)
    test.assertNotRegex(ohne, r"\son\w+=|javascript:")
    test.assertNotIn("<form", html)                                   # die alten Seiten hatten keine Formulare; nur Anzeige
    test.assertNotIn("<button", html)
    test.assertNotIn(" style=", html)
    bloecke, zellen, tabellen = sicht(html)
    lang = [b for b in bloecke if len(b) > 200]
    test.assertLessEqual(len(lang), 1, "mehr als ein Textblock ueber 200 Zeichen: %r" % lang[:2])
    test.assertEqual(wiederholt(zellen), {}, "Wortfolge in mehr als drei Zellen")
    test.assertTrue(all(n == 1 for n in tabellen), "jede Tabelle hat genau eine Kopfzeile: %r" % tabellen)
    test.assertEqual(len(re.findall(r"<div class='kachel[ ']", html)) <= 5, True)


# ---- Reiter Alle bis Pruefen, aus der Engine ----

class Liste(Grundlage):
    def seite(self, reiter="", q=None, d=None, z=None, jetzt=T, titel="Handeln"):
        html = hs.seite_handeln(self.con, self.k, jetzt, "tok", reiter, q, daten=(d, z or {}) if d is not None else None)
        pruefe_seite(self, html, titel)
        return html

    def tabelle_handeln(self, html):
        t = html[html.index("id='handeln'"):]
        return t[:t.index("</table>")]

    def zeilen(self, html):
        return re.findall(r"<tbody( class='leise')?><tr>(.*?)</tr>", self.tabelle_handeln(html), flags=re.S)

    def test_jeder_reiter_rendert_mit_echter_engine(self):
        for r in REITER + ["gibt-es-nicht"]:
            html = self.seite(r, titel="Handeln")
            self.assertIn("<nav class='reiter'", html)
        html = self.seite("gibt-es-nicht")
        self.assertIn("aria-current='page'>Alle", html)                           # Unbekanntes: der erste Reiter

    def test_spalten_je_reiter(self):
        d = daten(alle_gruppen(), versorgung_=12 * G, handel_=3 * G)
        erwartet = {"alle": ["Rang", "Aktion", "Item", "Menge", "Grenze", "Einsatz", "Potenzial", "Zweck", "Charakter", "Zustand"],
                    "kaufen": ["Aktion", "Item", "Markt", "Grenze", "Menge", "Einsatz", "Zweck", "Preislage", "Frist", "Zustand"],
                    "verkaufen": ["Aktion", "Item", "Charakter", "Menge", "frei", "Einstand", "Markt", "ab", "Potenzial", "Chance", "Zustand"],
                    "herstellen": ["Produkt", "Menge", "Kosten", "Erlös", "Potenzial", "fehlt", "Charakter", "Zweck", "Zustand"],
                    "pruefen": ["Item", "Menge", "Grenze", "Einsatz", "Potenzial", "Zweck", "Zustand"]}
        for r, kopf in erwartet.items():
            html = self.seite(r, d=d, titel="Handeln")
            self.assertEqual(re.findall(r"<th scope='col'[^>]*>([^<]+)", self.tabelle_handeln(html)), kopf, r)
        html = self.seite("alle", d=d)
        self.assertEqual(len(self.zeilen(html)), 7)                                 # alle Zeilen, auch Behalten
        self.assertIn("Gold dafür: Versorgung 12g 00s eingeplant · Handel 3g 00s von 300g 00s", html)
        self.assertEqual(len(self.zeilen(self.seite("kaufen", d=d))), 2)              # Kaufen und Farmen
        self.assertEqual(len(self.zeilen(self.seite("verkaufen", d=d))), 2)
        self.assertEqual(len(self.zeilen(self.seite("pruefen", d=d))), 1)

    def test_zahlen_aus_der_engine_stehen_in_spalten(self):
        r = rec("einstellen", "i:12359", "Thorium Bar", rang=em.VERKAUF, quelle="besuch", zweck="lager", charakter="Rob", menge=20, grenze=1500, beleg="gemessen")
        k = rec("kaufen", "i:13510", "Flask of the Titans", rang=em.FRIST, topf="versorgung", menge=4, grenze=25 * G, einsatz=100 * G, frist="2026-12-07")
        z = {r["kennung"]: dict(potenzial=12 * G, markt=1700, chance=0.93, frei=87, erloes=17 * G),
             k["kennung"]: dict(markt=24 * G, preislage="teuer", abstand=0.14, mitte=22 * G)}
        html = self.seite("verkaufen", d=daten([r, k]), z=z)
        zeile = self.zeilen(html)[0][1]
        for w in ("12g 00s", ">17s<", "93 %", ">87<", ">15s<"):
            self.assertIn(w, zeile)
        self.assertIn("Erlös nach Abzug", html)                                    # weitere Zahlen in der Aufklappzeile
        html = self.seite("kaufen", d=daten([r, k]), z=z)
        zeile = self.zeilen(html)[0][1]
        for w in ("teuer +14 %", "24g 00s", "≤ 25g 00s", "100g 00s", "7.12."):
            self.assertIn(w, zeile)

    def test_filter_ueber_die_adresse(self):
        d = daten(alle_gruppen())
        self.assertEqual(len(self.zeilen(self.seite("alle", {"z": "handel"}, d=d))), 2)
        self.assertEqual(len(self.zeilen(self.seite("alle", {"z": "versorgung"}, d=d))), 3)
        self.assertEqual(len(self.zeilen(self.seite("alle", {"c": "Rob"}, d=d))), 1)
        self.assertEqual(len(self.zeilen(self.seite("alle", {"m": "50"}, d=d))), 1)          # nur der Kauf mit 100 g Einsatz
        html = self.seite("alle", {"z": "<script>", "c": "Niemand", "m": "abc", "t": "7"}, d=d)     # Unbekanntes faellt still weg
        self.assertEqual(len(self.zeilen(html)), 7)
        self.assertIn("href='/handeln?r=kaufen&amp;z=handel'", self.seite("kaufen", {"z": "handel"}, d=d, titel="Handeln"))
        self.assertIn("nur Ausführbares", html)

    def test_erledigt_und_veraltet_grau_unten_und_nur_ausfuehrbares(self):
        alt = rec("einstellen", "i:12359", "Thorium Bar", rang=em.VERKAUF, quelle="besuch", zweck="lager", menge=20, grenze=1500, gueltig_bis=T - 60)
        frisch = rec("haendler", "i:1", "Golem Heart", rang=em.VERKAUF + 1, quelle="lager", zweck="lager", menge=2, gueltig_bis=T + 3600)
        html = self.seite("verkaufen", d=daten([alt, frisch]))
        self.assertEqual([(g, "Thorium Bar" in x) for g, x in self.zeilen(html)], [("", False), (" class='leise'", True)])
        self.assertIn("<span class='beleg warn'>veraltet</span>", html)
        self.assertEqual(len(self.zeilen(self.seite("verkaufen", {"a": "1"}, d=daten([alt, frisch])))), 1)
        with mock.patch.object(em, "ausgang", side_effect=lambda con, k, j, r: "erledigt" if r["item"] == "i:1" else "offen"):
            html = self.seite("verkaufen", d=daten([frisch, rec("einstellen", "i:5", "Neu", rang=em.VERKAUF, quelle="besuch", zweck="lager", menge=1, grenze=100)]))
        self.assertEqual([(g, "Golem Heart" in x) for g, x in self.zeilen(html)], [("", False), (" class='leise'", True)])
        self.assertIn("✓ erledigt", html)

    def test_kaeufe_zum_weiterverkauf_bleiben_pruefen(self):
        html = self.seite("kaufen")
        self.assertNotIn("Handel, Zutat", self.tabelle_handeln(html) if "id='handeln'" in html else "")
        for g, z in self.zeilen(html) if "id='handeln'" in html else []:
            self.assertNotIn("Marktchance", z)

    def test_maskiert(self):
        r = rec("kaufen", "i:5", "<b>Flask & Co</b>", topf="versorgung", menge=1, grenze=G, einsatz=G, charakter="<i>Rob</i>", grund="<script>x</script>",
                warum=["<img src=x>"], beleg="<u>gemessen</u>", frist="<b>", kurz="<em>kurz</em>", alternative="<a href=x>")
        for reiter in ("alle", "kaufen"):
            html = self.seite(reiter, d=daten([r], fehler=["Quelle <X> ausgefallen"]))
            for roh in ("<b>Flask", "<i>Rob", "<script>x", "<img src=x>", "<u>gemessen", "Quelle <X>", "<em>kurz", "<a href=x>"):
                self.assertNotIn(roh, html)
            self.assertIn("&lt;b&gt;Flask &amp; Co&lt;/b&gt;", html)
            self.assertIn("Quelle &lt;X&gt; ausgefallen", html)

    def test_nichts_zu_tun_ist_ein_satz(self):
        html = self.seite("alle", d=daten([]))
        self.assertIn("<p class='leer'>Nichts zu tun. Keine Quelle empfiehlt gerade etwas.</p>", html)
        html = self.seite("alle", {"z": "handel"}, d=daten([rec("kaufen", "i:5", "X", topf="versorgung", menge=1, grenze=G, einsatz=G)]))
        self.assertIn("Keine Zeile passt zu diesen Filtern.", html)

    def test_verdraengt_bleibt_erreichbar(self):
        d = daten(alle_gruppen())
        weg = dict(em._sauber(rec("pruefen", "i:9", "Weggefallen", quelle="pruefliste", zweck="handel", topf="handel", menge=3, grenze=G, einsatz=3 * G)),
                   verdraengt_durch="Topf Handel voll: 300,00 g von 300,00 g vergeben, diese Zeile bräuchte 3,00 g.")
        d["verdraengt"] = [weg]
        html = self.seite("alle", d=d)
        self.assertIn("Verdrängt (1)", html)
        self.assertIn("Topf Handel voll: 300,00 g von 300,00 g vergeben", html)
        self.assertNotIn("Verdrängt (1)", self.seite("kaufen", d=d))


# ---- Zeit und Besuch als Ansichten ----

class AlteSeiten(Grundlage):
    """Was die alten Seiten (/empfehlungen, /zeit, /besuch, /chancen) zeigten, steht in der neuen (sichtbar, Kurzinfo oder Aufklappen).
    Die alten Seiten sind seit D-1 entfernt; geprueft wird nur noch die neue Ansicht mit denselben Proben wie vorher."""

    def neu(self, reiter="", q=None):
        html = hs.seite_handeln(self.con, self.k, T, "tok", reiter, q)
        pruefe_seite(self, html)
        return html

    def test_empfehlungen_nichts_verloren(self):
        d = em.liste(self.con, self.k, T)
        self.assertTrue(d["empfehlungen"])
        neu = text(self.neu("alle"))
        for r in d["empfehlungen"]:
            for w in [r["grund"], r["name"]] + [x for x in r["warum"] if x] + ([r["alternative"]] if r["alternative"] else []):
                self.assertIn(" ".join(w.split()), neu, w)
        for r in d["verdraengt"]:
            self.assertIn(" ".join(r["verdraengt_durch"].split()), neu)
        self.assertIn("Handel %s von %s" % (seiten.geld(d["toepfe"]["handel"]["einsatz"]), seiten.geld(d["toepfe"]["handel"]["grenze"])), neu)
        self.assertIn("Eine Preisgrenze ist eine Grenze, kein Preis von jetzt", neu)
        self.assertIn("Rangfolge: Mindestbestand mit naher Frist", neu)

    def test_zeit_ist_ein_filter(self):
        markt, posten = lager.lagerliste(self.con, self.k, T)
        b = besuch.bewerte(self.con, self.k, T, posten, markt)
        plaene, _ = zeitplan.alle_plaene(self.k, b, posten, lager.herstellen(self.con, self.k, markt))
        for p in plaene:
            html = self.neu("alle", {"t": str(p["minuten"])})
            neu = text(html)
            self.assertIn("Plan %d Minuten" % p["minuten"], neu)
            if p["schritte"]:
                self.assertIn("+" + seiten.geld(p["wert"]), neu)
                self.assertIn(seiten.geld(p["je_minute"]), neu)
                zuord = zeitplan.zuordnung(p)
                self.assertEqual(len(re.findall(r"<tbody(?: class='leise')?><tr>", html[html.index("id='handeln'"):].split("</table>")[0])),
                                 len([r for r in em.liste(self.con, self.k, T)["empfehlungen"]
                                      if (r["aktion"], r["item"], r["charakter"] if r["aktion"] == "einstellen" else None) in zuord
                                      and (r["aktion"] != "herstellen" or r["quelle"] == "lager")]))
            for d in p["draussen"]:
                self.assertIn(d["grund"], neu)
        neu = text(self.neu("alle", {"t": "15"}))
        for w in ("Angeln und Mining", "Kaufen und teurer verkaufen", "Gesperrt, bis das Probekonto", "Raidvorbereitung", "Herstellen mit gekauften Zutaten",
                  "Charakter wechseln, Post holen, ins AH schauen", "Einen Posten einstellen", "Eine Herstellung", "Die drei Arten von Gold sind nicht dasselbe"):
            self.assertIn(w, neu)

    def test_besuch_ist_eine_ansicht(self):
        markt, posten = lager.lagerliste(self.con, self.k, T)
        b = besuch.bewerte(self.con, self.k, T, posten, markt)
        c = b["bester"]
        html = self.neu("alle", {"v": "besuch"})
        self.assertIn("aria-current='page'>Verkaufen", html)                      # Besuch gehoert zum Reiter Verkaufen
        neu = text(html)
        for w in (seiten.geld(c["wert"]), seiten.geld(c["je_minute"]), seiten.geld(c["gold"]), seiten.geld(c["gebuehren"]), "Der Alarm ist", "Bedingungen: der Besuch lohnt",
                  "Im Augenblick", "Gezählt wird je Posten: Verkaufschance", "Kandidaten zum Kaufen"):
            self.assertIn(w, neu)
        self.assertIn("Besuch lohnt sich", neu)
        self.assertIn("JA" if b["lohnt"] else "NEIN", neu)
        for x in c["einstellungen"]:
            self.assertIn(x["name"], neu)
            self.assertIn(seiten.geld(x["netto"]), neu)
            self.assertIn(seiten.geld(x["gebuehr"]), neu)
        zeilen = re.findall(r"<tbody(?: class='leise')?><tr><td class='z' data-s='(\d+)'", html[html.index("id='handeln'"):].split("</table>")[0])
        self.assertEqual(zeilen, sorted(zeilen, key=int))                                       # in der Reihenfolge des Besuchs
        kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", html[html.index("id='handeln'"):].split("</thead>")[0])
        self.assertEqual(kopf, ["Nr.", "Charakter", "Item", "Menge", "Preis", "Gebühr", "Erlös", "Händler", "Chance", "Potenzial", "Zustand"])

    def test_chancen_ohne_marktdaten(self):
        html = self.neu("chancen")
        self.assertIn("Noch keine öffentlichen Marktdaten", html)


class LeereDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("handeln_leer")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_jeder_reiter_und_jede_ansicht(self):
        for r in REITER:
            for q in ({}, {"t": "5"}, {"v": "besuch"}, {"a": "1", "m": "1", "z": "handel"}):
                html = hs.seite_handeln(self.con, self.k, T, "tok", r, q)
                pruefe_seite(self, html)
                self.assertIn("class='leer'", html)


# ---- Reiter Chancen mit Marktdaten ----

FLEISCH, GEWUERZ, BRATEN, SUPPE = 900101, 900102, 900110, 900130


class Chancen(Werkzeug):
    def setUp(self):
        super().setUp()
        self.ware(FLEISCH, "Testfleisch", min_=500, menge=1040)
        self.orderbuch(FLEISCH, [(500, 40), (800, 1000)])
        self.ware(GEWUERZ, "Testgewuerz")
        with self.con:
            self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?,?)", (GEWUERZ, "i:%d" % GEWUERZ))
            self.con.execute("INSERT INTO item (item_nr, name, vendor_buy, erste_sichtung, letzte_sichtung) VALUES (?,?,?,?,?)", (GEWUERZ, "Testgewuerz", 100, STAND, STAND))
        self.konfig.werte["investition"].update(rezepte=[])
        g = mock.patch("handel.auswertung.reserve.gold_kupfer", return_value=30000)            # verfuegbar 3 g (S20/S21)
        g.start()
        self.addCleanup(g.stop)
        for zauber, name, produkt, min_ in ((990101, "Testbraten", BRATEN, 3000), (990103, "Testsuppe", SUPPE, 1000)):
            self.ware(produkt, name, min_=min_, menge=1000, vpt=500.0, mv=min_)
            self.rezept(zauber, name, produkt, [(FLEISCH, 2), (GEWUERZ, 1)])
            self.konfig.werte["investition"]["rezepte"].append(name)

    def test_je_art_eine_tabelle_rechnung_im_aufklappen(self):
        html = hs.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {})
        pruefe_seite(self, html)
        self.assertIn("id='investition'", html)
        self.assertTrue("id='chancen'" in html or "Marktchancen" in html)                     # Marktchancen: Tabelle oder ihr leerer Satz
        self.assertIn("Herstellen gegen Rohverkauf", html)                                    # ohne bekannte Berufe: allgemein
        self.konfig.werte.setdefault("herstellung", {})["berufe"] = ["Blacksmithing"]
        self.assertIn("Schmieden gegen Rohverkauf", hs.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {}))
        inv = html[html.index("id='investition'"):]
        inv = inv[:inv.index("Womit gerechnet wurde")]                                         # bis zum Ende der Tabelle samt Aufklappzeilen
        kopf = re.findall(r"<th scope='col'[^>]*>([^<]+)", inv.split("</thead>")[0])
        self.assertEqual(kopf, ["Item", "Menge", "Einsatz", "Zielerlös", "Potenzial", "Ergebnis", "Beleg", "Zeitraum"])
        self.assertLess(inv.index("Testbraten"), inv.index("Testsuppe"))                      # was aufgeht, steht vorn
        self.assertIn("<span class='t-gruen'>lohnt</span>", inv)
        self.assertIn("<span class='leise'>lohnt nicht</span>", inv)
        self.assertIn("2g 88s", inv)                                                           # Einsatz in der Zeile
        neu = text(html)
        for w in ("Geht auf, wenn", "mindestens 12s 63c je Stück", "Einkauf für 24 Herstellungen", "24 beim Händler", "Einstand 12s je Stück",
                  "Die Stückzahl ist begrenzt durch das Budget", "Erfolgskontrolle", "Fall 1", "Gegenargumente", "Fehlende Daten"):
            self.assertIn(w, neu)
        d = investition.durchlauf(self.con, self.konfig, self.jetzt)
        self.assertIn("zugeteilt %s · frei %s" % (seiten.geld(d["gebunden"]), seiten.geld(d["frei"])), neu)
        self.assertNotIn(">Kaufen<", inv)                                                      # Kauf zum Weiterverkauf: nie "Kaufen"

    def test_ergebnis_steht_vor_der_rechnung(self):
        html = hs.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {})
        inv = html[html.index("id='investition'"):]
        self.assertLess(inv.index("lohnt</span>"), inv.index("Einkauf für 24 Herstellungen"))


if __name__ == "__main__":
    unittest.main()
