"""Charakter-Identitaet und Berufe (Profile-Listen-Plan P0): Tabellen charakter und charakter_beruf.

  Identitaet  schluessel = "Name-Realm" (wie Syndicator: "Tom Eiche-PvP"). Klasse, Rasse, Fraktion, Gilde aus Syndicator
              (details); FojjiCore fuellt nur die Klasse, solange keine bekannt ist. Level hat heute keine Quelle.
  Von Hand    die Spalten hand_* (klasse, rasse, fraktion, level; bei Berufen hand_rang, hand_max) schreibt kein Import. Was von
              Hand steht, geht beim Lesen vor (sicht()).
Die Importe aendern eine Zeile nur, wenn sich ein Wert wirklich aendert (geaendert = Zeit dieser Aenderung).
"""

import sqlite3

FELDER = ("klasse", "rasse", "fraktion", "level", "gilde")


def schluessel(name, realm):
    return "%s-%s" % (name, realm) if realm else name


def merke(con, name, realm, jetzt, quelle, nur_leere=False, **werte):
    """Legt einen Charakter an oder aktualisiert seine Importfelder (nie hand_*). nur_leere: nur Felder fuellen, die noch leer
    sind (FojjiCore neben Syndicator). Ohne Tabelle (alte Datenbank) geschieht nichts. Gibt den Schluessel zurueck."""
    s = schluessel(name, realm)
    werte = {f: w for f, w in werte.items() if f in FELDER and w not in (None, "")}
    try:
        alt = con.execute("SELECT * FROM charakter WHERE schluessel=?", (s,)).fetchone()
    except sqlite3.OperationalError:
        return s
    if alt is None:
        spalten = ["schluessel", "name", "realm", "quelle", "bekannt_seit", "geaendert"] + list(werte)
        con.execute("INSERT INTO charakter (%s) VALUES (%s)" % (", ".join(spalten), ",".join("?" * len(spalten))),
                    [s, name, realm, quelle, jetzt, jetzt] + list(werte.values()))
        return s
    neu = {f: w for f, w in werte.items() if alt[f] != w and not (nur_leere and alt[f] not in (None, ""))}
    if neu:
        con.execute("UPDATE charakter SET %s, quelle=?, geaendert=? WHERE schluessel=?" % ", ".join("%s=?" % f for f in neu),
                    list(neu.values()) + [quelle, jetzt, s])
    return s


def merke_beruf(con, charakter, beruf, rang, max_, quelle, jetzt):
    """Setzt Rang und Hoechstrang eines Berufs aus einem Import (nie hand_rang, hand_max)."""
    try:
        alt = con.execute("SELECT rang, max FROM charakter_beruf WHERE charakter=? AND beruf=?", (charakter, beruf)).fetchone()
    except sqlite3.OperationalError:
        return
    if alt is None:
        con.execute("INSERT INTO charakter_beruf (charakter, beruf, rang, max, quelle, zeit) VALUES (?,?,?,?,?,?)", (charakter, beruf, rang, max_, quelle, jetzt))
    elif (alt["rang"], alt["max"]) != (rang, max_):
        con.execute("UPDATE charakter_beruf SET rang=?, max=?, quelle=?, zeit=? WHERE charakter=? AND beruf=?", (rang, max_, quelle, jetzt, charakter, beruf))


HAND = ("klasse", "rasse", "fraktion", "level")


def setze_hand(con, schluessel_, jetzt, berufe=None, **werte):
    """Korrektur von Hand (Fenster, Bereich Listen): werte klasse, rasse, fraktion, level fuer die Spalten hand_* (None = keine
    Korrektur, es gilt der Import). berufe: {beruf: (rang oder None, max oder None)} fuer hand_rang/hand_max; einen Beruf, den kein
    Import kennt, legt sie an. Gibt True zurueck, wenn sich etwas geaendert hat. Kein Import ueberschreibt diese Werte."""
    alt = con.execute("SELECT * FROM charakter WHERE schluessel=?", (schluessel_,)).fetchone()
    if alt is None:
        raise ValueError("Diesen Charakter gibt es nicht")
    neu = {"hand_" + f: w for f, w in werte.items() if f in HAND and alt["hand_" + f] != w}
    geaendert = False
    with con:
        if neu:
            con.execute("UPDATE charakter SET %s, hand_zeit=? WHERE schluessel=?" % ", ".join("%s=?" % f for f in neu), list(neu.values()) + [jetzt, schluessel_])
            geaendert = True
        for beruf, (rang, max_) in (berufe or {}).items():
            b = con.execute("SELECT hand_rang, hand_max FROM charakter_beruf WHERE charakter=? AND beruf=?", (schluessel_, beruf)).fetchone()
            if b is None:
                con.execute("INSERT INTO charakter_beruf (charakter, beruf, quelle, zeit, hand_rang, hand_max) VALUES (?,?,?,?,?,?)",
                            (schluessel_, beruf, "hand", jetzt, rang, max_))
                geaendert = True
            elif (b["hand_rang"], b["hand_max"]) != (rang, max_):
                con.execute("UPDATE charakter_beruf SET hand_rang=?, hand_max=? WHERE charakter=? AND beruf=?", (rang, max_, schluessel_, beruf))
                geaendert = True
    return geaendert


def sicht(con):
    """Alle Charaktere mit den geltenden Werten (von Hand vor Import): [dict(schluessel, name, realm, klasse, ..., berufe{beruf: (rang, max)})]."""
    try:
        zz = [dict(z) for z in con.execute("SELECT * FROM charakter ORDER BY schluessel")]
        berufe = con.execute("SELECT * FROM charakter_beruf ORDER BY charakter, beruf").fetchall()
    except sqlite3.OperationalError:
        return []
    je = {}
    for b in berufe:
        je.setdefault(b["charakter"], {})[b["beruf"]] = (b["hand_rang"] if b["hand_rang"] is not None else b["rang"],
                                                         b["hand_max"] if b["hand_max"] is not None else b["max"])
    for z in zz:
        for f in ("klasse", "rasse", "fraktion", "level"):
            if z.get("hand_" + f) is not None:
                z[f] = z["hand_" + f]
        z["berufe"] = je.get(z["schluessel"], {})
    return zz


def finde(con, name):
    """Schluessel zu einem Namen ohne Realm ("Tom Eiche"), wenn er eindeutig ist, sonst None."""
    try:
        zz = con.execute("SELECT schluessel FROM charakter WHERE name=? OR schluessel=?", (name, name)).fetchall()
    except sqlite3.OperationalError:
        return None
    return zz[0][0] if len(zz) == 1 else None
