"""Update-Pruefung (IN7): die eine neue Adresse der Netzschranke (netz.neueste_fassung), handel\\updatepruefung.py (einmal je
Tag, Fehler still, Versionsvergleich), der Hinweis im Kopf der Uebersicht, der Schalter [schalter] update_pruefung und die
Adresse in der Begruessung im Spiel.

Kein Test oeffnet eine Verbindung: netz.TRANSPORT ist durch eine Attrappe ersetzt; wo der echte _transport geprueft wird, lehnt
er die Adresse vor jedem Verbindungsaufbau ab (und http.client ist dabei gesperrt).
"""

import copy
import re
import unittest
from pathlib import Path
from unittest import mock

from handel import aenderungen, konfig as konfigm, netz, updatepruefung
from handel.fenster import einrichtungseiten, karten
from tests import hilfe

PROJEKT = Path(__file__).resolve().parent.parent
T = 1796400000
TAG = "https://github.com/r0bstercode/GROB/releases/tag/v"


class Attrappe:
    """Spielt GitHub: antwort ist (status, kopf, bytes) oder eine Ausnahme."""

    def __init__(self, antwort=None):
        self.anfragen = []
        self.antwort = antwort or (302, {"Location": TAG + "0.38.0"}, b"")

    def __call__(self, url, zeitlimit):
        self.anfragen.append((url, zeitlimit))
        assert url == netz.UPDATE_ADRESSE, url
        if isinstance(self.antwort, Exception):
            raise self.antwort
        return self.antwort


class Basis(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("update")
        self.netz = Attrappe()
        alt = (netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND)
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = self.netz, lambda s: None, 0.0
        self.addCleanup(self._zurueck, alt)
        updatepruefung._versucht[0] = 0

    def _zurueck(self, alt):
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = alt
        updatepruefung._versucht[0] = 0
        hilfe.raeume_auf(self.con, self.ordner)

    def aus(self):
        werte = copy.deepcopy(self.k.werte)
        werte["schalter"]["update_pruefung"] = False
        return konfigm.Konfig(werte, "test-aus", self.k.pfad, self.ordner)

    def protokoll(self):
        return [tuple(z) for z in self.con.execute("SELECT anbieter, ziel, status, fehler FROM netz_abruf ORDER BY id")]

    def setze(self, neueste, zeit=T, fehler=None):
        updatepruefung._merke(self.con, zeit, neueste, fehler)


# ---------------------------------------------------------------------------
# Netzschranke
# ---------------------------------------------------------------------------

class Schranke(Basis):
    def test_schalter_aus_kein_abruf(self):
        with self.assertRaises(netz.NetzSperre):
            netz.neueste_fassung(self.aus(), self.con)
        self.assertIsNone(updatepruefung.pruefe_wenn_faellig(self.con, self.aus(), T))
        self.assertIsNone(updatepruefung.im_takt(self.con, self.aus(), T - 3600, T))
        self.assertFalse(updatepruefung.faellig(self.con, self.aus(), T))
        self.assertEqual(self.netz.anfragen, [])
        self.assertEqual(self.protokoll(), [])

    def test_unabhaengig_von_schalter_2(self):
        self.assertFalse(self.k["schalter"]["oeffentliche_quellen"])
        self.assertTrue(netz.update_an(self.k))
        self.assertFalse(netz.an(self.k))

    def test_nur_die_eine_adresse(self):
        # Die Liste der Marktquelle bleibt, wie sie war; GitHub ist ueber hole()/adresse() nicht erreichbar.
        self.assertEqual(netz.ERLAUBT, {"foreverah": ("forever-ah.com", "/v1/")})
        self.assertEqual(netz.UPDATE_ADRESSE, "https://github.com/r0bstercode/GROB/releases/latest")
        with self.assertRaises(netz.NetzSperre):
            netz.adresse("github", "r0bstercode/GROB/releases/latest")

        def verboten(*a, **kw):
            raise AssertionError("Verbindung aufgebaut")
        with mock.patch.object(netz.http.client, "HTTPSConnection", verboten):
            for url in ("https://github.com/r0bstercode/GROB/releases/latest/download/GROB-Setup.exe",
                        "https://github.com/r0bstercode/GROB/releases/latest?x=1",
                        "https://github.com/r0bstercode/GROB/releases/tag/v0.38.0",
                        "https://github.com/andere/GROB/releases/latest",
                        "http://github.com/r0bstercode/GROB/releases/latest",
                        "https://api.github.com/repos/r0bstercode/GROB/releases/latest",
                        "https://github.com.boese.example/r0bstercode/GROB/releases/latest"):
                with self.assertRaises(netz.NetzSperre, msg=url):
                    netz._transport(url, 5)

    def test_302_mit_gueltiger_fassung(self):
        self.assertEqual(netz.neueste_fassung(self.k, self.con), "0.38.0")
        self.assertEqual(self.netz.anfragen, [(netz.UPDATE_ADRESSE, netz.UPDATE_ZEITLIMIT)])     # genau eine Anfrage, keiner Umleitung gefolgt
        self.assertEqual(self.protokoll(), [("github", netz.UPDATE_ADRESSE, 302, None)])
        self.netz.antwort = (302, {"location": TAG + "0.34.10"}, b"")                          # Kopfname klein
        self.assertEqual(netz.neueste_fassung(self.k, self.con), "0.34.10")

    def test_302_mit_ungueltigem_ziel(self):
        for ort in (TAG + "0.38.0-beta", TAG, TAG + "1", TAG + "0.38.0/../../x", TAG + "0.38.0?x=1", TAG + "v0.38.0",
                    "https://github.com/andere/GROB/releases/tag/v9.9.9", "https://boese.example/r0bstercode/GROB/releases/tag/v9.9.9",
                    "http://github.com/r0bstercode/GROB/releases/tag/v9.9.9", "/r0bstercode/GROB/releases/tag/v9.9.9",
                    "https://github.com/r0bstercode/GROB/releases/download/v9.9.9/GROB-Setup.exe", "", None):
            self.netz.antwort = (302, {} if ort is None else {"Location": ort}, b"")
            with self.assertRaises(netz.NetzFehler, msg=ort):
                netz.neueste_fassung(self.k, self.con)
        self.assertEqual(len(self.netz.anfragen), 13)                    # je eine Anfrage, nie dem Ziel nachgegangen
        self.assertTrue(all(z[3] and "Umleitungsziel" in z[3] for z in self.protokoll()))

    def test_noch_kein_release(self):
        for antwort in ((404, {}, b"Not Found"), (302, {"Location": "https://github.com/r0bstercode/GROB/releases"}, b"")):
            self.netz.antwort = antwort
            self.assertIsNone(netz.neueste_fassung(self.k, self.con))
        self.assertEqual([(z[2], z[3]) for z in self.protokoll()], [(404, None), (302, None)])

    def test_unerwartete_antworten(self):
        for antwort in ((200, {}, b"{}"), (500, {}, b""), (403, {}, b""), TimeoutError("Zeitlimit"), OSError("getaddrinfo failed")):
            self.netz.antwort = antwort
            with self.assertRaises(netz.NetzFehler, msg=antwort):
                netz.neueste_fassung(self.k, self.con)
        self.assertEqual([z[2] for z in self.protokoll()], [200, 500, 403, None, None])
        self.assertTrue(all(z[3] for z in self.protokoll()))

    def test_kein_anderes_modul_mit_netzbibliothek(self):
        quelle = (PROJEKT / "handel" / "updatepruefung.py").read_text(encoding="utf8")
        self.assertNotRegex(quelle, r"urllib|http\.client|socket|webbrowser|subprocess|os\.startfile")


# ---------------------------------------------------------------------------
# Einmal je Tag, Fehler still
# ---------------------------------------------------------------------------

class Pruefung(Basis):
    def test_nur_einmal_je_tag(self):
        z = updatepruefung.pruefe_wenn_faellig(self.con, self.k, T)
        self.assertEqual((z["zeit"], z["neueste"], z["fehler"]), (T, "0.38.0", None))
        self.assertIsNone(updatepruefung.pruefe_wenn_faellig(self.con, self.k, T + 3600))
        self.assertIsNone(updatepruefung.pruefe_wenn_faellig(self.con, self.k, T + updatepruefung.ABSTAND - 1))
        self.assertEqual(len(self.netz.anfragen), 1)
        updatepruefung._versucht[0] = 0                                  # neuer Prozess: die Datenbank allein haelt den Abstand
        self.assertIsNone(updatepruefung.pruefe_wenn_faellig(self.con, self.k, T + 7200))
        self.assertEqual(len(self.netz.anfragen), 1)
        self.netz.antwort = (302, {"Location": TAG + "0.39.0"}, b"")
        z = updatepruefung.pruefe_wenn_faellig(self.con, self.k, T + updatepruefung.ABSTAND)
        self.assertEqual((z["zeit"], z["neueste"]), (T + updatepruefung.ABSTAND, "0.39.0"))
        self.assertEqual(len(self.netz.anfragen), 2)

    def test_fehler_still_und_morgen_wieder(self):
        self.setze("0.38.0", T - updatepruefung.ABSTAND)
        self.netz.antwort = OSError("kein Netz")
        z = updatepruefung.pruefe_wenn_faellig(self.con, self.k, T)            # keine Ausnahme
        self.assertEqual(z["neueste"], "0.38.0")                              # der letzte Stand bleibt
        self.assertIn("kein Netz", z["fehler"])
        self.assertIsNone(updatepruefung.pruefe_wenn_faellig(self.con, self.k, T + 60))
        self.assertEqual(len(self.netz.anfragen), 1)
        self.netz.antwort = (302, {"Location": "https://boese.example/x"}, b"")
        z = updatepruefung.pruefe_wenn_faellig(self.con, self.k, T + updatepruefung.ABSTAND)
        self.assertEqual(z["neueste"], "0.38.0")
        self.assertIn("Umleitungsziel", z["fehler"])
        self.netz.antwort = (404, {}, b"")
        z = updatepruefung.pruefe_wenn_faellig(self.con, self.k, T + 2 * updatepruefung.ABSTAND)
        self.assertEqual((z["neueste"], z["fehler"]), (None, None))           # Release zurueckgezogen: kein Hinweis mehr

    def test_kaputter_zustand_gilt_als_nie_geprueft(self):
        from handel.daten import db as dbm
        for roh in ("kein json", '{"zeit": "gestern"}', "[1]", '{"zeit": 5, "neueste": "x"}'):
            with self.con:
                dbm.meta_setze(self.con, updatepruefung.META, roh)
            z = updatepruefung.zustand(self.con)
            self.assertTrue(z is None or z["neueste"] is None, roh)
        self.assertTrue(updatepruefung.faellig(self.con, self.k, T))
        self.setze("0.38.0", T + 3600)                                       # Uhr zurueckgestellt: wieder faellig
        self.assertTrue(updatepruefung.faellig(self.con, self.k, T))

    def test_im_takt_erst_nach_dem_start_und_im_eigenen_faden(self):
        self.assertIsNone(updatepruefung.im_takt(self.con, self.k, T, T + updatepruefung.FRUEHESTENS_NACH - 1))
        self.assertEqual(self.netz.anfragen, [])
        f = updatepruefung.im_takt(self.con, self.k, T - updatepruefung.FRUEHESTENS_NACH, T)
        self.assertIsNotNone(f)
        f.join(20)
        self.assertEqual(len(self.netz.anfragen), 1)
        self.assertEqual(updatepruefung.zustand(self.con)["neueste"], "0.38.0")
        z = updatepruefung.zustand(self.con)["zeit"]                 # der Faden merkt sich die echte Uhrzeit, nicht T
        self.assertIsNone(updatepruefung.im_takt(self.con, self.k, z - 3600, z + 60))     # heute schon

    def test_dienst_ruft_im_takt(self):
        quelle = (PROJEKT / "handel" / "dienst.py").read_text(encoding="utf8")
        self.assertIn("updatepruefung.im_takt(self.con, self.konfig, self.gestartet)", quelle)


# ---------------------------------------------------------------------------
# Versionsvergleich und eigene Fassung
# ---------------------------------------------------------------------------

class Fassung(unittest.TestCase):
    def test_vergleich_als_zahlen(self):
        self.assertTrue(updatepruefung.ist_neuer("0.34.10", "0.34.9"))
        self.assertFalse(updatepruefung.ist_neuer("0.34.9", "0.34.10"))
        self.assertTrue(updatepruefung.ist_neuer("0.38.0", "0.34.0"))
        self.assertTrue(updatepruefung.ist_neuer("1.0.0", "0.99.99"))
        self.assertFalse(updatepruefung.ist_neuer("0.35", "0.38.0"))
        self.assertFalse(updatepruefung.ist_neuer("0.34.0", "0.34.0"))
        for unsinn in (None, "", "v0.38.0", "0.38.0-beta", "abc", "1", 35):
            self.assertFalse(updatepruefung.ist_neuer(unsinn, "0.1.0"), unsinn)
            self.assertFalse(updatepruefung.ist_neuer("9.9.9", unsinn), unsinn)
        self.assertEqual(updatepruefung.als_tupel("0.34.10"), (0, 34, 10, 0))

    def test_eigene_fassung_aus_den_aenderungen(self):
        oben = next(x[0] for x in aenderungen.AENDERUNGEN if x[0])
        self.assertEqual(updatepruefung.eigene_fassung(), oben)
        self.assertIsNotNone(updatepruefung.als_tupel(oben))


# ---------------------------------------------------------------------------
# Hinweis auf der Seite
# ---------------------------------------------------------------------------

class Hinweis(Basis):
    def kopf(self, k=None):
        return karten._block_kopf(self.con, k or self.k, T)

    def test_nur_bei_neuerer_fassung(self):
        eigene = updatepruefung.eigene_fassung()
        self.assertNotIn("Neue Fassung", self.kopf())                                  # noch nie geprueft
        for gleich_oder_aelter in (eigene, "0.0.1"):
            self.setze(gleich_oder_aelter)
            self.assertIsNone(updatepruefung.hinweis(self.con, self.k))
            self.assertNotIn("Neue Fassung", self.kopf())
        self.setze(None)                                                               # noch kein Release
        self.assertNotIn("Neue Fassung", self.kopf())
        neu = "%d.%d.%d" % tuple(x + (1 if i == 1 else 0) for i, x in enumerate(updatepruefung.als_tupel(eigene)[:3]))
        self.setze(neu)
        kopf = self.kopf()
        self.assertIn("Neue Fassung %s ist da – <a href='%s' target='_blank' rel='noopener noreferrer'" % (neu, updatepruefung.DOWNLOAD), kopf)
        self.assertIn(">Herunterladen</a>", kopf)
        self.assertIn("Setup starten, deine Daten bleiben erhalten.", kopf)
        self.assertIn("<a href='/aenderungen'>Programm", kopf)                         # die Versionen bleiben
        self.assertNotIn("Neue Fassung", self.kopf(self.aus()))                        # Schalter aus: kein Hinweis

    def test_fester_download_link(self):
        self.assertEqual(updatepruefung.DOWNLOAD, "https://github.com/r0bstercode/GROB/releases/latest/download/GROB-Setup.exe")
        # geladen wird nur ueber den Link im Browser: die Netzschranke kennt die Datei nicht
        with self.assertRaises(netz.NetzSperre):
            netz._transport(updatepruefung.DOWNLOAD, 5)

    def test_einrichtungsseite_zeigt_den_schalter(self):
        self.assertIn("update_pruefung = false", einrichtungseiten._update_schalter(self.k))
        self.assertIn("Aus:", einrichtungseiten._update_schalter(self.aus()))


# ---------------------------------------------------------------------------
# Einstellung
# ---------------------------------------------------------------------------

class Einstellung(unittest.TestCase):
    def test_standard_an_und_abschaltbar(self):
        grund = hilfe.grund_text()
        self.assertIs(konfigm.aus_text(grund)["schalter"]["update_pruefung"], True)
        self.assertIs(konfigm.aus_text(grund + "[schalter]\nupdate_pruefung = false\n")["schalter"]["update_pruefung"], False)
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text(grund + "[schalter]\nupdate_pruefung = 'ja'\n")

    def test_vorlage(self):
        text = (PROJEKT / "einstellungen.beispiel.toml").read_text(encoding="utf8")
        self.assertRegex(text, r"(?m)^update_pruefung = true$")
        self.assertIs(konfigm.aus_text(hilfe.beispiel_text())["schalter"]["update_pruefung"], True)


class Spiel(unittest.TestCase):
    def test_adresse_in_der_begruessung(self):
        lua = (PROJEKT / "addon" / "RobsHandel" / "GrobBegruessung.lua").read_text(encoding="utf8")
        self.assertRegex(lua, r'(?m)^local PROGRAMM_ADRESSE = "github\.com/r0bstercode/GROB/releases/latest"$')
        self.assertNotIn("Discord", lua)
        self.assertNotIn("<noch offen>", lua)
        self.assertEqual(re.findall(r"github\.com/[^\"\s]*", lua), ["github.com/r0bstercode/GROB/releases/latest"])


if __name__ == "__main__":
    unittest.main()
