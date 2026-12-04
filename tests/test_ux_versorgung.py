"""UX5, Bereich Versorgung (doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 3.1 und 4.4): eine Seite /versorgung mit den Reitern
Vorrat, Einkauf, Verbrauch, Buffs und Raidzettel. Geprueft werden die messbaren Regeln einer Arbeitsansicht (eine Kopfzeile je Tabelle,
keine wiederholten Wortfolgen in Textzellen, kein langer Textblock, hoechstens fuenf Kacheln), dass jede Angabe der alten Seiten noch
erreichbar ist, Maskierung, leere Datenbank, und dass die Formulare des Raidzettels Schluessel und Adresse behalten.

Die Beispiele stammen aus den Tests der alten Seiten (test_versorgung_seite, test_verbrauch, test_buffbeweis, test_raidkorb).
"""

import json
import re
import sys
import time
import unittest
from unittest import mock

from handel import konfig as konfigm
from handel.auswertung import buffbeweis, raidkorb, verbrauch, vorratskauf
from handel.fenster import seiten, versorgungseiten as vs
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe, test_buffbeweis as tb, test_verbrauch as tv, test_versorgung_seite as tvs
from tests.test_cockpit import INFO, kacheln, textbloecke, text_zellen, wiederholte_wortfolgen

T0 = tvs.T0
T = hilfe.DL_2 + 300
REITER = ("vorrat", "einkauf", "verbrauch", "buffs", "raidzettel")


def tabellen(html):
    return re.findall(r"<table\b.*?</table>", html, flags=re.S)


def ohne_info(html):
    return re.sub(INFO, "", html, flags=re.S)


def pruefe(test, html, formulare=False):
    """Was fuer jeden Reiter gilt."""
    test.assertIn("<title>Versorgung</title>", html)
    test.assertIn("<h1>Versorgung</h1>", html)
    test.assertNotIn("Traceback", html)
    test.assertNotIn(vs.FEHLER_SATZ, html)
    test.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
    ohne = seiten.ohne_skript(html)
    test.assertNotIn("<script", ohne)
    test.assertNotRegex(ohne, r"\son\w+=|javascript:")
    test.assertNotIn(" style=", html)
    if not formulare:
        test.assertNotIn("<form", html)
        test.assertNotIn("<button", html)
    lang = [x for x in textbloecke(html) if len(x) > 200]
    test.assertLessEqual(len(lang), 1, lang)
    test.assertLessEqual(len(kacheln(html)), 5)
    for t in tabellen(html):
        test.assertEqual(t.count("<thead>"), 1, t[:200])
        test.assertEqual(len(re.findall(r"<tr\b[^>]*>\s*<th", t)), 1, t[:200])                    # genau eine Kopfzeile
        test.assertEqual(wiederholte_wortfolgen(text_zellen(t)), {}, t[:200])
        for zelle in text_zellen(t):                                                                  # kein Satz in einer Zelle
            test.assertNotRegex(zelle.strip(), r"\w{2,}[.!?]\s+[A-ZÄÖÜ]\w+.*\.$", zelle)


# ---------------------------------------------------------------------------
# Vorrat und Einkauf: von Hand gebauter Stand und Zettel
# ---------------------------------------------------------------------------

class VorratUndEinkauf(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("ux_versorgung")

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def seite(self, reiter="", q=None, stand=None, zettel=None, verlauf=None, mit_zettel=True, kauf=None):
        daten = dict(stand=stand or tvs.beispiel())
        if mit_zettel:
            daten.update(zettel=zettel or tvs.beispiel_zettel(), verlauf=tvs.beispiel_verlauf() if verlauf is None else verlauf)
        with mock.patch.dict(sys.modules, {tvs.KAUF: kauf}):
            html = vs.seite_versorgung(self.con, self.k, T0, "tok", reiter, q, daten=daten)
        return html

    def test_regeln_in_jedem_reiter(self):
        for r in ("", "vorrat", "einkauf", "unbekannt", "<x>"):
            pruefe(self, self.seite(r))

    def test_unbekannter_reiter_ist_vorrat(self):
        html = self.seite("<script>")
        self.assertEqual(html, self.seite("vorrat"))
        self.assertIn("Was eine Raidstunde kostet", html)
        self.assertNotIn("<script>", seiten.ohne_skript(html))

    def test_vorrat_tabelle_und_kacheln(self):
        html = self.seite("vorrat")
        self.assertEqual(len(kacheln(html)), 5)
        for kopf in ("Platz", "Item", "Bestand", "Min.", "Ziel", "Max.", "fehlt", "Aktion"):
            self.assertRegex(html, r"<th scope='col'[^>]*>%s" % re.escape(kopf), kopf)
        self.assertIn("Posten gedeckt", html)
        self.assertIn("Ein Raidabend kostet", html)
        self.assertIn("57g 00s", html)                                         # je Abend
        self.assertIn("je Woche 114g", html)                                        # je Woche
        self.assertIn("Flask of the Titans", html)                             # Engpass
        self.assertIn("class='balken", html)
        self.assertIn("href='/versorgung?r=einkauf'", html)                    # Aktion Kaufen fuehrt zum Einkauf
        for wort in ("Farmen", "Kaufen"):
            self.assertIn(">%s<" % wort, html, wort)

    def test_vorrat_alte_angaben_bleiben(self):
        """Was die alte Seite /versorgung im Vorrat zeigte, steht noch im HTML (in der Zeile, hinter i oder unter ▸)."""
        html = self.seite("vorrat")
        for fakt in ("+400 HP, +500 Rüstung", "gemessen", "nachgelesen", "vermutet", "30 Min.", "2 Std.", "geht verloren", "fällt ab",
                     "Tom Eiche", "Wowhead", "Elixir of Greater Defense", "Juju Power", "überschreibt", "Rüstung &amp; &lt;HP&gt;",
                     "kein Preis", "Stapel 5", "farmen", "gebunden", "nach dem Tod", "Elixir of Giants"):
            self.assertIn(fakt, html, fakt)

    def test_profil_filter(self):
        alle = self.seite("vorrat")
        self.assertIn("href='/versorgung?p=raid'", alle)
        # Im Beispiel hat jedes Item nur Raidverbrauch: Mit dem Profil Dungeon bleibt keine Zeile, mit Raid bleiben alle mit Verbrauch
        nur = self.seite("vorrat", {"p": "dungeon"})
        pruefe(self, nur)
        self.assertNotIn("Flask of the Titans", tabellen(nur)[0])
        nur = self.seite("vorrat", {"p": "raid"})
        pruefe(self, nur)
        self.assertIn("Flask of the Titans", tabellen(nur)[0])

    def test_katalogfehler_eine_leise_zeile(self):
        s = tvs.beispiel()
        s["fehler"] = ["Erster <Fehler>.", "Zweiter Fehler."]
        html = self.seite("vorrat", stand=s)
        pruefe(self, html)
        self.assertIn("Erster &lt;Fehler&gt;.", html)
        self.assertIn("Zweiter Fehler.", html)
        self.assertNotIn("<p class='hinweis'>Erster", html)                    # nicht mehr als eigener Absatz
        sichtbar = " ".join(textbloecke(html))
        self.assertNotIn("Zweiter Fehler.", sichtbar)                           # erst hinter i

    def test_einkauf_tabelle(self):
        html = self.seite("einkauf")
        for kopf in ("Item", "Menge", "Grenze", "Kosten", "Preislage", "Regel"):
            self.assertRegex(html, r"<th scope='col'[^>]*>%s" % re.escape(kopf), kopf)
        for fakt in ("Für den Mindestbestand bis zur Frist.", "Billig: Auffüllen kostet weniger als 10 g.", "geprüft", "geschätzt",
                     "günstig", "teuer", "−11 %", "+25 %", "26g 00s", "100g 00s", "12g 15s", "112g 15s", "Von deinem Gold", "387g 85s",
                     "Das Programm kauft nichts", "7.12.", "Noch warten", "Wird gefarmt, nicht gekauft.", "Erst 3 Tage Verlauf",
                     "&lt;script&gt;x&lt;/script&gt;", "Was empfohlen und was gekauft wurde", "&lt;i&gt;X&lt;/i&gt;", "Nur ein Name"):
            self.assertIn(fakt, html, fakt)
        # Orderbuch zu duenn: Zahl in der Aufklappzeile, Wort in der Zeile
        self.assertIn("zu dünn", html)
        self.assertRegex(html, r"30g 00s")
        self.assertEqual(html.count("Das Programm kauft nichts"), 1)
        # Begruendung nur hinter i, nicht sichtbar in der Zeile
        self.assertNotIn("Für den Mindestbestand bis zur Frist.", " ".join(textbloecke(html)))

    def test_einkauf_summe_einmal_im_kopf(self):
        html = self.seite("einkauf")
        self.assertEqual(ohne_info(html).count("112g 15s"), 1)

    def test_einkauf_gold_reicht_nicht(self):
        z = tvs.beispiel_zettel()
        z["summe"]["gold"] = 1000000
        html = self.seite("einkauf", zettel=z)
        pruefe(self, html)
        self.assertIn("12g 15s", html)
        self.assertIn("t-rot", html)

    def test_einkauf_leer_und_ohne_modul(self):
        leer = dict(fehler=[], frist={}, posten=[], warten=[], summe=dict(kosten=0, posten=0, stueck=0, gold=0))
        html = self.seite("einkauf", zettel=leer, verlauf=[])
        pruefe(self, html)
        self.assertIn("Heute ist nichts zu kaufen", html)
        self.assertNotIn("<h2>Noch warten", html)
        # Rechenmodul fehlt: die einfache Liste aus dem Stand
        html = self.seite("einkauf", mit_zettel=False)
        pruefe(self, html)
        self.assertIn("Flask of the Titans", html)
        self.assertIn("Juju Power", html)
        # Rechenmodul kaputt: ebenso
        html = self.seite("einkauf", mit_zettel=False, kauf=tvs.modul_kauf(fehler=True))
        pruefe(self, html)
        self.assertIn("Flask of the Titans", html)

    def test_maskiert(self):
        s = tvs.beispiel()
        s["fehler"] = ["<script>x</script>"]
        s["profile"][0]["engpass"] = "<i>B</i>"
        for r in ("vorrat", "einkauf"):
            html = self.seite(r, stand=s)
            self.assertNotIn("<script>x", html)
            self.assertNotIn("<i>B</i>", html)
            self.assertNotIn("<Jerry", html)
        self.assertIn("Tom &amp; &lt;Jerry&#x27;s&gt;", self.seite("vorrat", stand=s))

    def test_vorrat_ohne_rechenmodul(self):
        kaputt = mock.Mock(side_effect=RuntimeError("kaputt"))
        with mock.patch("handel.auswertung.versorgung.stand", kaputt):
            html = vs.seite_versorgung(self.con, self.k, T0, "tok", "vorrat", {})
        self.assertIn("Die Versorgung lässt sich gerade nicht berechnen", html)
        self.assertNotIn("Traceback", html)

    def test_neu_laden_und_navigation(self):
        html = self.seite("vorrat")
        self.assertIn('<a class="an" href="/versorgung">', html)
        for r in REITER[1:]:
            self.assertIn("/versorgung?r=%s" % r, html)


# ---------------------------------------------------------------------------
# Verbrauch
# ---------------------------------------------------------------------------

class Verbrauch(unittest.TestCase):
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("ux_verbrauch")
        self.addCleanup(hilfe.raeume_auf, self.con, self.ordner)
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)

    def daten(self, je, jetzt):
        s = tv.katalog()
        a = verbrauch.auswertung(None, None, jetzt, stand=s, je_charakter=je)
        return dict(auswertung=a, taschen=verbrauch.fuer_taschen(None, None, tv.T0, stand=s, charakter=tv.ROB), charakter=tv.ROB, grund="Test",
                    taschen_zeit=tv.T0)

    def seite(self, je, jetzt):
        return vs.seite_versorgung(self.con, self.k, jetzt, "tok", "verbrauch", {}, daten=dict(verbrauch=self.daten(je, jetzt)))

    def test_mit_zwei_abenden(self):
        jetzt = tv.T0 + 3 * tv.TAG
        html = self.seite(tv.Auswertung.zwei_abende(None), jetzt)
        pruefe(self, html)
        for kopf in ("je Abend", "in den Taschen", "fehlt", "Katalog", "gemessen", "Vorschlag", "Urteil"):
            self.assertIn(kopf, html, kopf)
        for fakt in ("Katalog zu hoch", "verbrauch raid = 11", "Onyxia&#x27;s Lair", "Elixir of the Phalanx", "Tom Eiche"):
            self.assertIn(fakt, html, fakt)
        self.assertNotIn("Noch kein Raidabend gemessen", html)
        self.assertLessEqual(len(kacheln(html)), 5)

    def test_ohne_raidabend(self):
        je = tv.folge([x for x in tv.raidabend() if x[2].get("inst") != 1 or x[0] < 100])
        html = self.seite(je, tv.T0)
        pruefe(self, html)
        self.assertIn("Noch kein Raidabend gemessen. Die Raids öffnen am 9.12.2026.", html)
        self.assertIn("Savory Turtle Stew", html)
        self.assertIn("Dungeon und draußen", html)
        self.assertRegex(html, r"Elixir of the Phalanx")

    def test_aus_der_datenbank(self):
        self.k = self.k.mit("versorgung", "vorlage", "krieger-tank")          # Katalog versorgung.toml (ohne Vorlage gibt es keinen)
        html = vs.seite_versorgung(self.con, self.k, tv.T0, "tok", "verbrauch", {})
        pruefe(self, html)
        self.assertIn("versorgung.toml fehlt", html)
        self.assertIn("Noch kein Raidabend gemessen", html)


# ---------------------------------------------------------------------------
# Buffs
# ---------------------------------------------------------------------------

class Buffs(unittest.TestCase):
    def test_leer_und_mit_daten(self):
        con, k, ordner = hilfe.neue_db("ux_buffs")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        html = vs.seite_versorgung(con, k, tb.T0, "tok", "buffs", {})
        pruefe(self, html)
        self.assertIn("Noch keine Aufzeichnung", html)
        with con:
            for x in tb.ablauf()[tb.ROB]:
                con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (?,?,?,?,?,?)",
                            (x["nr"], "j", x["zeit"], tb.ROB, json.dumps({a: b for a, b in x.items() if a not in ("nr", "zeit")}), tb.T0))
        html = vs.seite_versorgung(con, k, tb.T0 + 5000, "tok", "buffs", {})
        pruefe(self, html)
        for fakt in ("überschreibt", "stapelt", "+1200 HP", "fällt ab", "Juju Power", "Flask of the Titans", "nach dem Tod"):
            self.assertIn(fakt, html, fakt)

    def test_strukturierte_felder(self):
        con, k, ordner = hilfe.neue_db("ux_buffs2")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        with con:
            for x in tb.ablauf()[tb.ROB]:
                con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (?,?,?,?,?,?)",
                            (x["nr"], "j", x["zeit"], tb.ROB, json.dumps({a: b for a, b in x.items() if a not in ("nr", "zeit")}), tb.T0))
        d = buffbeweis.stand(con)
        self.assertTrue(d["paare"])
        for p in d["paare"]:
            for f in ("item_a", "item_b", "itemname_a", "itemname_b", "buff_a", "buff_b", "urteil"):
                self.assertIn(f, p)
        p = [p for p in d["paare"] if {p["item_a"], p["item_b"]} == {tb.I_STAERKE, tb.I_JUJU}]
        self.assertTrue(p)


# ---------------------------------------------------------------------------
# Raidzettel: Formulare mit Schluessel und alter Adresse
# ---------------------------------------------------------------------------

class Raidzettel(unittest.TestCase):
    TRANK = "i:13455"

    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("ux_raid")
        self.addCleanup(hilfe.raeume_auf, self.con, self.ordner)
        hilfe.einlesen(self.con, self.k, T)
        self.frist = time.strftime("%Y-%m-%d", time.localtime(T + 5 * 86400))

    def seite(self, q=None):
        return vs.seite_versorgung(self.con, self.k, T, "tok", "raidzettel", q or {})

    def test_ohne_raid(self):
        html = self.seite()
        pruefe(self, html, formulare=True)
        self.assertIn("Neuer Raid", html)
        self.assertIn("Der Vorrat ersetzt den Raidzettel", html)
        self.assertEqual(re.findall(r"<form method='post' action='([^']+)'>", html), ["/raid"])
        self.assertIn("<input type='hidden' name='token' value='tok'>", html)
        for feld in ("name", "frist"):
            self.assertIn("name='%s'" % feld, html)

    def test_mit_raid(self):
        r = raidkorb.lege_an(self.con, "Onyxia <b>", self.frist, T)
        raidkorb.setze_zeile(self.con, r, self.TRANK, 10)
        html = self.seite({"m": "Zeile gespeichert: <Greater>"})
        pruefe(self, html, formulare=True)
        self.assertIn("<p class='banner'>Zeile gespeichert: &lt;Greater&gt;</p>", html)
        self.assertIn("Onyxia &lt;b&gt;", html)
        self.assertNotIn("Onyxia <b>", html)
        for fakt in ("Vier Wege für 3 × Greater Stoneshield Potion", "Jetzt fertig kaufen", "Teilmenge absichern", "Bis zur Frist beobachten",
                     "heute am günstigsten", "+ Elixir of Greater Strength (16)", "Raidkasse", "Danach frei", "Gold aller Charaktere",
                     "kein Handelskapital", "Raid abschließen", "abschließen und als nächsten Raid kopieren", "Zeile hinzufügen"):
            self.assertIn(fakt, html, fakt)
        formen = re.findall(r"<form method='post' action='([^']+)'>(.*?)</form>", html, flags=re.S)
        self.assertEqual({a for a, _ in formen}, {"/raid", "/raid_zeile", "/raid_ende"})
        for a, inhalt in formen:
            self.assertIn("<input type='hidden' name='token' value='tok'>", inhalt, a)
        zeile = [i for a, i in formen if a == "/raid_zeile" and "name='soll' value='10'" in i]
        self.assertEqual(len(zeile), 1)
        self.assertIn("name='raid' value='%d'" % r, zeile[0])
        self.assertIn("name='item' value='%s'" % self.TRANK, zeile[0])
        self.assertIn("name='verbrauch'", zeile[0])
        ende = [i for a, i in formen if a == "/raid_ende"][0]
        self.assertIn("name='kopie' value='1'", ende)
        # abgeschlossen: keine Formulare mehr fuer diesen Raid
        raidkorb.schliesse(self.con, r, T + 100)
        html = vs.seite_versorgung(self.con, self.k, T + 200, "tok", "raidzettel", {})
        pruefe(self, html, formulare=True)
        self.assertEqual(re.findall(r"<form method='post' action='([^']+)'>", html), ["/raid"])
        self.assertIn("abgeschlossen", html)


# ---------------------------------------------------------------------------
# Leere Datenbank und Rechenmodul
# ---------------------------------------------------------------------------

class LeereDatenbank(unittest.TestCase):
    def test_jeder_reiter(self):
        con, k, ordner = hilfe.neue_db("ux_leer")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        for r in REITER + ("",):
            html = vs.seite_versorgung(con, k, T, None, r, None)
            pruefe(self, html, formulare=(r == "raidzettel"))
            self.assertIn("<h1>Versorgung</h1>", html)
        self.assertIn("Noch kein Vorrat eingerichtet", vs.seite_versorgung(con, k, T, None, "vorrat", None))      # keine Vorlage passt
        k = k.mit("versorgung", "vorlage", "krieger-tank")
        self.assertIn("versorgung.toml", vs.seite_versorgung(con, k, T, None, "vorrat", None))


class Vorratskauf(unittest.TestCase):
    """Die zugefuegten Felder teile und wartet im Einkaufszettel (Zahlen statt Saetze)."""

    def test_teile_und_wartet(self):
        from tests import test_vorratskauf as tk
        con, k, ordner = hilfe.neue_db("ux_kauf")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        k = konfigm.Konfig(k.werte, "test", ordner / "einstellungen.toml", ordner)
        k.werte["versorgung"] = dict(konfigm.STANDARD["versorgung"], frist="2026-12-07")
        preisdatei.verarbeite(con, k, hilfe.gelesen(hilfe.PREIS_2.read_bytes(), T), jetzt=T, pfad="a")
        tsm.verarbeite(con, k, hilfe.gelesen(hilfe.TSM_1.read_bytes(), T), jetzt=T, pfad="t")
        syndicator.verarbeite(con, k, hilfe.gelesen(hilfe.SYND_1.read_bytes(), T), jetzt=T, pfad="s")
        (ordner / "versorgung.toml").write_text(tk.KATALOG, encoding="utf8")
        z = vorratskauf.zettel(con, k, T)
        zeilen = z["posten"] + z["warten"]
        self.assertTrue(zeilen)
        for x in zeilen:
            self.assertIn("teile", x)
            self.assertIn("wartet", x)
            self.assertGreaterEqual(x["wartet"], 0)
        for x in z["posten"]:
            self.assertEqual(sum(t["stueck"] for t in x["teile"]), x["menge"])
        html = vs.seite_versorgung(con, k, T, "tok", "einkauf", {})
        pruefe(self, html)


if __name__ == "__main__":
    unittest.main()
