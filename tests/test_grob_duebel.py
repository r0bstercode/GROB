r"""GROB Duebel-Zaehler (S14): addon\RobsHandel\GrobDuebel.lua (RH.GrobDuebel) und die eigene Freigabe "duebel" in GildeFreigabe.lua.

Struktur (ohne Interpreter): Syntax, keine Globalen (nur RobsHandelDB.duebel ueber eine lokale Tabelle), CreateFrame nur in Baue-Funktionen,
kein OnUpdate, kein SendAddonMessage/Chat (nur RH.Gilde.Sende), Sperre 7 Minuten als Konstante, Texte Deutsch und Englisch mit gleichen
Platzhaltern, nur Schriftzeichen der Spielschrift, keine Klassennamen.
Lua mit dem echten GildeKern.lua (Attrappe tests\daten\gilde_attrappe.lua, mehrere Clients): Sperre, Ueberstehen von /reload,
ohne Freigabe nur der eigene Stand (nichts gesendet), Summe aus den Hoechststaenden je Konto, Kappen schneller Staende, kein Sinken,
Kampfregel (Klick im Kampf zaehlt nicht, Senden wartet bis nach dem Kampf), Nachliefern beim Login, Widerruf, Austritt.
Lua mit kleiner Rahmen-Attrappe: Anzeige in der Titelleiste des Fensters, Klick mit Aufleuchten, blass waehrend der Sperre, Tooltip nur mit
Summe und eigenem Stand (keine Namen), Kampf, Freigabe-Haken mit ehrlichem Tooltip.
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
from tests.test_schriftzeichen_addon import unsichere

DATEI = "GrobDuebel.lua"
PROJEKT = Path(__file__).resolve().parent.parent


class Struktur(unittest.TestCase):
    def test_syntax_und_globale(self):
        roh = text(DATEI)
        p = pruefe(roh)
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})
        self.assertLessEqual(set(p.global_gelesen), {"CreateFrame", "GameTooltip", "GetLocale", "GetServerTime", "InCombatLockdown",
                                                     "IsInInstance", "RobsHandelDB", "issecretvalue", "math", "pairs", "pcall",
                                                     "string", "time", "tonumber", "tostring", "type"})   # kein Tippfehler-Global
        self.assertIn('local SYMBOL_BEGRIFF = "taetigkeit_duebel"', roh)
        kern = ohne_text(roh)
        for auf, zu in ("()", "{}", "[]"):
            self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")
        self.assertNotRegex(kern, r"_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertNotRegex(roh, r'CreateFrame\("\w+", "')
        self.assertEqual(set(re.findall(r"RobsHandelDB\s*\.\s*(\w+)", kern)), set())     # nur ueber db.duebel
        self.assertIn("db.duebel = {}", kern)

    def test_regeln(self):
        kern = ohne_kommentare(text(DATEI))
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"SendAddonMessage|C_ChatInfo|SendChatMessage|C_AuctionHouse|RegisterEvent|\bprint\(|DEFAULT_CHAT_FRAME|"
                                  r"ReloadUI|C_Timer|\b(io|os|loadstring|dofile|require)\s*[.(]")
        self.assertNotRegex(kern, KLASSEN)
        self.assertIn("pcall(G.Sende, MODUL, TYP,", kern)
        self.assertRegex(kern, r"(?m)^local SPERRE = 7 \* 60 ")                      # O8: 7 Minuten, eine Konstante
        teile = funktionen(kern)
        for name, abschnitt in teile:
            if "CreateFrame(" in abschnitt:
                self.assertTrue(name.split(".")[-1].startswith("Baue"), "CreateFrame in " + name)
        self.assertNotIn("CreateFrame", teile[0][1])
        d = dict(teile)
        self.assertLess(d["Zeichne"].index("Kampf()"), d["Zeichne"].index("BaueDuebel("))
        self.assertIn('return false, "kampf"', d["D.Klick"])
        # Anzeige: nur Summe und eigener Stand; keine Liste der Mitglieder nach aussen
        self.assertEqual(sorted(re.findall(r"(?m)^function D\.(\w+)\(", kern)), ["Klick", "Rest", "Stand", "Summe"])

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
        benutzt = set(re.findall(r'\bTF?\("([a-z_]+)"', roh))
        self.assertEqual(benutzt, set(de))
        self.assertEqual(tab["DE"]["titel"], "Dübel-Counter")
        self.assertEqual(tab["EN"]["titel"], "Dübel Counter")                    # der Name bleibt Dübel, auch im Englischen
        self.assertNotIn("oobie", roh)
        self.assertNotIn("oobie", text("GildeFreigabe.lua"))
        self.assertIn("sieht nur du", tab["DE"]["du"])
        self.assertIn("Wieder möglich in %d min", tab["DE"]["wieder"])

    def test_schriftzeichen(self):
        for name in (DATEI, "GildeFreigabe.lua"):
            self.assertEqual(unsichere(text(name)), [], name)

    def test_freigabe_eigene_angabe(self):
        roh = text("GildeFreigabe.lua")
        self.assertIn('GF.EXTRA = { "duebel" }', roh)
        self.assertIn('{ "runden", "rekorde", "preise", "rezepte", "bestand", "listen", "gold" }', roh)   # Module unveraendert
        for sprache, wort in (("DE", "mitliest"), ("EN", "reading the addon messages")):
            start = roh.index("local %s = {" % sprache)
            teil = roh[start:roh.index("\n}", start)]
            self.assertIn("modul_duebel", teil)
            satz = re.search(r'satz_duebel = "([^"]*)"', teil).group(1)
            self.assertIn(wort, satz)


VORSPANN = r'''
local projekt = arg[1]
local A = dofile(projekt .. "/tests/daten/gilde_attrappe.lua")
local function Pruefe(bed, was) if not bed then error("FEHLER: " .. tostring(was), 2) end end
local function Gleich(a, b, was) if a ~= b then error("FEHLER: " .. tostring(was) .. ": " .. tostring(a) .. " ~= " .. tostring(b), 2) end end
local addon = projekt .. "/addon/RobsHandel/"
-- Welt nach dem Start des Zaehlers (START = 03.12.2026), damit der erste Stand eines Absenders nicht gekappt wird
local welt = A.Welt({ realm = "Forever", start = 1796300000 })
local GILDE = "Die Haendler"
local function Neu(name)
  local c = welt:Client({ name = name, gilde = GILDE })
  c:Lade(addon .. "GildeKern.lua")
  c:Lade(addon .. "GildeFreigabe.lua")
  c:Lade(addon .. "GrobDuebel.lua")
  return c
end
local function Duebel(c) return c.RH.GrobDuebel end
local function Stand(c, wer)
  local e = (c.RH.Gilde.Ablage("duebel")[wer] or {})["s"]
  return e and e.n or nil
end
local function Gesendet(c)
  local n = 0
  for _, e in ipairs(welt.protokoll) do
    if e.von == c.voll and string.find(e.text, "duebel^zahl", 1, true) then n = n + 1 end
  end
  return n
end
'''

SKRIPT = VORSPANN + r'''
local rob, tom = Neu("Rob"), Neu("Tom")
local uwe = welt:Client({ name = "Uwe", gilde = GILDE })    -- meldet sich spaeter an
rob:Anmelden(); tom:Anmelden()
welt:Warte(60)
local DR, DT = Duebel(rob), Duebel(tom)
Pruefe(DR and DT, "RH.GrobDuebel fehlt")

-- 1. Sperre: ein Klick je 7 Minuten, je Konto (RobsHandelDB), ohne Freigabe nichts gesendet
Gleich(DR.Stand(), 0, "Anfang")
Gleich(DR.Rest(), 0, "ohne Klick keine Sperre")
Pruefe(DR.Klick() == true, "erster Klick")
Gleich(DR.Stand(), 1, "eins")
local ok, grund = DR.Klick()
Pruefe(ok == false and grund == "sperre", "zweiter Klick gesperrt")
Gleich(DR.Stand(), 1, "bleibt eins")
Gleich(DR.Rest(), 420, "7 Minuten")
welt:Warte(360)
Pruefe(DR.Rest() > 0 and DR.Rest() <= 60, "nach 6 min noch gesperrt: " .. DR.Rest())
Pruefe(DR.Klick() == false, "nach 6 min gesperrt")
welt:Warte(61)
Gleich(DR.Rest(), 0, "nach 7 min frei")
Pruefe(DR.Klick() == true, "Klick nach 7 min")
Gleich(DR.Stand(), 2, "zwei")
local summe, geteilt = DR.Summe()
Pruefe(summe == 2 and geteilt == false, "ohne Freigabe nur der eigene Stand")
welt:Warte(30)
Gleich(Gesendet(rob), 0, "ohne Freigabe nichts gesendet")
Gleich(Stand(tom, rob.voll), nil, "Tom hat nichts")
Gleich(rob.env.RobsHandelDB.duebel.n, 2, "kontoweit in RobsHandelDB")

-- 2. /reload: Stand und Sperre bleiben (Zeitpunkt des letzten Klicks gespeichert)
local rest = DR.Rest()
Pruefe(rest > 0, "noch gesperrt vor dem Neuladen")
rob:Neuladen()
welt:Warte(60)
DR = Duebel(rob)
Gleich(DR.Stand(), 2, "Stand nach /reload")
Pruefe(DR.Rest() > 0 and DR.Rest() <= rest, "Sperre nach /reload")
Pruefe(DR.Klick() == false, "auch nach /reload gesperrt")
-- auch ein anderer Charakter desselben Kontos (gleiche RobsHandelDB) ist gesperrt
Gleich(rob.env.RobsHandelDB.duebel.z + 420 - welt:Zeit(), DR.Rest(), "Rest aus dem gespeicherten Zeitpunkt")

-- 3. Freigabe an (Rob und Tom): der eigene Stand geht als Zahl an die Gilde, Summe aus Hoechststaenden
Pruefe(rob.RH.GildeFreigabe.Setze("duebel", true), "Rob gibt frei")
Pruefe(tom.RH.GildeFreigabe.Setze("duebel", true), "Tom gibt frei")
welt:Warte(30)
Gleich(Gesendet(rob), 1, "beim Einschalten einmal gesendet")
Gleich(Stand(tom, rob.voll), 2, "Tom kennt Robs Stand")
Gleich(DT.Summe(), 2, "Toms Summe = 0 + 2")
Pruefe(select(2, DT.Summe()) == true, "Tom zaehlt mit der Gilde")
welt:Warte(420)
Pruefe(DT.Klick(), "Tom klickt")
welt:Warte(30)
Gleich(DR.Summe(), 3, "Robs Summe = 2 + 1")
Gleich(DT.Summe(), 3, "Toms Summe = 1 + 2")
Pruefe(DR.Klick(), "Rob klickt (Sperre vorbei)")
welt:Warte(30)
Gleich(Stand(tom, rob.voll), 3, "Rob sendet den Stand (3), nicht +1")
Gleich(DT.Summe(), 4, "Summe 4")
local vorher = Gesendet(rob)
welt:Warte(600)
Gleich(Gesendet(rob), vorher, "ohne Klick keine weitere Nachricht")

-- 4. Kappen: ein veraendertes Addon schickt 50; Tom nimmt hoechstens einen Schritt je 7 Minuten an
rob.env.RobsHandelDB.duebel.n = 50
rob.env.RobsHandelDB.duebel.t = welt:Zeit()
Pruefe(DR._intern.SendeJetzt(nil), "gefaelschter Stand gesendet")
welt:Warte(5)
local s = Stand(tom, rob.voll)
Pruefe(s and s >= 3 and s <= 6, "gekappt: " .. tostring(s))     -- 6: mit dem Schritt Guthaben vom ersten Stand
local ET = DT._intern.Empfange
ET(rob.voll, "zahl", { n = 50, t = welt:Zeit() })
Gleich(Stand(tom, rob.voll), s, "sofort danach kein weiterer Schritt")
welt:Warte(420)
ET(rob.voll, "zahl", { n = 50, t = welt:Zeit() })
Gleich(Stand(tom, rob.voll), s + 1, "nach 7 Minuten genau ein Schritt")
-- Stand sinkt nie (hoechster bekannter Stand)
ET(rob.voll, "zahl", { n = 1, t = welt:Zeit() })
Gleich(Stand(tom, rob.voll), s + 1, "kein Sinken")
-- Unsinn wird verworfen
for _, x in ipairs({ { n = -5 }, { n = "abc" }, { n = 1e12 }, { 7 } }) do ET(rob.voll, "zahl", x) end
ET(rob.voll, "anders", { n = 99 })
Gleich(Stand(tom, rob.voll), s + 1, "Unsinn verworfen")
rob.env.RobsHandelDB.duebel.n = 3

-- 5. Erster Stand eines Absenders hoechstens so gross, wie seit dem Start moeglich; Summe je Konto (Hoechststand)
welt:Gilde(GILDE):Dazu("Ida"); welt:Gilde(GILDE):Dazu("Ivo"); welt:Gilde(GILDE):Dazu("Eva")
local grenze = math.floor((welt:Zeit() - DT._intern.START) / 420) + 1
ET("Eva-Forever", "zahl", { n = 1000000, t = welt:Zeit(), kt = "KEVA" })
Gleich(Stand(tom, "Eva-Forever"), grenze, "erster Stand gekappt auf die Zeit seit dem Start")
local basis = DT.Summe()
ET("Ida-Forever", "zahl", { n = 5, t = welt:Zeit(), kt = "K9" })
ET("Ivo-Forever", "zahl", { n = 3, t = welt:Zeit(), kt = "K9" })     -- zweiter Charakter desselben Kontos
Gleich(DT.Summe(), basis + 5, "ein Konto zaehlt einmal (Hoechststand 5, nicht 8)")
-- eigenes Konto ueber einen anderen Charakter zaehlt nicht doppelt
ET("Ivo-Forever", "zahl", { n = 4, t = welt:Zeit(), kt = tom.RH.Gilde.Konto() })
Gleich(DT.Summe(), basis + 5, "eigenes Konto nur ueber den eigenen Stand")

-- 6. Kampfregel: Klick im Kampf zaehlt nicht; ein geplanter Stand wartet bis nach dem Kampf
welt:Warte(420)
tom:Kampf(true)
local okK, grundK = DT.Klick()
Pruefe(okK == false and grundK == "kampf", "Klick im Kampf")
tom:Kampf(false)
vorher = Gesendet(tom)
Pruefe(DT.Klick(), "Klick vor dem Kampf")
tom:Kampf(true)
welt:Warte(120)
Gleich(Gesendet(tom), vorher, "im Kampf nichts gesendet")
Gleich(Stand(rob, tom.voll), 1, "Rob hat noch den alten Stand")
tom:Kampf(false)
welt:Warte(30)
Gleich(Gesendet(tom), vorher + 1, "nach dem Kampf genau einmal gesendet")
Gleich(Stand(rob, tom.voll), 2, "Rob hat Toms neuen Stand")

-- 7. Login: Uwe meldet sich an; der Abgleich des Kerns liefert Robs und Toms Stand nach (auch ohne Uwes Freigabe gespeichert)
uwe:Lade(addon .. "GildeKern.lua"); uwe:Lade(addon .. "GildeFreigabe.lua"); uwe:Lade(addon .. "GrobDuebel.lua")
uwe:Anmelden()
welt:Warte(180)
Gleich(Stand(uwe, rob.voll), 3, "Robs Stand nachgeliefert")
Gleich(Stand(uwe, tom.voll), 2, "Toms Stand nachgeliefert")
local DU = Duebel(uwe)
local su, gu = DU.Summe()
Pruefe(su == 0 and gu == false, "ohne eigene Freigabe zaehlt nur der eigene Stand")
Pruefe(uwe.RH.GildeFreigabe.Setze("duebel", true), "Uwe gibt frei")
Gleich(DU.Summe(), 5, "mit Freigabe: 0 + 3 + 2")

-- 8. Freigabe aus: Widerruf, bei den anderen faellt der Stand weg; man selbst sieht nur den eigenen
Pruefe(tom.RH.GildeFreigabe.Setze("duebel", false), "Tom schaltet aus")
welt:Warte(30)
Gleich(Stand(rob, tom.voll), nil, "Toms Stand bei Rob widerrufen")
Gleich(Stand(uwe, tom.voll), nil, "Toms Stand bei Uwe widerrufen")
local st, gt = DT.Summe()
Pruefe(st == 2 and gt == false, "Tom sieht nur den eigenen Stand: " .. tostring(st))
vorher = Gesendet(tom)
welt:Warte(420)
Pruefe(DT.Klick(), "Tom klickt ohne Freigabe")
welt:Warte(30)
Gleich(Gesendet(tom), vorher, "ohne Freigabe nichts gesendet")

-- 9. Austritt: wer die Gilde verlaesst, zaehlt nicht mehr mit
Pruefe(Stand(uwe, rob.voll) == 3, "vor dem Austritt")
rob:Verlasse()
welt:Warte(60)
Gleich(Stand(uwe, rob.voll), nil, "Rob nach dem Austritt weg")
Gleich(DU.Summe(), 0, "Uwes Summe ohne Rob")
local sr, gr = DR.Summe()
Pruefe(sr == 3 and gr == false, "Rob ohne Gilde: nur der eigene Stand")

for _, c in ipairs({ rob, tom, uwe }) do
  Gleich(#c.fehler, 0, "keine Fehler bei " .. c.name .. ": " .. table.concat(c.fehler, " | "))
end
print("ALLES OK")
'''

# Anzeige im Kopf: kleine Rahmen-Attrappe (Muster tests\test_gilde_freigabe.py), echte GrobBausteine.lua, Kopf und Gilde als Ersatz.
OBERFLAECHE = r'''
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
    elseif k == "SetDesaturated" then return function(self, d) self._blass = d end
    elseif k == "SetAlpha" then return function(self, a) self._alpha = a end
    elseif k == "SetTexture" then return function(self, p) self._bild = p end
    elseif k == "SetTextColor" then return function(self, r, g, b) self._farbe = { r, g, b } end
    elseif k:match("^[a-z_]") then return nil
    elseif k:match("^Create") then return function() return Attrappe(k) end end
    return function() return nil end
  end })
end
local jetzt = 1796400000
local kampf = false
CreateFrame = function() return Attrappe("Frame") end
GetLocale = function() return locale end
GetTime = function() return 100 end
time = function() return jetzt end
GetServerTime = function() return jetzt end
date = os.date
InCombatLockdown = function() return kampf end
UnitName = function() return "Rob" end
GetRealmName = function() return "Forever" end
SlashCmdList = {}
local zeilen = {}
GameTooltip = Attrappe("Tooltip")
GameTooltip.SetOwner = function(self, o) self._owner = o; zeilen = {} end
GameTooltip.SetText = function(self, s) zeilen = { s } end
GameTooltip.AddLine = function(self, s) table.insert(zeilen, s) end
GameTooltip.IsOwned = function(self, o) return self._owner == o end

local RH = {}
assert(loadfile(ordner .. "/Kern.lua"))("RobsHandel", RH)
local spaeter = {}
RH.Spaeter = function(s, f) table.insert(spaeter, { s = s, f = f }) end
for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "GrobSymbole.lua" }) do assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH) end
RobsHandelDB = {}

-- Ersatz fuer Grob.lua (nur der Platz in der Titelleiste, RH.Grob.TitelZusatz) und GildeKern.lua
local titel = { zusatz = Attrappe("Titelleiste") }
titel.zusatz._shown = false
local gezeichnet = 0
local titelZeichne = nil
RH.Grob = { TitelZusatz = function(f) titelZeichne = f end, Plane = function() end }
local function ZeichneTitel()
  gezeichnet = gezeichnet + 1
  if titelZeichne then titelZeichne(titel.zusatz) end
end
local ablage, gesendet = {}, {}
RH.Gilde = {
  Aktiv = function() return true end, Name = function() return "Die Haendler" end,
  Ablage = function(m) ablage[m] = ablage[m] or {}; return ablage[m] end,
  Lege = function(m, a, k, e) local t = RH.Gilde.Ablage(m); t[a] = t[a] or {}; t[a][k] = e; return true end,
  Konto = function() return "KROB" end, Ich = function(n) return n == "Rob-Forever" end,
  Registriere = function() return true end,
  Sende = function(m, typ, d, an) table.insert(gesendet, { m = m, typ = typ, d = d, an = an }); return true end,
}
assert(loadfile(ordner .. "/GildeFreigabe.lua"))("RobsHandel", RH)
assert(loadfile(ordner .. "/GrobDuebel.lua"))("RobsHandel", RH)
local de = locale == "deDE"
local D = RH.GrobDuebel

-- 1. Zeichnen des Fensters belegt den Platz in der Titelleiste: Symbol und Zahl, sichtbar (angemeldet schon beim Laden)
Pruefe(titelZeichne ~= nil, "bei RH.Grob.TitelZusatz angemeldet")
ZeichneTitel()
local z = titel.zusatz
Pruefe(z._shown, "Platz in der Titelleiste sichtbar")
local k = z.duebel
Pruefe(k and k.bild and k.zahl and k.leuchten, "gebaut")
Gleich(k.bild._bild, "Interface\\Icons\\INV_Misc_Herb_10", "Ersatzsymbol bis zum Eintrag im Symbolsatz")
Gleich(k.zahl:GetText(), "0", "Zahl 0")
Pruefe(not k.bild._blass, "nicht blass ohne Sperre")
local alt = k
ZeichneTitel()
Pruefe(z.duebel == alt, "kein neuer Rahmen beim Zeichnen")

-- 2. Klick: zaehlt, leuchtet kurz, danach blass; Tooltip ohne Freigabe "nur fuer dich"
k._skripte.OnClick(k)
Gleich(D.Stand(), 1, "Klick zaehlt")
Gleich(k.zahl:GetText(), "1", "Zahl 1")
Pruefe(k.leuchten._shown, "leuchtet")
Pruefe(k.bild._blass and k.bild._alpha < 1, "blass waehrend der Sperre")
for _, x in ipairs(spaeter) do if x.s < 1 then x.f() end end
Pruefe(not k.leuchten._shown, "Leuchten nur kurz")
k._skripte.OnClick(k)
Gleich(D.Stand(), 1, "zweiter Klick in der Sperre zaehlt nicht")
Gleich(#gesendet, 0, "ohne Freigabe nichts gesendet")
k._skripte.OnEnter(k)
local tipp = table.concat(zeilen, "\n")
Pruefe(tipp:find(de and "Dübel-Counter" or "Dübel Counter", 1, true), "Titel: " .. tipp)
Pruefe(tipp:find(de and "höchstens alle 7 Minuten" or "at most every 7 minutes", 1, true), "Regel")
Pruefe(tipp:find(de and "Du: 1 (sieht nur du)" or "You: 1 (only you see this)", 1, true), "eigener Stand")
Pruefe(tipp:find(de and "Wieder möglich in 7 min" or "Possible again in 7 min", 1, true), "Sperre")
Pruefe(tipp:find(de and "Zählt nur für dich" or "Counts only for you", 1, true), "ohne Freigabe nur fuer dich")

-- 3. Mit Freigabe: Summe je Konto, keine Namen im Tooltip
Pruefe(RH.GildeFreigabe.Setze("duebel", true), "Freigabe an")
local E = D._intern.Empfange
E("Tomas-Forever", "zahl", { n = 5, kt = "KTOM" })
E("Tomalt-Forever", "zahl", { n = 3, kt = "KTOM" })
E("Uwe-Forever", "zahl", { n = 2 })
ZeichneTitel()
Gleich(k.zahl:GetText(), "8", "Summe 1 + 5 + 2")
k._skripte.OnEnter(k)
tipp = table.concat(zeilen, "\n")
Pruefe(tipp:find(de and "Gilde gesamt: 8" or "Guild total: 8", 1, true), "Summe im Tooltip: " .. tipp)
Pruefe(tipp:find(de and "Du: 1" or "You: 1", 1, true), "eigener Stand im Tooltip")
for _, name in ipairs({ "Tomas", "Tomalt", "Uwe", "5", "3" }) do Pruefe(not tipp:find(name, 1, true), "kein Einzelstand/Name: " .. name) end
k._skripte.OnLeave(k)

-- 4. Nach der Sperre: nicht mehr blass, Tooltip "jetzt moeglich"
jetzt = jetzt + 420
ZeichneTitel()
Pruefe(not k.bild._blass and k.bild._alpha == 1, "nach der Sperre normal")
k._skripte.OnEnter(k)
Pruefe(table.concat(zeilen, "\n"):find(de and "Jetzt möglich" or "Possible now", 1, true), "jetzt moeglich")

-- 5. Kampf: kein Zeichnen, Klick wirkungslos
kampf = true
local vorher = k.zahl:GetText()
k._skripte.OnClick(k)
Gleich(D.Stand(), 1, "kein Klick im Kampf")
Pruefe(D._intern.Zeichne(z) == false, "kein Zeichnen im Kampf")
kampf = false
k._skripte.OnClick(k)
Gleich(D.Stand(), 2, "nach dem Kampf wieder")
Gleich(k.zahl:GetText(), "9", "Zahl sofort neu")

-- 6. Freigabe-Reiter: eigener Haken "Duebel-Counter" mit ehrlichem Tooltip
local p = RH.GildeFreigabe.Baue(Attrappe("Seite"))
RH.GildeFreigabe.Zeichne(p)
local h = p.module.duebel
Pruefe(h, "Haken duebel")
Pruefe(h.haken._shown, "angehakt")
Pruefe(p.wahl.duebel == nil, "keine Fall-Ansicht fuer duebel")
h._skripte.OnEnter(h)
local ft = table.concat(zeilen, "\n")
Pruefe(ft:find(de and "mitliest" or "reading the addon messages", 1, true), "ehrlicher Tooltip: " .. ft)
h._skripte.OnClick(h)
Pruefe(not RH.GildeFreigabe.Darf("duebel"), "Klick schaltet aus")
Gleich(gesendet[#gesendet].typ, "widerruf", "Widerruf beim Ausschalten")
Gleich(gesendet[#gesendet].m, "duebel", "Widerruf duebel")
ZeichneTitel()
Gleich(k.zahl:GetText(), "2", "ohne Freigabe nur der eigene Stand")

-- 7. Erster Stand eines Mitglieds gibt einen Schritt Guthaben: n, 10 s spaeter n+1 angenommen, gleich danach n+2 nicht
local function NeuStand() return ablage.duebel["Neu-Forever"].s.n end
E("Neu-Forever", "zahl", { n = 4, t = jetzt, kt = "KNEU" })
Gleich(NeuStand(), 4, "erster Stand angenommen")
jetzt = jetzt + 10
E("Neu-Forever", "zahl", { n = 5, t = jetzt, kt = "KNEU" })
Gleich(NeuStand(), 5, "Klick gleich nach dem ersten Stand angenommen (ein Schritt Guthaben)")
E("Neu-Forever", "zahl", { n = 6, t = jetzt, kt = "KNEU" })
Gleich(NeuStand(), 5, "zweiter schneller Schritt gekappt")
jetzt = jetzt + 420
E("Neu-Forever", "zahl", { n = 6, t = jetzt, kt = "KNEU" })
Gleich(NeuStand(), 6, "nach der Sperre wieder ein Schritt")
print("ALLES OK")
'''


@unittest.skipUnless(LUA, "kein lua5.1")
class DuebelLua(unittest.TestCase):
    def lauf(self, skript, *args):
        with tempfile.TemporaryDirectory() as ordner:
            pfad = Path(ordner) / "duebel.lua"
            pfad.write_text(skript, encoding="utf8")
            r = subprocess.run([str(LUA), str(pfad)] + list(args), capture_output=True, text=True, timeout=120, encoding="utf8",
                               errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALLES OK", r.stdout, r.stdout + r.stderr)

    def test_gilde_mit_echtem_kern(self):
        self.lauf(SKRIPT, str(PROJEKT).replace("\\", "/"))

    def test_oberflaeche_deutsch(self):
        self.lauf(OBERFLAECHE, str(QUELLE), "deDE")

    def test_oberflaeche_englisch(self):
        self.lauf(OBERFLAECHE, str(QUELLE), "enUS")


if __name__ == "__main__":
    unittest.main()
