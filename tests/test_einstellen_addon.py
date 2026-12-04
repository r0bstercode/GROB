"""Liste "Einstellen" im Addon (0.22.0): Orte je Zeile und die bekannten Items je Charakter in Daten.lua, und wie das Addon
sie liest. Taschen zuerst, Bank und Post grau danach, Eingestelltes live erledigt am Ende, neu Gecraftetes als stille Zeilen
"neu: /reload". Das Addon zeigt nur an; eingestellt wird weiter nur ueber Bereite und StelleEin (Plan.md 10.4)."""

import re
import unittest

from handel import addon_export, addon_installation
from handel.sammler import lua_tabelle, preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_addon import QUELLE, T, konfig_mit_spiel, ohne_text
from tests.test_auftraege_addon import als_liste

ORTE = {"t", "b", "p", "x", "bei"}


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.con, _, self.ordner = hilfe.neue_db("einstellen_addon")
        self.k = konfig_mit_spiel(self.ordner)
        hilfe.einlesen(self.con, self.k, T)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_orte_der_zeile(self):
        p = dict(orte={("Tom Eiche-PvP", "tasche"): 3, ("Tom Eiche-PvP", "bank"): 7, ("Tom Eiche-PvP", "post"): 1,
                       ("Lager Dienst-PvP", "bank"): 5, ("Lager Dienst-PvP", "post"): 2, ("Tom Eichenlaub-PvP", "tasche"): 6, ("Leer-PvP", "bank"): 0})
        self.assertEqual(addon_export.orte_der_zeile(p, "Tom Eiche-PvP"), dict(t=3, b=7, p=1, x=13, bei="Lager Dienst"))
        self.assertEqual(addon_export.orte_der_zeile(dict(orte={}), "Tom Eiche-PvP"), dict(t=0, b=0, p=0, x=0, bei=""))
        self.assertEqual(addon_export.orte_der_zeile(dict(), "X"), dict(t=0, b=0, p=0, x=0, bei=""))
        # Gleichstand: der Name, der zuerst kommt; Unsinn zaehlt 0.
        p = dict(orte={("B-R", "bank"): 2, ("A-R", "post"): 2, ("Ich-R", "tasche"): None})
        self.assertEqual(addon_export.orte_der_zeile(p, "Ich-R"), dict(t=0, b=0, p=0, x=4, bei="A"))

    def test_bekannte_items(self):
        posten = [dict(item="i:5", orte={("Tom Eiche-PvP", "tasche"): 2, ("Lager Dienst-PvP", "bank"): 0}),
                  dict(item="i:7::1:2", orte={("Tom Eiche-PvP", "post"): 1}),
                  dict(item="i:3", orte={("Tom Eiche-PvP", "bank"): 4, ("Lager Dienst-PvP", "post"): 1}),
                  dict(item="x:9", orte={("Tom Eiche-PvP", "tasche"): 1}), dict(item=None, orte={}), dict(item="i:11")]
        self.assertEqual(addon_export.bekannte_items(posten), [dict(n="Lager Dienst", ids=[3]), dict(n="Tom Eiche", ids=[3, 5, 7])])
        self.assertEqual(addon_export.bekannte_items([]), [])
        self.assertEqual(addon_export.bekannte_items(None), [])                    # Fehler: leere Liste, kein Abbruch

    def test_zeilen_und_bekannt_in_daten_lua(self):
        from handel.auswertung import lager
        _, posten = lager.lagerliste(self.con, self.k, T)
        je_name = {p["name"]: p for p in posten}
        d = addon_export.baue(self.con, self.k, T)
        zeilen = [e for e in d["empfehlungen"] if e["aktion"] == "einstellen"]
        self.assertTrue(zeilen, "die Testdaten sollten mindestens eine Zeile einstellen ergeben")
        for e in zeilen:
            self.assertLessEqual(ORTE, set(e), e)
            for k in ("t", "b", "p", "x"):
                self.assertIsInstance(e[k], int, k)
                self.assertGreaterEqual(e[k], 0, k)
            self.assertIsInstance(e["bei"], str)
            p = je_name[e["name"]]
            eigen = {o: n for (c, o), n in p["orte"].items() if c.split("-")[0] == e["charakter"]}
            self.assertEqual((e["t"], e["b"], e["p"]), (eigen.get("tasche", 0), eigen.get("bank", 0), eigen.get("post", 0)))
            self.assertGreaterEqual(e["t"] + e["b"] + e["p"], e["menge"])         # die Zeile geht an den, der es hat
        # bekannt: je Charakter (ohne Realm) die Items seiner letzten Aufnahme; jede Zeile "einstellen" ist darin.
        bekannt = {b["n"]: set(b["ids"]) for b in d["bekannt"]}
        self.assertTrue(bekannt)
        for b in d["bekannt"]:
            self.assertEqual(set(b), {"n", "ids"})
            self.assertNotIn("-", b["n"])
            self.assertEqual(b["ids"], sorted(set(b["ids"])))
        for e in zeilen:
            self.assertIn(e["item"], bekannt[e["charakter"]])
        # Daten.lua liest sich mit dem eigenen Leser und ergibt dieselben Werte.
        zurueck = lua_tabelle.lies_globale(addon_export.als_lua(d))["RobsHandelDaten"]
        self.assertEqual(als_liste(zurueck["bekannt"]), d["bekannt"])
        liste = als_liste(zurueck["empfehlungen"])
        for e in liste:
            if e["aktion"] == "einstellen":
                original = next(z for z in zeilen if z["id"] == e["id"])
                self.assertEqual({k: e[k] for k in ORTE}, {k: original[k] for k in ORTE})
        # Die alten Felder einer Zeile bleiben, wie das Addon sie liest.
        for e in zeilen:
            for k in ("id", "aktion", "item", "name", "charakter", "menge", "preis", "ab", "hoch", "leer", "stunden", "gebuehr", "haendler", "scan"):
                self.assertIn(k, e, k)


def _funktion(kern, kopf, naechste):
    return kern[kern.index(kopf):kern.index(naechste, kern.index(kopf) + len(kopf))]


class LuaEinstellenTest(unittest.TestCase):
    """Seit Paket 5 (Fenster.lua entfiel) zeigt GROB > Am AH > Verkaufen (GrobAH.lua) die Liste "Einstellen"; eingestellt wird nur
    ueber RH.AH.BereiteEinstellen / RH.AH.Einstellen (AHAktion.lua). Die stillen Zeilen "neu: /reload" (NeuInTaschen aus
    RH.daten.bekannt) und das Neuzeichnen im 5-s-Takt gab es nur im alten Fenster; sie entfielen ohne Gegenstueck."""

    def roh(self, name):
        return (QUELLE / name).read_text(encoding="utf8")

    def setUp(self):
        self.ah = self.roh("GrobAH.lua")
        self.kern = ohne_text(self.ah)

    def test_funktionen_und_reihenfolge(self):
        k = self.kern
        for name, vorher in (("TaschenZahl", "local function EinstellZeilen()"), ("SchonEingestellt", "local function EinstellZeilen()"),
                             ("EinstellZeilen", "local function ZeichneVerkaufen(v)"), ("Bereite", "local function ZeichnePanelVerkauf(v, gewaehlt)")):
            self.assertLess(k.index("local function %s(" % name), k.index(vorher), name)
            self.assertEqual(k.count("local function %s(" % name), 1, name)
        # Taschen zuerst, dann woanders, dann fertig; geordnet wird in EinstellZeilen, Zeichnen liest diese Reihenfolge.
        liste = _funktion(self.ah, "local function EinstellZeilen()", "local function Besuch()")
        self.assertIn("local gruppen = { {}, {}, {} }", liste)
        for art, gruppe in (("fertig", 3), ("taschen", 1), ("woanders", 2)):
            self.assertRegex(liste, r'lage\.art = "%s"\n\s*table\.insert\(gruppen\[%d\], lage\)' % (art, gruppe), art)
        self.assertLess(liste.index("schon >= (tonumber(e.menge) or 1)"), liste.index("taschen == nil or taschen > 0"))   # erledigt zuerst geprueft
        self.assertIn("local liste = EinstellZeilen()", _funktion(k, "local function ZeichneVerkaufen(v)", "local function Auktionen()"))

    def test_lage_liest_nil_sicher_mit_rueckfall(self):
        zeichne = _funktion(self.ah, "local function ZeichneVerkaufen(v)", "local function Auktionen()")
        # Felder der Zeile: fehlen sie (alte Daten.lua), gilt 0 bzw. kein Name; die Taschen zaehlt der Client.
        for teil in ("(tonumber(e.b) or 0) > 0", "(tonumber(e.p) or 0) > 0", "Text(e.bei)"):
            self.assertIn(teil, zeichne, teil)
        self.assertNotRegex(ohne_text(zeichne), r"\be\.(b|p|t|x)\s*[<>=+-]")             # nie ungeprueft gerechnet
        zahl = _funktion(self.ah, "local function TaschenZahl(item)", "local function SchonEingestellt(e)")
        for teil in ("(C_Item and C_Item.GetItemCount) or GetItemCount", "pcall(zaehle, item)", 'if type(zaehle) ~= "function" or not item then'):
            self.assertIn(teil, zahl, teil)
        # Ohne Zaehlfunktion bleibt die Zeile in "taschen" (ohne Zahl).
        self.assertIn("taschen == nil or taschen > 0", _funktion(self.ah, "local function EinstellZeilen()", "local function Besuch()"))
        liste = _funktion(self.ah, "local function EinstellZeilen()", "local function Besuch()")
        self.assertIn('local liste = GB.Daten("empfehlungen")', liste)
        self.assertIn('if type(liste) ~= "table" then', liste)
        schon = _funktion(self.ah, "local function SchonEingestellt(e)", "local function EinstellZeilen()")
        self.assertIn('type(db) == "table" and type(db.zustand) == "table" and e.id ~= nil', schon)
        for pfad in QUELLE.glob("*.lua"):
            for z in ohne_text(pfad.read_text(encoding="utf8")).splitlines():
                if re.search(r"RH\.daten\.bekannt\b", z):
                    self.assertIn("RH.daten and", z, "%s: %s" % (pfad.name, z.strip()))
        # PlatzInfo liefert gebunden als dritten Wert; die alten Aufrufe nehmen weiter zwei.
        self.assertIn("return info.itemID, info.stackCount or 1, info.isBound", self.roh("Messung.lua"))

    def test_nur_anzeige_keine_neue_api_kein_takt(self):
        k = self.kern
        neu = (_funktion(k, "local function TaschenZahl(item)", "local function Besuch()")
               + _funktion(k, "local function ZeichneVerkaufen(v)", "local function Auktionen()"))
        self.assertNotRegex(neu, r"C_AuctionHouse|StarteScan|SendSearchQuery|RH\.Spaeter|C_Timer|OnUpdate|SetScript|RegisterEvent|PostItem|PostCommodity")
        self.assertNotRegex(k, r"C_AuctionHouse\s*\.\s*(PostItem|PostCommodity|CancelAuction)")   # GROB ruft nur RH.AH
        # Nur Spielfunktionen, die das Addon schon vorher benutzt hat.
        api = set(re.findall(r"\b(C_\w+\.\w+|Get\w+)\b", neu))
        self.assertLessEqual(api, {"C_Item.GetItemCount", "GetItemCount", "C_Item.GetItemInfoInstant", "GetItemInfoInstant", "C_Item.GetItemQualityByID"})
        for name in api:
            self.assertIn(name, ohne_text(self.roh("Journal.lua")), name)
        # Kein Takt: OnUpdate nur in Kern.lua.
        self.assertEqual(sorted(p.name for p in QUELLE.glob("*.lua") if re.search(r'SetScript\(\s*"OnUpdate"', p.read_text(encoding="utf8"))), ["Kern.lua"])
        # Eingestellt wird nur ueber RH.AH (erster Klick BereiteEinstellen, zweiter Einstellen), je genau eine Stelle in GROB.
        self.assertEqual(len(re.findall(r"RH\.AH\.Einstellen\(", k)), 1)
        self.assertEqual(len(re.findall(r"RH\.AH\.BereiteEinstellen\(", k)), 1)
        # Die Sicherungen beim Einstellen bleiben, wie sie waren (jetzt in AHAktion.lua).
        ah = ohne_text(self.roh("AHAktion.lua"))
        bereite = _funktion(ah, "local function Bereite(e)", "function AH.BereiteEinstellen(zeile)")
        for teil in ("local fund, vorhanden = FindeInTaschen(item)", "local eingestellt = SchonEingestellt(e)",
                     "local rest = (e.menge or 0) - eingestellt", "local menge = math.min(rest, frei)"):
            self.assertIn(teil, bereite, teil)

    def test_version_dateien_bloecke(self):
        self.assertIn('RH.version = "0.38.0"', self.roh("Kern.lua"))
        dateien = list(QUELLE.glob("*.lua"))
        self.assertEqual(sorted(p.name for p in dateien), sorted(n for n in addon_installation.toc_dateien() if n.endswith(".lua")))   # keine neue Lua-Datei
        verboten = re.compile(
            r"\b(PlaceBid|StartCommoditiesPurchase|ConfirmCommoditiesPurchase|PlaceAuctionBid|BuyMerchantItem|RunMacroText|RunMacro|SendChatMessage|CreateMacro|"
            r"PickupContainerItem|UseContainerItem|TakeInboxItem|SendMail)\s*\("
            r"|\b(?!GetBuybackItem(?:Info|Link)\b)\w*(Buy|Purchase|Bid)\w*\s*\(|SecureActionButtonTemplate|SecureHandler|C_Timer\s*\.|NewTicker")
        for pfad in dateien:
            kern = ohne_text(pfad.read_text(encoding="utf8"))
            self.assertNotRegex(kern, verboten, pfad.name)
            woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
            zahl = {w: woerter.count(w) for w in set(woerter)}
            self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0), pfad.name)
            self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0), pfad.name)
            self.assertEqual(zahl.get("do", 0), zahl.get("for", 0) + zahl.get("while", 0), pfad.name)
            for auf, zu in ("()", "{}", "[]"):
                self.assertEqual(kern.count(auf), kern.count(zu), "%s: %s%s" % (pfad.name, auf, zu))
            self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b", pfad.name)
        # Groesse und Zeilen des alten Fensters entfielen mit Paket 5 (Fenster.lua); GROB pinnt sein Raster in test_grob_ah.
        self.assertNotIn("Fenster.lua", [p.name for p in dateien])


if __name__ == "__main__":
    unittest.main()
