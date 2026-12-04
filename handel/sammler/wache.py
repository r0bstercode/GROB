"""Dateiwache: sieht regelmaessig nach den Quelldateien und gibt neue, stabile Fassungen an die Parser."""

import time

from .. import protokoll
from ..daten import db as dbm
from . import lesen

NOTFALL_SEKUNDEN = 600   # so lange muss eine abgewiesene Fassung unveraendert liegen, bevor sie als Ganzes gesichert wird


class Quelle:
    """Eine ueberwachte Datei mit ihrem Parser."""

    def __init__(self, name, pfad, verarbeite, notfall=None, pflicht=True):
        self.name = name
        self.pfad = pfad
        self.verarbeite = verarbeite      # Funktion (con, konfig, gelesen) -> dict mit 'ergebnis' und 'hinweis'
        self.notfall = notfall            # Funktion (con, konfig, gelesen) oder None
        # True: Fehlt die Datei, steht einmal eine Warnung in zustand (nur fuer eigene, von Hand gepflegte Dateien).
        # False: Fehlen ist ein ruhiger Zustand ohne Meldung. So sind alle fremden Dateien eingehaengt (TSM, Syndicator,
        # FojjiCore, FishFry) und auch RobsHandel.lua, die erst nach dem ersten Ausloggen entsteht (dienst.quellen).
        self.pflicht = pflicht
        self.gesehen = None               # letztes Kennzeichen (mtime_ns, Groesse)
        self.gesehen_seit = 0.0           # monotone Zeit, seit der das Kennzeichen unveraendert ist
        self.erledigt = None              # Kennzeichen der zuletzt verarbeiteten Fassung
        self.letztes = None               # Ergebnis der letzten Verarbeitung
        self.letztes_zeit = None          # Unix-Zeit der letzten Verarbeitung
        self.notfall_fuer = None          # Kennzeichen, fuer das der Notfall schon gelaufen ist
        self.fehlt_gemeldet = False


class Wache:
    def __init__(self, konfig, con, quellen, pause=1.0):
        self.konfig = konfig
        self.con = con
        self.quellen = quellen
        self.pause = pause

    def _melde(self, quelle, stufe, text):
        try:
            with self.con:
                dbm.melde(self.con, quelle, stufe, text)
        except Exception:
            protokoll.fehler("Meldung konnte nicht gespeichert werden: %s" % text)

    def runde(self, sofort=False):
        """Sieht jede Quelle einmal an. sofort=True wartet die Ruhezeit nicht ab. Gibt die Ergebnisse je Quelle zurueck."""
        ruhe = float(self.konfig["sammler"]["ruhe_sekunden"])
        ergebnisse = {}
        for q in self.quellen:
            try:
                e = self._sieh_nach(q, ruhe, sofort)
            except Exception as ex:
                protokoll.fehler("Quelle %s: unerwarteter Fehler" % q.name)
                self._melde(q.name, "fehler", "Unerwarteter Fehler beim Verarbeiten: %s: %s" % (type(ex).__name__, ex))
                e = dict(ergebnis="fehler", hinweis=str(ex))
                q.letztes, q.letztes_zeit = e, dbm.jetzt()
                q.erledigt = q.gesehen   # nicht in jeder Runde erneut scheitern; die naechste Aenderung der Datei stoesst neu an
            if e is not None:
                ergebnisse[q.name] = e
        return ergebnisse

    def _sieh_nach(self, q, ruhe, sofort):
        k = lesen.kennzeichen(q.pfad)
        if k is None:
            if q.pflicht and not q.fehlt_gemeldet:
                self._melde(q.name, "warnung", "Datei fehlt: %s" % q.pfad)
                q.fehlt_gemeldet = True
            q.gesehen = None
            return None
        if q.fehlt_gemeldet:
            self._melde(q.name, "ok", "Datei ist wieder da: %s" % q.pfad)
            q.fehlt_gemeldet = False
        jetzt_m = time.monotonic()
        if k != q.gesehen:
            q.gesehen, q.gesehen_seit = k, jetzt_m
        if k == q.erledigt:
            self._notfall(q, k, jetzt_m)
            return None
        if not sofort and jetzt_m - q.gesehen_seit < ruhe:
            return None
        gelesen = lesen.lies_stabil(q.pfad, self.pause)
        if gelesen is None:
            return None            # aendert sich gerade; naechste Runde
        e = q.verarbeite(self.con, self.konfig, gelesen)
        q.letztes, q.letztes_zeit = e, dbm.jetzt()
        if lesen.kennzeichen(q.pfad) == k:
            q.erledigt = k
        if e.get("ergebnis") not in ("bekannt",):
            protokoll.log("%s: %s%s" % (q.name, e.get("ergebnis"), (" (" + str(e.get("hinweis")) + ")") if e.get("hinweis") else ""))
        return e

    def _notfall(self, q, k, jetzt_m):
        if q.notfall is None or q.letztes is None or q.letztes.get("ergebnis") != "abgewiesen":
            return
        if q.notfall_fuer == k or jetzt_m - q.gesehen_seit < NOTFALL_SEKUNDEN:
            return
        gelesen = lesen.lies_stabil(q.pfad, self.pause)
        if gelesen is None:
            return
        q.notfall(self.con, self.konfig, gelesen)
        q.notfall_fuer = k
        protokoll.log("%s: abgewiesene Fassung als Ganzes gesichert" % q.name, "warnung")
