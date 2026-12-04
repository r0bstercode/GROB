"""S2d Teil 2: die Uebersicht im Spiel wie die Startseite (addon\\RobsHandel\\Grob.lua, GrobKopf.lua; Vorbild handel\\fenster\\karten.seite_jetzt)
und ihr Exportabschnitt "uebersicht" (handel\\grobexport\\uebersicht.py).

Struktur (ohne Interpreter): gleiche Bloecke in gleicher Reihenfolge wie die Seite, gleiche Woerter (deutsch), gleiche Konstanten
(GRUPPEN, hoechstens 3 Gruppen und 8 Zeilen), die Hoehen passen in die Seite (760 x 528 im Fenster 936 x 600), der Duebel-Platz (S14).
Export: Felder und Rechnung wie die Kacheln und Bloecke der Seite, nur Zahlen und Schluessel, fehlende Teile fallen weg, gleiche Daten ->
gleiche Bytes, Budget.
Lua (mit lua5.1, sonst uebersprungen): ganze Uebersicht mit Daten (Kacheln, Duebel-Kachel, Heute handeln, Diese Woche, Versorgung,
Markt-Radar, Gold, Leiste), Karten ohne Ueberlappung und in der Seite, Inhalt in den Karten, ohne Abschnitt "uebersicht", Kampf, kein
neuer Rahmen beim Zeichnen; Englisch und Deutsch, je mit geschaetzter und mit spielnaher Schriftbreite (6,5 px je Zeichen).
"""

import datetime
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from handel import addon_export as ae
from handel.fenster import karten
from handel.grobexport import uebersicht as gu
from tests.geld_lua import GELD_LUA, buchstaben
from tests.test_grob_fenster import QUELLE, funktionen, ohne_kommentare, sprachtabelle, text
from tests.test_grob_kalender import lua_interpreter

LUA = lua_interpreter()


def zahl(name, roh):
    """Wert einer Konstanten, auch aus "local A, B = 1, 2"."""
    for namen, werte in re.findall(r"(?m)^local ([\w, ]+?) = ([\d, ]+?)\s*(?:--.*)?$", roh):
        namen, werte = [n.strip() for n in namen.split(",")], [w.strip() for w in werte.split(",")]
        if name in namen:
            return int(werte[namen.index(name)])
    raise AssertionError(name)


class Struktur(unittest.TestCase):
    def test_bloecke_in_der_reihenfolge_der_seite(self):
        quelle = Path(karten.__file__).read_text(encoding="utf8")
        seite = quelle[quelle.index("def seite_jetzt("):]
        folge = ["_block_kopf", "seiten.kacheln", "_block_handeln", "_block_woche", "_block_versorgung", "_block_radar", "_block_gold", "_leiste"]
        stellen = [seite.index(x) for x in folge]
        self.assertEqual(stellen, sorted(stellen))
        grob = text("Grob.lua")
        bloecke = re.search(r"local UEBERSICHT_BLOECKE = \{([^}]*)\}", grob).group(1)
        self.assertEqual(re.findall(r'"(\w+)"', bloecke),
                         ["kopf", "kacheln", "heute_handeln", "diese_woche", "versorgung", "markt_radar", "gold", "leiste"])
        # gezeichnet in dieser Reihenfolge: links Handeln vor Woche, rechts Versorgung, Radar, Gold, dann die Leiste
        z = dict(funktionen(ohne_kommentare(grob)))["ZeichneUebersicht"]
        teile = ["kopf.Zeichne", "ZeichneHandeln(p)", "ZeichneWoche(p", "ZeichneVersorgung(p", "ZeichneRadar(p", "kopf.ZeichneGraph", "ZeichneLeiste(p"]
        self.assertEqual([z.index(t) for t in teile], sorted(z.index(t) for t in teile))

    def test_konstanten_wie_die_seite(self):
        grob = text("Grob.lua")
        self.assertEqual(karten.GRUPPEN, (("Einkaufen", ("kaufen", "farmen")), ("Verkaufen", ("einstellen", "haendler")), ("Herstellen", ("herstellen",)),
                                          ("Prüfen", ("pruefen",))))
        self.assertIn('local GRUPPEN = { { "kaufen", "farmen" }, { "einstellen", "haendler" }, { "herstellen" }, { "pruefen" } }', grob)
        self.assertIn("local HOECHSTENS_GRUPPEN, HOECHSTENS_ZEILEN = %d, %d" % (karten.HOECHSTENS_GRUPPEN, karten.HOECHSTENS_ZEILEN), grob)
        self.assertLessEqual(gu.MAX_PROFILE, 4)
        self.assertEqual(set(gu.EINHEIT), set(karten.EINHEIT_MEHRZAHL))

    def test_woerter_wie_die_seite(self):
        sprache = text("GrobSprache.lua")
        de = sprache[sprache.index("local DE = {"):sprache.index("local EN = {")]
        quelle = Path(karten.__file__).read_text(encoding="utf8")
        for schluessel, wort in (("kachel_vers", "Posten gedeckt"), ("kachel_vers_nichts", "nichts fehlt"), ("kachel_vers_kein_preis", "Rest: kein Preis bekannt"),
                                 ("kachel_raid_reicht", "reicht für %s %s"), ("kachel_raid_knapp", "knapp: %s"), ("kachel_termin", "Nächster Termin"),
                                 ("termin_keiner", "keiner"), ("termin_sechs_wochen", "in den nächsten sechs Wochen"), ("termin_in_tagen", "in %d Tagen"),
                                 ("ue_handeln", "Heute handeln"), ("ue_handeln_leer", "Nichts zu tun. Weiterspielen."), ("ue_woche", "Diese Woche"),
                                 ("ue_woche_leer", "Diese Woche steht nichts fest."), ("ue_weitere", "+%d weitere"),
                                 ("ue_unter_mindest", "Unter Mindestbestand: %d von %d Posten"), ("ue_alle_mindest", "Alle Posten haben ihren Mindestbestand."),
                                 ("ue_radar", "Markt-Radar"), ("ue_radar_stand", "Mindestpreis heute gegen vor 7 Tagen"), ("sp_betrifft", "betrifft dich als"),
                                 ("ue_leiste_ah", "Fürs AH im Lager"), ("ue_leiste_haendler", "Für den Händler"), ("ue_stunde", "Deine Stunde"),
                                 ("ue_aktion_haendler", "Zum Händler"), ("ue_aktion_pruefen", "Nachsehen"), ("ue_alle_aktionen", "Alle %d Aktionen"),
                                 ("ue_gold_dafuer", "Gold dafür: Versorgung %s eingeplant · Handel %s von %s")):
            self.assertIn('  %s = "%s",' % (schluessel, wort), de, schluessel)
            self.assertIn(wort.replace("%d", "%s").split("%s")[0].rstrip(), quelle, wort)
        for wort in karten.AKTION_WORT.values():
            self.assertRegex(de, r'  ue_aktion_\w+ = "%s",' % wort)
        for einzahl, mehrzahl in karten.EINHEIT_MEHRZAHL.items():
            k = gu.EINHEIT[einzahl]
            self.assertIn('  einheit_%s = "%s",' % (k, einzahl), de)
            self.assertIn('  einheit_%s_n = "%s",' % (k, mehrzahl), de)
        for wort, k in gu.WORT.items():
            self.assertIn('  radar_%s = "%s",' % (k, wort), de)
        self.assertEqual(set(sprachtabelle(sprache, "DE")), set(sprachtabelle(sprache, "EN")))

    def test_hoehen_passen_in_die_seite(self):
        """Fenster 936 x 600, Seitenflaeche 760 x 500; die Uebersicht nutzt den Platz der Reiter: 760 x 528 (600 - Kopf 44 - Fuss 28).
        Kopf (Statuszeile und EINE Kachelreihe), Karten in zwei Spalten mit GB.KARTE_ABSTAND, unten die Leiste als eigene Karte.
        Rechnung wie in BaueUebersicht."""
        grob, kopf, bs = text("Grob.lua"), text("GrobKopf.lua"), text("GrobBausteine.lua")
        self.assertIn("local BREITE, HOEHE = 936, 600", grob)
        self.assertIn("local HOEHE_AH = 480", grob)
        self.assertIn("function RH.Grob.Flaeche()", grob)
        self.assertIn("K.HOEHE = STATUS_HOCH + 4 + KACHEL_HOCH + 6", kopf)
        abstand, innen, innen_y, karte_kopf = (int(x) for x in re.search(
            r"GB\.KARTE_ABSTAND, GB\.KARTE_INNEN, GB\.KARTE_INNEN_Y, GB\.KARTE_KOPF = (\d+), (\d+), (\d+), (\d+)", bs).groups())
        self.assertEqual(abstand, 8)
        self.assertTrue(6 <= innen <= 8 and 6 <= innen_y <= 8)

        def karte(inhalt, mit_kopf=True):
            return inhalt + 2 * innen_y + (karte_kopf + 4 if mit_kopf else 0)
        k_hoehe = 16 + 4 + 42 + 6
        seite = 600 - 44 - 28
        flaeche = seite - k_hoehe - zahl("LEISTE_HOCH", grob) - abstand
        # links: Heute handeln mit allen acht Zeilen (Itemzeilen), Diese Woche bekommt den Rest (sieben Tage, wenigstens 14 je Zeile)
        handeln = karte(14 + 8 * zahl("HANDELN_HOCH", grob) + 18)
        self.assertEqual(zahl("HANDELN_HOCH", grob), 24)
        self.assertGreaterEqual(flaeche - abstand - handeln, karte(zahl("WOCHE_ZEILEN", grob) * 14))
        # rechts: Versorgung, Markt-Radar (fuenf Zeilen wie die Seite), Gold mit wenigstens 60 px Zeichenflaeche
        vers = karte(zahl("PROFIL_HOCH", grob) + 4 + 14 + zahl("KNAPP_SICHTBAR", grob) * zahl("KLEIN_HOCH", grob))
        self.assertEqual(zahl("RADAR_SICHTBAR", grob), 5)
        radar = karte(14 + zahl("RADAR_SICHTBAR", grob) * zahl("KLEIN_HOCH", grob) + 18)
        gold = flaeche - vers - radar - 2 * abstand
        self.assertGreaterEqual(gold - karte(0, False) - zahl("GRAPH_UMRAND", grob), 60)
        self.assertIn("RECHTS_X = LINKS_BREITE + ABSTAND", grob)
        self.assertLessEqual(zahl("LINKS_BREITE", grob) + abstand, 760 - 280)                  # rechte Spalte wenigstens 280 breit

    def test_duebel_platz_im_kopf(self):
        """S14: kein Zaehler, aber ein Platz im Kopf (rechts in der zweiten Reihe) und eine Funktion, ihn zu holen."""
        kopf = ohne_kommentare(text("GrobKopf.lua"))
        t = dict(funktionen(kopf))
        self.assertIn("k.zusatz = CreateFrame(", t["K.Baue"])
        self.assertIn("k.zusatz:Hide()", t["K.Baue"])
        self.assertIn("return k.zusatz", t["K.ZusatzPlatz"])
        self.assertIn("pcall(z.zeichne, z)", t["K.Zeichne"])
        self.assertIn("zusatzZeichne = f", t["K.ZusatzZeichne"])
        self.assertNotRegex(kopf, r"[Dd](ue|ü)bel\w*\s*=")
        # der Duebel Counter steht in der Titelleiste (RH.Grob.TitelZusatz), nicht mehr in der Kachelreihe
        duebel = ohne_kommentare(text("GrobDuebel.lua"))
        self.assertIn("G.TitelZusatz", duebel)
        self.assertNotIn("ZusatzZeichne", duebel)
        self.assertNotIn("ZusatzPlatz", duebel)
        grob = dict(funktionen(ohne_kommentare(text("Grob.lua"))))
        self.assertIn("titelZusatzZeichne = f", grob["RH.Grob.TitelZusatz"])
        self.assertIn("local TITEL_ZUSATZ_BREITE, TITEL_ZUSATZ_HOCH = 56, 20", text("Grob.lua"))


# ---------------------------------------------------------------------------
# Export: handel\grobexport\uebersicht.py mit Attrappen der Rechnungen (dieselben Funktionen wie die Seite)
# ---------------------------------------------------------------------------

JETZT = int(datetime.datetime(2026, 12, 3, 12, 0).timestamp())


def stand():
    items = [dict(item_id=20452, schluessel="i:20452", name="Smoked Desert Dumplings", qualitaet=1, bestand=1, mindest=4, kosten_mindest=6774, zustand="unter Mindest"),
             dict(item_id=14530, schluessel="i:14530", name="Heavy Runecloth Bandage", qualitaet=1, bestand=11, mindest=20, kosten_mindest=9963, zustand="unter Mindest"),
             dict(item_id=13446, schluessel="i:13446", name="Major Healing Potion", qualitaet=1, bestand=3, mindest=5, kosten_mindest=None, zustand="unter Mindest"),
             dict(item_id=1, schluessel="i:1", name="Gedeckt", qualitaet=1, bestand=9, mindest=5, zustand="gedeckt"),
             dict(item_id=2, schluessel="i:2", name="Egal", qualitaet=1, bestand=0, mindest=0, zustand="kein Bedarf")]
    profile = [dict(kennung="raid", name="Raid", haupt=True, einheit="Abend", reicht=1.06, engpass="Heavy Runecloth Bandage", deckung=0.69),
               dict(kennung="dungeon", name="Dungeon", einheit="Run", reicht=0.0, engpass="Smoked Desert Dumplings", deckung=0.25),
               dict(kennung="farmen", name=None, einheit="Stunde", reicht=15, deckung=1.0)]
    return dict(items=items, profile=profile)


def plan(tage=7, **_):
    if tage == 42:
        return []
    return [dict(tag="2026-12-03", eintraege=[dict(art="muster", herkunft="wochentag", titel="Linen", sicherheit="vermutet")]),
            dict(tag="2026-12-07", eintraege=[dict(art="frist", herkunft="versorgung", titel="Mindestbestand bis 7.12.", sicherheit="bestätigt",
                                                    posten=17, gedeckt=14, kosten=23633)])]


def radar(*_):
    return [dict(schluessel="i:6049", name="Fire Protection Potion", qualitaet=1, aenderung=3.012, wort="Verkauf", kauf=False, rang=1),
            dict(schluessel="i:13463", name="Dreamfoil", qualitaet=1, aenderung=-0.124, wort="Einkauf", kauf=True, rang=0)]


def liste(*_):
    return dict(empfehlungen=[], toepfe=dict(versorgung=dict(einsatz=1479473), handel=dict(einsatz=1353556, grenze=3000000)))


def posten():
    return [dict(aktion="ah", markierung=None, netto_einstellung=6000000), dict(aktion="ah", markierung="behalten", netto_einstellung=5),
            dict(aktion="haendler", markierung=None, haendler=26224)]


def rechne(**ersatz):
    from handel.auswertung import empfehlungen, versorgung, wochenplan
    teile = dict(stand=stand, plan=plan, radar=radar, liste=liste)
    teile.update(ersatz)
    with mock.patch.object(versorgung, "stand", lambda *a, **k: teile["stand"]()), \
            mock.patch.object(wochenplan, "plan", lambda *a, **k: teile["plan"](**k)), \
            mock.patch.object(karten, "_radar", teile["radar"]), \
            mock.patch.object(empfehlungen, "liste", teile["liste"]):
        return gu.abschnitte(None, {}, JETZT, dict(markt=object(), posten=posten()))


class Export(unittest.TestCase):
    def test_felder_wie_die_kacheln_der_seite(self):
        a = rechne()["uebersicht"]
        self.assertEqual(a["v"], 1)
        self.assertEqual(a["vers"], dict(po=4, g=1, ko=6774 + 9963, op=1))
        k = karten._kachel_versorgung(stand())                                # dieselbe Kachel auf der Seite
        self.assertEqual(k[1], "%d von %d" % (a["vers"]["g"], a["vers"]["po"]))
        self.assertEqual(a["raid"], dict(r=11, e="abend", en="Heavy Runecloth Bandage"))
        self.assertIn("1,1 Abende", karten._reicht(stand()["profile"][0]))
        self.assertEqual([p["n"] for p in a["prof"]], ["Raid", "Dungeon", "Farmen"])
        self.assertEqual([p["d"] for p in a["prof"]], [69, 25, 100])
        self.assertEqual(a["prof"][2], dict(n="Farmen", d=100, e="stunde", r=150))
        self.assertEqual(a["knapp"]["f"], 3)
        self.assertEqual([z["i"] for z in a["knapp"]["z"]], [20452, 14530, 13446])      # Reihenfolge wie karten._block_versorgung
        self.assertNotIn("k", a["knapp"]["z"][2])                                       # ohne Preis: kein Betrag
        self.assertEqual(a["termin"]["t"], 4)
        self.assertEqual(a["termin"]["e"]["h"], "vers")
        self.assertNotIn("v", a["termin"])                                              # bestaetigt
        self.assertEqual(a["radar"][0], dict(i=6049, n="Fire Protection Potion", q=1, p=301, w="verkauf", k=0))
        self.assertEqual(a["radar"][1]["p"], -12)
        self.assertEqual(a["toepfe"], dict(ve=1479473, he=1353556, hg=3000000))
        self.assertEqual(a["leiste"], dict(ah=6000000, ahn=1, hd=26224, hdn=1))

    def test_nur_zahlen_und_schluessel(self):
        a = rechne()["uebersicht"]

        def werte(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    yield from werte(v)
            elif isinstance(x, list):
                for v in x:
                    yield from werte(v)
            else:
                yield x
        texte = [w for w in werte(a) if isinstance(w, str)]
        for t in texte:
            self.assertNotRegex(t, r"reicht für|von \d|Rest |Posten|heute|morgen", t)       # keine fertigen Saetze

    def test_fehlende_teile_fallen_weg(self):
        def kaputt(*_a, **_k):
            raise RuntimeError("weg")
        a = rechne(stand=kaputt, radar=lambda *_: [], liste=kaputt)["uebersicht"]
        self.assertNotIn("vers", a)
        self.assertNotIn("radar", a)
        self.assertNotIn("toepfe", a)
        self.assertIn("termin", a)
        b = rechne(plan=lambda **_: [])["uebersicht"]
        self.assertEqual(b["termin"], dict(t=-1))                                       # "keiner" wie karten._kachel_termin
        leer = rechne(stand=lambda: dict(items=[], profile=[]), plan=kaputt, radar=lambda *_: [], liste=kaputt)
        self.assertEqual(set(leer.get("uebersicht", {})) - {"v", "leiste"}, set())

    def test_gleiche_daten_gleiche_bytes_und_budget(self):
        eins, zwei = ae._lua(rechne()["uebersicht"]), ae._lua(rechne()["uebersicht"])
        self.assertEqual(eins, zwei)
        self.assertLess(len(eins.encode("utf8")), gu.BUDGET["uebersicht"])
        # voller Abschnitt: 4 Profile, 3 knappe, 5 Radarzeilen mit langen Namen
        lang = "X" * 80
        voll_stand = stand()
        voll_stand["profile"] = [dict(p, name=lang) for p in voll_stand["profile"]] * 2
        for x in voll_stand["items"]:
            x["name"] = lang
        voll = rechne(stand=lambda: voll_stand, radar=lambda *_: [dict(r, name=lang) for r in radar() * 3][:5])["uebersicht"]
        self.assertEqual(len(voll["prof"]), gu.MAX_PROFILE)
        self.assertLess(len(ae._lua(voll).encode("utf8")), gu.BUDGET["uebersicht"])

    def test_profile_wie_im_spiel(self):
        # so viele Profile, wie die Uebersicht nebeneinander zeigt (PROFILE_MAX in Grob.lua)
        grob = (QUELLE / "Grob.lua").read_text(encoding="utf8")
        self.assertEqual(int(re.search(r"(?m)^local PROFILE_MAX, PROFIL_HOCH = (\d+),", grob).group(1)), gu.MAX_PROFILE)

    def test_nicht_eingetragen_ist_kein_fehler(self):
        """Eingetragen wird das Modul vom Koordinator (MODULE in handel\\grobexport\\__init__.py); BUDGET und abschnitte sind da."""
        self.assertEqual(set(gu.BUDGET), {"uebersicht"})
        self.assertTrue(callable(gu.abschnitte))


# ---------------------------------------------------------------------------
# Lua: die ganze Uebersicht
# ---------------------------------------------------------------------------

HARNESS = r"""
local ordner, locale, mitAbschnitt = arg[1], arg[2], arg[3] ~= "0"
local breit = tonumber(arg[4])            -- Breite je Zeichen wie im Spiel (etwa 6,5 px); ohne: die Schaetzung von GB.TextBreite
local function Laenge(s)
  s = string.gsub((string.gsub(tostring(s or ""), "|c%x%x%x%x%x%x%x%x", "")), "|r", "")
  s = string.gsub(s, "|T.-|t", "MM")      -- Muenzbild etwa zwei Zeichen
  local _, n = string.gsub(s, "[^\128-\191]", "")
  return n
end
-- Feste Uhr aus dem Test (arg[5]: heute 12:00 Ortszeit): nichts haengt an der echten Uhr, auch nicht um Mitternacht (Welle 5)
local JETZT = tonumber(arg[5]) or os.time()
local texte = {}
local zaehler = { frame = 0 }
-- Kanten nur fuer Rahmen, die an UIParent (1920 x 1080) haengen (das Fenster); sonst nil wie vorher
local UI_W, UI_H = 1920, 1080
local function Kante(f, k)
  if f == UIParent then
    return ({ GetLeft = 0, GetRight = UI_W, GetTop = UI_H, GetBottom = 0 })[k]
  end
  local pt = f._punkt
  if not pt or pt[2] ~= UIParent or not f._w then return nil end
  local function Stelle(punkt, w, h)
    local x, y = w / 2, h / 2
    if string.find(punkt, "LEFT") then x = 0 elseif string.find(punkt, "RIGHT") then x = w end
    if string.find(punkt, "TOP") then y = h elseif string.find(punkt, "BOTTOM") then y = 0 end
    return x, y
  end
  local ax, ay = Stelle(pt[3] or pt[1], UI_W, UI_H)
  local fx, fy = Stelle(pt[1], f._w, f._h)
  local l, u = ax + (pt[4] or 0) - fx, ay + (pt[5] or 0) - fy
  return ({ GetLeft = l, GetRight = l + f._w, GetTop = u + f._h, GetBottom = u })[k]
end
local function Attrappe(art)
  local o = { _shown = art ~= "Frame" and art ~= "Button", _scripts = {}, _alpha = 1 }
  return setmetatable(o, { __index = function(t, k)
    if k == "SetText" then return function(self, s) self._text = s; if s and s ~= "" then table.insert(texte, tostring(s)) end end
    elseif k == "GetText" then return function(self) return self._text end
    elseif k == "GetLeft" or k == "GetRight" or k == "GetTop" or k == "GetBottom" then return function(self) return Kante(self, k) end
    elseif k == "GetUnboundedStringWidth" and breit then return function(self) return breit * Laenge(self._text) end
    elseif k == "Show" then return function(self) self._shown = true; if self._scripts.OnShow then self._scripts.OnShow(self) end end
    elseif k == "Hide" then return function(self) self._shown = false end
    elseif k == "IsShown" then return function(self) return self._shown end
    elseif k == "IsVisible" then return function(self) return true end
    elseif k == "SetScript" then return function(self, n, f) self._scripts[n] = f end
    elseif k == "SetSize" then return function(self, w, h) self._w = w; self._h = h end
    elseif k == "SetWidth" then return function(self, w) self._w = w end
    elseif k == "SetHeight" then return function(self, h) self._h = h end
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
local benannt = {}
CreateFrame = function(art, name) zaehler.frame = zaehler.frame + 1; local o = Attrappe(art or "Frame"); if name then benannt[name] = o end; return o end
UIParent = Attrappe("Frame")
GetLocale = function() return locale end
local tipp = {}
GameTooltip = Attrappe("Frame")
GameTooltip.SetOwner = function() tipp = {} end
GameTooltip.AddLine = function(_, s) table.insert(tipp, s) end
GameTooltip.SetText = function(_, s) table.insert(tipp, s) end
local kampf = false
InCombatLockdown = function() return kampf end
C_Item = { GetItemNameByID = function(i) return "Item " .. i end }
time = function(t) if t then return os.time(t) end return JETZT end
date = function(f, t) return os.date(f, t or JETZT) end
GetTime = function() return JETZT end
GetMoney = function() return 4000000 end
SlashCmdList = {}
UISpecialFrames = {}
print = function() end
-- eine gemerkte Lage aus 0.32 (Fenster 720 breit, nah am rechten Rand): mit 936 ragte GROB aus dem Bild
RobsHandelDB = { grob = { bereich = "uebersicht", punkt = "TOPLEFT", bezug = "TOPLEFT", x = 1180, y = -60 }, nr = 7, zustand = {}, eintraege = {} }

local RH = {}
RH.Bei = function() end
RH.Spaeter = function() end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Fehler = function(was, t) error(tostring(was) .. ": " .. tostring(t)) end
RH.bereit = true
RH.version = "0.38.0"
RH.nrBeimLaden = 7
RH.quittungGilt = true
RH.datenLage = "ok"
-- GELDREGEL (echter Block aus Kern.lua, tests\geld_lua.py)
RH.runde = { art = "farmen", zonen = { { z = "Winterspring", n = 7 }, { z = "Felwood", n = 3 } } }
RH.RundeZone = function(r)
  return "Winterspring", "Felwood", 30
end
local laeuft = true
RH.RundeLaeuft = function(r) return laeuft end

local heute = os.date("*t", JETZT)
local function Tag(n) return os.date("%Y-%m-%d", os.time({ year = heute.year, month = heute.month, day = heute.day + n, hour = 12 })) end
local auftraege = {
  { a = "kaufen", item = 13510, name = "Flask of the Titans", q = 1, menge = 6, grenze = 353533, zweck = "Raid", rang = 1, beleg = "gemessen", frist = Tag(4), grund = "Vorrat fehlt" },
  { a = "kaufen", item = 13468, name = "Black Lotus", q = 2, menge = 2, grenze = 1200000, zweck = "Raid", rang = 3, beleg = "geschätzt", frist = Tag(4) },
  { a = "einstellen", item = 14047, name = "Runecloth", q = 1, menge = 20, grenze = 1250, zweck = "Gewinn", rang = 2, beleg = "gemessen" },
  { a = "einstellen", item = 12359, name = "Thorium Bar", q = 1, menge = 40, grenze = 4000, rang = 6, beleg = "gemessen", bis = JETZT - 10 },
  { a = "haendler", item = 4625, name = "Firebloom", q = 1, menge = 3, rang = 7 },
  { a = "herstellen", item = 13452, name = "Elixir of the Mongoose", q = 1, menge = 5, rang = 9, beleg = "vermutet" },
  { a = "pruefen", item = 8846, name = "Gromsblood", q = 1, menge = 10, grenze = 9000, rang = 20 },
  { a = "kaufen", item = 8838, name = "Sungrass", q = 1, menge = 9, grenze = 2000, rang = 4, beleg = "gemessen" },
  { a = "farmen", item = 13463, name = "Dreamfoil", q = 1, menge = 30, rang = 5 },
  { a = "einstellen", item = 13444, name = "Major Mana Potion", q = 1, menge = 5, grenze = 30000, rang = 8 },
}
local function Uebersicht()
  return { v = 1, vers = { po = 17, g = 14, ko = 23633 }, raid = { r = 11, e = "abend", en = "Heavy Runecloth Bandage" },
           termin = { t = 4, e = { h = "vers", k = "aktion", po = 17, g = 14, d = Tag(4) } },
           prof = { { n = "Raid", d = 69, e = "abend", r = 11, en = "Heavy Runecloth Bandage" }, { n = "Dungeon", d = 25, e = "run", r = 0 },
                    { n = "Farmen", d = 100, e = "stunde", r = 150 } },
           knapp = { f = 3, po = 17, z = { { i = 20452, n = "Smoked Desert Dumplings", q = 1, f = 3, k = 6774 }, { i = 14530, n = "Heavy Runecloth Bandage", q = 1, f = 9, k = 9963 },
                                           { i = 13446, n = "Major Healing Potion", q = 1, f = 2 } } },
           radar = { { i = 6049, n = "Fire Protection Potion", q = 1, p = 301, w = "verkauf", k = 0 }, { i = 13463, n = "Dreamfoil", q = 1, p = -12, w = "einkauf", k = 1 },
                     { i = 20424, n = "Sandworm Meat", q = 1, p = 131, w = "eigenbedarf", k = 1 } },
           toepfe = { ve = 1479473, he = 1353556, hg = 3000000 }, leiste = { ah = 6461013, ahn = 35, hd = 26224, hdn = 13 } }
end
local mitternacht = os.time({ year = heute.year, month = heute.month, day = heute.day, hour = 0 })
local gg, ll = {}, {}
for i = 1, 30 do gg[i] = 1000000 + i * 10000; ll[i] = 7000000 + i * 15000 end
RH.daten = { erzeugt = JETZT - 600, quittung = 7, preisstand = JETZT - 900, auftraege = auftraege,
             kopf = { v = 1, tool = "0.1.0", addon = "0.38.0", preise = JETZT - 1200, gold = 1261852, goldGestern = 1032815, lw = 7458676, lwFrei = 5369601,
                      lwPosten = 136, hg = 2337857, hgGrenze = 3000000, hgVerplant = 662143,
                      tage = { von = mitternacht - 29 * 86400, n = 30, z = { 7, 14, 30 }, g = gg, l = ll } },
             kalWoche = { { t = Tag(0), e = { { h = "wt", k = "fenster", i = 2589, p = -20, w = 6 }, { h = "kal", k = "bestaetigt", n = "Raid MC" } },
                            m = 1 },
                          { t = Tag(1), e = { { h = "wt", k = "fenster", i = 4306, p = -9, w = 4 } } },
                          { t = Tag(4), e = { { h = "vers", k = "aktion", po = 17, g = 14 } } } },
             deineStunde = { wert = 198100, runden = 18 } }
if mitAbschnitt then RH.daten.uebersicht = Uebersicht() end

for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "GrobKopf.lua", "Grob.lua", "GrobKalender.lua", "GrobDuebel.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local function Aus(k, w) io.write(k, "=", (string.gsub(tostring(w), "\n", " / ")), "\n") end

RH.GrobZeige()
texte = {}
RH.GrobZeichne()
local p = RH.Grob.Seite("uebersicht")
do
  local f = benannt["RobsHandelGrob"]
  local pt = f._punkt or {}
  Aus("fenster", tostring(f._w) .. "x" .. tostring(f._h) .. "@" .. tostring(pt[1]) .. ":" .. tostring(RobsHandelDB.grob.punkt) .. ":" ..
      Kante(f, "GetLeft") .. ":" .. Kante(f, "GetRight") .. ":" .. Kante(f, "GetTop") .. ":" .. Kante(f, "GetBottom"))
  local w, h = RH.Grob.Flaeche()
  Aus("flaeche", w .. "x" .. h)
end
Aus("texte", table.concat(texte, " | "))
local k = p.kopf
local function Kachel(x) return tostring(x.titel._text) .. " | " .. tostring(x.wert._text) .. " | " .. tostring(x.klein._text) .. " | " .. tostring(x._shown) end
for i = 1, 7 do Aus("reihe." .. i, Kachel(k.kacheln[i])) end
local function Reihe(name)
  local g = {}
  for i = 1, #k.kacheln do
    local x = k.kacheln[i]
    if x._shown then table.insert(g, i .. ":" .. tostring(x._punkt[4]) .. ":" .. tostring(x._w) .. ":" .. tostring(x._punkt[5])) end
  end
  Aus(name, table.concat(g, " "))
end
Reihe("reihe.geo")
do
  local g = {}
  for i = 1, 6 do table.insert(g, tostring(k.kacheln[i].gekuerzt)) end
  Aus("reihe.gekuerzt", table.concat(g, ":"))
end
Aus("zusatz", tostring(k.zusatz._shown) .. ":" .. tostring(RH.GrobKopf.ZusatzPlatz(k) == k.zusatz))
-- Titelleiste: Duebel Counter links neben dem X
do
  local f = benannt["RobsHandelGrob"]
  local tz = f.titelZusatz
  local pt = tz._punkt or {}
  Aus("titel", tostring(tz._shown) .. ":" .. tostring(tz._w) .. "x" .. tostring(tz._h) .. ":" .. tostring(pt[1]) .. ":" .. tostring(pt[4]) .. ":" ..
      tostring(pt[5]) .. ":" .. tostring(tz.duebel and tz.duebel.zahl._text))
  -- kein Platz neben dem Titel (am AH mit langem Untertitel): der Platz bleibt leer
  local alt = RH.GB.TextBreite
  RH.GB.TextBreite = function(fs) if fs == f.kopf.untertitel then return 900 end return alt(fs) end
  RH.GrobZeichne()
  Aus("titel.eng", tostring(tz._shown))
  RH.GB.TextBreite = alt
  RH.GrobZeichne()
end
-- Karten: Lage (x, y von oben, Breite, Hoehe) in der Seite; die Bezuege werden aufgeloest
local function Rechteck(f)
  if f == p then return 0, 0, 760, p.hoehe end
  local pt = f._punkt
  if not pt then return nil end
  local rx, ry, rw, rh = Rechteck(pt[2])
  if not rx then return nil end
  if pt[3] == "BOTTOMLEFT" then ry = ry - rh end
  assert(pt[1] == "TOPLEFT" and (pt[3] == "TOPLEFT" or pt[3] == "BOTTOMLEFT"), tostring(pt[1]) .. tostring(pt[3]))
  return rx + (pt[4] or 0), ry + (pt[5] or 0), f._w, f._h
end
local function Karten(name)
  local aus = {}
  for _, n in ipairs({ "handelnKopf", "wocheKopf", "versKopf", "radarKopf", "goldKarte", "leisteKarte" }) do
    local f = p[n]
    if f._shown then
      local x, y, w, h = Rechteck(f)
      table.insert(aus, n .. ":" .. x .. ":" .. y .. ":" .. w .. ":" .. h)
    end
  end
  -- Inhalt in den Karten: Tabellen (Lage in der Karte, Breite, Hoehe) und der Graph
  local innen = {}
  for _, x in ipairs({ { "handeln", p.handeln, p.handelnKopf }, { "knapp", p.knapp, p.versKopf }, { "radar", p.radar, p.radarKopf },
                       { "gold", p.gold, p.goldKarte } }) do
    local t, karte = x[2], x[3]
    if karte._shown and t._punkt then
      table.insert(innen, x[1] .. ":" .. t._punkt[4] .. ":" .. t._punkt[5] .. ":" .. tostring(t._w or t.breite) .. ":" .. tostring(t._h) .. ":" ..
                   karte._w .. ":" .. karte._h)
    end
  end
  Aus(name, table.concat(aus, " "))
  Aus(name .. ".innen", table.concat(innen, " "))
end
Karten("karten")
-- Heute handeln
local t = p.handeln
local zeilen = {}
for i = 1, #t.zeilen do
  local z = t.zeilen[i]
  if z._shown then
    z._scripts.OnEnter(z)                                   -- Zustand (und Zweck) stehen in 330 px im Tooltip
    table.insert(zeilen, z.zellen[1].text._text .. "/" .. z.zellen[2].text._text .. "/" .. tostring(z.zellen[4].text._text) .. "/" ..
                 table.concat(tipp, " ~ ") .. "/" .. z._alpha)
  end
end
Aus("handeln", table.concat(zeilen, " # "))
local zz = {}
for i = 1, #t.zeilen do
  local z = t.zeilen[i]
  if z._shown then table.insert(zz, tostring(z.zellen[2].text._text) .. "=" .. tostring(z.zellen[4].text._text) .. "=" .. tostring(z.zellen[6].text._text)) end
end
Aus("handeln.grenze_zustand", table.concat(zz, " # "))
local function Lage(name, tab)
  local s = {}
  for i, sp in ipairs(tab.spalten) do table.insert(s, sp.titel .. ":" .. tostring(sp.w) .. ":" .. tostring(sp.aus) .. ":" .. tostring(sp.kompakt)) end
  Aus(name .. ".spalten", table.concat(s, " # "))
  Aus(name .. ".zueng", tostring(tab.zuEng))
end
Lage("handeln", p.handeln); Lage("knapp", p.knapp); Lage("radar", p.radar)
Aus("handeln.seite", tostring(t.seitenText._text) .. ":" .. tostring(t.fussText._text))
Aus("handeln.kopf", p.handelnKopf.verweis._text)
Aus("handeln.tipp", p.handelnKopf.tipp)
Aus("handeln.blaettern", tostring(t.weiter._shown))
-- Woche
local w = {}
local wt = {}
for i = 1, #p.woche do
  local z = p.woche[i]
  if z._shown then
    table.insert(w, tostring(z.tag._text) .. " | " .. tostring(z.text._text) .. " | " .. tostring(z.plus._text))
    table.insert(wt, z.tipp)
  end
end
Aus("woche", table.concat(w, " # "))
Aus("woche.tipp", table.concat(wt, " # "))
-- Versorgung
local pr = {}
for i = 1, #p.profile do if p.profile[i]._shown then table.insert(pr, p.profile[i].name._text .. ":" .. p.profile[i].balken._w .. ":" .. p.profile[i].tipp) end end
Aus("profile", table.concat(pr, " # "))
local kn = {}
for i = 1, #p.knapp.zeilen do local z = p.knapp.zeilen[i]; if z._shown then table.insert(kn, z.zellen[1].text._text .. "/" .. z.zellen[2].text._text .. "/" .. z.zellen[3].text._text) end end
Aus("knapp", table.concat(kn, " # "))
Aus("vers.tipp", p.versKopf.tipp)
-- Radar
local ra = {}
for i = 1, #p.radar.zeilen do local z = p.radar.zeilen[i]; if z._shown then table.insert(ra, z.zellen[1].text._text .. "/" .. z.zellen[2].text._text) end end
Aus("radar", table.concat(ra, " # "))
Aus("radar.weg", tostring(p.radar.spalten[3].aus))
-- S17: Rechtsklick auf die erste Radarzeile blendet sie aus (Eintrag radar_aus fuers Programm, Merke in RobsHandelDB.grob.radarAus),
-- sofort neu gezeichnet. Erreicht die Quittung der Daten.lua den Eintrag, entscheidet wieder die Daten.lua, und die Merke faellt weg.
if p.radar.zeilen[1]._shown then
  local function Radar()
    local l = {}
    for i = 1, #p.radar.zeilen do local z = p.radar.zeilen[i]; if z._shown then table.insert(l, z.zellen[1].text._text) end end
    return table.concat(l, ",")
  end
  local eintraege = {}
  RH.Eintrag = function(art, t)
    RobsHandelDB.nr = RobsHandelDB.nr + 1
    t.nr, t.art = RobsHandelDB.nr, art
    table.insert(eintraege, t)
    return t
  end
  local z = p.radar.zeilen[1]
  Aus("radar.tipp1", table.concat(z.daten.tipp, " ~ "))
  local klick = {}
  local altKlick = RH.GB.ItemKlick
  RH.GB.ItemKlick = function(i) table.insert(klick, i) end
  z._scripts.OnClick(z, "LeftButton")
  Aus("radar.links", table.concat(klick, ",") .. ":" .. #eintraege)
  RH.GB.ItemKlick = altKlick
  z._scripts.OnClick(z, "RightButton")
  Aus("radar.aus", Radar() .. "|" .. #eintraege .. ":" .. tostring(eintraege[1] and eintraege[1].art) .. ":" .. tostring(eintraege[1] and eintraege[1].item)
      .. "|" .. tostring(RobsHandelDB.grob.radarAus[6049]) .. "|" .. tostring(p.radarKopf._shown))
  RH.GrobZeichne()
  Aus("radar.aus2", Radar())
  -- Zurueckholen im Spiel: unten in der Karte "n ausgeblendet · zurückholen", ein Klick holt das zuletzt Ausgeblendete (radar_ein)
  local knopf = p.radarZurueck
  Aus("radar.knopf", tostring(knopf._shown) .. "|" .. tostring(knopf.text._text) .. "|" .. tostring(knopf.tipp))
  local gedruckt = {}
  local altPrint = print
  print = function(s) table.insert(gedruckt, tostring(s)) end
  knopf._scripts.OnClick(knopf)
  local e = eintraege[#eintraege]
  Aus("radar.zurueck", Radar() .. "|" .. #eintraege .. ":" .. tostring(e.art) .. ":" .. tostring(e.item) .. "|" .. tostring(RobsHandelDB.grob.radarAus[6049])
      .. "|" .. tostring(knopf._shown) .. "|" .. table.concat(gedruckt, " ~ "))
  -- alle drei ausgeblendet: die Karte bleibt (leer), damit "zurückholen" erreichbar ist; ein Klick holt nur das letzte
  for _ = 1, 3 do
    p.radar.zeilen[1]._scripts.OnClick(p.radar.zeilen[1], "RightButton")
  end
  Aus("radar.alle", Radar() .. "|" .. tostring(p.radarKopf._shown) .. "|" .. tostring(p.radar.leer._shown) .. ":" .. tostring(p.radar.leer._text)
      .. "|" .. tostring(knopf.text._text))
  knopf._scripts.OnClick(knopf)
  Aus("radar.eins", Radar() .. "|" .. tostring(knopf.text._text) .. "|" .. #RobsHandelDB.grob.radarAusListe)
  print = altPrint
  RH.daten.quittung = RobsHandelDB.nr
  RH.GrobZeichne()
  Aus("radar.quittiert", Radar() .. "|" .. tostring(RobsHandelDB.grob.radarAus[6049]) .. "|" .. #RobsHandelDB.grob.radarAusListe
      .. "|" .. tostring(knopf._shown))
  RH.daten.quittung = 7
  RH.Eintrag = nil
  RH.GrobZeichne()
end
-- Leiste
local le = {}
for _, n in ipairs(p.leistenFolge) do local b = p.leiste[n]; if b._shown then table.insert(le, n .. "=" .. b.text._text .. "@" .. tostring(b.x)) end end
Aus("leiste", table.concat(le, " # "))
Aus("leiste.mehr", p.leiste.mehr.tipp)
local function Geometrie(name)
  local g = {}
  for _, n in ipairs(p.leistenFolge) do
    local b = p.leiste[n]
    if b._shown then table.insert(g, n .. ":" .. tostring(b.x) .. ":" .. tostring(b.breiteJetzt) .. ":" .. tostring(b.gekuerzt)) end
  end
  Aus(name, table.concat(g, " "))
end
Geometrie("leiste.geo")
Aus("hilfslinien", #p.gold.graph.hilfe)
Aus("graph", tostring(p.gold.graph._punkt[4]) .. ":" .. tostring(p.gold.graph.achse) .. ":" .. tostring(p.gold.graph._w) .. ":" .. tostring(p.gold.graph._h))
Aus("kuerze", RH.GrobKopf.Kuerze("|cff9aa3adMindestbestand bis 7.12. und noch viel mehr|r", 20))
-- Runde vorbei: "Letzte Runde (Zone)"
laeuft = false
RH.GrobZeichne()
Aus("leiste.mehr.vorbei", p.leiste.mehr.tipp)
laeuft = true
-- ohne Entscheidungen: keine Zeilen, die Tabelle oben in der Karte
local function Entscheiden(name)
  local aus = {}
  local sprung = nil
  local altSpringe = RH.Grob.Springe
  RH.Grob.Springe = function(bereich, reiter, ziel) sprung = { bereich, reiter, ziel } end
  for i = 1, #p.entscheiden do
    local b = p.entscheiden[i]
    if b._shown then
      local x, y, w, h = Rechteck(b)
      sprung = nil
      b._scripts.OnClick(b)
      local s = "-"
      if sprung then
        s = sprung[1] .. "/" .. sprung[2] .. "/" .. tostring(sprung[3] and sprung[3].liste) .. "/" .. tostring(sprung[3] and sprung[3].auswahl)
      end
      table.insert(aus, table.concat({ x, y, w, h, tostring(b.text:GetUnboundedStringWidth()), s, b.text._text,
                                       (string.gsub(tostring(b.tipp), "\n", " ~ ")) }, "\t"))
    end
  end
  RH.Grob.Springe = altSpringe
  Aus(name, table.concat(aus, " # "))
  local hx, hy = Rechteck(p.handeln)
  Aus(name .. ".tabelle", hx .. ":" .. hy .. ":" .. tostring(p.handeln._h) .. ":" .. tostring(p.handeln.sichtbar) .. ":" .. tostring(p.handeln.zeilenZahl))
end
Entscheiden("ent0")
-- eine Entscheidung (Vorrat), dann drei (Vorrat, beste Liste, zurueckgestellt): je eine Zeile mit eigenem Ziel
RH.Kauf = { Liste = function() return { { item = 13510, name = "Flask of the Titans", offenJetzt = 2, unterJetzt = 2, teile = { { art = "vorrat", l = 1 } } } } end }
RH.GrobZeichne()
Entscheiden("ent1")
Geometrie("leiste.geo2")
Aus("leiste2", table.concat((function() local l = {} for _, n in ipairs(p.leistenFolge) do if p.leiste[n]._shown then table.insert(l, n .. "=" .. p.leiste[n].text._text) end end return l end)(), " # "))
Aus("leiste2.ah.tipp", p.leiste.ah.tipp)
Aus("leiste2.mehr", p.leiste.mehr.tipp)
RH.Kauf = { Liste = function() return {
  { item = 13510, name = "Flask of the Titans", offenJetzt = 2, unterJetzt = 2, teile = { { art = "vorrat", l = 1 } } },
  { item = 13444, name = "Major Mana Potion", offenJetzt = 5, unterJetzt = 5, kostenJetzt = 25000, teile = { { art = "liste", l = 7, n = "Raid MC" } } },
  { item = 12360, name = "Arcanite Bar", offenJetzt = 1, unterJetzt = 0, bez = false, teile = {} },
} end }
RH.GrobZeichne()
Entscheiden("ent3")
Karten("karten.ent3")
RH.Kauf = nil
RH.GrobZeichne()
-- eine sechste und siebte Kachel (z. B. das Drop-Highlight auf dem Platz von "Handelsgold frei", S20), die siebte mit langer kleiner
-- Zeile: alle in einer Reihe, die lange Zeile voll im Tooltip
local K2 = RH.GrobKopf.Kennzahlen2
RH.GrobKopf.Kennzahlen2 = function()
  local l = K2()
  table.insert(l, { titel = "Extra", wert = "1" })
  table.insert(l, { titel = "Drop", wert = "Black Lotus", klein = "seen 3 times in Winterspring this week near the lake" })
  return l
end
RH.GrobZeichne()
Reihe("reihe7.geo")
Aus("reihe7.tipp", k.kacheln[7].tipp)
Aus("reihe7.gekuerzt", tostring(k.kacheln[7].gekuerzt) .. ":" .. tostring(k.kacheln[1].gekuerzt))
Karten("karten3")
-- acht passen nicht mehr (schmaler als K.KACHEL_MIN): es bleiben sieben
RH.GrobKopf.Kennzahlen2 = function()
  local l = K2()
  table.insert(l, { titel = "Drop", wert = "1" })
  table.insert(l, { titel = "Mehr", wert = "2" })
  table.insert(l, { titel = "Noch", wert = "3" })
  return l
end
RH.GrobZeichne()
Reihe("reihe8.geo")
Aus("kachel_min", RH.GrobKopf.KACHEL_MIN .. ":" .. RH.GrobKopf.KachelnMoeglich(760) .. ":" .. RH.GrobKopf.KachelnMoeglich(760 - 64))
RH.GrobKopf.Kennzahlen2 = K2
RH.GrobZeichne()
-- nichts Neues beim Zeichnen
local f0 = zaehler.frame
for _ = 1, 3 do RH.GrobZeichne() end
Aus("neu", zaehler.frame - f0)
-- Kampf: kein Zeichnen
kampf = true
texte = {}
RH.GrobZeichne()
Aus("kampf", #texte)
kampf = false
"""


# Die Uhr des Lua-Laufs: heute 12:00 Ortszeit, einmal je Prozess. Vorher lief er mit der echten Uhr und tag() rechnete mit
# date.today(): Lief setUpClass vor und ein Test nach Mitternacht (oder lag "erzeugt = JETZT - 600" vor 0 Uhr), wurde er rot.
LUA_HEUTE = datetime.date.today()
LUA_JETZT = int(datetime.datetime(LUA_HEUTE.year, LUA_HEUTE.month, LUA_HEUTE.day, 12, 0).timestamp())


def lauf(locale="enUS", mit_abschnitt=True, breit=None):
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "ueb.lua"
        skript.write_text(HARNESS.replace("-- GELDREGEL", GELD_LUA), encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale, "1" if mit_abschnitt else "0", str(breit or ""), str(LUA_JETZT)],
                           capture_output=True, text=True,
                           timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return buchstaben(dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z))


def ohne_farbe(s):
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", s)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = lauf()
        cls.de = lauf("deDE")
        cls.ohne = lauf(mit_abschnitt=False)
        # wie im Spiel: etwa 6,5 px je Zeichen (Robs Bildschirmfoto), breiter als die Schaetzung von GB.TextBreite
        cls.en_breit = lauf(breit=6.5)
        cls.de_breit = lauf("deDE", breit=6.5)

    def alle(self):
        return (("en", self.en), ("de", self.de), ("en_breit", self.en_breit), ("de_breit", self.de_breit))

    def test_kacheln_in_einer_reihe(self):
        """Alle fuenf Kacheln in EINER Reihe, gleich breit ueber die volle Breite (760 - 4 * 8) / 5. "Handelsgold frei" ist seit S20 weg,
        auch wenn kopf.hg im Paket steht."""
        a = self.en
        self.assertEqual(ohne_farbe(a["reihe.1"]).split(" | ")[0], "Gold, all characters")
        self.assertEqual(ohne_farbe(a["reihe.2"]).split(" | ")[0], "Stock value")
        self.assertEqual(ohne_farbe(a["reihe.3"]), "Items covered | 14 of 17 | rest 2g 36s | true")
        self.assertEqual(ohne_farbe(a["reihe.4"]), "Raid | lasts 1,1 evenings | tight: Heavy Runecloth Bandage | true")
        self.assertEqual(ohne_farbe(a["reihe.5"]), "Next date | in 4 days | Minimum stock by %s | true" % self.tag(4))
        self.assertTrue(a["reihe.6"].endswith("| false"))
        self.assertTrue(a["reihe.7"].endswith("| false"))
        self.assertNotIn("Trading gold", a["texte"] + a["reihe.2"])
        self.assertEqual(a["zusatz"], "false:true")                                    # der Platz im Kopf bleibt leer
        d = self.de
        self.assertEqual(ohne_farbe(d["reihe.3"]), "Posten gedeckt | 14 von 17 | Rest 2g 36s | true")
        self.assertEqual(ohne_farbe(d["reihe.4"]), "Raid | reicht für 1,1 Abende | knapp: Heavy Runecloth Bandage | true")
        self.assertTrue(ohne_farbe(d["reihe.5"]).startswith("Nächster Termin | in 4 Tagen | Mindestbestand bis "))
        for name, a in self.alle():
            for schluessel, n in (("reihe.geo", 5), ("reihe7.geo", 7), ("reihe8.geo", 7)):
                geo = [tuple(float(v) for v in t.split(":")) for t in a[schluessel].split()]
                self.assertEqual(len(geo), n, (name, schluessel))
                w = (760 - (n - 1) * 8) // n
                for i, (_, x, breite, y) in enumerate(geo):
                    self.assertEqual((x, breite, y), (i * (w + 8), w, -4), (name, schluessel, i))   # gleich breit, eine Zeile
                self.assertLessEqual(geo[-1][1] + geo[-1][2], 760)
                self.assertGreaterEqual(w, 96)

    def test_siebte_kachel_und_grenze(self):
        """Eine siebte Kachel passt (101 px); ab der achten waere eine Kachel schmaler als K.KACHEL_MIN (96): sie faellt weg.
        Mit einem Zusatz rechts (56 + 8) passen sechs."""
        for name, a in self.alle():
            self.assertEqual(a["kachel_min"], "96:7:6", name)
            self.assertEqual(a["reihe7.gekuerzt"].split(":")[0], "true", name)         # die lange kleine Zeile ...
            self.assertIn("seen 3 times in Winterspring this week near the lake", a["reihe7.tipp"])   # ... steht voll im Tooltip
        self.assertTrue(ohne_farbe(self.en["reihe7.tipp"]).startswith("Drop / Black Lotus / seen 3 times"))

    def test_duebel_in_der_titelleiste(self):
        """Der Duebel Counter steht in der Titelleiste links neben dem X (56 x 20, klein: Symbol und Zahl), in jedem Bereich; ohne
        Platz neben dem Titel (am AH) bleibt er weg."""
        for name, a in self.alle():
            self.assertEqual(a["titel"], "true:56x20:TOPRIGHT:-32:-8:0", name)
            self.assertEqual(a["titel.eng"], "false", name)

    @staticmethod
    def tag(n):
        d = LUA_HEUTE + datetime.timedelta(days=n)
        return "%d.%d." % (d.day, d.month)

    def test_heute_handeln(self):
        a = self.en
        zeilen = [ohne_farbe(z).split("/") for z in a["handeln"].split(" # ")]
        # dieselbe Auswahl wie karten._auswahl (Gruppen nach ihrer besten Zeile, reihum, hoechstens 8, gezeigt Gruppe fuer Gruppe);
        # die veraltete Zeile (Thorium Bar) steht leise am Ende. Im groesseren Fenster passen alle acht ohne Blaettern.
        roh = [("kaufen", 1, 13510), ("kaufen", 3, 13468), ("einstellen", 2, 14047), ("einstellen", 6, 12359), ("haendler", 7, 4625),
               ("herstellen", 9, 13452), ("pruefen", 20, 8846), ("kaufen", 4, 8838), ("farmen", 5, 13463), ("einstellen", 8, 13444)]
        auswahl, gezeigt = karten._auswahl([dict(aktion=a, rang=r, item=i) for a, r, i in roh])
        erwartet = [r["item"] for _, teil in auswahl for r in teil]
        erwartet = [i for i in erwartet if i != 12359] + [12359]
        self.assertEqual(gezeigt, 8)
        self.assertEqual([z[1] for z in zeilen], ["Item %d" % i for i in erwartet])
        self.assertEqual(zeilen[-1][-1], "0.55")                                        # veraltet: leise und am Ende
        self.assertEqual(a["handeln.blaettern"], "false")
        self.assertEqual(zeilen[0][0], "Buy")
        self.assertEqual(zeilen[0][2], "≤ 35g 35s 33c")
        self.assertEqual([z[2] for z in zeilen if z[1] == "Item 14047"], ["≥ 12s 50c"])
        self.assertIn("State: measured", zeilen[0][3])                                  # Zustand: Symbol, das Wort im Tooltip
        self.assertIn("Purpose: Raid", zeilen[0][3])
        self.assertIn("Gold: supplies 148g · trading 135g of 300g", ohne_farbe(a["handeln.seite"]))
        self.assertEqual(a["handeln.kopf"], "All 10 actions ›")
        self.assertIn("Market data", a["handeln.tipp"])
        self.assertIn("Supply due %s" % self.tag(4), a["handeln.tipp"])
        self.assertIn("Gold for it: supplies 147g 95s planned · trading 135g 36s of 300g 00s", a["handeln.tipp"])

    @staticmethod
    def spalten(text):
        return dict((x.split(":")[0], x.split(":")[1:]) for x in text.split(" # "))

    def test_grenze_leer_und_zustand(self):
        """Zeilen ohne Grenze (Farmen, Haendler, Herstellen) lassen die Zelle leer statt "-"; "geschätzt" ist der Normalfall einer
        Vorhersage und hat in der kompakten Spalte kein Zeichen (frueher ein gelbes "…")."""
        for name, a in self.alle():
            z = dict((ohne_farbe(x).split("=")[0], ohne_farbe(x).split("=")[1:]) for x in a["handeln.grenze_zustand"].split(" # "))
            for item in ("Item 13463", "Item 4625", "Item 13452"):
                self.assertEqual(z[item][0], "", (name, item))
            self.assertEqual(z["Item 13468"][1], "", name)                               # geschätzt: leer
            self.assertNotIn("…", a["handeln.grenze_zustand"])
        bs = text("GrobBausteine.lua")
        self.assertIn("geschaetzt = false", bs)

    def test_spalten_passen(self):
        # Itemspalte breit genug fuer volle Namen; Aktion fuer "Zum Händler"; Grenze fuer "≤ 1.234g 56s 78c"; Zustand als Symbol;
        # "Zweck" nur mit Platz (sonst im Tooltip); Spaltenkoepfe ausgeschrieben
        for name, a in self.alle():
            for tab in ("handeln", "knapp", "radar"):
                self.assertEqual(a[tab + ".zueng"], "nil", (name, tab))
            sp = self.spalten(a["handeln.spalten"])
            self.assertGreaterEqual(int(sp[next(iter(sp))][0]), 72)
            item = [k for k in sp if k in ("Item",)][0]
            self.assertGreaterEqual(float(sp[item][0]), 160, name)
            self.assertEqual(list(sp.values())[-1][2], "true", name)                   # Zustand kompakt (Symbol)
            for titel in sp:
                self.assertGreater(len(titel), 2, titel)                                # ausgeschrieben, nicht "Mg."
            knapp = self.spalten(a["knapp.spalten"])
            self.assertGreaterEqual(float(knapp["Item"][0]), 150, name)
            radar = self.spalten(a["radar.spalten"])
            self.assertGreaterEqual(float(radar["Item"][0]), 150, name)
        sp = self.spalten(self.de["handeln.spalten"])
        self.assertGreaterEqual(int(sp["Grenze"][0]), 98)
        self.assertEqual(sp["Zweck"][1], "true")                                        # kein Platz: im Tooltip

    @staticmethod
    def rechtecke(text):
        aus = {}
        for teil in text.split():
            n, x, y, w, h = teil.split(":")
            aus[n] = (float(x), float(y), float(w), float(h))
        return aus

    def test_karten_liegen_in_der_seite_und_ueberlappen_nicht(self):
        """760 x 528 (Seite 760 x 500 und die Reiterzeile, die die Uebersicht nicht hat). Zwischen den Karten wenigstens 8 px."""
        for name, a in self.alle():
            for schluessel in ("karten", "karten3"):
                r = self.rechtecke(a[schluessel])
                self.assertEqual(set(r), {"handelnKopf", "wocheKopf", "versKopf", "radarKopf", "goldKarte", "leisteKarte"}, name)
                for n, (x, y, w, h) in r.items():
                    self.assertGreaterEqual(x, 0, n)
                    self.assertLessEqual(x + w, 760, n)
                    self.assertLessEqual(y, -68, n)                                     # unter dem Kopf (eine Kachelreihe)
                    self.assertGreaterEqual(y - h, -528, n)
                namen = sorted(r)
                for i, n1 in enumerate(namen):
                    for n2 in namen[i + 1:]:
                        x1, y1, w1, h1 = r[n1]
                        x2, y2, w2, h2 = r[n2]
                        getrennt = (x1 + w1 + 8 <= x2 or x2 + w2 + 8 <= x1 or y1 - h1 - 8 >= y2 or y2 - h2 - 8 >= y1)
                        self.assertTrue(getrennt, (name, n1, n2))
                # die Leiste ist die letzte Zeile, ueber die ganze Breite und unten buendig
                x, y, w, h = r["leisteKarte"]
                self.assertEqual((x, w, y - h), (0, 760, -528))
                # links und rechts enden die Spalten gleich hoch (ueber der Leiste)
                self.assertEqual(r["wocheKopf"][1] - r["wocheKopf"][3], r["goldKarte"][1] - r["goldKarte"][3])

    def test_inhalt_bleibt_in_der_karte(self):
        for name, a in self.alle():
            innen = {}
            for teil in a["karten.innen"].split():
                n, x, y, w, h, kw, kh = (teil.split(":")[0],) + tuple(float(v) for v in teil.split(":")[1:])
                innen[n] = (x, y, w, h, kw, kh)
            self.assertEqual(set(innen), {"handeln", "knapp", "radar", "gold"}, name)
            for n, (x, y, w, h, kw, kh) in innen.items():
                self.assertGreaterEqual(x, 6, (name, n))
                self.assertLessEqual(x + w, kw - 6, (name, n))                          # Innenabstand rechts
                self.assertLessEqual(-y + h, kh - 6, (name, n))                         # Fuss und Blaettern unten in der Karte

    @staticmethod
    def geometrie(text):
        aus = []
        for teil in text.split():
            name, x, w, kurz = teil.split(":")
            aus.append((name, float(x), float(w), kurz))
        return aus

    def test_leiste_ueberlappt_nicht(self):
        """Eigene Fusszeile mit Rand (8 px), gleicher Abstand (16 px) zwischen den Eintraegen, "Mehr" rechts, nichts ueber dem Rand."""
        for name, a in self.alle():
            for schluessel in ("leiste.geo", "leiste.geo2"):
                geo = self.geometrie(a[schluessel])
                self.assertEqual(geo[0][1], 8, (name, schluessel))
                self.assertEqual(geo[-1][0], "mehr")
                self.assertEqual(geo[-1][1] + geo[-1][2], 760 - 8, (name, schluessel))
                for (n1, x1, w1, _), (n2, x2, _w, _k) in zip(geo, geo[1:]):
                    if n2 != "mehr":
                        self.assertEqual(x1 + w1 + 16, x2, (name, schluessel, n1, n2))
                    else:
                        self.assertLessEqual(x1 + w1 + 16, x2, (name, schluessel, n1, n2))
        # wie im Spiel (6,5 px): alles voll, auch mit Entscheidungen (die stehen nicht in der Leiste, sondern in "Heute handeln")
        for a in (self.en_breit, self.de_breit):
            for schluessel in ("leiste.geo", "leiste.geo2"):
                self.assertEqual([g[3] for g in self.geometrie(a[schluessel])], ["nil"] * 4, schluessel)
                self.assertEqual([g[0] for g in self.geometrie(a[schluessel])], ["ah", "haendler", "stunde", "mehr"], schluessel)
        e = self.en_breit
        self.assertNotIn("entscheiden", e["leiste2"])
        self.assertNotIn("Decide now", ohne_farbe(e["leiste2"]))
        self.assertIn("ah=For the AH in storage 646g · 35 items #", ohne_farbe(e["leiste2"]))

    @staticmethod
    def entscheidungen(text):
        aus = []
        for teil in [t for t in text.split(" # ") if t]:
            x, y, w, h, breite, sprung, text, tipp = teil.split("\t")
            aus.append({"x": float(x), "y": float(y), "w": float(w), "h": float(h), "breite": breite, "sprung": sprung,
                        "text": ohne_farbe(text), "tipp": tipp})
        return aus

    def test_jetzt_entscheiden_zeilen(self):
        """Jede Entscheidung (bis 3) eine eigene Zeile oben in "Heute handeln", Klick springt zu ihrem eigenen Ziel; die Tabelle
        rueckt darunter (weniger Zeilen je Seite), nichts ueberlappt, alles in der Karte (DE und EN, auch mit 6,5 px je Zeichen)."""
        for name, a in self.alle():
            self.assertEqual(a["ent0"], "", name)
            x0, y0, h0, sichtbar0, gebaut = (float(v) for v in a["ent0.tabelle"].split(":"))
            self.assertEqual(sichtbar0, gebaut, name)                                   # ohne Entscheidung alle Zeilen
            karte = dict((t.split(":")[0], tuple(float(v) for v in t.split(":")[1:])) for t in a["karten"].split())["handelnKopf"]
            kx, ky, kw, kh = karte
            for schluessel, zahl in (("ent1", 1), ("ent3", 3)):
                zeilen = self.entscheidungen(a[schluessel])
                self.assertEqual(len(zeilen), zahl, (name, schluessel))
                tx, ty, th, sichtbar, _ = (float(v) for v in a[schluessel + ".tabelle"].split(":"))
                self.assertLess(sichtbar, sichtbar0, (name, schluessel))                # weniger Zeilen je Seite, Blaettern unten
                self.assertEqual(tx, x0, (name, schluessel))
                unten = None
                for i, z in enumerate(zeilen):
                    self.assertGreaterEqual(z["x"], kx + 6, (name, schluessel, i))
                    self.assertLessEqual(z["x"] + z["w"], kx + kw - 6, (name, schluessel, i))
                    self.assertLessEqual(z["y"], y0, (name, schluessel, i))              # unter dem Kartentitel
                    if unten is not None:
                        self.assertLessEqual(z["y"], unten, (name, schluessel, i))       # Zeilen ueberlappen sich nicht
                    unten = z["y"] - z["h"]
                    if z["breite"] != "nil":
                        self.assertLessEqual(float(z["breite"]), z["w"], (name, schluessel, i))   # passt ohne Kuerzen
                self.assertLessEqual(ty, unten, (name, schluessel))                      # Tabelle darunter
                self.assertGreaterEqual(ty - th, ky - kh + 6, (name, schluessel))        # und unten noch in der Karte
            # jede Zeile springt zu ihrem eigenen Ziel
            ziele = [z["sprung"] for z in self.entscheidungen(a["ent3"])]
            self.assertEqual(ziele, ["am_ah/kaufen/1/13510", "am_ah/kaufen/7/nil", "am_ah/kaufen/nil/nil"], name)
            self.assertEqual(self.entscheidungen(a["ent1"])[0]["sprung"], "am_ah/kaufen/1/13510", name)
            innen = dict((t.split(":")[0], tuple(float(v) for v in t.split(":")[1:])) for t in a["karten.ent3.innen"].split())
            x, y, w, h, kw2, kh2 = innen["handeln"]
            self.assertLessEqual(-y + h, kh2 - 6, name)
        e = [z["text"] for z in self.entscheidungen(self.en["ent3"])]
        self.assertEqual(e[1], "Raid MC: 1 of 1 under your limit · 2g 50s ›")
        self.assertTrue(e[2].startswith("1 deferred"))
        self.assertIn("Click: At the AH › Buy", self.entscheidungen(self.en["ent3"])[0]["tipp"])
        d = [z["text"] for z in self.entscheidungen(self.de["ent3"])]
        self.assertEqual(d[1], "Raid MC: 1 von 1 unter deinem Limit · 2g 50s ›")
        self.assertIn("Klick: Am AH › Kaufen", self.entscheidungen(self.de["ent3"])[0]["tipp"])

    def test_graph_und_kuerzen(self):
        for name, a in self.alle():
            self.assertEqual(a["hilfslinien"], "3", name)                               # genug Zeichenflaeche: drei Hilfslinien
            x, achse, w, h = (float(v) for v in a["graph"].split(":"))
            self.assertEqual(x, achse)                                                  # die Zahlen stehen links neben der Flaeche
            self.assertGreaterEqual(achse, 36)
            self.assertGreaterEqual(h, 40)
        k = self.en["kuerze"]
        self.assertEqual(ohne_farbe(k), "Mindestbestand bis …")                          # Farbcodes zaehlen nicht mit
        self.assertTrue(k.startswith("|cff9aa3ad") and k.endswith("|r"))

    def test_woche(self):
        """Je Tag eine ruhige Zeile: Datum, der wichtigste Eintrag, rechts "+n"; alles im Tooltip."""
        w = [ohne_farbe(x).split(" | ") for x in self.en["woche"].split(" # ")]
        self.assertEqual(len(w), 3)                                                     # drei Tage mit Eintraegen
        self.assertEqual(w[0][1:], ["Raid MC", "+2"])                                   # Feststehendes zuerst; ein Fenster und 1 weitere
        self.assertTrue(w[0][0].endswith(self.tag(0)))
        self.assertIn("guessed", w[1][1])
        self.assertEqual(w[1][2], "")
        self.assertEqual(w[2][1], "Minimum stock by %s" % self.tag(4))
        tipp = ohne_farbe(self.en["woche.tipp"]).split(" # ")
        self.assertIn("Raid MC", tipp[0])
        self.assertIn("20 % cheaper", tipp[0])                                          # der zweite Eintrag des Tages
        self.assertIn("+1 more", tipp[0])
        d = [ohne_farbe(x).split(" | ") for x in self.de["woche"].split(" # ")]
        self.assertEqual(d[0][1:], ["Raid MC", "+2"])
        self.assertIn("+1 weitere", ohne_farbe(self.de["woche.tipp"]))

    def test_versorgung_und_radar(self):
        a = self.en
        self.assertEqual([x.split(":")[0] for x in a["profile"].split(" # ")], ["Raid", "Dungeon", "Farmen"])   # volle Namen
        self.assertIn("Target covered: 69 %", a["profile"])
        self.assertIn("lasts 15 hours", a["profile"])
        knapp = [ohne_farbe(x) for x in a["knapp"].split(" # ")]
        self.assertEqual(knapp[0], "Item 20452/3/67s 74c")
        self.assertEqual(knapp[2], "Item 13446/2/-")
        self.assertEqual(a["vers.tipp"], "Below minimum: 3 of 17 items")
        radar = a["radar"].split(" # ")
        self.assertIn("|cff5cc46b+301 %|r", radar[0])                                  # Verkauf steigt: guenstig
        self.assertIn("|cff5cc46b-12 %|r", radar[1])                                  # Einkauf wird billiger: guenstig (gruen)
        self.assertEqual(a["radar.weg"], "true")                                        # "betrifft dich als" steht im Tooltip

    def test_radar_rechtsklick_blendet_aus(self):
        """S17 im Spiel: Klick wie bisher (AH-Suche oder Marktprofil), Rechtsklick blendet aus (Eintrag radar_aus fuers Programm,
        sofort weg); sobald die Quittung den Eintrag kennt, entscheidet die Daten.lua (hier steht das Item noch drin)."""
        a, d = self.en, self.de
        self.assertEqual(a["radar.tipp1"], "Click: search AH (AH open) or market profile ~ Right-click: hide from the market radar. The data stays; "
                                           "bring it back at the bottom of this card.")
        self.assertIn("Rechtsklick: aus dem Markt-Radar ausblenden", d["radar.tipp1"])
        for sprache in (a, d):
            self.assertNotIn("Ausgeblendet", sprache["radar.tipp1"])
        self.assertEqual(a["radar.links"], "6049:0")
        self.assertEqual(ohne_farbe(a["radar.aus"]), "Item 13463,Item 20424|1:radar_aus:6049|8|true")
        self.assertEqual(ohne_farbe(a["radar.aus2"]), "Item 13463,Item 20424")
        self.assertEqual(ohne_farbe(a["radar.quittiert"]), "Item 6049,Item 13463,Item 20424|nil|0|false")

    def test_radar_im_spiel_zurueckholen(self):
        """Fehlklick-Schutz: unten in der Karte "n ausgeblendet · zurückholen"; ein Klick holt das zuletzt Ausgeblendete zurueck
        (Eintrag radar_ein fuers Programm), die Karte bleibt auch dann, wenn alles ausgeblendet ist."""
        a, d = self.en, self.de
        self.assertEqual(ohne_farbe(a["radar.knopf"]).split("|")[:2], ["true", "1 hidden · bring back"])
        self.assertIn("One click brings back the item you hid last", a["radar.knopf"])
        self.assertEqual(ohne_farbe(d["radar.knopf"]).split("|")[:2], ["true", "1 ausgeblendet · zurückholen"])
        self.assertEqual(ohne_farbe(a["radar.zurueck"]),
                         "Item 6049,Item 13463,Item 20424|2:radar_ein:6049|nil|false|GROB: Item 6049 is back in the market radar.")
        self.assertIn("steht wieder im Markt-Radar", d["radar.zurueck"])
        self.assertEqual(ohne_farbe(a["radar.alle"]), "|true|true:Everything here is hidden.|3 hidden · bring back")
        self.assertEqual(ohne_farbe(a["radar.eins"]), "Item 20424|2 hidden · bring back|2")

    def test_leiste(self):
        a = self.en
        leiste = ohne_farbe(a["leiste"])
        self.assertIn("ah=For the AH in storage 646g · 35 items@8", leiste)
        self.assertIn("haendler=For the vendor 2g 62s · 13 items", leiste)
        self.assertIn("stunde=Your hour 19g 81s", leiste)
        self.assertIn("mehr=More ›", leiste)
        self.assertIn("Current run: Winterspring (also Felwood 30 %)", a["leiste.mehr"])
        self.assertIn("Last run (zone): Winterspring (also Felwood 30 %)", a["leiste.mehr.vorbei"])  # RH.RundeLaeuft: vorbei
        self.assertNotIn("Current run", a["leiste.mehr.vorbei"])

    def test_fenster_und_flaeche(self):
        """Ausserhalb des AH: Fenster 936 x 600, Seitenflaeche 760 x 500 (RH.Grob.Flaeche). Eine alte Lage, mit der das groessere
        Fenster aus dem Bild ragte, wird vergessen: GROB steht in der Mitte und ganz im Bild (UIParent 1920 x 1080)."""
        for name, a in self.alle():
            groesse, rest = a["fenster"].split("@")
            self.assertEqual(groesse, "936x600", name)
            punkt, gemerkt, l, r, o, u = rest.split(":")
            self.assertEqual((punkt, gemerkt), ("CENTER", "nil"), name)
            self.assertTrue(0 <= float(l) and float(r) <= 1920 and float(o) <= 1080 and float(u) >= 0, a["fenster"])
            self.assertEqual(a["flaeche"], "760x500", name)

    def test_zeichnen_baut_nichts_und_kampf(self):
        for name, a in self.alle():
            self.assertEqual(a["neu"], "0", name)
            self.assertEqual(a["kampf"], "0", name)

    def test_ohne_abschnitt(self):
        o = self.ohne
        for i in (3, 4, 5, 6):
            self.assertTrue(o["reihe.%d" % i].endswith("| false"), o["reihe.%d" % i])
        self.assertEqual(o["profile"], "")
        self.assertEqual(o["radar"], "")
        self.assertNotIn("Gold:", ohne_farbe(o["handeln.seite"]))
        self.assertNotIn("ah=", o["leiste"])
        self.assertIn("stunde=", o["leiste"])
        r = self.rechtecke(o["karten"])
        self.assertNotIn("versKopf", r)                                                 # ohne Daten: keine leeren Karten
        self.assertNotIn("radarKopf", r)

    def test_deutsch(self):
        d = self.de
        self.assertEqual(d["handeln.kopf"], "Alle 10 Aktionen ›")
        self.assertIn("Kaufen", d["handeln"])
        self.assertIn("Zustand: gemessen", ohne_farbe(d["handeln"]))
        self.assertIn("Fürs AH im Lager 646g · 35 Posten", ohne_farbe(d["leiste"]))
        self.assertIn("Laufende Runde: Winterspring (dazu Felwood 30 %)", d["leiste.mehr"])


if __name__ == "__main__":
    unittest.main()
