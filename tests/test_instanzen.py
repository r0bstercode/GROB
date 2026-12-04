"""Instanzen und Aktivitaetszusaetze (Consumable-Advisor-Plan, CA4)."""

import shutil
import tomllib
import unittest

from handel import konfig as konfigm
from handel.auswertung import instanzen, verbrauchsgueter, versorgung
from tests import hilfe


class EchteDatei(unittest.TestCase):
    """Die mitgelieferte instanzen.toml ist fehlerfrei und passt zum gemeinsamen Katalog."""

    def setUp(self):
        self.k = konfigm.Konfig(hilfe.konfig().werte, "test", hilfe.HIER.parent / "einstellungen.toml", hilfe.TMP)
        self.gemeinsam = verbrauchsgueter.lade(self.k)
        self.daten = instanzen.lade(self.k)

    def test_fehlerfrei(self):
        self.assertEqual(self.daten["fehler"], [])
        for k in ("onyxia", "hyjal-summit", "barrow-deeps", "mount-hyjal", "scholomance", "stratholme", "brd", "lbrs", "ubrs", "dire-maul"):
            self.assertIn(k, self.daten["instanzen"])
        for k in ("angeln", "bergbau", "kraeuter", "aoe", "elite", "wildtiere", "elementare", "unterwasser", "speedrun"):
            self.assertIn(k, self.daten["zusaetze"])

    def test_raids_wie_im_kalender(self):
        i = self.daten["instanzen"]
        self.assertEqual([(i[k]["spieler"], i[k]["art"]) for k in ("barrow-deeps", "hyjal-summit", "onyxia")],
                         [(10, "Raid"), (20, "Raid"), (40, "Raid")])
        self.assertEqual(i["mount-hyjal"]["art"], "Zone")

    def test_natural_flasks_passen_zu_den_zonen(self):
        # Die drei Zonen aus wirkt_nur_in der Natural-Flasks sind genau als Instanzen bekannt.
        flask = self.gemeinsam["nach_id"][274275]
        wirkt = sorted(e["kennung"] for e in self.daten["instanzen"].values() if versorgung.wirkt_hier(flask, e["zone"]))
        self.assertEqual(wirkt, ["barrow-deeps", "hyjal-summit", "mount-hyjal"])
        for z in flask["wirkt_nur_in"]:
            self.assertIsNotNone(instanzen.instanz_fuer_zone(self.daten, z))

    def test_schutz_nur_onyxia_feuer(self):
        mit = {k: e["schutz"] for k, e in self.daten["instanzen"].items() if e["schutz"]}
        self.assertEqual(mit, {"onyxia": ["feuer"]})
        ids = [e["id"] for e in instanzen.schutz_items(self.gemeinsam, self.daten["instanzen"]["onyxia"])]
        self.assertEqual(ids, [13457])
        self.assertEqual(instanzen.schutz_items(self.gemeinsam, self.daten["instanzen"]["scholomance"]), [])
        self.assertEqual(instanzen.schutz_items(self.gemeinsam, None), [])

    def test_leere_schutzlisten_erklaert(self):
        for e in self.daten["instanzen"].values():
            self.assertTrue(e["hinweis"], e["kennung"])
            self.assertEqual(e["beleg"], "vermutet", e["kennung"])
            self.assertTrue(e["quelle"], e["kennung"])

    def test_zusaetze_aus_katalog(self):
        z = self.daten["zusaetze"]
        self.assertEqual([e["name"] for e in instanzen.zusatz_items(self.gemeinsam, z["unterwasser"])], ["Draught of Water Breathing"])
        self.assertEqual([e["id"] for e in instanzen.zusatz_items(self.gemeinsam, z["wildtiere"])], [250955])
        self.assertEqual([e["id"] for e in instanzen.zusatz_items(self.gemeinsam, z["elementare"])], [250954])
        for e in z.values():
            self.assertTrue(set(e["items"]) <= set(self.gemeinsam["nach_id"]), e["kennung"])
            if not e["items"]:
                self.assertTrue(e["hinweis"], e["kennung"])

    def test_zone_ohne_gross_klein(self):
        self.assertEqual(instanzen.instanz_fuer_zone(self.daten, "onyxia's lair")["kennung"], "onyxia")
        self.assertEqual(instanzen.instanz_fuer_zone(self.daten, " Dire Maul ")["kennung"], "dire-maul")
        # Obere und untere Spire teilen sich die Zone; die zuerst genannte gilt.
        self.assertEqual(instanzen.instanz_fuer_zone(self.daten, "Blackrock Spire")["kennung"], "lbrs")
        self.assertIsNone(instanzen.instanz_fuer_zone(self.daten, "Winterspring"))
        self.assertIsNone(instanzen.instanz_fuer_zone(self.daten, None))
        self.assertIsNone(instanzen.instanz_fuer_zone(self.daten, ""))


class Pruefung(unittest.TestCase):

    def setUp(self):
        self.gemeinsam = verbrauchsgueter.pruefe({"item": [
            dict(name="Greater Fire Protection Potion", id=13457, platz="Schutztrank", schule="feuer"),
            dict(name="Greater Frost Protection Potion", id=13456, platz="Schutztrank", schule="frost"),
            dict(name="Juju Ember", id=12455, platz="Schutztrank"),
            dict(name="Elixir of Fire", id=99, platz="Schulbuff", schule="feuer"),
            dict(name="Swiftness Potion", id=2459, platz="Spezial"),
        ]})

    def test_kennung_pflicht_und_eindeutig(self):
        roh = tomllib.loads('''
[[instanz]]
name = "Ohne"
zone = "X"
[[instanz]]
kennung = "mit leer"
zone = "X"
[[instanz]]
kennung = "a"
zone = "X"
[[instanz]]
kennung = "A"
zone = "Y"
[[zusatz]]
kennung = "z"
[[zusatz]]
kennung = "z"
''')
        d = instanzen.pruefe(roh)
        self.assertEqual(list(d["instanzen"]), ["a"])
        self.assertEqual(list(d["zusaetze"]), ["z"])
        self.assertEqual(len(d["fehler"]), 4)

    def test_felder_geprueft_ohne_ausnahme(self):
        roh = {"instanz": [dict(kennung="x", art="Burg", schutz=["feuer", "eis", "feuer"], spieler=0, offen_ab="9.12.", beleg="gemessen",
                                farbe="rot")]}
        d = instanzen.pruefe(roh)
        e = d["instanzen"]["x"]
        self.assertEqual((e["art"], e["zone"], e["schutz"], e["spieler"], e["offen_ab"], e["beleg"], e["name"]),
                         ("Zone", None, ["feuer"], None, None, "vermutet", "x"))
        # art, zone, eis, spieler, offen_ab, beleg, farbe
        self.assertEqual(len(d["fehler"]), 7)
        self.assertIsNone(instanzen.instanz_fuer_zone(d, "x"))

    def test_schutz_items_nur_schutztraenke_der_schule(self):
        inst = dict(kennung="o", schutz=["feuer"])
        self.assertEqual([e["id"] for e in instanzen.schutz_items(self.gemeinsam, inst)], [13457])
        self.assertEqual(instanzen.schutz_items(self.gemeinsam, dict(kennung="l", schutz=[])), [])

    def test_unbekannte_itemnummer_faellt_weg(self):
        roh = {"zusatz": [dict(kennung="z", items=[2459, 1234, "Swiftness", 2459, True])]}
        d = instanzen.pruefe(roh, gemeinsam=self.gemeinsam)
        self.assertEqual(d["zusaetze"]["z"]["items"], [2459])
        self.assertEqual(len(d["fehler"]), 3)
        self.assertEqual([e["name"] for e in instanzen.zusatz_items(self.gemeinsam, d["zusaetze"]["z"])], ["Swiftness Potion"])
        self.assertEqual(instanzen.zusatz_items(self.gemeinsam, None), [])

    def test_ohne_katalog_kein_nachschlagen(self):
        d = instanzen.pruefe({"zusatz": [dict(kennung="z", items=[1234])]}, gemeinsam=dict(items=[], nach_id={}, fehler=["fehlt"]))
        self.assertEqual((d["zusaetze"]["z"]["items"], d["fehler"]), ([1234], []))

    def test_falsche_form(self):
        d = instanzen.pruefe({"instanz": {"kennung": "x"}, "zusatz": [dict(kennung="z", items="2459")]})
        self.assertEqual(d["instanzen"], {})
        self.assertEqual(len(d["fehler"]), 2)


class Datei(unittest.TestCase):

    def setUp(self):
        self.ordner = hilfe.neuer_ordner("instanzen")
        self.k = konfigm.Konfig(hilfe.konfig().werte, "test", self.ordner / "einstellungen.toml", self.ordner)

    def tearDown(self):
        shutil.rmtree(self.ordner, ignore_errors=True)

    def test_fehlt(self):
        d = instanzen.lade(self.k)
        self.assertEqual((d["instanzen"], d["zusaetze"]), ({}, {}))
        self.assertIn("fehlt", d["fehler"][0])

    def test_kaputt(self):
        (self.ordner / instanzen.DATEI).write_text("[[instanz]\n", encoding="utf8")
        d = instanzen.lade(self.k)
        self.assertIn("nicht lesbar", d["fehler"][0])

    def test_mit_bom_und_ohne_katalog(self):
        (self.ordner / instanzen.DATEI).write_text('﻿[[zusatz]]\nkennung = "z"\nitems = [5]\n', encoding="utf8")
        d = instanzen.lade(self.k)
        self.assertEqual(d["zusaetze"]["z"]["items"], [5])
        self.assertEqual(d["fehler"], [])


if __name__ == "__main__":
    unittest.main()
