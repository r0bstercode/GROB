"""Spezialisierungen, Welle 7 (04.12.2026): belegt aus den Spieldaten (spiel_rezept.verlangt_zauber, spiel_spezialisierung), ob ein
Charakter eine hat aus dem eigenen Addon (eigen_spezialisierung), die geratenen Listen nur noch als Rueckfall. Die Spieldaten sind
hier kleine, selbst gebaute Tabellen; die Kennungen der Spezialisierungen im Test sind ausgedacht."""

import json
import sqlite3
import unittest
from unittest import mock

from handel.auswertung import berufleveln as bl
from handel.daten import db as dbm
from handel.sammler import eigen_rezepte, spieldaten as sd
from tests import hilfe
from tests.test_berufleveln import ERZ, Basis
from tests.test_spieldaten import tabellen
from tests.test_versorgung import T, TRANK

SPEZ_A, SPEZ_B, REITEN = 900011, 900012, 900013       # ausgedachte Zauber: zwei Spezialisierungen der Alchemie, ein Reitzauber


def spiel_tabellen():
    """Die kleinen Spieldaten aus test_spieldaten, dazu: das Rezept 2330 als Gegenstand verlangt SPEZ_A; ein zweites Rezept
    (4000) mit Gegenstand verlangt nichts; ein Gegenstand ausserhalb der Rezepte verlangt REITEN; SPEZ_B ist eine Faehigkeit der
    Alchemie, die kein Gegenstand verlangt (nicht belegt, also nicht dabei)."""
    t = tabellen()
    t["ItemSparse"][5000]["RequiredAbility"] = SPEZ_A
    t["ItemSparse"][5001] = dict(t["ItemSparse"][5000], Display="Recipe: Frei", RequiredAbility=0, RequiredSkillRank=10)
    t["ItemSparse"][6000]["RequiredAbility"] = REITEN
    t["Item"][5001] = dict(ClassID=9, SubclassID=6, IconFileDataID=1)
    t["SpellName"].update({4000: dict(Name="Freier Trank"), SPEZ_A: dict(Name="Trankmeister"), SPEZ_B: dict(Name="Elixiermeister"),
                           REITEN: dict(Name="Reiten")})
    t["SpellEffect"][5] = dict(_beziehung=4000, DifficultyID=0, Effect=24, EffectItemType=118, EffectBasePointsF=1.0, EffectIndex=0)
    sla = t["SkillLineAbility"]
    sla[6] = dict(ID=6, SkillLine=171, Spell=4000, MinSkillLineRank=1, TrivialSkillLineRankLow=20, TrivialSkillLineRankHigh=40, AcquireMethod=0)
    sla[7] = dict(ID=7, SkillLine=171, Spell=SPEZ_A, MinSkillLineRank=1, TrivialSkillLineRankLow=0, TrivialSkillLineRankHigh=0, AcquireMethod=0)
    sla[8] = dict(ID=8, SkillLine=171, Spell=SPEZ_B, MinSkillLineRank=1, TrivialSkillLineRankLow=0, TrivialSkillLineRankHigh=0, AcquireMethod=0)
    t["ItemEffect"][52] = dict(TriggerType=6, SpellID=4000)
    t["ItemXItemEffect"][3] = dict(ItemEffectID=52, _beziehung=5001)
    return t


def spiel_daten():
    t = spiel_tabellen()
    rz = sd.rezepte(t)
    return dict(items=sd.items(t), rezepte=rz, spezialisierungen=sd.spezialisierungen(t, rz), bericht=dict(build="1.60.1.71139", sekunden=0.1))


class Spieldaten(unittest.TestCase):
    def test_verlangt_und_spezialisierungen(self):
        t = spiel_tabellen()
        rz = {r["zauber"]: r for r in sd.rezepte(t)}
        self.assertEqual(rz[2330]["verlangt_zauber"], SPEZ_A)
        self.assertEqual(rz[4000]["verlangt_zauber"], 0)                  # Gegenstand, verlangt nichts
        self.assertIsNone(rz[3170]["verlangt_zauber"])                    # vom Lehrer: die Spieldaten sagen nichts
        self.assertEqual(sd.spezialisierungen(t, list(rz.values())), [dict(zauber=SPEZ_A, beruf="alchemy", name="Trankmeister")])

    def test_ohne_feld_in_alten_tabellen(self):
        # ItemSparse ohne RequiredAbility (wie die Tabellen in test_spieldaten): 0, kein Fehler
        rz = {r["zauber"]: r for r in sd.rezepte(tabellen())}
        self.assertEqual(rz[2330]["verlangt_zauber"], 0)

    def test_spezialisierung_nur_im_eigenen_beruf(self):
        t = spiel_tabellen()
        t["SkillLineAbility"][7]["SkillLine"] = 164                       # SPEZ_A gehoert zur Schmiedekunst, das Rezept zur Alchemie
        self.assertEqual(sd.spezialisierungen(t, sd.rezepte(t)), [])


class Migration(unittest.TestCase):
    ALT = """CREATE TABLE spiel_rezept (zauber INTEGER PRIMARY KEY, beruf TEXT NOT NULL, name TEXT, produkt TEXT, ausbeute INTEGER NOT NULL
             DEFAULT 1, fertigkeit INTEGER, stufe_gelb INTEGER, stufe_gruen INTEGER, stufe_grau INTEGER, rezept_item TEXT, erwerb INTEGER,
             build TEXT NOT NULL)"""

    def test_alte_tabelle_bekommt_die_spalte(self):
        con = sqlite3.connect(":memory:")
        con.execute(self.ALT)
        con.execute("INSERT INTO spiel_rezept (zauber, beruf, build) VALUES (1, 'alchemy', 'x')")
        self.assertEqual(sd.migriere(con), ["spiel_rezept.verlangt_zauber"])
        self.assertEqual(sd.migriere(con), [])                            # zweimal: nichts mehr zu tun
        sd.richte_ein(con)
        self.assertEqual(con.execute("SELECT zauber, verlangt_zauber FROM spiel_rezept").fetchall(), [(1, None)])
        self.assertEqual(con.execute("SELECT COUNT(*) FROM spiel_spezialisierung").fetchone()[0], 0)

    def test_neue_datenbank(self):
        con = sqlite3.connect(":memory:")
        sd.richte_ein(con)
        self.assertIn("verlangt_zauber", {z[1] for z in con.execute("PRAGMA table_info(spiel_rezept)")})
        self.assertEqual(sd.migriere(con), [])


class Uebernahme(unittest.TestCase):
    def setUp(self):
        self.con, self.konfig, self.ordner = hilfe.neue_db("spezialisierungen")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_speichert_und_liest_nach_neuer_fassung_neu(self):
        with mock.patch.object(sd.icons, "client_version", return_value="1.60.1.71139"):
            sd.uebernimm(self.con, self.konfig, T, daten=spiel_daten())
            self.assertEqual([tuple(z) for z in self.con.execute("SELECT zauber, beruf, name FROM spiel_spezialisierung")], [(SPEZ_A, "alchemy", "Trankmeister")])
            self.assertEqual({z[0]: z[1] for z in self.con.execute("SELECT zauber, verlangt_zauber FROM spiel_rezept")}, {2330: SPEZ_A, 3170: None, 4000: 0, 7418: None})
            stand = dbm.meta_lies(self.con, sd.MERKER)
            self.assertTrue(stand.endswith("|f%d" % sd.FASSUNG))
            # gleicher Stand: kein neues Lesen
            with mock.patch.object(sd, "lies", side_effect=AssertionError("darf nicht lesen")):
                sd.uebernimm(self.con, self.konfig, T + 60)
            # ein Stand aus der Zeit vor Welle 7 (ohne Fassung): wird neu gelesen
            with self.con:
                dbm.meta_setze(self.con, sd.MERKER, stand.rsplit("|", 1)[0])
            with mock.patch.object(sd, "lies", return_value=spiel_daten()) as lies:
                self.assertIn("Spieldaten", sd.uebernimm(self.con, self.konfig, T + 120))
            self.assertEqual(lies.call_count, 1)


class EigenesAddon(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("spez_addon")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def ablage(self, spez=None, zeit=T):
        wer = dict(vorname="Tom", realmRoh="", realm="PvP", guid="00B1C2D3", zeit=zeit)
        if spez is not None:
            wer.update(spez={i + 1: z for i, z in enumerate(spez)}, spezZeit=zeit)
        return dict(berufeWer={"Tom Eiche": wer}, berufe={"Tom Eiche": {"Alchemy": dict(linie=171, rang=200, max=225, zeit=zeit)}})

    def test_ablage_mit_und_ohne_feld(self):
        with self.con:
            eigen_rezepte.uebernimm(self.con, self.k, self.ablage(), 1, T, T)              # aelteres Addon: kein Feld
        self.assertIsNone(eigen_rezepte.spezialisierungen(self.con, "Tom Eiche-PvP"))
        with self.con:
            eigen_rezepte.uebernimm(self.con, self.k, self.ablage([SPEZ_B, SPEZ_A, SPEZ_A]), 1, T, T)
        self.assertEqual(eigen_rezepte.spezialisierungen(self.con, "Tom Eiche-PvP"), {SPEZ_A, SPEZ_B})
        self.assertEqual(json.loads(self.con.execute("SELECT zauber FROM eigen_spezialisierung").fetchone()[0]), [SPEZ_A, SPEZ_B])
        with self.con:
            eigen_rezepte.uebernimm(self.con, self.k, self.ablage([], T + 10), 1, T, T + 10)   # neuer Stand: keine mehr
        self.assertEqual(eigen_rezepte.spezialisierungen(self.con, "Tom Eiche-PvP"), set())
        with self.con:
            eigen_rezepte.uebernimm(self.con, self.k, self.ablage([SPEZ_A], T + 5), 1, T, T + 20)   # aelterer Stand: bleibt
            eigen_rezepte.uebernimm(self.con, self.k, self.ablage(), 1, T, T + 30)                  # ohne Feld: bleibt
        self.assertEqual(eigen_rezepte.spezialisierungen(self.con, "Tom Eiche-PvP"), set())

    def test_alte_datenbank_ohne_tabelle(self):
        con = sqlite3.connect(":memory:")
        self.assertIsNone(eigen_rezepte.spezialisierungen(con, "Tom Eiche-PvP"))
        self.assertIsNone(bl.addon_spezialisierungen(con, "Tom Eiche-PvP"))
        self.assertEqual(bl.spez_spieldaten(con), dict(rezepte={}, ids={}))


class Quelle(unittest.TestCase):
    def test_reihenfolge(self):
        sr = dict(belegt={1: "Trankmeister", 2: None}, zauber={1: "Andere", 3: "Aus Specs"}, namen={"Wolfshead Helm": "Tribal Leatherworking"},
                  anfang=(("Gnomish ", "Gnomish Engineer"),), vermutet=set())
        self.assertEqual(bl.spez_quelle(dict(zauber=1, name="x"), sr), ("Trankmeister", "spieldaten"))
        self.assertEqual(bl.spez_quelle(dict(zauber=2, name="Wolfshead Helm"), sr), (None, "spieldaten"))    # belegt: keine
        self.assertEqual(bl.spez_quelle(dict(zauber=3, name="x"), sr), ("Aus Specs", "specs"))
        self.assertEqual(bl.spez_quelle(dict(zauber=4, name="Wolfshead Helm"), sr), ("Tribal Leatherworking", "vermutet"))
        self.assertEqual(bl.spez_quelle(dict(zauber=5, name="Gnomish Thing"), sr), ("Gnomish Engineer", "vermutet"))
        self.assertEqual(bl.spez_quelle(dict(zauber=6, name="Gnomish Universal Remote"), sr), (None, None))
        self.assertEqual(bl.spez_von(dict(zauber=1, name="x"), sr), "Trankmeister")


GNOM = 995002


class Weg(Basis):
    """Wie test_berufleveln_welle6.Spezialisierung, aber mit Spieldaten: das billigere Rezept GNOM braucht laut Spieldaten SPEZ_A."""

    def setUp(self):
        super().setUp()
        bl._DATEI_CACHE.clear()
        self.addCleanup(bl._DATEI_CACHE.clear)
        for name, datei in (("_specs_pfad", "Specs.lua"), ("_fojji_pfad", "FojjiCore.lua")):
            w = mock.patch.object(bl, name, return_value=self.ordner / datei)
            w.start()
            self.addCleanup(w.stop)
        with self.con:
            sd.richte_ein(self.con)
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, stufe_gelb, stufe_gruen, stufe_grau, herkunft, "
                             "rezept_item, lernkosten, bekannt_seit) VALUES (?,?,?,?,1,1,30,40,60,'lehrer',NULL,0,?)", (GNOM, "alchemy", "Wolfshead Helm", TRANK, T))
            self.con.execute("INSERT INTO rezept_alle_zutat VALUES (?,?,?)", (GNOM, ERZ, 1))
            self.con.execute("INSERT INTO spiel_spezialisierung (zauber, beruf, name, build) VALUES (?,?,?,?)", (SPEZ_A, "alchemy", "Trankmeister", "b"))

    def verlangt(self, zauber):
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO spiel_rezept (zauber, beruf, build, verlangt_zauber) VALUES (?,?,?,?)", (GNOM, "alchemy", "b", zauber))

    def addon(self, spez):
        with self.con:
            eigen_rezepte.richte_ein(self.con)
            self.con.execute("INSERT OR REPLACE INTO eigen_spezialisierung (charakter, zauber, zeit, uebernommen) VALUES (?,?,?,?)",
                             (self.c, json.dumps(spez), T, T))

    def namen(self, erg):
        return {s["rezept"]["name"] for s in erg["schritte"]}

    def test_belegt_statt_vermutet(self):
        self.verlangt(SPEZ_A)
        erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Billig"})
        h = [x for x in erg["hinweise"] if "Spezialisierung" in x]
        self.assertEqual(len(h), 1, erg["hinweise"])
        self.assertIn("Trankmeister: Wolfshead Helm", h[0])               # nicht mehr "Stammeslederer (Zuordnung vermutet)"
        self.assertNotIn("vermutet", h[0])
        self.assertIn("das Addon merkt es beim nächsten Einloggen", h[0])

    def test_spieldaten_sagen_keine(self):
        self.verlangt(0)                                                  # der Name passt zur Vermutung, die Spieldaten sagen: frei
        erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Wolfshead Helm"})
        self.assertFalse(any("Spezialisierung" in x for x in erg["hinweise"]))

    def test_ohne_spieldaten_bleibt_die_vermutung(self):
        erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Billig"})
        self.assertTrue(any("Stammeslederer (Zuordnung vermutet): Wolfshead Helm" in x for x in erg["hinweise"]), erg["hinweise"])

    def test_addon_sagt_er_hat_sie(self):
        self.verlangt(SPEZ_A)
        self.addon([SPEZ_A])
        erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Wolfshead Helm"})
        self.assertEqual(erg["spezialisierungen"], ["Trankmeister"])

    def test_addon_sagt_keine_vor_fojjicore(self):
        self.verlangt(SPEZ_A)
        self.addon([])
        with mock.patch.object(bl, "prof_specs", return_value={"Rob--00B1C2D3": ("Rob", {SPEZ_A})}):
            erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Billig"})
        self.assertEqual(erg["spezialisierungen"], [])
        self.assertTrue(any("laut den Daten hat Rob sie nicht" in x for x in erg["hinweise"]), erg["hinweise"])

    def test_fojjicore_kennung_ueber_die_spieldaten_gedeutet(self):
        self.verlangt(SPEZ_A)                                             # ohne Addon-Stand und ohne Specs.lua
        with mock.patch.object(bl, "prof_specs", return_value={"Rob--00B1C2D3": ("Rob", {SPEZ_A})}):
            erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Wolfshead Helm"})
        self.assertEqual(erg["spezialisierungen"], ["Trankmeister"])


if __name__ == "__main__":
    unittest.main()
