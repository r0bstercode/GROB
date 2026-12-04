"""Gemeinsame Listen (Profile-Listen-Plan P2 mit den Korrekturen aus Abschnitt 6): Wunsch, Vorrat, Wagen in einer Tabelle.

  wunsch   nur beobachten; reserviert nichts. Empfehlung erst unter dem Zielpreis (P7).
  vorrat   dauerhaft halten (min, ziel, max). Die Vorratsliste eines Profils rechnet ihre Mengen aus dem Profil (versorgung);
           ihre Zeilen tragen nur Abweichungen (eine eingetragene Zahl gilt statt der gerechneten) oder einen Grabstein.
  wagen    einmal kaufen (menge), mit Frist; wird abgeschlossen, nicht erneuert. Der fruehere Raidkorb ist ein Wagen mit Zweck raid.

Bestandszuteilung je Item (bedarf), vier Bedarfsarten:
  gemeinsamer Vorrat   derselbe Bestand deckt mehrere Vorratsziele: es zaehlt das groesste, nicht die Summe. Alternative Profile
                       zaehlen so nie zugleich.
  Auffuellen           ein Wagen, der einen Vorrat auffuellt (fuellt = Vorratszeile, oder Zweck raid/versorgung): verdoppelt nichts.
                       Alle Auffuell-Wagen eines Items zusammen stehen neben dem Vorrat; es gilt das groessere.
  exklusiv             nur fuer einen Besitzer zurueckgelegt (Zeile exklusiv = 1): wird addiert, je Besitzer und Alternativgruppe
                       einmal (Profile desselben Besitzers mit gleicher gruppe sind Alternativen: dort gilt das groesste).
  Zusatzbedarf         ein Wagen fuer Produktion oder Verkauf: wird addiert. Ein Produktionswagen reserviert dazu den eingeplanten
                       eigenen Bestand (Zeile aus_lager), damit zwei Auftraege nicht denselben freien Bestand verplanen.
  reserviert = max(Vorrat-Reserve, Auffuellen) + exklusiv + Zusatz; ziel ebenso mit den Zielmengen. Die Vorrat-Reserve ist je Zeile
  der Mindestbestand, soweit er fuer den Besitzer erreichbar im Lager liegt (versorgung.bestand_erreichbar: eigene Orte immer, bei
  anderen Charakteren nur Handelbares). Jede Zahl traegt ihre Herkunft (teile).

Ohne Profil in der Datenbank zaehlt der Katalog der Standardvorlage (versorgung.toml) als Vorrat des Accounts, wie vor dem Umbau.
Kaeufe stehen in kauf_beleg (kaufbelege); zuteilung() verteilt sie auf Wagen- und Wunschzeilen, halte_zuteilung_fest() haelt das
dauerhaft fest (kauf_zuteilung, Gesamtreview B1).
"""

import datetime
import json
import sqlite3
import time

from .. import rechenlauf
from ..daten import db as dbm

ARTEN = ("wunsch", "vorrat", "wagen")
ZEILENFELDER = ("min", "ziel", "max", "menge", "verbraucht", "kauflimit", "zielpreis", "prioritaet", "weg", "alternativen", "fuellt", "exklusiv", "notiz",
                "aus_lager")
LISTENFELDER = ("name", "besitzer", "zweck", "frist", "ablauf")
WEGE = ("kaufen", "herstellen", "farmen", "beobachten")
AUFFUELL_ZWECKE = ("raid", "versorgung")
BEDARFSARTEN = ("vorrat", "auffuellen", "exklusiv", "zusatz")
ZAEHLT = dict(vorrat="gemeinsamer Vorrat: es zählt der größte", auffuellen="füllt den Vorrat auf: kein zusätzlicher Bedarf",
              exklusiv="exklusiv für %s: addiert", zusatz="Zusatzbedarf: addiert")


def _jetzt():
    return int(time.time())


# ---------------------------------------------------------------------------
# Pflegen (Tool-Seite). Jede Aenderung erhoeht rev und merkt je Feld, wann das Programm es aenderte (feld_rev).
# ---------------------------------------------------------------------------

def lege_liste_an(con, art, name, jetzt, besitzer="account", zweck=None, frist=None, ablauf=None, profil_id=None, quelle="hand", herkunft=None,
                  temp_id=None, nummer=None, _ohne_transaktion=False):
    """Legt eine Liste an. Gibt ihre Nummer zurueck."""
    if art not in ARTEN:
        raise ValueError("Die Art einer Liste ist wunsch, vorrat oder wagen")
    name = (name or "").strip()[:80]
    if not name:
        raise ValueError("Die Liste braucht einen Namen")
    if frist:
        try:
            datetime.date.fromisoformat(frist)
        except ValueError:
            raise ValueError("Die Frist bitte als JJJJ-MM-TT schreiben, zum Beispiel 2026-12-09")

    def tu():
        return con.execute("INSERT INTO liste (id, art, name, besitzer, profil_id, zweck, frist, ablauf, quelle, herkunft, temp_id, angelegt, rev, geaendert) "
                           "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?)", (nummer, art, name, besitzer or "account", profil_id, zweck, frist or None, ablauf, quelle,
                                                                   herkunft, temp_id, jetzt, jetzt)).lastrowid
    if _ohne_transaktion:
        return tu()
    with con:
        return tu()


def _wert(feld, w):
    if feld == "alternativen" and isinstance(w, (list, tuple)):
        return json.dumps(sorted(set(w)))
    if feld == "exklusiv":
        return 1 if w else 0
    return w


def _neue_zeile(con, liste_id, item, jetzt, felder, temp_id=None):
    werte = {f: _wert(f, w) for f, w in felder.items() if f in ZEILENFELDER}
    rev = {f: [1, jetzt] for f in werte}
    spalten = ["liste_id", "item", "angelegt", "rev", "feld_rev", "geaendert", "herkunft", "temp_id"] + list(werte)
    daten = [liste_id, item, jetzt, 1, json.dumps(rev, sort_keys=True), jetzt, felder.get("herkunft"), temp_id] + list(werte.values())
    return con.execute("INSERT INTO liste_zeile (%s) VALUES (%s)" % (", ".join(spalten), ",".join("?" * len(spalten))), daten).lastrowid


def _aendere(con, z, felder, jetzt, zeit=None):
    """Setzt Felder einer Zeile (z: sqlite3.Row oder dict). Gibt die geaenderten Feldnamen zurueck; rev steigt einmal.
    zeit: wann die Aenderung gemacht wurde (bei einer Addon-Aenderung die Zeit im Spiel), fuer feld_rev; sonst jetzt."""
    feld_rev = json.loads(z["feld_rev"] or "{}")
    neu = {}
    for f, w in felder.items():
        if f not in ZEILENFELDER:
            continue
        w = _wert(f, w)
        if z[f] != w:
            neu[f] = w
    if not neu:
        return []
    rev = z["rev"] + 1
    for f in neu:
        feld_rev[f] = [rev, zeit or jetzt]
    con.execute("UPDATE liste_zeile SET %s, rev=?, feld_rev=?, geaendert=? WHERE id=?" % ", ".join("%s=?" % f for f in neu),
                list(neu.values()) + [rev, json.dumps(feld_rev, sort_keys=True), jetzt, z["id"]])
    _liste_rev(con, z["liste_id"], jetzt)
    return list(neu)


def _liste_rev(con, liste_id, jetzt):
    con.execute("UPDATE liste SET rev=rev+1, geaendert=? WHERE id=?", (jetzt, liste_id))


def offene_zeile(con, liste_id, item):
    return con.execute("SELECT * FROM liste_zeile WHERE liste_id=? AND item=? AND geloescht IS NULL", (liste_id, item)).fetchone()


def setze_zeile(con, liste_id, item, jetzt, **felder):
    """Legt eine Zeile an oder aendert die offene Zeile desselben Items. Gibt die Zeilennummer zurueck."""
    l = con.execute("SELECT * FROM liste WHERE id=?", (liste_id,)).fetchone()
    if l is None or l["geloescht"] is not None:
        raise ValueError("Diese Liste gibt es nicht")
    with con:
        z = offene_zeile(con, liste_id, item)
        if z is None:
            nummer = _neue_zeile(con, liste_id, item, jetzt, felder)
            _liste_rev(con, liste_id, jetzt)
            return nummer
        _aendere(con, z, felder, jetzt)
        return z["id"]


def loesche_zeile(con, zeile_id, jetzt):
    """Grabstein: die Zeile bleibt mit geloescht = Zeit und wird nie wiederbelebt. Gibt True zurueck, wenn sie offen war."""
    with con:
        z = con.execute("SELECT liste_id, rev FROM liste_zeile WHERE id=? AND geloescht IS NULL", (zeile_id,)).fetchone()
        if z is None:
            return False
        con.execute("UPDATE liste_zeile SET geloescht=?, rev=rev+1, geaendert=? WHERE id=?", (jetzt, jetzt, zeile_id))
        _liste_rev(con, z["liste_id"], jetzt)
    return True


def schliesse_liste(con, liste_id, jetzt):
    """Schliesst eine Liste ab (Wagen erledigt). Was ihr bis jetzt zugeteilt ist, wird vorher festgehalten und bleibt ihr. Gibt True
    zurueck, wenn sie offen war."""
    halte_zuteilung_fest(con, jetzt)
    with con:
        return con.execute("UPDATE liste SET erledigt=?, rev=rev+1, geaendert=? WHERE id=? AND erledigt IS NULL AND geloescht IS NULL",
                           (jetzt, jetzt, liste_id)).rowcount > 0


def loesche_liste(con, liste_id, jetzt):
    with con:
        return con.execute("UPDATE liste SET geloescht=?, rev=rev+1, geaendert=? WHERE id=? AND geloescht IS NULL", (jetzt, jetzt, liste_id)).rowcount > 0


# ---------------------------------------------------------------------------
# Lesen
# ---------------------------------------------------------------------------

def offene_listen(con, art=None, jetzt=None):
    """Listen, die gelten: nicht geloescht, nicht erledigt, nicht abgelaufen. Ohne Tabelle (alte Datenbank): []."""
    jetzt = jetzt or _jetzt()
    sql = "SELECT * FROM liste WHERE geloescht IS NULL AND erledigt IS NULL AND (ablauf IS NULL OR ablauf>?)"
    werte = [jetzt]
    if art:
        sql += " AND art=?"
        werte.append(art)
    try:
        return [dict(z) for z in con.execute(sql + " ORDER BY COALESCE(frist, '9999'), id", werte)]
    except sqlite3.OperationalError:
        return []


def zeilen(con, liste_id, mit_grabsteinen=False):
    sql = "SELECT * FROM liste_zeile WHERE liste_id=?" + ("" if mit_grabsteinen else " AND geloescht IS NULL") + " ORDER BY item, id"
    return [dict(z) for z in con.execute(sql, (liste_id,))]


def wagen_summe(con, jetzt=None):
    """Sollmengen aller offenen Wagen je Item (frueher SUM(raid_zeile.soll) offener Raids)."""
    aus = {}
    for l in offene_listen(con, "wagen", jetzt):
        for z in zeilen(con, l["id"]):
            if z["menge"]:
                aus[z["item"]] = aus.get(z["item"], 0) + z["menge"]
    return aus


def wagen_fristen(con, jetzt=None):
    """Offene Wagen mit Frist: [(name, frist)], nach Frist."""
    return [(l["name"], l["frist"]) for l in offene_listen(con, "wagen", jetzt) if l["frist"]]


# ---------------------------------------------------------------------------
# Bestandszuteilung
# ---------------------------------------------------------------------------

def _vorratszeilen(con, konfig, jetzt):
    """Alle geltenden Vorratsziele mit Mengen: [dict(item, min, ziel, max, bestand, besitzer, gruppe, liste, liste_id, zeile_id, exklusiv)]."""
    from . import versorgung, vorlagen
    aus = []
    listen = offene_listen(con, "vorrat", jetzt)
    if konfig is not None:
        profile = vorlagen.profile(con)
        if not profile:
            # Kein Profil: der Katalog der Standardvorlage ist der Vorrat des Accounts (wie vor dem Umbau).
            try:
                _, zz = versorgung._grundlage(con, konfig, None)
            except Exception:
                zz = []
            for z in zz:
                if z["schluessel"]:
                    g = z["grenzen"]
                    aus.append(dict(item=z["schluessel"], min=g["mindest"], ziel=g["ziel"], max=g["hoechst"], bestand=z["bestand"], besitzer="account",
                                    gruppe=None, liste="Versorgung (versorgung.toml)", liste_id=None, zeile_id=None, exklusiv=False))
        je_profil = {}
        for l in listen:
            if l["profil_id"]:
                je_profil.setdefault(l["profil_id"], l)
        for p in profile:
            l = je_profil.get(p["id"])
            if l is None:
                continue
            _, zz = versorgung._grundlage(con, konfig, p)
            eigene = {}
            for z in zeilen(con, l["id"], mit_grabsteinen=True):
                if z["geloescht"] is None or z["item"] not in eigene:
                    eigene[z["item"]] = z
            # Zeilen, die von Hand in die Vorratsliste eines Profils kamen (nicht im Katalog): ihre Zahlen stehen in der Zeile.
            im_katalog = {z["schluessel"] for z in zz}
            extra = [o for s, o in eigene.items() if o["geloescht"] is None and s not in im_katalog]
            if extra:
                best = versorgung.bestand_erreichbar(con, {o["item"] for o in extra}, p["besitzer"])
                for o in extra:
                    aus.append(dict(item=o["item"], min=o["min"] or 0, ziel=o["ziel"] if o["ziel"] is not None else (o["min"] or 0),
                                    max=o["max"] if o["max"] is not None else (o["ziel"] or o["min"] or 0), bestand=best.get(o["item"], {}).get("menge", 0),
                                    besitzer=p["besitzer"], gruppe=(p["besitzer"], p["gruppe"] or "profil:%d" % p["id"]), liste=l["name"], liste_id=l["id"],
                                    zeile_id=o["id"], exklusiv=bool(o["exklusiv"])))
            for z in zz:
                s = z["schluessel"]
                o = eigene.get(s)
                if not s or (o is not None and o["geloescht"] is not None):
                    continue                                    # unbekanntes Item oder in dieser Liste geloescht
                g = z["grenzen"]
                aus.append(dict(item=s, min=o["min"] if o and o["min"] is not None else g["mindest"], ziel=o["ziel"] if o and o["ziel"] is not None else g["ziel"],
                                max=o["max"] if o and o["max"] is not None else g["hoechst"], bestand=z["bestand"], besitzer=p["besitzer"],
                                gruppe=(p["besitzer"], p["gruppe"] or "profil:%d" % p["id"]), liste=l["name"], liste_id=l["id"], zeile_id=o["id"] if o else None,
                                exklusiv=bool(o and o["exklusiv"])))
    # Vorratslisten ohne Profil: die Zahlen stehen in den Zeilen.
    hand = [l for l in listen if not l["profil_id"]]
    if hand:
        for l in hand:
            zz = zeilen(con, l["id"])
            bestand = versorgung.bestand_erreichbar(con, {z["item"] for z in zz}, l["besitzer"])
            for z in zz:
                aus.append(dict(item=z["item"], min=z["min"] or 0, ziel=z["ziel"] if z["ziel"] is not None else (z["min"] or 0),
                                max=z["max"] if z["max"] is not None else (z["ziel"] or z["min"] or 0), bestand=bestand.get(z["item"], {}).get("menge", 0),
                                besitzer=l["besitzer"], gruppe=None, liste=l["name"], liste_id=l["id"], zeile_id=z["id"], exklusiv=bool(z["exklusiv"])))
    return aus


def bedarf(con, konfig=None, jetzt=None, ohne_liste=None):
    """Bestandszuteilung je Item (Modulkopf). Gibt {item: dict(reserviert, ziel, vorrat_reserve, vorrat_ziel, auffuellen, exklusiv, zusatz,
    teile[...])} zurueck. teile: je beteiligter Zeile dict(art, liste, liste_id, zeile_id, besitzer, reserve, ziel, zaehlt).
    Ohne konfig zaehlen nur die Listen selbst (keine Profile, kein Katalog), wie frueher raid_bedarf ohne Einstellungen.
    ohne_liste: dieser Wagen zaehlt nicht mit (er rechnet seinen eigenen Rest neu, berufleveln.rest_neu)."""
    jetzt = jetzt or _jetzt()
    roh = {}

    def teil(item, **t):
        roh.setdefault(item, []).append(t)
    for v in _vorratszeilen(con, konfig, jetzt):
        art = "exklusiv" if v["exklusiv"] else "vorrat"
        teil(v["item"], art=art, liste=v["liste"], liste_id=v["liste_id"], zeile_id=v["zeile_id"], besitzer=v["besitzer"],
             reserve=v["min"] if v["exklusiv"] else min(v["bestand"], v["min"]), ziel=v["ziel"], gruppe=v["gruppe"] or ("zeile", v["zeile_id"], v["liste"]))
    for l in offene_listen(con, "wagen", jetzt):
        if ohne_liste is not None and l["id"] == ohne_liste:
            continue
        for z in zeilen(con, l["id"]):
            n = (z["menge"] or 0) + (z["aus_lager"] or 0)        # Zukauf plus eingeplanter eigener Bestand (Produktion)
            if n <= 0:
                continue
            art = "exklusiv" if z["exklusiv"] else ("auffuellen" if z["fuellt"] or l["zweck"] in AUFFUELL_ZWECKE else "zusatz")
            teil(z["item"], art=art, liste=l["name"], liste_id=l["id"], zeile_id=z["id"], besitzer=l["besitzer"], reserve=n, ziel=n, gruppe=("zeile", z["id"]))
    aus = {}
    for item, tt in roh.items():
        vorrat = [t for t in tt if t["art"] == "vorrat"]
        auff = [t for t in tt if t["art"] == "auffuellen"]
        zusatz = [t for t in tt if t["art"] == "zusatz"]
        gruppen = {}
        for t in tt:
            if t["art"] == "exklusiv":
                gruppen.setdefault(t["gruppe"], []).append(t)
        v_res = max((t["reserve"] for t in vorrat), default=0)
        v_ziel = max((t["ziel"] for t in vorrat), default=0)
        a = sum(t["reserve"] for t in auff)
        ex_res = sum(max(t["reserve"] for t in g) for g in gruppen.values())
        ex_ziel = sum(max(t["ziel"] for t in g) for g in gruppen.values())
        zu = sum(t["reserve"] for t in zusatz)
        for t in tt:
            t["zaehlt"] = ZAEHLT[t["art"]] % (t["besitzer"],) if t["art"] == "exklusiv" else ZAEHLT[t["art"]]
            t.pop("gruppe", None)
        aus[item] = dict(reserviert=max(v_res, a) + ex_res + zu, ziel=max(v_ziel, a) + ex_ziel + zu, vorrat_reserve=v_res, vorrat_ziel=v_ziel,
                         auffuellen=a, exklusiv=ex_res, zusatz=zu, teile=tt)
    return aus


def zusammenfuehren(teile):
    """Bedarfe mehrerer Quellen je Item nach denselben Regeln wie bedarf (Vorschau eines Wagens aus mehreren Profilen und Handzeilen):
    gemeinsamer Vorrat und Auffuellen zaehlen mit dem groessten Wert, exklusiv und Zusatzbedarf werden addiert.
    teile: [dict(item, menge, art (BEDARFSARTEN), quelle, ...)]. Gibt {item: dict(menge, teile)} in der Reihenfolge des ersten
    Auftretens zurueck; jedes Teil bekommt zaehlt (wie es in die Summe eingeht)."""
    je = {}
    for t in teile:
        je.setdefault(t["item"], []).append(t)
    aus = {}
    for item, tt in je.items():
        gemeinsam = max((t["menge"] or 0 for t in tt if t["art"] in ("vorrat", "auffuellen")), default=0)
        addiert = sum(t["menge"] or 0 for t in tt if t["art"] in ("exklusiv", "zusatz"))
        for t in tt:
            t["zaehlt"] = ZAEHLT[t["art"]] % (t.get("besitzer") or "account",) if t["art"] == "exklusiv" else ZAEHLT[t["art"]]
        aus[item] = dict(menge=gemeinsam + addiert, teile=tt)
    return aus


def konflikte(con, seit):
    """Aenderungen aus dem Spiel, die das Programm seit seit abgelehnt hat oder die mit einer neueren Aenderung kollidierten (liste_aenderung)."""
    try:
        return [dict(z) for z in con.execute("SELECT * FROM liste_aenderung WHERE ergebnis IN ('konflikt', 'abgelehnt') AND bekannt_seit>=? "
                                             "ORDER BY bekannt_seit DESC, id DESC", (seit,))]
    except sqlite3.OperationalError:
        return []


def frei_fuer(con, konfig, items, besitzer="account", jetzt=None, bd=None, ohne_liste=None):
    """Freier, erreichbarer Bestand je Item fuer einen neuen Zusatzbedarf (Zielmodus, ziele.py): was der Besitzer erreichen kann
    (versorgung.bestand_erreichbar) plus Gekauftes, das noch unterwegs ist (ohne was einer exklusiven Zeile eines anderen Besitzers
    zugeteilt ist), ohne Festlegung (behalten, reserviert) und ohne alles, was
    die Listen schon zuruecklegen (bedarf: Vorrat-Reserve, Auffuellen, exklusiv, Zusatz). bd: fertiges Ergebnis von bedarf().
    ohne_liste: was dieser Wagen zuruecklegt, zaehlt als frei (bedarf ohne_liste; nur ohne bd).
    Gibt {item: dict(hast, unterwegs, reserviert, frei, orte)} fuer jedes angefragte Item zurueck."""
    from . import kaufbelege, lager, versorgung
    items = set(items)
    bd = bedarf(con, konfig, jetzt, ohne_liste=ohne_liste) if bd is None else bd
    best = versorgung.bestand_erreichbar(con, items, besitzer)
    fest = lager.festlegungen(con)
    try:
        unt = kaufbelege.unterwegs(con, jetzt, besitzer)
    except Exception:
        unt = {}
    aus = {}
    for item in items:
        hast, u = best.get(item, {}).get("menge", 0), unt.get(item, 0)
        res = (bd.get(item) or {}).get("reserviert", 0)
        aus[item] = dict(hast=hast, unterwegs=u, reserviert=res, frei=max(0, lager.freie_menge(hast + u, fest.get(item)) - res),
                         orte=best.get(item, {}).get("orte", {}))
    return aus


def mindestmengen(con, konfig=None, jetzt=None):
    """Harte Untergrenze je Item fuer die Wirtschaftsengine: {item: dict(menge, frist, teile)}. Gerechnet wie bedarf, aber ein Vorrat
    zaehlt mit seinem ganzen Mindestbestand (bedarf reserviert nur den Teil, der schon erreichbar im Lager liegt; die Engine soll den
    Rest herstellen oder kaufen). frist: die frueheste Frist der beteiligten Listen (JJJJ-MM-TT) oder None."""
    jetzt = jetzt or _jetzt()
    fristen = {l["id"]: l["frist"] for l in offene_listen(con, None, jetzt)}
    roh = {}
    for v in _vorratszeilen(con, konfig, jetzt):
        roh.setdefault(v["item"], []).append(dict(art="exklusiv" if v["exklusiv"] else "vorrat", menge=v["min"] or 0, liste=v["liste"],
                                                  frist=fristen.get(v["liste_id"]), gruppe=v["gruppe"] or ("zeile", v["zeile_id"], v["liste"])))
    for l in offene_listen(con, "wagen", jetzt):                # Wagen wie in bedarf
        for z in zeilen(con, l["id"]):
            n = (z["menge"] or 0) + (z["aus_lager"] or 0)
            if n > 0:
                art = "exklusiv" if z["exklusiv"] else ("auffuellen" if z["fuellt"] or l["zweck"] in AUFFUELL_ZWECKE else "zusatz")
                roh.setdefault(z["item"], []).append(dict(art=art, menge=n, liste=l["name"], frist=l["frist"], gruppe=("zeile", z["id"])))
    aus = {}
    for item, tt in roh.items():
        gemeinsam = max([t["menge"] for t in tt if t["art"] == "vorrat"] + [sum(t["menge"] for t in tt if t["art"] == "auffuellen")])
        gruppen = {}
        for t in tt:
            if t["art"] == "exklusiv":
                gruppen.setdefault(t["gruppe"], []).append(t["menge"])
        menge = gemeinsam + sum(max(g) for g in gruppen.values()) + sum(t["menge"] for t in tt if t["art"] == "zusatz")
        if menge > 0:
            fr = sorted(t["frist"] for t in tt if t["frist"] and t["menge"])
            aus[item] = dict(menge=menge, frist=fr[0] if fr else None, teile=[dict(art=t["art"], menge=t["menge"], liste=t["liste"]) for t in tt])
    return aus


@rechenlauf.gemerkt(kopie=True)
def reservierung(con, konfig=None, jetzt=None):
    """{item: Stueck, die fuer Listen zurueckliegen} (lager.raid_bedarf). In einem Rechenlauf je Argumentsatz einmal gerechnet."""
    return {item: b["reserviert"] for item, b in bedarf(con, konfig, jetzt).items() if b["reserviert"] > 0}


# ---------------------------------------------------------------------------
# Kaeufe auf Wagen verteilen
# ---------------------------------------------------------------------------

ZUSTAENDE = ("offen", "gemeldet", "bestaetigt", "in_post", "unbekannt", "im_bestand")
ZIEL_ARTEN = ("wagen", "wunsch")


def _besitzer_passt(besitzer, b):
    return besitzer in ("account", None, "") or besitzer.split("-", 1)[0] == b["charakter"]


def _zeilen_fuer_zuteilung(con, jetzt, auch_erledigte=False):
    """Wagen- und Wunschzeilen: alle mit festgehaltener Zuteilung und alle offenen. Gibt {zeile_id: dict(Zeile und Liste, offen,
    soll)} zurueck; offen: Liste und Zeile gelten noch (nicht erledigt, nicht abgelaufen, nicht geloescht). auch_erledigte:
    abgeschlossene Wagen kommen ebenfalls dazu (nur fuer die Umstellung)."""
    aus = {}
    for z in con.execute("SELECT z.*, l.art AS l_art, l.besitzer AS l_besitzer, l.frist AS l_frist, l.erledigt AS l_erledigt, l.geloescht AS l_geloescht, "
                         "l.ablauf AS l_ablauf FROM liste_zeile z JOIN liste l ON l.id=z.liste_id WHERE l.art IN ('wagen', 'wunsch') AND "
                         "((z.geloescht IS NULL AND l.geloescht IS NULL AND (l.erledigt IS NULL OR ?)) OR z.id IN (SELECT zeile_id FROM kauf_zuteilung))",
                         (1 if auch_erledigte else 0,)):
        d = dict(z)
        d["offen"] = (d["geloescht"] is None and d["l_geloescht"] is None and d["l_erledigt"] is None and (d["l_ablauf"] is None or d["l_ablauf"] > jetzt))
        d["soll"] = (d["menge"] or 0) if d["l_art"] == "wagen" else (d["menge"] or 1)
        aus[d["id"]] = d
    return aus


def _rechne_zuteilung(con, jetzt, auch_erledigte=False):
    """Die Verteilung der Kaufbelege (Modulkopf von zuteilung). Gibt (ergebnis, neu[(kennung, zeile, menge)], weg[(kennung, zeile)],
    kuerzen[(kennung, zeile, menge)]) zurueck oder None ohne Tabellen."""
    try:
        belege = [dict(z) for z in con.execute("SELECT * FROM kauf_beleg ORDER BY zeit, id")]
        fest = [dict(z) for z in con.execute("SELECT * FROM kauf_zuteilung")]
    except sqlite3.OperationalError:
        return None
    je_beleg = {b["kennung"]: b for b in belege}
    zz = _zeilen_fuer_zuteilung(con, jetzt, auch_erledigte)
    benutzt, je_zeile = {}, {}
    neu, weg, kuerzen = [], [], []

    def nimm(b, zid, n):
        benutzt[b["kennung"]] = benutzt.get(b["kennung"], 0) + n
        je_zeile.setdefault(zid, []).append((b, n))

    def schon(zid):
        return sum(n for _, n in je_zeile.get(zid, ()))
    # 1. Festgehaltenes gilt, solange Beleg und Zeile da sind. Ein kleiner gewordener Beleg oder eine offene Zeile mit kleinerer
    #    Menge kuerzt die juengsten Zuteilungen; eine geloeschte Zeile oder ein verschwundener Beleg (Kauf storniert, Quelle weg)
    #    gibt die Menge frei.
    for f in sorted(fest, key=lambda f: ((je_beleg.get(f["beleg_kennung"]) or {}).get("zeit", 0), f["zeit"], f["beleg_kennung"], f["zeile_id"])):
        b, z = je_beleg.get(f["beleg_kennung"]), zz.get(f["zeile_id"])
        if b is None or z is None or z["geloescht"] is not None or z["l_geloescht"] is not None:
            weg.append((f["beleg_kennung"], f["zeile_id"]))
            continue
        n = min(f["menge"], b["menge"] - benutzt.get(b["kennung"], 0))
        if z["offen"]:
            n = min(n, max(0, z["soll"] - schon(z["id"])))
        if n <= 0:
            weg.append((f["beleg_kennung"], f["zeile_id"]))
            continue
        if n != f["menge"]:
            kuerzen.append((f["beleg_kennung"], f["zeile_id"], n))
        nimm(b, z["id"], n)
    # 2. Was von einem Beleg uebrig ist, geht an offene Zeilen desselben Items: Wagen vor Wunsch, dann die fruehere Frist, die aeltere
    #    Zeile; nur Belege ab dem Anlegen der Zeile, bei einem Charakter als Besitzer nur seine Kaeufe.
    ziele = sorted((z for z in zz.values() if z["soll"] > 0 and z["geloescht"] is None and z["l_geloescht"] is None
                    and (z["offen"] or (auch_erledigte and z["l_erledigt"] is not None))),
                   key=lambda z: (ZIEL_ARTEN.index(z["l_art"]), z["l_frist"] or "9999", z["angelegt"], z["id"]))
    for b in belege:
        rest = b["menge"] - benutzt.get(b["kennung"], 0)
        for z in ziele:
            if rest <= 0:
                break
            if z["item"] != b["item"] or b["zeit"] < z["angelegt"] or not _besitzer_passt(z["l_besitzer"], b):
                continue
            if not z["offen"] and b["zeit"] > z["l_erledigt"]:
                continue                                        # abgeschlossener Wagen (Umstellung): nur Kaeufe bis zum Abschluss
            n = min(rest, z["soll"] - schon(z["id"]))
            if n <= 0:
                continue
            nimm(b, z["id"], n)
            neu.append((b["kennung"], z["id"], n))
            rest -= n
    aus = {}
    for zid, z in zz.items():
        if not (z["offen"] and z["soll"] > 0) and zid not in je_zeile:
            continue
        tt = je_zeile.get(zid, [])
        a = dict(gekauft=sum(n for _, n in tt), kupfer=sum((b["kupfer"] or 0) * n // max(1, b["menge"]) for b, n in tt),
                 belege=[(b["id"], n) for b, n in tt], kennungen=[(b["kennung"], n) for b, n in tt], zustand="offen", menge=z["soll"],
                 unsicher=any(b.get("unsicher") for b, _ in tt), offen=z["offen"], art=z["l_art"])
        if a["gekauft"] >= z["soll"] and tt:
            a["zustand"] = min((b["zustand"] for b, _ in tt), key=lambda s: ZUSTAENDE.index(s) if s in ZUSTAENDE else 0)
        aus[zid] = a
    return aus, neu, weg, kuerzen


def zuteilung(con, jetzt=None):
    """Verteilt belegte Kaeufe (kauf_beleg) auf Wagen- und Wunschzeilen desselben Items (Gesamtreview B1). Was in kauf_zuteilung
    festgehalten ist, bleibt, auch nach dem Abschluss des Wagens, einem Neustart oder einem neuen Import; nur der Rest eines Belegs
    geht an offene Zeilen: Wagen vor Wunsch, die fruehere Frist, die aeltere Zeile; nur Belege ab dem Anlegen der Zeile, und bei einem
    Charakter als Besitzer nur seine Kaeufe. Ein Beleg wird nie doppelt verteilt; was ueber alle Zeilen hinausgeht, bleibt frei. Nur
    lesend (festgehalten wird in halte_zuteilung_fest). Gibt {zeile_id: dict(gekauft, kupfer, belege[(id, menge)], kennungen, zustand,
    menge, unsicher, offen, art)} fuer offene Zeilen und Zeilen mit Zuteilung zurueck; zustand ist offen, bis die Menge gedeckt ist,
    dann der schwaechste Zustand der verteilten Belege."""
    jetzt = jetzt or _jetzt()
    r = _rechne_zuteilung(con, jetzt)
    return r[0] if r else {}


def halte_zuteilung_fest(con, jetzt=None, auch_erledigte=False, _ohne_transaktion=False):
    """Schreibt neue Zuteilungen nach kauf_zuteilung, kuerzt und raeumt Freigewordenes weg. Mehrfach ohne Folgen. auch_erledigte:
    siehe _zeilen_fuer_zuteilung (Umstellung). Gibt die Zahl neuer Zuteilungen zurueck."""
    jetzt = jetzt or _jetzt()
    r = _rechne_zuteilung(con, jetzt, auch_erledigte)
    if r is None:
        return 0
    _, neu, weg, kuerzen = r

    def tu():
        for k, zid in weg:
            con.execute("DELETE FROM kauf_zuteilung WHERE beleg_kennung=? AND zeile_id=?", (k, zid))
        for k, zid, n in kuerzen:
            con.execute("UPDATE kauf_zuteilung SET menge=? WHERE beleg_kennung=? AND zeile_id=?", (n, k, zid))
        for k, zid, n in neu:
            con.execute("INSERT INTO kauf_zuteilung (beleg_kennung, zeile_id, menge, zeit) VALUES (?,?,?,?) "
                        "ON CONFLICT(beleg_kennung, zeile_id) DO UPDATE SET menge=menge+excluded.menge", (k, zid, n, jetzt))
    if _ohne_transaktion:
        tu()
    else:
        with con:
            tu()
    return len(neu)


# ---------------------------------------------------------------------------
# Uebernahme der alten Strukturen (einmal, gegen Doppelausfuehrung geschuetzt)
# ---------------------------------------------------------------------------

MIGRATION = "listen_migration"


def _hat_tabelle(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def migriere(con, konfig, jetzt=None, sichern=True):
    """Uebernimmt Raidkorb, Versorgungskatalog und Merkliste in die Listen. Vorher eine Sicherung (sicherung.sichere).

      Raidkorb   jeder Raid (raid, raid_zeile) wird ein Wagen mit Zweck raid und derselben Nummer, soll -> menge, verbrauch ->
                 verbraucht; die alten Tabellen heissen danach raid_alt und raid_zeile_alt (bleiben zum Nachsehen).
      Katalog    ein Profil auf der Standardvorlage (Krieger Tank) mit ihrer Vorratsliste; Besitzer ist der Account (so bleiben die
                 Zahlen auf /versorgung gleich), ohne festgehaltenen Stand: Aenderungen an versorgung.toml wirken weiter sofort. Wagenzeilen eines Raids zeigen auf die Vorratszeile desselben Items (fuellt).
      Merkliste  Ziele mit art = "item" werden Zeilen der Wunschliste "Merkliste" (uebernimm_merkliste, bei jedem Lauf fuer neue Ziele).
    Der Merker meta.listen_migration verhindert eine zweite Uebernahme; jeder Schritt prueft ausserdem selbst, ob er schon getan ist.
    Gibt dict(getan, raids, profil, merkliste, sicherung) zurueck."""
    from . import vorlagen
    jetzt = jetzt or _jetzt()
    aus = dict(getan=False, raids=0, profil=None, merkliste=0, sicherung=None)
    if dbm.meta_lies(con, MIGRATION) != "1":
        if sichern:
            from .. import sicherung
            aus["sicherung"] = str(sicherung.sichere(con, konfig, jetzt, name="%svor-listen-%d%s" % (sicherung.VORSILBE, jetzt, sicherung.ENDUNG)))
        if _hat_tabelle(con, "raid"):
            with con:
                for r in con.execute("SELECT * FROM raid ORDER BY id").fetchall():
                    if con.execute("SELECT 1 FROM liste WHERE herkunft=?", ("raid:%d" % r["id"],)).fetchone():
                        continue
                    frei = con.execute("SELECT 1 FROM liste WHERE id=?", (r["id"],)).fetchone() is None
                    lid = lege_liste_an(con, "wagen", r["name"], r["angelegt"], zweck="raid", frist=r["frist"] or None, quelle="raidkorb",
                                        herkunft="raid:%d" % r["id"], nummer=r["id"] if frei else None, _ohne_transaktion=True)
                    if r["erledigt"]:
                        con.execute("UPDATE liste SET erledigt=? WHERE id=?", (r["erledigt"], lid))
                    for z in con.execute("SELECT * FROM raid_zeile WHERE raid_id=?", (r["id"],)).fetchall():
                        _neue_zeile(con, lid, z["item"], r["angelegt"], dict(menge=z["soll"], verbraucht=z["verbrauch"] or 0,
                                                                              herkunft="raid:%d:%s" % (r["id"], z["item"])))
                    aus["raids"] += 1
                con.execute("ALTER TABLE raid_zeile RENAME TO raid_zeile_alt")
                con.execute("ALTER TABLE raid RENAME TO raid_alt")
        v = vorlagen.standard(konfig, con)
        if v is not None and not any(p["vorlage"] == v["kennung"] for p in vorlagen.profile(con, nur_aktive=False)):
            aus["profil"] = vorlagen.lege_profil_an(con, konfig, v["kennung"], jetzt, name=v["name"], herkunft="migration", festhalten=False)
        with con:
            _verbinde_auffuellen(con)
            dbm.meta_setze(con, MIGRATION, "1")
            dbm.melde(con, "listen", "ok", "Listen übernommen: %d Raids als Wagen, Profil %s, Sicherung %s" % (aus["raids"], aus["profil"] or "schon da",
                                                                                                         aus["sicherung"] or "ohne"), jetzt)
        aus["getan"] = True
    aus["merkliste"] = uebernimm_merkliste(con, konfig, jetzt)
    return aus


def _verbinde_auffuellen(con):
    """Wagenzeilen mit Zweck raid ohne fuellt zeigen auf die Vorratszeile desselben Items im ersten Profil, wenn es eine gibt."""
    vorrat = {}
    for z in con.execute("SELECT z.id, z.item FROM liste_zeile z JOIN liste l ON l.id=z.liste_id WHERE l.art='vorrat' AND l.profil_id IS NOT NULL "
                         "AND z.geloescht IS NULL AND l.geloescht IS NULL ORDER BY l.id, z.id"):
        vorrat.setdefault(z["item"], z["id"])
    for z in con.execute("SELECT z.id, z.item FROM liste_zeile z JOIN liste l ON l.id=z.liste_id WHERE l.art='wagen' AND l.zweck='raid' "
                         "AND z.fuellt IS NULL").fetchall():
        if z["item"] in vorrat:
            con.execute("UPDATE liste_zeile SET fuellt=? WHERE id=?", (vorrat[z["item"]], z["id"]))


def uebernimm_merkliste(con, konfig, jetzt):
    """Ziele aus merkliste.toml mit art = "item", die noch keine Zeile haben (herkunft merkliste:<kennung>, auch als Grabstein), werden
    Zeilen der Wunschliste "Merkliste". Spaetere Aenderungen in der Datei an schon uebernommenen Zielen wirken nicht mehr: die
    Zeile in der Liste gilt. Gibt die Zahl neuer Zeilen zurueck."""
    from . import merkliste
    d = merkliste.lade(konfig)
    neu = 0
    for z in d["ziele"]:
        if z["art"] != "item":
            continue
        herkunft = "merkliste:%s" % z["kennung"]
        if con.execute("SELECT 1 FROM liste_zeile WHERE herkunft=?", (herkunft,)).fetchone():
            continue
        s, _ = merkliste._item(con, z["item"])
        if s is None:
            continue
        with con:
            l = con.execute("SELECT id FROM liste WHERE art='wunsch' AND quelle='merkliste' AND geloescht IS NULL ORDER BY id LIMIT 1").fetchone()
            lid = l[0] if l else lege_liste_an(con, "wunsch", "Merkliste", jetzt, quelle="merkliste", herkunft="merkliste", _ohne_transaktion=True)
            if offene_zeile(con, lid, s) is not None:
                continue
            _neue_zeile(con, lid, s, jetzt, dict(menge=z["menge"], notiz=z["titel"], herkunft=herkunft))
            if z["bis"]:
                con.execute("UPDATE liste SET frist=COALESCE(frist, ?) WHERE id=?", (z["bis"].isoformat(), lid))
            _liste_rev(con, lid, jetzt)
            neu += 1
    return neu


def merkliste_zeilen(con):
    """Uebernommene Merkliste-Ziele: {kennung: zeile (dict, auch Grabsteine)}. Leer ohne Uebernahme."""
    try:
        return {z["herkunft"][len("merkliste:"):]: dict(z) for z in con.execute("SELECT * FROM liste_zeile WHERE herkunft LIKE 'merkliste:%' ORDER BY id")}
    except sqlite3.OperationalError:
        return {}


# ---------------------------------------------------------------------------
# Budget: alle offenen Empfehlungen gemeinsam gegen das verfuegbare Gold
# ---------------------------------------------------------------------------

TOEPFE = ("versorgung", "handel", "berufe")
RANG_TOPF = ("versorgung", "berufe", "handel")          # Rangfolge fuer "bezahlbar mit deinem Gold jetzt" (B8)


def budget(konfig, empfehlungen, gold):
    """Prueft alle offenen Kaufzeilen zusammen gegen die Toepfe und das verfuegbare Gold. empfehlungen: Datensaetze der Engine (nach
    ordne; je Item hoechstens eine Kaufzeile, also nichts doppelt verplant). gold: Gold aller Charaktere in Kupfer (oder None).

    Eine Rechnung fuer alles: Seite (Listen › Budget, Versorgung › Einkauf ueber reserve.zurueck_je_item), Kaufliste und Export.
    Toepfe aus [budget] (0 = ohne Obergrenze): versorgung_kupfer (Standard 0: Versorgung unbegrenzt, Robs Wahl vom 30.11.),
    berufe_kupfer. Handel hat keinen festen Deckel (Robs Klarstellung zu S20, 03.12.2026: kein allgemeines Handelsbudget); fuer ihn
    zaehlt nur das Verfuegbare, Gold aller Charaktere minus eiserne Reserve (reserve.reserve_kupfer).

    Zuteilung je Zeile (Gesamtreview B8, unveraendert): "bezahlbar mit deinem Gold jetzt" sind die Zeilen, die nach der eisernen
    Reserve ins Gold passen, in der Rangfolge Versorgung, Berufe, Handel und darin in der Reihenfolge der Liste. Passt eine Zeile
    nicht mehr in den Rest, wird sie zurueckgestellt (fehlt: so viel Gold fehlt ihr gerade); eine spaetere, billigere Zeile, auch aus
    einem Topf mit niedrigerem Rang, kann noch passen. Nichts wird gestrichen.

    Anzeige je Topf (Pruefer 03.12.): einsatz (verplant), grenze (None = ohne Grenze; Handel: das Verfuegbare), ueber (einsatz ueber der
    eigenen Grenze), frei = was nach ALLEN bezahlbaren Zeilen wirklich uebrig ist (ein gemeinsamer Rest, bei eigener Grenze hoechstens
    Grenze minus Bezahlbares des Topfs; nie negativ; ohne Gold Grenze minus Einsatz bzw. None), zurueck (Zahl) und zurueck_kupfer
    (Summe) der zurueckgestellten Zeilen des Topfs, fehlt = was zu frei fuer diese Zeilen noch fehlt (ohne Gold: ueber der Grenze).
    Gibt dict(toepfe, gold, reserve, verfuegbar, verplant, fehlt, zeilen_ueber[kennung], bezahlbar[kennung],
    zurueckgestellt[dict(kennung, topf, einsatz, fehlt)], rest) zurueck. Ohne bekanntes Gold ist bezahlbar None, nichts zurueckgestellt."""
    from . import reserve as reserve_m
    b = konfig["budget"] if "budget" in konfig.werte else {}
    reserve = reserve_m.reserve_kupfer(konfig)
    verfuegbar = max(0, gold - reserve) if gold is not None else None
    grenzen = dict(versorgung=int(b.get("versorgung_kupfer") or 0) or None, berufe=int(b.get("berufe_kupfer") or 0) or None,
                  handel=verfuegbar)                          # Handel: kein eigener Deckel, nur das Verfuegbare (ohne Gold: ohne Grenze)
    neu_topf = lambda g=None: dict(einsatz=0, grenze=g, ueber=False, bezahlt=0, zurueck=0, zurueck_kupfer=0)
    toepfe = {t: neu_topf(grenzen[t]) for t in TOEPFE}
    verplant = 0
    kauf = []
    for i, r in enumerate(empfehlungen):
        if r.get("aktion") not in ("kaufen", "pruefen") or not r.get("topf"):
            continue
        k = r.get("einsatz") or 0
        t = toepfe.setdefault(r["topf"], neu_topf())
        t["einsatz"] += k
        if t["grenze"] is not None and t["einsatz"] > t["grenze"]:
            t["ueber"] = True
        verplant += k
        kauf.append((RANG_TOPF.index(r["topf"]) if r["topf"] in RANG_TOPF else len(RANG_TOPF), i, r, k))
    bezahlbar, zurueck, rest = None, [], verfuegbar
    if verfuegbar is not None:
        bezahlbar = []
        for _, _, r, k in sorted(kauf, key=lambda x: (x[0], x[1])):
            t = toepfe[r["topf"]]
            if k <= rest:
                bezahlbar.append(r.get("kennung"))
                rest -= k
                t["bezahlt"] += k
            else:
                zurueck.append(dict(kennung=r.get("kennung"), topf=r["topf"], einsatz=k, fehlt=k - rest))
                t["zurueck"] += 1
                t["zurueck_kupfer"] += k
    for t in toepfe.values():
        if rest is not None:
            frei = rest if t["grenze"] is None else min(rest, t["grenze"] - t["bezahlt"])
            t["frei"] = max(0, frei)
            t["fehlt"] = max(0, t["zurueck_kupfer"] - t["frei"])
        else:
            t["frei"] = max(0, t["grenze"] - t["einsatz"]) if t["grenze"] is not None else None
            t["fehlt"] = max(0, t["einsatz"] - t["grenze"]) if t["grenze"] is not None else 0
    return dict(toepfe=toepfe, gold=gold, reserve=reserve, verfuegbar=verfuegbar, verplant=verplant,
                fehlt=max(0, verplant - verfuegbar) if verfuegbar is not None else None, zeilen_ueber=[z["kennung"] for z in zurueck],
                bezahlbar=bezahlbar, zurueckgestellt=zurueck, rest=rest)


# ---------------------------------------------------------------------------
# Vorhaben einer Liste (S4, Klarstellung zu S20): Ziel und Gold-Budget einer Berufsliste. Gespeichert in meta
# ("vorhaben:L<nummer>", JSON), damit die Tabelle liste unveraendert bleibt.
# ---------------------------------------------------------------------------

VORHABEN = "vorhaben:L%d"


def setze_vorhaben(con, liste_id, daten):
    """Merkt das Vorhaben einer Liste (dict, JSON-faehig): art (beruf), beruf, charakter, von, bis, ziel, budget (Kupfer oder None),
    vorschau (erwartete Kosten beim Anlegen), lernen [...], angelegt; dazu rest/neu_gerechnet nach berufleveln.rest_neu."""
    with con:
        dbm.meta_setze(con, VORHABEN % int(liste_id), json.dumps(daten, sort_keys=True, ensure_ascii=False))


def vorhaben(con, liste_id):
    """Das Vorhaben einer Liste (setze_vorhaben) oder None."""
    try:
        w = dbm.meta_lies(con, VORHABEN % int(liste_id))
    except (sqlite3.OperationalError, TypeError, ValueError):
        return None
    if not w:
        return None
    try:
        d = json.loads(w)
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def budget_stand(con, liste_id, jetzt=None, zut=None):
    """Stand einer Liste mit Gold-Budget: dict(budget, ausgegeben, frei, ueber) in Kupfer, oder None ohne Budget. ausgegeben: was die
    Kaufbelege ihren Zeilen zuteilen (zuteilung, kupfer; auch Zeilen, die inzwischen geloescht sind). Lernen beim Lehrer oder
    Haendler hat keinen Beleg und zaehlt nicht. zut: fertiges Ergebnis von zuteilung()."""
    v = vorhaben(con, liste_id)
    if not v or not v.get("budget"):
        return None
    zut = zuteilung(con, jetzt) if zut is None else zut
    aus = sum(int((zut.get(z[0]) or {}).get("kupfer", 0) or 0) for z in con.execute("SELECT id FROM liste_zeile WHERE liste_id=?", (int(liste_id),)))
    b = int(v["budget"])
    return dict(budget=b, ausgegeben=aus, frei=b - aus, ueber=aus > b)


def budget_export(con, liste_id, jetzt=None, zut=None):
    """Felder fuer den Eintrag der Liste im Listenblock von Daten.lua (addon_export.listen): {budget, ausgegeben} in Kupfer; leer ohne
    Gold-Budget. GrobListen.lua zeigt damit "Budget · ausgegeben · frei", die AH-Kaufansicht kann denselben Stand zeigen (O11)."""
    s = budget_stand(con, liste_id, jetzt, zut)
    return {} if s is None else dict(budget=s["budget"], ausgegeben=s["ausgegeben"])
