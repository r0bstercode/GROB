"""Programmprotokoll in daten\\protokoll.log. Fuer Diagnose; die Datenqualitaet steht in der Tabelle zustand."""

import threading
import time
import traceback
from pathlib import Path

from . import schranke

_SPERRE = threading.Lock()
_DATEI = None
MAX_BYTES = 5 * 1024 * 1024


def richte_ein(daten_ordner):
    """Legt fest, wohin geschrieben wird. Ohne Aufruf bleibt das Protokoll stumm (z. B. in Tests)."""
    global _DATEI
    _DATEI = Path(daten_ordner) / "protokoll.log"


def log(text, stufe="info"):
    if _DATEI is None:
        return
    zeile = "%s [%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), stufe, text)
    with _SPERRE:
        try:
            if _DATEI.exists() and _DATEI.stat().st_size > MAX_BYTES:
                alt = _DATEI.with_name(_DATEI.name + ".alt")
                schranke.erlaubt(alt)
                _DATEI.replace(alt)
            with schranke.oeffne(_DATEI, "a", encoding="utf8") as f:
                f.write(zeile)
        except OSError:
            pass  # das Protokoll darf den Sammler nie anhalten


def fehler(text):
    """Schreibt den Text und die laufende Ausnahme mit Herkunft ins Protokoll."""
    log(text + "\n" + traceback.format_exc(), "fehler")
