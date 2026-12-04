r"""GildeKern.lua (RH.Gilde): Addon-Nachrichten in der Gilde, mit der Attrappe tests\daten\gilde_attrappe.lua (zwei und mehr
simulierte Clients, gemeinsame Uhr). Die Lua-Laeufe brauchen lua5.1 (sonst uebersprungen).

Geprueft: Format (Sonderzeichen, UTF-8, Listen, Stuecke <= 255 Bytes), hallo mit Antwort und Nachliefern (seit je Paar,
hoechstens 2 gleichzeitig, Online-Pruefung), Widerruf verwirft Wartendes, Freigabe je Stueck, Austritt einzelner Mitglieder, Takt
<= 1 Stueck/s, Warten im Kampf und in der Instanz, Drossel des Spiels, Fremde und neue Mitglieder, geheime Werte, doppelte Stuecke,
neueres Format, Widerruf, Deckel (2000 Eintraege, 90 Tage), Austritt, /rh gilde und /rh gilde test, /reload.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_listen_edit import LUA

WURZEL = Path(__file__).resolve().parent.parent
QUELLE = WURZEL / "addon" / "RobsHandel"
DATEI = QUELLE / "GildeKern.lua"
ATTRAPPE = WURZEL / "tests" / "daten" / "gilde_attrappe.lua"

KOPF = r'''
local ordner, attrappe = arg[1], arg[2]
local A = dofile(attrappe)
local function Pruefe(bed, was) if not bed then error("FEHLER: " .. tostring(was), 2) end end
local function Gleich(a, b, was) if a ~= b then error("FEHLER: " .. tostring(was) .. ": " .. tostring(a) .. " ~= " .. tostring(b), 2) end end
local function Enthaelt(c, muster, was)
  for _, z in ipairs(c.ausgabe) do if string.find(z, muster, 1, true) then return z end end
  error("FEHLER: " .. was .. " - Ausgabe:\n" .. table.concat(c.ausgabe, "\n"), 2)
end
math.randomseed(7)

-- Ersatz fuer GildeFreigabe.lua: Schalter je Modul, Rest gibt es noch nicht.
local function Freigabe(c, an)
  c.RH.GildeFreigabe = { MODULE = { "runden", "preise" }, an = an or {} }
  c.RH.GildeFreigabe.Darf = function(m) return c.RH.GildeFreigabe.an[m] == true end
end

-- Ein Testmodul: merkt Empfangenes, legt es in die Ablage, liefert nach.
local function Modul(c, name)
  local m = { empfangen = {}, nachgeliefert = {}, standWert = 0 }
  c.RH.Gilde.Registriere(name, {
    empfange = function(absender, typ, daten)
      table.insert(m.empfangen, { absender = absender, typ = typ, daten = daten })
      if typ == "eintrag" then c.RH.Gilde.Lege(name, absender, daten.k, { wert = daten.w, t = daten.t }) end
      if typ == "eintraege" then
        for _, d in ipairs(daten) do c.RH.Gilde.Lege(name, absender, d.k, { wert = d.w, t = d.t }) end
      end
    end,
    stand = function() return m.standWert end,
    nachliefern = function(an, seit) table.insert(m.nachgeliefert, { an = an, seit = seit }) end,
  })
  return m
end

-- Anzahl Eintraege in der Ablage (optional nur von einem Absender)
local function Zahl(c, modul, von)
  local n = 0
  for k, je in pairs(c.RH.Gilde.Ablage(modul)) do
    if not von or k == von then for _ in pairs(je) do n = n + 1 end end
  end
  return n
end

local function Welt(opt)
  local w = A.Welt(opt)
  local rob = w:Client({ name = "Rob", gilde = "Die Haendler" })
  local tom = w:Client({ name = "Tom", gilde = "Die Haendler" })
  w:Gilde("Die Haendler"):Dazu("Uwe", { online = true })     -- Mitglied ohne Addon
  for _, c in ipairs({ rob, tom }) do
    Freigabe(c)
    c:Lade(ordner .. "/GildeKern.lua")
  end
  return w, rob, tom
end
'''

SKRIPT_GRUND = KOPF + r'''
local w, rob, tom = Welt()
local mr, mt = Modul(rob, "runden"), Modul(tom, "runden")
mr.standWert = 111; mt.standWert = 222
Gleich(rob.RH.Gilde.Aktiv(), false, "vor dem Login nicht aktiv")
rob:Anmelden(); tom:Anmelden()
w:Warte(1)
Gleich(rob.RH.Gilde.Aktiv(), true, "Rob aktiv")
Gleich(rob.RH.Gilde.Name(), "Die Haendler", "Gildenname")
Pruefe(rob.RH.Gilde.Mitglied("Tom"), "Tom ist Mitglied (Kurzname)")
Pruefe(rob.RH.Gilde.Mitglied("Tom-Forever"), "Tom ist Mitglied (voll)")
Pruefe(rob.RH.Gilde.Mitglied("Uwe"), "Uwe ist Mitglied")
Pruefe(not rob.RH.Gilde.Mitglied("Tom-Anderswo"), "anderer Realm nicht")
Pruefe(not rob.RH.Gilde.Mitglied("Zed"), "Zed nicht")
Gleich(rob.env.C_ChatInfo.IsAddonMessagePrefixRegistered(rob.RH.Gilde.PREFIX), true, "Praefix angemeldet")
Pruefe(string.len(rob.RH.Gilde.PREFIX) <= 16, "Praefix <= 16")

-- hallo: zufaellig verzoegert (10-40 s), Antwort per Fluestern, Nachliefern auf beiden Seiten
Gleich(#w.protokoll, 0, "nichts sofort gesendet")
w:Warte(80)
local hallo = 0
for _, p in ipairs(w.protokoll) do if string.find(p.text, "kern^hallo", 1, true) then hallo = hallo + 1 end end
Pruefe(hallo >= 2 and hallo <= 4, "hallo und Antworten: " .. hallo)
local m = rob.RH.Gilde.Mitglieder()
Gleich(#m, 1, "Rob kennt ein Mitglied mit Addon (Uwe nicht, sich selbst nicht)")
Gleich(m[1].name, "Tom-Forever", "Name voll")
Gleich(m[1].kurz, "Tom", "Name kurz")
Gleich(m[1].version, "9.9.9", "Version")
Gleich(m[1].online, true, "online")
Gleich(#mr.nachgeliefert, 1, "Rob liefert Tom einmal nach")
Gleich(mr.nachgeliefert[1].an, "Tom-Forever", "an Tom")
Gleich(mr.nachgeliefert[1].seit, 0, "Tom hat noch nichts von Rob (seit je Paar, def.stand egal)")
Gleich(#mt.nachgeliefert, 1, "Tom liefert Rob einmal nach")
Gleich(mt.nachgeliefert[1].seit, 0, "Rob hat noch nichts von Tom")
Pruefe(m[1].konto and m[1].konto == tom.RH.Gilde.Konto(), "Konto im hallo mitgeschickt")

-- Freigabe: aus -> nichts; an -> geht
Gleich(rob.RH.Gilde.Sende("runden", "eintrag", { k = "a", w = 1 }), false, "ohne Freigabe nichts")
Gleich(rob.RH.Gilde.Sende("runden", "widerruf", { m = "runden", k = "*" }), true, "Widerruf geht immer")
w:Warte(3)
rob.RH.GildeFreigabe.an.runden = true

-- Format: Sonderzeichen, UTF-8, Zahlen, Wahrheitswerte
local text = "A^b;c,d=e|f%g\n\"Äpfel\" |cff00ff00|Hitem:2589|h[Leinenstoff]|h|r"
Gleich(rob.RH.Gilde.Sende("runden", "probe", { s = text, n = 123456789012, neg = -5, f = 2.5, ja = true, nein = false, leer = "" }), true, "eingereiht")
w:Warte(3)
local e = mt.empfangen[#mt.empfangen]
Gleich(e.typ, "probe", "Typ")
Gleich(e.absender, "Rob-Forever", "Absender normalisiert")
Gleich(e.daten.s, text, "Text unveraendert")
Gleich(e.daten.n, 123456789012, "grosse Zahl"); Gleich(e.daten.neg, -5, "negativ"); Gleich(e.daten.f, 2.5, "Bruch")
Gleich(e.daten.ja, true, "true"); Gleich(e.daten.nein, false, "false"); Gleich(e.daten.leer, "", "leerer Text")

-- Ungueltiges wird abgelehnt
Gleich(rob.RH.Gilde.Sende("runden", "x", { tief = { 1 } }), false, "verschachtelt")
Gleich(rob.RH.Gilde.Sende("runden", "x", { ["a b"] = 1 }), false, "Schluessel mit Leerzeichen")
Gleich(rob.RH.Gilde.Sende("runden", "x", { g = A.Geheim("x") }), false, "geheimer Wert")
Gleich(rob.RH.Gilde.Sende("Ru-n", "x", {}), false, "Modulname")
Gleich(rob.RH.Gilde.Sende("runden", "x", {}, "Zed"), false, "Fluestern an Fremden")
Gleich(rob.RH.Gilde.Registriere("kern", {}), false, "kern ist reserviert")

-- Grosse Liste: mehrere Stuecke <= 255 Bytes, Takt <= 1 je Sekunde, kommt vollstaendig an
local liste = {}
for i = 1, 60 do liste[i] = { item = 100000 + i, preis = i * 1000, name = "Ding Nummer " .. i .. " äöü" } end
local vorher = #w.protokoll
Gleich(rob.RH.Gilde.Sende("runden", "liste", liste), true, "Liste eingereiht")
w:Warte(40)
local e2 = mt.empfangen[#mt.empfangen]
Gleich(e2.typ, "liste", "Liste angekommen")
Gleich(#e2.daten, 60, "60 Datensaetze")
Gleich(e2.daten[60].name, "Ding Nummer 60 äöü", "letzter Datensatz")
local stuecke, letzte = 0, nil
for i = vorher + 1, #w.protokoll do
  local p = w.protokoll[i]
  Pruefe(string.len(p.text) <= 255, "Stueck zu lang: " .. string.len(p.text))
  if p.von == "Rob-Forever" then
    stuecke = stuecke + 1
    if letzte then Pruefe(p.uhr - letzte >= 0.999, "Takt: " .. (p.uhr - letzte)) end
    letzte = p.uhr
  end
end
Pruefe(stuecke >= 8, "mehrere Stuecke: " .. stuecke)

-- Fluestern an ein Mitglied
Gleich(rob.RH.Gilde.Sende("runden", "privat", { a = 1 }, "Tom"), true, "Fluestern")
w:Warte(3)
Gleich(mt.empfangen[#mt.empfangen].typ, "privat", "Fluestern angekommen")
Gleich(w.protokoll[#w.protokoll].kanal, "WHISPER", "Kanal")
Gleich(w.protokoll[#w.protokoll].ziel, "Tom-Forever", "Ziel voll")

-- Ablage und Widerruf
rob.RH.Gilde.Sende("runden", "eintrag", { k = "r1", w = 5 })
rob.RH.Gilde.Sende("runden", "eintrag", { k = "r2", w = 6 })
w:Warte(5)
local ab = tom.RH.Gilde.Ablage("runden")
Pruefe(ab["Rob-Forever"] and ab["Rob-Forever"].r1 and ab["Rob-Forever"].r2, "Ablage hat r1 und r2")
Pruefe(tom.env.RobsHandelDB.gilde["Die Haendler"].runden["Rob-Forever"].r1.t, "Eintrag mit Zeit t")
rob.RH.Gilde.Sende("runden", "widerruf", { m = "runden", k = "r1" })
w:Warte(3)
Pruefe(ab["Rob-Forever"].r1 == nil and ab["Rob-Forever"].r2 ~= nil, "r1 widerrufen")
Gleich(mt.empfangen[#mt.empfangen].typ, "widerruf", "Modul sieht den Widerruf")
rob.RH.Gilde.Sende("runden", "widerruf", { m = "runden", k = "*" })
w:Warte(3)
Gleich(ab["Rob-Forever"], nil, "alles widerrufen")

-- BeiNeu: gedrosselt
local aufrufe = {}
tom.RH.Gilde.BeiNeu(function() table.insert(aufrufe, w.uhr) end)
for i = 1, 8 do rob.RH.Gilde.Sende("runden", "eintrag", { k = "b" .. i, w = i }) end
w:Warte(15)
Pruefe(#aufrufe >= 1, "BeiNeu gerufen")
for i = 2, #aufrufe do Pruefe(aufrufe[i] - aufrufe[i - 1] >= 1.999, "BeiNeu hoechstens alle 2 s") end
Pruefe(#aufrufe < 8, "BeiNeu gebuendelt: " .. #aufrufe)

-- Nicht registriertes Modul: still ignoriert
rob.RH.GildeFreigabe.an.preise = true
Gleich(rob.RH.Gilde.Sende("preise", "x", { a = 1 }), true, "preise eingereiht")
w:Warte(3)
Gleich(#tom.fehler, 0, "keine Fehler bei Tom: " .. table.concat(tom.fehler, "; "))
Gleich(#rob.fehler, 0, "keine Fehler bei Rob: " .. table.concat(rob.fehler, "; "))
print("ALLES OK")
'''

SKRIPT_SPERREN = KOPF + r'''
local w, rob, tom = Welt()
local mt = Modul(tom, "runden"); Modul(rob, "runden")
rob.RH.GildeFreigabe.an.runden = true
rob:Anmelden(); tom:Anmelden()
w:Warte(80)
local n0 = #mt.empfangen

-- Kampf: Schlange haelt, danach geht sie
rob:Kampf(true)
Gleich(rob.RH.Gilde.Sende("runden", "k", { a = 1 }), true, "im Kampf eingereiht")
w:Warte(30)
Gleich(#mt.empfangen, n0, "im Kampf nichts gesendet")
Gleich(rob.RH.Gilde.Zustand().gehalten, "kampf", "gehalten: kampf")
rob:Slash("gilde")
Enthaelt(rob, "waiting until combat ends", "Status zeigt Kampf")
rob:Kampf(false)
w:Warte(8)
Gleich(#mt.empfangen, n0 + 1, "nach dem Kampf gesendet")

-- Instanz (das Spiel sperrt dort): Schlange haelt, nichts geht verloren
w.instanzSperre = true
rob:Instanz("raid")
rob.RH.Gilde.Sende("runden", "i", { a = 2 })
w:Warte(60)
Gleich(#mt.empfangen, n0 + 1, "in der Instanz nichts gesendet")
for _, p in ipairs(w.protokoll) do Pruefe(p.ergebnis == 0, "kein Fehlversuch in der Instanz") end
rob:Instanz(nil)
w:Warte(8)
Gleich(#mt.empfangen, n0 + 2, "nach der Instanz gesendet")

-- Drossel des Spiels: Stueck bleibt in der Schlange und geht spaeter
w.drossel = { stoss = 1, jeSekunde = 0.3 }
local liste = {}
for i = 1, 30 do liste[i] = { item = i, preis = i * 7, name = "Langer Name fuer Stueckelung " .. i } end
rob.RH.Gilde.Sende("runden", "gross", liste)
w:Warte(120)
local gedrosselt = 0
for _, p in ipairs(w.protokoll) do if p.ergebnis == A.Enum.SendAddonMessageResult.AddonMessageThrottle then gedrosselt = gedrosselt + 1 end end
Pruefe(gedrosselt > 0, "Drossel ausgeloest")
Gleich(mt.empfangen[#mt.empfangen].typ, "gross", "trotz Drossel vollstaendig")
Gleich(#mt.empfangen[#mt.empfangen].daten, 30, "30 Datensaetze")
w.drossel = { stoss = 10, jeSekunde = 1 }
print("ALLES OK")
'''

SKRIPT_FREMDE = KOPF + r'''
local w, rob, tom = Welt()
local mr = Modul(rob, "runden"); Modul(tom, "runden")
tom.RH.GildeFreigabe.an.runden = true
local zed = w:Client({ name = "Zed" })                       -- nicht in der Gilde
Freigabe(zed); zed:Lade(ordner .. "/GildeKern.lua")
rob:Anmelden(); tom:Anmelden(); zed:Anmelden()
w:Warte(80)
local n0 = #mr.empfangen

-- Fremder fluestert eine gut gebaute Nachricht: verworfen (auch nach neuer Gildenliste)
zed.RH.GildeFreigabe.an.runden = true
local text = zed.RH.Gilde._Kodiere("runden", "eintrag", { k = "x", w = 1 })
local st = zed.RH.Gilde._Zerteile(text)
zed.env.C_ChatInfo.SendAddonMessage(rob.RH.Gilde.PREFIX, st[1], "WHISPER", "Rob")
w:Warte(40)
Gleich(#mr.empfangen, n0, "Fremder verworfen")
Pruefe(rob.RH.Gilde.stat.fremd >= 1, "fremd gezaehlt")
Gleich(zed.RH.Gilde.Aktiv(), false, "Zed ohne Gilde nicht aktiv")
Gleich(zed.RH.Gilde.Sende("runden", "x", {}), false, "Zed kann nicht senden")

-- Neues Mitglied: Nachricht wartet auf die Gildenliste und wird dann angenommen
local neu = w:Client({ name = "Nia" })
Freigabe(neu, { runden = true }); neu:Lade(ordner .. "/GildeKern.lua"); Modul(neu, "runden")
neu:Anmelden()
neu:TrittBei("Die Haendler")
w:Warte(3)
Gleich(neu.RH.Gilde.Aktiv(), true, "Nia aktiv nach Beitritt")
Gleich(neu.RH.Gilde.Sende("runden", "eintrag", { k = "n1", w = 9 }), true, "Nia sendet")
w:Warte(30)
local e = mr.empfangen[#mr.empfangen]
Pruefe(e and e.absender == "Nia-Forever", "Nachricht des neuen Mitglieds angenommen")

-- Absender ohne Realm (Form "Name"): wird normalisiert und erkannt
w.absenderForm = "kurz"
tom.RH.Gilde.Sende("runden", "kurz", { a = 1 })
w:Warte(3)
Gleich(mr.empfangen[#mr.empfangen].typ, "kurz", "kurzer Absender erkannt")
Gleich(mr.empfangen[#mr.empfangen].absender, "Tom-Forever", "kurzer Absender normalisiert")
w.absenderForm = "voll"

-- Doppelte Stuecke: nur einmal verarbeitet
local n1 = #mr.empfangen
local t2 = tom.RH.Gilde._Kodiere("runden", "doppelt", { a = 1 })
local s2 = tom.RH.Gilde._Zerteile(t2)
rob:Feuer("CHAT_MSG_ADDON", rob.RH.Gilde.PREFIX, s2[1], "GUILD", "Tom-Forever", "", 0, 0, "", 0)
rob:Feuer("CHAT_MSG_ADDON", rob.RH.Gilde.PREFIX, s2[1], "WHISPER", "Tom-Forever", "", 0, 0, "", 0)
Gleich(#mr.empfangen, n1 + 1, "doppelt nur einmal")
Pruefe(rob.RH.Gilde.stat.doppelt >= 1, "doppelt gezaehlt")

-- Unvollstaendig: Teil 1 von 2 verfaellt, kein Fehler
rob:Feuer("CHAT_MSG_ADDON", rob.RH.Gilde.PREFIX, "1zzz1:1:2:runden^x^1^a=n", "GUILD", "Tom-Forever", "", 0, 0, "", 0)
w:Warte(400)
rob:Feuer("CHAT_MSG_ADDON", rob.RH.Gilde.PREFIX, "1zzz2:1:1:runden^y^1^a=n1", "GUILD", "Tom-Forever", "", 0, 0, "", 0)
Gleich(rob.RH.Gilde.Zustand().puffer, 0, "Puffer verfallen")

-- Neueres Format und Muell: verworfen, gezaehlt, kein Fehler
rob:Feuer("CHAT_MSG_ADDON", rob.RH.Gilde.PREFIX, "2abc:1:1:irgendwas", "GUILD", "Tom-Forever", "", 0, 0, "", 0)
rob:Feuer("CHAT_MSG_ADDON", rob.RH.Gilde.PREFIX, "1abc:1:1:kaputt", "GUILD", "Tom-Forever", "", 0, 0, "", 0)
rob:Feuer("CHAT_MSG_ADDON", rob.RH.Gilde.PREFIX, "1abd:9:2:x", "GUILD", "Tom-Forever", "", 0, 0, "", 0)
rob:Feuer("CHAT_MSG_ADDON", rob.RH.Gilde.PREFIX, "x", "PARTY", "Tom-Forever", "", 0, 0, "", 0)
Gleich(rob.RH.Gilde.stat.neuer, 1, "neueres Format gezaehlt")
Pruefe(rob.RH.Gilde.stat.kaputt >= 2, "defekt gezaehlt")
local tm
for _, x in ipairs(rob.RH.Gilde.Mitglieder()) do if x.kurz == "Tom" then tm = x end end
Gleich(tm.format, 2, "Tom hat neueres Format")
rob.ausgabe = {}
rob:Slash("gilde")
Enthaelt(rob, "newer format", "Status nennt neueres Format")

-- Geheime Argumente: verworfen, gezaehlt, kein Fehler
rob.geheim = true
local n2 = #mr.empfangen
tom.RH.Gilde.Sende("runden", "geheim", { a = 1 })
w:Warte(3)
Gleich(#mr.empfangen, n2, "geheim nicht verarbeitet")
rob.geheim = false
-- fremde Praefixe stoeren nicht, auch geheim
rob:Feuer("CHAT_MSG_ADDON", "AndereAddon", "x", "GUILD", "Tom-Forever")
rob:Feuer("CHAT_MSG_ADDON", A.Geheim("RobsHandelG"), A.Geheim("x"), A.Geheim("GUILD"), A.Geheim("Tom-Forever"))
Gleich(#rob.fehler, 0, "keine Fehler: " .. table.concat(rob.fehler, "; "))
print("ALLES OK")
'''

SKRIPT_ABLAGE = KOPF + r'''
local w, rob, tom = Welt()
Modul(rob, "runden"); Modul(tom, "runden")
rob:Anmelden(); tom:Anmelden()
w:Warte(80)
local G = rob.RH.Gilde
-- Deckel: hoechstens 2000 Eintraege je Modul, die aeltesten fallen
for i = 1, 2100 do G.Lege("runden", "Tom", "k" .. i, { t = w:Zeit() - 3000 + i }) end
local n = 0
for _, je in pairs(G.Ablage("runden")) do for _ in pairs(je) do n = n + 1 end end
Pruefe(n <= 2000 and n >= 1900, "Deckel 2000: " .. n)
Gleich(G.Ablage("runden")["Tom-Forever"].k1, nil, "aeltester weg")
Pruefe(G.Ablage("runden")["Tom-Forever"].k2100 ~= nil, "neuester da")
-- Zukunftszeit wird gekappt
G.Lege("runden", "Tom", "zukunft", { t = w:Zeit() + 10 * 86400 })
Pruefe(G.Ablage("runden")["Tom-Forever"].zukunft.t <= w:Zeit(), "Zukunft gekappt")
G.Entferne("runden", "Tom-Forever", "k2100")
Gleich(G.Ablage("runden")["Tom-Forever"].k2100, nil, "Entferne einzeln")
-- 90 Tage: beim naechsten Login weg
G.Lege("runden", "Tom", "uralt", { t = w:Zeit() - 91 * 86400 })
Pruefe(G.Ablage("runden")["Tom-Forever"].uralt ~= nil, "uralt erst einmal da")

-- /reload: Ablage und Mitglieder bleiben, alte Eintraege fallen
rob:Neuladen()
w:Warte(5)
G = rob.RH.Gilde
Gleich(G.Ablage("runden")["Tom-Forever"].uralt, nil, "aelter als 90 Tage weg")
Pruefe(G.Ablage("runden")["Tom-Forever"].k2099 ~= nil, "Rest bleibt")
Gleich(#G.Mitglieder(), 1, "Mitglieder nach /reload")

-- Daten einer anderen Gilde werden beim Login entfernt
rob.env.RobsHandelDB.gilde["Alte Gilde"] = { runden = { ["X-Forever"] = { a = { t = 1 } } } }
rob:Neuladen()
w:Warte(5)
Gleich(rob.env.RobsHandelDB.gilde["Alte Gilde"], nil, "andere Gilde weg")
Pruefe(rob.env.RobsHandelDB.gilde["Die Haendler"] ~= nil, "eigene Gilde bleibt")

-- Austritt: Funktionen sofort aus, Daten nach kurzer Bestaetigung weg
local G2 = tom.RH.Gilde
G2.Lege("runden", "Rob", "x", { t = w:Zeit() })
tom:Verlasse()
w:Warte(1)
Gleich(G2.Aktiv(), false, "nach Austritt aus")
Gleich(G2.Sende("runden", "widerruf", { m = "runden", k = "*" }), false, "nach Austritt kein Senden")
w:Warte(15)
Gleich(tom.env.RobsHandelDB.gilde, nil, "Gildendaten geloescht")
Gleich(#G2.Mitglieder(), 0, "keine Mitglieder")
tom:Slash("gilde")
Enthaelt(tom, "not in a guild", "Status ohne Gilde")

-- Login ohne Gilde mit alten Daten: geloescht
tom.env.RobsHandelDB.gilde = { ["Die Haendler"] = { runden = {} } }
tom:Neuladen()
w:Warte(15)
Gleich(tom.env.RobsHandelDB.gilde, nil, "Login ohne Gilde loescht")

-- Wieder beitreten: aktiv, hallo geht raus, Rob sieht Tom wieder
tom:TrittBei("Die Haendler")
w:Warte(60)
Gleich(tom.RH.Gilde.Aktiv(), true, "wieder aktiv")
local da = false
for _, x in ipairs(rob.RH.Gilde.Mitglieder()) do if x.kurz == "Tom" then da = true end end
Pruefe(da, "Rob sieht Tom nach Wiedereintritt")
Gleich(#rob.fehler + #tom.fehler, 0, "keine Fehler")
print("ALLES OK")
'''

SKRIPT_BEFEHL = KOPF + r'''
local w, rob, tom = Welt()
rob:Anmelden(); tom:Anmelden()
w:Warte(80)
-- /rh gilde test: Fluestern an sich selbst (3 Stuecke) und Gilde
rob:Slash("gilde test")
w:Warte(25)
Enthaelt(rob, "Test WHISPER: arrived", "Fluestern kam an")
Enthaelt(rob, "Test GUILD: arrived", "Gilde kam an")
Enthaelt(rob, "sender \"Rob-Forever\"", "Absenderform genannt")
Enthaelt(rob, "Test done: addon messages work.", "Test fertig")
Enthaelt(rob, "Sender found in guild roster: yes", "Absender in der Gildenliste")
Enthaelt(rob, 'RH.Name() = "Rob"', "RH.Name() genannt")
local whisper = 0
for _, p in ipairs(w.protokoll) do if p.kanal == "WHISPER" and p.ziel == "Rob-Forever" then whisper = whisper + 1 end end
Pruefe(whisper >= 3, "Test-Fluestern in Stuecken: " .. whisper)
-- Tom verarbeitet Robs Test-Nachricht nicht als Daten
Gleich(#tom.fehler, 0, "Tom ohne Fehler")

-- Test, wenn nichts ankommt (Spiel verwirft alles in der Instanz, Rob wartet): Hinweis, kein Fehler
rob.ausgabe = {}
w.instanzSperre = true
rob:Instanz("party")
rob:Slash("gilde test")
w:Warte(30)
Enthaelt(rob, "queue is on hold", "Test wartet in der Instanz")
rob:Instanz(nil)
w:Warte(30)
Enthaelt(rob, "Test done: addon messages work.", "Test nach der Instanz fertig")

-- Ohne Gilde: Fluestern-Test geht trotzdem
local solo = w:Client({ name = "Solo" })
Freigabe(solo); solo:Lade(ordner .. "/GildeKern.lua"); solo:Anmelden()
w:Warte(15)
solo:Slash("gilde test")
w:Warte(25)
Enthaelt(solo, "Test WHISPER: arrived", "Solo-Fluestern")
Enthaelt(solo, "Test done: addon messages work.", "Solo fertig")
Enthaelt(solo, "no guild roster", "Solo ohne Gildenliste")

-- Status, Hilfe, Deutsch
rob.ausgabe = {}
rob:Slash("gilde")
Enthaelt(rob, "Guild: Die Haendler", "Status Gilde")
Enthaelt(rob, "Members using GROB: 1 (online 1)", "Status Mitglieder")
Enthaelt(rob, "Queue: 0", "Status Schlange")
rob:Slash("gilde quatsch")
Enthaelt(rob, "/rh gilde test", "Hilfe")
local de = w:Client({ name = "Dora", gilde = "Die Haendler", sprache = "deDE" })
Freigabe(de); de:Lade(ordner .. "/GildeKern.lua"); de:Anmelden()
w:Warte(60)
de:Slash("gilde")
Enthaelt(de, "Gilde: Die Haendler", "Status deutsch")
Enthaelt(de, "Freigegeben: nichts", "Freigabe deutsch")
Gleich(#rob.fehler + #solo.fehler + #de.fehler, 0, "keine Fehler")
print("ALLES OK")
'''

SKRIPT_WIDERRUF = KOPF + r'''
local w, rob, tom = Welt()
Modul(rob, "preise"); Modul(tom, "preise")
rob:Anmelden(); tom:Anmelden()
w:Warte(80)
-- Befund 1: Tom an, 150 Preise (15 Nachrichten), nach 15 s aus + Widerruf: bei Rob danach 0 Preise von Tom
tom.RH.GildeFreigabe.an.preise = true
for j = 0, 14 do
  local l = {}
  for i = 1, 10 do l[i] = { k = "i" .. (j * 10 + i), w = j * 10 + i, t = w:Zeit() } end
  Gleich(tom.RH.Gilde.Sende("preise", "eintraege", l), true, "Preise eingereiht")
end
w:Warte(15)
Pruefe(tom.RH.Gilde.Zustand().schlange > 0, "nach 15 s wartet noch etwas")
Pruefe(Zahl(rob, "preise", "Tom-Forever") > 0, "einiges ist schon angekommen")
tom.RH.GildeFreigabe.an.preise = false
Gleich(tom.RH.Gilde.Sende("preise", "widerruf", { m = "preise", k = "*" }), true, "Widerruf eingereiht")
Pruefe(tom.RH.Gilde.Zustand().schlange <= 3, "wartende Preise verworfen: " .. tom.RH.Gilde.Zustand().schlange)
w:Warte(300)
Gleich(Zahl(rob, "preise", "Tom-Forever"), 0, "bei Rob 0 Preise von Tom")

-- Freigabe aus OHNE (angekommenen) Widerruf: Rest wird vor dem Senden verworfen
tom.RH.GildeFreigabe.an.preise = true
for j = 0, 9 do
  local l = {}
  for i = 1, 10 do l[i] = { k = "j" .. (j * 10 + i), w = 1, t = w:Zeit() } end
  tom.RH.Gilde.Sende("preise", "eintraege", l)
end
w:Warte(5)
tom.RH.GildeFreigabe.an.preise = false
w:Warte(120)
Gleich(tom.RH.Gilde.Zustand().schlange, 0, "Schlange leer")
Pruefe(Zahl(rob, "preise", "Tom-Forever") < 100, "nicht alles angekommen: " .. Zahl(rob, "preise", "Tom-Forever"))

-- Befund 11: Widerruf mit Zahl-Schluessel trifft Zahl- und Text-Schluessel der Ablage
rob.RH.Gilde.Entferne("preise", "Tom", nil)
rob.RH.Gilde.Lege("preise", "Tom", 4711, { t = w:Zeit() })
rob.RH.Gilde.Lege("preise", "Tom", "4712", { t = w:Zeit() })
tom.RH.Gilde.Sende("preise", "widerruf", { m = "preise", k = 4711 })
tom.RH.Gilde.Sende("preise", "widerruf", { m = "preise", k = 4712 })
w:Warte(5)
Gleich(rob.RH.Gilde.Ablage("preise")["Tom-Forever"], nil, "beide widerrufen")

-- Befund 2: volle Schlange - Widerruf und Kern verdraengen Nicht-Dringendes
tom.RH.GildeFreigabe.an.preise = true
local gross = {}
for i = 1, 150 do gross[i] = { k = "g" .. i, w = i, name = "Ein recht langer Name " .. i } end
local n = 0
while tom.RH.Gilde.Sende("preise", "eintraege", gross) do n = n + 1; if n > 50 then break end end
Pruefe(n >= 1 and n < 50, "Schlange laeuft voll: " .. n)
Gleich(tom.RH.Gilde.Sende("kern", "hallo", { v = "x" }), true, "Kern trotz voller Schlange")
Gleich(tom.RH.Gilde.Sende("runden", "widerruf", { m = "runden", k = "*" }), true, "Widerruf trotz voller Schlange")
Gleich(#rob.fehler + #tom.fehler, 0, "keine Fehler")
print("ALLES OK")
'''

SKRIPT_PAAR = KOPF + r'''
local w, rob, tom = Welt()
local mr, mt = Modul(rob, "runden"), Modul(tom, "runden")
rob.RH.GildeFreigabe.an.runden = true; tom.RH.GildeFreigabe.an.runden = true
rob:Anmelden(); tom:Anmelden()
w:Warte(80)
-- Tom schickt zwei Eintraege, Rob einen
local t0 = w:Zeit()
tom.RH.Gilde.Sende("runden", "eintrag", { k = "a", w = 1, t = t0 - 50 })
tom.RH.Gilde.Sende("runden", "eintrag", { k = "b", w = 2, t = t0 - 20 })
rob.RH.Gilde.Sende("runden", "eintrag", { k = "r", w = 3, t = t0 - 30 })
w:Warte(10)
Gleich(Zahl(rob, "runden", "Tom-Forever"), 2, "Rob hat 2 von Tom")
-- Rob loggt nach 11 min neu ein: Tom bekommt seit = neuestes t, das Rob von Tom hat; Rob bekommt seit = was Tom von Rob hat
w:Warte(660)
mt.nachgeliefert = {}
rob:Neuladen()
Freigabe(rob, { runden = true })
mr = Modul(rob, "runden")
w:Warte(80)
Gleich(#mt.nachgeliefert, 1, "Tom liefert Rob nach")
Gleich(mt.nachgeliefert[1].an, "Rob-Forever", "an Rob")
Gleich(mt.nachgeliefert[1].seit, t0 - 20, "seit = neuestes t, das Rob von Tom hat")
Gleich(#mr.nachgeliefert, 1, "Rob liefert Tom nach")
Gleich(mr.nachgeliefert[1].seit, t0 - 30, "seit = neuestes t, das Tom von Rob hat")
-- Rob verliert seine Ablage: nach weiteren 11 min seit = 0 (S2 des Reviews)
w:Warte(660)
mt.nachgeliefert = {}
rob.env.RobsHandelDB.gilde = nil
rob:Neuladen()
Freigabe(rob, { runden = true }); Modul(rob, "runden")
w:Warte(80)
Gleich(#mt.nachgeliefert, 1, "Tom liefert wieder")
Gleich(mt.nachgeliefert[1].seit, 0, "Rob hat nichts mehr -> seit 0")
-- Konto stabil ueber /reload
local k1 = rob.RH.Gilde.Konto()
Pruefe(type(k1) == "string" and #k1 >= 6, "Konto erzeugt")
rob:Neuladen(); Freigabe(rob)
Gleich(rob.RH.Gilde.Konto(), k1, "Konto stabil")
Pruefe(tom.RH.Gilde.Konto() ~= k1, "anderes Konto")
Gleich(#rob.fehler + #tom.fehler, 0, "keine Fehler")
print("ALLES OK")
'''

SKRIPT_LIEFERN = KOPF + r'''
local w = A.Welt()
local namen = { "Rob", "Tom", "Nia", "Ole" }
local c = {}
for _, n in ipairs(namen) do
  c[n] = w:Client({ name = n, gilde = "Die Haendler" })
  Freigabe(c[n], { runden = true })
  c[n]:Lade(ordner .. "/GildeKern.lua")
end
-- Rob liefert jedem mehrere Stuecke nach
c.Rob.RH.Gilde.Registriere("runden", { nachliefern = function(an, seit)
  local l = {}
  for i = 1, 40 do l[i] = { k = "x" .. i, name = "Eintrag fuer Stueckelung " .. i } end
  c.Rob.RH.Gilde.Sende("runden", "eintraege", l, an)
end })
for _, n in ipairs(namen) do c[n]:Anmelden() end
w:Warte(200)
-- je Empfaenger: erstes und letztes Fluester-Stueck von Rob mit Daten
local spanne = {}
for _, p in ipairs(w.protokoll) do
  if p.von == "Rob-Forever" and p.kanal == "WHISPER" and string.find(p.text, "runden^", 1, true) then
    local s = spanne[p.ziel] or { a = p.uhr }
    s.e = p.uhr
    spanne[p.ziel] = s
  end
end
-- Folgestuecke tragen den Modulnamen nicht; Zeitspanne ueber alle Stuecke an dieses Ziel nach dem ersten
for _, p in ipairs(w.protokoll) do
  local s = spanne[p.ziel]
  if p.von == "Rob-Forever" and p.kanal == "WHISPER" and s and p.uhr > s.a and not string.find(p.text, "kern^", 1, true) then
    s.e = math.max(s.e, p.uhr)
  end
end
local liste = {}
for ziel, s in pairs(spanne) do table.insert(liste, s) end
Gleich(#liste, 3, "drei Empfaenger")
for _, x in ipairs(liste) do
  local gleichzeitig = 0
  for _, y in ipairs(liste) do if y.a <= x.a and y.e >= x.a then gleichzeitig = gleichzeitig + 1 end end
  Pruefe(gleichzeitig <= 2, "hoechstens 2 gleichzeitig: " .. gleichzeitig)
end

-- Online-Pruefung vor jedem Fluester-Stueck: Tom geht offline -> Rest verworfen
local l = {}
for i = 1, 60 do l[i] = { k = "y" .. i, name = "Noch ein langer Eintrag " .. i } end
Gleich(c.Rob.RH.Gilde.Sende("runden", "eintraege", l, "Tom"), true, "an Tom eingereiht")
w:Warte(3)
c.Tom:Abmelden()
local ab = w.uhr
w:Warte(60)
for _, p in ipairs(w.protokoll) do
  Pruefe(not (p.ziel == "Tom-Forever" and p.uhr > ab + 1.5), "nach dem Abmelden nichts mehr an Tom")
end
Gleich(c.Rob.RH.Gilde.Zustand().schlange, 0, "Schlange leer")

-- Befund 9: Nia verlaesst die Gilde -> ihre Daten und ihr Mitgliedseintrag weg
c.Rob.RH.Gilde.Lege("runden", "Nia", "n1", { t = w:Zeit() })
c.Rob.RH.Gilde.Lege("preise", "Nia", "n2", { t = w:Zeit() })
c.Rob.RH.Gilde.Lege("runden", "Ole", "o1", { t = w:Zeit() })
c.Nia:Verlasse()
w:Warte(5)
Gleich(c.Rob.RH.Gilde.Ablage("runden")["Nia-Forever"], nil, "Nias Runden weg")
Gleich(c.Rob.RH.Gilde.Ablage("preise")["Nia-Forever"], nil, "Nias Preise weg")
Pruefe(c.Rob.RH.Gilde.Ablage("runden")["Ole-Forever"] ~= nil, "Ole bleibt")
Gleich(c.Rob.env.RobsHandelDB.gilde["Die Haendler"]._kern.mitglieder["Nia-Forever"], nil, "Nia nicht mehr Mitglied")
Pruefe(c.Rob.env.RobsHandelDB.gilde["Die Haendler"]._kern.mitglieder["Tom-Forever"] ~= nil, "Tom (offline) bleibt")
Gleich(#c.Rob.fehler, 0, "keine Fehler: " .. table.concat(c.Rob.fehler, "; "))
print("ALLES OK")
'''

SKRIPT_ICH = KOPF + r'''
local w = A.Welt()
local rob = w:Client({ name = "Rob", gilde = "Die Haendler", nachname = "Haendler" })
Freigabe(rob); rob:Lade(ordner .. "/GildeKern.lua"); rob:Anmelden()
local G = rob.RH.Gilde
Pruefe(G.Ich("Rob"), "Rob"); Pruefe(G.Ich("Rob-Forever"), "Rob-Forever"); Pruefe(G.Ich("rob-forever"), "klein")
Pruefe(G.Ich("Rob Haendler"), "RH.Name() mit Nachname")
Pruefe(not G.Ich("Rob-Anderswo"), "anderer Realm")
Pruefe(not G.Ich("Rob Haendler-Anderswo"), "Nachname, anderer Realm")
Pruefe(not G.Ich("Tom"), "Tom"); Pruefe(not G.Ich(nil), "nil"); Pruefe(not G.Ich(A.Geheim("Rob")), "geheim")
-- geheime Einheit bei PLAYER_GUILD_UPDATE: kein Fehler
rob:Feuer("PLAYER_GUILD_UPDATE", A.Geheim("player"))
w:Warte(5)
Gleich(#rob.fehler, 0, "keine Fehler")
print("ALLES OK")
'''


def lauf(testfall, skript):
    with tempfile.TemporaryDirectory() as ordner:
        datei = Path(ordner) / "gilde.lua"
        datei.write_text(skript, encoding="utf8")
        r = subprocess.run([str(LUA), str(datei), str(QUELLE), str(ATTRAPPE)], capture_output=True, text=True, timeout=120,
                           encoding="utf8", errors="replace")
    testfall.assertEqual(r.returncode, 0, r.stdout + r.stderr)
    testfall.assertIn("ALLES OK", r.stdout, r.stdout + r.stderr)


@unittest.skipUnless(LUA, "kein lua5.1")
class ZweiClients(unittest.TestCase):
    def test_grundlagen(self):
        lauf(self, SKRIPT_GRUND)

    def test_kampf_instanz_drossel(self):
        lauf(self, SKRIPT_SPERREN)

    def test_fremde_geheim_doppelt(self):
        lauf(self, SKRIPT_FREMDE)

    def test_ablage_deckel_austritt(self):
        lauf(self, SKRIPT_ABLAGE)

    def test_befehl_und_selbsttest(self):
        lauf(self, SKRIPT_BEFEHL)

    def test_widerruf_verwirft_wartendes(self):
        lauf(self, SKRIPT_WIDERRUF)

    def test_abgleich_je_paar(self):
        lauf(self, SKRIPT_PAAR)

    def test_nachliefern_begrenzt_online_austritt(self):
        lauf(self, SKRIPT_LIEFERN)

    def test_ich(self):
        lauf(self, SKRIPT_ICH)


class Aufbau(unittest.TestCase):
    def setUp(self):
        self.lua = DATEI.read_text(encoding="utf8")

    def test_praefix_kurz(self):
        praefix = re.search(r'local PREFIX = "([^"]+)"', self.lua).group(1)
        self.assertLessEqual(len(praefix), 16)

    def test_kein_onupdate_keine_globalen(self):
        self.assertNotIn("OnUpdate", self.lua.replace("Kein OnUpdate", ""))
        self.assertNotIn("SetScript", self.lua)
        self.assertIsNone(re.search(r"^[A-Za-z_][A-Za-z0-9_]*\s*=", self.lua, re.M), "keine Globalen")
        self.assertIsNone(re.search(r"^do\b", self.lua, re.M), "keine freistehenden do-Bloecke")

    def test_nur_kern_sendet(self):
        for datei in QUELLE.glob("*.lua"):
            if datei.name != "GildeKern.lua":
                self.assertNotIn("SendAddonMessage", datei.read_text(encoding="utf8"), datei.name)

    def test_schnittstelle(self):
        for f in ("Registriere", "Sende", "Aktiv", "Name", "Mitglied", "Ablage", "Lege", "Entferne", "Mitglieder", "BeiNeu"):
            self.assertIn("function G.%s(" % f, self.lua)
        self.assertIn("function RH.GildeBefehl(", self.lua)

    def test_geheime_werte_geprueft(self):
        handler = self.lua.split('RH.Bei("CHAT_MSG_ADDON"')[1].split("end)")[0]
        self.assertLess(handler.index("Geheim(prefix)"), handler.index("prefix ~= PREFIX"))


if __name__ == "__main__":
    unittest.main()
