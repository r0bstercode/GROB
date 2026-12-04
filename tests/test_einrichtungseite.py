"""Einrichtung im Programmfenster (IN2) und Programmsymbol (S19).

Gebaute Spielordner unter tests\\tmp, eigene einstellungen.toml je Test, eigener Server auf einem freien Port von 127.0.0.1. Kein
Test liest Registry oder echte Laufwerke, keiner schreibt Robs einstellungen.toml, keiner oeffnet ein Fenster, startet einen
Prozess oder geht ins Netz. Das Addon wird nur in einen nachgebauten Spielordner kopiert.
"""

import http.client
import importlib.util
import io
import re
import shutil
import struct
import unittest
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from handel import __main__ as hauptm
from handel import einrichtung, konfig as konfigm, programmfenster as pf, tray
from handel.fenster import einrichtungseiten as es, server as hauptserver
from tests import hilfe
from tests.test_einrichtung import baue_spiel

PROJEKT = Path(__file__).resolve().parent.parent
ECHT_BATTLENET = einrichtung._battlenet_orte          # vor dem Sperren in Basis gemerkt; bekommt im Test immer eine eigene Datei


def _zeichner():
    spec = importlib.util.spec_from_file_location("zeichne_symbol", PROJEKT / "bau" / "zeichne_symbol.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Basis(unittest.TestCase):
    """Registry, Battle.net-Liste und Laufwerke sind gesperrt: Die Suche bekommt immer ausdruecklich ihre Orte."""

    def setUp(self):
        self.ordner = hilfe.neuer_ordner("einrichtungseite")
        self.addCleanup(shutil.rmtree, self.ordner, True)

        def verboten(*a):
            raise AssertionError("Test darf weder Registry noch Battle.net noch echte Laufwerke lesen")
        for name in ("_registry_orte", "_laufwerke", "_battlenet_orte"):
            p = mock.patch.object(einrichtung, name, verboten)
            p.start()
            self.addCleanup(p.stop)
        self.pfad = self.ordner / "programm" / "einstellungen.toml"
        self.daten = self.ordner / "programm" / "daten"

    def orte(self, *namen):
        return [(self.ordner / n / "World of Warcraft", "gefunden am üblichen Installationsort") for n in namen]

    def einr(self, **kw):
        kw.setdefault("orte", self.orte("D"))
        return es.Einrichtung(pfad=self.pfad, daten=self.daten, **kw)


# ---------------------------------------------------------------------------
# Bausteine in einrichtung.py
# ---------------------------------------------------------------------------

class Reserve(unittest.TestCase):
    def test_schluessel_steht_an_einer_stelle(self):
        self.assertEqual(einrichtung.RESERVE, ("budget", "eiserne_reserve_kupfer"))

    def test_ersetzen_einfuegen_anhaengen(self):
        mit = "[pfade]\nwow = 'x'\n[budget]\neiserne_reserve_kupfer = 0\nberufe_kupfer = 0\n"
        t = einrichtung.setze_reserve(hilfe.grund_text() + "[budget]\neiserne_reserve_kupfer = 0\n", 500000)
        self.assertIn("eiserne_reserve_kupfer = 500000", t)
        self.assertEqual(t.count("eiserne_reserve_kupfer ="), 1)
        t = einrichtung.setze_reserve(hilfe.grund_text() + "[budget]\nberufe_kupfer = 0\n", 70000)          # ohne Zeile: unter den Kopf
        self.assertRegex(t, r"\[budget\]\neiserne_reserve_kupfer = 70000 ")
        t = einrichtung.setze_reserve(hilfe.grund_text(), 0)                                               # ohne Abschnitt: ans Ende
        self.assertTrue(t.rstrip().splitlines()[-1].startswith("eiserne_reserve_kupfer = 0"))
        self.assertEqual(konfigm.aus_text(t)["budget"]["eiserne_reserve_kupfer"], 0)
        for falsch in (-1, True, 1.5, 10 ** 11):
            with self.assertRaises(konfigm.KonfigFehler):
                einrichtung.setze_reserve(mit, falsch)

    def test_eingabe_in_gold(self):
        self.assertEqual([einrichtung.reserve_aus(x) for x in ("", "0", "50", "12,5", "1.000g", "3g 50s")],
                         [0, 0, 500000, 125000, 10000000, 35000])
        with self.assertRaises(ValueError):
            einrichtung.reserve_aus("viel")

    def test_vorlage_und_neue_datei(self):
        v = {k: {"wert": w, "herkunft": "Test"} for k, w in (("pfade.wow", "C:/x"), ("pfade.account", "A"), ("markt.realm", "PvP-Horde"),
                                                              ("markt.region", "Forever-EU"), ("markt.tsm_realm", "PvP"))}
        t = einrichtung.setze_reserve(einrichtung.baue_text(v), 250000)
        self.assertEqual(konfigm.aus_text(t)["budget"]["eiserne_reserve_kupfer"], 250000)
        self.assertEqual(t.count("eiserne_reserve_kupfer ="), 1)


class Suche(Basis):
    def test_ordner_angeben(self):
        wow = baue_spiel(self.ordner / "E")
        (wow / "Wow.exe").write_bytes(b"")
        for eingabe in (wow.parent, wow, wow / "Wow.exe", wow / "WTF" / "Account", '"%s"' % wow.parent, "  %s  " % wow):
            self.assertEqual(einrichtung.normiere_wow(eingabe), str(wow), eingabe)
        for eingabe in ("", None, self.ordner, self.ordner / "gibt_es_nicht"):
            self.assertIsNone(einrichtung.normiere_wow(eingabe), eingabe)

    def test_battlenet_liste(self):
        db = self.ordner / "product.db"
        db.write_bytes(b"\x0a\x12wow_forever\x12\x2bC:/Program Files (x86)/World of Warcraft\x1a\x02en"
                       b"\x00\x05D:\\Spiele\\World of Warcraft\x00E:/World of Warcraft Backup/x\x00")
        orte = [str(p) for p, _ in ECHT_BATTLENET(db)]
        self.assertEqual(orte, [str(Path("C:/Program Files (x86)/World of Warcraft")), str(Path("D:/Spiele/World of Warcraft"))])
        self.assertEqual(ECHT_BATTLENET(self.ordner / "fehlt.db"), [])

    def test_auswahl_leitet_markt_und_haus_ab(self):
        baue_spiel(self.ordner / "D", tsm=False, appdata=False)
        v = einrichtung.vorschlag(self.orte("D"))
        self.assertIsNone(v["markt.tsm_realm"]["wert"])
        einrichtung.waehle(v, realm="PvP", fraktion="Alliance")
        self.assertEqual((v["markt.tsm_realm"]["wert"], v["fraktion"]["wert"], v["markt.realm"]["wert"]), ("PvP", "Alliance", "PvP-Alliance"))
        self.assertEqual((v["quellen.ruleset"]["wert"], v["quellen.haus"]["wert"], v["markt_schluessel"]["wert"]), (2, 110, 18))
        self.assertEqual(einrichtung.fehlende(v), [])

    def test_addon_lage(self):
        wow = baue_spiel(self.ordner / "D")
        lage = einrichtung.addon_lage(wow)
        self.assertEqual((lage["da"], lage["ordner_da"], lage["addons_da"]), (False, False, True))
        (wow / "Interface" / "AddOns" / "RobsHandel").mkdir()
        (wow / "Interface" / "AddOns" / "RobsHandel" / "RobsHandel.toc").write_text("## Version: 9.9.9\n", encoding="utf8")
        lage = einrichtung.addon_lage(wow)
        self.assertEqual((lage["da"], lage["version"]), (True, "9.9.9"))


# ---------------------------------------------------------------------------
# Seite und Eingaben ueber den eigenen Server
# ---------------------------------------------------------------------------

class Server(Basis):
    def setUp(self):
        super().setUp()
        self.server = None

    def tearDown(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()

    def starte(self, einr):
        self.einr = einr
        self.server = es.starte(einr)
        self.port = self.server.server_address[1]
        return einr

    def hole(self, pfad="/einrichtung", host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request("GET", pfad, headers={"Host": host or "127.0.0.1:%d" % self.port})
        r = c.getresponse()
        text = r.read().decode("utf8")
        c.close()
        return r.status, text, dict(r.getheaders())

    def sende(self, pfad, felder, token=None, origin=None):
        felder = dict(felder)
        felder.setdefault("token", self.einr.token if token is None else token)
        daten = urllib.parse.urlencode(felder)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        kopf = {"Host": "127.0.0.1:%d" % self.port, "Content-Type": "application/x-www-form-urlencoded"}
        if origin:
            kopf["Origin"] = origin
        c.request("POST", pfad, daten, kopf)
        r = c.getresponse()
        r.read()
        c.close()
        return r.status, r.getheader("Location")

    def test_erster_start_gefunden_und_loslegen(self):
        wow = baue_spiel(self.ordner / "D")
        self.starte(self.einr())
        code, html, kopf = self.hole()
        self.assertEqual(code, 200)
        self.assertNotIn("<script", html)
        self.assertIn("default-src 'none'", kopf["Content-Security-Policy"])
        self.assertIn("WoW Forever gefunden", html)
        self.assertIn("GROB-Addon fehlt", html)
        self.assertIn("Account KONTO", html)
        self.assertIn("Test Eins", html)
        self.assertIn("name='reserve' value='0'", html)
        self.assertIn("name='addon' value='1' checked", html)
        self.assertNotIn("name='autostart' value='1' checked", html)            # Autostart: Voreinstellung aus
        self.assertNotIn("RobsHandel", html)                                     # sichtbar heisst es GROB
        self.assertEqual(self.hole("/irgendwas")[0], 302)
        self.assertEqual(self.hole(host="evil.example")[0], 403)
        # ohne Token, mit fremder Herkunft: nichts geschieht
        self.assertEqual(self.sende("/einrichtung/los", {"reserve": "5"}, token="falsch")[0], 403)
        self.assertEqual(self.sende("/einrichtung/los", {"reserve": "5"}, origin="http://evil.example")[0], 403)
        self.assertFalse(self.pfad.exists())
        # falsche Reserve: Meldung, nichts geschrieben
        self.assertEqual(self.sende("/einrichtung/los", {"realm": "PvP", "fraktion": "Horde", "reserve": "viel"}), (303, "/einrichtung"))
        self.assertFalse(self.pfad.exists())
        html = self.hole()[1]
        self.assertIn("ist kein Betrag", html)
        self.assertIn("value='viel'", html)
        self.assertNotIn("ist kein Betrag", self.hole()[1])                     # die Meldung kommt einmal
        # Loslegen
        self.assertEqual(self.sende("/einrichtung/los", {"realm": "PvP", "fraktion": "Horde", "reserve": "50", "addon": "1"}),
                         (303, "/einrichtung/fertig"))
        k = konfigm.lade(self.pfad)
        self.assertEqual(k["budget"]["eiserne_reserve_kupfer"], 500000)
        self.assertEqual((k["pfade"]["wow"], k["pfade"]["account"], k["markt"]["realm"]), (str(wow), "KONTO", "PvP-Horde"))
        self.assertIn("Angelegt mit der Einrichtung im Programmfenster", self.pfad.read_text(encoding="utf8"))
        self.assertIsNotNone(self.einr.konfig)
        self.assertEqual(self.einr.konfig.daten, self.daten)
        # Addon kopiert (nur weil es fehlte), mit Datenordner
        self.assertTrue((wow / "Interface" / "AddOns" / "RobsHandel" / "RobsHandel.toc").is_file())
        self.assertTrue((wow / "Interface" / "AddOns" / "RobsHandelDaten" / "Daten.lua").is_file())
        self.assertTrue((self.daten / "addon_installation.json").is_file())
        code, html, _ = self.hole("/einrichtung/fertig")
        self.assertIn("Fertig", html)
        self.assertIn("GROB-Addon installiert", html)
        self.assertIn("50g 00s", html)
        self.assertIn("http://127.0.0.1:8765/", html)                           # ohne Fenster: Link zur Uebersicht
        self.assertIn("Fertig", self.hole("/einrichtung")[1])                    # danach bleibt es bei "Fertig"
        # ein zweites Loslegen aendert nichts
        vorher = self.pfad.read_bytes()
        self.assertEqual(self.sende("/einrichtung/los", {"realm": "Normal", "fraktion": "Alliance", "reserve": "1"}), (303, "/einrichtung/fertig"))
        self.assertEqual(self.pfad.read_bytes(), vorher)
        self.assertFalse(self.einr.weiter)
        self.sende("/einrichtung/weiter", {})
        self.assertTrue(self.einr.weiter)

    def test_vorhandenes_addon_bleibt_unberuehrt(self):
        wow = baue_spiel(self.ordner / "D")
        addon = wow / "Interface" / "AddOns" / "RobsHandel"
        addon.mkdir()
        (addon / "RobsHandel.toc").write_text("## Version: 0.1.0\n", encoding="utf8")
        self.starte(self.einr())
        html = self.hole()[1]
        self.assertIn("GROB-Addon gefunden (Fassung 0.1.0)", html)
        self.assertNotIn("name='addon'", html)
        self.sende("/einrichtung/los", {"realm": "PvP", "fraktion": "Horde", "reserve": "0", "addon": "1"})
        self.assertTrue(self.pfad.exists())
        self.assertEqual(sorted(p.name for p in addon.iterdir()), ["RobsHandel.toc"])
        self.assertEqual((addon / "RobsHandel.toc").read_text(encoding="utf8"), "## Version: 0.1.0\n")
        self.assertFalse((wow / "Interface" / "AddOns" / "RobsHandelDaten").exists())
        self.assertNotIn("installiert", " ".join(self.einr.ergebnis))

    def test_ordner_unbekannt_dann_angegeben(self):
        wow = baue_spiel(self.ordner / "E")
        self.starte(self.einr(orte=self.orte("C")))
        html = self.hole()[1]
        self.assertIn("WoW Forever nicht gefunden", html)
        self.assertIn("Wo liegt WoW Forever?", html)
        self.assertNotIn("Loslegen", html)
        self.assertNotIn("Ordner wählen", html)                                  # ohne Fenster kein Ordnerdialog
        self.sende("/einrichtung/ordner", {"pfad": str(self.ordner / "C")})
        self.assertIn("finde ich WoW Forever nicht", self.hole()[1])
        self.sende("/einrichtung/ordner", {"pfad": str(wow.parent)})
        html = self.hole()[1]
        self.assertIn("WoW Forever gefunden", html)
        self.assertIn("Loslegen", html)
        self.assertEqual(self.einr.wow, str(wow))
        # mit Fenster: der Ordnerdialog liefert den Pfad
        self.einr.mit_fenster, self.einr.ordner_waehlen = True, lambda: str(wow)
        self.assertIn("Ordner wählen", self.hole()[1])
        self.einr.wow = None
        self.sende("/einrichtung/ordner", {"waehlen": "1"})
        self.assertEqual(self.einr.wow, str(wow))

    def test_ohne_tsm_realm_waehlen_und_mehrere_accounts(self):
        baue_spiel(self.ordner / "D", accounts=("ALT", "NEU"), tsm=False, appdata=False)
        self.starte(self.einr())
        html = self.hole()[1]
        self.assertIn("– bitte wählen –", html)
        self.assertIn("name='account'", html)
        self.sende("/einrichtung/account", {"account": "NEU"})
        self.assertEqual(self.einr.account, "NEU")
        self.sende("/einrichtung/account", {"account": "../FREMD"})
        self.assertEqual(self.einr.account, "NEU")
        self.sende("/einrichtung/los", {"realm": "", "fraktion": "Horde", "reserve": "0"})
        self.assertIn("Es fehlt noch: der Realm", self.hole()[1])
        self.assertFalse(self.pfad.exists())
        self.sende("/einrichtung/los", {"realm": "Normal", "fraktion": "Horde", "reserve": "0"})
        k = konfigm.lade(self.pfad)
        self.assertEqual((k["pfade"]["account"], k["markt"]["realm"], k["quellen"]["haus"]), ("NEU", "Normal-Horde", 114))

    def test_vorhandene_datei_wird_nie_ueberschrieben(self):
        baue_spiel(self.ordner / "D")
        self.starte(self.einr())
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        self.pfad.write_text("# meine\n", encoding="utf8")
        self.sende("/einrichtung/los", {"realm": "PvP", "fraktion": "Horde", "reserve": "0"})
        self.assertEqual(self.pfad.read_text(encoding="utf8"), "# meine\n")
        self.assertIn("ich ändere nichts", self.hole()[1])
        self.assertIsNone(self.einr.konfig)

    def test_kaputte_datei_nur_hinweis(self):
        baue_spiel(self.ordner / "D")
        self.starte(self.einr(konfig_fehler="einstellungen.toml ist nicht lesbar: Zeile 3"))
        html = self.hole()[1]
        self.assertIn("nicht lesbar", html)
        self.assertNotIn("<form", html)
        self.sende("/einrichtung/los", {"realm": "PvP", "fraktion": "Horde", "reserve": "0"})
        self.assertFalse(self.pfad.exists())

    def test_probelauf_aendert_nichts_ausser_der_probedatei(self):
        wow = baue_spiel(self.ordner / "D")
        ablage = mock.Mock()
        self.starte(self.einr(probe=True, autostart_ablage=ablage))
        self.assertIn("Probelauf", self.hole()[1])
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        self.pfad.write_text("# alte Probe\n", encoding="utf8")                 # eine alte Probe wird ersetzt
        self.sende("/einrichtung/los", {"realm": "PvP", "fraktion": "Horde", "reserve": "3", "addon": "1", "autostart": "1"})
        self.assertEqual(konfigm.lade(self.pfad)["budget"]["eiserne_reserve_kupfer"], 30000)
        self.assertFalse((wow / "Interface" / "AddOns" / "RobsHandel").exists())
        ablage.schreibe.assert_not_called()
        html = self.hole("/einrichtung/fertig")[1]
        self.assertIn("Probelauf: Das Addon wurde nicht kopiert.", html)
        self.assertIn("Kein Sammler gestartet", html)

    def test_autostart_auf_wunsch(self):
        baue_spiel(self.ordner / "D")
        ablage = mock.Mock()
        self.starte(self.einr(autostart_ablage=ablage))
        with mock.patch("handel.autostart.befehlszeile", return_value="ZEILE"):
            self.sende("/einrichtung/los", {"realm": "PvP", "fraktion": "Horde", "reserve": "0", "autostart": "1"})
        ablage.schreibe.assert_called_once_with("GROB", "ZEILE")


class Ansicht(Basis):
    """Abgeschlossene Einrichtung: /einrichtung im Sammler zeigt nur an."""

    def test_nur_ansehen_ohne_formular(self):
        wow = baue_spiel(self.ordner / "D")
        text = einrichtung.setze_reserve(hilfe.grund_text(str(wow), "ANDERS"), 120000)
        k = konfigm.aus_text(text, self.pfad, self.daten)
        with mock.patch.object(einrichtung, "orte_wow", return_value=self.orte("D")):
            html = es.seite_ansicht(k)
        self.assertNotIn("<form", html)
        self.assertIn("Die Einrichtung ist abgeschlossen", html)
        self.assertIn("WoW Forever gefunden", html)
        self.assertIn("12g 00s", html)
        self.assertIn("[pfade] account", html)                                   # Abweichung zur Datei
        self.assertFalse(self.pfad.exists())

    def test_route_im_sammler(self):
        con, k, ordner = hilfe.neue_db("einrichtung_ansicht")
        self.addCleanup(shutil.rmtree, ordner, True)
        con.close()
        s = hauptserver.starte(k, port=0)
        try:
            with mock.patch.object(einrichtung, "orte_wow", return_value=self.orte("D")):
                c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=20)
                c.request("GET", "/einrichtung", headers={"Host": "127.0.0.1:%d" % s.server_address[1]})
                r = c.getresponse()
                html = r.read().decode("utf8")
                c.close()
        finally:
            s.shutdown()
            s.server_close()
        self.assertEqual(r.status, 200)
        self.assertIn("WoW Forever nicht gefunden", html)
        # Welle 6: nur die Knoepfe nach einstellungen.toml (auch wenn die Suche nichts findet; das Addon hier ohne Spielordner nicht),
        # keine Formulare der Erst-Einrichtung
        self.assertEqual(sorted(set(re.findall(r"<form method='post' action='([^']+)'", html))), ["/einrichtung/fassung", "/einrichtung/zweck"])
        self.assertNotIn("/einrichtung/los", html)
        self.assertNotIn("/einrichtung/ordner", html)


# ---------------------------------------------------------------------------
# Programmfenster: Weiche und Uebergang
# ---------------------------------------------------------------------------

class Attrappe:
    def __init__(self):
        self.geladen = []

    def load_url(self, url):
        self.geladen.append(("url", url))

    def load_html(self, text):
        self.geladen.append(("html", text))

    def get_current_url(self):
        return None


class Fenster(Basis):
    def test_weiche_im_befehl(self):
        for befehl_ in ("fenster", "oeffne"):
            with mock.patch.object(konfigm, "lade", side_effect=konfigm.KonfigFehlt("fehlt")), \
                    mock.patch.object(pf, "einrichtung_zeigen", return_value=0) as zeige:
                self.assertEqual(hauptm.main([befehl_, "/system"]), 0)
            self.assertEqual(zeige.call_args[0][:2], (befehl_, ["/system"]))
        with mock.patch.object(konfigm, "lade", side_effect=konfigm.KonfigFehlt(konfigm.FEHLT_TEXT)), \
                mock.patch.object(pf, "einrichtung_zeigen") as zeige, redirect_stdout(io.StringIO()) as aus:
            self.assertEqual(hauptm.main(["status"]), 1)                          # andere Befehle wie bisher
        zeige.assert_not_called()
        self.assertEqual(aus.getvalue().strip(), konfigm.FEHLT_TEXT)

    def test_oeffne_startet_das_fenster(self):
        with mock.patch.object(pf, "starte_prozess") as start, redirect_stdout(io.StringIO()):
            self.assertEqual(pf.einrichtung_zeigen("oeffne", [], konfigm.KonfigFehlt("x")), 0)
        self.assertEqual(start.call_args[0][0][-2:], ["fenster", "/"])

    def test_uebergang_nach_loslegen(self):
        einr = self.einr()
        einr.adresse = "http://127.0.0.1:1"
        gestartet = []
        p = pf.Programm(None, "/", sammler_starter=lambda: gestartet.append(1), einrichtung=einr)
        p.fenster = Attrappe()
        self.assertEqual(p.daten, self.daten)
        p.pruefe()
        self.assertEqual((p.fenster.geladen, gestartet), ([], []))                 # die Einrichtung bleibt stehen
        einr.konfig = konfigm.aus_text(hilfe.grund_text(), self.pfad, self.daten)
        with mock.patch.object(pf.protokoll, "log"):
            p.pruefe()
            p.pruefe()
        self.assertEqual(gestartet, [1])                                          # Sammler sofort, genau einmal
        self.assertEqual(p.fenster.geladen, [])                                   # "Fertig" bleibt, bis Rob weiter will
        einr.weiter = True
        p.pruefe()
        self.assertIsNone(p.einrichtung)
        self.assertEqual(p.gezeigt, "startet")
        self.assertIn("GROB startet", p.fenster.geladen[-1][1])

    def test_probelauf_bleibt_stehen(self):
        einr = self.einr(probe=True)
        gestartet = []
        p = pf.Programm(None, "/", sammler_starter=lambda: gestartet.append(1), einrichtung=einr)
        p.fenster = Attrappe()
        einr.konfig, einr.weiter = konfigm.aus_text(hilfe.grund_text(), self.pfad, self.daten), True
        p.pruefe()
        p._gezeigt()
        self.assertEqual((gestartet, p.fenster.geladen), ([], []))
        self.assertFalse((self.daten / pf.LAUF).exists())

    def test_rueckfall_wartet_und_startet_den_sammler(self):
        einr = self.einr()
        schlafe = []

        def schlaf(s):
            schlafe.append(s)
            if len(schlafe) == 3:
                einr.konfig = konfigm.aus_text(hilfe.grund_text(), self.pfad, self.daten)
        start = mock.Mock()
        with mock.patch.object(pf.protokoll, "log"):
            self.assertEqual(pf.warte_auf_einrichtung(einr, schlaf=schlaf, starter=start), 0)
        start.assert_called_once()
        self.assertEqual(start.call_args[0][0][-2:], ["handel", "lauf"] if not pf.konfigm.installiert() else ["lauf"])
        with mock.patch.object(pf.protokoll, "log"):
            self.assertEqual(pf.warte_auf_einrichtung(self.einr(), sekunden=0, schlaf=lambda s: None, starter=start), 1)


# ---------------------------------------------------------------------------
# Programmsymbol (S19)
# ---------------------------------------------------------------------------

class Symbol(unittest.TestCase):
    def eintraege(self, daten):
        reserviert, typ, anzahl = struct.unpack("<HHH", daten[:6])
        self.assertEqual((reserviert, typ), (0, 1))
        aus = {}
        for i in range(anzahl):
            b, h, _, _, ebenen, bits, groesse, lage = struct.unpack("<BBBBHHII", daten[6 + 16 * i:22 + 16 * i])
            n = b or 256
            self.assertEqual((b, ebenen, bits), (h, 1, 32))
            aus[n] = daten[lage:lage + groesse]
        return aus

    def test_alle_groessen_scharf_gezeichnet(self):
        teile = self.eintraege(tray.SYMBOL.read_bytes())
        self.assertTrue({16, 24, 32, 48, 64, 256} <= set(teile))
        for n, d in teile.items():
            if n > 64:
                self.assertEqual(d[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", d[16:24]), (n, n))
            else:
                self.assertEqual(struct.unpack("<Iii", d[:12]), (40, n, 2 * n))     # BITMAPINFOHEADER, Hoehe doppelt (mit Maske)
                self.assertEqual(len(d), 40 + n * n * 4 + ((n + 31) // 32) * 4 * n)

    def test_datei_passt_zum_skript(self):
        z = _zeichner()
        neu, _ = z.baue()
        self.assertEqual(neu, tray.SYMBOL.read_bytes(), "handel\\grob.ico neu zeichnen: python bau\\zeichne_symbol.py")

    def test_kein_bild_aus_dem_spiel(self):
        quelle = (PROJEKT / "bau" / "zeichne_symbol.py").read_text(encoding="utf8")
        self.assertNotRegex(quelle, r"daten[\\/]+icons|open\(|read_bytes\(\)\s*$")
        spec = (PROJEKT / "bau" / "GROB-Companion.spec").read_text(encoding="utf8")
        self.assertEqual(spec.count("icon=SYMBOL"), 3)
        self.assertIn('"handel", "grob.ico"', spec)

    def test_fenster_und_infobereich_dasselbe_bild(self):
        quelle = Path(pf.__file__).read_text(encoding="utf8")
        self.assertIn("tray.symbol()", quelle)
        self.assertEqual(tray.symbol(), tray.SYMBOL)


if __name__ == "__main__":
    unittest.main()
