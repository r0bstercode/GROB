"""Luecken der Speicherung (doku\\Marktdaten-H1-H9-2026-11-30.md, H9): Ausgang der Empfehlungen festhalten, Verlauf des
Client-Builds, Methode der Kennzahlen des Anbieters, ausgeduennte Sicherungen, fruehere Rezeptfassungen. Dazu der Umbau einer
Datenbank in der alten Form."""

import copy
import json
import sqlite3
import time
import unittest

from handel import konfig as konfigm, netz, sicherung
from handel.auswertung import empfehlungen, historie
from handel.daten import db as dbm
from handel.icons import client_version
from handel.sammler import oeffentlich, rezeptdatei, tsm
from tests import hilfe
from tests.test_oeffentlich import STAND, Attrappe as EigeneAttrappe
from tests.test_rezepte import viele

TAG = 86400
KENNTAG = "2026-11-30"
BEGINN = int(time.mktime(time.strptime(KENNTAG, "%Y-%m-%d")))      # Tagesanfang in Ortszeit, wie empfehlungen._tagesanfang
ENDE = BEGINN + 2 * TAG


def empfehlung(con, kennung, menge, gueltig_bis=ENDE, art="kaufen", item="i:13510"):
    with con:
        con.execute("INSERT INTO empfehlung (kennung, art, item, name, tag, erstmals, zuletzt, menge, topf, zielbestand, gueltig_bis) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (kennung, art, item, "Flask of the Titans", KENNTAG, BEGINN + 60, BEGINN + 60, menge, "versorgung", None, gueltig_bis))


def kauf(con, menge, zeit, item="i:13510"):
    with con:
        con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) VALUES "
                    "('PvP','kauf',?,1,250000,'x','Rob',?,'Auction',?,?)", (item, zeit, menge, zeit))


class AusgangFesthalten(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("ausgang")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def status(self, jetzt):
        return {z["kennung"]: z["status"] for z in historie.liste(self.con, self.k, jetzt)}

    def zeile(self, kennung):
        return dict(self.con.execute("SELECT ausgang, ausgang_zeit, ausgang_bestand FROM empfehlung WHERE kennung=?", (kennung,)).fetchone())

    def test_teilweise_bleibt_bis_zum_ende_offen_dann_fest(self):
        empfehlung(self.con, "kaufen|i:13510|" + KENNTAG, 4)
        kauf(self.con, 2, BEGINN + 3600)
        self.assertEqual(historie.halte_ausgang_fest(self.con, self.k, BEGINN + 7200), 0)          # noch gueltig: bleibt lebendig
        self.assertEqual(self.zeile("kaufen|i:13510|" + KENNTAG)["ausgang"], None)
        self.assertEqual(self.status(BEGINN + 7200)["kaufen|i:13510|" + KENNTAG], "teilweise")
        self.assertEqual(historie.halte_ausgang_fest(self.con, self.k, ENDE + 10), 1)
        self.assertEqual(self.zeile("kaufen|i:13510|" + KENNTAG), dict(ausgang="teilweise", ausgang_zeit=ENDE + 10, ausgang_bestand=0))
        kauf(self.con, 5, ENDE + 100)                                                               # spaeterer Kauf: aendert nichts mehr
        self.assertEqual(self.status(ENDE + 200)["kaufen|i:13510|" + KENNTAG], "teilweise")
        self.assertEqual(historie.halte_ausgang_fest(self.con, self.k, ENDE + 300), 0)
        self.assertEqual(self.zeile("kaufen|i:13510|" + KENNTAG)["ausgang_zeit"], ENDE + 10)

    def test_erledigt_sofort_und_ohne_spaetere_kaeufe(self):
        empfehlung(self.con, "kaufen|i:13510|" + KENNTAG, 2)
        empfehlung(self.con, "kaufen|i:7068|" + KENNTAG, 3, item="i:7068")
        kauf(self.con, 2, BEGINN + 3600)
        self.assertEqual(historie.halte_ausgang_fest(self.con, self.k, BEGINN + 7200), 1)          # erledigt ist endgueltig
        self.assertEqual(self.zeile("kaufen|i:13510|" + KENNTAG)["ausgang"], "erledigt")
        kauf(self.con, 3, ENDE + 100, "i:7068")                                                     # nach dem Ende gekauft
        self.assertEqual(self.status(ENDE + 200)["kaufen|i:7068|" + KENNTAG], "verfallen")        # auch ungespeichert nur bis zum Ende gezaehlt
        historie.halte_ausgang_fest(self.con, self.k, ENDE + 200)
        self.assertEqual(self.zeile("kaufen|i:7068|" + KENNTAG)["ausgang"], "verfallen")
        r = dict(kennung="kaufen|i:7068|" + KENNTAG, aktion="kaufen", item="i:7068", menge=3, topf="versorgung", gueltig_bis=ENDE)
        self.assertEqual(empfehlungen.ausgang(self.con, self.k, ENDE + 200, r), "erledigt")       # ohne bis: wie bisher, mit spaeteren Kaeufen

    def test_alte_zeilen_ohne_gueltig_bis(self):
        empfehlung(self.con, "farmen|i:13510|" + KENNTAG, 2, gueltig_bis=None, art="farmen")
        self.assertEqual(empfehlungen.ende_gueltig(dict(kennung="farmen|i:13510|" + KENNTAG)), BEGINN + 5 * TAG)
        self.assertEqual(historie.halte_ausgang_fest(self.con, self.k, BEGINN + 4 * TAG), 0)
        self.assertEqual(historie.halte_ausgang_fest(self.con, self.k, BEGINN + 6 * TAG), 1)


class Umbau(unittest.TestCase):
    """Eine Datenbank in der Form vom 30.11.2026 (ohne die neuen Spalten und Tabellen) wird beim Oeffnen ergaenzt; nichts geht verloren."""
    ALT = ["""CREATE TABLE empfehlung (id INTEGER PRIMARY KEY, kennung TEXT NOT NULL UNIQUE, art TEXT NOT NULL, item TEXT NOT NULL, name TEXT, charakter TEXT,
              tag TEXT NOT NULL, erstmals INTEGER NOT NULL, zuletzt INTEGER NOT NULL, gesehen INTEGER NOT NULL DEFAULT 1, datenstand INTEGER, regel TEXT,
              menge INTEGER, preis INTEGER, erwartet INTEGER, netto INTEGER, alternative TEXT, alternative_kupfer INTEGER, grund TEXT, zweck TEXT, topf TEXT,
              quelle TEXT, grenze INTEGER, einsatz INTEGER, zielbestand INTEGER, bestand INTEGER, gueltig_bis INTEGER, beleg TEXT, warum TEXT)""",
           """CREATE TABLE oeff_kennzahl (markt_id INTEGER NOT NULL, item_id INTEGER NOT NULL, zeit INTEGER NOT NULL, market_value INTEGER, historical_value INTEGER,
              trend_pct REAL, days_seen INTEGER, sold_per_day REAL, bekannt_seit INTEGER NOT NULL, PRIMARY KEY (markt_id, item_id, zeit)) WITHOUT ROWID""",
           """CREATE TABLE oeff_stand (id INTEGER PRIMARY KEY, markt_id INTEGER NOT NULL, quellzeit INTEGER NOT NULL, bekannt_seit INTEGER NOT NULL, items INTEGER NOT NULL,
              erwartet INTEGER, vollstaendig INTEGER NOT NULL, methode TEXT NOT NULL, gleich_tsm INTEGER, UNIQUE (markt_id, quellzeit))""",
           "CREATE TABLE meta (schluessel TEXT PRIMARY KEY, wert TEXT) WITHOUT ROWID",
           "INSERT INTO meta VALUES ('schema_version', '1')"]

    def setUp(self):
        self.con = None
        self.ordner = hilfe.neuer_ordner("umbau_h9")
        self.k = hilfe.konfig(self.ordner)
        roh = sqlite3.connect(str(self.k.db_pfad))
        with roh:
            for s in self.ALT:
                roh.execute(s)
            roh.execute("INSERT INTO empfehlung (kennung, art, item, tag, erstmals, zuletzt, menge, topf, gueltig_bis) VALUES (?,?,?,?,?,?,?,?,?)",
                        ("kaufen|i:13510|" + KENNTAG, "kaufen", "i:13510", KENNTAG, BEGINN, BEGINN, 4, "versorgung", ENDE))
            roh.execute("INSERT INTO oeff_kennzahl VALUES (1, 13510, 5, 100, 100, 0.1, 14, 2.5, 5)")
            roh.execute("INSERT INTO oeff_stand (markt_id, quellzeit, bekannt_seit, items, vollstaendig, methode) VALUES (1, 5, 5, 1, 1, 'foreverah-1')")
        roh.close()

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_alte_datenbank_bekommt_neue_spalten_und_tabellen(self):
        self.con = dbm.oeffne(self.k.db_pfad)
        spalten = {t: {z[1] for z in self.con.execute("PRAGMA table_info(%s)" % t)} for t in ("empfehlung", "oeff_kennzahl", "oeff_stand")}
        self.assertTrue({"ausgang", "ausgang_zeit", "ausgang_bestand"} <= spalten["empfehlung"])
        self.assertIn("methode_anbieter", spalten["oeff_kennzahl"])
        self.assertIn("anbieter_methode", spalten["oeff_stand"])
        tabellen = {z[0] for z in self.con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"vgl_markt", "vgl_preis", "vgl_tag", "vgl_kennzahl", "vgl_buch", "vgl_buch_zeile", "vgl_stand", "vgl_schlange", "vgl_lauf",
                         "client_build", "rezept_alle_archiv"} <= tabellen)
        self.assertEqual(tuple(self.con.execute("SELECT market_value, sold_per_day, methode_anbieter FROM oeff_kennzahl").fetchone()), (100, 2.5, None))
        self.assertEqual(historie.halte_ausgang_fest(self.con, self.k, ENDE + 1), 1)                 # alte Zeile, abgelaufen: jetzt festgehalten
        self.assertEqual(self.con.execute("SELECT ausgang FROM empfehlung").fetchone()[0], "verfallen")
        self.assertEqual([z["status"] for z in historie.liste(self.con, self.k, ENDE + 2)], ["verfallen"])
        self.con.close()
        self.con = dbm.oeffne(self.k.db_pfad)                                                          # zweites Oeffnen aendert nichts
        self.assertEqual({t: {z[1] for z in self.con.execute("PRAGMA table_info(%s)" % t)} for t in spalten}, spalten)
        frisch = dbm.oeffne(self.ordner / "frisch.sqlite")
        try:
            self.assertEqual({t: {z[1] for z in frisch.execute("PRAGMA table_info(%s)" % t)} for t in spalten}, spalten)   # frisch: dieselben Spalten
        finally:
            frisch.close()


class ClientBuild(unittest.TestCase):
    def setUp(self):
        self.con, _, self.ordner = hilfe.neue_db("build")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_verlauf_mit_erstem_sehen(self):
        self.assertTrue(dbm.merke_build(self.con, "build_info", "1.15.8.71139", 100))
        self.assertFalse(dbm.merke_build(self.con, "build_info", "1.15.8.71139", 200))
        self.assertFalse(dbm.merke_build(self.con, "build_info", None, 200))
        self.assertTrue(dbm.merke_build(self.con, "build_info", "1.15.8.71500", 300))
        self.assertEqual([tuple(z) for z in self.con.execute("SELECT build, erstmals FROM client_build ORDER BY erstmals")], [("1.15.8.71139", 100), ("1.15.8.71500", 300)])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM zustand WHERE quelle='client'").fetchone()[0], 1)   # nur der Wechsel wird gemeldet

    def test_build_info_lesen(self):
        (self.ordner / "_forever_").mkdir()
        (self.ordner / ".build.info").write_text("Branch!STRING:0|Active!DEC:1|Build Key!HEX:16|Version!STRING:0|Product!STRING:0\n"
                                                 "eu|1|abc|1.15.0.1|wow_classic\neu|1|def|1.15.8.71139|wowf\n", encoding="utf8")
        k = hilfe.konfig(self.ordner)
        k.werte["pfade"]["wow"] = str(self.ordner / "_forever_")
        self.assertEqual(client_version(k), "1.15.8.71139")
        self.assertIsNone(client_version(hilfe.konfig(self.ordner / "fehlt")))

    def test_tsm_cache_kennung(self):
        k = hilfe.konfig(self.ordner)
        tsm.verarbeite(self.con, k, hilfe.gelesen(hilfe.TSM_1.read_bytes(), 1795930000), jetzt=1795930000, pfad="t")
        version = dbm.meta_lies(self.con, "tsm_itemcache_version")
        if version is None:
            self.skipTest("Die Beispieldatei hat keinen Item-Cache")
        self.assertEqual([tuple(z) for z in self.con.execute("SELECT quelle, build FROM client_build")], [("tsm", version)])


class Methode(unittest.TestCase):
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("methode")
        werte = copy.deepcopy(k.werte)
        werte["schalter"]["oeffentliche_quellen"] = True
        werte["quellen"].update(start_items=[], start_rezepte=[], raidkorb_vorschlag=[])
        self.konfig = konfigm.Konfig(werte, "test-methode", k.pfad, self.ordner)
        self.netz = EigeneAttrappe()
        self.alt = (netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND)
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = self.netz, (lambda s: None), 0.0

    def tearDown(self):
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = self.alt
        hilfe.raeume_auf(self.con, self.ordner)

    def test_methode_mit_den_kennzahlen(self):
        oeffentlich.lauf(self.con, self.konfig, jetzt=STAND + 600)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM oeff_kennzahl WHERE methode_anbieter IS NOT NULL").fetchone()[0], 0)   # Forever AH nennt keine
        self.assertEqual(self.con.execute("SELECT anbieter_methode FROM oeff_stand").fetchone()[0],
                         "ohne Fassung; Felder days_seen,historical_value,market_value,sold_per_day,trend_pct")
        antwort = self.netz.antwort

        def mit_fassung(pfad, q):
            d = antwort(pfad, q)
            for r in d.get("rows", []) if pfad.endswith("/market") else []:
                if r.get("stats"):
                    r["stats"]["method_version"] = 3
                    r["stats"]["market_value"] = (r["stats"]["market_value"] or 0) + 1
            return d
        self.netz.antwort = mit_fassung
        self.netz.verschiebung = 3600
        oeffentlich.lauf(self.con, self.konfig, jetzt=STAND + 4200)
        self.assertEqual(self.con.execute("SELECT anbieter_methode FROM oeff_stand ORDER BY quellzeit DESC").fetchone()[0], "Fassung 3")
        self.assertGreater(self.con.execute("SELECT COUNT(*) FROM oeff_kennzahl WHERE methode_anbieter='3'").fetchone()[0], 0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM zustand WHERE text LIKE 'Kennzahlen des Anbieters: Methode geaendert%'").fetchone()[0], 1)

    def test_methode_anbieter(self):
        self.assertIsNone(oeffentlich.methode_anbieter({"market_value": 1, "days_seen": 14}))
        self.assertEqual(oeffentlich.methode_anbieter({"method_version": 2}), "2")
        self.assertIsNone(oeffentlich.kennzahl_methode([{"item": {}}]))


class Sicherung(unittest.TestCase):
    def namen(self, tage, erster="2026-01-01"):
        import datetime
        d0 = datetime.date.fromisoformat(erster)
        return ["handel-%s.sqlite" % (d0 + datetime.timedelta(days=i)).isoformat() for i in range(tage)]

    def test_ausduennen(self):
        namen = self.namen(400)                                                  # 1.1.2026 bis 4.2.2027
        bleibt = sicherung.behalte(namen, 3, 4, 3)
        self.assertTrue(set(namen[-3:]) <= bleibt)                               # die letzten drei Tage
        self.assertIn("handel-2027-01-01.sqlite", bleibt)                        # erste Kopie der letzten drei Monate
        self.assertIn("handel-2026-12-01.sqlite", bleibt)
        self.assertNotIn("handel-2026-11-01.sqlite", bleibt)
        self.assertIn("handel-2027-01-25.sqlite", bleibt)                        # erster Tag (Montag) der letzten vier Wochen
        self.assertNotIn("handel-2027-01-04.sqlite", bleibt)
        self.assertLessEqual(len(bleibt), 3 + 4 + 3)
        self.assertEqual(sicherung.behalte(namen, 3), set(namen[-3:]))          # ohne Wochen und Monate: wie bisher
        self.assertIn("fremd.sqlite", sicherung.behalte(namen + ["fremd.sqlite"], 3))

    def test_sichern_ueber_wochen(self):
        con, k, ordner = hilfe.neue_db("sicherung")
        try:
            k.werte["sicherung"] = dict(staende=2, wochen=2, monate=1)
            t = int(time.mktime(time.strptime("2026-11-20 12:00", "%Y-%m-%d %H:%M")))
            for tag in range(20):
                sicherung.sichere(con, k, t + tag * TAG)
            namen = [p.name for p in sicherung.vorhandene(k)]
            self.assertEqual(namen, ["handel-2026-11-30.sqlite", "handel-2026-12-01.sqlite", "handel-2026-12-07.sqlite", "handel-2026-12-08.sqlite", "handel-2026-12-09.sqlite"])
        finally:
            hilfe.raeume_auf(con, ordner)

    def test_einstellungen(self):
        text = hilfe.beispiel_text()          # die Vorlage fuer neue Nutzer, nicht Robs einstellungen.toml
        s = konfigm.aus_text(text)["sicherung"]
        self.assertEqual((s["staende"], s["wochen"], s["monate"]), (3, 4, 3))
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text(text.replace("wochen = 4", "wochen = -1"))


class Rezeptfassungen(unittest.TestCase):
    def test_alte_fassung_bleibt_mit_build(self):
        con, k, ordner = hilfe.neue_db("rezeptarchiv")
        try:
            rezeptdatei.verarbeite(con, k, hilfe.gelesen(viele(120).encode("utf8"), 100), jetzt=100, pfad="r")
            self.assertEqual(con.execute("SELECT COUNT(*) FROM rezept_alle_archiv").fetchone()[0], 0)
            neu = viele(110).replace('D.build = "0.9.0.4711"', 'D.build = "0.9.1.4712"')
            rezeptdatei.verarbeite(con, k, hilfe.gelesen(neu.encode("utf8"), 200), jetzt=200, pfad="r")
            self.assertEqual(con.execute("SELECT COUNT(*), MIN(daten_build) FROM rezept_alle").fetchone()[:], (110, "0.9.1.4712"))
            alt = con.execute("SELECT COUNT(*), MIN(daten_build), MIN(ersetzt) FROM rezept_alle_archiv").fetchone()
            self.assertEqual(tuple(alt), (120, "0.9.0.4711", 200))
            z = con.execute("SELECT name, zutaten FROM rezept_alle_archiv WHERE zauber=1119").fetchone()
            self.assertEqual((z[0], json.loads(z[1])), ("R119", {"i:10620": 1}))                # die fehlende Fassung ist noch lesbar
            rezeptdatei.verarbeite(con, k, hilfe.gelesen(neu.encode("utf8"), 300), jetzt=300, pfad="r")   # dieselbe Datei: nichts Neues
            self.assertEqual(con.execute("SELECT COUNT(*) FROM rezept_alle_archiv").fetchone()[0], 120)
        finally:
            hilfe.raeume_auf(con, ordner)


if __name__ == "__main__":
    unittest.main()
