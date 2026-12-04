"""Welche Vorlage den Vorrat bestimmt (vorlagen.wahl, Welle 4): [versorgung] vorlage, sonst das aelteste Profil auf einer gepruefen
Vorlage, sonst die Klasse des Hauptcharakters; passt nichts, kein Vorrat mit einem Satz fuer die Seiten. Eine ungepruefte Vorlage
schlaegt auf dem Einkaufszettel nichts zum Kaufen vor."""

import unittest

from handel import konfig as konfigm
from handel.auswertung import lager, versorgung, vorlagen, vorratskauf
from tests import hilfe
from tests import test_vorratskauf as tk

T = 1795930000


class Wahl(unittest.TestCase):
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("versorgung_vorlage")
        self.addCleanup(hilfe.raeume_auf, self.con, self.ordner)
        # Eigener Einstellungsordner ohne vorlagen.toml: es gilt die mitgelieferte; versorgung.toml liegt daneben.
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner).mit("versorgung", "vorlage", "")
        (self.ordner / "versorgung.toml").write_text(tk.KATALOG, encoding="utf8")

    def charakter(self, schluessel, klasse, hand=None):
        with self.con:
            self.con.execute("INSERT INTO charakter (schluessel, name, realm, klasse, hand_klasse, quelle, bekannt_seit) VALUES (?,?,?,?,?,'eigen',?)",
                             (schluessel, schluessel.split("-")[0], schluessel.split("-")[1], klasse, hand, T))

    def test_einstellung_nach_kennung_oder_name(self):
        for text in ("krieger-tank", "Krieger Tank", " KRIEGER-TANK "):
            w = vorlagen.wahl(self.k.mit("versorgung", "vorlage", text), self.con)
            self.assertEqual((w["art"], w["vorlage"]["kennung"]), ("einstellung", "krieger-tank"), text)
        # Die Einstellung gilt auch ohne Datenbank (listen.migriere, Seite Listen)
        self.assertEqual(vorlagen.standard(self.k.mit("versorgung", "vorlage", "magier-raid"))["kennung"], "magier-raid")
        self.assertIsNone(vorlagen.standard(self.k))

    def test_unbekannte_einstellung_ist_ein_fehler_ohne_vorrat(self):
        k = self.k.mit("versorgung", "vorlage", "gibt-es-nicht")
        self.charakter("Bert-R", "WARRIOR")                  # die Klasse zaehlt nicht, wenn die Einstellung gesetzt ist
        s = versorgung.stand(self.con, k, T)
        self.assertEqual(s["items"], [])
        self.assertIsNone(s["vorlage"])
        self.assertTrue(any("gibt-es-nicht" in f and "gibt es in vorlagen.toml nicht" in f for f in s["fehler"]), s["fehler"])
        self.assertEqual(lager.raid_bedarf(self.con, k), {})

    def test_ohne_charakter_kein_vorrat(self):
        self.assertIsNone(vorlagen.wahl(self.k, self.con)["vorlage"])
        s = versorgung.stand(self.con, self.k, T)
        self.assertEqual((s["items"], s["fehler"], s["vorlage"], s["profil"]), ([], [], None, None))
        self.assertEqual(s["ohne_vorlage"], versorgung.OHNE_VORLAGE)
        self.assertIn("Seite Listen", s["ohne_vorlage"])
        z = vorratskauf.zettel(self.con, self.k, T, s)
        self.assertEqual((z["posten"], z["warten"], z["ungeprueft"]), ([], [], []))
        self.assertEqual(lager.raid_bedarf(self.con, self.k), {})
        # versorgung.toml liegt daneben, wirkt aber nicht mehr von selbst
        self.assertEqual(versorgung.lade(self.k)["items"], [])

    def test_klasse_des_hauptcharakters(self):
        self.charakter("Anna-R", "MAGE")
        self.charakter("Bert-R", "WARRIOR")
        self.charakter("Cora-R", "DEATHKNIGHT")
        # [investition] charakter waehlt den Hauptcharakter (Name oder Name-Realm, ohne Gross-/Kleinschreibung)
        for name, erwartet in (("anna", "magier-raid"), ("Bert-R", "krieger-tank"), ("Cora", None)):
            k = self.k.mit("investition", "charakter", name)
            w = vorlagen.wahl(k, self.con)
            self.assertEqual((w["vorlage"] or {}).get("kennung"), erwartet, name)
            self.assertEqual(w["art"], "klasse" if erwartet else None, name)
        # Von Hand gesetzte Klasse geht vor
        with self.con:
            self.con.execute("UPDATE charakter SET hand_klasse='WARRIOR' WHERE schluessel='Anna-R'")
        self.assertEqual(vorlagen.standard(self.k.mit("investition", "charakter", "Anna"), self.con)["kennung"], "krieger-tank")
        # Unter mehreren Vorlagen einer Klasse die erste gepruefte, sonst die erste in der Datei
        self.assertEqual(vorlagen.zur_klasse(self.k, "WARRIOR")["kennung"], "krieger-tank")
        self.assertEqual(vorlagen.zur_klasse(self.k, "mage")["kennung"], "magier-raid")
        self.assertIsNone(vorlagen.zur_klasse(self.k, None))

    def test_ohne_einstellung_der_charakter_mit_dem_meisten_bestand(self):
        self.charakter("Anna-R", "MAGE")
        self.charakter("Bert-R", "WARRIOR")
        k = self.k.mit("investition", "charakter", "")
        self.assertEqual(vorlagen.hauptcharakter(self.con, k)["schluessel"], "Anna-R")      # ohne Bestand: der erste
        tk_ = hilfe.konfig(self.ordner)
        from handel.sammler import syndicator
        syndicator.verarbeite(self.con, tk_, hilfe.gelesen(hilfe.SYND_1.read_bytes(), T), jetzt=T, pfad="s")
        c = vorlagen.hauptcharakter(self.con, k)
        self.assertEqual((c["name"], c["klasse"], c["festgelegt"]), ("Tom Eiche", "WARRIOR", False))
        s = versorgung.stand(self.con, k, T + 60)
        self.assertEqual(s["vorlage"]["kennung"], "krieger-tank")
        self.assertEqual(len(s["items"]), 6)
        self.assertIsNone(s["ohne_vorlage"])

    def test_profil_in_der_datenbank_geht_der_klasse_vor(self):
        self.charakter("Anna-R", "MAGE")
        k = self.k.mit("investition", "charakter", "Anna")
        # Ein Profil auf einer ungepruefen Vorlage bestimmt den Vorrat nicht (es bleibt eine Liste mit "pruefen")
        vorlagen.lege_profil_an(self.con, k, "magier-raid", T, besitzer="Anna-R")
        self.assertEqual(vorlagen.wahl(k, self.con)["art"], "klasse")
        self.assertIsNone(vorlagen.standard_profil(self.con, k))           # Vorrat direkt aus der Klassenvorlage, das Profil bleibt Liste
        pid = vorlagen.lege_profil_an(self.con, k, "krieger-tank", T + 1)
        w = vorlagen.wahl(k, self.con)
        self.assertEqual((w["art"], w["vorlage"]["kennung"], w["profil"]["id"]), ("profil", "krieger-tank", pid))
        self.assertEqual(vorlagen.standard_profil(self.con, k)["id"], pid)
        self.assertEqual(versorgung.stand(self.con, k, T + 60)["profil"]["id"], pid)
        # Die Einstellung geht der Datenbank vor: Profil auf der eingestellten Vorlage
        k2 = k.mit("versorgung", "vorlage", "magier-raid")
        self.assertEqual(vorlagen.standard_profil(self.con, k2)["vorlage"], "magier-raid")


class Ungeprueft(unittest.TestCase):
    """Eine ungepruefte Vorlage: dieselben Posten stehen unter ungeprueft statt unter posten. Aufbau wie test_vorratskauf.Zettel."""

    setUp = tk.Zettel.setUp
    tearDown = tk.Zettel.tearDown
    zettel = tk.Zettel.zettel

    def vorlagen_datei(self, geprueft):
        (self.ordner / "vorlagen.toml").write_text(
            '[[vorlage]]\nkennung = "probe"\nname = "Probe"\nklasse = "WARRIOR"\ngeprueft = %s\nkatalog = "versorgung.toml"\n' % ("true" if geprueft else "false"),
            encoding="utf8")

    def test_ungepruefte_vorlage_schlaegt_nichts_zum_kaufen_vor(self):
        self.vorlagen_datei(True)
        gut = self.zettel()
        self.assertTrue(gut["posten"])
        self.assertEqual(gut["ungeprueft"], [])
        self.vorlagen_datei(False)
        z = self.zettel()
        self.assertEqual(z["posten"], [])
        self.assertEqual([p["name"] for p in z["ungeprueft"]], [p["name"] for p in gut["posten"]])
        self.assertTrue(any("nicht geprüft" in f and "Probe" in f for f in z["fehler"]), z["fehler"])
        self.assertEqual(z["summe"]["posten"], 0)


if __name__ == "__main__":
    unittest.main()
