"""S2d: der Bereich Listen (GrobListen.lua mit GrobProfile.lua) wie die Seite /listen.

Struktur (ohne Interpreter): Woerter der Seite (Wagen / Vorrat / Wunsch, Markt, hast, Charakter, Level, Account), Bausteine statt eigener
Zeilen (Kachelreihe, Karten, Tabellen).
Lua (mit lua5.1, sonst uebersprungen): Grob.lua mit dem Bereich Listen, jeder Reiter gezeichnet: Kacheln und Karten ueberlappen nicht
und bleiben in der Flaeche 760 x 500, Kacheln in einer Reihe (mindestens 96 px), Zeilen und Knoepfe bleiben in ihrer Karte, Tabellen
sind nicht zu eng und ihre Spaltenkoepfe passen mit 6,5 px je Zeichen (Englisch und Deutsch). Kein neuer Rahmen beim Neuzeichnen,
Kampfregel, ohne Daten ein ruhiger Satz. Bedienung: Klick in "Alle Listen" waehlt, "+ Neue Liste" mit Zweck und Fuer schreibt
neue_liste ueber RH.Liste, "+ Liste" in der Itemsuche legt das Item ins Itemfeld der Uebersicht, Charakter-Klick oeffnet sein Profil.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.geld_lua import GELD_LUA, buchstaben
from tests.test_grob_fenster import QUELLE, funktionen, ohne_kommentare, text
from tests.test_grob_kalender import lua_interpreter

LUA = lua_interpreter()


def de_texte(datei):
    roh = text(datei)
    teil = roh[roh.index("local DE = {"):roh.index("local EN = {")]
    return dict(re.findall(r'(?m)^  (\w+) = "(.*)",$', teil))


class Struktur(unittest.TestCase):
    def test_kein_gewinn_und_nie_kurz(self):
        # Gestaltungsregeln Abschnitt 6: "Potenzial" heisst nicht "Gewinn" (das Ziel zeigt erwarteten, keinen realisierten Gewinn);
        # Regel 5: Geldspalten einer Tabelle sind nie kurz
        roh = text("GrobListen.lua")
        en = dict(re.findall(r'(?m)^  (\w+) = "(.*)",$', roh[roh.index("local EN = {"):]))
        de = de_texte("GrobListen.lua")
        self.assertEqual((de["sp_gewinn"], en["sp_gewinn"]), ("Potenzial", "Potential"))
        for k in de:
            if k.startswith(("sp_", "kz_", "k_")):
                self.assertNotIn(de[k], ("Gewinn", "Profit"), k)
                self.assertNotIn(en[k], ("Gewinn", "Profit"), k)
        self.assertNotIn('geldart = "kurz"', ohne_kommentare(roh))


    def test_woerter_wie_die_seite(self):
        de = de_texte("GrobListen.lua")
        for k, wort in (("art_wagen", "Wagen"), ("art_vorrat", "Vorrat"), ("art_wunsch", "Wunsch"), ("konto", "Account"),
                        ("alle_listen", "Alle Listen"), ("k_offen", "Offene Listen"), ("k_wagen", "Wagen auffüllen"),
                        ("k_vorrat", "Vorrat bis Ziel"), ("k_gekauft", "Gekauft, offene Wagen"), ("sp_markt", "Markt"), ("sp_hast", "hast"),
                        ("sp_char_name", "Charakter"), ("sp_stufe", "Level"), ("sp_fuer", "Für"), ("sp_frist", "Frist"),
                        ("abschliessen", "Erledigt"), ("loeschen", "Liste löschen")):
            self.assertEqual(de[k], wort, k)
        werte = " ".join(de.values())
        for alt in ("Einkaufszettel", "Preisbeobachtung", "Normalpreis", "Konto", "Stufe"):
            self.assertNotIn(alt, werte, alt)
        pr = de_texte("GrobProfile.lua")
        for k, wort in (("sp_menge", "Soll"), ("sp_da", "hast"), ("sp_markt", "Markt"), ("titel_neu", "Neues Profil"),
                        ("uebernehmen", "Als Profil mit Vorratsliste speichern"), ("sp_woche", "je Woche")):
            self.assertEqual(pr[k], wort, k)
        self.assertNotIn("Einkaufszettel", " ".join(pr.values()))

    def test_bausteine(self):
        t = dict(funktionen(ohne_kommentare(text("GrobListen.lua"))))
        self.assertIn("GB.BaueKachelReihe(", t["BaueEditor"])
        self.assertIn("GB.BaueTabelle(", t["BaueEditor"])
        self.assertIn("GB.BaueKarte(", t["BaueEditor"])
        for f in ("BaueCharaktere", "BaueZiel", "BaueSuche"):
            self.assertIn("BaueKartenTabelle(", t[f], f)
        self.assertIn("GB.BaueKachelReihe(", t["BaueZiel"])
        p = dict(funktionen(ohne_kommentare(text("GrobProfile.lua"))))
        self.assertIn("GB.BaueTabelle(", p["P.Baue"])
        self.assertIn("GB.BaueKarte(", p["P.Baue"])
        # Zweck und Fuer der neuen Liste gehen ueber RH.Liste.Neu (mehr), ohne Fuer bleibt es der Account wie bisher
        self.assertIn("RH.Liste.Neu(neuArt, e.neu.name:GetText() or \"\", mehr)", t["Anlegen"])


HARNESS = r"""
local ordner, locale = arg[1], arg[2]
local breit = tonumber(arg[3])
local function Laenge(s)
  s = string.gsub((string.gsub(tostring(s or ""), "|c%x%x%x%x%x%x%x%x", "")), "|r", "")
  s = string.gsub(s, "|T.-|t", "MM")
  local _, n = string.gsub(s, "[^\128-\191]", "")
  return n
end
local JETZT = os.time()
local texte = {}
local zaehler = { frame = 0 }
local function Attrappe(art)
  local o = { _shown = art ~= "Frame" and art ~= "Button", _scripts = {}, _alpha = 1 }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then return function(self, s) self._text = s; if s and s ~= "" then table.insert(texte, tostring(s)) end end
    elseif k == "GetText" then return function(self) return self._text end
    elseif k == "GetUnboundedStringWidth" and breit then return function(self) return breit * Laenge(self._text) end
    elseif k == "Show" then return function(self) self._shown = true; if self._scripts.OnShow then self._scripts.OnShow(self) end end
    elseif k == "Hide" then return function(self) self._shown = false end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "IsVisible" then return function(self) return true end
    elseif k == "HasFocus" then return function(self) return self._fokus == true end
    elseif k == "SetFocus" then return function(self) self._fokus = true end
    elseif k == "ClearFocus" then return function(self) self._fokus = false end
    elseif k == "SetScript" then return function(self, n, f) self._scripts[n] = f end
    elseif k == "GetScript" then return function(self, n) return self._scripts[n] end
    elseif k == "SetSize" then return function(self, w, h) self._w = w; self._h = h end
    elseif k == "SetWidth" then return function(self, w) self._w = w end
    elseif k == "SetHeight" then return function(self, h) self._h = h end
    elseif k == "GetWidth" then return function(self) return self._w or 0 end
    elseif k == "GetHeight" then return function(self) return self._h or 0 end
    elseif k == "SetAlpha" then return function(self, a) self._alpha = a end
    elseif k == "SetAllPoints" then return function(self, f) self._alle = f end
    elseif k == "ClearAllPoints" then return function(self) self._punkt = nil end
    elseif k == "SetPoint" then return function(self, a, b, c, d, e) self._punkt = { a, b, c, d, e } end
    elseif k == "GetPoint" then return function(self) local p = self._punkt or {} return p[1], nil, p[3], p[4], p[5] end
    elseif k == "CreateTexture" then return function() return Attrappe("Texture") end
    elseif k == "CreateFontString" then return function() return Attrappe("FontString") end
    elseif k == "CreateLine" then return function() return Attrappe("Line") end
    elseif not string.match(k, "^%u") then return nil
    end
    return function() return nil end
  end })
end
CreateFrame = function(art) zaehler.frame = zaehler.frame + 1; return Attrappe(art or "Frame") end
UIParent = Attrappe("Frame")
GetLocale = function() return locale end
local tipp = {}
GameTooltip = Attrappe("Frame")
GameTooltip.SetOwner = function() tipp = {} end
GameTooltip.AddLine = function(_, s) table.insert(tipp, s) end
GameTooltip.SetText = function(_, s) table.insert(tipp, s) end
local kampf = false
InCombatLockdown = function() return kampf end
C_Item = { GetItemNameByID = function(i) return "Item " .. i end, GetItemCount = function(i, bank) if bank then return 7 end return 3 end }
time = os.time
date = os.date
GetTime = os.time
GetMoney = function() return 4000000 end
UnitClass = function() return "x", "K1" end
SlashCmdList = {}
UISpecialFrames = {}
print = function() end

RobsHandelDB = { grob = { bereich = "listen" }, nr = 7, zustand = {}, eintraege = {}, bestand = {
  ["Tom Eiche"] = { realm = "Forever", ident = { zeit = JETZT - 60, k = "K1", r = "Mensch", f = "Allianz", s = 60, g = "Gilde" },
                    gold = { zeit = JETZT - 60, k = 12345678 } },
  ["Lager Dienst mit sehr langem Namen"] = { realm = "Forever", ident = { zeit = JETZT - 86400, k = "K2", r = "Zwerg", f = "Allianz", s = 42 },
                    gold = { zeit = JETZT - 86400, k = 90000 } },
} }

local RH = {}
RH.Bei = function() end
RH.Spaeter = function() end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Fehler = function(was, t) error(tostring(was) .. ": " .. tostring(t)) end
RH.Name = function() return "Tom Eiche" end
RH.Realm = function() return "Forever" end
RH.bereit = true
RH.version = "0.38.0"
RH.nrBeimLaden = 7
RH.quittungGilt = true
RH.datenLage = "ok"
-- GELDREGEL
local journal = {}
RH.ListenAenderung = function(op, t)
  local e = { op = op, tid = "T" .. (#journal + 1) }
  for k, v in pairs(t) do e[k] = v end
  table.insert(journal, e)
  return e
end
local LANG = "Major Healing Potion of the Very Long Name for Tests"
local SICHT = {
  folge = { "L1", "L2", "L3", "L4", "L5", "L7" },
  listen = { L1 = { id = "L1", art = "vorrat", name = "Raidvorrat mit einem recht langen Namen", besitzer = "Tom Eiche-Forever", zweck = "raid",
                    vorlage = "v_k1", aktivitaet = "raid", abende = 2, reserve = 1.5, stand = "folgt" },
             L2 = { id = "L2", art = "wagen", name = "Wagen 03.12.", besitzer = "account", frist = "2026-12-07", wartet = true },
             L3 = { id = "L3", art = "wunsch", name = "Billige Flasks", zweck = "verkauf" },
             L4 = { id = "L4", art = "vorrat", name = "Kraeuter" },
             L5 = { id = "L5", art = "wagen", name = "Fuenfte Liste" },
             L7 = { id = "L7", art = "wagen", name = "Verkaufen 20x Flask" } },
  zeilen = { { id = "Z1", liste = "L1", item = 13446, min = 10, ziel = 20, max = 40, kauflimit = 30000 },
             { id = "Z2", liste = "L1", item = 13510, min = 2, ziel = 4, kauflimit = 300000 },
             { id = "Z3", liste = "L2", item = 13510, menge = 5, kauflimit = 1200000, gekauft = 2, unterwegs = 1, zustand = "in_post" },
             { id = "Z4", liste = "L3", item = 13510, menge = 3, zielpreis = 900000 },
             { id = "Z5", liste = "L7", item = 13467, menge = 60, kauflimit = 20000 },
             { id = "Z6", liste = "L7", item = 8846, menge = 30 } },
  gekauft = {}, wartet = 2 }
for i = 1, 9 do table.insert(SICHT.zeilen, { id = "W" .. i, liste = "L4", item = 3000 + i, min = 5, ziel = 10, kauflimit = 1000 * i }) end
RH.ListenSicht = function() return SICHT end
local function Paket()
  return {
    erzeugt = JETZT - 600,
    tooltip = { [13510] = { n = 353533 }, [13446] = { n = 12000 }, [13467] = { n = 15000 }, [3001] = { n = 900 }, [3002] = { n = 5000 } },
    listenBestand = { [13446] = { g = 5, orte = { { n = "Tom Eiche", t = 3, b = 2 } } } },
    -- Runde 2 der Exportfelder (doku\Spielfenster-Exportfelder-2026-12-03.md): b je Charakter, t je Ziel, listenBudget
    charaktere = { { s = "Tom Eiche-Forever", k = "K1", b = { { n = "first aid", s = 38, m = 75 }, { n = "herbalism", s = 300, m = 300, h = 1 },
                                                               { n = "alchemy", s = 285, m = 300 }, { n = "cooking", s = 1 } } },
                   { s = "Neu-Forever", k = "K3" } },
    listenZiele = { { l = "L7", id = 13510, name = "Flask of the Titans", art = "v", s = 20, h = 20, k = 9120000, zk = 6000000, f = 10000000,
                      kann = 1, zu = 3, vg = 1500000, vs = 480000, vt = 4,
                      t = { { id = 13467, b = 60, fr = 20, fe = 40, m = 15000, li = 20000, k = 600000, w = "kaufen" },
                            { id = 8846, b = 30, fe = 30, w = "herstellen" } } },
                    { l = "L8", id = 13446, name = LANG, art = "h", s = 10, h = 10, oa = 1, kann = 0 } },
    versorgung = { items = { { id = 13446, name = LANG, bestand = 5 } } },
    vorlagen = { { k = "v_k1", n = "Raid Grundbedarf", kl = "K1", r = "Tank", g = 1, zw = 1, pl = { "Heilung", "Flask" },
                   akt = { { k = "raid", n = "Raid", e = "Abend" } },
                   items = { { id = 13446, n = LANG, pl = "Heilung", g = 1, v = { raid = { 5, 0 } } },
                             { id = 13510, n = "Flask of the Titans", pl = "Flask", g = 1, v = { raid = { 1, 0 } } } } } },
    vorlagePreise = { [13446] = { p = 12000 }, [13510] = { p = 353533 } },
    listenBudget = { t = { versorgung = { einsatz = 1000000 }, handel = { einsatz = 452011, grenze = 3000000 },
                           berufe = { einsatz = 500000, grenze = 400000, u = 1 } },
                     reserve = 500000, gold = 1430303, verplant = 1908462, fehlt = 978159, bz = 18, zr = 8 },
  }
end
-- Paket ohne die Felder der Runde 2: wie bisher
local function PaketAlt()
  local d = Paket()
  d.listenBudget = nil
  d.listenZiele[1].t = nil
  d.charaktere[1].b = nil
  return d
end
RH.daten = Paket()

for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "GrobSymbole.lua", "GrobKopf.lua", "Grob.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local zeichner = {}
local anmelden = RH.GrobBereich
RH.GrobBereich = function(k, baue, zeichne, ...) zeichner[k] = zeichne; return anmelden(k, baue, zeichne, ...) end
for _, f in ipairs({ "ListenEdit.lua", "GrobProfile.lua", "GrobListen.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local function Aus(k, w) io.write(k, "=", (string.gsub(tostring(w), "\n", " / ")), "\n") end

local W, H = RH.Grob.Flaeche()
Aus("flaeche", W .. "x" .. H)

-- Lage eines Rahmens in der Seite p (x von links, y von oben nach unten positiv); SetAllPoints = Lage des Bezugs
local function Rechteck(f, p)
  if f == p then return 0, 0, W, H end
  if f._alle then
    local x, y, w, h = Rechteck(f._alle, p)
    return x, y, w, h
  end
  local pt = f._punkt
  if not pt or not pt[2] then return nil end
  local rx, ry, rw, rh = Rechteck(pt[2], p)
  if not rx then return nil end
  local ax, ay = rx, ry
  if pt[3] == "BOTTOMLEFT" then ay = ry + rh elseif pt[3] == "TOPRIGHT" then ax = rx + rw elseif pt[3] ~= "TOPLEFT" then return nil end
  if pt[1] == "TOPRIGHT" then ax = ax - (f._w or 0) elseif pt[1] ~= "TOPLEFT" then return nil end
  return ax + (pt[4] or 0), ay - (pt[5] or 0), f._w or 0, f._h or 0
end

-- Bloecke der Ansicht (Kacheln, Karten, Suchfeld) und Teile in den Karten
local function Bloecke(p, reiter)
  local b, innen = {}, {}
  local function Dazu(name, f) if f and f._shown then table.insert(b, { name, f }) end end
  local function Innen(name, f, karte) if f and f._shown then table.insert(innen, { name, f, karte }) end end
  if reiter == "listen_uebersicht" or reiter == "neu" then
    local e = p.editor
    for i, k in ipairs(e.reihe1.kacheln) do Dazu("kachel." .. i, k) end
    Dazu("karte.alle", e.alle)
    Dazu("karte.budget", e.budget)
    Dazu("karte.liste", e.karte)
    Innen("tabelle", e.tabelle, e.alle)
    Innen("budget", e.budgetTabelle, e.budget)
    Innen("plus", e.plus, e.alle)
    Innen("berufKnopf", e.berufKnopf, e.alle)
    if e.rechts._shown then
      for _, n in ipairs({ "zurueck", "loeschen", "abschluss", "weg", "info", "item", "meldung", "kopf", "unten", "leer" }) do Innen(n, e[n], e.karte) end
      for i, z in ipairs(e.zeilen) do
        Innen("zeile." .. i, z, e.karte)
        for n, t in pairs(z.f) do Innen("zeile." .. i .. "." .. n, t, z) end
        Innen("zeile." .. i .. ".weg", z.weg, z)
        Innen("zeile." .. i .. ".name", z.name, z)
      end
    end
    if e.neu._shown then
      Innen("neu", e.neu, e.karte)
      for i, k in ipairs(e.neu.arten) do Innen("neu.art." .. i, k, e.karte) end
      for _, n in ipairs({ "erkl", "name", "zweck", "fuer", "anlegen", "hinweis" }) do Innen("neu." .. n, e.neu[n], e.karte) end
    end
    if e.bv._shown then                                                    -- "Fuer Beruf leveln einkaufen" (S4)
      Innen("bv", e.bv, e.karte)
      for i, k in ipairs(e.bv.ziele) do Innen("bv.ziel." .. i, k, e.bv) end
      for i, t in ipairs(e.bv.zeilen) do Innen("bv.zeile." .. i, t, e.bv) end
      for i, k in ipairs(e.bv.paare) do Innen("bv.paar." .. i, k, e.bv) end
      for _, n in ipairs({ "budget", "budgetEinheit", "tabelle", "anlegen", "zurueck", "stand" }) do Innen("bv." .. n, e.bv[n], e.bv) end
    end
  elseif reiter == "charaktere" then
    Dazu("karte", p.chars.karte)
    Innen("tabelle", p.chars.tabelle, p.chars.karte)
  elseif reiter == "ziel" then
    for i, k in ipairs(p.ziel.reihe1.kacheln) do Dazu("kachel." .. i, k) end
    Dazu("karte.ziele", p.ziel.karte)
    Dazu("karte.zutaten", p.ziel.zutaten)
    Innen("tabelle", p.ziel.tabelle, p.ziel.karte)
    Innen("zutaten", p.ziel.zutatTabelle, p.ziel.zutaten)
  elseif reiter == "itemsuche" then
    Dazu("feld", p.suche.feld)
    Dazu("karte", p.suche.karte)
    Innen("tabelle", p.suche.tabelle, p.suche.karte)
  elseif reiter == "profile" then
    local r = p.profil
    Dazu("karte.profile", r.profile)
    Dazu("karte.neu", r.karte)
    Innen("tabelle", r.tabelle, r.profile)
    for _, n in ipairs({ "innen", "charakter", "klasse", "rolle", "zuruecksetzen", "vorlage", "aktivitaet", "abende", "kopf", "summe", "mehr",
                         "meldung", "uebernehmen", "leer" }) do
      Innen(n, r[n], r.karte)
    end
    for i, z in ipairs(r.zeilen) do Innen("zeile." .. i, z, r.karte) end
  end
  return b, innen
end

local kopfZuBreit = {}
local function Tabellen(p)
  local l = {}
  for _, t in ipairs({ p.editor.tabelleBreit, p.editor.tabelleSchmal, p.editor.budgetTabelle, p.chars.tabelle, p.ziel.tabelle,
                       p.ziel.zutatTabelleOhne, p.ziel.zutatTabelleT, p.suche.tabelle, p.profil.tabelle, p.editor.bv.tabelle }) do
    table.insert(l, tostring(t.zuEng))
    for _, sp in ipairs(t.spalten) do
      if not sp.aus and sp.art ~= "item" and type(sp.titel) == "string" and sp.w and Laenge(sp.titel) * 6.5 > sp.w + 0.5 then
        table.insert(kopfZuBreit, sp.titel .. ":" .. sp.w)
      end
    end
  end
  -- Spaltenkoepfe der Listenzeilen
  for _, t in pairs(p.editor.kopf.f) do
    if t._text and Laenge(t._text) * 6.5 > (t._w or 0) + 0.5 then table.insert(kopfZuBreit, t._text .. ":" .. tostring(t._w)) end
  end
  return table.concat(l, ",")
end

local ANSICHTEN = { "listen_uebersicht", "ziel", "profile", "itemsuche", "charaktere" }
local function Zeige(vorsilbe, reiter, zustand)
  texte = {}
  RH.Grob.Springe("listen", reiter == "neu" and "listen_uebersicht" or reiter, zustand)
  RH.GrobZeichne()
  local p = RH.Grob.Seite("listen")
  local b, innen = Bloecke(p, reiter)
  local g, fehler = {}, {}
  for _, x in ipairs(b) do
    local rx, ry, rw, rh = Rechteck(x[2], p)
    table.insert(g, x[1] .. ":" .. tostring(rx) .. ":" .. tostring(ry) .. ":" .. tostring(rw) .. ":" .. tostring(rh))
  end
  for _, x in ipairs(innen) do
    local ix, iy, iw, ih = Rechteck(x[2], p)
    local kx, ky, kw, kh = Rechteck(x[3], p)
    if ix and kx and (ix < kx - 0.5 or iy < ky - 0.5 or ix + iw > kx + kw + 0.5 or iy + (ih or 0) > ky + kh + 0.5) then
      table.insert(fehler, x[1] .. "@" .. ix .. "," .. iy .. "," .. iw .. "," .. tostring(ih) .. " in " .. kx .. "," .. ky .. "," .. kw .. "," .. kh)
    end
  end
  Aus(vorsilbe .. reiter .. ".geo", table.concat(g, " "))
  Aus(vorsilbe .. reiter .. ".innen", table.concat(fehler, " # "))
  Aus(vorsilbe .. reiter .. ".texte", table.concat(texte, " | "))
  return p
end
local function Alle(vorsilbe)
  for _, r in ipairs(ANSICHTEN) do Zeige(vorsilbe, r) end
end

RH.GrobZeige()
Alle("")
local p = RH.Grob.Seite("listen")
Aus("tabellen", Tabellen(p))
local function Koepfe(t) local k = {} for _, sp in ipairs(t.spalten) do table.insert(k, sp.titel) end return table.concat(k, "|") end
Aus("koepfe.alle", Koepfe(p.editor.tabelle))
Aus("koepfe.budget", Koepfe(p.editor.budgetTabelle))
local bs = {}
for _, sp in ipairs(p.editor.budgetTabelle.spalten) do table.insert(bs, sp.titel .. ":" .. tostring(sp.geldart) .. ":" .. tostring(sp.aus or false)) end
Aus("budget.spalten", table.concat(bs, "|"))
Aus("koepfe.zutaten", Koepfe(p.ziel.zutatTabelleT))
Aus("alle.schmal", tostring(p.editor.tabelle == p.editor.tabelleSchmal) .. ":" .. tostring(p.editor.budget._shown) .. ":" .. tostring(p.editor.alle._w))
local function Zeilen(t)
  local l = {}
  for _, z in ipairs(t.zeilen) do
    if z._shown and z.daten then
      local c = {}
      for i = 1, #t.spalten do local v = z.daten.zellen[i]; if type(v) == "table" then v = v.text or v.kupfer or v.item or v.wort end; c[i] = tostring(v) end
      local tp = z.daten.tipp
      if type(tp) == "table" then tp = table.concat(tp, " / ") end
      table.insert(l, table.concat(c, ";") .. " :: " .. tostring(tp))
    end
  end
  return table.concat(l, " # ")
end
Aus("budget.zeilen", Zeilen(p.editor.budgetTabelle))
Aus("budget.fuss", p.editor.budgetTabelle.fussInhalt)
Aus("budget.verweis", p.editor.budget.verweis._text)
Zeige("", "charaktere")
Aus("chars.zeilen", Zeilen(p.chars.tabelle))
Zeige("", "profile")
Aus("profile.zeilen", Zeilen(p.profil.tabelle))
Zeige("", "ziel")
Aus("ziel.zeilen", Zeilen(p.ziel.zutatTabelle))
Aus("koepfe.chars", Koepfe(p.chars.tabelle))
Aus("koepfe.profile", Koepfe(p.profil.tabelle))
Aus("koepfe.zeile", table.concat({ p.editor.kopf.f.item._text, p.editor.kopf.f.fehlt._text, p.editor.kopf.f.markt._text, p.editor.kopf.f.kosten._text }, "|"))
-- Bedienung: Klick in "Alle Listen" waehlt die Liste darunter
Zeige("", "listen_uebersicht")
local e = p.editor
local z2 = nil
for _, z in ipairs(e.tabelle.zeilen) do if z.daten and z.daten.liste == "L2" then z2 = z end end
z2._scripts.OnClick(z2, "LeftButton")
Zeige("wahl.", "listen_uebersicht")
Aus("wahl.titel", e.karte.titel._text)
Aus("wahl.hast", e.kopf.f.hast._text)
Aus("wahl.zeile1", tostring(e.zeilen[1].f.hast._text) .. "/" .. tostring(e.zeilen[1].f.fehlt._text) .. "/" .. tostring(e.zeilen[1].f.markt._text) ..
    "/" .. tostring(e.zeilen[1].f.kosten._text))
Aus("wahl.abschluss", tostring(e.abschluss._shown) .. ":" .. tostring(e.abschluss.text._text))
-- Kacheln der Uebersicht
local k = {}
for _, x in ipairs(e.reihe1.kacheln) do table.insert(k, tostring(x.titel._text) .. "=" .. tostring(x.wert._text) .. "=" .. tostring(x.klein._text)) end
Aus("kacheln", table.concat(k, " # "))
-- "+ Neue Liste": Zweck weiterschalten, Fuer umschalten, Anlegen schreibt neue_liste mit zweck und besitzer
e.plus._scripts.OnClick(e.plus)
Zeige("neu.", "neu")
e.neu.zweck._scripts.OnClick(e.neu.zweck)
e.neu.fuer._scripts.OnClick(e.neu.fuer)
Zeige("neu2.", "neu")
Aus("neu.name", e.neu.name._text)
e.neu.anlegen._scripts.OnClick(e.neu.anlegen)
local j = journal[#journal] or {}
Aus("neu.journal", tostring(j.op) .. ":" .. tostring(j.typ) .. ":" .. tostring(j.zweck) .. ":" .. tostring(j.besitzer) .. ":" .. tostring(j.name))
-- Itemsuche: "+ Liste" legt das Item ins Itemfeld der Uebersicht (gespeichert wird nichts)
local n0 = #journal
local ps = Zeige("", "itemsuche")
ps.suche.feld._text = "item 13"
ps.suche.feld._scripts.OnTextChanged(ps.suche.feld)
Zeige("suche.", "itemsuche")
local t1 = ps.suche.tabelle.zeilen[1]
Aus("suche.erste", tostring(t1.daten and t1.daten.item))
t1._scripts.OnClick(t1, "LeftButton")
RH.GrobZeichne()
Aus("eintragen", tostring(e.item._text) .. ":" .. tostring(#journal - n0) .. ":" .. tostring(RH.Grob.Seite("listen") == p))
-- Ziel: Kacheln des gewaehlten Ziels und seine Zutaten
Zeige("", "ziel")
k = {}
for _, x in ipairs(p.ziel.reihe1.kacheln) do if x._shown then table.insert(k, tostring(x.titel._text) .. "=" .. tostring(x.wert._text)) end end
Aus("ziel.kacheln", table.concat(k, " # "))
local zut = {}
for _, z in ipairs(p.ziel.zutatTabelle.zeilen) do if z._shown then table.insert(zut, tostring(z.daten.zellen[1].item)) end end
Aus("ziel.zutaten", table.concat(zut, ","))
-- Charakter-Klick: Profil dieses Charakters
local pc = Zeige("", "charaktere")
local c2 = nil
for _, z in ipairs(pc.chars.tabelle.zeilen) do if z.daten and z.daten.schluessel == "Lager Dienst mit sehr langem Namen-Forever" then c2 = z end end
c2._scripts.OnClick(c2, "LeftButton")
RH.GrobZeichne()
Aus("profil.charakter", tostring(p.profil.charakter.text._text))
-- Kopf von "Alle Listen": "+ Neue Liste" und "Fuer Beruf leveln einkaufen" sichtbar, gleich hoch, nebeneinander, in der Karte,
-- nicht ueber dem Titel (Titel s4: 7,5 px je Zeichen geschaetzt), Text passt (6,5 px je Zeichen); mit und ohne Budget, ohne und mit
-- vielen Listen
local function Ueber(a, b) return a[1] < b[1] + b[3] - 0.5 and b[1] < a[1] + a[3] - 0.5 and a[2] < b[2] + b[4] - 0.5 and b[2] < a[2] + a[4] - 0.5 end
local function KopfKnoepfe(v)
  Zeige(v, "listen_uebersicht")
  local f = {}
  local kx, ky, kw, kh = Rechteck(e.alle, p)
  local r = {}
  for _, n in ipairs({ "plus", "berufKnopf" }) do
    local k = e[n]
    local x, y, w, h = Rechteck(k, p)
    if not k._shown then table.insert(f, n .. ":versteckt") end
    if not x then table.insert(f, n .. ":lage") else
      if x < kx or y < ky or x + w > kx + kw + 0.5 or y + h > ky + 26 then table.insert(f, n .. ":raus") end
      if Laenge(k.text._text) * 6.5 > w - 12 + 0.5 then table.insert(f, n .. ":text") end
      r[n] = { x, y, w, h }
    end
  end
  if r.plus and r.berufKnopf then
    if Ueber(r.plus, r.berufKnopf) then table.insert(f, "ueberlappt") end
    if r.plus[4] ~= r.berufKnopf[4] or r.plus[2] ~= r.berufKnopf[2] then table.insert(f, "ungleich") end
    if r.plus[1] - (r.berufKnopf[1] + r.berufKnopf[3]) > 4.5 then table.insert(f, "nicht_daneben") end
    local titelRechts = kx + 8 + Laenge(e.alle.titel._text) * 7.5
    if titelRechts > r.berufKnopf[1] - 4 then table.insert(f, "titel") end
  end
  Aus(v .. "kopfknoepfe", table.concat(f, ","))
  Aus(v .. "kopfknoepfe.text", tostring(e.berufKnopf.text._text) .. "|" .. tostring(e.plus.text._text))
end
KopfKnoepfe("kk.")
RH.daten = PaketAlt(); KopfKnoepfe("kkalt.")
RH.daten = Paket()
do
  local folge, listen = SICHT.folge, SICHT.listen
  local viele = { folge = {}, listen = {} }
  for i = 1, 40 do
    local id = "V" .. i
    table.insert(viele.folge, id)
    viele.listen[id] = { id = id, art = (i % 3 == 0 and "wunsch") or (i % 2 == 0 and "vorrat") or "wagen", name = "Liste Nummer " .. i .. " mit langem Namen" }
  end
  SICHT.folge, SICHT.listen = viele.folge, viele.listen
  KopfKnoepfe("kkviele.")
  SICHT.folge, SICHT.listen = {}, {}
  KopfKnoepfe("kkleer.")
  SICHT.folge, SICHT.listen = folge, listen
end
-- wartende Auftraege: die Zahl steht im Knopf und passt
RobsHandelDB.grob.berufAuftraege = {}
for i = 1, 12 do table.insert(RobsHandelDB.grob.berufAuftraege, { nr = 900 + i, t = JETZT, c = "Tom Eiche-Forever", b = "alchemy", z = "300" }) end
KopfKnoepfe("kkwartet.")
RobsHandelDB.grob.berufAuftraege = nil

-- Auswahl im Profil (Welle 4): ein Klick auf Charakter, Klasse, Rolle, Vorlage, Aktivitaet oder "Reicht fuer" zeigt alle
-- Moeglichkeiten auf einmal; in der Flaeche, nichts ueberlappt, die gewaehlte markiert, der Zusatz passt ganz
Zeige("", "profile")
local pr = p.profil
local aw = pr.auswahl
local function AuswahlPruefen(name, knopf)
  knopf._scripts.OnClick(knopf, "LeftButton")
  local f = {}
  if not aw._shown or not aw.faenger._shown then table.insert(f, "nicht_offen") end
  local ax, ay, aww, ahh = Rechteck(aw, p)
  local kx, ky, kw, kh = Rechteck(knopf, p)
  if not ax or not kx then table.insert(f, "lage") else
    if ax < 0 or ay < 0 or ax + aww > W + 0.5 or ay + ahh > H + 0.5 then table.insert(f, "flaeche") end
    if kx ~= knopf.lx or ky ~= knopf.ly then table.insert(f, "knopflage:" .. kx .. "," .. ky .. "/" .. tostring(knopf.lx) .. "," .. tostring(knopf.ly)) end
    if Ueber({ ax, ay, aww, ahh }, { kx, ky, kw, kh }) then table.insert(f, "knopf_bedeckt") end
  end
  local rs, tx, gew = {}, {}, {}
  for i, k in ipairs(aw.knoepfe) do
    if k._shown then
      local x, y, w, h = Rechteck(k, p)
      if ax and (x < ax or y < ay or x + w > ax + aww + 0.5 or y + h > ay + ahh + 0.5) then table.insert(f, "raus" .. i) end
      for _, q in ipairs(rs) do if Ueber({ x, y, w, h }, q) then table.insert(f, "ueberlappt" .. i) end end
      table.insert(rs, { x, y, w, h })
      local z = k.zusatz._text or ""
      if z ~= "" and Laenge(z) * 6.5 > k.zusatzBreite - 8 + 0.5 then table.insert(f, "zusatz" .. i) end
      table.insert(tx, tostring(k.text._text) .. ((z ~= "" and (" [" .. z .. "]")) or ""))
      if k.wahl._shown then table.insert(gew, tostring(k.text._text)) end
    end
  end
  Aus("aw." .. name .. ".fehler", table.concat(f, ","))
  Aus("aw." .. name .. ".eintraege", table.concat(tx, " | "))
  Aus("aw." .. name .. ".gewaehlt", table.concat(gew, ","))
  Aus("aw." .. name .. ".raster", tostring(aw.spalten) .. "x" .. tostring(aw.zeilen) .. ":" .. #rs)
end
local function Eintrag(nr) local k = aw.knoepfe[nr]; k._scripts.OnClick(k, "LeftButton") end
RH.GrobProfile.Neu("Tom Eiche-Forever")
RH.GrobZeichne()
local fa = zaehler.frame
AuswahlPruefen("charakter", pr.charakter)
Eintrag(2)                                                                -- zweiter Charakter: wie frueher ein Klick weiter
Aus("aw.charakter.nach", tostring(pr.charakter.text._text) .. ":" .. tostring(aw._shown))
AuswahlPruefen("charakter2", pr.charakter)
Eintrag(1)
AuswahlPruefen("klasse", pr.klasse)
AuswahlPruefen("rolle", pr.rolle)
Eintrag(2)                                                                -- Rolle "Tank"
Aus("aw.rolle.nach", tostring(pr.rolle.text._text))
AuswahlPruefen("vorlage", pr.vorlage)
Eintrag(1)
AuswahlPruefen("aktivitaet", pr.aktivitaet)
Eintrag(1)
AuswahlPruefen("abende", pr.abende)
Eintrag(4)                                                                -- 8 Abende
Aus("aw.abende.nach", tostring(pr.abende.text._text) .. ":" .. tostring(aw._shown) .. ":" .. tostring(aw.faenger._shown))
-- schliessen: zweiter Klick auf den Knopf, Klick daneben, Esc, Bereich/Reiter gewechselt; im Kampf oeffnet sie nicht
local zu = {}
pr.vorlage._scripts.OnClick(pr.vorlage); pr.vorlage._scripts.OnClick(pr.vorlage); table.insert(zu, "knopf:" .. tostring(aw._shown))
pr.vorlage._scripts.OnClick(pr.vorlage); aw.faenger._scripts.OnClick(aw.faenger, "LeftButton"); table.insert(zu, "daneben:" .. tostring(aw._shown))
pr.klasse._scripts.OnClick(pr.klasse); aw._scripts.OnKeyDown(aw, "W"); table.insert(zu, "taste:" .. tostring(aw._shown))
aw._scripts.OnKeyDown(aw, "ESCAPE"); table.insert(zu, "esc:" .. tostring(aw._shown) .. "/" .. tostring(aw.faenger._shown))
pr.rolle._scripts.OnClick(pr.rolle); aw._scripts.OnHide(aw); table.insert(zu, "versteckt:" .. tostring(aw._shown) .. "/" .. tostring(aw.faenger._shown))
pr.rolle._scripts.OnClick(pr.rolle); pr.abende._scripts.OnClick(pr.abende); table.insert(zu, "anderer:" .. tostring(aw._shown) .. "/" .. tostring(aw.von))
aw.faenger._scripts.OnClick(aw.faenger, "LeftButton")
kampf = true
pr.vorlage._scripts.OnClick(pr.vorlage); table.insert(zu, "kampf:" .. tostring(aw._shown))
kampf = false
Aus("aw.zu", table.concat(zu, ","))
Aus("aw.rahmen", zaehler.frame - fa)
-- viele Vorlagen ohne Rolle: alle auf einmal in bis zu drei Spalten, nichts zu blaettern
do
  local namen = { "Krieger Tank", "Krieger Waffen", "Krieger Furor", "Krieger Schutz (Pakete)", "Paladin Heilig", "Paladin Schutz",
    "Paladin Vergelter", "Jäger Tierherrschaft", "Jäger Treffsicherheit", "Jäger Überleben", "Schurke Meucheln", "Schurke Kampf",
    "Schurke Täuschung", "Priester Disziplin", "Priester Heilig", "Priester Schatten", "Schamane Elementar", "Schamane Verstärkung",
    "Schamane Wiederherstellung", "Magier Arkan", "Magier Feuer", "Magier Frost", "Hexer Gebrechen", "Hexer Dämonologie",
    "Hexer Zerstörung", "Druide Gleichgewicht", "Druide Katze", "Druide Bär", "Druide Wiederherstellung", "Magier Raid", "Eigene leere Liste" }
  local rollen = { "Tank", "Schaden", "Heilung" }
  local d = Paket()
  d.vorlagen = {}
  for i, n in ipairs(namen) do
    table.insert(d.vorlagen, { k = "v" .. i, n = n, kl = (i < 31 and "K1") or nil, r = (i < 31 and rollen[i % 3 + 1]) or nil, g = (i % 4 == 0 and 1) or 0,
                               zw = 1, akt = { { k = "raid", n = "Raid", e = "Abend" } }, items = {} })
  end
  RH.daten = d
  RH.GrobProfile.Neu("Tom Eiche-Forever")
  RH.GrobZeichne()
  AuswahlPruefen("viele", pr.vorlage)
  Eintrag(20)
  Aus("aw.viele.nach", tostring(pr.vorlage.text._text))
  RH.daten = Paket()
  RH.GrobProfile.Neu("Tom Eiche-Forever")
end

-- nichts Neues beim Zeichnen
local f0 = zaehler.frame
Alle("zwei.")
Zeige("zwei.", "neu")
Aus("neu", zaehler.frame - f0)
-- ohne die Felder der Runde 2: wie bisher (Alle Listen breit, kein Budget, Zutaten aus dem Wagen)
RH.daten = PaketAlt()
Alle("alt.")
Aus("alt.schmal", tostring(p.editor.tabelle == p.editor.tabelleSchmal) .. ":" .. tostring(p.editor.budget._shown) .. ":" .. tostring(p.editor.alle._w))
Zeige("alt.", "ziel")
zut = {}
for _, z in ipairs(p.ziel.zutatTabelle.zeilen) do if z._shown then table.insert(zut, tostring(z.daten.zellen[1].item)) end end
Aus("alt.ziel.zutaten", table.concat(zut, ",") .. ":" .. tostring(p.ziel.zutatTabelle == p.ziel.zutatTabelleOhne) .. ":" ..
    tostring(p.ziel.zutatTabelleT._shown))
Zeige("alt.", "charaktere")
Aus("alt.chars.zeilen", Zeilen(p.chars.tabelle))
RH.daten = Paket()
-- Kampf: kein Zeichnen
kampf = true
texte = {}
local ks = {}
for _, r in ipairs(ANSICHTEN) do table.insert(ks, tostring(zeichner.listen(p, r))) end
Aus("kampf", #texte .. ":" .. table.concat(ks, ","))
kampf = false
-- ohne Paket, ohne Listen, ohne Bestand: ruhige Saetze, kein Fehler
RH.daten = { erzeugt = JETZT - 600 }
SICHT.folge, SICHT.listen, SICHT.zeilen = {}, {}, {}
RobsHandelDB.bestand = {}
Alle("ohne.")
RH.daten = nil
Alle("nichts.")
Aus("kopf_zu_breit", table.concat(kopfZuBreit, " # "))
"""


def lauf(locale="enUS", breit=None):
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "ls.lua"
        skript.write_text(HARNESS.replace("-- GELDREGEL", GELD_LUA), encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale, str(breit or "")], capture_output=True, text=True, timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return buchstaben(dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z))


ANSICHTEN = ["listen_uebersicht", "ziel", "profile", "itemsuche", "charaktere"]


def ohne_farbe(s):
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", s)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = lauf()
        cls.de = lauf("deDE")
        cls.en_breit = lauf(breit=6.5)
        cls.de_breit = lauf("deDE", breit=6.5)

    def alle(self):
        return (("en", self.en), ("de", self.de), ("en_breit", self.en_breit), ("de_breit", self.de_breit))

    def geo(self, a):
        for vorsilbe in ("", "zwei.", "ohne.", "nichts.", "alt."):
            for ansicht in ANSICHTEN:
                yield vorsilbe + ansicht
        yield "wahl.listen_uebersicht"
        yield "neu.neu"
        yield "neu2.neu"

    def test_flaeche(self):
        self.assertEqual(self.en["flaeche"], "760x500")

    def test_nichts_ueberlappt_und_alles_in_der_flaeche(self):
        for name, a in self.alle():
            for ansicht in self.geo(a):
                teile = []
                for t in a[ansicht + ".geo"].split():
                    n, x, y, w, h = t.split(":")
                    with self.subTest(name=name, ansicht=ansicht, teil=n):
                        self.assertNotIn("nil", (x, y, w, h))
                        x, y, w, h = float(x), float(y), float(w), float(h)
                        self.assertGreaterEqual(x, 0)
                        self.assertGreaterEqual(y, 0)
                        self.assertLessEqual(x + w, 760)
                        self.assertLessEqual(y + h, 500)
                        teile.append((n, x, y, w, h))
                for i, (n1, x1, y1, w1, h1) in enumerate(teile):
                    for n2, x2, y2, w2, h2 in teile[i + 1:]:
                        ueber = x1 < x2 + w2 and x2 < x1 + w1 and y1 < y2 + h2 and y2 < y1 + h1
                        self.assertFalse(ueber, (name, ansicht, n1, n2))

    def test_teile_in_ihrer_karte(self):
        for name, a in self.alle():
            for ansicht in self.geo(a):
                self.assertEqual(a[ansicht + ".innen"], "", (name, ansicht))

    def test_kacheln_in_einer_reihe(self):
        zahl = {"listen_uebersicht": 4, "ziel": 5}
        for name, a in self.alle():
            for ansicht, n in zahl.items():
                k = [t.split(":") for t in a[ansicht + ".geo"].split() if t.startswith("kachel.")]
                with self.subTest(name=name, ansicht=ansicht):
                    self.assertEqual(len(k), n)
                    self.assertEqual(len({y for _, _, y, _, _ in k}), 1)
                    self.assertEqual(len({w for _, _, _, w, _ in k}), 1)
                    for _, x, y, w, h in k:
                        self.assertGreaterEqual(float(w), 96)
            self.assertEqual([t for t in a["listen_uebersicht.geo"].split() if t.startswith("kachel.")][0].split(":")[2], "0")

    def test_tabellen_nicht_zu_eng_und_koepfe_passen(self):
        for name, a in self.alle():
            self.assertEqual(set(a["tabellen"].split(",")), {"nil"}, name)
            self.assertEqual(a["kopf_zu_breit"], "", name)

    def test_kein_neuer_rahmen_und_kampf(self):
        for name, a in self.alle():
            self.assertEqual(a["neu"], "0", name)
            self.assertEqual(a["kampf"], "0:true,true,true,true,true", name)

    def test_uebersicht_wie_die_seite(self):
        d = ohne_farbe(self.de["listen_uebersicht.texte"])
        for teil in ("Offene Listen", "Wunsch 1 · Vorrat 2 · Wagen 3", "Wagen auffüllen", "Vorrat bis Ziel", "Gekauft, offene Wagen",
                     "Alle Listen", "Account", "hast"):
            self.assertIn(teil, d, teil)
        # Zweck und Frist: als Spalte ohne Budget (wie bisher); neben der Karte "Budget" stehen sie im Tooltip der Zeile
        alt = ohne_farbe(self.de["alt.listen_uebersicht.texte"])
        for teil in ("Raid", "Verkauf", "07.12."):
            self.assertIn(teil, alt, teil)
            self.assertNotIn("Budget", alt)
        # Spaltenkoepfe (beim Bauen gesetzt) wie die Seite
        self.assertEqual(self.de["koepfe.alle"], "Liste|Art|Für|Zweck|Zeilen|offen|kostet|Frist")
        self.assertEqual(self.de["koepfe.zeile"], "Item|fehlt|Markt|Kosten")
        self.assertEqual(self.en["koepfe.alle"], "List|Kind|For|Purpose|Rows|open|costs|Due")
        k = ohne_farbe(self.de["kacheln"]).split(" # ")
        self.assertEqual(k[0], "Offene Listen=6=Wunsch 1 · Vorrat 2 · Wagen 3")
        self.assertTrue(k[1].startswith("Wagen auffüllen=mind. "), k[1])                     # Z6 ohne Markt: mindestens
        self.assertEqual(k[3], "Gekauft, offene Wagen=2=laut Kaufbelegen")
        e = ohne_farbe(self.en["listen_uebersicht.texte"])
        for teil in ("Open lists", "All lists", "Cart", "Supply", "Wish", "Account", "Delete list", "have"):
            self.assertIn(teil, e, teil)

    def test_wahl_und_zeile(self):
        a = self.de
        self.assertEqual(a["wahl.titel"], "Wagen 03.12.")
        self.assertEqual(a["wahl.hast"], "gekauft")
        # Z3: 5 Stueck, 2 gekauft, fehlt 3, Markt 35g 35s, Kosten 3 x 35g 35s 33c = 106g 06s (unter dem Limit)
        self.assertEqual(ohne_farbe(a["wahl.zeile1"]), "2/3/35g 35s/106g 06s")
        self.assertEqual(ohne_farbe(a["wahl.abschluss"]), "true:Erledigt")

    def test_neue_liste(self):
        for name, a in self.alle():
            self.assertTrue(a["neu.journal"].startswith("neue_liste:wagen:versorgung:Tom Eiche-Forever:"), (name, a["neu.journal"]))
        self.assertIn("Zweck: Versorgung", ohne_farbe(self.de["neu2.neu.texte"]))
        self.assertIn("Wagen: einmal kaufen.", self.de["neu.neu.texte"])
        self.assertTrue(self.de["neu.name"].startswith("Wagen "), self.de["neu.name"])

    def test_itemsuche_eintragen(self):
        for name, a in self.alle():
            self.assertNotEqual(a["suche.erste"], "nil", name)
            item, geschrieben, seite = a["eintragen"].split(":")
            self.assertEqual(item, "Item " + a["suche.erste"], name)
            self.assertEqual(geschrieben, "0", name)                                         # nur ins Feld, nichts gespeichert
        self.assertIn("+ Liste", self.de["suche.itemsuche.texte"])

    def test_ziel(self):
        k = ohne_farbe(self.de["ziel.kacheln"]).split(" # ")
        self.assertEqual([x.split("=")[0] for x in k], ["Zutaten kaufen", "Eigene Zutaten", "Fertig kaufen", "Erlös erwartet", "Potenzial"])
        self.assertEqual(k[0], "Zutaten kaufen=600g 00s")
        self.assertEqual(k[1], "Eigene Zutaten=312g 00s")
        self.assertEqual(k[3], "Erlös erwartet=1.062g 00s")
        self.assertEqual(k[4], "Potenzial=+150g 00s")
        self.assertEqual(self.de["ziel.zutaten"], "13467,8846")
        self.assertIn("Nicht unter 48g 00s je Stück verkaufen", ohne_farbe(self.de["ziel.texte"]))

    def test_charaktere_und_profil(self):
        d = ohne_farbe(self.de["charaktere.texte"])
        for teil in ("Profil öffnen", "Profil anlegen", "1.234g 57s", "Tom Eiche (du)"):
            self.assertIn(teil, d, teil)
        # Rasse und Fraktion stehen seit der Spalte Berufe im Tooltip der Zeile (die Tabelle laesst sie fallen)
        z = ohne_farbe(self.de["chars.zeilen"])
        self.assertIn("Mensch;Allianz", z)
        self.assertEqual(self.de["koepfe.chars"], "Charakter|Realm|Klasse|Rasse|Fraktion|Level|Gold|zuletzt gesehen|Berufe|Profil")
        self.assertEqual(self.de["koepfe.profile"], "Profil|Für|Vorlage|Aktivität|je Woche|Reserve|Liste|Stand")
        self.assertIn("Lager Dienst mit sehr langem Namen-Forever", self.de["profil.charakter"])
        p = ohne_farbe(self.de["profile.texte"])
        for teil in ("Profile", "Raidvorrat mit einem recht langen Namen", "Raid Grundbedarf", "Vorratsliste"):
            self.assertIn(teil, p, teil)

    def test_runde2_budget(self):
        # Karte "Budget" rechts neben "Alle Listen" (schmale Fassung), Zeilen Versorgung / Handel / Berufe / Reserve wie die Seite
        for name, a in self.alle():
            self.assertEqual(a["alle.schmal"], "true:true:452", name)
            self.assertEqual(a["alt.schmal"], "false:false:760", name)                  # ohne listenBudget: wie bisher
        self.assertEqual(self.de["koepfe.budget"], "Topf|Grenze|verplant|frei")
        # Regel 5: Geldspalten einer Tabelle nie kurz; "frei" faellt in der schmalen Karte in den Tooltip
        for name, a in self.alle():
            self.assertEqual(a["budget.spalten"].split("|")[1:], ["Grenze:regel:false", "verplant:regel:false", "frei:regel:true"]
                             if name.startswith("de") else ["Limit:regel:false", "planned:regel:false", "free:regel:true"], name)
        z = ohne_farbe(self.de["budget.zeilen"]).split(" # ")
        self.assertEqual([x.split(";")[0] for x in z], ["Versorgung", "Handel", "Berufe", "Reserve"])
        self.assertTrue(z[0].startswith("Versorgung;nil;1000000;nil :: "), z[0])              # ohne Grenze: "-", im Tooltip "ohne Grenze"
        self.assertIn("ohne Grenze", z[0])
        self.assertTrue(z[1].startswith("Handel;3000000;452011;2547989 :: "), z[1])
        self.assertTrue(z[2].startswith("Berufe;400000;500000;-100000 :: "), z[2])            # ueber der Grenze: frei negativ, rot
        self.assertIn("über der Grenze um 10g 00s", z[2])
        self.assertTrue(z[3].startswith("Reserve;500000;nil;nil :: "), z[3])
        self.assertEqual(ohne_farbe(self.de["budget.verweis"]), "fehlt 97g 82s")
        self.assertTrue(ohne_farbe(self.de["budget.fuss"]).startswith("Gold 143g"), self.de["budget.fuss"])
        self.assertIn("Budget", self.de["listen_uebersicht.texte"])
        self.assertIn("Professions", ohne_farbe(self.en["budget.zeilen"]))

    def test_runde2_ziel_zutaten(self):
        self.assertEqual(self.de["koepfe.zutaten"], "Zutat|Bedarf|frei|fehlt|Markt|Limit|Kosten|Weg")
        z = ohne_farbe(self.de["ziel.zeilen"]).split(" # ")
        self.assertTrue(z[0].startswith("13467;60;20;40;15000;20000;600000;Kaufen :: Bedarf 60, frei 20: es fehlen 40"), z[0])
        self.assertTrue(z[1].startswith("8846;30;0;30;nil;nil;nil;Herstellen :: "), z[1])
        self.assertIn("Nicht ganz zu haben", z[1])
        self.assertEqual(self.de["ziel.zutaten"], "13467,8846")
        # ohne t: die Zeilen des Wagens wie bisher
        self.assertEqual(self.de["alt.ziel.zutaten"], "13467,8846:true:false")
        self.assertIn("Craft", self.en["ziel.zeilen"])

    def test_runde2_berufe_und_profil(self):
        z = ohne_farbe(self.de["chars.zeilen"]).split(" # ")
        ich = [x for x in z if x.startswith("Tom Eiche")][0]
        zelle = ich.split(";")[8]
        # Hauptberufe zuerst, hoechstens drei in der Zelle (Symbol aus GB.Sym), der Rest als "+n"; alle mit Stufe im Tooltip
        self.assertEqual(zelle.count("|T"), 3, zelle)
        self.assertIn("Trade_Herbalism", zelle)
        self.assertIn("300", zelle)
        self.assertTrue(zelle.endswith("+1"), zelle)
        for teil in ("Berufe:", "Kräuterkunde 300/300 (von Hand)", "Alchemie 285/300", "Erste Hilfe 38/75", "Kochkunst 1"):
            self.assertIn(teil, ich, teil)
        self.assertIn("Herbalism 300/300 (by hand)", ohne_farbe(self.en["chars.zeilen"]))
        self.assertNotIn("|T", ohne_farbe(self.de["alt.chars.zeilen"]))                      # ohne b: Zelle leer wie bisher
        p = ohne_farbe(self.de["profile.zeilen"])
        self.assertIn(";1,5;", p)
        self.assertIn("folgt der Vorlage", p)
        self.assertIn("Reserve: 1,5 Wochen", p)
        self.assertIn(";1.5;", ohne_farbe(self.en["profile.zeilen"]))
        self.assertIn("follows template", ohne_farbe(self.en["profile.zeilen"]))

    def test_kopf_knoepfe_sichtbar_und_daneben(self):
        # Welle 4: "Fuer Beruf leveln einkaufen" direkt links neben "+ Neue Liste", gleich hoch, in der Karte, nicht ueber dem Titel,
        # Text passt (6,5 px je Zeichen) - mit Budget (schmale Karte), ohne Budget, mit 40 und ohne Listen, mit 12 wartenden Auftraegen
        for name, a in self.alle():
            for v in ("kk.", "kkalt.", "kkviele.", "kkleer.", "kkwartet."):
                self.assertEqual(a[v + "kopfknoepfe"], "", (name, v))
                self.assertEqual(a[v + "listen_uebersicht.innen"], "", (name, v))
        self.assertEqual(self.en["kk.kopfknoepfe.text"], "Buy to level a profession|+ New list")
        self.assertEqual(self.de["kkwartet.kopfknoepfe.text"], "Für Beruf leveln einkaufen (12)|+ Neue Liste")

    def test_auswahl_im_profil(self):
        # Welle 4: jeder Wahlknopf des Profils zeigt alle Moeglichkeiten auf einmal (in der Flaeche, nichts ueberlappt, die gewaehlte
        # markiert, der Knopf bleibt frei, der Zusatz passt ganz); ein Eintrag wirkt wie frueher das Durchschalten
        for name, a in self.alle():
            for k in ("charakter", "charakter2", "klasse", "rolle", "vorlage", "aktivitaet", "abende", "viele"):
                with self.subTest(name=name, knopf=k):
                    self.assertEqual(a["aw." + k + ".fehler"], "")
            self.assertEqual(a["aw.charakter.raster"], "1x3:3", name)
            self.assertEqual(a["aw.charakter.gewaehlt"], "Tom Eiche-Forever", name)
            self.assertEqual(a["aw.charakter2.gewaehlt"], "Lager Dienst mit sehr langem Namen-Forever", name)
            self.assertTrue(a["aw.charakter.nach"].endswith(":false"), name)                      # gewaehlt und zu
            self.assertEqual(a["aw.vorlage.gewaehlt"], "Raid Grundbedarf", name)
            self.assertEqual(a["aw.abende.raster"], "1x4:4", name)
            # schliessen: zweiter Klick, daneben, Esc (andere Tasten nicht), versteckt; im Kampf oeffnet sie nicht; kein neuer Rahmen
            self.assertEqual(a["aw.zu"], "knopf:false,daneben:false,taste:true,esc:false/false,versteckt:false/false,anderer:true/abende,kampf:false",
                             name)
            self.assertEqual(a["aw.rahmen"], "0", name)
            # 31 Vorlagen: alle auf einmal, drei Spalten zu 11, nichts zu blaettern; der Zusatz "unchecked" bleibt sichtbar
            self.assertEqual(a["aw.viele.raster"], "3x11:31", name)
            self.assertEqual(ohne_farbe(a["aw.viele.nach"]), ("Vorlage: Magier Arkan ›" if name.startswith("de") else "Template: Magier Arkan ›"))
        self.assertEqual(ohne_farbe(self.en["aw.abende.eintraege"]), "1 evening | 2 evenings | 4 evenings | 8 evenings")
        self.assertEqual(ohne_farbe(self.de["aw.abende.eintraege"]), "1 Abend | 2 Abende | 4 Abende | 8 Abende")
        self.assertEqual(ohne_farbe(self.en["aw.abende.nach"]), "Lasts for: 8 evenings ›:false:false")
        self.assertEqual(ohne_farbe(self.de["aw.rolle.nach"]), "Rolle: Tank ›")
        self.assertIn("Krieger Tank [Schaden unchecked]", ohne_farbe(self.en["aw.viele.eintraege"]))
        self.assertIn("Krieger Schutz (Pakete) [Schaden]", ohne_farbe(self.de["aw.viele.eintraege"]))
        self.assertIn("ungeprüft", self.de["aw.viele.eintraege"])

    def test_ohne_daten_ruhig(self):
        for name, a in self.alle():
            for ansicht in ANSICHTEN:
                self.assertTrue(a["ohne." + ansicht + ".texte"], (name, ansicht))
                self.assertTrue(a["nichts." + ansicht + ".texte"], (name, ansicht))
        self.assertIn("No lists yet.", self.en["ohne.listen_uebersicht.texte"])
        self.assertIn("No goal saved yet.", self.en["ohne.ziel.texte"])
        self.assertIn("No characters recorded yet.", self.en["ohne.charaktere.texte"])


if __name__ == "__main__":
    unittest.main()
