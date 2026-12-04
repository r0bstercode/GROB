"""Einstieg fuer GROB-Companion.exe (PyInstaller, ohne Konsolenfenster).

Ohne Befehl startet GROB still im Hintergrund (wie `pythonw -m handel lauf`): Symbol im Infobereich, Daten.lua fuer das Addon,
die Seiten nur bei [fenster] seite = true. Mit Befehl wie `python -m handel <befehl>` (Ausgaben sieht man hier nicht; dafuer
gibt es GROB-Konsole.exe).
"""

import sys

from handel.__main__ import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["lauf"]))
