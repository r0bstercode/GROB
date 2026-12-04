"""Autonomie (01.12.2026): Keine fremde Datei ist Pflicht. Fehlen TSM, Syndicator, FojjiCore und FishFry, startet der Dienst,
die Dateiwache laeuft ohne Warnung und ohne Alarm, und die Statusabfrage nennt je Quelle den Zustand und den eigenen Ersatz."""

import unittest

from handel import abfragen, alarm, dienst
from handel import konfig as konfigm
from handel.daten import db as dbm
from handel.sammler import wache

from tests import hilfe

FREMDE = ("preisdatei", "tsm", "syndicator", "fojji", "rezeptdatei", "fishfry")
JETZT = 1_800_000_000


class OhneFremdeDateienTest(unittest.TestCase):
    def setUp(self):
        self.ordner = hilfe.neuer_ordner("quellen_frei")
        wow = self.ordner / "kein_wow"                        # gibt es nicht: alle fremden Pfade zeigen ins Leere
        text = hilfe.grund_text(wow, "TEST")
        (self.ordner / "einstellungen.toml").write_text(text, encoding="utf8")
        (self.ordner / "ereignisse.toml").write_text("", encoding="utf8")
        (self.ordner / "beobachtung.toml").write_text("", encoding="utf8")
        self.k = konfigm.aus_text(text, self.ordner / "einstellungen.toml", self.ordner)
        self.con = dbm.oeffne(self.k.db_pfad)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_konfig_mit_fremden_pfaden_ins_leere(self):
        for name in ("preisdatei", "tsm_sv", "syndicator_sv", "fojji_sv", "fishfry_sv", "rezeptdatei", "addon_sv"):
            self.assertFalse(getattr(self.k, name).exists(), name)

    def test_dienst_startet_und_wache_bleibt_ruhig(self):
        liste = dienst.quellen(self.k)
        namen = {q.name: q for q in liste}
        for name in FREMDE + ("addon",):
            self.assertIn(name, namen)
            self.assertFalse(namen[name].pflicht, name)        # fremde Dateien und RobsHandel.lua: Fehlen ist kein Fehler
        w = wache.Wache(self.k, self.con, liste, pause=0)
        for _ in range(3):
            ergebnisse = w.runde(sofort=True)
            for name in FREMDE + ("addon",):
                self.assertNotIn(name, ergebnisse)
        laut = self.con.execute("SELECT quelle, stufe, text FROM zustand WHERE stufe IN ('warnung','fehler')").fetchall()
        self.assertEqual([tuple(z) for z in laut], [])
        # der Alarm laeuft ohne Preise durch und legt nichts ab
        gemeldet = []
        self.assertIsNone(alarm.lauf(self.con, self.k, JETZT, melder=lambda *a: gemeldet.append(a)))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM alarm").fetchone()[0], 0)
        self.assertEqual(gemeldet, [])

    def test_statusabfrage_nennt_zustand_und_ersatz(self):
        q = abfragen.quellen(self.con, self.k, JETZT)
        zustand = {z["quelle"]: z for z in q["zustand"]}
        self.assertEqual(set(zustand), set(FREMDE) | {"addon"})
        for name in FREMDE:
            z = zustand[name]
            self.assertEqual((z["zustand"], z["freiwillig"], z["vorhanden"]), ("nie_gesehen", True, False), name)
            self.assertTrue(z["ersatz"], name)
            self.assertIn("kein Fehler", z["text"])
        self.assertIn("Bestandserfassung", zustand["syndicator"]["ersatz"])
        self.assertIn("Rezepterfassung", zustand["fojji"]["ersatz"])
        self.assertIn("Buchhaltung", zustand["tsm"]["ersatz"])
        self.assertIn("Marktquelle", zustand["preisdatei"]["ersatz"])
        self.assertEqual((zustand["addon"]["zustand"], zustand["addon"]["freiwillig"]), ("nie_gesehen", False))
        self.assertEqual({p["ampel"] for p in q["preis"]}, {"grau"})            # TSM nie gesehen: grau statt rot
        self.assertEqual(abfragen.luecken(self.con, self.k, JETZT), [])


class ZustaendeTest(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("quellen_zustand")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def version(self, quelle, mtime):
        with self.con:
            self.con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis) "
                             "VALUES (?,?,?,?,?,?,?,?)", (quelle, quelle + ".lua", "x" + quelle, 1, mtime, mtime, mtime, "ok"))

    def test_da_veraltet_nie_gesehen(self):
        ns = 1_000_000_000
        dateien = {
            self.k.addon_sv: JETZT - 600,                     # eigenes Addon: vor zehn Minuten geschrieben
            self.k.syndicator_sv: JETZT - 600,                # beim selben Ausloggen: da
            self.k.tsm_sv: JETZT - 600 - 5 * 86400,          # fuenf Tage aelter als RobsHandel.lua: TSM aus oder entfernt
            self.k.preisdatei: JETZT - 4 * 3600,              # die TSM-App schreibt seit vier Stunden nichts mehr
            self.k.rezeptdatei: JETZT - 90 * 86400,           # Datei eines Addons: aendert sich nur mit dessen Update
        }
        self.version("fojji", JETZT - 86400)                  # FojjiCore war da, die Datei ist weg
        kennz = lambda p: (dateien[p] * ns, 10) if p in dateien else None
        z = {x["quelle"]: x for x in abfragen.quellen_zustand(self.con, self.k, JETZT, kennzeichen=kennz)}
        self.assertEqual({q: x["zustand"] for q, x in z.items()},
                         dict(addon="da", syndicator="da", tsm="veraltet", preisdatei="veraltet", rezeptdatei="da", fojji="veraltet",
                              fishfry="nie_gesehen"))
        self.assertIn("TSM-App", z["preisdatei"]["text"])                       # der bisherige Hinweis bleibt
        self.assertIn("5 Tagen", z["tsm"]["text"])
        self.assertIn("Bisher Gelesenes bleibt", z["fojji"]["text"])
        self.assertEqual(z["fojji"]["fassungen"], 1)

    def test_ohne_eigenes_addon_kein_vergleich(self):
        kennz = lambda p: ((JETZT - 30 * 86400) * 1_000_000_000, 10) if p == self.k.tsm_sv else None
        z = {x["quelle"]: x for x in abfragen.quellen_zustand(self.con, self.k, JETZT, kennzeichen=kennz)}
        self.assertEqual((z["tsm"]["zustand"], z["addon"]["zustand"]), ("da", "nie_gesehen"))


class WacheTest(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("quellen_wache")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_freiwillige_datei_kommt_und_geht_ohne_meldung(self):
        datei = self.ordner / "Fremd.lua"
        gelesen = []
        q = wache.Quelle("fremd", datei, lambda con, k, g: gelesen.append(g) or dict(ergebnis="ok"), pflicht=False)
        w = wache.Wache(self.k, self.con, [q], pause=0)
        self.assertEqual(w.runde(sofort=True), {})
        datei.write_bytes(b"x = 1")
        self.assertEqual(w.runde(sofort=True)["fremd"]["ergebnis"], "ok")
        datei.unlink()
        self.assertEqual(w.runde(sofort=True), {})
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM zustand").fetchone()[0], 0)
        self.assertEqual(len(gelesen), 1)

    def test_eigene_pflichtdatei_warnt_weiter(self):
        q = wache.Quelle("einstellungen", self.ordner / "fehlt.toml", lambda con, k, g: dict(ergebnis="ok"))
        w = wache.Wache(self.k, self.con, [q], pause=0)
        w.runde(sofort=True)
        w.runde(sofort=True)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM zustand WHERE stufe='warnung' AND text LIKE 'Datei fehlt%'").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
