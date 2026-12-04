"""TSM-Buchhaltung, Gold, Bestand, Itemtabelle, Syndicator, Lua-Leser (Plan 6.2, 6.3; Sollwerte vom 29.11.2026)."""

import unittest

from handel.sammler import itemcache, lesen, lua_tabelle, syndicator, tsm
from tests import hilfe

T1 = 1795922507   # Stand der Dateien von 04:21
T2 = 1795936454   # Stand der Dateien von 08:14


def lies(pfad, mtime):
    """Wie lesen.lies_stabil, aber ueber hilfe (Beispielnamen statt der Namen in der Speicherdatei)."""
    hilfe.braucht(pfad)
    return hilfe.gelesen(hilfe.lies_probe(pfad), mtime)


class LuaLeserTest(unittest.TestCase):
    def test_werte(self):
        g = lua_tabelle.lies_globale(
            'A = {\n ["x"] = 1, -- Kommentar\n ["y"] = "a\\"b\\\\c\\n\\065",\n {\n  true, false, nil, -2.5, 1e3,\n }, -- [1]\n name = "n",\n}\nB = "s"\nC = 7\n')
        self.assertEqual(g["A"]["x"], 1)
        self.assertEqual(g["A"]["y"], 'a"b\\c\nA')
        self.assertEqual(g["A"][1], {1: True, 2: False, 3: None, 4: -2.5, 5: 1000.0})
        self.assertEqual(g["A"]["name"], "n")
        self.assertEqual((g["B"], g["C"]), ("s", 7))

    def test_abgeschnittene_datei_meldet_fehler_mit_zeile(self):
        with self.assertRaises(lua_tabelle.LuaFehler) as c:
            lua_tabelle.lies_globale('A = {\n ["x"] = 1,\n ["y"] = "abc')
        self.assertEqual(c.exception.zeile, 3)
        with self.assertRaises(lua_tabelle.LuaFehler):
            lua_tabelle.lies_globale('A = {\n ["x"] = {1, 2,\n')

    def test_echte_datei(self):
        g = lua_tabelle.lies_datei_bytes(hilfe.TSM_1.read_bytes())
        self.assertEqual(sorted(g), ["TSMItemInfoDB", "TradeSkillMasterDB"])
        self.assertEqual(len(g["TradeSkillMasterDB"]), 247)
        items = itemcache.entpacke(g["TSMItemInfoDB"]["data"])
        arc = next(i for i in items if i["itemString"] == "i:12360")
        self.assertEqual((arc["name"], arc["maxStack"], arc["vendorSell"]), ("Arcanite Bar", 20, 5000))


class TsmTest(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("tsm")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def zahl(self, sql, *p):
        return self.con.execute(sql, p).fetchone()[0]

    def test_sollwerte_vom_29_11(self):
        e = tsm.verarbeite(self.con, self.k, lies(hilfe.TSM_1, T1), jetzt=T1 + 5, pfad="tsm")
        self.assertEqual(e["ergebnis"], "ok")
        s = tsm.buchungssummen(self.con, "PvP")
        self.assertEqual((s[("verkauf", "Auction")]["zeilen"], s[("verkauf", "Auction")]["kupfer"]), (813, 9106065))   # 910,61 g
        self.assertEqual((s[("kauf", "Auction")]["zeilen"], s[("kauf", "Auction")]["kupfer"]), (284, 7547946))        # 754,79 g
        self.assertEqual(s[("abgelaufen", "Auction")]["zeilen"], 216)
        self.assertEqual(s[("abgebrochen", "Auction")]["zeilen"], 15)
        gold = {z["charakter"]: z["kupfer"] for z in self.con.execute("SELECT charakter, kupfer FROM gold_stand WHERE quelle='tsm'")}
        self.assertEqual(gold, {"Tom Eiche-PvP": 8344325, "Lager Dienst-PvP": 359150, "Tom Eichenlaub-PvP": 106219})
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM gold_verlauf WHERE charakter='Tom Eiche-PvP'"), 943)
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM bestand_aufnahme WHERE quelle='tsm'"), 3)
        self.assertEqual(self.zahl("SELECT i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel='i:12360'"), "Arcanite Bar")
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM item WHERE vendor_buy IS NOT NULL"), 497)
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM roh WHERE art='liste' AND tag LIKE 'csv%'"), 6)

    def test_zweites_einlesen_ohne_dubletten(self):
        tsm.verarbeite(self.con, self.k, lies(hilfe.TSM_1, T1), jetzt=T1 + 5, pfad="tsm")
        tabellen = ("buchung", "auktion_ende", "geldbewegung", "gold_verlauf", "bestand", "item", "roh", "datei_version")
        vorher = [self.zahl("SELECT COUNT(*) FROM %s" % t) for t in tabellen]
        e = tsm.verarbeite(self.con, self.k, lies(hilfe.TSM_1, T1), jetzt=T1 + 99, pfad="tsm")
        self.assertEqual(e["ergebnis"], "bekannt")
        # dieselben Listen in einer Datei mit anderer Pruefsumme: ebenfalls nichts doppelt
        g = lies(hilfe.TSM_1, T1)
        e = tsm.verarbeite(self.con, self.k, hilfe.gelesen(g.daten + b"\n", T1 + 200), jetzt=T1 + 205, pfad="tsm")
        self.assertEqual(e["ergebnis"], "ok")
        self.assertEqual(e["bericht"]["neu"], 0)
        nachher = [self.zahl("SELECT COUNT(*) FROM %s" % t) for t in tabellen]
        self.assertEqual(vorher[:-1], nachher[:-1])

    def test_naechste_echte_fassung_bringt_nur_neues(self):
        tsm.verarbeite(self.con, self.k, lies(hilfe.TSM_1, T1), jetzt=T1 + 5, pfad="tsm")
        e = tsm.verarbeite(self.con, self.k, lies(hilfe.TSM_2, T2), jetzt=T2 + 5, pfad="tsm")
        self.assertEqual((e["bericht"]["neu"], e["bericht"]["geaendert"], e["bericht"]["fehlend"]), (4, 0, 0))
        s = tsm.buchungssummen(self.con, "PvP")
        self.assertEqual(s[("verkauf", "Auction")]["zeilen"], 814)
        self.assertEqual(s[("abgelaufen", "Auction")]["zeilen"], 219)
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM buchung WHERE bekannt_seit=?", T2 + 5), 1)
        self.assertEqual(self.zahl("SELECT kupfer FROM gold_stand WHERE quelle='tsm' AND charakter='Tom Eiche-PvP' ORDER BY zeit DESC LIMIT 1"), 8343730)

    def test_gewachsene_zeile_wird_aktualisiert_und_fehlende_bleibt(self):
        """TSM addiert gleiche Buchungen binnen fuenf Minuten in dieselbe Zeile; alte Zeilen kuerzt es weg."""
        tsm.verarbeite(self.con, self.k, lies(hilfe.TSM_1, T1), jetzt=T1 + 5, pfad="tsm")
        daten = hilfe.TSM_1.read_bytes()
        alt = b"i:6713,1,1,10,Merchant,Tom Eiche,1793878595,Vendor"
        self.assertEqual(daten.count(alt), 1)
        neu = daten.replace(alt, b"i:6713,1,3,10,Merchant,Tom Eiche,1793878595,Vendor")
        weg = b"\\ni:2491,1,1,484,Merchant,Tom Eiche,1793881408,Vendor"
        self.assertEqual(neu.count(weg), 1)
        neu = neu.replace(weg, b"")
        n_vorher = self.zahl("SELECT COUNT(*) FROM buchung")
        e = tsm.verarbeite(self.con, self.k, hilfe.gelesen(neu, T1 + 500), jetzt=T1 + 505, pfad="tsm")
        self.assertEqual((e["bericht"]["neu"], e["bericht"]["geaendert"], e["bericht"]["fehlend"]), (0, 1, 1))
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM buchung"), n_vorher)
        z = self.con.execute("SELECT id, quantity, geaendert FROM buchung WHERE item='i:6713' AND time=1793878595").fetchone()
        self.assertEqual((z["quantity"], z["geaendert"]), (3, T1 + 505))
        self.assertEqual(tuple(self.con.execute("SELECT tabelle, zeile_id, alt, neu FROM buchung_aenderung").fetchone()), ("buchung", z["id"], 1, 3))
        self.assertEqual(self.zahl("SELECT fehlt_seit FROM buchung WHERE item='i:2491' AND time=1793881408"), T1 + 505)

    def test_halbe_datei_wird_abgewiesen(self):
        daten = hilfe.TSM_1.read_bytes()
        e = tsm.verarbeite(self.con, self.k, hilfe.gelesen(daten[:200000], T1), jetzt=T1 + 5, pfad="tsm")
        self.assertEqual(e["ergebnis"], "abgewiesen")
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM buchung"), 0)
        self.assertEqual(tsm.verarbeite(self.con, self.k, lies(hilfe.TSM_1, T1), jetzt=T1 + 9, pfad="tsm")["ergebnis"], "ok")

    def test_unerwartete_kopfzeile(self):
        daten = hilfe.TSM_1.read_bytes().replace(b"itemString,stackSize,quantity,price,otherPlayer,player,time,source\\ni:6713",
                                                 b"itemString,stackSize,quantity,preis,otherPlayer,player,time,source\\ni:6713")
        e = tsm.verarbeite(self.con, self.k, hilfe.gelesen(daten, T1), jetzt=T1 + 5, pfad="tsm")
        self.assertEqual(e["bericht"]["fehler"], 1)
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM buchung WHERE art='verkauf'"), 0)
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM buchung WHERE art='kauf'"), 446)
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM roh WHERE tag='csvSales'"), 1)   # Rohtext gesichert


class SyndicatorTest(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("synd")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_bestand_vom_29_11(self):
        e = syndicator.verarbeite(self.con, self.k, lies(hilfe.SYND_1, T1), jetzt=T1 + 5, pfad="synd")
        self.assertEqual(e["ergebnis"], "ok")
        self.assertEqual(syndicator.bestand_summe(self.con), (89, 1158))                 # handelbar, ohne laufende Auktionen
        self.assertEqual(syndicator.bestand_summe(self.con, mit_auktionen=True), (97, 1168))
        self.assertEqual(syndicator.bestand_summe(self.con, nur_handelbar=False, mit_auktionen=True), (165, 1581))
        gold = {z[0]: z[1] for z in self.con.execute("SELECT charakter, kupfer FROM gold_stand WHERE quelle='syndicator'")}
        self.assertEqual(gold["Tom Eiche-PvP"], 8344325)
        a = self.con.execute("SELECT * FROM bestand WHERE ort='auktion' AND item_id=248699").fetchone()
        self.assertEqual((a["menge"], a["ablauf"], a["auktion_id"], a["gebunden"]), (1, 1795935422, 332795530, 0))
        self.assertIn("Waylaid Crate", a["link"])

    def test_neue_aufnahme_nur_bei_aenderung(self):
        syndicator.verarbeite(self.con, self.k, lies(hilfe.SYND_1, T1), jetzt=T1 + 5, pfad="synd")
        e = syndicator.verarbeite(self.con, self.k, lies(hilfe.SYND_2, T2), jetzt=T2 + 5, pfad="synd")
        self.assertEqual(e["hinweis"], "3 Charaktere, 1 mit geaendertem Bestand")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM bestand_aufnahme").fetchone()[0], 4)
        self.assertEqual(syndicator.bestand_summe(self.con), (90, 1156))
        self.assertEqual(syndicator.verarbeite(self.con, self.k, lies(hilfe.SYND_2, T2), jetzt=T2 + 9, pfad="synd")["ergebnis"], "bekannt")

    def test_halbe_datei_wird_abgewiesen(self):
        e = syndicator.verarbeite(self.con, self.k, hilfe.gelesen(hilfe.SYND_1.read_bytes()[:40000], T1), jetzt=T1, pfad="synd")
        self.assertEqual(e["ergebnis"], "abgewiesen")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM bestand").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
