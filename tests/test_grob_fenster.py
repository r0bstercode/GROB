"""GROB-Hauptfenster im Spiel (GS2, doku\\GROB-Eigenstaendig-Plan-2026-12-02.md, Abschnitt 5 und 12): Strukturtests ohne Lua-Interpreter.

Geprueft werden die neuen Dateien GrobSprache.lua, GrobBausteine.lua und Grob.lua, auch solange sie noch nicht in der TOC stehen:
Syntax (kleiner Lua-5.1-Parser aus test_addon_listen), Bloecke, nur erlaubte Globale, CreateFrame nur in Baue-Funktionen, kein
OnUpdate, Kampfregel vor jedem Zeichnen, alle L-Schluessel in Deutsch und Englisch, Bereiche wie im Plan, nur Felder aus dem Export,
nur Anzeige (kein Auktionshaus, kein Neuladen), keine Klassennamen. Die bestehenden Dateien bleiben unveraendert (Robs Bedingung
vor dem Raid): Kern.lua kennt /grob nicht, Fenster.lua bleibt ohne Bezug auf GROB.
"""

import re
import unittest
from pathlib import Path

from handel import addon_installation
from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe

PROJEKT = Path(__file__).resolve().parent.parent
QUELLE = PROJEKT / "addon" / "RobsHandel"
EXPORT = PROJEKT / "handel" / "addon_export.py"
NEU = ("GrobSprache.lua", "GrobBausteine.lua", "Grob.lua")
KLASSEN = r"\b(WARRIOR|MAGE|PRIEST|ROGUE|DRUID|HUNTER|WARLOCK|PALADIN|SHAMAN|DEATHKNIGHT|MONK|DEMONHUNTER|EVOKER)\b"


def text(name):
    return (QUELLE / name).read_text(encoding="utf8")


def ohne_kommentare(lua):
    """Lua-Quelltext ohne Kommentare, Zeichenketten bleiben (fuer Ereignisnamen und Aufrufe mit Text)."""
    lua = re.sub(r"--\[(=*)\[.*?\]\1\]", "", lua, flags=re.S)
    return re.sub(r"--[^\n]*", "", lua)


def funktionen(lua):
    """Der Quelltext in Abschnitte je Funktion auf Spalte 0 (oder Zuweisung "X = function"): [(name, abschnitt)]; vor der ersten Funktion
    heisst der Abschnitt "". Lokale Hilfsfunktionen innerhalb einer Funktion bleiben in deren Abschnitt."""
    kopf = re.compile(r"(?m)^(?:local function ([\w.:]+)\(|function ([\w.:]+)\(|([\w.]+) = function\(|RH\.Bei\(\"(\w+)\")")
    treffer = list(kopf.finditer(lua))
    aus = [("", lua[:treffer[0].start()] if treffer else lua)]
    for i, m in enumerate(treffer):
        name = next(g for g in m.groups() if g)
        ende = treffer[i + 1].start() if i + 1 < len(treffer) else len(lua)
        aus.append((name, lua[m.start():ende]))
    return aus


def sprachtabelle(lua, name):
    """Die Schluessel der Tabelle local NAME = { ... } (eine Ebene, Schluessel = "Text")."""
    start = lua.index("local %s = {" % name)
    ende = lua.index("\n}", start)
    return re.findall(r"(?m)^\s*([a-z_]+)\s*=\s*\"", lua[start:ende])


class GrobDateien(unittest.TestCase):
    def test_syntax_und_bloecke(self):
        for name in NEU:
            with self.subTest(name):
                roh = text(name)
                p = pruefe(roh)
                self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})
                kern = ohne_text(roh)
                woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
                zahl = {w: woerter.count(w) for w in set(woerter)}
                self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0))
                self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0))
                for auf, zu in ("()", "{}", "[]"):
                    self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
                self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")          # Lua 5.1

    def test_nur_erlaubte_globale(self):
        """Nur der Befehl /grob ist neu global (SLASH_ROBSHANDELGROB1); Felder nur in RobsHandelDB.grob und SlashCmdList."""
        for name in NEU:
            p = pruefe(text(name))
            with self.subTest(name):
                self.assertLessEqual(set(p.global_geschrieben), {"SLASH_ROBSHANDELGROB1"})
                self.assertLessEqual(set(p.feld_geschrieben), {"RobsHandelDB", "SlashCmdList"})
                self.assertLessEqual(p.feld_geschrieben.get("SlashCmdList", set()), {"[]"})
        alles = "".join(ohne_text(text(n)) for n in NEU)
        self.assertLessEqual(set(re.findall(r"RobsHandelDB\s*\.\s*(\w+)", alles)), {"grob"})   # eigene Untertabelle, sonst nur lesen
        self.assertIn("db.grob = {}", alles)
        self.assertEqual(re.findall(r"\b([A-Z][A-Za-z]+DB)\b", alles), ["RobsHandelDB"] * len(re.findall(r"\bRobsHandelDB\b", alles)))
        self.assertNotRegex(alles, r"_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b")
        grob = text("Grob.lua")
        self.assertIn('SLASH_ROBSHANDELGROB1 = "/grob"', grob)
        self.assertRegex(grob, r'SlashCmdList\["ROBSHANDELGROB"\] = function\(\w*\)')          # Ein Fenster: "/grob ah" schaltet um
        self.assertEqual(re.findall(r'CreateFrame\("\w+", "(\w+)"', grob), ["RobsHandelGrob"])            # ein einziger globaler Rahmenname
        self.assertIn('table.insert(UISpecialFrames, "RobsHandelGrob")', grob)                          # Escape schliesst

    def test_bestehende_dateien_unberuehrt(self):
        """Robs Bedingung vor dem Raid: Tooltip und Journal wissen nichts von GROB. Seit Paket 5 (Ein Fenster, Fenster.lua entfiel)
        ist GROB das einzige Fenster: Kern.lua kennt es nur an drei Stellen (RH.Zeichne plant GROBs Neuzeichnen, RH.ZeigeFenster
        springt hinein, /rh schaltet es um), immer erst nach einer Pruefung, ob GROB geladen ist; /grob selbst bleibt in Grob.lua."""
        for name in ("Tooltip.lua", "Journal.lua"):
            self.assertNotRegex(text(name), r"Grob|/grob|RH\.GB\b", name)
        self.assertFalse((QUELLE / "Fenster.lua").exists())
        kern = ohne_kommentare(text("Kern.lua"))
        self.assertNotRegex(kern, r"RH\.GB\b|SLASH_ROBSHANDELGROB|ROBSHANDELGROB")
        teile = dict(funktionen(kern))
        mit_grob = sorted(n for n, abschnitt in teile.items() if re.search(r"RH\.Grob", abschnitt))
        self.assertEqual(mit_grob, ["RH.Zeichne", "RH.ZeigeFenster"])                    # benannte Funktionen; dazu der /rh-Befehl unten
        self.assertIn("if RH.Grob and RH.Grob.Plane then", teile["RH.Zeichne"])
        self.assertIn("if not RH.Grob then", teile["RH.ZeigeFenster"])
        self.assertIn('elseif RH.GrobUmschalten then\n    RH.Sicher("GROB", RH.GrobUmschalten)', kern)          # /rh schaltet GROB um
        # Messung oeffnet und schliesst kein Fenster mehr (GROB oeffnet sich am AH und Briefkasten selbst, Grob.lua).
        messung = ohne_kommentare(text("Messung.lua"))
        self.assertNotRegex(messung, r"Grob|ZeigeFenster|RH\.fenster|:Hide\(\)")
        # Leiste: genau ein Menueeintrag fuer GROB, der nur oeffnet, wenn es geladen ist; Linksklick springt zum Einkauf.
        leiste = text("Leiste.lua")
        self.assertEqual(len(re.findall(r"Grob", leiste)), 2)
        self.assertIn('{ "GROB öffnen (/rh, /grob)", function() if RH.GrobUmschalten then RH.GrobUmschalten() end end },', leiste)
        self.assertIn('RH.Sicher("GROB", RH.ZeigeFenster, "am_ah", "kaufen")', leiste)

    def test_create_frame_nur_in_baue_funktionen(self):
        for name in NEU:
            for funktion, abschnitt in funktionen(ohne_kommentare(text(name))):
                if "CreateFrame" in abschnitt:
                    with self.subTest(name=name, funktion=funktion):
                        self.assertRegex(funktion.split(".")[-1], r"^Baue")
        self.assertNotIn("CreateFrame", funktionen(ohne_kommentare(text("Grob.lua")))[0][1])           # nichts beim Laden der Datei

    def test_kein_onupdate_und_nur_anzeige(self):
        alles = "".join(ohne_text(text(n)) for n in NEU)
        self.assertNotIn("OnUpdate", alles)                                                    # keine Arbeit je Bild
        self.assertNotRegex(alles, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|"
                                   r"\b(io|os|loadstring|dofile|require)\s*[.(]|hooksecurefunc|SecureActionButtonTemplate")
        self.assertNotRegex(alles, r"\b(PickupContainerItem|UseContainerItem|BuyMerchantItem|RunMacroText|CastSpell)")

    def test_kampfregel(self):
        grob = ohne_kommentare(text("Grob.lua"))
        teile = dict(funktionen(grob))
        # Kampfbeginn: offen -> ausblenden und merken; Kampfende: wieder zeigen, wenn es offen war.
        aus = teile["PLAYER_REGEN_DISABLED"]
        self.assertLess(aus.index("fenster:Hide()"), aus.index("zurueckNachKampf = true"))
        self.assertIn("fenster:IsShown()", aus)
        an = teile["PLAYER_REGEN_ENABLED"]
        self.assertIn("if zurueckNachKampf then", an)
        self.assertIn("RH.GrobZeige", an)
        # Zeichnen und Oeffnen fragen zuerst nach dem Kampf; nichts wird im Kampf gebaut.
        zeichne = teile["Zeichne"]
        self.assertLess(zeichne.index("GB.Kampf()"), zeichne.index("BaueSeite("))
        self.assertLess(zeichne.index("GB.Kampf()"), zeichne.index("ZeichneReiter("))
        zeige = teile["RH.GrobZeige"]
        self.assertLess(zeige.index("GB.Kampf()"), zeige.index("BaueFenster"))
        self.assertLess(zeige.index("GB.Kampf()"), zeige.index("fenster:Show()"))
        kampf = teile_bausteine()["GB.Kampf"]
        self.assertIn("InCombatLockdown", kampf)
        self.assertIn("RH.grobImKampf", kampf)
        # Alles, was Rahmen zeigt oder zeichnet, laeuft ueber Zeichne... oder GrobZeige (Ein Fenster: ZeichneNav, ZeichneLasche,
        # ZeichneHinweise, ZeichneTipp).
        for name, abschnitt in funktionen(grob):
            if ":Show()" in abschnitt and name != "RH.GrobZeige" and not name.startswith("Zeichne"):
                self.fail("Show ausserhalb der Zeichenwege: %s" % name)
        # Ereignisse nur ueber RH.Bei, jedes Zeichnen auf Ereignisse gedrosselt; AH und Briefkasten fuer den AH-Modus (Ein Fenster)
        self.assertEqual(sorted(re.findall(r'RH\.Bei\("(\w+)"', text("Grob.lua"))),
                         ["AUCTION_HOUSE_CLOSED", "AUCTION_HOUSE_SHOW", "DISPLAY_SIZE_CHANGED", "GET_ITEM_INFO_RECEIVED", "MAIL_CLOSED",
                          "MAIL_SHOW", "PLAYER_MONEY", "PLAYER_REGEN_DISABLED", "PLAYER_REGEN_ENABLED", "UI_SCALE_CHANGED"])
        for ereignis in ("PLAYER_MONEY", "GET_ITEM_INFO_RECEIVED"):
            self.assertIn("PlaneZeichnen()", teile[ereignis])
            self.assertNotIn("Zeichne()", teile[ereignis].replace("PlaneZeichnen()", ""))
        self.assertIn("RH.Spaeter(0.5", teile["PlaneZeichnen"])

    def test_spaet_bauen_und_pcall_je_bereich(self):
        grob = ohne_kommentare(text("Grob.lua"))
        teile = dict(funktionen(grob))
        self.assertIn("pcall(m.baue, fenster.seite)", teile["BaueSeite"])
        self.assertIn("pcall(inhalt[bereich].zeichne, p, Reiter(bereich))", teile["Zeichne"])
        self.assertIn("pcall(BaueFenster)", teile["RH.GrobZeige"])
        self.assertIn("if not fenster then", teile["RH.GrobZeige"])
        self.assertIn("if not fenster or not fenster:IsShown() then", teile["Zeichne"])

    def test_bereiche_wie_im_plan(self):
        grob = text("Grob.lua")
        bereiche = re.findall(r'(?m)^  \{ "(\w+)", \{', grob)
        self.assertEqual(bereiche, ["am_ah", "uebersicht", "handeln", "lager", "versorgung", "listen", "produktion", "markt", "kalender",
                                    "aktivitaeten", "analysen", "gilde", "system"])
        # Nur die Uebersicht hat schon Inhalt; alle anderen zeigen "kommt" (keine erfundenen Daten).
        self.assertEqual(re.findall(r"(?m)^inhalt\.(\w+) = ", grob), ["uebersicht"])
        self.assertIn('RH.LF("kommt", name)', grob)

    def test_alle_texte_in_beiden_sprachen(self):
        sprache = text("GrobSprache.lua")
        de, en = sprachtabelle(sprache, "DE"), sprachtabelle(sprache, "EN")
        self.assertEqual(len(de), len(set(de)), "doppelter Schluessel in DE")
        self.assertEqual(len(en), len(set(en)), "doppelter Schluessel in EN")
        self.assertEqual(set(de), set(en))
        self.assertIn('ort == "deDE"', sprache)
        benutzt = set()
        for name in NEU:
            roh = ohne_kommentare(text(name))
            benutzt |= set(re.findall(r'\bL\["(\w+)"\]', roh)) | set(re.findall(r'RH\.LF\("(\w+)"', roh))
        grob = text("Grob.lua")
        for b, reiter in re.findall(r'(?m)^  \{ "(\w+)", \{([^}]*)\} \},', grob):
            benutzt.add("bereich_" + b)
            benutzt |= {"reiter_" + r for r in re.findall(r'"(\w+)"', reiter)}
        for tabelle, vorsilbe in (("AKTIONEN", "aktion_"), ("ARTEN", "art_")):
            zeile = re.search(r"(?m)^local %s = \{([^}]*)\}" % tabelle, grob).group(1)
            benutzt |= {vorsilbe + k for k in re.findall(r"(\w+) = true", zeile)}
        self.assertEqual(benutzt - set(de), set())
        # Platzhalter gleich in beiden Sprachen
        for k in de:
            d = re.search(r'(?m)^  %s = "(.*)",$' % k, sprache[sprache.index("local DE = {"):sprache.index("local EN = {")]).group(1)
            e = re.search(r'(?m)^  %s = "(.*)",$' % k, sprache[sprache.index("local EN = {"):]).group(1)
            self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)

    def test_liest_nur_felder_aus_dem_export(self):
        """Das Fenster rechnet keine Engine nach: Es liest Felder, die addon_export.baue schreibt, und die Felder je Zeile."""
        alles = "".join(ohne_kommentare(text(n)) for n in NEU)
        # Abschnitte nur ueber GB.Daten (geht bei Schema 3 ueber RH.Abschnitt aus Entpacken.lua), nie direkt aus RH.daten
        self.assertEqual(re.findall(r"RH\.daten\s*[.\[]", alles), [])
        self.assertIn("RH.Abschnitt", teile_bausteine()["GB.Daten"])
        felder = set(re.findall(r'GB\.Daten\("(\w+)"\)', alles))
        self.assertTrue(felder)
        export = EXPORT.read_text(encoding="utf8")
        # S2d: Abschnitte der Uebersicht aus handel\grobexport (kalWoche: kalender.py, uebersicht: uebersicht.py)
        export += "".join(p.read_text(encoding="utf8") for p in sorted((PROJEKT / "handel" / "grobexport").glob("*.py")))
        for f in felder:
            self.assertRegex(export, r"\b%s=|aus\[\"%s\"\]|\b%s\b\s+[0-9A-Z]|\"%s\"" % (f, f, f, f), f)
        self.assertLessEqual(felder, {"erzeugt", "auftraege", "einkauf", "einkaufSumme", "einkaufFrist", "runden", "datenstand",
                                      "preisstand", "deineStunde", "kalWoche", "uebersicht",
                                      "quittung"})        # oben im Paket; GB.CompanionLage (Warnung "noch nicht gesehen")
        # Zeilen der Auftraege: Felder aus auftragsliste
        grob = text("Grob.lua")
        teile = dict(funktionen(ohne_kommentare(grob)))
        zeile = ohne_text(teile["ZeichneUebersicht"] + teile["HandelnZeile"] + teile["Auswahl"] + teile["ZeichneHandeln"])
        for f in set(re.findall(r"\br\.(\w+)", zeile)):
            self.assertRegex(export[export.index("def auftragsliste"):export.index("def datenstand_felder")] + export[export.index("def datenstand_felder"):export.index("def datenstandblock")],
                             r"\b%s=|\[\"%s\"\]" % (f, f), f)

    def test_preisverlauf_nur_im_eigenen_modul(self):
        """Den Abschnitt preisVerlauf (handel\\grobexport\\verlauf.py) liest nur GrobPreisVerlauf.lua, und es liest nur ihn; die anderen
        Module holen die Werte ueber RH.GrobPreisVerlauf (GB.Verlauf). Pruefung im Einzelnen: tests\\test_grob_verlauf.py."""
        for p in sorted(QUELLE.glob("Grob*.lua")):
            felder = set(re.findall(r'GB\.Daten\("(\w+)"\)', ohne_kommentare(p.read_text(encoding="utf8"))))
            with self.subTest(p.name):
                if p.name == "GrobPreisVerlauf.lua":
                    self.assertEqual(felder, {"preisVerlauf", "marktSuche"})     # marktSuche.p: genauer Preis jetzt fuer die Kurzinfo
                else:
                    self.assertNotIn("preisVerlauf", felder)

    def test_keine_klassennamen(self):
        for name in NEU:
            self.assertIsNone(re.search(KLASSEN, text(name)), name)

    def test_toc_reihenfolge_wenn_eingetragen(self):
        """Rob traegt die Dateien selbst in die TOC ein. Stehen sie dort, dann nach Kern.lua und in der Reihenfolge Sprache, Bausteine, Fenster."""
        toc = addon_installation.toc_dateien()
        drin = [n for n in NEU if n in toc]
        if not drin:
            self.skipTest("GROB-Dateien stehen noch nicht in RobsHandel.toc")
        self.assertEqual(drin, list(NEU))
        stellen = [toc.index(n) for n in NEU]
        self.assertEqual(stellen, sorted(stellen))
        self.assertLess(toc.index("Kern.lua"), stellen[0])
        if "Fenster.lua" in toc:
            self.assertLess(toc.index("Fenster.lua"), stellen[2])                              # RH.ListenLage gibt es dann schon


def teile_bausteine():
    return dict(funktionen(ohne_kommentare(text("GrobBausteine.lua"))))


if __name__ == "__main__":
    unittest.main()


class ReiterPlatz(unittest.TestCase):
    """Jeder Bereich hat hoechstens REITER_MAX Reiter - sonst baut Grob.lua die letzten nicht (Gilde/Freigabe fehlte in 0.29.0)."""

    def test_reiter_max_reicht(self):
        import re
        text = (ADDON_ORDNER / "Grob.lua").read_text(encoding="utf8") if "ADDON_ORDNER" in globals() else \
            (Path(__file__).resolve().parent.parent / "addon" / "RobsHandel" / "Grob.lua").read_text(encoding="utf8")
        hoechst = int(re.search(r"local REITER_MAX = (\d+)", text).group(1))
        for name, reiter in re.findall(r'\{ "(\w+)", \{([^}]*)\} \}', text):
            anzahl = len(re.findall(r'"\w+"', reiter))
            self.assertLessEqual(anzahl, hoechst, f"Bereich {name}: {anzahl} Reiter, REITER_MAX {hoechst}")
