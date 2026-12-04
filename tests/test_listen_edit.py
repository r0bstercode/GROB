r"""GROB Listen bearbeiten (Ein Fenster, EF4): addon\RobsHandel\ListenEdit.lua (RH.Liste) und addon\RobsHandel\GrobProfile.lua.

Struktur (ohne Interpreter): keine Globalen, CreateFrame nur in Baue-Funktionen, kein OnUpdate, kein Auktionshaus, Haken nur mit
hooksecurefunc, Texte Deutsch und Englisch mit gleichen Platzhaltern, keine Klassennamen, Schreiben nur ueber RH.ListenAenderung mit
denselben Ops und Feldern wie das alte Fenster (Fenster.lua).
Lua (mit lua5.1, sonst uebersprungen): Rauchtest mit dem echten Kern.lua und Attrappen: Geld- und Mengenlesen, Pruefung, die
Journaleintraege (Ops und Felder wie Fenster.lua Speichere, LoescheZeile, ListenAktion, Assi.Merken, Assi.Wagen), der Shift-Klick-Haken
nur bei Fokus, GrobListen (Uebersicht, Sprung, Zurueck, Loeschen mit zwei Klicks) und der Reiter Profile.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import KLASSEN, QUELLE, funktionen, ohne_kommentare, sprachtabelle, text
from tests.test_lua_syntax import _kandidaten, _version

DATEIEN = ("ListenEdit.lua", "GrobProfile.lua")


def lua_interpreter():
    for p in _kandidaten():
        if p.is_file() and not p.name.lower().startswith("luac") and "5.1" in _version(p):
            return p
    return None


LUA = lua_interpreter()


def aufrufe(lua, funktion):
    """[(op, {feldnamen})] aller Aufrufe funktion("op", { feld = ..., ... }) (eine Ebene)."""
    aus = []
    for m in re.finditer(funktion + r'\("(\w+)", \{([^}]*)', lua):
        felder = set(re.findall(r"\b(\w+) = ", m.group(2).split("{")[0]))   # verschachteltes felder = { ... } nicht
        aus.append((m.group(1), frozenset(felder)))
    return aus


class ListenEditStruktur(unittest.TestCase):
    def test_keine_globalen_und_bloecke(self):
        for name in DATEIEN:
            roh = text(name)
            p = pruefe(roh)
            self.assertEqual(set(p.global_geschrieben), set(), name)
            self.assertEqual(set(p.feld_geschrieben), set(), name)
            kern = ohne_text(roh)
            for auf, zu in ("()", "{}", "[]"):
                self.assertEqual(kern.count(auf), kern.count(zu), name + " " + auf + zu)
            self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|\bcontinue\b|\bgoto\b", name)
            self.assertNotRegex(kern, r"_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList", name)

    def test_regeln(self):
        for name in DATEIEN:
            kern = ohne_kommentare(text(name))
            self.assertNotIn("OnUpdate", kern, name)
            self.assertNotRegex(kern, r"C_AuctionHouse|PlaceAuctionBid|StartAuction|ConfirmCommoditiesPurchase", name)
            self.assertNotRegex(kern, KLASSEN, name)
            # Haken nur mit hooksecurefunc, nie eine Funktion ersetzen
            self.assertNotRegex(kern, r"(?m)^\s*(ChatFrameUtil\.InsertLink|ChatEdit_InsertLink)\s*=", name)
            for teil, abschnitt in funktionen(kern):
                if "CreateFrame(" in abschnitt:
                    self.assertTrue(teil.split(".")[-1].startswith("Baue"), name + ": CreateFrame in " + teil)
        edit = ohne_kommentare(text("ListenEdit.lua"))
        self.assertNotIn("CreateFrame", edit)
        self.assertIn('hooksecurefunc(ChatFrameUtil, "InsertLink"', edit)
        self.assertIn('hooksecurefunc("ChatEdit_InsertLink"', edit)
        self.assertIn("if gehakt or not hooksecurefunc then", edit)
        profil = ohne_kommentare(text("GrobProfile.lua"))
        self.assertIn("if GB.Kampf() then", profil)
        self.assertNotIn("ListenAenderung", profil)                    # schreibt nur ueber RH.Liste

    def test_texte_beide_sprachen(self):
        for name in DATEIEN:
            roh = text(name)
            de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
            self.assertEqual(sorted(de), sorted(en), name)
            self.assertEqual(len(de), len(set(de)), name)
            for tab in ("DE", "EN"):
                start = roh.index("local %s = {" % tab)
                stueck = roh[start:roh.index("\n}", start)]
                werte = dict(re.findall(r'(?m)^\s*([a-z_]+)\s*=\s*"((?:[^"\\]|\\.)*)"', stueck))
                if tab == "DE":
                    de_werte = werte
                else:
                    for k, v in werte.items():
                        self.assertEqual(re.findall(r"%[ds]", v), re.findall(r"%[ds]", de_werte[k]), name + " " + k)
            kern = ohne_kommentare(roh)
            benutzt = {k for k in re.findall(r'\bTF?\("([a-z_]+)"', kern) if not k.endswith("_")}   # "art_" .. art
            self.assertEqual(benutzt - set(de), set(), name)

    def test_journal_wie_altes_fenster(self):
        # Fenster.lua entfiel mit Paket 5. Seine Journal-Ops/Felder (RH.ListenAenderung-Aufrufe, Stand 0.27.0) sind hier
        # festgeschrieben: der Companion liest genau dieses Format, ListenEdit.lua muss es weiter so schreiben.
        alt = {("loesche", frozenset({"basis", "zeile"})), ("neu", frozenset({"felder", "item", "liste"})),
               ("neue_liste", frozenset({"name", "typ"})), ("neue_liste", frozenset({"fuer", "name", "typ", "zweck"})),
               ("neues_profil", frozenset({"abende", "aktivitaet", "besitzer", "name", "ohne", "posten", "vorlage"})),
               ("profil_setze", frozenset({"abende", "aktivitaet", "liste", "ohne", "posten"})),
               ("setze", frozenset({"basis", "felder", "zeile"}))}
        neu = set(aufrufe(text("ListenEdit.lua"), r"Schreibe"))
        # erledigt/loesche_liste schreibt das alte Fenster mit einer Variablen als op: { liste }
        alt |= {("erledigt", frozenset({"liste"})), ("loesche_liste", frozenset({"liste"}))}
        ops_neu = {op for op, _ in neu}
        self.assertEqual(ops_neu, {"neue_liste", "neu", "setze", "loesche", "erledigt", "loesche_liste", "neues_profil", "profil_setze"})
        for op, felder in neu:
            passend = [f for o, f in alt if o == op]
            self.assertTrue(passend, op)
            if op == "neue_liste" and felder == {"typ", "name"}:
                continue                                                 # wie Anlegen; zweck/frist/besitzer/fuer kommen aus mehr
            self.assertIn(felder, passend, op)
        self.assertIn('RH.ListenAenderung(op, t)', text("ListenEdit.lua"))


SKRIPT = r'''
local ordner, locale = arg[1], arg[2]
local function Pruefe(bed, was) if not bed then error("FEHLER: " .. tostring(was), 2) end end
local function Gleich(a, b, was) if a ~= b then error("FEHLER: " .. tostring(was) .. ": " .. tostring(a) .. " ~= " .. tostring(b), 2) end end
local texte = {}
local function Attrappe(name)
  local o = { _name = name, _shown = true, _skripte = {} }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then return function(self, s) self._text = s; table.insert(texte, tostring(s)) end
    elseif k == "GetText" then return function(self) return self._text end
    elseif k == "SetScript" then return function(self, w, f) self._skripte[w] = f end
    elseif k == "Show" then return function(self) self._shown = true end
    elseif k == "Hide" then return function(self) self._shown = false end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "IsVisible" then return function() return true end
    elseif k == "HasFocus" then return function(self) return self._fokus == true end
    elseif k == "SetFocus" then return function(self) self._fokus = true end
    elseif k == "ClearFocus" then return function(self) self._fokus = false end
    elseif k:match("^[a-z_]") then return nil
    elseif k:match("^Create") then return function() return Attrappe(k) end end
    return function() return nil end
  end })
end
local jetzt = os.time()
local uhr = 100
CreateFrame = function() return Attrappe("Frame") end
GetLocale = function() return locale end
GetTime = function() return uhr end
GameTooltip = Attrappe("Tooltip")
InCombatLockdown = function() return false end
UnitName = function() return "Rob" end
UnitClass = function() return "Krieger", "K1" end
GetRealmName = function() return "Realm" end
SlashCmdList = {}
time = function() return jetzt end
date = os.date
local namen = { [13510] = "Flask of the Titans", [13446] = "Major Healing Potion", [8948] = "Dried King Bolete", [3928] = "Superior Healing Potion" }
C_Item = { GetItemNameByID = function(i) return namen[i] end, GetItemCount = function(i, bank) if i == 13446 then return bank and 9 or 7 end return 0 end }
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
ChatFrameUtil = { InsertLink = function() return false end }
ChatEdit_InsertLink = function(link) return ChatFrameUtil.InsertLink(link) end     -- wie der Client: der alte Name ruft den neuen

local RH = {}
local okK = assert(loadfile(ordner .. "/Kern.lua"))
okK("RobsHandel", RH)
RobsHandelDB = { nr = 0, eintraege = {}, generation = "g1", bestand = { Alt = { realm = "Realm", ident = { k = "K2" } } } }
RH.daten = {
  erzeugt = jetzt - 600,
  listen = { schema = 1, stand = 7,
    listen = { { id = "L1", art = "vorrat", name = "Raidvorrat", rev = 3 }, { id = "L2", art = "wagen", name = "Rohstoff-Offensive Raidstart", rev = 1 },
               { id = "L3", art = "wunsch", name = "Billige Flasks", rev = 1 } },
    zeilen = { { id = "Z1", liste = "L1", item = 13446, min = 10, ziel = 20, max = 40, kauflimit = 30000, rev = 4 },
               { id = "Z2", liste = "L2", item = 13510, menge = 5, kauflimit = 1200000, rev = 2, unterwegs = 2 },
               { id = "Z3", liste = "L3", item = 13510, menge = 3, zielpreis = 900000, rev = 1 } } },
  listenBestand = { [13446] = { g = 5, orte = { { n = "Rob", t = 3, b = 2 } } }, [3928] = { g = 4 } },
  tooltip = { [13446] = { n = 25000 }, [13510] = { n = 1000000, ab = 950000 } },
  charaktere = { { s = "Rob-Realm", k = "K1" }, { s = "Neu-Realm", k = "K3" } },
  vorlagen = { { k = "v_k1", n = "Raid Grundbedarf", kl = "K1", r = "Tank", g = 1, zw = 1, pl = { "Heilung", "Flask" },
                 akt = { { k = "raid", n = "Raid", e = "Abend" }, { k = "dungeon", n = "Dungeon", e = "Run" } },
                 items = { { id = 13446, n = "Major Healing Potion", pl = "Heilung", g = 1, v = { raid = { 5, 0 }, dungeon = { 2, 0 } } },
                           { id = 3928, n = "Superior Healing Potion", pl = "Heilung", g = 1, v = {} },
                           { id = 13510, n = "Flask of the Titans", pl = "Flask", g = 1, v = { raid = { 1, 0 } } },
                           { id = 8948, n = "Dried King Bolete", pl = "Essen", g = 0, h = "farmen", fz = 10 } } },
               { k = "v_k3", n = "Neuling", kl = "K3", r = "Heiler", g = 0, zw = 2, akt = { { k = "raid", n = "Raid" } },
                 items = { { id = 13446, n = "Major Healing Potion", pl = "Heilung", v = { raid = { 3, 1 } } } } } },
  vorlagePreise = { [13446] = { p = 25000 }, [13510] = { p = 1000000, w = "geschaetzt" } },
}
local bereiche = {}
RH.GrobBereich = function(k, baue, zeichne) bereiche[k] = { baue, zeichne } end
RH.GrobZeichne = function() end
RH.Spaeter = function() end
local zurueckGerufen = 0
RH.Grob = { Zurueck = function() zurueckGerufen = zurueckGerufen + 1 end, ItemKlick = function() end }
for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "ListenEdit.lua", "GrobProfile.lua", "GrobListen.lua" }) do
  local chunk = assert(loadfile(ordner .. "/" .. f))
  chunk("RobsHandel", RH)
end
for _, f in ipairs(RH.ereignisse["PLAYER_LOGIN"] or {}) do f() end
local L = RH.Liste
Pruefe(L, "RH.Liste fehlt")

-- 1) Geld lesen: eine Zahl ohne Einheit ist Gold (wie das alte Fenster), mit Hinweis
local function Geld(t) local k, f, h = L.LiesGeld(t); return k, f, h end
Gleich(Geld("16g"), 160000, "16g"); Gleich(Geld("52s"), 5200, "52s"); Gleich(Geld("16g 50s"), 165000, "16g 50s")
Gleich(Geld("16G50S20C"), 165020, "ohne Leerzeichen"); Gleich(Geld("1600c"), 1600, "1600c"); Gleich(Geld(" 75c "), 75, "75c")
local k, f, h = Geld("1600"); Gleich(k, 16000000, "1600 = Gold"); Pruefe(f == nil and h and h:find("1600c"), "Hinweis 1600")
Gleich(Geld("12,5"), 125000, "12,5"); Gleich(Geld("12.5"), 125000, "12.5")
-- Tausenderpunkt wie in der Anzeige (Geldregel D-G3, RH.GoldGenau "1.234g 05s 12c"): ein angezeigter Betrag laesst sich wieder eingeben
Gleich(Geld("1.234g 05s 12c"), 12340512, "1.234g 05s 12c"); Gleich(Geld("12.345g"), 123450000, "12.345g")
for _, schlecht in ipairs({ "16x", "5g 3g", "", "g", "-5g", "1,2,3", "1000001g", "1.23g", "1.2345g", ".234g", "1..234g" }) do
  local wert, fehler = Geld(schlecht); Pruefe(wert == nil and type(fehler) == "string" and fehler ~= "", "Geld " .. schlecht)
end
local _, fd = Geld("5g 3g"); Pruefe(fd:find("g"), "doppelt nennt Einheit")
-- Review 03.12.2026: nie still um Faktor 10/100/1000 daneben. Tausendergruppen ohne Einheit werden abgelehnt (die Anzeige schreibt
-- "1.234g"; wer das g vergisst, bekaeme sonst 1g 23s 40c), mit Vorschlag; Gold-Dezimal ohne Einheit nur mit 1-2 Nachkommastellen.
for t, vorschlag in pairs({ ["1.234"] = "1.234g", ["1,234"] = "1.234g", ["12.345.678"] = "12.345.678g", ["123,456"] = "123.456g",
                            [" 1.000 "] = "1.000g" }) do
  local wert, fehler = Geld(t)
  Pruefe(wert == nil and fehler and fehler:find(vorschlag, 1, true), "Einheit fehlt " .. t .. ": " .. tostring(fehler))
  Pruefe(fehler:find(locale == "deDE" and "Einheit fehlt" or "Unit missing", 1, true), "Satz Einheit fehlt " .. t)
end
for _, schlecht in ipairs({ "12,345", "1.2345", "12,3456", "1.234,56", "1,234.5", "12345,678", "1.234s", "1.234c", "12.5g", "1,234g",
                            "1.234.5g", "1,5s" }) do
  local wert, fehler = Geld(schlecht); Pruefe(wert == nil and type(fehler) == "string" and fehler ~= "", "kein Betrag " .. schlecht)
end
Gleich(Geld("12,34"), 123400, "12,34 = 12g 34s"); Gleich(Geld("0,5"), 5000, "0,5 = 50s"); Gleich(Geld("1234"), 12340000, "1234 = 1234g")
local _, _, h125 = Geld("12,5"); Pruefe(h125 and not h125:find("12,5c", 1, true), "kein Kupfer-Vorschlag bei Dezimal")
for _, gut in ipairs({ "1.234g", "1.234g 56s 78c", "999s", "150c" }) do
  local _, _, hh = Geld(gut); Pruefe(Geld(gut) and hh == nil, "mit Einheit ohne Hinweis " .. gut)
end
Gleich(Geld("1.234g 56s 78c"), 12345678, "genau zurueck")
-- Was die Anzeige schreibt, liest LiesGeld wieder genau so (RH.GoldGenau)
for _, k in ipairs({ 0, 1, 99, 100, 12345, 123451, 12345678, 1234567891 }) do Gleich(Geld(RH.GoldGenau(k)), k, "rundum " .. k) end
local _, ff = Geld("16x"); Pruefe(ff:find("g s c"), "Fehler nennt Einheiten")
-- Menge
Gleich(L.LiesMenge("20"), 20, "20"); Gleich(L.LiesMenge(" 0 "), 0, "0"); Gleich(L.LiesMenge("100000"), 100000, "Grenze")
for _, schlecht in ipairs({ "100001", "-1", "2.5", "zwanzig", "" }) do
  local n, fehler = L.LiesMenge(schlecht); Pruefe(n == nil and fehler:find("100000"), "Menge " .. schlecht)
end
Gleich(L.LiesFeld("kauflimit", "3g"), 30000, "LiesFeld Geld"); Gleich(L.LiesFeld("notiz", " hallo "), "hallo", "Notiz")
Pruefe(L.LiesFeld("notiz", string.rep("x", 201)) == nil, "Notiz zu lang")
print("OK lesen")

-- 2) Schreiben: Eintraege wie das alte Fenster
local E = RobsHandelDB.eintraege
local function Letzter() return E[#E] end
local KOPF = { art = true, char = true, nr = true, op = true, zeit = true }      -- von RH.Eintrag/ListenAenderung (Kern.lua)
local function Schluessel(t) local a = {}; for k in pairs(t) do if not KOPF[k] then table.insert(a, k) end end; table.sort(a); return table.concat(a, ",") end
local ok, tid = L.Neu("wagen", "Testzettel")
Pruefe(ok and tid == "A|Rob-Realm|1|g1", "Neu tid " .. tostring(tid))
Gleich(Schluessel(Letzter()), "name,tid,typ", "neue_liste Felder"); Gleich(Letzter().op, "neue_liste", "op"); Gleich(Letzter().typ, "wagen", "typ")
Gleich(Letzter().art, "liste", "art liste")
local ok2, fehler2 = L.Neu("kiste", "x"); Pruefe(not ok2 and fehler2, "falsche Art")
-- neu in Wagen: menge und Limit (Kuerzel "limit" = kauflimit)
ok, tid = L.Setze(tid, 13446, { menge = 12, limit = 30000 })
Pruefe(ok, "neu im Wagen " .. tostring(tid))
Gleich(Schluessel(Letzter()), "felder,item,liste,tid", "neu Felder"); Gleich(Letzter().op, "neu", "op neu")
Gleich(Schluessel(Letzter().felder), "kauflimit,menge", "neu felder"); Gleich(Letzter().felder.kauflimit, 30000, "Limit Kupfer")
-- neu im Vorrat: menge -> ziel = min = menge (wie Speichere)
ok = L.Setze("L1", 13510, { menge = 4 })
Gleich(Schluessel(Letzter().felder), "min,ziel", "Vorrat neu"); Gleich(Letzter().felder.min, 4, "min = menge")
-- Preisbeobachtung: limit -> zielpreis
ok = L.Setze("L3", 13446, { menge = 2, limit = 20000 })
Gleich(Schluessel(Letzter().felder), "menge,zielpreis", "Wunsch neu")
-- setze: nur Geaendertes, basis = geladener rev; Ziel unter Mindest zieht Mindest mit
local n = #E
ok, tid = L.Setze("L1", 13446, { ziel = 8, kauflimit = 30000 })
Pruefe(ok and tid == "Z1", "setze Z1")
Gleich(Schluessel(Letzter()), "basis,felder,zeile", "setze Felder"); Gleich(Letzter().basis, 4, "basis")
Gleich(Schluessel(Letzter().felder), "min,ziel", "nur geaendert"); Gleich(Letzter().felder.min, 8, "min mit")
ok, tid = L.Setze("L1", 13446, { ziel = 8 }); Pruefe(ok and tid == "nichts", "nichts geaendert")
Gleich(#E, n + 1, "kein Eintrag bei nichts")
-- Pruefung: Fehler schreiben nichts
n = #E
for _, x in ipairs({ { "L1", 13446, { min = 50 } }, { "L1", 13446, { ziel = 60 } }, { "L2", 13510, { menge = -1 } },
                     { "L2", 13510, { menge = 2.5 } }, { "L2", 13510, { kauflimit = 1e11 } }, { "L2", 13510, { farbe = 1 } },
                     { "LX", 13510, { menge = 1 } }, { "L2", 0, { menge = 1 } }, { "L2", 3928, { menge = 0 } } }) do
  local okx, fx = L.Setze(x[1], x[2], x[3]); Pruefe(not okx and type(fx) == "string" and fx ~= "", "Pruefung " .. x[1] .. " " .. x[2])
end
local _, fmin = L.Setze("L1", 13446, { min = 50 }); Pruefe(fmin:find("50") and fmin:find("8"), "min ueber ziel nennt Werte")
Gleich(#E, n, "Fehler schreiben nichts")
-- loesche, erledigt, loesche_liste
ok = L.Entferne("Z3"); Gleich(Schluessel(Letzter()), "basis,zeile", "loesche"); Gleich(Letzter().op, "loesche", "op loesche")
Gleich(Letzter().basis, 1, "loesche basis")
local okA, fA = L.Abschliessen("L1"); Pruefe(not okA and fA, "Vorrat nicht abschliessen")
ok = L.Abschliessen("L2"); Gleich(Schluessel(Letzter()), "liste", "erledigt"); Gleich(Letzter().op, "erledigt", "op erledigt")
ok = L.Loesche("L3"); Gleich(Letzter().op, "loesche_liste", "op loesche_liste"); Gleich(Letzter().liste, "L3", "liste")
print("OK schreiben")

-- 3) Shift-Klick: nur mit Fokus auf einem GROB-Feld, einmal je Klick
local feld = Attrappe("EditBox")
local bekommen = {}
L.MeldeFeld(feld, function(id) table.insert(bekommen, id) end)
-- Seit Paket 5 steht RH.Zeichne in Kern.lua, darum hakt sich GrobListen dort ein (dritter Haken, kein Link-Haken).
local linkHaken = 0
for _, h in ipairs(haken) do if h == "InsertLink" or h == "ChatEdit_InsertLink" then linkHaken = linkHaken + 1 end end
Pruefe(linkHaken == 2, "zwei Link-Haken " .. linkHaken)
Pruefe(#haken == 3 and haken[1] == "Zeichne", "Haken: Zeichne (GrobListen) + zwei Link-Haken, " .. table.concat(haken, ","))
ChatEdit_InsertLink("|cffffffff|Hitem:13446::::::::60:::::|h[Major Healing Potion]|h|r")
Gleich(#bekommen, 0, "ohne Fokus nichts")
feld._fokus = true
ChatEdit_InsertLink("|cffffffff|Hitem:13446::::::::60:::::|h[Major Healing Potion]|h|r")
Gleich(#bekommen, 1, "mit Fokus einmal (beide Haken)"); Gleich(bekommen[1], 13446, "Item")
uhr = uhr + 1
ChatFrameUtil.InsertLink("|Hitem:13510::|h[x]|h")
Gleich(#bekommen, 2, "zweiter Klick"); feld._fokus = false
Gleich(L.ItemAusText("13510"), 13510, "Id getippt")
print("OK haken")

-- 4) GrobListen: Uebersicht, Sprung mit Zurueck, Loeschen mit zwei Klicks (Journal leer: Abgleich gedacht)
for i = #E, 1, -1 do table.remove(E, i) end
RobsHandelDB.nr = RobsHandelDB.nr + 1
local eltern = Attrappe("Eltern")
local p = bereiche.listen[1](eltern)
texte = {}
local okZ = bereiche.listen[2](p, "listen_uebersicht")
local alles = table.concat(texte, "\n")
-- S2d: Arten mit den Woertern der Seite (Wagen / Vorrat / Wunsch) in der Tabelle "Alle Listen"
local artWort = locale == "deDE" and { "Vorrat", "Wagen", "Wunsch", "Alle Listen" } or { "Supply", "Cart", "Wish", "All lists" }
for _, w in ipairs(artWort) do Pruefe(alles:find(w, 1, true), "Art/Tabelle " .. w) end
Pruefe(alles:find("Raidvorrat", 1, true) and alles:find("Billige Flasks", 1, true), "alle Listen in der Tabelle")
texte = {}
bereiche.listen[2](p, "listen_uebersicht", { liste = "L2", item = 13510, von = "kaufen" })
alles = table.concat(texte, "\n")
Pruefe(alles:find("Rohstoff-Offensive Raidstart", 1, true), "Sprung waehlt Liste")
Pruefe(p.editor.zurueck._shown, "Zurueck sichtbar")
p.editor.zurueck._skripte.OnClick(p.editor.zurueck)
Gleich(zurueckGerufen, 1, "Zurueck ruft RH.Grob.Zurueck")
bereiche.listen[2](p, "listen_uebersicht", { liste = "L2" })
n = #E
p.editor.loeschen._skripte.OnClick(p.editor.loeschen)
Gleich(#E, n, "erster Klick schreibt nichts")
p.editor.loeschen._skripte.OnClick(p.editor.loeschen)
Gleich(#E, n + 1, "zweiter Klick loescht"); Gleich(Letzter().op, "loesche_liste", "loesche_liste aus GROB")
print("OK listen")

-- 4b) Speichern in GROB: ein abgelehnter Betrag schreibt nichts; ein Betrag ohne Einheit schreibt erst beim zweiten Enter, nachdem
-- das Feld ihn mit Einheit zeigt (Review 03.12.2026: neuer Posten und Bearbeiten)
for i = #E, 1, -1 do table.remove(E, i) end
bereiche.listen[2](p, "listen_uebersicht", { liste = "L1" })
local ed = p.editor
n = #E
ed.item:SetText("13510"); ed.menge:SetText("3"); ed.limit:SetText("1.234")
ed.limit._skripte.OnEnterPressed(ed.limit)
Gleich(#E, n, "1.234 ohne Einheit: neuer Posten nicht gespeichert")
ed.limit:SetText("1600")
ed.limit._skripte.OnEnterPressed(ed.limit)
Gleich(#E, n, "1600 ohne Einheit: erstes Enter speichert nicht")
Gleich(ed.limit:GetText(), "1.600g 00s", "Feld zeigt den Betrag mit Einheit")
ed.limit._skripte.OnEnterPressed(ed.limit)
Gleich(#E, n + 1, "zweites Enter speichert"); Gleich(Letzter().op, "neu", "neu"); Gleich(Letzter().felder.kauflimit, 16000000, "1600g")
-- Bearbeiten: Kauflimit der Zeile Z1
bereiche.listen[2](p, "listen_uebersicht", { liste = "L1", item = 13446 })
local knopf
for _, z in ipairs(ed.zeilen) do
  for _, k in ipairs(z.knoepfe or {}) do if k.feld == "kauflimit" and z.posten and z.posten.item == 13446 then knopf = k end end
end
Pruefe(knopf, "Knopf Kauflimit Z1")
knopf._skripte.OnClick(knopf)
n = #E
ed.feld:SetText("1,234"); ed.feld._skripte.OnEnterPressed(ed.feld)
Gleich(#E, n, "Bearbeiten: 1,234 abgelehnt")
ed.feld:SetText("12,5"); ed.feld._skripte.OnEnterPressed(ed.feld)
Gleich(#E, n, "Bearbeiten: 12,5 erstes Enter speichert nicht"); Gleich(ed.feld:GetText(), "12g 50s", "Feld mit Einheit")
ed.feld._skripte.OnEnterPressed(ed.feld)
Gleich(#E, n + 1, "Bearbeiten: zweites Enter speichert"); Gleich(Letzter().felder.kauflimit, 125000, "12g 50s")
knopf._skripte.OnClick(knopf); ed.feld:SetText("3g 05s 12c"); ed.feld._skripte.OnEnterPressed(ed.feld)
Gleich(Letzter().felder.kauflimit, 30512, "mit Einheit sofort gespeichert")
print("OK geld speichern")

-- 5) Profile: Vorschau mit da / unterwegs / fehlt, uebernehmen, auffuellen (Journal wieder leer)
for i = #E, 1, -1 do table.remove(E, i) end
RobsHandelDB.nr = RobsHandelDB.nr + 1
local P = RH.GrobProfile
Pruefe(p.profil, "Profil gebaut")
texte = {}
bereiche.listen[2](p, "profile")
alles = table.concat(texte, "\n")
Pruefe(alles:find("Raid Grundbedarf", 1, true), "Vorlage der Klasse gewaehlt")
local s = P.Neu("Rob-Realm")
Gleich(s.klasse, "K1", "Klasse des Charakters")
local r = P.Rechne(s)
Gleich(#r.posten, 3, "drei Posten (Alternative und Farmen)")
local heil = r.posten[1]
Gleich(heil.item, 13446, "Heilung"); Gleich(heil.soll, 10, "5 je Abend x 2 Abende"); Gleich(heil.da, 9, "Bestand live")
Gleich(heil.fehlt, 1, "fehlt"); Gleich(#heil.wahl, 2, "Alternative")
local flask = r.posten[2]
Gleich(flask.unterwegs, 2, "unterwegs aus der Sicht"); Gleich(flask.fehlt, 0, "Flask: 2 soll, 2 unterwegs")
Gleich(r.posten[3].weg, "weg_farmen", "Farmen kostet kein Gold"); Gleich(r.posten[3].soll, 10, "festes Ziel")
Gleich(r.gold, 25000, "Gold fuer Fehlendes")
s.menge[13446] = 15; s.wahl[13446] = 2
r = P.Rechne(s); Gleich(r.posten[1].item, 3928, "Alternative gewaehlt"); Gleich(r.posten[1].fehlt, 11, "15 - 4")
n = #E
local vid = P.Uebernehmen(s)
Gleich(Letzter().op, "neues_profil", "neues_profil")
Gleich(Schluessel(Letzter()), "abende,aktivitaet,besitzer,name,ohne,posten,tid,vorlage", "neues_profil Felder")
Gleich(Letzter().name, "Raid Grundbedarf (Rob)", "Profilname"); Gleich(Letzter().besitzer, "Rob-Realm", "besitzer")
Gleich(Letzter().posten[1].eigen, 1, "Alternative ist eigen"); Gleich(Letzter().posten[1].ziel, 15, "eigene Menge")
Gleich(Letzter().posten[2].eigen, 0, "gerechnet"); Gleich(#Letzter().ohne, 1, "ohne: nicht gewaehltes Item")
Gleich(Schluessel(Letzter().posten[1]), "eigen,item,ziel", "posten Felder")
P.Auffuellen(s)
local wagen = nil
for i = n + 1, #E do if E[i].op == "neue_liste" then wagen = E[i] end end
Pruefe(wagen and wagen.fuer == vid and wagen.zweck == "versorgung" and wagen.typ == "wagen", "Auffuell-Wagen mit fuer")
Gleich(Letzter().op, "neu", "Fehlendes als neu"); Gleich(Letzter().felder.menge, 11, "fehlt 11")
P.Uebernehmen(s); Gleich(Letzter().op, "profil_setze", "zweites Mal profil_setze")
Gleich(Schluessel(Letzter()), "abende,aktivitaet,liste,ohne,posten", "profil_setze Felder")
local vorAuff = #E
P.Auffuellen(s); Gleich(#E, vorAuff, "kein zweiter Zettel, nichts geaendert")
-- neuer Charakter ohne Profil: Klasse aus den Charakterdaten, Vorlage dieser Klasse
s = P.Neu("Neu-Realm"); Gleich(s.klasse, "K3", "neuer Charakter"); Gleich(P.Rechne(s).vorlage.k, "v_k3", "Vorlage K3")
Gleich(P.Rechne(s).posten[1].soll, 8, "a*Abende + r*zw = 3*2 + 1*2")
texte = {}
bereiche.listen[2](p, "profile")
-- ohne Companion: keine Vorlagen, Seite erklaert
RH.daten = { listen = RH.daten.listen }
RH.sicht = nil
texte = {}
P.Neu("Rob-Realm")
bereiche.listen[2](p, "profile")
alles = table.concat(texte, "\n")
Pruefe(alles:find("Programm", 1, true) or alles:find("program", 1, true), "ohne Programm erklaert")
-- ohne Paket ueberhaupt
RH.daten = nil; RH.sicht = nil
texte = {}
bereiche.listen[2](p, "listen_uebersicht")
bereiche.listen[2](p, "profile")
print("OK profile")
for _, x in ipairs(RobsHandelDB.fehler or {}) do print("Fehler: " .. x.was .. ": " .. x.text) end
Pruefe(#(RobsHandelDB.fehler or {}) == 0, "keine gefangenen Fehler")
print("ALLES OK")
'''


@unittest.skipUnless(LUA, "kein lua5.1")
class ListenEditRauch(unittest.TestCase):
    def lauf(self, locale):
        with tempfile.TemporaryDirectory() as ordner:
            skript = Path(ordner) / "rauch.lua"
            skript.write_text(SKRIPT, encoding="utf8")
            r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale], capture_output=True, text=True, timeout=60,
                               encoding="utf8", errors="replace")
        return r

    def test_deutsch(self):
        r = self.lauf("deDE")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALLES OK", r.stdout, r.stdout + r.stderr)

    def test_englisch(self):
        r = self.lauf("enUS")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALLES OK", r.stdout, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
