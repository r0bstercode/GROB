"""Einkaufszettel fuer den Vorrat im Addon (Raidvorbereitung V4, alt R4): Export in Daten.lua, Festhalten nur beim Schreiben,
Anzeige im Fenster am AH. Das Addon zeigt nur an; gekauft wird von Hand (Plan.md 10.5 und 15)."""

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

MODUL = "handel.auswertung.vorratskauf"
FEHLT = object()


def zeile(nummer, **anders):
    """Eine Zeile des Zettels in der Form von vorratskauf.zettel."""
    z = dict(item_id=nummer, schluessel="i:%d" % nummer, name="Trank %d" % nummer, qualitaet=1, platz="Trank", menge=4, grenze=12345, kosten=49380,
             regel="günstig", grund="Preis liegt unter der 14-Tage-Mitte.", preis=12000, mitte=14000, abstand=-0.14, tage=9.0, zustand_preis="günstig",
             tiefe=dict(menge=40, naechster=12500), geprueft=True, bestand=6, mindest=10, ziel=20, hoechst=40, zustand="unter Mindest")
    z.update(anders)
    return z


def zettel(posten, summe=123456, datum="2026-12-09"):
    return dict(fehler=[], frist=dict(datum=datum, tage=9.0 if datum else None), posten=posten, warten=[zeile(999001, regel="warten")],
                summe=dict(kosten=summe, posten=len(posten), stueck=sum(p["menge"] for p in posten), gold=summe // 10000))


class Stub:
    """Ersatz fuer auswertung.vorratskauf: liefert einen festen Zettel und merkt sich die Aufrufe."""

    def __init__(self, z=None, zettel_fehler=None, halte_fehler=None):
        self.z, self.zettel_fehler, self.halte_fehler = z, zettel_fehler, halte_fehler
        self.zettel_aufrufe, self.halte_aufrufe = [], []

    def modul(self):
        m = types.ModuleType(MODUL)

        def zettel_(con, konfig, jetzt):
            self.zettel_aufrufe.append(jetzt)
            if self.zettel_fehler:
                raise self.zettel_fehler
            return self.z

        def halte(con, z, jetzt):
            self.halte_aufrufe.append((z, jetzt))
            if self.halte_fehler:
                raise self.halte_fehler

        m.zettel, m.halte = zettel_, halte
        return m


@contextlib.contextmanager
def vorratskauf_als(modul):
    """Setzt das Modul fuer die Dauer des Blocks ein; modul=None heisst: Es gibt das Modul nicht. Danach wie vorher,
    auch wenn das echte Modul inzwischen existiert und geladen ist."""
    alt_attr = getattr(auswertung_paket, "vorratskauf", FEHLT)
    alt_mod = sys.modules.get(MODUL, FEHLT)
    try:
        if modul is None:
            if alt_attr is not FEHLT:
                delattr(auswertung_paket, "vorratskauf")
            sys.modules[MODUL] = None                     # import scheitert mit ImportError
        else:
            auswertung_paket.vorratskauf = modul
            sys.modules[MODUL] = modul
        yield
    finally:
        if alt_attr is FEHLT:
            if hasattr(auswertung_paket, "vorratskauf"):
                delattr(auswertung_paket, "vorratskauf")
        else:
            auswertung_paket.vorratskauf = alt_attr
        if alt_mod is FEHLT:
            sys.modules.pop(MODUL, None)
        else:
            sys.modules[MODUL] = alt_mod


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.con, _, self.ordner = hilfe.neue_db("einkauf_addon")
        self.k = konfig_mit_spiel(self.ordner)
        hilfe.einlesen(self.con, self.k, T)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_export_mit_zettel(self):
        # 2553 und 12046 haben einen Marktpreis, stehen aber sonst in keiner Liste: Sie bekommen den Tooltip nur ueber den Zettel.
        posten = [zeile(2553, grenze=None, kosten=None), zeile(12046, name='Ogre "Tannin"\x07', grund="x" * 300), zeile(900999, menge=0)] + [zeile(900000 + i) for i in range(28)]
        stub = Stub(zettel(posten))
        with vorratskauf_als(stub.modul()):
            d = addon_export.baue(self.con, self.k, T)
        self.assertEqual(len(d["einkauf"]), addon_export.MAX_EINKAUF)
        self.assertEqual(addon_export.MAX_EINKAUF, 25)
        for e in d["einkauf"]:
            self.assertEqual(set(e), {"id", "name", "menge", "grenze", "kosten", "regel", "lage", "grund"})
        erster = d["einkauf"][0]
        self.assertEqual((erster["id"], erster["grenze"], erster["kosten"], erster["menge"], erster["regel"], erster["lage"]), (2553, 0, 0, 4, "günstig", "günstig"))
        self.assertEqual(d["einkauf"][2]["grenze"], 12345)
        self.assertLessEqual(len(d["einkauf"][1]["grund"]), 120)
        self.assertEqual((d["einkaufSumme"], d["einkaufFrist"]), (123456, "2026-12-09"))
        self.assertNotIn(999001, [e["id"] for e in d["einkauf"]])                     # "warten" gehoert nicht auf den Zettel
        self.assertNotIn(900999, [e["id"] for e in d["einkauf"]])                     # nichts zu kaufen: keine Zeile
        self.assertIn(2553, d["tooltip"])
        self.assertIn(12046, d["tooltip"])
        self.assertEqual(set(d["empfehlungen"][0]) & {"kaufen"}, set())
        self.assertEqual({e["aktion"] for e in d["empfehlungen"]} - {"einstellen", "probe", "pruefen"}, set())   # der Zettel ist keine Aktion "kaufen"
        self.assertEqual(stub.halte_aufrufe, [])                                       # baue haelt nichts fest
        # Daten.lua: liest sich mit dem eigenen Leser und ergibt dieselben Werte.
        text = addon_export.als_lua(d)
        zurueck = lua_tabelle.lies_globale(text)["RobsHandelDaten"]
        liste = [zurueck["einkauf"][i + 1] for i in range(len(zurueck["einkauf"]))]
        sauber = [dict(e, name=e["name"].replace("\x07", "")) for e in d["einkauf"]]  # Steuerzeichen nimmt _lua heraus
        self.assertEqual(liste, sauber)
        self.assertEqual((zurueck["einkaufSumme"], zurueck["einkaufFrist"]), (123456, "2026-12-09"))
        self.assertIn("nur zum Nachsehen im AH", text)

    def test_ohne_frist_und_leerer_zettel(self):
        with vorratskauf_als(Stub(zettel([], summe=0, datum=None)).modul()):
            d = addon_export.baue(self.con, self.k, T)
        self.assertEqual((d["einkauf"], d["einkaufSumme"], d["einkaufFrist"]), ([], 0, ""))
        zurueck = lua_tabelle.lies_globale(addon_export.als_lua(d))["RobsHandelDaten"]
        self.assertEqual((zurueck["einkauf"], zurueck["einkaufSumme"], zurueck["einkaufFrist"]), ({}, 0, ""))

    def test_modul_fehlt_oder_scheitert(self):
        with vorratskauf_als(None):
            d = addon_export.baue(self.con, self.k, T)
            self.assertIsNone(addon_export.einkaufszettel(self.con, self.k, T))
        self.assertEqual((d["einkauf"], d["einkaufSumme"], d["einkaufFrist"]), ([], 0, ""))
        self.assertTrue(d["empfehlungen"])                                             # der Rest der Liste bleibt
        with vorratskauf_als(Stub(zettel_fehler=RuntimeError("kaputt")).modul()):
            self.assertEqual(addon_export.baue(self.con, self.k, T)["einkauf"], [])
        for unsinn in (None, [], dict(posten=None), dict(posten=[dict(item_id="i:5")], summe=None, frist=None), dict(posten=[dict(item_id=True)]), dict(posten=[dict(item_id=5, menge="viele")])):
            self.assertEqual(addon_export.einkaufsliste(unsinn)[0], [], unsinn)

    def test_halte_nur_aus_schreibe(self):
        z = zettel([zeile(2553)])
        stub = Stub(z)
        with vorratskauf_als(stub.modul()):
            addon_export.baue(self.con, self.k, T)
            self.assertEqual(stub.halte_aufrufe, [])
            # Ohne installiertes Addon: keine Datei, aber der Zettel des Tages wird festgehalten.
            self.assertIsNone(addon_export.schreibe(self.con, self.k, T))
            self.assertFalse(self.k.addon_ordner.exists())
            self.assertEqual(stub.halte_aufrufe, [(z, T)])
            if not addon_installation.schranke_kennt_datenordner():
                self.skipTest("Schreibschranke kennt den Datenordner noch nicht (VT1)")
            addon_installation.installiere(self.k, wow_laeuft=False)
            stub.zettel_aufrufe.clear()
            pfad = addon_export.schreibe(self.con, self.k, T + 100)
            self.assertEqual(stub.zettel_aufrufe, [T + 100])                         # einmal gerechnet, fuer Datei und Festhalten
            self.assertEqual(stub.halte_aufrufe[-1], (z, T + 100))
            geschrieben = lua_tabelle.lies_datei_bytes(pfad.read_bytes())["RobsHandelDaten"]
            self.assertEqual(geschrieben["einkauf"][1]["id"], 2553)
        # Scheitert halte, steht Daten.lua trotzdem da.
        stub = Stub(z, halte_fehler=RuntimeError("Datenbank gesperrt"))
        with vorratskauf_als(stub.modul()):
            pfad = addon_export.schreibe(self.con, self.k, T + 200)
        self.assertEqual(lua_tabelle.lies_datei_bytes(pfad.read_bytes())["RobsHandelDaten"]["erzeugt"], T + 200)
        self.assertEqual(len(stub.halte_aufrufe), 1)
        # Ohne Modul: Datei ja, Festhalten nein, kein Fehler.
        with vorratskauf_als(None):
            pfad = addon_export.schreibe(self.con, self.k, T + 300)
        self.assertEqual(lua_tabelle.lies_datei_bytes(pfad.read_bytes())["RobsHandelDaten"]["einkauf"], {})
        # halte steht nur in schreibe (ueber halte_zettel), nirgends sonst im Export.
        quelle = (QUELLE.parent.parent / "handel" / "addon_export.py").read_text(encoding="utf8")
        self.assertEqual(len(re.findall(r"vorratskauf\.halte\(", quelle)), 1)
        self.assertEqual(len(re.findall(r"\bhalte_zettel\(", quelle)), 2)            # Definition und der Aufruf in schreibe
        self.assertIn("halte_zettel(con, zettel, jetzt)", quelle[quelle.index("def schreibe("):])


class LuaEinkaufTest(unittest.TestCase):
    def roh(self, name):
        return (QUELLE / name).read_text(encoding="utf8")

    def test_block_im_fenster(self):
        # Fenster.lua entfiel mit Paket 5 und mit ihm der Block "Einkauf fuer den Vorrat" (Layout, Auswahl, Zeilen). Gegenstueck in
        # GROB: Versorgung > Einkauf (GrobVersorgung.lua) mit Verweis auf die eine Kaufliste; geprueft bleibt das Wesentliche.
        roh = self.roh("GrobVersorgung.lua")
        kern = ohne_text(roh)
        self.assertNotRegex(kern, r"RH\.daten\.einkauf")                                # nil-sicher nur ueber GB.Daten
        self.assertIn('GB.Daten("einkauf")', roh)
        self.assertIn('tonumber(GB.Daten("einkaufSumme")) or 0', roh)
        self.assertIn('GB.Datum(GB.Daten("einkaufFrist"))', roh)
        self.assertNotRegex(kern, r"C_AuctionHouse|StarteScan|SendSearchQuery")         # zeigt nur an, sucht nicht
        self.assertIn('"einkauf"', self.roh("Grob.lua"))                                # Reiter Versorgung > Einkauf
        self.assertNotIn("Fenster.lua", addon_installation.toc_dateien())

    def test_einkauf_nur_nil_sicher_gelesen(self):
        """Jede Stelle, die das Feld liest, prueft in derselben Zeile oder in der Bedingung direkt darueber, dass es RH.daten gibt."""
        for pfad in QUELLE.glob("*.lua"):
            zeilen = ohne_text(pfad.read_text(encoding="utf8")).splitlines()
            for i, z in enumerate(zeilen):
                if re.search(r"RH\.daten\.einkauf\b", z):
                    davor = zeilen[i - 1] if i else ""
                    self.assertTrue("RH.daten and" in z or ("RH.daten and type(RH.daten.einkauf)" in davor and davor.strip().startswith("if ")), "%s: %s" % (pfad.name, z.strip()))

    def test_kein_kauf_kein_gebot_keine_tastentricks(self):
        """Kein Aufruf, der kauft, bietet oder Eingaben nachahmt, in keiner Lua-Datei des Ordners (auch nicht in einer, die nicht in der TOC steht)."""
        verboten = re.compile(
            r"\b(PlaceBid|StartCommoditiesPurchase|ConfirmCommoditiesPurchase|PlaceAuctionBid|BuyMerchantItem|BuybackItem|BuyTrainerService|BuyGuildBankTab|"
            r"BuyGuildCharter|BuyPetition|BuyStableSlot|PurchaseSlot|CompleteQuest|GetQuestReward|AcceptTrade|"
            r"RunMacroText|RunMacro|RunBinding|SetBinding|SetBindingClick|SetOverrideBinding|SetOverrideBindingClick|CreateMacro|EditMacro|SendChatMessage)\s*\("
            r"|\b(?!GetBuybackItem(?:Info|Link)\b)\w*(Buy|Purchase|Bid)\w*\s*\(|SecureActionButtonTemplate|SecureHandler")
        dateien = list(QUELLE.glob("*.lua"))
        self.assertGreaterEqual(len(dateien), 10)
        for pfad in dateien:
            self.assertNotRegex(ohne_text(pfad.read_text(encoding="utf8")), verboten, pfad.name)
        self.assertEqual(sorted(p.name for p in dateien), sorted(n for n in addon_installation.toc_dateien() if n.endswith(".lua")))   # keine neue Lua-Datei

    def test_version_und_leiste(self):
        self.assertIn('RH.version = "0.38.0"', self.roh("Kern.lua"))
        leiste = self.roh("Leiste.lua")
        self.assertIn('if RH.daten and type(RH.daten.einkauf) == "table" and #RH.daten.einkauf > 0 then', leiste)
        tooltip = leiste[leiste.index("local function Tooltip(tt)"):leiste.index("local function Befehl(text)")]
        self.assertIn("Einkauf fuer den Vorrat", tooltip)


if __name__ == "__main__":
    unittest.main()
