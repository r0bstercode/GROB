"""S2d (doku\\Gestaltung-Regeln.md Abschnitt 8): die GROB-Bereiche Markt (Suche und Itemseite), Kalender (Woche, Termine, Ziele) und
Aktivitaeten (Runden, Farm-Radar) in der ganzen Flaeche 760 x 500 (RH.Grob.Flaeche).

Lua-5.1-Rauchtest mit Attrappen, die Lage und Groesse merken (wie tests\\test_grob_uebersicht.py): jede Ansicht in Deutsch und Englisch
mit 6,5 px je Zeichen (der Client ist englisch). Geprueft: Karten, Kacheln und Filter liegen in 760 x 500 und ueberlappen nicht,
Tabellen sind nicht zu eng und ihre Spaltenkoepfe passen, Kacheln kuerzen nicht, Filterleisten passen in die Breite, Zeichnen baut keine
neuen Rahmen, im Kampf wird nichts gezeichnet, ohne Daten kommt kein Fehler.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_grob_fenster import QUELLE
from tests.test_grob_kalender import LUA

BREITE, HOEHE = 760, 500
ZEICHEN = 6.5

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
local function Tag(n) return os.date("%Y-%m-%d", JETZT + n * 86400) end
local function b36(n)
  local z, s = "0123456789abcdefghijklmnopqrstuvwxyz", ""
  if n == 0 then return "0" end
  while n > 0 do local r = n % 36; s = string.sub(z, r + 1, r + 1) .. s; n = math.floor(n / 36) end
  return s
end
local reihe = {}
for i = 1, 14 do reihe[i] = (i == 5) and "" or b36(200000 + i * 1000) end
-- neu: mit den freiwilligen Feldern vom 03.12.2026 (doku\Spielfenster-Exportfelder-2026-12-03.md): marktSuche b/c, runden re/c,
-- rundenZonen, kalTermine bis 30 (ab dem 13. ohne kz)
local KLASSEN = { 0, 7, 5, 4, 9, 2, 15 }
local CHARS = { "Tom Eiche", "Lager Dienst", "Bankfrau mit langem Namen", "Twink" }
local function Daten(neu)
  local items = {
    [13510] = { r = table.concat(reihe, ","), rn = 2, p = 353533, n = 220000, g = 61, l = "teuer", a = 130, v = 12.4, k = "liste", name = "Flask of the Titans" },
  }
  for i = 1, 40 do
    items[20000 + i] = { p = 1000 * i, n = 900 * i, g = (i % 7) * 10 - 30, l = ({ "guenstig", "normal", "teuer" })[i % 3 + 1], a = i * 3, v = i,
                         k = ({ "liste", "beob", "lager", "auftrag" })[i % 4 + 1], name = "Greater Fire Protection Potion of the Long Name " .. i }
    if neu then
      items[20000 + i].c = KLASSEN[i % #KLASSEN + 1]
      if i % 3 == 0 then items[20000 + i].b = i * 5 end
    end
  end
  if neu then items[13510].b, items[13510].c = 4, 0 end
  local runden, radar = {}, {}
  for i = 1, 30 do
    table.insert(runden, { art = ({ "angeln", "bergbau", "dungeon" })[i % 3 + 1], zone = "Eastern Plaguelands and somewhere far away " .. i,
                           beginn = JETZT - i * 7200, dauer = 3000 + i * 60, wert = 100000 + i * 777, muenzen = 5000, jeStunde = 120000 + i * 999 })
    if neu then
      runden[i].c = CHARS[i % #CHARS + 1]
      if i % 2 == 0 then runden[i].re = 25536 + i end
    end
  end
  local zonen = nil
  if neu then
    zonen = { n = 20, z = {} }
    for i = 1, 10 do
      table.insert(zonen.z, { a = ({ "angeln", "bergbau", "dungeon" })[i % 3 + 1], z = "Orgrimmar and the long road to " .. i, n = 30 - i, g = 20 - i,
                              s = 3600 * i, m = 5000 * i, w = 90000 * i, h = (i < 9) and (1066498 - i * 1000) or nil, b = (i <= 3) and 1 or nil })
    end
  end
  for i = 1, 30 do
    table.insert(radar, { art = ({ "angeln", "bergbau", "dungeon" })[i % 3 + 1], zone = "Winterspring " .. i, runden = i, alle = i + 2, stunden = i * 0.7,
                          heute = 150000 + i, damals = 140000 + i, absetzbar = 90000, eigen = 40000, muenzen = 2000,
                          urteil = ({ "am_meisten", "weniger", "kein_vergleich", "zu_wenig" })[i % 4 + 1], gedeckelt = (i % 5 == 0) or nil })
  end
  return {
    erzeugt = JETZT - 600, einkaufFrist = Tag(5),
    marktSuche = { ab = Tag(-13), bis = Tag(0), stand = JETZT - 1200, items = items },
    kaufliste = { stand = JETZT - 600, zeilen = {
      { item = 13510, name = "Flask of the Titans", q = 1, bedarf = 2, limit = 353533, preis = 353533,
        stufen = { { p = 353533, m = 3 }, { p = 353534, m = 1 }, { p = 353535, m = 1 }, { p = 353536, m = 2 }, { p = 353537, m = 15 },
                   { p = 354437, m = 13 }, { p = 364437, m = 13 } },
        bq = "markt", bz = JETZT - 6 * 3600, teile = { { art = "vorrat", l = 7, n = "Vorrat: Raid", offen = 2, limit = 353533, ok = true } } } }, warten = {} },
    versorgung = { items = { { id = 13510, bestand = 2, min = 4, ziel = 8, max = 16 } } },
    auftraege = { { a = "kaufen", item = 13510, name = "Flask of the Titans", menge = 2, grenze = 353533, einsatz = 707066, zweck = "Raid", grund = "Vorrat fehlt",
                    beleg = "gemessen" },
                  { a = "einstellen", item = 13510, menge = 3, grenze = 390000, pot = 60000, einsatz = 150000 } },
    listenBestand = { [13510] = { g = 7, orte = { { n = "Rob", t = 2, b = 3 }, { n = "Bank-Twink", t = 0, b = 2 } } } },
    tooltip = { [13510] = { n = 220000, e = 300000, nb = 330000, zeit = { { von = 20, pz = -8 }, { von = 4, pz = 6 } } } },
    handelnChancen = { g = 1, i = {} },
    kalWoche = {
      { t = Tag(0), e = { { h = "tz", k = "fenster", i = 13510, p = -8, w = 2, v = 20, b = "Versorgung" } }, m = 4 },
      { t = Tag(2), e = { { h = "kal", k = "vermutet", n = "Erster wöchentlicher Raid-Reset nach der Öffnung mit sehr langem Titel", ea = "Reset", b = "Lager" },
                          { h = "wt", k = "fenster", i = 999, p = 30, w = 3 } }, mf = 2 },
      { t = Tag(5), e = { { h = "vers", k = "aktion", po = 16, g = 4, ko = 1650985, b = "Versorgung" } } },
    },
    rundenZonen = zonen,
    kalTermine = { alle = 40, z = (function()
      local z = { { h = "kal", k = "bestaetigt", n = "Raidöffnung", d = Tag(-2), e = Tag(1), u = "20:00", ea = "Raidöffnung", b = "Lager", kz = "läuft schon" } }
      for i = 1, (neu and 29 or 11) do table.insert(z, { h = "kal", k = (i % 2 == 0) and "bestaetigt" or "vermutet", n = "Termin mit langem Namen " .. i, d = Tag(i), ea = "Reset", b = "Versorgung" }) end
      return z
    end)() },
    kalZiele = { alle = 3, fh = 2, z = {
      { n = "Gold für den Raid und noch viel mehr", a = "gold", s = 5000000, ist = 2828300, f = 2171700, bis = Tag(3), no = "Notiz" },
      { n = "Flasks", a = "item", s = 20, ist = 20, f = 0, i = 13510 },
      { n = "Ruf", a = "ruf", s = 21000 },
    } },
    runden = runden,
    rundenSchnitt = { angeln = { jeStunde = 150000, runden = 12 }, bergbau = { jeStunde = 90000, runden = 3 }, dungeon = { jeStunde = 300000, runden = 20 } },
    farmRadar = radar,
    deineStunde = { wert = 198100, runden = 18, stunden = 21.5, min = 5,
                    jeArt = { angeln = { wert = 150000, runden = 12 }, bergbau = { runden = 3 }, dungeon = { wert = 300000, runden = 20 } } },
  }
end
RH.daten = Daten(true)

local bereiche = {}
RH.GrobBereich = function(k, baue, zeichne) bereiche[k] = { baue, zeichne } end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Spaeter = function() end
RH.GrobZeichne = function() end
RH.Bei = function() end
RH.Grob = { Flaeche = function() return 760, 500 end, Springe = function() end, Zurueck = function() end }
RH.ListenSicht = function() return { folge = { "L1" }, listen = { L1 = { name = "Raid Mittwoch", frist = Tag(1) } } } end
RH.runde = { art = "angeln", beginn = JETZT - 1800, wurf = 12, items = { [13510] = 3, [2589] = 20 }, kupfer = 500 }
RH.zaehler = { wurf = 12 }
RH.RundeLaeuft = function() return true end
RH.RundeDauer = function() return 1800 end
RH.RundeWert = function() return 120000, 0 end
RH.RundeZone = function() return "Winterspring", "Felwood", 30 end

for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local GB = RH.GB
-- Bausteine mitschreiben: Karten, Tabellen, Kachelreihen, Filterleisten
local karten, tabellen, reihen, filter = {}, {}, {}, {}
do
  local BK, BT, BR, BF, FF = GB.BaueKarte, GB.BaueTabelle, GB.BaueKachelReihe, GB.BaueFilterLeiste, GB.FuelleFilterLeiste
  GB.BaueKarte = function(...) local k = BK(...); table.insert(karten, k); return k end
  GB.BaueTabelle = function(...) local t = BT(...); table.insert(tabellen, t); return t end
  GB.BaueKachelReihe = function(...) local r = BR(...); table.insert(reihen, r); return r end
  GB.BaueFilterLeiste = function(...) local f = BF(...); table.insert(filter, f); return f end
  GB.FuelleFilterLeiste = function(f, w) local b = FF(f, w); f._breiteGefuellt = b; return b end
end
for _, f in ipairs({ "GrobMarkt.lua", "GrobKalender.lua", "GrobAktivitaeten.lua" }) do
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
  local koepfe = {}
  for _, t in ipairs(tabellen) do
    if Sichtbar(t) then
      for _, s in ipairs(t.spalten) do table.insert(koepfe, s.titel) end
    end
  end
  Aus(name .. ".koepfe", table.concat(koepfe, " | "))
  local titel = {}
  for _, k in ipairs(karten) do
    if Sichtbar(k) and k.titel then table.insert(titel, tostring(k.titel._text)) end
  end
  Aus(name .. ".karten", table.concat(titel, " | "))
  Aus(name .. ".bloecke", #bloecke)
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

for _, x in ipairs({ { "kalender", "woche" }, { "kalender", "termine" }, { "kalender", "ziele" }, { "aktivitaeten", "runden" },
                     { "aktivitaeten", "farm_radar" } }) do
  karten, tabellen, reihen, filter = {}, {}, {}, {}
  local p = Lauf(x[1], x[2], nil, x[1] .. "." .. x[2])
  if x[2] == "runden" then
    local r = p.runden
    p:Show()
    bereiche.aktivitaeten[2](p, "runden")
    local c = {}
    for _, k in ipairs(r.charKnoepfe) do if k._shown then table.insert(c, tostring(k.text._text)) end end
    Aus("akt.char", table.concat(c, "/") .. "@" .. tostring(r.charEnde))
    local spalten = {}
    for _, sp in ipairs(r.liste.spalten) do if not sp.aus then table.insert(spalten, sp.titel) end end
    Aus("akt.spalten", table.concat(spalten, "/"))
    local z = 0
    for _, zz in ipairs(r.zonen.zeilen) do if zz._shown then z = z + 1 end end
    Aus("akt.zonen", z .. ":" .. tostring(r.zonenKarte.verweis._text))
    -- Filter Charakter: Klick auf den zweiten Knopf zeigt nur dessen Runden
    r.charKnoepfe[2]._scripts.OnClick(r.charKnoepfe[2])
    bereiche.aktivitaeten[2](p, "runden")
    local n = 0
    for _, zz in ipairs(r.liste.daten) do n = n + 1 end
    Aus("akt.char_gefiltert", n .. ":" .. tostring(r.charKnoepfe[2].text._text))
    r.charKnoepfe[1]._scripts.OnClick(r.charKnoepfe[1])
    p:Hide()
  end
end
karten, tabellen, reihen, filter = {}, {}, {}, {}
local mp = Lauf("markt", "suche", nil, "markt.liste")
Aus("markt.kategorie", tostring(mp.kategorie._shown))
karten, tabellen, reihen, filter = {}, {}, {}, {}
Lauf("markt", "suche", { item = 13510 }, "markt.item")
-- zurueck in die Liste (Suche "Flask"): die zuletzt gewaehlte Zeile ist hervorgehoben
karten, tabellen, reihen, filter = {}, {}, {}, {}
local ml = Lauf("markt", "suche", { item = 0, suche = "Flask" }, "markt.wahl")
ml:Show()
bereiche.markt[2](ml, "suche")
local hell = {}
for _, z in ipairs(ml.zeilen) do if z._shown and z.markiert._shown then table.insert(hell, tostring(z.item)) end end
Aus("markt.hervor", table.concat(hell, ","))
ml.feld:SetText("")
ml.feld._scripts.OnTextChanged = nil
ml:Hide()
-- alter Stand (ohne die neuen Felder): wie vorher, ohne Kategorie und ohne Charakter
RH.daten = Daten(false)
for _, x in ipairs({ { "kalender", "woche" }, { "aktivitaeten", "runden" }, { "markt", "suche" } }) do
  karten, tabellen, reihen, filter = {}, {}, {}, {}
  local p = Lauf(x[1], x[2], { item = 0, suche = "" }, "alt." .. x[1] .. "." .. x[2])
  if x[1] == "markt" then Aus("alt.markt.kategorie", tostring(p.kategorie._shown)) end
  if x[1] == "aktivitaeten" then
    local c = 0
    for _, k in ipairs(p.runden.charKnoepfe) do if k._shown then c = c + 1 end end
    Aus("alt.akt.char", c)
  end
end
-- ohne Daten: kein Fehler, alle Ansichten melden fertig
RH.daten = { erzeugt = 0 }
RH.runde = nil
for _, x in ipairs({ { "kalender", "woche" }, { "kalender", "termine" }, { "kalender", "ziele" }, { "aktivitaeten", "runden" },
                     { "aktivitaeten", "farm_radar" } }) do
  karten, tabellen, reihen, filter = {}, {}, {}, {}
  Lauf(x[1], x[2], nil, "leer." .. x[1] .. "." .. x[2])
end
karten, tabellen, reihen, filter = {}, {}, {}, {}
Lauf("markt", "suche", { item = 0 }, "leer.markt.liste")             -- Sprung ohne Item: zurueck zur Liste
karten, tabellen, reihen, filter = {}, {}, {}, {}
Lauf("markt", "suche", { item = 4242 }, "leer.markt.item")
"""

ANSICHTEN = ("kalender.woche", "kalender.termine", "kalender.ziele", "aktivitaeten.runden", "aktivitaeten.farm_radar", "markt.liste", "markt.item")
ALT = ("alt.kalender.woche", "alt.aktivitaeten.runden", "alt.markt.suche", "markt.wahl")


def lauf(locale):
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "mka.lua"
        skript.write_text(HARNESS, encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale], capture_output=True, text=True, timeout=60, encoding="utf8")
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
            for a in ANSICHTEN + tuple("leer." + a for a in ANSICHTEN) + ALT:
                with self.subTest(locale=loc, ansicht=a):
                    self.assertEqual(w[a + ".fehler"], "")
            for a in ANSICHTEN:
                with self.subTest(locale=loc, ansicht=a):
                    self.assertGreaterEqual(int(w[a + ".bloecke"]), 1)

    def test_zeichnen_baut_nichts_und_kampf(self):
        for loc, w in self.w.items():
            for a in ANSICHTEN + tuple("leer." + a for a in ANSICHTEN):
                with self.subTest(locale=loc, ansicht=a):
                    self.assertEqual(w[a + ".neu"], "0")
                    self.assertEqual(w[a + ".kampf"], "0")

    def test_ohne_daten(self):
        for loc, w in self.w.items():
            for a in ANSICHTEN:
                with self.subTest(locale=loc, ansicht=a):
                    self.assertEqual(w["leer." + a + ".ok"], "true")

    def test_woerter_wie_die_seite(self):
        de, en = self.w["deDE"], self.w["enUS"]
        # Markt: "Markt" statt "Normalpreis", "Angebot" statt "Preisstufen", "Menge" statt "Stück"
        item = de["markt.item.text"] + de["markt.item.karten"]
        self.assertIn("Menge", de["markt.item.koepfe"])
        for alt in ("Stück", "Wann", "Beginn", "Gold", "Normalpreis", "Preisstufen"):
            for a in ANSICHTEN:
                self.assertNotIn(alt, de[a + ".koepfe"].split(" | "), (a, alt))
        self.assertNotIn("Termin", de["kalender.termine.koepfe"].split(" | "))        # Termine: Titel; "Danach" heisst wie die Seite "Termin"
        for teil in ("Markt", "Angebot", "Preisverlauf · 14 Tage", "Empfehlungen", "Dein Bestand", "Einstand", "Versorgung",
                     "Preislage", "Tageszeit", "7 auf allen Charakteren", "Rob 2 + 3 Bank"):
            self.assertIn(teil, item, teil)
        for alt in ("Normalpreis", "Preisstufen"):
            self.assertNotIn(alt, item, alt)
        liste = de["markt.liste.text"] + de["markt.liste.karten"] + de["markt.liste.koepfe"]
        for teil in ("Betreffen dich", "Angeboten", "Günstig", "Teuer", "In deinem Lager", "Was dich betrifft", "Umsatz", "eigener Bestand", "betrifft dich"):
            self.assertIn(teil, liste, teil)
        # Kalender: "Uhrzeit/Titel" statt "Wann/Termin", "Datum" statt "Beginn"
        termine = de["kalender.termine.text"] + de["kalender.termine.koepfe"]
        for teil in ("Datum", "Uhrzeit", "Titel", "Sicherheit", "läuft"):
            self.assertIn(teil, termine, teil)
        self.assertEqual(de["kalender.woche.karten"], "Diese Woche | Danach")
        self.assertEqual(de["kalender.termine.karten"], "Alle Termine")
        # Aktivitaeten: "Datum" statt "Beginn", "Ertrag" statt "Gold"
        runden = de["aktivitaeten.runden.text"] + de["aktivitaeten.runden.koepfe"] + de["aktivitaeten.runden.karten"]
        for teil in ("Datum", "Ertrag", "Gold je Stunde", "Je Tätigkeit"):
            self.assertIn(teil, runden, teil)
        self.assertNotIn("Beginn", runden)
        self.assertIn("also Felwood 30%", en["aktivitaeten.runden.text"])        # RH.RundeZone in der laufenden Runde
        self.assertIn("Eigenbedarf", de["aktivitaeten.farm_radar.koepfe"])
        for a in ANSICHTEN:
            self.assertNotIn("RobsHandel", de[a + ".text"] + en[a + ".text"])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class NeueFelder(unittest.TestCase):
    """Exportfelder vom 03.12.2026 (doku/Spielfenster-Exportfelder-2026-12-03.md), alle freiwillig."""

    @classmethod
    def setUpClass(cls):
        cls.w = {"enUS": lauf("enUS"), "deDE": lauf("deDE")}

    def test_markt_bestand_kategorie_und_wahl(self):
        de, en = self.w["deDE"], self.w["enUS"]
        self.assertEqual(de["markt.kategorie"], "true")
        self.assertEqual(de["alt.markt.kategorie"], "false")                     # ohne c keine Leiste
        for teil in ("Verbrauch", "Handwerk", "Reagenz", "Rezept", "andere", "| 195 |"):              # Kategorie; eigener Bestand aus b
            self.assertIn(teil, de["markt.liste.text"], teil)
        self.assertEqual(de["markt.hervor"], "13510")
        self.assertEqual(en["markt.hervor"], "13510")

    def test_aktivitaeten_realisiert_charakter_zonen(self):
        for loc, w in self.w.items():
            with self.subTest(locale=loc):
                self.assertIn("realis", w["akt.spalten"])
                namen, ende = w["akt.char"].split("@")
                self.assertEqual(len(namen.split("/")), 4)                      # alle + drei Charaktere
                self.assertLessEqual(float(ende), 760)
                self.assertTrue(w["akt.zonen"].startswith("5:"), w["akt.zonen"])  # 5 Zeilen je Seite
                self.assertIn("10", w["akt.zonen"])                              # "10 von 20"
                n, name = w["akt.char_gefiltert"].split(":", 1)
                self.assertEqual(int(n), 8)                                      # 30 Runden, 4 Charaktere reihum
                self.assertEqual(w["alt.akt.char"], "0")
        self.assertIn("Realisiert", self.w["deDE"]["aktivitaeten.runden.text"])
        self.assertIn("Je Zone", self.w["deDE"]["aktivitaeten.runden.karten"])
