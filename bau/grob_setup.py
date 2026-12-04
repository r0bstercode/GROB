"""GROB-Setup.exe und GROB-Deinstallation.exe (IN1, doku\\Installation-fuer-Laien-Plan-2026-12-03.md; Bau: bau\\GROB-Setup.spec).

Ein kleiner Installer in reinem Python (Standardbibliothek: tkinter, ctypes, winreg, zipfile), weil auf dem Baurechner weder
Inno Setup noch NSIS liegt. PyInstaller packt ihn als EINE Datei; das fertige Programmpaket (bau\\dist\\GROB) steckt als
paket.zip darin.

Was er tut (ohne Administratorrechte, alles nur fuer den eigenen Benutzer):
- Ordner %LOCALAPPDATA%\\GROB anlegen und das Programm hineinlegen; Liste der Programmdateien mit Pruefsummen in
  grob-installation.json (die braucht das Update und die Deinstallation).
- Startmenue-Verknuepfung "GROB" (auf Wunsch auch auf dem Desktop), Eintrag unter HKCU\\...\\Uninstall\\GROB (Apps & Features).
- Am Ende GROB.exe starten; der erste Start zeigt die Einrichtungsseite.

Update (dasselbe Setup noch einmal ueber einer vorhandenen Installation, von Hand gestartet; es laedt nichts herunter und
installiert nie still): Das Fenster nennt "Aktualisieren von X auf Y" (X aus grob-installation.json). Ein laufendes GROB wird
vorher beendet (der Sammler wie `python -m handel stopp` ueber daten\\stopp.anforderung, das Fenster ueber WM_CLOSE). Ersetzt
werden nur Dateien, die der Installer selbst hingelegt hat. Nie angefasst: daten\\, berichte\\, einstellungen.toml und jede Datei,
die nicht aus dem Paket stammt (persoenliche Listen wie merkliste.toml). Eine mitgelieferte Vorlage (z. B. versorgung.toml), die
der Nutzer geaendert hat, bleibt; die neue Fassung liegt daneben als versorgung.toml.neu. Hatte das Programm das Addon schon ins
Spiel kopiert (daten\\addon_installation.json), kopiert das Update es neu ("GROB-Konsole.exe addon installieren": laeuft WoW und
kommen neue Dateien dazu, bricht das ab und das Setup sagt, was zu tun ist). Lief der Sammler vorher, startet er danach wieder.

Deinstallation (GROB-Deinstallation.exe im Programmordner, auch aus Apps & Features): fragt, ob die Daten bleiben sollen
(Standard: ja). Sie kopiert sich vorher nach %TEMP% und laeuft von dort, damit sie den Programmordner ganz leeren kann.

Schalter (auch fuer die Tests, damit nichts an Windows des Entwicklers geaendert wird):
  --ziel ORDNER          statt %LOCALAPPDATA%\\GROB
  --ohne-registry        kein Eintrag in Apps & Features (und bei der Deinstallation keiner entfernt)
  --ohne-verknuepfung    keine Verknuepfungen anlegen oder entfernen
  --still                ohne Fenster; Ergebnis im Rueckgabewert (0 gut, 1 Fehler, 2 abgebrochen) und im Protokoll
  --desktop              auch eine Verknuepfung auf dem Desktop
  --starten / --ohne-start   GROB am Ende starten (Fenster: Haken, Voreinstellung an; --still: nur mit --starten)
  --deinstallieren       entfernen statt installieren; --daten-loeschen loescht dabei auch daten\\ und einstellungen.toml
  --protokoll DATEI      Protokoll dorthin (sonst %TEMP%\\GROB-Setup.log)
  --paket ZIP            Programmpaket von Hand (nur zum Ausprobieren aus dem Quelltext)
  --ohne-addon           beim Update das Addon im Spielordner nicht anfassen
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath

NAME = "GROB"
HERAUSGEBER = "GROB"
MANIFEST = "grob-installation.json"
PAKET_ZIP, PAKET_INFO = "paket.zip", "paket.json"
DEINSTALLATION = "GROB-Deinstallation.exe"
FENSTER_EXE = "GROB.exe"
PROGRAMME = ("GROB.exe", "GROB-Companion.exe", "GROB-Konsole.exe")
GESCHUETZTE_ORDNER = ("daten", "berichte")
GESCHUETZTE_DATEIEN = ("einstellungen.toml",)
EIGENE_LISTEN = ("merkliste.toml", "beobachtung.toml", "ereignisse.toml")       # persoenliche Listen von GROB
NEU_ENDUNG = ".neu"
UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\GROB"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "GROB"                                    # wie handel\autostart.py
APP_KENNUNG = "GROB.Programmfenster"                 # wie handel\programmfenster.APP_KENNUNG (Gruppe in der Taskleiste)
SAMMLER_SPERRE, STOPP_DATEI = "sammler.sperre", "stopp.anforderung"     # wie handel\dienst.Dienst
STOPP_WARTEN = 60                                    # Sekunden fuer den Sammler (handel stopp wartet 40)
FENSTER_WARTEN = 10                                  # Sekunden fuer Fenster und Konsole nach WM_CLOSE
KONSOLE_EXE = "GROB-Konsole.exe"
ADDON_PROTOKOLL = "addon_installation.json"          # wie handel\addon_installation._protokoll (daten\)
ADDON_WARTEN = 120                                   # Sekunden fuer "addon installieren"


class SetupFehler(Exception):
    """Fehler mit einem Satz fuer den Nutzer."""


# ---------------------------------------------------------------------------
# Pfade und Pruefungen
# ---------------------------------------------------------------------------

def standard_ziel(umgebung=None):
    umgebung = os.environ if umgebung is None else umgebung
    basis = umgebung.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return Path(basis) / NAME


def geschuetzt(rel):
    """True fuer Nutzerdaten, die der Installer nie schreibt oder loescht (rel: Pfad relativ zum Programmordner, mit /)."""
    teile = PurePosixPath(rel.replace("\\", "/")).parts
    if not teile:
        return True
    return teile[0].lower() in GESCHUETZTE_ORDNER or (len(teile) == 1 and teile[0].lower() in GESCHUETZTE_DATEIEN)


def ist_vorlage(rel):
    """Mitgelieferte .toml im Programmordner (versorgung.toml ...): darf der Nutzer von Hand aendern, dann bleibt seine Fassung."""
    return "/" not in rel and rel.lower().endswith(".toml")


def pruefsumme(pfad=None, datei=None):
    h = hashlib.sha256()
    f = datei or open(pfad, "rb")
    try:
        for stueck in iter(lambda: f.read(1 << 20), b""):
            h.update(stueck)
    finally:
        if datei is None:
            f.close()
    return h.hexdigest()


def lies_manifest(ziel):
    try:
        m = json.loads((Path(ziel) / MANIFEST).read_text(encoding="utf8"))
    except (OSError, ValueError):
        return None
    if not isinstance(m, dict) or not isinstance(m.get("dateien"), dict):
        return None
    return m


def schreibe_manifest(ziel, m):
    pfad = Path(ziel) / MANIFEST
    tmp = pfad.with_name(pfad.name + ".tmp")
    tmp.write_text(json.dumps(m, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf8")
    os.replace(tmp, pfad)


def ist_kopiertes_paket(ziel):
    """Von Hand kopiertes Programmpaket (ohne Setup): alle drei GROB-Programme und die Python-Laufzeit liegen darin."""
    ziel = Path(ziel)
    return all((ziel / n).is_file() for n in PROGRAMME) and any(ziel.glob("python3*.dll"))


def pruefe_ziel(ziel):
    """Installiert wird nur in einen neuen oder leeren Ordner, in einen Ordner mit grob-installation.json (Installation oder
    Rest nach "Entfernen, Daten behalten") oder in ein von Hand kopiertes Paket. So landet ein falsches --ziel nie in einem
    fremden Ordner."""
    ziel = Path(ziel)
    if not ziel.is_absolute() or len(ziel.resolve().parts) < 2 or ziel.resolve() == ziel.resolve().parent:
        raise SetupFehler("Der Zielordner muss ein ganzer Pfad sein und darf kein Laufwerk sein: %s" % ziel)
    if ziel.exists() and not ziel.is_dir():
        raise SetupFehler("Am Zielort liegt eine Datei statt eines Ordners: %s" % ziel)
    if not ziel.is_dir() or lies_manifest(ziel) is not None or ist_kopiertes_paket(ziel):
        return
    if any(ziel.iterdir()):
        raise SetupFehler("Der Zielordner ist nicht leer und enthält kein GROB: %s" % ziel)


def _sicherer_name(rel):
    p = PurePosixPath(rel)
    return bool(rel) and not p.is_absolute() and ".." not in p.parts and ":" not in rel and "\\" not in rel


# ---------------------------------------------------------------------------
# Laufendes GROB beenden
# ---------------------------------------------------------------------------

def sperre_gehalten(pfad):
    """True, wenn ein anderer Prozess die Sperrdatei haelt (wie handel\\sperre.laeuft, ohne die Datei neu anzulegen)."""
    if not Path(pfad).is_file():
        return False
    try:
        f = open(pfad, "a+b")
    except OSError:
        return True
    try:
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                return True
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        return False
    finally:
        f.close()


def stoppe_sammler(ziel, warte=STOPP_WARTEN, schlaf=time.sleep, uhr=time.monotonic, log=print):
    """Wie `python -m handel stopp`: Anforderungsdatei in daten\\ ablegen und warten, bis die Sperre frei ist.
    None: lief nicht; True: beendet; False: hat nicht rechtzeitig aufgehoert."""
    daten = Path(ziel) / "daten"
    sperre = daten / SAMMLER_SPERRE
    if not sperre_gehalten(sperre):
        return None
    log("GROB sammelt gerade; es wird sauber beendet ...")
    (daten / STOPP_DATEI).write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf8")
    ende = uhr() + warte
    while uhr() < ende:
        if not sperre_gehalten(sperre):
            try:
                (daten / STOPP_DATEI).unlink()
            except OSError:
                pass
            log("Der Sammler ist beendet.")
            return True
        schlaf(0.5)
    try:                                                 # Abbruch: der Sammler soll nicht spaeter doch noch aufhoeren
        (daten / STOPP_DATEI).unlink()
    except OSError:
        pass
    return False


def _unter(pfad, ordner):
    try:
        return os.path.normcase(os.path.commonpath([os.path.abspath(pfad), os.path.abspath(ordner)])) == \
            os.path.normcase(os.path.abspath(ordner))
    except ValueError:
        return False


def laufende_programme(ziel, namen=PROGRAMME, ausser=None):
    """[(pid, pfad)] der laufenden Prozesse, deren Programmdatei im Ordner ziel liegt und einen der Namen traegt."""
    if os.name != "nt":
        return []
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    k32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    ausser = {os.getpid()} if ausser is None else set(ausser)
    gross = 4096
    while True:
        feld = (wintypes.DWORD * gross)()
        noetig = wintypes.DWORD()
        if not k32.K32EnumProcesses(feld, ctypes.sizeof(feld), ctypes.byref(noetig)):
            return []
        if noetig.value < ctypes.sizeof(feld):
            break
        gross *= 2
    namen_klein = {n.lower() for n in namen}
    funde = []
    for pid in list(feld)[:noetig.value // ctypes.sizeof(wintypes.DWORD)]:
        if not pid or pid in ausser:
            continue
        h = k32.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            continue
        try:
            puffer = ctypes.create_unicode_buffer(1024)
            laenge = wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, puffer, ctypes.byref(laenge)):
                pfad = puffer.value
                if os.path.basename(pfad).lower() in namen_klein and _unter(pfad, ziel):
                    funde.append((pid, pfad))
        finally:
            k32.CloseHandle(h)
    return funde


def schliesse_fenster(pid):
    """Schickt jedem sichtbaren Hauptfenster des Prozesses WM_CLOSE (das Programmfenster merkt sich dann seine Groesse)."""
    if os.name != "nt":
        return 0
    import ctypes
    from ctypes import wintypes
    u32 = ctypes.WinDLL("user32")
    zahl = [0]
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def je(hwnd, _):
        p = wintypes.DWORD()
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and u32.IsWindowVisible(hwnd):
            u32.PostMessageW(hwnd, 0x0010, 0, 0)          # WM_CLOSE
            zahl[0] += 1
        return True

    u32.EnumWindows(PROC(je), 0)
    return zahl[0]


def beende_prozess(pid):
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    h = k32.OpenProcess(0x0001, False, pid)                # PROCESS_TERMINATE
    if not h:
        return False
    try:
        return bool(k32.TerminateProcess(h, 1))
    finally:
        k32.CloseHandle(h)


def stoppe_grob(ziel, log=print, programme=laufende_programme, schliesse=schliesse_fenster, beende=beende_prozess,
                schlaf=time.sleep, uhr=time.monotonic, sammler_warten=STOPP_WARTEN, fenster_warten=FENSTER_WARTEN):
    """Beendet ein laufendes GROB aus diesem Ordner: erst den Sammler sauber, dann Fenster und Konsole. Andere Programme und ein
    GROB aus einem anderen Ordner (z. B. der Entwicklungsordner) bleiben unberuehrt. Gibt True zurueck, wenn der Sammler lief
    (dann startet ihn der Installer nach dem Update wieder)."""
    if not Path(ziel).is_dir():
        return False
    lief = stoppe_sammler(ziel, warte=sammler_warten, schlaf=schlaf, uhr=uhr, log=log)
    if lief is False:
        raise SetupFehler("GROB lässt sich nicht beenden. Bitte unten rechts am GROB-Symbol „GROB beenden“ wählen und es "
                          "dann noch einmal versuchen.")
    offen = programme(ziel)
    if not offen:
        return bool(lief)
    log("GROB wird geschlossen ...")
    for pid, _ in offen:
        schliesse(pid)
    ende = uhr() + fenster_warten
    while offen and uhr() < ende:
        schlaf(0.5)
        offen = programme(ziel)
    for pid, pfad in offen:
        log("Beende %s (Prozess %d)" % (os.path.basename(pfad), pid))
        beende(pid)
    if offen:
        schlaf(1)
        if programme(ziel):
            raise SetupFehler("GROB läuft noch und lässt sich nicht schließen. Bitte GROB beenden und es noch einmal versuchen.")
    return bool(lief)


# ---------------------------------------------------------------------------
# Registry (Apps & Features) und Verknuepfungen: austauschbar, in den Tests Attrappen
# ---------------------------------------------------------------------------

class Registry:
    """Eintraege unter HKEY_CURRENT_USER (keine Adminrechte)."""

    def schreibe_deinstallation(self, werte):
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, UNINSTALL, 0, winreg.KEY_SET_VALUE) as k:
            for name, wert in werte.items():
                art = winreg.REG_DWORD if isinstance(wert, int) else winreg.REG_SZ
                winreg.SetValueEx(k, name, 0, art, wert)

    def lies_deinstallation(self):
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL) as k:
                werte, i = {}, 0
                while True:
                    try:
                        name, wert, _ = winreg.EnumValue(k, i)
                    except OSError:
                        return werte
                    werte[name] = wert
                    i += 1
        except OSError:
            return {}

    def loesche_deinstallation(self):
        import winreg
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL)
            return True
        except OSError:
            return False

    def lies_autostart(self):
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
                return winreg.QueryValueEx(k, RUN_NAME)[0]
        except OSError:
            return None

    def loesche_autostart(self):
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, RUN_NAME)
            return True
        except OSError:
            return False


def _shell_ordner(csidl):
    import ctypes
    puffer = ctypes.create_unicode_buffer(260)
    if ctypes.WinDLL("shell32").SHGetFolderPathW(None, csidl, None, 0, puffer) != 0:
        raise SetupFehler("Windows-Ordner nicht gefunden (%#x)" % csidl)
    return Path(puffer.value)


def erzeuge_verknuepfung(lnk, programm, ordner, symbol=None, beschreibung="", app_kennung=None):
    """Legt eine .lnk-Datei an (IShellLinkW ueber ctypes, ohne pywin32). Mit app_kennung (AppUserModelID) gruppiert die Taskleiste
    das Fenster unter der Verknuepfung, auch wenn sie angeheftet ist."""
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]

    class PROPERTYKEY(ctypes.Structure):
        _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]

    class PROPVARIANT(ctypes.Structure):
        _fields_ = [("vt", wintypes.WORD), ("r1", wintypes.WORD), ("r2", wintypes.WORD), ("r3", wintypes.WORD),
                    ("p", ctypes.c_void_p), ("p2", ctypes.c_void_p)]

    ole32 = ctypes.WinDLL("ole32")
    ole32.CoCreateInstance.restype = ctypes.c_long

    def guid(text):
        g = GUID()
        if ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g)) != 0:
            raise SetupFehler("GUID " + text)
        return g

    def methode(obj, nummer, *argtypes):
        vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtbl[nummer])

        def ruf(*a):
            hr = fn(obj, *a)
            if hr < 0:
                raise SetupFehler("Verknüpfung %s: Fehler %#x" % (lnk, hr & 0xFFFFFFFF))
            return hr
        return ruf

    init = ole32.CoInitialize(None)
    link = ctypes.c_void_p()
    hilfen = []
    try:
        hr = ole32.CoCreateInstance(ctypes.byref(guid("{00021401-0000-0000-C000-000000000046}")), None, 1,
                                    ctypes.byref(guid("{000214F9-0000-0000-C000-000000000046}")), ctypes.byref(link))
        if hr < 0:
            raise SetupFehler("Verknüpfung nicht möglich (%#x)" % (hr & 0xFFFFFFFF))
        methode(link, 20, wintypes.LPCWSTR)(str(programm))                       # SetPath
        methode(link, 9, wintypes.LPCWSTR)(str(ordner))                          # SetWorkingDirectory
        methode(link, 7, wintypes.LPCWSTR)(beschreibung)                         # SetDescription
        methode(link, 17, wintypes.LPCWSTR, ctypes.c_int)(str(symbol or programm), 0)   # SetIconLocation
        if app_kennung:
            speicher = ctypes.c_void_p()
            methode(link, 0, ctypes.c_void_p, ctypes.c_void_p)(
                ctypes.byref(guid("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")), ctypes.byref(speicher))   # IPropertyStore
            hilfen.append(speicher)
            schluessel = PROPERTYKEY(guid("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"), 5)            # PKEY_AppUserModel_ID
            text = ctypes.create_unicode_buffer(app_kennung)
            wert = PROPVARIANT(31, 0, 0, 0, ctypes.cast(text, ctypes.c_void_p), None)            # VT_LPWSTR
            methode(speicher, 6, ctypes.c_void_p, ctypes.c_void_p)(ctypes.byref(schluessel), ctypes.byref(wert))
            methode(speicher, 7)()                                                # Commit
        datei = ctypes.c_void_p()
        methode(link, 0, ctypes.c_void_p, ctypes.c_void_p)(
            ctypes.byref(guid("{0000010B-0000-0000-C000-000000000046}")), ctypes.byref(datei))      # IPersistFile
        hilfen.append(datei)
        Path(lnk).parent.mkdir(parents=True, exist_ok=True)
        methode(datei, 6, wintypes.LPCWSTR, wintypes.BOOL)(str(lnk), True)        # Save
    finally:
        for h in hilfen + [link]:
            if h:
                methode(h, 2)()                                                   # Release
        if init in (0, 1):
            ole32.CoUninitialize()


class Verknuepfungen:
    """Startmenue (immer) und Desktop (auf Wunsch), jeweils "GROB.lnk" fuer den eigenen Benutzer."""

    def ordner(self, wo):
        return _shell_ordner(0x0002 if wo == "startmenue" else 0x0010)     # CSIDL_PROGRAMS / CSIDL_DESKTOPDIRECTORY

    def lege_an(self, wo, ziel):
        ziel = Path(ziel)
        erzeuge_verknuepfung(self.ordner(wo) / (NAME + ".lnk"), ziel / FENSTER_EXE, ziel, ziel / FENSTER_EXE,
                             "GROB: Preise, Listen und Übersicht zum Addon", APP_KENNUNG)

    def entferne(self, wo):
        try:
            (self.ordner(wo) / (NAME + ".lnk")).unlink()
            return True
        except OSError:
            return False


class Nichts:
    """Fuer --ohne-registry / --ohne-verknuepfung: tut nichts, merkt sich nichts."""

    def __getattr__(self, name):
        return lambda *a, **k: None


# ---------------------------------------------------------------------------
# Installieren, aktualisieren, entfernen
# ---------------------------------------------------------------------------

def _ersetze(quelle, dest, versuche=5, schlaf=time.sleep):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".grobneu")
    with open(tmp, "wb") as f:
        shutil.copyfileobj(quelle, f, 1 << 20)
    for i in range(versuche):
        try:
            os.replace(tmp, dest)
            return
        except PermissionError:
            if i == versuche - 1:
                try:
                    tmp.unlink()
                except OSError:
                    pass
                raise SetupFehler("%s ist noch in Benutzung. Bitte GROB beenden und es noch einmal versuchen." % dest.name)
            schlaf(1)


def _loesche(pfad, versuche=5, schlaf=time.sleep):
    for i in range(versuche):
        try:
            pfad.unlink()
            return True
        except FileNotFoundError:
            return True
        except PermissionError:
            if i == versuche - 1:
                return False
            schlaf(1)
    return False


def _leere_ordner_weg(ziel, rels):
    """Entfernt die Ordner der gegebenen Dateien, wenn sie leer geworden sind (von unten nach oben, nie ziel selbst)."""
    ziel = Path(ziel)
    ordner = set()
    for rel in rels:
        p = PurePosixPath(rel).parent
        while str(p) not in ("", "."):
            ordner.add(p)
            p = p.parent
    for o in sorted(ordner, key=lambda x: len(x.parts), reverse=True):
        if geschuetzt(str(o)):
            continue
        try:
            (ziel / o).rmdir()
        except OSError:
            pass


def paket_inhalt(paket):
    """{rel: (sha256, groesse)} aller Dateien im Paket (zip)."""
    with zipfile.ZipFile(paket) as z:
        inhalt = {}
        for info in z.infolist():
            if info.is_dir():
                continue
            if not _sicherer_name(info.filename):
                raise SetupFehler("Das Paket ist beschädigt (Name %r)." % info.filename)
            with z.open(info) as f:
                inhalt[info.filename] = (pruefsumme(datei=f), info.file_size)
        return inhalt


def installiere(paket, ziel, version="", desktop=None, registry=None, verknuepfung=None, log=print, stopper=None):
    """Installiert oder aktualisiert. desktop None = wie bei der letzten Installation (neu: nein). Gibt ein dict zurueck:
    update (bool), behalten (Vorlagen mit Aenderungen des Nutzers), entfernt (alte Programmdateien)."""
    ziel = Path(ziel)
    registry = registry or Registry()
    verknuepfung = verknuepfung or Verknuepfungen()
    pruefe_ziel(ziel)
    alt = lies_manifest(ziel)
    # uebernommen: Der Ordner war schon vor der ersten Installation nicht leer (von Hand kopiertes Paket). Dann loescht
    # "Alles loeschen" spaeter nur, was sicher von GROB ist (deinstalliere).
    uebernommen = bool(alt.get("uebernommen")) if alt else (ziel.is_dir() and any(ziel.iterdir()))
    update = alt is not None and not alt.get("entfernt")       # Rest nach "Entfernen, Daten behalten" ist kein Update
    alt_dateien = (alt or {}).get("dateien", {})
    if desktop is None:
        desktop = bool((alt or {}).get("desktop", False))
    sammler_lief = bool((stopper or stoppe_grob)(ziel, log=log))
    log("Lese das Paket ...")
    neu = paket_inhalt(paket)
    ziel.mkdir(parents=True, exist_ok=True)

    entfernt = []
    for rel in sorted(set(alt_dateien) - set(neu)):
        dest = ziel / rel
        if geschuetzt(rel) or not _sicherer_name(rel) or not dest.is_file():
            continue
        if ist_vorlage(rel) and pruefsumme(dest) != alt_dateien[rel]:
            continue                                         # vom Nutzer geaendert: bleibt
        if _loesche(dest):
            entfernt.append(rel)
    for rel in (alt or {}).get("neu", []):                  # alte .neu-Hinweise werden neu bestimmt
        if _sicherer_name(rel) and rel.endswith(NEU_ENDUNG) and not geschuetzt(rel):
            _loesche(ziel / rel)

    log("Kopiere das Programm ...")
    behalten, neben = [], []
    with zipfile.ZipFile(paket) as z:
        for rel, (summe, _) in sorted(neu.items()):
            if geschuetzt(rel):
                continue                                     # nie Nutzerdaten aus dem Paket ueberschreiben
            dest = ziel / rel
            if dest.is_file():
                jetzt = pruefsumme(dest)
                if jetzt == summe:
                    continue
                if ist_vorlage(rel) and alt_dateien.get(rel) != jetzt:
                    behalten.append(rel)                     # geaenderte Vorlage oder Datei unbekannter Herkunft: bleibt
                    neben.append(rel + NEU_ENDUNG)
                    with z.open(rel) as f:
                        _ersetze(f, ziel / (rel + NEU_ENDUNG))
                    continue
            with z.open(rel) as f:
                _ersetze(f, dest)
    _leere_ordner_weg(ziel, entfernt)

    m = dict(name=NAME, version=version, installiert=time.strftime("%Y-%m-%d %H:%M:%S"), desktop=bool(desktop),
             dateien={rel: s for rel, (s, _) in neu.items() if not geschuetzt(rel)}, neu=neben, uebernommen=uebernommen)
    schreibe_manifest(ziel, m)
    groesse_kb = sum(g for _, g in neu.values()) // 1024

    log("Trage GROB in Windows ein ...")
    exe = ziel / FENSTER_EXE
    registry.schreibe_deinstallation({
        "DisplayName": NAME, "DisplayVersion": version, "Publisher": HERAUSGEBER, "DisplayIcon": "%s,0" % exe,
        "InstallLocation": str(ziel), "UninstallString": '"%s"' % (ziel / DEINSTALLATION),
        "QuietUninstallString": '"%s" --still' % (ziel / DEINSTALLATION), "NoModify": 1, "NoRepair": 1,
        "EstimatedSize": int(groesse_kb), "InstallDate": time.strftime("%Y%m%d")})
    verknuepfung.lege_an("startmenue", ziel)
    if desktop:
        verknuepfung.lege_an("desktop", ziel)
    elif alt and alt.get("desktop"):
        verknuepfung.entferne("desktop")
    log("Fertig.")
    return dict(update=update, behalten=behalten, entfernt=entfernt, ziel=str(ziel), desktop=bool(desktop),
                sammler_lief=sammler_lief)


def installiert(m):
    """True fuer ein Manifest einer vorhandenen Installation (nicht der Rest nach "Entfernen, Daten behalten")."""
    return m is not None and not m.get("entfernt")


def _ist_verweis(pfad):
    """Symlink oder Junction (Python 3.12: is_symlink() ist fuer Junctions False)."""
    try:
        return os.path.islink(pfad) or bool(getattr(os.path, "isjunction", lambda p: False)(pfad))
    except OSError:
        return False


def _loesche_baum(pfad, ausser, rest):
    """Loescht pfad samt Inhalt. Ein Verweis (Junction/Symlink) wird nur selbst entfernt, nie das, worauf er zeigt."""
    pfad = Path(pfad)
    if os.path.normcase(os.path.abspath(pfad)) in ausser:
        rest.append(pfad)
        return
    if _ist_verweis(pfad):
        try:
            os.rmdir(pfad)                               # Junction / Ordner-Symlink: nur der Verweis
        except OSError:
            try:
                os.unlink(pfad)                          # Datei-Symlink
            except OSError:
                rest.append(pfad)
        return
    if pfad.is_dir():
        with os.scandir(pfad) as eintraege:
            kinder = [e.path for e in eintraege]
        for kind in kinder:
            _loesche_baum(kind, ausser, rest)
        try:
            pfad.rmdir()
        except OSError:
            rest.append(pfad)
    elif not _loesche(pfad):
        rest.append(pfad)


def deinstalliere(ziel, daten_behalten=True, registry=None, verknuepfung=None, log=print, stopper=None, ausser=()):
    """Entfernt GROB. daten_behalten: daten\\, berichte\\, einstellungen.toml, eigene Listen und geaenderte Vorlagen bleiben;
    dazu ein Rest von grob-installation.json (entfernt = true), damit ein neues Setup den Ordner wieder annimmt.
    Ohne daten_behalten: der ganze Ordner, ausser er war schon vor der ersten Installation nicht leer (uebernommen); dann nur
    Programmdateien und GROB-eigene Daten, nie Unbekanntes.
    ausser: Dateien, die gerade nicht geloescht werden koennen (die laufende Deinstallation selbst)."""
    ziel = Path(ziel)
    m = lies_manifest(ziel)
    if not installiert(m):
        raise SetupFehler("In %s ist keine GROB-Installation." % ziel)
    registry = registry or Registry()
    verknuepfung = verknuepfung or Verknuepfungen()
    (stopper or stoppe_grob)(ziel, log=log)

    log("Entferne Verknüpfungen und den Eintrag in Windows ...")
    verknuepfung.entferne("startmenue")
    verknuepfung.entferne("desktop")
    eintrag = registry.lies_deinstallation() or {}
    if not eintrag or _gleich(eintrag.get("InstallLocation", ""), ziel):
        registry.loesche_deinstallation()
    if zeigt_in_ordner(registry.lies_autostart(), ziel):
        registry.loesche_autostart()                     # Autostart aus GROB (handel autostart an) zeigt hierher

    ausser = {os.path.normcase(os.path.abspath(a)) for a in ausser}
    log("Entferne die Programmdateien ...")
    rest, behalten, weg = [], [], []
    if not daten_behalten and not m.get("uebernommen"):
        with os.scandir(ziel) as eintraege:
            kinder = [e.path for e in eintraege]
        for kind in kinder:
            _loesche_baum(kind, ausser, rest)
    else:
        for rel, summe in m["dateien"].items():
            if not _sicherer_name(rel) or geschuetzt(rel):
                continue
            p = ziel / rel
            if not p.is_file():
                continue
            if daten_behalten and ist_vorlage(rel) and pruefsumme(p) != summe:
                behalten.append(rel)
                continue
            if os.path.normcase(str(p)) in ausser or not _loesche(p):
                rest.append(p)
            weg.append(rel)
        for rel in m.get("neu", []):
            if _sicherer_name(rel) and rel.endswith(NEU_ENDUNG) and not geschuetzt(rel):
                _loesche(ziel / rel)
        if not daten_behalten:                           # uebernommener Ordner: nur GROB-eigene Daten
            for name in GESCHUETZTE_ORDNER + GESCHUETZTE_DATEIEN + EIGENE_LISTEN:
                if (ziel / name).exists() or _ist_verweis(ziel / name):
                    _loesche_baum(ziel / name, ausser, rest)
        _leere_ordner_weg(ziel, weg)
    _loesche(ziel / MANIFEST)
    try:
        uebrig = [e for e in ziel.iterdir() if os.path.normcase(str(e)) not in ausser]
    except OSError:
        uebrig = []
    if daten_behalten and uebrig:                        # Rest-Manifest: ein neues Setup darf hier weitermachen
        schreibe_manifest(ziel, dict(name=NAME, version=m.get("version", ""), entfernt=True, dateien={}, neu=[],
                                     uebernommen=bool(m.get("uebernommen")), desktop=bool(m.get("desktop"))))
    try:
        ziel.rmdir()
    except OSError:
        pass
    log("GROB ist entfernt.")
    return dict(behalten=behalten, rest=[str(p) for p in rest], ziel=str(ziel), daten_behalten=daten_behalten)


def zeigt_in_ordner(befehl, ordner):
    """True, wenn die Befehlszeile (z. B. der Autostart-Wert) ein Programm in genau diesem Ordner nennt: ganzer Pfad mit
    Trenner, also trifft ...\\GROB nicht ...\\GROB2\\."""
    if not befehl:
        return False
    text = os.path.normcase(str(befehl))
    basis = os.path.normcase(os.path.abspath(str(ordner))).rstrip("\\/")
    return (basis + os.sep) in text


def _gleich(a, b):
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def addon_war_installiert(ziel):
    """True, wenn das installierte Programm das Addon schon einmal ins Spiel kopiert hat (daten\\addon_installation.json, wie
    handel\\addon_installation) und es Einstellungen gibt. Nur dann bringt das Update auch das Addon im Spielordner auf den neuen
    Stand; beim ersten Installieren macht das die Einrichtungsseite."""
    ziel = Path(ziel)
    return (ziel / "daten" / ADDON_PROTOKOLL).is_file() and (ziel / "einstellungen.toml").is_file()


def aktualisiere_addon(ziel, log=print, ausfuehren=subprocess.run, warte=ADDON_WARTEN):
    """Kopiert das Addon des neuen Programms ins Spiel: "GROB-Konsole.exe addon installieren" im Programmordner. Das Programm kennt
    den Spielordner (einstellungen.toml), kopiert nur seine eigenen Dateien (Schreibschranke) und bricht ab, wenn WoW laeuft und
    neue Dateien dazukommen (die saehe das Spiel erst nach einem Neustart). Gibt (ok, Satz fuer den Nutzer) zurueck; scheitert es,
    bleibt das Update trotzdem gueltig."""
    ziel = Path(ziel)
    umgebung = {k: v for k, v in os.environ.items() if k not in ("TCL_LIBRARY", "TK_LIBRARY")}
    umgebung["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    umgebung["PYTHONIOENCODING"] = "utf8"
    log("Bringe das Addon im Spiel auf den neuen Stand ...")
    try:
        r = ausfuehren([str(ziel / KONSOLE_EXE), "addon", "installieren"], cwd=str(ziel), env=umgebung, capture_output=True,
                       timeout=warte, creationflags=0x08000000 if os.name == "nt" else 0)          # CREATE_NO_WINDOW
    except (OSError, subprocess.SubprocessError) as e:
        log("Addon nicht kopiert: %s" % e)
        return False, ("Das Addon im Spiel wurde nicht aktualisiert. Bitte WoW beenden und dieses Setup noch "
                       "einmal starten.")
    ausgabe = r.stdout.decode("utf8", "replace") if isinstance(r.stdout, bytes) else str(r.stdout or "")
    for zeile in ausgabe.splitlines():
        if zeile.strip():
            log("  " + zeile.strip())
    if r.returncode == 0:
        if "Neustart" in ausgabe:
            return True, "Das Addon im Spiel ist aktualisiert; WoW bitte einmal ganz neu starten."
        if "/reload" in ausgabe:
            return True, "Das Addon im Spiel ist aktualisiert; im Spiel genügt /reload."
        return True, "Das Addon im Spiel ist auf dem neuen Stand."
    if "WoW laeuft" in ausgabe:
        return False, ("Das Addon im Spiel ist noch alt, weil WoW läuft und neue Dateien dazukommen. Bitte WoW beenden und dann "
                       "dieses Setup noch einmal starten.")
    grund = next((z.split(":", 1)[1].strip() for z in ausgabe.splitlines() if z.startswith("ABBRUCH:")), "")
    return False, "Das Addon im Spiel wurde nicht aktualisiert%s. WoW beenden und dieses Setup noch einmal starten." % (
        " (%s)" % grund[:200] if grund else "")


def aenderung_text(alt_version, version):
    """Titelzeile fuer das Update: "Aktualisieren von 0.34.0 auf 0.35.0"; gleiche Fassung: neu installieren; aeltere: sagt es."""
    alt, neu = (alt_version or "").strip(), (version or "").strip()
    if not alt or not neu:
        return "GROB aktualisieren%s" % (" auf %s" % neu if neu else "")
    if alt == neu:
        return "GROB %s neu installieren" % neu
    try:
        aelter = tuple(int(x) for x in neu.split(".")) < tuple(int(x) for x in alt.split("."))
    except ValueError:
        aelter = False
    if aelter:
        return "Zurück von %s auf die ältere Fassung %s" % (alt, neu)
    return "Aktualisieren von %s auf %s" % (alt, neu)


def update_text(addon):
    """Was beim Aktualisieren geschieht, in einfachen Saetzen (Fenster des Setups). addon: das Addon im Spiel wird neu kopiert."""
    schritte = "GROB wird kurz beendet und das Programm ersetzt%s. Lief der Sammler, startet er danach wieder." % (
        "; das Addon im Spiel wird neu kopiert" if addon else "")
    text = "GROB ist schon installiert. %s\nDeine Einstellungen und Daten bleiben erhalten." % schritte
    if addon:
        text += "\nAm besten WoW vorher beenden; sonst genügt danach oft /reload."
    return text


def starte_grob(ziel, popen=subprocess.Popen, programm=FENSTER_EXE, argumente=()):
    """Startet GROB.exe (oder mit programm="GROB-Companion.exe" den Sammler) losgeloest vom Installer.
    PYINSTALLER_RESET_ENVIRONMENT: GROB.exe soll nicht die Laufzeit-Umgebung des Installers (eine andere PyInstaller-Datei) erben."""
    umgebung = {k: v for k, v in os.environ.items() if k not in ("TCL_LIBRARY", "TK_LIBRARY")}
    umgebung["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    return popen([str(Path(ziel) / programm)] + list(argumente), cwd=str(ziel), env=umgebung, creationflags=flags,
                 close_fds=True)


# ---------------------------------------------------------------------------
# Paket im Installer finden, Deinstallation aus %TEMP%
# ---------------------------------------------------------------------------

def eingebaut():
    """(paket.zip, info) aus der gepackten Setup-Datei, sonst (None, {})."""
    basis = getattr(sys, "_MEIPASS", None)
    if not basis or not (Path(basis) / PAKET_ZIP).is_file():
        return None, {}
    try:
        info = json.loads((Path(basis) / PAKET_INFO).read_text(encoding="utf8"))
    except (OSError, ValueError):
        info = {}
    return Path(basis) / PAKET_ZIP, info


def eigene_version():
    basis = getattr(sys, "_MEIPASS", None)
    try:
        return json.loads((Path(basis) / PAKET_INFO).read_text(encoding="utf8")).get("version", "") if basis else ""
    except (OSError, ValueError):
        return ""


def aus_temp_neu_starten(argv, ziel):
    """Die Deinstallation laeuft aus dem Programmordner: Kopie nach %TEMP% starten und selbst enden, damit der Ordner frei wird."""
    kopie = Path(tempfile.gettempdir()) / ("GROB-Deinstallation-%d.exe" % os.getpid())
    shutil.copy2(sys.executable, kopie)
    umgebung = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    subprocess.Popen([str(kopie)] + list(argv) + ["--aus-temp", "--ziel", str(ziel)], env=umgebung, close_fds=True)


def raeume_kopie_spaeter_weg():
    """Die Kopie in %TEMP% loescht sich nach dem Ende selbst (cmd wartet drei Sekunden)."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return
    subprocess.Popen('cmd /c ping 127.0.0.1 -n 4 >nul & del /f /q "%s"' % sys.executable,
                     creationflags=0x08000000, close_fds=True)            # CREATE_NO_WINDOW


# ---------------------------------------------------------------------------
# Deinstallation: nur Windows-Meldungsfenster (MessageBox), damit GROB-Deinstallation.exe ohne tkinter klein bleibt
# ---------------------------------------------------------------------------

JA, NEIN, ABBRECHEN = 6, 7, 2


def meldung(text, art=0x40, titel="GROB entfernen"):
    """MessageBoxW. art: 0x40 Info, 0x10 Fehler, 0x24 Ja/Nein-Frage, 0x23 Ja/Nein/Abbrechen-Frage. Gibt den Knopf zurueck."""
    import ctypes
    return ctypes.WinDLL("user32").MessageBoxW(None, text, titel, art | 0x00010000)      # MB_SETFOREGROUND


def frage_deinstallation(ziel, frage=meldung):
    """None = abbrechen, sonst daten_behalten (Standard und erster Knopf: Ja, behalten)."""
    if frage("GROB von diesem Computer entfernen?\n\nOrdner: %s" % ziel, 0x24) != JA:
        return None
    antwort = frage("Sollen deine Daten und Einstellungen bleiben?\n\n"
                    "Ja (empfohlen): Preise, Verlauf und Einstellungen bleiben im Ordner; eine neue Installation macht dort "
                    "weiter.\nNein: Alles wird gelöscht.", 0x23)
    if antwort == JA:
        return True
    if antwort == NEIN:
        return False
    return None


# ---------------------------------------------------------------------------
# Fenster der Installation (tkinter): ein Laie klickt nur "Installieren"
# ---------------------------------------------------------------------------

class Oberflaeche:
    def __init__(self, ziel, ausfuehren, version="", desktop=False, alt_version=None, starten=True, addon=False):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.ziel, self.ausfuehren = Path(ziel), ausfuehren
        self.ergebnis = 2
        self.fenster = tk.Tk()
        self.fenster.title("GROB installieren")
        self.fenster.resizable(False, False)
        symbol = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "grob.ico"
        if symbol.is_file():
            try:
                self.fenster.iconbitmap(default=str(symbol))
            except tk.TclError:
                pass
        rahmen = ttk.Frame(self.fenster, padding=20)
        rahmen.grid()
        gross = ("Segoe UI", 14, "bold")
        if alt_version is not None:
            titel = aenderung_text(alt_version, version)
            text = update_text(addon)
        else:
            titel = "GROB installieren"
            text = ("GROB%s wird für dich eingerichtet. Dafür sind keine Administratorrechte nötig.\n"
                    "Ordner: %s" % (" %s" % version if version else "", self.ziel))
        ttk.Label(rahmen, text=titel, font=gross).grid(sticky="w")
        ttk.Label(rahmen, text=text, wraplength=460, justify="left").grid(sticky="w", pady=(8, 10))
        self.wahl = tk.BooleanVar(value=bool(desktop))
        self.wahl_knopf = ttk.Checkbutton(rahmen, variable=self.wahl, text="Auch eine Verknüpfung auf dem Desktop")
        self.wahl_knopf.grid(sticky="w")
        self.start = tk.BooleanVar(value=starten)
        self.start_knopf = ttk.Checkbutton(rahmen, variable=self.start, text="GROB danach starten")
        self.start_knopf.grid(sticky="w", pady=(4, 0))
        self.status = ttk.Label(rahmen, text="", wraplength=460, justify="left")
        self.status.grid(sticky="w", pady=(12, 8))
        knoepfe = ttk.Frame(rahmen)
        knoepfe.grid(sticky="e")
        self.los = ttk.Button(knoepfe, text="Aktualisieren" if alt_version is not None else "Installieren", command=self._los,
                              default="active")
        self.los.grid(row=0, column=0, padx=(0, 8))
        self.ab = ttk.Button(knoepfe, text="Abbrechen", command=self.fenster.destroy)
        self.ab.grid(row=0, column=1)
        self.fenster.bind("<Return>", lambda e: self._los() if str(self.los["state"]) != "disabled" else None)
        self.los.focus_set()

    def melde(self, text):
        self.fenster.after(0, lambda: self.status.configure(text=text))

    def _los(self):
        import threading
        self.los.configure(state="disabled")
        self.ab.configure(state="disabled")
        self.wahl_knopf.configure(state="disabled")
        self.start_knopf.configure(state="disabled")
        self.fenster.configure(cursor="watch")
        wahl, start = self.wahl.get(), self.start.get()

        def arbeit():
            try:
                text = self.ausfuehren(wahl, start, self.melde)
                self.fenster.after(0, lambda: self._fertig(text, 0))
            except SetupFehler as e:
                self.fenster.after(0, lambda: self._fertig(str(e), 1))
            except Exception as e:                       # nie still scheitern: der Nutzer soll einen Satz sehen
                self.fenster.after(0, lambda: self._fertig("Unerwarteter Fehler: %s" % e, 1))

        threading.Thread(target=arbeit, daemon=True).start()

    def _fertig(self, text, code):
        self.ergebnis = code
        self.fenster.configure(cursor="")
        self.status.configure(text=text, foreground="#b00020" if code else "")
        self.los.grid_remove()
        self.ab.configure(text="Schließen", state="normal", command=self.fenster.destroy)
        self.ab.focus_set()
        self.fenster.bind("<Return>", lambda e: self.fenster.destroy())

    def zeige(self):
        self.fenster.mainloop()
        return self.ergebnis


def _dpi_scharf():
    try:
        import ctypes
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Befehlszeile
# ---------------------------------------------------------------------------

def lies_argumente(argv):
    p = argparse.ArgumentParser(prog="GROB-Setup", add_help=True)
    p.add_argument("--ziel")
    p.add_argument("--ohne-registry", action="store_true")
    p.add_argument("--ohne-verknuepfung", action="store_true")
    p.add_argument("--still", action="store_true")
    p.add_argument("--desktop", action="store_true", default=None)
    p.add_argument("--starten", action="store_true", default=None)
    p.add_argument("--ohne-start", dest="starten", action="store_false")
    p.add_argument("--deinstallieren", action="store_true")
    p.add_argument("--daten-loeschen", action="store_true")
    p.add_argument("--protokoll")
    p.add_argument("--paket")
    p.add_argument("--ohne-addon", action="store_true")
    p.add_argument("--aus-temp", action="store_true")
    return p.parse_args(argv)


class Protokoll:
    def __init__(self, pfad):
        self.pfad = Path(pfad)
        self.zeilen = []

    def __call__(self, text):
        self.zeilen.append(text)
        try:
            with open(self.pfad, "a", encoding="utf8") as f:
                f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
        except OSError:
            pass


def main(argv=None, registry=None, verknuepfung=None, stopper=None, starter=starte_grob, addon=aktualisiere_addon):
    argv = list(sys.argv[1:] if argv is None else argv)
    a = lies_argumente(argv)
    paket, info = eingebaut()
    if a.paket:
        paket, info = Path(a.paket), {}
        info_datei = Path(a.paket).with_name(PAKET_INFO)
        if info_datei.is_file():
            info = json.loads(info_datei.read_text(encoding="utf8"))
    version = info.get("version", "") or eigene_version()
    gepackt = bool(getattr(sys, "frozen", False))
    if paket is None and not a.deinstallieren and not gepackt:
        print("Aus dem Quelltext: --paket ZIP zum Installieren oder --deinstallieren angeben.")
        return 1
    entfernen = a.deinstallieren or paket is None            # GROB-Deinstallation.exe hat kein Paket
    if a.ziel:
        ziel = Path(a.ziel).resolve()
    elif paket is None and gepackt:
        ziel = Path(sys.executable).resolve().parent         # die Deinstallation liegt im Programmordner
    else:
        ziel = standard_ziel()
    if entfernen and not version:
        version = (lies_manifest(ziel) or {}).get("version", "")
    log = Protokoll(a.protokoll or Path(tempfile.gettempdir()) / "GROB-Setup.log")
    log("GROB-Setup %s: %s %s" % (version or "?", "Deinstallation" if entfernen else "Installation", ziel))
    registry = Nichts() if a.ohne_registry else registry
    verknuepfung = Nichts() if a.ohne_verknuepfung else verknuepfung

    # Die Deinstallation darf nicht aus dem Ordner laufen, den sie leeren soll.
    if entfernen and gepackt and not a.aus_temp and _unter(sys.executable, ziel):
        weiter = [x for x in argv if x not in ("--aus-temp",)]
        if "--ziel" in weiter:
            i = weiter.index("--ziel")
            del weiter[i:i + 2]
        aus_temp_neu_starten(weiter, ziel)
        return 0
    ausser = [os.path.join(str(ziel), DEINSTALLATION)] if a.aus_temp else []

    def nur_aus(behalten, _start, melde):
        deinstalliere(ziel, daten_behalten=behalten, registry=registry, verknuepfung=verknuepfung,
                          log=lambda t: (log(t), melde(t)), stopper=stopper, ausser=ausser)
        if a.aus_temp:                                    # die Deinstallation im Ordner ist beendet: noch einmal versuchen
            for p in ausser:
                _loesche(Path(p), versuche=10)
            try:
                ziel.rmdir()
            except OSError:
                pass
        if behalten and Path(ziel).exists():
            return "GROB ist entfernt. Deine Daten und Einstellungen liegen weiter in %s." % ziel
        return "GROB ist entfernt."

    def nur_ein(desktop, start, melde):
        alt = lies_manifest(ziel)
        alt_version = alt.get("version", "") if installiert(alt) else None
        r = installiere(paket, ziel, version=version, desktop=desktop, registry=registry, verknuepfung=verknuepfung,
                        log=lambda t: (log(t), melde(t)), stopper=stopper)
        if r["update"]:
            if alt_version and version and alt_version != version:
                text = "GROB ist von %s auf %s aktualisiert." % (alt_version, version)
            else:
                text = "GROB ist aktualisiert."
            text += " Deine Daten und Einstellungen sind geblieben."
        else:
            text = "GROB ist installiert. Du findest es im Startmenü unter „GROB“."
        if r["behalten"]:
            text += (" Deine geänderten Listen bleiben; die neue Fassung liegt daneben: %s"
                     % ", ".join(b + NEU_ENDUNG for b in r["behalten"]))
        if r["update"] and not a.ohne_addon and addon_war_installiert(ziel):
            try:
                _, satz = addon(ziel, log=lambda t: (log(t), melde(t)))
            except Exception as e:                        # das Update gilt trotzdem
                log("Addon nicht kopiert: %s" % e)
                satz = "Das Addon im Spiel wurde nicht aktualisiert. WoW beenden und dieses Setup noch einmal starten."
            text += " " + satz
        if r["sammler_lief"]:                             # lief vor dem Update: wieder wie vorher, auch ohne Fenster
            log("Starte den Sammler wieder")
            starter(ziel, programm="GROB-Companion.exe", argumente=["lauf"])
        if start:
            log("Starte GROB")
            starter(ziel)
        return text

    try:
        if a.still:
            try:
                if entfernen:
                    text = nur_aus(not a.daten_loeschen, False, lambda t: None)
                else:
                    text = nur_ein(a.desktop, bool(a.starten), lambda t: None)
                log(text)
                return 0
            except SetupFehler as e:
                log("Fehler: %s" % e)
                return 1
        if entfernen:
            if not installiert(lies_manifest(ziel)):
                meldung("In %s ist keine GROB-Installation." % ziel, 0x10)
                return 1
            behalten = frage_deinstallation(ziel)
            if behalten is None:
                return 2
            try:
                meldung(nur_aus(behalten, False, lambda t: None))
                return 0
            except SetupFehler as e:
                log("Fehler: %s" % e)
                meldung(str(e), 0x10)
                return 1
        _dpi_scharf()
        try:
            pruefe_ziel(ziel)
        except SetupFehler as e:
            log("Fehler: %s" % e)
            ui = Oberflaeche(ziel, None, version=version)
            ui._fertig(str(e), 1)
            return ui.zeige()
        alt = lies_manifest(ziel)
        ui = Oberflaeche(ziel, nur_ein, version=version, desktop=bool((alt or {}).get("desktop")),
                         alt_version=alt.get("version", "") if installiert(alt) else None, starten=a.starten is not False,
                         addon=installiert(alt) and not a.ohne_addon and addon_war_installiert(ziel))
        return ui.zeige()
    finally:
        if a.aus_temp:
            raeume_kopie_spaeter_weg()


if __name__ == "__main__":
    sys.exit(main())
