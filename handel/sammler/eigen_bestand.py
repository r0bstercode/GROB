"""Eigene Bestandserfassung aus dem Addon (VT7b): RobsHandelDB.bestand statt Syndicator.

Das Addon haelt je Charakter einen Zustand (addon\\RobsHandel\\Bestand.lua): Taschen, Bank, Post, eigene Auktionen, Gold und
Identitaet, jeder Teil mit seiner Zeit. Ein Teil, der nie gelesen wurde, fehlt. Hier wird daraus je Charakter eine ganze
Bestandsaufnahme mit quelle 'eigen' (dieselben Tabellen wie Syndicator: bestand_aufnahme, bestand, gold_stand, charakter).
Eine neue Aufnahme entsteht nur, wenn sich der Inhalt geaendert hat (tsm.speichere_aufnahme vergleicht den Inhalt).

Zusaetzlich steht in bestand_teil, welcher Teil eines Charakters wann zuletzt gelesen wurde. Nur so laesst sich "nie gesehen"
(keine Zeile) von "leer" (Zeile, aber keine Items) unterscheiden; bestand selbst kennt nur Items.

Charakterschluessel wie im Rest des Programms: "Name-Realm". Liefert der Client keinen Realm (Forever), wird der Name ueber die
Tabelle charakter aufgeloest (wie addon._besitzer), sonst gilt der Realm aus den Einstellungen ([markt] tsm_realm).
"""

import sqlite3

from . import charaktere
from .tsm import setze_gold_stand, speichere_aufnahme

QUELLE = "eigen"
FREMD = "syndicator"
TEILE = (("taschen", "tasche"), ("bank", "bank"), ("post", "post"), ("auktionen", "auktion"))
ORTE = tuple(o for _, o in TEILE)

DDL = """
CREATE TABLE IF NOT EXISTS bestand_teil (
  quelle TEXT NOT NULL,
  charakter TEXT NOT NULL,
  ort TEXT NOT NULL,                  -- tasche | bank | post | auktion
  zeit INTEGER NOT NULL,              -- wann der Teil im Spiel zuletzt gelesen wurde
  plaetze INTEGER NOT NULL,           -- belegte Plaetze in diesem Stand (0 = gesehen und leer)
  bekannt_seit INTEGER NOT NULL,
  PRIMARY KEY (quelle, charakter, ort)
) WITHOUT ROWID
"""


def richte_ein(con):
    con.execute(DDL)


def _liste(wert):
    """Lua-Liste (dict mit Schluesseln 1..n) oder Python-Liste als Liste; ein leeres dict ist eine leere Liste."""
    if isinstance(wert, list):
        return wert
    if isinstance(wert, dict) and all(isinstance(k, int) for k in wert):
        return [wert[k] for k in sorted(wert)]
    return []


def _zahl(text):
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def _platz(ort, text, ablauf=None):
    """Ein Platz aus dem Addon ("platz;item;menge;qualitaet;gebunden;ablauf;auktion;itemstring") als Bestandszeile, sonst None."""
    if not isinstance(text, str):
        return None
    f = text.split(";", 7) + [""] * 8
    item_id = _zahl(f[1])
    if item_id is None or item_id <= 0:
        return None
    menge = _zahl(f[2])
    zusatz = f[7] if f[7].startswith("item:") else None
    return dict(ort=ort, platz=f[0] or None, item_id=item_id, item="i:%d" % item_id, menge=menge if menge and menge > 0 else 1,
                gebunden=_zahl(f[4]) if f[4] in ("0", "1") else None, qualitaet=_zahl(f[3]), link=zusatz,
                ablauf=_zahl(f[5]) if f[5] else ablauf, auktion_id=_zahl(f[6]))


def lies_charakter(c):
    """Bestandszeilen eines Charakters und {ort: (zeit, plaetze)} der gelesenen Teile. Fehlende Teile fehlen auch hier."""
    zeilen, gesehen = [], {}
    for teil, ort in TEILE:
        t = c.get(teil)
        if not isinstance(t, dict) or not isinstance(t.get("zeit"), int):
            continue
        vorher = len(zeilen)
        if teil == "post":
            for brief in _liste(t.get("b")):
                if isinstance(brief, dict):
                    a = brief.get("a") if isinstance(brief.get("a"), int) else None
                    zeilen += [z for z in (_platz(ort, s, a) for s in _liste(brief.get("p"))) if z]
        else:
            zeilen += [z for z in (_platz(ort, s) for s in _liste(t.get("p"))) if z]
        if ort == "tasche" and len(zeilen) == vorher:
            # Taschen ganz ohne Inhalt gibt es nicht (Ruhestein); Addon 0.25.0 schrieb beim Abmelden leere Taschen. Gilt als nie gelesen.
            continue
        gesehen[ort] = (t["zeit"], len(zeilen) - vorher)
    return zeilen, gesehen


def _realm_aus_konfig(konfig):
    try:
        r = konfig["markt"]["tsm_realm"]
    except (KeyError, TypeError, AttributeError):
        return None
    return r if isinstance(r, str) and r else None


def schluessel_fuer(con, konfig, name, realm):
    """(schluessel, name, realm) fuer einen Charakter aus dem Addon. Mit Realm "Name-Realm"; ohne Realm der eindeutige bekannte
    Charakter dieses Namens, sonst der Realm aus den Einstellungen, sonst der Name allein."""
    realm = realm.strip() if isinstance(realm, str) and realm.strip() else None
    if realm:
        return charaktere.schluessel(name, realm), name, realm
    s = charaktere.finde(con, name)
    if s:
        try:
            z = con.execute("SELECT name, realm FROM charakter WHERE schluessel=?", (s,)).fetchone()
        except sqlite3.OperationalError:
            z = None
        if z is not None:
            return s, z["name"], z["realm"]
        return s, name, s[len(name) + 1:] if s.startswith(name + "-") else None
    realm = _realm_aus_konfig(konfig)
    return charaktere.schluessel(name, realm), name, realm


def _merke_identitaet(con, name, realm, c, jetzt):
    d = c.get("ident") if isinstance(c.get("ident"), dict) else {}

    def text(k):
        return d.get(k) if isinstance(d.get(k), str) and d.get(k) else None
    stufe = d.get("s") if isinstance(d.get("s"), int) and not isinstance(d.get("s"), bool) and d.get("s") > 0 else None
    gilde = text("g")
    gilden_realm = text("gr") or realm
    if gilde and gilden_realm:
        gilde = "%s-%s" % (gilde, gilden_realm)          # wie Syndicator: "Gildenname-Realm"
    charaktere.merke(con, name, realm, jetzt, QUELLE, klasse=text("k"), rasse=text("r"), fraktion=text("f"), gilde=gilde, level=stufe)


def _merke_teile(con, charakter, gesehen, jetzt):
    for ort, (zeit, plaetze) in gesehen.items():
        alt = con.execute("SELECT zeit, plaetze FROM bestand_teil WHERE quelle=? AND charakter=? AND ort=?", (QUELLE, charakter, ort)).fetchone()
        if alt is None:
            con.execute("INSERT INTO bestand_teil (quelle, charakter, ort, zeit, plaetze, bekannt_seit) VALUES (?,?,?,?,?,?)",
                        (QUELLE, charakter, ort, zeit, plaetze, jetzt))
        elif (alt["zeit"], alt["plaetze"]) != (zeit, plaetze):
            con.execute("UPDATE bestand_teil SET zeit=?, plaetze=?, bekannt_seit=? WHERE quelle=? AND charakter=? AND ort=?",
                        (zeit, plaetze, jetzt, QUELLE, charakter, ort))


ALLE_ORTE = ("tasche", "bank", "post", "auktion")


def _traegt(con, schluessel, gesehen):
    """Ob die eigene Aufnahme dieses Charakters schon gelten darf. Die Auswertung nimmt je Charakter die neuere Aufnahme aus
    'eigen' und 'syndicator' (bestandswahl). Hat das Addon einen Ort noch nie gelesen, wuerde eine eigene Aufnahme den Inhalt
    verdecken, den Syndicator dort kennt. Deshalb: Gibt es eine Syndicator-Aufnahme fuer den Charakter, entsteht die eigene erst,
    wenn Taschen, Bank, Post und Auktionen je einmal gelesen wurden. Ohne Syndicator gibt es nichts zu verdecken."""
    if all(ort in gesehen for ort in ALLE_ORTE):
        return True
    return con.execute("SELECT 1 FROM bestand_aufnahme WHERE quelle='syndicator' AND charakter=? LIMIT 1", (schluessel,)).fetchone() is None


def uebernimm(con, konfig, db, dv_id, mtime, jetzt):
    """Nimmt RobsHandelDB.bestand auf (innerhalb der Transaktion des Aufrufers). Gibt einen Hinweis oder None zurueck."""
    bestand = db.get("bestand") if isinstance(db, dict) else None
    if not isinstance(bestand, dict) or not bestand:
        return None
    richte_ein(con)
    zahl = neu = 0
    for name, c in sorted(bestand.items(), key=lambda kv: str(kv[0])):
        if not isinstance(name, str) or not name.strip() or not isinstance(c, dict):
            continue
        zahl += 1
        schluessel, n, realm = schluessel_fuer(con, konfig, name.strip(), c.get("realm"))
        zeilen, gesehen = lies_charakter(c)
        if gesehen and _traegt(con, schluessel, gesehen):
            # Eine Aufnahme ist immer der ganze Charakter; Teile, die das Addon nie gelesen hat, fehlen darin.
            if speichere_aufnahme(con, QUELLE, schluessel, zeilen, dv_id, mtime, jetzt) is not None:
                neu += 1
        if gesehen:
            _merke_teile(con, schluessel, gesehen, jetzt)          # auch ohne Aufnahme: die Seite Datenstand zeigt, was schon gelesen ist
        gold = c.get("gold")
        if isinstance(gold, dict) and isinstance(gold.get("k"), int) and gold["k"] > 0:      # 0 meldet der Client beim Abmelden (Addon 0.25.0)
            setze_gold_stand(con, QUELLE, schluessel, gold["zeit"] if isinstance(gold.get("zeit"), int) else mtime, gold["k"], jetzt)
        _merke_identitaet(con, n, realm, c, jetzt)
    if not zahl:
        return None
    return "Bestand: %d Charaktere, %d mit geändertem Bestand" % (zahl, neu)


# ---------------------------------------------------------------------------
# Abfragen
# ---------------------------------------------------------------------------

def gesehene_teile(con, quelle=QUELLE):
    """{charakter: {ort: dict(zeit, plaetze)}}: welche Teile die eigene Erfassung schon kennt (fehlender Ort = nie gesehen)."""
    try:
        zz = con.execute("SELECT charakter, ort, zeit, plaetze FROM bestand_teil WHERE quelle=?", (quelle,)).fetchall()
    except sqlite3.OperationalError:
        return {}
    aus = {}
    for z in zz:
        aus.setdefault(z["charakter"], {})[z["ort"]] = dict(zeit=z["zeit"], plaetze=z["plaetze"])
    return aus


def _letzte(con, quelle):
    """{charakter: (aufnahme_id, datei_mtime)} der jeweils neuesten Aufnahme einer Quelle."""
    return {z["charakter"]: (z["id"], z["datei_mtime"]) for z in con.execute(
        "SELECT id, charakter, datei_mtime FROM bestand_aufnahme WHERE id IN (SELECT MAX(id) FROM bestand_aufnahme WHERE quelle=? GROUP BY charakter)", (quelle,))}


def _mengen(con, aufnahme_id):
    aus = {}
    for z in con.execute("SELECT ort, item_id, SUM(menge) AS m FROM bestand WHERE aufnahme_id=? AND item_id IS NOT NULL GROUP BY ort, item_id", (aufnahme_id,)):
        aus.setdefault(z["ort"], {})[z["item_id"]] = z["m"]
    return aus


def _gold(con, quelle, charakter):
    z = con.execute("SELECT kupfer, zeit FROM gold_stand WHERE quelle=? AND charakter=? ORDER BY zeit DESC LIMIT 1", (quelle, charakter)).fetchone()
    return dict(kupfer=z["kupfer"], zeit=z["zeit"]) if z else None


def abgleich(con):
    """Eigene Erfassung gegen Syndicator, je Charakter und Ort (tasche, bank, post, auktion).

    Gibt {charakter: dict(eigen_seit, fremd_seit, gold_eigen, gold_fremd, orte={ort: dict(...)})} zurueck. Je Ort:
      eigen_gesehen  ob die eigene Erfassung diesen Ort schon gelesen hat
      eigen_zeit     wann (Zeit des Teils im Spiel), fremd_zeit: Dateizeit der Syndicator-Aufnahme
      gleich         Zahl der Items mit gleicher Menge
      nur_eigen, nur_fremd   [(item_id, menge)]
      abweichend     [(item_id, menge_eigen, menge_fremd)]
      stimmt         True, wenn nichts abweicht (nur sinnvoll, wenn eigen_gesehen und fremd vorhanden)
    """
    eigen, fremd = _letzte(con, QUELLE), _letzte(con, FREMD)
    teile = gesehene_teile(con)
    aus = {}
    for charakter in sorted(set(eigen) | set(fremd)):
        me = _mengen(con, eigen[charakter][0]) if charakter in eigen else {}
        mf = _mengen(con, fremd[charakter][0]) if charakter in fremd else {}
        orte = {}
        for ort in ORTE:
            a, b = me.get(ort, {}), mf.get(ort, {})
            t = teile.get(charakter, {}).get(ort)
            gleich = sum(1 for i in a if i in b and a[i] == b[i])
            nur_eigen = sorted((i, a[i]) for i in a if i not in b)
            nur_fremd = sorted((i, b[i]) for i in b if i not in a)
            abweichend = sorted((i, a[i], b[i]) for i in a if i in b and a[i] != b[i])
            orte[ort] = dict(eigen_gesehen=t is not None, eigen_zeit=t["zeit"] if t else None,
                             fremd_zeit=fremd[charakter][1] if charakter in fremd else None,
                             gleich=gleich, nur_eigen=nur_eigen, nur_fremd=nur_fremd, abweichend=abweichend,
                             stimmt=not (nur_eigen or nur_fremd or abweichend))
        aus[charakter] = dict(eigen_seit=eigen[charakter][1] if charakter in eigen else None,
                              fremd_seit=fremd[charakter][1] if charakter in fremd else None,
                              gold_eigen=_gold(con, QUELLE, charakter), gold_fremd=_gold(con, FREMD, charakter), orte=orte)
    return aus
