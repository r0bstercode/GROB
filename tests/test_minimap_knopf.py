"""Eigener Minimap-Knopf in Leiste.lua (Welle 7, neu geschrieben): Rauchtest mit Attrappen fuer Minimap, Maus und Rahmen.

Geprueft: Der Knopf entsteht einmal (nur ohne LibDBIcon und nur mit Minimap), steht an der gespeicherten Stelle (Winkel in
Grad in RobsHandelDB.minimap.minimapPos, sonst die Vorgabe), Ziehen mit der Maus aendert und speichert den Winkel (ueber
RH.Spaeter, mit Ende bei Loslassen, OnDragStop oder nach der Hoechstdauer), hide blendet aus, Klick und Tooltip sind
angeschlossen, im Kampf beginnt kein Ziehen. Dazu Strukturregeln am Quelltext.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_addon import ohne_text
from tests.test_listen_edit import LUA

QUELLE = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel"

SKRIPT = r'''
local QUELLE = arg[1]
local function Gleich(a, b, was) if a ~= b then error(was .. ": erwartet " .. tostring(b) .. ", ist " .. tostring(a), 2) end end
local function Nah(a, b, was) if type(a) ~= "number" or math.abs(a - b) > 0.01 then error(was .. ": erwartet " .. tostring(b) .. ", ist " .. tostring(a), 2) end end
local function Wahr(a, was) if not a then error(was, 2) end end

-- Rahmen-Attrappe: merkt Punkte, Skripte, Sichtbarkeit, Texturen
local gebaut = {}
local function Rahmen(art, name, eltern)
  local f = { art = art, name = name, eltern = eltern, skripte = {}, texturen = {}, sichtbar = true, punkte = {}, ebene = 1 }
  function f:SetSize(b, h) self.b, self.h = b, h end
  function f:SetFrameStrata(s) self.strata = s end
  function f:SetFrameLevel(e) self.ebene = e end
  function f:GetFrameLevel() return self.ebene end
  function f:EnableMouse(v) self.maus = v end
  function f:RegisterForClicks(...) self.klicks = { ... } end
  function f:RegisterForDrag(...) self.drag = { ... } end
  function f:SetScript(n, fn) self.skripte[n] = fn end
  function f:ClearAllPoints() self.punkte = {} end
  function f:SetPoint(a, rel, b, x, y) table.insert(self.punkte, { a, rel, b, x, y }) end
  function f:Show() self.sichtbar = true end
  function f:Hide() self.sichtbar = false end
  function f:IsShown() return self.sichtbar end
  function f:CreateTexture(_, schicht, _, stufe)
    local t = { schicht = schicht, stufe = stufe }
    function t:SetSize(b, h) self.b = b end
    function t:SetPoint() end
    function t:SetTexture(x) self.datei = x end
    function t:SetColorTexture(r, g, b, a) self.farbe = { r, g, b, a } end
    function t:SetMask(m) self.maske = m end
    function t:SetTexCoord() end
    function t:SetBlendMode(m) self.blend = m end
    table.insert(self.texturen, t)
    return t
  end
  if art == "Button" then table.insert(gebaut, f) end
  return f
end
CreateFrame = Rahmen

-- Minimap 140 breit, Mitte bei (500, 400) in eigenen Einheiten, Skalierung 2
local function NeueMinimap()
  local m = Rahmen("Frame", "Minimap")
  function m:GetWidth() return 140 end
  function m:GetCenter() return 500, 400 end
  function m:GetEffectiveScale() return 2 end
  return m
end
Minimap = NeueMinimap()
local maus = { x = 0, y = 0, unten = true }
function GetCursorPosition() return maus.x, maus.y end
function IsMouseButtonDown(t) return maus.unten end
local kampf = false
function InCombatLockdown() return kampf end
local jetzt = 1000
function GetTime() return jetzt end
function time() return 1796000000 end
function date() return "x" end
local tt = { zeilen = {} }
function tt:SetOwner(o, a) self.besitzer = o end
function tt:AddLine(t) table.insert(self.zeilen, t) end
function tt:Show() self.offen = true end
function tt:Hide() self.offen = false end
GameTooltip = tt
UIParent = Rahmen("Frame", "UIParent")

-- Kern-Attrappe
local RH = { ereignisse = {}, zeitgeber = {}, version = "0.0.0-test", bereit = true, fehler = {} }
function RH.Bei(e, f) RH.ereignisse[e] = RH.ereignisse[e] or {}; table.insert(RH.ereignisse[e], f) end
function RH.Fehler(was, err) table.insert(RH.fehler, was .. ": " .. tostring(err)) end
function RH.Sicher(was, f, ...) local ok, a, b = pcall(f, ...); if not ok then RH.Fehler(was, a) return nil end return a, b end
function RH.Spaeter(s, f) table.insert(RH.zeitgeber, { um = GetTime() + s, f = f }) end
function RH.Name() return "Tom Eiche" end
function RH.Gold(k) return tostring(k) end
local geoeffnet, menue = nil, nil
function RH.ZeigeFenster(a, b) geoeffnet = a .. "/" .. b end
function RH.ZeigeMenue(anker) menue = anker end
local function Takte()                                 -- wie Kern.lua: faellige Zeitgeber ausfuehren
  local liste = RH.zeitgeber; RH.zeitgeber = {}
  for i = 1, #liste do
    if jetzt >= liste[i].um then liste[i].f() else table.insert(RH.zeitgeber, liste[i]) end
  end
end
local function Login()
  for _, f in ipairs(RH.ereignisse["PLAYER_LOGIN"] or {}) do f() end
end
local function Lade()
  gebaut = {}
  local chunk = assert(loadfile(QUELLE .. "/Leiste.lua"))
  chunk("RobsHandel", RH)
  RH.ZeigeMenue = function(anker) menue = anker end   -- das echte Menue braucht mehr Attrappen; hier zaehlt nur der Aufruf
end
-- Mauspunkt (Bildschirm, Skalierung 2) unter einem Winkel um die Minimap-Mitte
local function MausBei(grad)
  maus.x = (500 + math.cos(math.rad(grad)) * 100) * 2
  maus.y = (400 + math.sin(math.rad(grad)) * 100) * 2
end
local function Lage(k)
  local p = k.punkte[1]
  Gleich(p[1], "CENTER", "Anker"); Gleich(p[2], Minimap, "an der Minimap"); Gleich(p[3], "CENTER", "Mitte der Minimap")
  local r = math.sqrt(p[4] * p[4] + p[5] * p[5])
  Nah(r, 70 + 2, "Radius: halbe Breite + RAND")
  return math.deg(math.atan2(p[5], p[4])) % 360
end

-- 1. Ohne Minimap: kein Knopf, kein Fehler
local alteMinimap = Minimap
Minimap = nil
RobsHandelDB = {}
Lade(); Login()
Gleich(#gebaut, 0, "ohne Minimap kein Knopf")
Gleich(#RH.fehler, 0, "ohne Minimap kein Fehler")
Minimap = alteMinimap

-- 2. Erster Login: Knopf entsteht einmal, Vorgabe-Stelle, sichtbar, Vorgabe wird nicht geschrieben
RH.ereignisse = {}
RobsHandelDB = {}
Lade(); Login(); Login()
Gleich(#gebaut, 1, "genau ein Knopf")
local k = gebaut[1]
Gleich(k.name, "RobsHandelMinimapButton", "globaler Name")
Gleich(k.eltern, Minimap, "Kind der Minimap")
Gleich(k.sichtbar, true, "ab Werk an")
Nah(Lage(k), 225, "Vorgabe-Winkel")
Gleich(RobsHandelDB.minimap.minimapPos, nil, "Vorgabe nicht gespeichert")
Gleich(#k.texturen, 4, "Ring, Grund, Symbol, Aufhellung")
Gleich(k.texturen[3].datei, "Interface\\Icons\\INV_Misc_Coin_02", "Symbol der Leiste")
Gleich(k.texturen[4].schicht, "HIGHLIGHT", "Aufhellen beim Draufzeigen")
Wahr(k.texturen[1].maske, "runde Maske")

-- 3. Klick und Tooltip angeschlossen
k.skripte.OnClick(k, "LeftButton"); Gleich(geoeffnet, "am_ah/kaufen", "Linksklick: Einkauf")
k.skripte.OnClick(k, "RightButton"); Gleich(menue, k, "Rechtsklick: Menue am Knopf")
k.skripte.OnEnter(k)
Gleich(tt.besitzer, k, "Tooltip am Knopf"); Gleich(tt.offen, true, "Tooltip offen")
Gleich(tt.zeilen[1], "GROB 0.0.0-test", "Tooltip-Inhalt")
k.skripte.OnLeave(k); Gleich(tt.offen, false, "Tooltip zu")
Gleich(k.drag[1], "LeftButton", "Ziehen mit links")

-- 4. Ziehen: folgt der Maus ueber RH.Spaeter, speichert den Winkel, endet bei OnDragStop
MausBei(90); maus.unten = true
k.skripte.OnDragStart(k)
Nah(RobsHandelDB.minimap.minimapPos, 90, "Winkel nach Beginn"); Nah(Lage(k), 90, "Knopf oben")
Gleich(#RH.zeitgeber, 1, "ein Schritt geplant")
MausBei(10); jetzt = jetzt + 0.05; Takte()
Nah(RobsHandelDB.minimap.minimapPos, 10, "Winkel folgt"); Nah(Lage(k), 10, "Knopf folgt")
MausBei(-30); jetzt = jetzt + 0.05; Takte()
Nah(RobsHandelDB.minimap.minimapPos, 330, "negativer Winkel als 0 bis 360")
k.skripte.OnDragStop(k)
jetzt = jetzt + 0.05; Takte()
Gleich(#RH.zeitgeber, 0, "nach dem Ende kein Schritt mehr")
MausBei(200); jetzt = jetzt + 0.05; Takte()
Nah(RobsHandelDB.minimap.minimapPos, 330, "nach dem Ende bleibt der Winkel")

-- 5. Loslassen ohne OnDragStop beendet das Ziehen auch
k.skripte.OnDragStart(k)
Nah(RobsHandelDB.minimap.minimapPos, 200, "neues Ziehen")
maus.unten = false; MausBei(120); jetzt = jetzt + 0.05; Takte()
Gleich(#RH.zeitgeber, 0, "losgelassen: Ende")
Nah(RobsHandelDB.minimap.minimapPos, 120, "letzte Stelle gespeichert")
MausBei(60); jetzt = jetzt + 0.05; Takte()
Nah(RobsHandelDB.minimap.minimapPos, 120, "danach unveraendert")

-- 6. Hoechstdauer
maus.unten = true
k.skripte.OnDragStart(k)
local schritte = 0
for i = 1, 5000 do
  if #RH.zeitgeber == 0 then break end
  jetzt = jetzt + 0.05; Takte(); schritte = schritte + 1
end
Gleich(#RH.zeitgeber, 0, "nach der Hoechstdauer Ende")
Wahr(schritte > 100 and schritte < 1000, "Ende nach etwa 30 s, Schritte: " .. schritte)
k.skripte.OnDragStop(k)

-- 7. Kampf: kein Ziehen
kampf = true; MausBei(45)
k.skripte.OnDragStart(k)
Gleich(#RH.zeitgeber, 0, "im Kampf kein Ziehen")
Nah(RobsHandelDB.minimap.minimapPos, 60, "Winkel unveraendert im Kampf")
kampf = false

-- 8. Gespeicherte Stelle und hide beim naechsten Laden
RH.ereignisse = {}
RobsHandelDB = { minimapAbWerk = 1, minimap = { minimapPos = 135, hide = true } }
Lade(); Login()
Gleich(#gebaut, 1, "Knopf")
k = gebaut[1]
Nah(Lage(k), 135, "Stelle aus der Ablage")
Gleich(k.sichtbar, false, "hide blendet aus")

-- 9. Unbrauchbarer oder zu grosser Winkel in der Ablage
RH.ereignisse = {}
RobsHandelDB = { minimapAbWerk = 1, minimap = { minimapPos = 495 } }
Lade(); Login()
Nah(Lage(gebaut[1]), 135, "495 Grad sind 135 Grad")
Gleich(gebaut[1].sichtbar, true, "ohne hide sichtbar")
RH.ereignisse = {}
RobsHandelDB = { minimapAbWerk = 1, minimap = { minimapPos = "kaputt" } }
Lade(); Login()
Nah(Lage(gebaut[1]), 225, "kein Winkel: Vorgabe")
Gleich(#RH.fehler, 0, "keine Fehler: " .. table.concat(RH.fehler, "; "))
print("ALLES OK")
'''


@unittest.skipUnless(LUA, "kein lua5.1")
class Rauchtest(unittest.TestCase):
    def test_eigener_minimap_knopf(self):
        with tempfile.TemporaryDirectory() as ordner:
            skript = Path(ordner) / "knopf.lua"
            skript.write_text(SKRIPT, encoding="utf8")
            r = subprocess.run([str(LUA), str(skript), str(QUELLE)], capture_output=True, text=True, timeout=60, encoding="utf8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALLES OK", r.stdout, r.stdout + r.stderr)


class Quelltext(unittest.TestCase):
    def setUp(self):
        roh = (QUELLE / "Leiste.lua").read_text(encoding="utf8")
        self.teil = roh[roh.index("local function MinimapAblage()"):roh.index("-- Menue: die Befehle als Knoepfe.")]

    def test_ohne_onupdate_timer_und_g_index(self):
        kern = ohne_text(self.teil)
        self.assertNotRegex(kern, r"OnUpdate|C_Timer|NewTicker|_G\s*[\[.]|StartMoving")
        self.assertIn("RH.Spaeter(ZIEH_SCHRITT", kern)
        self.assertRegex(self.teil, r"local ZIEH_HOECHSTENS = \d+")
        self.assertIn("InCombatLockdown", kern)

    def test_kein_fremder_bezug_im_knopf(self):
        self.assertNotIn("LibDBIcon", self.teil)
        self.assertNotRegex((QUELLE / "Leiste.lua").read_text(encoding="utf8"), r"(?m)^local RAND = .*LibDBIcon")


if __name__ == "__main__":
    unittest.main()
