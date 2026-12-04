"""Seite Einrichtung im Sammler (Welle 6, Einrichtung fuer Laien): die Knoepfe "Addon installieren / aktualisieren", "Jetzt nach
neuer Fassung suchen" und die Wahl "Wofuer nutzt du GROB?", dazu derselbe Suchpunkt im Symbol im Infobereich, die Hinweise nach
Installationsart (konfig.installiert) und B.ZeigeAdresse im Addon.

Kein Test schreibt in Robs Spielordner: Gespielt wird in einem nachgebauten Spielordner unter tests\\tmp, das Addon kommt aus einer
Momentaufnahme (hilfe.addon_momentaufnahme). Kein Test geht ins Netz (netz.TRANSPORT ist eine Attrappe), liest die echte
Prozessliste (addon_installation._wow_laeuft ist ersetzt) oder sucht auf echten Laufwerken (einrichtung.orte_wow ist ersetzt).
"""

import http.client
import json
import re
import shutil
import sys
import threading
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from handel import addon_installation as ai, begruessung, einrichtung, konfig as konfigm, netz, tray, updatepruefung
from handel.fenster import einrichtungseiten as es, karten, server as hauptserver
from handel.daten import db as dbm
from tests import hilfe
from tests.test_einrichtung import baue_spiel

PROJEKT = Path(__file__).resolve().parent.parent
ECHT_WOW_LAEUFT = ai._wow_laeuft          # vor dem Ersetzen in Basis gemerkt
TAG = "https://github.com/r0bstercode/GROB/releases/tag/v"


class Netz:
    """Spielt GitHub (wie tests.test_updatepruefung.Attrappe)."""

    def __init__(self, antwort=None):
        self.anfragen = []
        self.antwort = antwort or (302, {"Location": TAG + "99.0.0"}, b"")

    def __call__(self, url, zeitlimit):
        self.anfragen.append(url)
        assert url == netz.UPDATE_ADRESSE, url
        if isinstance(self.antwort, Exception):
            raise self.antwort
        return self.antwort


class Basis(unittest.TestCase):
    """Nachgebauter Spielordner, eigene Datenbank, eigene einstellungen.toml; Netz, Prozessliste und Laufwerkssuche ersetzt."""

    def setUp(self):
        self.ordner = hilfe.neuer_ordner("einr_knoepfe")
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.wow = baue_spiel(self.ordner / "D")
        self.quelle = hilfe.addon_momentaufnahme(self, self.ordner)
        self.daten = self.ordner / "programm" / "daten"
        self.daten.mkdir(parents=True)
        self.k = self.konfig()
        con = dbm.oeffne(self.k.db_pfad)
        con.close()
        self.wow_laeuft = False
        p = mock.patch.object(ai, "_wow_laeuft", lambda: self.wow_laeuft)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(einrichtung, "orte_wow", return_value=[(self.ordner / "D" / "World of Warcraft", "Test")])
        p.start()
        self.addCleanup(p.stop)
        self.netz = Netz()
        alt = (netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND)
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = self.netz, lambda s: None, 0.0
        self.addCleanup(self._netz_zurueck, alt)
        updatepruefung._versucht[0] = 0

    def _netz_zurueck(self, alt):
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = alt
        updatepruefung._versucht[0] = 0

    def konfig(self, zusatz=""):
        return konfigm.aus_text(hilfe.grund_text(str(self.wow), "KONTO") + zusatz, self.ordner / "programm" / "einstellungen.toml", self.daten)

    @property
    def addon(self):
        return self.wow / "Interface" / "AddOns" / "RobsHandel"


# ---------------------------------------------------------------------------
# Kopierschritt fuer die Seite
# ---------------------------------------------------------------------------

class AddonStand(Basis):
    def test_frisch_neustart_und_dann_nichts(self):
        st = ai.stand(self.k)
        self.assertEqual((st["installiert"], st["programm"], st["art"]), (None, ai.toc_version(self.quelle), "neustart"))
        self.assertTrue(st["zu_tun"])
        self.assertFalse(self.addon.exists())                                     # ansehen kopiert nichts
        erg = ai.aktualisiere(self.k)
        self.assertEqual(erg["art"], "neustart")
        self.assertGreater(erg["kopiert"], 3)
        self.assertTrue((self.addon / "RobsHandel.toc").is_file())
        self.assertTrue((self.wow / "Interface" / "AddOns" / "RobsHandelDaten" / "Daten.lua").is_file())
        st = ai.stand(self.k)
        self.assertEqual((st["installiert"], st["art"], st["zu_tun"]), (ai.toc_version(self.quelle), "nichts", False))
        self.assertEqual(ai.aktualisiere(self.k)["art"], "nichts")

    def test_wow_laeuft_neue_dateien_kopiert_nichts(self):
        self.wow_laeuft = True
        self.assertEqual(ai.stand(self.k)["art"], "wow_beenden")
        erg = ai.aktualisiere(self.k)
        self.assertEqual((erg["art"], erg["kopiert"]), ("wow_beenden", 0))
        self.assertFalse(self.addon.exists())
        self.assertFalse((self.daten / "addon_installation.json").exists())

    def test_nur_geaenderte_datei_reload_auch_wenn_wow_laeuft(self):
        ai.aktualisiere(self.k)
        name = next(n for n in ai.toc_dateien(self.quelle) if n.endswith(".lua") and n != ai.DATEN)
        with open(self.quelle / name, "a", encoding="utf8") as f:
            f.write("\n-- geaendert im Test\n")
        self.wow_laeuft = True
        st = ai.stand(self.k)
        self.assertEqual(st["art"], "reload")
        self.assertEqual([n for n, _ in st["plan"]["kopieren"]], [name])
        erg = ai.aktualisiere(self.k)
        self.assertEqual((erg["art"], erg["kopiert"]), ("reload", 1))
        self.assertIn("geaendert im Test", (self.addon / name).read_text(encoding="utf8"))

    def test_doppelklick_ein_lauf_zugleich(self):
        """Zwei gleichzeitige Klicks: Der zweite wartet auf den ersten und meldet dann den echten Stand ("nichts")."""
        echt = ai.installiere

        def langsam(*a, **kw):
            time.sleep(0.3)
            return echt(*a, **kw)
        ergebnisse = []
        with mock.patch.object(ai, "installiere", langsam):
            faeden = [threading.Thread(target=lambda: ergebnisse.append(ai.aktualisiere(self.k))) for _ in range(2)]
            for f in faeden:
                f.start()
            for f in faeden:
                f.join(20)
        self.assertEqual(sorted(e["art"] for e in ergebnisse), ["neustart", "nichts"])
        liste = json.loads((self.daten / "addon_installation.json").read_text(encoding="utf8"))
        self.assertEqual(len(liste), 1)                                           # genau ein Kopierlauf
        self.assertFalse((self.daten / "addon_installation.json.neu").exists())

    def test_zweiter_klick_ohne_warten_meldet_laeuft(self):
        self.assertTrue(ai._kopier_sperre.acquire(timeout=5))
        try:
            self.assertEqual(ai.aktualisiere(self.k, warte=0.01)["art"], "laeuft")
        finally:
            ai._kopier_sperre.release()
        self.assertFalse(self.addon.exists())
        self.assertIn("läuft gerade", es.MELDUNG["addon_laeuft"][2])

    def test_wow_unbekannt_sperrt_neue_dateien_ehrlich(self):
        self.wow_laeuft = None                                                    # Prozessliste nicht lesbar
        self.assertEqual(ai.stand(self.k)["art"], "wow_unklar")
        erg = ai.aktualisiere(self.k)
        self.assertEqual((erg["art"], erg["kopiert"]), ("wow_unklar", 0))
        self.assertFalse(self.addon.exists())
        self.assertIn("nicht feststellen, ob WoW läuft", es._addon_abschnitt(self.k, "tok"))
        self.assertEqual(es.verarbeite(None, self.k, "/einrichtung/addon", {}, 1796400000), "/einrichtung?m=addon_unklar#addon")
        self.assertIn("Ich kann nicht feststellen, ob WoW läuft", es.MELDUNG["addon_unklar"][2])

    def test_prozessliste_nicht_lesbar_gibt_none(self):
        import ctypes
        with mock.patch.object(ctypes, "WinDLL", side_effect=OSError("nein"), create=True):
            self.assertIsNone(ECHT_WOW_LAEUFT())

    def test_alte_daten_lua_wartet_auf_geschlossenes_spiel(self):
        """Echter Fall (Installation bis 0.25.x, oder ein Kopierlauf bei laufendem Spiel): Daten.lua liegt noch im Addon-Ordner,
        der Datenordner ist schon da und aktuell. Bei laufendem Spiel gibt es nichts zu kopieren, die Meldung sagt das aber
        ehrlich; bei geschlossenem Spiel raeumt der Knopf sie weg."""
        ai.aktualisiere(self.k)
        neu = self.wow / "Interface" / "AddOns" / "RobsHandelDaten" / "Daten.lua"
        alt = self.addon / "Daten.lua"
        alt.write_bytes(neu.read_bytes())                                        # gleicher Inhalt: keine Uebernahme noetig
        self.wow_laeuft = True
        st = ai.stand(self.k)
        self.assertEqual((st["art"], st["alte_daten_wartet"], st["plan"]["daten_uebernehmen"]), ("nichts", True, False))
        self.assertIn("alte Datei Daten.lua", es._addon_abschnitt(self.k, "tok"))
        self.assertEqual(es.verarbeite(None, self.k, "/einrichtung/addon", {}, 1796400000), "/einrichtung?m=addon_alt#addon")
        self.assertTrue(alt.is_file())
        self.wow_laeuft = False
        self.assertEqual(ai.stand(self.k)["art"], "reload")
        erg = ai.aktualisiere(self.k)
        self.assertEqual((erg["art"], erg["alte_daten_bleibt"]), ("reload", False))
        self.assertFalse(alt.exists())
        self.assertEqual(ai.stand(self.k)["art"], "nichts")

    def test_fremdes_im_zielordner_fehler(self):
        self.addon.mkdir(parents=True)
        (self.addon / "fremd.txt").write_text("x", encoding="utf8")
        st = ai.stand(self.k)
        self.assertEqual(st["art"], "fehler")
        self.assertIn("fremd.txt", st["plan"]["fehler"])
        erg = ai.aktualisiere(self.k)
        self.assertEqual(erg["art"], "fehler")
        self.assertEqual(sorted(p.name for p in self.addon.iterdir()), ["fremd.txt"])


# ---------------------------------------------------------------------------
# Seite und Server
# ---------------------------------------------------------------------------

class Seite(Basis):
    def setUp(self):
        super().setUp()
        self.server = hauptserver.starte(self.k, port=0)
        self.addCleanup(self._stopp)
        self.port = self.server.server_address[1]

    def _stopp(self):
        self.server.shutdown()
        self.server.server_close()

    def hole(self, pfad="/einrichtung"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request("GET", pfad, headers={"Host": "127.0.0.1:%d" % self.port})
        r = c.getresponse()
        text = r.read().decode("utf8")
        c.close()
        self.assertEqual(r.status, 200, text[-800:])
        return text

    def sende(self, pfad, felder=None, token=None, origin=None):
        felder = dict(felder or {})
        felder["token"] = self.server.token if token is None else token
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        kopf = {"Host": "127.0.0.1:%d" % self.port, "Content-Type": "application/x-www-form-urlencoded"}
        if origin:
            kopf["Origin"] = origin
        c.request("POST", pfad, urllib.parse.urlencode(felder), kopf)
        r = c.getresponse()
        r.read()
        c.close()
        return r.status, r.getheader("Location")

    def test_addon_knopf(self):
        html = self.hole()
        self.assertIn(es.ADDON_KNOPF, html)
        self.assertIn("Im Spiel: <b>nicht installiert</b>", html)
        self.assertIn("Was kopiert würde", html)
        self.assertIn("WoW ganz neu starten", html)
        self.assertIn("action='/einrichtung/addon'", html)
        self.assertNotIn("RobsHandel.toc", html)                                   # sichtbar heisst es GROB
        # Schutz: falsches Token, fremde Herkunft -> nichts kopiert
        self.assertEqual(self.sende("/einrichtung/addon", token="falsch")[0], 403)
        self.assertEqual(self.sende("/einrichtung/addon", origin="http://evil.example")[0], 403)
        self.assertFalse(self.addon.exists())
        # WoW laeuft, neue Dateien: erst WoW beenden
        self.wow_laeuft = True
        self.assertIn("erst WoW beenden", self.hole())
        self.assertEqual(self.sende("/einrichtung/addon"), (303, "/einrichtung?m=addon_wow#addon"))
        self.assertFalse(self.addon.exists())
        self.assertIn("Erst WoW ganz beenden", self.hole("/einrichtung?m=addon_wow"))
        # WoW zu: kopiert, neu starten
        self.wow_laeuft = False
        self.assertEqual(self.sende("/einrichtung/addon"), (303, "/einrichtung?m=addon_neustart#addon"))
        self.assertTrue((self.addon / "RobsHandel.toc").is_file())
        html = self.hole("/einrichtung?m=addon_neustart")
        self.assertIn("Kopiert. Es sind neue Dateien dazugekommen", html)
        self.assertIn("Im Spiel: <b>Fassung %s</b>" % ai.toc_version(self.quelle), html)
        self.assertIn("es gibt nichts zu kopieren", html)
        # noch einmal: nichts zu tun
        self.assertEqual(self.sende("/einrichtung/addon"), (303, "/einrichtung?m=addon_nichts#addon"))
        # eine geaenderte Datei: /reload genuegt
        name = next(n for n in ai.toc_dateien(self.quelle) if n.endswith(".lua") and n != ai.DATEN)
        with open(self.quelle / name, "a", encoding="utf8") as f:
            f.write("\n-- neu\n")
        self.assertIn("Danach genügt im Spiel /reload", self.hole())
        self.assertEqual(self.sende("/einrichtung/addon"), (303, "/einrichtung?m=addon_reload#addon"))
        self.assertIn("Im Spiel /reload eingeben", self.hole("/einrichtung?m=addon_reload"))

    def test_meldung_nur_aus_fester_liste(self):
        html = self.hole("/einrichtung?m=%3Cscript%3Ealert(1)%3C/script%3E")
        self.assertNotIn("<script>alert", html)
        self.assertNotIn("hinweis meldung", html)

    def test_fassung_suchen_neu_dann_zu_oft(self):
        html = self.hole()
        self.assertIn(es.FASSUNG_KNOPF, html)
        self.assertIn("Noch nicht nachgesehen", html)
        self.assertEqual(self.netz.anfragen, [])                                   # ansehen fragt nicht
        self.assertEqual(self.sende("/einrichtung/fassung"), (303, "/einrichtung?m=fassung#fassung"))
        self.assertEqual(len(self.netz.anfragen), 1)
        html = self.hole("/einrichtung?m=fassung")
        self.assertIn("Neue Fassung 99.0.0", html)
        self.assertIn(updatepruefung.DOWNLOAD, html)
        self.assertIn("Herunterladen", html)
        self.assertIn("Neue Fassung 99.0.0 ist da", self.hole("/"))               # der Kopf der Uebersicht kennt sie jetzt auch
        # gleich noch einmal: hoechstens einmal je Minute
        self.assertEqual(self.sende("/einrichtung/fassung"), (303, "/einrichtung?m=fassung_zu_oft#fassung"))
        self.assertEqual(len(self.netz.anfragen), 1)
        self.assertIn("In einer Minute geht es wieder", self.hole("/einrichtung?m=fassung_zu_oft"))

    def test_fassung_aktuell_und_nicht_erreichbar(self):
        eigene = updatepruefung.eigene_fassung()
        self.netz.antwort = (302, {"Location": TAG + eigene}, b"")
        self.sende("/einrichtung/fassung")
        self.assertIn("Du hast die neueste Fassung %s." % eigene, self.hole())
        updatepruefung._versucht[0] = 0
        con = dbm.verbinde(self.k.db_pfad)
        with con:
            con.execute("DELETE FROM meta WHERE schluessel=?", (updatepruefung.META,))
        con.close()
        self.netz.antwort = OSError("kein Netz")
        self.assertEqual(self.sende("/einrichtung/fassung"), (303, "/einrichtung?m=fassung#fassung"))
        self.assertIn("GitHub nicht erreichbar", self.hole())

    def test_zweck_speichern(self):
        html = self.hole()
        self.assertIn("Wofür nutzt du GROB?", html)
        self.assertIn("Noch nicht gewählt", html)
        self.assertIn("blendet diese Seite den Handelsteil aus", html)
        self.assertEqual(self.sende("/einrichtung/zweck", {"zweck": "alles"}), (303, "/einrichtung#zweck"))     # Unbekanntes: nichts
        self.assertIn("Noch nicht gewählt", self.hole())
        self.assertEqual(self.sende("/einrichtung/zweck", {"zweck": "ordnung"}), (303, "/einrichtung?m=zweck_ok#zweck"))
        html = self.hole("/einrichtung?m=zweck_ok")
        self.assertIn("Gilt: <b>Ordnung (AH-Besuch, Raidkorb, Einkaufspreise)</b>", html)
        self.assertIn("hier auf dieser Seite", html)
        self.assertIn("Gespeichert.", html)
        self.assertIn("<option value='ordnung' selected>", html)

    def test_schalter_aus_kein_knopf_kein_abruf(self):
        self.server.konfig = self.konfig("[schalter]\nupdate_pruefung = false\n")
        html = self.hole()
        self.assertNotIn(es.FASSUNG_KNOPF, html)
        self.assertEqual(self.sende("/einrichtung/fassung"), (303, "/einrichtung?m=fassung_aus#fassung"))
        self.assertEqual(self.netz.anfragen, [])


class Zweck(Basis):
    def test_juengere_wahl_gilt(self):
        spiel = {"zweck": "handel", "zweck_zeit": 200}
        self.assertIsNone(begruessung.wirksamer_zweck(None, None))
        self.assertEqual(begruessung.wirksamer_zweck(spiel, None)["quelle"], "spiel")
        self.assertEqual(begruessung.wirksamer_zweck(spiel, {"zweck": "ordnung", "zeit": 100})["zweck"], "handel")
        self.assertEqual(begruessung.wirksamer_zweck(spiel, {"zweck": "ordnung", "zeit": 300})["zweck"], "ordnung")
        self.assertEqual(begruessung.wirksamer_zweck(spiel, {"zweck": "ordnung", "zeit": 200})["quelle"], "seite")
        self.assertEqual(begruessung.wirksamer_zweck({"zweck": "handel"}, {"zweck": "ordnung", "zeit": 1})["zweck"], "ordnung")

    def test_aus_dem_spiel_und_gemerkt(self):
        sv = self.wow / "WTF" / "Account" / "KONTO" / "SavedVariables" / "RobsHandel.lua"
        sv.write_text('RobsHandelDB = {\n["begruessung"] = {\n["zweck"] = "handel",\n["zweckZeit"] = 1796400000,\n},\n}\n', encoding="utf8")
        self.assertEqual(begruessung.vorschlag(self.k.sv_ordner)["zweck_zeit"], 1796400000)
        con = dbm.verbinde(self.k.db_pfad)
        self.addCleanup(con.close)
        html = es._zweck_abschnitt(self.k, con, "tok")
        self.assertIn("Ordnung und Handels-Empfehlungen", html)
        self.assertIn("im Spiel bei der Begrüßung", html)
        begruessung.merke_zweck(con, "ordnung", 1796400100)
        self.assertEqual(begruessung.gemerkter_zweck(con), {"zweck": "ordnung", "zeit": 1796400100})
        self.assertIn("hier auf dieser Seite", es._zweck_abschnitt(self.k, con, "tok"))
        with self.assertRaises(ValueError):
            begruessung.merke_zweck(con, "alles", 1)
        self.assertNotIn("<form", es._zweck_abschnitt(self.k, con, None))         # ohne Token kein Formular


# ---------------------------------------------------------------------------
# Update-Pruefung von Hand und Symbol im Infobereich
# ---------------------------------------------------------------------------

class VonHand(Basis):
    def test_ergebnisse(self):
        con = dbm.verbinde(self.k.db_pfad)
        self.addCleanup(con.close)
        T = 1796400000
        erg = updatepruefung.pruefe_jetzt(con, self.k, T)
        self.assertEqual((erg["art"], erg["fassung"]), ("neu", "99.0.0"))
        self.assertEqual(updatepruefung.pruefe_jetzt(con, self.k, T + 59)["art"], "zu_oft")
        self.assertEqual(updatepruefung.pruefe_jetzt(con, self.k, T + 60)["art"], "neu")
        self.assertEqual(len(self.netz.anfragen), 2)
        self.assertFalse(updatepruefung.faellig(con, self.k, T + 61))              # die taegliche Pruefung wartet dann 24 Stunden
        aus = self.konfig("[schalter]\nupdate_pruefung = false\n")
        self.assertEqual(updatepruefung.pruefe_jetzt(con, aus, T + 999)["art"], "aus")
        self.assertEqual(len(self.netz.anfragen), 2)
        self.assertEqual(updatepruefung.ergebnis_text({"art": "aktuell", "eigene": "0.38.0"}), "Du hast die neueste Fassung 0.38.0.")
        self.assertIn("GitHub nicht erreichbar", updatepruefung.ergebnis_text({"art": "fehler"}))
        self.assertIn("Neue Fassung 99.0.0", updatepruefung.ergebnis_text(erg))

    def test_symbol_menue_und_suche(self):
        self.assertNotIn(tray.FASSUNG, [b for b, _ in tray.menue(None, 0)])
        zeilen = tray.menue(None, 0, fassung=True)
        self.assertIn((tray.FASSUNG, "Jetzt nach neuer Fassung suchen"), zeilen)
        self.assertIn((tray.EINRICHTUNG, "Einrichtung öffnen"), zeilen)
        self.assertNotIn(tray.EINRICHTUNG, [b for b, _ in tray.menue(None, 0, seite=False)])
        self.assertEqual(zeilen[-1][0], tray.BEENDEN)
        s = tray.Symbol(self.k, beenden=lambda: None, port=None, fassung_suchen=lambda: {"art": "aktuell", "eigene": "0.38.0"})
        self.assertTrue(s._mit_fassung())
        f = s._fuehre_aus(tray.FASSUNG)
        f.join(5)
        self.assertEqual(s.ergebnisse["fassung"], "Du hast die neueste Fassung 0.38.0.")
        s = tray.Symbol(self.k, beenden=lambda: None, port=None, fassung_suchen=mock.Mock(side_effect=RuntimeError("x")))
        with mock.patch("handel.protokoll.fehler"):
            s._fuehre_aus(tray.FASSUNG).join(5)
        self.assertIn("ging nicht", s.ergebnisse["fassung"])
        self.assertFalse(tray.Symbol(self.konfig("[schalter]\nupdate_pruefung = false\n"), lambda: None, None)._mit_fassung())


# ---------------------------------------------------------------------------
# Hinweise nach Installationsart
# ---------------------------------------------------------------------------

class Installationsart(unittest.TestCase):
    def gebaut(self):
        p = mock.patch.object(sys, "frozen", True, create=True)
        p.start()
        self.addCleanup(p.stop)

    def test_quelltext(self):
        self.assertFalse(konfigm.installiert())
        self.assertIs(karten.konfigm, konfigm)                                   # eine Quelle fuer die Installationsart
        self.assertEqual(konfigm.fehlt_text(), konfigm.FEHLT_TEXT)
        self.assertEqual(konfigm.befehl("einrichten"), "„python -m handel einrichten“")
        self.assertEqual(einrichtung.weiter_text(), "Start.cmd doppelklicken.")

    def test_gebaut_ohne_entwicklerbefehle(self):
        self.gebaut()
        self.assertTrue(konfigm.installiert())
        texte = [konfigm.fehlt_text(), einrichtung.weiter_text(), konfigm.befehl("einrichten")]
        for text in (re.sub(r"(?m)^realm = .*\n", "", hilfe.grund_text()),):           # Markt fehlt
            with self.assertRaises(konfigm.KonfigFehler) as f:
                konfigm.aus_text(text)
            texte.append(str(f.exception))
        with self.assertRaises(konfigm.KonfigFehlt) as f:
            konfigm.lade(PROJEKT / "tests" / "tmp" / "gibt_es_nicht" / "einstellungen.toml")
        texte.append(str(f.exception))
        for t in texte:
            for verboten in ("python -m", "Start.cmd", "Addon-installieren.cmd", "Projektordner"):
                self.assertNotIn(verboten, t, t)
        self.assertIn("Startmenü", konfigm.fehlt_text())
        self.assertIn("Seite Einrichtung", texte[3])

    def test_kopf_hinweis_zeigt_den_knopf(self):
        con, k, ordner = hilfe.neue_db("einr_kopf")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        from handel import kopfdaten
        with mock.patch.object(kopfdaten, "versionen", return_value={"programm": "0.38.0", "addon": "0.38.0", "installiert": "0.30.0",
                                                                     "passt": False}):
            html = karten._block_kopf(con, k, 1796400000)
            self.assertIn("href='/einrichtung#addon'", html)
            self.assertIn(">Einrichtung</a>", html)                               # der Weg zur Seite steht immer im Kopf
            self.assertIn(es.ADDON_KNOPF, html)
            self.assertIn("python -m handel addon installieren", html)            # aus dem Quelltext zusaetzlich der Befehl
            self.gebaut()
            html = karten._block_kopf(con, k, 1796400000)
            self.assertIn(es.ADDON_KNOPF, html)
            self.assertNotIn("python -m", html)
            self.assertNotIn("Projektordner", html)


class Addon(unittest.TestCase):
    def test_zeige_adresse(self):
        text = (PROJEKT / "addon" / "RobsHandel" / "GrobBegruessung.lua").read_text(encoding="utf8")
        self.assertRegex(text, r"function B\.ZeigeAdresse\(\)\s+return B\.Zeige\(SEITEN\)\s+end")
        self.assertRegex(text, r"local SEITEN = 4\b")


if __name__ == "__main__":
    unittest.main()
