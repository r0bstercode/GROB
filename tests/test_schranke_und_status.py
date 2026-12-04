"""Schreibschranke (Plan 4.5), Handdateien, Dateiwache, Statusseite, Sicherung und Abnahmefall 3 (verschwundenes Angebot)."""

import json
import re
import shutil
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from handel import abfragen, konfig as konfigm, schranke, sicherung, sperre
from handel.daten import db as dbm
from handel.fenster import analyseseiten, marktansicht, seiten, server
from handel.sammler import handdateien, preisdatei, tsm, wache
from tests import hilfe

PROJEKT = Path(__file__).resolve().parent.parent
DATA = "AUCTIONDB_NON_COMMODITY_DATA"


class SchrankeTest(unittest.TestCase):
    def test_im_projekt_erlaubt(self):
        self.assertEqual(schranke.erlaubt(PROJEKT / "daten" / "x.txt"), (PROJEKT / "daten" / "x.txt").resolve())

    def test_ausserhalb_gesperrt(self):
        fremd = [
            r"C:\Program Files (x86)\World of Warcraft\_forever_\WTF\Account\BEISPIELKONTO\SavedVariables\TradeSkillMaster.lua",
            r"C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\TradeSkillMaster_AppHelper\AppData.lua",
            r"C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\ClaudeExport\x.lua",
            str(PROJEKT.parent / "anderes" / "x.txt"),
            str(PROJEKT / ".." / "x.txt"),
            str(PROJEKT) + "2\\x.txt",
            str(Path(tempfile.gettempdir()) / "x.txt"),
        ]
        for pfad in fremd:
            with self.assertRaises(schranke.SchreibSperre, msg=pfad):
                schranke.erlaubt(pfad)
            with self.assertRaises(schranke.SchreibSperre, msg=pfad):
                schranke.oeffne(pfad, "w")
            with self.assertRaises(schranke.SchreibSperre, msg=pfad):
                schranke.schreibe_bytes(pfad, b"x")
            with self.assertRaises(schranke.SchreibSperre, msg=pfad):
                schranke.loesche(pfad)
            with self.assertRaises(schranke.SchreibSperre, msg=pfad):
                schranke.ordner(pfad)

    def test_datenbank_nur_im_projekt(self):
        ziel = Path(tempfile.gettempdir()) / "handel_schranke_test.sqlite"
        with self.assertRaises(schranke.SchreibSperre):
            dbm.verbinde(ziel)
        self.assertFalse(ziel.exists())

    def test_oeffne_nur_zum_schreiben(self):
        with self.assertRaises(ValueError):
            schranke.oeffne(PROJEKT / "einstellungen.toml", "r")

    def test_kein_schreiben_an_der_schranke_vorbei(self):
        """Im Paket handel darf ausser schranke.py nichts selbst Dateien zum Schreiben oeffnen, loeschen oder verschieben."""
        muster = re.compile(
            r"""\bopen\([^)]*,\s*["'][wax+]|\.write_text\(|\.write_bytes\(|\bos\.(remove|unlink|rename|replace|makedirs|mkdir|rmdir)\(|\bshutil\.|\.unlink\(|\.mkdir\(|\.rmdir\(|\.touch\(""")
        erlaubt = {
            "schranke.py": None,
            # umbenennen einer Datei, deren Quelle und Ziel vorher durch die Schranke gingen
            "sicherung.py": ["neu.replace(ziel)"],
            "protokoll.py": ["_DATEI.replace(alt)"],
        }
        funde = []
        for pfad in sorted((PROJEKT / "handel").rglob("*.py")):
            for nr, zeile in enumerate(pfad.read_text(encoding="utf8").splitlines(), 1):
                if muster.search(zeile) and pfad.name != "schranke.py":
                    funde.append("%s:%d %s" % (pfad.name, nr, zeile.strip()))
                if re.search(r"\.replace\(\w+\)\s*$", zeile.strip()) and "str" not in zeile and pfad.name != "schranke.py":
                    if zeile.strip() not in (erlaubt.get(pfad.name) or []):
                        funde.append("%s:%d %s" % (pfad.name, nr, zeile.strip()))
        self.assertEqual(funde, [])

    def test_kein_netzmodul_ausser_dem_lokalen_server(self):
        """Meilenstein 1 ruft nichts aus dem Internet ab: keine Module fuer ausgehende Verbindungen."""
        verboten = re.compile(r"^\s*(import|from)\s+(urllib\.request|http\.client|ftplib|smtplib|requests|socket\b(?!$))")
        funde = []
        for pfad in sorted((PROJEKT / "handel").rglob("*.py")):
            for nr, zeile in enumerate(pfad.read_text(encoding="utf8").splitlines(), 1):
                if verboten.search(zeile) or "urlopen" in zeile or "create_connection" in zeile:
                    if pfad.name == "netz.py":
                        continue          # die Netzschranke: die einzige Stelle fuer ausgehende Verbindungen (eigene Tests in test_oeffentlich.py)
                    if not (pfad.name == "server.py" and zeile.strip() == "import socket"):
                        funde.append("%s:%d %s" % (pfad.name, nr, zeile.strip()))
        self.assertEqual(funde, [])

    def test_einstellungen(self):
        k = konfigm.aus_text(hilfe.beispiel_text())               # die ausgelieferte Vorlage, nicht Robs Datei
        self.assertIs(k["schalter"]["lokale_ki"], False)          # fuer diese beiden Schalter gibt es keinen Code
        self.assertIs(k["schalter"]["cloud_anbieter"], False)
        self.assertIsInstance(k["schalter"]["oeffentliche_quellen"], bool)
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text(k.text.replace("cloud_anbieter = false", "cloud_anbieter = true"))
        self.assertTrue(str(k.db_pfad).startswith(str(PROJEKT)))
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text(k.text.replace("lokale_ki = false", "lokale_ki = true"))
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text(k.text.replace("takt_sekunden = 5", "takt_sekunden = 0"))
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text("[pfade\nwow=")

    def test_sperre_laesst_nur_einen_zu(self):
        ordner = hilfe.neuer_ordner("sperre")
        try:
            a, b = sperre.Sperre(ordner / "s"), sperre.Sperre(ordner / "s")
            self.assertTrue(a.nimm())
            self.assertFalse(b.nimm())
            self.assertTrue(sperre.laeuft(ordner / "s"))
            a.gib_frei()
            self.assertFalse(sperre.laeuft(ordner / "s"))
        finally:
            shutil.rmtree(ordner, ignore_errors=True)


class MitDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("status")
        self.b1 = hilfe.PREIS_1.read_bytes()
        self.b2 = hilfe.PREIS_2.read_bytes()

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def nimm(self, daten, jetzt):
        return preisdatei.verarbeite(self.con, self.k, hilfe.gelesen(daten, jetzt), jetzt=jetzt, pfad="AppData.lua")

    def beobachte(self, *items):
        with self.con:
            for i in items:
                self.con.execute("INSERT INTO beobachtung (versuch, gruppe, item, name, bekannt_seit) VALUES ('v','A',?,?,1)", (i, i))


class VerschwundenTest(MitDatenbank):
    """Abnahmefall 3: Ein Item fehlt im naechsten Stand. Es ist 'verschwunden'; bestaetigte lokale Verkaeufe bleiben bei null."""

    def ohne_arcanite(self):
        alt = hilfe.zeile_mit(self.b2, DATA)
        neu, n = re.subn(rb"\{12360,[^{}]*\},", b"", alt)
        self.assertEqual(n, 1)
        return hilfe.ersetze_zeile(self.b2, DATA, neu)

    def test_verschwundenes_angebot_ist_kein_verkauf(self):
        self.nimm(self.b1, hilfe.DL_1 + 200)
        self.beobachte("i:12360", "i:14047")
        vorher = abfragen.bestaetigte_verkaeufe(self.con, "i:12360")
        self.assertEqual(vorher, (0, 0))
        self.assertEqual(abfragen.lage(abfragen.verlauf(self.con, "PvP-Horde", "i:12360"))["status"], "angeboten")
        self.nimm(self.ohne_arcanite(), hilfe.DL_2 + 200)
        reihe = abfragen.verlauf(self.con, "PvP-Horde", "i:12360")
        self.assertEqual([r["da"] for r in reihe], [True, False])
        lage = abfragen.lage(reihe)
        self.assertEqual((lage["status"], lage["zuletzt_da"], lage["seit"]), ("verschwunden", hilfe.DL_1, hilfe.DL_2))
        self.assertEqual(abfragen.bestaetigte_verkaeufe(self.con, "i:12360"), (0, 0))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM buchung").fetchone()[0], 0)
        liste = abfragen.beobachtungsliste(self.con, "PvP-Horde")
        eintrag = {i["item"]: i for i in liste[0]["items"]}
        self.assertEqual(eintrag["i:12360"]["lage"]["status"], "verschwunden")
        self.assertEqual(eintrag["i:12360"]["verkaeufe"], (0, 0))
        self.assertEqual(eintrag["i:12360"]["letzter"]["min"], 389999)      # letzter bekannter Preis bleibt sichtbar
        self.assertEqual(eintrag["i:14047"]["lage"]["status"], "angeboten")
        html = marktansicht.seite_item(self.con, self.k, hilfe.DL_2 + 600, None, "", {"s": "i:12360"})   # seit D-1 die Item-Seite
        self.assertIn("verschwunden", html)
        self.assertIn("Ein verschwundenes Angebot ist kein Verkauf", html)

    def test_buchhaltung_aendert_sich_durch_verschwinden_nicht(self):
        g = hilfe.gelesen(hilfe.TSM_1.read_bytes(), hilfe.DL_1)
        tsm.verarbeite(self.con, self.k, g, jetzt=hilfe.DL_1, pfad="tsm")
        self.nimm(self.b1, hilfe.DL_1 + 200)
        vorher = abfragen.bestaetigte_verkaeufe(self.con, "i:12360")
        alle = self.con.execute("SELECT COUNT(*), SUM(quantity) FROM buchung").fetchone()[:]
        self.nimm(self.ohne_arcanite(), hilfe.DL_2 + 200)
        self.assertEqual(abfragen.bestaetigte_verkaeufe(self.con, "i:12360"), vorher)
        self.assertEqual(self.con.execute("SELECT COUNT(*), SUM(quantity) FROM buchung").fetchone()[:], alle)

    def test_nicht_ausgewerteter_stand_sagt_nichts(self):
        self.nimm(self.b1, hilfe.DL_1 + 200)
        alt = hilfe.zeile_mit(self.b2, DATA)
        self.nimm(hilfe.ersetze_zeile(self.b2, DATA, alt.replace(b'"marketValueRecent"', b'"neu"')), hilfe.DL_2 + 200)
        lage = abfragen.lage(abfragen.verlauf(self.con, "PvP-Horde", "i:12360"))
        self.assertEqual(lage["status"], "angeboten")       # der kaputte Stand zaehlt nicht als Verschwinden

    def test_nie_gesehen(self):
        self.nimm(self.b1, hilfe.DL_1 + 200)
        self.assertEqual(abfragen.lage(abfragen.verlauf(self.con, "PvP-Horde", "i:999999999"))["status"], "nie gesehen")
        self.assertEqual(abfragen.lage([])["status"], "kein Stand")


class HanddateienTest(MitDatenbank):
    def test_raidoeffnung_mit_quelle_und_bekannt_seit(self):
        g = hilfe.gelesen((PROJEKT / "ereignisse.toml").read_bytes())
        e = handdateien.verarbeite_ereignisse(self.con, self.k, g, jetzt=1000)
        self.assertEqual(e["ergebnis"], "ok")
        z = abfragen.termine(self.con)[0]
        self.assertEqual((z["kennung"], z["beginn"], z["quelle"], z["erstmals"], z["fassung"]),
                         ("raidoeffnung-2026-12-09", "2026-12-09", "https://news.blizzard.com/en-us/article/24303009/", 1000, 1))
        self.assertEqual((z["uhrzeit"], z["zeitzone"], z["abgerufen"]), ("offen", "offen", "2026-11-29"))
        # geaenderte Fassung: die alte bleibt, bekannt seit bleibt der erste Zeitpunkt
        neu = g.daten.replace('uhrzeit = "offen"'.encode(), 'uhrzeit = "09:00"'.encode())
        handdateien.verarbeite_ereignisse(self.con, self.k, hilfe.gelesen(neu), jetzt=2000)
        z = abfragen.termine(self.con)[0]
        self.assertEqual((z["fassung"], z["uhrzeit"], z["erstmals"], z["bekannt_seit"]), (2, "09:00", 1000, 2000))
        eintraege = g.daten.count(b"\n[[ereignis]]")                  # jede geaenderte Fassung kommt dazu, die alte bleibt
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM ereignis").fetchone()[0], 2 * eintraege)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM konfig_version WHERE datei='ereignisse.toml'").fetchone()[0], 2)

    def test_fehlerhafte_datei_laesst_kalender_stehen(self):
        g = hilfe.gelesen((PROJEKT / "ereignisse.toml").read_bytes())
        handdateien.verarbeite_ereignisse(self.con, self.k, g, jetzt=1000)
        for kaputt in (b"[[ereignis]]\nkennung = ", g.daten.replace(b'quelle = "https', b'quelle_x = "https'), "ä".encode("cp1252")):
            e = handdateien.verarbeite_ereignisse(self.con, self.k, hilfe.gelesen(kaputt), jetzt=2000)
            self.assertEqual(e["ergebnis"], "fehler")
        self.assertEqual(len(abfragen.termine(self.con)), g.daten.count(b"\n[[ereignis]]"))

    def test_beobachtungsliste_nach_plan_16_3(self):
        g = hilfe.gelesen((PROJEKT / "beobachtung.toml").read_bytes())
        self.assertEqual(handdateien.verarbeite_beobachtung(self.con, self.k, g, jetzt=1000)["ergebnis"], "ok")
        je = dict(self.con.execute("SELECT gruppe, COUNT(*) FROM beobachtung GROUP BY gruppe").fetchall())
        self.assertEqual(je, {"A": 12, "B": 19, "S": 3, "V": 13, "K": 12})
        v = abfragen.versuche(self.con)[0]
        self.assertEqual((v["grundlinie_bis"], v["vorfenster"], v["nachfenster"]), ("2026-12-05", ["2026-12-06", "2026-12-08"], ["2026-12-09", "2026-12-15"]))
        # ein Item gestrichen: bleibt in der Datenbank, mit Zeitpunkt
        neu = g.daten.replace(b'  ["i:20520", "Dark Rune"],\n', b"").replace(b'  ["i:20520", "Dark Rune"],\r\n', b"")
        handdateien.verarbeite_beobachtung(self.con, self.k, hilfe.gelesen(neu), jetzt=2000)
        self.assertEqual(self.con.execute("SELECT entfernt_seit FROM beobachtung WHERE item='i:20520'").fetchone()[0], 2000)
        # alle Items der Liste stehen im Preisstand vom 29.11.
        self.nimm(self.b2, hilfe.DL_2 + 200)
        lagen = {i["lage"]["status"] for gr in abfragen.beobachtungsliste(self.con, "PvP-Horde") for i in gr["items"]}
        self.assertEqual(lagen, {"angeboten"})


class WacheUndSeitenTest(MitDatenbank):
    def test_wache_halbe_datei_dann_ganze(self):
        """Die Dateiwache weist eine halbe Preisdatei ab und holt den Stand nach, sobald die Datei vollstaendig ist."""
        datei = self.ordner / "AppData.lua"
        q = wache.Quelle("preisdatei", datei, lambda con, k, g: preisdatei.verarbeite(con, k, g, pfad="AppData.lua"), preisdatei.sichere_notfall)
        w = wache.Wache(self.k, self.con, [q], pause=0)
        self.assertEqual(w.runde(sofort=True), {})                       # Datei fehlt noch
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM zustand WHERE text LIKE 'Datei fehlt%'").fetchone()[0], 1)
        datei.write_bytes(self.b1[:300000])
        self.assertEqual(w.runde(sofort=True)["preisdatei"]["ergebnis"], "abgewiesen")
        self.assertEqual(w.runde(sofort=True), {})                       # unveraendert: kein zweiter Versuch
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM stand").fetchone()[0], 0)
        datei.write_bytes(self.b1)
        e = w.runde(sofort=True)["preisdatei"]
        self.assertEqual((e["ergebnis"], len(e["neue_staende"])), ("ok", 7))
        datei.write_bytes(self.b2)
        self.assertEqual(len(w.runde(sofort=True)["preisdatei"]["neue_staende"]), 2)
        self.assertEqual(w.runde(sofort=True), {})

    def test_wache_ueberlebt_fehler_im_parser(self):
        datei = self.ordner / "x.lua"
        datei.write_bytes(b"x")

        def kaputt(con, k, g):
            raise RuntimeError("absichtlich")
        w = wache.Wache(self.k, self.con, [wache.Quelle("x", datei, kaputt)], pause=0)
        self.assertEqual(w.runde(sofort=True)["x"]["ergebnis"], "fehler")
        self.assertEqual(w.runde(sofort=True), {})
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM zustand WHERE stufe='fehler'").fetchone()[0], 1)

    def test_luecke_auf_der_statusseite(self):
        self.nimm(self.b1, hilfe.DL_1 + 200)
        spaet = hilfe.DL_1 + 5 * 3600
        b = self.b2.replace(b"downloadTime=%d" % hilfe.DL_2, b"downloadTime=%d" % spaet).replace(b",%d,576>" % hilfe.DL_2, b",%d,576>" % spaet)
        self.nimm(b, spaet + 200)
        l = abfragen.luecken(self.con, self.k, spaet + 600)
        self.assertEqual(len(l), 2)
        self.assertEqual((l[0]["dauer"], l[0]["von"], l[0]["bis"], l[0]["offen"]), (5 * 3600, hilfe.DL_1, spaet, False))
        self.assertIn("lief nicht", l[0]["ursache"])
        html = analyseseiten.seite_system(self.con, self.k, spaet + 600, None, "status", {})         # seit D-1 System › Status
        self.assertIn("5 h 00 min", html)
        # laufende Luecke: der neueste Stand ist zu alt
        offen = abfragen.luecken(self.con, self.k, spaet + 3 * 3600)
        self.assertTrue(offen[0]["offen"])

    def test_formatierung(self):
        self.assertEqual(seiten.geld(389999), "39g 00s")
        self.assertEqual(seiten.geld(9106065), "910g 61s")
        self.assertEqual(seiten.geld(12345678901), "1.234.567g 89s")
        self.assertEqual(seiten.geld(None), "–")
        self.assertEqual((seiten.geld(1640), seiten.geld(2000), seiten.geld(45), seiten.geld(-250)), ("16s 40c", "20s", "45c", "-2s 50c"))
        self.assertEqual(seiten.zahl(1158), "1.158")
        self.assertEqual(seiten.dauer(3 * 3600 + 120), "3 h 02 min")

    def test_seiten_und_server(self):
        self.nimm(self.b1, hilfe.DL_1 + 200)
        self.nimm(self.b2, hilfe.DL_2 + 200)
        self.beobachte("i:12360")
        with self.con:
            self.con.execute("INSERT INTO lauf (start, herzschlag) VALUES (?,?)", (hilfe.DL_1, hilfe.DL_2))
            self.con.execute("INSERT INTO item (item_nr, name, quality, erste_sichtung, letzte_sichtung) SELECT nr, '<b>Arcanite & Bar</b>', 2, 1, 1 FROM item_schluessel WHERE schluessel='i:12360'")
        html = analyseseiten.seite_system(self.con, self.k, hilfe.DL_2 + 600, None, "status", {})
        item = marktansicht.seite_item(self.con, self.k, hilfe.DL_2 + 600, None, "", {"s": "i:12360"})
        self.assertNotIn("<b>Arcanite", item)                                 # Namen werden maskiert
        self.assertIn("&lt;b&gt;Arcanite &amp; Bar", item)
        self.assertIn("39g 48s", item)
        self.assertIn("39g 48s", analyseseiten.seite_analysen(self.con, self.k, hilfe.DL_2 + 600, None, "versuche", {}))   # Beobachtungsliste
        self.assertNotRegex(html, r"(src|href)=[\"']?(https?:)?//")          # keine fremden Ressourcen
        self.assertNotIn("<script", seiten.ohne_skript(html))
        srv = server.starte(self.k, port=0)
        try:
            port = srv.server_address[1]
            self.assertEqual(srv.server_address[0], "127.0.0.1")
            r = urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=10)
            self.assertEqual(r.status, 200)
            self.assertIn("default-src 'none'", r.headers["Content-Security-Policy"])
            self.assertIn("Handelsassistent", r.read().decode("utf8"))
            j = json.load(urllib.request.urlopen("http://127.0.0.1:%d/stand.json" % port, timeout=10))
            self.assertEqual(j["kopf"]["nicht_ausgewertet"], 0)
            self.assertEqual(urllib.request.urlopen("http://127.0.0.1:%d/item?s=i:12360" % port, timeout=10).status, 200)
            for pfad, kopf, code in (("/gibtsnicht", {}, 404), ("/", {"Host": "boese.example"}, 403)):
                with self.assertRaises(urllib.error.HTTPError) as c:
                    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d%s" % (port, pfad), headers=kopf), timeout=10)
                self.assertEqual(c.exception.code, code)
            with self.assertRaises(urllib.error.HTTPError) as c:
                urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/" % port, data=b"x", method="POST"), timeout=10)
            self.assertEqual(c.exception.code, 403)                          # ohne Kennzeichen der Seite wird nichts angenommen
            with self.assertRaises(OSError):
                server.starte(self.k, port=port)                             # der Port gehoert genau einem Prozess
        finally:
            srv.shutdown()
            srv.server_close()

    def test_sicherung(self):
        self.nimm(self.b1, hilfe.DL_1 + 200)
        tag = 86400
        for i in range(5):
            self.assertTrue(sicherung.faellig(self.k, 1795900000 + i * tag))
            ziel = sicherung.sichere(self.con, self.k, 1795900000 + i * tag)
            self.assertFalse(sicherung.faellig(self.k, 1795900000 + i * tag))
        self.assertEqual(len(sicherung.vorhandene(self.k)), 3)
        kopie = dbm.verbinde(ziel, nur_lesen=True)
        self.assertEqual(kopie.execute("SELECT COUNT(*) FROM preis_stunde").fetchone()[0], 7107)
        self.assertEqual(preisdatei.baue_datei(kopie, 1), self.b1)
        kopie.close()

    def test_speicher_hochrechnung(self):
        self.nimm(self.b1, hilfe.DL_1 + 200)
        with self.con:
            self.assertTrue(abfragen.merke_groesse(self.con, self.k, 100))
            self.assertFalse(abfragen.merke_groesse(self.con, self.k, 200))
            self.con.execute("INSERT INTO groesse VALUES (300, (SELECT db_bytes FROM groesse)+4*340000, 5)")
        sp = abfragen.speicher(self.con, self.k)
        self.assertEqual(round(sp["zuwachs_je_stand"]), 340000)
        self.assertEqual(round(sp["hochrechnung_mb_je_monat"]), 245)


if __name__ == "__main__":
    unittest.main()
