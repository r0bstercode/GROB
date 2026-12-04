"""Programmfenster (S2b, O1 vom 03.12.2026): Wahl des Wegs (Programm, Edge, Browser), Merken der Fenstergroesse, Lage des
Sammlers, Hinweisseite, Umschalten zwischen Seite und Hinweis, Symbol im Infobereich, Bauteile und die eine erlaubte
Fremdbibliothek (pywebview, nur im Programmfenster und nur verzoegert).

Kein Test oeffnet ein Fenster, startet einen Prozess oder beruehrt die Registry, den Port des laufenden Sammlers oder Robs
einstellungen.toml: Fenster, Prozessstart und Registry sind Attrappen.
"""

import ast
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

from handel import __main__ as befehle, dienst, konfig as konfigm, programmfenster as pf, sperre, tray
from tests import hilfe

PROJEKT = Path(__file__).resolve().parent.parent


class Ordner(unittest.TestCase):
    def ordner(self, name="programmfenster"):
        o = hilfe.neuer_ordner(name)
        self.addCleanup(shutil.rmtree, o, True)
        return o

    def konfig(self, **fenster):
        k = hilfe.konfig(self.ordner())
        k.werte["fenster"].update(fenster)
        return k


# ---------------------------------------------------------------------------
# Weg: Programm, Edge oder Browser
# ---------------------------------------------------------------------------

class Weg(unittest.TestCase):
    def test_wahl(self):
        self.assertEqual(pf.waehle_weg("programm", True, True, "edge.exe"), "programm")
        self.assertEqual(pf.waehle_weg("programm", False, True, "edge.exe"), "edge")         # pywebview fehlt
        self.assertEqual(pf.waehle_weg("programm", True, False, "edge.exe"), "edge")         # WebView2 fehlt
        self.assertEqual(pf.waehle_weg("programm", False, False, None), "browser")           # auch Edge fehlt
        self.assertEqual(pf.waehle_weg("browser", True, True, "edge.exe"), "browser")        # [fenster] art = "browser"

    @staticmethod
    def registry(werte):
        return lambda wurzel, schluessel, name: werte.get((wurzel, schluessel.rsplit("\\", 1)[-1], name))

    def test_laufzeit(self):
        net = ("HKLM", "Full", "Release")
        lies = self.registry({("HKLM", pf.WEBVIEW2, "pv"): "131.0.2903.70", net: 533320})
        self.assertEqual(pf.laufzeit_version(lies), "131.0.2903.70")
        self.assertTrue(pf.laufzeit_da(lies))
        # die hoechste Fassung gewinnt; 0.0.0.0 heisst "nicht installiert"
        lies = self.registry({("HKCU", pf.WEBVIEW2, "pv"): "0.0.0.0", ("HKLM", pf.WEBVIEW2, "pv"): "120.1.2.3", net: 533320})
        self.assertEqual(pf.laufzeit_version(lies), "120.1.2.3")
        self.assertIsNone(pf.laufzeit_version(self.registry({("HKCU", pf.WEBVIEW2, "pv"): "0.0.0.0"})))
        self.assertFalse(pf.laufzeit_da(self.registry({net: 533320})))                                  # ohne WebView2
        self.assertFalse(pf.laufzeit_da(self.registry({("HKLM", pf.WEBVIEW2, "pv"): "131.0.1.1", net: 379893})))   # .NET zu alt
        self.assertFalse(pf.laufzeit_da(self.registry({("HKLM", pf.WEBVIEW2, "pv"): "85.0.1.1", net: 533320})))    # WebView2 zu alt

    def test_edge_pfad(self):
        app = r"C:\Edge\msedge.exe"
        lies = self.registry({("HKLM", "msedge.exe", ""): '"%s"' % app})
        self.assertEqual(pf.edge_pfad(lies, {}, da=lambda p: p == app), app)
        umgebung = {"ProgramFiles(x86)": r"C:\PF86"}
        erwartet = str(Path(r"C:\PF86") / pf.EDGE_UNTER[0])
        self.assertEqual(pf.edge_pfad(self.registry({}), umgebung, da=lambda p: p == erwartet), erwartet)
        self.assertIsNone(pf.edge_pfad(self.registry({}), umgebung, da=lambda p: False))

    def test_webview_da_ohne_paket(self):
        with mock.patch("importlib.util.find_spec", return_value=None):
            self.assertFalse(pf.webview_da())


# ---------------------------------------------------------------------------
# Groesse und Lage merken
# ---------------------------------------------------------------------------

class Groesse(Ordner):
    def test_schreiben_und_lesen(self):
        o = self.ordner()
        self.assertIsNone(pf.lies_zustand(o))
        self.assertTrue(pf.schreibe_zustand(o, dict(x=100, y=50, breite=1300, hoehe=900, maximiert=True)))
        self.assertEqual(pf.lies_zustand(o), dict(x=100, y=50, breite=1300, hoehe=900, maximiert=True))
        self.assertEqual(json.loads((o / pf.ZUSTAND).read_text(encoding="utf8"))["breite"], 1300)

    def test_untaugliches_bleibt_beim_alten(self):
        o = self.ordner()
        pf.schreibe_zustand(o, dict(x=10, y=10, breite=1000, hoehe=700))
        self.assertFalse(pf.schreibe_zustand(o, dict(x=-32000, y=-32000, breite=1000, hoehe=700)))   # minimiert
        self.assertFalse(pf.schreibe_zustand(o, dict(x=10, y=10, breite=100, hoehe=700)))            # kleiner als das Spielfenster
        self.assertFalse(pf.schreibe_zustand(o, dict(x=10, y=10, breite="1000", hoehe=700)))
        self.assertEqual(pf.lies_zustand(o)["x"], 10)
        (o / pf.ZUSTAND).write_text("kaputt", encoding="utf8")
        self.assertIsNone(pf.lies_zustand(o))

    def test_auf_bildschirm(self):
        z = dict(x=2000, y=100, breite=1200, hoehe=800, maximiert=False)
        self.assertEqual(pf.auf_bildschirm(None, []), dict(breite=pf.GROESSE[0], hoehe=pf.GROESSE[1], maximiert=False))
        self.assertEqual(pf.auf_bildschirm(z, [(0, 0, 1920, 1080), (1920, 0, 2560, 1440)]), z)     # zweiter Bildschirm
        ohne = pf.auf_bildschirm(z, [(0, 0, 1920, 1080)])                                           # zweiter abgesteckt
        self.assertNotIn("x", ohne)
        self.assertEqual(ohne["breite"], 1200)
        self.assertEqual(pf.auf_bildschirm(z, []), z)                                              # nicht pruefbar


# ---------------------------------------------------------------------------
# Lage des Sammlers und Ansicht
# ---------------------------------------------------------------------------

class Lage(Ordner):
    def test_dateinamen_wie_im_dienst(self):
        d = dienst.Dienst(hilfe.konfig(self.ordner()))
        self.assertEqual(d.sperre.pfad.name, pf.SAMMLER_SPERRE)
        self.assertEqual(d.lauf_datei.name, pf.SAMMLER_LAUF)

    def test_aus_startet_laeuft_seite_aus(self):
        k = self.konfig()
        self.assertEqual(pf.sammler_lage(k), dict(zustand="aus", port=None))
        s = sperre.Sperre(k.daten / pf.SAMMLER_SPERRE)
        self.assertTrue(s.nimm())
        try:
            self.assertEqual(pf.sammler_lage(k)["zustand"], "startet")                 # Sammler da, Seite noch nicht
            (k.daten / pf.SAMMLER_LAUF).write_text(json.dumps(dict(pid=1, port=None)), encoding="utf8")
            self.assertEqual(pf.sammler_lage(k)["zustand"], "startet")
            (k.daten / pf.SAMMLER_LAUF).write_text(json.dumps(dict(pid=1, port=8799)), encoding="utf8")
            self.assertEqual(pf.sammler_lage(k), dict(zustand="laeuft", port=8799))
        finally:
            s.gib_frei()
        self.assertEqual(pf.sammler_lage(k)["zustand"], "aus")                          # alte lauf.json zaehlt nicht
        k.werte["fenster"]["seite"] = False
        self.assertEqual(pf.sammler_lage(k)["zustand"], "seite_aus")

    def test_ansicht(self):
        self.assertEqual(pf.ansicht("laeuft"), "seite")
        self.assertEqual(pf.ansicht("aus"), "aus")
        self.assertEqual(pf.ansicht("aus", start_seit=100, jetzt=110), "startet")       # Knopf gedrueckt, Sammler laeuft an
        self.assertEqual(pf.ansicht("aus", start_seit=100, jetzt=100 + pf.START_WARTEN), "fehlstart")
        self.assertEqual(pf.ansicht("seite_aus", start_seit=100, jetzt=101), "seite_aus")

    def test_adressen(self):
        self.assertEqual(pf.adresse(8765), "http://127.0.0.1:8765/")
        self.assertEqual(pf.adresse(8765, "system"), "http://127.0.0.1:8765/system")
        self.assertEqual(pf.pfad_aus("http://127.0.0.1:8765/analysen?r=vergleich"), "/analysen?r=vergleich")
        self.assertEqual(pf.pfad_aus("http://localhost:8765"), "/")
        self.assertEqual(pf.pfad_aus("https://example.org/x"), "/")
        self.assertFalse(pf.ist_extern("http://127.0.0.1:8765/item?s=1", 8765))
        self.assertFalse(pf.ist_extern(None, 8765))
        self.assertFalse(pf.ist_extern("about:blank", 8765))
        self.assertTrue(pf.ist_extern("https://example.org/", 8765))
        self.assertTrue(pf.ist_extern("http://127.0.0.1:9999/", 8765))                  # anderer Port: nicht unsere Seite

    def test_hinweisseite(self):
        aus = pf.hinweis_html("aus")
        self.assertIn("Sammler starten", aus)
        self.assertIn("sammler_starten()", aus)
        self.assertNotIn("Sammler starten", pf.hinweis_html("startet"))
        self.assertIn("seite = false", pf.hinweis_html("seite_aus"))
        self.assertIn("Sammler starten", pf.hinweis_html("fehlstart"))
        for was in pf.HINWEISE:
            self.assertNotRegex(pf.hinweis_html(was), r"(src|href)=[\"']?(https?:)?//")      # keine fremden Ressourcen
            self.assertIn("<title>GROB</title>", pf.hinweis_html(was))


# ---------------------------------------------------------------------------
# Prozesse und Symbol im Infobereich
# ---------------------------------------------------------------------------

class Prozesse(Ordner):
    def test_befehlszeilen(self):
        o = self.ordner()
        (o / "python.exe").write_bytes(b"")
        (o / "pythonw.exe").write_bytes(b"")
        befehl, ordner = pf.befehl_fenster("/system", gepackt=False, exe=o / "python.exe", projekt="P")
        self.assertEqual(befehl, [str(o / "pythonw.exe"), "-m", "handel", "fenster", "/system"])     # ohne Konsole
        self.assertEqual(ordner, "P")
        befehl, ordner = pf.befehl_fenster("/", gepackt=True, exe=r"C:\GROB\GROB-Companion.exe")
        self.assertEqual(befehl, [r"C:\GROB\GROB.exe", "/"])
        self.assertEqual(pf.befehl_sammler(gepackt=True, exe=r"C:\GROB\GROB.exe")[0], [r"C:\GROB\GROB-Companion.exe", "lauf"])
        self.assertEqual(pf.befehl_sammler(gepackt=False, exe=o / "pythonw.exe", projekt="P"),
                         ([str(o / "pythonw.exe"), "-m", "handel", "lauf"], "P"))                  # wie Start.cmd

    def test_oeffne_nach_art(self):
        gestartet, browser = [], []
        k = self.konfig()
        self.assertEqual(pf.oeffne(k, "http://127.0.0.1:8765/system", starter=lambda *a: gestartet.append(a), browser=browser.append), "programm")
        self.assertEqual(gestartet[0][0][-1], "/system")
        self.assertEqual(browser, [])
        k.werte["fenster"]["art"] = "browser"
        self.assertEqual(pf.oeffne(k, "http://127.0.0.1:8765/", starter=lambda *a: gestartet.append(a), browser=browser.append), "browser")
        self.assertEqual((len(gestartet), browser), (1, ["http://127.0.0.1:8765/"]))

    def test_oeffne_faellt_auf_den_browser_zurueck(self):
        browser = []

        def kaputt(*a):
            raise OSError("geht nicht")
        with mock.patch.object(pf.protokoll, "fehler"):
            self.assertEqual(pf.oeffne(self.konfig(), "http://127.0.0.1:8765/", starter=kaputt, browser=browser.append), "browser")
        self.assertEqual(browser, ["http://127.0.0.1:8765/"])

    def test_rueckfall_edge_und_browser(self):
        gestartet, browser = [], []
        self.assertEqual(pf.oeffne_rueckfall("edge", "http://127.0.0.1:1/", "msedge.exe", starter=lambda *a: gestartet.append(a), browser=browser.append), "edge")
        self.assertEqual(gestartet, [(["msedge.exe", "--app=http://127.0.0.1:1/"], None)])
        self.assertEqual(pf.oeffne_rueckfall("browser", "http://127.0.0.1:1/", None, starter=lambda *a: gestartet.append(a), browser=browser.append), "browser")
        self.assertEqual(browser, ["http://127.0.0.1:1/"])

    def test_symbol_oeffnet_ueber_das_programmfenster(self):
        aufrufe = []
        s = tray.Symbol(self.konfig(), lambda: None, 8765, lage_holen=lambda: None)
        with mock.patch.object(pf, "oeffne", lambda k, url: aufrufe.append(url)):
            s._fuehre_aus(tray.STATUS)
        self.assertEqual(aufrufe, ["http://127.0.0.1:8765/system"])

    def test_befehl_waehlt_den_rueckfall_ohne_absturz(self):
        """Ohne pywebview und ohne Edge: der Standardbrowser, mit einer Zeile im Protokoll."""
        k = self.konfig()
        geoeffnet = []
        with mock.patch.object(pf, "webview_da", return_value=False), mock.patch.object(pf, "edge_pfad", return_value=None), \
                mock.patch.object(pf, "warte_auf_seite", return_value=8799), mock.patch.object(pf.webbrowser, "open", geoeffnet.append), \
                mock.patch.object(pf.protokoll, "richte_ein"), mock.patch.object(pf.protokoll, "log") as log:
            self.assertEqual(pf.befehl(k, ["/lager"]), 0)
        self.assertEqual(geoeffnet, ["http://127.0.0.1:8799/lager"])
        self.assertIn("Standardbrowser", log.call_args_list[0][0][0])

    def test_befehl_zweiter_start_holt_das_erste_nach_vorn(self):
        k = self.konfig()
        erster = sperre.Sperre(k.daten / pf.SPERRE)
        self.assertTrue(erster.nimm())
        try:
            with mock.patch.object(pf, "webview_da", return_value=True), mock.patch.object(pf, "laufzeit_da", return_value=True), \
                    mock.patch.object(pf, "hole_nach_vorn", return_value=True) as vorn, mock.patch.object(pf, "Programm") as programm, \
                    mock.patch.object(pf.protokoll, "richte_ein"):
                self.assertEqual(pf.befehl(k, ["/system"]), 0)
            vorn.assert_called_once()
            programm.assert_not_called()
            self.assertEqual((k.daten / pf.ANFORDERUNG).read_text(encoding="utf8"), "/system")
        finally:
            erster.gib_frei()

    def test_oeffne_befehl_startet_das_fenster(self):
        k = self.konfig()
        with mock.patch.object(pf, "starte_prozess") as start, mock.patch("handel.__main__.time.sleep"), \
                mock.patch("handel.dienst.Dienst.laeuft", return_value=True), mock.patch("builtins.print"):
            self.assertEqual(befehle.befehl_oeffne(k, []), 0)
        self.assertEqual(start.call_args[0][0][-1], "/")


# ---------------------------------------------------------------------------
# Umschalten im Fenster (mit einer Attrappe statt pywebview)
# ---------------------------------------------------------------------------

class Attrappe:
    def __init__(self):
        self.geladen = []
        self.url = None

    def load_url(self, url):
        self.geladen.append(("url", url))
        self.url = url

    def load_html(self, text):
        self.geladen.append(("html", text))
        self.url = None

    def get_current_url(self):
        return self.url


class Umschalten(Ordner):
    def programm(self):
        k = self.konfig()
        gestartet = []
        p = pf.Programm(k, "/", sammler_starter=lambda: gestartet.append(1))
        p.fenster = Attrappe()
        return k, p, gestartet

    def test_hinweis_dann_seite_dann_hinweis(self):
        k, p, gestartet = self.programm()
        p.pruefe()
        self.assertEqual(p.gezeigt, "aus")
        self.assertIn("Sammler starten", p.fenster.geladen[-1][1])
        self.assertTrue(p.sammler_starten())
        self.assertFalse(p.sammler_starten())                                   # nicht zweimal hintereinander
        self.assertEqual(gestartet, [1])
        self.assertEqual(p.gezeigt, "startet")
        s = sperre.Sperre(k.daten / pf.SAMMLER_SPERRE)
        self.assertTrue(s.nimm())
        try:
            (k.daten / pf.SAMMLER_LAUF).write_text(json.dumps(dict(port=8799)), encoding="utf8")
            p.pruefe()
            self.assertEqual(p.fenster.geladen[-1], ("url", "http://127.0.0.1:8799/"))
            n = len(p.fenster.geladen)
            p.pruefe()
            self.assertEqual(len(p.fenster.geladen), n)                         # nichts neu laden, solange alles gleich ist
            p.fenster.url = "http://127.0.0.1:8799/lager?r=bank"                 # Rob klickt weiter
            p._geladen()
            self.assertEqual(p.pfad, "/lager?r=bank")
        finally:
            s.gib_frei()
        p.pruefe()                                                              # Sammler weg: Hinweis
        self.assertEqual(p.gezeigt, "aus")
        self.assertIsNone(p.start_seit)

    def test_anforderung_eines_zweiten_starts(self):
        k, p, _ = self.programm()
        s = sperre.Sperre(k.daten / pf.SAMMLER_SPERRE)
        self.assertTrue(s.nimm())
        try:
            (k.daten / pf.SAMMLER_LAUF).write_text(json.dumps(dict(port=8799)), encoding="utf8")
            p.pruefe()
            (k.daten / pf.ANFORDERUNG).write_text("/system", encoding="utf8")
            p.pruefe()
            self.assertEqual(p.fenster.geladen[-1], ("url", "http://127.0.0.1:8799/system"))
            self.assertFalse((k.daten / pf.ANFORDERUNG).exists())
        finally:
            s.gib_frei()

    def test_link_nach_draussen_in_den_browser(self):
        _, p, _ = self.programm()
        p.port, p.pfad = 8799, "/kalender"
        p.fenster.url = "https://example.org/"
        with mock.patch.object(pf.webbrowser, "open") as browser, mock.patch.object(pf.protokoll, "log"):
            p._geladen()
        browser.assert_called_once_with("https://example.org/")
        self.assertEqual(p.fenster.geladen[-1], ("url", "http://127.0.0.1:8799/kalender"))


# ---------------------------------------------------------------------------
# Einstellungen, Bau, die eine Fremdbibliothek
# ---------------------------------------------------------------------------

class Einstellungen(unittest.TestCase):
    def test_art(self):
        g = hilfe.grund_text("C:/x", "A")
        self.assertEqual(konfigm.aus_text(g)["fenster"]["art"], "programm")
        self.assertEqual(konfigm.aus_text(g + "[fenster]\nart = 'browser'\n")["fenster"]["art"], "browser")
        with self.assertRaises(konfigm.KonfigFehler):
            konfigm.aus_text(g + "[fenster]\nart = 'edge'\n")
        self.assertEqual(konfigm.aus_text(hilfe.beispiel_text())["fenster"]["art"], "programm")
        self.assertIn('art = "programm"', (PROJEKT / "einstellungen.beispiel.toml").read_text(encoding="utf8"))

    def test_befehl_bekannt(self):
        self.assertIn("fenster", befehle.BEFEHLE)
        self.assertIn("fenster", befehle.__doc__)


class Bau(unittest.TestCase):
    def test_fenster_im_paket(self):
        bau = PROJEKT / "bau"
        compile((bau / "grob_fenster.py").read_text(encoding="utf8"), "grob_fenster.py", "exec")
        self.assertIn('["fenster"]', (bau / "grob_fenster.py").read_text(encoding="utf8"))
        spec = (bau / "GROB-Companion.spec").read_text(encoding="utf8")
        self.assertIn('analyse("grob_fenster.py", mit_fenster=True)', spec)
        self.assertIn('name="GROB"', spec)
        self.assertIn("exe_fenster", spec.split("COLLECT(")[1])
        self.assertIn("dist/", (bau / ".gitignore").read_text(encoding="utf8"))
        self.assertIn("build/", (bau / ".gitignore").read_text(encoding="utf8"))


class NurEineFremdbibliothek(unittest.TestCase):
    """Das Paket handel nutzt nur die Standardbibliothek. Einzige Ausnahme (O1, 03.12.2026): pywebview (Modul webview) fuer das
    Programmfenster, und nur in handel\\programmfenster.py innerhalb einer Funktion, damit alles andere ohne pywebview laeuft."""

    ERLAUBT = {("programmfenster.py", "webview")}

    def test_nur_standardbibliothek(self):
        eigen = {"handel", "tests"}
        funde = []
        for pfad in sorted((PROJEKT / "handel").rglob("*.py")):
            baum = ast.parse(pfad.read_text(encoding="utf8"))
            oben = {id(k) for k in baum.body}
            for k in ast.walk(baum):
                if isinstance(k, ast.Import):
                    namen = [a.name.split(".")[0] for a in k.names]
                elif isinstance(k, ast.ImportFrom) and k.level == 0 and k.module:
                    namen = [k.module.split(".")[0]]
                else:
                    continue
                for n in namen:
                    if n in sys.stdlib_module_names or n in eigen:
                        continue
                    if (pfad.name, n) in self.ERLAUBT and id(k) not in oben:
                        continue                         # die Ausnahme, und nur verzoegert (nicht auf Modulebene)
                    funde.append("%s:%d %s" % (pfad.relative_to(PROJEKT), k.lineno, n))
        self.assertEqual(funde, [])

    def test_ohne_pywebview_importierbar(self):
        with mock.patch.dict(sys.modules, {"webview": None}):
            import importlib
            importlib.reload(pf)
        self.assertTrue(hasattr(pf, "befehl"))


if __name__ == "__main__":
    unittest.main()
