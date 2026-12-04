r"""GROB Gilde, Freigabe (GS12): addon\RobsHandel\GildeFreigabe.lua (RH.GildeFreigabe).

Struktur (ohne Interpreter): keine Globalen (nur RobsHandelDB.gildeFreigabe), CreateFrame nur in Baue-Funktionen, kein OnUpdate,
kein SendAddonMessage (nur RH.Gilde.Sende), Texte Deutsch und Englisch mit gleichen Platzhaltern, keine Klassennamen, feste Modulliste.
Lua (mit lua5.1, sonst uebersprungen): Vorgabe alles aus, Modulschalter, Teilangaben der Runden (Standard wie Farmanalyse 6.1),
Fall-fuer-Fall-Zurueckhalten, Widerruf ueber RH.Gilde.Sende (auch ohne GildeKern; nicht angenommen -> gemerkt und
nachgeholt), Freigabe je Gilde (Umzug der alten kontoweiten Ablage), Kampfsperre, Rueckrufe, Oberflaeche mit
Fall-fuer-Fall-Liste und Blaettern.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import KLASSEN, QUELLE, funktionen, ohne_kommentare, sprachtabelle, text
from tests.test_listen_edit import LUA

DATEI = "GildeFreigabe.lua"


class GildeFreigabeStruktur(unittest.TestCase):
    def test_syntax_und_globale(self):
        roh = text(DATEI)
        p = pruefe(roh)
        self.assertEqual(set(p.global_geschrieben), set())
        kern = ohne_text(roh)
        for auf, zu in ("()", "{}", "[]"):
            self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|\bcontinue\b|\bgoto\b")
        self.assertNotRegex(kern, r"_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertNotRegex(roh, r'CreateFrame\("\w+", "')
        self.assertNotRegex(roh, r"(?m)^do\b")                                 # keine freistehenden do...end-Bloecke

    def test_regeln(self):
        kern = ohne_kommentare(text(DATEI))
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"SendAddonMessage|C_ChatInfo|SendChatMessage|C_AuctionHouse|RH\.daten|RegisterEvent")
        self.assertNotRegex(kern, KLASSEN)
        self.assertNotIn("Template", kern)                                     # Haken ohne Vorlage
        teile = funktionen(kern)
        for name, abschnitt in teile:
            if "CreateFrame(" in abschnitt:
                self.assertTrue(name.split(".")[-1].startswith("Baue"), "CreateFrame in " + name)
        self.assertNotIn("CreateFrame", teile[0][1])
        self.assertIn('G.Sende, modul, "widerruf", { m = modul, k = k }', kern)
        self.assertIn('{ "runden", "rekorde", "preise", "rezepte", "bestand", "listen", "gold" }', kern)
        d = dict(teile)
        for f in ("GF.Setze", "GF.SetzeAngabe", "GF.Zurueckhalten"):
            self.assertIn("if Kampf() then", d[f], f)
        self.assertIn("if Kampf() then", d["GF.Zeichne"])

    def test_texte_beide_sprachen(self):
        roh = text(DATEI)
        de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
        self.assertEqual(sorted(de), sorted(en))
        tab = {}
        for name in ("DE", "EN"):
            start = roh.index("local %s = {" % name)
            ende = roh.index("\n}", start)
            tab[name] = dict(re.findall(r'(?m)^\s*([a-z_]+)\s*=\s*"((?:[^"\\]|\\.)*)"', roh[start:ende]))
        for k in de:
            self.assertEqual(re.findall(r"%[a-z]", tab["DE"][k]), re.findall(r"%[a-z]", tab["EN"][k]), k)
        for m in ("runden", "rekorde", "preise", "rezepte", "bestand", "listen", "gold"):
            self.assertIn("modul_" + m, de)
            self.assertIn("satz_" + m, de)
        for a in ("gold_h", "ertrag", "dauer", "items", "gebiet"):
            self.assertIn("angabe_" + a, de)
        self.assertIn("nicht garantiert", tab["DE"]["warnung"])
        self.assertIn("cannot be guaranteed", tab["EN"]["warnung"])
        benutzt = {k for k in re.findall(r'\bTF?\("([a-z_]+)"', roh) if not k.endswith("_")}   # "modul_" .. m oben geprueft
        self.assertLessEqual(benutzt, set(de))


SKRIPT = r'''
local ordner, locale = arg[1], arg[2]
local function Pruefe(bed, was) if not bed then error("FEHLER: " .. tostring(was), 2) end end
local function Gleich(a, b, was) if a ~= b then error("FEHLER: " .. tostring(was) .. ": " .. tostring(a) .. " ~= " .. tostring(b), 2) end end
local function Attrappe(name)
  local o = { _name = name, _shown = true, _skripte = {}, _an = true }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then return function(self, s) self._text = s end
    elseif k == "GetText" then return function(self) return self._text end
    elseif k == "SetScript" then return function(self, w, f) self._skripte[w] = f end
    elseif k == "Show" then return function(self) self._shown = true end
    elseif k == "Hide" then return function(self) self._shown = false end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "IsVisible" then return function(self) return self._shown end
    elseif k == "Enable" then return function(self) self._an = true end
    elseif k == "Disable" then return function(self) self._an = false end
    elseif k:match("^[a-z_]") then return nil
    elseif k:match("^Create") then return function() return Attrappe(k) end end
    return function() return nil end
  end })
end
local jetzt = 1800000000
local kampf = false
CreateFrame = function() return Attrappe("Frame") end
GetLocale = function() return locale end
GetTime = function() return 100 end
GameTooltip = Attrappe("Tooltip")
InCombatLockdown = function() return kampf end
time = function() return jetzt end
date = os.date
SlashCmdList = {}
UnitName = function() return "Rob" end
GetRealmName = function() return "Realm" end
C_Item = { GetItemNameByID = function(i) if i == 13446 then return "Major Healing Potion" end end }

local RH = {}
assert(loadfile(ordner .. "/Kern.lua"))("RobsHandel", RH)
RH.Spaeter = function() end
for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua" }) do assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH) end

-- 0) GildeFreigabe vor dem Laden der Ablage und ohne GildeKern: alles aus, nichts bricht
RobsHandelDB = nil
assert(loadfile(ordner .. "/GildeFreigabe.lua"))("RobsHandel", RH)
local GF = RH.GildeFreigabe
Pruefe(GF, "RH.GildeFreigabe fehlt")
Gleich(#GF.MODULE, 7, "Module")
for _, m in ipairs(GF.MODULE) do Pruefe(GF.Darf(m) == false, "ohne Ablage aus " .. m) end
Pruefe(GF.Setze("runden", true) == false, "ohne Ablage nicht setzbar")
RobsHandelDB = {}
local ok0, grund0 = GF.Setze("runden", true)
Pruefe(ok0 == false and grund0 == "gilde", "ohne Gilde (kein Kern) nicht setzbar")
Pruefe(RobsHandelDB.gildeFreigabe == nil, "ohne Gilde nichts angelegt")
-- Kern mit Gilde, aber ohne Sende: setzbar, Widerruf wird gemerkt
local gilde = "Die Haendler"
RH.Gilde = { Name = function() return gilde end }
Pruefe(GF.Setze("runden", true) == true, "ohne Sende setzbar")
Pruefe(GF.Setze("runden", false) == true, "ohne Sende aus (Widerruf still)")
Gleich(RobsHandelDB.gildeFreigabe[gilde].offen.runden["*"], "*", "Widerruf gemerkt")
print("OK ohne Kern")

-- 0b) Alte kontoweite Ablage wird einmalig in die aktuelle Gilde uebernommen
RobsHandelDB = { gildeFreigabe = { module = { preise = true }, angaben = { runden = { items = true } },
                                   zurueck = { preise = { ["2589"] = { k = 2589, t = 5 } } } } }
gilde = nil
Pruefe(not GF.Darf("preise"), "alte Ablage ohne Gilde: aus")
Pruefe(RobsHandelDB.gildeFreigabe.module ~= nil, "ohne Gilde nicht umgezogen")
gilde = "Die Haendler"
Pruefe(GF.Darf("preise") and not GF.Darf("preise", 2589), "umgezogen: preise an, 2589 gehalten")
local fg = RobsHandelDB.gildeFreigabe
Pruefe(fg.module == nil and fg.angaben == nil and fg.zurueck == nil, "alte Schluessel weg")
Pruefe(fg[gilde].module.preise == true and fg[gilde].angaben.runden.items == true, "in der Gilde")
gilde = "Andere Gilde"
Pruefe(not GF.Darf("preise") and not GF.An("preise"), "andere Gilde: aus")
Pruefe(GF.Setze("gold", true), "gold in anderer Gilde")
Pruefe(GF.Darf("gold"), "gold an (andere Gilde)")
gilde = "Die Haendler"
Pruefe(not GF.Darf("gold") and GF.Darf("preise"), "je Gilde getrennt")
gilde = nil
for _, m in ipairs(GF.MODULE) do Pruefe(GF.Darf(m) == false, "ohne Gilde alles aus " .. m) end
print("OK je Gilde")

-- 0c) Widerruf nicht angenommen: gemerkt und spaeter nachgeholt
gilde = "Die Haendler"
RobsHandelDB = {}
local annehmen, aktiv, versuche = false, false, {}
RH.Gilde = { Name = function() return gilde end, Aktiv = function() return aktiv end,
             Sende = function(modul, typ, daten) table.insert(versuche, { modul, daten.k }); return annehmen end }
Pruefe(GF.Setze("preise", true) and GF.Setze("bestand", true), "an")
Pruefe(GF.Zurueckhalten("bestand", 13446, true), "halten")
Pruefe(GF.Setze("preise", false), "aus")
local of = RobsHandelDB.gildeFreigabe[gilde].offen
Gleich(of.bestand["13446"], 13446, "Fall offen"); Gleich(of.preise["*"], "*", "Modul offen")
Gleich(GF.Nachholen(), 0, "nicht aktiv: nichts")
aktiv, annehmen = true, true
local vorher = #versuche
-- naechste Aenderung holt nach
Pruefe(GF.SetzeAngabe("runden", "items", true), "Aenderung")
Gleich(#versuche, vorher + 2, "beide nachgeholt")
Pruefe(RobsHandelDB.gildeFreigabe[gilde].offen == nil, "nichts mehr offen")
-- Wiedereinschalten verwirft den offenen Modul-Widerruf; Wiederfreigeben den offenen Fall
annehmen = false
Pruefe(GF.Setze("bestand", false), "bestand aus (nicht angenommen)")
vorher = #versuche
Pruefe(GF.Setze("bestand", true), "bestand wieder an")
Gleich(#versuche, vorher, "verworfener Widerruf wird nicht mehr versucht")
Pruefe(RobsHandelDB.gildeFreigabe[gilde].offen == nil, "Modul-Widerruf verworfen")
Pruefe(GF.Zurueckhalten("bestand", 2589, true), "2589 halten (nicht angenommen)")
Pruefe(RobsHandelDB.gildeFreigabe[gilde].offen.bestand["2589"] == 2589, "offen")
Pruefe(GF.Zurueckhalten("bestand", 2589, false), "2589 frei")
Pruefe(RobsHandelDB.gildeFreigabe[gilde].offen == nil, "Fall-Widerruf verworfen")
-- Ereignis: nachholen kurz verzoegert ueber RH.Spaeter
Pruefe(GF.Zurueckhalten("bestand", 2590, true), "2590 halten (nicht angenommen)")
local geplant = {}
RH.Spaeter = function(s, f) table.insert(geplant, f) end
annehmen = true
for _, f in ipairs(RH.ereignisse["GUILD_ROSTER_UPDATE"] or {}) do f() end
for _, f in ipairs(RH.ereignisse["PLAYER_GUILD_UPDATE"] or {}) do f() end
Gleich(#geplant, 1, "einmal geplant")
vorher = #versuche
geplant[1]()
Gleich(#versuche, vorher + 1, "nachgeholt"); Gleich(versuche[#versuche][2], 2590, "k")
Pruefe(RobsHandelDB.gildeFreigabe[gilde].offen == nil, "leer")
for _, f in ipairs(RH.ereignisse["GUILD_ROSTER_UPDATE"] or {}) do f() end
Gleich(#geplant, 1, "ohne Offenes nichts geplant")
RH.Spaeter = function() end
print("OK Nachholen")

-- Attrappe RH.Gilde.Sende
local gesendet = {}
RH.Gilde = { Name = function() return gilde end, Sende = function(modul, typ, daten, an) table.insert(gesendet, { modul = modul, typ = typ, daten = daten, an = an }); return true end }
local function Letzte() return gesendet[#gesendet] end
local aenderungen = {}
GF.BeiAenderung(function(art, modul, wer, an) table.insert(aenderungen, { art, modul, wer, an }) end)

-- 1) Vorgabe: alles aus
RobsHandelDB = {}
for _, m in ipairs(GF.MODULE) do
  Pruefe(GF.Darf(m) == false, "Vorgabe aus " .. m); Pruefe(GF.Darf(m, "x") == false, "Vorgabe aus mit Schluessel " .. m)
  Pruefe(GF.An(m) == false, "An aus " .. m)
end
Pruefe(GF.Darf("unbekannt") == false, "unbekanntes Modul")
for _, a in ipairs({ "gold_h", "ertrag", "dauer", "items", "gebiet" }) do Pruefe(GF.Angabe("runden", a) == false, "Angabe bei Modul aus " .. a) end
Pruefe(RobsHandelDB.gildeFreigabe == nil, "Lesen legt nichts an")

-- 2) Modul an: Darf, Teilangaben mit Standard wie 6.1
Pruefe(GF.Setze("runden", true), "runden an")
Gleich(#gesendet, 0, "Einschalten sendet nichts")
Pruefe(GF.Darf("runden") and GF.Darf("runden", "r1"), "runden darf")
Pruefe(GF.Darf("gold") == false, "gold bleibt aus")
Pruefe(GF.Angabe("runden", "gold_h") and GF.Angabe("runden", "ertrag") and GF.Angabe("runden", "dauer"), "Standard an")
Pruefe(not GF.Angabe("runden", "items") and not GF.Angabe("runden", "gebiet"), "Standard aus")
Pruefe(not GF.Angabe("runden", "route"), "unbekannte Angabe")
Pruefe(not GF.Angabe("gold", "gold_h"), "Angabe fremdes Modul")
Pruefe(GF.SetzeAngabe("runden", "gebiet", true), "gebiet an")
Pruefe(GF.SetzeAngabe("runden", "gold_h", false), "gold_h aus")
Pruefe(GF.Angabe("runden", "gebiet") and not GF.Angabe("runden", "gold_h"), "Angaben gesetzt")
Pruefe(GF.SetzeAngabe("runden", "route", true) == false, "unbekannte Angabe nicht setzbar")
Pruefe(GF.SetzeAngabe("gold", "gold_h", true) == false, "Angabe fremdes Modul nicht setzbar")
Gleich(#gesendet, 0, "Angaben senden keinen Widerruf")

-- 3) Zurueckhalten: Widerruf je Fall, Darf je Schluessel, Zahlen und Texte gleich
Pruefe(GF.Zurueckhalten("runden", "r1", true, "Scholomance 03.12."), "r1 halten")
Gleich(Letzte().modul, "runden", "Widerruf Modul"); Gleich(Letzte().typ, "widerruf", "Widerruf Typ")
Gleich(Letzte().daten.m, "runden", "Widerruf m"); Gleich(Letzte().daten.k, "r1", "Widerruf k"); Gleich(Letzte().an, nil, "an GUILD")
Pruefe(GF.Darf("runden") and not GF.Darf("runden", "r1") and GF.Darf("runden", "r2"), "Darf je Schluessel")
local n = #gesendet
Pruefe(GF.Zurueckhalten("runden", "r1", true), "nochmal halten")
Gleich(#gesendet, n, "kein doppelter Widerruf")
Pruefe(GF.Zurueckhalten("runden", "*", true) == false, "* ist kein Fall")
Pruefe(GF.Zurueckhalten("runden", nil, true) == false, "nil ist kein Fall")
Pruefe(GF.Zurueckhalten("runden", {}, true) == false, "Tabelle ist kein Fall")
Pruefe(GF.Zurueckhalten("quatsch", "a", true) == false, "unbekanntes Modul")
Pruefe(GF.Zurueckhalten("bestand", 13446, true), "Item halten bei Modul aus")
Gleich(#gesendet, n, "Modul aus: kein Widerruf (nichts geteilt)")
Pruefe(GF.Setze("bestand", true), "bestand an")
Pruefe(not GF.Darf("bestand", 13446) and not GF.Darf("bestand", "13446") and GF.Darf("bestand", 2589), "Zahl und Text gleich")
jetzt = jetzt + 60
Pruefe(GF.Zurueckhalten("listen", "L1", true), "Liste halten")
local z = GF.Zurueckgehalten()
Gleich(#z, 3, "drei Faelle")
Gleich(z[1].modul, "listen", "neueste zuerst"); Gleich(z[2].modul, "runden", "dann Modulreihenfolge"); Gleich(z[3].k, 13446, "Original-Schluessel")
Gleich(z[2].text, "Scholomance 03.12.", "Text bleibt")

-- 4) Wieder freigeben
Pruefe(GF.Zurueckhalten("runden", "r1", false), "r1 frei")
Pruefe(GF.Darf("runden", "r1"), "r1 darf wieder")
Gleich(#GF.Zurueckgehalten(), 2, "zwei Faelle")
local a = aenderungen[#aenderungen]
Gleich(a[1], "fall", "Rueckruf art"); Gleich(a[2], "runden", "Rueckruf modul"); Gleich(a[3], "r1", "Rueckruf k"); Gleich(a[4], true, "Rueckruf wieder an")

-- 5) Modul aus: Widerruf "*"
n = #gesendet
Pruefe(GF.Setze("runden", false), "runden aus")
Gleich(#gesendet, n + 1, "ein Widerruf"); Gleich(Letzte().daten.k, "*", "Widerruf alles"); Gleich(Letzte().daten.m, "runden", "m")
Pruefe(not GF.Darf("runden") and not GF.Angabe("runden", "dauer"), "aus")
Pruefe(GF.Setze("runden", false), "nochmal aus"); Gleich(#gesendet, n + 1, "kein doppelter Widerruf")
Pruefe(GF.Setze("runden", true), "wieder an"); Pruefe(GF.Angabe("runden", "gebiet") and not GF.Angabe("runden", "gold_h"), "Angaben bleiben")
Pruefe(GF.Setze("unbekannt", true) == false, "unbekanntes Modul")

-- 6) Sende wirft: Freigabe geht trotzdem
RH.Gilde.Sende = function() error("kaputt") end
Pruefe(GF.Setze("runden", false), "aus trotz Fehler in Sende"); Pruefe(not GF.Darf("runden"), "aus")
RH.Gilde.Sende = function(modul, typ, daten, an) table.insert(gesendet, { modul = modul, typ = typ, daten = daten, an = an }); return true end
print("OK Regeln")

-- 7) Kampf: nichts aendert sich
kampf = true
n = #gesendet
local ok, grund = GF.Setze("gold", true); Pruefe(not ok and grund == "kampf", "Setze im Kampf")
ok, grund = GF.SetzeAngabe("runden", "items", true); Pruefe(not ok and grund == "kampf", "Angabe im Kampf")
ok, grund = GF.Zurueckhalten("bestand", 2589, true); Pruefe(not ok and grund == "kampf", "Zurueckhalten im Kampf")
Pruefe(not GF.Darf("gold") and GF.Darf("bestand", 2589), "nichts geaendert"); Gleich(#gesendet, n, "nichts gesendet")
kampf = false
print("OK Kampf")

-- 8) Oberflaeche: bauen, zeichnen, klicken, blaettern
local de = locale == "deDE"
local rufe = {}
RH.GildeRunden = {
  Eigene = function()
    return { { id = "r1", art = "farm", zone = "Winterspring", t = jetzt - 100, geteilt = jetzt - 100 },
             { id = "r2", art = "farm", t = jetzt - 200, privat = true },
             { k = "r3", text = "Scholomance 03.12." } }
  end,
  Zurueckhalten = function(k, ja) table.insert(rufe, { "halten", k, ja }); return GF.Zurueckhalten("runden", k, ja, "Runde " .. k) end,
  Teile = function(k) table.insert(rufe, { "teile", k }); return true end,
}
RH.GildeTeilen = {
  Faelle = function(modul)
    if modul ~= "bestand" then return nil end
    local aus = { { schluessel = 13446, item = 13446 } }
    for i = 1, 11 do table.insert(aus, { k = 1000 + i, text = "Ding " .. i }) end
    return aus
  end,
}
local eltern = Attrappe("Seite")
local p = GF.Baue(eltern)
Pruefe(GF.Baue(eltern) == p, "einmal gebaut")
RH.GrobZeichne = function() GF.Zeichne(p) end
Pruefe(GF.Zeichne(p) == true, "Zeichne")
Pruefe(p.titel:GetText():find("Die Haendler", 1, true), "Gilde im Titel")
Pruefe(p.einleitung:GetText():find("GROB", 1, true), "Hinweis Login")
Pruefe(p.module.bestand.haken._shown, "bestand angehakt"); Pruefe(not p.module.gold.haken._shown, "gold nicht")
Pruefe(not p.module.runden.haken._shown, "runden aus")
Pruefe(p.module.runden.angaben.gebiet._an == false, "Angaben gesperrt, wenn runden aus")
Pruefe(p.warnung:GetText():find(de and "nicht garantiert" or "cannot be guaranteed", 1, true), "Warnung")
-- Ansicht Runden (Vorgabe): drei eigene Runden
Pruefe(p.faelle[1]._shown and p.faelle[2]._shown and p.faelle[3]._shown and not p.faelle[4]._shown, "drei Runden")
Pruefe(p.faelle[1].name:GetText():find("Winterspring", 1, true), "Runden-Text " .. tostring(p.faelle[1].name:GetText()))
Gleich(p.faelle[3].name:GetText(), "Scholomance 03.12.", "Text von Eigene")
Pruefe(p.faelle[1].haken.haken._shown, "r1 geteilt = Haken")
Pruefe(not p.faelle[2].haken.haken._shown, "r2 privat = kein Haken")
Gleich(p.faelle[2].rechts:GetText(), de and "privat" or "private", "privat rechts")
Pruefe(p.hinweis:GetText():find(de and "aus" or "off", 1, true), "Hinweis Modul aus")
-- privat teilen bei Modul aus: Meldung, kein Teile
p.faelle[2].haken._skripte.OnClick(p.faelle[2].haken)
Gleich(#rufe, 0, "kein Teile bei Modul aus")
Pruefe(p.meldung:GetText() ~= "", "Meldung erst an")
-- Klick auf Modul runden
p.module.runden._skripte.OnClick(p.module.runden)
Pruefe(GF.Darf("runden") and p.module.runden.haken._shown, "Klick schaltet an")
Gleich(p.meldung:GetText(), "", "Meldung weg")
Pruefe(p.module.runden.angaben.gebiet._an == true and p.module.runden.angaben.gebiet.haken._shown, "Angabe frei und an")
p.module.runden.angaben.items._skripte.OnClick(p.module.runden.angaben.items)
Pruefe(GF.Angabe("runden", "items"), "Klick Angabe")
-- r1 zurueckhalten ueber RH.GildeRunden.Zurueckhalten, dann wieder teilen
local n = #gesendet
p.faelle[1].haken._skripte.OnClick(p.faelle[1].haken)
Gleich(rufe[#rufe][1], "halten", "Runden-Zurueckhalten"); Gleich(rufe[#rufe][3], true, "ja")
Pruefe(not GF.Darf("runden", "r1") and not p.faelle[1].haken.haken._shown, "r1 gehalten")
Gleich(#gesendet, n + 1, "Widerruf r1"); Gleich(Letzte().daten.k, "r1", "k r1")
p.faelle[2].haken._skripte.OnClick(p.faelle[2].haken)
Gleich(rufe[#rufe][1], "teile", "privat teilen"); Gleich(rufe[#rufe][2], "r2", "r2")
p.faelle[1].haken._skripte.OnClick(p.faelle[1].haken)
Gleich(rufe[#rufe][3], false, "r1 frei"); Pruefe(GF.Darf("runden", "r1"), "r1 darf")
-- Ansicht Bestand: Itemname, gehaltenes Item ohne Haken, Blaettern
p.wahl.bestand._skripte.OnClick(p.wahl.bestand)
Pruefe(p.wahl.bestand.wahl._shown and not p.wahl.runden.wahl._shown, "Auswahl markiert")
Gleich(p.faelle[1].name:GetText(), "Major Healing Potion", "Itemname")
Pruefe(not p.faelle[1].haken.haken._shown, "13446 gehalten")
Pruefe(p.faelle[2].haken.haken._shown and p.faelle[8]._shown, "andere geteilt, volle Seite")
Pruefe(p.vor._shown and p.seitenText:GetText() == "1/2", "zwei Seiten " .. tostring(p.seitenText:GetText()))
p.vor._skripte.OnClick(p.vor)
Gleich(p.seitenText:GetText(), "2/2", "Seite 2")
Pruefe(p.faelle[4]._shown and not p.faelle[5]._shown, "vier Zeilen auf Seite 2")
Gleich(p.faelle[4].name:GetText(), "Ding 11", "letzte Zeile")
n = #gesendet
p.faelle[4].haken._skripte.OnClick(p.faelle[4].haken)
Pruefe(not GF.Darf("bestand", 1011), "1011 gehalten"); Gleich(#gesendet, n + 1, "Widerruf"); Gleich(Letzte().daten.k, 1011, "k Zahl")
Gleich(GF.Zurueckgehalten()[1].text, "Ding 11", "Text in der Ablage")
-- Rekorde: keine Einzelfaelle; fehlende Quelle; leere Quelle
p.wahl.rekorde._skripte.OnClick(p.wahl.rekorde)
Pruefe(p.leer._shown and not p.faelle[1]._shown, "rekorde leer")
Pruefe(p.leer:GetText():find(de and "Einzelfälle" or "single cases", 1, true), "Rekorde-Satz")
p.wahl.gold._skripte.OnClick(p.wahl.gold)
Gleich(p.leer:GetText(), de and "Keine Fälle." or "No cases.", "gold leer")
local gt = RH.GildeTeilen
RH.GildeTeilen = nil
p.wahl.preise._skripte.OnClick(p.wahl.preise)
Pruefe(p.leer:GetText():find(de and "Gilden-Teil" or "guild part", 1, true), "Quelle fehlt")
RH.GildeTeilen = { Faelle = function() error("kaputt") end }
GF.Zeichne(p)
Pruefe(p.leer._shown, "Quelle kaputt")
RH.GildeTeilen = gt
-- Ansicht Zurueckgehalten: alle Module, Haken setzen gibt frei
p.wahl.gehalten._skripte.OnClick(p.wahl.gehalten)
local zahl = #GF.Zurueckgehalten()
Gleich(p.wahl.gehalten.text:GetText(), (de and "Gehalten (%d)" or "Held back (%d)"):format(zahl), "Zahl im Knopf")
Pruefe(p.faelle[1]._shown and not p.faelle[1].haken.haken._shown, "gehalten ohne Haken")
local fall = p.faelle[1].fall
p.faelle[1].haken._skripte.OnClick(p.faelle[1].haken)
Pruefe(GF.Darf(fall.modul, fall.k), "Haken gibt frei")
Gleich(#GF.Zurueckgehalten(), zahl - 1, "einer weniger")
for i = 1, 9 do GF.Zurueckhalten("rezepte", "rz" .. i, true) end
GF.Zeichne(p)
Pruefe(p.vor._shown, "gehalten blaettert")
-- ohne Gilde: alles gesperrt, Hinweis
gilde = nil
GF.Zeichne(p)
Pruefe(p.module.bestand._an == false and not p.module.bestand.haken._shown, "ohne Gilde gesperrt und aus")
Pruefe(not p.faelle[1]._shown, "keine Faelle ohne Gilde")
Pruefe(p.hinweis:GetText():find(de and "keiner Gilde" or "not in a guild", 1, true), "Hinweis ohne Gilde")
gilde = "Die Haendler"
GF.Zeichne(p)
-- im Kampf: Klick aendert nichts, Zeichnen wartet
kampf = true
p.module.gold._skripte.OnClick(p.module.gold)
Pruefe(not GF.Darf("gold"), "Klick im Kampf wirkungslos")
Pruefe(GF.Zeichne(p) == false, "kein Zeichnen im Kampf")
kampf = false
for _, f in ipairs(RH.ereignisse["PLAYER_REGEN_ENABLED"] or {}) do f() end
print("OK Oberflaeche")

-- 9) Je Gilde gespeichert
Pruefe(type(RobsHandelDB.gildeFreigabe[gilde].module) == "table" and RobsHandelDB.gildeFreigabe[gilde].module.runden == true, "Ablage")
Pruefe(RobsHandelDB.gildeFreigabe.module == nil, "nichts kontoweit")
print("ALLES OK")
'''


@unittest.skipUnless(LUA, "kein lua5.1")
class GildeFreigabeLua(unittest.TestCase):
    def lauf(self, locale):
        with tempfile.TemporaryDirectory() as ordner:
            skript = Path(ordner) / "freigabe.lua"
            skript.write_text(SKRIPT, encoding="utf8")
            return subprocess.run([str(LUA), str(skript), str(QUELLE), locale], capture_output=True, text=True, timeout=60,
                                  encoding="utf8", errors="replace")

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
