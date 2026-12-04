r"""Journal.lua mit lua5.1 (sonst uebersprungen): Benutzungen und Urheber von Buffs, mit Attrappen statt des Clients.

Benutzung: Essen loest neben dem eigenen Zauber den allgemeinen Zauber "Food" aus, den anderes Essen in den Taschen traegt
(Dezember 2026 im Spiel gesehen: Savory Turtle Stew schrieb zusaetzlich eine Benutzung von Dried King Bolete). Geschrieben wird
nur das Item, das tatsaechlich benutzt wurde: per Haken an Tasche oder Leiste, sonst das eine Item, dessen Zahl sank.
Buffs: eigen = 1 (vom Charakter oder Begleiter), 0 (von anderen), fehlt (unbekannt oder geheim).
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_listen_edit import LUA

QUELLE = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel"

SKRIPT = r'''
local ordner = arg[1]
local function Pruefe(bed, was) if not bed then error("FEHLER: " .. tostring(was), 2) end end
local function Gleich(a, b, was) if a ~= b then error("FEHLER: " .. tostring(was) .. ": " .. tostring(a) .. " ~= " .. tostring(b), 2) end end

local uhr = 1000
GetTime = function() return uhr end
time = function() return 1796000000 + math.floor(uhr) end
UnitName = function() return "Rob" end
local geheim = {}
issecretvalue = function(v) return geheim[v] == true end

-- Taschen: [Item] = Stueck; Zauber je Item
local stueck = { [250068] = 10, [8948] = 1, [8932] = 2, [3826] = 5, [12404] = 3 }
local zauber = { [250068] = 1248398, [8948] = 1131, [8932] = 1131, [3826] = 3223, [12404] = 16138 }
local plaetze = { 250068, 8948, 8932, 3826, 12404 }
C_Container = {
  GetContainerNumSlots = function(t) if t == 0 then return #plaetze end return 0 end,
  GetContainerItemID = function(t, p) if t == 0 then return plaetze[p] end end,
  UseContainerItem = function() end,
}
C_Item = {
  GetItemInfoInstant = function(id) return id, nil, nil, nil, nil, 0 end,
  GetItemSpell = function(id) if zauber[id] then return "Zauber " .. zauber[id], zauber[id] end end,
  GetItemCount = function(id) return stueck[id] or 0 end,
}
C_Spell = { GetSpellName = function(id) return "Zauber " .. id end }
local leiste = { [1] = { "item", 8948 }, [2] = { "macro", 7 }, [3] = { "item", 12404 } }
local haendler = false
MerchantFrame = { IsShown = function() return haendler end }
GetActionInfo = function(f) local a = leiste[f] if a then return a[1], a[2] end end
UseAction = function() end
local haken = {}
hooksecurefunc = function(a, b, c)
  if type(a) == "string" then
    local alt = _G[a]; table.insert(haken, a)
    _G[a] = function(...) local r = alt(...); b(...); return r end
  else
    local alt = a[b]; table.insert(haken, b)
    a[b] = function(...) local r = alt(...); c(...); return r end
  end
end

-- Auren
local auren = {}
C_UnitAuras = { GetAuraDataByIndex = function(_, i) return auren[i] end }
local GEHEIM = {}
geheim[GEHEIM] = true
UnitIsUnit = function(a, b)
  if a == "raid3" then return GEHEIM end            -- der Charakter selbst, aber die Antwort ist geheim
  if a == "raid4" then return b == "player" end     -- der Charakter selbst, lesbar
  return a == b
end
UnitHealthMax = function() return 5000 end

local RH = { ereignisse = {}, zeitgeber = {} }
function RH.Bei(e, f) RH.ereignisse[e] = RH.ereignisse[e] or {}; table.insert(RH.ereignisse[e], f) end
function RH.Spaeter(s, f) table.insert(RH.zeitgeber, { um = uhr + s, f = f }) end
function RH.Fehler(was, text) error("Fehler " .. tostring(was) .. ": " .. tostring(text)) end
function RH.Sicher(was, f, ...) local ok, e = pcall(f, ...) if not ok then RH.Fehler(was, e) end end
function RH.Name() return "Tom Eiche" end
local function Feuer(e, ...) for _, f in ipairs(RH.ereignisse[e] or {}) do f(...) end end
local function Warte(s)
  local ende = uhr + s
  while true do
    local naechster
    for i, z in ipairs(RH.zeitgeber) do if z.um <= ende and (not naechster or z.um < RH.zeitgeber[naechster].um) then naechster = i end end
    if not naechster then break end
    local z = table.remove(RH.zeitgeber, naechster)
    uhr = math.max(uhr, z.um)
    z.f()
  end
  uhr = ende
end

RobsHandelDB = { nr = 0, journal = {} }
assert(loadfile(ordner .. "/Journal.lua"))("RobsHandel", RH)
Feuer("ADDON_LOADED", "RobsHandel")
Feuer("PLAYER_LOGIN")
Gleich(#haken, 2, "Haken an Tasche und Leiste")
Feuer("BAG_UPDATE_DELAYED")

local function Nutz()
  local aus = {}
  for _, e in ipairs(RobsHandelDB.journal) do if e.e == "nutz" then table.insert(aus, e) end end
  RobsHandelDB.journal = {}
  return aus
end
local function Iss(item, zauberliste, vorBag)
  stueck[item] = stueck[item] - 1
  if vorBag then Feuer("BAG_UPDATE_DELAYED"); Warte(0.2) end
  for _, z in ipairs(zauberliste) do Feuer("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", z) end
  if not vorBag then Warte(0.3); Feuer("BAG_UPDATE_DELAYED") end
  Warte(7)
end

-- 1. Eintopf per Makro: eigener Zauber und "Food". Nur der Eintopf, ohne Haken ueber die Zahl.
Iss(250068, { 1248398, 1131 })
local n = Nutz()
Gleich(#n, 1, "eine Benutzung beim Eintopf")
Gleich(n[1].l, 250068, "Eintopf"); Gleich(n[1].beleg, "z", "Beleg Zahl"); Gleich(n[1].t, 9, "Stueck danach"); Gleich(n[1].mehr, nil, "nicht mehrdeutig")

-- 2. Pilz von der Leiste: Haken nennt das Item, obwohl zwei Items "Food" tragen
UseAction(1)
Iss(8948, { 1131 })
n = Nutz()
Gleich(#n, 1, "eine Benutzung beim Pilz"); Gleich(n[1].l, 8948, "Pilz"); Gleich(n[1].beleg, "h", "Beleg Haken")

-- 3. Kaese per Makro (Leiste meldet ein Makro, kein Item): die Zahl entscheidet zwischen zwei Items mit "Food"
UseAction(2)
Iss(8932, { 1131 })
n = Nutz()
Gleich(#n, 1, "eine Benutzung beim Kaese"); Gleich(n[1].l, 8932, "Kaese"); Gleich(n[1].beleg, "z", "Beleg Zahl")

-- 4. Die Taschen melden sich vor dem Zauber
Iss(250068, { 1248398, 1131 }, true)
n = Nutz()
Gleich(#n, 1, "Taschen vorher"); Gleich(n[1].l, 250068, "Eintopf, Taschen vorher")

-- 5. Die Taschen melden sich erst nach einer Sekunde: zweiter Blick
stueck[3826] = stueck[3826] - 1
Feuer("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", 3223)
uhr = uhr + 1.2; Feuer("BAG_UPDATE_DELAYED")
Warte(7)
n = Nutz()
Gleich(#n, 1, "spaete Taschen"); Gleich(n[1].l, 3826, "Elixier")

-- 6. Aus der Tasche geklickt: Haken an der Tasche
C_Container.UseContainerItem(0, 3)
Iss(8932, { 1131 })
n = Nutz()
Gleich(#n, 1, "Tasche"); Gleich(n[1].l, 8932, "Kaese aus der Tasche"); Gleich(n[1].beleg, "h", "Beleg Haken Tasche")

-- 7. "Food" ohne dass etwas weniger wurde: nichts
Feuer("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", 1131)
Warte(7)
Gleich(#Nutz(), 0, "kein Phantom")

-- 8. Zwei Items mit "Food" wurden gleichzeitig weniger: kein Item, nur Kandidaten
stueck[8948] = stueck[8948] + 3; stueck[8932] = stueck[8932] + 3; Feuer("BAG_UPDATE_DELAYED"); Warte(1)
stueck[8948] = stueck[8948] - 1; stueck[8932] = stueck[8932] - 1
Feuer("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", 1131)
Warte(0.3); Feuer("BAG_UPDATE_DELAYED"); Warte(7)
n = Nutz()
Gleich(#n, 1, "mehrdeutig"); Gleich(n[1].l, nil, "ohne Item"); Gleich(n[1].mehr, 1, "mehr"); Gleich(n[1].kand, "8932,8948", "Kandidaten")

-- 9. Wetzstein: Klick auf der Leiste, Ziel waehlen, drei Sekunden Zauberzeit; die Taschen melden sich nie (Verzoegerung)
UseAction(3)
Warte(5)
Feuer("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", 16138)
Warte(7)
n = Nutz()
Gleich(#n, 1, "Wetzstein"); Gleich(n[1].l, 12404, "Wetzstein Item"); Gleich(n[1].beleg, "h", "Haken gilt bis zum Zauber")
-- der Haken gilt nur einmal
Feuer("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", 16138)
Warte(7)
Gleich(#Nutz(), 0, "Haken verbraucht")

-- 10. Haken aelter als zehn Sekunden: zaehlt nicht
UseAction(3)
Warte(11)
Feuer("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", 16138)
Warte(7)
Gleich(#Nutz(), 0, "Haken zu alt")

-- 11. Starke Verzoegerung per Makro: die Taschen melden sich erst nach vier Sekunden; der dritte Blick findet es
stueck[12404] = stueck[12404] - 1
Feuer("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", 16138)
Warte(4); Feuer("BAG_UPDATE_DELAYED")
Warte(7)
n = Nutz()
Gleich(#n, 1, "dritter Blick"); Gleich(n[1].l, 12404, "Wetzstein spaet"); Gleich(n[1].beleg, "z", "Beleg Zahl spaet")

-- 12. Beim Haendler ist ein Klick in die Tasche ein Verkauf, keine Benutzung
haendler = true
C_Container.UseContainerItem(0, 3)                  -- Kaese verkauft
haendler = false
Iss(8948, { 1131 })                                 -- danach Pilz per Makro
n = Nutz()
Gleich(#n, 1, "nach Verkauf"); Gleich(n[1].l, 8948, "Pilz, nicht der verkaufte Kaese"); Gleich(n[1].beleg, "z", "Beleg Zahl nach Verkauf")

-- Buffs: Urheber
local function Buffs()
  local aus = {}
  for _, e in ipairs(RobsHandelDB.journal) do if e.e == "buff" then aus[e.s] = e end end
  RobsHandelDB.journal = {}
  return aus
end
Feuer("PLAYER_ENTERING_WORLD"); Warte(1); RobsHandelDB.journal = {}
local fremd = "party1"
geheim["raid9"] = true
auren = {
  { name = "Well Fed", duration = 900, expirationTime = uhr + 900, spellId = 1248406, sourceUnit = "player" },
  { name = "Blessing of Kings", duration = 3600, expirationTime = uhr + 3600, spellId = 20217, sourceUnit = fremd },
  { name = "Mark of the Wild", duration = 3600, expirationTime = uhr + 3600, spellId = 9884 },
  { name = "Thorns", duration = 600, expirationTime = uhr + 600, spellId = 9910, sourceUnit = "raid9" },
  { name = "Wolf", duration = 3600, expirationTime = uhr + 3600, spellId = 1, sourceUnit = "pet" },
  { name = "Arcane Intellect", duration = 3600, expirationTime = uhr + 3600, spellId = 10157, sourceUnit = "raid3" },
  { name = "Battle Shout", duration = 120, expirationTime = uhr + 120, spellId = 11551, sourceUnit = "raid4" },
}
Feuer("UNIT_AURA", "player"); Warte(1)
local b = Buffs()
Gleich(b[1248406].eigen, 1, "eigenes Essen")
Gleich(b[20217].eigen, 0, "fremder Segen")
Gleich(b[9884].eigen, nil, "ohne Urheber")
Gleich(b[9910].eigen, nil, "geheimer Urheber")
Gleich(b[1].eigen, 1, "Begleiter")
Gleich(b[10157].eigen, nil, "UnitIsUnit geheim: unbekannt, nicht fremd")
Gleich(b[11551].eigen, 1, "raid4 ist der Charakter")
print("ALLES OK")
'''


@unittest.skipUnless(LUA, "kein lua5.1")
class JournalRauch(unittest.TestCase):
    def test_benutzung_und_urheber(self):
        with tempfile.TemporaryDirectory() as ordner:
            skript = Path(ordner) / "rauch.lua"
            skript.write_text(SKRIPT, encoding="utf8")
            r = subprocess.run([str(LUA), str(skript), str(QUELLE)], capture_output=True, text=True, timeout=60, encoding="utf8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALLES OK", r.stdout, r.stdout + r.stderr)


class Aufbau(unittest.TestCase):
    def test_haken_nur_beobachten(self):
        lua = (QUELLE / "Journal.lua").read_text(encoding="utf8")
        self.assertIn('hooksecurefunc(C_Container, "UseContainerItem", function(...)', lua)
        self.assertIn('hooksecurefunc("UseAction", function(...)', lua)
        self.assertNotIn("isFromPlayerOrPlayerPet", lua.split("local EIGEN")[1])     # heisst "von irgendeinem Spieler"


if __name__ == "__main__":
    unittest.main()
