"""Bausteine (UX1; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 2 und 5): die eine Tabelle, Item, Kurzinfo, Aufklappen, Balken,
Reiter, Filter, leerer Zustand, Belegwoerter; das eine Skript des Rahmens und die Musterseite /muster. Jede Seite ist ohne Skript lesbar."""

import base64
import hashlib
import re
import unittest
import urllib.request

from handel.fenster import bausteine as b, seiten, server
from tests import hilfe

T = hilfe.DL_2 + 300
EXTERN = r"(src|href|action)=[\"']?(https?:)?//|@import|url\((?!/icon/)"      # erlaubt sind nur die eigenen Bilder unter /icon/


def zellen(html, tag="td"):
    """[(klasse, inhalt)] aller Zellen."""
    return re.findall(r"<%s(?: class='([^']*)')?[^>]*>(.*?)</%s>" % (tag, tag), html, flags=re.S)


class Tabelle(unittest.TestCase):
    def tab(self, **kw):
        spalten = [b.spalte("Aktion", "aktion"), b.spalte("Item", "item"), b.spalte("Menge", "zahl"), b.spalte("Preis", "geld", "Je Stück."),
                   b.spalte("Zweck", "text"), b.spalte("Zustand", "zustand")]
        zeilen = [b.zeile("Kaufen", b.item(None, "i:1", "Flask"), 4, 250000, "Versorgung", b.beleg("gemessen"), detail="Bestand 0 · Mindest 4."),
                  b.zeile("Einstellen", b.item(None, "i:2", "Thorium Bar"), 87, 1607, "Überschuss", b.beleg("geschätzt"), leise=True),
                  b.zeile("Kaufen", b.item(None, "i:3", "Elixir"), 12, (b.Html("≤ 1g 35s"), 13500), "Versorgung", b.beleg("veraltet"))]
        return b.tabelle(spalten, zeilen, titel="Heute handeln", stand="Marktstand 07:21", **kw)

    def test_ausrichtung_und_ein_kopf(self):
        html = self.tab()
        self.assertEqual(html.count("<thead>"), 1)
        self.assertEqual(html.count("<th scope='col'"), 6)
        self.assertEqual(re.findall(r"<th scope='col'(?: class='(\w*)')?", html), ["a", "i", "z", "z", "", "s"])
        erste = html.split("<tbody")[1].split("</tr>")[0]
        self.assertEqual(re.findall(r"<td(?: class='(\w*)')?", erste)[:6], ["a", "i", "z", "z", "", "s"])
        self.assertIn("<td class='z' data-s='4'>4</td>", html)                         # Zahlen rechtsbuendig, sortierbar nach data-s
        self.assertIn("<td class='z' data-s='250000'>25g 00s</td>", html)              # Betraege ueber geld
        self.assertIn("<td class='z' data-s='13500'>≤ 1g 35s</td>", html)              # eigener Sortierwert
        self.assertIn("td.z,th.z{text-align:right;font-variant-numeric:tabular-nums", seiten.STIL)

    def test_kopfzeile_mit_datenstand_einmal(self):
        html = self.tab()
        self.assertEqual(html.count("<caption>"), 1)
        self.assertIn("<span class='titel'>Heute handeln</span><span class='stand'>Marktstand 07:21</span>", html)
        self.assertEqual(html.count("07:21"), 1)
        self.assertRegex(b.datenstand("Marktstand", T, T), r"^Marktstand \d\d:\d\d$")
        self.assertRegex(b.datenstand("Marktstand", T - 3 * 86400, T), r"^Marktstand \d\d\.\d\d\. \d\d:\d\d$")
        self.assertEqual(b.datenstand("Marktstand", None), "Marktstand: keine Daten")

    def test_aufklappzeile_ohne_skript(self):
        html = self.tab()
        self.assertEqual(html.count("<tr class='detail'>"), 1)
        self.assertEqual(html.count("<details><summary"), 1)
        self.assertIn("<th class='auf'>", html)
        self.assertIn("Bestand 0 · Mindest 4.", html)
        self.assertIn("tbody:has(td.auf details[open])>tr.detail{display:table-row}", seiten.STIL)
        self.assertIn("@supports not selector(:has(*))", seiten.STIL)                  # alte Browser: alle Aufklappzeilen offen

    def test_graue_zeilen_am_ende(self):
        html = self.tab()
        reihen = re.findall(r"<tbody( class='leise')?><tr>.*?</tbody>", html, flags=re.S)
        self.assertEqual(reihen, ["", "", " class='leise'"])
        self.assertLess(html.index("Elixir"), html.index("Thorium Bar"))

    def test_leerer_zustand_ein_satz(self):
        html = b.tabelle([("Item", "item")], [], titel="Heute handeln", stand="Marktstand 07:21", leer_text="Nichts zu tun.")
        self.assertNotIn("<table", html)
        self.assertIn("<p class='leer'>Nichts zu tun.</p>", html)
        self.assertIn("Marktstand 07:21", html)

    def test_maskiert(self):
        html = b.tabelle([("<b>Kopf</b>", "text", "<i>info</i>")], [b.zeile("<script>x</script>", detail="<img src=x>")], titel="<u>t</u>", stand="<s>")
        for roh in ("<b>Kopf", "<i>info", "<script>x", "<img src=x>", "<u>t", "<s>"):
            self.assertNotIn(roh, html)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;", html)
        self.assertIn(b.Html("<b>fett</b>"), b.tabelle([("A", "text")], [[b.Html("<b>fett</b>")]]))   # Html bleibt

    def test_sortierbar_und_filter(self):
        html = self.tab(sortierbar=True, filterbar=True, kennung="x")
        self.assertIn("<table class='tab sortierbar' id='x'>", html)
        self.assertEqual(html.count("data-sort"), 6)
        self.assertIn("<input type='search' class='filter' data-tabelle='x'", html)
        self.assertIn(" hidden>", html)                                                  # ohne Skript unsichtbar
        with self.assertRaises(ValueError):
            b.spalte("X", "prozent")

    def test_keine_externe_adresse(self):
        for html in (self.tab(), b.item(None, "i:1", "Flask"), b.balken(3, 5, 10), b.info("x"), seiten.STIL, seiten.SKRIPT):
            self.assertNotRegex(html, EXTERN)


class Kleine(unittest.TestCase):
    def test_info_fokussierbar_und_ohne_skript_lesbar(self):
        html = b.info("Der Grund <b>hier</b>.")
        self.assertIn("tabindex='0'", html)
        self.assertIn("role='tooltip'", html)
        self.assertIn("Der Grund &lt;b&gt;hier&lt;/b&gt;.", html)
        for zustand in (":hover", ":focus", ":focus-within"):
            self.assertIn(".info%s .info-text" % zustand, seiten.STIL)                  # ohne Skript: Maus und Tastatur
        self.assertEqual(b.info(""), "")
        self.assertIn("<span class='info-wort'>unvollständig</span>", b.info("x", "unvollständig"))

    def test_item(self):
        html = b.item(None, "i:12359", "<Thorium> Bar", 2)
        self.assertIn("<a class='q2' href='/item?s=i:12359'>&lt;Thorium&gt; Bar</a>", html)
        self.assertIn("class='icon r2 klein'", html)
        self.assertNotIn("<a", b.item(None, "x:1", "Ding"))
        self.assertIn("class='q1'", b.item(None, "i:1", "Ding", 9))

    def test_belegwoerter(self):
        self.assertEqual(b.BELEGE, ("gemessen", "nachgelesen", "geschätzt", "vermutet", "veraltet", "keine Daten"))
        self.assertEqual(b.beleg("Vermutung"), "<span class='beleg'>vermutet</span>")
        self.assertEqual(b.beleg(""), "<span class='beleg warn'>keine Daten</span>")
        self.assertIn("warn", b.beleg("veraltet"))
        self.assertEqual(b.beleg("Orderbuch"), "<span class='beleg'>Orderbuch</span>")       # nichts geht verloren
        self.assertIn("class='info'", b.beleg("geschätzt", "Aus der Preisdatei."))

    def test_detail_leer_verweis_kuerze(self):
        self.assertEqual(b.detail("Rechnung", "<x>"), "<details class='detail'><summary>Rechnung</summary><div class='detail-inhalt'>&lt;x&gt;</div></details>")
        self.assertEqual(b.leer("Nichts."), "<p class='leer'>Nichts.</p>")
        self.assertEqual(b.verweis("Alle 3", "/empfehlungen"), "<a class='weiter' href='/empfehlungen'>Alle 3 →</a>")
        self.assertEqual(b.kuerze("Flask of Chromatic Resistance: zwischen 20 und 24 Uhr", 30), "Flask of Chromatic Resistance…")
        self.assertLessEqual(len(b.kuerze("x" * 100, 20)), 20)

    def test_balken(self):
        html = b.balken(3, 5, 10, "3 von 5")
        self.assertIn("class='b-rot'", html)
        self.assertEqual(html.count("class='b-marke'"), 2)
        self.assertIn("aria-label='Bestand 3, Mindest 5, Ziel 10'", html)
        self.assertIn("class='b-gelb'", b.balken(7, 5, 10))
        self.assertIn("class='b-gruen'", b.balken(12, 5, 10))
        self.assertIn("keine Daten", b.balken(None, 5, 10))
        self.assertNotIn("style=", html)

    def test_reiter_und_filterleiste(self):
        html = b.reiter([("a", "Alle", "/x"), ("b", "Kaufen", "/x?a=b")], "b")
        self.assertIn("<a class='an' href='/x?a=b' aria-current='page'>Kaufen</a>", html)
        html = b.filterleiste([("Zweck", [("alle", "/x", True), ("Handel", "/x?z=handel", False)])])
        self.assertIn("aria-current='true'", html)
        self.assertIn("href='/x?z=handel'", html)


class SkriptUndRahmen(unittest.TestCase):
    def test_ein_skript_mit_passendem_hash(self):
        html = seiten.rahmen("T", "<p>x</p>")
        self.assertEqual(html.count("<script"), 1)
        self.assertEqual(seiten.SKRIPT_QUELLE, "'sha256-%s'" % base64.b64encode(hashlib.sha256(seiten.SKRIPT.encode()).digest()).decode())
        self.assertIn("script-src %s" % seiten.SKRIPT_QUELLE, server.RICHTLINIE)
        self.assertNotIn("unsafe-inline'; script", server.RICHTLINIE.replace("style-src 'unsafe-inline'; ", ""))
        self.assertNotRegex(seiten.SKRIPT, r"fetch|XMLHttpRequest|import\(|eval|innerHTML|location|localStorage|https?:")
        for teil in ("data-sort", "data-s", "Escape", "filter"):
            self.assertIn(teil, seiten.SKRIPT)

    def test_ohne_skript(self):
        html = seiten.rahmen("T", b.info("Grund") + b.tabelle([("A", "text")], [b.zeile("x", detail="y")]))
        ohne = seiten.ohne_skript(html)
        self.assertNotIn("<script", ohne)
        for teil in ("Grund", "<details>", "<tr class='detail'>"):
            self.assertIn(teil, ohne)

    def test_hoechstens_fuenf_schriftgroessen_und_gold(self):
        self.assertEqual(sorted(set(re.findall(r"--s\d:", seiten.STIL))), ["--s1:", "--s2:", "--s3:", "--s4:", "--s5:"])
        self.assertIn("--gold:", seiten.STIL)
        self.assertRegex(seiten.STIL, r"--zeile:3[0-4]px")
        self.assertRegex(seiten.STIL, r"--s3:1[45]px")
        self.assertRegex(seiten.STIL, r"body\{[^}]*font:var\(--s3\)")
        self.assertNotRegex(seiten.STIL, r"font-size:\d")                                # Schriftgroessen nur ueber die Variablen


class Muster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("muster")

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def test_musterseite_zeigt_jeden_baustein(self):
        html = b.seite_muster(self.con, self.k, T)
        self.assertIn("<title>Muster</title>", html)
        for teil in ("<table class='tab", "<caption>", "<tr class='detail'>", "class='info'", "class='balken'", "class='reiter'", "class='filterleiste'",
                     "<p class='leer'>", "class='kacheln'", "class='zustand", "class='beleg", "class='item'"):
            self.assertIn(teil, html, teil)
        for wort in b.BELEGE:
            self.assertIn(">%s<" % wort, html)
        self.assertNotRegex(html, EXTERN)
        self.assertNotRegex(seiten.ohne_skript(html), r"<script|\son\w+=|javascript:")
        self.assertNotIn(" style=", html)
        self.assertIn('<a class="an" href="/muster">Muster</a>', html)                    # System, Unterseite Muster
        self.assertNotIn('class="an" href="/status">System', html.split("</nav>")[0].split('<div class="bereiche">')[1].split("system")[0])

    def test_server_liefert_muster_mit_richtlinie(self):
        srv = server.starte(self.k, port=0)
        try:
            r = urllib.request.urlopen("http://127.0.0.1:%d/muster" % srv.server_address[1], timeout=20)
            self.assertEqual(r.status, 200)
            self.assertIn("script-src %s" % seiten.SKRIPT_QUELLE, r.headers["Content-Security-Policy"])
            self.assertIn("<title>Muster</title>", r.read().decode("utf8"))
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()


class Symbole(unittest.TestCase):
    """Muenzen und Berufe (30.11.2026): Bilder nur aus den eigenen Spieldaten unter /icon/, die Muenzen setzt das Skript ein."""

    def test_beruf_mit_bild_und_ohne(self):
        from handel import icons
        from handel.fenster import bausteine
        k = hilfe.konfig()
        self.assertEqual(icons.beruf_bild("First Aid"), icons.beruf_bild("first-aid"))
        self.assertEqual(sorted(icons.MUENZEN), ["c", "g", "s"])
        html = bausteine.beruf(k, "alchemy", "Alchemie", "280")
        self.assertIn("class='beruf'", html)
        self.assertIn("Alchemie 280", html)
        self.assertIn("class='icon", html)                                    # Bild oder Platzhalter mit den Anfangsbuchstaben
        ohne = bausteine.beruf(k, "unbekannt", "<b>x")
        self.assertNotIn("class='icon", ohne)
        self.assertIn("&lt;b&gt;x", ohne)

    def test_muenzen_brauchen_kein_skript_und_keine_fremde_adresse(self):
        self.assertIn("function muenzen(", seiten.SKRIPT)
        for n in ("237617", "237618", "237620"):
            self.assertIn("url(/icon/%s.png)" % n, seiten.STIL)
        self.assertEqual(seiten.geld(249900), "24g 99s")                       # der Text bleibt, wie er war; ohne Skript stehen g, s, c da
        self.assertIn("data-art='geld'", seiten.tabelle([seiten.spalte("Preis", "geld")], [seiten.zeile(100)]))
