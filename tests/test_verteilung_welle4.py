"""Verteilung, Nachtrag Welle 4 (doku\\Verteilung-Plan-2026-12-01.md, Abschnitt 13): neutrale Texte in versorgung.toml, geaenderte
Erklaertexte ohne "übernehmen", einrichten ohne Hausnummer, der Beruf im Tooltip-Urteil "schmieden" und ungepruefte Vorlagen als
Pruef-Empfehlung."""

import json
import re
import unittest
from pathlib import Path

from handel import addon_export, einrichtung
from handel import konfig as konfigm
from handel.auswertung import empfehlungen, lager, versorgung, vorlagen, vorratskauf
from tests import hilfe
from tests import test_versorgung_vorlage as tvv
from tests import test_vorratskauf as tk

PROJEKT = Path(__file__).resolve().parent.parent
T = 1795930000


class Texte(unittest.TestCase):
    def test_versorgung_toml_spricht_niemanden_mit_namen_an(self):
        text = (PROJEKT / "versorgung.toml").read_text(encoding="utf8")
        self.assertIsNone(re.search(r"\bRobs?\b", text))

    def test_seiten_verlangen_keine_dateibearbeitung(self):
        for name in ("versorgungseiten.py", "vorratseiten.py", "produktionseiten.py"):          # verbrauchseiten und beschaffungseiten: seit D-1 entfernt
            text = (PROJEKT / "handel" / "fenster" / name).read_text(encoding="utf8")
            for satz in ("Die Liste steht in der Datei", "Eintragen tust du ihn selbst in versorgung.toml", "der Verbrauch steht in der Datei",
                         "Der Verbrauch steht in der Datei", "Das Programm ändert die Datei"):
                self.assertNotIn(satz, text, (name, satz))
        self.assertNotIn("toml", versorgung.OHNE_VORLAGE)


class NurErklaertexte(unittest.TestCase):
    """Ein Profil mit festgehaltenem Stand: Aendert sich in der Vorlage nur ein Erklaertext (quelle), gilt der neue Text ohne Hinweis;
    aendert sich eine Menge, bleibt es bei "Vorlage geändert – übernehmen?"."""

    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("welle4_texte")
        self.addCleanup(hilfe.raeume_auf, self.con, self.ordner)
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner).mit("versorgung", "vorlage", "")
        self.katalog = tk.KATALOG
        (self.ordner / "versorgung.toml").write_text(self.katalog, encoding="utf8")
        (self.ordner / "vorlagen.toml").write_text('[[vorlage]]\nkennung = "probe"\nname = "Probe"\ngeprueft = true\nkatalog = "versorgung.toml"\n',
                                                    encoding="utf8")
        self.pid = vorlagen.lege_profil_an(self.con, self.k, "probe", T)

    def test_nur_quelle_geaendert(self):
        kat = json.loads(vorlagen.profil(self.con, self.pid)["vorlage_stand"])
        self.assertTrue(kat["items"])
        name = kat["items"][0]["name"]
        roh = self.katalog.replace('name = "%s"' % name, 'name = "%s"\nquelle = "neuer Erklaertext"' % name, 1)
        self.assertNotEqual(roh, self.katalog)
        (self.ordner / "versorgung.toml").write_text(roh, encoding="utf8")
        kat, hinweis = vorlagen.profil_katalog(self.con, self.k, vorlagen.profil(self.con, self.pid))
        self.assertIsNone(hinweis)
        self.assertEqual(next(i for i in kat["items"] if i["name"] == name)["quelle"], "neuer Erklaertext")

    def test_menge_geaendert(self):
        roh = self.katalog.replace("ziel = 20\n", "ziel = 21\n", 1)
        self.assertNotEqual(roh, self.katalog)
        (self.ordner / "versorgung.toml").write_text(roh, encoding="utf8")
        _, hinweis = vorlagen.profil_katalog(self.con, self.k, vorlagen.profil(self.con, self.pid))
        self.assertEqual(hinweis, vorlagen.HINWEIS_GEAENDERT)


class EinrichtenOhneHausnummer(unittest.TestCase):
    def test_datei_ohne_haus_ist_gueltig(self):
        v = {k: {"wert": w, "herkunft": "Probe"} for k, w in {
            "pfade.wow": "C:\\Spiele\\World of Warcraft\\_forever_", "pfade.account": "KONTO", "markt.tsm_realm": "PvP", "markt.realm": "PvP-Horde",
            "markt.region": "Forever-EU"}.items()}
        v["quellen.region"] = v["quellen.haus"] = {"wert": None, "herkunft": einrichtung.UNBEKANNT}
        v["quellen.ruleset"] = {"wert": 2, "herkunft": einrichtung.VORGABE}
        self.assertEqual(einrichtung.fehlende(v), [])
        self.assertEqual([n for _, n, _ in einrichtung.fehlende(v, auch_schalter2=True)], ["region", "haus"])
        k = konfigm.aus_text(einrichtung.baue_text(v))
        self.assertFalse(k["schalter"]["oeffentliche_quellen"])
        self.assertEqual((k["quellen"]["region"], k["quellen"]["haus"]), ("", 0))

    def test_ohne_pflichtwert_weiter_fehler(self):
        v = {"pfade.wow": {"wert": None, "herkunft": einrichtung.UNBEKANNT}}
        self.assertIn("wow", [n for _, n, _ in einrichtung.fehlende(v)])


class Herstellberuf(unittest.TestCase):
    def test_wort(self):
        self.assertEqual(addon_export.herstell_wort("blacksmithing"), "Schmieden")
        self.assertEqual(addon_export.herstell_wort("Blacksmithing"), "Schmieden")
        self.assertEqual(addon_export.herstell_wort("alchemy"), "Herstellen (Alchemie)")
        self.assertEqual(addon_export.herstell_wort("First Aid"), "Herstellen (Erste Hilfe)")
        self.assertEqual(addon_export.herstell_wort("unbekannt"), "Herstellen")
        self.assertEqual(addon_export.herstell_wort(None), "Herstellen")

    def test_urteil_traegt_den_beruf(self):
        con, k, ordner = hilfe.neue_db("welle4_beruf")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        posten = [dict(item="i:900231", name="Testbarren", aktion="ah", menge=107, gesamt=107, preis=1790, einstell_menge=107, laufzeit=8, regel=7,
                       H=250, N=1900, raid=0, markierung=None, reserviert=0)]
        fall = dict(rezept="Testtrank", beruf="alchemy", vorteil=500, auswahl=True, zutaten=[dict(item_id=900231, habe=20, bedarf=20)])
        echt = addon_export.schmiedefaelle
        try:
            addon_export.schmiedefaelle = lambda con, konfig, jetzt: [fall]
            u = addon_export.urteile(con, k, lager.Markt(con, k), posten, T)
        finally:
            addon_export.schmiedefaelle = echt
        self.assertEqual((u[900231]["u"], u[900231]["b"]), ("schmieden", "Herstellen (Alchemie)"))
        self.assertIn('b = "Herstellen (Alchemie)"', addon_export._lua({900231: u[900231]}))

    def test_tooltip_liest_b_mit_neutralem_ersatz(self):
        lua = (PROJEKT / "addon" / "RobsHandel" / "Tooltip.lua").read_text(encoding="utf8")
        self.assertIn('schmieden = { "Herstellen",', lua)
        self.assertIn('if t.u == "schmieden" and type(t.b) == "string" and t.b ~= "" then', lua)
        self.assertNotIn('"Schmieden"', lua)
        self.assertEqual(addon_export.ADDON_AB, "0.26.0")                     # alte Addons verstehen das Paket weiter (sie zeigen ihr Wort)


class UngepruefteVorlage(unittest.TestCase):
    """Die Posten einer ungeprueften Vorlage erscheinen als Pruef-Empfehlung ohne Topf, nie als Kauf. Aufbau wie test_versorgung_vorlage."""

    setUp = tk.Zettel.setUp
    tearDown = tk.Zettel.tearDown
    vorlagen_datei = tvv.Ungeprueft.vorlagen_datei

    def test_pruef_empfehlung(self):
        self.vorlagen_datei(False)
        s = versorgung.stand(self.con, self.k, tk.JETZT, self.markt)
        z = vorratskauf.zettel(self.con, self.k, tk.JETZT, s)
        self.assertTrue(z["ungeprueft"])
        r = empfehlungen._aus_versorgung(self.con, self.k, tk.JETZT, s, z)
        pruef = [x for x in r if x["aktion"] == "pruefen"]
        self.assertEqual([x["name"] for x in pruef], [p["name"] for p in z["ungeprueft"]])
        self.assertFalse([x for x in r if x["aktion"] == "kaufen"])
        for x in pruef:
            self.assertIsNone(x["topf"])
            self.assertTrue(x["kennung"].endswith("|ungeprueft"))
            self.assertIn("ungeprüft", x["grund"])
        self.vorlagen_datei(True)
        s = versorgung.stand(self.con, self.k, tk.JETZT, self.markt)
        r = empfehlungen._aus_versorgung(self.con, self.k, tk.JETZT, s, vorratskauf.zettel(self.con, self.k, tk.JETZT, s))
        self.assertFalse([x for x in r if x["aktion"] == "pruefen"])


if __name__ == "__main__":
    unittest.main()
