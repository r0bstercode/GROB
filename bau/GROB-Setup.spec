# PyInstaller-Bauplan fuer den Installer GROB-Setup.exe (IN1). Aufruf aus dem Projektordner, NACH dem Programmpaket:
#   python -m PyInstaller --noconfirm --clean --distpath bau\dist --workpath bau\build bau\GROB-Companion.spec
#   python -m PyInstaller --noconfirm --clean --distpath bau\dist --workpath bau\build bau\GROB-Setup.spec
# (beides macht bau\baue.cmd). Siehe doku\Companion-Bau.md, Abschnitt "Installer".
#
# Ergebnis: bau\dist\GROB-Setup.exe, EINE Datei (onefile). Der Dateiname bleibt in jedem Release gleich, damit der feste Link
# .../releases/latest/download/GROB-Setup.exe immer auf die neueste Fassung zeigt; die Version steht nur in den Dateieigenschaften.
#
# Ablauf:
#   1. GROB-Deinstallation.exe bauen (dasselbe Skript bau\grob_setup.py, aber ohne Paket: es entfernt GROB). Sie kommt ins Paket
#      und liegt nach der Installation im Programmordner (Apps & Features ruft sie auf).
#   2. paket.zip aus bau\dist\GROB\ und der Deinstallation packen (LZMA), dazu paket.json mit der Version.
#   3. GROB-Setup.exe bauen, mit paket.zip, paket.json und dem Symbol als Daten.
# Die Version ist die EINE Fassung von Programm und Addon (handel.VERSION = ## Version in RobsHandel.toc), die Nutzer im Spiel
# und auf der Uebersicht sehen. Sie steht in paket.json, im Manifest grob-installation.json und als DisplayVersion in Apps & Features.

import json
import os
import re
import shutil
import sys
import zipfile

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo,
                                                 VarStruct, VSVersionInfo)

PROJEKT = os.path.dirname(SPECPATH)
PAKET = os.path.join(DISTPATH, "GROB")
SYMBOL = os.path.join(PROJEKT, "handel", "grob.ico")
ARBEIT = os.path.join(workpath, "setup-paket")

if not os.path.isfile(os.path.join(PAKET, "GROB.exe")):
    raise SystemExit("Erst das Programmpaket bauen (bau\\GROB-Companion.spec): %s fehlt" % os.path.join(PAKET, "GROB.exe"))
for privat in ("einstellungen.toml", "daten", "berichte", "merkliste.toml", "beobachtung.toml", "ereignisse.toml"):
    if os.path.exists(os.path.join(PAKET, privat)):
        raise SystemExit("Im Paket liegt %s (persoenliche Daten). Bitte entfernen und neu bauen." % privat)

# EINE Fassung fuer Programm und Addon: handel.VERSION (oberster nummerierter Eintrag in handel\aenderungen.py). Die TOC muss
# dieselbe Nummer tragen; sonst bricht der Bau ab, statt ein Setup mit zwei verschiedenen Nummern zu bauen.
sys.path.insert(0, PROJEKT)
import handel                                              # noqa: E402  (laedt nur handel\aenderungen.py)
VERSION = handel.VERSION
with open(os.path.join(PROJEKT, "addon", "RobsHandel", "RobsHandel.toc"), encoding="utf8") as f:
    TOC_VERSION = re.search(r"^## Version:\s*([0-9.]+)", f.read(), re.M).group(1)
if TOC_VERSION != VERSION:
    raise SystemExit("Fassung passt nicht: handel.VERSION %s, RobsHandel.toc %s. Bitte angleichen und neu bauen."
                     % (VERSION, TOC_VERSION))
PROGRAMM_VERSION = VERSION                                 # paket.json "programm": aeltere Setups lasen es getrennt


def versionsinfo(beschreibung, dateiname):
    zahlen = tuple((list(int(x) for x in VERSION.split(".")) + [0, 0, 0, 0])[:4])
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=zahlen, prodvers=zahlen, mask=0x3F, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
                          date=(0, 0)),
        kids=[StringFileInfo([StringTable("040704B0", [
                  StringStruct("CompanyName", "GROB"), StringStruct("FileDescription", beschreibung),
                  StringStruct("FileVersion", VERSION), StringStruct("InternalName", dateiname[:-4]),
                  StringStruct("OriginalFilename", dateiname), StringStruct("ProductName", "GROB"),
                  StringStruct("ProductVersion", VERSION)])]),
              VarFileInfo([VarStruct("Translation", [0x0407, 1200])])])


# Nur Standardbibliothek; nichts aus dem Programm (handel) und kein pywebview. Die Deinstallation fragt nur mit
# Windows-Meldungsfenstern und kommt ohne tkinter aus (rund 4 MB kleiner); das Setup zeigt ein tkinter-Fenster.
WEG = ["handel", "webview", "clr", "clr_loader", "pythonnet", "bottle", "proxy_tools", "setuptools", "pydoc", "unittest",
       "sqlite3", "asyncio", "email", "http", "xml", "multiprocessing",
       "_hashlib", "ssl", "_ssl"]     # ohne OpenSSL (1,9 MB): hashlib nimmt dann das eingebaute sha256
a = Analysis([os.path.join(SPECPATH, "grob_setup.py")], pathex=[], datas=[(SYMBOL, ".")], excludes=WEG, noarchive=False)
pyz = PYZ(a.pure)
a_aus = Analysis([os.path.join(SPECPATH, "grob_setup.py")], pathex=[], datas=[], excludes=WEG + ["tkinter", "_tkinter"],
                 noarchive=False)

# 1. Deinstallation
EXE(PYZ(a_aus.pure), a_aus.scripts, a_aus.binaries, a_aus.datas, [],
    name="GROB-Deinstallation", console=False, upx=False, icon=SYMBOL,
    version=versionsinfo("GROB entfernen", "GROB-Deinstallation.exe"))
os.makedirs(ARBEIT, exist_ok=True)
DEINST = os.path.join(ARBEIT, "GROB-Deinstallation.exe")
os.replace(os.path.join(DISTPATH, "GROB-Deinstallation.exe"), DEINST)

# 2. Paket
ZIP = os.path.join(ARBEIT, "paket.zip")
INFO = os.path.join(ARBEIT, "paket.json")
with zipfile.ZipFile(ZIP + ".tmp", "w", compression=zipfile.ZIP_LZMA) as z:
    for wurzel, ordner, dateien in os.walk(PAKET):
        ordner.sort()
        for name in sorted(dateien):
            if name.endswith(".pyc") and "__pycache__" in wurzel:
                continue
            voll = os.path.join(wurzel, name)
            z.write(voll, os.path.relpath(voll, PAKET).replace("\\", "/"))
    z.write(DEINST, "GROB-Deinstallation.exe")
os.replace(ZIP + ".tmp", ZIP)
with open(INFO, "w", encoding="utf8") as f:
    json.dump(dict(version=VERSION, programm=PROGRAMM_VERSION), f)

# 3. Setup
EXE(pyz, a.scripts, a.binaries, a.datas + [("paket.zip", ZIP, "DATA"), ("paket.json", INFO, "DATA")], [],
    name="GROB-Setup", console=False, upx=False, icon=SYMBOL,
    version=versionsinfo("GROB installieren", "GROB-Setup.exe"))
