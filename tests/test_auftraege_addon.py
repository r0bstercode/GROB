"""Cockpit C2/C3 im Addon: die Liste der Engine (auftraege) und der Taschencheck (raid) in Daten.lua, und wie das Addon sie
liest. Das Addon zeigt nur an; gekauft wird von Hand (Plan.md 10.5, 15 und 12 "Cockpit und gemeinsame Empfehlungen")."""

import contextlib
import re
import sys
import types
import unittest

import handel.auswertung as auswertung_paket
from handel import addon_export, addon_installation
from handel.sammler import lua_tabelle, preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_addon import QUELLE, T, konfig_mit_spiel, ohne_text

FEHLT = object()
FELDER = ("kennung", "aktion", "item", "item_id", "name", "qualitaet", "charakter", "menge", "zielbestand", "bestand", "grenze", "einsatz",
          "zweck", "topf", "rang", "grund", "warum", "preisstand", "gueltig_bis", "beleg", "faelle", "frist", "alternative", "ausgang", "quelle")
SCHLUESSEL = {"id", "a", "item", "name", "q", "menge", "ziel", "bestand", "orte", "charakter", "grenze", "einsatz", "zweck", "topf", "rang",
              "grund", "bis", "stand", "beleg", "frist"}


@contextlib.contextmanager
def modul_als(kurz, modul):
    """Setzt handel.auswertung.<kurz> fuer die Dauer des Blocks ein; modul=None heisst: Es gibt das Modul nicht."""
    name = "handel.auswertung." + kurz
    alt_attr = getattr(auswertung_paket, kurz, FEHLT)
    alt_mod = sys.modules.get(name, FEHLT)
    try:
        if modul is None:
            if alt_attr is not FEHLT:
                delattr(auswertung_paket, kurz)
            sys.modules[name] = None                      # import scheitert mit ImportError
        else:
            setattr(auswertung_paket, kurz, modul)
            sys.modules[name] = modul
        yield
    finally:
        if alt_attr is FEHLT:
            if hasattr(auswertung_paket, kurz):
                delattr(auswertung_paket, kurz)
        else:
            setattr(auswertung_paket, kurz, alt_attr)
        if alt_mod is FEHLT:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = alt_mod


def satz(nummer, aktion="kaufen", rang=1, **anders):
    """Ein Datensatz im Format der Engine (doku\\Empfehlungsformat.md)."""
    r = dict.fromkeys(FELDER)
    r.update(kennung="%s|i:%d|2026-11-29" % (aktion, nummer), aktion=aktion, item="i:%d" % nummer, item_id=nummer, name="Trank %d" % nummer, qualitaet=1,
             menge=4, zielbestand=10, bestand=6, grenze=12345, einsatz=49380, zweck="versorgung", topf="versorgung", rang=rang, grund="Mindestbestand.",
             warum=["Bestand 6"], preisstand=T - 600, gueltig_bis=T + 3600, beleg="gemessen", faelle=3, frist="2026-12-07", ausgang="offen", quelle="versorgung")
    r.update(anders)
    return r


def engine(saetze=None, fehler=None, erzeugt=T):
    m = types.ModuleType("handel.auswertung.empfehlungen")

    def liste(con, konfig, jetzt):
        if fehler:
            raise fehler
        return dict(fehler=[], empfehlungen=saetze or [], verdraengt=[], toepfe={}, erzeugt=erzeugt)

    m.liste = liste
    return m


def taschen(zeilen=None, fehler=None):
    m = types.ModuleType("handel.auswertung.verbrauch")

    def fuer_taschen(con, konfig, jetzt, stand=None, charakter=None):
        if fehler:
            raise fehler
        return zeilen or []

    m.fuer_taschen = fuer_taschen
    return m


def als_liste(x):
    """lua_tabelle liest eine Lua-Liste als dict mit den Schluesseln 1..n (eine leere als {}); zurueck in eine Liste, auch verschachtelt."""
    if x == {}:
        return []
    if isinstance(x, dict) and all(isinstance(k, int) for k in x):
        return [als_liste(x[i + 1]) for i in range(len(x))]
    if isinstance(x, dict):
        return {k: als_liste(v) for k, v in x.items()}
    return x


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.con, _, self.ordner = hilfe.neue_db("auftraege_addon")
        self.k = konfig_mit_spiel(self.ordner)
        hilfe.einlesen(self.con, self.k, T)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def baue(self, e, v):
        with modul_als("empfehlungen", e), modul_als("verbrauch", v):
            return addon_export.baue(self.con, self.k, T)

    def test_felder_grenze_und_leere_werte(self):
        # 65 andere Zeilen vorne, 5 Kaeufe hinten: Die Kaeufe kommen trotzdem mit, der Rest bis 60 nach Rang.
        saetze = [satz(800000 + i, aktion="pruefen", rang=i + 1) for i in range(65)] + [satz(2553, rang=66, grund="x" * 300)]
        saetze += [satz(900000 + i, rang=67 + i) for i in range(3)]
        leer = dict.fromkeys(FELDER)
        leer.update(aktion="kaufen", rang=70)
        saetze.append(leer)
        d = self.baue(engine(saetze, erzeugt=T - 5), taschen())
        a = d["auftraege"]
        self.assertEqual(addon_export.MAX_AUFTRAEGE, 60)
        self.assertEqual(len(a), 60)
        self.assertEqual(sum(1 for x in a if x["a"] == "kaufen"), 5)
        self.assertEqual(sum(1 for x in a if x["a"] == "pruefen"), 55)
        self.assertEqual([x["rang"] for x in a], sorted(x["rang"] for x in a))          # Reihenfolge des Rangs bleibt
        for x in a:
            self.assertEqual(set(x), SCHLUESSEL, x)
        erster = next(x for x in a if x["item"] == 2553)
        self.assertEqual((erster["id"], erster["a"], erster["menge"], erster["ziel"], erster["grenze"], erster["einsatz"], erster["bis"], erster["stand"], erster["frist"]),
                         ("kaufen|i:2553|2026-11-29", "kaufen", 4, 10, 12345, 49380, T + 3600, T - 600, "2026-12-07"))
        self.assertEqual(len(erster["grund"]), 120)
        self.assertEqual((erster["zweck"], erster["topf"], erster["beleg"], erster["q"]), ("versorgung", "versorgung", "gemessen", 1))
        nichts = a[-1]
        self.assertEqual(nichts["a"], "kaufen")
        for k in ("item", "q", "menge", "ziel", "bestand", "grenze", "einsatz", "bis", "stand"):
            self.assertEqual(nichts[k], 0, k)
        for k in ("id", "name", "charakter", "zweck", "topf", "grund", "beleg", "frist"):
            self.assertEqual(nichts[k], "", k)
        self.assertEqual(nichts["orte"], [])
        self.assertEqual(d["auftraegeErzeugt"], T - 5)
        self.assertIn(2553, d["tooltip"])                                              # der Tooltip kennt auch Items der neuen Liste
        # Daten.lua liest sich mit dem eigenen Leser und ergibt dieselben Werte.
        text = addon_export.als_lua(d)
        zurueck = lua_tabelle.lies_globale(text)["RobsHandelDaten"]
        self.assertEqual(als_liste(zurueck["auftraege"]), a)
        self.assertEqual(zurueck["auftraegeErzeugt"], T - 5)

    def test_alte_felder_bleiben(self):
        alt = self.baue(None, None)
        neu = self.baue(engine([satz(2553), satz(12046, aktion="einstellen", rang=2)]), taschen([dict(item_id=2553, name="X", noetig=2, anderswo={})]))
        for feld in ("schema", "erzeugt", "empfehlungen", "einkauf", "einkaufSumme", "einkaufFrist", "runden", "rundenSchnitt", "preisstand", "quittung"):
            self.assertEqual(neu[feld], alt[feld], feld)
        for nummer, eintrag in alt["tooltip"].items():
            self.assertEqual(neu["tooltip"][nummer], eintrag)
        self.assertEqual(set(neu) - set(alt) - {"uebersicht", "handelnPlan", "handelnWeg"}, set())   # freiwillige Abschnitte, nur mit Inhalt
        # (handelnPlan/handelnWeg: Zeitplan, Besuch und Verdraengt zu den Auftraegen, 03.12.2026)
        self.assertEqual((alt["auftraege"], alt["auftraegeErzeugt"], alt["raid"], alt["raidCharakter"]), ([], 0, [], ""))
        self.assertEqual(len(neu["auftraege"]), 2)

    def test_engine_fehlt_oder_scheitert(self):
        for e, v in ((None, None), (engine(fehler=RuntimeError("kaputt")), taschen(fehler=RuntimeError("kaputt"))),
                     (engine([dict(aktion="kaufen", item_id="i:5")]), taschen([dict(item_id=True), dict(item_id="i:5"), dict(name="ohne")]))):
            d = self.baue(e, v)
            self.assertTrue(d["empfehlungen"])                                         # der Rest der Liste bleibt
            self.assertEqual(d["raid"], [])
            self.assertEqual(d["raidCharakter"], "")
            zurueck = lua_tabelle.lies_globale(addon_export.als_lua(d))["RobsHandelDaten"]
            self.assertIn("auftraege", zurueck)
        self.assertEqual(self.baue(None, None)["auftraege"], [])
        self.assertEqual(addon_export.auftragsliste(self.con, self.k, T)[0] is not None, True)
        with modul_als("empfehlungen", engine(fehler=ValueError("x"))):
            self.assertEqual(addon_export.auftragsliste(self.con, self.k, T), ([], 0))

    def test_orte_aus_dem_bestand(self):
        """bestand und orte kommen aus derselben Aufnahme (versorgung.bestand_alle): Taschen und Bank je Charakter, ohne Realm."""
        from handel.auswertung import versorgung
        alle = versorgung.bestand_alle(self.con, {z[0] for z in self.con.execute("SELECT DISTINCT item FROM bestand WHERE item LIKE 'i:%'")})
        schluessel = next(s for s, x in sorted(alle.items()) if addon_export._nummer(s) and len({c for c, o in x["orte"]}) >= 1
                          and any(o in ("tasche", "bank") for _, o in x["orte"]))
        nummer = addon_export._nummer(schluessel)
        d = self.baue(engine([satz(nummer, bestand=99999)]), taschen())
        x = d["auftraege"][0]
        self.assertEqual(x["bestand"], alle[schluessel]["menge"])                       # nicht der Wert des Datensatzes
        for o in x["orte"]:
            self.assertEqual(set(o), {"n", "t", "b"})
            self.assertNotIn("-", o["n"])
            self.assertEqual(o["t"], sum(n for (c, ort), n in alle[schluessel]["orte"].items() if c.split("-")[0] == o["n"] and ort == "tasche"))
            self.assertEqual(o["b"], sum(n for (c, ort), n in alle[schluessel]["orte"].items() if c.split("-")[0] == o["n"] and ort == "bank"))
        self.assertLessEqual(sum(o["t"] + o["b"] for o in x["orte"]), x["bestand"])
        self.assertEqual([o["n"] for o in x["orte"]], sorted(o["n"] for o in x["orte"]))

    def test_raidliste(self):
        zeilen = [dict(item_id=13452, name="Elixir of the Mongoose", noetig=8, je_abend=7.5, charakter="Tom Eiche",
                       anderswo={("Tom Eiche", "bank"): 5, ("Lager Dienst", "bank"): 6, ("Lager Dienst", "post"): 0}),
                  dict(item_id=5634, name=None, noetig=3, charakter="Tom Eiche", anderswo={}),
                  dict(item_id=None, name="kaputt", noetig=1)]
        d = self.baue(engine([]), taschen(zeilen))
        self.assertEqual(d["raid"], [dict(id=13452, name="Elixir of the Mongoose", je=8, anderswo="6 Bank Lager Dienst, 5 Bank Tom Eiche"),
                                     dict(id=5634, name="Item 5634", je=3, anderswo="")])
        self.assertEqual(d["raidCharakter"], "Tom Eiche")
        zurueck = lua_tabelle.lies_globale(addon_export.als_lua(d))["RobsHandelDaten"]
        self.assertEqual(als_liste(zurueck["raid"]), d["raid"])
        self.assertEqual(zurueck["raidCharakter"], "Tom Eiche")


class LuaAuftraegeTest(unittest.TestCase):
    def roh(self, name):
        return (QUELLE / name).read_text(encoding="utf8")

    def test_block_liest_auftraege_mit_rueckfall(self):
        # Fenster.lua entfiel mit Paket 5 und mit ihm der Einkauf-Block (AuftragsListe, ZeichneEinkauf, ScanListe, 5-s-Takt).
        # Die Auftraege zeigt GROB (Handeln, Markt, Versorgung > Einkauf) ueber GB.Daten; der Bestand zaehlt in KaufLage.lua.
        bausteine = self.roh("GrobBausteine.lua")
        daten = bausteine[bausteine.index("function GB.Daten(name)"):]
        daten = daten[:daten.index("\nend\n")]
        self.assertIn("pcall(RH.Abschnitt, name)", daten)                                # nil-sicher, auch gepackt
        self.assertIn('if type(d) ~= "table" then', daten)
        for name in ("GrobHandeln.lua", "GrobMarkt.lua", "GrobVersorgung.lua"):
            kern = ohne_text(self.roh(name))
            self.assertNotRegex(kern, r"RH\.daten\.(auftraege|einkauf)\b", name)           # gelesen nur ueber GB.Daten
            # Nur rechnen und anzeigen: keine Suche, kein Zeitgeber, kein Aufruf ans Auktionshaus.
            self.assertNotRegex(kern, r"C_AuctionHouse|StarteScan|SendSearchQuery|C_Timer|OnUpdate", name)
        self.assertIn('GB.Daten("auftraege")', self.roh("GrobHandeln.lua"))
        # Eigener Bestand: dieselbe Zaehlfunktion wie im Journal, zweimal hinter pcall (Taschen, mit Bank).
        lage = ohne_text(self.roh("KaufLage.lua"))
        zahl = lage[lage.index("local function EigeneZahl("):lage.index("local function Vorhanden(")]
        self.assertIn("(C_Item and C_Item.GetItemCount) or GetItemCount", zahl)
        self.assertIn("(C_Item and C_Item.GetItemCount) or GetItemCount", ohne_text(self.roh("Journal.lua")))
        self.assertEqual(zahl.count("pcall(zaehle"), 2)
        self.assertIn("EigeneZahl(item, b) or (t + b)", lage)
        # Kein Takt: nur Kern.lua hat ein OnUpdate.
        self.assertEqual(sorted(p.name for p in QUELLE.glob("*.lua") if 'SetScript("OnUpdate"' in p.read_text(encoding="utf8")), ["Kern.lua"])

    def test_nur_nil_sicher_gelesen(self):
        for pfad in QUELLE.glob("*.lua"):
            for z in ohne_text(pfad.read_text(encoding="utf8")).splitlines():
                if re.search(r"RH\.daten\.(auftraege|raid)\b", z):
                    self.assertIn("RH.daten and", z, "%s: %s" % (pfad.name, z.strip()))

    def test_befehl_raid(self):
        roh = self.roh("Kern.lua")
        kern = ohne_text(roh)
        self.assertIn('elseif text == "raid" and RH.DruckeRaid then', roh)
        self.assertIn('RH.Sicher("Raid", RH.DruckeRaid)', roh)
        hilfe_zeile = next(z for z in roh.splitlines() if "/rh menu (Befehle als Knoepfe)" in z)
        self.assertIn("/rh raid", hilfe_zeile)
        self.assertIn("Keine Raidliste: Programm laufen lassen und /reload", roh)
        self.assertIn('RH.version = "0.38.0"', roh)
        druck = kern[kern.index("function RH.DruckeRaid()"):kern.index("SLASH_ROBSHANDEL1")]
        self.assertIn("if type(liste) ~= \"\" or #liste == 0 then", druck)
        self.assertIn("pcall(zaehle, id)", druck)
        self.assertLess(kern.index("function RH.DruckeRaid()"), kern.index("SlashCmdList["))

    def test_kein_kauf_keine_neue_datei_bloecke_gehen_auf(self):
        verboten = re.compile(
            r"\b(PlaceBid|StartCommoditiesPurchase|ConfirmCommoditiesPurchase|PlaceAuctionBid|BuyMerchantItem|RunMacroText|RunMacro|SendChatMessage|CreateMacro)\s*\("
            r"|\b(?!GetBuybackItem(?:Info|Link)\b)\w*(Buy|Purchase|Bid)\w*\s*\(|SecureActionButtonTemplate|SecureHandler|C_Timer\s*\.|NewTicker")
        dateien = list(QUELLE.glob("*.lua"))
        self.assertEqual(sorted(p.name for p in dateien), sorted(n for n in addon_installation.toc_dateien() if n.endswith(".lua")))
        for pfad in dateien:
            kern = ohne_text(pfad.read_text(encoding="utf8"))
            self.assertNotRegex(kern, verboten, pfad.name)
            woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
            zahl = {w: woerter.count(w) for w in set(woerter)}
            self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0), pfad.name)
            self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0), pfad.name)
            for auf, zu in ("()", "{}", "[]"):
                self.assertEqual(kern.count(auf), kern.count(zu), "%s: %s%s" % (pfad.name, auf, zu))


if __name__ == "__main__":
    unittest.main()
