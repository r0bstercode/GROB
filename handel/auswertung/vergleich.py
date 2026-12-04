"""Marktvergleich: Wiederholt sich eine Bewegung unseres Markts in den Vergleichsmaerkten? Keine Prognose, keine
Wahrscheinlichkeit, keine Empfehlung. Alle Realms oeffnen Raids am selben Tag: Der Vergleich zeigt Wiederholung, keinen Vorlauf.

Preis: billigstes Angebot je Stueck (min_unit) der Stundenpunkte, wie im Rest des Programms. Eigener Markt aus oeff_preis (nur
lesend), Vergleichsmaerkte aus vgl_preis. Fremde Preise gehen nirgends sonst ein.

Regeln (je Item und Markt):
  Wert jetzt      Median der Stundenpreise der 24 Stunden bis zum juengsten Punkt dieses Markts.
  Wert vor 7 T.   Median der Stundenpreise der 24 Stunden, die 7 Tage vor dem juengsten Punkt enden.
  Aenderung 7 T.  Wert jetzt / Wert vor 7 Tagen - 1. Fehlt einer der beiden Werte: keine Angabe.
  Bezug           Die ersten [vergleich] referenz_tage Tage (Standard 7), in denen alle Maerkte Punkte fuer das Item haben:
                  Beginn = spaetester erster Punkt ueber alle Maerkte. Bezugswert = Median der Stundenpreise darin. Der Bezug
                  bleibt fest, wenn spaeter Daten dazukommen.
  normiert        Tageswert (Median der Stundenpreise eines Kalendertags, UTC) / Bezugswert. 1,0 = Bezug.
  seit Bezug      Wert jetzt / Bezugswert - 1.
Befund je Item (eine Bewegung zaehlt ab SCHWELLE = 5 % Aenderung in 7 Tagen, sonst "ruhig"):
  zu wenig Daten  keine eigene Aenderung oder weniger Vergleichsmaerkte mit Aenderung als min(2, eingetragene Maerkte).
  ueberall        jeder Vergleichsmarkt mit Aenderung bewegt sich in dieselbe Richtung wie wir (ruhig zaehlt als Richtung).
  nur bei uns     wir bewegen uns, und kein Vergleichsmarkt bewegt sich in dieselbe Richtung.
  uneinheitlich   alles andere (manche gleich, manche nicht; oder wir ruhig und andere bewegt).
"""

from ..sammler import oeffentlich as oe
from ..sammler import vergleich as sammler

SCHWELLE = 0.05
TAGE_BILD = 30              # so viele Tage zeigen die kleinen Verlaeufe
BEFUNDE = ("überall", "nur bei uns", "uneinheitlich", "zu wenig Daten")


def median(werte):
    w = sorted(x for x in werte if x is not None)
    if not w:
        return None
    n = len(w)
    return w[n // 2] if n % 2 else (w[n // 2 - 1] + w[n // 2]) / 2


def richtung(aenderung):
    if aenderung is None:
        return None
    return 1 if aenderung >= SCHWELLE else (-1 if aenderung <= -SCHWELLE else 0)


def befund(eigen, andere, eingetragen):
    """Ein Wort nach der Regel im Modulkopf. eigen: Aenderung 7 Tage bei uns; andere: Aenderungen der Vergleichsmaerkte (None = keine Angabe)."""
    da = [richtung(a) for a in andere if a is not None]
    if eigen is None or len(da) < min(2, max(1, eingetragen)):
        return "zu wenig Daten"
    r = richtung(eigen)
    if all(x == r for x in da):
        return "überall"
    if r != 0 and not any(x == r for x in da):
        return "nur bei uns"
    return "uneinheitlich"


def kennzahlen(punkte):
    """Preis, Wert jetzt, vor 7 Tagen und Aenderung einer Reihe [(zeit, preis)] (aufsteigend) nach der Regel im Modulkopf."""
    if not punkte:
        return dict(preis=None, zeit=None, jetzt=None, vor7=None, aenderung=None, referenz=None, seit_referenz=None)
    t = punkte[-1][0]
    jetzt = median(p for z, p in punkte if t - 86400 < z <= t)
    vor7 = median(p for z, p in punkte if t - 8 * 86400 < z <= t - 7 * 86400)
    return dict(preis=punkte[-1][1], zeit=t, jetzt=jetzt, vor7=vor7, aenderung=(jetzt / vor7 - 1) if jetzt and vor7 else None,
                referenz=None, seit_referenz=None)


def tageswerte(punkte):
    """{Tagesbeginn UTC: Median der Stundenpreise}."""
    je = {}
    for z, p in punkte:
        je.setdefault(z - z % 86400, []).append(p)
    return {t: median(w) for t, w in je.items()}


def _reihen(con, tabelle, markt_id, ids, ab, extra=""):
    aus = {i: [] for i in ids}
    if not ids:
        return aus
    for z in con.execute("SELECT item_id, zeit, min_unit FROM %s WHERE markt_id=? %s AND zeit>=? AND item_id IN (%s) AND min_unit IS NOT NULL ORDER BY item_id, zeit"
                         % (tabelle, extra, ",".join("?" * len(ids))), [markt_id, ab] + list(ids)):
        aus[z[0]].append((z[1], z[2]))
    return aus


def _erste(con, tabelle, markt_id, ids, extra=""):
    if not ids:
        return {}
    return {z[0]: z[1] for z in con.execute("SELECT item_id, MIN(zeit) FROM %s WHERE markt_id=? %s AND item_id IN (%s) AND min_unit IS NOT NULL GROUP BY item_id"
                                            % (tabelle, extra, ",".join("?" * len(ids))), [markt_id] + list(ids))}


def _bezug(con, tabelle, markt_id, item_id, start, ende, extra=""):
    return median(z[0] for z in con.execute("SELECT min_unit FROM %s WHERE markt_id=? %s AND item_id=? AND zeit>=? AND zeit<? AND min_unit IS NOT NULL"
                                            % (tabelle, extra), (markt_id, item_id, start, ende)))


def auswerten(con, konfig, jetzt):
    """Alles fuer die Seite: dict(maerkte, eigen, items, seit, letzter_import, korb, nicht_gefunden). Je Item: item_id, name,
    eigen und je_markt {markt_id: Werte}, normiert {markt_id: [(tag, wert)]}, befund."""
    maerkte = [dict(z) for z in con.execute("SELECT * FROM vgl_markt ORDER BY id")]
    eingetragen = {str(m["schluessel"]): m for m in konfig["vergleich"]["maerkte"]}
    maerkte = [m for m in maerkte if m["schluessel"] in eingetragen] or maerkte
    for m in maerkte:
        m["kurz"] = (eingetragen.get(m["schluessel"]) or {}).get("name") or m["kurz"] or m["kennung"]
    ids, fehlt = sammler.korb(con, konfig)
    eigen = oe.markt_lokal(con, konfig)
    ref_tage = int(konfig["vergleich"]["referenz_tage"])
    ab = jetzt - (TAGE_BILD + 8) * 86400
    quellen = [("eigen", "oeff_preis", eigen["id"] if eigen else None, "AND aufloesung='h'")] + [(m["id"], "vgl_preis", m["id"], "") for m in maerkte]
    reihen, erste = {}, {}
    for schluessel, tabelle, mid, extra in quellen:
        if mid is None:
            reihen[schluessel], erste[schluessel] = {i: [] for i in ids}, {}
            continue
        reihen[schluessel] = _reihen(con, tabelle, mid, ids, ab, extra)
        erste[schluessel] = _erste(con, tabelle, mid, ids, extra)
    namen = {}
    if ids:
        for z in con.execute("SELECT item_id, name FROM oeff_item WHERE item_id IN (%s)" % ",".join("?" * len(ids)), ids):
            namen[z[0]] = z[1]
    tage = [t - t % 86400 for t in range(jetzt - (TAGE_BILD - 1) * 86400, jetzt + 1, 86400)]
    items = []
    for i in ids:
        x = dict(item_id=i, schluessel="i:%d" % i, name=namen.get(i), je_markt={}, normiert={}, bezug_von=None)
        starts = [erste[s].get(i) for s, _, _, _ in quellen]
        start = max(starts) if starts and all(starts) else None
        x["bezug_von"] = start
        for schluessel, tabelle, mid, extra in quellen:
            w = kennzahlen(reihen[schluessel][i])
            if start is not None and mid is not None:
                w["referenz"] = _bezug(con, tabelle, mid, i, start, start + ref_tage * 86400, extra)
                if w["referenz"] and w["jetzt"]:
                    w["seit_referenz"] = w["jetzt"] / w["referenz"] - 1
            tw = tageswerte(reihen[schluessel][i])
            x["normiert"][schluessel] = [(t, (tw[t] / w["referenz"]) if w["referenz"] and tw.get(t) else None) for t in tage]
            x["je_markt"][schluessel] = w
        x["eigen"] = x["je_markt"]["eigen"]
        x["befund"] = befund(x["eigen"]["aenderung"], [x["je_markt"][m["id"]]["aenderung"] for m in maerkte], len(maerkte))
        items.append(x)
    seit = con.execute("SELECT MIN(zeit) FROM vgl_preis").fetchone()[0]
    letzter = con.execute("SELECT MAX(ende) FROM vgl_lauf WHERE ende IS NOT NULL").fetchone()[0]
    letzter_korb = con.execute("SELECT MAX(bekannt_seit) FROM vgl_stand").fetchone()[0]
    return dict(maerkte=maerkte, eigen=eigen, items=items, seit=seit, letzter_import=letzter, letzter_korb=letzter_korb, korb=len(ids),
                nicht_gefunden=fehlt, referenz_tage=ref_tage, tage=tage, nachladen=nachladen(con, maerkte, ids, jetzt))


def nachladen(con, maerkte, ids, jetzt):
    """Stand des Nachladens je Markt (vgl_schlange): {markt_id: dict(erfolg (letzter Erfolg irgendeines Items), ruht (Items nach
    5 Fehlern in der Pause), wieder (wann das erste davon wieder versucht wird), items {item_id: dict(erfolg, ruht, fehler)})}."""
    aus = {}
    for m in maerkte:
        d = dict(erfolg=None, ruht=0, wieder=None, items={})
        try:
            zeilen = con.execute("SELECT * FROM vgl_schlange WHERE markt_id=?", (m["id"],)).fetchall()
        except Exception:
            zeilen = []
        for z in zeilen:
            if ids and z["item_id"] not in ids:
                continue
            ruht = sammler.ruht(z, jetzt)
            erfolg = z["erfolg"] if "erfolg" in z.keys() else None
            d["items"][z["item_id"]] = dict(erfolg=erfolg, ruht=ruht, fehler=z["fehler"])
            if erfolg and (d["erfolg"] is None or erfolg > d["erfolg"]):
                d["erfolg"] = erfolg
            if ruht:
                d["ruht"] += 1
                w = z["fehler_zeit"] + sammler.WIEDER_NACH
                d["wieder"] = w if d["wieder"] is None else min(d["wieder"], w)
        aus[m["id"]] = d
    return aus
