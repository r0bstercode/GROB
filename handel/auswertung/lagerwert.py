"""Lagerwert (S7, doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md Abschnitt 6c): die eine Rechnung fuer die Kachel der
Lagerseite, die Kennzahl oben auf der Uebersicht, den Kopf-Abschnitt in Daten.lua und die Tabelle lagerwert_tag.

Rechnung je Item (posten_wert, wie seit UX5 auf der Lagerseite):
  Menge       alles laut der geltenden Bestandsaufnahme je Charakter (eigene Erfassung oder Syndicator, bestandswahl), handelbar
              heisst: nicht gebunden oder in einer laufenden Auktion. Gebundenes zaehlt nicht zum Lagerwert.
  Preis       Normalpreis N der Marktquelle, ohne ihn der Haendlerpreis H; ohne beides kein Wert.
  Wert        Menge mal Preis; frei: die freie Menge (Lagerliste: ohne Reserviertes fuer Versorgung, Listen, Festlegungen) mal Preis.
Summe (summe): Lagerwert = alle handelbaren Posten, davon frei = Posten mit freier Menge, reserviert, in Auktion.

Taeglich (halte_fest, vom Dienst bei jeder neuen Datenlage): eine Zeile je Kalendertag in lagerwert_tag, der letzte Stand des Tages
gewinnt (wie beim Gold: Wert am Tagesende, heute bisher).
Rueckwirkend (nachfuellen): Fuer Tage vor dem ersten Eintrag, an denen es schon Bestandsaufnahmen gab, rechnet es den Wert mit dem
Wissensstand am Tagesende (Bestand bestandswahl bis, Preise lager.Markt bis). Reservierungen kennt die Datenbank nur heute, darum
bleibt "frei" an nachgefuellten Tagen leer. Kennzeichen quelle = 'nachgefuellt'.
"""

import datetime
import sqlite3
import time

from . import bestandswahl

SPALTEN = "tag, wert, frei, preisstand, posten, zeit, quelle"


def orte_alle(con, bis=None):
    """Geltende Aufnahme je Charakter (eigene Erfassung oder Syndicator, bestandswahl), mit laufenden Auktionen und Gebundenem:
    (item, handelbar) -> {(charakter, ort): menge}. bis: Wissensstand (nur Aufnahmen, die bis dahin bekannt waren)."""
    aus = {}
    for z in con.execute("SELECT b.item, b.menge, b.ort, a.charakter, COALESCE(b.gebunden,0) g FROM bestand b JOIN bestand_aufnahme a ON a.id=b.aufnahme_id "
                         "WHERE a.id IN " + bestandswahl.id_liste(con, bis)):
        o = aus.setdefault((z["item"], z["ort"] == "auktion" or not z["g"]), {})
        k = (z["charakter"], z["ort"])
        o[k] = o.get(k, 0) + z["menge"]
    return aus


def posten_wert(handelbar, p, orte, m):
    """Mengen, Preis und Werte eines Items (Modulkopf). p: Posten der Lagerliste oder None; orte: {(charakter, ort): menge};
    m: Marktzeile. Gibt dict(menge, frei, reserviert, in_auktion, preis, wert, wert_frei, wert_res) zurueck (Werte None ohne Preis)."""
    menge = sum(orte.values())
    in_auktion = sum(n for (_, ort), n in orte.items() if ort == "auktion")
    if p:
        reserviert = p.get("reserviert", 0)
        frei = p.get("gesamt", p["menge"]) - reserviert
        menge = max(menge, p.get("gesamt", p["menge"]) + in_auktion)
    else:
        reserviert, frei = 0, 0
    preis = (m.get("N") or m.get("H") or None) if handelbar else None
    return dict(menge=menge, frei=frei, reserviert=reserviert, in_auktion=in_auktion, preis=preis,
                wert=menge * preis if preis else None, wert_frei=frei * preis if preis else None, wert_res=reserviert * preis if preis else None)


def summe(bestand):
    """Kennzahlen aus Zeilen mit den Feldern von posten_wert und handelbar: dict(wert, frei, reserviert, in_auktion, posten,
    posten_frei, posten_res). Dieselbe Summe zeigt die Kachel der Lagerseite."""
    handelbar = [x for x in bestand if x["handelbar"]]
    frei = [x for x in handelbar if x["frei"] > 0]
    res = [x for x in handelbar if x["reserviert"] > 0]
    return dict(wert=sum(x["wert"] or 0 for x in handelbar), frei=sum(x["wert_frei"] or 0 for x in frei), reserviert=sum(x["wert_res"] or 0 for x in res),
                in_auktion=sum(x["in_auktion"] * (x["preis"] or 0) for x in handelbar), posten=len(handelbar), posten_frei=len(frei), posten_res=len(res))


def zeilen(markt, posten, orte):
    """Je (item, handelbar) eine Zeile mit posten_wert, item und handelbar (die Daten der Lagerseite ohne ihre Zusatzspalten)."""
    je_posten = {p["item"]: p for p in posten or ()}
    aus = []
    for item, handelbar in sorted(set(orte) | {(i, True) for i in je_posten}, key=lambda k: (k[0], not k[1])):
        p = je_posten.get(item) if handelbar else None
        o = orte.get((item, handelbar)) or (dict(p["orte"]) if p else {})
        m = markt.zeile(item) if markt is not None else {}
        z = posten_wert(handelbar, p, o, m)
        z.update(item=item, handelbar=handelbar)
        aus.append(z)
    return aus


def berechne(con, konfig, jetzt, lagerdaten=None):
    """Der Lagerwert jetzt: summe(...) und preisstand (Zeit des Marktstands). lagerdaten: (markt, posten) aus lager.lagerliste,
    wenn schon gerechnet. Ohne Bestand: wert 0, posten 0."""
    from . import lager
    markt, posten = lagerdaten if lagerdaten is not None else lager.lagerliste(con, konfig, jetzt)
    s = summe(zeilen(markt, posten, orte_alle(con)))
    s["preisstand"] = markt.zeit.get("min") if markt is not None else None
    return s


# ---------------------------------------------------------------------------
# Tageswerte
# ---------------------------------------------------------------------------

def tag_text(t):
    return datetime.date.fromtimestamp(t).isoformat()


def tage(con, von_tag=None):
    """Gespeicherte Tageswerte: {'JJJJ-MM-TT': dict(tag, wert, frei, preisstand, posten, zeit, quelle)}. Ohne Tabelle (Datenbank, die
    noch kein neuer Sammler geoeffnet hat): {}."""
    try:
        if von_tag:
            zz = con.execute("SELECT %s FROM lagerwert_tag WHERE tag>=? ORDER BY tag" % SPALTEN, (von_tag,))
        else:
            zz = con.execute("SELECT %s FROM lagerwert_tag ORDER BY tag" % SPALTEN)
        return {z["tag"]: dict(z) for z in zz}
    except sqlite3.OperationalError:
        return {}


def schreibe_tag(con, tag, wert, frei, preisstand, posten, zeit, quelle="laufend"):
    """Eine Zeile je Tag; ein spaeterer Stand desselben Tages ersetzt den frueheren."""
    con.execute("INSERT INTO lagerwert_tag (tag, wert, frei, preisstand, posten, zeit, quelle) VALUES (?,?,?,?,?,?,?) "
                "ON CONFLICT(tag) DO UPDATE SET wert=excluded.wert, frei=excluded.frei, preisstand=excluded.preisstand, posten=excluded.posten, "
                "zeit=excluded.zeit, quelle=excluded.quelle", (tag, int(wert), None if frei is None else int(frei), preisstand, posten, zeit, quelle))


def halte_fest(con, konfig, jetzt, lagerdaten=None):
    """Den heutigen Lagerwert in lagerwert_tag schreiben (Dienst, bei neuer Datenlage). Ohne Bestandsaufnahme nichts.
    Gibt das summe-dict zurueck oder None."""
    if bestandswahl.juengster_lagerstand(con) is None:
        return None
    s = berechne(con, konfig, jetzt, lagerdaten)
    with con:
        schreibe_tag(con, tag_text(jetzt), s["wert"], s["frei"], s["preisstand"], s["posten"], jetzt)
    return s


def _tagesgrenzen(d):
    von = int(time.mktime(d.timetuple()))
    return von, int(time.mktime((d + datetime.timedelta(days=1)).timetuple()))


def wert_bis(con, konfig, bis):
    """Lagerwert mit dem Wissensstand bis (Bestand und Preise, die das Programm bis dahin kannte); frei bleibt unbekannt (None).
    Gibt dict(wert, frei, posten, preisstand) zurueck oder None, wenn es bis dahin keine Bestandsaufnahme gab."""
    from . import lager
    if not bestandswahl.aktuelle_ids(con, bis):
        return None
    markt = lager.Markt(con, konfig, bis=bis, jetzt=bis)
    s = summe(zeilen(markt, [], orte_alle(con, bis)))
    return dict(wert=s["wert"], frei=None, posten=s["posten"], preisstand=markt.zeit.get("min"))


def nachfuellen(con, konfig, jetzt, hoechstens=60):
    """Rueckwirkend: Tage vor heute ohne Eintrag, ab dem Tag der ersten Bestandsaufnahme, hoechstens die letzten `hoechstens` Tage.
    Schreibt je Tag eine Zeile mit quelle 'nachgefuellt'. Gibt die geschriebenen Tage zurueck. Mehrfach aufrufbar ohne Folgen."""
    try:
        erste = con.execute("SELECT MIN(bekannt_seit) FROM bestand_aufnahme WHERE quelle IN ('eigen','syndicator')").fetchone()[0]
    except sqlite3.OperationalError:
        return []
    if not erste:
        return []
    heute = datetime.date.fromtimestamp(jetzt)
    d = max(datetime.date.fromtimestamp(erste), heute - datetime.timedelta(days=hoechstens))
    da = tage(con)
    neu = []
    while d < heute:
        tag = d.isoformat()
        if tag not in da:
            _, bis = _tagesgrenzen(d)
            w = wert_bis(con, konfig, bis - 1)
            if w is not None:
                with con:
                    schreibe_tag(con, tag, w["wert"], None, w["preisstand"], w["posten"], jetzt, "nachgefuellt")
                neu.append(tag)
        d += datetime.timedelta(days=1)
    return neu


def verlauf(con, jetzt, tage_zahl, heute_wert=None):
    """Lagerwert je Tag der letzten tage_zahl Tage (heute zuletzt): [(datum, wert oder None)]. heute_wert: der live gerechnete
    Wert fuer heute (sonst der gespeicherte)."""
    heute = datetime.date.fromtimestamp(jetzt)
    erster = heute - datetime.timedelta(days=tage_zahl - 1)
    da = tage(con, erster.isoformat())
    aus = []
    for i in range(tage_zahl):
        d = erster + datetime.timedelta(days=i)
        w = (da.get(d.isoformat()) or {}).get("wert")
        if d == heute and heute_wert is not None:
            w = heute_wert
        aus.append((d, w))
    return aus


def gestern(con, jetzt):
    """Der gespeicherte Lagerwert von gestern (dict wie tage) oder None."""
    tag = (datetime.date.fromtimestamp(jetzt) - datetime.timedelta(days=1)).isoformat()
    return tage(con, tag).get(tag)
