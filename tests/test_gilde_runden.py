"""GROB Gilde, Module "runden" und "rekorde" und der Feed "Neues" (addon\\RobsHandel\\GildeRunden.lua).

Struktur: Syntax, keine Globalen, keine Fremddaten (RH.daten), kein SendAddonMessage/OnUpdate, Journal.lua nur gelesen
(hooksecurefunc nur auf RH.AktualisiereLeiste), Texte in Deutsch und Englisch.
Lua-Laeufe (lua5.1, sonst uebersprungen) mit tests\\daten\\gilde_attrappe.lua: zwei bzw. drei Clients in einer Gilde.
  - mit kleinem Ersatz fuer RH.Gilde (Zustellung ohne Serialisierung, Zahlen kommen als Text an) und dem echten GildeFreigabe.lua
  - mit dem echten GildeKern.lua, sobald es da ist (sonst uebersprungen)
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import ohne_kommentare, text
from tests.test_listen_edit import LUA
from tests.geld_lua import GELD_LUA

PROJEKT = Path(__file__).resolve().parent.parent
QUELLE = PROJEKT / "addon" / "RobsHandel"
ATTRAPPE = PROJEKT / "tests" / "daten" / "gilde_attrappe.lua"
DATEI = "GildeRunden.lua"

# Gemeinsamer Anfang der Lua-Laeufe: Welt, Hilfen, Journal-Ersatz (RH.runde, RH.RundeLaeuft, RH.AktualisiereLeiste), Itemdaten.
KOPF = r'''
local ordner, attrappe = arg[1], arg[2]
local A = dofile(attrappe)
local function Pruefe(bed, was) if not bed then error("FEHLER: " .. tostring(was), 2) end end
local function Gleich(a, b, was) if a ~= b then error("FEHLER: " .. tostring(was) .. ": " .. tostring(a) .. " ~= " .. tostring(b), 2) end end
local welt = A.Welt({ realm = "Forever" })

-- Itemdaten: 2770 Kupfererz (Haendler 5s), 6303 Fisch (Haendler 1s, erst nach Anforderung bekannt), 4306 Seidenstoff (ohne Preis)
local HAENDLER = { [2770] = 500, [6303] = 100, [4306] = 0 }
local function Vorbereiten(c)
  local env, RH = c.env, c.RH
  local geladen = { [2770] = true, [4306] = true }
  env.C_Item = {
    GetItemInfo = function(id)
      if not geladen[id] then return nil end
      return "Item" .. id, "link", 1, 1, 1, "t", "s", 20, "", 0, HAENDLER[id]
    end,
    RequestLoadItemDataByID = function(id) welt:Plane(1, function() geladen[id] = true end) end,
  }
  env.GetRealZoneText = function() return c.zone or "Elwynn" end
  env.RobsHandelDB.eintraege = env.RobsHandelDB.eintraege or {}
  RH.RundeLaeuft = function(r)
    r = r or RH.runde
    if type(r) ~= "table" then return false end
    return env.time() - (r.letzte or 0) <= 600
  end
  RH.AktualisiereLeiste = function() end
  -- RUNDENZONE (echte Funktion RH.RundeZone aus Journal.lua, siehe rundenzone_lua)
  -- GELDREGEL (echter Block aus Kern.lua, tests\geld_lua.py)
end

-- Eine Runde spielen: beginnt jetzt, dauert minuten, endet, wenn eine neue Runde beginnt (Journal: NeueRunde) und die Leiste
-- aktualisiert wird. Rueckgabe: Kennung (Beginn als Text).
local function Runde(c, art, minuten, items, kupfer, name)
  local RH, env = c.RH, c.env
  local r = { art = art, name = name, beginn = env.time(), letzte = env.time(), items = {}, kupfer = 0, stueck = 0,
              zonen = { { z = c.zone or "Elwynn", n = minuten } } }
  RH.runde = r
  RH.AktualisiereLeiste()
  for _ = 1, minuten do                    -- jede Minute ein Wurf/Abbau: Journal schreibt letzte fort
    welt:Warte(60)
    r.letzte = env.time()
    RH.AktualisiereLeiste()
  end
  for id, n in pairs(items or {}) do r.items[id] = n end
  r.kupfer = kupfer or 0
  r.letzte = env.time()
  RH.AktualisiereLeiste()
  return tostring(r.beginn), r
end
local function Beende(c)
  c.RH.runde = { art = "angeln", beginn = c.env.time(), letzte = c.env.time(), items = {}, kupfer = 0 }
  c.RH.AktualisiereLeiste()
  welt:Warte(5)
end
local function Von(liste, wer)
  local aus = {}
  for _, x in ipairs(liste) do if x.wer == wer then table.insert(aus, x) end end
  return aus
end
'''

# Kleiner Ersatz fuer GildeKern.lua (Schnittstelle laut Vorgabe): Zustellung an die anderen Clients nach 0,1 s, Werte als Text.
ERSATZ = r'''
local clients = {}
local gesendet = {}
local function Kopie(d)
  if type(d) ~= "table" then return d end
  local k = {}
  for a, b in pairs(d) do
    if type(b) == "table" then k[a] = Kopie(b) elseif type(b) == "number" then k[a] = tostring(b) else k[a] = b end
  end
  return k
end
local function ErsatzGilde(c)
  local G = { module = {} }
  c.RH.Gilde = G
  local function db() return c.env.RobsHandelDB end
  function G.Registriere(m, def) G.module[m] = def end
  function G.Aktiv() return c.gilde ~= nil end
  function G.Name() return c.gilde end
  function G.Mitglied(n) return true end
  function G.Ich(n) return n == c.name or n == c.voll end
  function G.Kurz(n) return (string.gsub(n, "%-Forever$", "")) end
  function G.Ablage(m)
    local d = db(); d.gilde = d.gilde or {}; local g = c.gilde or "?"; d.gilde[g] = d.gilde[g] or {}
    d.gilde[g][m] = d.gilde[g][m] or {}
    return d.gilde[g][m]
  end
  function G.Lege(m, a, k, e) local x = G.Ablage(m); x[a] = x[a] or {}; e.t = e.t or c.env.time(); x[a][k] = e end
  function G.Entferne(m, a, k) local x = G.Ablage(m); if not x[a] then return end; if k == nil or k == "*" then x[a] = nil else x[a][k] = nil end end
  function G.Sende(m, typ, daten, an)
    if typ ~= "widerruf" and not c.RH.GildeFreigabe.Darf(m) then return false end
    table.insert(gesendet, { von = c.name, m = m, typ = typ, daten = Kopie(daten), an = an })
    for _, o in ipairs(clients) do
      if o.gilde == c.gilde and ((an == nil and o ~= c) or (an ~= nil and (o.name == an or o.voll == an))) then
        local d = Kopie(daten)
        welt:Plane(0.1, function()
          if typ == "widerruf" then o.RH.Gilde.Entferne(d.m, c.voll, d.k)
          elseif o.RH.Gilde.module[m] then o.RH.Gilde.module[m].empfange(c.voll, typ, d) end
        end)
      end
    end
    return true
  end
  function G.Mitglieder()
    local aus = {}
    for _, o in ipairs(clients) do
      if o ~= c and o.gilde == c.gilde and o.online then table.insert(aus, { name = o.voll, version = "1", zuletzt = c.env.time(), online = true }) end
    end
    return aus
  end
  -- "hallo" von c: jeder andere ruft nachliefern(c, seit) mit seit = neuestes t, das c von IHM in diesem Modul hat (je Paar)
  function G.Hallo()
    for _, o in ipairs(clients) do
      if o ~= c and o.gilde == c.gilde then
        for m, def in pairs(o.RH.Gilde.module) do
          local seit = 0
          for _, e in pairs(G.Ablage(m)[o.voll] or {}) do
            if type(e) == "table" and (tonumber(e.t) or 0) > seit then seit = tonumber(e.t) end
          end
          if def.nachliefern then def.nachliefern(c.name, seit) end
        end
      end
    end
  end
end
local function Neu(name, opt)
  opt = opt or {}
  local c = welt:Client({ name = name, gilde = "Die Haendler", sprache = opt.sprache })
  table.insert(clients, c)
  ErsatzGilde(c)
  Vorbereiten(c)
  c:Lade(ordner .. "/GildeFreigabe.lua")
  c:Lade(ordner .. "/GildeRunden.lua")
  c:Anmelden()
  return c
end
local function Zahl(von, m, typ, k)
  local n = 0
  for _, s in ipairs(gesendet) do
    if s.von == von and s.m == m and s.typ == typ and (k == nil or (s.daten and s.daten.k == k)) then n = n + 1 end
  end
  return n
end
'''

ABLAUF_ERSATZ = KOPF + ERSATZ + r'''
local rob = Neu("Rob", { sprache = "deDE" })
local tom = Neu("Tom")
local GR, GF = rob.RH.GildeRunden, rob.RH.GildeFreigabe
Pruefe(GR and GR.Runden and GR.Rekorde and GR.Neues and GR.Eigene and GR.Teile and GR.Zurueckhalten, "API")

-- 1. Alles aus (Vorgabe): eine Runde bleibt privat, nichts wird gesendet
local k1 = Runde(rob, "bergbau", 40, { [2770] = 60 }, 0)
Beende(rob)
Gleich(Zahl("Rob", "runden", "r"), 0, "nichts gesendet bei Vorgabe aus")
local eigene = GR.Eigene()
Gleich(#eigene, 1, "eine eigene Runde"); Gleich(eigene[1].id, k1, "Kennung"); Gleich(eigene[1].privat, true, "privat")
Gleich(eigene[1].k, k1, "k"); Gleich(eigene[1].geteilt, nil, "nicht geteilt"); Gleich(eigene[1].zurueck, false, "nicht zurueckgehalten")
Pruefe(string.find(eigene[1].text, "Bergbau", 1, true), "Text mit Art: " .. tostring(eigene[1].text))
Gleich(eigene[1].wert, 30000, "Haendlerwert 60 x 5s"); Gleich(eigene[1].basis, "v", "nur Haendlerpreise")
Gleich(#tom.RH.GildeRunden.Runden(), 0, "Tom sieht nichts")

-- 2. Modul an: naechste Runde geht an die Gilde; Wert mit eigenem Scan (Erz 20s am AH, 95 % = 19s > 5s Haendler)
Pruefe(GF.Setze("runden", true), "runden an")
table.insert(rob.env.RobsHandelDB.eintraege, { art = "scan", item = 2770, zeit = rob.env.time() - 3600,
  zeilen = { { p = 1500, m = 3, e = 1 }, { p = 2000, m = 50, e = 0 } } })
rob.RH.daten = { tooltip = { [2770] = { n = 999999 } } }          -- Companion-Preis: darf nie zaehlen
local k2 = Runde(rob, "bergbau", 45, { [2770] = 100, [4306] = 4 }, 1234)
Beende(rob)
Gleich(Zahl("Rob", "runden", "r"), 1, "eine Runde gesendet")
welt:Warte(1)
local bei_tom = tom.RH.GildeRunden.Runden()
Gleich(#bei_tom, 1, "Tom hat eine Runde")
local r = bei_tom[1]
Gleich(r.wer, "Rob-Forever", "wer"); Gleich(r.kurz, "Rob", "Anzeigename ueber RH.Gilde.Kurz"); Gleich(r.art, "bergbau", "art"); Gleich(r.dauer, 2700, "dauer")
Gleich(r.wert, 190000, "Wert 100 x 19s aus eigenem Scan"); Gleich(r.muenzen, 1234, "Muenzen"); Gleich(r.gold, 191234, "gold")
Gleich(r.basis, "s", "Basis eigener Scan"); Gleich(r.ohnePreis, 4, "4 Stueck ohne Preis")
Gleich(r.jeStunde, math.floor(191234 * 3600 / 2700), "je Stunde"); Gleich(r.wertung, true, "45 Min. zaehlen fuer Gold/h")
Gleich(r.zone, nil, "Gebiet aus (Vorgabe)"); Gleich(r.items, nil, "Items aus (Vorgabe)")
local gesendetesPaket = nil
for _, s in ipairs(gesendet) do if s.typ == "r" then gesendetesPaket = s.daten end end
Gleich(gesendetesPaket.z, nil, "kein Gebiet im Paket"); Gleich(gesendetesPaket.i, nil, "keine Items im Paket")

-- 3. Gebiet und Items angehakt: SendeNeu schickt die geteilten Runden neu, Tom sieht Gebiet und Items
Pruefe(GF.SetzeAngabe("runden", "gebiet", true), "gebiet an")
Pruefe(GF.SetzeAngabe("runden", "items", true), "items an")
welt:Warte(1)
r = tom.RH.GildeRunden.Runden()[1]
Gleich(r.zone, "Elwynn", "Gebiet nach Freigabe"); Pruefe(r.items and r.items[1].item == 2770 and r.items[1].menge == 100, "Items: Erz zuerst")
Gleich(#tom.RH.GildeRunden.Runden(), 1, "weiter nur eine Runde (die private bleibt privat)")

-- 4. Itemdaten fehlen: Wert erst nach 3 s; Ende per Zeitablauf (60-s-Takt, ohne neue Zeile im Journal)
rob.zone = "Westfall"
local k3, r3 = Runde(rob, "angeln", 35, { [6303] = 40 }, 0)
welt:Warte(700)                                                  -- 10 Min. Pause: Runde ist vorbei, der Takt merkt es
welt:Warte(5)
local gefunden = nil
for _, x in ipairs(GR.Eigene()) do if x.id == k3 then gefunden = x end end
Pruefe(gefunden, "Runde per Takt abgeschlossen"); Gleich(gefunden.wert, 4000, "Fisch 40 x 1s nach dem Nachladen")
Gleich(gefunden.zone, "Westfall", "Gebiet der Taetigkeit")
welt:Warte(1)
Gleich(#tom.RH.GildeRunden.Runden(), 2, "Tom hat zwei Runden")

-- 5. Zurueckhalten und wieder freigeben
Pruefe(GR.Zurueckhalten(k3, true), "zurueckhalten")
welt:Warte(1)
Gleich(#tom.RH.GildeRunden.Runden(), 1, "Widerruf entfernt die Runde bei Tom")
Gleich(#Von(GR.Runden(), "Rob"), 1, "eigene Liste zeigt die zurueckgehaltene nicht")
local fall = GF.Zurueckgehalten()[1]
Pruefe(fall and string.find(fall.text, "Angeln", 1, true) and string.find(fall.text, "Westfall", 1, true), "lesbarer Text fuer die Liste")
Pruefe(GR.Zurueckhalten(k3, false), "freigeben")
welt:Warte(1)
Gleich(#tom.RH.GildeRunden.Runden(), 2, "nach dem Freigeben wieder da")

-- 6. Modul aus und wieder an: Widerruf "*", dann neu gesendet
GF.Setze("runden", false); welt:Warte(1)
Gleich(#tom.RH.GildeRunden.Runden(), 0, "Modul aus: alles widerrufen")
Gleich(#GR.Runden(), 0, "auch die eigene Gildenliste leer")
GF.Setze("runden", true); welt:Warte(1)
Gleich(#tom.RH.GildeRunden.Runden(), 2, "Modul wieder an: neu gesendet")
Gleich(#Von(tom.RH.GildeRunden.Runden(), "Rob-Forever"), 2, "beide von Rob")

-- 7. Echo der eigenen Gildennachricht wird nicht abgelegt
rob.RH.Gilde.module.runden.empfange("Rob-Forever", "r", { k = "123", t = rob.env.time(), a = "angeln", h = 1 })
Gleich(rob.RH.Gilde.Ablage("runden")["Rob-Forever"], nil, "eigenes Echo verworfen")

-- 8. Rekorde: Modul an, neue Bestleistung geht an die Gilde; Tom sieht Goldkoenig und Bestwert, Rob seine eigenen daneben
Pruefe(GF.Setze("rekorde", true), "rekorde an")
welt:Warte(1)
Pruefe(Zahl("Rob", "rekorde", "p") >= 2, "Bestwerte beim Einschalten gesendet")
local k4 = Runde(rob, "bergbau", 60, { [2770] = 300 }, 0)
Beende(rob); welt:Warte(1)
local rek = tom.RH.GildeRunden.Rekorde()
local titel = {}
for _, x in ipairs(rek) do titel[x.schluessel] = x end
Pruefe(titel.goldkoenig and titel.goldkoenig.wer == "Rob-Forever", "Goldkoenig Rob")
Pruefe(string.find(titel.goldkoenig.titel, "last 7 days", 1, true), "Wochendefinition im Titel (englisch)")
Pruefe(titel.beste_bergbau and titel.beste_bergbau.wer == "Rob-Forever", "beste Bergbau-Runde")
Pruefe(titel.effizient, "effizientester Farmer")
local eigen = 0
for _, x in ipairs(GR.Rekorde()) do if x.eigen then eigen = eigen + 1 end end
Pruefe(eigen >= 2, "eigene Rekorde daneben")
Pruefe(string.find(GR.Rekorde()[1].titel, "letzte 7 Tage", 1, true), "deutscher Titel bei Rob")

-- 8b. Bestwerte nur aus geteilten Runden: die beste Runde zurueckhalten -> Bestwert bei Tom faellt auf die naechstbeste
local function TomRekord(k)
  local je = tom.RH.Gilde.Ablage("rekorde")["Rob-Forever"]
  return je and je[k] and tonumber(je[k].v)
end
local h2 = math.floor(191234 * 3600 / 2700)
Pruefe(TomRekord("bergbau_h") > h2, "bester Bergbau-Wert aus k4")
Pruefe(GR.Zurueckhalten(k4, true), "k4 zurueckhalten"); welt:Warte(1)
Gleich(TomRekord("bergbau_h"), h2, "Bestwert ohne die zurueckgehaltene Runde")
Pruefe(GR.Zurueckhalten(k4, false), "k4 freigeben"); welt:Warte(1)
Pruefe(TomRekord("bergbau_h") > h2, "wieder der Bestwert aus k4")
-- private Runde k1 zaehlt nie: Angabe gold_h aus -> keine _h-Bestwerte mehr bei Tom (einzeln widerrufen)
Pruefe(GF.SetzeAngabe("runden", "gold_h", false), "gold_h aus"); welt:Warte(1)
Gleich(TomRekord("bergbau_h"), nil, "ohne gold_h kein Gold/h-Bestwert"); Gleich(TomRekord("angeln_h"), nil, "auch nicht Angeln")
Pruefe(TomRekord("bergbau_e"), "Ertrag-Bestwert bleibt")
Pruefe(GF.SetzeAngabe("runden", "gold_h", true), "gold_h an"); welt:Warte(1)
Pruefe(TomRekord("bergbau_h") > h2, "gold_h wieder da")

-- 9. Neues bei Tom: Runden, neuer Gildenrekord, neue Bestleistung, englische Texte
local neu = tom.RH.GildeRunden.Neues(50)
local text = {}
for _, x in ipairs(neu) do table.insert(text, x.text) end
text = table.concat(text, "\n")
Pruefe(string.find(text, "Run Mining", 1, true), "Runde im Feed: " .. text)
Pruefe(string.find(text, "New guild record Mining", 1, true), "neuer Rekord im Feed: " .. text)
Pruefe(string.find(text, "New personal best Mining", 1, true), "Bestleistung im Feed: " .. text)
Gleich(#tom.RH.GildeRunden.Neues(2), 2, "max wird beachtet")
for i = 2, #neu do Pruefe(neu[i - 1].t >= neu[i].t, "neueste zuerst") end

-- 10. Nachliefern: Uwe kommt spaeter, sagt hallo, bekommt Robs geteilte Runden (nicht die private)
local uwe = Neu("Uwe")
uwe.RH.Gilde.Hallo(); welt:Warte(2)
Gleich(#Von(uwe.RH.GildeRunden.Runden(), "Rob-Forever"), 3, "Uwe bekommt die drei geteilten Runden")
Pruefe(#Von(uwe.RH.GildeRunden.Rekorde(), "Rob-Forever") >= 1, "und Bestwerte")
local vorher = Zahl("Rob", "runden", "r")
uwe.RH.Gilde.Hallo(); welt:Warte(2)
Gleich(Zahl("Rob", "runden", "r"), vorher, "zweites Hallo: nichts doppelt (seit je Paar)")
-- ein Neuer bekommt alles, obwohl Rob es der Gilde schon geschickt hat (Gedaechtnis "gesendet" zaehlt beim Nachliefern nicht)
local udo = Neu("Udo")
udo.RH.Gilde.Hallo(); welt:Warte(2)
Gleich(#Von(udo.RH.GildeRunden.Runden(), "Rob-Forever"), 3, "Udo bekommt die drei Runden auch")
-- Tom bemerkt Uwe als neues Mitglied mit Addon (beim ersten Blick wird nur gemerkt)
local m = false
for _, x in ipairs(tom.RH.GildeRunden.Neues(50)) do if x.text == "now uses GROB" and x.wer == "Uwe-Forever" then m = true end end
Pruefe(m, "Uwe neu mit Addon")

-- 10b. Modul aus, ohne dass dieser Charakter es merkt (z. B. auf einem anderen Charakter ausgeschaltet): Widerruf "*" im Takt
local altAn, altDarf = GF.An, GF.Darf
GF.An = function(m) if m == "runden" then return false end return altAn(m) end
GF.Darf = function(m, k) if m == "runden" then return false end return altDarf(m, k) end
local w0 = Zahl("Rob", "runden", "widerruf", "*")
welt:Warte(61)
Gleich(Zahl("Rob", "runden", "widerruf", "*"), w0 + 1, "Widerruf * gesendet")
Gleich(#Von(tom.RH.GildeRunden.Runden(), "Rob-Forever"), 0, "Tom hat nichts mehr von Rob")
welt:Warte(61)
Gleich(Zahl("Rob", "runden", "widerruf", "*"), w0 + 1, "nur einmal (Vermerk geleert)")
GF.An, GF.Darf = altAn, altDarf
welt:Warte(61)
Pruefe(#Von(tom.RH.GildeRunden.Runden(), "Rob-Forever") >= 1, "danach wieder geteilt (Rueckstand)")

-- 13. Kurzer Wackler beim Gildenstatus loescht "bekannt" nicht; echter Austritt nach 10 s schon
local tdb = tom.env.RobsHandelDB.gildeRunden
Pruefe(tdb.bekannt["Die Haendler"], "Tom kennt Mitglieder")
tom:Verlasse(); welt:Warte(2); tom:TrittBei("Die Haendler"); welt:Warte(12)
Pruefe(tdb.bekannt["Die Haendler"], "Wackler: bekannt bleibt")

-- 11. Austritt: keine Gildenfunktionen mehr
tom:Verlasse()
Pruefe(tom.env.RobsHandelDB.gildeRunden.bekannt["Die Haendler"], "sofort noch nicht geloescht")
welt:Warte(11)
Gleich(next(tom.env.RobsHandelDB.gildeRunden.bekannt), nil, "nach 10 s ohne Gilde geloescht")
Gleich(#tom.RH.GildeRunden.Runden(), 0, "ohne Gilde keine Runden")
Gleich(#tom.RH.GildeRunden.Neues(10), 0, "ohne Gilde kein Feed")

-- 12. Neuladen mitten in einer Runde: wird danach sauber abgeschlossen, nicht doppelt
local k5 = Runde(rob, "angeln", 20, { [2770] = 10 }, 0)
rob.env.RobsHandelDB.runde = rob.RH.runde
local alt = rob.RH.runde
rob:Neuladen()
Vorbereiten(rob)
ErsatzGilde(rob)
rob.RH.runde = alt
welt:Warte(700); welt:Warte(65)
local n5 = 0
for _, x in ipairs(rob.RH.GildeRunden.Eigene()) do if x.id == k5 then n5 = n5 + 1 end end
Gleich(n5, 1, "nach /reload abgeschlossen, einmal")
for _, c in ipairs({ rob, tom, uwe, udo }) do Gleich(#c.fehler, 0, c.name .. ": " .. tostring(c.fehler[1])) end
print("OK")
'''

PLAUSI = KOPF + ERSATZ + r'''
local rob = Neu("Rob")
local P = rob.RH.GildeRunden.PruefeRunde
local jetzt = rob.env.time()
local gut = { k = "1796000000", t = jetzt, a = "angeln", d = 3600, g = 0, w = 500000, h = 500000, m = 1 }
Pruefe(P(gut), "gute Runde")
local s = P({ k = "1796000000", t = tostring(jetzt), a = "angeln", d = "3600", g = "0", w = "500000", h = "500000", m = "1" })
Pruefe(s and s.d == 3600 and s.h == 500000 and s.m == 1, "Zahlen als Text")
local function Mit(feld, wert) local x = {} for a, b in pairs(gut) do x[a] = b end x[feld] = wert return x end
Pruefe(not P(Mit("h", 5000000)), "Gold/h passt nicht zu Ertrag und Dauer")
Pruefe(not P(Mit("d", 100)), "zu kurz")
Pruefe(not P(Mit("d", 30 * 3600)), "zu lang")
Pruefe(not P(Mit("w", 300000000)), "unmoeglicher Ertrag")
Pruefe(not P({ k = "1", t = jetzt, a = "angeln", h = 30000000 }), "ueber 2000 g/h")
Pruefe(not P(Mit("t", jetzt + 86400)), "Zukunft")
Pruefe(not P(Mit("t", jetzt - 100 * 86400)), "zu alt")
Pruefe(not P(Mit("a", "Angeln!")), "Art")
Pruefe(not P(Mit("k", "abc")), "Kennung")
Pruefe(not P(Mit("g", -5)), "negativ")
Pruefe(not P({ k = "1", t = jetzt, a = "angeln", d = 900, h = 100, m = 1 }), "Wertung unter 30 Min.")
Gleich(P(Mit("z", "|cffff0000Rot|r")).z, nil, "Gebiet mit Farbcode verworfen")
Gleich(P(Mit("i", "1:2,x")).i, nil, "Items ungueltig")
Gleich(P(Mit("i", "2770:5,6303:2")).i, "2770:5,6303:2", "Items gueltig")
local R = rob.RH.GildeRunden.PruefeRekord
Pruefe(R({ k = "angeln_h", a = "angeln", s = "h", v = 200000, t = jetzt, d = 3600 }), "guter Rekord")
Pruefe(not R({ k = "angeln_x", a = "angeln", s = "h", v = 200000, t = jetzt }), "Schluessel passt nicht")
Pruefe(not R({ k = "angeln_h", a = "angeln", s = "h", v = 90000000, t = jetzt }), "Rekord ueber 2000 g/h")
Pruefe(not R({ k = "angeln_e", a = "angeln", s = "e", v = 90000000, t = jetzt, d = 1800 }), "Ertrag zu hoch fuer die Dauer")
-- Empfang verwirft Unsinn, legt Gutes ab
local tom = Neu("Tom")
rob.RH.Gilde.module.runden.empfange("Tom-Forever", "r", { gut, Mit("h", 5000000) })
local je = rob.RH.Gilde.Ablage("runden")["Tom-Forever"]
local n = 0
for _ in pairs(je or {}) do n = n + 1 end
Gleich(n, 1, "eine von zwei abgelegt")
print("OK")
'''

# Zone einer Runde = Ort der Taetigkeit (S15): Rob startet in Orgrimmar (der Client meldet die ganze Zeit Orgrimmar), angelt aber
# fast nur in Mount Hyjal. Geteilt wird Mount Hyjal; die zweite Zone mit Anteil steht nur in Robs eigener Liste, nie im Paket.
ZONE = KOPF + ERSATZ + r'''
local rob = Neu("Rob", { sprache = "deDE" })
local tom = Neu("Tom")
local GR, GF = rob.RH.GildeRunden, rob.RH.GildeFreigabe
Pruefe(GF.Setze("runden", true), "runden an"); Pruefe(GF.SetzeAngabe("runden", "gebiet", true), "gebiet an")
rob.zone = "Orgrimmar"
tom.zone = "Orgrimmar"
local k, r = Runde(rob, "angeln", 32, { [2770] = 20 }, 0)
r.zonen = { { z = "Orgrimmar", n = 2 }, { z = "Mount Hyjal", n = 30 } }
Beende(rob); welt:Warte(1)
local eigen = nil
for _, x in ipairs(GR.Eigene()) do if x.id == k then eigen = x end end
Pruefe(eigen, "eigene Runde da")
Gleich(eigen.zone, "Mount Hyjal", "Zone der Taetigkeit, nicht der Startort")
Pruefe(string.find(eigen.text, "Mount Hyjal (auch Orgrimmar 6 %)", 1, true), "zweite Zone mit Anteil: " .. tostring(eigen.text))
local bei_tom = Von(tom.RH.GildeRunden.Runden(), "Rob-Forever")
Gleich(#bei_tom, 1, "Tom hat die Runde"); Gleich(bei_tom[1].zone, "Mount Hyjal", "Tom sieht Mount Hyjal")
local n = 0
for _, x in ipairs(gesendet) do
  if x.typ == "r" then n = n + 1; Gleich(x.daten.z2, nil, "z2 nicht gesendet"); Gleich(x.daten.za, nil, "za nicht gesendet") end
end
Pruefe(n >= 1, "gesendet")
Gleich(rob.env.RobsHandelDB.gildeRunden.lauf.z, nil, "beim Start wird keine Zone mehr gemerkt")
-- Dungeon heisst weiter wie die Instanz, ohne zweite Zone
local k2, r2 = Runde(rob, "dungeon", 31, { [2770] = 5 }, 0, "Die Todesminen")
r2.zonen = { { z = "Westfall", n = 3 }, { z = "Elwynn", n = 1 } }
Beende(rob); welt:Warte(1)
local d = nil
for _, x in ipairs(GR.Eigene()) do if x.id == k2 then d = x end end
Pruefe(d, "Dungeon-Runde da"); Gleich(d.zone, "Die Todesminen", "Dungeon"); Pruefe(not string.find(d.text, "auch", 1, true), "keine zweite Zone")
-- Englisch: also ... %
local k3, r3 = Runde(tom, "bergbau", 40, { [2770] = 30 }, 0)
r3.zonen = { { z = "Orgrimmar", n = 1 }, { z = "Felwood", n = 3 } }
Beende(tom); welt:Warte(1)
local e = nil
for _, x in ipairs(tom.RH.GildeRunden.Eigene()) do if x.id == k3 then e = x end end
Pruefe(e and string.find(e.text, "Felwood (also Orgrimmar 25%)", 1, true), "englisch: " .. tostring(e and e.text))
for _, c in ipairs({ rob, tom }) do Gleich(#c.fehler, 0, c.name .. ": " .. tostring(c.fehler[1])) end
print("OK")
'''


ABLAUF_KERN = KOPF + r'''
local clients = {}
local function Neu(name)
  local c = welt:Client({ name = name, gilde = "Die Haendler" })
  table.insert(clients, c)
  Vorbereiten(c)
  c:Lade(ordner .. "/GildeFreigabe.lua")
  c:Lade(ordner .. "/GildeKern.lua")
  c:Lade(ordner .. "/GildeRunden.lua")
  c:Anmelden()
  return c
end
local rob, tom = Neu("Rob"), Neu("Tom")
welt:Warte(120)
Pruefe(rob.RH.GildeFreigabe.Setze("runden", true), "runden an")
Pruefe(rob.RH.GildeFreigabe.Setze("rekorde", true), "rekorde an")
Runde(rob, "bergbau", 40, { [2770] = 60 }, 500)
Beende(rob)
welt:Warte(60)
local r = Von(tom.RH.GildeRunden.Runden(), "Rob-Forever")
Gleich(#r, 1, "Tom hat Robs Runde ueber den echten Kern")
Gleich(r[1].wert, 30000, "Wert"); Gleich(r[1].dauer, 2400, "Dauer"); Gleich(r[1].kurz, "Rob", "Anzeigename ueber RH.Gilde.Kurz")
local rek = tom.RH.Gilde.Ablage("rekorde")["Rob-Forever"]
Pruefe(rek and rek.bergbau_e, "Bestwert ueber den echten Kern")
local uwe = Neu("Uwe")
welt:Warte(300)
Gleich(#Von(uwe.RH.GildeRunden.Runden(), "Rob-Forever"), 1, "Uwe bekommt die Runde nach dem Hallo")
Pruefe(uwe.RH.Gilde.Ablage("rekorde")["Rob-Forever"], "und die Bestwerte")
-- Echo: Rob legt nichts von sich selbst ab
Gleich(rob.RH.Gilde.Ablage("runden")["Rob-Forever"], nil, "kein Echo bei Rob")
for _, c in ipairs(clients) do Gleich(#c.fehler, 0, c.name .. ": " .. tostring(c.fehler[1])) end
print("OK")
'''


def rundenzone_lua():
    """Die echte Funktion RH.RundeZone aus Journal.lua (fuer die Lua-Laeufe, die Journal.lua nicht laden)."""
    roh = (QUELLE / "Journal.lua").read_text(encoding="utf8")
    a = roh.index("function RH.RundeZone(r)")
    return roh[a:roh.index("\nend\n", a) + 4]


def lauf(test, skript):
    with tempfile.TemporaryDirectory() as tmp:
        pfad = Path(tmp) / "lauf.lua"
        skript = skript.replace("-- RUNDENZONE", rundenzone_lua() + "\n  --")
        pfad.write_text(skript.replace("-- GELDREGEL", GELD_LUA), encoding="utf8")
        r = subprocess.run([str(LUA), str(pfad), str(QUELLE), str(ATTRAPPE)], capture_output=True, text=True, timeout=120,
                           encoding="utf8", errors="replace")
    test.assertEqual(r.returncode, 0, r.stdout + r.stderr)
    test.assertIn("OK", r.stdout, r.stdout + r.stderr)


class GildeRundenStruktur(unittest.TestCase):
    def test_syntax_und_globale(self):
        roh = text(DATEI)
        p = pruefe(roh)
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())
        self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})
        kern = ohne_text(roh)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b|_G\s*[\[.]|\brawset\s*\(|SLASH_|SlashCmdList")
        self.assertNotRegex(kern, r"(?m)^\s*do\s*$")                                     # keine freistehenden do...end

    def test_nur_eigene_daten_und_nur_ueber_kern(self):
        kern = ohne_text(ohne_kommentare(text(DATEI)))
        roh = ohne_kommentare(text(DATEI))
        self.assertNotRegex(kern, r"RH\.daten|RundeWert|GB\.Daten")                     # keine Companion-/Fremdpreise
        self.assertNotRegex(kern, r"SendAddonMessage|C_ChatInfo|OnUpdate|CreateFrame|C_AuctionHouse|SendChatMessage")
        self.assertEqual(re.findall(r"hooksecurefunc\(([^)]*)\)", roh), ['RH, "AktualisiereLeiste", function('])
        self.assertNotRegex(kern, r"RH\.runde\s*=|RobsHandelDB\.runde|\.journal\b")    # Journal nur lesen
        self.assertNotIn("GetRealZoneText", kern)                                        # Zone aus der Runde, nie der Startort
        self.assertIn("pcall(RH.RundeZone, r)", kern)

    def test_api_und_module(self):
        roh = text(DATEI)
        for name in ("Runden", "Rekorde", "Neues", "Eigene", "Teile", "Zurueckhalten", "PruefeRunde", "PruefeRekord"):
            self.assertRegex(roh, r"(?m)^function G\." + name + r"\(")
        self.assertIn('RH.Gilde.Registriere("runden"', roh)
        self.assertIn('RH.Gilde.Registriere("rekorde"', roh)
        self.assertIn("RH.GildeFreigabe.BeiAenderung(FreigabeGeaendert)", roh)

    def test_texte_beide_sprachen(self):
        roh = text(DATEI)
        de = re.search(r"(?s)local DE = \{(.*?)\n\}", roh).group(1)
        en = re.search(r"(?s)local EN = \{(.*?)\n\}", roh).group(1)
        schluessel = lambda t: set(re.findall(r"(?m)^\s+(\w+) =", t))
        self.assertEqual(schluessel(de), schluessel(en))
        self.assertIn("letzte 7 Tage", de)
        self.assertIn("last 7 days", en)


@unittest.skipUnless(LUA, "kein Lua 5.1")
class GildeRundenLua(unittest.TestCase):
    def test_ablauf_mit_ersatz_kern(self):
        lauf(self, ABLAUF_ERSATZ)

    def test_plausibilitaet(self):
        lauf(self, PLAUSI)

    def test_zone_der_taetigkeit_nicht_startort(self):
        lauf(self, ZONE)

    @unittest.skipUnless((QUELLE / "GildeKern.lua").exists(), "GildeKern.lua fehlt noch")
    def test_ablauf_mit_echtem_kern(self):
        lauf(self, ABLAUF_KERN)


if __name__ == "__main__":
    unittest.main()
