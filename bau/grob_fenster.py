"""Einstieg fuer GROB.exe (PyInstaller, ohne Konsolenfenster): das Programmfenster, wie `python -m handel fenster [/pfad]`.

Das Fenster zeigt die Seiten des laufenden Sammlers (GROB-Companion.exe) in einem eigenen Fenster mit WebView2. Laeuft der Sammler
nicht, kommt eine Hinweisseite mit dem Knopf "Sammler starten". Nur ein Fenster: ein zweiter Start holt das erste nach vorn.
"""

import sys

from handel.__main__ import main

if __name__ == "__main__":
    sys.exit(main(["fenster"] + sys.argv[1:]))
