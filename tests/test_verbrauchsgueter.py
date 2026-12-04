"""Gemeinsamer Verbrauchsgueter-Katalog (Consumable-Advisor-Plan, CA1)."""

import tomllib
import unittest

from handel import konfig as konfigm
from handel.auswertung import verbrauchsgueter, versorgung, vorlagen
from tests import hilfe


class EchterKatalog(unittest.TestCase):
    """Die mitgelieferte verbrauchsgueter.toml ist fehlerfrei und haelt die Regeln aus der Pruefung ein."""

    def setUp(self):
        self.k = konfigm.Konfig(hilfe.konfig().werte, "test", hilfe.HIER.parent / "einstellungen.toml", hilfe.TMP)
        self.kat = verbrauchsgueter.lade(self.k)

    def test_fehlerfrei_und_voll(self):
        self.assertEqual(self.kat["fehler"], [])
        self.assertGreaterEqual(len(self.kat["items"]), 80)

    def test_umbenannte_nummern(self):
        # Forever hat 9206, 13445 und 21546 umbenannt; der Katalog fuehrt die Forever-Namen.
        self.assertEqual(self.kat["nach_id"][9206]["name"], "Elixir of Greater Strength")
        self.assertEqual(self.kat["nach_id"][13445]["name"], "Elixir of Greater Defense")
        self.assertEqual(self.kat["nach_id"][21546]["name"], "Elixir of Holy Power")
        self.assertIsNone(verbrauchsgueter.suche(self.kat, name="Elixir of Greater Firepower"))

    def test_sages_getrennt(self):
        a = verbrauchsgueter.suche(self.kat, name="Elixir of Sages")
        b = verbrauchsgueter.suche(self.kat, name="Elixir of the Sages")
        self.assertNotEqual(a["id"], b["id"])

    def test_natural_flasks_nur_in_zonen(self):
        for iid in (274273, 274274, 274275, 274276):
            e = self.kat["nach_id"][iid]
            self.assertTrue(versorgung.wirkt_hier(e, "Barrow Deeps"))
            self.assertTrue(versorgung.wirkt_hier(e, "hyjal summit"))
            self.assertFalse(versorgung.wirkt_hier(e, "Onyxia's Lair"))
            self.assertFalse(versorgung.wirkt_hier(e, None))
        self.assertTrue(versorgung.wirkt_hier(self.kat["nach_id"][13510], "Onyxia's Lair"))

    def test_jujus_gebunden_und_gefarmt(self):
        for e in self.kat["items"]:
            if e["name"].startswith("Juju"):
                self.assertTrue(e["gebunden"], e["name"])
                self.assertEqual(e["herkunft"], "farmen", e["name"])

    def test_alles_vermutet(self):
        # Bis CA0 im Spiel belegt ist, ist nichts als gemessen eingetragen.
        self.assertTrue(all(e["beleg"] != "gemessen" and not e["geprueft"] for e in self.kat["items"]))


class Pruefung(unittest.TestCase):

    def test_id_pflicht_und_eindeutig(self):
        roh = tomllib.loads('''
[[item]]
name = "Ohne Nummer"
platz = "Flask"
[[item]]
name = "A"
id = 5
platz = "Flask"
[[item]]
name = "B"
id = 5
platz = "Flask"
[[item]]
name = "a"
id = 6
platz = "Flask"
''')
        kat = verbrauchsgueter.pruefe(roh)
        self.assertEqual([e["name"] for e in kat["items"]], ["A"])
        self.assertEqual(len(kat["fehler"]), 3)

    def test_mengen_gehoeren_nicht_hierher(self):
        kat = verbrauchsgueter.pruefe({"item": [dict(name="X", id=1, platz="Flask", verbrauch={"raid": 1})]})
        self.assertEqual(kat["items"], [])
        self.assertIn("Mengen", kat["fehler"][0])

    def test_neue_felder_geprueft(self):
        kat = verbrauchsgueter.pruefe({"item": [dict(name="X", id=1, platz="Flask", schule="eis", waffe="Fuss", nur_klasse=["knight"],
                                                    wirkt_nur_in="Hyjal", stufe=500)]})
        self.assertEqual(len(kat["fehler"]), 5)
        e = kat["items"][0]
        for feld in versorgung.KATALOG_FELDER:
            self.assertNotIn(feld, e)


class Erben(unittest.TestCase):

    def setUp(self):
        self.gemeinsam = verbrauchsgueter.pruefe({"item": [
            dict(name="Flask of the Titans", id=13510, platz="Flask", wirkung={"hp": 1200}, dauer_min=120, nach_tod="bleibt", schule="physisch"),
        ]})

    def test_erbt_fehlende_felder_nach_id(self):
        roh = {"item": [dict(name="Flask of the Titans", id=13510, aus_katalog=True, verbrauch={})]}
        kat = versorgung.pruefe(roh, None, gemeinsam=self.gemeinsam)
        self.assertEqual(kat["fehler"], [])
        e = kat["items"][0]
        self.assertEqual((e["platz"], e["dauer_min"], e["nach_tod"], e["wirkung"], e["schule"]), ("Flask", 120, "bleibt", {"hp": 1200}, "physisch"))

    def test_eigene_felder_gewinnen_und_name_reicht(self):
        roh = {"item": [dict(name="flask of the titans", aus_katalog=True, dauer_min=60)]}
        e = versorgung.pruefe(roh, None, gemeinsam=self.gemeinsam)["items"][0]
        self.assertEqual((e["dauer_min"], e["id"]), (60, 13510))

    def test_unbekannt_meldet(self):
        roh = {"item": [dict(name="Gibt es nicht", aus_katalog=True, platz="Flask")]}
        kat = versorgung.pruefe(roh, None, gemeinsam=self.gemeinsam)
        self.assertEqual(len(kat["items"]), 1)
        self.assertIn("nicht im gemeinsamen Katalog", kat["fehler"][0])

    def test_ohne_aus_katalog_unveraendert(self):
        # Alte Kataloge behalten ihre Fassung: keine neuen Schluessel im Eintrag.
        roh = {"item": [dict(name="Flask of the Titans", platz="Flask")]}
        alt = versorgung.pruefe(roh, None)
        neu = versorgung.pruefe(roh, None, gemeinsam=self.gemeinsam)
        self.assertEqual(vorlagen.fassung(alt), vorlagen.fassung(neu))
        self.assertNotIn("schule", neu["items"][0])

    def test_gemeinsam_nur_bei_bedarf(self):
        self.assertIsNone(versorgung.gemeinsam_fuer(None, {"item": [dict(name="X", platz="Flask")]}))


if __name__ == "__main__":
    unittest.main()
