"""GROB-Bereich "Analysen" (Welle 3, addon\\RobsHandel\\GrobAnalysen.lua): Strukturtests und, wenn ein Lua 5.1 da ist, die Rechnung.

Geprueft: Syntax und Bloecke, keine Globale, Anmeldung ueber RH.GrobBereich am Dateiende, CreateFrame nur in Baue-Funktionen, kein
OnUpdate, Zeigen nur in Zeichne-Funktionen, Kampfregel, eigene Texte in Deutsch und Englisch, nur Arten, die Buch.lua/Messung.lua
schreiben, kein Paket noetig. Mit Lua 5.1 (lua5.1.exe, nicht luac): die Zaehlregeln wie handel\\sammler\\eigen_buch.py (Brief einmal,
alte Abrechnung nur vor dem ersten post_*-Eintrag, Kaufbeleg und Abrechnung einmal, ohne Nachnamen nicht, Umbuchungen nicht).
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from handel import addon_installation
from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import KLASSEN, QUELLE, funktionen, ohne_kommentare, sprachtabelle, text
from tests.test_lua_syntax import _kandidaten, _version

DATEI = "GrobAnalysen.lua"


def teile():
    return dict(funktionen(ohne_kommentare(text(DATEI))))


def lua_interpreter():
    for p in _kandidaten():
        if p.is_file() and not p.name.lower().startswith("luac") and "5.1" in _version(p):
            return p
    return None


LUA = lua_interpreter()


class GrobAnalysen(unittest.TestCase):
    def test_syntax_und_bloecke(self):
        roh = text(DATEI)
        p = pruefe(roh)
        self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})
        kern = ohne_text(roh)
        woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
        zahl = {w: woerter.count(w) for w in set(woerter)}
        self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0))
        self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0))
        for auf, zu in ("()", "{}", "[]"):
            self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")

    def test_keine_globalen(self):
        p = pruefe(text(DATEI))
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())
        kern = ohne_text(text(DATEI))
        self.assertNotRegex(kern, r"_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertEqual(re.findall(r'CreateFrame\("\w+", "', text(DATEI)), [])
        # Die Datenablage wird nur gelesen
        self.assertNotRegex(kern, r"RobsHandelDB\s*[.\[]|db\.\w+\s*=[^=]|RH\.Eintrag\(")

    def test_anmeldung_am_ende(self):
        kern = ohne_kommentare(text(DATEI)).rstrip()
        self.assertTrue(kern.endswith('if RH.GrobBereich then\n  RH.GrobBereich("analysen", BaueAnalysen, ZeichneAnalysen, EREIGNISSE)\n'
                                      '  RH.GrobBereich("system", BaueSystem, ZeichneSystem)\nend'))
        self.assertIn('{ "analysen", { "bilanz", "tag", "erfolg", "zeitstrahl" } },', text("Grob.lua"))
        self.assertIn('{ "system", { "status", "datenstand" } },', text("Grob.lua"))   # S2d: System meldet sich hier an
        self.assertIn('reiter == "datenstand"', text(DATEI))
        self.assertIn('reiter == "tag"', text(DATEI))

    def test_create_frame_nur_in_baue_und_show_nur_in_zeichne(self):
        for name, abschnitt in funktionen(ohne_kommentare(text(DATEI))):
            if "CreateFrame" in abschnitt:
                self.assertRegex(name, r"^Baue", name)
            if ":Show()" in abschnitt:
                self.assertRegex(name, r"^Zeichne", name)
        self.assertNotIn("CreateFrame", funktionen(ohne_kommentare(text(DATEI)))[0][1])

    def test_kein_onupdate_und_nur_anzeige(self):
        kern = ohne_text(text(DATEI))
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]|hooksecurefunc|SecureActionButtonTemplate|C_Timer")
        self.assertNotRegex(kern, r"\b(PickupContainerItem|UseContainerItem|BuyMerchantItem|RunMacroText|CastSpell)")
        # Analysen: eigene Buchhaltung, aus dem Paket nur bilanz und tagesabschluss (Runde 2, freiwillig); der Abschnitt System
        # (unten) liest Datenstand, Quittung, datenstandTab und sysStatus
        roh = text(DATEI)
        marke = roh.index("-- Abschnitt System")
        self.assertEqual(ohne_text(roh[:marke]).count("GB.Daten("), len(re.findall(r'GB\.Daten\("(\w+)"\)', roh[:marke])))
        self.assertEqual(set(re.findall(r'GB\.Daten\("(\w+)"\)', roh[:marke])), {"bilanz", "tagesabschluss", "kopf", "zeitstrahl", "erfolg"})
        self.assertEqual(set(re.findall(r'GB\.Daten\("(\w+)"\)', roh[marke:])), {"datenstand", "quittung", "datenstandTab", "sysStatus"})
        self.assertNotRegex(ohne_text(roh[marke:]), r"\b(Rechne|Summe|Stand|JeTag|JeWoche|GoldJe)\(")   # System nutzt die Analysen nicht

    def test_kampfregel(self):
        z = teile()["ZeichneAnalysen"]
        self.assertLess(z.index("GB.Kampf()"), z.index(":Show()"))
        z = teile()["ZeichneSystem"]
        self.assertLess(z.index("GB.Kampf()"), z.index(":Show()"))
        self.assertNotIn("RH.Bei(",ohne_kommentare(text(DATEI)))
        liste = re.findall(r'"([A-Z_]+)"', re.search(r"(?ms)^local EREIGNISSE = \{(.*?)\}", text(DATEI)).group(1))
        buch = set(re.findall(r'RH\.Bei\("(\w+)"', text("Buch.lua")))
        self.assertTrue(liste)
        self.assertLessEqual(set(liste), buch)

    def test_arten_wie_buch_und_messung(self):
        roh = text(DATEI)
        arten = set(re.findall(r"(\w+) = true", re.search(r"(?ms)^local ARTEN = \{(.*?)\}", roh).group(1)))
        quelle = text("Buch.lua") + text("Messung.lua")
        for art in arten:                                                  # Buch.lua schreibt manche Art ueber eine Variable
            self.assertIn('"%s"' % art, quelle, art)
        eigen = (QUELLE.parent.parent / "handel" / "sammler" / "eigen_buch.py").read_text(encoding="utf8")
        python = set(re.findall(r'"(\w+)"', re.search(r"(?s)^ARTEN = \((.*?)\)", eigen, re.M).group(1)))
        self.assertEqual(arten, python)

    def test_texte_in_beiden_sprachen(self):
        roh = text(DATEI)
        de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
        self.assertEqual(len(de), len(set(de)))
        self.assertEqual(set(de), set(en))
        for k in de:
            d = re.search(r'(?m)^  %s = "(.*)",$' % k, roh[roh.index("local DE = {"):roh.index("local EN = {")]).group(1)
            e = re.search(r'(?m)^  %s = "(.*)",$' % k, roh[roh.index("local EN = {"):]).group(1)
            self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)
        kern = ohne_kommentare(roh)
        benutzt = {k for k in re.findall(r'\bTF?\("(\w+)"', kern) if not k.endswith("_")}
        benutzt |= {"sp_" + s for s in re.findall(r'(?m)^  \{ "(\w+)", \d+', kern)}
        benutzt |= {"zg_" + s for s in re.findall(r'"(\w+)"', re.search(r"(?m)^local ZEIGE = \{(.*)\}", kern).group(1))}
        benutzt |= set(re.findall(r'"(\w+)"', re.search(r"(?m)^local WOCHENTAGE_LANG = \{(.*)\}", kern).group(1)))
        benutzt |= set(re.findall(r'\{ "(w_\w+)",', kern))                                       # Woher: Posten als Schluessel
        benutzt |= {"zr_" + s for s in re.findall(r'"(\w+)"', re.search(r"(?m)^local ZEITRAEUME = \{(.*)\}", kern).group(1))}
        benutzt |= set(re.findall(r'"(\w+)"', re.search(r"(?m)^local WOCHENTAGE = \{(.*)\}", kern).group(1)))
        self.assertEqual(benutzt - set(de), set())
        self.assertIn('ort == "deDE"', roh)
        l_de = set(sprachtabelle(text("GrobSprache.lua"), "DE"))
        self.assertEqual(set(re.findall(r'\bL\["(\w+)"\]', kern)) - l_de, set())
        self.assertTrue({"reiter_bilanz", "reiter_tag", "bereich_analysen", "reiter_status", "reiter_datenstand", "kommt",
                         "kommt_hinweis"} <= l_de)

    def test_keine_klassennamen(self):
        self.assertIsNone(re.search(KLASSEN, text(DATEI)))

    def test_toc_wenn_eingetragen(self):
        toc = addon_installation.toc_dateien()
        if DATEI not in toc:
            self.skipTest("GrobAnalysen.lua steht noch nicht in RobsHandel.toc")
        self.assertLess(toc.index("Grob.lua"), toc.index(DATEI))


# ---------------------------------------------------------------------------------------------------------------------
# Rechnung mit echtem Lua 5.1
# ---------------------------------------------------------------------------------------------------------------------

HARNESS = r"""
date, time = os.date, os.time
local RH = { GB = {}, L = {} }
local chunk = assert(loadfile(arg[1]))
chunk("RobsHandel", RH)
local A = RH.GrobAnalysen
local T0 = 1764000000
local nr = 0
local function E(art, t)
  nr = nr + 1
  t.art, t.nr = art, nr
  t.zeit = t.zeit or T0
  t.char = t.char or "Tom Eiche"
  return t
end
local function Name(n)
  if n == "Kupfererz" then return 2770 end
  return nil
end
local function Zeige(fall, s, r)
  for _, k in ipairs({ "ah_verkauf", "haendler_verkauf", "gebuehr_zurueck", "ah_kauf", "haendler_kauf", "gebuehr", "kosten", "ein", "aus", "netto",
                       "abgelaufen", "abgebrochen", "verkaeufe" }) do
    print(fall .. "." .. k .. "=" .. tostring(s[k]))
  end
  print(fall .. ".ohneItem=" .. r.ohneItem)
  print(fall .. ".ohneBetrag=" .. r.ohneBetrag)
  print(fall .. ".unklar=" .. table.concat(r.unklar, ","))
  print(fall .. ".kaeufe=" .. (function() local n = 0 for _, b in ipairs(r.buchungen) do if b.art == "ah_kauf" then n = n + 1 end end return n end)())
  for _, g in ipairs(s.gold) do
    print(fall .. ".gold." .. g.char .. "=" .. g.delta)
  end
end

-- Fall 1: ein Brief zweimal gelesen (gleiche Kennung, Resttage etwas weniger), Verkauf mit Anteil und Gebuehr zurueck
local e1 = {
  E("post_verkauf", { name = "Kupfererz", item = 2770, menge = 20, gebot = 100000, provision = 5000, einstell = 300, tage = 29.9, k = "B|x", n = 1 }),
  E("post_verkauf", { name = "Kupfererz", item = 2770, menge = 20, gebot = 100000, provision = 5000, einstell = 300, tage = 29.8, k = "B|x", n = 1,
                      zeit = T0 + 8000 }),
  -- alte Abrechnung desselben Verkaufs nach dem ersten post_*: zaehlt nicht
  E("rechnung", { rolle = "seller", name = "Kupfererz", gebot = 100000, provision = 5000, einstell = 300, tage = 29.9, zeit = T0 + 10 }),
  E("einstellung", { item = 2770, menge = 20, abgebucht = 300, zeit = T0 - 3600 }),
}
local r1 = A.Rechne(e1, Name)
Zeige("f1", A.Summe(r1, 0), r1)

-- Fall 2: alte Abrechnungen vor dem ersten post_* zaehlen, je Brief einmal
local e2 = {
  E("rechnung", { rolle = "seller", name = "Kupfererz", gebot = 50000, provision = 2500, einstell = 0, ablauf = T0 + 29 * 86400, zeit = T0 }),
  E("rechnung", { rolle = "seller", name = "Kupfererz", gebot = 50000, provision = 2500, einstell = 0, ablauf = T0 + 29 * 86400 + 600, zeit = T0 + 600 }),
  E("rechnung", { rolle = "seller", name = "Unbekannt", gebot = 70000, provision = 0, einstell = 0, ablauf = T0 + 29 * 86400, zeit = T0 + 700 }),
  E("post_geld", { von = "Alt", kupfer = 990000, tage = 30, k = "g", n = 1, zeit = T0 + 900 }),
  E("post_versand", { an = "Alt", geld = 5000000, porto = 30, zeit = T0 + 1000 }),
  E("reparatur", { kupfer = 1200, zeit = T0 + 1100 }),
}
local r2 = A.Rechne(e2, Name)
Zeige("f2", A.Summe(r2, 0), r2)

-- Fall 3: Kaufbeleg und Abrechnung eines Kaufs; ein Beleg ueber 200, zwei Briefe zu 120 und 80; ein Beleg ohne Abrechnung
local e3 = {
  E("kauf_ok", { item = 2770, menge = 10, kupfer = 30000, zeit = T0 }),
  E("post_kauf", { name = "Kupfererz", item = 2770, menge = 10, gebot = 30000, verkaeufer = "X", tage = 30, k = "a", n = 1, zeit = T0 + 60 }),
  E("kauf_ok", { item = 2771, menge = 200, kupfer = 400000, zeit = T0 + 2000 }),
  E("post_kauf", { item = 2771, menge = 120, gebot = 240000, tage = 30, k = "b", n = 1, zeit = T0 + 2100 }),
  E("post_kauf", { item = 2771, menge = 80, gebot = 160000, tage = 30, k = "c", n = 1, zeit = T0 + 2100 }),
  E("kauf_ok", { item = 2772, menge = 5, kupfer = 1000, zeit = T0 + 5000 }),
  E("haendler_kauf", { item = 159, menge = 5, kupfer = 25, gesamt = 125, zeit = T0 + 6000 }),
  E("haendler_verkauf", { item = 2589, menge = 3, kupfer = 13, gesamt = 39, zeit = T0 + 6100 }),
}
local r3 = A.Rechne(e3, Name)
Zeige("f3", A.Summe(r3, 0), r3)

-- Fall 4: "Tom" neben "Tom Eiche" zaehlt nicht; Abbruch per Klick und Brief einmal; Goldstaende, 0 beim Abmelden kein Stand
local e4 = {
  E("haendler_verkauf", { item = 2589, menge = 1, kupfer = 999, char = "Tom", zeit = T0 }),
  E("haendler_verkauf", { item = 2589, menge = 2, kupfer = 10, zeit = T0 }),
  E("ah_abbruch", { item = 2770, menge = 5, zeit = T0 + 100 }),
  E("post_abgebrochen", { item = 2770, menge = 5, tage = 30, k = "d", n = 1, zeit = T0 + 300 }),
  E("post_abgelaufen", { item = 2770, menge = 5, tage = 30, k = "e", n = 1, zeit = T0 + 400 }),
  E("goldstand", { kupfer = 1000000, anlass = "login", zeit = T0 }),
  E("goldstand", { kupfer = 0, anlass = "logout", zeit = T0 + 500 }),
  E("goldstand", { kupfer = 1500000, anlass = "logout", zeit = T0 + 600 }),
  E("goldstand", { kupfer = 300000, anlass = "login", char = "Alt Stein", zeit = T0 }),
}
local r4 = A.Rechne(e4, Name)
Zeige("f4", A.Summe(r4, 0, nil, { char = "Alt Stein", kupfer = 200000, t = T0 + 900 }), r4)
-- nur der Zeitraum ab T0 + 200: der Stand davor gilt als Beginn
Zeige("f5", A.Summe(r4, T0 + 200, nil, nil), r4)
-- Neu (S2d): Provision, Zahl der Verkaeufe und Kaeufe, Felder je Item, Je Woche, Gold je Charakter fuer einen Tag
local s1 = A.Summe(r1, 0)
print("n.provision=" .. s1.provision)
print("n.verkaeufe_ah=" .. s1.verkaeufe_ah)
for _, x in ipairs(s1.items) do
  print("n.item" .. x.item .. "=" .. x.verkauft_ah .. "," .. x.erloes_ah .. "," .. x.provision .. "," .. x.gebuehr .. "," .. x.zurueck)
end
local s3 = A.Summe(r3, 0)
print("n.kaeufe=" .. s3.kaeufe)
for _, x in ipairs(s3.items) do
  print("n.i" .. x.item .. "=" .. x.gekauft_ah .. "," .. x.einkauf_ah .. "," .. x.gekauft_haendler .. "," .. x.einkauf_haendler .. "," .. x.einkauf ..
        "," .. x.verkauft_haendler .. "," .. x.erloes_haendler)
end
local wochen = A.JeWoche(r3)
print("w.anzahl=" .. #wochen)
print("w.summe=" .. wochen[1].erloes_ah .. "," .. wochen[1].einkauf .. "," .. wochen[1].verkaeufe .. "," .. (wochen[1].ein - wochen[1].aus))
print("w.woche=" .. wochen[1].jahr .. "-" .. wochen[1].woche)
local w2 = A.JeWoche({ buchungen = { { art = "ah_verkauf", t = T0, kupfer = 5 }, { art = "ah_verkauf", t = T0 + 8 * 86400, kupfer = 7 } } })
print("w2=" .. #w2 .. "," .. w2[1].erloes_ah .. "," .. w2[2].erloes_ah)
local function Mittag(j, m, t)
  return os.time({ year = j, month = m, day = t, hour = 12 })
end
for _, f in ipairs({ { 2026, 1, 1 }, { 2027, 1, 1 }, { 2026, 12, 31 }, { 2025, 12, 29 }, { 2026, 12, 3 } }) do
  local x = A.JeWoche({ buchungen = { { art = "ah_verkauf", t = Mittag(f[1], f[2], f[3]), kupfer = 1 } } })[1]
  print("iso." .. f[1] .. "-" .. f[2] .. "-" .. f[3] .. "=" .. x.jahr .. "-" .. x.woche)
end
local g = A.GoldJe(r4, T0 + 200, T0 + 86400, { char = "Alt Stein", kupfer = 250000, t = T0 + 700 })
for _, x in ipairs(g) do
  print("g." .. x.char .. "=" .. x.anfang .. "," .. x.ende .. "," .. x.diff .. "," .. tostring(x.ohneAnfang))
end
local g0 = A.GoldJe(r4, T0 - 86400, T0 - 1, nil)
print("g0=" .. #g0)
local tage = A.JeTag(r3)
local n = 0
for _ in pairs(tage) do n = n + 1 end
print("tage.anzahl=" .. n)
"""


def rechne():
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "fall.lua"
        skript.write_text(HARNESS, encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE / DATEI)], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rechnung(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = rechne()

    def zahl(self, k):
        return int(self.w[k])

    def test_brief_einmal_und_alte_abrechnung_nicht_doppelt(self):
        self.assertEqual(self.zahl("f1.ah_verkauf"), 95000)            # gebot - provision, einmal
        self.assertEqual(self.zahl("f1.gebuehr_zurueck"), 300)
        self.assertEqual(self.zahl("f1.gebuehr"), 300)
        self.assertEqual(self.zahl("f1.netto"), 95000)
        self.assertEqual(self.zahl("f1.verkaeufe"), 1)

    def test_alte_abrechnung_vor_post_und_umbuchung_nicht(self):
        self.assertEqual(self.zahl("f2.ah_verkauf"), 47500)            # zweimal gelesen, einmal gezaehlt
        self.assertEqual(self.zahl("f2.ohneItem"), 1)                  # "Unbekannt" ohne Item: nicht gezaehlt, aber genannt
        self.assertEqual(self.zahl("f2.kosten"), 1230)                 # Reparatur und Porto, nicht das mitgeschickte Gold
        self.assertEqual(self.zahl("f2.ein"), 47500)                   # post_geld zaehlt nicht
        self.assertEqual(self.zahl("f2.netto"), 47500 - 1230)

    def test_kauf_einmal(self):
        self.assertEqual(self.zahl("f3.kaeufe"), 3)                    # 10er-Kauf einmal, 200 = 120 + 80 einmal, Beleg allein
        self.assertEqual(self.zahl("f3.ah_kauf"), 30000 + 400000 + 1000)
        self.assertEqual(self.zahl("f3.haendler_kauf"), 125)
        self.assertEqual(self.zahl("f3.haendler_verkauf"), 39)
        self.assertEqual(self.zahl("f3.netto"), 39 - 125 - 431000)

    def test_ohne_nachnamen_abbruch_und_gold(self):
        self.assertEqual(self.w["f4.unklar"], "Tom")
        self.assertEqual(self.zahl("f4.haendler_verkauf"), 20)
        self.assertEqual(self.zahl("f4.abgebrochen"), 1)
        self.assertEqual(self.zahl("f4.abgelaufen"), 1)
        self.assertEqual(self.zahl("f4.gold.Tom Eiche"), 500000)        # 0 beim Abmelden ist kein Stand
        self.assertEqual(self.zahl("f4.gold.Alt Stein"), -100000)       # eingeloggt: Gold jetzt
        self.assertEqual(self.zahl("f5.gold.Tom Eiche"), 500000)        # Beginn: letzter Stand vor dem Zeitraum
        self.assertEqual(self.zahl("f5.haendler_verkauf"), 0)

    def test_je_tag(self):
        self.assertGreaterEqual(self.zahl("tage.anzahl"), 1)

    def test_provision_und_felder_je_item(self):
        self.assertEqual(self.zahl("n.provision"), 5000)                 # die Provision des einmal gezaehlten Briefs
        self.assertEqual(self.zahl("n.verkaeufe_ah"), 1)
        self.assertEqual(self.w["n.item2770"], "20,95000,5000,300,300")
        self.assertEqual(self.zahl("n.kaeufe"), 4)                       # drei AH-Kaeufe und ein Haendlerkauf
        self.assertEqual(self.w["n.i2771"], "200,400000,0,0,400000,0,0")
        self.assertEqual(self.w["n.i159"], "0,0,5,125,125,0,0")
        self.assertEqual(self.w["n.i2589"], "0,0,0,0,0,3,39")

    def test_je_woche(self):
        self.assertEqual(self.zahl("w.anzahl"), 1)
        self.assertEqual(self.w["w.summe"], "0,431125,1,%d" % (39 - 125 - 431000))
        self.assertEqual(self.w["w2"], "2,7,5")                           # neueste Woche zuerst
        # ISO-Woche wie datetime.isocalendar (bilanz.je_woche der Seite)
        self.assertEqual(self.w["iso.2026-1-1"], "2026-1")
        self.assertEqual(self.w["iso.2027-1-1"], "2026-53")
        self.assertEqual(self.w["iso.2026-12-31"], "2026-53")
        self.assertEqual(self.w["iso.2025-12-29"], "2026-1")
        self.assertEqual(self.w["iso.2026-12-3"], "2026-49")

    def test_gold_je_charakter_fuer_einen_tag(self):
        self.assertEqual(self.w["g.Tom Eiche"], "1000000,1500000,500000,false")   # Morgen: letzter Stand vor dem Tag
        self.assertEqual(self.w["g.Alt Stein"], "300000,250000,-50000,false")     # eingeloggt: Gold jetzt als Abend
        self.assertEqual(self.zahl("g0"), 0)                                       # vor allen Staenden: niemand


if __name__ == "__main__":
    unittest.main()
