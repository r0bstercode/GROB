"""Handelsassistent fuer WoW: Forever. Meilenstein 1: Sammler und Datenbank.

Nur Python-Standardbibliothek. Liest im WoW-Ordner, schreibt nur im Projektordner (siehe schranke.py).

VERSION ist die EINE Fassung von Programm und Addon (gemeinsame Versionsnummer seit 0.35.0): der oberste Eintrag mit Nummer in
handel\\aenderungen.py. Beim Hochzaehlen aendern sich nur Kern.lua (RH.version), RobsHandel.toc (## Version), der neue oberste
Eintrag in aenderungen.py und die Tests; tests\\test_fassung.py prueft, dass alle drei gleich sind.
"""

import re as _re

_RE_FASSUNG = _re.compile(r"^\d{1,4}(\.\d{1,4}){1,3}$")      # wie netz.RE_FASSUNG (netz wird hier nicht geladen)


def _fassung():
    """Der oberste Eintrag mit Nummer in aenderungen.AENDERUNGEN (ein Eintrag mit Fassung None ist noch ohne Nummer). aenderungen.py
    laedt selbst nichts aus dem Paket: kein Importkreis. PyInstaller nimmt es ueber diesen Import mit."""
    from .aenderungen import AENDERUNGEN
    for eintrag in AENDERUNGEN:
        f = eintrag[0] if eintrag else None
        if isinstance(f, str) and _RE_FASSUNG.match(f.strip()):
            return f.strip()
    return "0.0.0"


VERSION = _fassung()
