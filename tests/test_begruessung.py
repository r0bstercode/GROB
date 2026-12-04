r"""Begruessung im Spiel (IN3, IN4): addon\RobsHandel\GrobBegruessung.lua, der Haken in Grob.lua, handel\begruessung.py und die
Uebernahme in die Einrichtung (handel\einrichtung.py, handel\fenster\einrichtungseiten.py).

Struktur (ohne Interpreter): Syntax, keine Globalen, CreateFrame nur in Baue-Funktionen, kein OnUpdate, Texte Deutsch und Englisch mit
gleichen Schluesseln und Platzhaltern, nur Schriftzeichen der Spielschrift, keine Klassennamen, die Adresse als eine Konstante.
Lua mit Rahmen-Attrappe und echtem Kern.lua: Erkennung neu/bestand, erstes Oeffnen nur ausserhalb des AH und nicht im Kampf, vier
Seiten mit "Später", Antworten mit Zeitstempel, Kampf und AH blenden aus und holen nach, "/grob hallo", Status verbunden.
Python: Antworten lesen (auch kaputte), Vorschlag, Vorbelegung der Einrichtung, eine vorhandene einstellungen.toml gewinnt.
"""

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from handel import begruessung, einrichtung, konfig as konfigm
from handel.fenster import einrichtungseiten as es
from tests import hilfe
from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_einrichtung import ROBSHANDEL_TEXT, baue_spiel
from tests.test_grob_fenster import KLASSEN, QUELLE, funktionen, ohne_kommentare, sprachtabelle, text
from tests.test_listen_edit import LUA
from tests.test_schriftzeichen_addon import unsichere

DATEI = "GrobBegruessung.lua"
PROJEKT = Path(__file__).resolve().parent.parent

MIT_ANTWORTEN = ROBSHANDEL_TEXT.rstrip().rstrip("}") + """["begruessung"] = {
["v"] = 1, ["stand"] = "fertig", ["zeit"] = 1796400300, ["gezeigt"] = 1796400000,
["zweck"] = "handel", ["zweckZeit"] = 1796400100,
["reserve"] = 5000000, ["reserveZeit"] = 1796400200,
["programm"] = "nein", ["programmZeit"] = 1796400300,
},
}
"""


# ---------------------------------------------------------------------------
# Struktur der Lua-Datei
# ---------------------------------------------------------------------------

class Struktur(unittest.TestCase):
    def test_syntax_und_globale(self):
        roh = text(DATEI)
        p = pruefe(roh)
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})
        self.assertLessEqual(set(p.feld_geschrieben), {"RobsHandelDB", "SlashCmdList"})
        kern = ohne_text(roh)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")
        self.assertNotRegex(roh, r'CreateFrame\("\w+", "')                       # keine benannten Rahmen (keine Globalen)
        self.assertEqual(set(re.findall(r"RobsHandelDB\s*\.\s*(\w+)", kern)), set())   # nur ueber db.begruessung

    def test_regeln(self):
        kern = ohne_kommentare(text(DATEI))
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"SendAddonMessage|SendChatMessage|C_AuctionHouse|RegisterEvent|ReloadUI|C_Timer|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]")
        self.assertNotRegex(kern, KLASSEN)
        teile = funktionen(kern)
        for name, abschnitt in teile:
            if "CreateFrame(" in abschnitt:
                self.assertTrue(name.split(".")[-1].startswith("Baue"), "CreateFrame in " + name)
        d = dict(teile)
        # Kampfregel und AH: Zeigen prueft den Kampf vor dem Bauen; das erste Oeffnen nur ausserhalb des AH und nur bei "neu"
        self.assertLess(d["B.Zeige"].index("Kampf()"), d["B.Zeige"].index("pcall(BaueFenster)"))
        self.assertIn('a.stand ~= "neu" or AmAH() or Kampf()', d["B.BeimOeffnen"])
        self.assertIn("if not f or Kampf() then", d["Zeichne"])
        # Die Adresse steht als EINE Konstante oben (IN7: die Seite der neuesten Fassung auf GitHub), kein Platzhalter mehr
        self.assertEqual(len(re.findall(r"github\.com", kern)), 1)
        self.assertNotIn("noch offen", kern)
        self.assertRegex(kern, r'(?m)^local PROGRAMM_ADRESSE = "github\.com/r0bstercode/GROB/releases/latest"$')
        # Status verbunden aus derselben Quelle wie der Kopf
        self.assertIn("pcall(GB.CompanionLage)", d["B.Verbunden"])
        self.assertIn('RH.LF("kopf_daten_von"', d["Zeichne"])

    def test_haken_in_grob_lua(self):
        grob = ohne_kommentare(text("Grob.lua"))
        zeige = dict(funktionen(grob))["RH.GrobZeige"]
        self.assertIn('RH.Sicher("GROB Begruessung", RH.GrobBegruessung.BeimOeffnen)', zeige)
        self.assertLess(zeige.index("Zeichne()"), zeige.index("RH.GrobBegruessung"))
        self.assertEqual(grob.count("GrobBegruessung"), 3)                           # nur dieser Haken

    def test_texte_beide_sprachen(self):
        roh = text(DATEI)
        tab, ende = {}, 0
        for name in ("DE", "EN"):
            start = roh.index("local %s = {" % name)
            ende = roh.index("\n}", start)
            tab[name] = dict(re.findall(r'(?m)^\s*([a-z_0-9]+)\s*=\s*"((?:[^"\\]|\\.)*)"', roh[start:ende]))
            self.assertEqual(len(tab[name]), len(sprachtabelle(roh, name) + re.findall(r'(?m)^\s*[a-z_]*\d[a-z_0-9]*\s*=\s*"', roh[start:ende])))
        de = set(tab["DE"])
        self.assertEqual(de, set(tab["EN"]))
        for k in de:
            self.assertEqual(re.findall(r"%[a-z]", tab["DE"][k]), re.findall(r"%[a-z]", tab["EN"][k]), k)
        code = ohne_kommentare(roh[ende:])                                          # alles nach den Tabellen
        benutzt = set(re.findall(r'"([a-z_0-9]+)"', code)) | {"titel_%d" % i for i in range(1, 5)} | {"text_%d" % i for i in range(1, 5)}
        self.assertEqual(de - benutzt, set())                                        # kein toter Text
        self.assertIn('T("titel_" .. seite)', code)
        self.assertIn("0 = keine", tab["DE"]["text_3"])
        self.assertIn("Eiserne Reserve", tab["DE"]["titel_3"])
        self.assertIn("iron reserve", tab["EN"]["titel_3"].lower())                 # Wortlaut wie KaufLage.lua / reserve.py
        self.assertIn("automatisiert nichts im Spiel", tab["DE"]["text_4"])          # ehrlich (Plan Abschnitt 5)
        self.assertIn("GROB-Setup.exe", tab["DE"]["adresse"])
        self.assertNotIn("adresse_offen", tab["DE"])
        for name in ("DE", "EN"):
            for k, t in tab[name].items():
                self.assertNotRegex(t, r"\b(Companion|Tool|RobsHandel)\b", k)

    def test_schriftzeichen(self):
        self.assertEqual(unsichere(text(DATEI)), [])


# ---------------------------------------------------------------------------
# Lua mit Rahmen-Attrappe und echtem Kern.lua
# ---------------------------------------------------------------------------

SKRIPT = r'''
local ordner, locale = arg[1], arg[2]
local de = locale == "deDE"
local function Pruefe(bed, was) if not bed then error("FEHLER: " .. tostring(was), 2) end end
local function Gleich(a, b, was) if a ~= b then error("FEHLER: " .. tostring(was) .. ": " .. tostring(a) .. " ~= " .. tostring(b), 2) end end
local function Attrappe(name)
  local o = { _name = name, _shown = true, _skripte = {} }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then return function(self, s) self._text = s end
    elseif k == "GetText" then return function(self) return self._text end
    elseif k == "SetScript" then return function(self, w, f) self._skripte[w] = f end
    elseif k == "HookScript" then return function(self, w, f) self._skripte["haken" .. w] = f end
    elseif k == "Show" then return function(self) self._shown = true end
    elseif k == "Hide" then return function(self) self._shown = false end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "SetTextColor" then return function(self, r, g, b) self._farbe = { r, g, b } end
    elseif k == "HighlightText" then return function(self, a, b) self._markiert = not (a == 0 and b == 0) end
    elseif k == "ClearFocus" then return function(self) self._fokusWeg = true end
    elseif k:match("^[a-z_]") then return nil
    elseif k:match("^Create") then return function() return Attrappe(k) end end
    return function() return nil end
  end })
end
local jetzt = 1796400000
local kampf = false
local modus = "normal"
local gedruckt = {}
CreateFrame = function(art) return Attrappe(art or "Frame") end
UIParent = Attrappe("UIParent")
GetLocale = function() return locale end
GetTime = function() return 100 end
time = function() return jetzt end
date = os.date
InCombatLockdown = function() return kampf end
local strg = false
IsControlKeyDown = function() return strg end
print = function(s) table.insert(gedruckt, tostring(s)) end
local quelle = assert(io.open(ordner .. "/GrobBegruessung.lua", "rb")):read("*a")

local spaeter = {}
local grobAufrufe = {}
local function Lade(db, daten, ersatzAdresse)
  RobsHandelDB, RobsHandelDaten = db, daten
  SlashCmdList = { ROBSHANDELGROB = function(t) table.insert(grobAufrufe, t) end }
  spaeter, gedruckt = {}, {}
  local RH = {}
  assert(loadfile(ordner .. "/Kern.lua"))("RobsHandel", RH)
  RH.Spaeter = function(s, f) table.insert(spaeter, { s = s, f = f }) end
  for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "GrobSymbole.lua", "ListenEdit.lua" }) do
    assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
  end
  RH.Grob = { Modus = function() return modus, nil end }
  local q = quelle
  if ersatzAdresse then
    q = string.gsub(q, "github%.com/r0bstercode/GROB/releases/latest", ersatzAdresse)
  end
  assert(loadstring(q, "GrobBegruessung.lua"))("RobsHandel", RH)
  for _, f in ipairs(RH.ereignisse.ADDON_LOADED) do f("RobsHandel") end
  return RH
end
local function Ereignis(RH, name) for _, f in ipairs(RH.ereignisse[name] or {}) do f() end end
local function Nachholen() local l = spaeter; spaeter = {}; for _, x in ipairs(l) do x.f() end end

-- 1. Neu: leere Ablage -> Stand "neu"; am AH und im Kampf startet nichts; ausserhalb beim ersten Oeffnen
local RH = Lade(nil, nil)
local B = RH.GrobBegruessung
Gleich(RobsHandelDB.begruessung.stand, "neu", "frische Ablage ist neu")
modus = "ah"
Pruefe(not B.BeimOeffnen(), "am AH nicht")
Pruefe(not B.Offen(), "am AH nicht gezeigt")
modus = "normal"
kampf = true
Pruefe(not B.BeimOeffnen(), "im Kampf nicht")
Gleich(B._intern.Fenster(), nil, "im Kampf nichts gebaut")
kampf = false
Gleich(RobsHandelDB.begruessung.stand, "neu", "noch nicht gezeigt")
Pruefe(B.BeimOeffnen(), "erstes Oeffnen zeigt")
local f = B._intern.Fenster()
Pruefe(B.Offen(), "offen")
Gleich(RobsHandelDB.begruessung.stand, "gezeigt", "Stand gezeigt")
Gleich(RobsHandelDB.begruessung.gezeigt, jetzt, "Zeitpunkt gezeigt")
Gleich(f.titel:GetText(), de and "Willkommen bei GROB" or "Welcome to GROB", "Seite 1")
Gleich(f.nummer:GetText(), "1/4", "Seitenzahl")
Pruefe(f.text:GetText():find(de and "/grob hallo" or "/grob welcome", 1, true), "Befehl genannt")
Pruefe(f.klein:GetText():find(de and "Gilde › Freigabe" or "Guild › Sharing", 1, true), "Gilde ein Satz: " .. f.klein:GetText())
Pruefe(not f.zurueck._shown, "kein Zurueck auf Seite 1")
local alt = f
B.Schliesse()
Pruefe(not B.Offen(), "X schliesst")
Pruefe(gedruckt[1] and gedruckt[1]:find(de and "/grob hallo" or "/grob welcome", 1, true), "sagt einmal, wie es wiederkommt")
Pruefe(not B.BeimOeffnen(), "kommt nie wieder von selbst")

-- 2. Durch die Seiten: Wahl, Reserve (falsch, richtig), Programm, Fertig
Pruefe(B.Zeige(1), "/grob hallo zeigt wieder")
Pruefe(B._intern.Fenster() == alt, "kein neuer Rahmen")
f.weiter._skripte.OnClick(f.weiter)
Gleich(B._intern.Seite(), 2, "Seite 2")
Pruefe(f.wahl[1]._shown and f.wahl[2]._shown, "zwei Wahlen")
Gleich(f.wahl[1].text:GetText(), de and "Ordnung (Standard)" or "Order (default)", "Standard zuerst")
f.wahl[2]._skripte.OnClick(f.wahl[2])
Gleich(RobsHandelDB.begruessung.zweck, "handel", "Zweck gemerkt")
Gleich(RobsHandelDB.begruessung.zweckZeit, jetzt, "mit Zeitstempel")
Pruefe(f.wahl[2].wahl._shown and not f.wahl[1].wahl._shown, "gewaehlt markiert")
f.weiter._skripte.OnClick(f.weiter)
Gleich(B._intern.Seite(), 3, "Seite 3")
Pruefe(f.feld._shown, "Feld fuer die Reserve")
Gleich(f.feld:GetText(), "", "noch keine Reserve")
f.feld:SetText("viel")
f.weiter._skripte.OnClick(f.weiter)
Gleich(B._intern.Seite(), 3, "falsche Eingabe bleibt")
Pruefe(f.fehler._shown and f.fehler:GetText() ~= "", "Fehler steht da")
Gleich(RobsHandelDB.begruessung.reserve, nil, "nichts gemerkt")
f.feld:SetText("500")
jetzt = jetzt + 10
f.feld._skripte.OnEnterPressed(f.feld)
Gleich(B._intern.Seite(), 4, "Enter geht weiter")
Gleich(RobsHandelDB.begruessung.reserve, 5000000, "500 Gold")
Gleich(RobsHandelDB.begruessung.reserveZeit, jetzt, "Reserve mit Zeitstempel")
Gleich(f.titel:GetText(), de and "GROB-Programm dazu?" or "Add the GROB program?", "Seite 4")
Pruefe(f.status:GetText():find(de and "nicht verbunden" or "not connected", 1, true), "ohne Daten nicht verbunden")
Pruefe(f.adresseText:GetText():find("GROB-Setup.exe", 1, true), "Hinweis auf GROB-Setup.exe")
Pruefe(f.adresse._shown, "Kopierfeld mit der Adresse")
Gleich(f.adresse:GetText(), "github.com/r0bstercode/GROB/releases/latest", "feste Adresse im Feld")
Pruefe(f.text:GetText():find(de and "Ohne Programm" or "Without the program", 1, true), "ehrlich mit und ohne")
f.zurueck._skripte.OnClick(f.zurueck)
Gleich(B._intern.Seite(), 3, "zurueck")
Pruefe(f.feld:GetText():find("500g", 1, true), "Reserve wieder im Feld: " .. tostring(f.feld:GetText()))
f.spaeter._skripte.OnClick(f.spaeter)
Gleich(B._intern.Seite(), 4, "Später ueberspringt")
Gleich(RobsHandelDB.begruessung.reserve, 5000000, "Später aendert nichts")
f.wahl[2]._skripte.OnClick(f.wahl[2])
Gleich(RobsHandelDB.begruessung.programm, "nein", "Programm: nein")
Gleich(f.weiter.text:GetText(), de and "Fertig" or "Done", "letzte Seite: Fertig")
f.weiter._skripte.OnClick(f.weiter)
Pruefe(not B.Offen(), "Fertig schliesst")
Gleich(RobsHandelDB.begruessung.stand, "fertig", "Stand fertig")

-- 3. Kampf und AH: ausblenden und danach wieder auf derselben Seite
B.Zeige(2)
kampf = true
Ereignis(RH, "PLAYER_REGEN_DISABLED")
Pruefe(not B.Offen(), "im Kampf weg")
Pruefe(not B._intern.Zeichne(), "im Kampf kein Zeichnen")
kampf = false
Ereignis(RH, "PLAYER_REGEN_ENABLED")
Nachholen()
Pruefe(B.Offen(), "nach dem Kampf wieder da")
Gleich(B._intern.Seite(), 2, "dieselbe Seite")
Ereignis(RH, "AUCTION_HOUSE_SHOW")
Pruefe(not B.Offen(), "am AH weg")
Ereignis(RH, "AUCTION_HOUSE_CLOSED")
Nachholen()
Pruefe(B.Offen(), "nach dem AH wieder da")
kampf = true
gedruckt = {}
B.Schliesse()
Pruefe(not B.Zeige(1), "Befehl im Kampf zeigt nicht")
Pruefe(gedruckt[1] and gedruckt[1]:find(de and "nach dem Kampf" or "after combat", 1, true), "sagt: nach dem Kampf")
kampf = false
Ereignis(RH, "PLAYER_REGEN_ENABLED")
Nachholen()
Pruefe(B.Offen(), "kommt nach dem Kampf")
B.Schliesse()

-- 4. Wer GROB schon benutzt: Stand "bestand", nichts ungefragt; "/grob hallo" geht, andere Befehle gehen an /grob
for _, db in ipairs({ { geladen = 1796300000 }, { nr = 12 }, { grob = { bereich = "lager" } }, { grob = { punkt = "CENTER" } } }) do
  RH = Lade(db, nil)
  B = RH.GrobBegruessung
  Gleich(RobsHandelDB.begruessung.stand, "bestand", "vorhandene Daten erkannt")
  Pruefe(not B.BeimOeffnen(), "keine Begruessung ungefragt")
end
grobAufrufe = {}
SlashCmdList.ROBSHANDELGROB("ah")
SlashCmdList.ROBSHANDELGROB("")
Gleich(#grobAufrufe, 2, "andere Befehle unveraendert an /grob")
Gleich(grobAufrufe[1], "ah", "Text weitergegeben")
Pruefe(not B.Offen(), "noch zu")
SlashCmdList.ROBSHANDELGROB(" Hallo ")
Pruefe(B.Offen(), "/grob hallo zeigt")
B.Schliesse()
SlashCmdList.ROBSHANDELGROB("welcome")
Pruefe(B.Offen(), "/grob welcome zeigt")
Gleich(#grobAufrufe, 2, "hallo/welcome nicht an /grob")
Gleich(RobsHandelDB.begruessung.stand, "bestand", "Befehl laesst den Stand")
-- vorhandener Stand bleibt beim naechsten Laden
RH = Lade({ geladen = 1, begruessung = { stand = "neu" } }, nil)
Gleich(RobsHandelDB.begruessung.stand, "neu", "Erkennung nur einmal")

-- 5. Verbunden: frische Daten vom Programm; alte Daten "nicht verbunden (letzte ...)"
RH = Lade({}, { schema = 1, erzeugt = jetzt - 60, quittung = 0, empfehlungen = {}, tooltip = {} })
B = RH.GrobBegruessung
Pruefe(B.Verbunden(), "frisch: verbunden")
B.Zeige(4)
f = B._intern.Fenster()
Pruefe(f.status:GetText():find(de and "verbunden (Daten vom Programm" or "connected (Program data from", 1, true), "Status: " .. f.status:GetText())
RH = Lade({}, { schema = 1, erzeugt = jetzt - 3 * 3600, quittung = 0, empfehlungen = {}, tooltip = {} })
B = RH.GrobBegruessung
Pruefe(not B.Verbunden(), "alt: nicht verbunden")
B.Zeige(4)
f = B._intern.Fenster()
Pruefe(f.status:GetText():find(de and "nicht verbunden (letzte" or "not connected (last", 1, true), "Status alt: " .. f.status:GetText())

-- 6. Mit echter Adresse: Kopierfeld, schon markiert; Tippen aendert sie nicht
RH = Lade({}, nil, "https://example.invalid/GROB-Setup.exe")
B = RH.GrobBegruessung
B.Zeige(4)
f = B._intern.Fenster()
Pruefe(f.adresse._shown, "Kopierfeld da")
Gleich(f.adresse:GetText(), "https://example.invalid/GROB-Setup.exe", "Adresse im Feld")
Pruefe(f.adresseText:GetText():find(de and "Strg+C" or "Ctrl+C", 1, true), "Hinweis Strg+C")
f.adresse:SetText("x")
f.adresse._skripte.OnTextChanged(f.adresse, true)
Gleich(f.adresse:GetText(), "https://example.invalid/GROB-Setup.exe", "Adresse kommt zurueck")
Pruefe(f.adresse._markiert, "markiert")
-- Strg+C gibt den Fokus ab (sonst tippt man nach dem Kopieren ins Feld); andere Tasten nicht; Enter und Fokusverlust raeumen auf
f.adresse._fokusWeg = nil
f.adresse._skripte.OnKeyDown(f.adresse, "C")
f.adresse._skripte.OnKeyUp(f.adresse, "C")
Pruefe(not f.adresse._fokusWeg, "C ohne Strg behaelt den Fokus")
strg = true
f.adresse._skripte.OnKeyDown(f.adresse, "C")
strg = false                                  -- Strg schon losgelassen, bevor C hochkommt
f.adresse._skripte.OnKeyUp(f.adresse, "C")
Pruefe(f.adresse._fokusWeg, "nach Strg+C Fokus weg")
f.adresse._fokusWeg = nil
f.adresse._skripte.OnKeyUp(f.adresse, "W")
Pruefe(not f.adresse._fokusWeg, "kein haengender Merker")
f.adresse._skripte.OnEnterPressed(f.adresse)
Pruefe(f.adresse._fokusWeg, "Enter gibt den Fokus ab")
f.adresse._skripte.OnEditFocusLost(f.adresse)
Pruefe(not f.adresse._markiert, "Markierung weg, wenn der Fokus geht")

-- 7. Kampf endet, waehrend das AH offen ist: erst nach dem AH wieder da, nie nach einem spaeteren Kampf
RH = Lade({}, nil)
B = RH.GrobBegruessung
B.Zeige(2)
kampf = true
Ereignis(RH, "PLAYER_REGEN_DISABLED")
Pruefe(not B.Offen(), "Kampf: zu")
modus = "ah"
kampf = false
Ereignis(RH, "PLAYER_REGEN_ENABLED")
Nachholen()
Pruefe(not B.Offen(), "am AH nicht")
modus = "normal"
kampf = true
Ereignis(RH, "PLAYER_REGEN_DISABLED")
kampf = false
Ereignis(RH, "PLAYER_REGEN_ENABLED")
Nachholen()
Pruefe(not B.Offen(), "spaeterer Kampf oeffnet nichts ungefragt")
Ereignis(RH, "AUCTION_HOUSE_CLOSED")
Nachholen()
Pruefe(B.Offen(), "nach dem AH wieder da")
Gleich(B._intern.Seite(), 2, "dieselbe Seite")
B.Schliesse()
Ereignis(RH, "AUCTION_HOUSE_CLOSED")
Nachholen()
Pruefe(not B.Offen(), "nur einmal")
print = io.write
io.write("ALLES OK\n")
'''


@unittest.skipUnless(LUA, "kein lua5.1")
class BegruessungLua(unittest.TestCase):
    def lauf(self, locale):
        with tempfile.TemporaryDirectory() as ordner:
            pfad = Path(ordner) / "begruessung.lua"
            pfad.write_text(SKRIPT, encoding="utf8")
            r = subprocess.run([str(LUA), str(pfad), str(QUELLE).replace("\\", "/"), locale], capture_output=True, text=True,
                               timeout=120, encoding="utf8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALLES OK", r.stdout, r.stdout + r.stderr)

    def test_deutsch(self):
        self.lauf("deDE")

    def test_englisch(self):
        self.lauf("enUS")


# ---------------------------------------------------------------------------
# Python: Antworten lesen und uebernehmen
# ---------------------------------------------------------------------------

class Antworten(unittest.TestCase):
    def test_aus_db(self):
        db = {"begruessung": {"v": 1, "stand": "fertig", "zweck": "handel", "zweckZeit": 10, "reserve": 5000000, "reserveZeit": 20,
                              "programm": "ja", "programmZeit": 30, "zeit": 30}}
        a = begruessung.aus_db(db)
        self.assertEqual((a["stand"], a["zweck"], a["reserve_kupfer"], a["programm"]), ("fertig", "handel", 5000000, "ja"))
        v = begruessung.vorschlag(db=db)
        self.assertEqual((v["reserve_kupfer"], v["zweck"], v["programm"], v["zeit"]), (5000000, "handel", "ja", 30))
        self.assertIn("Begrüßung im Spiel", v["herkunft"])
        self.assertEqual(begruessung.vorschlag(db={"begruessung": {"reserve": 0, "reserveZeit": 5}})["reserve_kupfer"], 0)   # 0 = keine

    def test_ohne_oder_kaputt(self):
        self.assertIsNone(begruessung.aus_db(None))
        self.assertIsNone(begruessung.aus_db({}))
        self.assertIsNone(begruessung.vorschlag(db={"begruessung": {"stand": "bestand"}}))       # Bestand ohne Antworten
        self.assertIsNone(begruessung.vorschlag(db={"begruessung": {"stand": "neu", "zeit": 1}}))
        kaputt = {"begruessung": {"zweck": "alles", "reserve": -5, "programm": True, "stand": 3}}
        a = begruessung.aus_db(kaputt)
        self.assertEqual((a["zweck"], a["reserve_kupfer"], a["programm"], a["stand"]), (None, None, None, None))
        self.assertIsNone(begruessung.vorschlag(db=kaputt))
        for r in (True, 10 ** 10 + 1, "500", 1.5):
            self.assertIsNone(begruessung.aus_db({"begruessung": {"reserve": r}})["reserve_kupfer"], r)
        self.assertEqual(begruessung.aus_db({"begruessung": {"reserve": 5000000.0}})["reserve_kupfer"], 5000000)

    def test_datei_lesen(self):
        ordner = hilfe.neuer_ordner("begruessung")
        self.addCleanup(shutil.rmtree, ordner, True)
        self.assertIsNone(begruessung.lies(ordner))                                          # keine Datei
        (ordner / "RobsHandel.lua").write_text("RobsHandelDB = { kaputt", encoding="utf8")
        self.assertIsNone(begruessung.lies(ordner))
        (ordner / "RobsHandel.lua").write_text(MIT_ANTWORTEN, encoding="utf8")
        v = begruessung.vorschlag(ordner)
        self.assertEqual((v["reserve_kupfer"], v["zweck"], v["programm"], v["zeit"]), (5000000, "handel", "nein", 1796400300))

    def test_abweichungen(self):
        k = konfigm.aus_text(einrichtung.setze_reserve(hilfe.grund_text(), 120000))
        self.assertEqual(begruessung.abweichungen({"reserve_kupfer": 120000}, k), [])
        self.assertEqual(begruessung.abweichungen({"reserve_kupfer": 5000000}, k), [("Eiserne Reserve", "12g 00s", "500g 00s")])
        self.assertEqual(begruessung.abweichungen({"reserve_kupfer": None, "zweck": "handel"}, k), [])
        self.assertEqual(begruessung.abweichungen(None, k), [])


class Uebernahme(unittest.TestCase):
    """Die Einrichtung nimmt die Antworten als Vorbelegung; eine vorhandene einstellungen.toml gewinnt immer."""

    def setUp(self):
        self.ordner = hilfe.neuer_ordner("begruessung_einr")
        self.addCleanup(shutil.rmtree, self.ordner, True)

        def verboten(*a):
            raise AssertionError("Test darf weder Registry noch Battle.net noch echte Laufwerke lesen")
        for name in ("_registry_orte", "_laufwerke", "_battlenet_orte"):
            p = mock.patch.object(einrichtung, name, verboten)
            p.start()
            self.addCleanup(p.stop)
        self.pfad = self.ordner / "programm" / "einstellungen.toml"
        self.daten = self.ordner / "programm" / "daten"
        self.wow = baue_spiel(self.ordner / "D")
        (self.wow / "WTF" / "Account" / "KONTO" / "SavedVariables" / "RobsHandel.lua").write_text(MIT_ANTWORTEN, encoding="utf8")

    def orte(self):
        return [(self.ordner / "D" / "World of Warcraft", "gefunden am üblichen Installationsort")]

    def test_vorschlag_und_charaktere_aus_einer_lesung(self):
        with mock.patch.object(einrichtung, "_globale", wraps=einrichtung._globale) as g:
            v = einrichtung.vorschlag(self.orte())
        self.assertEqual([c.args[1] for c in g.call_args_list].count("RobsHandelDB"), 1)       # die grosse Datei nur einmal gelesen
        self.assertEqual(einrichtung.reserve_vorbelegung(v), 5000000)
        self.assertEqual(einrichtung.spiel_antworten(v)["zweck"], "handel")
        self.assertIn("Test Eins", [c["name"] for c in v["charaktere"]["wert"]])

    def test_seite_vorbelegt_und_loslegen(self):
        einr = es.Einrichtung(pfad=self.pfad, daten=self.daten, orte=self.orte())
        html = es.seite(einr)
        self.assertIn("name='reserve' value='500g 00s'", html)
        self.assertIn("Vorbelegt mit deiner Antwort aus der Begrüßung im Spiel", html)
        self.assertIn("Aus der Begrüßung im Spiel", html)
        self.assertIn("Ordnung und Handels-Empfehlungen", html)
        self.assertNotIn("RobsHandel", html)
        # Der Nutzer schickt das Formular so ab, wie es vorbelegt ist
        einr.post("/einrichtung/los", {"realm": ["PvP"], "fraktion": ["Horde"], "reserve": ["500g 00s"]})
        self.assertEqual(konfigm.lade(self.pfad)["budget"]["eiserne_reserve_kupfer"], 5000000)

    def test_eingabe_geht_vor(self):
        einr = es.Einrichtung(pfad=self.pfad, daten=self.daten, orte=self.orte())
        einr.wahl = {"reserve": "7"}
        self.assertIn("name='reserve' value='7'", es.seite(einr))

    def test_ohne_antworten_wie_bisher(self):
        (self.wow / "WTF" / "Account" / "KONTO" / "SavedVariables" / "RobsHandel.lua").write_text(ROBSHANDEL_TEXT, encoding="utf8")
        html = es.seite(es.Einrichtung(pfad=self.pfad, daten=self.daten, orte=self.orte()))
        self.assertIn("name='reserve' value='0'", html)
        self.assertNotIn("Begrüßung im Spiel", html)

    def test_vorhandene_datei_gewinnt(self):
        text = einrichtung.setze_reserve(hilfe.grund_text(str(self.wow), "KONTO"), 120000)
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        self.pfad.write_text(text, encoding="utf8")
        vorher = self.pfad.read_bytes()
        k = konfigm.lade(self.pfad)
        with mock.patch.object(einrichtung, "orte_wow", return_value=self.orte()):
            html = es.seite_ansicht(k)
        self.assertIn("in einstellungen.toml steht „12g 00s“", html)
        self.assertIn("„500g 00s“", html)
        self.assertIn("Es gilt die Datei", html)
        self.assertNotIn("<form", html)
        self.assertEqual(self.pfad.read_bytes(), vorher)
        # der Befehl ebenso: nur ein Hinweis, nichts geschrieben
        aus = []
        code = einrichtung.befehl([], pfad=self.pfad, eingabe=lambda f: "", ausgabe=aus.append, orte=self.orte())
        self.assertEqual(code, 0)
        self.assertIn("Hinweis: Eiserne Reserve im Spiel 500g 00s, in der Datei 12g 00s. Es gilt die Datei.", aus)
        self.assertEqual(self.pfad.read_bytes(), vorher)

    def test_befehl_schreibt_reserve_in_neue_datei(self):
        aus = []
        code = einrichtung.befehl(["--ja"], pfad=self.pfad, eingabe=lambda f: "", ausgabe=aus.append, orte=self.orte())
        self.assertEqual(code, 0, "\n".join(aus))
        self.assertEqual(konfigm.lade(self.pfad)["budget"]["eiserne_reserve_kupfer"], 5000000)
        self.assertIn("Eiserne Reserve aus der Begrüßung im Spiel übernommen: 500g 00s.", aus)


if __name__ == "__main__":
    unittest.main()
