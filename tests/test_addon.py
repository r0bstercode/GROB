"""Addon RobsHandel: Pruefregel in Python und Lua, Aufbau der Lua-Dateien, Schreibschranke, Kopierschritt, Daten.lua, Einlesen (Plan 4.4, 4.5, 10)."""

import json
import re
import shutil
import unittest
from pathlib import Path
from unittest import mock

from handel import addon_export, addon_installation, konfig as konfigm, schranke
from handel.auswertung import kandidaten, lager, pruefregel, rechnen
from handel.fenster import analyseseiten
from handel.sammler import addon, lua_tabelle, preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_kandidaten import ware

PROJEKT = Path(__file__).resolve().parent.parent
QUELLE = PROJEKT / "addon" / "RobsHandel"
T = hilfe.DL_2 + 300
# VT1: Kopierschritt und Export in den Datenordner brauchen die Erweiterung der Schreibschranke (schranke.schreibe_datenordner).
MIT_DATENORDNER = unittest.skipUnless(addon_installation.schranke_kennt_datenordner(), "Schreibschranke kennt den Datenordner noch nicht (VT1)")


def ohne_text(lua):
    """Entfernt Kommentare und Zeichenketten aus Lua-Quelltext, damit nur Schluesselwoerter und Klammern bleiben."""
    aus, i, n = [], 0, len(lua)
    while i < n:
        if lua.startswith("--[[", i):
            i = lua.index("]]", i) + 2
        elif lua.startswith("--", i):
            j = lua.find("\n", i)
            i = n if j < 0 else j
        elif lua.startswith("[[", i):
            i = lua.index("]]", i) + 2
            aus.append('""')
        elif lua[i] in "\"'":
            ende = lua[i]
            i += 1
            while lua[i] != ende:
                assert lua[i] != "\n", "Zeichenkette ueber das Zeilenende"
                i += 2 if lua[i] == "\\" else 1
            i += 1
            aus.append('""')
        else:
            aus.append(lua[i])
            i += 1
    return "".join(aus)


def konfig_mit_spiel(ordner):
    """Einstellungen, deren Spielordner unter tests\\tmp liegt, mit einem leeren AddOns-Ordner."""
    spiel = ordner / "spiel" / "_forever_"
    (spiel / "Interface" / "AddOns").mkdir(parents=True)
    werte = konfigm._mische(konfigm.STANDARD, hilfe.werte_fuer_test(spiel))       # mit dem Markt der Testdaten (STANDARD hat keinen)
    return konfigm.Konfig(werte, "test", ordner / "einstellungen.toml", ordner)


class RegelTest(unittest.TestCase):
    def test_handrechnung(self):
        z = [(70000, 1, 0), (99000, 99, 0)]
        self.assertEqual(pruefregel.kauf(z, 73000, 4, 2000000, 100000, "S3a"), (True, 1, 70000, "bestaetigt"))      # Abnahmefall 2
        self.assertEqual(pruefregel.kauf([(71000, 40, 0), (70000, 2, 0)], 73000, 4, 2000000)[:3], (True, 4, 282000))
        self.assertEqual(pruefregel.kauf([(70000, 10, 0)], 73000, 10, 150000)[:3], (True, 2, 140000))               # die Kasse begrenzt
        self.assertFalse(pruefregel.kauf([(60000, 5, 1), (99000, 3, 0)], 73000, 4, 2000000)[0])                     # eigene zaehlt nicht
        self.assertFalse(pruefregel.kauf([(70000, 1, 0), (80000, 20, 0)], 73000, 4, 2000000, 100000, "S3b")[0])     # danach weiter billig
        self.assertTrue(pruefregel.kauf([(70000, 1, 0), (80000, 20, 0)], 73000, 4, 2000000, 100000, "S3a")[0])
        self.assertEqual(pruefregel.einstellen([(98000, 5, 0)], 85000, 102000)[0], 97999)
        self.assertEqual(pruefregel.einstellen([(200000, 5, 0)], 85000, 150000, 102000)[0], 150000)
        self.assertEqual(pruefregel.einstellen([(120000, 5, 0)], 85000, 150000, 102000)[0], 119999)
        self.assertEqual(pruefregel.einstellen([], 85000, 150000, 102000)[0], 102000)
        self.assertIsNone(pruefregel.einstellen([(70000, 5, 0)], 85000, 102000)[0])
        self.assertEqual(pruefregel.einstellen([], 85000, 102000)[0], 102000)

    def test_gleich_wie_lager_und_kandidaten(self):
        """Die Regel fuer das Addon rechnet wie die Auswertung im Programm."""
        m = ware(min=70000, akt=88000, vpt=1000.0)                 # Preisdelle (S3a)
        o = hilfe.konfig()["order"]
        for zeilen in ([(70000, 1, 0), (99000, 99, 0)], [(70000, 2, 0), (71000, 40, 0), (60000, 5, 1)], [(72000, 3, 0)]):
            k, _ = kandidaten.bewerte(m, o, T, hat_verkauft=True, scan=dict(zeit=T, zeilen=zeilen))
            grenze, _ = kandidaten.kaufgrenze(m, k["wunsch"], o)
            self.assertEqual(pruefregel.kauf(zeilen, grenze, k["wunsch"], 10**9)[1:3], (k["menge"], k["einstand"]))
        m = ware(H=100)
        ab, hoch, leer = pruefregel.untergrenze(100, m["N"]), int(m["N"] * lager.OBERGRENZE_MIT_SCAN), int(m["N"] * rechnen.S_HOCH)
        for zeilen in ([(98000, 5, 0)], [(200000, 5, 0)], [(120000, 5, 0)], [(70000, 5, 0)], [(50000, 3, 1), (98000, 5, 0)], [(90000, 2, 1)], []):
            self.assertEqual(pruefregel.einstellen(zeilen, ab, hoch, leer)[0], lager.preisvorschlag(m, dict(zeit=T, zeilen=zeilen))[0], zeilen)

    def test_testfaelle_im_addon_sind_die_aus_python(self):
        self.assertEqual((QUELLE / "Testfaelle.lua").read_text(encoding="utf8"), pruefregel.testfaelle_lua())
        faelle = lua_tabelle.lies_globale(re.sub(r"(?m)^local .*$", "", pruefregel.testfaelle_lua()).replace("RH.testfaelle", "FAELLE"))["FAELLE"]
        self.assertEqual(len(faelle), len(pruefregel.FAELLE))
        self.assertEqual(faelle[1]["soll"], {"ok": True, "menge": 1, "summe": 70000})
        self.assertGreaterEqual(sum(1 for f in pruefregel.FAELLE if f["art"] == "kauf" and not pruefregel.soll(f)["ok"]), 3)


class LuaTest(unittest.TestCase):
    def dateien(self):
        return [QUELLE / n for n in addon_installation.toc_dateien()]

    def test_toc_und_dateien(self):
        namen = addon_installation.toc_dateien()
        self.assertNotIn("Daten.lua", namen)                             # VT1: die Liste des Programms liegt im Datenordner
        self.assertEqual(namen[0], "Kern.lua")
        self.assertEqual(sorted(namen + ["RobsHandel.toc"]), sorted(p.name for p in QUELLE.iterdir()))
        toc = (QUELLE / "RobsHandel.toc").read_text(encoding="utf8")
        self.assertIn("## Interface: 16001", toc)
        self.assertIn("## SavedVariables: RobsHandelDB", toc)
        # Der Datenordner wird vor dem Addon geladen (OptionalDeps) und hat dieselbe Interface-Zeile, sonst gilt er als veraltet.
        self.assertRegex(toc, r"(?m)^## OptionalDeps: .*\bRobsHandelDaten\b")
        daten_toc = (addon_installation.QUELLE_DATEN / "RobsHandelDaten.toc").read_text(encoding="utf8")
        self.assertEqual(re.findall(r"(?m)^## Interface: .*$", daten_toc), re.findall(r"(?m)^## Interface: .*$", toc))
        self.assertEqual(addon_installation.toc_dateien(addon_installation.QUELLE_DATEN, "RobsHandelDaten.toc"), ["Daten.lua"])
        self.assertNotRegex(daten_toc, r"(?m)^## (SavedVariables|Dependencies|RequiredDeps|LoadOnDemand)")
        self.assertEqual(sorted(p.name for p in addon_installation.QUELLE_DATEN.iterdir()), ["Daten.lua", "RobsHandelDaten.toc"])

    def test_bloecke_und_klammern_gehen_auf(self):
        for pfad in self.dateien():
            kern = ohne_text(pfad.read_text(encoding="utf8"))
            woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
            zahl = {w: woerter.count(w) for w in set(woerter)}
            self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0), pfad.name)
            self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0), pfad.name)
            self.assertEqual(zahl.get("do", 0), zahl.get("for", 0) + zahl.get("while", 0), pfad.name)
            self.assertEqual(zahl.get("repeat", 0), zahl.get("until", 0), pfad.name)
            for auf, zu in ("()", "{}", "[]"):
                self.assertEqual(kern.count(auf), kern.count(zu), "%s: %s%s" % (pfad.name, auf, zu))
            self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b", pfad.name)      # kein Lua 5.1

    def test_was_das_addon_ausloesen_darf(self):
        """Kein Kauf, keine Post, keine bewegten Items, keine nachgeahmten Eingaben. Einstellen und Abbrechen genau an einer Stelle, hinter den Sicherungen."""
        verboten = re.compile(
            r"C_AuctionHouse\s*\.\s*(PlaceBid|StartCommoditiesPurchase|ConfirmCommoditiesPurchase|ReplicateItems)\s*\("
            r"|\b(RunMacroText|RunMacro|SendChatMessage|SendMail|TakeInboxMoney|TakeInboxItem|AutoLootMailItem|DeleteInboxItem|PickupContainerItem|UseContainerItem|"
            r"BuyMerchantItem|SellCursorItem|ClickAuctionSellItemButton|StartAuction|PlaceAuctionBid|SetBinding|CreateMacro|EditMacro)\s*\(")
        ausloeser = re.compile(r"C_AuctionHouse\s*\.\s*(PostItem|PostCommodity|CancelAuction)\s*\(")
        for pfad in self.dateien():
            kern = ohne_text(pfad.read_text(encoding="utf8"))
            self.assertNotRegex(kern, verboten, pfad.name)
            if pfad.name != "AHAktion.lua":          # AHAktion: Einstellen/Abbrechen in GROB (Ein-Fenster-Plan; Fenster.lua entfiel mit Paket 5)
                self.assertNotRegex(kern, ausloeser, pfad.name)
        self.assertFalse((QUELLE / "Fenster.lua").exists())
        ah = ohne_text((QUELLE / "AHAktion.lua").read_text(encoding="utf8"))
        self.assertEqual(sorted(ausloeser.findall(ah)), ["CancelAuction", "PostCommodity", "PostItem"])       # je genau eine Stelle
        # Beide Einstell-Aufrufe stehen in AH.Einstellen, hinter Bereite; der Preis kommt aus dem Plan.
        stelle = ah[ah.index("function AH.Einstellen(plan)"):ah.index("\nend\n", ah.index("function AH.Einstellen(plan)"))]
        self.assertLess(stelle.index("local jetzt, grund = Bereite(plan.zeile)"), stelle.index("C_AuctionHouse.PostCommodity"))
        self.assertIn("C_AuctionHouse.PostCommodity(jetzt.ort, jetzt.code, jetzt.menge, jetzt.preis)", stelle)
        self.assertIn("C_AuctionHouse.PostItem(jetzt.ort, jetzt.code, 1, nil, jetzt.preis)", stelle)
        self.assertIn("if AH.laeuft or RH.offenePost then", stelle)
        bereite = ah[ah.index("local function Bereite(e)"):ah.index("function AH.BereiteEinstellen(zeile)")]
        for sicherung in ("AH.LISTE_HOECHSTENS", "AH.SCAN_HOECHSTENS", "scan.brauchbar", "RH.PreisZumEinstellen(scan.zeilen, e.ab, e.hoch, e.leer)",
                          "preis < e.ab or preis > e.hoch", "gebuehr ~= soll", "GetMoney() < gebuehr", "SchonEingestellt(e)", "e.scan == false"):
            self.assertIn(sicherung, bereite, sicherung)
        # Ausgeloest wird nur aus dem zweiten Klick: Einstellen braucht den Plan des ersten Klicks, CancelAuction die Frage davor.
        self.assertLess(stelle.index("b.plan ~= plan"), stelle.index("C_AuctionHouse.PostCommodity"))
        self.assertLess(stelle.index("AH.bestaetigung = nil"), stelle.index("C_AuctionHouse.PostCommodity"))      # verbraucht
        abbruch = ah[ah.index("function AH.Abbrechen(auktion)"):]
        self.assertLess(abbruch.index("if f and f.id == id and f.item == a.item and Jetzt() - f.um <= AH.BESTAETIGUNG then"),
                        abbruch.index("C_AuctionHouse.CancelAuction(id)"))
        alles = "".join(ohne_text(p.read_text(encoding="utf8")) for p in self.dateien())
        # "Im AH zeigen": eine Stelle in AHAktion.lua (RH.AH.Suche, Ein-Fenster-Plan), nur Anzeige (die im alten Fenster entfiel mit Paket 5)
        self.assertEqual(len(re.findall(r":SelectBrowseResult\s*\(", alles)), 1)
        self.assertEqual(len(re.findall(r"\bReloadUI\s*\(", alles)), 1)                             # nur der Knopf "Abgleichen"
        self.assertEqual(len(re.findall(r"SendSearchQuery\s*,", alles)), 1)                         # eine Stelle sucht, und nur lesend
        self.assertNotRegex(alles, r"\b(io|os|loadstring|dofile|require)\s*[.(]")
        for name in re.findall(r"\b([A-Z][A-Za-z]+DB)\b", alles):
            self.assertEqual(name, "RobsHandelDB")                                                  # schreibt nur in die eigenen SavedVariables

    def test_leiste_zeigt_nur_an(self):
        """Der Knopf fuer die Titan-Leiste: bringt keine Bibliothek mit, oeffnet nur Fenster und Menue, und das Menue ruft nur bekannte Befehle."""
        roh = (QUELLE / "Leiste.lua").read_text(encoding="utf8")
        kern = ohne_text(roh)
        self.assertIn('Bibliothek("LibDataBroker-1.1")', roh)
        self.assertIn("pcall(LibStub, name, true)", kern)                # fehlt die Bibliothek, gibt es keinen Knopf und keinen Fehler
        self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent")
        befehle = re.findall(r'Befehl\("(\w+)"\)', roh)
        self.assertEqual(befehle, ["test", "fehler", "erkundung", "runden", "status"])
        slash = (QUELLE / "Kern.lua").read_text(encoding="utf8")
        for b in befehle + ["menu"]:
            self.assertIn('text == "%s"' % b, slash, b)
        self.assertIn("function RH.Abgleichen()", slash)                   # seit Paket 5 in Kern.lua (Fenster.lua entfiel)
        self.assertIn("ReloadUI()", slash[slash.index("function RH.Abgleichen()"):slash.index("function RH.ZeigeFenster(")])
        toc = addon_installation.toc_dateien()
        self.assertNotIn("Fenster.lua", toc)
        self.assertLess(toc.index("Kern.lua"), toc.index("Leiste.lua"))
        # Linksklick oeffnet GROB am Einkauf, das Menue nur GROB (kein altes Fenster mehr).
        self.assertIn('RH.Sicher("GROB", RH.ZeigeFenster, "am_ah", "kaufen")', roh)
        self.assertNotIn("Fenster oeffnen", roh)
        self.assertIn("## OptionalDeps: Titan", (QUELLE / "RobsHandel.toc").read_text(encoding="utf8"))
        # der Zaehler fuer den Tooltip haengt an derselben Stelle, an der das Journal schreibt
        journal = (QUELLE / "Journal.lua").read_text(encoding="utf8")
        self.assertLess(journal.index("local function Zaehle(e, t)"), journal.index("local function Schreib(e, t)"))
        self.assertIn("Zaehle(e, t)", journal[journal.index("local function Schreib(e, t)"):])

    def test_laufende_runde_hat_die_grenzen_des_tools(self):
        """Die Anzeige der laufenden Runde im Spiel rechnet mit denselben Grenzen wie die Rundenbildung in Python und stoert das Aufzeichnen nie."""
        from handel.auswertung import journal as journal_py
        lua = (QUELLE / "Journal.lua").read_text(encoding="utf8")
        self.assertIn("local PAUSE = { angeln = %d, bergbau = %d }" % (journal_py.ANGEL_PAUSE, journal_py.BERGBAU_PAUSE), lua)
        self.assertIn("local ZURUECK = %d" % journal_py.RUECKKEHR, lua)
        self.assertIn("local FREMD = %d" % journal_py.WECHSEL, lua)
        self.assertIn('t.typ == "party" or t.typ == "raid"', lua)
        self.assertEqual(journal_py.INSTANZEN, ("party", "raid"))
        schreib = lua[lua.index("local function Schreib(e, t)"):]
        self.assertIn("pcall(Runde, e, t)", schreib[:schreib.index("db.nr = (db.nr or 0) + 1")])       # ein Fehler dort landet im Fehlerspeicher, die Zeile wird trotzdem geschrieben
        leiste = (QUELLE / "Leiste.lua").read_text(encoding="utf8")
        for name in ("RH.RundeLaeuft", "RH.RundeDauer", "RH.RundeWert"):
            self.assertIn("function %s(" % name, lua)
            self.assertIn(name, leiste)

    def test_gebuehr_im_addon_wie_in_python(self):
        """Die Formel, gegen die das Addon vor dem Einstellen prueft, ist dieselbe wie rechnen.gebuehr."""
        ah = (QUELLE / "AHAktion.lua").read_text(encoding="utf8")          # seit Paket 5 die einzige Stelle (Fenster.lua entfiel)
        self.assertIn("math.max(1, math.floor((e.haendler or 0) * menge * e.stunden * 25 / 1000))", ah)
        self.assertIn("local LAUFZEIT = { [2] = 1, [8] = 2, [24] = 3 }", ah)
        import math
        for h, m, s in ((27396, 1, 2), (12651, 1, 2), (400, 1, 2), (115, 1, 2), (46823, 1, 2), (250, 20, 24), (0, 5, 8), (6, 20, 24), (10000, 1, 8)):
            self.assertEqual(max(1, math.floor(h * m * s * 25 / 1000)), rechnen.gebuehr(h, m, s))


class SchrankeUndKopierschrittTest(unittest.TestCase):
    def setUp(self):
        self.ordner = hilfe.neuer_ordner("addon")
        self.k = konfig_mit_spiel(self.ordner)
        self.ziel = self.k.addon_ordner
        self.quelle = hilfe.addon_momentaufnahme(self, self.ordner)      # nicht addon\RobsHandel selbst: parallele Aenderungen

    def tearDown(self):
        shutil.rmtree(self.ordner, ignore_errors=True)

    def test_schranke_nur_der_eine_ordner(self):
        addons = self.ziel.parent
        for fremd in (addons / "ClaudeExport", addons / "TradeSkillMaster_AppHelper", addons, addons / "RobsHandel" / "Unterordner", self.ordner / "RobsHandel",
                      Path(r"C:\Program Files (x86)\World of Warcraft\_forever_\WTF")):
            with self.assertRaises(schranke.SchreibSperre, msg=str(fremd)):
                schranke.schreibe_addon_daten(fremd, b"x", anlegen=True)
            with self.assertRaises(schranke.SchreibSperre, msg=str(fremd)):
                schranke.installiere_addon_datei(fremd, "Kern.lua", b"x", ["Kern.lua"])
        with self.assertRaises(schranke.SchreibSperre):
            schranke.schreibe_addon_daten(self.ziel, b"x")                                          # der Ordner fehlt: das laufende Tool legt ihn nicht an
        self.assertFalse(self.ziel.exists())
        for name in ("Daten.lua", "Daten.lua.neu", "..\\ClaudeExport\\ClaudeExport.lua", "../x.lua", "boese.exe", "Fremd.lua", "Unter/Kern.lua"):
            with self.assertRaises(schranke.SchreibSperre, msg=name):
                schranke.installiere_addon_datei(self.ziel, name, b"x", ["Kern.lua", "..\\ClaudeExport\\ClaudeExport.lua", "boese.exe", "Unter/Kern.lua"])
        for name in ("Daten.lua", "..\\x.lua"):
            with self.assertRaises(schranke.SchreibSperre, msg=name):
                schranke.entferne_addon_datei(self.ziel, name) if name == "Daten.lua" else schranke.installiere_addon_datei(self.ziel, name, b"", [name])
        self.assertEqual(list(self.ziel.parent.iterdir()), [])
        with self.assertRaises(schranke.SchreibSperre):
            schranke.erlaubt(self.k.addon_ordner / "Daten.lua") if "tmp" not in str(self.ziel) else schranke.erlaubt(r"C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\RobsHandel\Daten.lua")

    @MIT_DATENORDNER
    def test_kopierschritt(self):
        daten_ziel, daten_quelle = self.k.addon_daten_ordner, addon_installation.QUELLE_DATEN
        plan = addon_installation.plane(self.k)
        self.assertIsNone(plan["fehler"])
        self.assertEqual(len(plan["kopieren"]), len(addon_installation.toc_dateien()) + 1)  # die TOC selbst und jede Datei daraus
        self.assertEqual(plan["daten_kopieren"], [("RobsHandelDaten.toc", "neu")])
        self.assertTrue(plan["daten_anlegen"] and plan["neustart"])
        self.assertFalse(plan["daten_uebernehmen"] or plan["alte_daten"])
        self.assertFalse(self.ziel.exists() or daten_ziel.exists())                                # die Vorschau legt nichts an
        addon_installation.installiere(self.k, jetzt=T, wow_laeuft=False)
        for name in ["RobsHandel.toc"] + addon_installation.toc_dateien():
            self.assertEqual((self.ziel / name).read_bytes(), (self.quelle / name).read_bytes().replace(b"\r\n", b"\n"), name)
        for name in ("RobsHandelDaten.toc", "Daten.lua"):
            self.assertEqual((daten_ziel / name).read_bytes(), (daten_quelle / name).read_bytes().replace(b"\r\n", b"\n"), name)
        self.assertFalse((self.ziel / "Daten.lua").exists())                                       # VT1: keine Daten.lua mehr im Addon-Ordner
        (self.ziel / "RobsHandel.toc").write_bytes((self.ziel / "RobsHandel.toc").read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(addon_installation.plane(self.k)["kopieren"], [])                         # andere Zeilenenden sind keine Aenderung
        self.assertEqual(sorted(p.name for p in self.ziel.iterdir()), sorted(p.name for p in self.quelle.iterdir()))
        self.assertEqual(sorted(p.name for p in daten_ziel.iterdir()), ["Daten.lua", "RobsHandelDaten.toc"])
        protokoll = json.loads((self.ordner / "addon_installation.json").read_text(encoding="utf8"))
        self.assertEqual((len(protokoll), protokoll[0]["zeit"], len(protokoll[0]["dateien"])), (1, T, len(addon_installation.toc_dateien()) + 1))
        self.assertEqual((protokoll[0]["daten_kopiert"], protokoll[0]["daten_uebernommen"]), (["RobsHandelDaten.toc"], False))
        # Zweiter Lauf: nichts zu tun, und die Liste des Programms bleibt unberuehrt.
        schranke.schreibe_datenordner(daten_ziel, "Daten.lua", b"RobsHandelDaten = { schema = 2, erzeugt = 5 }\n")
        plan = addon_installation.installiere(self.k, wow_laeuft=False)
        self.assertEqual((plan["kopieren"], plan["daten_kopieren"], plan["daten_anlegen"], plan["daten_uebernehmen"], plan["neustart"]), ([], [], False, False, False))
        self.assertIn(b"erzeugt = 5", (daten_ziel / "Daten.lua").read_bytes())
        self.assertFalse((daten_ziel / "Daten.lua.neu").exists())
        # Eine geaenderte Datei: /reload genuegt.
        (self.ziel / "Kern.lua").write_bytes(b"-- alt\n")
        plan = addon_installation.plane(self.k)
        self.assertEqual((plan["kopieren"], plan["neustart"]), ([("Kern.lua", "geändert")], False))
        # Nur die Versionszeile der TOC anders: /reload genuegt; eine andere Dateiliste verlangt den Neustart.
        toc = (self.ziel / "RobsHandel.toc").read_bytes()
        (self.ziel / "RobsHandel.toc").write_bytes(toc.replace(b"## Version: ", b"## Version: 0.0.0-alt-"))
        plan = addon_installation.plane(self.k)
        self.assertIn(("RobsHandel.toc", "geändert"), plan["kopieren"])
        self.assertFalse(plan["neustart"])
        (self.ziel / "RobsHandel.toc").write_bytes(toc.replace(b"Kern.lua", b"KernAlt.lua"))
        self.assertTrue(addon_installation.plane(self.k)["neustart"])

    @MIT_DATENORDNER
    def test_unbekanntes_im_ziel_bricht_ab(self):
        addon_installation.installiere(self.k, wow_laeuft=False)
        (self.ziel / "Fremd.lua").write_bytes(b"-- nicht von uns\n")
        (self.ziel / "Kern.lua").write_bytes(b"-- alt\n")
        plan = addon_installation.installiere(self.k, wow_laeuft=False)
        self.assertIn("Fremd.lua", plan["fehler"])
        self.assertEqual((self.ziel / "Kern.lua").read_bytes(), b"-- alt\n")                        # nichts veraendert
        self.assertTrue((self.ziel / "Fremd.lua").exists())

    @MIT_DATENORDNER
    def test_entfernt_nur_was_er_selbst_hingelegt_hat(self):
        quelle = self.ordner / "quelle" / "RobsHandel"
        shutil.copytree(QUELLE, quelle)
        addon_installation.installiere(self.k, quelle, wow_laeuft=False)
        toc = quelle / "RobsHandel.toc"
        toc.write_text(toc.read_text(encoding="utf8").replace("Tooltip.lua\n", ""), encoding="utf8")
        (quelle / "Tooltip.lua").unlink()
        plan = addon_installation.installiere(self.k, quelle, wow_laeuft=False)
        self.assertEqual(plan["entfernen"], ["Tooltip.lua"])
        self.assertFalse((self.ziel / "Tooltip.lua").exists())
        self.assertTrue((self.k.addon_daten_ordner / "Daten.lua").exists())

    def test_ohne_schranke_fuer_den_datenordner_bleibt_alles_wie_es_ist(self):
        """Solange die Schreibschranke den Datenordner nicht kennt, bricht der Kopierschritt ab, bevor er etwas veraendert."""
        with mock.patch.object(addon_installation, "schranke_kennt_datenordner", return_value=False):
            plan = addon_installation.installiere(self.k, wow_laeuft=False)
        self.assertIn("Schreibschranke", plan["fehler"])
        self.assertEqual(list(self.ziel.parent.iterdir()), [])

    def test_ohne_addons_ordner(self):
        shutil.rmtree(self.ziel.parent)
        self.assertIn("gibt es nicht", addon_installation.installiere(self.k)["fehler"])


SV = '''
RobsHandelDB = {
["schema"] = 1,
["version"] = "0.5.0",
["nr"] = 7,
["eintraege"] = {
{ ["nr"] = 1, ["art"] = "selbsttest", ["zeit"] = %(t)d, ["char"] = "Lager Dienst", ["version"] = "0.5.0", ["client"] = "1.16.1 71139", ["projekt"] = 99,
  ["funktionen"] = { "SendSearchQuery", "MakeItemKey" }, ["fehlend"] = { "ReplicateItems" }, ["ereignisseUnbekannt"] = {}, ["gebuehren"] = 2 },
{ ["nr"] = 2, ["art"] = "gebuehr", ["zeit"] = %(t)d, ["char"] = "Lager Dienst", ["item"] = 10620, ["menge"] = 20, ["haendler"] = 250, ["d1"] = 250, ["d2"] = 1000, ["d3"] = 3000 },
{ ["nr"] = 3, ["art"] = "gebuehr", ["zeit"] = %(t)d, ["char"] = "Lager Dienst", ["item"] = 12360, ["menge"] = 1, ["haendler"] = 5000, ["d1"] = 250, ["d2"] = 1000, ["d3"] = 2999 },
{ ["nr"] = 4, ["art"] = "scan", ["zeit"] = %(t)d, ["char"] = "Lager Dienst", ["item"] = 10620, ["ware"] = 1, ["voll"] = 1, ["anzahl"] = 2, ["dauer"] = 412,
  ["zeilen"] = { { ["p"] = 1600, ["m"] = 40, ["e"] = 0 }, { ["p"] = 1800, ["m"] = 200, ["e"] = 1 } } },
{ ["nr"] = 5, ["art"] = "scan", ["zeit"] = %(t)d, ["char"] = "Lager Dienst", ["item"] = 12360, ["ware"] = 0, ["voll"] = 0, ["anzahl"] = 0, ["dauer"] = 5000, ["zeilen"] = {}, ["grund"] = "keine Antwort in 5 s" },
{ ["nr"] = 6, ["art"] = "rechnung", ["zeit"] = %(t)d, ["char"] = "Lager Dienst", ["rolle"] = "seller", ["name"] = "Thorium Bar", ["gebot"] = 0, ["sofort"] = 20000, ["einstell"] = 60,
  ["provision"] = 1000, ["geld"] = 19060, ["tage"] = 29.9 },
{ ["nr"] = 7, ["art"] = "besuch", ["zeit"] = %(t)d, ["char"] = "Lager Dienst", ["ort"] = "ah", ["sekunden"] = 95 },
},
%(fehler)s
}
'''


class EinlesenUndExportTest(unittest.TestCase):
    def setUp(self):
        self.con, _, self.ordner = hilfe.neue_db("addonsv")
        self.k = konfig_mit_spiel(self.ordner)
        hilfe.einlesen(self.con, self.k, T)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def lies(self, fehler="", jetzt=T + 60):
        text = SV % dict(t=T + 30, fehler=fehler)
        return addon.verarbeite(self.con, self.k, hilfe.gelesen(text.encode("utf8"), jetzt), jetzt=jetzt, pfad="r")

    def test_einlesen(self):
        e = self.lies()
        self.assertEqual(e["ergebnis"], "ok")
        self.assertIn("7 neue Einträge, davon 1 vollständige Scans", e["hinweis"])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM addon_eintrag").fetchone()[0], 7)
        self.assertEqual([tuple(z) for z in self.con.execute("SELECT s.item, s.quelle, z.preis, z.menge, z.eigene FROM scan s JOIN scan_zeile z ON z.scan_id=s.id ORDER BY z.lfd")],
                         [("i:10620", "addon", 1600, 40, 0), ("i:10620", "addon", 1800, 200, 1)])   # der unvollstaendige Scan bestaetigt nichts
        self.assertEqual(self.con.execute("SELECT wert FROM meta WHERE schluessel='addon_quittung'").fetchone()[0], "7")
        # Einzelstuecke: nur mit Kennzeichen pv = 2 (Preis je Stueck) und mindestens einer Zeile.
        self.assertTrue(addon.scan_gilt(dict(voll=1, item=1, ware=0, pv=2, zeilen=[dict(p=21999, m=8, e=0)])))
        self.assertFalse(addon.scan_gilt(dict(voll=1, item=1, ware=0, zeilen=[dict(p=2749, m=8, e=0)])))      # vor 0.5.4: Preis falsch geteilt
        self.assertFalse(addon.scan_gilt(dict(voll=1, item=1, ware=0, pv=2, zeilen=[])))                     # Variante: die Suche findet nichts
        self.assertFalse(addon.scan_gilt(dict(voll=0, item=1, ware=1, zeilen=[dict(p=1, m=1, e=0)])))
        self.assertTrue(addon.scan_gilt(dict(voll=1, item=1, ware=1, zeilen=[])))                            # Stapelware ohne Angebot ist eine Aussage
        # Der Scan wirkt wie eine Handeingabe: ein Kupfer unter dem billigsten fremden Angebot.
        erz = {p["item"]: p for p in lager.lagerliste(self.con, self.k, T + 120)[1]}["i:10620"]
        self.assertEqual((erz["aktion"], erz["preis"]), ("ah", 1599))
        # Dieselben Eintraege in einer neuen Fassung der Datei: keine Dubletten.
        self.assertIn("0 neue Einträge", self.lies('["fehler"] = {},', T + 90)["hinweis"])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM addon_eintrag").fetchone()[0], 7)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM scan").fetchone()[0], 1)

    def test_messungen(self):
        self.lies()
        g = addon.gebuehren_pruefung(self.con)
        self.assertEqual((g["geprueft"], g["stimmt"], len(g["abweichend"])), (2, 1, 1))
        self.assertEqual((g["abweichend"][0]["ist"], g["abweichend"][0]["soll"]), ((250, 1000, 2999), (250, 1000, 3000)))
        r = addon.rechnungen(self.con)
        self.assertEqual((len(r), r[0]["provision_prozent"], r[0]["gebuehr_zurueck"]), (1, 5.0, True))
        u = addon.uebersicht(self.con, self.k)
        self.assertEqual((u["installiert"], u["selbsttest"]["fehlend"], u["zahlen"]["scan"]), (False, ["ReplicateItems"], 2))
        html = analyseseiten.seite_system(self.con, self.k, T + 200, None, "addon", {})          # seit D-1 System › Addon
        for teil in ("Selbsttest", "es fehlen: ReplicateItems", "bei 1 von 2 Items", "die Einstellgebühr kam bei 1 zurück", "5,00"):
            self.assertIn(teil, html)

    def test_besuche(self):
        """Aufenthalte mit hoechstens zehn Minuten Abstand sind ein Besuch; Einstellungen darin werden zugeordnet."""
        import json as js
        with self.con:
            def eintrag(nr, art, zeit, **inhalt):
                self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (?,?,?,?,?,?)", (nr, art, zeit, "Tom Eiche", js.dumps(inhalt), zeit))
            eintrag(101, "besuch", T + 300, ort="ah", sekunden=120)                 # Besuch 1: 16:58 bis 17:05
            eintrag(102, "besuch", T + 420, ort="post", sekunden=60)
            eintrag(103, "einstellung", T + 250, item=10620, laufzeit=2, menge=16, stueck=967, sofort=15472, abgebucht=800, goldVorher=5000)
            eintrag(104, "besuch", T + 5000, ort="ah", sekunden=90, offen=1)        # Besuch 2, mehr als zehn Minuten spaeter
            eintrag(105, "besuch", T + 9000, ort="ah", sekunden=5)                  # zu kurz fuer die Kennzahlen
        b = addon.besuche(self.con)
        self.assertEqual(len(b), 3)
        erster = b[-1]
        self.assertEqual((erster["ah"], erster["post"], erster["aufenthalte"], erster["einstellungen"], erster["stueck"], erster["gebuehren"], erster["wert"]),
                         (120, 60, 2, 1, 16, 800, 16 * 967))
        z = addon.besuchszeiten(self.con)
        self.assertEqual((z["besuche"], z["mit_einstellungen"], z["einstellungen"]), (2, 1, 1))
        self.assertAlmostEqual(z["minuten_je_einstellung"], 3.0)
        html = analyseseiten.seite_analysen(self.con, self.k, T + 9100, None, "bilanz", {})        # seit D-1 unter Analysen › Bilanz
        self.assertIn("vom Addon gemessen", html)
        self.assertIn("3,0 Minuten je Einstellung", html)
        fenster_lua = (QUELLE / "Messung.lua").read_text(encoding="utf8")
        self.assertIn('RH.Bei("PLAYER_LOGOUT"', fenster_lua)                        # Besuchszeit geht bei "Abgleichen" nicht verloren

    def test_lua_fehler_und_kaputte_datei(self):
        self.lies('["fehler"] = { { ["zeit"] = 1, ["was"] = "Zeichne", ["text"] = "attempt to index a nil value" } },')
        self.assertIn("attempt to index", self.con.execute("SELECT text FROM zustand WHERE quelle='addon' ORDER BY id DESC").fetchone()[0])
        self.assertEqual(addon.verarbeite(self.con, self.k, hilfe.gelesen(b"RobsHandelDB = {", T), jetzt=T, pfad="r")["ergebnis"], "abgewiesen")
        self.assertEqual(addon.verarbeite(self.con, self.k, hilfe.gelesen(b"Anderes = {}\n", T), jetzt=T, pfad="r")["ergebnis"], "abgewiesen")

    def test_daten_lua(self):
        d = addon_export.baue(self.con, self.k, T)
        text = addon_export.als_lua(d)
        zurueck = lua_tabelle.lies_globale(text)["RobsHandelDaten"]
        self.assertEqual((zurueck["schema"], zurueck["erzeugt"], zurueck["quittung"]), (2, T, 0))
        liste = list(zurueck["empfehlungen"].values())
        self.assertEqual(len(liste), len(d["empfehlungen"]))
        einstellen = [e for e in liste if e["aktion"] == "einstellen"]
        self.assertTrue(einstellen)
        self.assertEqual({e["aktion"] for e in liste} - {"einstellen", "probe", "pruefen"}, set())  # es gibt keine Aktion "kaufen"
        for e in einstellen:
            self.assertLessEqual(e["ab"], e["hoch"])
            self.assertIn(e["charakter"], ("Lager Dienst", "Tom Eiche", "Tom Eichenlaub"))
            self.assertIn(e["stunden"], (2, 8, 24))
        self.assertTrue(all(isinstance(k, int) and ("n" not in v or v["ab"] <= v["n"] * 1.2) for k, v in zurueck["tooltip"].items()))
        # Das Urteil je Item fuer den Tooltip: jedes Item im Lager mit einer Regel traegt u (und kennt das Addon), dazu Grund und, wo es eine gibt, die Zahl.
        markt, posten = lager.lagerliste(self.con, self.k, T)
        urteil = addon_export.urteile(self.con, self.k, markt, posten)
        tooltip_lua = (QUELLE / "Tooltip.lua").read_text(encoding="utf8")
        bekannt = set(re.findall(r"(?m)^  (\w+)\s+= \{ \"", tooltip_lua))
        self.assertEqual(bekannt, {"raid", "behalten", "zutat", "schmieden", "verkaufen", "pruefen", "lagern", "sammeln", "haendler"})
        self.assertTrue(urteil)
        for nummer, x in urteil.items():
            self.assertIn(x["u"], bekannt)
            self.assertTrue(x["w"] and len(x["w"]) <= 60, x)
            self.assertEqual(zurueck["tooltip"][nummer]["u"], x["u"])
        je_item = {addon_export._nummer(p["item"]): p for p in posten}
        for nummer, x in urteil.items():
            p = je_item[nummer]
            if x["u"] == "haendler":
                self.assertIn(p["aktion"], ("haendler", "haendler_oder_behalten"))
                self.assertEqual(x.get("z"), p["H"] or None)                # die Zahl ist der Haendlerpreis je Stueck
            elif x["u"] == "verkaufen":
                self.assertEqual((p["aktion"], x["z"]), ("ah", p["preis"]))
        self.assertIn("haendler", {x["u"] for x in urteil.values()})
        self.assertFalse(any(p["aktion"] == "pruefen" and addon_export._nummer(p["item"]) in urteil for p in posten))       # ohne Daten kein Urteil
        self.assertIn('"probe" heisst: nur nachsehen, nicht kaufen', text)
        self.assertEqual(addon_export._lua({"name": 'Ogre "Tannin" \x07x', 1: [1, 2]}).count("\\x"), 0)
        self.assertEqual(lua_tabelle.lies_globale("X = " + addon_export._lua({"n": 'a"b\\c'}))["X"]["n"], 'a"b\\c')
        # Ohne installiertes Addon schreibt das Programm nichts in den Spielordner.
        self.assertIsNone(addon_export.schreibe(self.con, self.k, T))
        self.assertFalse(self.k.addon_ordner.exists() or self.k.addon_daten_ordner.exists())
        if not addon_installation.schranke_kennt_datenordner():
            self.skipTest("Schreibschranke kennt den Datenordner noch nicht (VT1)")
        addon_installation.installiere(self.k, wow_laeuft=False)
        self.lies()
        pfad = addon_export.schreibe(self.con, self.k, T + 100)
        self.assertEqual(pfad, self.k.addon_daten_ordner.resolve() / "Daten.lua")                  # VT1: in den Datenordner
        geschrieben = lua_tabelle.lies_datei_bytes(pfad.read_bytes())["RobsHandelDaten"]
        self.assertEqual((geschrieben["quittung"], geschrieben["erzeugt"]), (7, T + 100))           # das Addon darf bis Nummer 7 loeschen
        self.assertFalse((self.k.addon_daten_ordner / "Daten.lua.neu").exists())
        self.assertFalse((self.k.addon_ordner / "Daten.lua").exists())


if __name__ == "__main__":
    unittest.main()
