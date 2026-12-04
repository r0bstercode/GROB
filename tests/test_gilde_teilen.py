r"""GildeTeilen.lua (GROB Gilde, Module preise, rezepte, bestand, listen, gold): Aufbau und Lua-Laeufe mit zwei Clients.

Laeuft mit lua5.1 (sonst uebersprungen) und der Attrappe tests\daten\gilde_attrappe.lua. RH.Gilde ist hier ein kleiner Ersatz
(MiniKern: Sende stellt beim anderen Client zu, Werte kommen als Text an wie nach einer Serialisierung), damit der Test nicht vom
Stand von GildeKern.lua abhaengt; die echte Freigabe (GildeFreigabe.lua) wird geladen. Gibt es GildeKern.lua, laeuft zusaetzlich
ein Durchlauf mit dem echten Kern (nur das Ergebnis beim Empfaenger wird geprueft).
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_listen_edit import LUA

PROJEKT = Path(__file__).resolve().parent.parent
QUELLE = PROJEKT / "addon" / "RobsHandel"
DATEI = QUELLE / "GildeTeilen.lua"
ATTRAPPE = PROJEKT / "tests" / "daten" / "gilde_attrappe.lua"

VORSPANN = r'''
local projekt = arg[1]
local A = dofile(projekt .. "/tests/daten/gilde_attrappe.lua")
local function Pruefe(bed, was) if not bed then error("FEHLER: " .. tostring(was), 2) end end
local function Gleich(a, b, was) if a ~= b then error("FEHLER: " .. tostring(was) .. ": " .. tostring(a) .. " ~= " .. tostring(b), 2) end end
local addon = projekt .. "/addon/RobsHandel/"

local welt = A.Welt({ realm = "Forever" })
local T0 = welt:Zeit()

-- Eigene Daten von Rob: zwei Charaktere auf dem Realm, einer auf einem anderen Realm (zaehlt nicht).
local function RobsDB()
  local scans = {}
  -- 2589: billigster fremder Preis 120 (eigene Stufe 90 zaehlt nicht), 2592: nur eigene Auktionen -> kein Preis
  table.insert(scans, { art = "scan", nr = 1, item = 2589, zeit = T0 - 100, zeilen = { { p = 90, m = 5, e = 1 }, { p = 120, m = 10, e = 0 }, { p = 150, m = 3, e = 0 } } })
  table.insert(scans, { art = "scan", nr = 2, item = 2592, zeit = T0 - 90, zeilen = { { p = 300, m = 5, e = 1 } } })
  table.insert(scans, { art = "scan", nr = 3, item = 4306, zeit = T0 - 80, zeilen = {}, grund = "keine Antwort in 5 s" })
  table.insert(scans, { art = "scan", nr = 4, item = 14047, zeit = T0 - 20 * 86400, zeilen = { { p = 50, m = 1, e = 0 } } })  -- zu alt
  return {
    nr = 4,
    eintraege = scans,
    bestand = {
      ["Rob"] = { realm = "Forever", gold = { zeit = T0 - 50, k = 1234567 },
        taschen = { zeit = T0 - 50, p = { "0:1;2589;20;1;0", "0:2;2589;5;1;0", "1:4;6948;1;1;1" } },
        bank = { zeit = T0 - 50, p = { "-1:1;2592;10;1;0" } },
        post = { zeit = T0 - 50, b = { { a = T0 + 86400, p = { "1:1;2589;7;1;0", "1:2;4306;3;1;0" } } } },
        auktionen = { zeit = T0 - 50, p = { "1;14047;20;1;0;1796140000;555123" } } },
      ["Alt"] = { realm = "", gold = { zeit = T0 - 40, k = 20005000 }, taschen = { zeit = T0 - 40, p = { "0:1;2589;3;1;0" } } },
      ["Fremd"] = { realm = "Anderswo", gold = { zeit = T0 - 40, k = 99990000 }, taschen = { zeit = T0 - 40, p = { "0:1;7777;50;1;0" } } },
    },
    berufe = {
      ["Rob"] = { ["Tailoring"] = { linie = 197, rezepte = { { item = 2996, name = "Bolt" }, { item = 2580 } } } },
      ["Alt"] = { ["Tailoring"] = { linie = 197, rezepte = { { item = 2996 } } }, ["Seltsam"] = { rezepte = { { item = 5555 } } } },
      ["Fremd"] = { ["Mining"] = { linie = 186, rezepte = { { item = 2840 } } } },
    },
    berufeWer = { ["Rob"] = { realm = "Forever" }, ["Alt"] = { realm = "Forever" }, ["Fremd"] = { realm = "Anderswo" } },
  }
end

local function Kopie(x)
  if type(x) == "number" then return tostring(x) end
  if type(x) ~= "table" then return x end
  local y = {}
  for k, v in pairs(x) do y[k] = Kopie(v) end
  return y
end

-- Kleiner Ersatz fuer GildeKern.lua: Ablage je Modul, Zustellung nach 1 s an alle anderen Clients der Gilde (oder an "an").
local alle = {}
local function MiniKern(c)
  local G = { mod = {}, ablage = {}, gesendet = {} }
  c.RH.Gilde = G
  function G.Aktiv() return c.gilde ~= nil end
  function G.Name() return c.gilde end
  function G.Mitglied() return true end
  function G.Ich(n) return n == c.name end
  function G.Konto() return c.konto end
  function G.Registriere(m, def) G.mod[m] = def end
  function G.Ablage(m) G.ablage[m] = G.ablage[m] or {}; return G.ablage[m] end
  function G.Lege(m, a, k, e) local t = G.Ablage(m); t[a] = t[a] or {}; t[a][k] = e end
  function G.Entferne(m, a, k)
    local t = G.Ablage(m)
    if not t[a] then return end
    if k == nil or k == "*" then t[a] = nil else t[a][k] = nil end
  end
  function G.Sende(m, typ, daten, an)
    if typ ~= "widerruf" and not c.RH.GildeFreigabe.Darf(m) then return false end
    if not c.gilde then return false end
    table.insert(G.gesendet, { m = m, typ = typ, daten = daten, an = an })
    local kopie = Kopie(daten)
    for _, o in ipairs(alle) do
      if o ~= c and o.gilde == c.gilde and (an == nil or an == o.name) then
        welt:Plane(1, function()
          if typ == "widerruf" then
            o.RH.Gilde.Entferne(kopie.m, c.name, kopie.k)
          elseif o.RH.Gilde.mod[m] then
            o.RH.Gilde.mod[m].empfange(c.name, typ, Kopie(kopie))
          end
        end, o)
      end
    end
    -- Echo im Gildenkanal an sich selbst (muss verworfen werden)
    if an == nil and c.RH.Gilde.mod[m] and typ ~= "widerruf" then
      c.RH.Gilde.mod[m].empfange(c.name, typ, Kopie(kopie))
    end
    return true
  end
  return G
end

local function Zaehle(G, typ, m)
  local n = 0
  for _, s in ipairs(G.gesendet) do
    if (not typ or s.typ == typ) and (not m or s.m == m) then
      n = n + (s.daten[1] and #s.daten or 1)
    end
  end
  return n
end

local function Finde(liste, feld, wert)
  for _, x in ipairs(liste) do if x[feld] == wert then return x end end
  return nil
end
'''

MINI = VORSPANN + r'''
local rob = welt:Client({ name = "Rob", gilde = "Die Haendler", db = RobsDB() })
local tom = welt:Client({ name = "Tom", gilde = "Die Haendler" })
rob.konto = "K1"
alle = { rob, tom }
for _, c in ipairs(alle) do
  MiniKern(c)
  c:Lade(addon .. "GildeFreigabe.lua")
  c:Lade(addon .. "GildeTeilen.lua")
end
-- Fremddaten des Companions: duerfen nie geteilt werden.
rob.RH.daten = { tooltip = { [9999] = { n = 4242 }, [2589] = { n = 1 } }, preise = { [9999] = 4242 } }
-- Listen der Sicht (wie Kern.lua RH.ListenSicht)
rob.RH.ListenSicht = function()
  return {
    folge = { "L1", "L2", "L3" },
    listen = { L1 = { id = "L1", name = "Raidvorrat", art = "vorrat" }, L2 = { id = "L2", name = "Zettel", art = "wagen" },
               L3 = { id = "L3", name = "Beobachten", art = "wunsch" } },
    zeilen = { { liste = "L1", item = 2589, ziel = 50 }, { liste = "L1", item = 2592, ziel = 5 },
               { liste = "L2", item = 3355, menge = 20, gekauft = 5 }, { liste = "L3", item = 8888, menge = 10 } },
    gekauft = { [3355] = 3 },
  }
end
rob:Anmelden(); tom:Anmelden()
local GR, GTom = rob.RH.Gilde, tom.RH.Gilde
local TR, TT = rob.RH.GildeTeilen, tom.RH.GildeTeilen
local FR = rob.RH.GildeFreigabe

-- 1. Opt-in: ohne Freigabe geht nichts hinaus.
welt:Warte(700)
Gleich(#GR.gesendet, 0, "ohne Freigabe nichts gesendet")

-- 2. Alle fuenf Module an: Abgleich bald danach (BeiAenderung), beim anderen kommt alles an.
for _, m in ipairs({ "preise", "rezepte", "bestand", "listen", "gold" }) do Pruefe(FR.Setze(m, true), "Setze " .. m) end
welt:Warte(120)
local p = TT.Preise()
Gleich(#p, 1, "ein Preis (2592 nur eigen, 4306 ohne Antwort, 14047 zu alt)")
Gleich(p[1].item, 2589, "Preis-Item"); Gleich(p[1].preis, 120, "billigster fremder Preis"); Gleich(p[1].wer, "Rob", "Melder")
Gleich(p[1].n, 1, "ein Melder"); Gleich(p[1].t, T0 - 100, "Scanzeit")
Pruefe(not Finde(p, "item", 9999), "Companion-Preis nie geteilt")
for _, s in ipairs(GR.gesendet) do
  for _, x in ipairs(s.daten[1] and s.daten or { s.daten }) do
    Pruefe(x.p ~= 4242 and x.p ~= 1, "kein Wert aus RH.daten in einer Sendung")
  end
end
local b = TT.Bestand()
local b2589 = Finde(b, "item", 2589)
Gleich(b2589.gesamt, 35, "2589 ueber Taschen, Post und Alt")
Gleich(b2589.wer[1].name, "Rob", "Bestand wer")
Pruefe(not Finde(b, "item", 6948), "Gebundenes nicht geteilt")
Pruefe(not Finde(b, "item", 7777), "anderer Realm nicht geteilt")
Pruefe(not Finde(b, "item", 14047), "Auktionen nicht als Bestand")
Gleich(Finde(b, "item", 2592).gesamt, 10, "Bank")
local r = TT.Rezepte()
local r2996 = Finde(r, "item", 2996)
Gleich(r2996.beruf, "Tailoring", "Beruf in der Sprache des Clients (enUS)")
Gleich(r2996.wer[1], "Rob", "Rezept wer"); Gleich(r2996.chars["Rob"], "Alt,Rob", "beide eigenen Charaktere")
Gleich(Finde(r, "item", 5555).beruf, "Seltsam", "Beruf ohne Linie: Name des Senders")
Pruefe(not Finde(r, "item", 2840), "Rezepte vom anderen Realm nicht")
local l = TT.Listen()
Gleich(#l, 2, "zwei offene Listen (wunsch zaehlt nicht)")
local l1 = Finde(l, "id", "L1")
Gleich(l1.name, "Raidvorrat", "Listenname"); Gleich(#l1.posten, 1, "nur 2589 fehlt (2592: 10 da, Ziel 5)")
Gleich(l1.posten[1].fehlt, 50 - 35, "fehlt = Ziel - eigener Bestand")
Gleich(Finde(l, "id", "L2").posten[1].fehlt, 12, "Einkaufszettel: 20 - 5 - 3")
local g = TT.Gold()
Gleich(#g, 1, "ein Goldeintrag"); Gleich(g[1].gold, 21230000, "Gold beider Charaktere des Realms, auf ganze Gold")
Pruefe(GR.ablage.preise == nil or GR.ablage.preise["Rob"] == nil, "eigenes Echo verworfen")
Gleich(GTom.ablage.bestand["Rob"]["2589"].kt, "K1", "Kontokennung beim Bestand")
Gleich(GTom.ablage.gold["Rob"]["g"].kt, "K1", "Kontokennung beim Gold")
Pruefe(rob.env.RobsHandelDB.gildeTeilen.sender["Die Haendler"]["Rob"].bestand["2589"], "Sendestand je Gilde und Charakter")

-- 3. Nur Aenderungen: ohne Aenderung nichts Neues.
local vorher = #GR.gesendet
welt:Warte(700)
Gleich(#GR.gesendet, vorher, "ohne Aenderung keine Sendung")
rob.env.RobsHandelDB.bestand["Rob"].bank.p = { "-1:1;2592;11;1;0" }
rob.env.RobsHandelDB.bestand["Rob"].gold = { zeit = T0 + 500, k = 1234999 }      -- gleiche ganze Gold: keine Sendung
rob:Feuer("BANKFRAME_CLOSED")
welt:Warte(120)
Gleich(#GR.gesendet, vorher + 1, "genau eine Sendung")
Gleich(Zaehle({ gesendet = { GR.gesendet[#GR.gesendet] } }, "neu", "bestand"), 1, "nur das geaenderte Item")
Gleich(Finde(TT.Bestand(), "item", 2592).gesamt, 11, "neue Menge angekommen")

-- 4. Fall fuer Fall: 2589 im Bestand zurueckhalten -> beim anderen weg; wieder freigeben -> wieder da.
Pruefe(FR.Zurueckhalten("bestand", 2589, true, "Linen Cloth"), "Zurueckhalten")
welt:Warte(120)
Pruefe(not Finde(TT.Bestand(), "item", 2589), "zurueckgehaltenes Item beim anderen geloescht")
Pruefe(Finde(TT.Bestand(), "item", 2592), "anderes Item bleibt")
Pruefe(FR.Zurueckhalten("bestand", "2589", false), "Freigeben")
welt:Warte(120)
Gleich(Finde(TT.Bestand(), "item", 2589).gesamt, 35, "wieder freigegeben: wieder da")
-- Gold: einen Charakter zurueckhalten -> Summe ohne ihn
Pruefe(FR.Zurueckhalten("gold", "Alt", true), "Gold Alt zurueckhalten")
welt:Warte(120)
Gleich(TT.Gold()[1] and TT.Gold()[1].gold, 1230000, "Gold ohne Alt")
FR.Zurueckhalten("gold", "Alt", false)
welt:Warte(120)
Gleich(TT.Gold()[1].gold, 21230000, "Gold wieder mit Alt")

-- 5. Modul aus -> Widerruf, beim anderen leer; wieder an -> alles neu.
Pruefe(FR.Setze("bestand", false), "bestand aus")
welt:Warte(120)
Gleich(#TT.Bestand(), 0, "Bestand beim anderen geloescht")
Pruefe(FR.Setze("bestand", true), "bestand an")
welt:Warte(120)
Gleich(#TT.Bestand(), 3, "Bestand wieder da (2589, 2592, 4306)")

-- 6. Nachliefern: Tom hat einen veralteten Eintrag von Rob (geloescht, waehrend er weg war) -> sync raeumt auf.
GTom.Lege("bestand", "Rob", "1234", { m = 5, t = T0 })
local n0 = #GR.gesendet
GR.mod.bestand.nachliefern("Tom", T0 + 999999)
welt:Warte(10)
Pruefe(not (GTom.ablage.bestand["Rob"] or {})["1234"], "sync loescht Veraltetes")
Gleich(Finde(TT.Bestand(), "item", 2589).gesamt, 35, "sync laesst Gueltiges")
Gleich(GR.gesendet[n0 + 1].typ, "sync", "erst sync"); Gleich(GR.gesendet[n0 + 1].an, "Tom", "per Fluestern")
Gleich(#GR.gesendet, n0 + 1, "seit = neuer als alles: nur sync")
GR.mod.bestand.nachliefern("Tom", T0 + 999999)
Gleich(#GR.gesendet, n0 + 1, "Sperre: nicht zweimal in 10 Minuten")
GTom.ablage.preise = {}
GR.mod.preise.nachliefern("Tom", 0)
welt:Warte(10)
Gleich(#TT.Preise(), 1, "nachgeliefert von vorn")

-- 7. Deckel: 250 Scans -> 200 gesendet (die neuesten); 350 Items im Bestand -> 300.
local db = rob.env.RobsHandelDB
for i = 1, 250 do
  db.nr = db.nr + 1
  table.insert(db.eintraege, { art = "scan", nr = db.nr, item = 20000 + i, zeit = T0 + i, zeilen = { { p = 1000 + i, m = 1, e = 0 } } })
end
local p = {}
for i = 1, 350 do table.insert(p, "0:" .. i .. ";" .. (30000 + i) .. ";" .. i .. ";1;0") end
db.bestand["Alt"].taschen.p = p
rob:Feuer("AUCTION_HOUSE_CLOSED")
welt:Warte(300)
Gleich(#TT.Preise(), 200, "Preise gedeckelt")
Pruefe(Finde(TT.Preise(), "item", 20250) and not Finde(TT.Preise(), "item", 20050), "die neuesten Scans")
Gleich(#TT.Bestand(), 300, "Bestand gedeckelt")
Pruefe(Finde(TT.Bestand(), "item", 30350), "groesste Mengen zuerst")

-- 7b. Nachliefern nach neuer Regel: Gesendet-Gedaechtnis egal, preise hoechstens 100 neueste; sync in Teilen.
welt:Warte(700)                                    -- Sperre aus Schritt 6 vorbei
GTom.ablage.preise = {}
local n2 = #GR.gesendet
GR.mod.preise.nachliefern("Tom", 0)
welt:Warte(10)
Gleich(#TT.Preise(), 100, "Nachliefern preise gedeckelt auf 100")
Pruefe(Finde(TT.Preise(), "item", 20250) and not Finde(TT.Preise(), "item", 20150), "die 100 neuesten")
for i = n2 + 1, #GR.gesendet do Gleich(GR.gesendet[i].an, "Tom", "nur an Tom") end
GTom.Lege("bestand", "Rob", "1234", { m = 5, t = T0 })
local n3 = #GR.gesendet
GR.mod.bestand.nachliefern("Tom", T0 + 999999)
local teile = 0
for i = n3 + 1, #GR.gesendet do
  local s = GR.gesendet[i]
  if s.typ == "sync" then teile = teile + 1; Gleich(s.daten.n, GR.gesendet[n3 + 1].daten.n, "gleiches n") end
end
Pruefe(teile >= 2, "Schluesselliste in mehreren Teilen: " .. teile)
Gleich(teile, GR.gesendet[n3 + 1].daten.n, "alle Teile gesendet")
welt:Warte(10)
Pruefe(not GTom.ablage.bestand["Rob"]["1234"], "vollstaendiger sync loescht Veraltetes")
Gleich(#TT.Bestand(), 300, "vollstaendiger sync laesst alle 300")
-- Unvollstaendiger sync loescht nichts.
local E0 = tom.RH.GildeTeilen._intern.Empfange
GTom.Lege("bestand", "Rob", "1234", { m = 5, t = T0 })
E0("bestand", "Rob", "sync", { id = "x1", i = "1", n = "2", ks = "30350" })
Pruefe(GTom.ablage.bestand["Rob"]["1234"] and #TT.Bestand() == 301, "halber sync loescht nichts")
E0("bestand", "Rob", "sync", { ks = "30350" })
Gleich(#TT.Bestand(), 301, "sync ohne Teile-Angaben (alte Form) loescht nichts")
E0("bestand", "Rob", "sync", { id = "x1", i = "2", n = "2", ks = "1234" })
Gleich(#TT.Bestand(), 2, "kompletter sync: nur 30350 und 1234 bleiben")
-- wiederherstellen: Rob vergisst seinen Sendestand und schickt alles neu
GTom.ablage.bestand["Rob"] = nil
local gs = TR._intern.Gesendet("bestand")
for k in pairs(gs) do gs[k] = nil end
rob:Feuer("BAG_UPDATE_DELAYED")
welt:Warte(120)
Gleich(#TT.Bestand(), 300, "wieder alle 300")

-- 8. Empfang prueft: Unsinn wird verworfen, Deckel je Absender.
local E = TT and tom.RH.GildeTeilen._intern.Empfange
E("preise", "Uwe", "neu", { { k = "abc", p = "5", t = tostring(T0) }, { k = "17", p = "-5", t = tostring(T0) },
  { k = "18", p = "5", t = tostring(T0 + 999999) }, { k = "19", p = "7", t = tostring(T0) } })
local uwe = GTom.ablage.preise["Uwe"] or {}
Pruefe(not uwe["abc"] and not uwe["17"] and not uwe["18"], "Unsinn verworfen")
Gleich(uwe["19"] and uwe["19"].p, 7, "gueltiger Preis angenommen")
E("listen", "Uwe", "neu", { k = "X", n = "x", a = "wagen", p = "1:2;os.exit()", t = tostring(T0) })
Pruefe(not (GTom.ablage.listen["Uwe"] or {})["X"], "Liste mit fremden Zeichen verworfen")
local viel = {}
for i = 1, 260 do table.insert(viel, { k = tostring(40000 + i), p = "9", t = tostring(T0) }) end
E("preise", "Uwe", "neu", viel)
local zahl = 0
for _ in pairs(GTom.ablage.preise["Uwe"]) do zahl = zahl + 1 end
Gleich(zahl, 200, "hoechstens 200 Preise je Absender")

-- 9. Faelle fuer die Freigabe-Oberflaeche
local f = TR.Faelle("bestand")
Pruefe(#f > 300, "Faelle ohne Deckel")
FR.Zurueckhalten("bestand", 2589, true)
for _, m in ipairs({ "preise", "rezepte", "bestand", "listen", "gold" }) do
  local ff = TR.Faelle(m)
  Pruefe(#ff > 0, "Faelle " .. m)
  for _, x in ipairs(ff) do
    Pruefe(type(x.k) == "string" and type(x.text) == "string" and x.text ~= "" and type(x.zurueck) == "boolean", "Fall-Form " .. m)
  end
end
Gleich(Finde(TR.Faelle("bestand"), "k", "2589").zurueck, true, "zurueckgehaltener Fall")
Gleich(Finde(TR.Faelle("bestand"), "k", "2592").zurueck, false, "freier Fall")
Gleich(Finde(TR.Faelle("listen"), "k", "L1").text, "Raidvorrat (1 item)", "Listen-Fall (enUS)")
Pruefe(string.find(Finde(TR.Faelle("gold"), "k", "Alt").text, "^Alt: 2000g"), "Gold-Fall")
FR.Zurueckhalten("bestand", 2589, false)
Gleich(#TR.Faelle("gold"), 2, "Gold-Faelle = eigene Charaktere des Realms")
welt:Warte(120)

-- 9b. Zweiter Charakter desselben Kontos (Alt, gleiche Daten, Konto K1): keine Doppelzaehlung, der juengste Absender zaehlt.
local alt = welt:Client({ name = "Alt", gilde = "Die Haendler", db = RobsDB() })
alt.konto = "K1"
table.insert(alle, alt)
MiniKern(alt)
alt:Lade(addon .. "GildeFreigabe.lua")
alt:Lade(addon .. "GildeTeilen.lua")
alt:Anmelden()
for _, m in ipairs({ "bestand", "gold" }) do Pruefe(alt.RH.GildeFreigabe.Setze(m, true), "Alt Setze " .. m) end
welt:Warte(120)
Pruefe(GTom.ablage.bestand["Alt"] and GTom.ablage.bestand["Rob"], "beide Charaktere haben gesendet")
Gleich(#TT.Bestand(), 3, "Bestand je Konto nur einmal: nur Alts (juengster) Stand")
Gleich(Finde(TT.Bestand(), "item", 2589).gesamt, 35, "keine Doppelzaehlung")
Gleich(#Finde(TT.Bestand(), "item", 2589).wer, 1, "ein Absender je Konto")
Gleich(Finde(TT.Bestand(), "item", 2589).wer[1].name, "Alt", "der juengste Absender")
Gleich(#TT.Gold(), 1, "Gold je Konto nur einmal")
-- Kontoweit ausgeschaltet (z. B. auf Rob): Alt merkt beim naechsten Abgleich, dass er noch Gesendetes hat -> widerruf "*".
local GA = alt.RH.Gilde
local darf = alt.RH.GildeFreigabe.Darf
alt.RH.GildeFreigabe.Darf = function(m, k) if m == "bestand" then return false end return darf(m, k) end
local na = #GA.gesendet
alt:Feuer("BANKFRAME_CLOSED")
welt:Warte(120)
Gleich(GA.gesendet[na + 1] and GA.gesendet[na + 1].typ, "widerruf", "Alt widerruft selbst")
Gleich(GA.gesendet[na + 1].daten.k, "*", "widerruf alles")
Pruefe(not GTom.ablage.bestand["Alt"], "Alts Bestand bei Tom weg")
Gleich(next(alt.RH.GildeTeilen._intern.Gesendet("bestand")), nil, "Vermerk geleert")
Gleich(#TT.Bestand(), 300, "jetzt zaehlt Rob")
alt:Feuer("BANKFRAME_CLOSED")
welt:Warte(120)
Gleich(#GA.gesendet, na + 1, "nur einmal widerrufen")
Gleich(#alt.fehler, 0, "keine Fehler bei Alt: " .. table.concat(alt.fehler, " | "))

-- 10. Austritt: nichts geht mehr hinaus.
rob:Verlasse()
welt:Warte(120)
local n1 = #GR.gesendet
db.bestand["Rob"].bank.p = { "-1:1;2592;99;1;0" }
rob:Feuer("BANKFRAME_CLOSED")
welt:Warte(700)
Gleich(#GR.gesendet, n1, "ohne Gilde nichts gesendet")
Gleich(#rob.fehler, 0, "keine Fehler bei Rob: " .. table.concat(rob.fehler, " | "))
Gleich(#tom.fehler, 0, "keine Fehler bei Tom: " .. table.concat(tom.fehler, " | "))
print("ALLES OK")
'''

ECHT = VORSPANN + r'''
local rob = welt:Client({ name = "Rob", gilde = "Die Haendler", db = RobsDB() })
local tom = welt:Client({ name = "Tom", gilde = "Die Haendler" })
for _, c in ipairs({ rob, tom }) do
  c:Lade(addon .. "GildeKern.lua")
  c:Lade(addon .. "GildeFreigabe.lua")
  c:Lade(addon .. "GildeTeilen.lua")
end
rob:Anmelden(); tom:Anmelden()
welt:Warte(60)
for _, m in ipairs({ "preise", "bestand", "gold" }) do Pruefe(rob.RH.GildeFreigabe.Setze(m, true), "Setze " .. m) end
welt:Warte(400)
local TT = tom.RH.GildeTeilen
Pruefe(#TT.Preise() == 1 and TT.Preise()[1].preis == 120, "Preis ueber den echten Kern")
Pruefe(#TT.Bestand() == 3, "Bestand ueber den echten Kern: " .. #TT.Bestand())
Pruefe(#TT.Gold() == 1, "Gold ueber den echten Kern")
Pruefe(TT.Preise()[1].wer ~= nil, "Absender bekannt")
if rob.RH.Gilde.Konto then
  local kt = rob.RH.Gilde.Konto()
  for _, je in pairs(tom.RH.Gilde.Ablage("bestand")) do
    for _, e in pairs(je) do Pruefe(e.kt == kt, "Kontokennung ueber den echten Kern") end
  end
end
print("ALLES OK")
'''


def lauf(skript):
    with tempfile.TemporaryDirectory() as ordner:
        pfad = Path(ordner) / "lauf.lua"
        pfad.write_text(skript, encoding="utf8")
        return subprocess.run([str(LUA), str(pfad), str(PROJEKT).replace("\\", "/")], capture_output=True, text=True,
                              timeout=120, encoding="utf8", errors="replace")


class Aufbau(unittest.TestCase):
    def setUp(self):
        self.lua = DATEI.read_text(encoding="utf8")

    def test_nie_fremddaten(self):
        ohne = re.sub(r"--[^\n]*", "", self.lua)
        self.assertNotRegex(ohne, r"RH\.daten|RobsHandelDaten|TSM|GB\.Daten")
        self.assertNotRegex(ohne, r"SendAddonMessage|C_ChatInfo")          # nur ueber RH.Gilde.Sende

    def test_keine_globalen_und_kein_onupdate(self):
        ohne = re.sub(r"--[^\n]*", "", self.lua)
        self.assertNotIn("OnUpdate", ohne)
        self.assertNotRegex(ohne, r"\b(io|os|loadstring|dofile|require)\s*[.(]")
        for zeile in ohne.splitlines():
            self.assertNotRegex(zeile, r"^[A-Za-z_][A-Za-z0-9_]*\s*=", "Globale: " + zeile)
            self.assertNotRegex(zeile, r"^function [A-Za-z_]+\(", "globale Funktion: " + zeile)
            self.assertNotRegex(zeile, r"^\s*do\s*$", "freistehendes do: " + zeile)

    def test_schnittstellen(self):
        for name in ("Preise", "Rezepte", "Bestand", "Listen", "Gold", "Faelle", "Jetzt"):
            self.assertIn("function GT.%s(" % name, self.lua)
        self.assertIn('RH.GildeTeilen = GT', self.lua)
        self.assertIn("BeiAenderung", self.lua)
        self.assertIn("preise = 200", self.lua)
        self.assertIn("bestand = 300", self.lua)
        self.assertIn("NACHLIEFERN = { preise = 100 }", self.lua)

    def test_korrekturrunde(self):
        ohne = re.sub(r"--[^\n]*", "", self.lua)
        self.assertNotRegex(ohne, r"\bstand\s*=\s*function")           # stand je Paar macht der Kern
        self.assertIn("g.Konto", ohne)                                   # kontoweite Daten mit kt
        self.assertIn("g.Ich", ohne)                                     # "bin ich das?" nur ueber RH.Gilde.Ich
        self.assertNotIn('ich .. "-"', ohne)
        self.assertNotIn("4000", ohne)                                   # sync nicht mehr abgeschnitten


@unittest.skipUnless(LUA and ATTRAPPE.exists(), "kein lua5.1 oder keine Attrappe")
class ZweiClients(unittest.TestCase):
    def test_mit_mini_kern(self):
        r = lauf(MINI)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALLES OK", r.stdout, r.stdout + r.stderr)

    @unittest.skipUnless((QUELLE / "GildeKern.lua").exists(), "GildeKern.lua fehlt noch")
    def test_mit_echtem_kern(self):
        r = lauf(ECHT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALLES OK", r.stdout, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
