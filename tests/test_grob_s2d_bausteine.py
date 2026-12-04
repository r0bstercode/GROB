"""S2d Teil 1: die Grundlagen des Spielfensters in addon\\RobsHandel\\GrobBausteine.lua (Zahl, Belegwort, Tabelle, Kachelreihe,
Filterleiste) als Paare zu den Bausteinen der Seite (handel\\fenster\\bausteine.py, seiten.py). Gebrauchsanleitung:
doku\\Spielfenster-Bausteine.md.

Struktur (ohne Interpreter): jede Bau-Funktion hat ihr Fuellen, Rahmen nur in Baue-Funktionen, Kampfregel in der Tabelle, Texte in beiden
Sprachen, das Symbol nur ueber GB.Sym (aus GrobSymbole.lua), keine festen Farbzahlen in den neuen Teilen, die Anleitung nennt jede Funktion.
Lua (mit lua5.1, sonst uebersprungen): GB.Zahl wie seiten.zahl, Belegwoerter, Spaltenarten, Blaettern ohne neue Rahmen, Tooltip mit den
weggefallenen Spalten, leise Zeilen am Ende, Kampf, Kachelreihe und Filterleiste, mit und ohne GB.Sym.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from handel.fenster import bausteine, seiten
from tests.geld_lua import GELD_LUA, buchstaben
from tests.test_grob_fenster import PROJEKT, QUELLE, funktionen, ohne_kommentare, text
from tests.test_grob_kalender import lua_interpreter

LUA = lua_interpreter()
DOKU = PROJEKT / "doku" / "Spielfenster-Bausteine.md"
NEU = ("GB.Zahl", "GB.BelegWort", "GB.Beleg", "GB.BaueTabelle", "GB.FuelleTabelle", "GB.TabellenHoehe",
       "GB.BaueKachelReihe", "GB.FuelleKachelReihe", "GB.BaueFilterLeiste", "GB.FuelleFilterLeiste",
       "GB.BaueKarte", "GB.FuelleKarte", "GB.KartenHoehe", "GB.KartenInnen",
       "GB.BaueAuswahl", "GB.ZeigeAuswahl", "GB.SchliesseAuswahl", "GB.AuswahlOffen")


def s2d_teil():
    roh = text("GrobBausteine.lua")
    return roh[roh.index("-- S2d Grundlagen"):]


class Struktur(unittest.TestCase):
    def test_paare_und_rahmen(self):
        t = dict(funktionen(ohne_kommentare(text("GrobBausteine.lua"))))
        for name in NEU:
            self.assertIn(name, t, name)
        for name in ("Tabelle", "KachelReihe", "FilterLeiste"):
            self.assertIn("GB.Fuelle" + name, t)
        for name, abschnitt in t.items():
            if name.startswith("GB.Fuelle") or name in ("ZeichneTabelle", "GB.Zahl", "GB.Beleg"):
                self.assertNotRegex(abschnitt, r"CreateFrame|CreateFontString|CreateTexture|GB\.Baue\w+\(", name)

    def test_kampfregel_tabelle(self):
        roh = ohne_kommentare(s2d_teil())
        z = roh[roh.index("ZeichneTabelle = function(t)"):]
        self.assertLess(z.index("GB.Kampf()"), z.index("FuelleTabellenZeile("))
        self.assertIn("t.wartet = true", z)
        self.assertIn('t:SetScript("OnShow"', roh)

    def test_symbol_nur_ueber_gb_sym(self):
        roh = ohne_kommentare(text("GrobBausteine.lua"))
        self.assertNotRegex(roh, r"function GB\.Sym\s*\(|GB\.Sym\s*=")             # GB.Sym kommt aus GrobSymbole.lua (S13)
        self.assertIn('type(GB.Sym) ~= "function"', roh)
        self.assertNotRegex(roh, r"function GB\.Sym(Text|Pfad|Koord)")                # die stehen in GrobSymbole.lua

    def test_keine_festen_farben(self):
        roh = ohne_kommentare(s2d_teil())
        self.assertNotRegex(roh, r'"[0-9a-fA-F]{6}"|\|c[fF][fF][0-9a-fA-F]{6}')
        self.assertNotRegex(roh, r"SetTextColor\(\s*[0-9.]")
        alles = ohne_kommentare(text("GrobBausteine.lua"))
        self.assertNotRegex(alles, r"\{\s*1\s*,\s*1\s*,\s*1\s*\}")                 # Weiss nur ueber GB.WEISS

    def test_texte_in_beiden_sprachen(self):
        roh = text("GrobBausteine.lua")
        de = roh[roh.index("local DE = {"):roh.index("local EN = {")]
        en = roh[roh.index("local EN = {"):]
        for k in ("beleg_gemessen", "beleg_nachgelesen", "beleg_geschaetzt", "beleg_vermutet", "beleg_veraltet", "beleg_keine_daten",
                  "tab_seite", "tab_zurueck", "tab_weiter", "tab_leer"):
            self.assertRegex(de, r"\b%s = " % k, k)
            self.assertRegex(en, r"\b%s = " % k, k)
        # Belegwoerter wie die Seite
        for wort in ("gemessen", "nachgelesen", "geschätzt", "vermutet", "veraltet", "keine Daten"):
            self.assertIn(wort, bausteine.BELEGE)
            self.assertIn('"%s"' % wort, de)

    def test_anleitung_nennt_jede_funktion(self):
        doku = DOKU.read_text(encoding="utf8")
        for name in NEU:
            self.assertIn(name, doku, name)
        for wort in ("760", "500", "RH.Grob.Flaeche", "544", "316", "256", "380"):
            self.assertIn(wort, doku)


HARNESS = r"""
local ordner, mitSym = arg[1], arg[2] == "1"
local zaehler = { frame = 0, schrift = 0, bild = 0 }
local function Attrappe(art)
  local o = { _shown = art ~= "Frame" and art ~= "Button", _scripts = {}, _art = art, _alpha = 1 }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then return function(self, s) self._text = s end
    elseif k == "GetText" then return function(self) return self._text end
    elseif k == "Show" then return function(self) self._shown = true; if self._scripts.OnShow then self._scripts.OnShow(self) end end
    elseif k == "Hide" then return function(self) self._shown = false end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "IsVisible" then return function(self) return true end
    elseif k == "SetScript" then return function(self, n, f) self._scripts[n] = f end
    elseif k == "SetSize" then return function(self, w, h) self._w = w; self._h = h end
    elseif k == "SetWidth" then return function(self, w) self._w = w end
    elseif k == "SetHeight" then return function(self, h) self._h = h end
    elseif k == "GetWidth" then return function(self) return self._w or 0 end
    elseif k == "GetHeight" then return function(self) return self._h or 0 end
    elseif k == "SetAlpha" then return function(self, a) self._alpha = a end
    elseif k == "SetPoint" then return function(self, a, b, c, d, e) self._punkt = { a, b, c, d, e } end
    elseif k == "SetTexture" then return function(self, x) self._bild = x end
    elseif k == "CreateTexture" then return function() zaehler.bild = zaehler.bild + 1; return Attrappe("Texture") end
    elseif k == "CreateFontString" then return function() zaehler.schrift = zaehler.schrift + 1; return Attrappe("FontString") end
    elseif k == "CreateLine" then return nil
    elseif not string.match(k, "^%u") then return nil
    end
    return function() return nil end
  end })
end
CreateFrame = function(art) zaehler.frame = zaehler.frame + 1; return Attrappe(art or "Frame") end
UIParent = Attrappe("Frame")
GetLocale = function() return "enUS" end
local tipp = {}
GameTooltip = Attrappe("Frame")
GameTooltip.SetOwner = function() tipp = {} end
GameTooltip.AddLine = function(_, s) table.insert(tipp, s) end
GameTooltip.SetText = function(_, s) table.insert(tipp, s) end
GameTooltip.SetItemByID = function(_, id) table.insert(tipp, "ITEM" .. id) end
local kampf = false
InCombatLockdown = function() return kampf end
C_Item = { GetItemNameByID = function(id) if id == 2 then return nil end return "Item " .. id end, GetItemQualityByID = function() return 3 end }
GetItemIcon = function() return 134400 end
time = os.time
date = os.date
print = function() end
RobsHandelDB = { grob = {}, zustand = {}, eintraege = {} }

local RH = {}
RH.Sicher = function(_, f, ...) return f(...) end
RH.Bei = function() end
-- GELDREGEL
RH.daten = { erzeugt = os.time() }
assert(loadfile(ordner .. "/GrobSprache.lua"))("RobsHandel", RH)
assert(loadfile(ordner .. "/GrobBausteine.lua"))("RobsHandel", RH)
local GB = RH.GB
if mitSym then
  GB.Sym = function(begriff) if begriff == "kaputt" then error("x") end return "[" .. begriff .. "]" end
end
local function Aus(k, w) io.write(k, "=", (string.gsub(tostring(w), "\n", " / ")), "\n") end

-- Zahl
for _, n in ipairs({ 0, 7, 999, 1000, 12345, 1234567, -4321 }) do Aus("zahl." .. n, GB.Zahl(n)) end
Aus("zahl.komma", GB.Zahl(1.15, 1))
Aus("zahl.nil", GB.Zahl(nil))
Aus("zahl.minusnull", GB.Zahl(-0.01, 1))
-- Beleg
for _, w in ipairs({ "gemessen", "geschätzt", "veraltet", "keine Daten", "irgendwas" }) do Aus("beleg." .. w, GB.Beleg(w)) end
Aus("beleg.schluessel", tostring(GB.BelegWort("Vermutet")) .. ":" .. tostring(GB.BelegWort("quatsch")))

-- Tabelle: 6 Spalten, 3 gebaute Zeilen, schmal (Zweck faellt weg)
local eltern = Attrappe("Frame")
local geklickt = nil
local t = GB.BaueTabelle(eltern, {
  { titel = "Action", art = "aktion", breite = 50 },
  { titel = "Item", art = "item" },
  { titel = "Qty", art = "zahl", breite = 34 },
  { titel = "Limit", art = "geld", breite = 78, geldart = "genau" },
  { titel = "Purpose", art = "text", breite = 70, weg = true },
  { titel = "State", art = "zustand", breite = 52 },
}, { breite = 316, zeilen = 3, klick = function(r, taste) geklickt = r.zellen[3] .. ":" .. tostring(taste) end })
Aus("tab.hoehe_zeile", t.hoehe)
Aus("tab.weg", tostring(t.spalten[5].aus) .. ":" .. tostring(t.spalten[2].w))
local f0, s0, b0 = zaehler.frame, zaehler.schrift, zaehler.bild
local zeilen = {}
for i = 1, 7 do
  zeilen[i] = { zellen = { { wort = "Buy", symbol = "aktion_kaufen" }, { item = 10 + i, name = "Thing " .. i, q = 2 }, 1000 * i,
                           { kupfer = 123456 * i, vor = "max" }, "raid", { beleg = (i == 1) and "veraltet" or "gemessen" } },
                tipp = "line " .. i, leise = (i == 1) }
end
local alle = GB.FuelleTabelle(t, zeilen, { fuss = "All 7 actions" })
local z1 = t.zeilen[1]
Aus("tab.alle", tostring(alle))
Aus("tab.z1", z1.zellen[1].text._text .. " | " .. z1.zellen[2].text._text .. " | " .. z1.zellen[3].text._text .. " | " ..
              z1.zellen[4].text._text .. " | " .. z1.zellen[6].text._text)
Aus("tab.z5", tostring(z1.zellen[5]))
Aus("tab.seite", t.seitenText._text .. ":" .. tostring(t.zurueck._shown) .. ":" .. tostring(t.fuss._shown) .. ":" .. t.fussText._text)
z1._scripts.OnEnter(z1)
Aus("tab.tipp", table.concat(tipp, " # "))
z1._scripts.OnClick(z1, "RightButton")
Aus("tab.klick", geklickt)
t.weiter._scripts.OnClick(t.weiter)
t.weiter._scripts.OnClick(t.weiter)
Aus("tab.seite3", t.seitenText._text .. ":" .. tostring(t.zeilen[1]._shown) .. ":" .. tostring(t.zeilen[2]._shown) .. ":" .. tostring(t.zeilen[1]._alpha))
Aus("tab.letzte", t.zeilen[1].zellen[2].text._text)
Aus("tab.neu", (zaehler.frame - f0) .. ":" .. (zaehler.schrift - s0) .. ":" .. (zaehler.bild - b0))
Aus("tab.hoehe", GB.TabellenHoehe(t))
-- Name noch nicht im Client
local ok2 = GB.FuelleTabelle(t, { { zellen = { "Buy", { item = 2, name = "Fallback" }, nil, nil, nil, "x" } } }, { seite = 1 })
Aus("tab.nachladen", tostring(ok2) .. ":" .. t.zeilen[1].zellen[2].text._text .. ":" .. t.zeilen[1].zellen[3].text._text)
-- leer
GB.FuelleTabelle(t, {}, { leer = "Nothing to do." })
Aus("tab.leer", tostring(t.leer._shown) .. ":" .. t.leer._text .. ":" .. tostring(t.zeilen[1]._shown))
-- Kampf: nichts gezeichnet, OnShow holt nach
kampf = true
GB.FuelleTabelle(t, zeilen, { seite = 1 })
Aus("tab.kampf", tostring(t.wartet) .. ":" .. tostring(t.zeilen[1]._shown))
kampf = false
t:Show()
Aus("tab.nach_kampf", tostring(t.wartet) .. ":" .. tostring(t.zeilen[1]._shown))
-- breit: Zweck bleibt
local t2 = GB.BaueTabelle(eltern, { { titel = "Item", art = "item" }, { titel = "Purpose", art = "text", breite = 70, weg = true } }, { breite = 544, zeilen = 2 })
Aus("tab2.weg", tostring(t2.spalten[2].aus))
-- Status und {ok} aus dem Symbolsatz beim Aufruf (ohne ihn die alten Texturen)
Aus("status", GB.Status("ok", "fine") .. " # " .. GB.Symbole("{ok} {nein} {quatsch}") .. " # " .. GB.SymboleAlsText("{alt}"))
-- zu eng geplant: die Itemspalte faellt auch ohne weg-Spalten unter Bild + 12 Zeichen -> t.zuEng (die Tabelle oben: 78 < 86)
Aus("tab.zueng", tostring(t.zuEng) .. ":" .. tostring(t2.zuEng) .. ":" .. tostring(t.nameMin))

-- Kachelreihe
local r = GB.BaueKachelReihe(eltern, 3, 544)
local liste = { { titel = "Supply", wert = "12 of 20", symbol = "zustand_ok" }, { titel = "Raid", wert = "2 evenings", klein = "tight", farbe = "gelb" } }
local n = GB.FuelleKachelReihe(r, liste)
Aus("kachel.n", n .. ":" .. tostring(r.kacheln[3]._shown) .. ":" .. tostring(r.kacheln[1]._w))
Aus("kachel.titel", r.kacheln[1].titel._text .. ":" .. liste[1].titel)
GB.FuelleKachelReihe(r, liste)
Aus("kachel.titel2", r.kacheln[1].titel._text)
GB.FuelleKachelReihe(r, { { titel = "Broken", wert = "1", symbol = "kaputt" } })
Aus("kachel.kaputt", r.kacheln[1].titel._text)

-- Filterleiste
local gewaehlt = nil
local fl = GB.BaueFilterLeiste(eltern, { { schluessel = "zeit", titel = "Time", wahl = { { "7", "7 days" }, { "30", "30 days", symbol = "zeit" } } } },
                               function(g, w) gewaehlt = g .. ":" .. w end)
local breite = GB.FuelleFilterLeiste(fl, { zeit = "30" })
local k1, k2 = fl.gruppen[1].knoepfe[1], fl.gruppen[1].knoepfe[2]
Aus("filter.breite", tostring(breite > 0))
Aus("filter.text", k1.text._text .. ":" .. k2.text._text)
Aus("filter.wahl", tostring(k1.wahl and k1.wahl._shown) .. ":" .. tostring(k2.wahl and k2.wahl._shown))
k1._scripts.OnClick(k1)
Aus("filter.klick", gewaehlt)

-- Auswahl (Welle 4): einmal gebaut, Zeigen baut nichts; unter dem Knopf, passt es dort nicht darueber; bis drei Spalten; "+n", wenn
-- mehr da sind als Platz; derselbe Knopf schliesst; im Kampf nichts
local fl2 = Attrappe("Frame")
fl2.breite, fl2.hoehe = 760, 500
local gew = nil
local aw = GB.BaueAuswahl(fl2, { spalten = 3, zeilen = 4, klick = function(w, _, von) gew = tostring(w) .. ":" .. tostring(von) end })
local fa = zaehler.frame + zaehler.schrift + zaehler.bild
local ein = {}
for i = 1, 10 do ein[i] = { wert = i, text = "Entry " .. i, zusatz = (i == 3) and "unchecked" or nil } end
GB.ZeigeAuswahl(aw, ein, { x = 700, y = 100, h = 20, gewaehlt = 3, von = "k" })
Aus("aw.unten", aw.x .. ":" .. aw.y .. ":" .. aw.spalten .. "x" .. aw.zeilen .. ":" .. aw._w .. "x" .. aw._h .. ":" .. tostring(aw._shown) .. ":" ..
    tostring(aw.faenger._shown) .. ":" .. tostring(GB.AuswahlOffen(aw, "k")))
local mark = {}
for i, k in ipairs(aw.knoepfe) do if k._shown and k.wahl._shown then table.insert(mark, i) end end
Aus("aw.mark", table.concat(mark, ","))
aw.knoepfe[5]._scripts.OnClick(aw.knoepfe[5])
Aus("aw.klick", tostring(gew) .. ":" .. tostring(aw._shown) .. ":" .. tostring(aw.faenger._shown))
GB.ZeigeAuswahl(aw, ein, { x = 0, y = 470, h = 20, von = "k2" })
Aus("aw.oben", aw.x .. ":" .. aw.y .. ":" .. aw._h)
GB.ZeigeAuswahl(aw, ein, { x = 0, y = 470, h = 20, von = "k2" })
Aus("aw.toggle", tostring(aw._shown))
for i = 11, 13 do ein[i] = { wert = i, text = "Entry " .. i } end
GB.ZeigeAuswahl(aw, ein, { x = 0, y = 0, h = 20 })
local letzter = nil
for _, k in ipairs(aw.knoepfe) do if k._shown then letzter = k end end
Aus("aw.mehr", aw.gezeigt .. ":" .. tostring(letzter.text._text))
letzter._scripts.OnClick(letzter)
Aus("aw.mehr_klick", tostring(aw._shown))
GB.SchliesseAuswahl(aw)
kampf = true
Aus("aw.kampf", tostring(GB.ZeigeAuswahl(aw, ein, { x = 0, y = 0, h = 20 })) .. ":" .. tostring(aw._shown))
kampf = false
Aus("aw.neu", zaehler.frame + zaehler.schrift + zaehler.bild - fa)
"""


def lauf(mit_sym=False):
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "s2d.lua"
        skript.write_text(HARNESS.replace("-- GELDREGEL", GELD_LUA), encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), "1" if mit_sym else "0"], capture_output=True, text=True,
                           timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return buchstaben(dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z))


def ohne_farbe(s):
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", s)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = lauf()
        cls.s = lauf(mit_sym=True)

    def test_zahl_wie_die_seite(self):
        for n in (0, 7, 999, 1000, 12345, 1234567, -4321):
            self.assertEqual(self.a["zahl.%d" % n], seiten.zahl(n), n)
        self.assertEqual(self.a["zahl.komma"], "1,2")
        self.assertEqual(self.a["zahl.nil"], "-")
        self.assertEqual(self.a["zahl.minusnull"], "0")

    def test_beleg(self):
        self.assertEqual(ohne_farbe(self.a["beleg.gemessen"]), "measured")
        self.assertIn("9aa3ad", self.a["beleg.gemessen"])
        self.assertIn("e3b341", self.a["beleg.veraltet"])
        self.assertIn("e3b341", self.a["beleg.keine Daten"])
        self.assertEqual(ohne_farbe(self.a["beleg.geschätzt"]), "estimated")
        self.assertEqual(ohne_farbe(self.a["beleg.irgendwas"]), "irgendwas")
        self.assertEqual(self.a["beleg.schluessel"], "vermutet:nil")

    def test_tabelle(self):
        a = self.a
        self.assertEqual(a["tab.hoehe_zeile"], "24")
        self.assertTrue(a["tab.weg"].startswith("true:"))                              # 316 px: Zweck faellt in den Tooltip
        self.assertEqual(a["tab.weg"], "true:78")                                   # 316 - 50 - 34 - 78 - 52 - 4 Abstaende
        self.assertEqual(a["tab.alle"], "true")
        z1 = [ohne_farbe(x) for x in a["tab.z1"].split(" | ")]
        self.assertEqual(z1, ["Buy", "Item 12", "2.000", "max 24g 69s 12c", "measured"])   # leise Zeile (1) ans Ende
        self.assertEqual(a["tab.z5"], "nil")
        self.assertEqual(a["tab.seite"], "1/3:true:true:All 7 actions")
        self.assertIn("ITEM12", a["tab.tipp"])
        self.assertIn("line 2", a["tab.tipp"])
        self.assertIn("Purpose: raid", ohne_farbe(a["tab.tipp"]))
        self.assertEqual(a["tab.klick"], "2000:RightButton")
        self.assertEqual(a["tab.seite3"], "3/3:true:false:0.55")
        self.assertEqual(ohne_farbe(a["tab.letzte"]), "Item 11")
        self.assertEqual(a["tab.neu"], "0:0:0")                                       # Fuellen und Blaettern bauen nichts
        self.assertEqual(a["tab.nachladen"].split(":")[0], "false")
        self.assertIn("Fallback", a["tab.nachladen"])
        self.assertTrue(a["tab.nachladen"].endswith(":-") or ohne_farbe(a["tab.nachladen"]).endswith(":-"))
        self.assertEqual(a["tab.leer"], "true:Nothing to do.:false")
        self.assertEqual(a["tab.kampf"], "true:false")
        self.assertEqual(a["tab.nach_kampf"], "nil:true")
        self.assertEqual(a["tab2.weg"], "nil")
        # SpaltenLage meldet eine Tabelle, deren Itemspalte unter das Minimum faellt (Bild 24 + 12 x 5,2 px)
        self.assertEqual(a["tab.zueng"], "true:nil:86.4")
        st = [ohne_farbe(x) for x in a["status"].split(" # ")]
        self.assertEqual(st[0], r"|TInterface\RaidFrame\ReadyCheck-Ready:0|t fine")              # ohne Symbolsatz: Rueckfall
        self.assertIn("ReadyCheck-NotReady", st[1])
        self.assertTrue(st[1].endswith("{quatsch}"))
        self.assertEqual(st[2], "~")
        mit = [ohne_farbe(x) for x in self.s["status"].split(" # ")]
        self.assertEqual(mit[0], "[zustand_ok] fine")                                    # mit Symbolsatz: GB.Sym("zustand_ok", 0)
        self.assertEqual(mit[1], "[zustand_ok] [zustand_nein] {quatsch}")

    def test_symbol_mit_und_ohne_gb_sym(self):
        self.assertEqual(ohne_farbe(self.a["tab.z1"].split(" | ")[0]), "Buy")
        self.assertEqual(ohne_farbe(self.s["tab.z1"].split(" | ")[0]), "[aktion_kaufen] Buy")
        self.assertEqual(self.a["kachel.titel"], "Supply:Supply")
        self.assertEqual(self.s["kachel.titel"], "[zustand_ok] Supply:Supply")       # die Liste des Aufrufers bleibt
        self.assertEqual(self.s["kachel.titel2"], "[zustand_ok] Supply")
        self.assertEqual(self.s["kachel.kaputt"], "Broken")                           # Fehler in GB.Sym: ohne Symbol
        self.assertEqual(self.s["filter.text"], "7 days:[zeit] 30 days")

    def test_kachelreihe(self):
        self.assertEqual(self.a["kachel.n"], "2:false:268")                            # wie der Kopf: zwei Kacheln teilen 544 px

    def test_auswahl(self):
        a = self.a
        # 10 Eintraege, hoechstens 4 je Spalte: drei Spalten; rechts am Rand nach links geschoben, unter dem Knopf (100 + 20 + 2)
        self.assertEqual(a["aw.unten"], "366:122:3x4:394x80:true:true:true")
        self.assertEqual(a["aw.mark"], "3")
        self.assertEqual(a["aw.klick"], "5:k:false:false")                              # waehlen schliesst
        self.assertEqual(a["aw.oben"], "0:388:80")                                      # unten kein Platz: darueber
        self.assertEqual(a["aw.toggle"], "false")
        self.assertEqual(a["aw.mehr"], "12:+2")
        self.assertEqual(a["aw.mehr_klick"], "true")                                   # "+2" waehlt nichts
        self.assertEqual(a["aw.kampf"], "false:false")
        self.assertEqual(a["aw.neu"], "0")

    def test_filterleiste(self):
        self.assertEqual(self.a["filter.breite"], "true")
        self.assertEqual(self.a["filter.text"], "7 days:30 days")
        self.assertEqual(self.a["filter.klick"], "zeit:7")


if __name__ == "__main__":
    unittest.main()
