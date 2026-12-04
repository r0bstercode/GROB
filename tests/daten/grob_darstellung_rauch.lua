-- Rauchtest fuer tests\test_grob_darstellung.py: laedt GrobSprache, GrobBausteine, GrobMarkt, GrobVersorgung und GrobHandeln mit
-- Attrappen (kein Spiel) und schreibt "schluessel=wert"-Zeilen. Aufruf: lua5.1 grob_darstellung_rauch.lua <addon-ordner> <locale>
local ordner, locale = arg[1], arg[2]
local texte = {}
local function Attrappe()
  local o = { _shown = false }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then
      return function(self, s) self._text = s; table.insert(texte, tostring(s)) end
    elseif k == "GetText" then
      return function(self) return rawget(self, "_text") end
    elseif k == "Show" then
      return function(self) self._shown = true end
    elseif k == "Hide" then
      return function(self) self._shown = false end
    elseif k == "IsShown" or k == "IsVisible" then
      return function(self) return self._shown end
    elseif k == "SetScript" then
      return function(self, name, f) rawset(self, "_skript_" .. name, f) end
    elseif k == "SetWidth" then
      return function(self, b) self._breite = b end
    elseif k == "SetSize" then
      return function(self, b) self._breite = b end
    elseif k == "GetWidth" then
      return function(self) return rawget(self, "_breite") end
    elseif not string.match(k, "^%u") then
      return nil                               -- Felder (klein) gibt es nicht, nur Methoden (gross)
    elseif string.match(k, "^Create") then
      return function() return Attrappe() end
    end
    return function() return nil end
  end })
end
CreateFrame = function() return Attrappe() end
GetLocale = function() return locale end
GameTooltip = Attrappe()
InCombatLockdown = function() return false end
C_Item = { GetItemNameByID = function(i)
  if i == 13510 then return "Flask of the Titans" end
  if i == 13457 then return "Greater Fire Protection Potion" end
  return nil
end }
time = os.time
date = os.date
math.log10 = math.log10 or function(x) return math.log(x) / math.log(10) end

local RH = {}
local function Tag(n) return os.date("%Y-%m-%d", os.time() + n * 86400) end
-- Die Geldregel aus Kern.lua (Block GELD ANFANG/ENDE, wie tests\geld_lua.py): echte RH.Geld/RH.Gold/RH.GoldGenau statt Attrappe
do
  local datei = assert(io.open(ordner .. "/Kern.lua", "rb"))
  local kern = datei:read("*a")
  datei:close()
  local block = assert(string.match(kern, "%-%- GELD ANFANG.-%-%- GELD ENDE"), "Kern.lua: Block GELD fehlt")
  assert(loadstring("local RH = ..." .. string.char(10) .. block))(RH)
end
local function b36(n)
  local z, s = "0123456789abcdefghijklmnopqrstuvwxyz", ""
  if n == 0 then return "0" end
  while n > 0 do local r = n % 36; s = string.sub(z, r + 1, r + 1) .. s; n = math.floor(n / 36) end
  return s
end
local reihe = {}
for i = 1, 13 do reihe[i] = (i == 5) and "" or b36(200000 + i * 1000) end
reihe[14] = b36(354000)
RH.daten = {
  erzeugt = os.time() - 600,
  marktSuche = { ab = Tag(-13), bis = Tag(0), stand = os.time() - 1200, items = {
    [13510] = { r = table.concat(reihe, ","), rn = 2, p = 353533, n = 220000, g = 61, l = "teuer", a = 130, k = "liste", name = "Flask of the Titans" },
    [13457] = { r = string.rep(",", 13) .. b36(17000), p = 17000, k = "liste" },
    [999] = { p = 500, k = "beob" },
  } },
  kaufliste = { stand = os.time() - 600, summe = 1060599, teil = true, zeilen = {
    { item = 13510, name = "Flask of the Titans", q = 1, bedarf = 2, limit = 353533, preis = 353533, unter = 3, kosten = 1060599,
      stufen = { { p = 353533, m = 3 }, { p = 353534, m = 1 }, { p = 353535, m = 1 }, { p = 353536, m = 2 }, { p = 353537, m = 15 }, { p = 354437, m = 13 } },
      bq = "markt", bz = os.time() - 6 * 3600, teile = { { art = "vorrat", l = 7, n = "Vorrat: Raid", offen = 2, limit = 353533, ok = true } } },
    { item = 13457, name = "Greater Fire Protection Potion", bedarf = 10, limit = 17000 },
  }, warten = {} },
  versorgung = { profil = "Raid", kostenMindest = 70000, kostenZiel = 1400000, items = {
    { id = 13510, name = "Flask of the Titans", platz = "Flask", bestand = 2, min = 4, ziel = 8, max = 16, fehlt = 6, kosten = 2121000,
      zustand = "unter_mindest", aktion = "kaufen" },
    { id = 13457, name = "Greater Fire Protection Potion", platz = "Schutz", bestand = 12, min = 10, ziel = 20, max = 30, fehlt = 8,
      zustand = "unter_ziel", aktion = "kaufen" },
  } },
  einkauf = { { id = 13510, name = "Flask of the Titans", menge = 6, grenze = 353533, kosten = 2121000 } },
  einkaufSumme = 2121000,
  auftraege = {
    { a = "kaufen", item = 13510, name = "Flask of the Titans", menge = 2, grenze = 353533, einsatz = 707066 },
    { a = "einstellen", item = 4500, name = "Traveler's Backpack", menge = 3, grenze = 90000, einsatz = 150000, pot = 60000 },
  },
  handelnChancen = { g = 1, n = 1, z = os.time() - 600, i = {
    { id = 2772, name = "Iron Ore", a = "breit", m = 40, g = 900, e = 30000, p = -5000, ob = 1 },
  } },
}
local bereiche = {}
RH.GrobBereich = function(k, baue, zeichne) bereiche[k] = { baue, zeichne } end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Spaeter = function() end
RH.GrobZeichne = function() end
RH.Bei = function() end
local gesprungen = {}
RH.Grob = { Springe = function(b, r, z) table.insert(gesprungen, b .. "/" .. tostring(r) .. "/" .. tostring(z and (z.art or z.item))) end }
for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "GrobMarkt.lua", "GrobVersorgung.lua", "GrobHandeln.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local GB = RH.GB

local function aus(k, v) print(k .. "=" .. tostring(v)) end

-- Verlauf: Balken mit Luecke, Teiltag und Limit; ein Punkt; leer
local v = GB.BaueVerlauf(Attrappe(), 316, 56, 14)
local werte = {}
for i = 1, 14 do werte[i] = 200000 + i * 1000 end
werte[5] = false
texte = {}
aus("verlauf.balken.art", GB.ZeichneVerlauf(v, { werte = werte, stunden = { [14] = 2 }, n = 14, ab = Tag(-13), heute = true, limit = 353533 }))
aus("verlauf.balken.text", table.concat(texte, " | "))
aus("verlauf.balken.luecke5", tostring(v.spalten[5].luecke._shown) .. "/" .. tostring(v.spalten[5].balken._shown))
aus("verlauf.balken.tipp5", v.spalten[5].tipp)
aus("verlauf.balken.tipp14", v.spalten[14].tipp)
local einer = {}
for i = 1, 14 do einer[i] = false end
einer[14] = 354000
texte = {}
aus("verlauf.punkt.art", GB.ZeichneVerlauf(v, { werte = einer, stunden = { [14] = 2 }, n = 14, ab = Tag(-13), heute = true }))
aus("verlauf.punkt.satz", rawget(v.satz, "_text"))
aus("verlauf.punkt.balken", tostring(v.spalten[14]._shown))
aus("verlauf.leer.art", GB.ZeichneVerlauf(v, { werte = {}, n = 14, ab = Tag(-13), heute = true }))
aus("verlauf.leer.satz", rawget(v.satz, "_text"))
aus("verlauf.ausser.art", GB.ZeichneVerlauf(v, { werte = werte, n = 14, ab = Tag(-13), limit = 5000000 }))
aus("verlauf.ausser.limit", rawget(v.limitText, "_text"))

-- Vorratsbalken und drei Betraege
local b = GB.BaueBestandBalken(Attrappe(), 120, false)
aus("balken.text", GB.FuelleBestandBalken(b, { da = 6, unterwegs = 2, min = 4, ziel = 10, max = 16 }))
aus("balken.ohne_min", GB.BestandText({ da = 6, unterwegs = 2, ziel = 10 }))
local e, r, g = GB.DreiBetraegeTexte(707100, 641000, -66100)
aus("drei.verlust", e .. " | " .. r .. " | " .. g)
e, r, g = GB.DreiBetraegeTexte(nil, nil, 60000)
aus("drei.unbekannt", e .. " | " .. r .. " | " .. g)
aus("status.ok", GB.Status("ok"))
aus("status.alt", GB.Status("alt", "vor 6 Std."))
aus("aktionen", GB.Aktion("im_ah_suchen") .. "|" .. GB.Aktion("preisverlauf") .. "|" .. GB.Aktion("limit_aendern") .. "|" .. GB.Aktion("liste_scannen"))
aus("achse", GB.Achse(354000) .. "|" .. GB.Achse(12100) .. "|" .. GB.Achse(5200))

-- Marktprofil nach einem Sprung (RH.Grob.Springe("markt", "suche", { item = 13510 }))
local m = bereiche.markt
local p = m[1](Attrappe())
texte = {}
aus("markt.profil.ok", m[2](p, "suche", { item = 13510 }))
aus("markt.profil.sichtbar", tostring(p.profil._shown) .. "/" .. tostring(p.liste._shown))
aus("markt.profil.text", table.concat(texte, " | "))
texte = {}
m[2](p, "suche", { item = 13457 })
aus("markt.punkt.text", table.concat(texte, " | "))
texte = {}
m[2](p, "suche", { item = 999 })
aus("markt.leer.text", table.concat(texte, " | "))
-- Zurueck zur Liste (kein RH.Grob.Zurueck): Liste sichtbar
p.profil.zurueck._skript_OnClick(p.profil.zurueck)
texte = {}
m[2](p, "suche")
aus("markt.liste.sichtbar", tostring(p.profil._shown) .. "/" .. tostring(p.liste._shown))

-- Versorgung: Vorrat mit Balken, Einkauf als Verweis auf die Kaufliste
local vs = bereiche.versorgung
local pv = vs[1](Attrappe())
texte = {}
aus("vorrat.ok", vs[2](pv, "vorrat"))
aus("vorrat.text", table.concat(texte, " | "))
texte = {}
vs[2](pv, "einkauf")
aus("einkauf.text", table.concat(texte, " | "))
aus("einkauf.knopf", tostring(pv.zurKaufliste._shown))
pv.zurKaufliste._skript_OnClick(pv.zurKaufliste)

-- Handeln: Kaufen als Verweis (Kacheln und Knopf), Verkaufen und Chancen mit eigenen Geldspalten (S2d)
local h = bereiche.handeln
local ph = h[1](Attrappe())
texte = {}
h[2](ph, "kaufen")
aus("kaufen.text", table.concat(texte, " | "))
ph.kaufen.karte.knopf._skript_OnClick(ph.kaufen.karte.knopf)   -- S2d: Knopf in der Karte "Kaufliste"
texte = {}
h[2](ph, "verkaufen")
aus("verkaufen.text", table.concat(texte, " | "))
texte = {}
h[2](ph, "chancen")
aus("chancen.text", table.concat(texte, " | "))
aus("gesprungen", table.concat(gesprungen, ","))
