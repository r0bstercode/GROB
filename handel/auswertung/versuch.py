"""Auswertung eines Ereignisversuchs (Plan 16.3). Ziel ist eine Beobachtung, kein Kauf.

Gruppen, Zeitfenster und Messgroessen stehen vor dem Ereignis in beobachtung.toml fest. Je Item und Stundenstand werden
Auktionszahl, Mindestpreis und aktueller Wert durch den Median desselben Items in der Grundlinie geteilt. Je Gruppe zaehlt
der Median der Aenderung im Vorfenster und im Nachfenster; verglichen wird mit der Gruppe K. Ein Permutationstest ueber die
Items sagt, ob der Unterschied groesser ist als Zufall. Ein Raidstart bleibt ein einzelner Fall.
"""

import random
import time
from statistics import median

MASSE = (("n", "Auktionszahl"), ("min", "Mindestpreis"), ("akt", "aktueller Wert"))
MIN_GRUNDLINIE_TAGE = 4
VERGLEICH = "K"
NOCH_NICHT = "Noch nicht: braucht die TSM-Preisdatei."
NOCH_NICHT_TEXT = "Braucht die TSM-Preisdatei. Der Versuch vergleicht Stundenstände der TSM-App vor und nach dem Ereignis; ohne TSM gibt es nichts auszuwerten."


def _tsm_je_gesehen(con, realm):
    """True, wenn es fuer den Realm je einen Stundenstand der Preisdatei gab (auch einen nicht ausgewerteten)."""
    return con.execute("SELECT 1 FROM stand WHERE tag='AUCTIONDB_NON_COMMODITY_DATA' AND markt=? LIMIT 1", (realm,)).fetchone() is not None


def _tagesbeginn(text, plus_tage=0):
    t = time.strptime(text, "%Y-%m-%d")
    return int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday + plus_tage, 0, 0, 0, 0, 0, -1)))


def _reihe(con, realm, item):
    nr = con.execute("SELECT nr FROM item_schluessel WHERE schluessel=?", (item,)).fetchone()
    if nr is None:
        return []
    return [(z[0], dict(n=z[1], min=z[2], akt=z[3])) for z in con.execute(
        "SELECT s.download_time, p.num_auctions, p.min_buyout, p.mv_recent FROM stand s JOIN preis_stunde p ON p.stand_id=s.id AND p.item_nr=? "
        "WHERE s.tag='AUCTIONDB_NON_COMMODITY_DATA' AND s.markt=? AND s.ausgewertet>0 AND s.abweichend=0 ORDER BY s.download_time", (nr[0], realm))]


def _aenderung(reihe, basis, von, bis, mass):
    """Median von Wert / Grundlinien-Median im Fenster, minus 1. None, wenn Werte fehlen."""
    if not basis.get(mass):
        return None
    werte = [w[mass] / basis[mass] for t, w in reihe if von <= t < bis and w[mass]]
    return median(werte) - 1 if werte else None


def permutationstest(a, b, zuege=2000, saat=20261209):
    """Anteil der zufaelligen Aufteilungen, deren Unterschied der Mediane mindestens so gross ist wie der beobachtete."""
    if len(a) < 2 or len(b) < 2:
        return None
    beobachtet = abs(median(a) - median(b))
    alle = list(a) + list(b)
    zufall = random.Random(saat)
    treffer = 0
    for _ in range(zuege):
        zufall.shuffle(alle)
        if abs(median(alle[:len(a)]) - median(alle[len(a):])) >= beobachtet - 1e-12:
            treffer += 1
    return treffer / zuege


def werte_aus(con, konfig, kopf, jetzt):
    """Wertet einen Versuch aus. kopf: Eintrag aus abfragen.versuche()."""
    realm = konfig["markt"]["realm"]
    aus = dict(kennung=kopf.get("kennung"), titel=kopf.get("titel"), status="", text="", grundlinie_tage=0.0, gruppen={}, vergleich={}, schwankung={}, items=[])
    try:
        ende_grund = _tagesbeginn(kopf["grundlinie_bis"], 1)
        fenster = {"vor": (_tagesbeginn(kopf["vorfenster"][0]), _tagesbeginn(kopf["vorfenster"][1], 1)),
                   "nach": (_tagesbeginn(kopf["nachfenster"][0]), _tagesbeginn(kopf["nachfenster"][1], 1))}
    except (KeyError, TypeError, ValueError, IndexError):
        aus.update(status="fehlerhaft", text="Die Zeitfenster in beobachtung.toml sind nicht lesbar.")
        return aus
    aus["fenster"] = dict(grundlinie_bis=ende_grund, **fenster)
    items = con.execute("SELECT gruppe, item, name FROM beobachtung WHERE versuch=? AND entfernt_seit IS NULL ORDER BY gruppe, name", (kopf.get("kennung"),)).fetchall()
    erster = con.execute("SELECT MIN(download_time) FROM stand WHERE tag='AUCTIONDB_NON_COMMODITY_DATA' AND markt=? AND ausgewertet>0 AND abweichend=0", (realm,)).fetchone()[0]
    if erster is None and items and not _tsm_je_gesehen(con, realm):
        # Rueckblick auf TSM-Staende: ohne einen einzigen Stand gibt es nichts auszuwerten (kein Fehler, TSM ist freiwillig)
        aus.update(status="noch nicht", text=NOCH_NICHT_TEXT)
        return aus
    if erster is None or not items:
        aus.update(status="keine Daten", text="Noch keine Stundenstände oder keine Items in der Beobachtungsliste.")
        return aus
    aus["grundlinie_tage"] = max(0.0, (min(jetzt, ende_grund) - erster) / 86400)
    je_item = {}
    for z in items:
        reihe = _reihe(con, realm, z["item"])
        grund = [w for t, w in reihe if t < ende_grund]
        basis = {m: (median([w[m] for w in grund if w[m]]) if any(w[m] for w in grund) else None) for m, _ in MASSE}
        je_item[z["item"]] = dict(gruppe=z["gruppe"], name=z["name"], reihe=reihe, basis=basis,
                                  aenderung={f: {m: _aenderung(reihe, basis, von, min(bis, jetzt), m) for m, _ in MASSE} for f, (von, bis) in fenster.items()})
    # Zahlen statt Saetze (UX6): je Item die Grundlinie (Median je Messgroesse), der neueste Wert und die Aenderungen je Fenster
    aus["items"] = []
    for schluessel, e in je_item.items():
        letzter = next((w for t, w in reversed(e["reihe"]) if w["min"] or w["n"]), None)
        aus["items"].append(dict(item=schluessel, name=e["name"], gruppe=e["gruppe"], basis=dict(e["basis"]), letzter=dict(letzter) if letzter else None,
                                 aenderung={f: dict(werte) for f, werte in e["aenderung"].items()}))
    for g in sorted({z["gruppe"] for z in items}):
        teil = [e for e in je_item.values() if e["gruppe"] == g]
        aus["gruppen"][g] = dict(items=len(teil), mit_grundlinie=sum(1 for e in teil if e["basis"]["min"]))
        for f in fenster:
            aus["gruppen"][g][f] = {}
            for m, _ in MASSE:
                werte = [e["aenderung"][f][m] for e in teil if e["aenderung"][f][m] is not None]
                aus["gruppen"][g][f][m] = median(werte) if werte else None
    # Uebliche Schwankung: Gruppe K, aufeinanderfolgende Drei-Tage-Bloecke der Grundlinie gegeneinander.
    bloecke = []
    t = erster
    while t + 3 * 86400 <= min(jetzt, ende_grund):
        bloecke.append((t, t + 3 * 86400))
        t += 3 * 86400
    for m, _ in MASSE:
        spruenge = []
        for (a0, a1), (b0, b1) in zip(bloecke, bloecke[1:]):
            werte = []
            for e in je_item.values():
                if e["gruppe"] != VERGLEICH:
                    continue
                a = [w[m] for t_, w in e["reihe"] if a0 <= t_ < a1 and w[m]]
                b = [w[m] for t_, w in e["reihe"] if b0 <= t_ < b1 and w[m]]
                if a and b:
                    werte.append(median(b) / median(a) - 1)
            if werte:
                spruenge.append(abs(median(werte)))
        aus["schwankung"][m] = max(spruenge) if spruenge else None
    for g in aus["gruppen"]:
        if g == VERGLEICH:
            continue
        aus["vergleich"][g] = {}
        for f in fenster:
            aus["vergleich"][g][f] = {}
            for m, _ in MASSE:
                a = [e["aenderung"][f][m] for e in je_item.values() if e["gruppe"] == g and e["aenderung"][f][m] is not None]
                b = [e["aenderung"][f][m] for e in je_item.values() if e["gruppe"] == VERGLEICH and e["aenderung"][f][m] is not None]
                if not a or not b:
                    aus["vergleich"][g][f][m] = None
                    continue
                unterschied = median(a) - median(b)
                schwankung = aus["schwankung"][m]
                aus["vergleich"][g][f][m] = dict(unterschied=unterschied, p=permutationstest(a, b), items=(len(a), len(b)),
                                                 groesser_als_schwankung=(abs(unterschied) > schwankung) if schwankung is not None else None)
    if jetzt < fenster["vor"][0]:
        aus.update(status="Grundlinie läuft", text="Die Grundlinie läuft seit %.1f Tagen (nötig sind mindestens %d). Das Vorfenster beginnt am %s; vorher gibt es nichts auszuwerten." % (
            aus["grundlinie_tage"], MIN_GRUNDLINIE_TAGE, time.strftime("%d.%m.", time.localtime(fenster["vor"][0]))))
    elif aus["grundlinie_tage"] < MIN_GRUNDLINIE_TAGE:
        aus.update(status="Grundlinie zu kurz", text="Die Grundlinie umfasst nur %.1f Tage; nötig sind mindestens %d. Der Versuch lässt sich nicht auswerten." % (
            aus["grundlinie_tage"], MIN_GRUNDLINIE_TAGE))
    else:
        fertig = jetzt >= fenster["nach"][1]
        aus.update(status="abgeschlossen" if fertig else "läuft", text=("Alle Fenster sind durchlaufen." if fertig else "Die Fenster laufen noch; die Zahlen sind vorläufig.")
                   + " Gestützt ist die Hypothese für eine Gruppe nur, wenn ihr Unterschied zur Gruppe K größer ist als die übliche Schwankung und der Permutationstest unter 10 % liegt.")
    return aus


def alle(con, konfig, jetzt):
    from .. import abfragen
    return [werte_aus(con, konfig, kopf, jetzt) for kopf in abfragen.versuche(con)]
