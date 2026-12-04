"""Datenstand im Spiel (VT7f im Addon): Status, Tooltip der Leiste, Kennzeichen an Empfehlungszeilen, eigene Erfassung.

Ohne Lua-Interpreter: Strukturpruefungen am Quelltext. Die neuen Stellen sind gegen fehlende Felder abgesichert (altes Paket ohne
datenstand, alter Kern ohne RH.datenLage), die Texte der drei Zustaende stimmen mit auswertung\\datenstand.py ueberein, die
Bloecke gehen auf, die Syntax stimmt (Parser aus test_addon_listen), und die Lesefunktionen in Bestand.lua und Berufe.lua
schreiben nichts."""

import re
import unittest
from pathlib import Path

from handel.auswertung import datenstand
from handel.sammler import eigen_bestand
from tests.test_addon import ohne_text
from tests.test_addon_listen import funktion, pruefe

QUELLE = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel"
# Fenster.lua entfiel mit Paket 5; die Kennzeichen an Empfehlungszeilen zeigt GROB > Handeln (GrobHandeln.lua).
DATEIEN = ("GrobHandeln.lua", "Leiste.lua", "Tooltip.lua", "Bestand.lua", "Berufe.lua")


def roh(name):
    return (QUELLE / name).read_text(encoding="utf8")


class Aufbau(unittest.TestCase):
    def test_bloecke_und_klammern_gehen_auf(self):
        for name in DATEIEN:
            kern = ohne_text(roh(name))
            woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
            zahl = {w: woerter.count(w) for w in set(woerter)}
            with self.subTest(name):
                self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0))
                self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0))
                self.assertEqual(zahl.get("do", 0), zahl.get("for", 0) + zahl.get("while", 0))
                for auf, zu in ("()", "{}", "[]"):
                    self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
                self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")

    def test_syntax_und_kein_name_vor_seiner_deklaration(self):
        for name in DATEIEN:
            p = pruefe(roh(name))
            with self.subTest(name):
                self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})

    def test_kein_takt_kein_timer_kein_g_index(self):
        for name in DATEIEN:
            with self.subTest(name):
                self.assertNotRegex(ohne_text(roh(name)), r"_G\s*\[|C_Timer|NewTicker")
                self.assertEqual(len(re.findall(r'SetScript\(\s*"OnUpdate"', roh(name))), 0)   # OnUpdate nur noch in Kern.lua


class Status(unittest.TestCase):
    def setUp(self):
        self.leiste = roh("Leiste.lua")

    def test_drei_zustaende_wie_auf_der_seite(self):
        """Die Woerter der drei Zustaende sind dieselben wie in auswertung\\datenstand.py (TEXT)."""
        zeile = re.search(r"local DS_TEXT = \{([^}]*)\}", self.leiste).group(1)
        lua = dict(re.findall(r'(\w+) = "([^"]+)"', zeile))
        self.assertEqual(lua, datenstand.TEXT)
        self.assertEqual(set(re.findall(r"(\w+) =", re.search(r"local DS_FARBE = \{([^}]*)\}", self.leiste).group(1))), set(datenstand.TEXT))
        handeln = roh("GrobHandeln.lua")                                            # seit Paket 5 (Fenster.lua entfiel)
        stand = re.search(r"local DATENSTAND = \{([^}]*)\}", handeln).group(1)
        self.assertEqual(set(re.findall(r"(\w+) = true", stand)),
                         {k for k in datenstand.TEXT if k != datenstand.VOLL})                  # voll bekommt kein Kennzeichen

    def test_lage_des_pakets(self):
        lage = funktion(self.leiste, "local function DatenLageText()")
        self.assertIn('if type(lage) ~= "string" or lage == "" or lage == "ok" then', lage)       # alter Kern: nil, kein Fehler
        self.assertIn('type(RH.datenLageText) == "string"', lage)
        texte = funktion(self.leiste, "local LAGE_TEXT = {")
        for z in ("zu_alt", "zu_neu", "fehlt"):
            self.assertRegex(texte, r"\b%s = \"" % z)
        status = funktion(self.leiste, "function RH.StatusZeilen()")
        # deutlich oben: gleich nach der Versionszeile, rot
        self.assertLess(status.index('"GROB " .. tostring(RH.version)'), status.index("local lage = DatenLageText()"))
        self.assertLess(status.index("local lage = DatenLageText()"), status.index("Letzter Export des Programms"))
        self.assertIn("table.insert(z, Farbig(ROT, lage))", status)

    def test_block_datenstand_gegen_fehlende_felder(self):
        ds = funktion(self.leiste, "local function Datenstand()")
        self.assertIn("local d = RH.daten and RH.daten.datenstand", ds)
        self.assertIn('if type(d) ~= "table" then', ds)
        self.assertIn('if type(d.bereiche) == "table" then', ds)
        self.assertIn('if type(b) == "table" and type(b.n) == "string" and DS_TEXT[b.z] then', ds)    # unbekannter Zustand: weg
        self.assertIn("math.min(#d.bereiche, DS_HOECHSTENS)", ds)
        block = funktion(self.leiste, "local function DatenstandZeilen()")
        self.assertIn("if not d then\n    return z", block)                                          # altes Paket: keine Zeile
        self.assertIn('if bereiche[i].z ~= "voll" then', block)                                       # nur, was nicht voll ist
        voll = block[block.index("if #nichtVoll == 0 then"):block.index("return z\n  end", block.index("if #nichtVoll == 0 then"))]
        self.assertEqual(voll.count("table.insert(z,"), 1)                                           # alles voll: eine Zeile
        self.assertIn("local tipp = Text(d.tipp)", block)
        self.assertIn("if Text(b.g) then", block)
        # Im Status: der Block und die eigene Erfassung, jeder hinter pcall
        status = funktion(self.leiste, "function RH.StatusZeilen()")
        self.assertIn("for _, teil in ipairs({ DatenstandZeilen, ErfassungZeilen }) do", status)
        self.assertIn("local ok, zeilen = pcall(teil)", status)

    def test_tooltip_hoechstens_eine_zeile(self):
        kurz = funktion(self.leiste, "local function DatenstandKurz()")
        self.assertIn("local lage = DatenLageText()", kurz)
        self.assertIn("if not d then\n    return nil", kurz)
        self.assertIn("if ein + noch == 0 then\n    return nil", kurz)                               # alles voll: keine Zeile
        self.assertNotIn("AddLine", kurz)
        tooltip = self.leiste[self.leiste.index("local function Tooltip(tt)"):self.leiste.index("local function Klick(rahmen, taste)")]
        teil = tooltip[tooltip.index("pcall(DatenstandKurz)"):tooltip.index("if (not alter or alter > ALT_AB)")]
        self.assertEqual(teil.count("AddLine"), 1)
        self.assertIn("if okDs and dsText then", teil)
        self.assertIn("and not (okDs and dsLage) then", tooltip)                                   # "Daten veraltet" nicht doppelt

    def test_eigene_erfassung(self):
        erf = funktion(self.leiste, "local function ErfassungZeilen()")
        self.assertIn("if not (RH.BestandGesehen or RH.BerufeGesehen) then", erf)               # Dateien nicht geladen: nichts
        self.assertIn("if RH.BestandGesehen then", erf)
        self.assertIn("if RH.BerufeGesehen then", erf)
        teile = re.findall(r'\{ "(\w+)", "\w+", "[^"]+" \}', funktion(self.leiste, "local ERFASSUNG = {"))
        self.assertEqual(teile, [t for t, _ in eigen_bestand.TEILE])                            # dieselben Teile, die Python liest
        lua_teile = re.search(r"RH\.BESTAND_TEILE = \{([^}]*)\}", roh("Bestand.lua")).group(1)
        self.assertEqual(re.findall(r'"(\w+)"', lua_teile), teile)
        for wort in ("Bank einmal öffnen", "Briefkasten einmal öffnen", "Auktionshaus einmal öffnen", "jedes Berufsfenster einmal öffnen"):
            self.assertIn(wort, self.leiste)

    def test_lesefunktionen_schreiben_nichts(self):
        bestand = funktion(roh("Bestand.lua"), "function RH.BestandGesehen()")
        berufe = funktion(roh("Berufe.lua"), "function RH.BerufeGesehen()")
        for name, text in (("Bestand", bestand), ("Berufe", berufe)):
            with self.subTest(name):
                self.assertNotRegex(text, r"\bdb\.\w+(\[[^\]]+\])?\s*=[^=]")                    # keine Zuweisung in die Ablage
                self.assertNotRegex(text, r"\bz\.\w+\s*=[^=]|\bb\[[^\]]+\]\s*=[^=]")
                self.assertNotRegex(text, r"Zustand\(\)|Ablage\(\)|RH\.Bei|RH\.Spaeter")          # legt nichts an, plant nichts
                self.assertIn('if type(db) ~= "table"', text)
        self.assertIn("return aus, false", berufe)
        # Sammelberufe ohne Fenster: dieselben drei wie in Python
        ohne = re.search(r"local OHNE_FENSTER = \{([^}]*)\}", roh("Berufe.lua")).group(1)
        self.assertEqual(sorted(int(x) for x in re.findall(r"\[(\d+)\]", ohne)), [182, 356, 393])
        self.assertEqual(len(datenstand.OHNE_REZEPTFENSTER), 3)


class Empfehlungszeilen(unittest.TestCase):
    """Seit Paket 5 (Fenster.lua entfiel): die Empfehlungszeilen zeigt GROB > Handeln (GrobHandeln.lua). Der Status im alten
    Einstellungsblock (ZeichneEinstellungen, Umbrueche messen) entfiel ohne Gegenstueck; den Datenstand zeigt GROB > System."""

    def setUp(self):
        self.handeln = roh("GrobHandeln.lua")

    def test_gegen_fehlende_felder(self):
        tipp = funktion(self.handeln, "local function TippZeile(reiter, r, jetzt)")
        self.assertIn("if DATENSTAND[r.ds] then", tipp)                                         # "voll", nil oder Unbekanntes: nichts
        self.assertIn("if Text(r.dg) then", tipp)
        self.assertIn('T("tipp_" .. r.ds)', tipp)
        # Definition vor jedem Gebrauch (lokale Tabelle)
        erste = self.handeln.index("local DATENSTAND = {")
        for m in re.finditer(r"DATENSTAND\[", self.handeln):
            self.assertGreater(m.start(), erste)

    def test_kennzeichen_und_tooltip(self):
        spalten = funktion(self.handeln, "local function Zellen(reiter, r, jetzt)")   # S2d: Zellen der Tabelle
        self.assertIn("if DATENSTAND[r.ds] then", spalten)
        self.assertIn('wort = wort .. GB.Farbig(GB.GRAU, " ~")', spalten)
        for sprache in ("tipp_eingeschraenkt", "tipp_noch_nicht", "hinweis_datenstand"):
            self.assertEqual(len(re.findall(r"(?m)^  %s = \"~ " % sprache, self.handeln)), 2, sprache)   # Deutsch und Englisch
        # Keine neuen Frames je Aktualisierung
        for kopf in ("local function TippZeile(reiter, r, jetzt)", "local function Zellen(reiter, r, jetzt)"):
            self.assertNotIn("CreateFrame", funktion(self.handeln, kopf), kopf)


if __name__ == "__main__":
    unittest.main()
