"""Berufsfenster lesen (addon\\RobsHandel\\Berufe.lua, LiesFenster): Rauchtest mit einer Lua-Attrappe der drei Schnittstellen.

Die Attrappe stellt je Fall einen Client nach: neue Schnittstelle C_TradeSkillUI, alte GetTradeSkill...-Funktionen oder das alte
Verzauberungsfenster GetCraft.... Sie laedt Berufe.lua mit lua5.1, loest die Ereignisse aus, laesst die Zeitgeber laufen und gibt
RobsHandelDB nach jedem Schritt als SavedVariables-Text aus. Geprueft wird, was in der Ablage steht (Format wie im Dateikopf), und
dass handel\\sammler\\eigen_rezepte.py diese Ablage einliest.

Faelle je Schnittstelle: volle Lesung; Filter oder Suche gesetzt -> voll = 0, alte Liste nur ergaenzt; eingeklappte Kopfzeile;
fehlende Zutat -> offen = 1, die alte volle Lesung des Rezepts bleibt; fremdes/verlinktes Fenster wird nicht gelesen;
Obergrenzen HOECHSTENS und ZUTATEN_HOECHSTENS; Verzauberung ohne Item; im Kampf erst danach. Ohne lua5.1 uebersprungen.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from handel.sammler import charaktere, eigen_rezepte, lua_tabelle
from tests import hilfe
from tests.test_lua_syntax import lua_interpreter

QUELLE = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel" / "Berufe.lua"
LUA = lua_interpreter()

HARNESS = r'''
local QUELLE, FALL = arg[1], arg[2]

-- ---------------------------------------------------------------- Umgebung
local uhr, spielzeit = 1796100000, 1000
function time() return uhr end
function GetTime() return spielzeit end
function UnitName() return "Tom", "Eiche" end
function UnitGUID() return "Player-1-00B1C2D3" end
function GetRealmName() return "" end
local kampf = false
function InCombatLockdown() return kampf end
Enum = { TradeskillRelativeDifficulty = { Optimal = 0, Medium = 1, Easy = 2, Trivial = 3 },
  CraftingReagentType = { Modifying = 0, Basic = 1 } }

-- Berufsliste des Charakters: Name (1.) und Kennung der Fertigkeit (7.)
local BERUFE = { { "Blacksmithing", 164 }, { "Kochkunst", 185 }, { "Enchanting", 333 } }
function GetProfessions() return 1, 2, 3 end
function GetProfessionInfo(i) local b = BERUFE[i]; return b[1], "icon", 1, 300, 0, 0, b[2] end

local handler, zeitgeber = {}, {}
local RH = {}
function RH.Name() return "Tom Eiche" end
function RH.Realm() return "PvP" end
function RH.Bei(e, f) handler[e] = handler[e] or {}; table.insert(handler[e], f) end
function RH.Spaeter(_, f) table.insert(zeitgeber, f) end
function RH.Sicher(was, f, ...)
  local ok, a = pcall(f, ...)
  if not ok then error(was .. ": " .. tostring(a), 0) end
  return a
end

RobsHandelDB = {}
assert(loadfile(QUELLE))("RobsHandel", RH)

local function Feuere(e)
  uhr = uhr + 100
  spielzeit = spielzeit + 100
  for _, f in ipairs(handler[e] or {}) do f() end
  while #zeitgeber > 0 do
    local jetzt = zeitgeber
    zeitgeber = {}
    for _, f in ipairs(jetzt) do f() end
  end
end

-- ---------------------------------------------------------------- Ausgabe
local function Wert(v)
  if type(v) == "table" then
    local schluessel = {}
    for k in pairs(v) do schluessel[#schluessel + 1] = k end
    table.sort(schluessel, function(a, b)
      if type(a) == type(b) then return a < b end
      return type(a) == "number"
    end)
    local teile = {}
    for _, k in ipairs(schluessel) do
      local ks = type(k) == "number" and ("[" .. k .. "]") or string.format("[%q]", k)
      teile[#teile + 1] = ks .. " = " .. Wert(v[k])
    end
    return "{ " .. table.concat(teile, ", ") .. " }"
  elseif type(v) == "string" then
    return string.format("%q", v)
  end
  return tostring(v)
end

local function Stand(name)
  print("--@" .. name)
  print("RobsHandelDB = " .. Wert(RobsHandelDB))
end

-- ---------------------------------------------------------------- Clients
local ALT = { "GetNumTradeSkills", "GetTradeSkillInfo", "GetTradeSkillLine", "GetTradeSkillItemLink", "GetTradeSkillRecipeLink",
  "GetTradeSkillNumMade", "GetTradeSkillNumReagents", "GetTradeSkillReagentInfo", "GetTradeSkillReagentItemLink", "IsTradeSkillLinked",
  "GetTradeSkillSubClassFilter", "GetTradeSkillSubClasses", "GetTradeSkillInvSlotFilter", "GetTradeSkillInvSlots",
  "GetTradeSkillItemNameFilter" }
local CRAFT = { "GetNumCrafts", "GetCraftInfo", "GetCraftDisplaySkillLine", "GetCraftItemLink", "GetCraftNumReagents",
  "GetCraftReagentInfo", "GetCraftReagentItemLink", "GetCraftItemNameFilter" }

local function Weg(namen) for _, n in ipairs(namen) do _G[n] = nil end end

local function ItemLink(id, name) return "|cffffffff|Hitem:" .. id .. "::::::::::::::::::|h[" .. (name or "x") .. "]|h|r" end
local function RezeptLink(id, name) return "|cffffd000|Henchant:" .. id .. "|h[" .. (name or "x") .. "]|h|r" end

-- w.rezepte: { id, name, learned, diff, item, min, max, zutaten = { {item, menge}, ... }, keineInfo, wahl }
local function NeueWelt(w)
  Weg(ALT); Weg(CRAFT)
  local function Finde(id) for _, r in ipairs(w.rezepte) do if r.id == id then return r end end end
  C_TradeSkillUI = {
    IsTradeSkillReady = function() return w.bereit ~= false end,
    IsTradeSkillLinked = function() return w.verlinkt == true end,
    IsTradeSkillGuild = function() return w.gilde == true end,
    IsNPCCrafting = function() return w.npc == true end,
    GetBaseProfessionInfo = function()
      return { professionID = 164, professionName = "Blacksmithing", skillLevel = 250, maxSkillLevel = 300 }
    end,
    GetAllRecipeIDs = function()
      local ids = {}
      for _, r in ipairs(w.rezepte) do ids[#ids + 1] = r.id end
      return ids
    end,
    GetRecipeInfo = function(id)
      local r = Finde(id)
      if not r or r.keineInfo then return nil end
      return { recipeID = id, name = r.name, learned = r.learned ~= false, relativeDifficulty = r.diff }
    end,
    GetRecipeSchematic = function(id)
      local r = Finde(id)
      local plaetze = {}
      for _, z in ipairs(r.zutaten) do
        plaetze[#plaetze + 1] = { reagents = { { itemID = z[1] } }, quantityRequired = z[2], reagentType = 1 }
      end
      if r.wahl then
        plaetze[#plaetze + 1] = { reagents = { { itemID = 99001 } }, quantityRequired = 1, reagentType = 0 }
      end
      return { recipeID = id, quantityMin = r.min or 1, quantityMax = r.max or 1, outputItemID = r.item, reagentSlotSchematics = plaetze }
    end,
  }
end

-- w.zeilen: { kopf = "Name", offen = false } oder { name, diff, zauber, item, min, max, zutaten }
local function AlteWelt(w)
  C_TradeSkillUI = nil; Weg(CRAFT)
  GetTradeSkillLine = function() if w.geschlossen then return "UNKNOWN", 0, 0 end return "Kochkunst", 150, 225 end
  GetNumTradeSkills = function() return #w.zeilen end
  GetTradeSkillInfo = function(i)
    local z = w.zeilen[i]
    if z.kopf then return z.kopf, "header", 0, z.offen ~= false end
    return z.name, z.diff or "easy", 0, nil
  end
  GetTradeSkillItemLink = function(i) local z = w.zeilen[i]; if z.item then return ItemLink(z.item, z.name) end end
  GetTradeSkillRecipeLink = function(i) local z = w.zeilen[i]; if z.zauber then return RezeptLink(z.zauber, z.name) end end
  GetTradeSkillNumMade = function(i) local z = w.zeilen[i]; return z.min or 1, z.max or 1 end
  GetTradeSkillNumReagents = function(i) return #w.zeilen[i].zutaten end
  GetTradeSkillReagentInfo = function(i, j) return "Zutat", "icon", w.zeilen[i].zutaten[j][2], 0 end
  GetTradeSkillReagentItemLink = function(i, j)
    local z = w.zeilen[i].zutaten[j]
    if z[1] then return ItemLink(z[1]) end
  end
  IsTradeSkillLinked = function() if w.verlinkt then return 1, "Anna" end return nil end
  GetTradeSkillSubClassFilter = function(k) if w.filter then return k == 1 and 1 or nil end return 1 end
  GetTradeSkillSubClasses = function() return "Speisen", "Getraenke" end
  GetTradeSkillInvSlotFilter = function() return 1 end
  GetTradeSkillInvSlots = function() return "Kopf" end
  GetTradeSkillItemNameFilter = function() return w.suche end
end

-- w.zeilen wie AlteWelt; ohne item liefert GetCraftItemLink einen Rezeptlink (enchant:<zauber>)
local function CraftWelt(w)
  C_TradeSkillUI = nil; Weg(ALT)
  GetCraftDisplaySkillLine = function() if w.tiere then return nil end return "Enchanting", 200, 225 end
  GetNumCrafts = function() return #w.zeilen end
  GetCraftInfo = function(i)
    local z = w.zeilen[i]
    if z.kopf then return z.kopf, nil, "header", 0, z.offen ~= false end
    return z.name, "", z.diff or "optimal", 0, nil, nil, nil
  end
  GetCraftItemLink = function(i)
    local z = w.zeilen[i]
    if z.item then return ItemLink(z.item, z.name) end
    return RezeptLink(z.zauber, z.name)
  end
  GetCraftNumReagents = function(i) return #w.zeilen[i].zutaten end
  GetCraftReagentInfo = function(i, j) return "Zutat", "icon", w.zeilen[i].zutaten[j][2], 0 end
  GetCraftReagentItemLink = function(i, j)
    local z = w.zeilen[i].zutaten[j]
    if z[1] then return ItemLink(z[1]) end
  end
  GetCraftItemNameFilter = function() return w.suche end
end

-- ---------------------------------------------------------------- Faelle
local function NeueRezepte()
  return {
    { id = 2660, name = "Rough Sharpening Stone", diff = 3, item = 2862, zutaten = { { 2835, 1 } } },
    { id = 3115, name = "Rough Copper Vest", diff = 0, item = 2847, min = 1, max = 1, zutaten = { { 2840, 4 } }, wahl = true },
    { id = 9950, name = "Ornate Mithril Gloves", learned = false, item = 7927, zutaten = { { 3860, 10 } } },
    { id = 16153, name = "Thorium Bar", diff = 1, item = 12359, min = 2, max = 4, zutaten = { { 10620, 1 }, { 7076, 2 } } },
  }
end

local function AlteZeilen()
  return {
    { kopf = "Speisen" },
    { name = "Charred Wolf Meat", diff = "trivial", zauber = 2538, item = 2679, zutaten = { { 2672, 1 } } },
    { name = "Roasted Boar Meat", diff = "easy", zauber = 2540, item = 2681, zutaten = { { 769, 1 } } },
    { kopf = "Getraenke" },
    { name = "Kraeutertee", diff = "difficult", item = 99002, min = 2, max = 3, zutaten = { { 2452, 2 }, { 159, 1 } } },
  }
end

local function CraftZeilen()
  return {
    { name = "Enchant Bracer - Minor Health", diff = "trivial", zauber = 7418, zutaten = { { 10940, 1 } } },
    { name = "Runed Copper Rod", diff = "medium", zauber = 7421, item = 6218, zutaten = { { 6217, 1 }, { 2772, 1 } } },
  }
end

local F = {}

function F.neu_voll()
  NeueWelt({ rezepte = NeueRezepte() })
  Feuere("TRADE_SKILL_SHOW")
  Stand("a")
end

function F.neu_unvollstaendig()
  local w = { rezepte = NeueRezepte() }
  NeueWelt(w)
  Feuere("TRADE_SKILL_SHOW")
  Stand("a")
  w.rezepte[1].keineInfo = true                                     -- Daten eines Rezepts fehlen: nicht vollstaendig
  w.rezepte[4].zutaten[2][2] = 3                                    -- geaendert gelesen
  table.insert(w.rezepte, { id = 3116, name = "Copper Chain Belt", diff = 2, item = 2851, zutaten = { { 2840, 6 } } })
  Feuere("TRADE_SKILL_SHOW")
  Stand("b")
end

function F.neu_offen()
  local w = { rezepte = NeueRezepte() }
  NeueWelt(w)
  Feuere("TRADE_SKILL_SHOW")
  Stand("a")
  w.rezepte[4].zutaten[1][1] = nil                                  -- Zutat ohne Item: offen
  w.rezepte[4].min = 9
  table.insert(w.rezepte, { id = 3116, name = "Copper Chain Belt", item = 2851, zutaten = { { nil, 6 } } })
  Feuere("TRADE_SKILL_SHOW")
  Stand("b")
end

function F.neu_fremd()
  local w = { rezepte = NeueRezepte(), verlinkt = true }
  NeueWelt(w)
  Feuere("TRADE_SKILL_SHOW")
  Stand("verlinkt")
  w.verlinkt, w.gilde = false, true
  Feuere("TRADE_SKILL_SHOW")
  Stand("gilde")
  w.gilde, w.npc = false, true
  Feuere("TRADE_SKILL_SHOW")
  Stand("npc")
  w.npc, w.bereit = false, false
  Feuere("TRADE_SKILL_SHOW")
  Stand("nicht_bereit")
  w.bereit = true
  Feuere("TRADE_SKILL_UPDATE")
  Stand("bereit")
end

function F.neu_grenzen()
  local rezepte = {}
  for i = 1, 1600 do
    rezepte[i] = { id = 100000 + i, name = "R" .. i, diff = 2, item = 200000 + i, zutaten = { { 2840, 1 } } }
  end
  local viele = {}
  for j = 1, 15 do viele[j] = { 3000 + j, 1 } end
  rezepte[1].zutaten = viele
  NeueWelt({ rezepte = rezepte })
  Feuere("TRADE_SKILL_SHOW")
  Stand("a")
end

function F.alt_voll()
  AlteWelt({ zeilen = AlteZeilen() })
  Feuere("TRADE_SKILL_SHOW")
  Stand("a")
end

function F.alt_filter()
  local w = { zeilen = AlteZeilen() }
  AlteWelt(w)
  Feuere("TRADE_SKILL_SHOW")
  Stand("a")
  w.filter = true                                                   -- nur die erste Unterklasse sichtbar
  w.zeilen = { w.zeilen[1], w.zeilen[2] }
  w.zeilen[2].zutaten = { { 2672, 2 } }
  Feuere("TRADE_SKILL_SHOW")
  Stand("b")
  w.filter = false
  w.suche = "Wolf"                                                  -- Suchtext
  Feuere("TRADE_SKILL_SHOW")
  Stand("c")
end

function F.alt_zu()
  local w = { zeilen = AlteZeilen() }
  w.zeilen[4].offen = false
  w.zeilen[5] = nil
  AlteWelt(w)
  Feuere("TRADE_SKILL_SHOW")
  Stand("a")
end

function F.alt_offen()
  local w = { zeilen = AlteZeilen() }
  AlteWelt(w)
  Feuere("TRADE_SKILL_SHOW")
  Stand("a")
  w.zeilen[5].zutaten[2][1] = nil
  Feuere("TRADE_SKILL_SHOW")
  Stand("b")
end

function F.alt_fremd()
  local w = { zeilen = AlteZeilen(), verlinkt = true }
  AlteWelt(w)
  Feuere("TRADE_SKILL_SHOW")
  Stand("verlinkt")
  w.verlinkt, w.geschlossen = false, true
  Feuere("TRADE_SKILL_UPDATE")
  Stand("geschlossen")
end

function F.alt_kampf()
  AlteWelt({ zeilen = AlteZeilen() })
  kampf = true
  Feuere("TRADE_SKILL_SHOW")
  Stand("im_kampf")
  kampf = false
  Feuere("PLAYER_REGEN_ENABLED")
  Stand("danach")
end

function F.craft_voll()
  CraftWelt({ zeilen = CraftZeilen() })
  Feuere("CRAFT_SHOW")
  Stand("a")
end

function F.craft_filter()
  local w = { zeilen = CraftZeilen() }
  CraftWelt(w)
  Feuere("CRAFT_SHOW")
  Stand("a")
  w.suche = "Rod"
  w.zeilen = { w.zeilen[2] }
  Feuere("CRAFT_UPDATE")
  Stand("b")
end

function F.craft_zu()
  local w = { zeilen = CraftZeilen() }
  table.insert(w.zeilen, 1, { kopf = "Armschienen" })
  table.insert(w.zeilen, { kopf = "Stiefel", offen = false })
  CraftWelt(w)
  Feuere("CRAFT_SHOW")
  Stand("a")
end

function F.craft_offen()
  local w = { zeilen = CraftZeilen() }
  CraftWelt(w)
  Feuere("CRAFT_SHOW")
  Stand("a")
  w.zeilen[1].zutaten = { { nil, 1 } }
  Feuere("CRAFT_UPDATE")
  Stand("b")
end

function F.craft_tiere()
  CraftWelt({ zeilen = { { name = "Bite 2", zauber = 17253, zutaten = {} } }, tiere = true })
  Feuere("CRAFT_SHOW")
  Stand("a")
end

function F.alle()
  NeueWelt({ rezepte = NeueRezepte() })
  Feuere("TRADE_SKILL_SHOW")
  AlteWelt({ zeilen = AlteZeilen() })
  Feuere("TRADE_SKILL_SHOW")
  CraftWelt({ zeilen = CraftZeilen() })
  Feuere("CRAFT_SHOW")
  Stand("a")
end

-- Spezialisierungen (Welle 7): ohne Abfrage nichts, IsPlayerSpell beim Login, IsSpellKnown als Ersatz, im Kampf erst danach
function F.spez()
  IsPlayerSpell, IsSpellKnown = nil, nil
  Feuere("PLAYER_LOGIN")
  Stand("ohne_api")
  IsPlayerSpell = function(id) return id == 20219 or id == 10656 end
  Feuere("PLAYER_LOGIN")
  Stand("login")
  IsPlayerSpell = nil
  IsSpellKnown = function(id) return id == 9788 end
  Feuere("SPELLS_CHANGED")
  Stand("bekannt")
  IsSpellKnown = function() return false end
  kampf = true
  Feuere("LEARNED_SPELL_IN_TAB")
  Stand("im_kampf")
  kampf = false
  Feuere("PLAYER_REGEN_ENABLED")
  Stand("danach")
  IsSpellKnown = nil
  Feuere("SPELLS_CHANGED")
  Stand("wieder_ohne_api")
end

F[FALL]()
'''


def lauf(fall):
    """Fuehrt einen Fall der Attrappe aus: {Schritt: RobsHandelDB (dict), "_text": {Schritt: SavedVariables-Text}}."""
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "berufe_attrappe.lua"
        skript.write_text(HARNESS, encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), fall], capture_output=True, text=True, timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    aus, texte = {}, {}
    for teil in re.split(r"(?m)^--@", r.stdout)[1:]:
        name, text = teil.split("\n", 1)
        texte[name.strip()] = text
        aus[name.strip()] = lua_tabelle.lies_globale(text)["RobsHandelDB"]
    aus["_text"] = texte
    return aus


def liste(wert):
    return eigen_rezepte._liste(wert)


def beruf(db, name):
    return db.get("berufe", {}).get("Tom Eiche", {}).get(name)


def rezepte(e):
    """{zauber oder item: Rezept} einer Ablage."""
    aus = {}
    for r in liste(e.get("rezepte")):
        aus[r.get("zauber") or ("i", r.get("item"))] = r
    return aus


def zutaten(r):
    return [tuple(liste(z)) for z in liste(r.get("zutaten"))]


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class NeueSchnittstelle(unittest.TestCase):
    def test_volle_lesung(self):
        e = beruf(lauf("neu_voll")["a"], "Blacksmithing")
        self.assertEqual((e["api"], e["voll"], e["linie"], e["rang"], e["max"]), ("neu", 1, 164, 250, 300))
        self.assertEqual(e["rzeit"], e["vzeit"])
        r = rezepte(e)
        self.assertEqual(sorted(r), [2660, 3115, 16153])                             # 9950 ist nicht gelernt
        self.assertEqual((r[16153]["name"], r[16153]["item"], r[16153]["min"], r[16153]["max"], r[16153]["farbe"]),
                         ("Thorium Bar", 12359, 2, 4, "yellow"))
        self.assertEqual(zutaten(r[16153]), [(10620, 1), (7076, 2)])
        self.assertEqual(zutaten(r[3115]), [(2840, 4)])                             # wahlweise Zutat zaehlt nicht
        self.assertEqual((r[2660]["farbe"], r[3115]["farbe"]), ("grey", "orange"))
        self.assertFalse(any(x.get("offen") for x in r.values()))

    def test_unvollstaendig_ergaenzt_nur(self):
        s = lauf("neu_unvollstaendig")
        a, b = beruf(s["a"], "Blacksmithing"), beruf(s["b"], "Blacksmithing")
        self.assertEqual(b["voll"], 0)
        self.assertEqual(b["vzeit"], a["vzeit"])                                    # letzte volle Lesung bleibt
        self.assertGreater(b["rzeit"], a["rzeit"])
        r = rezepte(b)
        self.assertEqual(sorted(r), [2660, 3115, 3116, 16153])                       # 2660 nicht gelesen, aber nicht entfernt
        self.assertEqual(zutaten(r[16153]), [(10620, 1), (7076, 3)])                # gelesenes Rezept aktualisiert

    def test_fehlende_zutat_offen_alte_lesung_bleibt(self):
        s = lauf("neu_offen")
        b = rezepte(beruf(s["b"], "Blacksmithing"))
        self.assertEqual(beruf(s["b"], "Blacksmithing")["voll"], 1)
        self.assertNotIn("offen", b[16153])                                          # die volle Lesung blieb stehen
        self.assertEqual((b[16153]["min"], zutaten(b[16153])), (2, [(10620, 1), (7076, 2)]))
        self.assertEqual(b[3116]["offen"], 1)                                        # neu und unvollstaendig: offen
        self.assertEqual(zutaten(b[3116]), [])

    def test_fremde_fenster_nicht(self):
        s = lauf("neu_fremd")
        for schritt in ("verlinkt", "gilde", "npc", "nicht_bereit"):
            self.assertIsNone(beruf(s[schritt], "Blacksmithing"), schritt)
        self.assertEqual(beruf(s["bereit"], "Blacksmithing")["voll"], 1)

    def test_obergrenzen(self):
        e = beruf(lauf("neu_grenzen")["a"], "Blacksmithing")
        rz = liste(e["rezepte"])
        self.assertEqual(len(rz), 1500)
        self.assertEqual(e["voll"], 0)                                               # abgeschnitten: nicht sicher vollstaendig
        self.assertEqual(len(liste(rz[0]["zutaten"])), 12)
        self.assertEqual(rz[0]["offen"], 1)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class AlteSchnittstelle(unittest.TestCase):
    def test_volle_lesung(self):
        e = beruf(lauf("alt_voll")["a"], "Kochkunst")
        self.assertEqual((e["api"], e["voll"], e["linie"], e["rang"], e["max"]), ("alt", 1, 185, 150, 225))
        r = rezepte(e)
        self.assertEqual(sorted(r, key=str), sorted([2538, 2540, ("i", 99002)], key=str))
        self.assertEqual((r[2538]["item"], r[2538]["farbe"], zutaten(r[2538])), (2679, "grey", [(2672, 1)]))
        tee = r[("i", 99002)]                                                         # ohne Rezeptlink: kein Zauber
        self.assertNotIn("zauber", tee)
        self.assertEqual((tee["min"], tee["max"], tee["farbe"], zutaten(tee)), (2, 3, "red", [(2452, 2), (159, 1)]))

    def test_filter_und_suche(self):
        s = lauf("alt_filter")
        b = beruf(s["b"], "Kochkunst")
        self.assertEqual(b["voll"], 0)
        r = rezepte(b)
        self.assertEqual(len(r), 3)                                                  # nur ergaenzt, nicht gekuerzt
        self.assertEqual(zutaten(r[2538]), [(2672, 2)])
        self.assertEqual(b["vzeit"], beruf(s["a"], "Kochkunst")["vzeit"])
        self.assertEqual(beruf(s["c"], "Kochkunst")["voll"], 0)                     # Suchtext

    def test_eingeklappte_kopfzeile(self):
        e = beruf(lauf("alt_zu")["a"], "Kochkunst")
        self.assertEqual(e["voll"], 0)
        self.assertNotIn("vzeit", e)
        self.assertEqual(len(liste(e["rezepte"])), 2)

    def test_fehlende_zutat(self):
        s = lauf("alt_offen")
        b = beruf(s["b"], "Kochkunst")
        tee = rezepte(b)[("i", 99002)]
        self.assertNotIn("offen", tee)
        self.assertEqual(zutaten(tee), [(2452, 2), (159, 1)])

    def test_fremde_fenster_nicht(self):
        s = lauf("alt_fremd")
        self.assertIsNone(beruf(s["verlinkt"], "Kochkunst"))
        self.assertIsNone(beruf(s["geschlossen"], "Kochkunst"))
        self.assertEqual(s["geschlossen"].get("berufe", {}).get("Tom Eiche", {}), {})

    def test_im_kampf_erst_danach(self):
        s = lauf("alt_kampf")
        self.assertIsNone(beruf(s["im_kampf"], "Kochkunst"))
        self.assertEqual(beruf(s["danach"], "Kochkunst")["voll"], 1)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Verzauberungsfenster(unittest.TestCase):
    def test_volle_lesung_ohne_item(self):
        e = beruf(lauf("craft_voll")["a"], "Enchanting")
        self.assertEqual((e["api"], e["voll"], e["linie"], e["rang"], e["max"]), ("craft", 1, 333, 200, 225))
        r = rezepte(e)
        self.assertEqual(set(r), {7418, ("i", 6218)})
        self.assertNotIn("item", r[7418])                                            # Verzauberung: kein Item
        self.assertEqual((r[7418]["farbe"], zutaten(r[7418])), ("grey", [(10940, 1)]))
        stab = r[("i", 6218)]                                                         # Stab: Itemlink, also Item statt Zauber
        self.assertEqual((stab["farbe"], zutaten(stab)), ("yellow", [(6217, 1), (2772, 1)]))

    def test_suche(self):
        s = lauf("craft_filter")
        b = beruf(s["b"], "Enchanting")
        self.assertEqual(b["voll"], 0)
        self.assertEqual(len(liste(b["rezepte"])), 2)

    def test_eingeklappte_kopfzeile(self):
        self.assertEqual(beruf(lauf("craft_zu")["a"], "Enchanting")["voll"], 0)

    def test_fehlende_zutat(self):
        s = lauf("craft_offen")
        r = rezepte(beruf(s["b"], "Enchanting"))
        self.assertNotIn("offen", r[7418])
        self.assertEqual(zutaten(r[7418]), [(10940, 1)])

    def test_tierausbildung_nicht(self):
        self.assertIsNone(beruf(lauf("craft_tiere")["a"], "Enchanting"))


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Spezialisierungen(unittest.TestCase):
    def test_ablage_und_python(self):
        s = lauf("spez")
        wer = lambda schritt: s[schritt].get("berufeWer", {}).get("Tom Eiche", {})
        self.assertNotIn("spez", wer("ohne_api"))
        self.assertEqual(liste(wer("login")["spez"]), [10656, 20219])
        self.assertEqual(liste(wer("bekannt")["spez"]), [9788])
        self.assertEqual(liste(wer("im_kampf")["spez"]), [9788])                       # im Kampf nicht geprueft
        self.assertEqual(liste(wer("danach").get("spez")), [])                         # danach: keine
        self.assertGreater(wer("danach")["spezZeit"], wer("bekannt")["spezZeit"])
        self.assertEqual(wer("wieder_ohne_api").get("spezZeit"), wer("danach")["spezZeit"])   # ohne Abfrage bleibt der Stand
        c = eigen_rezepte.lies_ablage(dict(s["login"], berufe={"Tom Eiche": {}}))[0]
        self.assertEqual((c["spez"], c["spez_zeit"]), ([10656, 20219], wer("login")["spezZeit"]))
        self.assertIsNone(eigen_rezepte.lies_ablage(dict(s["ohne_api"], berufe={"Tom Eiche": {}}))[0]["spez"])
        self.assertEqual(eigen_rezepte.lies_ablage(dict(s["danach"], berufe={"Tom Eiche": {}}))[0]["spez"], [])

    def test_kennungen_wie_in_den_spieldaten(self):
        """Die Kennungen in Berufe.lua (SPEZ) sind die zehn, die spieldaten.spezialisierungen am 04.12.2026 aus dem Client las."""
        text = QUELLE.read_text(encoding="utf8")
        anfang = text.index("local SPEZ = {")
        block = text[anfang:text.index("\n}", anfang) + 2]
        je = {int(k): sorted(int(x) for x in v.split(",")) for k, v in re.findall(r"\[(\d+)\] = \{([\d,\s]+)\}", block)}
        self.assertEqual(je, {164: [9787, 9788, 17039, 17040, 17041], 165: [10656, 10658, 10660], 202: [20219, 20222]})
        self.assertTrue(set(je) <= set(eigen_rezepte.LINIE))


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class PythonLiestDieAblage(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("berufe_fenster")
        with self.con:
            charaktere.merke(self.con, "Tom Eiche", "PvP", 1796090000, "syndicator")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_ablage_aller_drei_schnittstellen(self):
        db = lauf("alle")["a"]
        gelesen = {b["beruf"]: b for b in eigen_rezepte.lies_ablage(db)[0]["berufe"]}
        self.assertEqual(sorted(gelesen), ["Blacksmithing", "Cooking", "Enchanting"])
        self.assertEqual({k: b["voll"] for k, b in gelesen.items()}, {"Blacksmithing": 1, "Cooking": 1, "Enchanting": 1})
        bs = {r["zauber"]: r for r in gelesen["Blacksmithing"]["rezepte"]}
        self.assertEqual((bs[16153]["produkt"], bs[16153]["ausbeute"], bs[16153]["zutaten"]), ("i:12359", 3, {"i:10620": 1, "i:7076": 2}))
        en = {r["zauber"]: r for r in gelesen["Enchanting"]["rezepte"]}
        self.assertIsNone(en[7418]["produkt"])
        with self.con:
            hinweis = eigen_rezepte.uebernimm(self.con, self.k, db, 1, 1796200000, 1796200000)
        self.assertEqual(hinweis, "Berufe: 3 Berufe, 8 Rezepte (8 neue Rezepte, 8 neu gekonnt)")
        self.assertEqual({z[0] for z in self.con.execute("SELECT DISTINCT charakter FROM rezept_kann")}, {"Tom--00B1C2D3"})
        st = {z["beruf"]: (z["voll"], z["rezepte"]) for z in self.con.execute("SELECT * FROM eigen_beruf")}
        self.assertEqual(st, {"Blacksmithing": (1, 3), "Cooking": (1, 3), "Enchanting": (1, 2)})

    def test_text_wie_savedvariables(self):
        text = lauf("alle")["_text"]["a"]
        self.assertNotIn("function", text)
        self.assertIsInstance(lua_tabelle.lies_globale(text)["RobsHandelDB"]["berufeWer"]["Tom Eiche"], dict)


if __name__ == "__main__":
    unittest.main()
