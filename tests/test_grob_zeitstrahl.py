"""Zeitstrahl im Spiel (S12): Export handel\\grobexport\\zeitstrahl.py und der Reiter Analysen › Zeitstrahl in GrobAnalysen.lua.

Export (Fassung 2): 90 Tage, Felder und Kuerzel, Text in der Spielsprache aus den Feldern der Marke (item_name, titel_en), Gold je
Charakter als kurze Zeichenkette, Summe und Lagerwert nur fuer die Tage vor dem Kopf (vs, vl), Marken je Tag und Art ohne Buendel (das
Addon buendelt nach dem Filter), Deckel nach Bytes (die neuesten bleiben, mab), schlimmster Fall unter dem Budget, gleiche Daten ->
gleiche Bytes, Ende zu Ende mit Datenbank, kein Abschnitt ohne Daten, nichts doppelt zum Kopf.
Lua (mit lua5.1, sonst uebersprungen): Rauchtest mit den Attrappen aus tests\\test_grob_bereiche_ags.py in Deutsch und Englisch
(6,5 px je Zeichen): Kacheln und Filter in 760 x 500 ohne Ueberlappung, Knopf der Ereignisse in der Breite, Marken in der Flaeche,
Zeichnen baut nichts neu, im Kampf nichts, Zeitraum 7/30/90 mit Buendeln wie die Seite, Ereignislinien, Filter nach Art
(Aufklappliste), Linien ein und aus (auch alle aus: leerer Zustand), Vermoegen, Summe vor dem Kopf aus vs, Tooltip einer Marke und
eines gemischten Buendels, Fassung 1 (mix) laeuft weiter, ohne Abschnitt ein ruhiger Satz. Lua liest nur Feldnamen, die der Export schreibt.
"""

import datetime
import re
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from handel import addon_export as ae
from handel import kopfdaten, sprache
from handel.auswertung import zeitstrahl as zs
from handel.grobexport import zeitstrahl as gz
from tests import hilfe
from tests.test_grob_bereiche_ags import HARNESS
from tests.test_grob_fenster import QUELLE, ohne_kommentare, sprachtabelle, text
from tests.test_grob_kalender import LUA

G = 10000
HEUTE = datetime.date(2026, 12, 3)
JETZT = int(time.mktime(HEUTE.timetuple())) + 15 * 3600


def tage(n=30, heute=HEUTE):
    return [heute - datetime.timedelta(days=n - 1 - i) for i in range(n)]


def marke(art, tag, charakter="Tom Eiche-PvP", titel="X", wert=1, geschaetzt=None, gold=None, symbol=None, bild=None, runde_art=None, zeit=0,
          titel_en=None, item=None, item_name=None, stueck=None, rezepte=None):
    return dict(art=art, tag=tag.isoformat() if isinstance(tag, datetime.date) else tag, zeit=zeit, charakter=charakter,
                name=zs.name_von(charakter) if charakter else "", symbol=symbol, bild=bild, qualitaet=None, titel=titel,
                titel_en=titel if titel_en is None else titel_en, zeilen=[], geschaetzt=geschaetzt, gold=gold, wert=wert, schwelle=None,
                runde_art=runde_art, item=item, item_name=item_name, stueck=stueck, rezepte=rezepte)


def handel(art, tag, name, stueck, kupfer, **kw):
    vor = {"verkauf": ("verkauft", "sold"), "kauf": ("gekauft", "bought")}[art]
    return marke(art, tag, titel="%s: %s ×%d" % (vor[0], name, stueck), titel_en="%s: %s ×%d" % (vor[1], name, stueck), wert=kupfer,
                 gold=kupfer if art == "verkauf" else -kupfer, symbol="aktion_" + ("verkaufen" if art == "verkauf" else "kaufen"), item=1,
                 item_name=name, stueck=stueck, **kw)


def daten(gold=None, marken=(), n=30, summe=None, lager=None):
    t = tage(n)
    gold = gold or {}
    return dict(tage=t, linien=dict(charaktere=[dict(schluessel=s, name=zs.name_von(s)) for s in sorted(gold)], gold=gold,
                                    summe=summe or [None] * n, lager=lager or [None] * n),
                marken=list(marken))


class Export(unittest.TestCase):
    def test_felder_und_kuerzel(self):
        t = tage()
        gold = {"Tom Eiche-PvP": [None] + [i * 12345 * G // 100 for i in range(29)], "Lager Dienst-PvP": [5 * G] * 30}
        m = [handel("kauf", t[-2], "Black Lotus", 8, 149 * G, bild=134202),
             handel("kauf", t[-2], "Dreamfoil", 60, 29 * G, bild=134204),
             marke("dungeon", t[-1], titel="Scholomance ×2", geschaetzt=24 * G, wert=2, symbol="instanz_scholomance", runde_art="dungeon"),
             marke("dungeon", t[-1], titel="Dire Maul", geschaetzt=3 * G, wert=1, symbol="instanz_dungeon", runde_art="dungeon"),
             marke("sammeln", t[-1], titel="Fisch: viel gesammelt", titel_en="Fish: big haul", geschaetzt=51 * G, symbol="taetigkeit_angeln",
                   runde_art="angeln"),
             marke("rezept", t[-3], charakter="Fremd-PvP", titel="Rezept gelernt: Arcanite Reaper", titel_en="Recipe learned: Arcanite Reaper",
                   wert=1, symbol="beruf_blacksmithing", rezepte=["Arcanite Reaper"]),
             handel("verkauf", t[0], "Thorium Poleaxe", 7, 102 * G, bild=135128)]
        with sprache.mit_sprache("en"):
            a = gz.abschnitt(daten(gold, m))
        self.assertEqual((a["v"], a["n"], a["ab"], a["alle"]), (2, 30, t[0].isoformat(), 7))
        self.assertEqual(a["c"], ["Tom Eiche", "Lager Dienst"])                         # der reichste zuerst
        self.assertTrue(a["g"][0].startswith(",0,123,"))                                   # erster Tag ohne Stand, ganzes Gold
        self.assertEqual(len(a["g"][0].split(",")), 30)
        self.assertEqual(a["g"][1], ",".join(["5"] * 30))
        self.assertFalse({"vs", "vl", "mab"} & set(a))                                     # 30 Tage: alles im Kopf, nichts weggefallen
        je = {(e["d"], e["a"]): e for e in a["m"]}
        kauf = je[(29, "kauf")]
        self.assertEqual((kauf["k"], kauf["b"], kauf["t"], kauf["w"], kauf["n"], kauf["t2"]), (1, 134202, "Black Lotus ×8", 149 * G, 2, "Dreamfoil ×60"))
        self.assertNotIn("s", kauf)                                                        # mit Bild kein Symbol
        dung = je[(30, "dungeon")]
        self.assertEqual((dung["s"], dung["t"], dung["w"], dung["n"]), ("instanz_scholomance", "Scholomance ×2", 24 * G, 2))
        self.assertEqual(je[(30, "sammeln")]["t"], "Fish: big haul")
        self.assertEqual(je[(30, "sammeln")]["s"], "taetigkeit_angeln")
        rez = je[(28, "rezept")]
        self.assertEqual((rez.get("k"), rez["cn"], rez["t"]), (None, "Fremd", "Recipe: Arcanite Reaper"))   # nicht unter den vier: Name
        self.assertEqual(je[(1, "verkauf")]["w"], 102 * G)
        self.assertEqual(je[(1, "verkauf")]["t"], "Thorium Poleaxe ×7")                    # der Name, ohne "sold:" (die Art sagt das)
        self.assertEqual([e["d"] for e in a["m"]], sorted(e["d"] for e in a["m"]))         # nach Tag
        self.assertEqual([e["a"] for e in a["m"] if e["d"] == 30], ["sammeln", "dungeon"])  # Reihenfolge der Seite (zeitstrahl.ARTEN)
        with sprache.mit_sprache("de"):
            de = gz.abschnitt(daten(gold, m))
        self.assertIn("Fisch: viel gesammelt", [e["t"] for e in de["m"]])
        self.assertIn("Rezept: Arcanite Reaper", [e["t"] for e in de["m"]])

    def test_text_aus_feldern_und_rueckfall(self):
        with sprache.mit_sprache("en"):
            self.assertEqual(gz.text(marke("herstellen", HEUTE, titel="hergestellt: Elixir ×40", titel_en="crafted: Elixir ×40", item=3,
                                           item_name="Elixir", stueck=40)), "Elixir ×40")
            self.assertEqual(gz.text(marke("drop", HEUTE, titel="Righteous Orb", item=12811, item_name="Righteous Orb", stueck=1)), "Righteous Orb")
            self.assertEqual(gz.text(marke("rezept", HEUTE, titel="3 Rezepte gelernt", titel_en="3 recipes learned", wert=3,
                                           rezepte=["A", "B", "C"])), "3 recipes learned")
            self.assertEqual(gz.text(marke("dungeon", HEUTE, titel="Scholomance ×2")), "Scholomance ×2")
            # Marken ohne die neuen Felder (aeltere Rechnung): Rueckfall auf den Titel bzw. die Ware
            alt = marke("sammeln", HEUTE, titel="Erz: viel gesammelt", runde_art="bergbau")
            alt["titel_en"] = None
            self.assertEqual(gz.text(alt), "Ore: big haul")
        with sprache.mit_sprache("de"):
            self.assertEqual(gz.text(marke("rezept", HEUTE, wert=2, rezepte=["A", "B"])), "2 Rezepte gelernt")
            self.assertEqual(gz.text(marke("verkauf", HEUTE, titel="verkauft: X ×2", titel_en="sold: X ×2")), "verkauft: X ×2")

    def test_keine_buendel_im_export(self):
        """Mehr als drei Arten an einem Tag: der Export schreibt je Art eine Gruppe (kein "mix"); das Addon buendelt nach dem Filter."""
        t = tage()
        m = [marke(a, t[-1], titel="T %s" % a, symbol=zs.ART_SYMBOL.get(a), runde_art="bergbau" if a == "sammeln" else None)
             for a in ("herstellen", "kauf", "dungeon", "sammeln")]
        a = gz.abschnitt(daten({}, m))
        self.assertEqual([e["a"] for e in a["m"]], ["sammeln", "dungeon", "kauf", "herstellen"])
        self.assertTrue(all("s" not in e for e in a["m"]))                                  # Standardsymbol der Art: nicht exportiert
        self.assertNotIn("mix", {e["a"] for e in a["m"]})

    def test_summe_und_lager_nur_vor_dem_kopf(self):
        self.assertEqual(gz.KOPF_TAGE, max(kopfdaten.ZEITRAEUME))
        n = gz.TAGE
        summe = [None] * 10 + [(1000 + i) * G for i in range(n - 10)]
        lager = [None] * n
        lager[50] = 77 * G
        a = gz.abschnitt(daten({"A-R": [G] * n}, [], n=n, summe=summe, lager=lager))
        self.assertEqual(len(a["vs"].split(",")), n - gz.KOPF_TAGE)
        self.assertTrue(a["vs"].startswith(",,,,,,,,,,1000,1001,"))
        self.assertEqual(a["vl"].split(",")[50], "77")
        self.assertNotIn("vl", gz.abschnitt(daten({"A-R": [G] * n}, [], n=n, summe=summe))) # kein Lagerwert vor dem Kopf: kein vl
        self.assertEqual(len(a["g"][0].split(",")), n)

    def test_deckel_nach_bytes(self):
        t = tage(gz.TAGE)
        gold = {"C%d-R" % i: [i * G] * gz.TAGE for i in range(7)}
        lang = "Ein sehr langer Itemname mit Zusatz der Macht"
        m = [handel(a, d, lang + " %d" % j, 200, 9999 * G, bild=135128, zeit=j) for d in t for a in ("verkauf", "kauf") for j in range(4)]
        a = gz.abschnitt(daten(gold, m, n=gz.TAGE))
        self.assertEqual(a["c"], ["C6", "C5", "C4", "C3"])
        self.assertEqual(a["alle"], len(m))
        self.assertEqual(a["m"][-1]["d"], gz.TAGE)                                          # die neuesten Tage bleiben
        self.assertLess(len(a["m"]), 2 * gz.TAGE)
        self.assertEqual(a["mab"], a["m"][0]["d"] + 1 if a["m"][0]["a"] == "kauf" else a["m"][0]["d"])
        b = ae.groessen({"zeitstrahl": a})["abschnitte"]["zeitstrahl"]["bytes"]
        self.assertLessEqual(b, gz.BUDGET["zeitstrahl"] - gz.RESERVE + 20)                  # mab kommt nach dem Messen dazu
        self.assertEqual(gz._groesse(a), b)                                                 # die eigene Messung ist die von addon_export

    def test_schlimmster_fall_unter_budget(self):
        """90 Tage, 4 Charaktere mit sechsstelligem Gold, Summe und Lagerwert vor dem Kopf siebenstellig, je Tag alle sieben Arten mit
        langen Texten, Wert, Zahl und zwei weiteren Texten, Marken fremder Charaktere (Name statt Platz): unter BUDGET (10000)."""
        n = gz.TAGE
        t = tage(n)
        gold = {"Charaktername%d-R" % i: [(999990 + i) * G] * n for i in range(4)}
        lang = "Ein sehr langer Itemname mit Zusatz der Macht"
        m = []
        for d in t:
            for art in zs.ARTEN:
                for j in range(5):
                    m.append(marke(art, d, charakter="Fremder Langername-R", titel="%s: %s" % (art, lang), titel_en="%s: %s en" % (art, lang),
                                   wert=9999999999, gold=9999999999, geschaetzt=9999999999, bild=9999999, zeit=j, item=99999,
                                   item_name=lang + " %d" % j, stueck=200, rezepte=[lang] * 2))
        for s in ("de", "en"):
            with sprache.mit_sprache(s):
                a = gz.abschnitt(daten(gold, m, n=n, summe=[9999999 * G] * n, lager=[9999999 * G] * n))
            b = ae.groessen({"zeitstrahl": a})["abschnitte"]["zeitstrahl"]["bytes"]
            self.assertLess(b, gz.BUDGET["zeitstrahl"], s)
            self.assertGreater(b, 9000)                                                     # wirklich der schlimme Fall
            self.assertIn("mab", a)

    def test_gleiche_daten_gleiche_bytes(self):
        t = tage()
        m = [handel("kauf", t[-1], "A", 1, 30 * G), handel("kauf", t[-1], "B", 1, 30 * G)]
        eins = ae._lua(gz.abschnitt(daten({"A-R": [G] * 30}, m)))
        zwei = ae._lua(gz.abschnitt(daten({"A-R": [G] * 30}, list(reversed(m)))))
        self.assertEqual(eins, zwei)

    def test_texte_gekuerzt(self):
        self.assertEqual(len(gz._kurz("x" * 80)), gz.TEXT)

    def test_ohne_alles_kein_abschnitt(self):
        self.assertIsNone(gz.abschnitt(daten({}, [])))


class MitDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("grob_zeitstrahl")
        self.addCleanup(hilfe.raeume_auf, self.con, self.ordner)
        hilfe.feste_uhr(self, JETZT)
        with self.con as c:
            for ch, tag, k in (("Tom Eiche-PvP", "2026-11-30", 100 * G), ("Tom Eiche-PvP", "2026-12-02", 150 * G), ("Lager Dienst-PvP", "2026-12-02", 10 * G)):
                z = int(time.mktime(datetime.date.fromisoformat(tag).timetuple())) + 12 * 3600
                c.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES ('syndicator',?,?,?,?)", (ch, z, k, z))

    def test_ende_zu_ende(self):
        a = gz.abschnitte(self.con, self.k, JETZT, {"runden": []})["zeitstrahl"]
        self.assertEqual((a["n"], a["ab"]), (90, (HEUTE - datetime.timedelta(days=89)).isoformat()))
        self.assertEqual(a["c"], ["Tom Eiche", "Lager Dienst"])
        self.assertTrue(a["g"][0].endswith(",100,100,150,150"))
        self.assertEqual(len(a["g"][0].split(",")), 90)
        self.assertEqual(a["m"], [])
        # nichts doppelt: Summe und Lagerwert der letzten 30 Tage stehen im Kopf; davor gab es keinen Stand, also auch kein vs/vl
        self.assertFalse({"summe", "lager", "l", "s", "vs", "vl"} & set(a))
        kopf = kopfdaten.tageswerte(self.con, JETZT, max(kopfdaten.ZEITRAEUME))
        self.assertEqual(kopf[0]["datum"].isoformat(), (HEUTE - datetime.timedelta(days=gz.KOPF_TAGE - 1)).isoformat())   # die letzten 30 Tage
        self.assertEqual(len(kopf), gz.KOPF_TAGE)

    def test_ohne_daten_nichts(self):
        con, k, ordner = hilfe.neue_db("grob_zeitstrahl_leer")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        self.assertEqual(gz.abschnitte(con, k, JETZT, {"runden": []}), {})

    def test_fehler_kostet_nur_den_abschnitt(self):
        from unittest import mock
        with mock.patch("handel.auswertung.zeitstrahl.zeitstrahl", side_effect=RuntimeError("kaputt")):
            self.assertEqual(gz.abschnitte(self.con, self.k, JETZT, {}), {})


# ---------------------------------------------------------------------------
# Lua
# ---------------------------------------------------------------------------

DATEI = "GrobAnalysen.lua"


class Lua(unittest.TestCase):
    def test_liest_nur_exportierte_felder(self):
        kern = ohne_kommentare(text(DATEI))
        teil = kern[kern.index("local function ZsZahl("):kern.index("local function ZeichneAnalysen(")]
        felder_e = set(re.findall(r"\be\.(\w+)", teil)) | set(re.findall(r"\bg\.(\w+)", teil)) - {"knoepfe", "schluessel"}
        felder_e |= {"t%d" % i for i in range(2, 4)}
        felder_zs = set(re.findall(r"\bzs\.(\w+)", teil))
        export = {"d", "a", "k", "s", "b", "t", "w", "n", "cn", "t2", "t3"}
        self.assertLessEqual(felder_e, export)
        self.assertLessEqual(felder_zs, {"v", "ab", "n", "c", "g", "vs", "vl", "m", "mab", "alle"})
        self.assertLessEqual(set(re.findall(r"\bkt\.(\w+)", teil)), {"von", "g", "l", "n", "z"})     # kopf.tage (kopfdaten.abschnitt)

    def test_wie_die_seite(self):
        """Zeitraeume, Arten, Buendelregeln und Wörter der Arten wie auswertung.zeitstrahl und die Seite."""
        from handel.fenster import zeitstrahlseiten as zsp
        roh = text(DATEI)
        self.assertEqual(re.search(r"ZEITRAEUME = \{ ([\d, ]+) \}", roh).group(1), ", ".join(str(z[2]) for z in zsp.ZEITRAUM if z[2]))
        self.assertEqual(re.findall(r'"(\w+)"', re.search(r'ARTEN = \{ (".*?)\}', roh).group(1)), list(zs.ARTEN))
        self.assertIn("BUENDEL_LANG = %d," % zs.BUENDEL_LANG, roh)
        self.assertIn("BUENDEL_MAX = %d," % zs.BUENDEL_MAX, roh)
        de = sprachtabelle(roh, "DE")
        for a in zs.ARTEN:
            self.assertEqual(re.search(r'(?m)^  za_%s = "(.*)",$' % a, roh).group(1), zs.ART_NAME[a])
        self.assertEqual(re.search(r'(?m)^  zs_verm = "(.*)",$' % (), roh).group(1), "Vermögen")
        self.assertIn("zs_arten", de)
        self.assertEqual(gz.TAGE, max(z[2] for z in zsp.ZEITRAUM))

    def test_texte_in_beiden_sprachen(self):
        roh = text(DATEI)
        de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
        neu = [k for k in de if k.startswith(("zs_", "za_", "zw_"))]
        self.assertGreater(len(neu), 20)
        self.assertEqual(set(neu), {k for k in en if k.startswith(("zs_", "za_", "zw_"))})
        for a in zs.ARTEN:
            self.assertIn("za_" + a, neu)

    def test_kein_tool_mehr(self):
        """O12: sichtbare Texte sagen "Programm"/"program", nicht "Tool"."""
        from tests.test_name_programm import sichtbar_tool
        self.assertEqual(sichtbar_tool(text(DATEI)), [])

    def test_bauen_und_zeichnen_getrennt(self):
        from tests.test_grob_fenster import funktionen
        for name, abschnitt in funktionen(ohne_kommentare(text(DATEI))):
            if not re.match(r"(Baue|Zeichne)?Zs|BaueZeitstrahl|ZeichneZeitstrahl", name):
                continue
            if re.search(r"CreateFrame|CreateTexture|CreateFontString|GB\.Baue", abschnitt):
                self.assertRegex(name, r"^Baue", name)
            if ":Show()" in abschnitt:
                self.assertRegex(name, r"^Zeichne", name)
        self.assertNotIn("OnUpdate", ohne_kommentare(text(DATEI)))


ZUSATZ = r"""
assert(loadfile(ordner .. "/GrobSymbole.lua"))("RobsHandel", RH)
local tipp = {}
GameTooltip.AddLine = function(self, s) table.insert(tipp, tostring(s)) end
GameTooltip.SetText = function(self, s) tipp = { tostring(s) } end
local TAG = 86400
local mittag = os.time({ year = os.date("*t").year, month = os.date("*t").month, day = os.date("*t").day, hour = 12 })
local mitternacht = os.time({ year = os.date("*t").year, month = os.date("*t").month, day = os.date("*t").day, hour = 0 })
local function Kopf()
  local g, l = {}, {}
  for i = 1, 30 do
    g[i] = (i < 3) and -1 or (8000000 + i * 250000)
    l[i] = (i < 20) and -1 or (3000000 + i * 10000)
  end
  return { v = 1, tage = { von = mitternacht - 29 * TAG, n = 30, z = { 7, 14, 30 }, g = g, l = l } }
end
-- Fassung 2: 90 Tage, Gruppen je Tag und Art. Jeden Tag ein Kauf (17 Marken), jeden dritten ein Dungeon (4), jeden siebten Sammeltag,
-- Drop und Verkauf, am letzten Tag ein Rezept eines fremden Charakters.
local function Zeitstrahl()
  local g1, g2, g3, vs, vl = {}, {}, {}, {}, {}
  for i = 1, 90 do
    g1[i] = tostring(800 + i * 20)
    g2[i] = (i < 70) and "" or tostring(i)
    g3[i] = (i < 84) and "" or tostring(100 + i)
  end
  for i = 1, 60 do
    vs[i] = (i < 5) and "" or tostring(500 + i)
    vl[i] = ""
  end
  local m = {}
  for d = 1, 90 do
    if d % 7 == 0 then
      table.insert(m, { d = d, a = "sammeln", k = 1, s = "taetigkeit_angeln", t = "Fish: big haul", w = 522348 })
    end
    if d % 3 == 0 then
      table.insert(m, { d = d, a = "dungeon", k = 2, s = "instanz_scholomance", t = "Scholomance", w = 245794, n = 4, t2 = "The Shaper's Terrace" })
    end
    if d % 7 == 0 then
      table.insert(m, { d = d, a = "drop", k = 1, b = 136007, t = "Essence of Water ×6", w = 402460, n = 2, t2 = "Arcane Crystal" })
      table.insert(m, { d = d, a = "verkauf", k = 2, b = 135128, t = "Thorium Poleaxe ×5", w = 805166 })
    end
    table.insert(m, { d = d, a = "kauf", k = 1, b = 134202, t = "Black Lotus ×8", w = 1493520, n = 17, t2 = "Flask of the Titans ×4", t3 = "Dreamfoil ×190" })
  end
  table.insert(m, { d = 90, a = "rezept", cn = "Fremd", t = "Recipe: Arcanite Reaper", w = 1 })
  return { v = 2, ab = os.date("%Y-%m-%d", mittag - 89 * TAG), n = 90, c = { "Tom Eiche", "Lager Dienst Langer Name", "Tom Eichenlaub" },
           g = { table.concat(g1, ","), table.concat(g2, ","), table.concat(g3, ",") }, vs = table.concat(vs, ","), vl = table.concat(vl, ","),
           m = m, alle = 250 }
end
-- Fassung 1 (bis 0.38.0): 30 Tage, Buendel "mix" schon im Export
local function ZeitstrahlV1()
  local g1 = {}
  for i = 1, 30 do g1[i] = tostring(800 + i * 20) end
  local m = {}
  for d = 1, 30 do
    table.insert(m, { d = d, a = "kauf", k = 1, b = 134202, t = "Black Lotus ×8", w = 1493520, n = 17, t2 = "Flask of the Titans ×4" })
    if d % 7 == 0 then
      table.insert(m, { d = d, a = "mix", k = 1, t = "Gathering day: Fish: big haul", n = 7, t2 = "Drop: Essence of Water ×6" })
    end
  end
  return { v = 1, ab = os.date("%Y-%m-%d", mittag - 29 * TAG), n = 30, c = { "Tom Eiche" }, g = { table.concat(g1, ",") }, m = m, alle = 88 }
end
local function Eintrag(a, wert)
  for _, k in ipairs(a.knoepfe) do
    if k._shown and k.eintrag and k.eintrag.wert == wert then k._scripts.OnClick(k) end
  end
end
local function Marken(p, name)
  local r = p.zeitstrahl
  local gx, gy, gw, gh = Rechteck(r.graph)
  local zahl, raus, erste, buendel = 0, 0, nil, nil
  for _, m in ipairs(r.marken) do
    if m._shown then
      zahl = zahl + 1
      local pt = m._punkte.CENTER
      local x, y = gx + pt[4], gy + gh - pt[5]
      if x < 0 or x > 760 or y < gy - 44 - 0.5 or y > gy + gh + 0.5 then raus = raus + 1 end
      erste = erste or m
      if m.zeichen._shown and not m.bild._shown then buendel = m end
    end
  end
  Aus(name .. ".marken", zahl)
  Aus(name .. ".marken_raus", raus)
  local stiele = 0
  for _, st in ipairs(r.stiele) do
    if st._shown then stiele = stiele + 1 end
  end
  Aus(name .. ".stiele", stiele)
  local breit = 0
  for _, l in ipairs(r.legende) do
    if l.text._shown then breit = math.max(breit, l.x) end
  end
  Aus(name .. ".legende", breit)
  Aus(name .. ".graph", r.graph._shown and "an" or "aus")
  Aus(name .. ".leer", r.leer._shown and "an" or "aus")
  Aus(name .. ".hinweis", r.hinweis._shown and tostring(r.hinweis._text) or "")
  Aus(name .. ".knopf", r.artKnopf._shown and tostring(r.artKnopf.text._text) or "")
  Aus(name .. ".knopf_rechts", r.artKnopf._shown and math.floor((r.artKnopf.lx or 0) + (r.artKnopf._w or 0) + 0.5) or 0)
  local zeichen = 0
  for _, l in ipairs(r.graph.reihen) do
    for _, s in ipairs(l.striche) do
      if s._shown then zeichen = zeichen + 1 end
    end
  end
  Aus(name .. ".striche", zeichen)
  if erste then
    erste._shown = true
    erste._scripts.OnEnter(erste)
    Aus(name .. ".tipp", table.concat(tipp, " / "))
  end
  if buendel then
    buendel._scripts.OnEnter(buendel)
    Aus(name .. ".btipp", table.concat(tipp, " / "))
  end
  local letzt = nil
  for _, f in ipairs(r.graph.felder) do
    if f._shown then letzt = f end
  end
  Aus(name .. ".tagtipp", tostring(letzt and letzt.tipp))
  Aus(name .. ".tagtipp10", tostring(r.graph.felder[10]._shown and r.graph.felder[10].tipp))
end
RH.daten = { erzeugt = JETZT - 600, quittung = JETZT - 700, kopf = Kopf(), zeitstrahl = Zeitstrahl() }
Marken(Neu("analysen", "zeitstrahl", "zs"), "zs")
Marken(Mit("analysen", "zeitstrahl", "zs.7", function(p) Knopf(p.zeitstrahl.filter, "7") end), "zs.7")
Marken(Mit("analysen", "zeitstrahl", "zs.90", function(p) Knopf(p.zeitstrahl.filter, "90") end), "zs.90")
Marken(Mit("analysen", "zeitstrahl", "zs.30", function(p) Knopf(p.zeitstrahl.filter, "30") end), "zs.30")
-- Filter nach Art: Aufklappliste oeffnen, Kauf ausblenden (7 Tage), dann alle wieder zeigen
Marken(Mit("analysen", "zeitstrahl", "zs.ohne_kauf", function(p)
  Knopf(p.zeitstrahl.filter, "7")
  p.zeitstrahl.artKnopf._scripts.OnClick(p.zeitstrahl.artKnopf)
  Aus("zs.auswahl.offen", p.zeitstrahl.auswahl.offen and "ja" or "nein")
  Aus("zs.auswahl.gezeigt", p.zeitstrahl.auswahl.gezeigt)
  local z = {}
  for _, k in ipairs(p.zeitstrahl.auswahl.knoepfe) do
    if k._shown then table.insert(z, tostring(k.text._text) .. "=" .. tostring(k.zusatz._text)) end
  end
  Aus("zs.auswahl.text", table.concat(z, " | "))
  Eintrag(p.zeitstrahl.auswahl, "kauf")
  Aus("zs.auswahl.zu", p.zeitstrahl.auswahl.offen and "offen" or "zu")
end), "zs.ohne_kauf")
Marken(Mit("analysen", "zeitstrahl", "zs.alle_arten", function(p)
  p.zeitstrahl.artKnopf._scripts.OnClick(p.zeitstrahl.artKnopf)
  Eintrag(p.zeitstrahl.auswahl, "alle")
  Knopf(p.zeitstrahl.filter, "30")
end), "zs.alle_arten")
Marken(Mit("analysen", "zeitstrahl", "zs.verm", function(p) Knopf(p.zeitstrahl.filter, "verm") end), "zs.verm")
Marken(Mit("analysen", "zeitstrahl", "zs.ohne_c1", function(p) Knopf(p.zeitstrahl.filter, "verm"); Knopf(p.zeitstrahl.chars, "c1") end), "zs.ohne_c1")
Marken(Mit("analysen", "zeitstrahl", "zs.keine", function(p)
  Knopf(p.zeitstrahl.filter, "summe"); Knopf(p.zeitstrahl.filter, "lager"); Knopf(p.zeitstrahl.chars, "c2"); Knopf(p.zeitstrahl.chars, "c3")
end), "zs.keine")
Marken(Mit("analysen", "zeitstrahl", "zs.wieder", function(p)
  Knopf(p.zeitstrahl.filter, "summe"); Knopf(p.zeitstrahl.filter, "lager")
  Knopf(p.zeitstrahl.chars, "c1"); Knopf(p.zeitstrahl.chars, "c2"); Knopf(p.zeitstrahl.chars, "c3")
end), "zs.wieder")
-- danach wieder Bilanz: der Zeitstrahl ist weg
local pb = Neu("analysen", "bilanz", "zs.bilanz")
Aus("zs.bilanz.zs", pb.zeitstrahl._shown and "an" or "aus")
RH.daten = { erzeugt = JETZT - 600, zeitstrahl = Zeitstrahl() }
Marken(Neu("analysen", "zeitstrahl", "zs.ohne_kopf"), "zs.ohne_kopf")
RH.daten = { erzeugt = JETZT - 600, kopf = Kopf(), zeitstrahl = ZeitstrahlV1() }
Marken(Mit("analysen", "zeitstrahl", "zs.v1", function(p) Knopf(p.zeitstrahl.filter, "90") end), "zs.v1")
local z = Zeitstrahl()
z.mab = 85
RH.daten = { erzeugt = JETZT - 600, kopf = Kopf(), zeitstrahl = z }
Marken(Mit("analysen", "zeitstrahl", "zs.mab", function(p) Knopf(p.zeitstrahl.filter, "30") end), "zs.mab")
RH.daten = { erzeugt = JETZT - 600, kopf = Kopf() }
Marken(Neu("analysen", "zeitstrahl", "zs.alt"), "zs.alt")
RH.daten = { erzeugt = 0 }
Marken(Neu("analysen", "zeitstrahl", "zs.nichts"), "zs.nichts")
"""

ANSICHTEN = ("zs", "zs.7", "zs.90", "zs.30", "zs.ohne_kauf", "zs.alle_arten", "zs.verm", "zs.ohne_c1", "zs.keine", "zs.wieder", "zs.ohne_kopf",
             "zs.v1", "zs.mab", "zs.alt", "zs.nichts")


def lauf(locale):
    roh = HARNESS.split("-- Analysen und System mit Daten")[0] + ZUSATZ
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "zs.lua"
        skript.write_text(roh, encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale], capture_output=True, text=True, timeout=120, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = {"enUS": lauf("enUS"), "deDE": lauf("deDE")}

    def test_lage_neu_kampf(self):
        for loc, w in self.w.items():
            for a in ANSICHTEN:
                with self.subTest(locale=loc, ansicht=a):
                    self.assertEqual(w[a + ".ok"], "true")
                    self.assertEqual(w[a + ".fehler"], "")
                    self.assertEqual(w[a + ".neu"], "0")
                    self.assertEqual(w[a + ".kampf"], "0")
                    self.assertEqual(w[a + ".marken_raus"], "0")
                    self.assertLessEqual(int(w[a + ".legende"]), 760)
                    self.assertLessEqual(int(w[a + ".knopf_rechts"]), 760)

    def test_mit_daten(self):
        for loc, w in self.w.items():
            with self.subTest(locale=loc):
                # 30 Tage (Tag 61..90): Tage mit vier oder fuenf Arten ein Buendel, Tage mit Dungeon zwei Marken, Tag 90 drei
                self.assertEqual(w["zs.marken"], "39")
                self.assertEqual(w["zs.graph"], "an")
                self.assertEqual(w["zs.stiele"], "30")                                      # je Tag mit Marken eine Ereignislinie
                self.assertGreater(int(w["zs.striche"]), 60)                                # Summe, Lagerwert und drei Charaktere
                self.assertEqual(w["zs.7.marken"], "10")
                self.assertEqual(w["zs.7.stiele"], "7")
                self.assertEqual(w["zs.90.marken"], "90")                                   # 90 Tage: je Tag ein Buendel
                self.assertEqual(w["zs.90.stiele"], "90")
                self.assertEqual(w["zs.30.marken"], "39")
                self.assertEqual(w["zs.ohne_kauf.marken"], "4")                             # ohne Kauf: Tag 84 (Buendel), 87, 90 (zwei)
                self.assertEqual(w["zs.auswahl.offen"], "ja")
                self.assertEqual(w["zs.auswahl.gezeigt"], "8")                              # "Alle zeigen" und sieben Arten
                self.assertEqual(w["zs.auswahl.zu"], "zu")
                self.assertEqual(w["zs.alle_arten.marken"], "39")
                self.assertGreater(int(w["zs.verm.striche"]), int(w["zs.striche"]))         # Vermoegen dazu
                self.assertLess(int(w["zs.ohne_c1.striche"]), int(w["zs.striche"]))
                self.assertEqual((w["zs.keine.graph"], w["zs.keine.leer"], w["zs.keine.marken"], w["zs.keine.striche"]), ("an", "an", "0", "0"))
                self.assertEqual(w["zs.wieder.striche"], w["zs.striche"])
                self.assertEqual(w["zs.bilanz.zs"], "aus")
                self.assertGreater(int(w["zs.ohne_kopf.striche"]), 20)                       # ohne Kopf: nur die Charaktere
                self.assertEqual(w["zs.v1.marken"], "34")                                    # Fassung 1: hoechstens 30 Tage, mix bleibt eine Marke
                self.assertEqual(w["zs.mab.marken"], "39")
                self.assertEqual(w["zs.alt.marken"], "0")
                self.assertEqual(w["zs.nichts.marken"], "0")
                self.assertEqual(w["zs.alt.knopf"], "")

    def test_woerter(self):
        de, en = self.w["deDE"], self.w["enUS"]
        t = de["zs.text"]
        for teil in ("Gold, alle Charaktere", "Lagerwert", "Vermögen", "Ereignisse", "7 Tage", "30 Tage", "90 Tage", "Gold, alle",
                     "Tom Eiche", "Lager Dienst Langer Name", "im Zeitraum", "alle ›"):
            self.assertIn(teil, t, teil)
        for teil in ("Gold, all characters", "Inventory value", "Net worth", "Events", "7 days", "30 days", "90 days", "all ›"):
            self.assertIn(teil, en["zs.text"], teil)
        self.assertEqual((de["zs.ohne_kauf.knopf"], en["zs.ohne_kauf.knopf"]), ("6 von 7 ›", "6 of 7 ›"))
        def ohne_farbe(x):
            return re.sub(r"\|c[0-9a-f]{8}|\|r", "", x)
        self.assertIn("Big purchase=shown", ohne_farbe(en["zs.auswahl.text"]))
        self.assertTrue(ohne_farbe(en["zs.auswahl.text"]).startswith("Show all="))
        self.assertIn("Großer Kauf=gezeigt", ohne_farbe(de["zs.auswahl.text"]))
        self.assertIn("Net worth", en["zs.verm.text"])
        self.assertIn("Big purchase ×17", en["zs.tipp"])
        self.assertIn("Black Lotus ×8 (Tom Eiche)", en["zs.tipp"])
        self.assertIn("spent ", en["zs.tipp"])
        self.assertIn("… and 14 more", en["zs.tipp"])
        self.assertIn("Großer Kauf ×17", de["zs.tipp"])
        self.assertIn("ausgegeben ", de["zs.tipp"])
        # gemischtes Buendel wie die Seite: "• Art: Text (Charakter)"
        self.assertIn("• Gathering day: Fish: big haul (Tom Eiche)", en["zs.btipp"])
        self.assertIn("• Big purchase: Black Lotus ×8 (Tom Eiche)", en["zs.btipp"])
        self.assertIn("• Sammeltag: Fish: big haul (Tom Eiche)", de["zs.btipp"])
        self.assertRegex(de["zs.btipp"], r"^\d+ Ereignisse · ")
        self.assertIn("(heute)", de["zs.tagtipp"])
        self.assertIn("Gold, alle", de["zs.tagtipp"])
        self.assertIn("Ereignisse", de["zs.tagtipp"])
        self.assertRegex(en["zs.90.tagtipp10"], r"Gold, all 510\|T")                    # Summe vor dem Kopf aus vs (Tag 10: 510 g)
        self.assertIn("Inventory value unknown", en["zs.90.tagtipp10"])
        self.assertIn("symbols from", en["zs.mab.text"])
        self.assertIn("Symbole ab", de["zs.mab.text"])
        self.assertIn("program", en["zs.alt.hinweis"])
        self.assertIn("Programm", de["zs.alt.hinweis"])
        self.assertIn("keine Werte", de["zs.keine.text"])
        for a in ANSICHTEN:
            self.assertNotRegex(de[a + ".text"] + en[a + ".text"], r"(?i)\btool\b|RobsHandel|companion")


if __name__ == "__main__":
    unittest.main()
