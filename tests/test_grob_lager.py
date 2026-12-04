"""GROB-Bereich Lager (GS5a, addon\\RobsHandel\\GrobLager.lua): Strukturtests ohne Lua-Interpreter, im Stil von test_grob_fenster.

Geprueft: Syntax und Bloecke, keine Globalen, CreateFrame nur in Baue-Funktionen, kein OnUpdate und nur Anzeige, Anmeldung am
Dateiende ueber RH.GrobBereich, Ereignisse nur ueber RH.Bei und gedrosselt, eigene Texte in Deutsch und Englisch mit gleichen
Platzhaltern, benutzte Schluessel aus GrobSprache vorhanden, Paketfelder passen zu addon_export, Bestandsfelder passen zu Bestand.lua,
benutzte Bausteine gibt es, keine Klassennamen.
"""

import re
import unittest

from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import EXPORT, KLASSEN, funktionen, ohne_kommentare, sprachtabelle, text

DATEI = "GrobLager.lua"


def lager():
    return text(DATEI)


class GrobLager(unittest.TestCase):
    def test_syntax_und_bloecke(self):
        roh = lager()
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
        p = pruefe(lager())
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())                     # RobsHandelDB wird nur gelesen
        kern = ohne_text(lager())
        self.assertNotRegex(kern, r"_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertNotRegex(lager(), r'CreateFrame\("\w+", "')                # kein globaler Rahmenname

    def test_create_frame_nur_in_baue_funktionen(self):
        teile = funktionen(ohne_kommentare(lager()))
        for funktion, abschnitt in teile:
            if "CreateFrame" in abschnitt:
                self.assertRegex(funktion.split(".")[-1], r"^Baue", funktion)
        self.assertNotIn("CreateFrame", teile[0][1])

    def test_kein_onupdate_und_nur_anzeige(self):
        kern = ohne_text(lager())
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]|hooksecurefunc|SecureActionButtonTemplate")
        self.assertNotRegex(kern, r"\b(PickupContainerItem|UseContainerItem|BuyMerchantItem|RunMacroText|CastSpell)")
        self.assertNotRegex(kern, r"RH\.daten\s*[.\[]")                       # Paket nur ueber GB.Daten

    def test_anmeldung_und_reiter(self):
        roh = lager()
        self.assertTrue(roh.rstrip().endswith('RH.GrobBereich("lager", BaueLager, ZeichneLager)\nend'))
        self.assertIn("if RH.GrobBereich then", roh)
        grob = text("Grob.lua")
        self.assertIn('{ "lager", { "bestand", "reserviert", "liegt_lange", "kapital" } },', grob)
        zeichne = dict(funktionen(ohne_kommentare(roh)))["ZeichneLager"]
        self.assertIn('reiter == "bestand"', zeichne)
        self.assertIn('reiter == "reserviert"', zeichne)
        self.assertIn("ZeichneKommt(p, reiter)", zeichne)                     # Liegt lange und Kapital: ruhig "kommt"
        self.assertIn('RH.LF("kommt"', roh)

    def test_ereignisse_gedrosselt(self):
        roh = lager()
        self.assertEqual(sorted(re.findall(r'RH\.Bei\("(\w+)"', roh)),
                         ["BAG_UPDATE_DELAYED", "BANKFRAME_OPENED", "MAIL_INBOX_UPDATE", "OWNED_AUCTIONS_UPDATED", "PLAYERBANKSLOTS_CHANGED"])
        self.assertEqual(set(re.findall(r'RH\.Bei\("\w+", (\w+)\)', roh)), {"Geaendert"})
        teile = dict(funktionen(ohne_kommentare(roh)))
        g = teile["Geaendert"]
        self.assertIn("if nachlesenGeplant or not rahmen or not rahmen:IsVisible() then", g)
        self.assertIn("RH.Spaeter(NACHLESEN, NachLesung)", g)
        n = teile["NachLesung"]
        self.assertLess(n.index("GB.Kampf()"), n.index("RH.GrobZeichne()"))
        self.assertIn("rahmen:IsVisible()", n)
        # Bestand.lua liest bis zu 2 s nach dem Ereignis (DROSSEL), die Bank noch einmal nach 3 s: erst danach zeichnen
        self.assertGreater(float(re.search(r"local NACHLESEN = ([\d.]+)", roh).group(1)), 3)

    def test_texte_in_beiden_sprachen(self):
        roh = lager()
        de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
        self.assertEqual(len(de), len(set(de)))
        self.assertEqual(set(de), set(en))
        self.assertIn('ort == "deDE"', roh)
        for k in de:
            d = re.search(r'(?m)^  %s = "(.*)",$' % k, roh[roh.index("local DE = {"):roh.index("local EN = {")]).group(1)
            e = re.search(r'(?m)^  %s = "(.*)",$' % k, roh[roh.index("local EN = {"):]).group(1)
            self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)
        kern = ohne_kommentare(roh)
        benutzt = set(re.findall(r'\bTF?\("(\w+)"[,)]', kern))
        benutzt |= {"teil_" + t for t in re.findall(r'"(\w+)"', re.search(r"local TEILE = \{([^}]*)\}", roh).group(1))}
        benutzt |= {"sort_menge", "sort_wert"}
        self.assertEqual(benutzt - set(de), set())
        # Texte aus GrobSprache: nur vorhandene Schluessel
        sprache = text("GrobSprache.lua")
        gemeinsam = set(sprachtabelle(sprache, "DE"))
        for k in set(re.findall(r'\bL\["(\w+)"\]', kern)) | set(re.findall(r'RH\.LF\("(\w+)"', kern)):
            self.assertIn(k, gemeinsam)
        for r in ("bestand", "reserviert", "liegt_lange", "kapital"):
            self.assertIn("reiter_" + r, gemeinsam)

    def test_paketfelder_aus_dem_export(self):
        kern = ohne_kommentare(lager())
        export = EXPORT.read_text(encoding="utf8")
        felder = set(re.findall(r'GB\.Daten\("(\w+)"\)', kern))
        # Welle 3: Liegt lange, Kapital; S2d: Kacheln aus kopf und uebersicht, Reservierung "Versorgung" aus versorgung
        self.assertEqual(felder, {"tooltip", "erzeugt", "raid", "raidCharakter", "lagerhueter", "kapital", "kopf", "uebersicht", "versorgung",
                                  "lagerZweck"})
        for f in felder - {"uebersicht", "lagerZweck"}:
            self.assertRegex(export, r"\b%s=|aus\[\"%s\"\]" % (f, f), f)
        # Zweck (Exportluecken 03.12.2026): grobexport/lagerzweck.py mit e, h, g; Kacheln genau aus kopf.lwRes, lwResPosten, lwAuktion, lwFreiPosten
        zweck = (EXPORT.parent / "grobexport" / "lagerzweck.py").read_text(encoding="utf8")
        self.assertIn('(("e", eigen), ("h", handel), ("g", gebunden))', zweck)
        self.assertIn('{"lagerZweck": aus}', zweck)
        kopf = (EXPORT.parent / "kopfdaten.py").read_text(encoding="utf8")
        for f in set(re.findall(r'Genau\("(\w+)"\)', kern)):
            self.assertIn(f, kopf, f)
        uebersicht = (EXPORT.parent / "grobexport" / "uebersicht.py").read_text(encoding="utf8")
        self.assertIn('{"uebersicht": a}', uebersicht)
        self.assertIn('aus["leiste"] = _leiste(posten)', uebersicht)
        for f in set(re.findall(r"\bleiste\.(\w+)", ohne_text(kern))):
            self.assertIn(f, ("ah", "ahn", "hd", "hdn"))
        # Tooltip-Eintrag: n (Normalpreis), u und w (Urteil); Schluessel "behalten" und "raid" gibt es dort
        self.assertIn("eintrag = dict(n=m[\"N\"]", export)
        urteile = export[export.index("def urteile"):export.index("def rundenliste")]
        self.assertIn('dict(u="behalten"', urteile)
        self.assertIn('dict(u="raid"', urteile)
        self.assertRegex(kern, r"tonumber\(e\.n\)")
        # Raidzeile: id, name, je
        raid = export[export.index("def raidliste"):export.index("def orte_der_zeile")]
        self.assertIn("dict(id=nummer, name=", raid)
        self.assertIn("je=", raid)
        for f in set(re.findall(r"\br\.(\w+)", ohne_text(dict(funktionen(kern))["Reserven"]))):
            self.assertIn(f, ("id", "je", "name"))

    def test_bestandsfelder_wie_bestand_lua(self):
        bestand = text("Bestand.lua")
        self.assertIn("db.bestand[name]", bestand)
        for teil in ("taschen", "bank", "post", "auktionen"):
            self.assertRegex(bestand, r"z\.%s = \{ zeit = " % teil)
        self.assertIn("z.post = { zeit = time(), n = sichtbar, ges = tonumber(gesamt) or sichtbar, b = briefe }", bestand)
        self.assertIn("{ a = math.floor(time() + (tonumber(tage) or 0) * 86400), p = p }", bestand)
        # Platz: "platz;item;menge;..." -> das Muster liest Feld 2 und 3
        self.assertIn('table.concat(f, ";")', bestand)
        self.assertIn('string.match(s, "^[^;]*;(%d+);(%d+)")', lager())
        self.assertIn("RobsHandelDB", lager())
        self.assertIn("db.bestand", lager())

    def test_bausteine_und_rh_vorhanden(self):
        kern = ohne_kommentare(lager())
        bausteine = text("GrobBausteine.lua")
        for f in set(re.findall(r"\bGB\.(\w+)\(", kern)):
            self.assertIn("function GB.%s(" % f, bausteine, f)
        alle = "".join(text(n) for n in ("Kern.lua", "Grob.lua", "KaufLage.lua", "GrobSprache.lua"))   # Fenster.lua entfiel mit Paket 5 (RH.Zeichne jetzt in Kern.lua, RH.ListenLage in KaufLage.lua)
        for f in set(re.findall(r"\bRH\.(\w+)\(", kern)):
            self.assertRegex(alle, r"function RH\.%s\(" % f, f)

    def test_keine_klassennamen(self):
        self.assertIsNone(re.search(KLASSEN, lager()))


if __name__ == "__main__":
    unittest.main()
