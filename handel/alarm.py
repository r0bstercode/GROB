"""Alarm nach Plan 9.3: ein kurzer Ton und eine Windows-Benachrichtigung, wenn sich ein Gang ans Auktionshaus lohnt.

Ausgeloest wird nur, wenn alle Bedingungen gelten:
  1. Der Besuch lohnt nach der Rechnung in auswertung\\besuch.py.
  2. Der Preisstand ist hoechstens 75 Minuten alt.
  3. Die Lage hat sich seit dem letzten Alarm geaendert: ein neues Item, oder der Wert ist um die Haelfte gestiegen.
  4. Es ist keine Ruhezeit, der letzte Alarm liegt mindestens eine Stunde zurueck, und heute gab es hoechstens drei.
  5. Wahlweise: Wow.exe laeuft.

Jeder solche Zeitpunkt steht in der Tabelle alarm. Ist der Alarm in den Einstellungen ausgeschaltet, bleibt es bei dem Eintrag
(laut=0): kein Ton, keine Benachrichtigung. Es wird nichts ans Spiel gesendet und nichts im Spiel gelesen; die Frage, ob
Wow.exe laeuft, beantwortet die Prozessliste von Windows.
"""

import json
import os
import subprocess
import time

from . import geld, konfig as konfigm, protokoll
from .auswertung import besuch

ANSTIEG = 1.5      # Bedingung 3: Wert um die Haelfte gestiegen


def in_ruhezeit(ruhezeiten, jetzt):
    t = time.localtime(jetzt)
    minute = t.tm_hour * 60 + t.tm_min
    for text in ruhezeiten:
        spanne = konfigm.ruhezeit(text)
        if spanne is None:
            continue
        von, bis = spanne
        if (von <= minute < bis) if von <= bis else (minute >= von or minute < bis):
            return True
    return False


def wow_laeuft():
    """True, wenn in der Prozessliste von Windows ein Wow.exe steht. Liest nur Prozessnamen."""
    try:
        import ctypes
        from ctypes import wintypes

        class Eintrag(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                        ("szExeFile", ctypes.c_wchar * 260)]
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Eintrag)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        bild = k32.CreateToolhelp32Snapshot(0x2, 0)
        if bild in (None, wintypes.HANDLE(-1).value):
            return False
        try:
            e = Eintrag()
            e.dwSize = ctypes.sizeof(Eintrag)
            ok = k32.Process32FirstW(bild, ctypes.byref(e))
            while ok:
                if e.szExeFile.lower() in ("wow.exe", "wowclassic.exe"):
                    return True
                ok = k32.Process32NextW(bild, ctypes.byref(e))
        finally:
            k32.CloseHandle(bild)
    except Exception:
        protokoll.fehler("Prozessliste nicht lesbar")
    return False


def pruefe(con, konfig, jetzt, bewertung=None, laeuft_wow=wow_laeuft):
    """Prueft die Bedingungen. Gibt (alarm_oder_None, grund) zurueck; alarm ist ein dict fuer die Tabelle alarm."""
    a = konfig["alarm"]
    b = bewertung if bewertung is not None else besuch.bewerte(con, konfig, jetzt)
    if not b["lohnt"]:
        return None, "Kein Besuch lohnt gerade."
    c = b["bester"]
    if not b["preisstand"] or jetzt - b["preisstand"] > a["preis_hoechstens_minuten"] * 60:
        return None, "Der Preisstand ist älter als %d Minuten." % a["preis_hoechstens_minuten"]
    items = sorted(t["item"] for t in c["einstellungen"])
    letzter = con.execute("SELECT * FROM alarm ORDER BY id DESC LIMIT 1").fetchone()
    if letzter is not None:
        try:
            alte = set(json.loads(letzter["items"]))
        except ValueError:
            alte = set()
        neu = set(items) - alte
        if not neu and c["wert"] < letzter["wert"] * ANSTIEG:
            return None, "Die Lage ist seit dem letzten Alarm unverändert."
    if in_ruhezeit(a["ruhezeiten"], jetzt):
        return None, "Ruhezeit."
    if letzter is not None and jetzt - letzter["zeit"] < a["abstand_minuten"] * 60:
        return None, "Der letzte Alarm ist weniger als %d Minuten her." % a["abstand_minuten"]
    t = time.localtime(jetzt)
    tagesbeginn = int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1)))
    if con.execute("SELECT COUNT(*) FROM alarm WHERE zeit>=?", (tagesbeginn,)).fetchone()[0] >= a["hoechstens_je_tag"]:
        return None, "Heute gab es schon %d Alarme." % a["hoechstens_je_tag"]
    if a["nur_wenn_wow_laeuft"] and not laeuft_wow():
        return None, "WoW läuft nicht."
    text = "%s: %d Posten einstellen, bringt voraussichtlich %s mehr als der Händler, etwa %d Minuten." % (
        c["name"].split("-")[0], len(c["einstellungen"]), gold(c["wert"]), max(1, round(c["minuten"])))
    return dict(zeit=jetzt, charakter=c["name"], wert=c["wert"], minuten=c["minuten"], items=json.dumps(items), preisstand=b["preisstand"],
                laut=1 if a["an"] else 0, text=text), "Alle Bedingungen erfüllt."


def gold(kupfer):
    """Betrag im Alarmtext nach der Geldregel (handel/geld.py, wie Seite und Spiel), mit Buchstaben: "893g 48s"."""
    return geld.text(kupfer)


def melde(titel, text, ton=True):
    """Kurzer Ton und Windows-Benachrichtigung. Wartet nicht. Fehler landen im Protokoll und halten nichts auf."""
    if ton:
        try:
            import winsound
            winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
        except Exception:
            protokoll.fehler("Alarmton nicht abspielbar")
    try:
        # Der Text geht ueber Umgebungsvariablen an PowerShell, nicht ueber die Befehlszeile.
        befehl = ("Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; "
                  "$n = New-Object System.Windows.Forms.NotifyIcon; $n.Icon = [System.Drawing.SystemIcons]::Information; $n.Visible = $true; "
                  "$n.ShowBalloonTip(10000, $env:HANDEL_TITEL, $env:HANDEL_TEXT, 'Info'); Start-Sleep -Seconds 12; $n.Dispose()")
        umgebung = dict(os.environ, HANDEL_TITEL=titel[:60], HANDEL_TEXT=text[:250])
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", befehl], env=umgebung,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    except Exception:
        protokoll.fehler("Windows-Benachrichtigung nicht moeglich")
        return False


def lauf(con, konfig, jetzt, bewertung=None, melder=melde):
    """Ein Durchgang fuer den Sammler: pruefen, eintragen, bei eingeschaltetem Alarm melden. Gibt den Eintrag oder None zurueck."""
    a, grund = pruefe(con, konfig, jetzt, bewertung)
    if a is None:
        return None
    with con:
        con.execute("INSERT INTO alarm (zeit, charakter, wert, minuten, items, preisstand, laut, text) VALUES (:zeit,:charakter,:wert,:minuten,:items,:preisstand,:laut,:text)", a)
    protokoll.log("Alarm%s: %s" % ("" if a["laut"] else " (stumm, ausgeschaltet)", a["text"]))
    if a["laut"]:
        melder("Handelsassistent: Besuch lohnt sich", a["text"])
    return a


def letzte(con, anzahl=20):
    return con.execute("SELECT * FROM alarm ORDER BY id DESC LIMIT ?", (anzahl,)).fetchall()
