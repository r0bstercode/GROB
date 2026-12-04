"""GROB-Bereich "Am AH" (Ein Fenster EF2): addon\\RobsHandel\\GrobAH.lua und der AH-Modus in Grob.lua.

Struktur (ohne Interpreter, Muster test_grob_handeln): Syntax und Bloecke, keine Globale, CreateFrame nur in Baue-Funktionen, Zeigen nur in
Zeichne/Fuelle/Zeige-Funktionen, kein OnUpdate, kein eigener AH-Aufruf (alles ueber RH.AH), Kampfregel, Anmeldung am Dateiende mit
{ schmal = true }, Reiter wie Grob.lua, Texte in Deutsch und Englisch mit gleichen Platzhaltern, gemeinsame Aktionswoerter aus GrobSprache,
geschaetzte Breiten englischer Texte im 316-px-Inhalt, andere Module nur ueber RH.AH/RH.Kauf/RH.Grob und nur nach Pruefung.
Lua (mit lua5.1, sonst uebersprungen): Rauchtest mit Attrappen fuer Grob.lua + GrobAH.lua: Andocken (rechts, schmal, links, Lasche),
Kaufen mit allen Sonderfaellen der Layout-Datei, Chips/Filter, Springe/Zurueck, ItemKlick, Verkaufen mit genau einem Einstellen nach dem
zweiten Klick, Meine Auktionen mit genau einem Abbrechen nach der Rueckfrage, Uebersicht-Entscheidungen, Briefkasten, amAH aus.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import KLASSEN, QUELLE, funktionen, ohne_kommentare, sprachtabelle, text
from tests.test_grob_kalender import lua_interpreter
from tests.geld_lua import GELD_LUA, buchstaben

DATEI = "GrobAH.lua"
LUA = lua_interpreter()
ZEICHEN = 5.2                      # px je Zeichen bei 10 px (Layouts 1.4, Schaetzung)


def textbreite(text):
    """Geschaetzte Breite wie GB.TextBreite: je Zeichen ZEICHEN, ein Muenzbild (g/s/c nach einer Ziffer) wie zwei Zeichen."""
    _, bilder = re.subn(r"(?<=\d)[gsc]\b", "", text)
    return (len(text) + bilder) * ZEICHEN


def ah():
    return text(DATEI)


def teile():
    return dict(funktionen(ohne_kommentare(ah())))


def zahl(name, quelle=None):
    return int(re.search(r"(?m)^local %s = (-?\d+)" % name, quelle or ah()).group(1))


def eintrag(roh, tabelle, schluessel):
    teil = roh[roh.index("local %s = {" % tabelle):]
    teil = teil[:teil.index("\n}")]
    return re.search(r'(?m)^  %s = "(.*)",$' % schluessel, teil).group(1)


class Struktur(unittest.TestCase):
    def test_syntax_und_bloecke(self):
        roh = ah()
        p = pruefe(roh)
        self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})
        kern = ohne_text(roh)
        woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
        z = {w: woerter.count(w) for w in set(woerter)}
        self.assertEqual(z.get("end", 0), z.get("function", 0) + z.get("if", 0) + z.get("do", 0))
        self.assertEqual(z.get("then", 0), z.get("if", 0) + z.get("elseif", 0))
        for auf, zu in ("()", "{}", "[]"):
            self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")

    def test_keine_globalen_db_nur_lesen(self):
        p = pruefe(ah())
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())
        kern = ohne_text(ah())
        self.assertNotRegex(kern, r"_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertEqual(re.findall(r'CreateFrame\("\w+", "', ah()), [])
        # RobsHandelDB nur lesen (Post, Zustand, nr), nie schreiben
        self.assertNotRegex(kern, r"\bdb\.\w+\s*=[^=]|RobsHandelDB\.\w+\s*=[^=]")
        self.assertLessEqual(set(re.findall(r"\bdb\.(\w+)", kern)), {"post", "zustand", "nr"})

    def test_create_frame_nur_in_baue_und_zeigen_nur_beim_zeichnen(self):
        t = funktionen(ohne_kommentare(ah()))
        for funktion, abschnitt in t:
            name = funktion.split(".")[-1]
            if "CreateFrame" in abschnitt or "GB.Baue" in abschnitt or "CreateFontString" in abschnitt:
                with self.subTest(funktion):
                    self.assertRegex(name, r"^Baue")
            if ":Show()" in abschnitt:
                with self.subTest(funktion):
                    self.assertRegex(name, r"^(Zeichne|Fuelle|Zeige)")
        self.assertNotIn("CreateFrame", t[0][1])

    def test_kein_onupdate_kein_eigener_ah_aufruf(self):
        kern = ohne_text(ah())
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]|hooksecurefunc|SecureActionButtonTemplate|RH\.Bei\(")
        self.assertNotRegex(kern, r"\b(PickupContainerItem|UseContainerItem|BuyMerchantItem|RunMacroText|CastSpell|PlaceAuctionBid|"
                                  r"PostAuction|CancelAuction|StartAuction|PlaceBid|PostCommodity|PostItem|StartCommoditiesPurchase)")
        self.assertNotRegex(kern, r"RH\.daten\s*[.\[]")

    def test_andere_module_nur_geprueft(self):
        """RH.AH, RH.Kauf und RH.Grob werden vor jedem Aufruf auf Existenz geprueft (Module anderer Agenten, Ladereihenfolge)."""
        kern = ohne_kommentare(ah())
        for modul in ("AH", "Kauf", "Grob"):
            for f in set(re.findall(r"RH\.%s\.(\w+)\(" % modul, kern)):
                with self.subTest(modul=modul, f=f):
                    self.assertRegex(kern, r"RH\.%s and RH\.%s\.%s|RH\.%s\.%s and|RH\.%s and RH\.%s\.\w+ and RH\.%s\.%s"
                                     % (modul, modul, f, modul, f, modul, modul, modul, f))
        # Einstellen und Abbrechen: genau eine Stelle je Aufruf, Einstellen nur nach Bestaetigt(plan)
        self.assertEqual(len(re.findall(r"RH\.AH\.Einstellen\(", kern)), 1)
        panel = teile()["ZeichnePanelVerkauf"]
        self.assertLess(panel.index("Bestaetigt(p)"), panel.index("RH.AH.Einstellen(p)"))
        self.assertLess(panel.index("v.plan = nil"), panel.index("RH.AH.Einstellen(p)"))       # verbraucht vor dem Aufruf
        self.assertEqual(len(re.findall(r"RH\.AH\.Abbrechen\(", kern)), 2)                     # Frage und Bestaetigung
        self.assertIn('antwort == "frage"', teile()["BaueAH"])

    def test_kampfregel_und_anmeldung(self):
        z = teile()["ZeichneAH"]
        self.assertLess(z.index("GB.Kampf()"), z.index("Besuch()"))
        roh = ah().rstrip()
        self.assertTrue(roh.endswith('{ schmal = true })\nend'))
        self.assertIn('RH.GrobBereich("am_ah", BaueAH, ZeichneAH, {', roh)
        reiter = re.findall(r'"(\w+)"', re.search(r'\{ "am_ah", \{([^}]*)\} \}', text("Grob.lua")).group(1))
        self.assertEqual(reiter, ["kaufen", "verkaufen", "meine_auktionen"])
        for r in reiter[1:]:
            self.assertIn('reiter == "%s"' % r, z)

    def test_texte_in_beiden_sprachen(self):
        roh = ah()
        de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
        self.assertEqual(len(de), len(set(de)))
        self.assertEqual(set(de), set(en))
        self.assertIn('ort == "deDE"', roh)
        for k in de:
            self.assertEqual(re.findall(r"%[sd]", eintrag(roh, "DE", k)), re.findall(r"%[sd]", eintrag(roh, "EN", k)), k)
        kern = ohne_kommentare(roh)
        benutzt = set(re.findall(r'\bTF?\("(\w+)"[,)]', kern))
        arten = re.findall(r"(\w+) = true", re.search(r"(?m)^local ARTEN = \{([^}]*)\}", kern).group(1))
        quellen = re.findall(r"(\w+) = true", re.search(r"(?m)^local QUELLEN = \{([^}]*)\}", kern).group(1))
        benutzt |= {"marke_" + a for a in arten} | {"art_" + a for a in arten} | {"quelle_" + q for q in quellen}
        self.assertEqual(benutzt - set(de), set())
        gemeinsam = set(sprachtabelle(text("GrobSprache.lua"), "DE"))
        for k in set(re.findall(r'\bL\["(\w+)"\]', kern)):
            self.assertIn(k, gemeinsam)
        # Gleiche Aktionen heissen ueberall gleich (Auftrag "Ein Fenster")
        sprache = text("GrobSprache.lua")
        for k, d, e in (("aktion_im_ah_suchen", "Im AH suchen", "Search AH"), ("aktion_preisverlauf", "Preisverlauf", "Price history"),
                        ("aktion_limit_aendern", "Limit ändern", "Change limit"), ("aktion_liste_scannen", "Liste scannen", "Scan list")):
            self.assertEqual(eintrag(sprache, "DE", k), d)
            self.assertEqual(eintrag(sprache, "EN", k), e)
        for k in ("aktion_im_ah_suchen", "aktion_preisverlauf", "aktion_limit_aendern", "aktion_liste_scannen"):
            self.assertIn('L["%s"]' % k, kern)

    def test_breiten_im_316_px_inhalt(self):
        """Geschaetzte Breiten (5,2 px/Zeichen) der englischen und deutschen Texte in den festen Spalten am AH (Layouts 1.4)."""
        roh = ah()
        inhalt = 316
        name_x, bedarf, limit = zahl("NAME_X"), zahl("BEDARF_BREITE"), zahl("LIMIT_BREITE")
        limit_max = zahl("LIMIT_MAX")
        marke, lupe = zahl("MARKE_BREITE"), zahl("LUPE")
        angebot = inhalt - name_x - bedarf - 4 - limit - 4
        for sprache in ("DE", "EN"):
            with self.subTest(sprache):
                self.assertLessEqual(textbreite(eintrag(roh, sprache, "zeile_fehlen") % 240), bedarf)
                # Geldregel D-G3 mit Muenzbildern: das Limit steht genau (die Spalte waechst bis LIMIT_MAX), das Angebot nach der Regel
                self.assertLessEqual(textbreite(eintrag(roh, sprache, "limit_eins") % "16g 00s"), limit)
                self.assertLessEqual(textbreite(eintrag(roh, sprache, "limit_eins") % "135g 35s 33c"), limit_max)
                # Review 03.12.2026: ein Limit ueber 1000 g mit Kupfer endet nie mit "…" (Spalte = gemessen + 2, hoechstens LIMIT_MAX)
                self.assertLessEqual(textbreite(eintrag(roh, sprache, "limit_eins") % "1.234g 56s 78c") + 2, limit_max)
                self.assertLessEqual(textbreite(eintrag(roh, sprache, "angebot_teil") % (3, 6, "35g 35s")), angebot)
                # "x/y unter Limit" steht vorn und bleibt auch bei der breitesten Limitspalte sichtbar; gekuerzt wird hinten am Preis
                schmal = inhalt - name_x - bedarf - 4 - limit_max - 4
                for k in ("angebot_teil", "angebot_teil_einem"):
                    muster = eintrag(roh, sprache, k)
                    self.assertTrue(muster.startswith("%d/%d "), k)
                    self.assertLessEqual(textbreite((muster % (12, 24, "")).split(" · ")[0]), schmal, k)
                for k in ("angebot_alle", "angebot_ohne_limit"):
                    self.assertLessEqual(textbreite(eintrag(roh, sprache, k).split(" · ")[0]), schmal, k)
                self.assertLessEqual(textbreite(eintrag(roh, sprache, "angebot_alle") % "35g 35s"), angebot)
                kopf = " · ".join([eintrag(roh, sprache, "kopf_posten") % 32, eintrag(roh, sprache, "kopf_unter") % 28,
                                   eintrag(roh, sprache, "kopf_teilsumme") % "767g"])
                self.assertLessEqual(textbreite(kopf), inhalt - zahl("SCAN_BREITE") - 4)
                gold = " · ".join([eintrag(roh, sprache, "kopf_gold") % ("953g", "903g"), eintrag(roh, sprache, "kopf_zurueck") % (12, "420g")])
                self.assertLessEqual(textbreite(gold), inhalt)
        # Namensspalte bei zwei Herkunftsmarken: die laengsten englischen Namen aus Layouts 1.4 passen
        name = inhalt - name_x - 2 * (marke + 2) - lupe - 6
        for n in ("Greater Fire Protection Potion", "Flask of Chromatic Resistance", "Elixir of the Mongoose"):
            self.assertLessEqual(len(n) * ZEICHEN, name, n)
        # Reiter der Seite passen nebeneinander (Grob.lua: Textbreite + 22, Abstand 4)
        sprache = text("GrobSprache.lua")
        for s in ("DE", "EN"):
            breite = sum(max(60, len(eintrag(sprache, s, "reiter_" + r)) * ZEICHEN + 22) + 4
                         for r in ("kaufen", "verkaufen", "meine_auktionen"))
            self.assertLessEqual(breite, inhalt, s)
        # Raster: Kopf, Zeilen und Fuss passen in die Seitenflaeche
        self.assertLessEqual(-zahl("LISTE_Y") + zahl("ZEILEN") * zahl("ZEILE_HOCH") + zahl("FUSS_HOCH"), zahl("HOEHE"))
        self.assertLessEqual(-zahl("V_LISTE_Y") + zahl("V_ZEILEN") * zahl("V_HOCH"), -zahl("PANEL_Y"))

    def test_grob_lua_ah_modus(self):
        grob = ohne_kommentare(text("Grob.lua"))
        t = dict(funktionen(grob))
        self.assertIn("RobsHandelDB.grob.amAH", text("Grob.lua"))
        self.assertIn("a.amAH == false", t["AUCTION_HOUSE_SHOW"])
        self.assertIn('RH.Einstellung("postOeffnen")', t["MAIL_SHOW"])
        # Standard des Briefkastens bleibt, wie er ist: umgeschaltet wird nur mit "/grob post" (Paket 5), sonst nirgends.
        self.assertEqual(re.findall(r"SetzeEinstellung\(\"?(\w+)", grob), ["postOeffnen"])
        post = grob[grob.index('if befehl == "post" then'):]
        self.assertLess(post.index('RH.SetzeEinstellung("postOeffnen", an)'), post.index("return"))
        lage = t["BerechneLage"]
        for teil in ("AuctionHouseFrame", "GetEffectiveScale", "AH_FREI_RECHTS", "AH_SCHMAL", '"links"', '"klapp"'):
            self.assertIn(teil, lage)
        self.assertEqual((zahl("AH_FREI_RECHTS", text("Grob.lua")), zahl("SYMBOL_BREITE", text("Grob.lua")),
                          zahl("LASCHE_BREITE, LASCHE_HOEHE".split(",")[0], text("Grob.lua").replace("local LASCHE_BREITE, LASCHE_HOEHE = 28, 96",
                                                                                                    "local LASCHE_BREITE = 28"))),
                         (368, 24, 28))
        self.assertIn("local AH_BREITE, AH_SCHMAL = 360, 300", text("Grob.lua"))
        # Blizzards Fenster wird nie bewegt: kein SetPoint/ClearAllPoints auf AuctionHouseFrame
        self.assertNotRegex(grob, r"AuctionHouseFrame\s*:\s*(SetPoint|ClearAllPoints|SetSize|SetScale|Hide|Show)")
        for f in ("RH.Grob.Springe", "RH.Grob.Zurueck", "RH.Grob.ItemKlick", "RH.Grob.MeldeZustand", "RH.Grob.NimmZustand"):
            self.assertIn("function %s(" % f, grob)
        klick = t["RH.Grob.ItemKlick"]
        self.assertLess(klick.index("ah.Offen()"), klick.index("ah.Suche(item)"))
        self.assertIn('RH.Grob.Springe("markt", "suche", { item = item })', klick)

    def test_keine_klassennamen(self):
        self.assertIsNone(re.search(KLASSEN, ah()))
        for name in ("Kern.lua", "KaufLage.lua", "GrobBausteine.lua", "GrobSprache.lua"):   # Fenster.lua entfiel mit Paket 5
            self.assertNotIn("GrobAH", ohne_kommentare(text(name)), name)


# ---------------------------------------------------------------------------
# Lua: Rauchtest mit Attrappen
# ---------------------------------------------------------------------------

HARNESS = r"""
local ordner, locale = arg[1], arg[2]
local JETZT = os.time()
local texte = {}
local benannt = {}
local function Attrappe(name)
  local o = { _shown = false, _scripts = {} }
  if name then benannt[name] = o end
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then
      return function(self, s) self._text = s; if s and s ~= "" then table.insert(texte, tostring(s)) end end
    elseif k == "Show" then return function(self) self._shown = true end
    elseif k == "Hide" then return function(self) self._shown = false end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "SetScript" then return function(self, n, f) self._scripts[n] = f end
    elseif k == "SetSize" then return function(self, w, h) self._w = w; self._h = h end
    elseif k == "SetWidth" then return function(self, w) self._w = w end
    elseif k == "SetHeight" then return function(self, h) self._h = h end
    elseif k == "EnableMouse" then return function(self, an) self._maus = an and true or false end
    elseif k == "SetPoint" then return function(self, a, b, c, d, e) self._punkt = { a, b, c, d, e } end
    elseif k == "GetPoint" then return function(self) local p = self._punkt or {} return p[1], nil, p[3], p[4], p[5] end
    elseif string.match(k, "^Create") then return function() return Attrappe() end
    elseif not string.match(k, "^%u") then return nil                -- eigene Felder (k.blaettern) sind wie im Spiel nil
    end
    return function() return nil end
  end })
end
CreateFrame = function(_, name) return Attrappe(name) end
local ui = { r = 1365, t = 768, ah = { l = 16, r = 816, t = 664 } }
UIParent = Attrappe()
UIParent.GetRight = function() return ui.r end
UIParent.GetTop = function() return ui.t end
UIParent.GetLeft = function() return 0 end
UIParent.GetEffectiveScale = function() return 1 end
AuctionHouseFrame = { GetRight = function() return ui.ah.r end, GetLeft = function() return ui.ah.l end,
                      GetTop = function() return ui.ah.t end, GetEffectiveScale = function() return 1 end }
GetLocale = function() return locale end
GameTooltip = Attrappe()
local kampf = false
InCombatLockdown = function() return kampf end
local namen = { [13510] = "Flask of the Titans", [13468] = "Black Lotus", [8846] = "Gromsblood", [13463] = "Dreamfoil",
                [4625] = "Firebloom", [8838] = "Sungrass", [13452] = "Elixir of the Mongoose", [12359] = "Thorium Bar",
                [14047] = "Runecloth", [13444] = "Major Mana Potion" }
C_Item = { GetItemNameByID = function(i) return namen[i] end, GetItemCount = function(i) if i == 14047 then return 40 end return 0 end }
time = os.time
date = os.date
GetTime = os.time
GetMoney = function() return 4000000 end
SlashCmdList = {}
UISpecialFrames = {}
local gedruckt = {}
print = function(s) table.insert(gedruckt, tostring(s)) end
RobsHandelDB = { grob = {}, post = { Testchar = { zeit = JETZT - 60, verkauft = 2 } }, nr = 7, zustand = {}, eintraege = {} }

local RH = {}
local ereignisse, spaeter = {}, {}
RH.Bei = function(e, f) ereignisse[e] = ereignisse[e] or {}; table.insert(ereignisse[e], f) end
RH.Spaeter = function(_, f) table.insert(spaeter, f) end
local function Feuer(e, ...) for _, f in ipairs(ereignisse[e] or {}) do f(...) end end
local function Warte() local n = 0 while #spaeter > 0 and n < 50 do n = n + 1; local f = table.remove(spaeter, 1); f() end end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Fehler = function(was, t) error(tostring(was) .. ": " .. tostring(t)) end
RH.bereit = true
RH.nrBeimLaden = 5
RH.Name = function() return "Testchar" end
local einstellungen = { postOeffnen = false }
RH.Einstellung = function(n) return einstellungen[n] end
-- GELDREGEL (echter Block aus Kern.lua, tests\geld_lua.py)
RH.scan = { laeuft = false, fertig = 0, gesamt = 0, ergebnis = { [13510] = { zeit = JETZT - 120 } } }
RH.daten = { erzeugt = JETZT - 600, empfehlungen = {
  { id = "e1", aktion = "einstellen", item = 14047, name = "Runecloth", menge = 20, ab = 1200, hoch = 1500, stunden = 24 },
  { id = "e2", aktion = "einstellen", item = 13444, name = "Major Mana Potion", menge = 5, ab = 50000, hoch = 60000, stunden = 24, b = 3 },
  { id = "e3", aktion = "einstellen", item = 14047, charakter = "Anderer", menge = 5 },
} }

-- Kaufliste wie RH.Kauf.Liste (KaufLage.lua) sie liefert: alle Sonderfaelle der Layout-Datei
local VR = { art = "vorrat", l = 1, n = "Raidvorrat" }
local function Teil(t, mehr) local x = {} for k, v in pairs(t) do x[k] = v end for k, v in pairs(mehr or {}) do x[k] = v end return x end
local zeilen = {
  { item = 13510, name = "Flask of the Titans", q = 1, rang = 12, bez = true, warum = "Vorrat unter Mindest", bedarf = 6, offenJetzt = 6,
    unterJetzt = 3, kostenJetzt = 1060599, limitJetzt = 353533, preisJetzt = 353533, zeitJetzt = JETZT - 600, quelleJetzt = "markt",
    stufenJetzt = { { p = 353533, m = 3 }, { p = 353534, m = 1 }, { p = 372000, m = 5 } }, gekauft = 0,
    teile = { Teil(VR, { offen = 6, limit = 353533, ok = true }) } },
  { item = 13468, name = "Black Lotus", q = 1, rang = 13, bez = true, bedarf = 6, offenJetzt = 6, unterJetzt = 4, kostenJetzt = 588300,
    limitJetzt = 160000, preisJetzt = 147100, zeitJetzt = JETZT - 300, quelleJetzt = "suche", live = true,
    stufenJetzt = { { p = 147100, m = 4 }, { p = 147200, m = 10 } }, gekauft = 0,
    teile = { { art = "wunsch", l = 2, n = "Rohstoff-Offensive Raidstart", offen = 4, limit = 160000, ok = true },
              Teil(VR, { offen = 2, limit = 145000, ok = false }) } },
  { item = 8846, name = "Gromsblood", rang = 16, bez = false, zgrund = "Gold reicht nicht – es fehlen 25g 09s", bedarf = 100, offenJetzt = 100,
    unterJetzt = 100, kostenJetzt = 700000, limitJetzt = 7000, preisJetzt = 6500, zeitJetzt = JETZT - 300, stufenJetzt = { { p = 6500, m = 200 } },
    gekauft = 0, teile = { { art = "wunsch", l = 2, n = "Rohstoff-Offensive Raidstart", offen = 100, limit = 7000, ok = true } } },
  { item = 13463, name = "Dreamfoil", rang = 15, bez = true, bedarf = 240, offenJetzt = 240, unterJetzt = 240, kostenJetzt = 1008000,
    limitJetzt = 5200, preisJetzt = 4200, zeitJetzt = JETZT - 15 * 3600, quelleJetzt = "markt", stufenJetzt = { { p = 4200, m = 6415 } },
    gekauft = 0, teile = { { art = "wunsch", l = 2, n = "Rohstoff-Offensive Raidstart", offen = 240, limit = 5200, ok = true } } },
  { item = 4625, name = "Firebloom", rang = 17, bez = true, bedarf = 100, offenJetzt = 100, limitJetzt = 2100, preisJetzt = 1900, ohnePreis = true,
    gekauft = 0, teile = { { art = "wunsch", l = 2, n = "Rohstoff-Offensive Raidstart", offen = 100, limit = 2100 } } },
  { item = 8838, name = "Sungrass", rang = 18, bez = true, bedarf = 100, offenJetzt = 100, unterJetzt = 0, kostenJetzt = 0, limitJetzt = 1900,
    preisJetzt = 2000, zeitJetzt = JETZT - 15 * 3600, stufenJetzt = { { p = 2000, m = 50 } }, gekauft = 0,
    teile = { { art = "wunsch", l = 2, n = "Rohstoff-Offensive Raidstart", offen = 100, limit = 1900, ok = false } } },
  { item = 13452, name = "Elixir of the Mongoose", rang = 11, bez = true, bedarf = 2, offenJetzt = 0, unterJetzt = 0, kostenJetzt = 0,
    limitJetzt = 12100, gekauft = 2, gekauftUm = JETZT - 60, erledigt = true, teile = { Teil(VR, { offen = 2, limit = 12100, ok = true }) } },
  { item = 12359, name = "Thorium Bar", rang = 30, bez = true, bedarf = 5, offenJetzt = 5, unterJetzt = 5, kostenJetzt = 20000, limitJetzt = 4500,
    preisJetzt = 4000, zeitJetzt = JETZT - 60, stufenJetzt = { { p = 4000, m = 30 } }, gekauft = 0, teile = { { art = "wette", offen = 5, limit = 4500, ok = true } } },
}
local warten = { { item = 14047, name = "Runecloth", wartet = true, bedarf = 20, offenJetzt = 20, limitJetzt = 1000, preisJetzt = 1300,
                   teile = { { art = "wunsch", l = 2, n = "Rohstoff-Offensive Raidstart", offen = 20, limit = 1000, ok = false } } } }
local kaufAufrufe = {}
RH.Kauf = {
  Liste = function(filter)
    table.insert(kaufAufrufe, filter and filter.liste or "alle")
    local aus = {}
    for _, z in ipairs(zeilen) do
      local passt = filter == nil
      for _, t in ipairs(z.teile) do if filter and t.l == filter.liste then passt = true end end
      if passt then table.insert(aus, z) end
    end
    return aus, { summe = 4376899, teil = true, ohnePreis = 1, alt = 2, anzahl = 7, reserve = 500000, goldJetzt = 3500000, stand = JETZT - 900,
                  warten = filter == nil and warten or {} }
  end,
  Gekauft = function() return 0 end,
  Alter = function(z) if z.zeitJetzt then return JETZT - z.zeitJetzt, z.quelleJetzt, z.live == true end return nil end,
  AlterText = function(s) return "zuletzt vor " .. math.floor(s / 3600) .. " Std." end,
}

-- RH.AH wie AHAktion.lua: Bereite bewaffnet, Einstellen nur mit gueltiger Bestaetigung, Abbrechen fragt zuerst
local ahOffen, bestaetigung, frage = false, nil, nil
local zaehler = { suche = {}, scan = 0, bereite = 0, einstellen = 0, abbrechen = 0, abfrage = 0 }
RH.AH = {
  BESTAETIGUNG = 6,
  Offen = function() return ahOffen end,
  Suche = function(item) table.insert(zaehler.suche, item) if not ahOffen then return false, "AH zu" end return true end,
  Scanne = function(items, fertig) zaehler.scan = zaehler.scan + 1; zaehler.scanItems = #items; return true, #items end,
  ScanFuer = function() return nil end,
  BereiteEinstellen = function(e)
    zaehler.bereite = zaehler.bereite + 1
    if not ahOffen then return nil, "Das Auktionshaus ist zu." end
    bestaetigung = { item = e.item, name = e.name, vorhanden = 40, reserviert = 10, eingestellt = 0, menge = 20, preis = 1250, summe = 25000,
                     gebuehr = 360, stunden = 24, fremd = 1251 }
    return bestaetigung
  end,
  Bestaetigung = function() return bestaetigung end,
  Einstellen = function(plan)
    if plan ~= bestaetigung then return false, "erst ansehen" end
    bestaetigung = nil
    zaehler.einstellen = zaehler.einstellen + 1
    return true, plan
  end,
  Verwirf = function() bestaetigung = nil; frage = nil end,
  Laeuft = function() return nil end,
  Meldung = function() return nil end,
  Beobachte = function() end,
  FrageEigeneAb = function() zaehler.abfrage = zaehler.abfrage + 1 end,
  EigeneAuktionen = function() return { { id = 77, item = 14047, m = 20, p = 1250, rest = 86000, status = 0 } } end,
  Abbrechen = function(a)
    if frage == a.id then frage = nil; zaehler.abbrechen = zaehler.abbrechen + 1; return true, "abgebrochen" end
    frage = a.id
    return "frage", "Runecloth (20 Stück) abbrechen? Die Einstellgebühr ist verloren."
  end,
}

for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "Grob.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local seiten = {}
local anmelden = RH.GrobBereich
RH.GrobBereich = function(k, baue, zeichne, e, o)
  return anmelden(k, function(el) local p = baue(el); seiten[k] = p; return p end, zeichne, e, o)
end
assert(loadfile(ordner .. "/GrobAH.lua"))("RobsHandel", RH)

local function Aus(schluessel, wert) io.write(schluessel, "=", (string.gsub(tostring(wert), "\n", " / ")), "\n") end
local function Text(schluessel) Aus(schluessel, table.concat(texte, " | ")) end
local function Zeichne() texte = {}; RH.GrobZeichne() end
local f = function() return benannt.RobsHandelGrob end
local function Lage(name)
  local p = f()._punkt or {}
  Aus(name .. ".lage", tostring(f()._w) .. "@" .. tostring(p[1]) .. ":" .. tostring(p[4]) .. ":" .. tostring(p[5]) .. ":" .. tostring(f()._shown))
end

-- 1. AH oeffnet: rechts angedockt, 360 breit, Bereich Am AH, Kaufen
ahOffen = true
Feuer("AUCTION_HOUSE_SHOW")
Warte()
Lage("rechts")
Aus("bereich", RobsHandelDB.grob.bereich)
Zeichne()
Text("kaufen")
local k = seiten.am_ah.kauf
-- Flask (Zeile 1) aufklappen: Teil unter Limit mit echten Kosten und naechster Stufe
k.zeilen[1]._scripts.OnClick(k.zeilen[1], "LeftButton")
Text("flask_auf")
Aus("flask_hoehe", k.zeilen[1]._h)
-- Black Lotus aufklappen: zwei Herkuenfte mit Limit und ok
k.zeilen[2]._scripts.OnClick(k.zeilen[2], "LeftButton")
Text("lotus_auf")
-- Lupe: eine Suche; Rechtsklick: Preisverlauf (Markt)
k.zeilen[1].lupe._scripts.OnClick()
Aus("suche", table.concat(zaehler.suche, ","))
-- Liste scannen
k.scanKlick()
Aus("scan", zaehler.scan .. ":" .. tostring(zaehler.scanItems))
-- Chip "RR" (Liste 2) waehlen
local chip = nil
for i = 1, #k.chips do if k.chips[i].filter == 2 then chip = k.chips[i] end end
texte = {}
chip._scripts.OnClick(chip)
Text("filter2")
Aus("filter", k.filter)
-- Marke der Zeile klicken: Sprung in die Liste, dann zurueck (Filter, Auswahl bleiben)
local z1 = k.zeilen[1]
Aus("zeile1", z1.item)
z1.marken[1]._scripts.OnClick(z1.marken[1])
Aus("nach_marke", RobsHandelDB.grob.bereich .. ":" .. tostring(RobsHandelDB.grob.reiter.listen))
RH.Grob.Zurueck()
Aus("nach_zurueck", RobsHandelDB.grob.bereich .. ":" .. tostring(k.filter) .. ":" .. tostring(k.auswahl))
-- Preisverlauf (Rechtsklick) springt in den Markt
z1._scripts.OnClick(z1, "RightButton")
Aus("preisverlauf", RobsHandelDB.grob.bereich .. ":" .. tostring(RobsHandelDB.grob.reiter.markt))
RH.Grob.Zurueck()

-- 2. Verkaufen: erster Klick bereitet vor, zweiter stellt genau einmal ein
RobsHandelDB.grob.reiter.am_ah = "verkaufen"
Zeichne()
Text("verkaufen")
local v = seiten.am_ah.verkauf
v.zeilen[1]._scripts.OnClick(v.zeilen[1])
Text("verkaufen_plan")
Aus("bereite", zaehler.bereite .. ":" .. zaehler.einstellen)
v.panel.ja._scripts.OnClick(v.panel.ja)
Aus("einstellen1", zaehler.einstellen)
texte = {}
v.panel.ja._scripts.OnClick(v.panel.ja)      -- derselbe Knopf noch einmal: nur neu ansehen, kein zweites Einstellen
Aus("einstellen2", zaehler.einstellen .. ":" .. zaehler.bereite)

-- 3. Meine Auktionen: Abbrechen fragt, erst "Ja, abbrechen" bricht ab
RobsHandelDB.grob.reiter.am_ah = "meine_auktionen"
Zeichne()
Text("auktionen")
local m = seiten.am_ah.auktionen
m.zeilen[1].knopf._scripts.OnClick(m.zeilen[1].knopf)
Text("auktionen_frage")
Aus("abbrechen1", zaehler.abbrechen)
m.panel.ja._scripts.OnClick(m.panel.ja)
Aus("abbrechen2", zaehler.abbrechen)
Aus("abfrage", zaehler.abfrage)

-- 3b. S11: am AH eingeklappt nur zwei Symbole (der Bereich und "Menü aufklappen"); ein Klick klappt das ganze Menue mit Symbol und
-- Name auf, nach der Wahl klappt es wieder ein
local function Nav(name)
  local fe = f()
  local n, mitName = 0, 0
  for _, b in ipairs(fe.nav) do
    if b._shown then
      n = n + 1
      if b.text._shown then mitName = mitName + 1 end
    end
  end
  Aus(name, n .. ":" .. mitName .. ":" .. tostring(fe.menueKnopf._shown) .. ":" .. tostring(fe.navRahmen._w) .. ":" .. tostring(fe.menueKnopf.text._shown))
end
Nav("menue_zu")
Aus("menue_maus_zu", tostring(f().navRahmen._maus))
f().menueKnopf._scripts.OnClick(f().menueKnopf)
Nav("menue_auf")
Aus("menue_maus_auf", tostring(f().navRahmen._maus))     -- aufgeklappt faengt das Menue die Maus: kein Klick auf den Inhalt darunter
Aus("menue_auf_lage", Lage and (tostring(f()._w)))
f().navRahmen._scripts.OnMouseDown(f().navRahmen, "LeftButton")
Nav("menue_freie_flaeche")                                  -- Klick auf die freie Flaeche klappt zu
f().menueKnopf._scripts.OnClick(f().menueKnopf)
f().nav[1]._scripts.OnClick(f().nav[1])
Nav("menue_wieder_zu")
Aus("menue_bereich", RobsHandelDB.grob.bereich)
-- offen lassen und schliessen (X), dann AH zu und wieder auf: das Menue ist eingeklappt
f().menueKnopf._scripts.OnClick(f().menueKnopf)
RH.GrobVerstecke()
RH.GrobZeige()
Nav("menue_nach_x")
f().menueKnopf._scripts.OnClick(f().menueKnopf)
Feuer("AUCTION_HOUSE_CLOSED")
Aus("menue_maus_normal", tostring(f().navRahmen._maus))
Feuer("AUCTION_HOUSE_SHOW"); Warte()
Nav("menue_neuer_besuch")

-- 4. AH zu: voriger Bereich, normale Groesse, zu (war vorher nicht offen)
Feuer("AUCTION_HOUSE_CLOSED")
Lage("zu")
Aus("bereich_zu", RobsHandelDB.grob.bereich)

-- 5. Uebersicht: Entscheidungen mit Sprung
ahOffen = false
RobsHandelDB.grob.bereich = "uebersicht"
RH.GrobZeige()
Zeichne()
Text("uebersicht")
Lage("normal")
local u = RH.Grob.Seite("uebersicht")
Aus("hinweise", tostring(u ~= nil))
-- "Jetzt entscheiden": je Entscheidung eine eigene Zeile oben in "Heute handeln", jede mit eigenem Ziel
local et, ez = {}, {}
for i = 1, #u.entscheiden do
  local b = u.entscheiden[i]
  if b.ziel then
    table.insert(et, tostring(b.tipp))
    table.insert(ez, tostring(b.ziel.liste) .. "/" .. tostring(b.ziel.auswahl))
  end
end
Aus("entscheiden_tipp", table.concat(et, " # "))
Aus("entscheiden_ziel", table.concat(ez, " # "))
RH.Grob.Springe("am_ah", "kaufen", { liste = 1, auswahl = 13510 })
Aus("sprung", RobsHandelDB.grob.bereich .. ":" .. tostring(k.filter) .. ":" .. tostring(k.auswahl))
-- Item-Klick ohne AH: Markt
RH.Grob.ItemKlick(13468)
Aus("itemklick_zu", RobsHandelDB.grob.bereich .. ":" .. #zaehler.suche)
RH.GrobVerstecke()

-- 6. Schmal, links, Lasche
ahOffen = true
ui.r = 1150
Feuer("AUCTION_HOUSE_SHOW"); Warte()
Lage("schmal")
Feuer("AUCTION_HOUSE_CLOSED")
ui.r = 1024; ui.ah = { l = 400, r = 1000, t = 664 }
Feuer("AUCTION_HOUSE_SHOW"); Warte()
Lage("links")
Feuer("AUCTION_HOUSE_CLOSED")
ui.ah = { l = 16, r = 816, t = 664 }
Feuer("AUCTION_HOUSE_SHOW"); Warte()
Lage("klapp")
Aus("modus", table.concat({ RH.Grob.Modus() }, ":"))
RH.GrobZeige()
Lage("klapp_auf")
RH.Grob.ItemKlick(13510)
Lage("klapp_suche")
Feuer("AUCTION_HOUSE_CLOSED")
ui.r = 1365

-- 7. amAH aus: nichts geht auf; Briefkasten nur mit postOeffnen
RobsHandelDB.grob.amAH = false
Feuer("AUCTION_HOUSE_SHOW"); Warte()
Aus("amah_aus", tostring(f()._shown))
RobsHandelDB.grob.amAH = nil
Feuer("MAIL_SHOW")
Aus("post_aus", tostring(f()._shown))
einstellungen.postOeffnen = true
Feuer("MAIL_SHOW")
Aus("post_an", tostring(f()._shown) .. ":" .. RobsHandelDB.grob.bereich .. ":" .. RobsHandelDB.grob.reiter.am_ah)
Feuer("MAIL_CLOSED")
Aus("post_zu", tostring(f()._shown) .. ":" .. RobsHandelDB.grob.bereich)
SlashCmdList.ROBSHANDELGROB("ah")
Aus("slash_ah", tostring(RobsHandelDB.grob.amAH))

-- 8. Ohne KaufLage und ohne AHAktion: ruhige Saetze
RH.Kauf = nil
RH.AH = nil
RobsHandelDB.grob.amAH = nil
RobsHandelDB.grob.bereich = "am_ah"
RobsHandelDB.grob.reiter.am_ah = "kaufen"
RH.GrobZeige()
Zeichne()
Text("ohne_kauf")
RobsHandelDB.grob.reiter.am_ah = "verkaufen"
Zeichne()
Text("ohne_ah")
RobsHandelDB.grob.reiter.am_ah = "meine_auktionen"
Zeichne()
Text("ohne_ah_m")
Aus("gedruckt", table.concat(gedruckt, " | "))
"""


def rauchtest(locale="enUS"):
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "am_ah.lua"
        skript.write_text(HARNESS.replace("-- GELDREGEL", GELD_LUA), encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale], capture_output=True, text=True, timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return buchstaben(dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z))


# Zeichen als Texturen im Text (GB.SYM_*, GrobBausteine.lua): die Spielschrift hat kein Haken-/Kreuz-/Uhr-Zeichen
OK = "|TInterface\\RaidFrame\\ReadyCheck-Ready:0|t"
NEIN = "|TInterface\\RaidFrame\\ReadyCheck-NotReady:0|t"
ALT = "|TInterface\\Icons\\INV_Misc_PocketWatch_01:0:0:0:0:64:64:5:59:5:59|t"


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = rauchtest("enUS")
        cls.de = rauchtest("deDE")

    def test_andocken(self):
        w = self.en
        self.assertEqual(w["rechts.lage"], "360@TOPLEFT:824:-104:true")               # AH rechts 816 + 8, oben 768 - 664
        self.assertEqual(w["bereich"], "am_ah")
        # S11: eingeklappt ein Bereichssymbol und "Menü aufklappen" in 24 px; aufgeklappt alle mit Name (Am AH, 11 oben, System unten)
        # in voller Breite ueber dem Inhalt (das Fenster bleibt 360 breit); nach der Wahl wieder zu
        self.assertEqual(w["menue_zu"], "1:0:true:24:false")
        self.assertEqual(w["menue_auf"], "13:13:true:150:true")
        self.assertEqual(w["menue_auf_lage"], "360")
        self.assertEqual(w["menue_wieder_zu"], "1:0:true:24:false")
        self.assertEqual(w["menue_bereich"], "am_ah")
        self.assertEqual((w["menue_maus_zu"], w["menue_maus_auf"]), ("false", "true"))
        self.assertEqual(w["menue_freie_flaeche"], "1:0:true:24:false")
        self.assertEqual(w["menue_nach_x"], "1:0:true:24:false")                       # X schliesst: das Menue klappt ein
        self.assertEqual(w["menue_maus_normal"], "false")                              # ausserhalb des AH faengt die Leiste nichts
        self.assertEqual(w["menue_neuer_besuch"], "1:0:true:24:false")
        self.assertEqual(w["schmal.lage"], "300@TOPLEFT:824:-104:true")               # 1150 - 816 = 334 frei
        self.assertEqual(w["links.lage"], "360@TOPRIGHT:392:-104:true")               # links 400 - 8 (rechte Kante)
        self.assertEqual(w["klapp.lage"].split(":")[-1], "false")                     # nur die Lasche
        self.assertEqual(w["modus"], "ah:klapp")
        self.assertEqual(w["klapp_auf.lage"], "360@TOPLEFT:664:-104:true")            # aufgeklappt am rechten Rand ueber dem AH
        self.assertEqual(w["klapp_suche.lage"].split(":")[-1], "false")               # Im AH suchen klappt sofort zu
        self.assertEqual(w["zu.lage"].split(":")[-1], "false")                        # war vorher zu
        self.assertEqual(w["bereich_zu"], "uebersicht")
        self.assertTrue(w["normal.lage"].startswith("936@CENTER"))                    # ausserhalb des AH: 936 x 600 (RH.Grob.Flaeche 760 x 500)

    def test_kaufen_sonderfaelle(self):
        t = self.en["kaufen"]
        for teil in ("! Mail 2", "! Post 1", "! Sync: /reload", OK + " Scan",                       # Besuchszeile
                     "RA Raidvorrat 2", "RO Rohstoff-Offensive Raidstart 5", OK + " Show all 7",    # Chips je Liste mit offenen Posten
                     "7 items · 5 under limit · ", "subtotal 438g",                         # Teilsumme (Firebloom ohne Stufen)
                     "Gold 400g · above reserve 350g · ", "1 deferred (70g 00s)",
                     "6 needed", "3/6 under limit · from 35g 35s 33c", "≤ 35g 35s 33c",                 # (1) nur ein Teil unter dem Limit
                     "4/6 under a limit · from 14g 71s", "2 limits", "· live", "| RO | RA |",   # (2) zwei Herkuenfte, live gelesen
                     "Rank 16", "|cffe3b341deferred", "Gold reicht nicht – es fehlen 25g 09s",         # (3) Gold knapp, Rang und Grund
                     "Rank 15", "|cff5cc46baffordable", "all under limit · from 42s",
                     ALT + " zuletzt vor 15 Std.", "? no price levels · from 19s",                  # (4) alter Stand, ohne Stufen
                     NEIN + " 0 of 100 under limit · from 20s",
                     OK + " 2 bought", "coming by mail", OK + " done",                                  # (5) nach bestaetigtem Kauf
                     "5 open", "| BT |", "waiting: price above limit · from 13s"):              # Wette, wartende Preisbeobachtung
            self.assertIn(teil, t, teil)
        self.assertNotIn("100 needed · ", t)

    def test_aufgeklappt(self):
        w = self.en
        self.assertIn("these 3 cost 106g 05s 99c · 3 stay open · next level 35g 35s 34c (+1c)", w["flask_auf"])
        self.assertIn("Price levels", w["flask_auf"])
        self.assertIn("order book", w["flask_auf"])
        self.assertIn("Vorrat unter Mindest", w["flask_auf"])
        self.assertGreater(int(w["flask_hoehe"]), 30)
        lotus = w["lotus_auf"]
        self.assertIn("• RO Rohstoff-Offensive Raidstart: 4 open · ≤ 16g 00s · |cff5cc46b" + OK + " under limit", lotus)
        self.assertIn("• RA Raidvorrat: 2 open · ≤ 14g 50s · |cffee6a5f" + NEIN + " above limit, waiting", lotus)
        self.assertIn("these 4 cost 58g 83s · 2 stay open", lotus)
        self.assertIn("Price levels", lotus)
        self.assertIn("your search, 2 levels", lotus)

    def test_aktionen_und_springen(self):
        w = self.en
        self.assertEqual(w["suche"], "13510")                                         # eine Suche je Klick
        self.assertEqual(w["scan"], "1:7")                                            # offene Items, ohne Wartende/Erledigte
        self.assertEqual(w["filter"], "2")
        self.assertNotIn("Flask of the Titans", w["filter2"])
        self.assertIn("Black Lotus", w["filter2"])
        self.assertEqual(w["nach_marke"], "listen:listen_uebersicht")
        self.assertEqual(w["nach_zurueck"], "am_ah:2:13468")                          # Filter und Auswahl (Item-ID) zurueck
        self.assertEqual(w["preisverlauf"], "markt:suche")
        self.assertEqual(w["sprung"], "am_ah:1:13510")
        self.assertEqual(w["itemklick_zu"], "markt:1")                               # AH zu: Markt, keine Suche

    def test_verkaufen_zwei_klicks(self):
        w = self.en
        self.assertIn("2 to post · 1 in bags", w["verkaufen"])                       # Zeile eines anderen Charakters fehlt
        self.assertIn("Bags 40", w["verkaufen"])
        self.assertIn("Bank", w["verkaufen"])
        self.assertIn("Click a row", w["verkaufen"])
        plan = w["verkaufen_plan"]
        for teil in ("In bags 40 · reserved 10 · already posted 0", "Post: 20 at 12s 50c each", "Total 2g 50s · fee 3s 60c · 24 h",
                     "Really post: 20 × 12s 50c", "valid 6 s"):
            self.assertIn(teil, plan, teil)
        self.assertEqual(w["bereite"], "1:0")                                         # erster Klick: nichts eingestellt
        self.assertEqual(w["einstellen1"], "1")
        self.assertEqual(w["einstellen2"], "1:2")                                     # noch ein Klick: nur neu ansehen

    def test_meine_auktionen(self):
        w = self.en
        self.assertIn("1 running auctions", w["auktionen"])
        self.assertIn("20 × 12s 50c · 23 h left", w["auktionen"])
        self.assertIn("abbrechen? Die Einstellgebühr ist verloren.", w["auktionen_frage"])
        self.assertIn("Yes, cancel", w["auktionen_frage"])
        self.assertEqual(w["abbrechen1"], "0")
        self.assertEqual(w["abbrechen2"], "1")
        self.assertEqual(w["abfrage"], "1")

    def test_uebersicht_entscheidungen(self):
        t = self.en["uebersicht"]
        self.assertIn("6 × Flask of the Titans missing · offer under your limit", t)
        tipp = self.en["entscheiden_tipp"]
        self.assertIn("Decide now", tipp)
        self.assertIn("6 × Flask of the Titans missing · offer under your limit", tipp)
        self.assertIn("Rohstoff-Offensive Raidstart: 3 of 5 under your limit · 229g 63s", tipp)
        self.assertIn("1 deferred: not enough gold", tipp)
        self.assertIn("Rohstoff-Offensive Raidstart: 3 of 5 under your limit · 229g 63s", t)    # jede Entscheidung als eigene Zeile
        self.assertIn("1 deferred: not enough gold", t)
        ziele = self.en["entscheiden_ziel"].split(" # ")
        self.assertEqual(len(ziele), 3)
        self.assertTrue(ziele[0].endswith("/13510"), ziele)                         # jede Zeile springt zu ihrem eigenen Ziel
        self.assertEqual(len(set(ziele)), 3, ziele)

    def test_einstellungen(self):
        w = self.en
        self.assertEqual(w["amah_aus"], "false")
        self.assertEqual(w["post_aus"], "false")
        self.assertEqual(w["post_an"], "true:am_ah:verkaufen")
        self.assertEqual(w["post_zu"], "false:markt")                       # Bereich von vorher
        self.assertEqual(w["slash_ah"], "false")
        self.assertIn("no longer opens", w["gedruckt"])

    def test_ohne_andere_module(self):
        w = self.en
        self.assertIn("needs KaufLage.lua", w["ohne_kauf"])
        self.assertIn("Posting needs AHAktion.lua", w["ohne_ah"])
        self.assertIn("My auctions needs AHAktion.lua", w["ohne_ah_m"])

    def test_deutsch(self):
        w = self.de
        t = w["kaufen"]
        for teil in ("6 fehlen", "3/6 unter Limit · ab 35g 35s 33c", "Teilsumme 438g", "über Reserve 350g", "|cffe3b341zurückgestellt",
                     "Rang 16", "? keine Preisstufen · ab 19s", OK + " 2 gekauft", "kommt per Post", "Alle anzeigen", "5 offen",
                     "wartet: Preis über Limit", "! Post 2", "! Einstellen 1", "! Abgleich: /reload", "| WE |"):
            self.assertIn(teil, t, teil)
        self.assertIn("diese 3 kosten 106g 05s 99c · 3 bleiben offen · nächste Stufe 35g 35s 34c (+1c)", w["flask_auf"])
        self.assertIn("Wirklich einstellen: 20 × 12s 50c", w["verkaufen_plan"])
        self.assertIn("Ja, abbrechen", w["auktionen_frage"])
        self.assertIn("6 × Flask of the Titans fehlen · Angebot unter deinem Limit", w["uebersicht"])


if __name__ == "__main__":
    unittest.main()
