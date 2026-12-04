"""Von Hand gepflegte Dateien im Projektordner: einstellungen.toml, ereignisse.toml, beobachtung.toml.

Jede Fassung wird mit Zeit und Pruefsumme in konfig_version gespeichert (Plan 6.4, 16.1, 16.3).
Ein Ereignis gilt fuer spaetere Auswertungen erst ab dem Zeitpunkt, zu dem es in der Datei stand (bekannt_seit).
"""

import hashlib
import json
import re
import tomllib

from .. import konfig as konfigm
from ..daten import db as dbm
from . import wache

EREIGNIS_FELDER = ["art", "titel", "beginn", "ende", "uhrzeit", "zeitzone", "markt", "quelle", "abgerufen", "sicherheit", "betrifft", "anmerkung"]
RE_KENNUNG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
RE_ITEM = re.compile(r"^[ip]:\d+")


class Fehlerhaft(Exception):
    pass


def _text(daten):
    try:
        text = daten.decode("utf-8")
    except UnicodeDecodeError:
        raise Fehlerhaft("Die Datei ist nicht in UTF-8 gespeichert") from None
    return text[1:] if text.startswith("﻿") else text


def _toml(text):
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise Fehlerhaft("Schreibfehler in der Datei: %s" % e) from None


def _merke_fassung(con, datei, gelesen, text, ergebnis, jetzt):
    """Speichert die Fassung, falls neu. Gibt True zurueck, wenn sie neu war."""
    cur = con.execute("INSERT OR IGNORE INTO konfig_version (datei, sha256, text, bekannt_seit, ergebnis) VALUES (?,?,?,?,?)",
                      (datei, gelesen.sha256, text, jetzt, ergebnis))
    return cur.rowcount == 1


def _schon_gesehen(con, datei, gelesen):
    z = con.execute("SELECT ergebnis FROM konfig_version WHERE datei=? AND sha256=? AND id=(SELECT MAX(id) FROM konfig_version WHERE datei=?)",
                    (datei, gelesen.sha256, datei)).fetchone()
    return z["ergebnis"] if z else None


def _als_text(wert):
    if wert is None:
        return ""
    if isinstance(wert, (list, tuple)):
        return ", ".join(str(w) for w in wert)
    return str(wert)


# ---------------------------------------------------------------------------
# einstellungen.toml
# ---------------------------------------------------------------------------

def verarbeite_einstellungen(con, konfig, gelesen, jetzt=None):
    jetzt = jetzt or dbm.jetzt()
    datei = "einstellungen.toml"
    alt = _schon_gesehen(con, datei, gelesen)
    if alt is not None:
        return dict(ergebnis="bekannt", hinweis=alt)
    try:
        text = _text(gelesen.daten)
        neu = konfigm.aus_text(text, konfig.pfad, konfig.daten)
    except (Fehlerhaft, konfigm.KonfigFehler) as e:
        with con:
            _merke_fassung(con, datei, gelesen, gelesen.daten.decode("utf-8", "replace"), "fehler: %s" % e, jetzt)
            dbm.melde(con, "einstellungen", "warnung", "einstellungen.toml nicht uebernommen: %s. Es gelten weiter die alten Werte." % e, jetzt)
        return dict(ergebnis="fehler", hinweis=str(e))
    geaendert = konfig.sha256 != neu.sha256
    neustart = geaendert and (neu["pfade"] != konfig["pfade"] or neu["status"] != konfig["status"])
    konfig.uebernimm(neu)
    with con:
        erste = con.execute("SELECT COUNT(*) FROM konfig_version WHERE datei=?", (datei,)).fetchone()[0] == 0
        _merke_fassung(con, datei, gelesen, text, "ok", jetzt)
        if not erste:
            dbm.melde(con, "einstellungen", "hinweis",
                      "Neue Fassung von einstellungen.toml uebernommen." + (" Geaenderte Pfade oder der Port wirken erst nach einem Neustart." if neustart else ""), jetzt)
    return dict(ergebnis="ok", hinweis="uebernommen")


# ---------------------------------------------------------------------------
# ereignisse.toml
# ---------------------------------------------------------------------------

def lies_ereignisse(text):
    """Gibt eine Liste (kennung, felder-dict) zurueck. Loest Fehlerhaft aus, wenn die Datei nicht stimmt."""
    daten = _toml(text)
    liste = daten.get("ereignis", [])
    if not isinstance(liste, list):
        raise Fehlerhaft("[[ereignis]] muss eine Liste sein")
    aus, gesehen = [], set()
    for nr, e in enumerate(liste, 1):
        if not isinstance(e, dict):
            raise Fehlerhaft("Eintrag %d ist keine Tabelle" % nr)
        kennung = e.get("kennung")
        if not isinstance(kennung, str) or not RE_KENNUNG.match(kennung):
            raise Fehlerhaft("Eintrag %d: kennung fehlt oder enthaelt unerlaubte Zeichen" % nr)
        if kennung in gesehen:
            raise Fehlerhaft("kennung %s kommt doppelt vor" % kennung)
        gesehen.add(kennung)
        beginn = _als_text(e.get("beginn"))
        if not re.match(r"^\d{4}-\d{2}-\d{2}", beginn):
            raise Fehlerhaft("Eintrag %s: beginn muss ein Datum der Form JJJJ-MM-TT sein" % kennung)
        if not _als_text(e.get("quelle")).strip():
            raise Fehlerhaft("Eintrag %s: quelle fehlt (Adresse oder \"Rob\")" % kennung)
        felder = {f: _als_text(e.get(f)) for f in EREIGNIS_FELDER}
        unbekannt = sorted(k for k in e if k not in EREIGNIS_FELDER and k != "kennung")
        aus.append((kennung, felder, {k: _als_text(e[k]) for k in unbekannt}))
    return aus


def verarbeite_ereignisse(con, konfig, gelesen, jetzt=None):
    jetzt = jetzt or dbm.jetzt()
    datei = "ereignisse.toml"
    alt = _schon_gesehen(con, datei, gelesen)
    if alt is not None:
        return dict(ergebnis="bekannt", hinweis=alt)
    try:
        text = _text(gelesen.daten)
        eintraege = lies_ereignisse(text)
    except Fehlerhaft as e:
        with con:
            _merke_fassung(con, datei, gelesen, gelesen.daten.decode("utf-8", "replace"), "fehler: %s" % e, jetzt)
            dbm.melde(con, "ereignisse", "warnung", "ereignisse.toml nicht uebernommen: %s. Der Kalender bleibt, wie er war." % e, jetzt)
        return dict(ergebnis="fehler", hinweis=str(e))
    neu = geaendert = entfernt = 0
    with con:
        _merke_fassung(con, datei, gelesen, text, "ok", jetzt)
        da = set()
        for kennung, felder, weitere in eintraege:
            da.add(kennung)
            inhalt = json.dumps(dict(felder, **({"weitere": weitere} if weitere else {})), ensure_ascii=False, sort_keys=True)
            sha = hashlib.sha256(inhalt.encode("utf8")).hexdigest()
            letzte = con.execute("SELECT fassung, sha256, entfernt_seit FROM ereignis WHERE kennung=? ORDER BY fassung DESC LIMIT 1", (kennung,)).fetchone()
            if letzte is not None and letzte["sha256"] == sha and letzte["entfernt_seit"] is None:
                continue
            fassung = (letzte["fassung"] + 1) if letzte is not None else 1
            con.execute(
                "INSERT INTO ereignis (kennung, fassung, %s, inhalt, sha256, bekannt_seit) VALUES (?,?,%s,?,?,?)"
                % (", ".join(EREIGNIS_FELDER), ",".join("?" * len(EREIGNIS_FELDER))),
                (kennung, fassung) + tuple(felder[f] for f in EREIGNIS_FELDER) + (inhalt, sha, jetzt))
            if letzte is None:
                neu += 1
                dbm.melde(con, "ereignisse", "ok", "Neuer Termin im Kalender: %s (%s), Quelle %s" % (felder["titel"], felder["beginn"], felder["quelle"]), jetzt)
            else:
                geaendert += 1
                dbm.melde(con, "ereignisse", "hinweis", "Termin geaendert: %s, jetzt Fassung %d. Die fruehere Fassung bleibt erhalten." % (kennung, fassung), jetzt)
        for z in con.execute("SELECT kennung, MAX(fassung) f FROM ereignis GROUP BY kennung").fetchall():
            if z["kennung"] not in da:
                cur = con.execute("UPDATE ereignis SET entfernt_seit=? WHERE kennung=? AND fassung=? AND entfernt_seit IS NULL", (jetzt, z["kennung"], z["f"]))
                if cur.rowcount:
                    entfernt += 1
                    dbm.melde(con, "ereignisse", "hinweis", "Termin aus der Datei entfernt: %s. Der Eintrag bleibt in der Datenbank erhalten." % z["kennung"], jetzt)
    return dict(ergebnis="ok", hinweis="%d Termine, %d neu, %d geaendert, %d entfernt" % (len(eintraege), neu, geaendert, entfernt))


# ---------------------------------------------------------------------------
# beobachtung.toml
# ---------------------------------------------------------------------------

def lies_beobachtung(text):
    """Gibt (versuche, zeilen) zurueck; zeilen ist eine Liste (versuch, gruppe, item, name)."""
    daten = _toml(text)
    versuche = daten.get("versuch", [])
    if not isinstance(versuche, list):
        raise Fehlerhaft("[[versuch]] muss eine Liste sein")
    zeilen, gesehen, kopf = [], set(), []
    for v in versuche:
        kennung = v.get("kennung") if isinstance(v, dict) else None
        if not isinstance(kennung, str) or not RE_KENNUNG.match(kennung):
            raise Fehlerhaft("Ein Versuch hat keine gueltige kennung")
        eintrag = {k: w for k, w in v.items() if k != "gruppe"}
        eintrag["gruppen"] = []
        kopf.append(eintrag)
        for g in v.get("gruppe", []):
            gk = g.get("kennung") if isinstance(g, dict) else None
            if not isinstance(gk, str) or not RE_KENNUNG.match(gk):
                raise Fehlerhaft("Versuch %s: eine Gruppe hat keine gueltige kennung" % kennung)
            eintrag["gruppen"].append(dict(kennung=gk, name=_als_text(g.get("name")), regel=_als_text(g.get("regel"))))
            for paar in g.get("items", []):
                if isinstance(paar, str):
                    paar = [paar, ""]
                if not isinstance(paar, list) or not paar or not isinstance(paar[0], str) or not RE_ITEM.match(paar[0]):
                    raise Fehlerhaft("Versuch %s, Gruppe %s: %r ist kein Item-Schluessel der Form i:12345" % (kennung, gk, paar))
                schluessel = (kennung, gk, paar[0])
                if schluessel in gesehen:
                    raise Fehlerhaft("Versuch %s, Gruppe %s: %s steht doppelt" % schluessel)
                gesehen.add(schluessel)
                zeilen.append(schluessel + (str(paar[1]) if len(paar) > 1 else "",))
    return kopf, zeilen


def verarbeite_beobachtung(con, konfig, gelesen, jetzt=None):
    jetzt = jetzt or dbm.jetzt()
    datei = "beobachtung.toml"
    alt = _schon_gesehen(con, datei, gelesen)
    if alt is not None:
        return dict(ergebnis="bekannt", hinweis=alt)
    try:
        text = _text(gelesen.daten)
        kopf, zeilen = lies_beobachtung(text)
    except Fehlerhaft as e:
        with con:
            _merke_fassung(con, datei, gelesen, gelesen.daten.decode("utf-8", "replace"), "fehler: %s" % e, jetzt)
            dbm.melde(con, "beobachtung", "warnung", "beobachtung.toml nicht uebernommen: %s. Die Liste bleibt, wie sie war." % e, jetzt)
        return dict(ergebnis="fehler", hinweis=str(e))
    neu = entfernt = 0
    with con:
        erste = con.execute("SELECT COUNT(*) FROM konfig_version WHERE datei=? AND ergebnis='ok'", (datei,)).fetchone()[0] == 0
        _merke_fassung(con, datei, gelesen, text, "ok", jetzt)
        dbm.meta_setze(con, "beobachtung_versuche", json.dumps(kopf, ensure_ascii=False, default=str))
        vorhanden = {(z["versuch"], z["gruppe"], z["item"]): (z["name"], z["entfernt_seit"]) for z in con.execute("SELECT * FROM beobachtung")}
        da = set()
        for versuch, gruppe, item, name in zeilen:
            k = (versuch, gruppe, item)
            da.add(k)
            if k not in vorhanden:
                con.execute("INSERT INTO beobachtung (versuch, gruppe, item, name, bekannt_seit) VALUES (?,?,?,?,?)", k + (name, jetzt))
                neu += 1
            elif vorhanden[k][1] is not None or vorhanden[k][0] != name:
                con.execute("UPDATE beobachtung SET name=?, entfernt_seit=NULL WHERE versuch=? AND gruppe=? AND item=?", (name,) + k)
                neu += vorhanden[k][1] is not None
        for k, (name, weg) in vorhanden.items():
            if k not in da and weg is None:
                con.execute("UPDATE beobachtung SET entfernt_seit=? WHERE versuch=? AND gruppe=? AND item=?", (jetzt,) + k)
                entfernt += 1
        if not erste and (neu or entfernt):
            dbm.melde(con, "beobachtung", "hinweis", "Beobachtungsliste geaendert: %d Items dazu, %d entfernt. Jede Fassung der Datei bleibt erhalten." % (neu, entfernt), jetzt)
        elif erste:
            dbm.melde(con, "beobachtung", "ok", "Beobachtungsliste festgehalten: %d Items in %d Gruppen" % (len(zeilen), len({z[:2] for z in zeilen})), jetzt)
    return dict(ergebnis="ok", hinweis="%d Items, %d neu, %d entfernt" % (len(zeilen), neu, entfernt))


def quellen(konfig):
    return [
        wache.Quelle("einstellungen", konfig.pfad, verarbeite_einstellungen),
        wache.Quelle("ereignisse", konfig.ereignisse, verarbeite_ereignisse),
        wache.Quelle("beobachtung", konfig.beobachtung, verarbeite_beobachtung),
    ]
