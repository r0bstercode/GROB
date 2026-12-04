"""Start mit Windows, wahlweise (GS9, Entscheidung D9: Voreinstellung aus).

`python -m handel autostart an` traegt GROB unter dem eigenen Benutzer ein (Registry HKCU\\...\\Run, Wert "GROB"): Beim
Anmelden startet GROB still im Hintergrund (pythonw, kein Fenster, kein Browser). `autostart aus` entfernt den Eintrag wieder,
`autostart status` zeigt ihn. Keine Adminrechte, nichts unter HKLM, kein Dienst. Laeuft GROB schon (z. B. per Start.cmd), endet
ein zweiter Start sofort (Sperre in dienst.py).

Der Ort ist austauschbar (Ablage): Tests geben eine Attrappe mit und beruehren nie die echte Registry.
"""

import sys
from pathlib import Path

from . import konfig as konfigm

NAME = "GROB"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
ORT_TEXT = r"HKEY_CURRENT_USER\%s, Wert %s" % (RUN, NAME)


class Registry:
    """Der Run-Schluessel des angemeldeten Benutzers (winreg, nur Standardbibliothek)."""

    def __init__(self, schluessel=RUN):
        import winreg
        self.w = winreg
        self.schluessel = schluessel

    def lies(self, name):
        try:
            with self.w.OpenKey(self.w.HKEY_CURRENT_USER, self.schluessel, 0, self.w.KEY_READ) as k:
                wert, _ = self.w.QueryValueEx(k, name)
                return wert
        except FileNotFoundError:
            return None

    def schreibe(self, name, wert):
        with self.w.CreateKeyEx(self.w.HKEY_CURRENT_USER, self.schluessel, 0, self.w.KEY_SET_VALUE) as k:
            self.w.SetValueEx(k, name, 0, self.w.REG_SZ, wert)

    def loesche(self, name):
        """True, wenn es den Wert gab."""
        try:
            with self.w.OpenKey(self.w.HKEY_CURRENT_USER, self.schluessel, 0, self.w.KEY_SET_VALUE) as k:
                self.w.DeleteValue(k, name)
            return True
        except FileNotFoundError:
            return False


def befehlszeile(projekt=None, exe=None, gepackt=None):
    """Die Zeile, die Windows beim Anmelden ausfuehrt.

    Gepacktes Programm (PyInstaller, sys.frozen): "<GROB-Companion.exe>" lauf.
    Sonst pythonw (ohne Fenster) mit dem Projektordner als Arbeitsordner und im Suchpfad, wie Start.cmd mit `cd /d`; `-m handel`
    allein ginge nicht, weil Windows den Eintrag nicht im Projektordner startet. ValueError bei Anfuehrungszeichen im Pfad."""
    gepackt = getattr(sys, "frozen", False) if gepackt is None else gepackt
    exe = Path(exe or sys.executable)
    if gepackt:
        return '"%s" lauf' % exe
    projekt = Path(projekt or konfigm.PROJEKT)
    if any(z in str(projekt) + str(exe) for z in "'\""):
        raise ValueError("Der Pfad enthält ein Anführungszeichen; so lässt sich kein Autostart eintragen: %s" % projekt)
    if exe.name.lower() == "python.exe" and (exe.parent / "pythonw.exe").is_file():
        exe = exe.parent / "pythonw.exe"
    code = ("import os,sys;os.chdir(r'{p}');sys.path.insert(0,r'{p}');"
            "from handel.__main__ import main;sys.exit(main(['lauf']))").format(p=projekt)
    return '"%s" -c "%s"' % (exe, code)


def status(ablage, erwartet):
    """dict(an, zeile, passt): an = es gibt den Eintrag, passt = er zeigt auf dieses Programm in diesem Ordner."""
    zeile = ablage.lies(NAME)
    return dict(an=zeile is not None, zeile=zeile, passt=zeile == erwartet)


def an(ablage, zeile):
    ablage.schreibe(NAME, zeile)


def aus(ablage):
    return ablage.loesche(NAME)
