"""S2d (doku\\Gestaltung-Regeln.md Abschnitt 8): die GROB-Bereiche Analysen (Bilanz, Tag), System (Datenstand, Status) und Gilde (alle
sieben Reiter) in der ganzen Flaeche 760 x 500 (RH.Grob.Flaeche).

Lua-5.1-Rauchtest mit Attrappen, die Lage und Groesse merken (wie tests\\test_grob_bereiche_mka.py): jede Ansicht in Deutsch und
Englisch mit 6,5 px je Zeichen (der Client ist englisch). Geprueft: Karten, Kacheln und Filter liegen in 760 x 500 und ueberlappen
nicht, Tabellen sind nicht zu eng und ihre Spaltenkoepfe passen, Kacheln kuerzen nicht, Filterleisten passen in die Breite, Zeichnen
baut keine neuen Rahmen, im Kampf wird nichts gezeichnet, ohne Daten (ohne Buchhaltung, ohne Paket, ohne Gilde, ohne Gilden-Module)
kommt kein Fehler. Dazu die Woerter wie die Seiten /analysen und /datenstand.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_grob_fenster import QUELLE
from tests.test_grob_kalender import LUA

HARNESS = r"""

local ordner, locale = arg[1], arg[2]
local ZEICHEN = 6.5
local function Laenge(s)
  s = string.gsub((string.gsub(tostring(s or ""), "|c%x%x%x%x%x%x%x%x", "")), "|r", "")
  s = string.gsub(s, "|T.-|t", "MM")      -- Muenzbild/Symbol etwa zwei Zeichen
  local _, n = string.gsub(s, "[^\128-\191]", "")
  return n
end
local texte = {}
local zaehler = { frame = 0 }
local function Attrappe(art, eltern)
  local o = { _shown = true, _scripts = {}, _punkte = {}, _eltern = eltern }      -- wie im Spiel: neue Rahmen sind sichtbar
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then return function(self, s) self._text = s; if s and s ~= "" then table.insert(texte, tostring(s)) end end
    elseif k == "GetText" then return function(self) return self._text end
    elseif k == "GetUnboundedStringWidth" or k == "GetStringWidth" then return function(self) return ZEICHEN * Laenge(self._text) end
    elseif k == "Show" then return function(self) self._shown = true; if self._scripts.OnShow then self._scripts.OnShow(self) end end
    elseif k == "Hide" then return function(self) self._shown = false end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "IsVisible" then return function(self) return true end
    elseif k == "SetScript" then return function(self, n, f) self._scripts[n] = f end
    elseif k == "HookScript" then return function(self, n, f) self._scripts[n] = f end
    elseif k == "SetSize" then return function(self, w, h) self._w = w; self._h = h end
    elseif k == "SetWidth" then return function(self, w) self._w = w end
    elseif k == "SetHeight" then return function(self, h) self._h = h end
    elseif k == "GetWidth" then return function(self) return self._w or 0 end
    elseif k == "GetHeight" then return function(self) return self._h or 0 end
    elseif k == "SetPoint" then return function(self, a, b, c, d, e) self._punkte[a] = { a, b, c or a, d or 0, e or 0 } end
    elseif k == "ClearAllPoints" then return function(self) self._punkte = {}; self._alle = nil end
    elseif k == "SetAllPoints" then return function(self, b) self._alle = b or self._eltern end
    elseif k == "CreateTexture" then return function(self) return Attrappe("Texture", self) end
    elseif k == "CreateFontString" then return function(self) return Attrappe("FontString", self) end
    elseif k == "CreateLine" then return function(self) return Attrappe("Line", self) end
    elseif k == "GetCursorPosition" then return function() return 0, 0 end
    elseif not string.match(k, "^%u") then return nil
    end
    return function() return nil end
  end })
end
CreateFrame = function(art, name, eltern) zaehler.frame = zaehler.frame + 1; return Attrappe(art or "Frame", eltern) end
UIParent = Attrappe("Frame")
GetLocale = function() return locale end
GameTooltip = Attrappe("Frame")
local kampf = false
InCombatLockdown = function() return kampf end
C_Item = { GetItemNameByID = function(i)
  if i == 13510 then return "Flask of the Titans" end
  return "Item " .. i
end }
time = os.time
date = os.date
GetTime = os.time
math.log10 = math.log10 or function(x) return math.log(x) / math.log(10) end

local RH = {}
do
  local datei = assert(io.open(ordner .. "/Kern.lua", "rb"))
  local kern = datei:read("*a")
  datei:close()
  local block = assert(string.match(kern, "%-%- GELD ANFANG.-%-%- GELD ENDE"), "Kern.lua: Block GELD fehlt")
  assert(loadstring("local RH = ..." .. string.char(10) .. block))(RH)
end
local JETZT = os.time()
local HEUTE = os.time({ year = os.date("*t").year, month = os.date("*t").month, day = os.date("*t").day, hour = 12 })
C_Item.GetItemNameByID = function(i)
  if i == 13510 then return "Flask of the Titans" end
  if i % 3 == 0 then return "Greater Fire Protection Potion of the Long Name " .. i end
  return "Item " .. i
end

-- Eigene Buchhaltung: 20 Tage mit Verkaeufen, Kaeufen, Haendler, Einstellgebuehren, Reparatur und Goldstaenden
local function Eintraege()
  local e, nr = {}, 0
  local function E(art, t) nr = nr + 1; t.art, t.nr = art, nr; t.char = t.char or "Tom Eiche"; table.insert(e, t) end
  for d = 0, 19 do
    local t = HEUTE - d * 86400
    for j = 0, 2 do
      local item = 20000 + ((d * 3 + j) % 25)
      E("einstellung", { item = item, menge = 5, abgebucht = 1200 + j, zeit = t - 7000 - j })
      E("post_verkauf", { item = item, menge = 5, gebot = 250000 + d * 1000 + j * 77777, provision = 12500, einstell = 1200 + j, tage = 30,
                          k = "v" .. d .. "_" .. j, n = 1, zeit = t - 600 * j })
      E("kauf_ok", { item = item + 100, menge = 10, kupfer = 90000 + j, zeit = t - 3000 - j })
      E("post_kauf", { item = item + 100, menge = 10, gebot = 90000 + j, tage = 30, k = "k" .. d .. "_" .. j, n = 1, zeit = t - 2900 - j })
    end
    E("haendler_kauf", { item = 159, menge = 20, kupfer = 25, zeit = t - 4000 })
    E("haendler_verkauf", { item = 2589, menge = 7, kupfer = 13, zeit = t - 4100 })
    E("reparatur", { kupfer = 5400, zeit = t - 4200 })
    E("goldstand", { kupfer = 50000000 + d * 100000, anlass = "login", zeit = t - 20000 })
    E("goldstand", { kupfer = 2000000 + d * 5000, anlass = "login", char = "Alt Stein", zeit = t - 21000 })
    E("goldstand", { kupfer = 50200000 + d * 100000, anlass = "logout", zeit = t + 3000 })
  end
  E("post_abgelaufen", { item = 20001, menge = 5, tage = 30, k = "a1", n = 1, zeit = HEUTE - 500 })
  return e
end
RobsHandelDB = { nr = 1, eintraege = Eintraege() }
RH.Name = function() return "Tom Eiche" end
GetMoney = function() return 51234567 end

local function Datenstand(voll)
  if not voll then return nil end
  return { satz = "Das Programm kennt deine Käufe, Verkäufe und Preise seit dem 14.11.; zwei Bereiche sind noch eingeschränkt.",
           tipp = "Öffne einmal das Auktionshaus mit jedem Charakter, damit die Gebühren der alten Auktionen bekannt sind (sehr lange Erklärung).",
           bereiche = {
             { n = "Verkäufe am Auktionshaus", z = "voll", g = "" },
             { n = "Käufe am Auktionshaus", z = "voll" },
             { n = "Händler", z = "eingeschraenkt", g = "Händlerpreise erst seit dem 20.11.; ältere Käufe ohne Preis, darum geschätzt nach dem Durchschnitt" },
             { n = "Gold je Charakter", z = "voll" },
             { n = "Bestand", z = "noch_nicht", g = "Bank noch nie geöffnet" },
             { n = "Rezepte", z = "voll" }, { n = "Runden", z = "voll" }, { n = "Preise", z = "eingeschraenkt", g = "Scans älter als 3 Tage" } } }
end
RH.daten = { erzeugt = JETZT - 600, quittung = JETZT - 700, datenstand = Datenstand(true) }

local bereiche = {}
RH.GrobBereich = function(k, baue, zeichne) bereiche[k] = { baue, zeichne } end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Fehler = function(was, e) error(tostring(was) .. ": " .. tostring(e)) end
RH.Spaeter = function() end
RH.GrobZeichne = function() end
RH.Bei = function() end
RH.version = "0.38.0"
RH.VergleicheVersion = function(a, b)
  if a == b then return 0 end
  return a < b and -1 or 1
end
RH.Grob = { Flaeche = function() return 760, 500 end, Springe = function() end, Zurueck = function() end, Plane = function() end }

for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local GB = RH.GB
local karten, tabellen, reihen, filter = {}, {}, {}, {}
do
  local BK, BT, BR, BF, FF = GB.BaueKarte, GB.BaueTabelle, GB.BaueKachelReihe, GB.BaueFilterLeiste, GB.FuelleFilterLeiste
  GB.BaueKarte = function(...) local k = BK(...); table.insert(karten, k); return k end
  GB.BaueTabelle = function(...) local t = BT(...); table.insert(tabellen, t); return t end
  GB.BaueKachelReihe = function(...) local r = BR(...); table.insert(reihen, r); return r end
  GB.BaueFilterLeiste = function(...) local f = BF(...); table.insert(filter, f); return f end
  GB.FuelleFilterLeiste = function(f, w) local b = FF(f, w); f._breiteGefuellt = b; return b end
end
for _, f in ipairs({ "GrobAnalysen.lua", "GrobGilde.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end

local function Aus(k, w) io.write(k, "=", (string.gsub(tostring(w), "\n", " / ")), "\n") end
local wurzel = Attrappe("Frame")
wurzel._shown = true

-- Lage in der Flaeche (x nach rechts, y nach unten), aus den Ankern TOPLEFT/TOPRIGHT/LEFT der Attrappen
local function Rechteck(f, tiefe)
  tiefe = (tiefe or 0) + 1
  if f == wurzel or tiefe > 40 then return 0, 0, 760, 500 end
  if f._alle then return Rechteck(f._alle, tiefe) end
  local pt = f._punkte.TOPLEFT or f._punkte.LEFT
  if not pt or not pt[2] then return nil end
  local rx, ry, rw, rh = Rechteck(pt[2], tiefe)
  if not rx then return nil end
  local ax, ay = rx, ry
  if string.find(pt[3], "RIGHT") then ax = rx + (rw or 0) end
  if string.find(pt[3], "BOTTOM") then ay = ry + (rh or 0) end
  if pt[3] == "LEFT" or pt[3] == "RIGHT" then ay = ry + (rh or 0) / 2 end
  local x, y = ax + pt[4], ay - pt[5]
  local w, h = f._w, f._h
  if pt[1] == "LEFT" then y = y - (h or 0) / 2 end
  if not w and f._punkte.TOPRIGHT then
    local qx = Rechteck(f._punkte.TOPRIGHT[2], tiefe)
    if qx then w = qx + (select(3, Rechteck(f._punkte.TOPRIGHT[2], tiefe)) or 0) + f._punkte.TOPRIGHT[4] - x end
  end
  return x, y, w or 0, h or 0
end
local function Vorfahr(a, b)          -- a liegt in b (Kind, Enkel ...)
  local n = 0
  while a and n < 40 do
    if a == b then return true end
    a = a._eltern
    n = n + 1
  end
  return false
end
local function Sichtbar(f)
  local n = 0
  while f and f ~= wurzel do
    if not f._shown then return false end
    f = f._eltern
    n = n + 1
    if n > 40 then return false end
  end
  return true
end
local function Pruefe(name)
  local bloecke, fehler = {}, {}
  local function Block(art, f)
    if not Sichtbar(f) then return end
    local x, y, w, h = Rechteck(f)
    if not x then table.insert(fehler, art .. ":ohne_lage"); return end
    if x < -0.5 or y < -0.5 or x + w > 760.5 or y + h > 500.5 then
      table.insert(fehler, string.format("%s:aussen:%d:%d:%d:%d", art, x, y, w, h))
    end
    table.insert(bloecke, { art = art, x = x, y = y, w = w, h = h, f = f })
  end
  for _, k in ipairs(karten) do Block("karte", k) end
  for _, r in ipairs(reihen) do
    for i, k in ipairs(r.kacheln) do
      Block("kachel", k)
      if Sichtbar(k) and k.gekuerzt then table.insert(fehler, "kachel_gekuerzt:" .. tostring(k.titel._text) .. ":" .. tostring(k.klein._text)) end
    end
  end
  for _, f in ipairs(filter) do
    if Sichtbar(f) then
      f._w = f._breiteGefuellt or f._w
      Block("filter", f)
    end
  end
  for i = 1, #bloecke do
    for j = i + 1, #bloecke do
      local a, b = bloecke[i], bloecke[j]
      if not Vorfahr(a.f, b.f) and not Vorfahr(b.f, a.f) and a.x < b.x + b.w - 0.5 and b.x < a.x + a.w - 0.5 and a.y < b.y + b.h - 0.5 and b.y < a.y + a.h - 0.5 then
        table.insert(fehler, string.format("ueberlapp:%s(%d,%d,%d,%d)/%s(%d,%d,%d,%d)", a.art, a.x, a.y, a.w, a.h, b.art, b.x, b.y, b.w, b.h))
      end
    end
  end
  -- Tabellen: nicht zu eng, Koepfe passen (6,5 px je Zeichen), Tabelle liegt in ihrer Karte
  for _, t in ipairs(tabellen) do
    if Sichtbar(t) then
      if t.zuEng then table.insert(fehler, "zu_eng:" .. tostring(t.spalten[1].titel)) end
      for _, s in ipairs(t.spalten) do
        if not s.aus and not s.kompakt and Laenge(s.titel) * ZEICHEN > (s.w or 0) + 0.5 then
          table.insert(fehler, "kopf:" .. s.titel .. ":" .. tostring(s.w))
        end
      end
      local x, y, w, h = Rechteck(t)
      local k = t._eltern
      if x and k and k ~= wurzel then
        local kx, ky, kw, kh = Rechteck(k)
        if kx and (x < kx - 0.5 or y < ky - 0.5 or x + w > kx + kw + 0.5 or y + h > ky + kh + 0.5) then
          table.insert(fehler, string.format("tabelle_raus:%s:%d:%d:%d:%d in %d:%d:%d:%d", tostring(t.spalten[1].titel), x, y, w, h, kx, ky, kw, kh))
        end
      end
    end
  end
  local koepfe, weg = {}, {}
  for _, t in ipairs(tabellen) do
    if Sichtbar(t) then
      for _, s in ipairs(t.spalten) do
        table.insert(koepfe, s.titel)
        if s.aus then table.insert(weg, s.titel) end
      end
    end
  end
  Aus(name .. ".koepfe", table.concat(koepfe, " | "))
  Aus(name .. ".weg", table.concat(weg, " | "))
  local titel = {}
  for _, k in ipairs(karten) do
    if Sichtbar(k) and k.titel then table.insert(titel, tostring(k.titel._text)) end
  end
  Aus(name .. ".karten", table.concat(titel, " | "))
  Aus(name .. ".bloecke", #bloecke)
  local unten = 0
  for _, b in ipairs(bloecke) do unten = math.max(unten, b.y + b.h) end
  Aus(name .. ".unten", math.floor(unten + 0.5))
  Aus(name .. ".fehler", table.concat(fehler, " # "))
end

local function Lauf(bereich, reiter, sprung, name)
  local b = bereiche[bereich]
  local p = b[1](wurzel)
  p:Show()
  texte = {}
  local ok = b[2](p, reiter, sprung)
  Aus(name .. ".ok", ok)
  Aus(name .. ".text", table.concat(texte, " | "))
  Pruefe(name)
  -- noch einmal zeichnen: keine neuen Rahmen
  local f0 = zaehler.frame
  for _ = 1, 3 do b[2](p, reiter) end
  Aus(name .. ".neu", zaehler.frame - f0)
  -- Kampf: nichts zeichnen
  kampf = true
  texte = {}
  b[2](p, reiter)
  Aus(name .. ".kampf", #texte)
  kampf = false
  p:Hide()
  return p
end


-- Wie Lauf, aber mit einer Handlung nach dem ersten Zeichnen (Filter klicken, Zeile klicken), dann wird geprueft.
local function Knopf(f, wahl)
  for _, g in ipairs(f.gruppen) do
    for _, k in ipairs(g.knoepfe) do
      if k.wahlSchluessel == wahl then k._scripts.OnClick(k) end
    end
  end
end
local function Mit(bereich, reiter, name, handlung)
  karten, tabellen, reihen, filter = {}, {}, {}, {}
  local b = bereiche[bereich]
  local p = b[1](wurzel)
  p:Show()
  b[2](p, reiter)
  handlung(p)
  texte = {}
  Aus(name .. ".ok", b[2](p, reiter))
  Aus(name .. ".text", table.concat(texte, " | "))
  Pruefe(name)
  local f0 = zaehler.frame
  for _ = 1, 3 do b[2](p, reiter) end
  Aus(name .. ".neu", zaehler.frame - f0)
  kampf = true
  texte = {}
  b[2](p, reiter)
  Aus(name .. ".kampf", #texte)
  kampf = false
  p:Hide()
  return p
end
local function Neu(bereich, reiter, name)
  karten, tabellen, reihen, filter = {}, {}, {}, {}
  return Lauf(bereich, reiter, nil, name)
end

-- Analysen und System mit Daten
Neu("analysen", "bilanz", "bilanz")
Mit("analysen", "bilanz", "bilanz.gekauft", function(p) Knopf(p.bilanz.filter, "gekauft"); Knopf(p.bilanz.filter, "monat") end)
Mit("analysen", "bilanz", "bilanz.alles", function(p) Knopf(p.bilanz.filter, "alle"); Knopf(p.bilanz.filter, "alles") end)
Neu("analysen", "tag", "tag")
Mit("analysen", "tag", "tag.vortag", function(p) for _ = 1, 9 do Knopf(p.tag.filter, "vortag") end end)
Mit("analysen", "tag", "tag.zeile", function(p)
  local t = p.tag.tageKarte.tabelle
  t.klick(t.daten[3])                                     -- Zeile "vor zwei Tagen" in Je Tag
end)
Mit("analysen", "tag", "tag.heute", function(p) Knopf(p.tag.filter, "t0") end)
Neu("system", "datenstand", "datenstand")
Neu("system", "status", "status")

-- Runde 2 (doku\\Spielfenster-Exportfelder-2026-12-03.md): Beispieldaten nach der Feldtabelle
local function Tag(zurueck) return os.date("%Y-%m-%d", HEUTE - zurueck * 86400) end
local function Bilanz()
  local i = { { id = 250615, v = 16, e = 2469447, os = 16, oe = 2469447, ab = 4 },
              { id = 13510, g = 40, ek = 4000000, v = 20, e = 3100000, r = 1100000, rs = 20, rw = 2400000 },
              { id = 20003, g = 12, ek = 120000, rs = 12 },
              { id = 20004, g = 5, ek = 50000, v = 5, e = 40000, r = -10000, eh = 1200, va = 1 } }
  for n = 1, 43 do table.insert(i, { id = 21000 + n, g = n, ek = n * 1000, v = n % 3, e = n * 900, r = n * 50 - 1000, rs = n % 4, rw = n * 333 }) end
  local w = {}
  for n = 0, 7 do table.insert(w, { j = 2026, k = 49 - n, e = 1656445 + n, eh = 1200, ka = 900000, kh = 300, r = (n % 2 == 0) and -81722 or 52000, oe = 5000, v = 171, ab = n }) end
  return { s = { n = 1250, r = -212926, oe = 2469447, e = 9400000, eh = 12000, ek = 8100000, pv = 494000, gv = 1500324, ab = 312, rs = 3400, rw = 14202089,
                 re = 9800000, ro = 14 },
           i = i, x = { n = 1203, e = 4113653, ek = 3000000, r = 15000, rw = 120000 }, w = w }
end
local function Abschluss(zurueck)
  local a = { d = Tag(zurueck), g = { a = 1032815, e = 1430303, u = 397488 }, v = { n = 14, s = 30, ne = 388747, br = 409207, pr = 20460 },
              hv = { n = 2, s = 7, k = 91 }, k = { v = { n = 3, s = 30, k = 270003 }, a = { n = 1, s = 20, k = 500 } },
              gb = { ab = 8, k = 56832, x = 1 }, ge = { ei = 1000, au = 300 }, er = 6424583, re = -6027095,
              vi = { { id = 20001, s = 6, k = 125346 } }, ki = { { id = 20101, s = 10, k = 90000, z = "v", q = "a" }, { id = 159, s = 20, k = 500, z = "a", q = "h" } },
              ru = { { a = "angeln", n = 3, s = 1026, m = 1200, w = 303952, h = 1066498 }, { a = "bergbau", n = 1, s = 40, w = 1200 } },
              em = { offen = 181, verfallen = 84, gehalten = 68, spaeter = 3 },
              ze = { { id = 13510, r = "vorrat", m = 4, g = 123456, gk = 2 }, { id = 20003, r = "fest", m = 20, g = 999 } },
              vb = { { id = 13510, n = 2 }, { id = 159, n = 20 } },
              un = { { id = 20005, m = 10, kg = 25000, ei = 250000, er = 310000 } } }
  if zurueck == 0 then a.l = 1 end
  return a
end
local function Tab()
  return { c = { { n = "Tom Eichenlaub", l = 1, ba = 1, po = 1, au = 0, h = 1, bf = 1, bg = 4 }, { n = "Alt Stein", l = 1, ba = 0, po = 0, au = 0, h = 0 } },
           t = { { k = "bestand", f = "gelb", e = 1 }, { k = "rezepte", f = "gruen", e = 1 }, { k = "buchhaltung", f = "blau", e = 1 }, { k = "markt", f = "grau" } } }
end
local function SysStatus()
  return { sl = 1, ss = JETZT - 7200,
           q = { { k = "non_commodity_data", t = "h", z = JETZT - 1500, a = "gruen", p = "ok", n = 87 },
                 { k = "non_commodity_scan_stat", t = "h", z = JETZT - 4000, a = "gelb", p = "ok", n = 80 },
                 { k = "non_commodity_historical", t = "d", z = JETZT - 90000, a = "rot", p = "auff", n = 12 },
                 { k = "region_stat", t = "d", z = JETZT - 40000, a = "gruen", p = "ok", n = 14 },
                 { k = "region_historical", t = "d", z = JETZT - 40000, a = "gruen", p = "ok", n = 14 },
                 { k = "region_sale", t = "d", z = JETZT - 40000, a = "gruen", p = "ok", n = 14 },
                 { k = "commodity_historical", t = "d", a = "grau", p = "kein", n = 0 } },
           app = { z = JETZT - 1200, ok = 1 }, l = 2, fp = 0, ab = 0, db = 152395776, mw = 6 }
end
local d2 = Datenstand(true)
d2.tippT, d2.tippK = "Händler", "haendler"
d2.bereiche[1].k, d2.bereiche[1].f, d2.bereiche[1].q = "ah_verkauf", { 64, 10, "items" }, { "tsm", "oeffentlich", "scan", "eigen" }
d2.bereiche[3].f, d2.bereiche[3].q = { 3, 14, "tage" }, { "buchung" }
d2.bereiche[5].f = { 1, 4, "orte" }
RH.daten = { erzeugt = JETZT - 600, quittung = JETZT - 700, datenstand = d2, bilanz = Bilanz(), tagesabschluss = { Abschluss(0), Abschluss(1) },
             datenstandTab = Tab(), sysStatus = SysStatus() }
Neu("analysen", "bilanz", "c.bilanz")
Mit("analysen", "bilanz", "c.bilanz.ende", function(p)                    -- letzte Seite: die Summenzeile "weitere" steht zuletzt
  local t = p.bilanz.c.itemKarte.tabelle
  for _ = 1, 8 do t.weiter._scripts.OnClick(t.weiter) end
end)
Mit("analysen", "bilanz", "c.bilanz.ohne", function(p) Knopf(p.bilanz.c.filter, "ohne") end)
Mit("analysen", "bilanz", "c.bilanz.rest", function(p) Knopf(p.bilanz.c.filter, "rest") end)
Mit("analysen", "bilanz", "c.bilanz.addon", function(p) Knopf(p.bilanz.c.filter, "alle"); Knopf(p.bilanz.quelle, "addon") end)
Mit("analysen", "bilanz", "c.bilanz.zurueck", function(p) Knopf(p.bilanz.quelle, "companion") end)
Mit("analysen", "tag", "c.tag", function(p) Knopf(p.tag.filter, "t0") end)
Mit("analysen", "tag", "c.tag.mehr", function(p) Knopf(p.tag.teil, "mehr") end)
Mit("analysen", "tag", "c.tag.gestern", function(p) Knopf(p.tag.filter, "t1") end)
Mit("analysen", "tag", "c.tag.alt", function(p) Knopf(p.tag.filter, "t3") end)
Mit("analysen", "tag", "c.tag.ueberblick", function(p) Knopf(p.tag.filter, "t0"); Knopf(p.tag.teil, "ueberblick") end)
Neu("system", "datenstand", "c.datenstand")
Mit("system", "datenstand", "c.datenstand.char", function(p) Knopf(p.ds.filter, "char") end)
Mit("system", "datenstand", "c.datenstand.thema", function(p) Knopf(p.ds.filter, "thema") end)
Mit("system", "datenstand", "c.datenstand.bereich", function(p) Knopf(p.ds.filter, "bereich") end)
Neu("system", "status", "c.status")
-- dieselben Felder fast leer: nur die Pflichtteile
RH.daten = { erzeugt = JETZT - 600, quittung = JETZT - 700, datenstand = Datenstand(true), bilanz = { s = {} }, tagesabschluss = { { d = Tag(0), l = 1 } },
             datenstandTab = { c = { { n = "Rob" } } }, sysStatus = { sl = 0 } }
Neu("analysen", "bilanz", "d.bilanz")
Mit("analysen", "tag", "d.tag.mehr", function(p) Knopf(p.tag.filter, "t0"); Knopf(p.tag.teil, "mehr") end)
Mit("system", "datenstand", "d.datenstand.char", function(p) Knopf(p.ds.filter, "char") end)
Neu("system", "status", "d.status")
Mit("analysen", "tag", "d.tag.zurueck", function(p) Knopf(p.tag.teil, "ueberblick") end)
Mit("system", "datenstand", "d.datenstand.zurueck", function(p) Knopf(p.ds.filter, "bereich") end)
RH.daten = { erzeugt = JETZT - 600, quittung = JETZT - 700, datenstand = Datenstand(true) }

-- Gilde mit Daten
RH.Gilde = { Name = function() return "Die Händler des langen Namens" end, Aktiv = function() return true end,
             BeiNeu = function() end,
             Ich = function(n) return n == "Rob" end,
             Kurz = function(n) return (string.gsub(n, "%-Realm$", "")) end,
             Mitglieder = function()
               local m = { { name = "Rob", version = "0.38.0", zuletzt = JETZT, online = true },
                           { name = "Anna-Realm", version = "0.28.1", zuletzt = JETZT - 300, online = true } }
               for i = 1, 30 do table.insert(m, { name = "Mitglied" .. i, version = "0.39.0", zuletzt = JETZT - i * 3600, online = (i % 4 == 0) }) end
               return m
             end }
RH.GildeRunden = {
  Runden = function()
    local r = {}
    for i = 1, 30 do table.insert(r, { wer = "Anna", t = JETZT - i * 600, art = "bergbau", zone = "Eastern Plaguelands and somewhere far away", dauer = 3600 + i,
                                       gold = 1234567, jeStunde = 1234567 + i, items = { { item = 12359, menge = 3 } } }) end
    return r
  end,
  Rekorde = function()
    local r = {}
    for i = 1, 8 do table.insert(r, { titel = "Bester Bergbau in Winterspring " .. i, wer = "Anna", wert = (100 * i) .. "g/h", t = JETZT - i * 60 }) end
    return r
  end,
  Neues = function()
    local r = {}
    for i = 1, 40 do table.insert(r, { t = JETZT - i * 120, wer = (i % 2 == 0) and "Anna" or "Bert", text = "hat eine sehr lange Runde in Winterspring geteilt " .. i }) end
    return r
  end,
}
RH.GildeTeilen = {
  Preise = function()
    local r = {}
    for i = 1, 30 do table.insert(r, { item = 20000 + i, preis = 270000 + i, t = JETZT - 3600, wer = "Anna", n = 2 }) end
    return r
  end,
  Rezepte = function()
    local r = {}
    for i = 1, 30 do table.insert(r, { item = 20000 + i, beruf = "Alchemie", wer = { "Anna", "Bert", "Carla", "Dora", "Emil" } }) end
    return r
  end,
  Bestand = function()
    local r = {}
    for i = 1, 20 do table.insert(r, { item = 20000 + i, gesamt = 60, wer = { { name = "Anna", menge = 20, t = JETZT - 50 }, { name = "Bert", menge = 40, t = JETZT - 90 },
                                                                              { name = "Carla", menge = 1, t = JETZT }, { name = "Dora", menge = 1, t = JETZT } } }) end
    return r
  end,
  Listen = function()
    return { { wer = "Bert", name = "Raid am Mittwoch", art = "vorrat", posten = { { item = 20001, fehlt = 10 }, { item = 13510, fehlt = 4 } } } }
  end,
}
local an = { runden = true, duebel = true }
RH.GildeFreigabe = { MODULE = { "runden", "rekorde", "preise", "rezepte", "bestand", "listen", "gold" }, EXTRA = { "duebel" },
                     An = function(m) return an[m] == true end,
                     Baue = function(eltern) local f = CreateFrame("Frame", nil, eltern); f:SetAllPoints(eltern); return f end,
                     Zeichne = function(f) f._gezeichnet = (f._gezeichnet or 0) + 1 end }
local GILDE = { "g_feed", "g_mitglieder", "g_runden", "g_preise", "g_rezepte", "g_bestand", "g_freigabe" }
for _, r in ipairs(GILDE) do Neu("gilde", r, "gilde." .. r) end
local gp = Mit("gilde", "g_rezepte", "gilde.suche", function(p) p.feld._text = "carla"; p.feld._scripts.OnTextChanged(p.feld) end)
gp.feld._text = ""
gp.feld._scripts.OnTextChanged(gp.feld)

-- ohne Daten
RobsHandelDB = nil
RH.daten = { erzeugt = 0 }
GetMoney = nil
for _, x in ipairs({ { "analysen", "bilanz" }, { "analysen", "tag" }, { "system", "datenstand" }, { "system", "status" } }) do
  Neu(x[1], x[2], "leer." .. x[1] .. "." .. x[2])
end
RH.Gilde.Mitglieder = function() return { { name = "Rob", version = "0.38.0", zuletzt = JETZT, online = true } } end
RH.GildeRunden, RH.GildeTeilen = nil, nil
for _, r in ipairs(GILDE) do Neu("gilde", r, "leer.gilde." .. r) end
RH.Gilde.Name = function() return nil end
for _, r in ipairs(GILDE) do Neu("gilde", r, "keine.gilde." .. r) end
RH.Gilde, RH.GildeFreigabe = nil, nil
for _, r in ipairs(GILDE) do Neu("gilde", r, "ohne.gilde." .. r) end
"""

GILDE = ("g_feed", "g_mitglieder", "g_runden", "g_preise", "g_rezepte", "g_bestand", "g_freigabe")
ANSICHTEN = ("bilanz", "bilanz.gekauft", "bilanz.alles", "tag", "tag.vortag", "tag.zeile", "tag.heute", "datenstand", "status") +     tuple("gilde." + r for r in GILDE) + ("gilde.suche",)
RUNDE2 = ("c.bilanz", "c.bilanz.ende", "c.bilanz.ohne", "c.bilanz.rest", "c.bilanz.addon", "c.bilanz.zurueck", "c.tag", "c.tag.mehr", "c.tag.gestern",
          "c.tag.alt", "c.tag.ueberblick", "c.datenstand", "c.datenstand.char", "c.datenstand.thema", "c.datenstand.bereich", "c.status",
          "d.bilanz", "d.tag.mehr", "d.datenstand.char", "d.status", "d.tag.zurueck", "d.datenstand.zurueck")
ANSICHTEN = ANSICHTEN + RUNDE2
LEER = ("leer.analysen.bilanz", "leer.analysen.tag", "leer.system.datenstand", "leer.system.status") +     tuple("%s.gilde.%s" % (f, r) for f in ("leer", "keine", "ohne") for r in GILDE)


def lauf(locale):
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "ags.lua"
        skript.write_text(HARNESS, encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale], capture_output=True, text=True, timeout=120, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = {"enUS": lauf("enUS"), "deDE": lauf("deDE")}

    def test_lage_und_breiten(self):
        """Karten, Kacheln, Filter in 760 x 500 ohne Ueberlappung; Tabellen nicht zu eng, Koepfe und Kacheln passen (6,5 px)."""
        for loc, w in self.w.items():
            for a in ANSICHTEN + LEER:
                with self.subTest(locale=loc, ansicht=a):
                    self.assertEqual(w[a + ".fehler"], "")
                    if not a.endswith("status"):                                    # Status: nur der ruhige Satz "kommt"
                        self.assertGreaterEqual(int(w[a + ".bloecke"]), 1)

    def test_zeichnen_baut_nichts_und_kampf(self):
        for loc, w in self.w.items():
            for a in ANSICHTEN + LEER:
                with self.subTest(locale=loc, ansicht=a):
                    self.assertEqual(w[a + ".neu"], "0")
                    self.assertEqual(w[a + ".kampf"], "0")

    def test_ohne_daten(self):
        for loc, w in self.w.items():
            for a in LEER:
                with self.subTest(locale=loc, ansicht=a):
                    self.assertEqual(w[a + ".ok"], "true")

    def test_volle_flaeche(self):
        """Die Karten reichen bis unten (500 px), nicht nur bis zur Mitte."""
        for loc, w in self.w.items():
            for a in ("bilanz", "tag", "datenstand", "c.status") + tuple("gilde." + r for r in GILDE):
                with self.subTest(locale=loc, ansicht=a):
                    self.assertGreaterEqual(int(w[a + ".unten"]), 492, a)

    def test_keine_spalte_faellt_weg(self):
        """In 760 px ist fuer jede Spalte Platz (weg-Spalten sind nur fuer kleinere Flaechen da)."""
        for loc, w in self.w.items():
            for a in ANSICHTEN:
                with self.subTest(locale=loc, ansicht=a):
                    self.assertEqual(w[a + ".weg"], "")

    def test_woerter_wie_die_seite(self):
        de, en = self.w["deDE"], self.w["enUS"]
        bilanz = de["bilanz.text"] + de["bilanz.koepfe"] + de["bilanz.karten"]
        for teil in ("Erlös am AH, netto", "AH-Provision", "Gekauft", "Je Item", "Je Woche", "Item | gekauft | Einstand | verkauft | Erlös",
                     "gekauft (", "alle (", "7 Tage"):
            self.assertIn(teil, bilanz, teil)
        self.assertNotIn("Gewinn", de["bilanz.koepfe"])                    # ohne Einstand kein Gewinn: "Ein minus Aus"
        tag = de["tag.text"] + de["tag.koepfe"] + de["tag.karten"]
        for teil in ("‹ Vortag", "heute", "Tagesabschluss", "bis jetzt (", "Gold jetzt", "Unterschied", "Verkauft am AH", "Gekauft",
                     "Morgen", "jetzt", "Je Tag"):
            self.assertIn(teil, tag, teil)
        self.assertRegex(de["tag.vortag.text"], r"Tagesabschluss \w+ \d{1,2}\.\d{1,2}\.\d{4} \|")   # wie die Seite: 24.11.2026, ohne "bis jetzt"
        self.assertIn("Gold am Abend", de["tag.vortag.text"])
        self.assertIn("Day before", en["tag.text"])
        ds = de["datenstand.text"] + de["datenstand.koepfe"] + de["datenstand.karten"]
        for teil in ("Was das Programm weiß", "5 von 8 voll", "Eigenes Addon", "Tipp: ", "Was das Programm schon weiß", "Bereich | Zustand | Grund",
                     "eingeschränkt", "noch nicht"):
            self.assertIn(teil, ds, teil)
        self.assertIn("Status", de["status.text"])
        for a in ANSICHTEN + LEER:
            self.assertNotIn("RobsHandel", de[a + ".text"] + en[a + ".text"])

    def test_runde2_ohne_felder_wie_bisher(self):
        """Ohne die Paketfelder der Runde 2 bleibt alles wie bisher: kein Umschalter, keine neuen Spalten, Status ist der ruhige Satz."""
        for loc, w in self.w.items():
            with self.subTest(locale=loc):
                self.assertNotIn("Programm | Addon", w["bilanz.text"])
                self.assertNotIn("Program | Addon", w["bilanz.text"])
                self.assertEqual(w["bilanz.karten"], w["c.bilanz.addon.karten"])
                self.assertNotIn("Fortschritt", w["datenstand.koepfe"] + w["d.datenstand.zurueck.koepfe"])
                self.assertEqual(w["status.bloecke"], "0")
                self.assertEqual(w["c.tag.alt.karten"], w["tag.karten"])          # aeltere Tage: wie bisher

    def test_runde2_woerter_wie_die_seite(self):
        de = {k: re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", v) for k, v in self.w["deDE"].items()}    # ohne Farbcodes
        b = de["c.bilanz.text"] + de["c.bilanz.koepfe"]
        for teil in ("Realisiert", "ohne Einstand", "Erlös am AH, netto", "wie TSM bucht", "geschätzt: 5 %", "Gebühren verloren", "312 abgelaufen",
                     "Restbestand", "realisiert | offen (Stück) | offener Wert", "| offen |", "keine Daten", "47 von 1250 Items",
                     "gekauft (46)", "ohne Einstand (1)", "Bestand offen (35)", "alle (47)", "2026, Woche 49", "ohne Einstand | Verkäufe | abgelaufen",
                     "Programm | Addon"):
            self.assertIn(teil, b, teil)
        self.assertNotIn("Gewinn", b)                                     # die Seite sagt "realisiert"
        self.assertIn("1203 weitere Items", de["c.bilanz.ende.text"])     # Summenzeile "weitere" zuletzt, leise
        self.assertNotIn("1203 weitere", de["c.bilanz.ohne.text"])         # Summenzeile nur bei "alle"
        self.assertIn("Ein minus Aus", de["c.bilanz.addon.koepfe"])        # Quelle Addon: die eigene Buchhaltung wie bisher
        self.assertIn("realisiert", de["c.bilanz.zurueck.koepfe"])
        self.assertIn("Versorgung ", de["c.tag.text"])                     # Gekauft: Versorgung ... · anderes ...
        self.assertIn("Zettel und Runden", de["c.tag.text"])
        mehr = de["c.tag.mehr.text"] + de["c.tag.mehr.karten"] + de["c.tag.mehr.koepfe"]
        for teil in ("Einkaufszettel der Versorgung", "Auf dem Zettel", "Bis je Stück", "Am selben Tag gekauft", "Runden", "Angeln", "zu kurz",
                     "Empfehlungen des Tages", "noch offen", "336 zusammen", "Verbraucht", "Nachrechnung: nicht genutzte Hinweise", "Erwartet"):
            self.assertIn(teil, mehr, teil)
        self.assertIn("Einkaufszettel", de["c.tag.gestern.karten"])        # gestern: auch aus dem Tagesabschluss
        self.assertNotIn("Zettel und Runden", de["c.tag.alt.text"])        # aeltere Tage ohne Tagesabschluss
        ds = de["c.datenstand.text"] + de["c.datenstand.koepfe"]
        for teil in ("Bereich | Zustand | Grund | Fortschritt", "64 Items, genug ab 10", "3 von 14 Tage", "1 von 4 Orte", "(Händler)",
                     "Je Bereich | Je Charakter | Je Thema", "Eigene Erfassung", "1 von 4 bestätigt"):
            self.assertIn(teil, ds, teil)
        ch = de["c.datenstand.char.text"] + de["c.datenstand.char.koepfe"]
        for teil in ("Charakter | Einloggen | Bank | Briefkasten | Auktionen | Berufsfenster | Händler", "Tom Eichenlaub", "1 von 4 offen", "erledigt"):
            self.assertIn(teil, ch, teil)
        th = de["c.datenstand.thema.text"] + de["c.datenstand.thema.koepfe"]
        for teil in ("Thema | Verglichen mit | Urteil | Eigene Daten", "Gelernte Rezepte", "FojjiCore", "bestätigt", "nur eigene Daten"):
            self.assertIn(teil, th, teil)
        st = de["c.status.text"] + de["c.status.koepfe"] + de["c.status.karten"]
        for teil in ("Sammler", "läuft", "Stundenstand", "TSM-App", "Lücken", "Formatprüfung", "Quellen: Alter und Zustand",
                     "Inhalt der Preisdatei | Takt | Stände | Neuester Stand | Alter | Prüfung", "Mindestpreis, Auktionszahl, aktueller Wert", "stündlich",
                     "auffällig", "kein Stand", "Speicher und Meldungen", "145,3 MB", "6 Warnungen, 0 Fehler"):
            self.assertIn(teil, st, teil)
        self.assertIn("läuft nicht", de["d.status.text"])
        for a in RUNDE2:
            self.assertNotIn("✓", de[a + ".text"] + self.w["enUS"][a + ".text"])   # kein Haken: nicht im Spielfont

    def test_runde2_flaeche(self):
        for loc, w in self.w.items():
            for a in RUNDE2:
                with self.subTest(locale=loc, ansicht=a):
                    self.assertGreaterEqual(int(w[a + ".bloecke"]), 3)
                    self.assertGreaterEqual(int(w[a + ".unten"]), 492, a)


if __name__ == "__main__":
    unittest.main()
