"""GROB-Bereich Gilde (addon\\RobsHandel\\GrobGilde.lua): Reiter g_feed, g_mitglieder, g_runden, g_preise, g_rezepte, g_bestand,
g_freigabe.

Struktur (ohne Interpreter, Stil wie test_grob_markt): Syntax und Bloecke, keine Globalen, CreateFrame nur in Baue-Funktionen, kein
OnUpdate, nichts senden (nie SendAddonMessage, nie RH.Gilde.Sende), nie Fremddaten (RH.daten), Anmeldung, Texte in beiden Sprachen,
alle Gilden-Schnittstellen nur defensiv. Lua (mit lua5.1, sonst uebersprungen): Rauchtest mit Attrappen fuer RH.Gilde, RH.GildeRunden,
RH.GildeTeilen und RH.GildeFreigabe; alle Reiter in Deutsch und Englisch ohne Fehler, ruhige Saetze ohne Modul, ohne Gilde und ohne
Mitglieder, Vergleich mit dem eigenen Scan, Suche mit Umlauten, Blaettern, Neuzeichnen nur sichtbar und nicht im Kampf.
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
from tests.geld_lua import GELD_LUA, buchstaben

DATEI = "GrobGilde.lua"
REITER = ("g_feed", "g_mitglieder", "g_runden", "g_preise", "g_rezepte", "g_bestand", "g_freigabe")


def lua_interpreter():
    for p in _kandidaten():
        if p.is_file() and not p.name.lower().startswith("luac") and "5.1" in _version(p):
            return p
    return None


LUA = lua_interpreter()


class GrobGilde(unittest.TestCase):
    def test_syntax_und_bloecke(self):
        roh = text(DATEI)
        p = pruefe(roh)
        self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})
        kern = ohne_text(roh)
        woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
        zahl = {w: woerter.count(w) for w in set(woerter)}
        self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0))
        self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0))
        for auf, zu in ("()", "{}", "[]"):
            self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")
        self.assertNotRegex(kern, r"(?m)^\s*do\s*$")                                       # keine freistehenden do...end-Bloecke

    def test_keine_globalen_nur_anzeige_nichts_senden(self):
        roh = text(DATEI)
        p = pruefe(roh)
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())
        kern = ohne_text(roh)
        self.assertNotRegex(kern, r"_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertNotRegex(roh, r'CreateFrame\("\w+", "')
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"C_AuctionHouse|C_ChatInfo|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]|hooksecurefunc|SecureActionButtonTemplate")
        # nichts senden, nichts in die Ablage schreiben, keine Freigabe aendern (das macht GildeFreigabe.lua selbst)
        self.assertNotRegex(roh, r'"(Sende|Lege|Entferne|Registriere|Setze|SetzeAngabe|Zurueckhalten)"|\.(Sende|Lege|Entferne|Registriere)\(')
        self.assertNotRegex(kern, r"RH\.daten\s*[.\[]|GB\.Daten\(")                          # nie Fremddaten
        self.assertNotRegex(kern, r"RobsHandelDB\s*\.\s*\w+\s*=")
        self.assertIsNone(re.search(KLASSEN, roh))

    def test_create_frame_nur_in_baue_funktionen(self):
        teile = funktionen(ohne_kommentare(text(DATEI)))
        for funktion, abschnitt in teile:
            if "CreateFrame" in abschnitt:
                self.assertRegex(funktion.split(".")[-1], r"^Baue", funktion)
        self.assertNotIn("CreateFrame", teile[0][1])

    def test_anmeldung_und_reiter(self):
        roh = text(DATEI)
        self.assertTrue(roh.rstrip().endswith(
            'RH.GrobBereich("gilde", BaueGilde, ZeichneGilde, { "PLAYER_GUILD_UPDATE", "GUILD_ROSTER_UPDATE" })\nend'))
        self.assertIn('{ "gilde", { %s } },' % ", ".join('"%s"' % r for r in REITER), text("Grob.lua"))
        teile = dict(funktionen(ohne_kommentare(roh)))
        neu = teile["Neu"]
        self.assertLess(neu.index("GB.Kampf()"), neu.index("RH.GrobZeichne()"))
        zeichne = teile["ZeichneGilde"]
        self.assertLess(zeichne.index("GB.Kampf()"), zeichne.index("p.reiter = reiter"))
        gilde_neu = teile["GildeNeu"]
        self.assertIn("rahmen:IsVisible()", gilde_neu)
        self.assertIn("GB.Kampf()", gilde_neu)
        for r in REITER:
            self.assertIn('"%s"' % r, roh.replace("%s = " % r, '"%s" = ' % r))
        # Suchfeld gibt den Fokus ab, wenn es versteckt wird
        self.assertIn('feld:HookScript("OnHide", function(self)\n    self:ClearFocus()', roh)

    def test_schnittstellen_nur_defensiv(self):
        """Jede Funktion der Gilden-Module laeuft ueber Rufe/Liste (pcall, Typpruefung) oder wird vorher geprueft."""
        kern = ohne_kommentare(text(DATEI))
        direkt = re.findall(r"RH\.(Gilde\w*)\.(\w+)\(", kern)
        erlaubt = {("Gilde", "BeiNeu"), ("GildeFreigabe", "Baue"), ("GildeFreigabe", "Zeichne")}
        self.assertEqual(set(direkt), set())                                               # nie direkt aufgerufen ...
        for modul, name in erlaubt:                                                        # ... sondern per pcall nach Typpruefung
            self.assertIn("pcall(RH.%s.%s" % (modul, name), kern)
            self.assertRegex(kern, r'type\(RH\.%s\.%s\) [~=]= "function"' % (modul, name))
        genutzt = set(re.findall(r'(?:Rufe|Liste)\("(\w+)", "(\w+)"', kern))
        self.assertEqual(genutzt, {("GildeFreigabe", "An"), ("Gilde", "Name"), ("Gilde", "Aktiv"), ("Gilde", "Mitglieder"), ("Gilde", "Kurz"),
                                   ("Gilde", "Ich"), ("GildeRunden", "Runden"),
                                   ("GildeRunden", "Rekorde"), ("GildeRunden", "Neues"), ("GildeTeilen", "Preise"),
                                   ("GildeTeilen", "Rezepte"), ("GildeTeilen", "Bestand"), ("GildeTeilen", "Listen")})

    def test_texte_in_beiden_sprachen(self):
        roh = text(DATEI)
        de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
        self.assertEqual(len(de), len(set(de)))
        self.assertEqual(set(de), set(en))
        for k in de:
            d = re.search(r'(?m)^  %s = "(.*)",$' % k, roh[roh.index("local DE = {"):roh.index("local EN = {")]).group(1)
            e = re.search(r'(?m)^  %s = "(.*)",$' % k, roh[roh.index("local EN = {"):]).group(1)
            self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)
        kern = ohne_kommentare(roh)
        benutzt = set(re.findall(r'\bTF?\("(\w+)"[,)]', kern)) | set(re.findall(r'Kopf\(aus, "(\w+)"\)', kern))
        benutzt |= {"kein_modul", "keine_gilde"}
        self.assertEqual(benutzt - set(de), set())
        gemeinsam = set(sprachtabelle(text("GrobSprache.lua"), "DE"))
        for k in set(re.findall(r'\bL\["(\w+)"\]', kern)) | set(re.findall(r'RH\.LF\("(\w+)"', kern)):
            self.assertIn(k, gemeinsam)
        for r in REITER:
            self.assertIn("reiter_" + r, gemeinsam)
        self.assertIn('"Du bist in keiner Gilde."', roh)
        self.assertIn('"Noch niemand in deiner Gilde nutzt GROB."', roh)


# ---------------------------------------------------------------------------
# Rauchtest mit Lua 5.1 und Attrappen
# ---------------------------------------------------------------------------

HARNESS = r"""
local ordner, locale = arg[1], arg[2]
local texte, fehler = {}, {}
local kampf = false
local function Attrappe()
  local o = { _shown = false }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then
      return function(self, s) self._text = s; table.insert(texte, tostring(s)) end
    elseif k == "GetText" then
      return function(self) return rawget(self, "_text") end
    elseif k == "Show" then
      return function(self) self._shown = true end
    elseif k == "Hide" then
      return function(self) self._shown = false end
    elseif k == "IsShown" or k == "IsVisible" then
      return function(self) return self._shown end
    elseif k == "HasFocus" then
      return function() return false end
    elseif k == "SetScript" or k == "HookScript" then
      return function(self, name, f) rawset(self, "_skript_" .. name, f) end
    elseif not string.match(k, "^%u") then
      return nil
    elseif string.match(k, "^Create") then
      return function() return Attrappe() end
    end
    return function() return nil end
  end })
end
CreateFrame = function() return Attrappe() end
GetLocale = function() return locale end
GameTooltip = Attrappe()
InCombatLockdown = function() return kampf end
UnitName = function() return "Rob" end
C_Item = { GetItemNameByID = function(i)
  local n = { [13510] = "Flask of the Titans", [2772] = "Iron Ore", [3577] = "Gold Bar", [12359] = "Thorium Bar",
              [9999] = "Ölige Ährenkappe" }
  return n[i]
end }
time = os.time
date = os.date
local JETZT = os.time()

local RH = {}
RH.version = "0.29.0"
-- GELDREGEL (echter Block aus Kern.lua, tests\geld_lua.py)
RH.VergleicheVersion = function(a, b)
  if a == b then return 0 end
  return a < b and -1 or 1
end
local bereiche = {}
RH.GrobBereich = function(k, baue, zeichne, ereignisse) bereiche[k] = { baue, zeichne, ereignisse } end
RH.Sicher = function(was, f, ...)
  local ok, a, b = pcall(f, ...)
  if not ok then table.insert(fehler, tostring(was) .. ": " .. tostring(a)) end
  return a, b
end
RH.Fehler = function(was, e) table.insert(fehler, tostring(was) .. ": " .. tostring(e)) end
RH.Spaeter = function() end
RH.Bei = function() end
local gezeichnet, geplant = 0, 0
RH.GrobZeichne = function() gezeichnet = gezeichnet + 1 end
local geklickt = {}
RH.Grob = { Plane = function() geplant = geplant + 1 end, ItemKlick = function(i) table.insert(geklickt, i) end }
RobsHandelDB = { nr = 7, eintraege = {
  { art = "scan", item = 13510, zeit = JETZT - 7200, zeilen = { { p = 300000, m = 2 }, { p = 250000, m = 1, e = 1 } } },
  { art = "scan", item = 2772, zeit = JETZT - 60, zeilen = { { p = 1000, m = 20 } } },
} }

for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "GrobGilde.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local g = bereiche.gilde
assert(g, "Bereich gilde nicht angemeldet")
local function aus(k, v) print(k .. "=" .. (string.gsub(tostring(v), "\n", " / "))) end
aus("ereignisse", table.concat(g[3] or {}, ","))

local p = g[1](Attrappe())
p:Show()
-- Karten je Reiter (GrobGilde.lua baut je Reiter eine Ansicht mit Karten und Tabellen)
local KARTEN = { g_feed = { "neues", "highlights", "online" }, g_mitglieder = { "mitglieder" }, g_runden = { "runden", "rekorde" },
                 g_preise = { "preise" }, g_rezepte = { "rezepte" }, g_bestand = { "bestand", "braucht" }, g_freigabe = {} }
local function Tabelle(reiter, karte) return p.ansicht[reiter][karte].tabelle end
local function Reiter(name, schluessel)
  texte = {}
  local ok, r = pcall(g[2], p, name)
  if not ok then table.insert(fehler, name .. ": " .. tostring(r)) end
  schluessel = schluessel or name
  aus(schluessel .. ".ok", r)
  aus(schluessel .. ".text", table.concat(texte, " | "))
  local a = p.ansicht[name]
  local leer = p.hinweis._shown and true or false
  local n = 0
  if a and a._shown then
    for _, k in ipairs(KARTEN[name]) do
      local karte = a[k]
      if karte._shown then
        local t = karte.tabelle
        if t.leer._shown then leer = true end
        for i = 1, #t.zeilen do if t.zeilen[i]._shown then n = n + 1 end end
      end
    end
  end
  aus(schluessel .. ".leer", tostring(leer))
  aus(schluessel .. ".zeilen", n)
end
local REITER = { "g_feed", "g_mitglieder", "g_runden", "g_preise", "g_rezepte", "g_bestand", "g_freigabe" }

-- 1. Kein Gilden-Modul geladen
for _, r in ipairs(REITER) do Reiter(r, "ohne." .. r) end

-- 2. Modul da, aber keine Gilde
local abgemeldet = {}
RH.Gilde = { Name = function() return nil end, Aktiv = function() return false end, Mitglieder = function() return {} end,
             BeiNeu = function(f) table.insert(abgemeldet, f) end,
             Ich = function(n) return n == "Rob" or n == "Rob-Realm" end,
             Kurz = function(n) return (string.gsub(n, "%-Realm$", "")) end }
for _, r in ipairs(REITER) do Reiter(r, "keine." .. r) end
aus("beineu.angemeldet", #abgemeldet)

-- 3. Gilde, aber niemand ausser mir mit Addon
RH.Gilde.Name = function() return "Die Händler" end
RH.Gilde.Aktiv = function() return true end
RH.Gilde.Mitglieder = function() return { { name = "Rob", version = "0.29.0", zuletzt = JETZT, online = true } } end
for _, r in ipairs(REITER) do Reiter(r, "allein." .. r) end

-- 4. Volle Daten
RH.Gilde.Mitglieder = function()
  return { { name = "Rob", version = "0.29.0", zuletzt = JETZT, online = true },
           { name = "Anna-Realm", version = "0.28.1", zuletzt = JETZT - 300, online = true },
           { name = "Bert", version = "0.38.0", zuletzt = JETZT - 86400 * 3, online = false } }
end
RH.GildeRunden = {
  Runden = function()
    return { { wer = "Anna", t = JETZT - 600, art = "bergbau", zone = "Winterspring", dauer = 3600, gold = 1234567, jeStunde = 1234567, items = { { item = 12359, menge = 3 } } },
             { wer = "Bert", t = JETZT - 7200, art = "Dungeon", dauer = 1800, gold = 50000, jeStunde = 100000 } }
  end,
  Rekorde = function()
    local r = {}
    for i = 1, 6 do table.insert(r, { titel = "Rekord " .. i, wer = "Anna", wert = (100 * i) .. "g/h", t = JETZT - i * 60 }) end
    return r
  end,
  Neues = function(max)
    local r = {}
    for i = 1, 30 do table.insert(r, { t = JETZT - i * 120, wer = (i % 2 == 0) and "Anna" or "Bert", text = "Neu " .. i }) end
    return r
  end,
}
RH.GildeTeilen = {
  Preise = function()
    return { { item = 13510, preis = 270000, t = JETZT - 3600, wer = "Anna", n = 2 },
             { item = 2772, preis = 1200, t = JETZT - 86400, wer = "Bert", n = 1 },
             { item = 3577, preis = 9000, t = JETZT - 100, wer = "Anna", n = 1 },
             { item = "kaputt" }, "kaputt" }
  end,
  Rezepte = function()
    return { { item = 13510, beruf = "Alchemie", wer = { "Anna", "Bert", "Carla", "Dora", "Emil" } },
             { item = 3577, beruf = "Bergbau", wer = { "Bert" } },
             { item = 9999, beruf = "Kochen", wer = { "Anna" }, chars = { Anna = "Annabell, Annika" } } }
  end,
  Bestand = function()
    return { { item = 12359, gesamt = 60, wer = { { name = "Anna", menge = 20, t = JETZT - 50 }, { name = "Bert", menge = 40, t = JETZT - 90 } } } }
  end,
  Listen = function()
    return { { wer = "Bert", name = "Raid", art = "vorrat", posten = { { item = 12359, fehlt = 10 }, { item = 13510, fehlt = 4 }, { item = 2772, fehlt = 0 } } } }
  end,
}
local freigabe = { gebaut = 0, gezeichnet = 0 }
local an = { runden = true, duebel = true }
RH.GildeFreigabe = {
  MODULE = { "runden", "rekorde", "preise", "rezepte", "bestand", "listen", "gold" }, EXTRA = { "duebel" },
  An = function(m) return an[m] == true end,
  Baue = function(eltern) freigabe.gebaut = freigabe.gebaut + 1; freigabe.eltern = eltern; local f = Attrappe(); f:Hide(); return f end,
  Zeichne = function(f) freigabe.gezeichnet = freigabe.gezeichnet + 1; f:SetText("FREIGABE") end,
}
for _, r in ipairs(REITER) do Reiter(r, "voll." .. r) end
aus("freigabe.gebaut", freigabe.gebaut)
aus("freigabe.gezeichnet", freigabe.gezeichnet)
aus("freigabe.halter", tostring(freigabe.eltern == p.freigabeHalter))
aus("freigabe.sichtbar", tostring(p.freigabe._shown) .. "/" .. tostring(p.ansicht.g_freigabe._shown))
Reiter("g_preise", "zurueck.g_preise")
aus("freigabe.nach_wechsel", tostring(p.freigabe._shown) .. "/" .. tostring(p.ansicht.g_freigabe._shown))
Reiter("g_freigabe", "wieder.g_freigabe")
aus("freigabe.gebaut2", freigabe.gebaut)
aus("kachel.freigaben", tostring(p.kacheln.kacheln[3].tipp))
aus("karten.feed", p.ansicht.g_feed.neues.titel._text .. "/" .. p.ansicht.g_feed.highlights.titel._text .. "/" .. p.ansicht.g_feed.online.titel._text)
aus("karten.bestand", p.ansicht.g_bestand.bestand.titel._text .. "/" .. p.ansicht.g_bestand.braucht.titel._text)

-- Tooltip einer Preiszeile und Klick auf ein Item
Reiter("g_preise", "tipp.g_preise")
local z = Tabelle("g_preise", "preise").zeilen[1]
texte = {}
GameTooltip.AddLine = function(self, s) table.insert(texte, tostring(s)) end
GameTooltip.SetText = function(self, s) table.insert(texte, tostring(s)) end
z._skript_OnEnter(z)
aus("preis.tipp", table.concat(texte, " | "))
z._skript_OnClick(z, "LeftButton")
aus("geklickt", table.concat(geklickt, ","))
Reiter("g_mitglieder", "tipp.g_mitglieder")
texte = {}
z = Tabelle("g_mitglieder", "mitglieder").zeilen[2]
z._skript_OnEnter(z)
aus("mitglied.tipp", table.concat(texte, " | "))
Reiter("g_rezepte", "tipp.g_rezepte")
texte = {}
z = Tabelle("g_rezepte", "rezepte").zeilen[3]
z._skript_OnEnter(z)
aus("rezept.tipp", table.concat(texte, " | "))
Reiter("g_runden", "tipp.g_runden")
texte = {}
z = Tabelle("g_runden", "runden").zeilen[1]
z._skript_OnEnter(z)
aus("runde.tipp", table.concat(texte, " | "))

-- Blaettern in "Neues" (30 Eintraege; die Seite bleibt beim Neuzeichnen)
Reiter("g_feed", "feed1")
local t = Tabelle("g_feed", "neues")
aus("feed1.seite", t.seite .. "/" .. t.sichtbar)
t.weiter._skript_OnClick(t.weiter)
Reiter("g_feed", "feed2")
aus("feed2.seite", t.seite)
t.weiter._skript_OnClick(t.weiter)
Reiter("g_feed", "feed3")
aus("feed3.seite", t.seite)
t.zurueck._skript_OnClick(t.zurueck)
Reiter("g_feed", "feed4")
aus("feed4.seite", t.seite)

-- Suche (Umlaute, gross/klein egal)
Reiter("g_rezepte", "rez_alle")
p.feld._text = "ÖLIGE"
p.feld._skript_OnTextChanged(p.feld)
Reiter("g_rezepte", "rez_umlaut")
p.feld._text = "carla"
p.feld._skript_OnTextChanged(p.feld)
Reiter("g_rezepte", "rez_name")
p.feld._text = "gibtesnicht"
p.feld._skript_OnTextChanged(p.feld)
Reiter("g_rezepte", "rez_nichts")
p.feld._text = ""
p.feld._skript_OnTextChanged(p.feld)

-- Neuzeichnen ueber RH.Gilde.BeiNeu: nur sichtbar und nicht im Kampf
local melde = abgemeldet[#abgemeldet]
geplant = 0
melde()
aus("neu.sichtbar", geplant)
kampf = true
melde()
aus("neu.kampf", geplant)
texte = {}
aus("kampf.zeichne", g[2](p, "g_feed"))
aus("kampf.texte", #texte)
kampf = false
p:Hide()
melde()
aus("neu.versteckt", geplant)

-- Kaputte Module: Funktionen werfen Fehler oder liefern Unsinn
RH.GildeRunden = { Runden = function() error("kaputt") end, Rekorde = function() return "unsinn" end, Neues = 5 }
RH.GildeTeilen = { Preise = function() return nil end }
p:Show()
for _, r in ipairs({ "g_feed", "g_runden", "g_preise", "g_rezepte", "g_bestand" }) do Reiter(r, "kaputt." .. r) end
aus("fehler", table.concat(fehler, " || "))
aus("fehler.anzahl", #fehler)
"""


def lauf(locale):
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "gilde_rauch.lua"
        skript.write_text(HARNESS.replace("-- GELDREGEL", GELD_LUA), encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale], capture_output=True, timeout=60)
    ausgabe = r.stdout.decode("utf8", "replace")
    if r.returncode != 0:
        raise AssertionError(r.stderr.decode("utf8", "replace") or ausgabe)
    return buchstaben(dict(z.split("=", 1) for z in ausgabe.splitlines() if "=" in z))


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.de = lauf("deDE")
        cls.en = lauf("enUS")

    def beide(self):
        return (("de", self.de), ("en", self.en))

    def test_ohne_fehler(self):
        for sprache, w in self.beide():
            with self.subTest(sprache):
                self.assertEqual(w["fehler.anzahl"], "0", w["fehler"])
                self.assertEqual(w["ereignisse"], "PLAYER_GUILD_UPDATE,GUILD_ROSTER_UPDATE")

    def test_ruhige_saetze(self):
        for sprache, w, kein_modul, keine, niemand in (
                ("de", self.de, "noch nicht da", "Du bist in keiner Gilde.", "Noch niemand in deiner Gilde nutzt GROB."),
                ("en", self.en, "not available", "You are not in a guild.", "Nobody in your guild uses GROB yet.")):
            for r in REITER:
                with self.subTest(sprache=sprache, reiter=r):
                    self.assertIn(kein_modul, w["ohne.%s.text" % r])
                    self.assertEqual(w["ohne.%s.zeilen" % r], "0")
                    self.assertEqual(w["ohne.%s.leer" % r], "true")
                    if r != "g_freigabe":
                        self.assertIn(keine, w["keine.%s.text" % r])
                        self.assertIn(niemand, w["allein.%s.text" % r])
                        if r != "g_mitglieder":
                            self.assertEqual(w["allein.%s.leer" % r], "true")
            self.assertEqual(w["allein.g_mitglieder.zeilen"], "1")                         # ich selbst, der Satz steht im Fuss
            self.assertEqual(w["beineu.angemeldet"], "1")

    def test_volle_reiter(self):
        for sprache, w in self.beide():
            with self.subTest(sprache):
                for r in REITER[:-1]:
                    self.assertEqual(w["voll.%s.leer" % r], "false", r)
                    self.assertNotEqual(w["voll.%s.zeilen" % r], "0", r)
                # Kacheln: Gilde (2 andere mit GROB), Online (1), Deine Freigaben (2 von 8: Runden und der Haken "Dübel Counter")
                self.assertIn("Die Händler", w["voll.g_feed.text"])
                self.assertIn({"de": "2 mit GROB", "en": "2 with GROB"}[sprache], w["voll.g_feed.text"])
                self.assertIn({"de": "2 von 8", "en": "2 of 8"}[sprache], w["voll.g_feed.text"])
                self.assertIn({"de": "An: Runden, Dübel Counter", "en": "On: Runs, Dübel Counter"}[sprache], w["kachel.freigaben"])
                self.assertIn("Rekord 4", w["voll.g_feed.text"])
                self.assertNotIn("Rekord 5", w["voll.g_feed.text"])                        # nur 4 Highlights im Feed
                self.assertIn("Rekord 6", w["voll.g_runden.text"])
                self.assertIn({"de": "Bergbau · Winterspring", "en": "Mining · Winterspring"}[sprache], w["voll.g_runden.text"])
                self.assertIn("123g 46s", w["voll.g_runden.text"])                          # Geldregel: ab 1 g ohne Kupfer, auf Silber gerundet
                self.assertEqual(w["voll.g_mitglieder.zeilen"], "3")
                self.assertIn("Rob (", w["voll.g_mitglieder.text"])
                self.assertEqual(w["voll.g_preise.zeilen"], "3")                            # kaputte Eintraege fallen weg
                self.assertIn("-10 %", w["voll.g_preise.text"])                            # 27g gegen eigenen Scan 30g (eigene Stueck zaehlen nicht)
                self.assertIn("+20 %", w["voll.g_preise.text"])
                self.assertIn("Thorium Bar", w["voll.g_bestand.text"])
                self.assertIn("Bert 40, Anna 20", w["voll.g_bestand.text"])
                self.assertEqual(w["voll.g_bestand.zeilen"], "3")                           # 1 Bestand, 2 offene Posten
                self.assertEqual(w["voll.g_rezepte.zeilen"], "3")
                self.assertIn("FREIGABE", w["voll.g_freigabe.text"])
                self.assertEqual((w["freigabe.gebaut"], w["freigabe.gezeichnet"]), ("1", "1"))
                self.assertEqual(w["freigabe.halter"], "true")                              # in der Karte, nicht ueber der ganzen Flaeche
                self.assertEqual(w["freigabe.sichtbar"], "true/true")
                self.assertEqual(w["freigabe.nach_wechsel"], "false/false")
                self.assertEqual(w["freigabe.gebaut2"], "1")
        self.assertIn("|cffe3b3410.28.1|r", self.de["voll.g_mitglieder.text"])           # aeltere Version gelb
        self.assertIn("Bert | 0.38.0 | ", self.de["voll.g_mitglieder.text"])               # online zuerst, dann nach zuletzt
        self.assertLess(self.de["voll.g_mitglieder.text"].index("Anna"), self.de["voll.g_mitglieder.text"].index("Bert |"))
        self.assertEqual(self.de["karten.feed"], "Neues/Highlights/Online")
        self.assertEqual(self.en["karten.feed"], "News/Highlights/Online")
        self.assertEqual(self.de["karten.bestand"], "Bestand der Gilde/Wer braucht was")
        self.assertEqual(self.en["karten.bestand"], "Guild stock/Who needs what")

    def test_preis_tooltip_und_klick(self):
        self.assertIn("Gemeldet von Anna", self.de["preis.tipp"])
        self.assertIn("2 Mitglieder", self.de["preis.tipp"])
        self.assertIn("Dein letzter Scan: 30g", self.de["preis.tipp"])
        self.assertIn("Reported by Anna", self.en["preis.tipp"])
        self.assertEqual(self.de["geklickt"], "13510")                                     # Flask steht nach Namen sortiert vorn

    def test_tooltips(self):
        self.assertIn("Anna | |cffe3b341Version 0.28.1 (älter als deine)|r | zuletzt", self.de["mitglied.tipp"])  # RH.Gilde.Kurz
        self.assertNotIn("Anna-Realm", self.de["voll.g_mitglieder.text"])
        self.assertIn("version 0.28.1 (older than yours)", self.en["mitglied.tipp"])
        self.assertIn("Kochen | Anna: Annabell, Annika", self.de["rezept.tipp"])
        self.assertIn("3x Thorium Bar", self.de["runde.tipp"])
        self.assertIn("123g 46s Ertrag in 1 Std. 0 Min.", self.de["runde.tipp"])

    def test_blaettern(self):
        """Neues: 30 Eintraege, eine Seite fasst, was in die Karte passt; die Seite bleibt beim Neuzeichnen."""
        for sprache, w in self.beide():
            with self.subTest(sprache):
                seite, sichtbar = w["feed1.seite"].split("/")
                self.assertEqual(seite, "1")
                self.assertLess(int(sichtbar), 30)
                self.assertEqual(w["feed2.seite"], "2")
                self.assertEqual(w["feed3.seite"], "2")                                     # letzte Seite
                self.assertEqual(w["feed4.seite"], "1")
                self.assertEqual(int(w["feed1.zeilen"]) - int(w["feed2.zeilen"]), int(sichtbar) - (30 - int(sichtbar)))
                self.assertIn("Neu 1 ", w["feed1.text"])
                self.assertNotIn("Neu 1 ", w["feed2.text"])

    def test_suche(self):
        for sprache, w in self.beide():
            with self.subTest(sprache):
                self.assertEqual(w["rez_alle.zeilen"], "3")
                self.assertEqual(w["rez_umlaut.zeilen"], "1")
                self.assertIn("Ölige Ährenkappe", w["rez_umlaut.text"])
                self.assertEqual(w["rez_name.zeilen"], "1")                                 # Carla steht nur im Tooltip, gefunden wird sie
                self.assertEqual(w["rez_nichts.zeilen"], "0")
                self.assertEqual(w["rez_nichts.leer"], "true")
                self.assertIn({"de": "Treffer für „carla“: 1", "en": "Matches for “carla”: 1"}[sprache], w["rez_name.text"])

    def test_neuzeichnen_nur_sichtbar_und_ohne_kampf(self):
        for sprache, w in self.beide():
            with self.subTest(sprache):
                self.assertEqual(w["neu.sichtbar"], "1")
                self.assertEqual(w["neu.kampf"], "1")
                self.assertEqual(w["neu.versteckt"], "1")
                self.assertEqual((w["kampf.zeichne"], w["kampf.texte"]), ("true", "0"))

    def test_kaputte_module(self):
        for sprache, w in self.beide():
            with self.subTest(sprache):
                for r in ("g_feed", "g_runden", "g_preise", "g_rezepte", "g_bestand"):
                    self.assertEqual(w["kaputt.%s.ok" % r], "true", r)
                self.assertEqual(w["kaputt.g_bestand.zeilen"], "0")
                self.assertEqual(w["kaputt.g_bestand.leer"], "true")                       # "Niemand teilt ..." in beiden Karten
                self.assertIn({"de": "Niemand teilt Bestand.", "en": "Nobody shares their stock."}[sprache], w["kaputt.g_bestand.text"])


if __name__ == "__main__":
    unittest.main()
