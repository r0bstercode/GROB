"""Sprache der freien Texte in Daten.lua (handel\\sprache.py): englischer Client -> englische Texte, deutscher Client -> deutsche.

Belegt: [spiel] sprache (auto aus der Config.wtf des Clients, de, en, falsche Werte abgelehnt); der Export in Englisch hat in den
freien Textfeldern keine deutschen Woerter, keine Umlaute und kein altes Geldformat ("1,23 g"); der deutsche Export bleibt deutsch;
gleiche Daten und gleiche Sprache geben dieselbe Datei; der Merkzettel eines Rechenlaufs (rechenlauf) trennt die Sprachen;
gespeicherte deutsche Gruende (Datenbank) kommen englisch oder gar nicht; Kalender mit titel_en/kurz_en aus ereignisse.toml.
"""

import json
import re
import unittest
from unittest import mock

from handel import addon_export, geld, konfig as konfigm, rechenlauf, sprache
from handel.auswertung import datenstand, wochenplan
from handel.grobexport import kalender as kal
from tests import hilfe
from tests.test_addon import T, konfig_mit_spiel

# Freie Textfelder, die das Programm formuliert (Namen von Items, Charakteren, Listen und Profilen zaehlen nicht dazu).
TEXTFELDER = {"grund", "w", "wofuer", "warum", "zgrund", "kz", "dg", "satz", "tipp", "titel"}
CODES = (".vorlagePreise.",)        # dort ist w ein Kennwort (keine Daten, teuer ...), das das Addon selbst uebersetzt (PREIS_WORT)
DEUTSCH = re.compile(r"[äöüÄÖÜß]|\b(und|oder|nicht|kein|keine|noch|Stück|kaufen|Preis|Lager|Tagen?|Stunden|Minuten|fehlt|fehlen|Bestand|"
                     r"Mindestbestand|Ziel|über|unter|für|mit|ohne|seit|liegt|bleibt|Zutat|Verkauf|Rezept|Vorrat|Posten|Händler|je|weil|"
                     r"Gold fehlt|zurückgestellt|Rang)\b")
ALTES_GELD = re.compile(r"\d,\d\d ?g\b|\d+ s \d+ c\b|\bKupfer\b|\bSilber\b")


def texte(d, felder=TEXTFELDER):
    """[(pfad, text)] aller Texte in d unter einem der felder."""
    aus = []

    def lauf(x, pfad, feld):
        if isinstance(x, dict):
            for k, v in x.items():
                lauf(v, "%s.%s" % (pfad, k), str(k))
        elif isinstance(x, list):
            for v in x:
                lauf(v, pfad + "[]", feld)
        elif isinstance(x, str) and feld in felder and not pfad.startswith(CODES):
            aus.append((pfad, x))
    lauf(d, "", "")
    return aus


class Grundlagen(unittest.TestCase):
    def test_t_und_mit_sprache(self):
        self.assertEqual(sprache.aktuell(), "de")
        self.assertEqual(sprache.t("Stück", "pcs"), "Stück")
        with sprache.mit_sprache("enUS"):
            self.assertTrue(sprache.englisch())
            self.assertEqual(sprache.t("Stück", "pcs"), "pcs")
            self.assertEqual(sprache.datum("2026-12-09"), "Dec 9")
            with sprache.mit_sprache("de"):
                self.assertEqual(sprache.datum("2026-12-09"), "9.12.")
            self.assertTrue(sprache.englisch())
        self.assertFalse(sprache.englisch())

    def test_geld_in_beiden_sprachen_gleich(self):
        for s in ("de", "en"):
            with sprache.mit_sprache(s):
                self.assertEqual(geld.text(8934800), "893g 48s")
                self.assertEqual(geld.text(1761), "17s 61c")

    def test_uebersetze_gespeicherte_gruende(self):
        g = "Preisverlauf erst 3 von 14 Tagen"
        self.assertEqual(datenstand.grund_text(g), g)                      # deutsch: unveraendert
        with sprache.mit_sprache("en"):
            self.assertEqual(datenstand.grund_text(g), "Price history only 3 of 14 days")
            self.assertEqual(datenstand.grund_text("Preisdatei (TSM) ist 12 Stunden alt"), "Price file (TSM) is 12 hours old")
            self.assertEqual(datenstand.grund_text("Black Lotus: " + g), "Black Lotus: Price history only 3 of 14 days")
            self.assertEqual(datenstand.grund_text("Price history only 3 of 14 days"), "Price history only 3 of 14 days")
            self.assertIsNone(datenstand.grund_text("Ein Satz, den die Liste nicht kennt"))   # lieber nichts als deutsch
            self.assertIsNone(datenstand.grund_text("Preisdatei (TSM) ist drei Wochen alt"))


class SpielSprache(unittest.TestCase):
    def setUp(self):
        self.ordner = hilfe.neuer_ordner("sprache_spiel")
        self.k = konfig_mit_spiel(self.ordner)
        (self.k.wow / "WTF").mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.ordner, ignore_errors=True)

    def _wtf(self, text):
        (self.k.wow / "WTF" / "Config.wtf").write_text(text, encoding="utf8")

    def test_auto_liest_config_wtf(self):
        self.assertEqual(self.k.werte["spiel"]["sprache"], "auto")
        self.assertEqual(sprache.spiel(self.k), "de")                       # keine Config.wtf: deutsch
        self._wtf('SET gxWindow "1"\nSET textLocale "enUS"\nSET audioLocale "deDE"\n')
        self.assertEqual(sprache.spiel(self.k), "en")
        self._wtf('SET textLocale "deDE"\n')
        self.assertEqual(sprache.spiel(self.k), "de")
        self._wtf('SET textLocale "frFR"\n')
        self.assertEqual(sprache.spiel(self.k), "en")                       # alles ausser deDE: englisch
        self._wtf('SET gxWindow "1"\n')
        self.assertEqual(sprache.spiel(self.k), "de")                       # keine Angabe: deutsch

    def test_fester_wert_gilt_vor_der_datei(self):
        self._wtf('SET textLocale "enUS"\n')
        self.k.werte["spiel"]["sprache"] = "de"
        self.assertEqual(sprache.spiel(self.k), "de")
        self.k.werte["spiel"]["sprache"] = "en"
        self._wtf('SET textLocale "deDE"\n')
        self.assertEqual(sprache.spiel(self.k), "en")

    def test_falscher_wert_wird_abgelehnt(self):
        text = hilfe.grund_text() + "[spiel]\nsprache = 'fr'\n"
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text(text)
        k = konfigm.aus_text(hilfe.grund_text() + "[spiel]\nsprache = 'en'\n")
        self.assertEqual(k.werte["spiel"]["sprache"], "en")

    def test_schreibe_rechnet_in_der_sprache_des_spiels(self):
        self._wtf('SET textLocale "enUS"\n')
        gesehen = []

        def baue(con, konfig, jetzt, zettel=None):
            gesehen.append(sprache.aktuell())
            return None
        with mock.patch.object(addon_export, "exportziele", return_value=[("addon", self.ordner)]), \
                mock.patch.object(addon_export, "baue", baue), \
                mock.patch.object(addon_export, "einkaufszettel", lambda *a: gesehen.append(sprache.aktuell())), \
                mock.patch.object(addon_export, "halte_zettel", lambda *a: None):
            self.assertIsNone(addon_export.schreibe(None, self.k, T))
        self.assertEqual(gesehen, ["en", "en"])
        self.assertEqual(sprache.aktuell(), "de")                            # danach wieder deutsch (Seite)


class Export(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con, _, cls.ordner = hilfe.neue_db("sprache_export")
        cls.k = konfig_mit_spiel(cls.ordner)
        hilfe.einlesen(cls.con, cls.k, T)
        with sprache.mit_sprache("de"):
            cls.de = addon_export.baue(cls.con, cls.k, T)
        with sprache.mit_sprache("en"):
            cls.en = addon_export.baue(cls.con, cls.k, T)

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def test_englisch_ohne_deutsche_woerter(self):
        t = texte(self.en)
        self.assertTrue({p.rsplit(".", 1)[-1].rstrip("[]") for p, _ in t} >= {"grund", "w"}, sorted({p for p, _ in t}))
        for pfad, text in t:
            self.assertIsNone(DEUTSCH.search(text), "%s: %s" % (pfad, text))
            self.assertIsNone(ALTES_GELD.search(text), "%s: %s" % (pfad, text))

    def test_deutsch_bleibt_deutsch(self):
        t = texte(self.de)
        self.assertTrue(any(DEUTSCH.search(x) for _, x in t))
        for pfad, text in t:
            self.assertIsNone(ALTES_GELD.search(text), "%s: %s" % (pfad, text))

    def test_gleiche_daten_gleiche_datei_je_sprache(self):
        for s, d in (("de", self.de), ("en", self.en)):
            with sprache.mit_sprache(s):
                d2 = addon_export.baue(self.con, self.k, T)
            self.assertEqual(addon_export.paket(d2)[0], addon_export.paket(d)[0], s)
        roh, bericht = addon_export.paket(self.en)
        self.assertLessEqual(bericht["gesamt"], addon_export.BUDGET_WEICH)
        self.assertEqual((self.en["schema"], self.en["addon_ab"]), (self.de["schema"], self.de["addon_ab"]))
        self.assertEqual(set(self.en), set(self.de))                        # dieselben Abschnitte

    def test_rechenlauf_trennt_die_sprachen(self):
        with rechenlauf.einmal():
            with sprache.mit_sprache("de"):
                de = addon_export.baue(self.con, self.k, T)
            with sprache.mit_sprache("en"):
                en = addon_export.baue(self.con, self.k, T)
        self.assertEqual(addon_export.paket(de)[0], addon_export.paket(self.de)[0])
        self.assertEqual(addon_export.paket(en)[0], addon_export.paket(self.en)[0])

    def test_merkzettel_je_sprache(self):
        zaehler = []

        @rechenlauf.gemerkt
        def satz(n):
            zaehler.append(n)
            return sprache.t("%d Stück", "%d pcs") % n
        with rechenlauf.einmal():
            self.assertEqual(satz(3), "3 Stück")
            with sprache.mit_sprache("en"):
                self.assertEqual(satz(3), "3 pcs")
                self.assertEqual(satz(3), "3 pcs")
            self.assertEqual(satz(3), "3 Stück")
        self.assertEqual(zaehler, [3, 3])


class Kalender(unittest.TestCase):
    def _zeile(self, weitere):
        inhalt = {"titel": "Raids öffnen", "weitere": weitere}
        return {"inhalt": json.dumps(inhalt, ensure_ascii=False)}

    def test_freiwillige_englische_felder(self):
        z = self._zeile({"kurz": "Ein Satz.", "kurz_en": "One sentence.", "titel_en": "Raids open"})
        self.assertEqual((wochenplan._kurz_aus(z), wochenplan._kurz_aus(z, "kurz_en"), wochenplan._kurz_aus(z, "titel_en")),
                         ("Ein Satz.", "One sentence.", "Raids open"))
        self.assertIsNone(wochenplan._kurz_aus(self._zeile({"kurz": "x"}), "kurz_en"))
        x = dict(art="termin", titel="Raids öffnen", titel_en="Raids open", kurz="Ein Satz.", kurz_en="One sentence.", sicherheit="bestätigt",
                 herkunft="kalender", uhrzeit=None, ereignis_art="Raidöffnung", beginn="2026-12-09", ende=None, kennung="k", quelle_adresse="https://x")
        de = kal._eintrag(x, True)
        with sprache.mit_sprache("en"):
            en = kal._eintrag(x, True)
            ohne = kal._eintrag(dict(x, titel_en=None, kurz_en=None), True)
        self.assertEqual((de["n"], de["kz"]), ("Raids öffnen", "Ein Satz."))
        self.assertEqual((en["n"], en["kz"]), ("Raids open", "One sentence."))
        self.assertEqual((ohne["n"], ohne["kz"]), ("Raids öffnen", "Ein Satz."))     # ohne englisches Feld: der deutsche Text
        self.assertEqual(en["ea"], de["ea"])                                           # die Art uebersetzt das Addon selbst

    def test_ereignisse_toml_hat_englische_felder(self):
        import tomllib
        daten = tomllib.loads((hilfe.HIER.parent / "ereignisse.toml").read_text(encoding="utf8"))
        for e in daten["ereignis"]:
            if e.get("kurz"):
                self.assertTrue(e.get("kurz_en"), e["kennung"])
                self.assertIsNone(DEUTSCH.search(e["kurz_en"]), e["kennung"])
            self.assertTrue(e.get("titel_en"), e["kennung"])


if __name__ == "__main__":
    unittest.main()
