"""GROB-Bereich "Aktivitäten" (Welle 2, addon\\RobsHandel\\GrobAktivitaeten.lua): Strukturtests ohne Lua-Interpreter.

Geprueft: Syntax und Bloecke, keine Globale, Anmeldung ueber RH.GrobBereich am Dateiende, CreateFrame nur in Baue-Funktionen, kein
OnUpdate, Zeigen nur in Zeichne-Funktionen, Kampfregel, eigene Texte in Deutsch und Englisch, Paketfelder passen zu addon_export,
die laufende Runde nur lesend aus Journal.lua, Neuzeichnen nur auf Ereignisse, die Journal.lua selbst hoert.
"""

import re
import unittest

from handel import addon_installation
from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import EXPORT, KLASSEN, funktionen, ohne_kommentare, sprachtabelle, text

DATEI = "GrobAktivitaeten.lua"


def teile():
    return dict(funktionen(ohne_kommentare(text(DATEI))))


class GrobAktivitaeten(unittest.TestCase):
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

    def test_keine_globalen(self):
        p = pruefe(text(DATEI))
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())
        kern = ohne_text(text(DATEI))
        self.assertNotRegex(kern, r"RobsHandelDB|_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertEqual(re.findall(r'CreateFrame\("\w+", "', text(DATEI)), [])                      # keine Rahmennamen

    def test_anmeldung_am_ende(self):
        kern = ohne_kommentare(text(DATEI)).rstrip()
        self.assertTrue(kern.endswith('if RH.GrobBereich then\n  RH.GrobBereich("aktivitaeten", BaueAktivitaeten, ZeichneAktivitaeten, EREIGNISSE)\nend'))
        grob = text("Grob.lua")
        self.assertIn('{ "aktivitaeten", { "runden", "farm_radar" } },', grob)
        self.assertIn('reiter == "farm_radar"', text(DATEI))

    def test_create_frame_nur_in_baue_und_show_nur_in_zeichne(self):
        for name, abschnitt in funktionen(ohne_kommentare(text(DATEI))):
            if "CreateFrame" in abschnitt:
                self.assertRegex(name, r"^Baue", name)
            if ":Show()" in abschnitt:
                self.assertRegex(name, r"^Zeichne", name)
        self.assertNotIn("CreateFrame", funktionen(ohne_kommentare(text(DATEI)))[0][1])

    def test_kein_onupdate_und_nur_anzeige(self):
        kern = ohne_text(text(DATEI))
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]|hooksecurefunc|SecureActionButtonTemplate|C_Timer")
        self.assertNotRegex(kern, r"\b(PickupContainerItem|UseContainerItem|BuyMerchantItem|RunMacroText|CastSpell)")

    def test_kampfregel_und_takt(self):
        t = teile()
        z = t["ZeichneAktivitaeten"]
        self.assertLess(z.index("GB.Kampf()"), z.index(":Show()"))
        takt = t["PlaneTakt"]
        self.assertIn("if taktGeplant then", takt)
        self.assertIn("RH.Spaeter(TAKT", takt)
        self.assertIn("r:IsVisible() and not GB.Kampf()", takt)
        self.assertRegex(text(DATEI), r"(?m)^local TAKT = (\d+)")
        self.assertGreaterEqual(int(re.search(r"(?m)^local TAKT = (\d+)", text(DATEI)).group(1)), 10)
        self.assertIn("if lauf and lauf.laeuft then", t["ZeichneRunden"])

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
        benutzt = {k for k in re.findall(r'\bTF?\("(\w+)"', kern) if not k.endswith("_")}
        benutzt |= {"sp_" + s for s in re.findall(r'(?m)^  \{ "(\w+)", \d+', kern)}
        self.assertEqual(benutzt - set(de), set())
        self.assertIn('ort == "deDE"', roh)
        # Texte aus GrobSprache.lua (L), auch art_* fuer die drei Taetigkeiten
        sprache = text("GrobSprache.lua")
        l_de = set(sprachtabelle(sprache, "DE"))
        l_benutzt = set(re.findall(r'\bL\["(\w+)"\]', kern)) | {"art_" + a for a in re.findall(r"(\w+) = true", re.search(r"(?m)^local ART = \{([^}]*)\}", kern).group(1))}
        self.assertEqual(l_benutzt - l_de, set())

    def test_paketfelder_aus_dem_export(self):
        kern = ohne_kommentare(text(DATEI))
        self.assertEqual(re.findall(r"RH\.daten\s*[.\[]", kern), [])
        export = EXPORT.read_text(encoding="utf8")
        felder = set(re.findall(r'GB\.Daten\("(\w+)"\)', kern))
        self.assertEqual(felder, {"runden", "rundenSchnitt", "tooltip", "farmRadar", "deineStunde", "erzeugt", "rundenZonen"})   # Welle 3: Farm-Radar
        for f in felder - {"rundenZonen"}:
            self.assertRegex(export, r"\b%s=" % f, f)
        zonen = (EXPORT.parent / "grobexport" / "zonen.py").read_text(encoding="utf8")          # S2d: Je Zone (Exportfelder 03.12.2026)
        self.assertIn('{"rundenZonen": dict(n=len(zonen), z=aus)}', zonen)
        for f in set(re.findall(r"\bx\.(\w+)", ohne_text(teile()["ZonenZeilen"]))):
            self.assertRegex(zonen, r'\b%s=|e\["%s"\]' % (f, f), f)
        for f in ("re", "c"):                                                                    # runden[].re, runden[].c
            self.assertIn('d["%s"]' % f, export, f)
        runden = export[export.index("def rundenliste"):export.index("def pruefliste")]
        liste = ohne_text(teile()["ZeichneListe"])
        for f in set(re.findall(r"\bx\.(\w+)", liste)):
            self.assertRegex(runden, r'\b%s=|d\["%s"\]' % (f, f), f)                             # re, c: freiwillig als d["..."]
        schnitt = ohne_text(teile()["SchnittZeilen"])
        for f in set(re.findall(r"\bd\.(\w+)", schnitt)):
            self.assertRegex(runden, r"\b%s=" % f, f)
        self.assertIn("p.n", teile()["ZeichneBeute"])
        self.assertIn("dict(n=", export)

    def test_laufende_runde_nur_lesend_aus_journal(self):
        journal = text("Journal.lua")
        kern = ohne_text(ohne_kommentare(text(DATEI)))
        for name in set(re.findall(r"\bRH\.(Runde\w+|runde|zaehler)\b", kern)):
            self.assertRegex(journal, r"\bRH\.%s\s*=|function RH\.%s\(" % (name, name), name)
        self.assertNotRegex(kern, r"RH\.(runde|zaehler)(\.\w+)*\s*=[^=]")                          # nie schreiben
        for name in ("Lauf", "LaufText", "ZaehlerText", "ZeichneBeute"):
            self.assertNotRegex(ohne_text(teile()[name]), r"\b(r|zz|lauf\.r)\.\w+\s*=[^=]", name)
        felder = set(re.findall(r"\b(?:r|lauf\.r)\.(wurf|abbau|stueck|kupfer|items|beginn|art|name|draussen)\b", kern))
        neu = journal[journal.index("local function NeueRunde"):journal.index("function RH.RundeLaeuft")]
        for f in felder - {"draussen"}:
            self.assertIn(f + " =", neu, f)
        self.assertIn("r.draussen", journal)
        for f in re.findall(r"\bzz\.(\w+)", kern):
            self.assertIn(f + " = 0", journal[journal.index("RH.zaehler = {"):], f)

    def test_ereignisse_wie_journal(self):
        roh = text(DATEI)
        liste = re.findall(r'"([A-Z_]+)"', re.search(r"(?ms)^local EREIGNISSE = \{(.*?)\}", roh).group(1))
        self.assertTrue(liste)
        journal = set(re.findall(r'RH\.Bei\("(\w+)"', text("Journal.lua")))
        self.assertLessEqual(set(liste), journal)
        self.assertNotIn("RH.Bei(", ohne_kommentare(roh))                                     # Ereignisse nur ueber die Anmeldung

    def test_keine_klassennamen(self):
        self.assertIsNone(re.search(KLASSEN, text(DATEI)))

    def test_toc_wenn_eingetragen(self):
        toc = addon_installation.toc_dateien()
        if DATEI not in toc:
            self.skipTest("GrobAktivitaeten.lua steht noch nicht in RobsHandel.toc")
        self.assertLess(toc.index("Grob.lua"), toc.index(DATEI))


if __name__ == "__main__":
    unittest.main()
