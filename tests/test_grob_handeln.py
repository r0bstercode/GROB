"""GROB-Bereich Handeln (Welle 3, addon\\RobsHandel\\GrobHandeln.lua): Strukturtests ohne Lua-Interpreter, im Stil von test_grob_lager.

Geprueft: Syntax und Bloecke, keine Globalen, CreateFrame nur in Baue-Funktionen, kein OnUpdate, keine Ereignisse und nur Anzeige,
Kampfregel, Anmeldung am Dateiende, alle Reiter aus Grob.lua werden gezeichnet, Filter wie AKTIONEN der Seite /handeln
(handel\\fenster\\handelnseiten.py), eigene Texte in Deutsch und Englisch mit gleichen Platzhaltern, Spaltenplan (S2d: GB.BaueTabelle
in der Flaeche 760 x 500) laesst dem Namen Platz, Grenze genau mit <=/>=, gelesene Felder stehen in addon_export.auftragsliste,
Bausteine vorhanden, keine Klassennamen. Lage, Breiten mit 6,5 px je Zeichen und Tooltips: tests\\test_grob_s2d_handeln_produktion.py.
"""

import re
import unittest

from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import EXPORT, KLASSEN, PROJEKT, funktionen, ohne_kommentare, sprachtabelle, text

DATEI = "GrobHandeln.lua"
SEITE = PROJEKT / "handel" / "fenster" / "handelnseiten.py"
FREIWILLIG = set()               # pot liefert der Export seit Welle 3 (addon_export.auftragsliste)


def handeln():
    return text(DATEI)


def teile():
    return dict(funktionen(ohne_kommentare(handeln())))


class GrobHandeln(unittest.TestCase):
    def test_syntax_und_bloecke(self):
        roh = handeln()
        p = pruefe(roh)
        self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})
        kern = ohne_text(roh)
        woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
        zahl = {w: woerter.count(w) for w in set(woerter)}
        self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0))
        self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0))
        self.assertEqual(zahl.get("do", 0), zahl.get("for", 0) + zahl.get("while", 0))           # kein freistehendes do ... end
        for auf, zu in ("()", "{}", "[]"):
            self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")

    def test_keine_globalen(self):
        p = pruefe(handeln())
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())
        kern = ohne_text(handeln())
        self.assertNotRegex(kern, r"RobsHandelDB|_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertEqual(re.findall(r'CreateFrame\("\w+", "', handeln()), [])

    def test_create_frame_nur_in_baue_funktionen(self):
        t = funktionen(ohne_kommentare(handeln()))
        for funktion, abschnitt in t:
            if "CreateFrame" in abschnitt or "CreateFontString" in abschnitt or "GB.Baue" in abschnitt:
                with self.subTest(funktion):
                    self.assertRegex(funktion.split(".")[-1], r"^Baue")
        self.assertNotIn("CreateFrame", t[0][1])

    def test_kein_onupdate_keine_ereignisse_nur_anzeige(self):
        kern = ohne_text(handeln())
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]|hooksecurefunc|SecureActionButtonTemplate|RH\.Bei\(")
        self.assertNotRegex(kern, r"\b(PickupContainerItem|UseContainerItem|BuyMerchantItem|RunMacroText|CastSpell|PlaceAuctionBid|"
                                  r"PostAuction|CancelAuction|StartAuction|PlaceBid)")
        self.assertNotRegex(kern, r"RH\.daten\s*[.\[]")                       # Paket nur ueber GB.Daten

    def test_kampfregel(self):
        z = teile()["ZeichneHandeln"]
        self.assertLess(z.index("GB.Kampf()"), z.index("ZeichneListe("))
        self.assertLess(z.index("GB.Kampf()"), z.index("ZeichneKaufen("))

    def test_anmeldung_und_reiter(self):
        roh = handeln()
        self.assertTrue(roh.rstrip().endswith('RH.GrobBereich("handeln", BaueHandeln, ZeichneHandeln)\nend'))
        self.assertIn("if RH.GrobBereich then", roh)
        reiter = re.findall(r'"(\w+)"', re.search(r'\{ "handeln", \{([^}]*)\} \}', text("Grob.lua")).group(1))
        self.assertEqual(reiter, ["alle", "kaufen", "verkaufen", "herstellen", "pruefen", "chancen"])
        kern = ohne_kommentare(roh)
        plan = re.search(r"(?ms)^local PLAN = \{(.*?)^\}", kern).group(1)
        # Kaufen: Kacheln, Weg zur Kaufliste; dazu die Tabellen der Ansicht "Besuch am AH" und der Karte "Verdrängt" (Exportfelder 03.12.)
        self.assertEqual(set(re.findall(r"(?m)^  (\w+) = \{", plan)), (set(reiter) - {"kaufen"}) | {"besuch", "weg"})
        z = teile()["ZeichneHandeln"]
        self.assertIn('reiter == "kaufen"', z)
        self.assertIn('reiter == "chancen"', z)
        self.assertIn('reiter = "alle"', z)                                   # Unbekanntes: alle, wie die Seite

    def test_filter_wie_die_seite(self):
        seite = SEITE.read_text(encoding="utf8")
        aktionen = eval(re.search(r"(?m)^AKTIONEN = (\{.*\})$", seite).group(1))   # nur Literale
        kern = ohne_kommentare(handeln())
        block = re.search(r"(?ms)^local FILTER = \{(.*?)^\}", kern).group(1)
        filter_lua = {k: set(re.findall(r"(\w+) = true", v)) for k, v in re.findall(r"(?m)^  (\w+) = \{([^}]*)\}", block)}
        self.assertEqual(filter_lua, {k: set(v) for k, v in aktionen.items() if v is not None})
        # Jede Aktion der Seite hat ein Wort aus GrobSprache (aktion_...)
        wort = set(re.findall(r"(\w+) = true", re.search(r"(?m)^local AKTIONEN = \{([^}]*)\}", kern).group(1)))
        self.assertLessEqual({a for v in aktionen.values() if v for a in v}, wort)
        sprache = text("GrobSprache.lua")
        for a in wort:
            self.assertIn("aktion_" + a, set(sprachtabelle(sprache, "DE")))
            self.assertIn("aktion_" + a, set(sprachtabelle(sprache, "EN")))

    def test_texte_in_beiden_sprachen(self):
        roh = handeln()
        de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
        self.assertEqual(len(de), len(set(de)))
        self.assertEqual(set(de), set(en))
        self.assertIn('ort == "deDE"', roh)
        teil_de, teil_en = roh[roh.index("local DE = {"):roh.index("local EN = {")], roh[roh.index("local EN = {"):]
        for k in de:
            d = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_de).group(1)
            e = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_en).group(1)
            self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)
        kern = ohne_kommentare(roh)
        benutzt = set(re.findall(r'\bTF?\("(\w+)"[,)]', kern))
        gemeinsam = set(sprachtabelle(text("GrobSprache.lua"), "DE"))
        plan = re.search(r"(?ms)^local PLAN = \{(.*?)^\}", kern).group(1)
        for k in set(re.findall(r'\{ "(\w+)", "\w+"', plan)) | set(re.findall(r'tipp = "(\w+)"', plan)):
            self.assertIn(k, set(de) | gemeinsam, k)                          # Spaltenkoepfe: eigene Tabelle, sonst GrobSprache
        benutzt |= {"zweck_" + z for z in re.findall(r"(\w+) = true", re.search(r"(?m)^local ZWECKE = \{([^}]*)\}", kern).group(1))}
        benutzt |= {"tipp_" + d for d in re.findall(r"(\w+) = true", re.search(r"(?m)^local DATENSTAND = \{([^}]*)\}", kern).group(1))}
        arten = re.findall(r"(\w+) = true", re.search(r"(?m)^local CHANCE_ART = \{([^}]*)\}", kern).group(1))
        benutzt |= {"ch_art_" + a for a in arten} | {"ch_tipp_" + a for a in arten}
        self.assertEqual(benutzt - set(de), set())
        for k in set(re.findall(r'\bL\["(\w+)"\]', kern)) | set(re.findall(r'RH\.LF\("(\w+)"', kern)):
            self.assertIn(k, gemeinsam)

    def test_spaltenplan_laesst_dem_namen_platz(self):
        """S2d: Tabellen (GB.BaueTabelle) in der ganzen Flaeche 760 x 500; ohne die weg-Spalten bleiben dem Namen mindestens 180 px
        (ITEM_MIN), Koepfe mit 6,5 px je Zeichen (Englisch und Deutsch) passen in ihre Spalte (ausser dem kompakten Zustand)."""
        from tests.test_grob_ah import eintrag
        roh = handeln()
        self.assertIn("local FLAECHE_W, FLAECHE_H = 760, 500", roh)
        self.assertIn("local ITEM_MIN = 180", roh)
        self.assertIn("RH.Grob.Flaeche", roh)
        innen = 760 - 2 * 8                                                    # GB.KARTE_INNEN links und rechts
        plan = re.search(r"(?ms)^local PLAN = \{(.*?)^\}", ohne_kommentare(roh)).group(1)
        sprache = text("GrobSprache.lua")
        for reiter, inhalt in re.findall(r"(?ms)^  (\w+) = \{(.*?)^  \},", plan):
            spalten = re.findall(r'(?m)^    \{ "(\w+)", "(\w+)"(?:, (\d+))?(.*)\},$', inhalt)
            with self.subTest(reiter):
                self.assertEqual(sum(1 for _, _, b, _ in spalten if not b), 1)          # eine Spalte nimmt den Rest (Item, Produkt)
                bleiben = [int(b) for _, _, b, rest in spalten if b and "weg" not in rest]
                self.assertGreaterEqual(innen - sum(bleiben) - 6 * len(bleiben), 180)
                for k, _, b, rest in spalten:
                    if b and "kompakt" not in rest:
                        for sp in ("DE", "EN"):
                            quelle = roh if re.search(r'(?m)^  %s = "' % k, roh) else sprache
                            self.assertLessEqual(len(eintrag(quelle, sp, k)) * 6.5, int(b), (reiter, k, sp))
        # Betraege nach der einen Geldregel (GB.Geld, D-G3): kein eigener Geldformatierer
        self.assertNotIn("k % 100", ohne_kommentare(handeln()))

    def test_grenze_steht_genau_und_passt(self):
        """Review 03.12.2026: Kauf-Limit und Mindest-Verkaufspreis stehen bis aufs Kupfer (geldart "genau", mit <= und >=) und passen
        in die Spalte (6,5 px je Zeichen, ein Muenzbild etwa zwei Zeichen)."""
        kern = ohne_kommentare(handeln())
        zellen, tipp = teile()["Zellen"], teile()["TippZeile"]
        self.assertIn('local vor = "≤"', zellen)
        self.assertIn('vor = "≥"', zellen)
        self.assertIn('TF("tipp_grenze_verkauf", GB.GeldGenau(grenze))', tipp)
        self.assertIn('TF("tipp_grenze_kauf", GB.GeldGenau(grenze))', tipp)
        self.assertNotRegex(kern, r'grenze_\w+", GB\.(Geld|Kurz)\(')
        plan = re.search(r"(?ms)^local PLAN = \{(.*?)^\}", kern).group(1)
        breiten = re.findall(r'\{ "(?:sp_grenze|spalte_ab)", "geld", (\d+), geldart = "genau"', plan)
        self.assertEqual(len(breiten), 5)                       # Alle, Verkaufen, Pruefen, Besuch am AH, Verdrängt
        for b in breiten:
            self.assertLessEqual(len("≤ 123MM 45MM 67MM") * 6.5, int(b))

    def test_felder_aus_dem_export(self):
        kern = ohne_kommentare(handeln())
        felder = set(re.findall(r'GB\.Daten\("(\w+)"\)', kern))
        # Welle 4: handelnChancen kommt aus handel\grobexport\luecken.py (geprueft in tests	est_grob_luecken.py)
        # Ein Fenster: kaufliste kommt aus handel\grobexport\kaufliste.py (Reiter Kaufen zeigt nur Zahl, Summe und den Weg dorthin)
        # S2d: preisstand (Marktstand im Kopf der Karte) und uebersicht.toepfe (Gold dafuer, wie die Uebersicht)
        # Exportfelder 03.12.2026: handelnPlan (Zeit, Besuch am AH) und handelnWeg (Verdrängt)
        self.assertEqual(felder, {"auftraege", "auftraegeErzeugt", "erzeugt", "handelnChancen", "kaufliste", "preisstand", "uebersicht",
                                  "handelnPlan", "handelnWeg"})
        for f in ("handelnChancen", "kaufliste", "uebersicht"):
            felder.discard(f)
        export = EXPORT.read_text(encoding="utf8")
        for f in felder:
            self.assertRegex(export, r"\b%s=" % f, f)
        liste = export[export.index("def auftragsliste"):export.index("def datenstand_felder")]
        stand = export[export.index("def datenstand_felder"):export.index("def datenstandblock")]
        geliefert = set(re.findall(r"\b(\w+)=_", liste)) | set(re.findall(r'aus\[-1\]\["(\w+)"\]', liste))
        geliefert |= set(re.findall(r"\bdict\((\w+)=", stand)) | set(re.findall(r'aus\["(\w+)"\]', stand))
        self.assertLessEqual({"a", "item", "name", "grenze", "einsatz", "grund", "bis", "bezahlbar", "fg", "ds", "dg"}, geliefert)
        t = teile()
        gelesen = set()
        for name in ("Veraltet", "Wort", "ZweckText", "Charaktere", "Betrag", "Item", "TippZeile", "Zellen", "Passt", "Auswahl",
                     "ZeichneListe"):
            gelesen |= set(re.findall(r"\br\.(\w+)", ohne_text(t[name])))
        self.assertEqual(gelesen - geliefert, FREIWILLIG)

    def test_bausteine_und_rh_vorhanden(self):
        kern = ohne_kommentare(handeln())
        bausteine = text("GrobBausteine.lua")
        for f in set(re.findall(r"\bGB\.(\w+)\(", kern)):
            self.assertIn("function GB.%s(" % f, bausteine, f)
        for f in set(re.findall(r"\bGB\.([A-Z]+)\b(?!\()", kern)):
            self.assertRegex(bausteine, r"GB\.%s\b" % f, f)
        alle = "".join(text(n) for n in ("Kern.lua", "Grob.lua", "KaufLage.lua", "GrobSprache.lua"))   # Fenster.lua entfiel mit Paket 5 (RH.Zeichne jetzt in Kern.lua, RH.ListenLage in KaufLage.lua)
        for f in set(re.findall(r"\bRH\.(\w+)\(", kern)):
            self.assertRegex(alle, r"function RH\.%s\(" % f, f)

    def test_keine_klassennamen_und_andere_dateien_unberuehrt(self):
        self.assertIsNone(re.search(KLASSEN, handeln()))
        for name in ("Kern.lua", "KaufLage.lua", "AHAktion.lua", "Grob.lua", "GrobBausteine.lua", "GrobSprache.lua"):   # Fenster.lua entfiel mit Paket 5
            self.assertNotIn("GrobHandeln", ohne_kommentare(text(name)), name)


if __name__ == "__main__":
    unittest.main()
