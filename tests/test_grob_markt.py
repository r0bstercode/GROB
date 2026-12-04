"""GROB-Bereich Markt › Suche (Welle 4): Export handel\\grobexport\\markt.py und addon\\RobsHandel\\GrobMarkt.lua.

Export: Auswahl und Rangfolge der Items, Deckel, Tagesreihe (Median der Stundenminima je Tag, Basis 36, Luecken leer), Felder und
Kuerzel, Budget. Lua (ohne Interpreter, Stil wie test_grob_lager): Syntax und Bloecke, keine Globalen, CreateFrame nur in Baue-
Funktionen, kein OnUpdate und keine Haken, Anmeldung, Texte in beiden Sprachen, Lua liest genau die Feldnamen, die der Export schreibt.
"""

import datetime
import re
import sqlite3
import time
import unittest
from unittest import mock

from handel import addon_export as ae
from handel.grobexport import markt as gm
from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import KLASSEN, funktionen, ohne_kommentare, sprachtabelle, text

DATEI = "GrobMarkt.lua"
KONFIG = {"versorgung": {"guenstig_unter": 0.05, "teuer_ueber": 0.10, "vergleich_tage": 14}}
JETZT = int(time.mktime(datetime.datetime(2026, 12, 2, 15, 0).timetuple()))


def db():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript("""
        CREATE TABLE liste (id INTEGER PRIMARY KEY, erledigt INTEGER, geloescht INTEGER);
        CREATE TABLE liste_zeile (id INTEGER PRIMARY KEY, liste_id INTEGER, item TEXT, geloescht INTEGER);
        CREATE TABLE beobachtung (item TEXT, bekannt_seit INTEGER, entfernt_seit INTEGER);
        CREATE TABLE empfehlung (item TEXT, zuletzt INTEGER);
        CREATE TABLE oeff_preis (markt_id INTEGER, item_id INTEGER, aufloesung TEXT, zeit INTEGER, min_unit INTEGER);
    """)
    return con


class Markt:
    def __init__(self, n):
        self.n = n

    def zeile(self, s):
        return {"N": self.n.get(s), "name": "Name " + s}


class Export(unittest.TestCase):
    def test_b36_und_runden(self):
        self.assertEqual(gm.b36(0), "0")
        self.assertEqual(gm.b36(35), "z")
        self.assertEqual(int(gm.b36(353533), 36), 353533)
        self.assertEqual(gm.gerundet(353533), 354000)
        self.assertEqual(gm.gerundet(1466), 1470)
        self.assertEqual(gm.gerundet(99), 99)
        self.assertEqual(gm.verlauf_text([1000, None, 36]), "rs,,10")

    def test_kandidaten_rangfolge_und_deckel(self):
        con = db()
        con.execute("INSERT INTO liste VALUES (1, NULL, NULL), (2, 5, NULL)")
        con.executemany("INSERT INTO liste_zeile (liste_id, item, geloescht) VALUES (?, ?, ?)",
                        [(1, "i:10", None), (1, "i:11", 3), (2, "i:12", None), (1, "i:13::1:2", None)])
        con.executemany("INSERT INTO beobachtung VALUES (?, ?, ?)", [("i:20", 1, None), ("i:21", 2, 9), ("i:10", 0, None)])
        con.executemany("INSERT INTO empfehlung VALUES (?, ?)", [("i:40", JETZT - 100), ("i:41", JETZT - 10 * 86400)])
        posten = [dict(item="i:30", N=10, gesamt=1), dict(item="i:31", N=100, gesamt=5)]
        self.assertEqual(gm.kandidaten(con, JETZT, posten), [(10, "liste"), (20, "beob"), (31, "lager"), (30, "lager"), (40, "auftrag")])
        viele = [dict(item="i:%d" % (1000 + i), N=1, gesamt=1) for i in range(gm.MAX_ITEMS + 20)]
        self.assertEqual(len(gm.kandidaten(con, JETZT, viele)), gm.MAX_ITEMS)
        self.assertEqual(gm.kandidaten(db(), JETZT, None), [])

    def test_tagesreihe(self):
        con = db()
        grenzen, ab, bis = gm._grenzen(JETZT)
        self.assertEqual((len(grenzen), (bis - ab).days), (gm.TAGE + 1, gm.TAGE - 1))
        heute, gestern = grenzen[-2], grenzen[-3]
        con.executemany("INSERT INTO oeff_preis VALUES (1, 7, 'h', ?, ?)",
                        [(heute + 3600, 100), (heute + 7200, 300), (heute + 9000, 200), (gestern + 60, 50), (grenzen[0] - 60, 9), (heute + 60, None)])
        con.execute("INSERT INTO oeff_preis VALUES (1, 7, 'd', ?, 1)", (heute,))
        r = gm.tagesreihen(con, 1, [7, 8], JETZT)[7]
        self.assertEqual(len(r), gm.TAGE)
        self.assertEqual((r[-1], r[-2], r[0]), (200, 50, None))
        # Stundenwerte je Tag (daraus rn = Zahl der Stundenstaende heute): heute 3, gestern 1, sonst keiner
        self.assertEqual([len(t) for t in gm.stundenwerte(con, 1, [7], JETZT)[7]], [0] * (gm.TAGE - 2) + [1, 3])

    def baue(self, con, u, mitten, posten=()):
        markt = Markt({"i:10": 900, "i:20": 0})
        with mock.patch("handel.auswertung.marktdaten.markt", return_value={"id": 1}), \
                mock.patch("handel.auswertung.marktdaten.letzter_stand", return_value={"quellzeit": JETZT - 600}), \
                mock.patch("handel.auswertung.marktdaten.uebersicht", return_value=u), \
                mock.patch("handel.fenster.marktansicht.mitten", return_value=mitten):
            return gm.abschnitte(con, KONFIG, JETZT, dict(markt=markt, posten=list(posten), runden=None))

    def test_felder(self):
        con = db()
        con.execute("INSERT INTO liste VALUES (1, NULL, NULL)")
        con.executemany("INSERT INTO liste_zeile (liste_id, item) VALUES (1, ?)", [("i:10",), ("i:20",), ("i:30",)])
        grenzen, _, _ = gm._grenzen(JETZT)
        con.execute("INSERT INTO oeff_preis VALUES (1, 10, 'h', ?, 1000)", (grenzen[-2] + 60,))
        u = {10: dict(min=1200, vpt=12.345, menge=40, name="Linen Cloth"), 20: dict(min=500, vpt=None, menge=0, name="Item 20")}
        d = self.baue(con, u, {10: (1000, 14), 20: (1000, 2)})["marktSuche"]
        self.assertEqual(set(d), {"ab", "bis", "stand", "items"})
        self.assertEqual(d["stand"], JETZT - 600)
        self.assertEqual(d["bis"], datetime.date.fromtimestamp(JETZT).isoformat())
        a, b = d["items"][10], d["items"][20]
        self.assertNotIn(30, d["items"])                          # ohne jeden Preis: weg
        self.assertEqual(a, dict(r="," * (gm.TAGE - 1) + "rs", rn=1, p=1200, n=900, g=20, l="teuer", v=12.3, a=40, k="liste", name="Linen Cloth"))
        self.assertEqual(b, dict(p=500, k="liste", name="Name i:20"))   # erst ab MIN_TAGE Tagen "gegen"; Name aus lager.Markt
        self.assertEqual(self.baue(db(), {}, {}), {})

    def test_guenstig_und_budget(self):
        con = db()
        con.execute("INSERT INTO liste VALUES (1, NULL, NULL)")
        con.executemany("INSERT INTO liste_zeile (liste_id, item) VALUES (1, ?)", [("i:%d" % (100 + i),) for i in range(gm.MAX_ITEMS)])
        grenzen, _, _ = gm._grenzen(JETZT)
        zeilen = [(100 + i, grenzen[t] + 60, 2000000 + 1000 * t + i) for i in range(gm.MAX_ITEMS) for t in range(gm.TAGE)]
        con.executemany("INSERT INTO oeff_preis VALUES (1, ?, 'h', ?, ?)", zeilen)
        u = {100 + i: dict(min=1800000, vpt=123.4, menge=1234, name="Ein recht langer Itemname Nummer %d" % i) for i in range(gm.MAX_ITEMS)}
        d = self.baue(con, u, {100 + i: (2000000, 14) for i in range(gm.MAX_ITEMS)})["marktSuche"]
        self.assertEqual(len(d["items"]), gm.MAX_ITEMS)
        e = d["items"][100]
        self.assertEqual((e["g"], e["l"]), (-10, "guenstig"))
        self.assertEqual(len(e["r"].split(",")), gm.TAGE)
        groesse = len(ae._lua(d).encode("utf8"))
        self.assertLess(groesse, gm.BUDGET["marktSuche"])

    def test_budget_angemeldet(self):
        self.assertEqual(gm.BUDGET, {"marktSuche": 60000})
        self.assertEqual(ae.ABSCHNITT_BUDGET.get("marktSuche"), 60000)
        from handel import grobexport
        self.assertIn("markt", grobexport.MODULE)


class GrobMarkt(unittest.TestCase):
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

    def test_keine_globalen_und_nur_anzeige(self):
        roh = text(DATEI)
        p = pruefe(roh)
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())
        kern = ohne_text(roh)
        self.assertNotRegex(kern, r"_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertNotRegex(roh, r'CreateFrame\("\w+", "')
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]|hooksecurefunc|SecureActionButtonTemplate|ChatEdit_|ChatFrameUtil")
        self.assertNotRegex(kern, r"RH\.daten\s*[.\[]")
        self.assertIsNone(re.search(KLASSEN, roh))

    def test_create_frame_nur_in_baue_funktionen(self):
        teile = funktionen(ohne_kommentare(text(DATEI)))
        for funktion, abschnitt in teile:
            if "CreateFrame" in abschnitt:
                self.assertRegex(funktion.split(".")[-1], r"^Baue", funktion)
        self.assertNotIn("CreateFrame", teile[0][1])

    def test_anmeldung(self):
        roh = text(DATEI)
        self.assertTrue(roh.rstrip().endswith('RH.GrobBereich("markt", BaueMarkt, ZeichneMarkt)\nend'))
        self.assertIn('{ "markt", { "suche" } },', text("Grob.lua"))
        neu = dict(funktionen(ohne_kommentare(roh)))["Neu"]
        self.assertLess(neu.index("GB.Kampf()"), neu.index("RH.GrobZeichne()"))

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
        benutzt = set(re.findall(r'\bTF?\("(\w+)"[,)]', kern))
        benutzt |= {"grund_" + k for k in ("liste", "beob", "lager", "auftrag", "scan", "id")} | {"lage_guenstig", "lage_teuer"}
        self.assertEqual(benutzt - set(de), set())
        gemeinsam = set(sprachtabelle(text("GrobSprache.lua"), "DE"))
        for k in set(re.findall(r'\bL\["(\w+)"\]', kern)) | set(re.findall(r'RH\.LF\("(\w+)"', kern)):
            self.assertIn(k, gemeinsam)

    def test_paketfelder_wie_export(self):
        kern = ohne_kommentare(text(DATEI))
        # Ein Fenster: das Marktprofil liest dazu die Kaufliste (Limit, offene Menge, Preisstufen), den Vorrat und die Verkaufschancen
        self.assertEqual(set(re.findall(r'GB\.Daten\("(\w+)"\)', kern)),
                         {"marktSuche", "tooltip", "kaufliste", "versorgung", "handelnChancen", "auftraege", "listenBestand"})   # S2d: eigener Bestand
        gelesen = set(re.findall(r"\be\.(\w+)", ohne_text(kern)))
        geschrieben = {"r", "rn", "p", "n", "g", "l", "v", "a", "k", "name", "b", "c"}         # b, c: Exportfelder 03.12.2026
        self.assertEqual(gelesen - geschrieben, set())
        with open(gm.__file__, encoding="utf8") as f:
            export = f.read()
        for f in geschrieben - {"name"}:
            self.assertIn('e["%s"]' % f, export, f)
        self.assertIn('e["name"]', export)
        for f in ("items", "ab", "stand"):
            self.assertRegex(kern, r"\bd\.%s\b" % f)
        # Basis 36 wie b36 im Export, Trenner ","
        self.assertIn("tonumber(teil, 36)", kern)

    def test_bausteine_und_rh_vorhanden(self):
        kern = ohne_kommentare(text(DATEI))
        bausteine = text("GrobBausteine.lua")
        for f in set(re.findall(r"\bGB\.(\w+)\(", kern)):
            self.assertIn("function GB.%s(" % f, bausteine, f)
        alle = "".join(text(n) for n in ("Kern.lua", "Grob.lua", "KaufLage.lua", "GrobSprache.lua"))   # Fenster.lua entfiel mit Paket 5 (RH.Zeichne jetzt in Kern.lua, RH.ListenLage in KaufLage.lua)
        for f in set(re.findall(r"\bRH\.(\w+)\(", kern)):
            self.assertRegex(alle, r"function RH\.%s\(" % f, f)
        scan = text("Scan.lua")
        self.assertIn('RH.Eintrag("scan", eintrag)', scan)
        self.assertIn("S.ergebnis[akt.item] = { zeit = time(), zeilen = zeilen or {}", scan)


if __name__ == "__main__":
    unittest.main()
