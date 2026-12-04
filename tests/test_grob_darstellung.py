"""Ein Fenster, Teil "Darstellung" (doku\\Ein-Fenster-Layouts-2026-12-02.md Entwurf B, Abschnitte 3.1-3.4, 4 und 5):
gemeinsame Bausteine in GrobBausteine.lua (Preisverlauf, Vorratsbalken, drei Betraege, Statusmarken, Aktionswoerter, Item-Klick, Icon mit
festem Platzhalter, Zeile mit Tooltip bei Kuerzung), das Marktprofil in GrobMarkt.lua, der Vorratsbalken in GrobVersorgung.lua und
der Weg in die eine Kaufliste aus Versorgung > Einkauf und Handeln > Kaufen.

Struktur ohne Interpreter (Signaturen, Texte de + en, keine Zeichen, die die Spielschrift nicht kennt, Breiten bei 316 px), dazu ein
Lua-5.1-Rauchtest mit Attrappen (tests\\daten\\grob_darstellung_rauch.lua): Verlauf mit Luecke, Teiltag und Limit, ein Punkt, kein
Verlauf, Balkentext, drei Betraege, Marktprofil nach einem Sprung und zurueck, Einkauf und Kaufen springen in die Kaufliste.
"""

import re
import subprocess
import unittest
from pathlib import Path

from handel.grobexport import markt as gm
from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import KLASSEN, QUELLE, funktionen, ohne_kommentare, sprachtabelle, text
from tests.test_grob_kalender import LUA
from tests.geld_lua import buchstaben

PROJEKT = Path(__file__).resolve().parent.parent
RAUCH = PROJEKT / "tests" / "daten" / "grob_darstellung_rauch.lua"
MEINE = ("GrobBausteine.lua", "GrobMarkt.lua", "GrobVersorgung.lua", "GrobHandeln.lua")
ZEICHEN_PRO_PX = 5.2               # mittlere Zeichenbreite bei 10 px (Layout 1.4, [A]); 12 px Titel etwa 6,3
LANGE_NAMEN = ("Greater Fire Protection Potion", "Flask of Chromatic Resistance", "Fläschchen der chromatischen Resistenz",
               "Großer Feuerschutztrank", "Elixir of the Mongoose")
SIGNATUREN = {
    "GB.Aktion": "name", "GB.Kurz": "kupfer", "GB.Alter": "t", "GB.SetzeIcon": "textur, item", "GB.ItemKlick": "item",
    "GB.Status": "art, text", "GB.BaueAktion": "eltern, name, klick, breite", "GB.SetzeAktion": "k, an, grund",
    "GB.BaueTippText": "eltern, vorlage", "GB.BestandText": "t", "GB.BaueBestandBalken": "eltern, breite, textUnten",
    "GB.FuelleBestandBalken": "b, t", "GB.Achse": "kupfer", "GB.TagText": "ab, n", "GB.BaueVerlauf": "eltern, breite, hoehe, tage",
    "GB.ZeichneVerlauf": "v, t", "GB.DreiBetraegeTexte": "einsatz, erloes, gewinn", "GB.BaueDreiBetraege": "eltern, breite",
    "GB.FuelleDreiBetraege": "b, einsatz, erloes, gewinn, hinweis",
}


def zahl(roh, name):
    return int(re.search(r"(?m)^local %s = (-?\d+)" % name, roh).group(1))


class Bausteine(unittest.TestCase):
    def test_signaturen_fest(self):
        roh = text("GrobBausteine.lua")
        for name, argumente in SIGNATUREN.items():
            self.assertIn("function %s(%s)" % (name, argumente), roh, name)
        # alte Bausteine bleiben, wie sie sind (andere Module nutzen sie)
        for alt in ("GB.BaueItemZeile(eltern, breite, hoehe)", "GB.FuelleItemZeile(z, t)", "GB.BaueKnopf(eltern, breite, hoehe, klick)",
                    "GB.ItemName(item, vorgabe)", "GB.ItemIcon(item)", "GB.Geld(kupfer)", "GB.Daten(name)"):
            self.assertIn("function " + alt, roh, alt)

    def test_texte_de_und_en(self):
        for name in MEINE:
            roh = text(name)
            de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
            with self.subTest(name):
                self.assertEqual(len(de), len(set(de)))
                self.assertEqual(set(de), set(en))
                teil_de, teil_en = roh[roh.index("local DE = {"):roh.index("local EN = {")], roh[roh.index("local EN = {"):]
                for k in de:
                    d = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_de).group(1)
                    e = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_en).group(1)
                    self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)
        # Bausteine: jeder benutzte Schluessel steht in DE (auch die zusammengesetzten aktion_, status_)
        roh = text("GrobBausteine.lua")
        de = set(sprachtabelle(roh, "DE"))
        kern = ohne_kommentare(roh)
        benutzt = set(re.findall(r'\bTF?\("(\w+)"[,)]', kern))
        benutzt |= {"aktion_" + a for a in ("im_ah_suchen", "preisverlauf", "limit_aendern", "liste_scannen", "zur_kaufliste", "zurueck")}
        benutzt |= {"status_" + a for a in re.findall(r"(?m)^  (\w+) = \{", kern[kern.index("GB.STATUS = {"):])[:8]}
        self.assertEqual(benutzt - de, set())

    def test_gleiche_aktionswoerter(self):
        roh = text("GrobBausteine.lua")
        de = roh[roh.index("local DE = {"):roh.index("local EN = {")]
        en = roh[roh.index("local EN = {"):roh.index("local texte = DE")]
        for k, d, e in (("im_ah_suchen", "Im AH suchen", "Search AH"), ("preisverlauf", "Preisverlauf", "Price history"),
                        ("limit_aendern", "Limit ändern", "Change limit"), ("liste_scannen", "Liste scannen", "Scan list")):
            self.assertIn('aktion_%s = "%s",' % (k, d), de)
            self.assertIn('aktion_%s = "%s",' % (k, e), en)
        # Markt nutzt die Woerter aus den Bausteinen, keine eigenen
        markt = ohne_kommentare(text("GrobMarkt.lua"))
        self.assertIn('GB.BaueAktion(pr, "im_ah_suchen"', markt)
        self.assertIn('GB.BaueAktion(pr, "limit_aendern"', markt)
        self.assertNotIn("Search AH", markt)

    def test_keine_zeichen_ausserhalb_der_spielschrift(self):
        # Friz Quadrata kennt diese Zeichen nicht; Status kommt als Textur im Text (ReadyCheck) plus Wort
        for name in MEINE:
            kern = ohne_kommentare(text(name))
            for z in ("✓", "✗", "⏸", "⏱", "◉", "−", "≈", "▓", "█", "■", "▨", "ⓘ", "🔍"):
                self.assertNotIn(z, kern, "%s: %s" % (name, z))
        status = ohne_kommentare(text("GrobBausteine.lua"))
        for t in ("ReadyCheck-Ready", "ReadyCheck-NotReady", "ReadyCheck-Waiting"):
            self.assertIn("Interface\\\\RaidFrame\\\\" + t, status)
        self.assertIn('text = T("status_" .. tostring(art))', status)        # nie nur Farbe: ohne Text das Wort der Art

    def test_item_klick_und_platzhalter(self):
        t = dict(funktionen(ohne_kommentare(text("GrobBausteine.lua"))))
        bau = t["GB.BaueItemZeile"]
        self.assertIn('RH.Sicher("GROB Item-Klick", GB.ItemKlick, self.item)', bau)
        klick = t["GB.ItemKlick"]
        self.assertIn('type(RH.Grob.ItemKlick) == "function"', klick)
        self.assertLess(klick.index("RH.Grob and"), klick.index("RH.Grob.ItemKlick(item)"))
        self.assertIn("GB.SetzeIcon(z.icon, item)", t["GB.FuelleItemZeile"])
        self.assertIn("GB.FRAGEZEICHEN", t["GB.SetzeIcon"])
        self.assertIn("GB.FRAGEZEICHEN = 134400", text("GrobBausteine.lua"))

    def test_nur_anzeige_kein_onupdate(self):
        for name in MEINE:
            kern = ohne_text(text(name))
            with self.subTest(name):
                self.assertNotIn("OnUpdate", kern)
                self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|hooksecurefunc|PlaceBid|PostAuction|"
                                          r"CancelAuction|StartCommoditiesPurchase|ConfirmCommoditiesPurchase")
                self.assertIsNone(re.search(KLASSEN, text(name)))
                p = pruefe(text(name))
                self.assertEqual(set(p.global_geschrieben), set())
        for funktion, abschnitt in funktionen(ohne_kommentare(text("GrobBausteine.lua"))):
            if "CreateFrame" in abschnitt or "CreateFontString" in abschnitt or "CreateTexture" in abschnitt:
                self.assertRegex(funktion.split(".")[-1], r"^Baue", funktion)

    def test_schnittstellen_nur_geprueft(self):
        """Andere Module nur ueber ihre RH.*-Schnittstellen, jede vorher auf Existenz geprueft (Brief)."""
        for name in MEINE:
            kern = ohne_kommentare(text(name))
            for modul, f in set(re.findall(r"\bRH\.(AH|Kauf|Grob|Liste)\.(\w+)\(", kern)):
                with self.subTest(datei=name, f=f):
                    self.assertRegex(kern, r'type\(RH\.%s\.%s\) == "function"' % (modul, f))
        # Sprung in die eine Kaufliste: Bereich am_ah, Reiter kaufen (Grob.lua)
        self.assertIn('RH.Grob.Springe("am_ah", "kaufen", { art = "vorrat" })', text("GrobVersorgung.lua"))
        self.assertIn('RH.Grob.Springe("am_ah", "kaufen", {})', text("GrobHandeln.lua"))
        grob = text("Grob.lua")
        if '{ "am_ah",' in grob:
            self.assertRegex(grob, r'\{ "am_ah", \{ "kaufen"')


class Marktprofil(unittest.TestCase):
    def test_was_ein_balken_ist(self):
        roh = text("GrobMarkt.lua")
        self.assertIn("Median der stündlichen Billigstpreise je Stück (öffentliche AH-Daten), kein Verkaufspreis", roh)
        self.assertIn("median of the hourly cheapest unit prices (public AH data), not a sale price", roh)
        self.assertNotIn("Verkaufspreis:", roh)
        # und so rechnet der Export: Stundenstaende (h) mit min_unit, Median je Tag
        quelle = Path(gm.__file__).read_text(encoding="utf8")
        self.assertIn("aufloesung='h' AND min_unit IS NOT NULL", quelle)
        self.assertIn("statistics.median(t)", quelle)
        self.assertIn('e["rn"] = heute', quelle)

    def test_profil_passt_in_760(self):
        """S2d: Itemseite in der ganzen Flaeche 760 x 500 (RH.Grob.Flaeche); Knopfzeile, zwei Spalten, englische Woerter bei 6,5 px."""
        roh = text("GrobMarkt.lua")
        self.assertRegex(roh, r"(?m)^local BREITE, HOEHE = 760, 500 ")
        namen = re.findall(r'GB\.BaueAktion\(pr, "\w+", function\(.*?\)\n.*?\n  end, (\w+)\)', roh, re.S)
        knoepfe = [zahl(roh, n) for n in namen]
        self.assertEqual(len(knoepfe), 4)                                          # Zurueck, Wowhead (S18), Im AH suchen, Limit aendern
        self.assertLessEqual(sum(knoepfe) + 4 + 4 + 3 * 8 + 200, 760)              # dazwischen der Kopf mit Name und Preis
        self.assertLessEqual(len("Wowhead") * 6.5 + 12, zahl(roh, "P_WOWHEAD"))
        for wort in ("Search AH", "Change limit", "Im AH suchen", "Limit ändern"):
            self.assertLessEqual(len(wort) * 6.5 + 12, zahl(roh, "P_KNOPF"), wort)
        self.assertLessEqual(zahl(roh, "P_LINKS"), 760 - 8 - 260)
        # Hoehe links: Kopf, Kacheln, Preisverlauf, Angebot, Tageszeit enden ueber 500 px
        oben = zahl(roh, "P_KOPF_HOCH") + 8 + zahl(roh, "KACHEL_HOCH") + 8
        verlauf = zahl(roh, "P_GRAPH_HOCH") + 4 + 12 + 2 + 12 + 32
        angebot = 14 + zahl(roh, "P_STUFEN") * zahl(roh, "ZEILE_HOCH") + 18 + 32
        self.assertLessEqual(oben + verlauf + 8 + angebot + 8 + 24 + 32, 500)

    def test_kuerzen_statt_ueberlappen(self):
        t = dict(funktionen(ohne_kommentare(text("GrobMarkt.lua"))))
        self.assertIn("GB.BaueTippText(eltern, vorlage)", t["BaueZeile"])
        self.assertIn("SetWordWrap(false)", t["BaueKopfZeile"])
        self.assertIn("GB.BaueTabelle(pr.angebotKarte", t["BaueProfil"])       # Preisstufen als Tabelle (kuerzt selbst)
        self.assertIn("GB.TippZeile(jetzt", t["BaueProfilKopf"])
        bt = dict(funktionen(ohne_kommentare(text("GrobBausteine.lua"))))["GB.BaueTippText"]
        self.assertIn("SetWordWrap(false)", bt)
        self.assertIn("IsTruncated", bt)

    def test_sprung_und_zurueck(self):
        t = dict(funktionen(ohne_kommentare(text("GrobMarkt.lua"))))
        self.assertIn('pcall(RH.Grob.NimmZustand, "markt")', t["NimmSprung"])
        self.assertIn("sprung == letzterSprung", t["NimmSprung"])
        self.assertIn("RH.Grob.Zurueck()", t["ProfilZurueck"])
        z = t["ZeichneMarkt"]
        self.assertLess(z.index("GB.Kampf()"), z.index("ZeichneSuche("))
        self.assertIn("local function ZeichneMarkt(p, reiter, sprung)", text("GrobMarkt.lua"))
        # genau ein AH-Aufruf je Klick
        suchen = t["ImAHSuchen"]
        self.assertEqual(suchen.count("RH.AH.Suche("), 1)
        self.assertNotIn("for ", suchen)

    def test_preisstufen_quellen(self):
        st = dict(funktionen(ohne_kommentare(text("GrobMarkt.lua"))))["Stufen"]
        self.assertLess(st.index("RH.AH.ScanFuer"), st.index("s.zeilen"))
        self.assertLess(st.index("s.zeilen"), st.index("kz.stufen"))
        self.assertIn("st.e ~= 1", st)                                     # eigene Stueck zaehlen nicht
        for f in ("bq", "bz", "stufen", "limit", "teile", "bedarf", "offenJetzt"):
            self.assertRegex(ohne_kommentare(text("GrobMarkt.lua")), r"\bkz\.%s\b" % f, f)


class VersorgungUndHandeln(unittest.TestCase):
    def test_vorrat_tabelle_mit_balken(self):
        # S2d: Vorrat ist eine GB.BaueTabelle; der Balken sitzt links in der Spalte Bestand, der Satz "6 da · 2 unterwegs ..." im Tooltip
        roh = text("GrobVersorgung.lua")
        t = dict(funktionen(ohne_kommentare(roh)))
        self.assertIn("GB.BaueBestandBalken(z, BALKEN_BREITE, false)", t["BaueVorratBalken"])
        self.assertIn("GB.FuelleBestandBalken(z.balken, r.balken)", t["ZeigeBalken"])
        self.assertIn("balken = { da = da, unterwegs = unterwegs, min = x.min, ziel = x.ziel, max = x.max }", t["ZeichneVorrat"])
        self.assertIn("GB.BestandText(balken)", t["ZeichneVorrat"])
        spalte = re.search(r'titel = T\("spalte_bestand"\), art = "zahl", breite = (\d+)', t["BaueVersorgung"])
        self.assertGreaterEqual(int(spalte.group(1)), zahl(roh, "BALKEN_BREITE") + 4 + 3 * 7)      # Balken und dreistellige Zahl

    def test_einkauf_und_kaufen_ohne_eigene_liste(self):
        v = dict(funktionen(ohne_kommentare(text("GrobVersorgung.lua"))))["ZeichneEinkauf"]
        self.assertIn("GB.FuelleTabelle(p.heute, heute,", v)
        self.assertIn("p.zurKaufliste:Show()", v)
        # S2d: Handeln > Kaufen zeigt keine eigene Liste, nur Kacheln (Posten, Kosten, unter dem Limit) und den Knopf zur Kaufliste
        h = dict(funktionen(ohne_kommentare(text("GrobHandeln.lua"))))
        self.assertIn("GB.FuelleKachelReihe(kauf.reihe,", h["ZeichneKaufen"])
        self.assertIn("k.knopf:Show()", h["ZeichneKaufen"])
        self.assertNotIn("FuelleTabelle", h["ZeichneKaufen"])
        self.assertLess(h["ZeichneHandeln"].index('reiter == "kaufen"'), h["ZeichneHandeln"].index("ZeichneListe("))

    def test_drei_betraege_in_verkauf_und_chancen(self):
        """S2d (Gestaltung-Regeln Abschnitt 8): wie die Seite eigene Geldspalten (Verkaufen: ab, Potenzial; Chancen: Einsatz,
        Zielerloes, Potenzial); das Wort "Gewinn" verbietet die Seite."""
        roh = text("GrobHandeln.lua")
        plan = re.search(r"(?ms)^local PLAN = \{(.*?)^\}", roh).group(1)
        teile = dict(re.findall(r"(?ms)^  (\w+) = \{(.*?)^  \},", plan))
        self.assertEqual(re.findall(r'\{ "(\w+)", "geld"', teile["verkaufen"]), ["spalte_einstand", "spalte_markt", "spalte_ab", "spalte_potenzial"])
        self.assertEqual(re.findall(r'\{ "(\w+)", "geld"', teile["chancen"]), ["spalte_einsatz", "spalte_zielerloes", "spalte_potenzial"])
        self.assertNotRegex(roh[roh.index("local DE = {"):roh.index("local EN = {")], r'= "Gewinn"')


def rauchtest(locale):
    r = subprocess.run([str(LUA), str(RAUCH), str(QUELLE), locale], capture_output=True, text=True, timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return buchstaben(dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z))


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = rauchtest("enUS")
        cls.de = rauchtest("deDE")

    def test_verlauf_arten(self):
        w = self.en
        self.assertEqual(w["verlauf.balken.art"], "balken")
        text_ = w["verlauf.balken.text"]
        for teil in ("Price history 14 days · per unit", "35g 35s", "18g 00s", "today (2 of 24 h)", "My limit 35g 35s 33c"):
            self.assertIn(teil, text_)
        self.assertEqual(w["verlauf.balken.luecke5"], "true/false")           # Luecke: Marke ja, Balken nein
        self.assertIn("no hourly data on this day", w["verlauf.balken.tipp5"])
        self.assertIn("(2 hourly snapshots)", w["verlauf.balken.tipp14"])
        self.assertEqual(w["verlauf.punkt.art"], "punkt")
        self.assertRegex(w["verlauf.punkt.satz"], r"^Only one daily value: 35g 40s on \d\d\.\d\d\. \(2 hourly snapshots\)$")
        self.assertEqual(w["verlauf.punkt.balken"], "false")
        self.assertEqual(w["verlauf.leer.art"], "leer")
        self.assertIn("no public hourly snapshot", w["verlauf.leer.satz"])
        self.assertEqual(w["verlauf.ausser.art"], "balken")
        self.assertIn("outside the axis", w["verlauf.ausser.limit"])
        d = self.de
        self.assertRegex(d["verlauf.punkt.satz"], r"^Nur ein Tageswert: 35g 40s am \d\d\.\d\d\. \(2 Stundenstände\)$")
        self.assertIn("heute (2 von 24 Std.)", d["verlauf.balken.text"])
        self.assertIn("35g 35s", d["verlauf.balken.text"])               # Achse nach GB.Kurz (Geldregel)

    def test_balkentext_und_betraege(self):
        self.assertEqual(self.de["balken.text"], "6 da · 2 unterwegs · Mindest 4 · Ziel 10")
        self.assertEqual(self.de["balken.ohne_min"], "6 da · 2 unterwegs · Ziel 10")
        self.assertEqual(self.en["balken.text"], "6 in stock · 2 on the way · minimum 4 · target 10")
        drei = self.de["drei.verlust"].split(" | ")
        self.assertEqual(len(drei), 3)
        self.assertIn("-70g 71s", drei[0])
        self.assertIn("~64g 10s", drei[1])
        self.assertIn("-6g 61s Potenzial", drei[2])                     # Potenzial, kein Gewinn/Verlust (Gestaltung-Regeln Abschnitt 6)
        self.assertIn("+6g 00s Potenzial", self.de["drei.unbekannt"])
        for a in (self.de, self.en):
            self.assertNotRegex(a["drei.verlust"] + a["drei.unbekannt"], r"Gewinn|Verlust|profit|loss")
        self.assertIn("+6g 00s potential", self.en["drei.unbekannt"])
        self.assertEqual(self.de["drei.unbekannt"].count("?"), 2)
        self.assertIn("unter Limit", self.de["status.ok"])
        self.assertIn("ReadyCheck-Ready", self.de["status.ok"])
        self.assertEqual(self.en["aktionen"], "Search AH|Price history|Change limit|Scan list")
        self.assertEqual(self.de["achse"], "35g 40s|1g 21s|52s")

    def test_marktprofil(self):
        w = self.en
        self.assertEqual(w["markt.profil.ok"], "true")
        self.assertEqual(w["markt.profil.sichtbar"], "true/false")
        p = w["markt.profil.text"]
        for teil in ("Flask of the Titans", "Price now 35g 35s 33c (cheapest listing,", "+61 % vs. 14 days · expensive", "130 on offer",
                     "not a sale price", "your limit 35g 35s 33c", "public order book · 6 h ago", "Market", "On offer", "22g 00s",
                     "for your 2", "1c above", "For your 2: 70g 70s 66c", "3 below your limit", "≤ 35g 35s 33c",
                     "2 in stock · 0 on the way · minimum 4 · target 8", "Selling: not planned"):
            self.assertIn(teil, p, teil)
        self.assertNotIn("Normal", p)
        self.assertIn("Only one daily value: 1g 70s on", w["markt.punkt.text"])
        self.assertIn("No price tiers", w["markt.punkt.text"])
        self.assertIn("No history:", w["markt.leer.text"])
        self.assertEqual(w["markt.liste.sichtbar"], "false/true")
        self.assertIn("Für deine 2: 70g 70s 66c", self.de["markt.profil.text"])
        self.assertIn("Markt 22g 00s", self.de["markt.profil.text"])
        self.assertNotIn("Normalpreis", self.de["markt.profil.text"])

    def test_versorgung_und_handeln(self):
        w = self.en
        self.assertEqual(w["vorrat.ok"], "true")
        self.assertIn("2 in stock · 0 on the way · minimum 4 · target 8", w["vorrat.text"])
        self.assertIn("| 6 | 212g 10s | ", w["vorrat.text"])                         # S2d: fehlt und bis Ziel als Spalten
        self.assertIn("to target 140g", w["vorrat.text"])                              # Kachel "Rest kostet": bis Ziel (kurz)
        self.assertIn("Supply items in the buy list: 1", w["einkauf.text"])
        self.assertIn("To buy list (1)", w["einkauf.text"])
        self.assertEqual(w["einkauf.knopf"], "true")
        # S2d: Kaufen als Kacheln (Posten, Kosten zusammen, unter dem Limit) und Knopf; Verkaufen und Chancen mit eigenen Geldspalten
        self.assertIn("Items in the buy list | 2", w["kaufen.text"])
        self.assertIn("To buy list (2)", w["kaufen.text"])
        self.assertIn("| 9g 00s | 6g 00s |", w["verkaufen.text"])                       # ab (genau), Potenzial
        self.assertIn("| 3g 00s | 2g 50s | -50s |", w["chancen.text"])                  # Einsatz, Zielerloes, Potenzial
        self.assertEqual(w["gesprungen"], "am_ah/kaufen/vorrat,am_ah/kaufen/nil")
        self.assertIn("Zur Kaufliste (1)", self.de["einkauf.text"])


if __name__ == "__main__":
    unittest.main()
