"""Kleine Preisgraphen im GROB-Fenster (S3 Teil 2): der Leser addon\\RobsHandel\\GrobPreisVerlauf.lua fuer den Abschnitt preisVerlauf
(doku\\Preisverlauf-Daten-2026-12-03.md), der Baustein GB.BaueSparkline / GB.FuelleSparkline in GrobBausteine.lua und sein Einbau in die
Itemzeilen (Uebersicht, Handeln, Lager, Markt, Am AH > Kaufliste).

Struktur (ohne Interpreter): Syntax, keine Globale, liest nur preisVerlauf, nichts gebaut oder gezeichnet im Leser, TOC-Stelle, Texte de + en
mit denselben Woertern wie bausteine.sparkline der Seite, dieselben Lagefarben, Einbau in den Ansichten.
Lua (mit lua5.1, sonst uebersprungen): Leser (Luecken, kaputte Zeichenkette, fehlender Abschnitt, Merken je Datenstand), Sparkline (Farbe,
Unterbrechung, einzelner Punkt, Platzhalter, keine neuen Objekte beim erneuten Fuellen, nichts im Kampf und unsichtbar, ohne CreateLine),
Itemzeile (Name hat Vorrang, Text im Tooltip), Ansichten Handeln und Markt.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from handel import addon_installation
from handel.grobexport import verlauf as gv
from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import KLASSEN, PROJEKT, QUELLE, funktionen, ohne_kommentare, sprachtabelle, text
from tests.test_grob_kalender import lua_interpreter
from tests.geld_lua import GELD_LUA, buchstaben

DATEI = "GrobPreisVerlauf.lua"
LUA = lua_interpreter()
BAUSTEINE_PY = PROJEKT / "handel" / "fenster" / "bausteine.py"

# Zeichenketten wie im Abschnitt (Beispiele der Doku und eigene Faelle)
ITEMS = {
    730: "g,-8,75,5f,b2,utggqkHZqopnnj,7h20d2cw1525fe",       # guenstig, 14 Werte
    414: "t,29,9,6,d,.........00hZz,.........000Iq",           # teuer, die ersten 9 Tage ohne Wert
    765: "n,-3,2j,14,2s,ipzNTYZWQVZXXR,05jjpupkkq4AqO",        # normal
    900: ",,,2s,5k,0a..kp.z.Fdx.Z,",                          # ohne Lage, Luecken, ein einzelner Wert (Tag 8)
    901: ",,,1s,1s,.............0,.............0",              # nur ein Wert: Platzhalter
    902: "g,1",                                                  # kaputt
    903: "n,0,1,1,z,!!!!!!!!!!!!!!",                            # unbekannte Zeichen: lauter Luecken
}
NAMEN = {730: "Linen Cloth", 414: "Greater Fire Protection Potion", 765: "Silk Cloth", 900: "Iron Ore", 901: "Copper Ore",
         999: "Light Leather"}


def verlauf():
    return text(DATEI)


class Struktur(unittest.TestCase):
    def test_syntax_und_bloecke(self):
        for name in (DATEI, "GrobBausteine.lua", "GrobSprache.lua", "Grob.lua", "GrobHandeln.lua", "GrobLager.lua", "GrobMarkt.lua",
                     "GrobAH.lua"):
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

    def test_leser_baut_und_zeichnet_nichts(self):
        p = pruefe(verlauf())
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())
        kern = ohne_text(verlauf())
        self.assertNotRegex(kern, r"Create\w+\(|:Show\(|:Hide\(|SetScript|OnUpdate|C_Timer|RegisterEvent|_G\s*[\[.]|RobsHandelDB")
        self.assertIsNone(re.search(KLASSEN, verlauf()))
        self.assertIn("RH.GrobPreisVerlauf = V", verlauf())
        # RH.GrobVerlauf gehoert Grob.lua (Stapel fuer "Zurueck")
        self.assertIn("RH.GrobVerlauf = verlauf", text("Grob.lua"))
        self.assertNotIn("RH.GrobVerlauf ", ohne_kommentare(verlauf()))

    def test_liest_nur_preisverlauf(self):
        roh = ohne_kommentare(verlauf())
        # marktSuche nur fuer den genauen Preis jetzt (p), Review 03.12.2026
        self.assertEqual(set(re.findall(r'GB\.Daten\("(\w+)"\)', roh)), {"preisVerlauf", "marktSuche"})
        self.assertIn("ms.items[item]", roh)
        self.assertIn("tonumber(e.p)", roh)
        self.assertEqual(re.findall(r"RH\.daten\s*[.\[]", roh), [])
        felder = set(re.findall(r"\bpv\.(\w+)", roh))
        self.assertEqual(felder, {"items", "n"})
        quelle = Path(gv.__file__).read_text(encoding="utf8")
        self.assertIn('{"preisVerlauf": dict(v=1, ab=ab.isoformat(), bis=bis.isoformat(), n=TAGE,', quelle)
        self.assertIn("items=items)", quelle)
        # die Bausteine lesen den Abschnitt nicht selbst, nur ueber RH.GrobPreisVerlauf (geprueft vor Gebrauch)
        b = dict(funktionen(ohne_kommentare(text("GrobBausteine.lua"))))
        self.assertIn('type(v.Item) ~= "function"', b["GB.Verlauf"])
        self.assertIn("pcall(v.Item, item)", b["GB.Verlauf"])

    def test_toc_nach_bausteinen(self):
        toc = addon_installation.toc_dateien()
        self.assertIn(DATEI, toc)
        self.assertLess(toc.index("GrobBausteine.lua"), toc.index(DATEI))
        self.assertLess(toc.index(DATEI), toc.index("Grob.lua"))
        self.assertIn("## Version: 0.38.0", (QUELLE / "RobsHandel.toc").read_text(encoding="utf8"))

    def test_texte_wie_die_seite(self):
        sprache = text("GrobSprache.lua")
        de, en = set(sprachtabelle(sprache, "DE")), set(sprachtabelle(sprache, "EN"))
        roh = ohne_kommentare(verlauf())
        benutzt = set(re.findall(r'\bL\["(\w+)"\]', roh)) | set(re.findall(r'RH\.LF\("(\w+)"', roh))
        self.assertEqual(benutzt, {"spark_text", "spark_leer", "spark_guenstig", "spark_teuer"})
        self.assertEqual(benutzt - de, set())
        self.assertEqual(benutzt - en, set())
        teil_de, teil_en = sprache[sprache.index("local DE = {"):sprache.index("local EN = {")], sprache[sprache.index("local EN = {"):]
        werte = {}
        for k in benutzt:
            d = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_de).group(1)
            e = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_en).group(1)
            self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)
            werte[k] = d
        # dieselben Woerter wie bausteine.sparkline: "%d Tage: von %s bis %s, heute %s%s" und " (%s)" mit dem Lagewort
        seite = BAUSTEINE_PY.read_text(encoding="utf8")
        self.assertIn('"%d Tage: von %s bis %s, heute %s%s"', seite)
        self.assertEqual(werte["spark_text"], "%d Tage: von %s bis %s, heute %s")
        self.assertIn('"%d Tage: zu wenig Verlauf"', seite)
        self.assertEqual(werte["spark_leer"], "%d Tage: zu wenig Verlauf")
        self.assertIn('(" (%s)" % lage) if lage in ("günstig", "teuer")', seite)
        self.assertEqual((werte["spark_guenstig"], werte["spark_teuer"]), (" (günstig)", " (teuer)"))

    def test_lagefarben_wie_die_seite(self):
        seite = BAUSTEINE_PY.read_text(encoding="utf8")
        self.assertIn('LAGE_FARBE = {"günstig": FARBE["gruen"], "teuer": FARBE["rot"], "normal": FARBE["blau"], None: FARBE["leise"]}', seite)
        bausteine = text("GrobBausteine.lua")
        self.assertIn("GB.LAGE_FARBE = { g = GB.GRUEN, n = GB.BLAU, t = GB.ROT }", bausteine)
        self.assertIn("local OHNE_LAGE_RGB = { GB.FarbeRGB(GB.GRAU) }", bausteine)
        for name, hexwert in (("gruen", "5cc46b"), ("blau", "7ab2ff"), ("rot", "ee6a5f"), ("leise", "9aa3ad")):
            self.assertRegex(seite, r'\b%s="#%s"' % (name, hexwert))

    def test_baustein_regeln(self):
        b = dict(funktionen(ohne_kommentare(text("GrobBausteine.lua"))))
        bau = b["GB.BaueSparkline"]
        self.assertIn('type(s.CreateLine) == "function"', bau)                 # Rueckfall ohne Line-Objekte: Punkte
        self.assertIn('s:SetScript("OnShow"', bau)                              # nachholen, wenn sichtbar
        self.assertNotIn("OnUpdate", bau)
        for name in ("GB.FuelleSparkline", "ZeichneSpark", "GB.FuelleSparkNeben", "GB.FuelleItemZeile", "GB.SparkAnker"):
            self.assertNotRegex(b[name], r"Create\w+\(|GB\.Baue\w+\(", name)       # Fuellen legt nichts an
        zeichne = b["ZeichneSpark"]
        self.assertLess(zeichne.index("GB.Kampf() or not Sichtbar(s)"), zeichne.index(":Hide()"))
        self.assertNotRegex(zeichne, r"\{\s*\}|\{ [^}]*= ")                    # keine Tabelle je Fuellen
        self.assertIn("if GB.Kampf() then", b["GB.FuelleSparkline"])

    def test_einbau_in_den_ansichten(self):
        t = dict(funktionen(ohne_kommentare(text("Grob.lua"))))
        # Uebersicht (S2d): die Itemspalte von GB.BaueTabelle baut ihren Preisgraphen selbst (GB.BaueSparkline neben dem Namen)
        self.assertIn('art = "item"', t["BaueUebersicht"])
        b = dict(funktionen(ohne_kommentare(text("GrobBausteine.lua"))))
        self.assertIn("GB.BaueSparkline(z, GB.SPARK_BREITE, GB.SPARK_HOEHE)", b["BaueZelle"])
        self.assertIn("GB.FuelleSparkNeben(z.spark, d, c.text, z.nameBreite)", b["FuelleTabellenZeile"])
        t = dict(funktionen(ohne_kommentare(text("GrobHandeln.lua"))))
        # Handeln (S2d): alle Listen sind GB.BaueTabelle; die Itemspalte baut ihren Preisgraphen selbst
        self.assertIn("GB.BaueTabelle(", t["BaueHandeln"])
        self.assertIn('"item"', re.search(r"(?ms)^local PLAN = \{(.*?)^\}", text("GrobHandeln.lua")).group(1))
        self.assertNotIn("GB.BaueZeilenSpark", ohne_kommentare(text("GrobHandeln.lua")))
        t = dict(funktionen(ohne_kommentare(text("GrobLager.lua"))))
        # Lager (S2d): alle vier Reiter sind GB.BaueTabelle; die Itemspalte baut ihren Preisgraphen selbst
        self.assertIn('art = "item"', t["Spalten"])
        self.assertIn("GB.BaueTabelle(", t["BaueLager"])
        self.assertNotIn("GB.BaueZeilenSpark", ohne_kommentare(text("GrobLager.lua")))
        t = dict(funktionen(ohne_kommentare(text("GrobMarkt.lua"))))
        # Markt (S2d): die Trefferliste ist GB.BaueTabelle; die Itemspalte baut ihren Preisgraphen selbst
        self.assertIn("GB.BaueTabelle(", t["BaueListe"])
        self.assertIn('art = "item"', t["BaueListe"])
        self.assertIn("p.zeilen = p.tabelle.zeilen", t["BaueListe"])
        self.assertNotIn("GB.BaueZeilenSpark", ohne_kommentare(text("GrobMarkt.lua")))
        t = dict(funktionen(ohne_kommentare(text("GrobAH.lua"))))
        self.assertIn("z.spark = GB.BaueSparkline(z, GB.SPARK_BREITE, GB.SPARK_HOEHE)", t["BaueKaufZeile"])
        self.assertIn("GB.FuelleSparkNeben(z.spark, GB.Verlauf(item), z.name,", t["FuelleKaufZeile"])
        self.assertIn("table.insert(tipp, z.spark.tippOhneBild)", t["FuelleKaufZeile"])
        b = dict(funktionen(ohne_kommentare(text("GrobBausteine.lua"))))
        self.assertIn("GB.SparkTippOhneBild(z)", b["ZeigeItemTooltip"])
        fuelle = b["GB.FuelleItemZeile"]
        self.assertLess(fuelle.index("z:Show()"), fuelle.index("GB.FuelleSparkNeben(z.spark"))   # erst die Zeile, dann der Graph


# ---------------------------------------------------------------------------
# Lua: Attrappe mit Zaehlern fuer Rahmen, Linien und Texturen
# ---------------------------------------------------------------------------

HARNESS = r"""
local ordner, locale, ohneLinie = arg[1], arg[2], arg[3] == "1"
local JETZT = os.time()
local zaehler = { frame = 0, line = 0, textur = 0, schrift = 0 }
local tooltip = {}
local function Attrappe(art)
  local o = { _shown = false, _scripts = {}, _art = art }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then return function(self, s) self._text = s end
    elseif k == "GetText" then return function(self) return self._text end
    elseif k == "Show" then return function(self)
        local vorher = self._shown
        self._shown = true
        if not vorher and self._scripts.OnShow then self._scripts.OnShow(self) end
      end
    elseif k == "Hide" then return function(self) self._shown = false end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "IsVisible" then return function(self) if self._unsichtbar then return false end return true end
    elseif k == "SetScript" then return function(self, n, f) self._scripts[n] = f end
    elseif k == "SetSize" then return function(self, w, h) self._w = w; self._h = h end
    elseif k == "SetWidth" then return function(self, w) self._w = w end
    elseif k == "SetPoint" then return function(self, a, b, c, d, e) self._punkt = { a, b, c, d, e } end
    elseif k == "SetStartPoint" then return function(self, a, b, x, y) self._start = { x, y } end
    elseif k == "SetEndPoint" then return function(self, a, b, x, y) self._ende = { x, y } end
    elseif k == "SetColorTexture" then return function(self, r, g, b, a) self._farbe = { r, g, b, a } end
    elseif k == "SetThickness" then return function(self, d) self._dicke = d end
    elseif k == "Click" then return function(self, taste) self._klick = (self._klick or 0) + 1 end
    elseif k == "CreateLine" then
      if ohneLinie then return nil end
      return function() zaehler.line = zaehler.line + 1; return Attrappe("Line") end
    elseif k == "CreateTexture" then return function() zaehler.textur = zaehler.textur + 1; return Attrappe("Texture") end
    elseif k == "CreateFontString" then return function() zaehler.schrift = zaehler.schrift + 1; return Attrappe("FontString") end
    elseif not string.match(k, "^%u") then return nil
    end
    return function() return nil end
  end })
end
CreateFrame = function() zaehler.frame = zaehler.frame + 1; return Attrappe("Frame") end
UIParent = Attrappe("Frame")
GetLocale = function() return locale end
GameTooltip = Attrappe("Frame")
GameTooltip.AddLine = function(self, s) table.insert(tooltip, tostring(s)) end
GameTooltip.SetText = function(self, s) tooltip = { tostring(s) } end
GameTooltip.SetItemByID = function(self, i) tooltip = { "item:" .. tostring(i) } end
local kampf = false
InCombatLockdown = function() return kampf end
local NAMEN = { NAMEN_LUA }
C_Item = { GetItemNameByID = function(i) return NAMEN[i] end }
time = os.time
date = os.date
print = function() end
RobsHandelDB = { grob = {}, nr = 7, zustand = {}, eintraege = {} }

local RH = {}
RH.Bei = function() end
RH.Spaeter = function() end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Fehler = function(was, t) error(tostring(was) .. ": " .. tostring(t)) end
RH.GrobZeichne = function() end
local bereiche = {}
RH.GrobBereich = function(k, baue, zeichne) bereiche[k] = { baue, zeichne } end
-- GELDREGEL (echter Block aus Kern.lua, tests\geld_lua.py)
local function Abschnitt()
  return { v = 1, ab = "2026-11-20", bis = "2026-12-03", n = 14, stand = JETZT - 600, items = { ITEMS_LUA } }
end
RH.daten = { erzeugt = JETZT - 600, preisVerlauf = Abschnitt() }

for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "GrobPreisVerlauf.lua", "GrobHandeln.lua", "GrobMarkt.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local GB, V = RH.GB, RH.GrobPreisVerlauf

local function Aus(schluessel, wert) io.write(schluessel, "=", (string.gsub(tostring(wert), "\n", " / ")), "\n") end
local function Sichtbar(liste) local n = 0 for _, x in pairs(liste) do if x._shown then n = n + 1 end end return n end
local function Zahl(w) if type(w) == "number" then return string.format("%.2f", w) end return "-" end
local function Stand() return zaehler.frame .. ":" .. zaehler.line .. ":" .. zaehler.textur .. ":" .. zaehler.schrift end
local function Delta(vorher)
  return (zaehler.frame - vorher.frame) .. ":" .. (zaehler.line - vorher.line) .. ":" .. (zaehler.textur - vorher.textur) .. ":" ..
         (zaehler.schrift - vorher.schrift)
end
local function Merke() return { frame = zaehler.frame, line = zaehler.line, textur = zaehler.textur, schrift = zaehler.schrift } end

-- 1. Leser
local t = V.Lies(RH.daten.preisVerlauf.items[730], 14)
local w = {}
for i = 1, 14 do w[i] = Zahl(t.normal[i]) end
Aus("lies730", t.lage .. "|" .. t.gegen .. "|" .. t.preis .. "|" .. t.lo .. "|" .. t.hi .. "|" .. table.concat(w, " "))
t = V.Lies(RH.daten.preisVerlauf.items[414], 14)
w = {}
for i = 1, 14 do w[i] = Zahl(t.normal[i]) end
Aus("lies414", table.concat(w, " "))
Aus("kaputt", tostring(V.Lies("g,1", 14)) .. ":" .. tostring(V.Lies(nil, 14)) .. ":" .. tostring(V.Lies("g,1,2,zz,yy,abc", 14)) .. ":" ..
              tostring(V.Lies("g,1,2,?,3,abc", 14)) .. ":" .. tostring(V.Item(902)))
t = V.Lies("x,5,1,1,z,abc", 14)
Aus("kurz", tostring(t.lage) .. ":" .. Zahl(t.normal[3]) .. ":" .. tostring(t.normal[4]) .. ":" .. tostring(t.mindest[1]))
local d903 = V.Item(903)
Aus("unbekannt", d903.zahl .. ":" .. tostring(d903.werte[1]) .. ":" .. d903.tipp)
local d = V.Item(730)
Aus("item730", d.lage .. ":" .. d.zahl .. ":" .. #d.werte .. ":" .. d.tipp)
Aus("item414", V.Item(414).tipp)
Aus("item765", V.Item(765).tipp)
Aus("item900", tostring(V.Item(900).lage) .. ":" .. V.Item(900).zahl .. ":" .. V.Item(900).tipp)
Aus("item901", V.Item(901).zahl .. ":" .. V.Item(901).tipp)
-- Review 03.12.2026: von/bis aus den genauen lo/hi, wo die Linie sie erreicht (Stufe 0 / 61); heute aus marktSuche.p (genau)
RH.daten.preisVerlauf.items[904] = "n,0,2s,7ps,ffk,0Z"         -- lo 1g, hi 2g, Feld 3 = 1s (gerundet)
RH.daten.preisVerlauf.items[905] = "n,0,2s,7ps,ffk,UZ"         -- kleinster Normalpreis Stufe 56, nicht lo
RH.daten.marktSuche = { items = { [904] = { p = 123456 } } }
Aus("genau904", V.Item(904).tipp)
Aus("genau905", V.Item(905).tipp)
RH.daten.marktSuche = nil
Aus("ohne_item", tostring(V.Item(999)) .. ":" .. tostring(V.Item(nil)) .. ":" .. tostring(V.Item("abc")))
Aus("gemerkt", tostring(V.Item(730) == d))
RH.daten.preisVerlauf = Abschnitt()                -- neue Daten.lua: neu lesen
Aus("neu_gelesen", tostring(V.Item(730) ~= d) .. ":" .. tostring(V.Item(730) == V.Item(730)))
RH.daten.preisVerlauf = nil
Aus("ohne_abschnitt", tostring(V.Da()) .. ":" .. tostring(V.Item(730)) .. ":" .. tostring(GB.Verlauf(730)))
RH.daten.preisVerlauf = { v = 1, n = 14 }
Aus("ohne_items", tostring(V.Da()) .. ":" .. tostring(V.Item(730)))
RH.daten.preisVerlauf = Abschnitt()
Aus("da", tostring(V.Da()))

-- 2. Sparkline
local eltern = Attrappe("Frame")
eltern._shown = true
local m = Merke()
local s = GB.BaueSparkline(eltern, 48, 14)
Aus("objekte_spark", Delta(m))
local function Bild(name, daten)
  local z = GB.FuelleSparkline(s, daten)
  local farbe = ""
  for i = 1, #s.striche do if s.striche[i]._shown then farbe = table.concat(s.striche[i]._farbe, ":") break end end
  if farbe == "" and s.letzter._shown then farbe = table.concat(s.letzter._farbe, ":") end
  Aus(name, z .. "|" .. Sichtbar(s.striche) .. "|" .. Sichtbar(s.punkte) .. "|" .. tostring(s.letzter._shown) .. "|" .. tostring(s._shown) ..
            "|" .. farbe .. "|" .. tostring(s.tipp))
end
Bild("s730", V.Item(730))
if #s.striche > 0 then
  local x1, xl = s.striche[1]._start[1], s.striche[13]._ende[1]
  local ymin, ymax = 99, -99
  for i = 1, 13 do ymin = math.min(ymin, s.striche[i]._start[2]); ymax = math.max(ymax, s.striche[i]._start[2]) end
  Aus("s730.lage", string.format("%.1f:%.1f:%.1f:%.1f:%s", x1, xl, ymin, ymax, tostring(s.striche[1]._dicke)))
end
Aus("s730.letzter", string.format("%.1f:%.1f", s.letzter._punkt[4], s.letzter._punkt[5]))
Bild("s414", V.Item(414))
Bild("s765", V.Item(765))
Bild("s900", V.Item(900))
Bild("s901", V.Item(901))
Bild("aus", nil)
Bild("s730b", V.Item(730))
-- wiederholtes Fuellen: keine neuen Objekte
m = Merke()
local liste = { 730, 414, 765, 900, 901, 903, 999 }
for _ = 1, 50 do for _, id in ipairs(liste) do GB.FuelleSparkline(s, V.Item(id)) end end
Aus("nichts_neu_spark", Delta(m))
-- Kampf: nichts wird gezeichnet; danach holt OnShow nach
GB.FuelleSparkline(s, V.Item(730))
kampf = true
Aus("kampf", GB.FuelleSparkline(s, V.Item(414)) .. ":" .. Sichtbar(s.striche) .. ":" .. tostring(s.wartet))
kampf = false
s:Hide()
s:Show()
Aus("nach_kampf", Sichtbar(s.striche) .. ":" .. tostring(s.wartet))
-- unsichtbar: wartet ebenso
s._unsichtbar = true
Aus("unsichtbar", GB.FuelleSparkline(s, V.Item(730)) .. ":" .. Sichtbar(s.striche) .. ":" .. tostring(s.wartet))
s._unsichtbar = nil
s:Hide()
GB.FuelleSparkline(s, V.Item(730))
Aus("sichtbar", Sichtbar(s.striche) .. ":" .. tostring(s.wartet))
-- Maus: Tooltip-Text; Klick geht an die Zeile
s._scripts.OnEnter(s)
Aus("maus", table.concat(tooltip, " / "))
s._scripts.OnMouseUp(s, "LeftButton")
Aus("klick", tostring(eltern._klick))

-- 3. Itemzeile: Graph rechts im Namensfeld, nur wenn der Name daneben ganz Platz hat
m = Merke()
local z0 = GB.BaueItemZeile(eltern, 330, 24)
Aus("objekte_zeile", Delta(m))
m = Merke()
local z = GB.BaueItemZeile(eltern, 330, 24)
GB.BaueZeilenSpark(z)
Aus("objekte_zeile_spark", Delta(m))
Aus("anker", z.spark._punkt[1] .. ":" .. tostring(z.spark._punkt[2] == z.rechts) .. ":" .. z.spark._punkt[3] .. ":" .. z.spark._punkt[4])
local function Zeile(name, tt)
  local geladen = GB.FuelleItemZeile(z, tt)
  tooltip = {}
  if tt then z._scripts.OnEnter(z) end
  Aus(name, tostring(z.spark._shown) .. "|" .. (z.spark._shown and Sichtbar(z.spark.striche) or 0) .. "|" .. tostring(GB.SparkTippOhneBild(z)) .. "|" .. table.concat(tooltip, " / "))
end
Zeile("z730", { item = 730, menge = 20, kupfer = 123456, wort = "Buy" })
Zeile("z414", { item = 414, menge = 20, kupfer = 123456, wort = "Buy" })
Zeile("z414_ohne_menge", { item = 414 })
Zeile("z999", { item = 999, kupfer = 500 })
Zeile("z730_aus", { item = 730, spark = false })
Zeile("z901", { item = 901 })
Zeile("leer", nil)
m = Merke()
for _ = 1, 50 do for _, id in ipairs(liste) do GB.FuelleItemZeile(z, { item = id, menge = 3, kupfer = 1000 }) end end
Aus("nichts_neu_zeile", Delta(m))
kampf = true
z.spark:Hide()
GB.FuelleItemZeile(z, { item = 730 })
Aus("zeile_kampf", tostring(z.spark._shown) .. ":" .. tostring(z.spark.wartet))
kampf = false
RH.daten.preisVerlauf = nil
GB.FuelleItemZeile(z, { item = 730 })
Aus("zeile_ohne_abschnitt", tostring(z.spark._shown) .. ":" .. tostring(z._shown) .. ":" .. tostring(GB.SparkTippOhneBild(z)))
RH.daten.preisVerlauf = Abschnitt()

-- 4. Ansichten: Handeln (Alle, Verkaufen) und Markt (Suche)
local function Zeilen(p, wo)
  local aus = {}
  for i = 1, #wo do
    local r = wo[i]
    if r._shown then
      table.insert(aus, tostring(r.item) .. (r.spark and r.spark._shown and "+" or "-"))
    end
  end
  return table.concat(aus, " ")
end
RH.daten.auftraege = {
  { item = 730, name = "Linen Cloth", a = "kaufen", menge = 20, einsatz = 5140, grenze = 300 },
  { item = 414, name = "Greater Fire Protection Potion", a = "einstellen", menge = 5, einsatz = 90000, pot = 20000, grenze = 25000 },
  { item = 765, name = "Silk Cloth", a = "einstellen", menge = 40, einsatz = 4000, pot = 900, grenze = 120 },
  { item = 999, name = "Light Leather", a = "kaufen", menge = 10, einsatz = 1000, grenze = 100 },
}
local h = bereiche.handeln
local hp = h[1](eltern)
-- S2d: Handeln zeigt GB.BaueTabelle je Reiter (hp.karten[reiter].tab); die Itemspalte baut ihren Preisgraphen selbst
h[2](hp, "alle")
local hz = hp.karten.alle.tab.zeilen
Aus("handeln_alle", Zeilen(hp, hz))
Aus("handeln_alle_breite", tostring(hz[1].nameBreite))
tooltip = {}
hz[2]._scripts.OnEnter(hz[2])                     -- 414 ohne Graph (langer Name): der Verlauf steht als Text im Tooltip
Aus("handeln_tipp", table.concat(tooltip, " / "))
h[2](hp, "verkaufen")
hz = hp.karten.verkaufen.tab.zeilen
Aus("handeln_verkaufen", Zeilen(hp, hz))
Aus("handeln_verkaufen_breite", tostring(hz[1].nameBreite))
m = Merke()
for _ = 1, 20 do h[2](hp, "alle"); h[2](hp, "verkaufen") end
Aus("nichts_neu_handeln", Delta(m))

RH.daten.marktSuche = { stand = JETZT - 600, items = {
  [730] = { name = "Linen Cloth", p = 257, n = 280, g = -8, l = "guenstig", k = "liste" },
  [414] = { name = "Greater Fire Protection Potion", p = 9 * 36, g = 29, l = "teuer", k = "beob" },
  [765] = { name = "Silk Cloth", p = 91, g = -3, l = "normal", k = "lager" },
  [999] = { name = "Light Leather", p = 50, k = "auftrag" },
} }
local mk = bereiche.markt
local mp = mk[1](eltern)
mk[2](mp, "suche")
Aus("markt", Zeilen(mp, mp.zeilen))
m = Merke()
for _ = 1, 20 do mk[2](mp, "suche") end
Aus("nichts_neu_markt", Delta(m))
RH.daten.preisVerlauf = nil
mk[2](mp, "suche")
h[2](hp, "alle")
Aus("ohne_abschnitt_ansichten", Zeilen(mp, mp.zeilen) .. " | " .. Zeilen(hp, hp.karten.alle.tab.zeilen))
"""


def lua_tabelle_items():
    return ", ".join('[%d] = "%s"' % (k, v) for k, v in ITEMS.items())


def lua_tabelle_namen():
    return ", ".join('[%d] = "%s"' % (k, v) for k, v in NAMEN.items())


def rauchtest(locale="enUS", ohne_linie=False):
    skript_text = HARNESS.replace("-- GELDREGEL", GELD_LUA).replace("ITEMS_LUA", lua_tabelle_items()).replace("NAMEN_LUA", lua_tabelle_namen())
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "verlauf.lua"
        skript.write_text(skript_text, encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale, "1" if ohne_linie else "0"],
                           capture_output=True, text=True, timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return buchstaben(dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z))


def gold(kupfer):
    """Die Geldregel (D-G3, Kern.lua RH.Geld "regel"): ab 1 g Gold und Silber (auf Silber gerundet), darunter Silber und Kupfer."""
    k = int(kupfer + 0.5)
    if k >= 10000:
        silber = int(k / 100 + 0.5)
        return "%dg %02ds" % (silber // 100, silber % 100)
    s, c = k // 100, k % 100
    if s:
        return "%ds %02dc" % (s, c) if c else "%ds" % s
    return "%dc" % c


def werte(eintrag):
    teile = eintrag.split(",")
    lo, hi = int(teile[3], 36), int(teile[4], 36)
    return gv.reihe_werte(teile[5], lo, hi), int(teile[2], 36) if teile[2] else None


GRUEN, BLAU, ROT, GRAU = "0.36", "0.48", "0.93", "0.60"           # erste Stelle von 5cc46b, 7ab2ff, ee6a5f, 9aa3ad


def rot_anteil(farbe):
    return "%.2f" % float(farbe.split(":")[0])


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = rauchtest("enUS")
        cls.de = rauchtest("deDE")
        cls.punkte = rauchtest("enUS", ohne_linie=True)

    def test_leser_wie_der_export(self):
        w = self.en
        normal, preis = werte(ITEMS[730])
        lage, gegen, p, lo, hi, reihe = w["lies730"].split("|")
        self.assertEqual((lage, gegen, int(p), int(lo), int(hi)), ("g", "-8", preis, 195, 398))
        self.assertEqual(reihe.split(" "), ["%.2f" % x for x in normal])
        normal, _ = werte(ITEMS[414])
        self.assertEqual(w["lies414"].split(" "), ["-" if x is None else "%.2f" % x for x in normal])
        self.assertEqual(w["lies414"].split(" ")[:9], ["-"] * 9)                 # die ersten 9 Tage: Luecken

    def test_kaputt_und_fehlend(self):
        w = self.en
        self.assertEqual(w["kaputt"], "nil:nil:nil:nil:nil")
        self.assertEqual(w["kurz"], "nil:%.2f:false:false" % (1 + 12 * (35 - 1) / 61.0))   # unbekannte Lage, kurze Reihe, ohne Mindestpreis
        self.assertEqual(w["unbekannt"], "0:false:14 days: not enough history")
        self.assertEqual(w["ohne_item"], "nil:nil:nil")
        self.assertEqual(w["ohne_abschnitt"], "false:nil:nil")
        self.assertEqual(w["ohne_items"], "false:nil")
        self.assertEqual(w["da"], "true")

    def test_gemerkt_je_datenstand(self):
        self.assertEqual(self.en["gemerkt"], "true")
        self.assertEqual(self.en["neu_gelesen"], "true:true")

    def test_tooltip_text_wie_die_seite(self):
        w = self.en
        normal, preis = werte(ITEMS[730])
        da = [x for x in normal if x is not None]
        self.assertEqual(w["item730"], "g:14:14:14 days: from %s to %s, today %s (cheap)" % (gold(min(da)), gold(max(da)), gold(preis)))
        normal, preis = werte(ITEMS[414])
        da = [x for x in normal if x is not None]
        self.assertEqual(w["item414"], "14 days: from %s to %s, today %s (expensive)" % (gold(min(da)), gold(max(da)), gold(preis)))
        self.assertTrue(w["item765"].startswith("14 days: from "))
        self.assertFalse(w["item765"].endswith(")"))                               # normal: ohne Lagewort
        normal, _ = werte(ITEMS[900])
        da = [x for x in normal if x is not None]
        self.assertEqual(w["item900"], "nil:%d:14 days: from %s to %s, today %s" % (len(da), gold(min(da)), gold(max(da)), gold(da[-1])))
        self.assertEqual(w["item901"], "1:14 days: not enough history")
        d = self.de
        normal, preis = werte(ITEMS[730])
        da = [x for x in normal if x is not None]
        self.assertEqual(d["item730"], "g:14:14:14 Tage: von %s bis %s, heute %s (günstig)" % (gold(min(da)), gold(max(da)), gold(preis)))
        self.assertTrue(d["item414"].endswith(" (teuer)"))
        # genaue Werte: Enden der Linie = lo/hi, heute = marktSuche.p (12g 34s 56c nach der Regel), sonst Feld 3 (1s)
        self.assertEqual(w["genau904"], "14 days: from 1g 00s to 2g 00s, today 12g 35s")
        self.assertEqual(w["genau905"], "14 days: from 1g 92s to 2g 00s, today 1s")
        self.assertEqual(d["item901"], "1:14 Tage: zu wenig Verlauf")

    def test_objekte_je_graph(self):
        self.assertEqual(self.en["objekte_spark"], "1:13:15:0")                  # 1 Rahmen, 13 Linien, 14 Punkte + letzter Punkt
        self.assertEqual(self.punkte["objekte_spark"], "1:0:15:0")
        self.assertEqual(self.en["objekte_zeile"], "1:0:2:2")
        self.assertEqual(self.en["objekte_zeile_spark"], "2:13:17:2")

    def test_farbe_und_unterbrechung(self):
        w = self.en
        zustand, striche, punkte, letzter, gezeigt, farbe, tipp = w["s730"].split("|")
        self.assertEqual((zustand, striche, punkte, letzter, gezeigt, rot_anteil(farbe)), ("linie", "13", "0", "true", "true", GRUEN))
        self.assertTrue(tipp.startswith("14 days: from "))
        x1, xl, ymin, ymax, dicke = w["s730.lage"].split(":")
        self.assertEqual((x1, xl), ("2.0", "46.0"))                               # Rand 2 px, 48 px breit
        self.assertGreaterEqual(float(ymin), 2.0)
        self.assertLessEqual(float(ymax), 12.0)
        self.assertEqual(dicke, "1.3")
        self.assertEqual(w["s730.letzter"].split(":")[0], "46.0")              # der letzte Wert ist hervorgehoben
        s = w["s414"].split("|")[1:]
        self.assertEqual((s[0], s[1], s[2], rot_anteil(s[4])), ("4", "0", "true", ROT))          # 5 Werte am Ende: 4 Linien
        self.assertEqual(rot_anteil(w["s765"].split("|")[5]), BLAU)
        s = w["s900"].split("|")[1:]
        normal, _ = werte(ITEMS[900])
        linien = sum(1 for i in range(13) if normal[i] is not None and normal[i + 1] is not None)
        einzeln = sum(1 for i in range(14) if normal[i] is not None and (i == 0 or normal[i - 1] is None)
                      and (i == 13 or normal[i + 1] is None))
        self.assertEqual((int(s[0]), int(s[1]), rot_anteil(s[4])), (linien, einzeln, GRAU))       # Luecken brechen, ohne Lage grau
        self.assertGreaterEqual(einzeln, 1)

    def test_platzhalter_und_aus(self):
        w = self.en
        self.assertEqual(w["s901"], "leer|0|0|false|true||14 days: not enough history")   # gleich grosser Platz mit Kurzinfo
        self.assertEqual(w["aus"], "aus|0|0|false|false||nil")
        self.assertEqual(w["s730b"].split("|")[:5], ["linie", "13", "0", "true", "true"])

    def test_keine_neuen_objekte(self):
        for w in (self.en, self.punkte):
            self.assertEqual(w["nichts_neu_spark"], "0:0:0:0")
            self.assertEqual(w["nichts_neu_zeile"], "0:0:0:0")
            self.assertEqual(w["nichts_neu_handeln"], "0:0:0:0")
            self.assertEqual(w["nichts_neu_markt"], "0:0:0:0")

    def test_kampf_und_unsichtbar(self):
        w = self.en
        self.assertEqual(w["kampf"], "wartet:13:true")                          # das alte Bild bleibt, nichts wird gezeichnet
        self.assertEqual(w["nach_kampf"], "4:nil")                              # OnShow holt 414 nach
        self.assertEqual(w["unsichtbar"], "wartet:4:true")
        self.assertEqual(w["sichtbar"], "13:nil")
        self.assertEqual(w["zeile_kampf"], "false:true")

    def test_maus_und_klick(self):
        self.assertTrue(self.en["maus"].startswith("14 days: from "))
        self.assertEqual(self.en["klick"], "1")

    def test_ohne_createline_punkte(self):
        s = self.punkte["s730"].split("|")
        self.assertEqual((s[0], s[1], s[2], s[3]), ("linie", "0", "14", "true"))

    def test_itemzeile(self):
        w = self.en
        self.assertEqual(w["anker"], "RIGHT:true:LEFT:-6")
        self.assertTrue(w["z730"].startswith("true|13|nil|item:730"))
        # langer Name: der Graph weicht, der Name bleibt so lang wie vorher; der Text steht im Tooltip der Zeile
        gezeigt, striche, ohne, tipp = w["z414"].split("|")
        self.assertEqual((gezeigt, striche), ("false", "0"))
        self.assertTrue(ohne.startswith("14 days: from "))
        self.assertIn(ohne, tipp)
        self.assertTrue(w["z414_ohne_menge"].startswith("true|4|nil|"))          # ohne "20x" und rechts passt er
        self.assertTrue(w["z999"].startswith("false|0|nil|"))                    # kein Verlauf: Zeile wie bisher
        self.assertTrue(w["z730_aus"].startswith("false|0|nil|"))
        self.assertTrue(w["z901"].startswith("true|0|nil|"))                     # Platzhalter
        self.assertEqual(w["leer"], "false|0|nil|")
        self.assertEqual(w["zeile_ohne_abschnitt"], "false:true:nil")

    def test_ansicht_handeln(self):
        w = self.en
        # S2d (GB.BaueTabelle in 760 x 500): Alle mit Name 162 px; der lange Name (30 Zeichen) laesst dort keinen Platz, die anderen
        # zeigen den Graphen; ohne Verlauf keiner. Verkaufen (Exportfelder 03.12.: frei, Markt, Chance) hat 160 px: wie Alle.
        self.assertEqual(w["handeln_alle"], "730+ 414- 765+ 999-")
        self.assertEqual(w["handeln_alle_breite"], "162")
        self.assertEqual(w["handeln_verkaufen"], "414- 765+")
        self.assertEqual(w["handeln_verkaufen_breite"], "160")
        self.assertIn("14 days: from ", w["handeln_tipp"])                       # 414 ohne Graph: Text im Tooltip
        self.assertEqual(w["ohne_abschnitt_ansichten"].split(" | ")[1], "730- 414- 765- 999-")

    def test_ansicht_markt(self):
        w = self.en
        self.assertEqual(sorted(w["markt"].split(" ")), ["414-", "730+", "765+", "999-"])
        self.assertEqual(sorted(w["ohne_abschnitt_ansichten"].split(" | ")[0].split(" ")), ["414-", "730-", "765-", "999-"])


if __name__ == "__main__":
    unittest.main()
