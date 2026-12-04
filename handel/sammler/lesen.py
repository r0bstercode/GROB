"""Quelldateien lesen, ohne andere Programme zu stoeren.

Die Dateien gehoeren dem Spiel und der TSM-App. Hier wird nur gelesen, und zwar so,
dass der Eigentuemer die Datei waehrenddessen schreiben, umbenennen oder ersetzen kann.
"""

import hashlib
import os
import time
from collections import namedtuple

Gelesen = namedtuple("Gelesen", "daten sha256 mtime groesse")


def lies_bytes(pfad):
    """Liest eine Datei vollstaendig. Unter Windows mit allen Freigaben (Lesen, Schreiben, Loeschen)."""
    if os.name != "nt":
        with open(pfad, "rb") as f:
            return f.read()
    import ctypes
    import msvcrt
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    NUR_LESEN = 0x80000000          # GENERIC_READ
    ALLE_FREIGABEN = 0x1 | 0x2 | 0x4  # FILE_SHARE_READ | WRITE | DELETE
    VORHANDENE = 3                  # OPEN_EXISTING
    griff = k32.CreateFileW(str(pfad), NUR_LESEN, ALLE_FREIGABEN, None, VORHANDENE, 0x80, None)
    if griff is None or griff == wintypes.HANDLE(-1).value:
        fehler = ctypes.get_last_error()
        if fehler in (2, 3):
            raise FileNotFoundError(str(pfad))
        raise ctypes.WinError(fehler)
    fd = msvcrt.open_osfhandle(griff, os.O_RDONLY | os.O_BINARY)
    with os.fdopen(fd, "rb") as f:
        return f.read()


def kennzeichen(pfad):
    """Aenderungszeit (ns) und Groesse einer Datei, oder None, wenn sie fehlt."""
    try:
        st = os.stat(pfad)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def lies_stabil(pfad, pause=1.0):
    """Liest die Datei zweimal im Abstand von `pause` Sekunden.

    Gibt Gelesen zurueck, wenn beide Lesungen und die Dateikennzeichen gleich sind.
    Gibt None zurueck, wenn die Datei fehlt oder sich waehrenddessen aendert.
    """
    k1 = kennzeichen(pfad)
    if k1 is None:
        return None
    try:
        a = lies_bytes(pfad)
        if pause > 0:
            time.sleep(pause)
        b = lies_bytes(pfad)
    except OSError:
        return None
    k2 = kennzeichen(pfad)
    if k1 != k2 or a != b or len(a) != k1[1]:
        return None
    return Gelesen(a, hashlib.sha256(a).hexdigest(), k1[0] // 1_000_000_000, len(a))
