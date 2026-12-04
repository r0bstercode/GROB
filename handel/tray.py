"""Symbol im Infobereich von Windows (unten rechts neben der Uhr), solange der Sammler laeuft.

Es zeigt, dass GROB sammelt und wie viele Maerkte (eigener Markt und Vergleichsmaerkte), damit nach Wochen sichtbar
bleibt, dass noch etwas laeuft. Linksklick oder Doppelklick oeffnet die Uebersicht, je nach [fenster] art im Programmfenster
(eigener Prozess, handel\\programmfenster.py; Voreinstellung) oder im Browser; Rechtsklick ein kleines Menue mit
Infozeilen (Preise, Vergleichsmaerkte, wann Daten.lua zuletzt geschrieben wurde), "Daten jetzt schreiben" (legt
daten\\export.anforderung ab, die Hauptschleife schreibt dann sofort), "Jetzt nach neuer Fassung suchen" (nur mit [schalter]
update_pruefung; updatepruefung.pruefe_jetzt in einem eigenen Faden, hoechstens einmal je Minute, das Ergebnis als Sprechblase)
und "GROB beenden" (legt dieselbe Anforderungsdatei ab wie `python -m handel stopp`).

Ist die Seite aus ([fenster] seite = false, GS9), fehlen die Menuepunkte zum Oeffnen; ein Linksklick zeigt dann das Menue.
Angezeigt wird der Name "GROB"; Paket und Ordner heissen weiter handel (D12 offen).

Aufbau: ein eigener Faden im Prozess des Sammlers mit einem unsichtbaren Fenster fuer die Nachrichten von Windows
(Shell_NotifyIconW, nur ctypes). Der Faden liest einmal je Minute lesend aus der Datenbank (eigene Verbindung, nur_lesen) und
frischt den Text unter dem Mauszeiger auf. Jeder Fehler wird einmal ins Protokoll geschrieben; der Sammler laeuft dann ohne
Symbol weiter. Abschaltbar mit [fenster] tray = false.

Der obere Teil (Texte, Lage, .ico) kommt ohne Fenster aus und ist getestet; der untere Teil spricht mit Windows.
"""

import struct
import sys
import threading
import time
import webbrowser
from pathlib import Path

from . import protokoll, schranke

TIPP_HOECHSTENS = 127           # szTip hat 128 Zeichen einschliesslich der abschliessenden Null
ALT_NACH = 150 * 60             # wie die Startseite: Preise aelter als 150 Minuten gelten als alt
AUFFRISCHEN_MS = 60 * 1000
# Programmsymbol (S19): selbst gezeichnet von bau\zeichne_symbol.py, mit 16 bis 256 Punkten. Dasselbe Bild fuer Infobereich,
# Programmfenster, Taskleiste und die .exe. Bis 03.12.2026 war es das Muenzbild 237618 aus den Spieldaten; das hat nur 16 x 16
# Punkte und wurde in der Taskleiste (24 bis 48 Punkte) hochgerechnet, darum sah es grob aus.
SYMBOL = Path(__file__).resolve().parent / "grob.ico"
PNG_SIGNATUR = b"\x89PNG\r\n\x1a\n"

# Menuebefehle
UEBERSICHT, STATUS, VERGLEICH, SCHREIBEN, FASSUNG, EINRICHTUNG, BEENDEN = 1, 2, 3, 4, 5, 6, 9
NAME = "GROB"                   # Anzeigename (Geschaeftsstelle fuer Renditeoptimierung und Buchhaltung)
PFAD = {UEBERSICHT: "/", STATUS: "/system", VERGLEICH: "/analysen?r=vergleich", EINRICHTUNG: "/einrichtung"}


# ---------------------------------------------------------------------------
# Lage und Texte (ohne Fenster)
# ---------------------------------------------------------------------------

def lage(con, konfig, jetzt):
    """Was das Symbol zeigt, mit zwei kleinen lesenden Abfragen: Zeit des neuesten ausgewerteten Stundenstands des eigenen
    Markts (wie lager.Markt) und die Kurzlage der Vergleichsmaerkte."""
    from . import abfragen
    from .sammler import vergleich
    p = con.execute("SELECT MAX(download_time) FROM stand WHERE tag=? AND markt=? AND ausgewertet>0 AND abweichend=0",
                    (abfragen.DATA, konfig["markt"]["realm"])).fetchone()[0]
    return dict(preis=p, vergleich=vergleich.lage(con, konfig, jetzt), daten=daten_stand(konfig))


def daten_stand(konfig):
    """Wann Daten.lua zuletzt geschrieben wurde: dict(installiert, zeit). zeit ist die Aenderungszeit der massgeblichen Datei
    (addon_export.exportziele) oder None; installiert False, wenn das Addon fehlt (dann schreibt GROB nichts). Nur lesend."""
    from . import addon_export
    ziele = addon_export.exportziele(konfig)
    if not ziele:
        return dict(installiert=False, zeit=None)
    try:
        return dict(installiert=True, zeit=int((ziele[0][1] / addon_export.DATEN).stat().st_mtime))
    except OSError:
        return dict(installiert=True, zeit=None)


def _alter(sekunden):
    stunden = int(sekunden // 3600)
    return "%d Std." % stunden if stunden < 48 else "%d Tage" % (stunden // 24)


def _uhr(zeit, jetzt):
    t, h = time.localtime(zeit), time.localtime(jetzt)
    return time.strftime("%H:%M" if t[:3] == h[:3] else "%d.%m. %H:%M", t)


def tooltip(l, jetzt):
    """Der Text unter dem Mauszeiger, hoechstens TIPP_HOECHSTENS Zeichen."""
    if l is None:
        text = NAME + " sammelt"
    elif not l.get("preis"):
        text = NAME + " · keine Preise"
    elif jetzt - l["preis"] > ALT_NACH:
        text = NAME + " · Preise %s alt" % _alter(jetzt - l["preis"])
    else:
        n = l["vergleich"]["maerkte"] if l["vergleich"]["an"] else 0
        text = NAME + " sammelt · eigener Markt" + ((" + %d Vergleichsm%s" % (n, "arkt" if n == 1 else "ärkte")) if n else "")
    return text[:TIPP_HOECHSTENS]


def vergleich_zeile(v):
    """Die Infozeile der Vergleichsmaerkte; ist die Erinnerung faellig, steht dort sie."""
    from .sammler import vergleich
    erinnerung = vergleich.erinnerung_text(v)
    if erinnerung:
        return erinnerung
    if not v["an"]:
        return "Vergleichsmärkte: aus"
    if not v["seit"]:
        return "Vergleichsmärkte: %d eingetragen, noch keine Daten" % v["maerkte"]
    return "Vergleichsmärkte: %d laufen seit %s" % (v["maerkte"], time.strftime("%d.%m.", time.localtime(v["seit"])))


def daten_zeile(d, jetzt):
    """Die Infozeile zu Daten.lua (None, wenn die Lage nichts dazu sagt)."""
    if not d:
        return None
    if not d.get("installiert"):
        return "Daten.lua: Addon nicht installiert"
    if not d.get("zeit"):
        return "Daten.lua: noch nicht geschrieben"
    return "Daten.lua geschrieben %s" % _uhr(d["zeit"], jetzt)


def menue(l, jetzt, seite=True, fassung=False):
    """Die Zeilen des Rechtsklick-Menues: [(befehl, text)]. befehl None = graue Infozeile, "-" = Trennstrich.
    seite False ([fenster] seite = false): keine Punkte zum Oeffnen, dafuer eine Infozeile, dass die Seite aus ist.
    fassung: der Punkt "Jetzt nach neuer Fassung suchen" (nur mit eingeschalteter Update-Pruefung)."""
    zeilen = [(UEBERSICHT, "Übersicht öffnen"), (STATUS, "Status öffnen")] if seite else []
    if l is None:
        zeilen.append((None, "Lage gerade nicht lesbar"))
    else:
        zeilen.append((None, ("Eigener Markt: Preise von %s" % _uhr(l["preis"], jetzt)) if l.get("preis") else "Eigener Markt: noch keine Preise"))
        zeilen.append((None, vergleich_zeile(l["vergleich"])))
        d = daten_zeile(l.get("daten"), jetzt)
        if d:
            zeilen.append((None, d))
    if seite:
        zeilen.append((VERGLEICH, "Vergleichsmärkte öffnen"))
        zeilen.append((EINRICHTUNG, "Einrichtung öffnen"))         # Addon ins Spiel bringen, nach neuer Fassung suchen
    else:
        zeilen.append((None, "Seite aus: nur Daten.lua"))
    zeilen += [("-", ""), (SCHREIBEN, "Daten jetzt schreiben")]
    if fassung:
        zeilen.append((FASSUNG, "Jetzt nach neuer Fassung suchen"))
    zeilen.append((BEENDEN, NAME + " beenden"))
    return zeilen


# ---------------------------------------------------------------------------
# Symboldatei
# ---------------------------------------------------------------------------

def ico_aus_png(png):
    """Eine .ico-Datei mit genau einem Bild, das als PNG eingebettet ist (geht seit Windows Vista). ValueError, wenn png kein
    PNG bis 256 x 256 Punkte ist."""
    if png[:8] != PNG_SIGNATUR or png[12:16] != b"IHDR" or len(png) < 33:
        raise ValueError("kein PNG")
    breite, hoehe = struct.unpack(">II", png[16:24])
    if not (0 < breite <= 256 and 0 < hoehe <= 256):
        raise ValueError("PNG zu gross fuer ein Symbol: %d x %d" % (breite, hoehe))
    kopf = struct.pack("<HHH", 0, 1, 1)                                   # reserviert, Typ 1 = Symbol, ein Bild
    eintrag = struct.pack("<BBBBHHII", breite % 256, hoehe % 256, 0, 0, 1, 32, len(png), 6 + 16)   # 256 steht als 0
    return kopf + eintrag + png


def symbol():
    """Der Pfad des Programmsymbols (handel\\grob.ico) oder None, wenn die Datei fehlt (dann das Windows-Symbol)."""
    return SYMBOL if SYMBOL.is_file() else None


def baue_ico(konfig=None):
    """Alter Name (bis 03.12.2026 schrieb er daten\\tray.ico aus dem Muenzbild): gibt jetzt das Programmsymbol zurueck."""
    return symbol()


# ---------------------------------------------------------------------------
# Windows (ctypes)
# ---------------------------------------------------------------------------

WM_DESTROY, WM_CLOSE, WM_NULL, WM_TIMER, WM_CONTEXTMENU = 0x0002, 0x0010, 0x0000, 0x0113, 0x007B
WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP, WM_APP = 0x0202, 0x0203, 0x0205, 0x8000
WM_INFO = WM_APP + 2            # eigene Nachricht: Ergebnis der Suche nach neuer Fassung als Sprechblase zeigen
NIN_SELECT, NIN_KEYSELECT = 0x0400, 0x0401
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x01, 0x02, 0x04, 0x10
NIIF_INFO = 0x01
MF_STRING, MF_GRAYED, MF_SEPARATOR = 0x0000, 0x0001, 0x0800
TPM_RIGHTBUTTON, TPM_NONOTIFY, TPM_RETURNCMD = 0x0002, 0x0080, 0x0100
IMAGE_ICON, LR_LOADFROMFILE, IDI_APPLICATION = 1, 0x0010, 32512
SM_CXSMICON, SM_CYSMICON = 49, 50
DPI_PRO_BILDSCHIRM_V2 = -4      # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2


def symbolgroesse(dpi):
    """Seitenlaenge des kleinen Symbols in Punkten bei dieser Skalierung (96 dpi = 100 %): 16, 20, 24, 32 ..."""
    try:
        dpi = int(dpi)
    except (TypeError, ValueError):
        dpi = 96
    return max(16, (16 * (dpi if dpi > 0 else 96) + 48) // 96)


def _win32():
    """Laedt die Funktionen von Windows mit festen Argumenttypen (eigene WinDLL-Objekte, nichts Globales). Nur unter Windows."""
    import ctypes
    from ctypes import wintypes as w

    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [("cbSize", w.UINT), ("style", w.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", w.HINSTANCE), ("hIcon", w.HICON), ("hCursor", w.HANDLE),
                    ("hbrBackground", w.HBRUSH), ("lpszMenuName", w.LPCWSTR), ("lpszClassName", w.LPCWSTR), ("hIconSm", w.HICON)]

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", w.DWORD), ("Data2", w.WORD), ("Data3", w.WORD), ("Data4", ctypes.c_ubyte * 8)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uID", w.UINT), ("uFlags", w.UINT), ("uCallbackMessage", w.UINT),
                    ("hIcon", w.HICON), ("szTip", ctypes.c_wchar * 128), ("dwState", w.DWORD), ("dwStateMask", w.DWORD),
                    ("szInfo", ctypes.c_wchar * 256), ("uVersion", w.UINT), ("szInfoTitle", ctypes.c_wchar * 64),
                    ("dwInfoFlags", w.DWORD), ("guidItem", GUID), ("hBalloonIcon", w.HICON)]

    u = ctypes.WinDLL("user32", use_last_error=True)
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    s = ctypes.WinDLL("shell32", use_last_error=True)

    def f(dll, name, rueck, *argumente):
        fn = getattr(dll, name)
        fn.restype, fn.argtypes = rueck, list(argumente)
        return fn

    class W:
        pass
    x = W()
    x.ctypes, x.wintypes, x.WNDPROC, x.WNDCLASSEXW, x.NOTIFYICONDATAW = ctypes, w, WNDPROC, WNDCLASSEXW, NOTIFYICONDATAW
    x.GetModuleHandleW = f(k, "GetModuleHandleW", w.HMODULE, w.LPCWSTR)
    x.RegisterClassExW = f(u, "RegisterClassExW", w.ATOM, ctypes.POINTER(WNDCLASSEXW))
    x.UnregisterClassW = f(u, "UnregisterClassW", w.BOOL, w.LPCWSTR, w.HINSTANCE)
    x.CreateWindowExW = f(u, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                          ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID)
    x.DestroyWindow = f(u, "DestroyWindow", w.BOOL, w.HWND)
    x.DefWindowProcW = f(u, "DefWindowProcW", LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
    x.GetMessageW = f(u, "GetMessageW", w.BOOL, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
    x.TranslateMessage = f(u, "TranslateMessage", w.BOOL, ctypes.POINTER(w.MSG))
    x.DispatchMessageW = f(u, "DispatchMessageW", LRESULT, ctypes.POINTER(w.MSG))
    x.PostMessageW = f(u, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
    x.PostQuitMessage = f(u, "PostQuitMessage", None, ctypes.c_int)
    x.RegisterWindowMessageW = f(u, "RegisterWindowMessageW", w.UINT, w.LPCWSTR)
    x.SetTimer = f(u, "SetTimer", ctypes.c_size_t, w.HWND, ctypes.c_size_t, w.UINT, ctypes.c_void_p)
    x.KillTimer = f(u, "KillTimer", w.BOOL, w.HWND, ctypes.c_size_t)
    x.LoadImageW = f(u, "LoadImageW", w.HANDLE, w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT)
    x.LoadIconW = f(u, "LoadIconW", w.HICON, w.HINSTANCE, ctypes.c_void_p)
    x.DestroyIcon = f(u, "DestroyIcon", w.BOOL, w.HICON)
    x.GetSystemMetrics = f(u, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
    x.CreatePopupMenu = f(u, "CreatePopupMenu", w.HMENU)
    x.AppendMenuW = f(u, "AppendMenuW", w.BOOL, w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR)
    x.SetMenuDefaultItem = f(u, "SetMenuDefaultItem", w.BOOL, w.HMENU, w.UINT, w.UINT)
    x.TrackPopupMenu = f(u, "TrackPopupMenu", w.BOOL, w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, ctypes.c_void_p)
    x.DestroyMenu = f(u, "DestroyMenu", w.BOOL, w.HMENU)
    x.GetCursorPos = f(u, "GetCursorPos", w.BOOL, ctypes.POINTER(w.POINT))
    x.SetForegroundWindow = f(u, "SetForegroundWindow", w.BOOL, w.HWND)
    x.Shell_NotifyIconW = f(s, "Shell_NotifyIconW", w.BOOL, w.DWORD, ctypes.POINTER(NOTIFYICONDATAW))
    # ab Windows 10 1607; fehlen sie, bleibt es bei 16 Punkten (Windows rechnet hoch)
    for name, rueck, argumente in (("SetThreadDpiAwarenessContext", ctypes.c_ssize_t, (ctypes.c_ssize_t,)),
                                   ("GetDpiForWindow", w.UINT, (w.HWND,))):
        try:
            setattr(x, name, f(u, name, rueck, *argumente))
        except AttributeError:
            setattr(x, name, None)
    return x


class Symbol:
    """Das Symbol mit seinem Faden. starte() kehrt sofort zurueck; stoppe() beendet den Faden und entfernt das Symbol.

    lage_holen: liefert die Lage (Standard: eigene lesende Verbindung zur Datenbank). beenden: wird bei "GROB beenden"
    aufgerufen. oeffne: oeffnet eine Adresse (Standard: Programmfenster oder Browser nach [fenster] art). port None: die Seite ist
    aus (kein Oeffnen). schreiben: wird bei
    "Daten jetzt schreiben" aufgerufen (Standard: dienst.fordere_export, die Anforderungsdatei in daten\\)."""

    def __init__(self, konfig, beenden, port, lage_holen=None, oeffne=None, schreiben=None, fassung_suchen=None):
        self.konfig, self.beenden, self.port = konfig, beenden, port
        self.seite = port is not None
        self.lage_holen = lage_holen or self._lage_aus_db
        self.oeffne_adresse = oeffne or self._oeffne_nach_art
        self.schreiben = schreiben or self._fordere_export
        self.fassung_suchen = fassung_suchen or self._fassung_aus_db       # -> Ergebnis wie updatepruefung.pruefe_jetzt
        self._info_text = None
        self.faden = None
        self.hwnd = None
        self.angelegt = False           # True, sobald Shell_NotifyIconW(NIM_ADD) gelang
        self.ergebnisse = {}            # letzte Rueckgabe je Aufruf, fuer die Pruefung von Hand
        self.lage = None
        self.tipp = NAME + " sammelt"
        self._ende = threading.Event()
        self._bereit = threading.Event()
        self._gemeldet = set()
        self._erinnert = False
        self._zuletzt_geoeffnet = 0.0
        self._w = None
        self._icon = None
        self._icon_eigen = False

    # ---- von aussen ----
    def starte(self):
        self.faden = threading.Thread(target=self._lauf, name="tray", daemon=True)
        self.faden.start()
        return self

    def warte_bereit(self, sekunden=5):
        return self._bereit.wait(sekunden)

    def stoppe(self, warte=5.0):
        """Beendet den Faden: WM_CLOSE an das Fenster, dann hoechstens warte Sekunden warten. Wirft nie."""
        self._ende.set()
        try:
            if self.hwnd and self._w is not None:
                self._w.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
            if self.faden is not None and self.faden is not threading.current_thread():
                self.faden.join(warte)
        except Exception:
            self._fehler("stopp", "Symbol im Infobereich: Beenden mit Fehler")

    # ---- Faden ----
    def _fehler(self, schluessel, text):
        """Jeder Fehler einmal ins Protokoll (je Art), danach still."""
        if schluessel in self._gemeldet:
            return
        self._gemeldet.add(schluessel)
        protokoll.fehler(text)

    def _oeffne_nach_art(self, url):
        """[fenster] art = "programm": das Programmfenster als eigener Prozess (der Sammler bleibt unberuehrt); "browser": Browser."""
        try:
            from . import programmfenster
            programmfenster.oeffne(self.konfig, url)
        except Exception:
            self._fehler("oeffnen", "Symbol im Infobereich: Programmfenster nicht startbar; die Seite oeffnet sich im Browser")
            webbrowser.open(url)

    def _fordere_export(self):
        from . import dienst
        dienst.fordere_export(self.konfig.daten, "Symbol im Infobereich")

    def _fassung_aus_db(self):
        """Jetzt nach neuer Fassung suchen: eigene schreibende Verbindung (das Ergebnis wird gemerkt wie bei der taeglichen Pruefung)."""
        from . import updatepruefung
        from .daten import db as dbm
        con = dbm.verbinde(self.konfig.db_pfad)
        try:
            return updatepruefung.pruefe_jetzt(con, self.konfig)
        finally:
            con.close()

    def _mit_fassung(self):
        try:
            from . import netz
            return netz.update_an(self.konfig)
        except Exception:
            return False

    def _suche_fassung(self):
        """In einem eigenen Faden (die Antwort von GitHub kann bis 20 Sekunden dauern; das Menue bleibt bedienbar). Das Ergebnis
        kommt als Sprechblase am Symbol. Gibt den Faden zurueck."""
        def lauf():
            from . import updatepruefung
            try:
                text = updatepruefung.ergebnis_text(self.fassung_suchen())
            except Exception:
                self._fehler("fassung", "Symbol im Infobereich: Suche nach neuer Fassung ging nicht")
                text = "Die Suche nach einer neuen Fassung ging nicht. Einzelheiten stehen in daten\\protokoll.log."
            self.ergebnisse["fassung"] = text
            self._info_text = text
            try:
                if self.hwnd and self._w is not None:
                    self._w.PostMessageW(self.hwnd, WM_INFO, 0, 0)          # die Sprechblase zeigt der Faden des Fensters
            except Exception:
                self._fehler("fassung_info", "Symbol im Infobereich: Ergebnis der Suche nicht angezeigt")
        f = threading.Thread(target=lauf, name="tray-fassung", daemon=True)
        f.start()
        return f

    def _zeige_info(self):
        """Die Sprechblase mit dem Ergebnis der Suche nach neuer Fassung (im Faden des Fensters)."""
        text = self._info_text
        if not text or not self.angelegt or self._w is None:
            return
        w = self._w
        d = self._daten(NIF_INFO)
        d.szInfoTitle, d.szInfo, d.dwInfoFlags = NAME, text[:255], NIIF_INFO
        self.ergebnisse["NIF_INFO_FASSUNG"] = bool(w.Shell_NotifyIconW(NIM_MODIFY, w.ctypes.byref(d)))

    def _lage_aus_db(self):
        from .daten import db as dbm
        con = dbm.verbinde(self.konfig.db_pfad, nur_lesen=True)
        try:
            return lage(con, self.konfig, int(time.time()))
        finally:
            con.close()

    def _lauf(self):
        klasse, instanz = None, None
        try:
            self._w = w = _win32()
            if w.SetThreadDpiAwarenessContext is not None:
                # Nur dieser Faden (der Sammler hat kein anderes Fenster): Windows nennt die echte Skalierung, das Symbol kommt in
                # passender Groesse aus der .ico statt hochgerechnet (S19).
                self.ergebnisse["dpi_faden"] = bool(w.SetThreadDpiAwarenessContext(DPI_PRO_BILDSCHIRM_V2))
            instanz = w.GetModuleHandleW(None)
            klasse = "GrobSymbol_%d_%d" % (id(self), threading.get_ident())
            self._proc = w.WNDPROC(self._fensterproc)       # Verweis halten, sonst raeumt Python den Rueckruf weg
            wc = w.WNDCLASSEXW(cbSize=w.ctypes.sizeof(w.WNDCLASSEXW), lpfnWndProc=self._proc, hInstance=instanz, lpszClassName=klasse)
            self.ergebnisse["RegisterClassExW"] = atom = w.RegisterClassExW(w.ctypes.byref(wc))
            if not atom:
                klasse = None
                raise OSError("RegisterClassExW: Fehler %d" % w.ctypes.get_last_error())
            self.WM_SYMBOL = WM_APP + 1
            self.WM_TASKBAR = w.RegisterWindowMessageW("TaskbarCreated")      # Explorer neu gestartet: Symbol neu anlegen
            # ein gewoehnliches, nie gezeigtes Fenster (kein reines Nachrichtenfenster, sonst kaeme TaskbarCreated nicht an)
            self.hwnd = w.CreateWindowExW(0, klasse, NAME, 0, 0, 0, 0, 0, None, None, instanz, None)
            self.ergebnisse["CreateWindowExW"] = bool(self.hwnd)
            if not self.hwnd:
                raise OSError("CreateWindowExW: Fehler %d" % w.ctypes.get_last_error())
            self._lade_icon()
            self._auffrischen(nur_lage=True)
            self._melde_an()
            self.ergebnisse["SetTimer"] = w.SetTimer(self.hwnd, 1, AUFFRISCHEN_MS, None)
            self._bereit.set()
            if self._ende.is_set():                         # stoppe() kam, bevor das Fenster stand
                w.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
            msg = w.wintypes.MSG()
            while True:
                r = w.GetMessageW(w.ctypes.byref(msg), None, 0, 0)
                if r == 0 or r == -1:
                    break
                w.TranslateMessage(w.ctypes.byref(msg))
                w.DispatchMessageW(w.ctypes.byref(msg))
        except Exception:
            self._fehler("lauf", "Symbol im Infobereich nicht gestartet oder mit Fehler beendet; der Sammler laeuft ohne Symbol weiter")
        finally:
            self._bereit.set()
            self._aufraeumen(klasse, instanz)

    def _aufraeumen(self, klasse, instanz):
        w = self._w
        if w is None:
            return
        try:
            if self.angelegt:
                self._entferne()
            if self.hwnd:
                w.DestroyWindow(self.hwnd)          # schlaegt fehl, wenn es schon weg ist; das ist gleich
                self.hwnd = None
            if self._icon and self._icon_eigen:
                w.DestroyIcon(self._icon)
            self._icon = None
            if klasse:
                w.UnregisterClassW(klasse, instanz)
        except Exception:
            self._fehler("aufraeumen", "Symbol im Infobereich: Aufraeumen mit Fehler")

    def _lade_icon(self):
        w = self._w
        try:
            pfad = symbol()
            if pfad is not None:
                groesse = w.GetSystemMetrics(SM_CXSMICON)
                if w.GetDpiForWindow is not None and self.ergebnisse.get("dpi_faden"):
                    groesse = symbolgroesse(w.GetDpiForWindow(self.hwnd))
                self.ergebnisse["symbolgroesse"] = groesse
                self._icon = w.LoadImageW(None, str(pfad), IMAGE_ICON, groesse, groesse, LR_LOADFROMFILE)
                self._icon_eigen = bool(self._icon)
        except Exception:
            self._fehler("icon", "Symbol im Infobereich: Programmsymbol nicht ladbar; es kommt das Windows-Symbol")
        if not self._icon:
            self._icon = w.LoadIconW(None, IDI_APPLICATION)          # geteiltes Symbol, wird nicht zerstoert
            self._icon_eigen = False
        self.ergebnisse["icon_eigen"] = self._icon_eigen

    def _daten(self, flags):
        w = self._w
        d = w.NOTIFYICONDATAW()
        d.cbSize = w.ctypes.sizeof(w.NOTIFYICONDATAW)
        d.hWnd, d.uID, d.uFlags = self.hwnd, 1, flags
        return d

    def _melde_an(self):
        """Legt das Symbol an (NIM_ADD). Gelingt es nicht (Explorer noch nicht bereit), folgt ein neuer Versuch mit jeder Minute
        und bei TaskbarCreated."""
        w = self._w
        d = self._daten(NIF_MESSAGE | NIF_ICON | NIF_TIP)
        d.uCallbackMessage, d.hIcon, d.szTip = self.WM_SYMBOL, self._icon, self.tipp
        self.ergebnisse["NIM_ADD"] = ok = bool(w.Shell_NotifyIconW(NIM_ADD, w.ctypes.byref(d)))
        if not ok:          # vielleicht gibt es das Symbol noch (zweites TaskbarCreated): dann nur aendern
            ok = bool(w.Shell_NotifyIconW(NIM_MODIFY, w.ctypes.byref(d)))
        self.angelegt = ok
        if not ok:
            protokoll_text = "Symbol im Infobereich: Windows nahm es nicht an (Shell_NotifyIconW, Fehler %d); neuer Versuch jede Minute" % w.ctypes.get_last_error()
            if "anlegen" not in self._gemeldet:
                self._gemeldet.add("anlegen")
                protokoll.log(protokoll_text, "warnung")
        return ok

    def _entferne(self):
        w = self._w
        d = self._daten(0)
        self.ergebnisse["NIM_DELETE"] = bool(w.Shell_NotifyIconW(NIM_DELETE, w.ctypes.byref(d)))
        self.angelegt = False

    def _auffrischen(self, nur_lage=False):
        """Einmal je Minute: Lage lesen, Text unter dem Mauszeiger setzen, einmal je Lauf an die faellige Erinnerung erinnern."""
        try:
            self.lage = self.lage_holen()
        except Exception:
            self._fehler("lage", "Symbol im Infobereich: Lage nicht lesbar; der Text bleibt, wie er war")
            return
        tipp = tooltip(self.lage, int(time.time()))
        geaendert, self.tipp = tipp != self.tipp, tipp
        if nur_lage:
            return
        if not self.angelegt:
            self._melde_an()
            return
        w = self._w
        if geaendert:
            d = self._daten(NIF_TIP)
            d.szTip = self.tipp
            self.ergebnisse["NIM_MODIFY"] = bool(w.Shell_NotifyIconW(NIM_MODIFY, w.ctypes.byref(d)))
        from .sammler import vergleich
        text = vergleich.erinnerung_text(self.lage["vergleich"]) if self.lage else None
        if text and not self._erinnert:
            self._erinnert = True
            d = self._daten(NIF_INFO)
            d.szInfoTitle, d.szInfo, d.dwInfoFlags = NAME, text[:255], NIIF_INFO
            self.ergebnisse["NIF_INFO"] = bool(w.Shell_NotifyIconW(NIM_MODIFY, w.ctypes.byref(d)))

    def _oeffne(self, pfad):
        if not self.seite:
            return
        jetzt = time.monotonic()
        if jetzt - self._zuletzt_geoeffnet < 1.5:          # ein Doppelklick bringt auch zwei einfache Klicks: nur ein Fenster
            return
        self._zuletzt_geoeffnet = jetzt
        self.oeffne_adresse("http://127.0.0.1:%d%s" % (self.port, pfad))

    def _zeige_menue(self):
        w = self._w
        try:
            self._auffrischen()
        except Exception:
            pass
        m = w.CreatePopupMenu()
        if not m:
            return
        try:
            for befehl, text in menue(self.lage, int(time.time()), self.seite, self._mit_fassung()):
                if befehl == "-":
                    w.AppendMenuW(m, MF_SEPARATOR, 0, None)
                elif befehl is None:
                    w.AppendMenuW(m, MF_STRING | MF_GRAYED, 0, text)
                else:
                    w.AppendMenuW(m, MF_STRING, befehl, text)
            if self.seite:
                w.SetMenuDefaultItem(m, UEBERSICHT, 0)
            p = w.wintypes.POINT()
            w.GetCursorPos(w.ctypes.byref(p))
            w.SetForegroundWindow(self.hwnd)                # sonst schliesst das Menue nicht beim Klick daneben
            befehl = w.TrackPopupMenu(m, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY, p.x, p.y, 0, self.hwnd, None)
            w.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        finally:
            w.DestroyMenu(m)
        self._fuehre_aus(befehl)

    def _fuehre_aus(self, befehl):
        """Was ein Menuepunkt tut (ohne Fenster pruefbar)."""
        if befehl in PFAD:
            self._zuletzt_geoeffnet = 0.0
            self._oeffne(PFAD[befehl])
        elif befehl == SCHREIBEN:
            protokoll.log("Symbol im Infobereich: Daten jetzt schreiben gewaehlt")
            try:
                self.schreiben()
            except Exception:
                self._fehler("schreiben", "Symbol im Infobereich: Daten jetzt schreiben ging nicht")
        elif befehl == FASSUNG:
            protokoll.log("Symbol im Infobereich: Jetzt nach neuer Fassung suchen gewaehlt")
            return self._suche_fassung()
        elif befehl == BEENDEN:
            protokoll.log("Symbol im Infobereich: GROB beenden gewaehlt")
            self.beenden()

    def _fensterproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == getattr(self, "WM_SYMBOL", None):
                ereignis = lparam & 0xFFFF
                if ereignis in (WM_LBUTTONUP, WM_LBUTTONDBLCLK, NIN_SELECT, NIN_KEYSELECT):
                    if self.seite:
                        self._oeffne("/")
                    elif ereignis != WM_LBUTTONDBLCLK:      # ohne Seite zeigt ein Klick das Menue (nicht noch einmal beim Doppelklick)
                        self._zeige_menue()
                elif ereignis in (WM_RBUTTONUP, WM_CONTEXTMENU):
                    self._zeige_menue()
                return 0
            if msg == WM_TIMER:
                self._auffrischen()
                return 0
            if msg == WM_INFO:                                      # Ergebnis der Suche nach neuer Fassung
                self._zeige_info()
                return 0
            if msg == getattr(self, "WM_TASKBAR", None):
                self._melde_an()
                return 0
            if msg == WM_CLOSE:
                self._w.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                self._w.KillTimer(hwnd, 1)
                if self.angelegt:
                    self._entferne()
                self.hwnd = None
                self._w.PostQuitMessage(0)
                return 0
        except Exception:
            self._fehler("ereignis", "Symbol im Infobereich: Fehler bei einer Nachricht von Windows")
        return self._w.DefWindowProcW(hwnd, msg, wparam, lparam)


def starte(konfig, beenden, port):
    """Startet das Symbol in seinem Faden und gibt es zurueck (None ausserhalb von Windows). Wartet nicht auf Windows."""
    if sys.platform != "win32":
        return None
    return Symbol(konfig, beenden, port).starte()
