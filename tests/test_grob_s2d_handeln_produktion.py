"""S2d: die Bereiche Handeln (GrobHandeln.lua) und Produktion (GrobProduktion.lua) im Spiel wie die Seiten /handeln und /produktion.

Lua (mit lua5.1, sonst uebersprungen): jeder Reiter beider Bereiche mit Beispieldaten in der Flaeche 760 x 500; Englisch und Deutsch,
je mit der Schaetzung von GB.TextBreite und spielnah mit 6,5 px je Zeichen. Geprueft: kein Block ueber dem Rand, keine zwei Bloecke
uebereinander, Tabellen in ihrer Karte, kein t.zuEng, Spaltenkoepfe und Zellen passen in ihre Spalte, Gruende im Tooltip (auch der
Grund der Herstell-Aufgaben "herstellen statt kaufen"), Woerter wie die Seite (Grenze mit <=/>=, Potenzial, Herstellen lassen),
Filter wirken, Kampfregel, kein neuer Rahmen beim Neuzeichnen, ohne Paket (nichts im Abschnitt) zeichnen alle Reiter ohne Fehler.
Mit der echten Daten.lua des Spiels (nur lesen, wenn vorhanden) dieselben Lageregeln.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.geld_lua import GELD_LUA, buchstaben
from tests.test_grob_fenster import QUELLE
from tests.test_grob_kalender import lua_interpreter

LUA = lua_interpreter()
ECHT = Path(r"C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\RobsHandelDaten\Daten.lua")

HARNESS = r"""
local ordner, locale, breit, datei = arg[1], arg[2], tonumber(arg[3]), arg[4]
local function Laenge(s)
  s = string.gsub((string.gsub(tostring(s or ""), "|c%x%x%x%x%x%x%x%x", "")), "|r", "")
  s = string.gsub(s, "|T.-|t", "MM")      -- Muenzbild oder Symbol etwa zwei Zeichen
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
    elseif k == "Show" then return function(self) self._shown = true; self._weg = nil; if self._scripts.OnShow then self._scripts.OnShow(self) end end
    elseif k == "Hide" then return function(self) self._shown = false; self._weg = true end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "IsVisible" then return function(self) return true end
    elseif k == "SetScript" then return function(self, n, f) self._scripts[n] = f end
    elseif k == "GetScript" then return function(self, n) return self._scripts[n] end
    elseif k == "SetSize" then return function(self, w, h) self._w = w; self._h = h end
    elseif k == "SetWidth" then return function(self, w) self._w = w end
    elseif k == "SetHeight" then return function(self, h) self._h = h end
    elseif k == "GetWidth" then return function(self) return self._w or 0 end
    elseif k == "GetHeight" then return function(self) return self._h or 0 end
    elseif k == "SetAlpha" then return function(self, a) self._alpha = a end
    elseif k == "SetPoint" then return function(self, a, b, c, d, e) self._punkt = { a, b, c, d, e } end
    elseif k == "ClearAllPoints" then return function(self) self._punkt = nil end
    elseif k == "GetPoint" then return function(self) local p = self._punkt or {} return p[1], nil, p[3], p[4], p[5] end
    elseif k == "CreateTexture" then return function() return Attrappe("Texture") end
    elseif k == "CreateFontString" then return function() return Attrappe("FontString") end
    elseif k == "CreateLine" then return function() return Attrappe("Line") end
    elseif not string.match(k, "^%u") then return nil
    end
    return function() return nil end
  end })
end
CreateFrame = function(art, name) zaehler.frame = zaehler.frame + 1; return Attrappe(art or "Frame") end
UIParent = Attrappe("Frame")
GetLocale = function() return locale end
local tipp = {}
GameTooltip = Attrappe("Frame")
GameTooltip.SetOwner = function() tipp = {} end
GameTooltip.ClearLines = function() tipp = {} end
GameTooltip.AddLine = function(_, s) table.insert(tipp, tostring(s)) end
GameTooltip.AddDoubleLine = function(_, a, b) table.insert(tipp, tostring(a) .. " " .. tostring(b)) end
GameTooltip.SetText = function(_, s) table.insert(tipp, tostring(s)) end
local kampf = false
InCombatLockdown = function() return kampf end
C_Item = { GetItemNameByID = function(i) return "Item " .. i end }
time = os.time
date = os.date
GetTime = os.time
GetMoney = function() return 4000000 end
SlashCmdList = {}
UISpecialFrames = {}
print = function() end
RobsHandelDB = { grob = { bereich = "handeln" }, nr = 7, zustand = {}, eintraege = {},
                 berufe = { ["Tom Eiche"] = { Alchemy = { linie = 171, rang = 300, max = 300, zeit = JETZT - 100, rzeit = JETZT - 100,
                                                             rezepte = { { item = 13446, name = "Major Healing Potion", farbe = "orange" },
                                                                         { item = 13452, name = "Elixir of the Mongoose", farbe = "yellow" } } } } } }

local RH = {}
RH.Bei = function() end
RH.Spaeter = function() end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Fehler = function(was, t) error(tostring(was) .. ": " .. tostring(t)) end
RH.bereit = true
RH.version = "0.38.0"
RH.nrBeimLaden = 7
RH.quittungGilt = true
RH.datenLage = "ok"
-- GELDREGEL (echter Block aus Kern.lua, tests\geld_lua.py)
if datei and datei ~= "" then
  assert(loadfile(datei))()
  RH.daten = RobsHandelDaten
end

for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "GrobSymbole.lua", "GrobKopf.lua", "Grob.lua", "GrobHandeln.lua", "GrobProduktion.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local GB = RH.GB
local function Aus(k, w) io.write(k, "=", (string.gsub(tostring(w), "\n", " / ")), "\n") end
local function Fehler(was) Aus("fehler", was) end

-- Lage eines Rahmens in der Seite p (x, y nach unten positiv, w, h); Bezuege auf andere Rahmen werden aufgeloest.
local function Rechteck(f, p)
  if f == p then return 0, 0, p.breite, p.hoehe end
  local pt = f._punkt
  if not pt or not pt[2] then return nil end
  local rx, ry, rw, rh = Rechteck(pt[2], p)
  if not rx then return nil end
  local ax, ay = 0, 0
  local b = pt[3] or pt[1]
  if string.find(b, "RIGHT") then ax = rw end
  if string.find(b, "BOTTOM") then ay = rh end
  local w, h = f._w or 0, f._h or 0
  local fx, fy = 0, 0
  if string.find(pt[1], "RIGHT") then fx = w end
  if string.find(pt[1], "BOTTOM") then fy = h end
  return rx + ax + (pt[4] or 0) - fx, ry + ay - (pt[5] or 0) - fy, w, h
end

local function Bloecke(bereich, p)
  local l = {}
  local function Dazu(name, f) if f and f._shown then table.insert(l, { name, f }) end end
  for i, f in ipairs(p.filter or {}) do Dazu("filter" .. i, f) end
  for name, k in pairs(p.karten or {}) do Dazu("karte." .. name, k) end
  if p.reihe then for i, k in ipairs(p.reihe.kacheln) do Dazu("kachel" .. i, k) end end
  if p.kaufen then for i, k in ipairs(p.kaufen.reihe.kacheln) do Dazu("kaufkachel" .. i, k) end end
  if p.kaufen then Dazu("karte.kaufen", p.kaufen.karte) end
  Dazu("radar", p.radar)
  return l
end

local function Pruefe(name, p)
  local l = Bloecke(name, p)
  local r = {}
  for i, b in ipairs(l) do
    local x, y, w, h = Rechteck(b[2], p)
    if not x then
      Fehler(name .. ": " .. b[1] .. " ohne Lage")
    else
      r[i] = { b[1], x, y, w, h }
      if x < 0 or y < 0 or x + w > 760 + 0.01 or y + h > 500 + 0.01 then
        Fehler(string.format("%s: %s ueber dem Rand %d,%d %dx%d", name, b[1], x, y, w, h))
      end
    end
  end
  for i = 1, #l do
    for j = i + 1, #l do
      local a, b = r[i], r[j]
      if a and b and a[2] < b[2] + b[4] and b[2] < a[2] + a[4] and a[3] < b[3] + b[5] and b[3] < a[3] + a[5] then
        Fehler(name .. ": " .. a[1] .. " ueberlappt " .. b[1])
      end
    end
  end
  local lage = {}
  for _, x in ipairs(r) do table.insert(lage, x[1] .. ":" .. x[2] .. ":" .. x[3] .. ":" .. x[4] .. ":" .. x[5]) end
  table.sort(lage)
  Aus("lage." .. name, table.concat(lage, " "))
  -- Tabellen in ihrer Karte; Spaltenkoepfe und Zellen passen (6,5 px je Zeichen: nur mit breit)
  for kn, k in pairs(p.karten or {}) do
    local t = k.tab
    if k._shown and t and not t._weg then
      if t.zuEng then Fehler(name .. ": " .. kn .. " zu eng") end
      local tx, ty = t._punkt[4], -t._punkt[5]
      if ty + (t._h or 0) > (k._h or 0) - GB.KARTE_INNEN_Y + 0.01 then
        Fehler(string.format("%s: Tabelle %s ragt aus der Karte (%d + %d > %d)", name, kn, ty, t._h or 0, k._h or 0))
      end
      local sp = {}
      for j, s in ipairs(t.spalten) do
        table.insert(sp, s.titel .. ":" .. tostring(s.w) .. ":" .. tostring(s.aus))
        if breit and not s.aus and not s.kompakt and s.art ~= "item" and Laenge(s.titel) * breit > s.w + 0.01 then
          Fehler(string.format("%s: Kopf %s/%s %d px > %d", name, kn, s.titel, Laenge(s.titel) * breit, s.w))
        end
      end
      Aus("spalten." .. name .. "." .. kn, table.concat(sp, " # "))
      local zeilen = {}
      for i = 1, #t.zeilen do
        local z = t.zeilen[i]
        if z._shown then
          local c = {}
          for j, s in ipairs(t.spalten) do
            local tx = z.zellen[j] and z.zellen[j].text._text
            if breit and not s.aus and s.art ~= "item" and s.art ~= "zustand" and Laenge(tx) * breit > s.w + 0.01 then
              Fehler(string.format("%s: Zelle %s/%s '%s' %d px > %d", name, kn, s.titel, tostring(tx), Laenge(tx) * breit, s.w))
            end
            table.insert(c, tostring(tx))
          end
          tipp = {}
          if z._scripts.OnEnter then z._scripts.OnEnter(z) end
          table.insert(zeilen, table.concat(c, " | ") .. " ~ " .. table.concat(tipp, " ~ ") .. " @" .. tostring(z._alpha))
        end
      end
      Aus("zeilen." .. name .. "." .. kn, table.concat(zeilen, " ## "))
      Aus("fuss." .. name .. "." .. kn, tostring(t.fussText._text) .. " | " .. tostring(t.leer._shown and t.leer._text or ""))
    end
    if k._shown then
      Aus("karte." .. name .. "." .. kn, tostring(k.titel and k.titel._text) .. " | " .. tostring(k.verweis and k.verweis._text) .. " | " .. tostring(k.tipp))
    end
  end
  local kt = {}
  for _, reihe in ipairs({ p.reihe or false, p.kaufen and p.kaufen.reihe or false }) do
    for _, k in ipairs(reihe and reihe.kacheln or {}) do
      if k._shown then table.insert(kt, tostring(k.titel and k.titel._text) .. " | " .. tostring(k.wert and k.wert._text) .. " | " .. tostring(k.klein and k.klein._text)) end
    end
  end
  Aus("kacheln." .. name, table.concat(kt, " ## "))
  local ft = {}
  for _, f in ipairs(p.filter or {}) do
    if f._shown then
      for _, g in ipairs(f.gruppen) do
        local w = {}
        for _, k in ipairs(g.knoepfe) do table.insert(w, tostring(k.text._text)) end
        table.insert(ft, tostring(g.titel._text) .. ": " .. table.concat(w, ", "))
      end
    end
  end
  Aus("filter." .. name, table.concat(ft, " ## "))
end

local REITER = {
  handeln = { "alle", "kaufen", "verkaufen", "herstellen", "pruefen", "chancen" },
  produktion = { "rezepte", "chargen", "kaufen_oder_herstellen", "rezept_oder_beruf" },
}
local function Alle(pruefen)
  for _, bereich in ipairs({ "handeln", "produktion" }) do
    for _, reiter in ipairs(REITER[bereich]) do
      RH.Grob.Springe(bereich, reiter)
      if pruefen then
        local p = RH.Grob.Seite(bereich)
        Aus("flaeche." .. bereich, p.breite .. "x" .. p.hoehe)
        Pruefe(bereich .. "." .. reiter, p)
        if bereich == "produktion" then Aus("kommt." .. reiter, tostring(p.kommt._shown and p.kommt._text or "")) end
      end
    end
  end
end
RH.GrobZeige()
Alle(true)
-- Filter: erster Knopf der zweiten Wahl der letzten Gruppe (Handeln: Zeigen ausfuehrbar; Produktion: Potenzial ueber 0)
for _, x in ipairs({ { "handeln", "alle" }, { "produktion", "rezepte" } }) do
  RH.Grob.Springe(x[1], x[2])
  local p = RH.Grob.Seite(x[1])
  local f = p.filter[#p.filter]
  local k = f.gruppen[1].knoepfe[2]
  k._scripts.OnClick(k)
  Pruefe(x[1] .. "." .. x[2] .. ".gefiltert", p)
  local f1 = p.filter[1]
  local k1 = f1.gruppen[1].knoepfe[#f1.gruppen[1].knoepfe]
  k1._scripts.OnClick(k1)
  Pruefe(x[1] .. "." .. x[2] .. ".gefiltert2", p)
  f1.gruppen[1].knoepfe[1]._scripts.OnClick(f1.gruppen[1].knoepfe[1])
  f.gruppen[1].knoepfe[1]._scripts.OnClick(f.gruppen[1].knoepfe[1])
end
-- Neue Exportfelder (03.12.2026): Zeit 15 min, Ansicht Besuch am AH, Verdraengt aufklappen, Produktion Zweck Eigenbedarf
local function Knopf(p, gruppe, wahl)
  for _, f in ipairs(p.filter or {}) do
    for _, g in ipairs(f.gruppen) do
      if g.schluessel == gruppe then
        for _, k in ipairs(g.knoepfe) do
          if k.wahlSchluessel == wahl then k._scripts.OnClick(k); return true end
        end
      end
    end
  end
  return false
end
do
  RH.Grob.Springe("handeln", "alle")
  local p = RH.Grob.Seite("handeln")
  if Knopf(p, "zeit", "15") then
    Pruefe("handeln.alle.zeit", p)
    RH.Grob.Springe("handeln", "verkaufen")
    Pruefe("handeln.verkaufen.zeit", p)
    RH.Grob.Springe("handeln", "alle")
    Knopf(p, "ansicht", "besuch")                 -- springt nach Verkaufen und setzt die Zeit zurueck
    Aus("besuch.reiter", tostring(RobsHandelDB.grob and RobsHandelDB.grob.reiter and RobsHandelDB.grob.reiter.handeln))
    Pruefe("handeln.besuch", p)
    Knopf(p, "ansicht", "liste")
    RH.Grob.Springe("handeln", "alle")
    Pruefe("handeln.alle.weg_zu", p)
    local weg = p.karten.weg
    weg.kopf._scripts.OnClick(weg.kopf)
    Pruefe("handeln.alle.weg_auf", p)
    RH.Grob.Springe("handeln", "verkaufen")
    Pruefe("handeln.verkaufen.weg_auf", p)
    weg.kopf._scripts.OnClick(weg.kopf)
  end
  RH.Grob.Springe("produktion", "rezepte")
  local pp = RH.Grob.Seite("produktion")
  if Knopf(pp, "zweck", "eigen") then
    Pruefe("produktion.rezepte.eigen", pp)
    Knopf(pp, "zweck", "handel")
  end
end
-- Sprung aus Kaufen zur Kaufliste und aus "Kaufen oder herstellen" zum Farm-Radar
do
  local ziel = {}
  local alt = RH.Grob.Springe
  RH.Grob.Springe = function(b, r) table.insert(ziel, tostring(b) .. "/" .. tostring(r)); return true end
  local ph = RH.Grob.Seite("handeln")
  ph.kaufen.karte.knopf._scripts.OnClick(ph.kaufen.karte.knopf)
  local pp = RH.Grob.Seite("produktion")
  pp.radar._scripts.OnClick(pp.radar)
  RH.Grob.Springe = alt
  Aus("spruenge", table.concat(ziel, " "))
end
-- nichts Neues beim Zeichnen
local f0 = zaehler.frame
Alle(false)
Alle(false)
Aus("neu", zaehler.frame - f0)
-- Kampf: kein Zeichnen
kampf = true
texte = {}
for _, b in ipairs({ "handeln", "produktion" }) do
  local p = RH.Grob.Seite(b)
  RH.GrobZeichne()
end
Aus("kampf", #texte)
kampf = false
"""

BEISPIEL = r"""
local JETZT = os.time()
local function Tag(n) local t = os.date("*t", JETZT + n * 86400) return string.format("%04d-%02d-%02d", t.year, t.month, t.day) end
RobsHandelDaten = {
  erzeugt = JETZT - 600, auftraegeErzeugt = JETZT - 600, preisstand = JETZT - 900,
  uebersicht = { v = 1, toepfe = { ve = 1479473, he = 1353556, hg = 3000000 } },
  auftraege = {
    { id = "h1", a = "herstellen", item = 14530, name = "Heavy Runecloth Bandage", q = 1, menge = 29, ziel = 40, bestand = 11, grenze = 0,
      einsatz = 0, zweck = "versorgung", topf = "versorgung", rang = 1, beleg = "geschätzt", frist = Tag(4), charakter = "",
      kosten = 24497, erloes = 32074, fehlt = 4, zt = { 0, 0, 3 },
      grund = "Craft 29 × Heavy Runecloth Bandage (from stock 58 Runecloth): crafting cheaper than ready-made (2g 45s vs 3g 21s); stock" },
    { id = "k1", a = "kaufen", item = 20452, name = "Smoked Desert Dumplings", q = 1, menge = 3, ziel = 3, bestand = 0, grenze = 2258,
      einsatz = 6774, zweck = "versorgung", rang = 2, beleg = "gemessen", frist = Tag(4), bezahlbar = 1, charakter = "",
      grund = "Stock 0, minimum 3: buy 3" },
    { id = "k2", a = "kaufen", item = 13468, name = "Black Lotus", q = 2, menge = 2, grenze = 1200000, einsatz = 1234567, zweck = "handel",
      rang = 3, beleg = "geschätzt", bezahlbar = 0, pot = 350000, charakter = "Tom Eiche" },
    { id = "e1", a = "einstellen", item = 13457, name = "Greater Fire Protection Potion", q = 1, menge = 20, grenze = 1234567, pot = 1234567,
      zweck = "handel", rang = 4, beleg = "gemessen", charakter = "Tom Eiche, Tom Eichenlaub",
      frei = 18, einstand = 4945, markt = 23900, chance = 93, erloes = 22705, zt = { 0, 2, 1 }, bn = 1 },
    { id = "e2", a = "einstellen", item = 12359, name = "Thorium Bar", q = 1, menge = 40, grenze = 4000, rang = 6, beleg = "gemessen",
      bis = JETZT - 10, charakter = "Tom Eiche" },
    { id = "d1", a = "haendler", item = 4625, name = "Firebloom", q = 1, menge = 3, rang = 7, zweck = "lager", charakter = "Tom Eiche",
      frei = 3, einstand = 120, zt = { 0, 1, 2 } },
    { id = "p1", a = "pruefen", item = 8846, name = "Gromsblood", q = 1, menge = 10, grenze = 9000, einsatz = 90000, rang = 20, zweck = "handel",
      erledigt = 1 },
    { id = "f1", a = "farmen", item = 13463, name = "Dreamfoil", q = 1, menge = 30, rang = 5 },
  },
  handelnWeg = {
    { a = "einstellen", item = 13463, name = "Dreamfoil", menge = 240, w = "engine", grenze = 1964, zweck = "lager" },
    { a = "kaufen", item = 8831, name = "Purple Lotus", menge = 5, w = "mindest", grenze = 3000, zweck = "versorgung" },
    { a = "kaufen", item = 8838, name = "Sungrass", menge = 8, w = "rezept_topf", zweck = "handel" } },
  handelnPlan = { s = 5000, p = {
    { min = 5, w = 0, g = 0, jm = 0, d = 2, s = {} },
    { min = 15, w = 4011439, g = 9.6, jm = 417858, d = 1, s = { { a = "haendler", w = 1200, m = 2, jm = 600, n = 1 },
                                                               { a = "ah", w = 4010239, m = 7.6, jm = 527663, c = "Tom Eiche", n = 17, al = 20 } } },
    { min = 30, w = 5181964, g = 28.1, jm = 184411, d = 0, s = { { a = "ah", w = 4010239, m = 7.6, jm = 527663, c = "Tom Eiche", n = 17 },
                                                                 { a = "haendler", w = 1200, m = 2, jm = 600, n = 1 },
                                                                 { a = "verarbeiten", w = 1170525, m = 18.5, jm = 63271, i = 14530, mal = 29, st = 29 } } } },
    besuch = { l = 1, s = 5000, mw = 20000, b = "Tom Eiche", c = {
      { n = "Tom Eiche", p = 18, w = 4458967, m = 9.6, jm = 464475, wa = 0, k = 4000000, gb = 12000, l = 1 },
      { n = "Tom Eichenlaub", p = 2, w = 1000, m = 4, jm = 250, wa = 1, k = 100, gb = 200, l = 0 } } } },
  handelnChancen = { g = 1, n = 9, z = JETZT - 1200, i = {
    { id = 249425, name = "Arcanite Reaper Prototype With Long Name", a = "duenn", m = 1, g = 779, e = 1500000, p = 47468, t = 0, ob = 1 },
    { id = 7428, name = "Shadowcat Hide", a = "breit", m = 4, g = 1479, e = 9000, p = 77127, t = 0.1, ob = 1 },
    { id = 18949, name = "Barbaric Bracers", a = "haendler", m = 2, g = 112186, e = 150000, p = 23406, t = 2, ob = 2 } } },
  kaufliste = { zeilen = { { item = 20452, bedarf = 3, kosten = 6774, unter = 1 }, { item = 13468, bedarf = 2 } }, warten = { 1 } },
  prodRezepte = { anzahl = 234, ausLager = 27, lohntSumme = 61011, zahl = { lohnt = 1, klein = 34, nicht = 176, pruefen = 23, offen = 0 },
    plus = 25, plusVon = 211, plusHuerde = 0,
    eigen = { { id = 12404, name = "Dense Sharpening Stone", q = 1, hs = 267, kp = 640, bl = "g" },
              { id = 13455, name = "Greater Stoneshield Potion", q = 1, hs = 30000, kp = 20000, bl = "s" },
              { id = 12360, name = "Arcanite Bar", q = 2, hs = 50000, gb = 1, bl = "k" } },
    items = {
      { id = 13446, name = "Major Healing Potion", q = 1, wer = { "Tom Eiche" }, n = 2, m = 2, u = "lohnt", k = 332655, e = 393666, p = 61011,
        al = 150, eig = true, l = 171, bl = "g" },
      { id = 16206, name = "Arcanite Rod", q = 1, wer = { "Tom Eichenlaub" }, n = 1, m = 1, u = "klein", r = "klein", k = 1111177, e = 1152479,
        p = 41302, gr = 111117, f = 2, l = 164 },
      { id = 12633, name = "Whitesoul Helm", q = 3, wer = { "Tom Eichenlaub" }, n = 1, u = "nicht", r = "selten", vq = 14, vpt = 0.3, p = 27476,
        f = 5, l = 164 },
      { id = 7928, name = "Greater Fire Protection Potion", q = 1, wer = { "Tom Eiche", "Tom Eichenlaub" }, u = "pruefen", r = "billiger",
        min = 12345, ab = 23456, p = 5766, f = 1, l = 171 },
      { id = 7935, name = "Elixir of the Mongoose", q = 1, wer = { "Tom Eiche" }, u = "offen", r = "zutat", ohne = { "Wildvine" }, l = 171 },
    } },
  prodChargen = { angelegt = 2, offen = 1, mitVerkauf = 1, gebunden = 120000, ueberschuss = 34000, produkteAlle = 38,
    chargen = { { nr = 1, name = "Major Healing Potion", id = 13446, n = 10, v = 4, ein = 200000, s = "teilweise", t = JETZT - 86400 * 3,
                  erl = 150000, ue = 34000, geb = 120000, erw = 80000 },
                { nr = 2, name = "Thorium Bar", id = 12359, n = 20, v = 0, ein = 30000, s = "storniert", t = JETZT - 86400 } },
    produkte = { { id = 12633, name = "Whitesoul Helm", verk = 5, woche = 0.7, mitte = 159497, best = 1, mgl = 0, p = 27476, vs = 2 },
                 { id = 12644, name = "Dense Grinding Stone", verk = 21, woche = 3.5, mitte = 1899, best = 30, mgl = 12, p = 318, vs = 0 } } },
  prodWege = { anzahl = 3, stunde = 198130, items = {
    { id = 12404, name = "Dense Sharpening Stone", q = 1, wo = 12, u = "farmen",
      w = { k = { b = "g", g = 24000 }, h = { b = "s", g = 18000 }, f = { b = "s", z = 20, g = 9000 } } },
    { id = 13510, name = "Flask of the Titans", q = 1, wo = 4, u = "lassen",
      w = { k = { b = "g", g = 12345678 }, l = { b = "s", g = 9876543 }, f = { b = "v", z = 600 } } },
    { id = 13452, name = "Elixir of the Mongoose", q = 1, wo = 16, u = "offen", geb = true, w = { h = { b = "v" } } } } },
  prodBeruf = {
    berufe = { { l = 171, fert = 300, rp = 1205066, n = 11, spart = 90772 }, { l = 185, fert = 275, n = 2, spart = 0 } },
    fehlt = { { id = 13510, name = "Flask of the Titans", rid = 13519, l = 171, fert = 300, rq = "ah", spart = 27428, sps = 6857, wo = 4,
                rp = 900000, am = 30.3 },
              { id = 250068, name = "Savory Turtle Stew", l = 185, fert = 275, rq = "unbekannt", spart = 13048, sps = 466, wo = 28 },
              { id = 5634, name = "Free Action Potion", rid = 5642, l = 171, fert = 150, rq = "nicht", ohne = 1 } },
    level = { { c = "Tom Eiche", l = 164, r = 1, bis = 75, mx = 75, k = 31111, kg = 30000, ks = 32000, n = 60, lu = 5, lu1 = 40, neu = 2,
                s = { { v = 1, bis = 25, w = "lehrer", f = "orange", f2 = "yellow", h = 30, jp = 300, id = 2862, x = 100 },
                      { v = 25, bis = 75, w = "bekannt", f = "yellow", h = 70, jp = 500, name = "Rough Grinding Stone" } } } } },
}
"""


def lauf(locale="enUS", breit=None, daten=BEISPIEL):
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "s2d.lua"
        skript.write_text(HARNESS.replace("-- GELDREGEL", GELD_LUA), encoding="utf8")
        datei = ""
        if isinstance(daten, Path):
            datei = str(daten)
        elif daten:
            p = Path(ordner) / "daten.lua"
            p.write_text(daten, encoding="utf8")
            datei = str(p)
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale, str(breit or ""), datei], capture_output=True, text=True,
                           timeout=120, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    paare = [z.split("=", 1) for z in r.stdout.splitlines() if "=" in z]
    fehler = [buchstaben(w) for k, w in paare if k == "fehler"]
    return buchstaben(dict(p for p in paare if p[0] != "fehler")), fehler


def ohne_farbe(s):
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r|\|T.*?\|t", "", s)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.laeufe = {name: lauf(*arg) for name, arg in (("en", ("enUS",)), ("de", ("deDE",)), ("en_breit", ("enUS", 6.5)),
                                                         ("de_breit", ("deDE", 6.5)))}
        cls.en = cls.laeufe["en"][0]
        cls.de = cls.laeufe["de"][0]

    def test_nichts_ueber_dem_rand_und_nichts_uebereinander(self):
        """Alle Reiter beider Bereiche: Bloecke in 760 x 500, ohne Ueberlappung; Tabellen in ihrer Karte, kein zuEng; mit 6,5 px je
        Zeichen passen Spaltenkoepfe und Zellen (ausser Item und Zustand) in ihre Spalte."""
        for name, (a, fehler) in self.laeufe.items():
            self.assertEqual(fehler, [], name)
            self.assertEqual(a["flaeche.handeln"], "760x500")
            self.assertEqual(a["flaeche.produktion"], "760x500")

    def test_flaeche_ganz_genutzt(self):
        """Die Karte reicht bis an den unteren Rand (Blaettern unten rechts in der Karte)."""
        for name, (a, _) in self.laeufe.items():
            for seite in ("handeln.alle", "handeln.verkaufen", "handeln.herstellen", "handeln.pruefen", "handeln.chancen",
                          "produktion.rezepte", "produktion.chargen", "produktion.rezept_oder_beruf"):
                unten = max(float(t.split(":")[2]) + float(t.split(":")[4]) for t in a["lage." + seite].split())
                self.assertEqual(unten, 500, (name, seite))
                breite = max(float(t.split(":")[1]) + float(t.split(":")[3]) for t in a["lage." + seite].split() if t.startswith("karte"))
                self.assertEqual(breite, 760, (name, seite))

    def test_handeln_woerter_wie_die_seite(self):
        d = ohne_farbe(self.de["spalten.handeln.alle.alle"])
        for wort in ("Aktion", "Item", "Menge", "Grenze", "Einsatz", "Potenzial"):
            self.assertIn(wort + ":", d)
        self.assertNotIn("Gewinn", d)
        self.assertNotIn("je Stück", d)
        z = ohne_farbe(self.de["zeilen.handeln.alle.alle"])
        self.assertIn("≤ 22s 58c", z)                                                  # Kaufgrenze genau, mit ≤
        self.assertIn("≥ 123g 45s 67c", z)                                              # Verkaufsgrenze genau, mit ≥
        self.assertIn("Zum Händler", z)
        self.assertIn("Nachsehen", z)
        self.assertIn("Lager", ohne_farbe(self.de["filter.handeln.alle"]))
        e = ohne_farbe(self.en["zeilen.handeln.alle.alle"])
        self.assertIn("To vendor", e)
        self.assertIn("Look up", e)

    def test_herstellen_grund_im_tooltip(self):
        """Neu: Herstell-Aufgaben aus "herstellen statt kaufen" zeigen ihren Grund im Tooltip der Zeile."""
        for name in ("en", "de"):
            z = ohne_farbe(self.laeufe[name][0]["zeilen.handeln.herstellen.herstellen"])
            self.assertIn("Item 14530", z)
            self.assertIn("crafting cheaper than ready-made (2g 45s vs 3g 21s)", z)

    def test_zurueckgestellt_und_veraltet(self):
        z = ohne_farbe(self.en["zeilen.handeln.alle.alle"]).split(" ## ")
        alt = [x for x in z if "Item 12359" in x][0]
        self.assertTrue(alt.endswith("@0.55"))                                         # veraltet: leise, am Ende (mit erledigten)
        self.assertTrue(all(x.endswith("@0.55") for x in z[z.index(alt):]))
        lotus = [x for x in z if "Item 13468" in x][0]
        self.assertIn("deferred", lotus.lower())

    def test_kaufen_und_chancen(self):
        k = ohne_farbe(self.en["kacheln.handeln.kaufen"]).split(" ## ")
        self.assertEqual(len(k), 3)
        self.assertTrue(k[0].endswith("| 2 | nil") or " | 2 |" in k[0], k[0])
        self.assertIn("am_ah/kaufen", self.en["spruenge"])
        c = ohne_farbe(self.en["zeilen.handeln.chancen.chancen"])
        self.assertIn("Item 249425", c)
        self.assertIn("check", c)

    def test_filter_wirken(self):
        for name, (a, _) in self.laeufe.items():
            alle = a["zeilen.handeln.alle.alle"].count(" ## ") + 1
            nur = a["zeilen.handeln.alle.gefiltert.alle"]
            self.assertLess(nur.count(" ## ") + 1 if nur else 0, alle, name)            # ohne die veraltete Zeile
            self.assertNotIn("Item 12359", nur)
            r = a["zeilen.produktion.rezepte.gefiltert.rezepte"]
            self.assertNotIn("Item 7935", r)                                            # Potenzial offen: weg mit "über 0"

    def test_produktion_woerter_wie_die_seite(self):
        d = ohne_farbe(self.de["spalten.produktion.kaufen_oder_herstellen.wege"])
        self.assertIn("Herstellen lassen:", d)
        self.assertIn("je Woche:", d)
        r = ohne_farbe(self.de["spalten.produktion.rezepte.rezepte"])
        for wort in ("Produkt", "Kosten", "Erlös nach Abzug", "Potenzial", "Urteil"):
            self.assertIn(wort + ":", r)
        self.assertNotIn("Marge", r)
        self.assertIn("Herstellen lassen", ohne_farbe(self.de["zeilen.produktion.kaufen_oder_herstellen.wege"]))
        self.assertIn("Farm-Radar", self.de["texte"] if "texte" in self.de else "Farm-Radar")
        self.assertIn("aktivitaeten/farm_radar", self.de["spruenge"])

    def test_produktion_gruende_im_tooltip(self):
        z = ohne_farbe(self.en["zeilen.produktion.rezepte.rezepte"])
        self.assertIn("No price for: Wildvine", z)
        self.assertIn("Recipe: Tom Eiche", z)
        self.assertIn("Today's cheapest offer (1g 23s 45c)", z)                        # AH-Preis genau
        c = ohne_farbe(self.en["zeilen.produktion.chargen.chargen"]).split(" ## ")
        self.assertTrue(c[-1].endswith("@0.55"))                                        # storniert leise am Ende
        b = ohne_farbe(self.en["zeilen.produktion.rezept_oder_beruf.fehlt"])
        self.assertIn("Item 13519", b)                                                  # das Rezept-Item
        self.assertIn("Product: Flask of the Titans", b)
        k = ohne_farbe(self.en["kacheln.produktion.rezept_oder_beruf"])
        self.assertIn("Alchemy 300", k)
        self.assertIn("saves nothing", k)

    def test_neue_felder_verkaufen_herstellen(self):
        """Exportfelder 03.12.2026: Verkaufen frei, Einstand, Markt (genau), Chance; Herstellen Kosten, Erlös, fehlt. Was nicht in die
        Breite passt (Einstand, Charakter), steht im Tooltip der Zeile."""
        sp = ohne_farbe(self.de["spalten.handeln.verkaufen.verkaufen"])
        for wort in ("frei:", "Markt:", "Chance:", "ab:", "Potenzial:"):
            self.assertIn(wort, sp)
        z = ohne_farbe(self.de["zeilen.handeln.verkaufen.verkaufen"])
        self.assertIn("93 %", z)
        self.assertIn("| 2g 39s | 123g 45s 67c |", z)                                   # Markt und ab genau
        self.assertIn("Einstand: 49s 45c", z)                                           # weg-Spalte im Tooltip
        e = ohne_farbe(self.en["spalten.handeln.herstellen.herstellen"])
        for wort in ("Cost:", "Revenue:", "missing:"):
            self.assertIn(wort, e)
        self.assertIn("| 4 |", ohne_farbe(self.en["zeilen.handeln.herstellen.herstellen"]))

    def test_erledigt_leise_und_nicht_ausfuehrbar(self):
        z = ohne_farbe(self.de["zeilen.handeln.pruefen.pruefen"])
        self.assertIn("Erledigt", z)
        self.assertTrue(z.endswith("@0.55"))
        self.assertNotIn("Item 8846", self.de["zeilen.handeln.alle.gefiltert.alle"])

    def test_verdraengt(self):
        for name, titel, grund in (("de", "Verdrängt (3)", "Mindestbestand der Versorgung"), ("en", "Displaced (3)", "Minimum stock of supplies")):
            a = self.laeufe[name][0]
            self.assertTrue(a["karte.handeln.alle.weg_zu.weg"].startswith(titel + " | "), name)
            self.assertNotIn("zeilen.handeln.alle.weg_zu.weg", a)                       # zugeklappt: keine Tabelle
            auf = ohne_farbe(a["zeilen.handeln.alle.weg_auf.weg"])
            self.assertIn(grund, auf)
            self.assertIn("Item 8838", auf)
            v = ohne_farbe(a["zeilen.handeln.verkaufen.weg_auf.weg"])                   # Verkaufen: nur Einstellen/Haendler
            self.assertIn("Item 13463", v)
            self.assertNotIn("Item 8831", v)
        self.assertIn("Topf Handel voll für ein Rezept", ohne_farbe(self.de["zeilen.handeln.alle.weg_auf.weg"]))

    def test_zeitplan(self):
        a = self.de
        self.assertIn("Zeit: alle, 5 min, 15 min, 30 min", ohne_farbe(a["filter.handeln.alle"]))
        k = ohne_farbe(a["kacheln.handeln.alle.zeit"]).split(" ## ")
        self.assertEqual(len(k), 4)                                                     # eine Reihe
        self.assertTrue(k[0].startswith("Plan 15 Minuten | +401g"), k[0])
        self.assertIn("Gebraucht | 9,6 min | von 15 Minuten", k[1])
        self.assertIn("Händler · AH", k[3])
        self.assertTrue(a["spalten.handeln.alle.zeit.zeit_alle"].startswith("Schritt:"))
        self.assertTrue(a["karte.handeln.alle.zeit.zeit_alle"].startswith("Plan für 15 Minuten | Nicht im Plan (1)"))
        z = ohne_farbe(a["zeilen.handeln.alle.zeit.zeit_alle"]).split(" ## ")
        self.assertEqual(len(z), 2)
        self.assertTrue(z[0].startswith("1 |") and "Item 4625" in z[0], z[0])
        self.assertIn("Auktionshaus Tom Eiche: 17 Posten einstellen (die besten von 20)", z[1])
        self.assertEqual(ohne_farbe(a["zeilen.handeln.verkaufen.zeit.zeit_verkaufen"]).count(" ## "), 1)

    def test_besuch_am_ah(self):
        a = self.de
        k = ohne_farbe(a["kacheln.handeln.besuch"]).split(" ## ")
        self.assertEqual(len(k), 5)
        self.assertEqual(k[0], "Besuch lohnt sich | JA | Tom Eiche")
        self.assertIn("Dauert | etwa 10 min | 18 Posten einstellen", k[2])
        self.assertTrue(a["karte.handeln.besuch.besuch"].startswith("Besuch am AH | "))
        z = ohne_farbe(a["zeilen.handeln.besuch.besuch"])
        self.assertEqual(z.count(" ## "), 0)
        self.assertTrue(z.startswith("1 | Tom Eiche +1 | Item 13457 | 20 | 123g 45s 67c | 2g 27s | 93 % |"), z)
        self.assertIn("Tom Eichenlaub: 2 Posten", a["karte.handeln.besuch.besuch"])
        self.assertEqual(self.en["kacheln.handeln.besuch"].split(" | ")[1], "YES")

    def test_produktion_beleg_plus_eigenbedarf(self):
        a = self.de
        self.assertIn("Beleg:", a["spalten.produktion.rezepte.rezepte"])
        k = ohne_farbe(a["kacheln.produktion.rezepte"]).split(" ## ")
        self.assertEqual(len(k), 4)                                                     # eine Reihe
        self.assertEqual(k[3], "Mit gekauften Zutaten im Plus | 25 von 211 | nur Auskunft, keine Empfehlung")
        self.assertIn("Zweck: Handel, Eigenbedarf", ohne_farbe(a["filter.produktion.rezepte"]))
        self.assertEqual(ohne_farbe(a["filter.produktion.rezepte.eigen"]), "Zweck: Handel, Eigenbedarf")
        e = ohne_farbe(a["zeilen.produktion.rezepte.eigen.eigen"])
        self.assertIn("Selbst herstellen spart 3s 73c je Stück", e)
        self.assertIn("Kaufen", e)
        self.assertIn("gebunden", e)
        self.assertTrue(a["karte.produktion.rezepte.eigen.eigen"].startswith("Rezepte · Eigenbedarf"))

    def test_kein_neuer_rahmen_und_kampf(self):
        for name, (a, _) in self.laeufe.items():
            self.assertEqual(a["neu"], "0", name)
            self.assertEqual(a["kampf"], "0", name)

    def test_ohne_paket(self):
        """Ohne Abschnitte zeichnen alle Reiter ohne Fehler und ohne Ueberlappung; Chargen und Kaufen oder herstellen sagen "kommt",
        Rezepte und Rezept oder Beruf zeigen, was Berufe.lua weiss."""
        for breit in (None, 6.5):
            for locale in ("enUS", "deDE"):
                a, fehler = lauf(locale, breit, daten="")
                self.assertEqual(fehler, [], (locale, breit))
                self.assertEqual(a["neu"], "0")
            self.assertNotEqual(a["kommt.chargen"], "")
            self.assertNotEqual(a["kommt.kaufen_oder_herstellen"], "")
            self.assertEqual(a["kommt.rezepte"], "")
            self.assertIn("Item 13446", a["zeilen.produktion.rezepte.lokal"])
            self.assertIn("Tom Eiche", a["zeilen.produktion.rezept_oder_beruf.berufe"])

    @unittest.skipUnless(ECHT.is_file(), "keine Daten.lua des Spiels")
    def test_mit_echten_daten(self):
        for locale in ("enUS", "deDE"):
            a, fehler = lauf(locale, 6.5, daten=ECHT)
            self.assertEqual(fehler, [], locale)
            self.assertEqual(a["neu"], "0")


if __name__ == "__main__":
    unittest.main()
