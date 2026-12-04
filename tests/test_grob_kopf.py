"""Kopf der Uebersicht im Spiel (S1, S6, S7): addon\\RobsHandel\\GrobKopf.lua, die Bausteine Statuszeile, Kennzahl und Liniengraph in
GrobBausteine.lua und ihr Einbau in Grob.lua. Vorbild ist der Kopf der Seite (handel\\fenster\\karten.py), die Daten kommen aus dem
Abschnitt "kopf" von Daten.lua (doku\\Kopf-Abschnitt-Daten-2026-12-03.md).

Struktur (ohne Interpreter): Syntax, keine Globale, CreateFrame/CreateLine/CreateTexture nur in Baue-Funktionen, kein OnUpdate, Kampfregel,
alle Texte in Deutsch und Englisch mit gleichen Platzhaltern, kein sichtbares "RobsHandel", TOC-Reihenfolge, gelesene Felder stehen in
kopfdaten.abschnitt, gleiche Farben und Woerter wie die Seite, Hilfslinien wie karten._hilfslinien.
Lua (mit lua5.1, sonst uebersprungen): Statuszeile gruen/gelb/grau, Versionen und Hinweise, Kennzahlen Gold und Lagerwert, Graph mit und
ohne CreateLine (Linien bzw. Stufen), Zeitraum 7/14/30, Kampf und Unsichtbarkeit, fehlender Abschnitt kopf, Uebersicht mit und ohne
GrobKopf.lua.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from handel import addon_installation, kopfdaten
from handel.fenster import karten
from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import KLASSEN, QUELLE, funktionen, ohne_kommentare, sprachtabelle, text
from tests.test_grob_kalender import lua_interpreter
from tests.geld_lua import GELD_LUA, buchstaben

DATEI = "GrobKopf.lua"
LUA = lua_interpreter()


def kopf():
    return text(DATEI)


class Struktur(unittest.TestCase):
    def test_syntax_und_bloecke(self):
        for name in (DATEI, "GrobBausteine.lua", "Grob.lua", "GrobSprache.lua"):
            roh = text(name)
            p = pruefe(roh)
            with self.subTest(name):
                self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})
                kern = ohne_text(roh)
                woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
                z = {w: woerter.count(w) for w in set(woerter)}
                self.assertEqual(z.get("end", 0), z.get("function", 0) + z.get("if", 0) + z.get("do", 0))
                self.assertEqual(z.get("then", 0), z.get("if", 0) + z.get("elseif", 0))
                for auf, zu in ("()", "{}", "[]"):
                    self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
                self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")

    def test_keine_globalen_nur_eigene_ablage(self):
        p = pruefe(kopf())
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertLessEqual(set(p.feld_geschrieben), {"RobsHandelDB"})
        kern = ohne_text(kopf())
        self.assertNotRegex(kern, r"_G\s*[\[.]|\brawset\s*\(|SLASH_|SlashCmdList|OnUpdate|C_Timer|RegisterEvent|ReloadUI|C_AuctionHouse")
        self.assertEqual(set(re.findall(r"\bdb\.(\w+)", kern)), {"grob"})                       # nur RobsHandelDB.grob (Zeitraum)
        self.assertEqual(set(re.findall(r"db\.grob\.(\w+)", kern)), {"goldTage"})
        self.assertIsNone(re.search(KLASSEN, kopf()))

    def test_rahmen_nur_beim_bauen(self):
        for name in (DATEI, "GrobBausteine.lua"):
            for funktion, abschnitt in funktionen(ohne_kommentare(text(name))):
                if re.search(r"CreateFrame|CreateFontString|CreateTexture|CreateLine\(|GB\.Baue\w+\(", abschnitt):
                    with self.subTest(datei=name, funktion=funktion):
                        self.assertRegex(funktion.split(".")[-1], r"^Baue")

    def test_kampfregel(self):
        t = dict(funktionen(ohne_kommentare(kopf())))
        self.assertIn("GB.Kampf()", t["K.Zeichne"])
        zg = t["K.ZeichneGraph"]
        self.assertLess(zg.index("GB.Kampf()"), zg.index("b:Show()"))
        b = dict(funktionen(ohne_kommentare(text("GrobBausteine.lua"))))
        graph = b["GB.ZeichneLinienGraph"]
        self.assertLess(graph.index("GB.Kampf() or not Sichtbar(g)"), graph.index("Verstecke(g.felder)"))
        self.assertIn("g.wartet = t", graph)
        self.assertIn('g:SetScript("OnShow"', b["GB.BaueLinienGraph"])                 # nachholen, wenn er sichtbar wird
        self.assertIn('type(g.CreateLine) == "function"', b["GB.BaueLinienGraph"])     # Rueckfall ohne Line-Objekte

    def test_texte_in_beiden_sprachen(self):
        sprache = text("GrobSprache.lua")
        de, en = set(sprachtabelle(sprache, "DE")), set(sprachtabelle(sprache, "EN"))
        roh = ohne_kommentare(kopf())
        benutzt = set(re.findall(r'\bL\["(\w+)"\]', roh)) | set(re.findall(r'RH\.LF\("(\w+)"', roh))
        benutzt |= {s for s in re.findall(r'"(kachel_\w+)"', roh)}                     # Plus("kachel_heute_plus", ...)
        self.assertTrue(benutzt)
        self.assertEqual(benutzt - de, set())
        self.assertEqual(benutzt - en, set())
        teil_de, teil_en = sprache[sprache.index("local DE = {"):sprache.index("local EN = {")], sprache[sprache.index("local EN = {"):]
        for k in benutzt:
            d = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_de).group(1)
            e = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_en).group(1)
            self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)
            self.assertNotIn("RobsHandel", d + e)
        # Woerter der Seite (karten.py) im deutschen Text
        quelle = Path(karten.__file__).read_text(encoding="utf8")
        for wort in ("Gold, alle Charaktere", "Lagerwert", "heute unverändert", "Programm", "Gold, %d Tage"):
            self.assertIn(wort.replace("%d", "") .split(",")[0], quelle, wort)
            self.assertIn(wort, teil_de, wort)
        self.assertEqual(len(re.search(r'(?m)^  wochentage = "(.*)",$', teil_de).group(1).split(",")), 7)
        self.assertEqual(len(re.search(r'(?m)^  wochentage = "(.*)",$', teil_en).group(1).split(",")), 7)

    def test_gleiche_farben_wie_die_seite(self):
        roh = kopf()
        css = (Path(karten.__file__).parent / "seiten.py").read_text(encoding="utf8")
        bausteine = text("GrobBausteine.lua")
        for name, hexwert, konstante in (("gold", "c9a65a", "GOLD"), ("blau", "7ab2ff", "BLAU"), ("text", "e6e8eb", "WEISS")):
            self.assertIn("--%s:#%s" % (name, hexwert), css)
            self.assertIn('GB.FarbeRGB(GB.%s)' % konstante, roh)              # Farben nur aus den Konstanten (D-G1)
        self.assertNotRegex(ohne_kommentare(roh), r'FarbeRGB\("[0-9a-f]{6}"\)')
        for name, hexwert, konstante in (("rand", "2c313a", "RAND"), ("karte", "1c1f25", "KARTE")):
            self.assertIn("--%s:#%s" % (name, hexwert), css)
            self.assertIn('GB.FarbeRGB(GB.%s)' % konstante, bausteine)
        self.assertIn('GB.GRUEN, GB.GELB, GB.ROT, GB.GRAU, GB.GOLD, GB.WEISS = "5cc46b", "e3b341", "ee6a5f", "9aa3ad"', bausteine)
        for name, hexwert in (("gruen", "5cc46b"), ("gelb", "e3b341"), ("rot", "ee6a5f"), ("leise", "9aa3ad")):
            self.assertIn("--%s:#%s" % (name, hexwert), css)

    def test_liest_nur_felder_des_abschnitts(self):
        """Gelesen wird nur, was kopfdaten.abschnitt schreibt (erzeugt/quittung oben im Paket liest GB.CompanionLage)."""
        roh = ohne_kommentare(kopf())
        self.assertEqual(set(re.findall(r'GB\.Daten\("(\w+)"\)', roh)), {"kopf", "uebersicht"})
        self.assertIn("lage.ungesehen", roh)
        # S2d: zweite Reihe Kacheln aus dem Abschnitt "uebersicht" (handel\grobexport\uebersicht.py)
        from handel.grobexport import uebersicht
        modul = Path(uebersicht.__file__).read_text(encoding="utf8")
        for f in set(re.findall(r"\bu\.(\w+)", roh)):
            self.assertRegex(modul, r"\b%s\b" % f, f)
        self.assertEqual(re.findall(r"RH\.daten\s*[.\[]", roh), [])
        quelle = Path(kopfdaten.__file__).read_text(encoding="utf8")
        felder = set(re.findall(r"\bkopf\.(\w+)", roh))
        # S20: kopf.hg/hgGrenze/hgVerplant stehen weiter im Export (aeltere Addons), das Addon liest sie nicht mehr
        self.assertEqual(felder, {"preise", "tool", "addon", "gold", "goldGestern", "lw", "lwPosten", "lwFrei", "lwGestern", "lwD", "tage",
                                  "neu"})
        for f in felder:
            self.assertRegex(quelle, r"\b%s=" % f, f)
        for f in set(re.findall(r"\btage\.(\w+)", roh)):
            self.assertIn(f, ("g", "l", "von"), f)
            self.assertRegex(quelle, r"\b%s=" % f, f)

    def test_toc_vor_grob(self):
        toc = addon_installation.toc_dateien()
        self.assertIn(DATEI, toc)
        self.assertLess(toc.index("GrobBausteine.lua"), toc.index(DATEI))
        self.assertLess(toc.index(DATEI), toc.index("Grob.lua"))
        self.assertIn("## Version: 0.38.0", (QUELLE / "RobsHandel.toc").read_text(encoding="utf8"))

    def test_grob_geht_ohne_kopf(self):
        """Nach einem Update nur mit /reload fehlt die neue Datei: Grob.lua prueft RH.GrobKopf vor jedem Gebrauch."""
        grob = ohne_kommentare(text("Grob.lua"))
        t = dict(funktionen(grob))
        self.assertIn('type(k) == "table" and type(k.Baue) == "function" and type(k.Zeichne) == "function"', t["Kopf"])
        self.assertIn("p:SetAllPoints(eltern)", t["BaueUebersicht"])
        self.assertIn("pcall(kopf.Baue, p, INHALT_BREITE)", t["BaueUebersicht"])
        self.assertIn('type(kopf.BaueGraph) == "function"', t["BaueUebersicht"])
        self.assertIn("pcall(kopf.Zeichne, p.kopf)", t["ZeichneUebersicht"])
        self.assertIn('type(kopf.ZeichneGraph) == "function"', t["ZeichneUebersicht"])
        self.assertEqual(set(re.findall(r"RH\.GrobKopf\.(\w+)", grob)), {"ZeigtGoldAlle", "Reicht", "EintragTitel"})
        for f in ("Reicht", "EintragTitel"):                                          # S2d: Woerter der Kacheln auch in den Bloecken
            self.assertIn('type(RH.GrobKopf.%s) == "function"' % f, grob)
        self.assertIn('type(RH.GrobKopf.ZeigtGoldAlle) == "function"', t["LageText"])

    def test_hilfslinien_wie_die_seite(self):
        """GB.HilfsWerte rechnet wie karten._hilfslinien (2 bis 3 runde Goldwerte, Schritt 1, 2 oder 5 x 10^k)."""
        if not LUA:
            self.skipTest("kein lua5.1")
        faelle = [(0, 1500000), (1032815 * 0.9, 1261852 * 1.1), (5000, 9000), (7444273, 7458676), (0, 10128874), (123456, 8765432)]
        skript = ["local RH = { L = setmetatable({}, { __index = function(_, k) return k end }) }",
                  "GetLocale = function() return 'enUS' end",
                  "assert(loadfile(arg[1] .. '/GrobBausteine.lua'))('RobsHandel', RH)"]
        for lo, hi in faelle:
            skript.append("io.write(table.concat(RH.GB.HilfsWerte(%r, %r, 10000, 3), ','), '\\n')" % (float(lo), float(hi)))
        with tempfile.TemporaryDirectory() as ordner:
            datei = Path(ordner) / "hilfe.lua"
            datei.write_text("\n".join(skript), encoding="utf8")
            r = subprocess.run([str(LUA), str(datei), str(QUELLE)], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        zeilen = r.stdout.splitlines()
        for (lo, hi), zeile in zip(faelle, zeilen):
            lua = [int(float(x)) for x in zeile.split(",") if x]
            self.assertEqual(lua, karten._hilfslinien(lo, hi), (lo, hi))


# ---------------------------------------------------------------------------
# Lua: Attrappe mit Linien, Texturen und Texten
# ---------------------------------------------------------------------------

HARNESS = r"""
local ordner, locale, ohneLinie, mitKopfDatei = arg[1], arg[2], arg[3] == "1", arg[4] ~= "0"
local JETZT = (function() local h = os.date("*t"); h.hour, h.min, h.sec = 12, 0, 0; return os.time(h) end)()   -- feste Uhr (heute 12:00): sonst kippt der Test um Mitternacht
local zaehler = { line = 0, frame = 0 }
local function Attrappe(art)
  local o = { _shown = false, _scripts = {}, _art = art }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then return function(self, s) self._text = s end
    elseif k == "GetText" then return function(self) return self._text end
    elseif k == "Show" then return function(self) self._shown = true; if self._scripts.OnShow then self._scripts.OnShow(self) end end
    elseif k == "Hide" then return function(self) self._shown = false end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "IsVisible" then return function(self) if self._unsichtbar then return false end return true end
    elseif k == "SetScript" then return function(self, n, f) self._scripts[n] = f end
    elseif k == "SetSize" then return function(self, w, h) self._w = w; self._h = h end
    elseif k == "SetWidth" then return function(self, w) self._w = w end
    elseif k == "SetHeight" then return function(self, h) self._h = h end
    elseif k == "SetPoint" then return function(self, a, b, c, d, e) self._punkt = { a, b, c, d, e } end
    elseif k == "SetStartPoint" then return function(self, a, b, x, y) self._start = { x, y } end
    elseif k == "SetEndPoint" then return function(self, a, b, x, y) self._ende = { x, y } end
    elseif k == "SetColorTexture" then return function(self, r, g, b, a) self._farbe = { r, g, b, a } end
    elseif k == "CreateLine" then
      if ohneLinie then return nil end
      return function() zaehler.line = zaehler.line + 1; return Attrappe("Line") end
    elseif k == "CreateTexture" then return function() return Attrappe("Texture") end
    elseif k == "CreateFontString" then return function() return Attrappe("FontString") end
    elseif not string.match(k, "^%u") then return nil
    end
    return function() return nil end
  end })
end
CreateFrame = function(_, name) zaehler.frame = zaehler.frame + 1; return Attrappe("Frame") end
UIParent = Attrappe("Frame")
GetLocale = function() return locale end
GameTooltip = Attrappe("Frame")
local kampf = false
InCombatLockdown = function() return kampf end
C_Item = { GetItemNameByID = function() return nil end }
time = function(t) if t then return os.time(t) end return JETZT end
date = function(f, t) return os.date(f, t or JETZT) end
GetTime = function() return JETZT end
GetMoney = function() return 4000000 end
SlashCmdList = {}
UISpecialFrames = {}
print = function() end
RobsHandelDB = { grob = {}, nr = 7, zustand = {}, eintraege = {} }

local RH = {}
local ereignisse, spaeter = {}, {}
RH.Bei = function(e, f) ereignisse[e] = ereignisse[e] or {}; table.insert(ereignisse[e], f) end
RH.Spaeter = function(_, f) table.insert(spaeter, f) end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Fehler = function(was, t) error(tostring(was) .. ": " .. tostring(t)) end
RH.bereit = true
RH.version = "0.38.0"
RH.nrBeimLaden = 7
RH.quittungGilt = true
RH.datenLage = "ok"
RH.datenLageText = "Die Daten des Programms sind aktuell."
-- GELDREGEL (echter Block aus Kern.lua, tests\geld_lua.py)

-- Tageswerte wie im Beispiel der Doku: 30 Tage, heute zuletzt; Gold erst ab Tag 2, Lagerwert ab Tag 24 (-1 = kein Wert)
local heute = os.date("*t", JETZT)
local mitternacht = os.time({ year = heute.year, month = heute.month, day = heute.day, hour = 0 })
local g, l = {}, {}
for i = 1, 30 do
  g[i] = (i == 1) and -1 or (1000000 + i * 10000)
  l[i] = (i < 24) and -1 or (7000000 + i * 15000)
end
g[30], g[29] = 1261852, 1032815
l[30], l[29] = 7458676, 7444273
local function KopfAbschnitt()
  return { v = 1, tool = "0.38.0", addon = "0.38.0", preise = JETZT - 1200, lw = 7458676, lwFrei = 5369601, lwPosten = 136,
           lwGestern = 7444273, lwD = 14403, gold = 1261852, goldGestern = 1032815,
           tage = { von = mitternacht - 29 * 86400, n = 30, z = { 7, 14, 30 }, g = g, l = l } }
end
RH.daten = { erzeugt = JETZT - 600, quittung = 7, kopf = KopfAbschnitt() }

local dateien = { "GrobSprache.lua", "GrobBausteine.lua" }
if mitKopfDatei then table.insert(dateien, "GrobKopf.lua") end
table.insert(dateien, "Grob.lua")
for _, f in ipairs(dateien) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local GB, K = RH.GB, RH.GrobKopf

local function Aus(schluessel, wert) io.write(schluessel, "=", (string.gsub(tostring(wert), "\n", " / ")), "\n") end
local function Sichtbar(liste) local n = 0 for _, x in pairs(liste) do if x._shown then n = n + 1 end end return n end

-- Die ganze Uebersicht ueber Grob.lua (Fenster, Bereich, Zeichnen)
RobsHandelDB.grob.bereich = "uebersicht"
RH.GrobZeige()
if not mitKopfDatei then
  -- ohne GrobKopf.lua: die Uebersicht wie vorher (Lage mit dem eigenen Gold, Paketlage), kein Fehler
  Aus("ohne_datei_kopf", tostring(K))
  return
end

-- 1. Gruen: Quittung = letzte Nummer vor dem /reload
local k = K.Baue(Attrappe("Frame"), 544)
K.Zeichne(k)
Aus("gruen.farbe", table.concat(k.status.punkt._farbe, ":"))
Aus("gruen.links", k.status.links._text)
Aus("gruen.rechts", k.status.rechts._text)
Aus("gruen.tipp", k.status.halterLinks.tipp)
Aus("kachel1", k.kacheln[1].titel._text .. " | " .. k.kacheln[1].wert._text .. " | " .. k.kacheln[1].klein._text .. " | " .. tostring(k.kacheln[1]._w))
Aus("kachel2", k.kacheln[2].titel._text .. " | " .. k.kacheln[2].wert._text .. " | " .. k.kacheln[2].klein._text .. " | " .. tostring(k.kacheln[2]._w))
Aus("kachel2.tipp", k.kacheln[2].tipp)
Aus("kachel3", tostring(k.kacheln[3]._shown))
Aus("gold_alle", tostring(K.ZeigtGoldAlle()))

-- 2. Graph 7 Tage
local b = K.BaueGraph(Attrappe("Frame"), 196)
local function Graph(name)
  local gezeigt = K.ZeichneGraph(b)
  local gr = b.graph
  Aus(name .. ".gezeigt", tostring(gezeigt) .. ":" .. tostring(b._shown))
  if not gezeigt then return end
  Aus(name .. ".titel", b.titel._text)
  Aus(name .. ".linien", Sichtbar(gr.reihen[1].striche) .. ":" .. Sichtbar(gr.reihen[2].striche))
  Aus(name .. ".stufen", Sichtbar(gr.reihen[1].waagrecht) .. "+" .. Sichtbar(gr.reihen[1].senkrecht) .. ":" ..
                         Sichtbar(gr.reihen[2].waagrecht) .. "+" .. Sichtbar(gr.reihen[2].senkrecht))
  Aus(name .. ".punkte", Sichtbar(gr.reihen[1].punkte) .. ":" .. Sichtbar(gr.reihen[2].punkte))
  Aus(name .. ".streifen", Sichtbar(gr.streifen))
  Aus(name .. ".felder", Sichtbar(gr.felder))
  Aus(name .. ".hilfe", Sichtbar(gr.hilfe[1] and { gr.hilfe[1].linie, gr.hilfe[2].linie, gr.hilfe[3].linie } or {}))
  local tage = {}
  for i = 1, #b.tage do if b.tage[i]._shown then table.insert(tage, b.tage[i]._text) end end
  Aus(name .. ".tage", #tage .. ":" .. tostring(tage[#tage]))
  Aus(name .. ".legende", tostring(b.legende[1].text._shown and b.legende[1].text._text) .. " | " .. tostring(b.legende[2].text._shown and b.legende[2].text._text))
  local n = 0
  for i = 1, #gr.felder do if gr.felder[i]._shown then n = i end end
  Aus(name .. ".tipp_letzter", gr.felder[n] and gr.felder[n].tipp)
  Aus(name .. ".tipp_erster", gr.felder[1] and gr.felder[1]._shown and gr.felder[1].tipp)
  local hoch, tief = -1, 1e9
  for _, s in pairs(gr.reihen[2].punkte) do if s._shown then local y = s._punkt[5]; hoch = math.max(hoch, y); tief = math.min(tief, y) end end
  Aus(name .. ".gold_y", tief .. ":" .. hoch)
  local heuteStreifen = gr.streifen[ #tage > 0 and (tonumber(string.match(b.titel._text, "%d+")) or 7) or 1 ]
  Aus(name .. ".heute_streifen", heuteStreifen and heuteStreifen._farbe and table.concat(heuteStreifen._farbe, ":") or "")
  for i = 1, #b.knoepfe do if b.knoepfe[i].wahl._shown then Aus(name .. ".knopf", b.knoepfe[i].tage) end end
end
Graph("g7")
b.knoepfe[2]._scripts.OnClick(b.knoepfe[2])
Graph("g14")
Aus("gemerkt", RobsHandelDB.grob.goldTage)
b.knoepfe[3]._scripts.OnClick(b.knoepfe[3])
Graph("g30")
b.knoepfe[1]._scripts.OnClick(b.knoepfe[1])

-- 3. Gelb erst, wenn der Companion Eintraege nicht quittiert hat, die schon beim vorigen Laden (vor 30 min) in der Ablage standen
RH.geladenVorher = JETZT - 1800
RH.geladenUm = JETZT
RobsHandelDB.eintraege = { { nr = 6, zeit = JETZT - 3600 }, { nr = 7, zeit = JETZT - 60 } }
RH.daten.quittung = 5
K.Zeichne(k)
Aus("gelb.farbe", table.concat(k.status.punkt._farbe, ":"))
Aus("gelb.links", k.status.links._text)
-- direkt nach dem /reload: nur der Eintrag der letzten Sitzung ist offen -> ruhig (gruen)
RH.daten.quittung = 6
K.Zeichne(k)
Aus("frisch.farbe", table.concat(k.status.punkt._farbe, ":"))
-- vorige Sitzung kuerzer als GB.UNGESEHEN_AB (zweimal schnell /reload): ruhig
RH.daten.quittung = 5
RH.geladenVorher = JETZT - 120
K.Zeichne(k)
Aus("kurz.farbe", table.concat(k.status.punkt._farbe, ":"))
-- ohne vorige Ladezeit (erstes Laden nach dem Update): ruhig
RH.geladenVorher = nil
K.Zeichne(k)
Aus("ohne_vorher.farbe", table.concat(k.status.punkt._farbe, ":"))
RH.geladenVorher = JETZT - 1800
RH.daten.quittung = 7
-- andere Generation: Quittung gilt nicht -> gelb (der alte Eintrag ist ungesehen)
RH.quittungGilt = false
K.Zeichne(k)
Aus("generation.farbe", table.concat(k.status.punkt._farbe, ":"))
RH.quittungGilt = true
-- nichts im Journal: gruen
RH.nrBeimLaden = 0; RH.daten.quittung = 0
K.Zeichne(k)
Aus("leer_journal.farbe", table.concat(k.status.punkt._farbe, ":"))
RH.nrBeimLaden = 7; RH.daten.quittung = 7
-- Daten aelter als zwei Stunden: gelb mit Hinweis
RH.daten.erzeugt = JETZT - 3 * 3600
K.Zeichne(k)
Aus("alt.farbe", table.concat(k.status.punkt._farbe, ":"))
Aus("alt.links", k.status.links._text)
RH.daten.erzeugt = JETZT - 600

-- 4. Versionen: anderes Addon erwartet, Datenformat zu neu
RH.daten.kopf.addon = "0.39.0"
K.Zeichne(k)
Aus("erwartet.rechts", k.status.rechts._text)
RH.daten.kopf.addon = "0.38.0"
RH.datenLage = "zu_neu"; RH.datenLageText = "Die Daten des Programms sind für eine neuere Fassung von GROB."
K.Zeichne(k)
Aus("zu_neu.rechts", k.status.rechts._text)
Aus("zu_neu.tipp", k.status.halterRechts.tipp)
RH.datenLage = "ok"

-- 4b. Neue Fassung bei GitHub (kopf.neu): Hinweis vorn, Adresse im Tooltip, Klick zeigt die letzte Seite der Begruessung
Aus("ohne_neu.klick", tostring((k.status.halterRechts._scripts.OnMouseUp(k.status.halterRechts))))
RH.daten.kopf.neu = "0.39.0"
K.Zeichne(k)
Aus("neu.rechts", k.status.rechts._text)
Aus("neu.tipp", k.status.halterRechts.tipp)
local gezeigt = {}
RH.GrobBegruessung = { ADRESSE = "github.com/r0bstercode/GROB/releases/latest", ZeigeAdresse = function() table.insert(gezeigt, 4); return true end }
k.status.halterRechts._scripts.OnMouseUp(k.status.halterRechts)
Aus("neu.klick", table.concat(gezeigt, ","))
kampf = true
k.status.halterRechts._scripts.OnMouseUp(k.status.halterRechts)
kampf = false
Aus("neu.klick_kampf", table.concat(gezeigt, ","))
RH.GrobBegruessung = nil
local gedruckt = {}
print = function(s) table.insert(gedruckt, s) end
k.status.halterRechts._scripts.OnMouseUp(k.status.halterRechts)
print = function() end
Aus("neu.chat", table.concat(gedruckt, ","))
RH.daten.kopf.addon = "0.39.0"
K.Zeichne(k)
Aus("neu_und_erwartet.rechts", k.status.rechts._text)
Aus("neu_und_erwartet.tipp", k.status.halterRechts.tipp)
RH.daten.kopf.addon = "0.38.0"
for _, falsch in ipairs({ "0.38.0", "v0.39.0", "", "0.39.0; x" }) do
  RH.daten.kopf.neu = falsch
  K.Zeichne(k)
  Aus("neu_falsch." .. falsch, k.status.rechts._text)
end
RH.daten.kopf.neu = 36
K.Zeichne(k)
Aus("neu_zahl", k.status.rechts._text .. ":" .. tostring(k.neu))
RH.daten.kopf.neu = nil
K.Zeichne(k)

-- 5. Lagerwert: ohne gestern nur "davon frei"; Rueckgang um genau 1 Kupfer ist ein echter Wert
RH.daten.kopf.lwGestern = -1; RH.daten.kopf.lwD = -1
K.Zeichne(k)
Aus("ohne_gestern", k.kacheln[2].klein._text)
RH.daten.kopf.lwGestern = 7458677; RH.daten.kopf.lwD = -1
K.Zeichne(k)
Aus("minus_eins", k.kacheln[2].klein._text)
RH.daten.kopf.lwD = 0
K.Zeichne(k)
Aus("gleich", k.kacheln[2].klein._text)
RH.daten.kopf = KopfAbschnitt()

-- 5b. Handelsgold frei (kopf.hg) wird seit S20 nicht mehr gezeigt, auch wenn die Felder im Paket stehen: zwei Kacheln wie ohne sie
local function Kachel(i) return k.kacheln[i].titel._text .. " | " .. k.kacheln[i].wert._text .. " | " .. k.kacheln[i].klein._text .. " | " .. tostring(k.kacheln[i]._w) end
RH.daten.kopf.hg = 2337857; RH.daten.kopf.hgGrenze = 3000000; RH.daten.kopf.hgVerplant = 662143
K.Zeichne(k)
Aus("hg.kachel1", Kachel(1))
Aus("hg.kachel2", Kachel(2))
Aus("hg.kachel3", tostring(k.kacheln[3]._shown))
RH.daten.kopf = KopfAbschnitt()

-- 6. Kampf: nichts wird gezeichnet; nach dem Kampf holt OnShow nach
local gr = b.graph
RH.daten.kopf.tage.g = { 1, 2, 3 }
kampf = true
local vorher = Sichtbar(gr.reihen[2].punkte)
local zahl = GB.ZeichneLinienGraph(gr, { reihen = { { werte = { 1, 2 }, farbe = { 1, 1, 1 }, punkte = true } } })
Aus("kampf", vorher .. ":" .. Sichtbar(gr.reihen[1].punkte) .. ":" .. tostring(gr.wartet ~= nil))
kampf = false
gr:Show()
Aus("nach_kampf", Sichtbar(gr.reihen[1].punkte) .. ":" .. tostring(gr.wartet))
-- unsichtbar: wartet ebenso
gr._unsichtbar = true
GB.ZeichneLinienGraph(gr, { reihen = { { werte = { 1, 2, 3 }, farbe = { 1, 1, 1 }, punkte = true } } })
Aus("unsichtbar", Sichtbar(gr.reihen[1].punkte) .. ":" .. tostring(gr.wartet ~= nil))
gr._unsichtbar = nil
RH.daten.kopf = KopfAbschnitt()

-- 7. Eine Reihe mit nur einem Wert entfaellt; beide zu wenig: kein Block
local d = K.GraphDaten({ von = 0, g = { -1, 5, -1 }, l = { 1, 2, 3 } }, 7)
Aus("eine_reihe", tostring(d.mitGold) .. ":" .. tostring(d.mitLager) .. ":" .. tostring(d.gold[2]))
Aus("keine_reihe", tostring(K.GraphDaten({ g = { -1, 5 }, l = { -1, -1 } }, 7)))
Aus("kaputt", tostring(K.GraphDaten({ g = "x" }, 7)) .. ":" .. tostring(K.GraphDaten(nil, 7)))

-- 8. Ohne Abschnitt kopf (alte Daten.lua): Status ohne Preise, nur Addon-Version, Gold live, kein Lagerwert, kein Graph
RH.daten.kopf = nil
K.Zeichne(k)
Aus("ohne_kopf.links", k.status.links._text)
Aus("ohne_kopf.rechts", k.status.rechts._text)
Aus("ohne_kopf.kacheln", tostring(k.kacheln[1]._shown) .. ":" .. tostring(k.kacheln[2]._shown) .. ":" .. tostring(k.kacheln[1].titel._text) .. ":" .. tostring(k.kacheln[1].wert._text))
Aus("ohne_kopf.graph", tostring(K.ZeichneGraph(b)) .. ":" .. tostring(b._shown))
Aus("ohne_kopf.gold_alle", tostring(K.ZeigtGoldAlle()))

-- 9. Ohne Daten.lua: grau "ohne Companion"
RH.daten = { erzeugt = 0 }
K.Zeichne(k)
Aus("grau.farbe", table.concat(k.status.punkt._farbe, ":"))
Aus("grau.links", k.status.links._text)
Aus("grau.kacheln", tostring(k.kacheln[1]._shown) .. ":" .. tostring(k.kacheln[2]._shown))
RH.daten = { erzeugt = JETZT - 600, quittung = 7, kopf = KopfAbschnitt() }

-- 10. Kein Rahmen beim Zeichnen: so viele Frames und Linien wie nach dem Bauen
local f0, l0 = zaehler.frame, zaehler.line
for _ = 1, 3 do K.Zeichne(k); K.ZeichneGraph(b) end
Aus("nichts_neu", (zaehler.frame - f0) .. ":" .. (zaehler.line - l0))

-- 11. Die Uebersicht in Grob.lua: Kopf oben, Graph in der rechten Spalte, Lage ohne doppeltes Gold
RH.GrobZeichne()
Aus("uebersicht.ok", "ja")
"""


def rauchtest(locale="enUS", ohne_linie=False, mit_kopf=True):
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "kopf.lua"
        skript.write_text(HARNESS.replace("-- GELDREGEL", GELD_LUA), encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale, "1" if ohne_linie else "0", "1" if mit_kopf else "0"],
                           capture_output=True, text=True, timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return buchstaben(dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z))


GRUEN, GELB, GRAU = "0.36", "0.89", "0.60"          # erste Stelle von 5cc46b, e3b341, 9aa3ad


def rot_anteil(farbe):
    return "%.2f" % float(farbe.split(":")[0])


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = rauchtest("enUS")
        cls.de = rauchtest("deDE")
        cls.stufen = rauchtest("enUS", ohne_linie=True)

    def test_statuszeile_gruen_gelb_grau(self):
        w = self.en
        self.assertEqual(rot_anteil(w["gruen.farbe"]), GRUEN)
        self.assertRegex(w["gruen.links"], r"^Program data from \d\d:\d\d\|cff9aa3ad · \|r\|cff9aa3adprices from (\d\d\.\d\d\. )?\d\d:\d\d\|r$")
        self.assertIn("An addon cannot see whether the program is running", w["gruen.tipp"])
        self.assertEqual(rot_anteil(w["gelb.farbe"]), GELB)
        self.assertIn("|cffe3b341The program has not seen your latest data yet – is it running?|r", w["gelb.links"])
        self.assertIn("Program data from", w["gelb.links"])
        for fall in ("frisch", "kurz", "ohne_vorher"):                                   # direkt nach /reload ruhig
            self.assertEqual(rot_anteil(w[fall + ".farbe"]), GRUEN, fall)
        self.assertEqual(rot_anteil(w["generation.farbe"]), GELB)
        self.assertEqual(rot_anteil(w["leer_journal.farbe"]), GRUEN)
        self.assertEqual(rot_anteil(w["alt.farbe"]), GELB)
        self.assertIn("older than two hours", w["alt.links"])
        self.assertEqual(rot_anteil(w["grau.farbe"]), GRAU)
        self.assertEqual(w["grau.links"], "|cff9aa3adwithout program|r")

    def test_versionen_und_hinweise(self):
        w = self.en
        self.assertEqual(w["gruen.rechts"], "|cff9aa3adProgram 0.38.0 · Addon 0.38.0|r")
        self.assertEqual(w["erwartet.rechts"], "|cffe3b341Program expects addon 0.39.0 – reinstall|r|cff9aa3ad · Program 0.38.0 · Addon 0.38.0|r")
        self.assertTrue(w["zu_neu.rechts"].startswith("|cffe3b341Data too new for this addon – reinstall|r"))
        self.assertIn("neuere Fassung von GROB", w["zu_neu.tipp"])               # der vorhandene Satz aus Kern.lua im Tooltip
        self.assertEqual(w["ohne_kopf.rechts"], "|cff9aa3adAddon 0.38.0|r")

    def test_neue_fassung(self):
        w, d = self.en, self.de
        self.assertEqual(w["ohne_neu.klick"], "nil")
        self.assertEqual(w["neu.rechts"], "|cffe3b341New version 0.39.0 – /grob welcome|r|cff9aa3ad · Program 0.38.0 · Addon 0.38.0|r")
        self.assertEqual(d["neu.rechts"], "|cffe3b341Neue Fassung 0.39.0 – /grob hallo|r|cff9aa3ad · Programm 0.38.0 · Addon 0.38.0|r")
        self.assertIn("github.com/r0bstercode/GROB/releases/latest", w["neu.tipp"])
        self.assertIn("GROB-Setup.exe", w["neu.tipp"])
        self.assertIn("your data stays", w["neu.tipp"])
        self.assertIn("deine Daten bleiben erhalten", d["neu.tipp"])
        self.assertEqual(w["neu.klick"], "4")                    # letzte Seite der Begruessung mit dem Kopierfeld
        self.assertEqual(w["neu.klick_kampf"], "4")              # im Kampf nichts
        self.assertEqual(w["neu.chat"], "GROB: github.com/r0bstercode/GROB/releases/latest")     # ohne Begruessung: im Chat
        # mehrere Hinweise: sichtbar nur die neue Fassung, der Rest im Tooltip
        self.assertTrue(w["neu_und_erwartet.rechts"].startswith("|cffe3b341New version 0.39.0 – /grob welcome|r"))
        self.assertIn("Program expects addon 0.39.0 – reinstall", w["neu_und_erwartet.tipp"])
        # unbrauchbare oder eigene Fassung: kein Hinweis
        for falsch in ("0.38.0", "v0.39.0", "", "0.39.0; x"):
            self.assertEqual(w["neu_falsch." + falsch], "|cff9aa3adProgram 0.38.0 · Addon 0.38.0|r", falsch)
        self.assertEqual(w["neu_zahl"], "|cff9aa3adProgram 0.38.0 · Addon 0.38.0|r:nil")

    def test_neue_fassung_passt_in_die_zeile(self):
        """Statuszeile 760 px (Uebersicht immer volle Breite), rechts hoechstens 60 %; 6,5 px je Zeichen (Englisch)."""
        for w in (self.en, self.de):
            rechts = re.sub(r"\|c[0-9a-f]{8}|\|r", "", w["neu.rechts"])
            links = re.sub(r"\|c[0-9a-f]{8}|\|r", "", w["gruen.links"])
            self.assertLessEqual(len(rechts) * 6.5 + 12, 760 * 0.6, rechts)
            self.assertLessEqual((len(rechts) * 6.5 + 12) + 6 + 18 + len(links) * 6.5, 760, (links, rechts))

    def test_kennzahlen(self):
        w = self.en
        # zwei Kacheln teilen sich die Breite: (544 - 8) / 2
        self.assertEqual(w["kachel1"], "Gold, all characters | 126g 19s | |cff5cc46btoday +22g 90s|r | 268")
        self.assertEqual(w["kachel2"], "Stock value | 745g 87s | |cff9aa3adfree 537g · +1g 44s|r | 268")
        self.assertIn("136 items", w["kachel2.tipp"])
        self.assertIn("together: 872g 05s", w["kachel2.tipp"])
        self.assertEqual(w["kachel3"], "false")
        self.assertEqual(w["gold_alle"], "true")
        self.assertEqual(w["ohne_gestern"], "|cff9aa3adfree 537g|r")
        self.assertEqual(w["minus_eins"], "|cff9aa3adfree 537g · -1c|r")
        self.assertEqual(w["gleich"], "|cff9aa3adfree 537g · ±0|r")

    def test_handelsgold_nicht_mehr(self):
        """S20: "Handelsgold frei" ist weg (wie auf der Seite). Stehen kopf.hg und Co. noch im Paket, bleibt es bei Gold | Lagerwert."""
        for w in (self.en, self.de):
            self.assertTrue(w["hg.kachel1"].startswith(("Gold, all characters | ", "Gold, alle Charaktere | ")))
            self.assertTrue(w["hg.kachel2"].startswith(("Stock value | 745g 87s | ", "Lagerwert | 745g 87s | ")))
            self.assertTrue(w["hg.kachel2"].endswith(" | 268"))                  # (544 - 8) / 2 wie ohne die Felder
            self.assertEqual(w["hg.kachel3"], "false")
        self.assertNotIn("kachel_handel", text("GrobSprache.lua"))

    def test_graph_mit_linien(self):
        w = self.en
        self.assertEqual(w["g7.gezeigt"], "true:true")
        self.assertEqual(w["g7.titel"], "Gold, 7 days")
        self.assertEqual(w["g7.linien"], "6:6")                  # je 7 Werte -> 6 Linien (Lagerwert ab Tag 24 = alle 7)
        self.assertEqual(w["g7.stufen"], "0+0:0+0")
        self.assertEqual(w["g7.punkte"], "7:7")
        self.assertEqual(w["g7.felder"], "7")
        self.assertRegex(w["g7.tage"], r"^7:\|cffe6e8eb(Sun|Mon|Tue|Wed|Thu|Fri|Sat) / \d+\.\d+\|r$")     # heute hervorgehoben
        self.assertRegex(w["g7.tipp_letzter"], r"^\w{3} \d+\.\d+ \(today\) · Gold 126g 19s · Stock value 745g 87s$")
        self.assertEqual(w["g7.legende"], "Gold |cffe6e8eb126g|r | Stock value |cffe6e8eb746g|r")
        self.assertEqual(w["g7.knopf"], "7")
        self.assertRegex(w["g7.heute_streifen"], r"^0\.78\d*:0\.65\d*:0\.35\d*:0\.1$")
        tief, hoch = (int(x) for x in w["g7.gold_y"].split(":"))
        self.assertGreaterEqual(tief, 4)
        self.assertLessEqual(hoch, 52 - 4)
        self.assertGreaterEqual(int(w["g7.hilfe"]), 1)

    def test_zeitraum_umschalten(self):
        w = self.en
        self.assertEqual(w["g14.titel"], "Gold, 14 days")
        self.assertEqual(w["g14.knopf"], "14")
        self.assertEqual(w["gemerkt"], "14")
        self.assertEqual(w["g14.linien"], "6:13")               # Lagerwert erst ab Tag 24: 7 Werte
        self.assertEqual(w["g14.tage"].split(":")[0], "7")      # jeder zweite Tag
        self.assertEqual(w["g30.titel"], "Gold, 30 days")
        self.assertEqual(w["g30.linien"], "6:28")               # Gold ab Tag 2: 29 Werte
        self.assertEqual(w["g30.tage"].split(":")[0], "6")      # jeder fuenfte, von heute gezaehlt
        self.assertRegex(w["g30.tage"], r"^6:\|cffe6e8eb\d+\.\d+\|r$")         # bei 30 Tagen nur das Datum
        self.assertEqual(w["g30.felder"], "30")
        self.assertRegex(w["g30.tipp_erster"], r"^\w{3} \d+\.\d+ · Gold unknown · Stock value unknown$")

    def test_graph_ohne_createline(self):
        w = self.stufen
        self.assertEqual(w["g7.linien"], "0:0")
        self.assertEqual(w["g7.stufen"], "7+6:7+6")             # je Wert eine waagrechte, je Schritt eine senkrechte Stufe
        self.assertEqual(w["g7.punkte"], "7:7")
        self.assertEqual(w["g30.stufen"], "7+6:29+28")
        self.assertEqual(w["nichts_neu"], "0:0")
        self.assertEqual(self.en["nichts_neu"], "0:0")          # beim Zeichnen kein neuer Rahmen, keine neue Linie

    def test_kampf_und_unsichtbar(self):
        w = self.en
        vorher, danach, wartet = w["kampf"].split(":")
        self.assertEqual((danach, wartet), (vorher, "true"))
        self.assertEqual(w["nach_kampf"], "2:nil")              # OnShow holt das Zeichnen nach
        self.assertEqual(w["unsichtbar"], "2:true")

    def test_reihen_mit_zu_wenig_werten(self):
        w = self.en
        self.assertEqual(w["eine_reihe"], "false:true:false")
        self.assertEqual(w["keine_reihe"], "nil")
        self.assertEqual(w["kaputt"], "nil:nil")

    def test_ohne_kopf_abschnitt(self):
        w = self.en
        self.assertRegex(w["ohne_kopf.links"], r"^Program data from \d\d:\d\d$")      # ohne Preise, ohne Fehler
        self.assertEqual(w["ohne_kopf.kacheln"], "true:false:Your gold:400g 00s")
        self.assertEqual(w["ohne_kopf.graph"], "false:false")
        self.assertEqual(w["ohne_kopf.gold_alle"], "false")
        self.assertEqual(w["grau.kacheln"], "true:false")
        self.assertEqual(w["uebersicht.ok"], "ja")

    def test_ohne_grobkopf_datei(self):
        w = rauchtest("enUS", mit_kopf=False)
        self.assertEqual(w["ohne_datei_kopf"], "nil")

    def test_deutsch(self):
        w = self.de
        self.assertRegex(w["gruen.links"], r"^Daten vom Programm, \d\d:\d\d.*Preise von (\d\d\.\d\d\. )?\d\d:\d\d")
        self.assertIn("Das Programm hat deine letzten Daten noch nicht gesehen – läuft es?", w["gelb.links"])
        self.assertEqual(w["grau.links"], "|cff9aa3adohne Programm|r")
        self.assertEqual(w["gruen.rechts"], "|cff9aa3adProgramm 0.38.0 · Addon 0.38.0|r")
        self.assertIn("Programm erwartet Addon 0.39.0 – neu installieren", w["erwartet.rechts"])
        self.assertTrue(w["kachel1"].startswith("Gold, alle Charaktere | 126g 19s | |cff5cc46bheute +22g 90s|r"))
        self.assertTrue(w["kachel2"].startswith("Lagerwert | 745g 87s | |cff9aa3adfrei 537g · +1g 44s|r"))
        self.assertEqual(w["gleich"], "|cff9aa3adfrei 537g · ±0|r")
        self.assertEqual(w["g7.titel"], "Gold, 7 Tage")
        self.assertRegex(w["g7.tipp_letzter"], r"^(So|Mo|Di|Mi|Do|Fr|Sa) \d+\.\d+ \(heute\) · Gold 126g 19s · Lagerwert 745g 87s$")
        self.assertEqual(w["g7.legende"], "Gold |cffe6e8eb126g|r | Lagerwert |cffe6e8eb746g|r")
        self.assertEqual(w["ohne_kopf.kacheln"], "true:false:Dein Gold:400g 00s")


if __name__ == "__main__":
    unittest.main()
