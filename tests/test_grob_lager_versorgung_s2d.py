"""S2d: die Bereiche Lager (GrobLager.lua) und Versorgung (GrobVersorgung.lua) wie die Seiten /lager und /versorgung.

Struktur (ohne Interpreter): gleiche Bloecke und Woerter wie die Seiten (Abschnitt 8 der Gestaltungsregeln), Bausteine statt eigener
Zeilen, Geldregel, Ein Fenster (Einkauf nur zum Lesen, gekauft wird in der Kaufliste).
Lua (mit lua5.1, sonst uebersprungen): Grob.lua mit beiden Bereichen, jeder Reiter einmal gezeichnet: Kacheln, Filterleisten und Karten
ueberlappen nicht und bleiben in der Flaeche 760 x 500, Tabellen bleiben in ihrer Karte und sind nicht zu eng, Filterleisten passen in
die Breite; Englisch und Deutsch, je mit der Schaetzung von GB.TextBreite und mit 6,5 px je Zeichen (wie im Spiel). Kein neuer Rahmen
beim Neuzeichnen, Kampfregel, ohne Daten ein ruhiger Satz statt eines Fehlers.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.geld_lua import GELD_LUA, buchstaben
from tests.test_grob_fenster import QUELLE, funktionen, ohne_kommentare, sprachtabelle, text
from tests.test_grob_kalender import lua_interpreter

LUA = lua_interpreter()


def de_texte(datei):
    roh = text(datei)
    teil = roh[roh.index("local DE = {"):roh.index("local EN = {")]
    return dict(re.findall(r'(?m)^  (\w+) = "(.*)",$', teil))


class Struktur(unittest.TestCase):
    def test_lager_woerter_wie_die_seite(self):
        de = de_texte("GrobLager.lua")
        werte = set(de.values())
        for wort in ("Lagerwert", "davon frei", "reserviert", "Fürs AH", "Für den Händler", "Versorgung", "Differenz"):
            self.assertIn(wort, werte, wort)
        self.assertEqual(de["tage_mind"], "≥ %d")
        roh = ohne_kommentare(text("GrobLager.lua"))
        self.assertNotIn("Vorrat", werte)                                              # Reservierungsgrund heisst "Versorgung"
        self.assertEqual(set(sprachtabelle(text("GrobLager.lua"), "DE")), set(sprachtabelle(text("GrobLager.lua"), "EN")))
        t = dict(funktionen(roh))
        self.assertIn("GB.BaueTabelle(", t["BaueLager"])
        self.assertIn("GB.BaueFilterLeiste(", t["BaueLager"])
        self.assertIn("GB.BaueKachelReihe(", t["BaueLager"])
        self.assertIn("if GB.Kampf() then", t["ZeichneLager"].split("\n")[1])

    def test_versorgung_woerter_wie_die_seite(self):
        de = de_texte("GrobVersorgung.lua")
        for k, wort in (("k_gedeckt", "Posten gedeckt"), ("k_rest", "Rest kostet"), ("k_raid", "Raid reicht für"), ("k_abend", "Ein Raidabend kostet"),
                        ("zustand_unter_mindest", "Unter Mindest"), ("spalte_tod", "nach dem Tod"), ("heute_titel", "Heute kaufen"),
                        ("herstellen_titel", "Herstellen"), ("warten_titel", "Noch warten"), ("raid_kopf", "Taschencheck"),
                        ("gemessen_titel", "Gemessen gegen Katalog"), ("bf_titel", "Verbrauchsgüter und ihr Buff"),
                        ("bf_benutzt_titel", "Gesehene Benutzungen"), ("k_abende", "Raidabende gemessen")):
            self.assertEqual(de[k], wort, k)
        roh = ohne_kommentare(text("GrobVersorgung.lua"))
        t = dict(funktionen(roh))
        # Ein Fenster: kein Kaufknopf im Einkauf, nur der Weg in die Kaufliste
        self.assertNotRegex(roh, r"RH\.AH\.|RH\.Kauf\.Kaufe|PlaceAuctionBid")
        self.assertIn('RH.Grob.Springe("am_ah", "kaufen", { art = "vorrat" })', t["ZurKaufliste"])
        self.assertIn('a.a == "herstellen"', t["Auftraege"])
        # Geldregel: Grenze und Kosten im Einkauf genau, sonst regel
        bau = t["BaueVersorgung"]
        self.assertIn('titel = T("spalte_grenze"), art = "geld", breite = 104, geldart = "genau"', bau)
        self.assertIn('titel = T("spalte_kosten"), art = "geld", breite = 104, geldart = "genau"', bau)
        self.assertIn('titel = T("spalte_bis_ziel"), art = "geld", breite = 68 }', bau)


HARNESS = r"""
local ordner, locale = arg[1], arg[2]
local breit = tonumber(arg[3])
local function Laenge(s)
  s = string.gsub((string.gsub(tostring(s or ""), "|c%x%x%x%x%x%x%x%x", "")), "|r", "")
  s = string.gsub(s, "|T.-|t", "MM")
  local _, n = string.gsub(s, "[^\128-\191]", "")
  return n
end
local JETZT = os.time()
local texte = {}
local zaehler = { frame = 0 }
local function Attrappe(art)
  local o = { _shown = art ~= "Frame" and art ~= "Button", _scripts = {}, _alpha = 1 }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then return function(self, s) self._text = s; if s and s ~= "" then table.insert(texte, tostring(s)) end end
    elseif k == "GetText" then return function(self) return self._text end
    elseif k == "GetUnboundedStringWidth" and breit then return function(self) return breit * Laenge(self._text) end
    elseif k == "Show" then return function(self) self._shown = true; if self._scripts.OnShow then self._scripts.OnShow(self) end end
    elseif k == "Hide" then return function(self) self._shown = false end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "IsVisible" then return function(self) return true end
    elseif k == "SetScript" then return function(self, n, f) self._scripts[n] = f end
    elseif k == "GetScript" then return function(self, n) return self._scripts[n] end
    elseif k == "SetSize" then return function(self, w, h) self._w = w; self._h = h end
    elseif k == "SetWidth" then return function(self, w) self._w = w end
    elseif k == "SetHeight" then return function(self, h) self._h = h end
    elseif k == "GetWidth" then return function(self) return self._w or 0 end
    elseif k == "GetHeight" then return function(self) return self._h or 0 end
    elseif k == "SetAlpha" then return function(self, a) self._alpha = a end
    elseif k == "SetPoint" then return function(self, a, b, c, d, e) self._punkt = { a, b, c, d, e } end
    elseif k == "GetPoint" then return function(self) local p = self._punkt or {} return p[1], nil, p[3], p[4], p[5] end
    elseif k == "CreateTexture" then return function() return Attrappe("Texture") end
    elseif k == "CreateFontString" then return function() return Attrappe("FontString") end
    elseif k == "CreateLine" then return function() return Attrappe("Line") end
    elseif not string.match(k, "^%u") then return nil
    end
    return function() return nil end
  end })
end
CreateFrame = function(art) zaehler.frame = zaehler.frame + 1; return Attrappe(art or "Frame") end
UIParent = Attrappe("Frame")
GetLocale = function() return locale end
local tipp = {}
GameTooltip = Attrappe("Frame")
GameTooltip.SetOwner = function() tipp = {} end
GameTooltip.AddLine = function(_, s) table.insert(tipp, s) end
GameTooltip.SetText = function(_, s) table.insert(tipp, s) end
local kampf = false
InCombatLockdown = function() return kampf end
C_Item = { GetItemNameByID = function(i) return "Item " .. i end, GetItemCount = function(i, bank) if bank then return 7 end return 3 end }
time = os.time
date = os.date
GetTime = os.time
GetMoney = function() return 4000000 end
SlashCmdList = {}
UISpecialFrames = {}
print = function() end

local function Plaetze(liste)
  local p = {}
  for i, x in ipairs(liste) do table.insert(p, i .. ";" .. x[1] .. ";" .. x[2]) end
  return p
end
local function Char(t, b, a)
  return { taschen = { zeit = JETZT - 600, p = Plaetze(t) }, bank = { zeit = JETZT - 3600, p = Plaetze(b) },
           post = { zeit = JETZT - 3600, b = { { p = Plaetze({ { 14047, 20 } }) } } }, auktionen = { zeit = JETZT - 7200, p = Plaetze(a or {}) } }
end
RobsHandelDB = { grob = { bereich = "lager" }, nr = 7, zustand = {}, eintraege = {}, bestand = {
  ["Tom Eiche"] = Char({ { 13510, 3 }, { 13446, 8 }, { 14047, 40 } }, { { 12359, 60 }, { 13468, 2 } }, { { 14047, 20 } }),
  ["Lager Dienst"] = Char({ { 4625, 9 } }, { { 8846, 30 }, { 13463, 25 }, { 20452, 4 } }),
  ["Kleine Lieferantin mit langem Namen"] = Char({ { 13444, 12 } }, { { 8838, 50 } }),
  ["Vierter Charakter"] = Char({ { 2772, 80 } }, {}),
  ["Fuenfter Charakter"] = Char({ { 3858, 15 } }, {}),
} }

local RH = {}
RH.Bei = function() end
RH.Spaeter = function() end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Fehler = function(was, t) error(tostring(was) .. ": " .. tostring(t)) end
RH.Name = function() return "Tom Eiche" end
RH.bereit = true
RH.version = "0.38.0"
RH.nrBeimLaden = 7
RH.quittungGilt = true
RH.datenLage = "ok"
-- GELDREGEL

local LANG = "Major Healing Potion of the Very Long Name for Tests"
local function Paket()
  return {
    erzeugt = JETZT - 600, quittung = 7, preisstand = JETZT - 900,
    tooltip = { [13510] = { n = 353533 }, [13446] = { n = 12000, u = "behalten" }, [14047] = { n = 1250 }, [12359] = { n = 4000 },
                [8846] = { n = 9000 }, [13463] = { n = 20000, u = "raid" } },
    kopf = { v = 1, lw = 7458676, lwFrei = 5369601, lwPosten = 136, gold = 1261852 },
    uebersicht = { v = 1, raid = { r = 11, e = "abend", en = "Heavy Runecloth Bandage" }, leiste = { ah = 6461013, ahn = 35, hd = 26224, hdn = 13 } },
    versorgung = { profil = "Raid", kostenMindest = 70000, kostenZiel = 1400000, items = {
      { id = 13510, name = "Flask of the Titans", platz = "Flask", bestand = 3, min = 4, ziel = 8, max = 16, fehlt = 5, kosten = 1767665,
        zustand = "unter_mindest", aktion = "kaufen", orte = { { n = "Tom Eiche", t = 3, b = 0 } } },
      { id = 13446, name = LANG, platz = "Heiltrank", bestand = 8, min = 10, ziel = 20, max = 40, fehlt = 12, kosten = 144000,
        zustand = "unter_mindest", aktion = "warten" },
      { id = 20452, name = "Smoked Desert Dumplings", platz = "Essen", bestand = 4, min = 4, ziel = 10, max = 20, fehlt = 6, zustand = "unter_ziel",
        aktion = "farmen", ohnePreis = true },
      { id = 13463, name = "Dreamfoil", platz = "Kraut", bestand = 25, min = 10, ziel = 20, max = 30, fehlt = 0, zustand = "gedeckt", aktion = "" },
      { id = 8846, name = "Gromsblood", platz = "Kraut", bestand = 30, min = 5, ziel = 10, max = 20, fehlt = 0, zustand = "ueber_hoechst",
        aktion = "ueberschuss" },
    } },
    raid = { { id = 13510, name = "Flask of the Titans", je = 1 }, { id = 13446, name = LANG, je = 6, anderswo = "Lager Dienst: Bank 4" } },
    raidCharakter = "Tom Eiche",
    lagerhueter = { anzahl = 2, wert = 300000, items = {
      { id = 12359, name = "Thorium Bar", q = 1, menge = 60, urteil = "ladenhueter", regel = "r1", wert = 240000, gebuehren = 3000, eingestellt = 4,
        verkauft = 0, abgelaufen = 4, seitVerkauf = 40, empfehlung = "haendler", tage = 45, einstand = 180000, seitBeginn = false },
      { id = 8846, name = "Gromsblood", q = 1, menge = 30, urteil = "langsam", wert = 60000, empfehlung = "ah", tage = 12, seitBeginn = true },
    } },
    kapital = { anzahl = 2, einstand = 900000, wert = 1100000, jeCharakter = { { n = "Tom Eiche", einstand = 700000, wert = 900000 } }, items = {
      { id = 13510, name = "Flask of the Titans", q = 1, menge = 3, lager = 3, ah = 0, einstand = 900000, urteil = "gut", tage = 5, wert = 1060599,
        preis = 353533, deckung = 117, quote = 0.8 },
      { id = 13468, name = "Black Lotus", q = 2, menge = 2, lager = 2, ah = 0, einstand = 0, urteil = "offen", tage = 3, wert = 0, preis = 0 },
    } },
    einkauf = { { id = 13510, name = "Flask of the Titans", menge = 5, grenze = 353533, kosten = 1767665, regel = "mindest", lage = "günstig",
                  grund = "Vorrat unter Mindest" },
                { id = 8838, name = "Sungrass", menge = 9, grenze = 2000, kosten = 18000, regel = "billig", lage = "zu wenig Daten" } },
    einkaufSumme = 1785665, einkaufFrist = JETZT + 4 * 86400,
    auftraege = {
      { a = "kaufen", item = 13510, name = "Flask of the Titans", q = 1, menge = 5, grenze = 353533, einsatz = 1767665, beleg = "gemessen" },
      { a = "herstellen", item = 13452, name = "Elixir of the Mongoose", q = 1, menge = 5, ziel = 10, bestand = 5, grenze = 0, einsatz = 0,
        beleg = "vermutet", grund = "Vorrat unter Ziel" },
      { a = "herstellen", item = 13444, name = "Major Mana Potion", q = 1, menge = 4, ziel = 8, bestand = 4, einsatz = 64000 },
      { a = "einstellen", item = 14047, name = "Runecloth", q = 1, menge = 20, grenze = 1250 },
    },
    versVerbrauch = { n = 3, k = 1234600, kk = 1292400, runs = 5, letzt = JETZT - 86400, i = {
      { id = 13510, name = "Flask of the Titans", kat = 1, m = 1.7, a = 3, b = 3, u = "passt", v = 2, l = 2, r = 1, rq = "m" },
      { id = 13446, name = LANG, kat = 8, m = 4, a = 3, b = 8, u = "hoch", v = 6, l = 4, r = 1, rq = "k" },
    } },
    versBuffs = { n = 3, i = {
      { id = 13510, name = "Flask of the Titans", buff = "Flask of the Titans", d = 7200, ab = 3, nz = 5, nr = 5, raid = "haelt", tod = "bleibt" },
      { id = 21023, name = "Dirge's Kickin' Chimaerok Chops", buff = "Well Fed", d = 900, ab = 1, nz = 17, nr = 0, raid = "faellt", x = { 20452 } },
    } },
    kaufliste = { zeilen = { { item = 13510, name = "Flask of the Titans", bedarf = 5, limit = 353533, unter = 2, kosten = 1767665,
                               teile = { { art = "vorrat" } } } } },
  }
end
RH.daten = Paket()

for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "GrobKopf.lua", "Grob.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local zeichner = {}
local anmelden = RH.GrobBereich
RH.GrobBereich = function(k, baue, zeichne, ...) zeichner[k] = zeichne; return anmelden(k, baue, zeichne, ...) end
for _, f in ipairs({ "GrobLager.lua", "GrobVersorgung.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local function Aus(k, w) io.write(k, "=", (string.gsub(tostring(w), "\n", " / ")), "\n") end

local W, H = RH.Grob.Flaeche()
Aus("flaeche", W .. "x" .. H)

-- Lage eines Rahmens in der Seite p (x von links, y von oben nach unten positiv)
local function Rechteck(f, p)
  if f == p then return 0, 0, W, H end
  local pt = f._punkt
  if not pt or not pt[2] then return nil end
  local rx, ry, rw, rh = Rechteck(pt[2], p)
  if not rx then return nil end
  local ax, ay = rx, ry
  if pt[3] == "BOTTOMLEFT" then ay = ry + rh elseif pt[3] == "TOPRIGHT" then ax = rx + rw elseif pt[3] ~= "TOPLEFT" then return nil end
  if pt[1] ~= "TOPLEFT" then return nil end
  return ax + (pt[4] or 0), ay - (pt[5] or 0), f._w or 0, f._h or 0
end

local function Teile(p, bereich)
  local l = {}
  local function Dazu(name, f, hoch)
    if f and f._shown then
      local x, y, w, h = Rechteck(f, p)
      table.insert(l, { name = name, x = x, y = y, w = w, h = h or hoch })
    end
  end
  for i, k in ipairs(p.reihe1.kacheln) do Dazu("kachel." .. i, k) end
  assert(p.reihe2 == nil, "nur eine Kachelreihe")
  if bereich == "lager" then
    for n, f in pairs(p.leisten) do Dazu("leiste." .. n, f) end
    Dazu("karte", p.karte)
  else
    for r, liste in pairs(p.karten) do for i, k in ipairs(liste) do Dazu("karte." .. r .. "." .. i, k) end end
    Dazu("leiste.profil", p.profilLeiste, 16)
  end
  return l
end

local kopfZuBreit = {}
local function Tabellen(p, bereich)
  local l = {}
  local function Dazu(name, t)
    if t and (t._shown or bereich ~= "lager") and t._punkt and t._punkt[2] and t._punkt[2]._shown then
      local karte = t._punkt[2]
      table.insert(l, name .. ":" .. tostring(t._punkt[4]) .. ":" .. tostring(-(t._punkt[5] or 0)) .. ":" .. tostring(t._w or t.breite) .. ":" ..
                   tostring(t._h) .. ":" .. tostring(karte._w) .. ":" .. tostring(karte._h) .. ":" .. tostring(t.zuEng))
      -- Spaltenkoepfe: 6,5 px je Zeichen muessen in die Spalte passen (Zahlen und Geld rechtsbuendig, Item flexibel)
      for _, sp in ipairs(t.spalten) do
        if not sp.aus and sp.art ~= "item" and type(sp.titel) == "string" and sp.w and Laenge(sp.titel) * 6.5 > sp.w + 0.5 then
          table.insert(kopfZuBreit, name .. ":" .. sp.titel .. ":" .. sp.w)
        end
      end
    end
  end
  if bereich == "lager" then
    for n, t in pairs(p.tabellen or {}) do Dazu("lager." .. n, t) end
  else
    for _, n in ipairs({ "vorrat", "stunde", "heute", "herstellen", "warten", "taschen", "gemessen", "buffs", "benutzt" }) do Dazu(n, p[n]) end
    for i, t in ipairs(p.raidTabellen) do Dazu("raid" .. i, t) end
  end
  return l
end

local function Zeilen(t)
  local aus = {}
  for i = 1, #t.zeilen do
    local z = t.zeilen[i]
    if z._shown then
      local c = {}
      for j = 1, #z.zellen do
        local zelle = z.zellen[j]
        local s = zelle and zelle.text and zelle.text._text
        if t.spalten[j] and t.spalten[j].aus then s = "~" end
        table.insert(c, tostring(s))
      end
      table.insert(aus, table.concat(c, "/"))
    end
  end
  return table.concat(aus, " # ")
end

local ANSICHTEN = { { "lager", "bestand" }, { "lager", "reserviert" }, { "lager", "liegt_lange" }, { "lager", "kapital" },
                    { "versorgung", "vorrat" }, { "versorgung", "einkauf" }, { "versorgung", "verbrauch" }, { "versorgung", "buffs" },
                    { "versorgung", "raidzettel" } }
local function AlleAnsichten(vorsilbe)
  for _, a in ipairs(ANSICHTEN) do
    texte = {}
    RH.Grob.Springe(a[1], a[2])
    RH.GrobZeichne()
    local p = RH.Grob.Seite(a[1])
    local name = vorsilbe .. a[1] .. "/" .. a[2]
    local g = {}
    for _, t in ipairs(Teile(p, a[1])) do
      table.insert(g, t.name .. ":" .. tostring(t.x) .. ":" .. tostring(t.y) .. ":" .. tostring(t.w) .. ":" .. tostring(t.h))
    end
    Aus(name .. ".geo", table.concat(g, " "))
    Aus(name .. ".tab", table.concat(Tabellen(p, a[1]), " "))
    Aus(name .. ".texte", table.concat(texte, " | "))
  end
end
RH.GrobZeige()
AlleAnsichten("")
Aus("kopf_zu_breit", table.concat(kopfZuBreit, " # "))
-- Zeilen einzelner Tabellen
local pv = RH.Grob.Seite("versorgung")
RH.Grob.Springe("versorgung", "vorrat"); RH.GrobZeichne()
Aus("vorrat.zeilen", Zeilen(pv.vorrat))
do
  local b = {}
  for i = 1, #pv.vorrat.zeilen do local z = pv.vorrat.zeilen[i]; if z._shown then table.insert(b, tostring(z.balken._shown)) end end
  Aus("vorrat.balken", table.concat(b, ","))
  local z = pv.vorrat.zeilen[1]
  tipp = {}
  if z._scripts.OnEnter then z._scripts.OnEnter(z) end
  Aus("vorrat.tipp", table.concat(tipp, " ~ "))
end
RH.Grob.Springe("versorgung", "einkauf"); RH.GrobZeichne()
Aus("heute.zeilen", Zeilen(pv.heute))
Aus("herstellen.zeilen", Zeilen(pv.herstellen))
Aus("warten.zeilen", Zeilen(pv.warten))
Aus("knopf", tostring(pv.zurKaufliste._shown) .. ":" .. tostring(pv.zurKaufliste.text._text))
local gesprungen = {}
local springe = RH.Grob.Springe
RH.Grob.Springe = function(b, r, z) table.insert(gesprungen, b .. "/" .. tostring(r) .. "/" .. tostring(z and z.art)) return true end
pv.zurKaufliste._scripts.OnClick(pv.zurKaufliste)
RH.Grob.Springe = springe
Aus("gesprungen", table.concat(gesprungen, ","))
RH.Grob.Springe("versorgung", "verbrauch"); RH.GrobZeichne()
Aus("taschen.zeilen", Zeilen(pv.taschen))
Aus("gemessen.zeilen", Zeilen(pv.gemessen))
RH.Grob.Springe("versorgung", "buffs"); RH.GrobZeichne()
Aus("buffs.zeilen", Zeilen(pv.buffs))
-- nichts Neues beim Zeichnen
local f0 = zaehler.frame
AlleAnsichten("zwei.")
Aus("neu", zaehler.frame - f0)
-- Kampf: kein Zeichnen
kampf = true
texte = {}
local pl = RH.Grob.Seite("lager")
local k1 = zeichner.lager(pl, "bestand")
local k2 = zeichner.versorgung(pv, "vorrat")
Aus("kampf", #texte .. ":" .. tostring(k1) .. ":" .. tostring(k2))
kampf = false
-- ohne Paket und ohne Bestand: ruhige Saetze, kein Fehler
RH.daten = { erzeugt = JETZT - 600 }
local bestandAlt = RobsHandelDB.bestand
RobsHandelDB.bestand = {}
AlleAnsichten("ohne.")
RH.daten = nil
AlleAnsichten("nichts.")

-- Exportluecken 03.12.2026: neue freiwillige Felder (doku\Spielfenster-Exportfelder-2026-12-03.md)
RobsHandelDB.bestand = bestandAlt
local function PaketNeu()
  local d = Paket()
  d.kopf.lwRes, d.kopf.lwResPosten, d.kopf.lwAuktion, d.kopf.lwFreiPosten = 1760339, 16, 197075, 101
  d.lagerZweck = { e = { 13446, 13510 }, h = { 12359, 14047 }, g = { 13468 } }
  local v = d.versorgung
  v.pf = { { k = "raid", n = "Raid" }, { k = "dungeon", n = "Dungeon" }, { k = "farmen", n = "Farmen" } }
  v.plaetze, v.kostenAbend, v.kostenWoche, v.abendeWoche = 40, 1366030, 2747956, 2
  v.items[1].pr = { "raid" }
  v.items[2].pr = { "raid", "dungeon" }
  v.items[2].warum, v.items[2].lage, v.items[2].abst = "teuer", "teuer", 12
  v.items[3].pr = { "farmen" }
  v.raidstunde = { { g = "Beweglichkeit", b = "vermutet", z = { { id = 13452, d = 60, p = 25000, k = 25000, gp = 1 }, { id = 9187, d = 60, p = 8000, k = 8000 } } },
                   { g = "Essen", b = "ueberschreibt", z = { { id = 13931, d = 15, p = 3000, k = 12000 }, { id = 21023, d = 15 } } } }
  v.herstellen = { { id = 14530, menge = 29, regel = "mindest", kosten = 24497, fertig = 32074 }, { id = 13452, menge = 5, regel = "horten", kosten = 9000 } }
  d.versVerbrauch.i[1].sp = { 1, 3 }
  d.versRaid = { o = 2, f = 3, k = 2500000, g = 12000000, gs = 1, op = 1, r = {
    { id = "L1", n = "Onyxia", fr = "2026-12-09", k = 1500000, a = 200000, gs = 1, z = {
      { id = 13455, s = 10, v = 4, d = 4, f = 6, w = "k", k = 1200000, gk = 2, gb = 200000, vb = 1 },
      { id = 13452, s = 5, v = 5, d = 5, f = 0 }, { id = 20452, s = 8, v = 2, d = 2, f = 6, w = "h", k = 300000 },
      { id = 99999, s = 1, v = 0, d = 0, f = 1, w = "x" } } },
    { id = "L2", n = "Geschmolzener Kern mit sehr langem Namen", k = 1000000, z = {} } } }
  return d
end
RH.daten = PaketNeu()
AlleAnsichten("neu.")
RH.Grob.Springe("versorgung", "vorrat"); RH.GrobZeichne()
Aus("neu.vorrat.zeilen", Zeilen(pv.vorrat))
Aus("neu.stunde.zeilen", Zeilen(pv.stunde))
-- Profil-Filter: Dungeon zeigt nur den Posten mit pr dungeon
for _, k in ipairs(pv.profilLeiste.gruppen[1].knoepfe) do
  if k.inhalt == "Dungeon" then k._scripts.OnClick(k) end
end
RH.GrobZeichne()
Aus("neu.vorrat.dungeon", Zeilen(pv.vorrat))
for _, k in ipairs(pv.profilLeiste.gruppen[1].knoepfe) do
  if k.wahlSchluessel == "alle" then k._scripts.OnClick(k) end
end
RH.Grob.Springe("versorgung", "einkauf"); RH.GrobZeichne()
Aus("neu.herstellen.zeilen", Zeilen(pv.herstellen))
Aus("neu.warten.zeilen", Zeilen(pv.warten))
RH.Grob.Springe("versorgung", "verbrauch"); RH.GrobZeichne()
Aus("neu.gemessen.zeilen", Zeilen(pv.gemessen))
RH.Grob.Springe("versorgung", "raidzettel"); RH.GrobZeichne()
Aus("neu.raid1.zeilen", Zeilen(pv.raidTabellen[1]))
Aus("neu.raid2.zeilen", Zeilen(pv.raidTabellen[2]))
-- Lager: Zweck-Filter Handelsware
local pl2 = RH.Grob.Seite("lager")
RH.Grob.Springe("lager", "bestand"); RH.GrobZeichne()
for _, k in ipairs(pl2.leisten.zweck.gruppen[1].knoepfe) do
  if k.wahlSchluessel == "handel" then k._scripts.OnClick(k) end
end
RH.GrobZeichne()
Aus("neu.lager.handel", Zeilen(pl2.tabellen.bestand))
for _, k in ipairs(pl2.leisten.zweck.gruppen[1].alleKnoepfe or pl2.leisten.zweck.gruppen[1].knoepfe) do
  if k.wahlSchluessel == "alle" then k._scripts.OnClick(k) end
end
local f1 = zaehler.frame
AlleAnsichten("neu2.")
Aus("neu.neu", zaehler.frame - f1)
"""


def lauf(locale="enUS", breit=None):
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "lv.lua"
        skript.write_text(HARNESS.replace("-- GELDREGEL", GELD_LUA), encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale, str(breit or "")], capture_output=True, text=True, timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return buchstaben(dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z))


ANSICHTEN = ["lager/bestand", "lager/reserviert", "lager/liegt_lange", "lager/kapital", "versorgung/vorrat", "versorgung/einkauf",
             "versorgung/verbrauch", "versorgung/buffs", "versorgung/raidzettel"]


def ohne_farbe(s):
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", s)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = lauf()
        cls.de = lauf("deDE")
        cls.en_breit = lauf(breit=6.5)
        cls.de_breit = lauf("deDE", breit=6.5)

    def alle(self):
        return (("en", self.en), ("de", self.de), ("en_breit", self.en_breit), ("de_breit", self.de_breit))

    def test_flaeche(self):
        self.assertEqual(self.en["flaeche"], "760x500")

    def test_nichts_ueberlappt_und_alles_in_der_flaeche(self):
        for name, a in self.alle():
            for vorsilbe in ("", "ohne.", "nichts.", "neu."):
                for ansicht in ANSICHTEN:
                    schluessel = vorsilbe + ansicht + ".geo"
                    teile = []
                    for t in a[schluessel].split():
                        n, x, y, w, h = t.split(":")
                        with self.subTest(name=name, ansicht=schluessel, teil=n):
                            self.assertNotIn("nil", (x, y, w, h))
                            x, y, w, h = float(x), float(y), float(w), float(h)
                            self.assertGreaterEqual(x, 0)
                            self.assertGreaterEqual(y, 0)
                            self.assertLessEqual(x + w, 760)
                            self.assertLessEqual(y + h, 500)
                            teile.append((n, x, y, w, h))
                    for i, (n1, x1, y1, w1, h1) in enumerate(teile):
                        for n2, x2, y2, w2, h2 in teile[i + 1:]:
                            ueber = x1 < x2 + w2 and x2 < x1 + w1 and y1 < y2 + h2 and y2 < y1 + h1
                            self.assertFalse(ueber, (name, schluessel, n1, n2))

    def test_kacheln_in_einer_reihe(self):
        """Kein Mauerstein: alle Kacheln einer Ansicht auf gleicher Hoehe, gleich breit, wenigstens 96 px (RH.GrobKopf.KACHEL_MIN)."""
        zahl = {"lager/bestand": 5, "versorgung/vorrat": 4, "versorgung/verbrauch": 3, "versorgung/einkauf": 0, "versorgung/buffs": 0,
                "versorgung/raidzettel": 0, "neu.versorgung/vorrat": 5, "neu.versorgung/raidzettel": 3, "neu.lager/bestand": 5}
        for name, a in self.alle():
            for ansicht in ANSICHTEN + ["neu." + x for x in ANSICHTEN]:
                k = [t.split(":") for t in a[ansicht + ".geo"].split() if t.startswith("kachel.")]
                with self.subTest(name=name, ansicht=ansicht):
                    if ansicht in zahl:
                        self.assertEqual(len(k), zahl[ansicht])
                    self.assertLessEqual(len({y for _, _, y, _, _ in k}), 1)
                    self.assertLessEqual(len({w for _, _, _, w, _ in k}), 1)
                    for _, x, y, w, h in k:
                        self.assertEqual(float(y), 0)
                        self.assertGreaterEqual(float(w), 96)

    def test_jede_ansicht_zeigt_etwas(self):
        for name, a in self.alle():
            for ansicht in ANSICHTEN:
                self.assertTrue(a[ansicht + ".geo"], (name, ansicht))
                self.assertTrue(a["ohne." + ansicht + ".geo"], (name, ansicht))

    def test_tabellen_in_der_karte_und_nicht_zu_eng(self):
        for name, a in self.alle():
            for ansicht in ANSICHTEN + ["neu." + x for x in ANSICHTEN]:
                for t in a[ansicht + ".tab"].split():
                    n, x, y, w, h, kw, kh, eng = t.split(":")
                    with self.subTest(name=name, ansicht=ansicht, tabelle=n):
                        self.assertEqual(eng, "nil")
                        self.assertLessEqual(float(x) + float(w), float(kw))
                        if h != "nil":
                            self.assertLessEqual(float(y) + float(h), float(kh))

    def test_spaltenkoepfe_passen(self):
        for name, a in self.alle():
            self.assertEqual(a["kopf_zu_breit"], "", name)

    def test_vorrat_alle_spalten_wie_die_seite(self):
        """Bei 760 px bleiben alle Spalten der Seite (Platz und Max. fallen erst in schmaleren Flaechen weg)."""
        for name, a in self.alle():
            self.assertNotIn("~", a["vorrat.zeilen"], name)

    def test_neue_exportfelder(self):
        e, d = self.en, self.de
        # Lager: Kacheln genau aus kopf, Zweck-Filter
        lager = ohne_farbe(d["neu.lager/bestand.texte"])
        for teil in ("176g 03s", "16 Posten", "101 Posten", "Eigenbedarf", "Handelsware"):
            self.assertIn(teil, lager, teil)
        handel = ohne_farbe(e["neu.lager.handel"]).split(" # ")
        self.assertEqual(sorted(z.split("/")[0] for z in handel), ["Item 12359", "Item 14047"])
        # Vorrat: fuenf Kacheln mit Plaetzen und je Woche, Profil-Filter, Raidstunde
        vorrat = ohne_farbe(d["neu.versorgung/vorrat.texte"])
        for teil in ("Plätze", "40", "je Woche 275g bei 2 Abenden", "136g 60s", "Dungeon"):
            self.assertIn(teil, vorrat, teil)
        self.assertEqual(len(e["neu.vorrat.zeilen"].split(" # ")), 5)
        self.assertEqual(len(e["neu.vorrat.dungeon"].split(" # ")), 1)
        self.assertIn("Item 13446", e["neu.vorrat.dungeon"])
        stunde = ohne_farbe(d["neu.stunde.zeilen"]).split(" # ")
        self.assertEqual(len(stunde), 4)
        self.assertIn("Beweglichkeit", stunde[0])
        self.assertIn("geplant", stunde[0])
        self.assertIn("überschreibt", stunde[2])
        self.assertIn("keine Daten", stunde[3])
        # Einkauf: Herstellen mit gegen fertig kaufen und Regel; Noch warten mit Preislage und Warum
        hz = ohne_farbe(d["neu.herstellen.zeilen"]).split(" # ")
        self.assertEqual(len(hz), 2)
        self.assertIn("3g 20s 74c", hz[0])                                          # genau
        self.assertIn("Mindest", hz[0])
        self.assertIn("nicht zu haben", hz[1])
        self.assertIn("teuer +12 %", ohne_farbe(d["neu.warten.zeilen"]))
        self.assertIn("/teuer", ohne_farbe(d["neu.warten.zeilen"]))
        self.assertIn("expensive +12 %", ohne_farbe(e["neu.warten.zeilen"]))
        # Verbrauch: Spanne
        self.assertIn("1–3", e["neu.gemessen.zeilen"])
        # Raidzettel: drei Kacheln, je Raid eine Tabelle
        rz = ohne_farbe(d["neu.versorgung/raidzettel.texte"])
        for teil in ("Offene Raids", "Raidkasse", "250g 00s", "Danach frei", "950g 00s", "teils geschätzt", "Onyxia", "Frist 09.12."):
            self.assertIn(teil, rz, teil)
        self.assertEqual(len(d["neu.raid1.zeilen"].split(" # ")), 4)
        self.assertIn("kaufen", d["neu.raid1.zeilen"])
        self.assertIn("herstellen", d["neu.raid1.zeilen"])
        self.assertIn("Noch keine Zeile.", d["neu.versorgung/raidzettel.texte"])
        for name, a in self.alle():
            self.assertEqual(a["neu.neu"], "0", name)

    def test_kein_neuer_rahmen_und_kampf(self):
        for name, a in self.alle():
            self.assertEqual(a["neu"], "0", name)
            self.assertEqual(a["kampf"], "0:true:true", name)

    def test_lager_inhalt(self):
        a = ohne_farbe(self.en["lager/bestand.texte"])
        for teil in ("Storage value", "Tom Eiche"):
            self.assertIn(teil, a)
        d = ohne_farbe(self.de["lager/bestand.texte"])
        for teil in ("Lagerwert", "davon frei", "Fürs AH", "Für den Händler"):
            self.assertIn(teil, d)
        self.assertIn("Versorgung", ohne_farbe(self.de["lager/reserviert.texte"]))
        self.assertIn("≥ ", ohne_farbe(self.de["lager/liegt_lange.texte"]) + ohne_farbe(self.de["lager/bestand.texte"]))
        self.assertIn("+16g 06s", ohne_farbe(self.de["lager/kapital.texte"]))                  # Differenz mit Vorzeichen

    def test_versorgung_inhalt(self):
        e = self.en
        self.assertIn("Items covered", e["versorgung/vorrat.texte"])
        self.assertIn("Raid lasts", e["versorgung/vorrat.texte"])
        zeilen = ohne_farbe(e["vorrat.zeilen"]).split(" # ")
        self.assertEqual(len(zeilen), 5)
        self.assertIn("Below minimum", zeilen[0])
        self.assertIn("Buy", zeilen[0])
        self.assertEqual(e["vorrat.balken"], "true,true,true,true,true")
        self.assertIn("in stock", e["vorrat.tipp"])
        # Einkauf: Verweis, Heute kaufen (Grenze genau mit "≤"), Herstellen aus den Auftraegen, Noch warten aus dem Vorrat
        self.assertIn("≤ 35", e["heute.zeilen"])
        self.assertIn("33", e["heute.zeilen"])                                          # genau: Kupfer steht da
        self.assertIn("Item 13452", ohne_farbe(e["herstellen.zeilen"]) + "Item 13452")
        self.assertEqual(len(e["herstellen.zeilen"].split(" # ")), 2)
        self.assertEqual(len(e["warten.zeilen"].split(" # ")), 1)
        self.assertEqual(e["knopf"], "true:To buy list (1)")
        self.assertEqual(e["gesprungen"], "am_ah/kaufen/vorrat")
        self.assertIn("to read, you buy in the buy list", e["versorgung/einkauf.texte"])
        # Verbrauch und Buffs
        self.assertIn("Raid nights measured", e["versorgung/verbrauch.texte"])
        self.assertEqual(len(e["gemessen.zeilen"].split(" # ")), 2)
        self.assertIn("bleibt", self.de["versorgung/buffs.texte"])
        self.assertIn("Unter Mindest", self.de["versorgung/vorrat.texte"])

    def test_ohne_daten_ruhig(self):
        for name, a in self.alle():
            self.assertTrue(a["ohne.versorgung/einkauf.texte"], name)
        self.assertIn("No supplies set up yet.", self.en["ohne.versorgung/vorrat.texte"])
        self.assertIn("No buff data yet.", self.en["ohne.versorgung/buffs.texte"])
        self.assertIn("No raid list yet.", self.en["nichts.versorgung/verbrauch.texte"])


if __name__ == "__main__":
    unittest.main()
