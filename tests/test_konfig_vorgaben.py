"""Vorgaben ohne persoenliche Werte (Welle 4, 01.12.2026): konfig.STANDARD traegt keinen Markt, kein Haus, keine Frist und keinen
Beruf eines bestimmten Spielers. Fehlt der eigene Markt, sagt die Pruefung das in einem Satz mit dem Weg zu "einrichten"; das Haus
beim Anbieter ist nur mit Schalter 2 Pflicht. Die neuen Schluessel [herstellung] berufe, [quellen] anker_items und [versorgung]
vorlage stehen in STANDARD, in der Vorlage und in dem, was "einrichten" schreibt. Kein Test liest Robs einstellungen.toml."""

import unittest

from handel import einrichtung
from handel import konfig as konfigm

from tests import hilfe
from tests.test_einrichtung import ROBSHANDEL_TEXT, Ohne, baue_spiel, _schreibe

PFADE = "[pfade]\nwow = 'C:/x'\naccount = 'A'\n"
MARKT = "[markt]\nrealm = 'PvP-Horde'\nregion = 'Forever-EU'\ntsm_realm = 'PvP'\n"


class StandardTest(unittest.TestCase):
    def test_keine_persoenlichen_werte(self):
        s = konfigm.STANDARD
        self.assertEqual({n: s["markt"][n] for n in ("realm", "region", "tsm_realm")}, {"realm": "", "region": "", "tsm_realm": ""})
        self.assertEqual((s["quellen"]["region"], s["quellen"]["haus"]), ("", 0))
        self.assertEqual((s["versorgung"]["frist"], s["investition"]["charakter"]), ("", ""))
        self.assertEqual((s["herstellung"]["berufe"], s["quellen"]["anker_items"], s["versorgung"]["vorlage"]), ([], [], ""))
        text = repr(s)
        for wort in ("PvP", "Forever", "113", "2026-12-07", "Blacksmithing", "Liefer", "Rob", "i:12359", "i:13455"):
            self.assertNotIn(wort, text, wort)

    def test_allgemeine_schwellen_bleiben(self):
        self.assertEqual(konfigm.STANDARD["sammler"]["anker_items"], ["i:14047", "i:12360"])      # Runecloth, Arcanite Bar: bei Forever ueberall
        self.assertEqual(konfigm.STANDARD["quellen"]["ruleset"], 2)


class PflichtTest(unittest.TestCase):
    def test_ohne_markt_ein_klarer_satz(self):
        for text, fehlt in ((PFADE, "realm, region, tsm_realm"), (PFADE + "[markt]\nrealm = 'PvP-Horde'\nregion = 'Forever-EU'\ntsm_realm = ' '\n", "tsm_realm")):
            with self.subTest(fehlt=fehlt), self.assertRaises(konfigm.KonfigFehler) as f:
                konfigm.aus_text(text)
            self.assertIn("[markt] %s" % fehlt, str(f.exception))
            self.assertIn("python -m handel einrichten", str(f.exception))

    def test_haus_nur_mit_schalter_2(self):
        k = konfigm.aus_text(PFADE + MARKT)                                     # ohne Schalter 2 braucht es kein Haus
        self.assertEqual((k["quellen"]["region"], k["quellen"]["haus"]), ("", 0))
        an = "[schalter]\noeffentliche_quellen = true\n"
        for quellen, fehlt in (("", "region, haus"), ("[quellen]\nregion = 'eu'\n", "haus"), ("[quellen]\nhaus = 113\n", "region")):
            with self.subTest(quellen=quellen), self.assertRaises(konfigm.KonfigFehler) as f:
                konfigm.aus_text(PFADE + MARKT + an + quellen)
            self.assertIn("[quellen] %s" % fehlt, str(f.exception))
            self.assertIn("python -m handel einrichten", str(f.exception))
        k = konfigm.aus_text(PFADE + MARKT + an + "[quellen]\nregion = 'eu'\nhaus = 113\n")
        self.assertEqual((k["quellen"]["region"], k["quellen"]["ruleset"], k["quellen"]["haus"]), ("eu", 2, 113))
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text(PFADE + MARKT + "[quellen]\nregion = 'e u'\n")

    def test_neue_schluessel(self):
        k = konfigm.aus_text(PFADE + MARKT + "[herstellung]\nberufe = ['Blacksmithing']\n[quellen]\nanker_items = ['i:12359', 'i:13455']\n"
                             "[versorgung]\nvorlage = 'krieger-tank'\n")
        self.assertEqual((k["herstellung"]["berufe"], k["quellen"]["anker_items"], k["versorgung"]["vorlage"]),
                         (["Blacksmithing"], ["i:12359", "i:13455"], "krieger-tank"))
        k = konfigm.aus_text(PFADE + MARKT)                                     # fehlt der Abschnitt [herstellung], gilt die Vorgabe
        self.assertEqual(k["herstellung"], {"berufe": []})
        for falsch, teil in (("[herstellung]\nberufe = 'Blacksmithing'\n", "[herstellung] berufe"), ("[herstellung]\nberufe = ['']\n", "[herstellung] berufe"),
                             ("[herstellung]\nberufe = 1\n", "[herstellung] berufe"), ("[quellen]\nanker_items = [12359]\n", "[quellen] anker_items"),
                             ("[versorgung]\nvorlage = 5\n", "[versorgung] vorlage")):
            with self.subTest(falsch=falsch):
                with self.assertRaises(konfigm.KonfigFehler) as f:
                    konfigm.aus_text(PFADE + MARKT + falsch)
                self.assertIn(teil, str(f.exception))


class VorlageUndEinrichtenTest(Ohne):
    def test_beispiel_mit_testwerten_ist_gueltig(self):
        k = konfigm.aus_text(hilfe.beispiel_text())
        self.assertEqual((k["markt"]["realm"], k["quellen"]["haus"], k["versorgung"]["frist"], k["herstellung"]["berufe"]), ("PvP-Horde", 113, "", []))

    def test_einrichten_schreibt_die_neuen_schluessel(self):
        wow = baue_spiel(self.ordner / "D")
        _schreibe(wow / "WTF" / "Account" / "KONTO" / "SavedVariables" / "RobsHandel.lua", ROBSHANDEL_TEXT.replace(
            '["berufe"] = { ["Test Vier"] = {} },',
            '["berufe"] = { ["Test Vier"] = { ["Blacksmithing"] = { ["rezepte"] = { { ["zauber"] = 1 } } }, ["Mining"] = { ["rang"] = 1 } } },'))
        v = einrichtung.vorschlag(self.orte("D"))
        self.assertIn("Blacksmithing", v["herstellung.berufe"]["herkunft"])            # Hinweis auf die gefundenen Berufe mit Rezepten
        self.assertNotIn("Mining", v["herstellung.berufe"]["herkunft"])
        pfad = self.ordner / "einstellungen.toml"
        code, text = self.befehl(["--ja"], pfad)
        self.assertEqual(code, 0, text)
        self.assertIn("Berufe für Herstellung", text)
        inhalt = pfad.read_text(encoding="utf8")
        for zeile in ("berufe = []      # Vorgabe: leer = die Herstellungsberufe deiner Charaktere (gefunden in RobsHandel.lua: Blacksmithing)",
                      "anker_items = []      # Vorgabe: leer = dieselben wie [sammler] anker_items",
                      "vorlage = ''      # Vorgabe: leer = abgeleitet aus der Klasse des Hauptcharakters",
                      "anker_items = ['i:14047', 'i:12360']"):                       # der Anker unter [sammler] bleibt, wie er ist
            self.assertIn(zeile, inhalt)
        k = konfigm.lade(pfad)
        self.assertEqual((k["herstellung"]["berufe"], k["quellen"]["anker_items"], k["versorgung"]["vorlage"], k["versorgung"]["frist"]), ([], [], "", ""))

    def test_vorlage_ohne_zeile_wird_gemeldet(self):
        vorlage = self.ordner / "vorlage.toml"
        vorlage.write_text(einrichtung.VORLAGE.read_text(encoding="utf8").replace("\nvorlage = ''", "\n"), encoding="utf8")
        v = {"%s.%s" % (a, n): {"wert": w, "herkunft": "Test"} for (a, n, _), w in zip(einrichtung.PFLICHT, ("C:/x", "A", "PvP", "PvP-Horde", "Forever-EU", "eu", 2, 113))}
        v["versorgung.vorlage"] = {"wert": "", "herkunft": "Test"}
        with self.assertRaises(konfigm.KonfigFehler) as f:
            einrichtung.baue_text(v, vorlage)
        self.assertIn("[versorgung] vorlage", str(f.exception))

    def test_liste_als_toml(self):
        self.assertEqual(einrichtung._toml_wert(["Blacksmithing", "Alchemy"]), "['Blacksmithing', 'Alchemy']")
        self.assertEqual(einrichtung._toml_wert([]), "[]")


if __name__ == "__main__":
    unittest.main()
