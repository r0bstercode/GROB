-- Rauchtest ohne WoW fuer tests/test_grob_luecken.py (Welle 4): Attrappen fuer Rahmen, Bauen und Zeichnen der neuen Reiter mit Testdaten.
local ordner, locale = arg[1], arg[2]
local texte = {}
local function Attrappe(name)
  local o = { _name = name, _shown = true, _skripte = {} }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then
      return function(self, s) self._text = s; table.insert(texte, tostring(s)) end
    elseif k == "GetText" then
      return function(self) return self._text end
    elseif k == "SetScript" then
      return function(self, w, f) self._skripte[w] = f end
    elseif k == "Show" then
      return function(self) self._shown = true end
    elseif k == "Hide" then
      return function(self) self._shown = false end
    elseif k == "IsVisible" then
      return function() return true end
    elseif k:match("^[a-z_]") then
      return nil
    elseif k:match("^Create") then
      return function() return Attrappe(k) end
    end
    return function() return nil end
  end })
end
CreateFrame = function() return Attrappe("Frame") end
GetLocale = function() return locale end
GameTooltip = Attrappe("Tooltip")
InCombatLockdown = function() return false end
local namen = { [13510] = "Flask of the Titans", [13446] = "Major Healing Potion", [8948] = "Dried King Bolete" }
C_Item = { GetItemNameByID = function(i) return namen[i] end, GetItemCount = function(i, bank) if i == 13446 then return bank and 9 or 7 end return 0 end }
time = os.time
date = os.date
local jetzt = os.time()
local RH = {}
RH.daten = {
  erzeugt = jetzt - 600,
  versorgung = { items = { { id = 13446, name = "Major Healing Potion", bestand = 5, orte = { { n = "Rob", t = 3, b = 2 } } } } },
  versVerbrauch = { n = 3, k = 1234567, kk = 1292371, runs = 5, letzt = jetzt - 86400,
    i = { { id = 13510, name = "Flask of the Titans", kat = 2, m = 1.7, l = 2, a = 3, b = 2, r = 1, rq = "m", u = "passt", v = 3 },
          { id = 13446, name = "Major Healing Potion", kat = 8, m = 4, l = 5, a = 3, b = 5, r = 1, rq = "m", u = "hoch", v = 6 },
          { id = 5634, name = "Free Action Potion", kat = 2.5, a = 3, b = 0, r = 0, rq = "k", u = "nie" } } },
  versBuffs = { n = 3, i = { { id = 13510, name = "Flask of the Titans", buff = "Flask of the Titans", d = 7200, ab = 3, nz = 5, nr = 5, raid = "haelt", tod = "bleibt" },
                             { id = 250068, name = "Savory Turtle Stew", buff = "Well Fed", d = 900, ab = 1, nz = 17, raid = "faellt", x = { 8948 } },
                             { id = 5634, name = "Free Action Potion", ab = 0 } } },
  handelnChancen = { g = 1, n = 4, z = jetzt - 3 * 3600, i = {
    { id = 249425, name = "Bauxite", a = "duenn", m = 105, g = 949, e = 67263, p = 42357, ob = 2, t = 0.1, z = jetzt - 3 * 3600 },
    { id = 13934, name = "Mightfish Steak", a = "breit", m = 65, g = 1521000, e = 84435, p = 24375, ob = 0, t = 3.4 } } },
  listenZiele = { { l = "L7", id = 13510, name = "Flask of the Titans", art = "v", s = 20, h = 20, k = 9120000, zk = 6000000, f = 10000000, kann = 1, zu = 3, vg = 1500000, vs = 480000, vt = 4 },
                  { l = "L8", id = 13446, name = "Major Healing Potion", art = "h", s = 10, h = 10, oa = 1, kann = 0 } },
  listenBestand = { [13446] = { g = 5, orte = { { n = "Rob", t = 3, b = 2 } } } },
  tooltip = { [13446] = { n = 25000 } },
}
local bereiche = {}
RH.GrobBereich = function(k, baue, zeichne) bereiche[k] = { baue, zeichne } end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Bei = function() end
RH.Spaeter = function() end
RH.GrobZeichne = function() end
RH.Name = function() return "Rob" end
RH.Realm = function() return "Realm" end
RH.ListenSicht = function()
  return { folge = { "L7", "L1" }, listen = { L7 = { id = "L7", art = "wagen", name = "Verkaufen 20x Flask" }, L1 = { id = "L1", art = "vorrat", name = "Raidvorrat" } },
           zeilen = { { liste = "L7", item = 13510, menge = 20 }, { liste = "L1", item = 13446, min = 10, ziel = 20 }, { liste = "L1", item = 13510, ziel = 4 } },
           gekauft = {} }
end
-- Die Geldregel aus Kern.lua (Block GELD ANFANG/ENDE, wie tests\geld_lua.py): echte RH.Geld/RH.Gold/RH.GoldGenau statt Attrappe
do
  local datei = assert(io.open(ordner .. "/Kern.lua", "rb"))
  local kern = datei:read("*a")
  datei:close()
  local block = assert(string.match(kern, "%-%- GELD ANFANG.-%-%- GELD ENDE"), "Kern.lua: Block GELD fehlt")
  assert(loadstring("local RH = ..." .. string.char(10) .. block))(RH)
end
RobsHandelDB = { bestand = {}, nr = 5 }
for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "GrobVersorgung.lua", "GrobHandeln.lua", "GrobListen.lua" }) do
  local chunk = assert(loadfile(ordner .. "/" .. f))
  chunk("RobsHandel", RH)
end
local eltern = Attrappe("Eltern")
local gebaut = {}
local function Lauf(bereich, reiter)
  local b = bereiche[bereich]
  gebaut[bereich] = gebaut[bereich] or b[1](eltern)
  texte = {}
  local ok = b[2](gebaut[bereich], reiter)
  print("== " .. bereich .. "/" .. reiter .. " -> " .. tostring(ok))
  for i = 1, math.min(#texte, 60) do
    if texte[i] ~= "" then print("  " .. texte[i]) end
  end
end
Lauf("versorgung", "verbrauch")
Lauf("versorgung", "buffs")
Lauf("versorgung", "vorrat")
Lauf("handeln", "chancen")
Lauf("handeln", "alle")
Lauf("listen", "ziel")
-- Tooltip der ersten Zielzeile
for _, z in ipairs(gebaut.listen.ziel.zeilen[1].tipp or {}) do print("  tipp: " .. z) end
Lauf("listen", "itemsuche")
local feld = gebaut.listen.suche.feld
feld._text = "flAsK"
feld._skripte.OnTextChanged(feld)
Lauf("listen", "itemsuche")
for _, z in ipairs(gebaut.listen.suche.zeilen[1].tipp or {}) do print("  tipp: " .. z) end
feld._text = "zz"
feld._skripte.OnTextChanged(feld)
Lauf("listen", "itemsuche")
-- ohne Abschnitte, Anker nicht bestanden
RH.daten = { erzeugt = jetzt, handelnChancen = { g = 0 } }
Lauf("versorgung", "verbrauch")
Lauf("versorgung", "buffs")
Lauf("handeln", "chancen")
Lauf("listen", "ziel")
RH.daten = nil
Lauf("handeln", "chancen")
Lauf("listen", "itemsuche")
