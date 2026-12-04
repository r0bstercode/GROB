"""Sorgt dafuer, dass nur ein Sammler laeuft: eine gesperrte Datei in daten\\.

Die Sperre haelt das Betriebssystem. Stirbt der Prozess, ist sie sofort wieder frei;
eine liegengebliebene Datei blockiert also nichts.
"""

import os

from . import schranke


class Sperre:
    def __init__(self, pfad):
        self.pfad = pfad
        self.datei = None

    def nimm(self):
        """Versucht, die Sperre zu bekommen. Gibt True zurueck, wenn es geklappt hat."""
        datei = schranke.oeffne(self.pfad, "a+b")
        try:
            datei.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(datei.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(datei.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            datei.close()
            return False
        self.datei = datei
        return True

    def gib_frei(self):
        if self.datei is None:
            return
        try:
            self.datei.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.datei.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        self.datei.close()
        self.datei = None


def laeuft(pfad):
    """True, wenn ein anderer Prozess die Sperre haelt."""
    s = Sperre(pfad)
    if s.nimm():
        s.gib_frei()
        return False
    return True
