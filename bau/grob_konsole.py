"""Einstieg fuer GROB-Konsole.exe (PyInstaller, mit Konsolenfenster): genau wie `python -m handel <befehl>`, z. B.
`GROB-Konsole.exe einrichten`, `GROB-Konsole.exe status` oder `GROB-Konsole.exe autostart an`."""

import sys

from handel.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
