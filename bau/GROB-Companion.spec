# PyInstaller-Bauplan fuer GROB (GS9/VT4). Aufruf aus dem Projektordner: bau\baue.cmd
# (oder: python -m PyInstaller --noconfirm --clean --distpath bau\dist --workpath bau\build bau\GROB-Companion.spec)
#
# Ergebnis: bau\dist\GROB\ mit
#   GROB.exe            das Programmfenster (S2b, O1): die Seiten in einem eigenen Fenster mit WebView2, ohne Adresszeile
#   GROB-Companion.exe  ohne Konsolenfenster; ohne Befehl = lauf (Symbol im Infobereich, Daten.lua, Seite wahlweise)
#   GROB-Konsole.exe    mit Konsolenfenster; Befehle wie python -m handel <befehl> (einrichten, status, autostart an ...)
#   dazu die Vorlagen (*.toml) und der Ordner addon\ zum Installieren ins Spiel.
#
# Ein Ordner statt einer einzelnen Datei (onedir) und contents_directory='.': Alles liegt neben den .exe. So zeigen
# konfig.PROJEKT und schranke.PROJEKT (Path(__file__).parent.parent) auf diesen Ordner; einstellungen.toml, daten\ und berichte\
# entstehen dort, wie heute im Projektordner. Eine einzelne .exe wuerde sich bei jedem Start in einen Temp-Ordner entpacken,
# und die Daten laegen dort. Ausserdem schlagen Virenscanner bei onedir seltener an.
#
# Fremdbibliothek: nur pywebview (mit pythonnet) fuer GROB.exe (Entscheidung O1 vom 03.12.2026). Die Haken fuer webview und clr
# bringt PyInstaller mit (pyinstaller-hooks-contrib: WebView2Loader.dll, Microsoft.Web.WebView2.*.dll, Python.Runtime.dll).
# Die WebView2-Laufzeit selbst kommt nicht ins Paket: Windows 11 hat sie. Fehlt sie, oeffnet GROB.exe Edge im App-Modus oder
# den Browser. Companion und Konsole bleiben ohne pywebview (excludes), das Symbol im Infobereich startet GROB.exe.

import os
import sys

from PyInstaller.utils.hooks import collect_submodules

PROJEKT = os.path.dirname(SPECPATH)          # SPECPATH = Ordner dieser Datei (bau\)
sys.path.insert(0, PROJEKT)                  # damit collect_submodules das Paket handel findet

# Die Seiten laden Module erst bei Bedarf (importlib, Importe in Funktionen): alle Module des Pakets ausdruecklich mitnehmen.
versteckt = collect_submodules("handel")

# Vorlagen, die das Tool liest. Robs persoenliche Dateien (einstellungen.toml, merkliste.toml, beobachtung.toml,
# ereignisse.toml) gehoeren NICHT ins Paket; einstellungen.toml legt "GROB-Konsole.exe einrichten" an.
vorlagen = ["einstellungen.beispiel.toml", "vorlagen.toml", "versorgung.toml", "verbrauchsgueter.toml", "instanzen.toml"]
daten = [(os.path.join(PROJEKT, n), ".") for n in vorlagen if os.path.isfile(os.path.join(PROJEKT, n))]
daten.append((os.path.join(PROJEKT, "addon"), "addon"))
# Programmsymbol (S19, gezeichnet von bau\zeichne_symbol.py): fuer Fenster und Infobereich zur Laufzeit (handel\grob.ico) und als
# Symbol der drei .exe (Explorer, Verknuepfung, Taskleiste). Kein Bild aus dem Spiel.
SYMBOL = os.path.join(PROJEKT, "handel", "grob.ico")
daten.append((SYMBOL, "handel"))

# pywebview: nur das Windows-Fenster mit WebView2 (winforms + edgechromium); die anderen Oberflaechen (Qt, GTK, CEF, Cocoa,
# Android) gibt es hier nicht.
FENSTER_MODULE = ["webview", "webview.platforms.winforms", "webview.platforms.edgechromium", "clr"]
FREMD = ["webview", "clr", "clr_loader", "pythonnet", "bottle", "proxy_tools"]
NICHT_DA = ["tkinter", "webview.platforms.qt", "webview.platforms.gtk", "webview.platforms.cef", "webview.platforms.cocoa",
            "webview.platforms.android", "webview.platforms.mshtml", "qtpy", "PyQt5", "PyQt6", "PySide2", "PySide6", "gi", "cefpython3"]


def analyse(skript, mit_fenster=False):
    # je Einstieg eine eigene Analyse, damit jede .exe ihre eigenen Laufzeit-Haken behaelt
    return Analysis([os.path.join(SPECPATH, skript)], pathex=[PROJEKT], datas=daten,
                    hiddenimports=versteckt + (FENSTER_MODULE if mit_fenster else []),
                    excludes=NICHT_DA + ([] if mit_fenster else FREMD), noarchive=False)


a_start = analyse("grob_start.py")
a_konsole = analyse("grob_konsole.py")
a_fenster = analyse("grob_fenster.py", mit_fenster=True)

exe_companion = EXE(
    PYZ(a_start.pure), a_start.scripts, [],
    exclude_binaries=True,
    name="GROB-Companion",
    console=False,
    contents_directory=".",
    icon=SYMBOL,
    upx=False,                # UPX-gepackte Programme halten Virenscanner oefter fuer verdaechtig
)
exe_konsole = EXE(
    PYZ(a_konsole.pure), a_konsole.scripts, [],
    exclude_binaries=True,
    name="GROB-Konsole",
    console=True,
    contents_directory=".",
    icon=SYMBOL,
    upx=False,
)
exe_fenster = EXE(
    PYZ(a_fenster.pure), a_fenster.scripts, [],
    exclude_binaries=True,
    name="GROB",
    console=False,
    contents_directory=".",
    icon=SYMBOL,
    upx=False,
)
COLLECT(
    exe_companion, exe_konsole, exe_fenster,
    a_start.binaries, a_start.datas, a_konsole.binaries, a_konsole.datas, a_fenster.binaries, a_fenster.datas,
    upx=False,
    name="GROB",
)
