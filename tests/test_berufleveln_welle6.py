"""Beruf leveln, Welle 6 (04.12.2026): Abklingzeit weiter als Liste (die Daten kennen keine), Rezepte einer Spezialisierung nur mit
der Spezialisierung (FojjiCore.lua profSpecs und Specs.lua des Nutzers zur Laufzeit, sonst vermutet ueber Rezeptnamen; keine
festen Kennungen), Rezepte aus dem AH nie stillschweigend (Hinweis mit Preis und Herkunft, gebundene nie im AH), und im Spiel der
Hinweis auf die Rangkosten immer sichtbar (knappe Form im Fuss). Alle Kennungen hier sind ausgedacht."""

import re
import subprocess
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

from handel.auswertung import berufleveln as bl
from tests.geld_lua import GELD_LUA, buchstaben
from tests.test_berufleveln import BILLIG, ERZ, REZEPT_ITEM, Basis
from tests.test_berufsvorlage_spiel import SPIEL
from tests.test_grob_fenster import QUELLE
from tests.test_grob_listen_s2d import HARNESS, LUA, ohne_farbe
from tests.test_versorgung import T, TRANK

GNOM = 995002                   # "Gnomish Shrink Ray": braucht Gnomeningenieur (laut der Specs.lua des Tests)
SPEZ_GNOM, SPEZ_GOBLIN = 900001, 900002     # ausgedachte Kennungen der Spezialisierungen


def specs_lua(unlocks):
    """Eine Specs.lua wie die des Nutzers, mit ausgedachten Kennungen."""
    return ('D.specs = {\n    { slug = "engineering", name = "Engineering", paths = {\n'
            '        { spell = %d, name = "Gnomish Engineer", group = "eng", level = 30, steps = {} },\n'
            '        { spell = %d, name = "Goblin Engineer", group = "eng", level = 30, steps = {} },\n    } },\n}\n'
            'D.specUnlocks = {\n%s}\n' % (SPEZ_GNOM, SPEZ_GOBLIN, "".join("    [%d] = { %s },\n" % (s, ", ".join(map(str, zz)))
                                                                         for s, zz in unlocks.items())))


class Abklingzeit(unittest.TestCase):
    def test_vermutete_faelle(self):
        self.assertTrue(bl.hat_abklingzeit(dict(zauber=1, name="Cured Rugged Hide")))
        self.assertTrue(bl.hat_abklingzeit(dict(zauber=1, name="Mooncloth")))
        self.assertFalse(bl.hat_abklingzeit(dict(zauber=1, name="Mooncloth Robe")))
        self.assertTrue(bl.hat_abklingzeit(dict(zauber=1, name="Refined Deeprock Salt")))
        self.assertTrue(bl.hat_abklingzeit(dict(zauber=1317279, name="Transmute: Legionite")))
        self.assertFalse(bl.hat_abklingzeit(dict(zauber=19058, name="Rugged Armor Kit")))


class Spezialisierungsdaten(unittest.TestCase):
    def setUp(self):
        bl._DATEI_CACHE.clear()

    def test_specs_lua_und_vermutung(self):
        with tempfile.TemporaryDirectory() as ordner:
            (Path(ordner) / "Specs.lua").write_text(specs_lua({SPEZ_GNOM: (111, 222), SPEZ_GOBLIN: (333,)}), encoding="utf8")
            k = types.SimpleNamespace(rezeptdatei=Path(ordner) / "Recipes.lua")
            self.assertEqual(bl.specs_lua(k)["ids"], {SPEZ_GNOM: ("Gnomish Engineer", "engineering"), SPEZ_GOBLIN: ("Goblin Engineer", "engineering")})
            sr = bl.spez_rezepte(k, "engineering")
        self.assertEqual(sr["zauber"], {111: "Gnomish Engineer", 222: "Gnomish Engineer", 333: "Goblin Engineer"})
        # was die Datei sicher zuordnet, ersetzt die Vermutung
        self.assertEqual(sr["anfang"], ())
        self.assertNotIn("Gnomish Engineer", sr["vermutet"])
        self.assertIsNone(bl.spez_von(dict(zauber=1, name="Gnomish Death Ray"), sr))
        # ohne Datei: nur vermutet ueber Rezeptnamen, keine Kennungen
        sr = bl.spez_rezepte(types.SimpleNamespace(rezeptdatei=Path("C:/kein_wow/Recipes.lua")), "engineering")
        self.assertEqual(sr["zauber"], {})
        self.assertEqual(bl.spez_von(dict(zauber=1, name="Gnomish Shrink Ray"), sr), "Gnomish Engineer")
        self.assertEqual(bl.spez_von(dict(zauber=1, name="Goblin Rocket Boots"), sr), "Goblin Engineer")
        self.assertIsNone(bl.spez_von(dict(zauber=1, name="Gnomish Universal Remote"), sr))
        self.assertIn("Gnomish Engineer", sr["vermutet"])
        self.assertEqual(sr["namen"]["Dragonscale Breastplate"], "Dragonscale Leatherworking")
        self.assertEqual(sr["namen"]["Truesilver Breastplate"], "Armorsmith")
        self.assertEqual(bl.spez_von(dict(zauber=1, name="Wolfshead Helm"), sr), "Tribal Leatherworking")
        self.assertIsNone(bl.spez_von(dict(zauber=1, name="Rugged Leather"), sr))
        # der Namensanfang gilt nur fuer Ingenieurskunst
        sr = bl.spez_rezepte(None, "cooking")
        self.assertIsNone(bl.spez_von(dict(zauber=1, name="Goblin Deviled Clams"), sr))

    def test_keine_festen_kennungen(self):
        quelle = Path(bl.__file__).read_text(encoding="utf8")
        # keine Tabellen mit Zauber-Kennungen (Mengen, Zuordnungen, Tupel von Zahlen ab 1000)
        self.assertEqual(re.findall(r"[{(\[]\s*\d{4,}\s*[,:]", quelle), [])
        self.assertNotIn("Abschrift", quelle)

    def test_prof_specs_aus_fojjicore(self):
        with tempfile.TemporaryDirectory() as ordner:
            p = Path(ordner) / "FojjiCore.lua"
            p.write_text('FojjiCoreDB = {\n["profSpecs"] = {\n["Tom--00B1C2D3"] = {\n["known"] = {\n[%d] = true,\n},\n'
                         '["who"] = "Tom Eiche",\n},\n["Lager--00B1C2D4"] = {\n["known"] = {\n},\n["who"] = "Lager Dienst",\n},\n},\n}\n' % SPEZ_GNOM, encoding="utf8")
            k = types.SimpleNamespace(fojji_sv=p, rezeptdatei=Path(ordner) / "Recipes.lua")
            specs = bl.prof_specs(k)
            # zwei Faeden zugleich (Seite und Export): dasselbe Ergebnis, kein Fehler
            erg = []
            faeden = [threading.Thread(target=lambda: erg.append(bl.prof_specs(k))) for _ in range(4)]
            bl._DATEI_CACHE.clear()
            for f in faeden:
                f.start()
            for f in faeden:
                f.join()
            self.assertEqual(erg, [specs] * 4)
            # zu gross: nicht gelesen, mit Grund
            bl._DATEI_CACHE.clear()
            with mock.patch.object(bl, "SPEZ_GROESSE_MAX", 10):
                self.assertIsNone(bl.prof_specs(k))
                self.assertEqual(bl.spez_zu_gross(k), "FojjiCore.lua")
            bl._DATEI_CACHE.clear()
            self.assertEqual(bl.prof_specs(k), specs)
            self.assertIsNone(bl.spez_zu_gross(k))
        self.assertEqual(specs, {"Tom--00B1C2D3": ("Tom Eiche", {SPEZ_GNOM}), "Lager--00B1C2D4": ("Lager Dienst", set())})
        self.assertIsNone(bl.prof_specs(types.SimpleNamespace(fojji_sv=Path("C:/kein_wow/FojjiCore.lua"))))


class Spezialisierung(Basis):
    def setUp(self):
        super().setUp()
        bl._DATEI_CACHE.clear()
        self.addCleanup(bl._DATEI_CACHE.clear)
        # Dateien des Nutzers nur im eigenen Ordner des Tests
        for name, datei in (("_specs_pfad", "Specs.lua"), ("_fojji_pfad", "FojjiCore.lua")):
            w = mock.patch.object(bl, name, return_value=self.ordner / datei)
            w.start()
            self.addCleanup(w.stop)
        with self.con:
            # GNOM: 1 Erz statt 2, beim Lehrer, gleiche Stufen wie Billig: billiger, braucht aber Gnomeningenieur
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, stufe_gelb, stufe_gruen, stufe_grau, herkunft, "
                             "rezept_item, lernkosten, bekannt_seit) VALUES (?,?,?,?,1,1,30,40,60,'lehrer',NULL,0,?)", (GNOM, "alchemy", "Gnomish Shrink Ray", TRANK, T))
            self.con.execute("INSERT INTO rezept_alle_zutat VALUES (?,?,?)", (GNOM, ERZ, 1))

    def specs(self):
        (self.ordner / "Specs.lua").write_text(specs_lua({SPEZ_GNOM: (GNOM,), SPEZ_GOBLIN: (1,)}), encoding="utf8")

    def namen(self, erg):
        return {s["rezept"]["name"] for s in erg["schritte"]}

    def test_ohne_daten_nicht_im_weg(self):
        self.specs()
        erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Billig"})
        h = [x for x in erg["hinweise"] if "Spezialisierung" in x]
        self.assertEqual(len(h), 1, erg["hinweise"])
        self.assertIn("Gnomeningenieur: Gnomish Shrink Ray", h[0])
        self.assertIn("steht nicht in den Daten", h[0])
        self.assertIsNone(erg["spezialisierungen"])

    def test_mit_spezialisierung_laut_fojjicore(self):
        self.specs()
        with mock.patch.object(bl, "prof_specs", return_value={"Rob--00B1C2D3": ("Rob", {SPEZ_GNOM})}):
            erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Gnomish Shrink Ray"})
        self.assertEqual(erg["spezialisierungen"], ["Gnomish Engineer"])
        self.assertFalse(any("Spezialisierung" in x for x in erg["hinweise"]))

    def test_andere_spezialisierung(self):
        self.specs()
        with mock.patch.object(bl, "prof_specs", return_value={"Rob--00B1C2D3": ("Rob", {SPEZ_GOBLIN})}):
            erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Billig"})
        self.assertTrue(any("laut den Daten hat Rob sie nicht" in x for x in erg["hinweise"]), erg["hinweise"])

    def test_kennung_ohne_specs_lua_nicht_zu_deuten(self):
        with self.con:
            self.con.execute("UPDATE rezept_alle SET name=? WHERE zauber=?", ("Wolfshead Helm", GNOM))
        with mock.patch.object(bl, "prof_specs", return_value={"Rob--00B1C2D3": ("Rob", {SPEZ_GNOM})}):
            erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Billig"})
        self.assertIsNone(erg["spezialisierungen"])
        self.assertTrue(any("Stammeslederer (Zuordnung vermutet): Wolfshead Helm" in x and "steht nicht in den Daten" in x
                            for x in erg["hinweise"]), erg["hinweise"])

    def test_bekanntes_rezept_zeigt_die_spezialisierung(self):
        self.specs()
        with self.con:
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (?,?,?)", (GNOM, "Rob--00B1C2D3", T))
        erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Gnomish Shrink Ray"})
        self.assertEqual(erg["spezialisierungen"], ["Gnomish Engineer"])

    def test_vermutete_zuordnung_ueber_den_namen(self):
        with self.con:
            self.con.execute("UPDATE rezept_alle SET name=? WHERE zauber=?", ("Wolfshead Helm", GNOM))
        erg = self.rechne(1, 30)
        self.assertEqual(self.namen(erg), {"Billig"})
        self.assertTrue(any("Stammeslederer (Zuordnung vermutet): Wolfshead Helm" in x for x in erg["hinweise"]), erg["hinweise"])

    def test_zu_grosse_datei_im_hinweis(self):
        with self.con:
            self.con.execute("UPDATE rezept_alle SET name=? WHERE zauber=?", ("Wolfshead Helm", GNOM))
        (self.ordner / "FojjiCore.lua").write_text("FojjiCoreDB = {}\n" + "-- x\n" * 10, encoding="utf8")
        with mock.patch.object(bl, "SPEZ_GROESSE_MAX", 20):
            erg = self.rechne(1, 30)
        self.assertTrue(any("ist nicht gelesen (FojjiCore.lua ist größer als" in x for x in erg["hinweise"]), erg["hinweise"])


class RezeptKaufen(Basis):
    def test_hinweis_mit_preis(self):
        with self.con:
            self.preis(REZEPT_ITEM, 500, 1)
        erg = self.rechne(1, 30)
        self.assertEqual([x["weg"] for x in erg["lernen"]], ["ah"])
        self.assertEqual(erg["lernen"][0]["quelle"], "angebot")
        h = [x for x in erg["hinweise"] if x.startswith("Rezept muss gekauft oder gefunden werden")]
        self.assertEqual(h, ["Rezept muss gekauft oder gefunden werden: Beute (AH %s)." % bl.geld_text(500)])

    def test_geschaetzt_und_haendler_im_text(self):
        x = dict(name="Beute", kosten=12345)
        self.assertEqual(bl.rezept_kauf_text(dict(x, quelle="preisdatei")), "Beute (AH-Preis aus der Preisdatei %s)" % bl.geld_text(12345))
        self.assertEqual(bl.rezept_kauf_text(dict(x, quelle="geschaetzt")), "Beute (AH-Preis geschätzt %s)" % bl.geld_text(12345))
        self.assertEqual(bl.rezept_kauf_text(dict(x, quelle="kein_angebot")),
                         "Beute (AH-Preis geschätzt %s, gerade kein Angebot)" % bl.geld_text(12345))
        self.assertEqual(bl.rezept_kauf_text(dict(x, quelle="haendler")), "Beute (beim Händler %s)" % bl.geld_text(12345))
        self.assertEqual(bl.rezept_kauf_text(dict(x, quelle="angebot")), "Beute (AH %s)" % bl.geld_text(12345))

    def test_herkunft_ohne_eigene_pruefung(self):
        class Markt:
            def __init__(self, m):
                self.m = m

            def zeile(self, item):
                return self.m
        faelle = ((dict(min=500, n=3, HE=None, guete={"min": "gemessen"}), "preisdatei"),
                  (dict(min=500, n=0, HE=None, guete={"min": "gemessen"}), "kein_angebot"),
                  (dict(min=500, n=None, HE=None, guete={"min": "geschaetzt"}), "geschaetzt"),
                  (dict(min=500, n=3, HE=400, guete={"min": "gemessen"}), "haendler"))
        with mock.patch.object(bl.lager, "neuester_scan", return_value=None):
            for m, q in faelle:
                with self.subTest(q=q):
                    self.assertEqual(bl.Preise(None, Markt(m), T).quelle("i:1"), q)

    def test_gebundenes_rezept_nie_im_ah(self):
        with self.con:
            self.preis(REZEPT_ITEM, 500, 1)
        echt = self.markt.zeile

        def zeile(item):
            m = dict(echt(item))
            if item == REZEPT_ITEM:
                m["bop"] = True
            return m
        with mock.patch.object(self.markt, "zeile", side_effect=zeile):
            erg = self.rechne(1, 30)
        self.assertEqual({s["rezept"]["name"] for s in erg["schritte"]}, {"Billig"})
        self.assertEqual(erg["lernen"], [])
        self.assertEqual([a["name"] for a in erg["alternativen"]], ["Beute"])
        self.assertFalse(any(x.startswith("Rezept muss gekauft") for x in erg["hinweise"]))

    def test_bekanntes_rezept_ohne_hinweis(self):
        erg = self.rechne(1, 30)
        self.assertEqual([s["rezept"]["zauber"] for s in erg["schritte"]], [BILLIG])
        self.assertFalse(any(x.startswith("Rezept muss gekauft") for x in erg["hinweise"]))


# Im Spiel: drei Raenge (oder die Warnung zur Stufe) und volle Zeilen 2 und 3 - der Hinweis auf die Rangkosten steht knapp im Fuss
SZENE = r"""
do
  local b = BV()
  local w = b.p[1].w[1]
  b.p = { { c = "Tom Eiche-Forever", b = "leatherworking", r = 60, m = 75, cl = 40, w = { w } } }
  b.pn = 1
  NeuesPaket(b); Klick(e.berufKnopf)
  BvAus("bvdrei.")
  b = BV()
  b.p = { { c = "Tom Eiche-Forever", b = "leatherworking", r = 60, m = 75, cl = 8, w = { w } } }
  b.pn = 1
  NeuesPaket(b); Klick(e.bv.zurueck); Klick(e.berufKnopf)
  BvAus("bvwarn.")
  b = BV()
  b.p = { { c = "Tom Eiche-Forever", b = "leatherworking", r = 60, m = 75, cl = 30, w = { w } } }
  b.pn = 1
  NeuesPaket(b); Klick(e.bv.zurueck); Klick(e.berufKnopf)
  BvAus("bvwarn35.")
end
"""


def lauf(locale="enUS"):
    teil = HARNESS[:HARNESS.index('RH.GrobZeige()\nAlle("")')]
    spiel = SPIEL[:SPIEL.index('Klick(e.berufKnopf)\nBvAus("bv.")')]
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "bv6.lua"
        skript.write_text((teil + spiel + SZENE).replace("-- GELDREGEL", GELD_LUA), encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale, ""], capture_output=True, text=True, timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return buchstaben(dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z))


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class SpielRangkosten(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = lauf()
        cls.de = lauf("deDE")

    def test_hinweis_immer_sichtbar_ohne_ueberlappung(self):
        for name, a in (("en", self.en), ("de", self.de)):
            for v in ("bvdrei.", "bvwarn.", "bvwarn35."):
                with self.subTest(name=name, ansicht=v):
                    self.assertEqual(a[v + "zubreit"], "")
                    self.assertEqual(a[v + "listen_uebersicht.innen"], "")
                    alles = " ".join(ohne_farbe(a[v + k]) for k in ("zeile1", "zeile2", "zeile3", "fuss"))
                    self.assertTrue("Rangkosten" in alles or "rank costs" in alles, alles)
        self.assertEqual(ohne_farbe(self.de["bvdrei.fuss"]),
                         "Ränge (vermutet): Geselle 75 (Lv 10), Experte 150 (Lv 20), Fachmann 225 (Lv 35)  ·  ohne Rangkosten")
        self.assertEqual(ohne_farbe(self.en["bvdrei.fuss"]),
                         "Ranks (assumed): Journeyman 75 (lv 10), Expert 150 (lv 20), Artisan 225 (lv 35)  ·  excl. rank costs")
        self.assertEqual(ohne_farbe(self.de["bvwarn.fuss"]),
                         "Achtung: Level 8 reicht nicht (Geselle ab 75 braucht vermutlich Level 10)  ·  ohne Rangkosten")
        self.assertEqual(ohne_farbe(self.en["bvwarn35.fuss"]),
                         "Warning: level 30 is too low (Artisan at 225 probably needs level 35)  ·  excl. rank costs")
        self.assertNotIn("…", ohne_farbe(self.de["bvdrei.fuss"]))


if __name__ == "__main__":
    unittest.main()
