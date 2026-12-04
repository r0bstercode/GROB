"""Das Programmfenster von GROB (S2b, Entscheidung O1 vom 03.12.2026): die Seiten des Sammlers in einem eigenen Fenster statt
im Browser. Kein Adressfeld, keine Tabs, Titel "GROB", das Muenzbild des Symbols im Infobereich als Fenstersymbol.

Aufruf: `python -m handel fenster [/pfad]` (im Paket: GROB.exe). Das Fenster laeuft in einem EIGENEN Prozess, nicht im Sammler:
pywebview braucht den Hauptfaden, und der Sammler bleibt so unberuehrt. Das Fenster liest nur, ob der Sammler laeuft
(daten\\sammler.sperre, daten\\lauf.json) und zeigt dann http://127.0.0.1:<port>/ an; die Seite selbst kommt wie bisher vom
Sammler. Laeuft er nicht, zeigt das Fenster eine kleine eigene Hinweisseite mit dem Knopf "Sammler starten" (startet ihn wie
Start.cmd: `pythonw -m handel lauf`, im Paket `GROB-Companion.exe lauf`). Faellt der Sammler waehrend der Arbeit aus, kommt
derselbe Hinweis; laeuft er wieder, kommt die Seite zurueck.

Nur ein Fenster: Ein zweiter Start legt den gewuenschten Pfad in daten\\fenster.anforderung ab, holt das erste Fenster nach vorn
und endet still (Sperre daten\\fenster.sperre wie beim Sammler). Groesse, Lage und "maximiert" merkt sich das Fenster beim
Schliessen in daten\\fenster.json (nicht in einstellungen.toml).

Rueckfall ohne Absturz, jeweils mit einer Zeile im Protokoll: Fehlt pywebview (oder pythonnet) oder die WebView2-Laufzeit, oeffnet
sich Edge im App-Modus (`msedge --app=URL`, ebenfalls ohne Adressfeld); fehlt auch Edge, der Standardbrowser.
[fenster] art = "browser" nimmt immer den Standardbrowser (wie vor dem 03.12.2026).

Erster Start (IN2): Gibt es noch keine gueltige einstellungen.toml, zeigt das Fenster die Einrichtungsseite
(handel\\fenster\\einrichtungseiten.py) von einem eigenen kleinen Server in diesem Prozess. Nach "Loslegen" startet es den Sammler
und zeigt nach "Weiter zur Uebersicht" die gewohnten Seiten (befehl_einrichtung).

pywebview ist die einzige Fremdbibliothek von GROB (O1). Nur dieses Modul importiert sie, und nur in Programm.zeige(), damit
alles andere (Sammler, Tests, Konsole) ohne sie laeuft. Der obere Teil (Weg, Merken der Groesse, Lage des Sammlers, Hinweisseite)
kommt ohne Fenster aus und ist getestet.
"""

import html
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from . import konfig as konfigm, protokoll, schranke, sperre

TITEL = "GROB"
ARTEN = ("programm", "browser")                 # [fenster] art
ZUSTAND = "fenster.json"                        # Groesse und Lage, in daten\
SPERRE = "fenster.sperre"                       # nur ein Fenster
LAUF = "fenster.lauf"                           # Prozessnummer des laufenden Fensters (fuer "nach vorn holen")
ANFORDERUNG = "fenster.anforderung"             # Pfad, den ein zweiter Start zeigen will
SAMMLER_SPERRE, SAMMLER_LAUF = "sammler.sperre", "lauf.json"     # wie dienst.Dienst (ein Test prueft das)
GROESSE = (1280, 860)                           # beim ersten Start
KLEINSTE = (720, 480)                           # so gross wie das GROB-Fenster im Spiel (Plan 4.2)
HINTERGRUND = "#14161a"                         # --bg der Seiten: kein weisses Aufblitzen beim Laden
START_WARTEN = 45                               # Sekunden, bis "Sammler starten" als gescheitert gilt
TAKT = 1.0                                      # Sekunden zwischen zwei Blicken auf Sammler und Anforderung
WEBVIEW2 = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"       # Kennung der WebView2-Laufzeit bei EdgeUpdate
NET_462 = 394802                                # .NET Framework 4.6.2 (braucht pywebview fuer WebView2)
EDGE_UNTER = (r"Microsoft\Edge\Application\msedge.exe",)
APP_KENNUNG = "GROB.Programmfenster"            # eigene Gruppe in der Taskleiste (sonst die von pythonw)


# ---------------------------------------------------------------------------
# Welcher Weg (ohne Fenster)
# ---------------------------------------------------------------------------

F5_SKRIPT = ("if(!window.grobF5){window.grobF5=1;document.addEventListener('keydown',function(e){"
             "if(e.key==='F5'){e.preventDefault();location.reload();}});}")


def art(konfig):
    """[fenster] art: "programm" (Voreinstellung) oder "browser"."""
    return konfig["fenster"].get("art", "programm")


def waehle_weg(art_, webview_da, laufzeit_da, edge):
    """"programm" (eigenes Fenster), "edge" (Edge im App-Modus) oder "browser" (Standardbrowser)."""
    if art_ == "browser":
        return "browser"
    if webview_da and laufzeit_da:
        return "programm"
    return "edge" if edge else "browser"


def webview_da():
    """True, wenn pywebview und pythonnet importierbar sind (ohne sie zu laden)."""
    import importlib.util
    try:
        return importlib.util.find_spec("webview") is not None and importlib.util.find_spec("clr") is not None
    except (ImportError, ValueError):
        return False


def _registry_lies(wurzel, schluessel, name):
    """Ein Wert aus der Registry oder None. wurzel "HKCU" oder "HKLM"."""
    try:
        import winreg
        with winreg.OpenKey(getattr(winreg, {"HKCU": "HKEY_CURRENT_USER", "HKLM": "HKEY_LOCAL_MACHINE"}[wurzel]), schluessel) as k:
            return winreg.QueryValueEx(k, name)[0]
    except (OSError, ImportError, KeyError):
        return None


def _version(text):
    try:
        return tuple(int(t) for t in str(text).split("."))
    except ValueError:
        return ()


def laufzeit_version(lies=_registry_lies):
    """Die Version der WebView2-Laufzeit (wie pywebview sie sucht) oder None, wenn sie fehlt."""
    funde = []
    for wurzel, schluessel in (("HKCU", r"SOFTWARE\Microsoft\EdgeUpdate\Clients\%s" % WEBVIEW2),
                               ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\%s" % WEBVIEW2),
                               ("HKLM", r"SOFTWARE\Microsoft\EdgeUpdate\Clients\%s" % WEBVIEW2)):
        v = lies(wurzel, schluessel, "pv")
        if v and any(_version(v)):
            funde.append(str(v))
    return max(funde, key=_version) if funde else None


def laufzeit_da(lies=_registry_lies):
    """True, wenn WebView2 (ab 86) und .NET Framework 4.6.2 da sind. Ohne sie wuerde pywebview still auf den alten Internet
    Explorer ausweichen; dann lieber Edge im App-Modus."""
    v = laufzeit_version(lies)
    net = lies("HKLM", r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full", "Release")
    return bool(v) and _version(v) >= (86,) and isinstance(net, int) and net >= NET_462


def edge_pfad(lies=_registry_lies, umgebung=None, da=os.path.isfile):
    """Der Pfad von msedge.exe oder None."""
    umgebung = os.environ if umgebung is None else umgebung
    kandidaten = []
    for wurzel in ("HKCU", "HKLM"):
        p = lies(wurzel, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe", "")
        if p:
            kandidaten.append(str(p).strip('"'))
    for name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        if umgebung.get(name):
            kandidaten += [str(Path(umgebung[name]) / u) for u in EDGE_UNTER]
    for k in kandidaten:
        if da(k):
            return k
    return None


# ---------------------------------------------------------------------------
# Lage des Sammlers (nur lesend, ohne Netz)
# ---------------------------------------------------------------------------

def sammler_lage(konfig):
    """dict(zustand, port): zustand "laeuft" (Seite erreichbar), "startet" (Sammler laeuft, Seite noch nicht), "aus" (kein
    Sammler) oder "seite_aus" ([fenster] seite = false). Liest nur die Sperre und daten\\lauf.json, wie `handel status`."""
    if konfig["fenster"].get("seite") is False:
        return dict(zustand="seite_aus", port=None)
    if not sperre.laeuft(konfig.daten / SAMMLER_SPERRE):
        return dict(zustand="aus", port=None)
    try:
        port = json.loads((konfig.daten / SAMMLER_LAUF).read_text(encoding="utf8")).get("port")
    except (OSError, ValueError, AttributeError):
        port = None
    if isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536:
        return dict(zustand="laeuft", port=port)
    return dict(zustand="startet", port=None)


def adresse(port, pfad="/"):
    pfad = pfad if (pfad or "").startswith("/") else "/" + (pfad or "")
    return "http://127.0.0.1:%d%s" % (port, pfad)


def pfad_aus(url):
    """Der Pfad (mit Abfrage) einer Adresse der eigenen Seite, sonst "/"."""
    for vorn in ("http://127.0.0.1:", "http://localhost:"):
        if (url or "").startswith(vorn):
            rest = url[len(vorn):]
            i = rest.find("/")
            return rest[i:] if i >= 0 else "/"
    return "/"


def ist_extern(url, port):
    """True fuer eine Adresse im Netz, die nicht die eigene Seite ist (die gehoert in den Standardbrowser)."""
    if not url or not url.lower().startswith(("http://", "https://")):
        return False
    return not any(url.startswith("http://%s:%d/" % (h, port)) or url == "http://%s:%d" % (h, port) for h in ("127.0.0.1", "localhost"))


def ansicht(zustand, start_seit=None, jetzt=None):
    """Was das Fenster zeigen soll: "seite" oder ein Hinweis ("aus", "startet", "seite_aus", "fehlstart").
    start_seit: monotone Zeit, zu der "Sammler starten" gedrueckt wurde (oder None)."""
    if zustand == "laeuft":
        return "seite"
    if zustand == "aus" and start_seit is not None:
        jetzt = time.monotonic() if jetzt is None else jetzt
        return "startet" if jetzt - start_seit < START_WARTEN else "fehlstart"
    return zustand


HINWEISE = {
    "aus": ("GROB sammelt gerade nicht", "Der Sammler läuft nicht. Ohne ihn gibt es keine Seiten und keine frische Daten.lua für das Addon.", True),
    "startet": ("GROB startet …", "Einen Moment, gleich erscheint die Übersicht.", False),
    "fehlstart": ("Der Sammler ist nicht angelaufen", "Näheres steht in daten\\protokoll.log. Du kannst es noch einmal versuchen.", True),
    "seite_aus": ("Die Seiten sind ausgeschaltet", "In einstellungen.toml steht [fenster] seite = false. GROB hält dann im Hintergrund "
                  "nur Daten.lua frisch. Mit seite = true und einem Neustart des Sammlers erscheint hier die Übersicht.", False),
}


def hinweis_html(was):
    """Die eigene kleine Seite, wenn die Seiten des Sammlers nicht da sind. Gleiche Farben wie die Seiten."""
    titel, text, knopf = HINWEISE.get(was, HINWEISE["aus"])
    k = ""
    if knopf:
        k = ('<p><button id="los" disabled>Sammler starten</button></p>'
             "<script>(function(){var b=document.getElementById('los');"
             "function bereit(){b.disabled=false;}"
             "if(window.pywebview&&window.pywebview.api){bereit();}else{window.addEventListener('pywebviewready',bereit);}"
             "b.addEventListener('click',function(){b.disabled=true;b.textContent='Sammler startet …';window.pywebview.api.sammler_starten();});"
             "})();</script>")
    return ("<!DOCTYPE html><html lang=de><head><meta charset=utf-8><title>%s</title><style>"
            "body{margin:0;background:%s;color:#e6e8eb;font:14px/1.45 'Segoe UI',system-ui,sans-serif;display:flex;align-items:center;"
            "justify-content:center;height:100vh}"
            ".karte{background:#1c1f25;border:1px solid #2c313a;border-radius:6px;padding:24px 28px;max-width:520px}"
            "h1{font-size:22px;margin:0 0 8px;color:#c9a65a}p{margin:8px 0;color:#9aa3ad}"
            "button{font:inherit;font-weight:600;background:#c9a65a;color:#14161a;border:0;border-radius:6px;padding:8px 16px;cursor:pointer}"
            "button:disabled{opacity:.6;cursor:default}"
            "</style></head><body><div class=karte><h1>%s</h1><p>%s</p>%s</div></body></html>"
            % (TITEL, HINTERGRUND, html.escape(titel), html.escape(text), k))


# ---------------------------------------------------------------------------
# Groesse und Lage merken (daten\fenster.json)
# ---------------------------------------------------------------------------

def pruefe_zustand(z):
    """Ein gelesener Zustand als dict(x, y, breite, hoehe, maximiert) oder None, wenn er nicht taugt. x und y duerfen fehlen."""
    if not isinstance(z, dict):
        return None
    try:
        breite, hoehe = z["breite"], z["hoehe"]
        if not all(isinstance(w, int) and not isinstance(w, bool) for w in (breite, hoehe)):
            return None
        if not (KLEINSTE[0] <= breite <= 10000 and KLEINSTE[1] <= hoehe <= 10000):
            return None
        aus = dict(breite=breite, hoehe=hoehe, maximiert=z.get("maximiert") is True)
        x, y = z.get("x"), z.get("y")
        if all(isinstance(w, int) and not isinstance(w, bool) and -10000 < w < 30000 for w in (x, y)):
            aus.update(x=x, y=y)
        return aus
    except (KeyError, TypeError):
        return None


def lies_zustand(daten):
    try:
        return pruefe_zustand(json.loads((Path(daten) / ZUSTAND).read_text(encoding="utf8")))
    except (OSError, ValueError):
        return None


def schreibe_zustand(daten, z):
    """Schreibt den Zustand, wenn er taugt (ein minimiertes Fenster liefert z. B. x = -32000: dann bleibt der alte)."""
    z = pruefe_zustand(z)
    if z is None or "x" not in z:
        return False
    schranke.schreibe_bytes(Path(daten) / ZUSTAND, json.dumps(z, sort_keys=True).encode("utf8"))
    return True


def auf_bildschirm(z, bildschirme):
    """Der Zustand fuer den Start: Liegt die Titelleiste auf keinem Bildschirm (Bildschirm abgesteckt), ohne x und y (Windows
    mittelt dann). bildschirme: [(x, y, breite, hoehe)]; leer = nicht pruefbar, dann bleibt alles."""
    if z is None:
        return dict(breite=GROESSE[0], hoehe=GROESSE[1], maximiert=False)
    if "x" not in z or not bildschirme:
        return dict(z)
    # Mitte der Titelleiste: 100 Punkte breit, die oberen 30 Punkte
    tx, ty = z["x"] + min(z["breite"] // 2, 200), z["y"] + 15
    for bx, by, bb, bh in bildschirme:
        if bx <= tx < bx + bb and by <= ty < by + bh:
            return dict(z)
    return {k: v for k, v in z.items() if k not in ("x", "y")}


# ---------------------------------------------------------------------------
# Prozesse starten (Sammler, Fenster, Edge)
# ---------------------------------------------------------------------------

def _ohne_konsole(exe):
    exe = Path(exe)
    if exe.name.lower() == "python.exe" and (exe.parent / "pythonw.exe").is_file():
        return exe.parent / "pythonw.exe"
    return exe


def befehl_sammler(gepackt=None, exe=None, projekt=None):
    """(Befehlszeile, Arbeitsordner) fuer den Start des Sammlers, wie Start.cmd bzw. das Paket."""
    gepackt = konfigm.installiert() if gepackt is None else gepackt
    exe = Path(exe or sys.executable)
    if gepackt:
        return [str(exe.parent / "GROB-Companion.exe"), "lauf"], str(exe.parent)
    return [str(_ohne_konsole(exe)), "-m", "handel", "lauf"], str(projekt or konfigm.PROJEKT)


def befehl_fenster(pfad="/", gepackt=None, exe=None, projekt=None):
    """(Befehlszeile, Arbeitsordner) fuer das Programmfenster in einem eigenen Prozess (vom Symbol im Infobereich und von
    `handel oeffne`)."""
    gepackt = konfigm.installiert() if gepackt is None else gepackt
    exe = Path(exe or sys.executable)
    if gepackt:
        return [str(exe.parent / "GROB.exe"), pfad], str(exe.parent)
    return [str(_ohne_konsole(exe)), "-m", "handel", "fenster", pfad], str(projekt or konfigm.PROJEKT)


def starte_prozess(befehl, ordner):
    """Startet einen Prozess losgeloest (er lebt weiter, wenn dieser endet). Gibt den Popen zurueck."""
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    return subprocess.Popen(befehl, cwd=ordner, creationflags=flags, close_fds=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def oeffne(konfig, url, starter=None, browser=None):
    """Fuer das Symbol im Infobereich: eine Adresse der Seite zeigen, je nach [fenster] art im Programmfenster (eigener Prozess;
    laeuft schon eins, holt es sich nach vorn und zeigt den Pfad) oder im Browser. Faellt der Start aus, der Browser."""
    starter, browser = starter or starte_prozess, browser or webbrowser.open
    if art(konfig) == "browser":
        browser(url)
        return "browser"
    try:
        starter(*befehl_fenster(pfad_aus(url)))
        return "programm"
    except Exception:
        protokoll.fehler("Programmfenster liess sich nicht starten; die Seite öffnet sich im Browser")
        browser(url)
        return "browser"


# ---------------------------------------------------------------------------
# Nur ein Fenster: das erste nach vorn holen
# ---------------------------------------------------------------------------

def _fenster_von(pid):
    """Die sichtbaren Hauptfenster des Prozesses pid mit dem Titel GROB (ctypes, nur Windows)."""
    import ctypes
    from ctypes import wintypes as w
    u = ctypes.WinDLL("user32", use_last_error=True)
    PROC = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    u.EnumWindows.argtypes = [PROC, w.LPARAM]
    u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    u.IsWindowVisible.argtypes = [w.HWND]
    funde = []

    def je(hwnd, _):
        p = w.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(hwnd):
            puffer = ctypes.create_unicode_buffer(64)
            u.GetWindowTextW(hwnd, puffer, 64)
            if puffer.value == TITEL:
                funde.append(hwnd)
        return True
    u.EnumWindows(PROC(je), 0)
    return funde


def hole_nach_vorn(daten):
    """Holt das laufende Programmfenster nach vorn (wiederherstellen, wenn minimiert). True, wenn es eins gab."""
    try:
        pid = int(json.loads((Path(daten) / LAUF).read_text(encoding="utf8"))["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes as w
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.IsIconic.argtypes = u.SetForegroundWindow.argtypes = [w.HWND]
        u.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
        for hwnd in _fenster_von(pid):
            if u.IsIconic(hwnd):
                u.ShowWindow(hwnd, 9)               # SW_RESTORE
            u.SetForegroundWindow(hwnd)
            return True
    except Exception:
        protokoll.fehler("Programmfenster: das laufende Fenster liess sich nicht nach vorn holen")
    return False


def _setze_app_kennung():
    """Eigene Gruppe in der Taskleiste, damit das Fenster nicht unter pythonw erscheint."""
    try:
        import ctypes
        ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(APP_KENNUNG))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Das Fenster (pywebview)
# ---------------------------------------------------------------------------

class _Schnittstelle:
    """Was die Hinweisseite aufrufen darf (window.pywebview.api). Nur oeffentliche Methoden sieht die Seite."""

    def __init__(self, programm):
        self._programm = programm

    def sammler_starten(self):
        return self._programm.sammler_starten()


def _protokollweiche():
    """Ein Handler, der Warnungen und Fehler von pywebview ins Protokoll leitet (pythonw hat keine Konsole)."""
    import logging

    class Weiche(logging.Handler):
        def emit(self, eintrag):
            try:
                protokoll.log("Programmfenster (pywebview): " + self.format(eintrag), "warnung" if eintrag.levelno < logging.ERROR else "fehler")
            except Exception:
                pass
    h = Weiche(logging.WARNING)
    h.setFormatter(logging.Formatter("%(message)s"))
    return h


class Programm:
    """Ein Programmfenster. zeige() blockiert, bis es geschlossen ist (Hauptfaden)."""

    def __init__(self, konfig, pfad="/", sammler_starter=None, einrichtung=None):
        self.konfig = konfig                    # None waehrend der Einrichtung (IN2), bis "Loslegen" sie geschrieben hat
        self.einrichtung = einrichtung          # einrichtungseiten.Einrichtung oder None
        self.probe = bool(einrichtung is not None and einrichtung.probe)
        self.daten = konfig.daten if konfig is not None else einrichtung.daten
        self.pfad = pfad or "/"
        self.sammler_starter = sammler_starter or (lambda: starte_prozess(*befehl_sammler()))
        self.fenster = None
        self.gezeigt = None                 # "seite" oder der Hinweis, der gerade zu sehen ist
        self.port = None
        self.start_seit = None
        self._ende = threading.Event()
        self._sperre = threading.RLock()        # Wache und Knopf der Hinweisseite laufen in verschiedenen Faeden

    # ---- von der Hinweisseite ----
    def sammler_starten(self):
        if self.start_seit is not None and time.monotonic() - self.start_seit < START_WARTEN:
            return False
        self.start_seit = time.monotonic()
        try:
            self.sammler_starter()
            protokoll.log("Programmfenster: Sammler gestartet (Knopf auf der Hinweisseite)")
        except Exception:
            protokoll.fehler("Programmfenster: Sammler liess sich nicht starten")
        self.pruefe()
        return True

    # ---- Ansicht ----
    def pruefe(self):
        """Einmal je Takt: Seite oder Hinweis zeigen, je nach Lage des Sammlers; Anforderung eines zweiten Starts beachten."""
        with self._sperre:
            if self.einrichtung is not None and not self._einrichtung_fertig():
                return
            lage = sammler_lage(self.konfig)
            if lage["zustand"] == "laeuft":
                self.start_seit = None
            soll = ansicht(lage["zustand"], self.start_seit)
            verlangt = self._lies_anforderung()
            if verlangt:
                self.pfad = verlangt
            if soll == "seite":
                if self.gezeigt != "seite" or lage["port"] != self.port or verlangt:
                    self.port = lage["port"]
                    self.fenster.load_url(adresse(self.port, self.pfad))
                    self.gezeigt = "seite"
            elif self.gezeigt != soll:
                if self.gezeigt == "seite":
                    self._merke_pfad()
                self.fenster.load_html(hinweis_html(soll))
                self.gezeigt = soll

    def _einrichtung_fertig(self):
        """Waehrend der Einrichtung: bleibt auf ihrer Seite (False). Nach "Loslegen" startet der Sammler sofort (er braucht ein
        paar Sekunden), nach "Weiter zur Uebersicht" geht es mit den gewohnten Seiten weiter (True)."""
        e = self.einrichtung
        if e.konfig is None or self.probe:
            return False
        if self.konfig is None:
            self.konfig = e.konfig
            self.start_seit = time.monotonic()
            try:
                self.sammler_starter()
                protokoll.log("Programmfenster: Einrichtung abgeschlossen, Sammler gestartet")
            except Exception:
                protokoll.fehler("Programmfenster: Sammler liess sich nach der Einrichtung nicht starten")
        if not e.weiter:
            return False
        self.einrichtung = None
        self.gezeigt = "einrichtung"
        return True

    def _waehle_ordner(self):
        """Fuer den Knopf "Ordner waehlen" der Einrichtung: der Ordnerdialog von Windows. Pfad oder None."""
        import webview
        art_ = getattr(getattr(webview, "FileDialog", None), "FOLDER", None)
        if art_ is None:
            art_ = getattr(webview, "FOLDER_DIALOG")
        r = self.fenster.create_file_dialog(art_)
        return (r[0] if isinstance(r, (list, tuple)) else r) if r else None

    def _lies_anforderung(self):
        ziel = self.daten / ANFORDERUNG
        try:
            text = ziel.read_text(encoding="utf8").strip()
        except OSError:
            return None
        try:
            schranke.loesche(ziel)
        except OSError:
            pass
        return text if text.startswith("/") else "/"

    def _merke_pfad(self):
        try:
            url = self.fenster.get_current_url()
            if url and not ist_extern(url, self.port or 0):
                self.pfad = pfad_aus(url)
        except Exception:
            pass

    def _wache(self):
        while not self._ende.wait(TAKT):
            try:
                self.pruefe()
            except Exception:
                if self._ende.is_set():
                    return
                protokoll.fehler("Programmfenster: Lage des Sammlers nicht pruefbar")
                self._ende.wait(10)

    # ---- Ereignisse ----
    def _geladen(self):
        """Ein Link nach draussen (falls es je einen gibt) oeffnet im Standardbrowser; das Fenster bleibt auf der Seite."""
        try:
            url = self.fenster.get_current_url()
            if self.port and ist_extern(url, self.port):
                protokoll.log("Programmfenster: Adresse nach draussen im Browser geoeffnet: %s" % url)
                webbrowser.open(url)
                self.fenster.load_url(adresse(self.port, self.pfad))
            elif url and self.port:
                self.pfad = pfad_aus(url)
            # F5 laedt die Seite neu (pywebview schaltet die Browser-Tasten sonst ab); einmal je geladener Seite
            self.fenster.evaluate_js(F5_SKRIPT)
        except Exception:
            protokoll.fehler("Programmfenster: Pruefung nach dem Laden ging nicht")

    def _gezeigt(self):
        if self.probe:
            return
        try:
            schranke.schreibe_bytes(self.daten / LAUF, json.dumps(dict(pid=os.getpid())).encode("utf8"))
        except Exception:
            protokoll.fehler("Programmfenster: daten\\fenster.lauf nicht geschrieben")

    def _schliesst(self):
        """Groesse und Lage merken. Nimmt die Werte vor dem Maximieren/Minimieren (RestoreBounds), in logischen Punkten."""
        if self.probe:
            return
        try:
            f = self.fenster.native
            staat = str(f.WindowState)
            b = f.Bounds if staat == "Normal" else f.RestoreBounds
            s = getattr(f, "_scale", 1.0) or 1.0
            schreibe_zustand(self.daten, dict(x=int(b.X / s), y=int(b.Y / s), breite=int(b.Width / s), hoehe=int(b.Height / s),
                                              maximiert=staat == "Maximized"))
        except Exception:
            protokoll.fehler("Programmfenster: Groesse und Lage nicht gemerkt")

    # ---- Start ----
    def zeige(self):
        import logging
        import webview                      # die einzige Fremdbibliothek (O1), nur hier
        logging.getLogger("pywebview").addHandler(_protokollweiche())
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True       # target=_blank in den Standardbrowser
        webview.settings["ALLOW_DOWNLOADS"] = False
        _setze_app_kennung()
        bildschirme = []
        try:
            bildschirme = [(b.x, b.y, b.width, b.height) for b in webview.screens]
        except Exception:
            pass
        z = auf_bildschirm(lies_zustand(self.daten), bildschirme)
        url = html_ = None
        if self.einrichtung is not None:
            anfang = "einrichtung"
            url = self.einrichtung.adresse + "/einrichtung"
            self.einrichtung.mit_fenster = True
            self.einrichtung.ordner_waehlen = self._waehle_ordner
        else:
            lage = sammler_lage(self.konfig)
            anfang = ansicht(lage["zustand"])
            if anfang == "seite":
                self.port = lage["port"]
                url = adresse(self.port, self.pfad)
            else:
                html_ = hinweis_html(anfang)
        self.gezeigt = anfang
        self.fenster = webview.create_window(
            TITEL, url=url, html=html_, js_api=_Schnittstelle(self), width=z["breite"], height=z["hoehe"], x=z.get("x"), y=z.get("y"),
            min_size=KLEINSTE, maximized=z["maximiert"], background_color=HINTERGRUND, text_select=True, zoomable=True)
        self.fenster.events.loaded += self._geladen
        self.fenster.events.shown += self._gezeigt
        self.fenster.events.closing += self._schliesst
        ico = None
        try:
            from . import tray
            ico = tray.symbol()                 # dasselbe Programmsymbol wie im Infobereich und an der .exe (S19)
        except Exception:
            protokoll.fehler("Programmfenster: Programmsymbol nicht ladbar; es kommt das Symbol von Python")
        protokoll.log("Programmfenster geoeffnet (%s)" % (url or "Hinweis: " + anfang))
        try:
            # self._wache laeuft in einem eigenen Faden, sobald das Fenster steht
            webview.start(self._wache, gui="edgechromium", icon=str(ico) if ico else None, private_mode=True)
        finally:
            self._ende.set()
            try:
                schranke.loesche(self.daten / LAUF)
            except OSError:
                pass
        protokoll.log("Programmfenster geschlossen")


# ---------------------------------------------------------------------------
# Rueckfaelle und der Befehl
# ---------------------------------------------------------------------------

def warte_auf_seite(konfig, sekunden=20, schlaf=time.sleep):
    """Fuer Edge und Browser: wartet, bis die Seite des Sammlers da ist; startet ihn, wenn er nicht laeuft. Port oder None."""
    lage = sammler_lage(konfig)
    if lage["zustand"] == "aus":
        try:
            starte_prozess(*befehl_sammler())
            protokoll.log("Programmfenster: Sammler gestartet, weil er nicht lief")
        except Exception:
            protokoll.fehler("Programmfenster: Sammler liess sich nicht starten")
            return None
    ende = time.monotonic() + sekunden
    while lage["zustand"] != "laeuft" and time.monotonic() < ende and lage["zustand"] != "seite_aus":
        schlaf(0.5)
        lage = sammler_lage(konfig)
    return lage["port"]


def oeffne_rueckfall(weg, url, edge=None, starter=None, browser=None):
    """Edge im App-Modus oder der Standardbrowser. Gibt den genommenen Weg zurueck."""
    starter, browser = starter or starte_prozess, browser or webbrowser.open
    if weg == "edge" and edge:
        try:
            starter([edge, "--app=" + url], None)
            return "edge"
        except Exception:
            protokoll.fehler("Programmfenster: Edge im App-Modus liess sich nicht starten; es kommt der Standardbrowser")
    browser(url)
    return "browser"


EINRICHTUNG_WARTEN = 30 * 60        # Rueckfall ohne Programmfenster: so lange haelt der Server der Einrichtung durch


def befehl_einrichtung(args, fehler=None, probe=False, daten=None, pfad=None):
    """Der erste Start (IN2): keine gueltige einstellungen.toml. Zeigt die Einrichtungsseite im Programmfenster (oder, ohne
    pywebview, in Edge im App-Modus bzw. im Browser). fehler: der KonfigFehler beim Laden (KonfigFehlt = es gibt noch keine Datei;
    sonst ist die Datei da, aber nicht lesbar: dann nur ein Hinweis, nichts wird geschrieben). probe: zum Ausprobieren, schreibt
    nur nach daten\\einrichtung_probe\\einstellungen.toml, installiert nichts, startet nichts."""
    from .fenster import einrichtungseiten
    daten = Path(daten or konfigm.PROJEKT / "daten")
    schranke.ordner(daten)
    protokoll.richte_ein(daten)
    if probe:
        pfad = pfad or daten / einrichtungseiten.PROBE_ORDNER / "einstellungen.toml"
    kaputt = None if fehler is None or isinstance(fehler, konfigm.KonfigFehlt) else str(fehler)
    # Eigene Sperre fuer den Probelauf: ein offenes Programmfenster (Robs) bleibt davon unberuehrt.
    s = sperre.Sperre(daten / ("einrichtung_probe.sperre" if probe else SPERRE))
    if not s.nimm():
        if not probe:
            hole_nach_vorn(daten)
        protokoll.log("Programmfenster: zweiter Start waehrend der Einrichtung")
        return 0
    server = None
    try:
        einr = einrichtungseiten.Einrichtung(pfad=pfad, daten=daten, probe=probe, konfig_fehler=kaputt)
        server = einrichtungseiten.starte(einr)
        protokoll.log("Programmfenster: Einrichtung%s (%s)" % (" (Probelauf)" if probe else "", kaputt or "noch keine einstellungen.toml"))
        hat_webview = webview_da() and "--edge" not in args and "--browser" not in args
        laufzeit = laufzeit_da() if hat_webview else False
        if hat_webview and laufzeit:
            try:
                Programm(None, "/", einrichtung=einr).zeige()
                return 0
            except Exception:
                protokoll.fehler("Programmfenster liess sich fuer die Einrichtung nicht oeffnen; Rueckfall auf Edge oder den Browser")
        edge = None if "--browser" in args else edge_pfad()
        oeffne_rueckfall("edge" if edge else "browser", einr.adresse + "/einrichtung", edge)
        return warte_auf_einrichtung(einr)
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
        s.gib_frei()


def warte_auf_einrichtung(einr, sekunden=EINRICHTUNG_WARTEN, schlaf=time.sleep, starter=None):
    """Rueckfall ohne Programmfenster: haelt den Server der Einrichtung, bis "Loslegen" durch ist, startet dann den Sammler (nicht
    im Probelauf) und laesst der Seite "Fertig" noch etwas Zeit. 0, wenn die Einrichtung durch ist, sonst 1."""
    ende = time.monotonic() + sekunden
    while einr.konfig is None and time.monotonic() < ende:
        schlaf(0.5)
    if einr.konfig is None:
        protokoll.log("Programmfenster: Einrichtung nicht abgeschlossen; der Server der Einrichtung endet", "warnung")
        return 1
    if not einr.probe:
        try:
            (starter or starte_prozess)(*befehl_sammler())
            protokoll.log("Programmfenster: Einrichtung abgeschlossen, Sammler gestartet")
        except Exception:
            protokoll.fehler("Programmfenster: Sammler liess sich nach der Einrichtung nicht starten")
    for _ in range(120):                                # die Seite "Fertig" noch abholen lassen
        schlaf(0.5)
    return 0


def einrichtung_zeigen(befehl_, args, fehler):
    """Weiche fuer __main__: `fenster` oder `oeffne` ohne gueltige einstellungen.toml zeigt die Einrichtung statt einer Meldung,
    die in GROB.exe niemand sieht. `oeffne` startet dafuer das Fenster als eigenen Prozess."""
    if befehl_ == "oeffne":
        try:
            starte_prozess(*befehl_fenster("/"))
            print("Noch nicht eingerichtet: Das Programmfenster GROB öffnet sich mit der Einrichtung.")
            return 0
        except OSError as ex:
            print("%s (%s)" % (fehler, ex))
            return 1
    return befehl_einrichtung(args, fehler)


def befehl(konfig, args):
    """`python -m handel fenster [/pfad] [--edge | --browser]`: die Seiten im Programmfenster. Mit --edge oder --browser den
    Rueckfall erzwingen (zum Ausprobieren)."""
    schranke.ordner(konfig.daten)
    protokoll.richte_ein(konfig.daten)
    pfad = next((a for a in args if a.startswith("/")), "/")
    art_ = "browser" if "--browser" in args else art(konfig)
    hat_webview = webview_da() and "--edge" not in args
    laufzeit = laufzeit_da() if hat_webview else False
    edge = edge_pfad() if not (hat_webview and laufzeit) or "--edge" in args else None
    weg = waehle_weg(art_, hat_webview, laufzeit, edge)
    if weg == "programm":
        s = sperre.Sperre(konfig.daten / SPERRE)
        if not s.nimm():
            try:
                schranke.schreibe_bytes(konfig.daten / ANFORDERUNG, pfad.encode("utf8"))
            except OSError:
                pass
            hole_nach_vorn(konfig.daten)
            protokoll.log("Programmfenster: zweiter Start, das laufende Fenster zeigt %s" % pfad)
            return 0
        try:
            schranke.loesche(konfig.daten / ANFORDERUNG)
            Programm(konfig, pfad).zeige()
            return 0
        except Exception:
            protokoll.fehler("Programmfenster liess sich nicht öffnen; Rückfall auf Edge im App-Modus oder den Browser")
            edge = edge_pfad()
            weg = "edge" if edge else "browser"
        finally:
            s.gib_frei()
    elif art_ == "programm":
        grund = ("--edge verlangt" if "--edge" in args else "pywebview oder pythonnet fehlt" if not hat_webview
                 else "WebView2-Laufzeit oder .NET 4.6.2 fehlt")
        protokoll.log("Programmfenster nicht möglich (%s); Rückfall: %s" % (grund, "Edge im App-Modus" if weg == "edge" else "Standardbrowser"), "warnung")
    port = warte_auf_seite(konfig)
    if port is None:
        protokoll.log("Programmfenster: Die Seite des Sammlers ist nicht erreichbar; es öffnet sich nichts", "warnung")
        print("Die Seite des Sammlers ist nicht erreichbar. Näheres steht in daten\\protokoll.log.")
        return 1
    return 0 if oeffne_rueckfall(weg, adresse(port, pfad), edge) else 1
