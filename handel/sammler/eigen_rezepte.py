"""Gelernte Rezepte und Berufsraenge aus dem eigenen Addon (Berufe.lua, RobsHandelDB.berufe). Schritt VT7b, statt FojjiCore.

Schreibt dieselben Tabellen wie fojji.verarbeite: rezept, rezept_zutat, rezept_kann, charakter_beruf. Dazu drei eigene:
  eigen_beruf   je Charakter und Beruf, was das Addon gesehen hat (Rang, wann das Fenster gelesen wurde, ob vollstaendig).
                Daraus sieht die Seite "Was das Programm schon weiss", welche Berufsfenster schon geoeffnet wurden.
  eigen_rezept  je Rezeptbesitzer und Rezept, was das Addon gelesen hat (Zutaten als JSON); Grundlage fuer abgleich().
  eigen_spezialisierung  je Charakter die Zauber der Spezialisierungen, die er kennt (Welle 7; Berufe.lua prueft sie beim Einloggen
                mit IsPlayerSpell). Eine leere Liste heisst: geprueft, er hat keine. Fehlt das Feld in der Ablage (aelteres Addon),
                bleibt die Zeile, wie sie war. Die Namen dazu stehen in spiel_spezialisierung (sammler\\spieldaten.py).

Regeln
  Beruf         englisch wie in FojjiCore (charakter_beruf.beruf, rezept.beruf), ueber die sprachunabhaengige Kennung der
                Fertigkeit (LINIE). Ohne Kennung gilt der Name, den der Client nennt.
  Besitzer      rezept_kann.charakter wie FojjiCore ihn schreibt: "Vorname-Realm-GUIDende" (z. B. "Tom--00B1C2D3"). Gleiche
                Zauber-ID und gleicher Besitzer = dieselbe Zeile, also nichts doppelt. Ohne GUID gilt der Charakterschluessel.
  Ohne Zauber   Ein Rezept ohne lesbare Zauber-ID wird ueber rezept_alle (Produkt und Zutaten, gleicher Beruf) aufgeloest; sonst
                bekommt es einen Ersatzschluessel ab ERSATZ_AB (echte Zauber-IDs liegen weit darunter), gebildet aus Beruf,
                Produkt und Zutaten, also unabhaengig von Sprache und Reihenfolge.
  FojjiCore     Ist FojjiCore aktiv (eine FojjiCore.lua in den letzten FOJJI_AKTIV_TAGE Tagen gesehen), aendert die eigene
                Erfassung bestehende Rezepte nicht, sondern ergaenzt nur fehlende. Ohne FojjiCore ersetzt eine neuere Lesung
                eine aeltere. Raenge: der neuere Stand gilt.
  Loeschen      nie. Ein unvollstaendig gelesenes Fenster ergaenzt nur; auch ein vollstaendiges nimmt nichts weg (verlernte
                Rezepte gibt es praktisch nicht, und eine Fehlerkennung wuerde sonst Wissen kosten).
"""

import json
import sqlite3
import zlib

from . import charaktere

QUELLE = "eigen"
ERSATZ_AB = 1_000_000_000
FOJJI_AKTIV_TAGE = 14

# Kennung der Fertigkeit -> Beruf wie in FojjiCore (englischer Client) und rezept_alle (Kleinschreibung mit Bindestrich)
LINIE = {164: "Blacksmithing", 165: "Leatherworking", 171: "Alchemy", 182: "Herbalism", 185: "Cooking", 186: "Mining",
         197: "Tailoring", 202: "Engineering", 333: "Enchanting", 356: "Fishing", 393: "Skinning", 129: "First Aid", 40: "Poisons"}

DDL = """
CREATE TABLE IF NOT EXISTS eigen_beruf (
  charakter TEXT NOT NULL,            -- charakter.schluessel (wie charakter_beruf)
  beruf TEXT NOT NULL,                -- englisch wie charakter_beruf
  besitzer TEXT NOT NULL,             -- Schluessel in rezept_kann (wie FojjiCore: "Vorname-Realm-GUIDende")
  linie INTEGER,                      -- Kennung der Fertigkeit im Spiel (164 = Schmiedekunst ...)
  rang INTEGER,
  max INTEGER,
  rang_zeit INTEGER,                  -- wann der Rang im Spiel gelesen wurde
  rezepte INTEGER,                    -- so viele Rezepte stehen in der Ablage des Addons
  voll INTEGER NOT NULL DEFAULT 0,    -- 1: die letzte Lesung des Fensters war sicher vollstaendig
  fenster_zeit INTEGER,               -- wann das Berufsfenster zuletzt gelesen wurde (Spielzeit)
  voll_zeit INTEGER,                  -- wann zuletzt vollstaendig
  uebernommen INTEGER NOT NULL,       -- wann sich diese Zeile zuletzt geaendert hat
  PRIMARY KEY (charakter, beruf)
);
CREATE TABLE IF NOT EXISTS eigen_rezept (
  besitzer TEXT NOT NULL,             -- wie rezept_kann.charakter
  zauber INTEGER NOT NULL,            -- wie rezept.zauber, ab 1000000000 ein Ersatzschluessel
  beruf TEXT NOT NULL,
  zutaten TEXT NOT NULL,              -- JSON {item: menge}, wie das Addon sie las
  offen INTEGER NOT NULL DEFAULT 0,   -- 1: nicht alle Zutaten waren lesbar
  ersatz INTEGER NOT NULL DEFAULT 0,  -- 1: Zauber-ID nicht lesbar, Schluessel ersetzt
  kann_neu INTEGER NOT NULL DEFAULT 0,  -- 1: die Zeile in rezept_kann hat diese Erfassung angelegt (vorher kannte sie keiner)
  zeit INTEGER NOT NULL,
  PRIMARY KEY (besitzer, zauber)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS eigen_spezialisierung (
  charakter TEXT PRIMARY KEY,         -- charakter.schluessel
  zauber TEXT NOT NULL,               -- JSON-Liste der Zauber der Spezialisierungen, die er kennt ([] = geprueft, keine)
  zeit INTEGER,                       -- wann das Addon es im Spiel geprueft hat
  uebernommen INTEGER NOT NULL        -- wann sich diese Zeile zuletzt geaendert hat
);
"""


def richte_ein(con):
    """Legt die eigenen Tabellen an (einzeln, damit eine offene Transaktion offen bleibt)."""
    for s in DDL.split(";"):
        if s.strip():
            con.execute(s)


def _liste(wert):
    """Eine Lua-Liste (dict mit Schluesseln 1..n) als Python-Liste."""
    if isinstance(wert, list):
        return wert
    if isinstance(wert, dict) and all(isinstance(k, int) for k in wert):
        return [wert[k] for k in sorted(wert)]
    return []


def _int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and v == int(v):
        return int(v)
    return None


def beruf_name(name, linie):
    """Englischer Berufsname ueber die Kennung; ohne Kennung der Name des Clients."""
    return LINIE.get(_int(linie)) or (str(name) if name else None)


def _slug(beruf):
    return beruf.lower().replace(" ", "-")


def _zutaten(roh):
    aus = {}
    for z in _liste(roh):
        if isinstance(z, dict):
            z = [z.get(1), z.get(2)]
        if isinstance(z, (list, tuple)) and len(z) >= 2 and _int(z[0]) and _int(z[1]) and _int(z[0]) > 0 and _int(z[1]) > 0:
            k = "i:%d" % _int(z[0])
            aus[k] = aus.get(k, 0) + _int(z[1])
    return aus


def ersatz_zauber(beruf, produkt, zutaten, name):
    """Stabiler Ersatzschluessel fuer ein Rezept ohne Zauber-ID: haengt an Beruf, Produkt und Zutaten (nur ohne Produkt am Namen)."""
    text = "%s|%s|%s" % (_slug(beruf), produkt or ("n:" + str(name or "")), ",".join("%s=%d" % kv for kv in sorted(zutaten.items())))
    return ERSATZ_AB + zlib.crc32(text.encode("utf8")) % 900_000_000


def _aufloesen(con, beruf, produkt, zutaten):
    """Zauber-ID ueber rezept_alle (alle Rezepte des Spiels) oder schon bekannte Rezepte: gleiches Produkt, gleiche Zutaten, gleicher
    Beruf. Nur ein eindeutiger Treffer zaehlt."""
    if not produkt or not zutaten:
        return None
    for tabelle, zt in (("rezept_alle", "rezept_alle_zutat"), ("rezept", "rezept_zutat")):
        try:
            kandidaten = [z[0] for z in con.execute("SELECT zauber, beruf FROM %s WHERE produkt=? AND zauber < ?" % tabelle, (produkt, ERSATZ_AB))
                          if _slug(z[1] or "") == _slug(beruf)]
        except sqlite3.OperationalError:
            continue
        treffer = [k for k in kandidaten if dict(con.execute("SELECT item, menge FROM %s WHERE zauber=?" % zt, (k,)).fetchall()) == zutaten]
        if len(treffer) == 1:
            return treffer[0]
    return None


def spez_liste(wer):
    """Die Zauber der Spezialisierungen aus berufeWer[<Name>].spez (sortiert, ohne Doppelte) oder None, wenn das Addon das Feld
    (noch) nicht schreibt."""
    if not isinstance(wer, dict) or "spez" not in wer:
        return None
    roh = wer.get("spez")
    if not isinstance(roh, (dict, list)):
        return None
    return sorted({_int(z) for z in _liste(roh) if _int(z) and _int(z) > 0})


def lies_ablage(db):
    """Aus RobsHandelDB: [dict(name, wer{...}, spez [Zauber] oder None, spez_zeit, berufe[dict(beruf, linie, rang, max, zeit, rzeit,
    voll, vzeit, rezepte[...])])]."""
    berufe = db.get("berufe") if isinstance(db, dict) else None
    if not isinstance(berufe, dict):
        return []
    wer_alle = db.get("berufeWer") if isinstance(db.get("berufeWer"), dict) else {}
    aus = []
    for name, je in sorted(berufe.items(), key=lambda x: str(x[0])):
        if not isinstance(je, dict) or not str(name).strip():
            continue
        wer = wer_alle.get(name) if isinstance(wer_alle.get(name), dict) else {}
        liste = []
        for bname, e in sorted(je.items(), key=lambda x: str(x[0])):
            if not isinstance(e, dict):
                continue
            beruf = beruf_name(bname, e.get("linie"))
            if not beruf:
                continue
            rezepte = []
            for r in _liste(e.get("rezepte")):
                if not isinstance(r, dict):
                    continue
                item = _int(r.get("item"))
                lo, hi = _int(r.get("min")), _int(r.get("max"))
                lo = lo if lo and lo > 0 else 1
                hi = hi if hi and hi >= lo else lo
                rezepte.append(dict(zauber=_int(r.get("zauber")) if (_int(r.get("zauber")) or 0) > 0 else None,
                                    name=r.get("name") if isinstance(r.get("name"), str) else None,
                                    produkt="i:%d" % item if item and item > 0 else None, ausbeute=max(1, (lo + hi) // 2),
                                    zutaten=_zutaten(r.get("zutaten")), offen=bool(r.get("offen")), farbe=r.get("farbe")))
            liste.append(dict(beruf=beruf, linie=_int(e.get("linie")), rang=_int(e.get("rang")), max=_int(e.get("max")), zeit=_int(e.get("zeit")),
                              rzeit=_int(e.get("rzeit")), voll=1 if e.get("voll") == 1 else 0, vzeit=_int(e.get("vzeit")), rezepte=rezepte))
        aus.append(dict(name=str(name).strip(), wer=wer, spez=spez_liste(wer), spez_zeit=_int(wer.get("spezZeit")), berufe=_vereine(liste)))
    return aus


def _vereine(liste):
    """Zwei Eintraege, die auf denselben englischen Beruf fuehren (z. B. nach einem Wechsel der Spielsprache), werden einer:
    Rang und Fensterstand vom neueren, Rezepte aus beiden."""
    je = {}
    for b in liste:
        alt = je.get(b["beruf"])
        if alt is None:
            je[b["beruf"]] = b
            continue
        neu, rest = (b, alt) if (b["rzeit"] or 0, b["zeit"] or 0) >= (alt["rzeit"] or 0, alt["zeit"] or 0) else (alt, b)
        gesehen = {(r["zauber"], r["produkt"], r["name"]) for r in neu["rezepte"]}
        neu["rezepte"] = neu["rezepte"] + [r for r in rest["rezepte"] if (r["zauber"], r["produkt"], r["name"]) not in gesehen]
        neu["linie"] = neu["linie"] or rest["linie"]
        je[b["beruf"]] = neu
    return list(je.values())


def _charakter(con, name, wer, jetzt):
    """charakter.schluessel: mit Realm "Name-Realm"; ohne Realm (Forever liefert oft keinen) der eindeutige Charakter dieses Namens."""
    realm = wer.get("realm") if isinstance(wer.get("realm"), str) and wer.get("realm").strip() else None
    if realm:
        s = charaktere.schluessel(name, realm)
        da = con.execute("SELECT 1 FROM charakter WHERE schluessel=?", (s,)).fetchone()
        return s if da else charaktere.merke(con, name, realm, jetzt, QUELLE)
    return charaktere.finde(con, name) or charaktere.merke(con, name, None, jetzt, QUELLE)


def besitzer(wer, schluessel):
    """Rezeptbesitzer wie FojjiCore: UnitName (nur Vorname) - GetRealmName (roh, oft leer) - Ende der GUID."""
    if isinstance(wer.get("vorname"), str) and wer["vorname"] and isinstance(wer.get("guid"), str) and wer["guid"]:
        return "%s-%s-%s" % (wer["vorname"], wer.get("realmRoh") if isinstance(wer.get("realmRoh"), str) else "", wer["guid"])
    return schluessel


def _fojji_aktiv(con, jetzt):
    try:
        z = con.execute("SELECT MAX(zuletzt_gesehen) FROM datei_version WHERE quelle='fojji' AND ergebnis='ok'").fetchone()
    except sqlite3.OperationalError:
        return False
    return bool(z and z[0] and z[0] >= jetzt - FOJJI_AKTIV_TAGE * 86400)


def _rezept(con, r, beruf, fenster_zeit, fojji_aktiv, jetzt):
    """Schreibt Kopf und Zutaten eines Rezepts nach den Regeln im Modulkopf. Gibt 1 zurueck, wenn es neu ist."""
    alt = con.execute("SELECT beruf, name, produkt, ausbeute, bekannt_seit, geaendert FROM rezept WHERE zauber=?", (r["zauber"],)).fetchone()
    kopf = (beruf, r["name"], r["produkt"], r["ausbeute"])
    if alt is None:
        con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (?,?,?,?,?,?)", (r["zauber"],) + kopf + (jetzt,))
        if not r["offen"]:
            con.executemany("INSERT INTO rezept_zutat (zauber, item, menge) VALUES (?,?,?)", [(r["zauber"], i, m) for i, m in r["zutaten"].items()])
        return 1
    if fojji_aktiv or r["offen"] or not fenster_zeit or fenster_zeit <= (alt["geaendert"] or alt["bekannt_seit"] or 0):
        return 0
    alt_zutaten = dict(con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=?", (r["zauber"],)).fetchall())
    if tuple(alt)[:4] != kopf or alt_zutaten != r["zutaten"]:
        con.execute("UPDATE rezept SET beruf=?, name=?, produkt=?, ausbeute=?, geaendert=? WHERE zauber=?", kopf + (jetzt, r["zauber"]))
        if alt_zutaten != r["zutaten"]:
            con.execute("DELETE FROM rezept_zutat WHERE zauber=?", (r["zauber"],))
            con.executemany("INSERT INTO rezept_zutat (zauber, item, menge) VALUES (?,?,?)", [(r["zauber"], i, m) for i, m in r["zutaten"].items()])
    return 0


def _rang(con, charakter, beruf, rang, hoechst, rang_zeit, jetzt):
    """charakter_beruf: neu anlegen, oder ueberschreiben, wenn die Zeile von hier stammt oder der eigene Stand neuer ist."""
    if rang is None and hoechst is None:
        return
    try:
        alt = con.execute("SELECT quelle, zeit FROM charakter_beruf WHERE charakter=? AND beruf=?", (charakter, beruf)).fetchone()
    except sqlite3.OperationalError:
        return
    if alt is None or alt["quelle"] == QUELLE or (rang_zeit or 0) > (alt["zeit"] or 0):
        charaktere.merke_beruf(con, charakter, beruf, rang, hoechst, QUELLE, jetzt)


def _spez(con, charakter, spez, zeit, jetzt):
    """eigen_spezialisierung: neu oder geaendert; ohne Feld (spez None) bleibt alles, wie es war."""
    if spez is None:
        return
    text = json.dumps(spez)
    alt = con.execute("SELECT zauber, zeit FROM eigen_spezialisierung WHERE charakter=?", (charakter,)).fetchone()
    if alt is None:
        con.execute("INSERT INTO eigen_spezialisierung (charakter, zauber, zeit, uebernommen) VALUES (?,?,?,?)", (charakter, text, zeit, jetzt))
    elif (alt[0], alt[1]) != (text, zeit) and (zeit or 0) >= (alt[1] or 0):
        con.execute("UPDATE eigen_spezialisierung SET zauber=?, zeit=?, uebernommen=? WHERE charakter=?", (text, zeit, jetzt, charakter))


def spezialisierungen(con, charakter):
    """Die Zauber der Spezialisierungen des Charakters laut Addon: set, oder None, wenn das Addon es nicht gelesen hat."""
    try:
        z = con.execute("SELECT zauber FROM eigen_spezialisierung WHERE charakter=?", (charakter,)).fetchone()
    except sqlite3.OperationalError:
        return None
    return {int(x) for x in json.loads(z[0])} if z else None


def uebernimm(con, konfig, db, dv_id, mtime, jetzt):
    """Uebernimmt RobsHandelDB.berufe. Laeuft in der offenen Transaktion des Aufrufers. Gibt einen kurzen Hinweis oder None zurueck."""
    ablage = lies_ablage(db)
    if not ablage:
        return None
    richte_ein(con)
    fojji_aktiv = _fojji_aktiv(con, jetzt)
    n_rez = n_neu = n_kann = n_berufe = 0
    for c in ablage:
        schluessel = _charakter(con, c["name"], c["wer"], jetzt)
        wer_key = besitzer(c["wer"], schluessel)
        _spez(con, schluessel, c["spez"], c["spez_zeit"], jetzt)
        for b in c["berufe"]:
            beruf = b["beruf"]
            _rang(con, schluessel, beruf, b["rang"], b["max"], b["zeit"], jetzt)
            for r in b["rezepte"]:
                ersatz = 0
                if r["zauber"] is None:
                    r["zauber"] = _aufloesen(con, beruf, r["produkt"], r["zutaten"])
                    if r["zauber"] is None:
                        r["zauber"], ersatz = ersatz_zauber(beruf, r["produkt"], r["zutaten"], r["name"]), 1
                n_rez += 1
                n_neu += _rezept(con, r, beruf, b["rzeit"], fojji_aktiv, jetzt)
                kann_neu = con.execute("INSERT OR IGNORE INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (?,?,?)", (r["zauber"], wer_key, jetzt)).rowcount
                n_kann += kann_neu
                zt = json.dumps(r["zutaten"], sort_keys=True)
                alt = con.execute("SELECT beruf, zutaten, offen, ersatz FROM eigen_rezept WHERE besitzer=? AND zauber=?", (wer_key, r["zauber"])).fetchone()
                if alt is None:
                    con.execute("INSERT INTO eigen_rezept (besitzer, zauber, beruf, zutaten, offen, ersatz, kann_neu, zeit) VALUES (?,?,?,?,?,?,?,?)",
                                (wer_key, r["zauber"], beruf, zt, int(r["offen"]), ersatz, 1 if kann_neu else 0, jetzt))
                elif tuple(alt) != (beruf, zt, int(r["offen"]), ersatz):
                    con.execute("UPDATE eigen_rezept SET beruf=?, zutaten=?, offen=?, ersatz=?, zeit=? WHERE besitzer=? AND zauber=?",
                                (beruf, zt, int(r["offen"]), ersatz, jetzt, wer_key, r["zauber"]))
            stand = (wer_key, b["linie"], b["rang"], b["max"], b["zeit"], len(b["rezepte"]), b["voll"], b["rzeit"], b["vzeit"])
            alt = con.execute("SELECT besitzer, linie, rang, max, rang_zeit, rezepte, voll, fenster_zeit, voll_zeit FROM eigen_beruf WHERE charakter=? AND beruf=?",
                              (schluessel, beruf)).fetchone()
            if alt is None:
                con.execute("INSERT INTO eigen_beruf (charakter, beruf, besitzer, linie, rang, max, rang_zeit, rezepte, voll, fenster_zeit, voll_zeit, uebernommen) "
                            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (schluessel, beruf) + stand + (jetzt,))
            elif tuple(alt) != stand:
                con.execute("UPDATE eigen_beruf SET besitzer=?, linie=?, rang=?, max=?, rang_zeit=?, rezepte=?, voll=?, fenster_zeit=?, voll_zeit=?, uebernommen=? "
                            "WHERE charakter=? AND beruf=?", stand + (jetzt, schluessel, beruf))
            n_berufe += 1
    return "Berufe: %d Berufe, %d Rezepte (%d neue Rezepte, %d neu gekonnt)" % (n_berufe, n_rez, n_neu, n_kann)


def abgleich(con):
    """Eigene Erfassung gegen FojjiCore, je Besitzer und Beruf: gleich / nur eigen / nur fojji / Zutaten anders.

    "nur fojji": in rezept_kann fuer diesen Besitzer und Beruf, aber nicht im eigenen Addon (Fenster nie oder unvollstaendig gelesen).
    "nur eigen": die eigene Erfassung hat die Zeile in rezept_kann angelegt, FojjiCore kannte sie da nicht. Grenze: liest FojjiCore
    dasselbe Rezept erst spaeter, bleibt es hier als "nur eigen" stehen (rezept_kann merkt keine Quelle).
    "zutaten_anders": die eigenen Zutaten weichen von rezept_zutat ab (dort steht, solange FojjiCore aktiv ist, dessen Stand).
    Gibt dict(zeilen=[...], summe={...}) zurueck."""
    try:
        eigen = con.execute("SELECT e.*, r.name FROM eigen_rezept e LEFT JOIN rezept r ON r.zauber=e.zauber").fetchall()
        staende = {(z["besitzer"], z["beruf"]): z for z in con.execute("SELECT * FROM eigen_beruf")}
    except sqlite3.OperationalError:
        return dict(zeilen=[], summe={})
    gruppen = {}
    for z in eigen:
        gruppen.setdefault((z["besitzer"], z["beruf"]), []).append(z)
    besitzer_eigen = {k[0] for k in gruppen} | {k[0] for k in staende}
    fremd = {}
    for z in con.execute("SELECT k.charakter, k.zauber, r.beruf, r.name FROM rezept_kann k LEFT JOIN rezept r ON r.zauber=k.zauber"):
        fremd.setdefault((z["charakter"], z["beruf"] or "?"), {})[z["zauber"]] = z["name"]
    zeilen = []
    for schl in sorted(set(gruppen) | set(fremd) | set(staende), key=lambda k: (str(k[0]), str(k[1]))):
        e = {z["zauber"]: z for z in gruppen.get(schl, [])}
        kann = fremd.get(schl, {})
        gleich = sorted(k for k, z in e.items() if not z["kann_neu"])
        nur_eigen = sorted(k for k, z in e.items() if z["kann_neu"])
        nur_fojji = sorted(k for k in kann if k not in e)
        anders = []
        for k, z in sorted(e.items()):
            if z["offen"] or z["ersatz"]:
                continue
            eig = json.loads(z["zutaten"])
            gesp = dict(con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=?", (k,)).fetchall())
            if gesp and eig != gesp:
                anders.append(dict(zauber=k, name=z["name"], eigen=eig, gespeichert=gesp))
        st = staende.get(schl)
        zeilen.append(dict(besitzer=schl[0], beruf=schl[1], charakter=st["charakter"] if st else None, nur_fremder_besitzer=schl[0] not in besitzer_eigen,
                           gleich=len(gleich), nur_eigen=nur_eigen, nur_fojji=[dict(zauber=k, name=kann[k]) for k in nur_fojji], zutaten_anders=anders,
                           voll=st["voll"] if st else None, fenster_zeit=st["fenster_zeit"] if st else None, rang=st["rang"] if st else None))
    summe = dict(gleich=sum(z["gleich"] for z in zeilen), nur_eigen=sum(len(z["nur_eigen"]) for z in zeilen),
                 nur_fojji=sum(len(z["nur_fojji"]) for z in zeilen), zutaten_anders=sum(len(z["zutaten_anders"]) for z in zeilen))
    return dict(zeilen=zeilen, summe=summe)
