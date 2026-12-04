"""Taegliche Sicherung der Datenbank nach daten\\sicherung (Plan 4.5).

Was bleibt (ausgeduennt, [sicherung]): die letzten `staende` Kopien, dazu die erste Kopie jeder der letzten `wochen` Kalenderwochen
und jedes der letzten `monate` Monate. Eine erste Kopie einer Woche oder eines Monats aendert sich nie mehr; so bleibt ein Stand
von vor Wochen erhalten, falls ein Schaden erst spaet auffaellt. Jede Kopie ist so gross wie die Datenbank.

Sicherungen vor einem Umbau ("handel-vor-<art>-<Unixzeit>.sqlite", art z. B. umbau, listen, belege) fallen nicht unter dieses
Ausduennen. Sie gehen nach `umbau_tage` Tagen weg (Zeit aus dem Namen); die juengste jeder Art bleibt immer (weg_vor).
"""

import datetime
import re
import sqlite3
import time
from pathlib import Path

from . import schranke
from .daten import db as dbm

VORSILBE = "handel-"
ENDUNG = ".sqlite"
VOR_UMBAU = re.compile(r"^handel-vor-(?P<art>.+)-(?P<zeit>\d+)\.sqlite$")


def ordner(konfig):
    return Path(konfig.daten) / "sicherung"


def name_fuer(jetzt):
    return VORSILBE + time.strftime("%Y-%m-%d", time.localtime(jetzt)) + ENDUNG


def vorhandene(konfig):
    o = ordner(konfig)
    if not o.is_dir():
        return []
    return sorted(p for p in o.iterdir() if p.name.startswith(VORSILBE) and p.name.endswith(ENDUNG))


def behalte(namen, staende, wochen=0, monate=0):
    """Die Namen der Kopien, die bleiben (Modulkopf). Namen ohne lesbares Datum bleiben immer."""
    tage = {}
    for n in namen:
        try:
            tage[n] = datetime.date.fromisoformat(n[len(VORSILBE):-len(ENDUNG)])
        except ValueError:
            pass
    bleibt = set(namen) - set(tage)
    folge = sorted(tage, key=lambda n: tage[n])
    bleibt |= set(folge[-max(1, staende):])
    for anzahl, schluessel in ((wochen, lambda d: tuple(d.isocalendar())[:2]), (monate, lambda d: (d.year, d.month))):
        erste = {}
        for n in folge:                               # aufsteigend: die erste Kopie je Woche oder Monat
            erste.setdefault(schluessel(tage[n]), n)
        for k in sorted(erste)[-anzahl:] if anzahl > 0 else ():
            bleibt.add(erste[k])
    return bleibt


def weg_vor(namen, jetzt, tage):
    """Die Sicherungen vor einem Umbau (VOR_UMBAU), die weg duerfen: aelter als `tage` Tage, aber nie die juengste ihrer Art.
    Andere Namen kommen nie vor."""
    je_art = {}
    for n in namen:
        m = VOR_UMBAU.match(n)
        if m:
            je_art.setdefault(m.group("art"), []).append((int(m.group("zeit")), n))
    weg = set()
    for liste in je_art.values():
        liste.sort()
        for zeit, n in liste[:-1]:                    # ohne die juengste
            if jetzt - zeit > tage * 86400:
                weg.add(n)
    return weg


def faellig(konfig, jetzt=None):
    """True, wenn es fuer den heutigen Tag noch keine Sicherung gibt."""
    jetzt = jetzt or dbm.jetzt()
    return not (ordner(konfig) / name_fuer(jetzt)).exists()


def _raeume_neben(neu):
    """Entfernt leere Begleitdateien einer Zwischenkopie ("<name>.neu-shm", "<name>.neu-wal"), auch von frueheren Laeufen im Ordner."""
    if not neu.parent.is_dir():
        return
    for p in sorted(neu.parent.glob("*.neu-shm")) + sorted(neu.parent.glob("*.neu-wal")):
        try:
            schranke.loesche(p)
        except OSError:
            pass                    # noch geoeffnet: beim naechsten Lauf


def sichere(con, konfig, jetzt=None, name=None):
    """Schreibt eine in sich stimmige Kopie der Datenbank und raeumt aeltere Kopien weg. Gibt den Pfad zurueck.
    name: eigener Dateiname (z. B. vor einer Uebernahme); ohne lesbares Datum bleibt die Kopie beim Ausduennen immer erhalten."""
    jetzt = jetzt or dbm.jetzt()
    ziel = schranke.erlaubt(ordner(konfig) / (name or name_fuer(jetzt)))
    schranke.ordner(ziel.parent)
    neu = schranke.erlaubt(ziel.with_name(ziel.name + ".neu"))
    _raeume_neben(neu)
    schranke.loesche(neu)
    kopie = sqlite3.connect(str(neu))
    try:
        con.backup(kopie)
        # Die Kopie erbt den WAL-Modus der Datenbank. Ein nur lesender Zugriff darauf legt "<name>-shm"/"-wal" an und kann sie
        # nicht wieder loeschen; deshalb wird die Kopie eine gewoehnliche Datei ohne Begleitdateien.
        kopie.execute("PRAGMA journal_mode=DELETE")
    finally:
        kopie.close()
    pruef = sqlite3.connect(neu.as_uri() + "?mode=ro", uri=True)
    try:
        ok = pruef.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        pruef.close()
    _raeume_neben(neu)
    if ok != "ok":
        schranke.loesche(neu)
        raise RuntimeError("Die Sicherung ist nicht in Ordnung: %s" % ok)
    neu.replace(ziel)
    s = konfig["sicherung"]
    namen = [p.name for p in vorhandene(konfig)]
    bleibt = behalte(namen, int(s["staende"]), int(s.get("wochen", 0)), int(s.get("monate", 0)))
    bleibt -= weg_vor(namen, jetzt, int(s.get("umbau_tage", 14)))
    for alt in vorhandene(konfig):
        if alt.name not in bleibt:
            schranke.loesche(alt)
    with con:
        dbm.melde(con, "sicherung", "ok", "Sicherung geschrieben: %s (%.1f MB)" % (ziel.name, ziel.stat().st_size / 1e6), jetzt)
        dbm.meta_setze(con, "letzte_sicherung", jetzt)
    return ziel
