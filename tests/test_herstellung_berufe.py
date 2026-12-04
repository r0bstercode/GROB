"""Herstellung ohne feste Annahme 'Schmied' (Welle 4, Agent B).

[herstellung] berufe waehlt die Berufe des Herstellungsfalls (marktdaten.fall_schmied); leer nimmt das Programm die Herstellungsberufe
der eigenen Charaktere ohne reine Sammelberufe, und ohne jedes Wissen ueber eigene Berufe jedes Rezept der Startliste. 'Schmiede'
steht in Texten nur bei Schmiedekunst. Die Rezeptpruefung im Importbericht nennt die Startrezepte, die kein eigener Charakter kennt.
Die Anker der Marktpruefung kommen aus [sammler] und [quellen] anker_items statt aus dem Code.
"""

import unittest

from handel.auswertung import empfehlungen, importbericht, marktdaten
from handel.fenster import handelnseiten
from handel.sammler import oeffentlich
from tests import hilfe
from tests.test_oeffentlich import STAND
from tests.test_rechenkorrekturen import Werkzeug


class Berufe(unittest.TestCase):
    def setUp(self):
        self.con, self.konfig, self.ordner = hilfe.neue_db("berufe")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def beruf(self, charakter, beruf):
        with self.con:
            self.con.execute("INSERT INTO charakter_beruf (charakter, beruf, rang, quelle, zeit) VALUES (?,?,1,'eigen',1)", (charakter, beruf))

    def test_schreibweise(self):
        self.assertEqual([marktdaten.beruf_schluessel(b) for b in ("Blacksmithing", "First Aid", "first-aid", " Alchemy ", None)],
                         ["blacksmithing", "first-aid", "first-aid", "alchemy", ""])

    def test_eingetragen_geht_vor(self):
        self.beruf("A-R", "Alchemy")
        self.konfig.werte["herstellung"] = dict(berufe=["Blacksmithing", "First Aid"])
        self.assertEqual(marktdaten.herstellberufe(self.con, self.konfig), {"blacksmithing", "first-aid"})

    def test_ableitung_ohne_sammelberufe(self):
        self.konfig.werte["herstellung"] = dict(berufe=[])
        for b in ("Mining", "Herbalism", "Skinning", "Fishing", "Tailoring", "First Aid"):
            self.beruf("A-R", b)
        self.assertEqual(marktdaten.herstellberufe(self.con, self.konfig), {"mining", "tailoring", "first-aid"})      # Verhuetten zaehlt

    def test_ableitung_aus_gelernten_rezepten(self):
        self.konfig.werte.pop("herstellung", None)                       # Abschnitt fehlt ganz: wie leer
        with self.con:
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (1,'engineering','X','i:1',1,1)")
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (1,'A--1',1)")
        self.assertEqual(marktdaten.herstellberufe(self.con, self.konfig), {"engineering"})

    def test_nichts_bekannt(self):
        self.assertEqual(marktdaten.herstellberufe(self.con, self.konfig), set())

    def test_nur_schmieden(self):
        self.assertTrue(marktdaten.nur_schmieden({"blacksmithing"}))
        self.assertTrue(marktdaten.nur_schmieden(["Blacksmithing"]))
        self.assertFalse(marktdaten.nur_schmieden({"blacksmithing", "alchemy"}))
        self.assertFalse(marktdaten.nur_schmieden(set()))
        self.assertFalse(marktdaten.nur_schmieden(None))

    def test_ungelernte_startrezepte(self):
        with self.con:
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (1,'alchemy','Trank','i:1',1,1)")
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (2,'blacksmithing','Helm','i:2',1,1)")
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (2,'A--1',1)")
        self.konfig.werte["quellen"]["start_rezepte"] = ["Trank", "helm", "Gibt es nicht"]
        self.assertEqual(importbericht.ungelernte_startrezepte(self.con, self.konfig), [("Trank", "alchemy")])
        d = dict(import_={})
        texte = [t for t in importbericht.fehlende_daten(self.con, self.konfig, d) if "kennt keiner" in t]
        self.assertEqual(len(texte), 1)
        self.assertIn("Trank:", texte[0])
        self.assertIn("ein Charakter mit Alchemie", texte[0])
        self.assertNotIn("Stoneshield", "".join(importbericht.fehlende_daten(self.con, self.konfig, d)))
        self.konfig.werte["quellen"]["start_rezepte"] = []
        self.assertEqual(importbericht.ungelernte_startrezepte(self.con, self.konfig), [])


class Anker(unittest.TestCase):
    def test_anker(self):
        k = hilfe.konfig()
        k.werte["sammler"]["anker_items"] = ["i:1", "i:2"]
        k.werte["quellen"]["anker_items"] = []
        self.assertEqual(oeffentlich.anker_items(k), ["i:1", "i:2"])        # leer: wie [sammler]
        k.werte["quellen"]["anker_items"] = ["i:3", "i:1"]
        self.assertEqual(oeffentlich.anker_items(k), ["i:1", "i:2", "i:3"])
        del k.werte["quellen"]["anker_items"]
        self.assertEqual(oeffentlich.anker_items(k), ["i:1", "i:2"])

    def test_keine_festen_anker_im_code(self):
        import inspect
        self.assertNotIn("12359", inspect.getsource(oeffentlich.pruefe_anker))
        self.assertNotIn("13455", inspect.getsource(oeffentlich.pruefe_anker))


class Texte(unittest.TestCase):
    def fall(self, beruf, **kw):
        f = dict(rezept="R", beruf=beruf, urteil="lohnt", vorteil=5000, vorteil_markt=5000, vorteil_eigen=None, fehlend=[], auswahl=True,
                 produkt=dict(item_id=1, name="Ding"), zeit=STAND, stueck=1, verkauf=dict(stueck=0), roh=100, zukauf=200, offen=[], zutaten=[])
        f.update(kw)
        return f

    def test_ueberschrift_regel(self):
        # seit D-1 gibt es die Kachel nicht mehr; die Ueberschrift der Chancen-Tabelle ("Schmieden"/"Herstellen gegen Rohverkauf")
        # haengt nur an den bekannten Berufen, nicht mehr am Beruf des besten Falls
        self.assertTrue(marktdaten.nur_schmieden({"blacksmithing"}))
        self.assertFalse(marktdaten.nur_schmieden({"alchemy"}))
        self.assertFalse(marktdaten.nur_schmieden({"alchemy", "blacksmithing"}))
        self.assertFalse(marktdaten.nur_schmieden(None))

    def test_empfehlung(self):
        con, k, ordner = hilfe.neue_db("berufe_text")
        try:
            schmied = empfehlungen._aus_schmiede(con, k, STAND, [self.fall("blacksmithing")])[0]
            koch = empfehlungen._aus_schmiede(con, k, STAND, [self.fall("cooking")])[0]
        finally:
            hilfe.raeume_auf(con, ordner)
        self.assertEqual((schmied["quelle"], koch["quelle"]), ("schmiede", "schmiede"))      # der Schluessel bleibt
        self.assertTrue(schmied["grund"].startswith("R schmieden:"))
        self.assertTrue(koch["grund"].startswith("R herstellen:"))
        self.assertIn("Schmieden", schmied["kurz"])
        self.assertIn("Herstellen", koch["kurz"])
        self.assertNotIn("Schmied", koch["kurz"])


class Fall(Werkzeug):
    """Der Herstellungsfall waehlt die Rezepte der Startliste nach Beruf."""

    def setUp(self):
        super().setUp()
        self.ware(900110, "Testhelm", min_=100000)
        self.ware(900111, "Testbarren", min_=2000)
        self.orderbuch(900111, [(2000, 50)])
        self.rezept(991001, "Testhelm", 900110, [(900111, 10)])          # Blacksmithing
        self.ware(900120, "Testtrank", min_=90000)
        with self.con:
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (991002,'alchemy','Testtrank','i:900120',1,?)", (STAND,))
            self.con.execute("INSERT INTO rezept_alle_zutat (zauber, item, menge) VALUES (991002,'i:900111',2)")
        self.konfig.werte["quellen"]["start_rezepte"] = list(self.konfig.werte["quellen"]["start_rezepte"]) + ["Testtrank"]

    def rezepte(self, berufe):
        self.konfig.werte["herstellung"] = dict(berufe=berufe)
        return sorted(f["rezept"] for f in marktdaten.fall_schmied(self.con, self.konfig, self.jetzt, alle=True) or [])

    def test_auswahl_nach_beruf(self):
        self.assertEqual(self.rezepte(["Blacksmithing"]), ["Testhelm"])
        self.assertEqual(self.rezepte(["Alchemy"]), ["Testtrank"])
        self.assertEqual(self.rezepte(["Cooking"]), [])
        self.assertEqual(self.rezepte([]), ["Testhelm", "Testtrank"])                    # nichts ueber eigene Berufe bekannt
        with self.con:
            self.con.execute("INSERT INTO charakter_beruf (charakter, beruf, rang, quelle, zeit) VALUES ('A-R','Alchemy',1,'eigen',1)")
            self.con.execute("INSERT INTO charakter_beruf (charakter, beruf, rang, quelle, zeit) VALUES ('A-R','Fishing',1,'eigen',1)")
        self.assertEqual(self.rezepte([]), ["Testtrank"])                                # abgeleitet: Alchemie (Angeln zaehlt nicht)

    def test_bericht_und_seite(self):
        self.konfig.werte["herstellung"] = dict(berufe=["Alchemy"])
        self.geprueft()
        md = importbericht.bericht_md(importbericht.baue(self.con, self.konfig, self.jetzt))
        self.assertIn("## Fall 1: Hergestelltes Produkt gegen Rohverkauf", md)
        html = handelnseiten.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {})
        self.assertIn("Herstellen gegen Rohverkauf", html)                       # seit D-1 Ueberschrift der Chancen-Tabelle statt Kachel
        self.assertNotIn("Schmieden gegen Rohverkauf", html)
        self.konfig.werte["herstellung"] = dict(berufe=["Blacksmithing"])
        md = importbericht.bericht_md(importbericht.baue(self.con, self.konfig, self.jetzt))
        self.assertIn("## Fall 1: Schmiedeprodukt gegen Rohverkauf", md)
        self.assertIn("Schmieden gegen Rohverkauf", handelnseiten.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {}))


class OhneTabellen(unittest.TestCase):
    def test_leere_datenbank(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        k = hilfe.konfig()
        k.werte["quellen"]["start_rezepte"] = ["Testhelm"]
        try:
            self.assertEqual(marktdaten.herstellberufe(con, k), set())
            self.assertEqual(importbericht.ungelernte_startrezepte(con, k), [])
        finally:
            con.close()


if __name__ == "__main__":
    unittest.main()
