"""Erfolgskontrolle des Investitionsdurchlaufs: Rechnungen festhalten, spaeter am Preisverlauf messen.

halte()        schreibt jede Rechnung des Durchlaufs zum juengsten Marktstand fest (Tabelle inv_rechnung), je Rezept und Marktstand
               genau einmal. Nie nachtraeglich geaendert: Das ist der damalige Wissensstand.
ausgang()      stellt jede festgehaltene Rechnung gegen die spaeteren Stundenpunkte ihres Produkts (24, 48 und 72 Stunden).
verdichtung()  zaehlt je Rezept und je Urteil, wie oft die Rechnung spaeter aufging.

Das ist eine historische Simulation und kein Abschluss: 'aufgegangen' heisst nur, dass der Einkauf sich gerechnet haette, wenn man
zum Median der spaeteren billigsten Angebote (minus ein Kupfer, nach Provision) verkauft haette. Angebotspreise sind keine
Verkaufspreise, und ob die Stueckzahl Abnehmer gefunden haette, weiss diese Rechnung nicht. Echte Kaeufe und Verkaeufe aus der
TSM-Buchhaltung stehen getrennt daneben (buchungen_danach), ohne dass eine Zuordnung geraten wird.

Gezaehlt wird je Rezept und Tag ein Fall (die erste Rechnung des Tages): Stuendliche Rechnungen desselben Tages sind fast
dieselbe Beobachtung und wuerden die Fallzahl nur aufblaehen.
"""

import sqlite3
import statistics
import time

from . import marktdaten, rechnen

FENSTER = (24, 48, 72)          # Stunden nach der Rechnung
NACH = 600                      # Stundenpunkte zaehlen erst ab so vielen Sekunden nach dem Marktstand der Rechnung
MIN_FAELLE = 5                  # darunter heisst die Trefferquote "zu wenig Faelle"
TAGE = 45                       # so weit zurueck wird ausgewertet


def halte(con, konfig, jetzt, m=None):
    """Haelt die Rechnungen des Durchlaufs zum juengsten Marktstand fest. Gibt die Zahl neuer Zeilen zurueck. Braucht eine
    schreibende Verbindung. Ohne gepruefte Marktdaten geschieht nichts (wie bei den Chancen)."""
    from . import investition
    m = m or marktdaten.markt(con, konfig)
    if m is None or not m.get("geprueft"):
        return 0
    s = marktdaten.letzter_stand(con, m)
    if s is None:
        return 0
    d = investition.durchlauf(con, konfig, jetzt, m=m)
    if not d:
        return 0
    tag = time.strftime("%Y-%m-%d", time.localtime(s["quellzeit"]))
    zeilen = [(m["id"], s["quellzeit"], tag, x["zauber"], x["rezept"], x["produkt"]["item_id"], x["n"], x["stueck"], x["kosten"], x["einstand"], x["mindestpreis"],
               x["preis_markt"], x["ueberschuss_markt"], x["ueberschuss_eigen"], x["urteil"], x["status"], 1 if x["geschaetzt"] else 0, x["budget"], investition.METHODE, jetzt)
              for x in d["rezepte"] if x.get("zauber")]
    sql = ("INSERT OR IGNORE INTO inv_rechnung (markt_id, quellzeit, tag, zauber, rezept, produkt_id, n, stueck, kosten, einstand, mindestpreis, preis_markt, ueberschuss, "
           "ueberschuss_eigen, urteil, status, geschaetzt, budget, methode, bekannt_seit) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)")
    for versuch in (1, 2):
        try:
            vorher = con.total_changes
            with con:
                con.executemany(sql, zeilen)
            return con.total_changes - vorher
        except sqlite3.OperationalError:
            if versuch == 2:
                raise
            from ..daten import db as dbm          # eine Datenbank von vor dieser Tabelle: das Schema nachziehen und noch einmal
            dbm.richte_ein(con)
    return 0


def _zeilen(con, m, jetzt, alle):
    try:
        if alle:
            return con.execute("SELECT * FROM inv_rechnung WHERE markt_id=? AND quellzeit>=? ORDER BY quellzeit, id", (m["id"], jetzt - TAGE * 86400)).fetchall()
        return con.execute("SELECT * FROM inv_rechnung WHERE id IN (SELECT MIN(id) FROM inv_rechnung WHERE markt_id=? AND quellzeit>=? GROUP BY zauber, tag) "
                           "ORDER BY quellzeit, id", (m["id"], jetzt - TAGE * 86400)).fetchall()
    except sqlite3.OperationalError:
        return []                                  # Datenbank ohne die Tabelle: noch nichts festgehalten


def ausgang(con, konfig, jetzt, m=None, alle=False):
    """Was aus den festgehaltenen Rechnungen wurde. alle=False: je Rezept und Tag nur die erste Rechnung (ein Fall).

    Je Rechnung dict(... Felder der Tabelle ..., fenster=[dict(stunden, fertig, punkte, anteil, median, ergebnis)], status, ergebnis).
    anteil: Anteil der spaeteren Marktstaende, an denen das billigste Angebot mindestens beim Mindestpreis lag.
    ergebnis: Ueberschuss, haette man alle Stueck zum Median der spaeteren billigsten Angebote minus ein Kupfer verkauft.
    status: 'offen' (noch keine 24 Stunden alt), 'aufgegangen', 'nicht_aufgegangen', 'ohne_daten' (kein spaeterer Preis),
    'ohne_rechnung' (damals kam keine Herstellung zustande).
    """
    m = m or marktdaten.markt(con, konfig)
    if m is None:
        return []
    reihen, aus = {}, []
    for z in _zeilen(con, m, jetzt, alle):
        d = dict(z)
        if not z["mindestpreis"] or not z["stueck"]:
            d.update(fenster=[], status="ohne_rechnung", ergebnis=None, anteil=None)
            aus.append(d)
            continue
        if z["produkt_id"] not in reihen:
            reihen[z["produkt_id"]] = [(p[0], p[1]) for p in con.execute(
                "SELECT zeit, min_unit FROM oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='h' AND min_unit IS NOT NULL AND zeit>=? ORDER BY zeit",
                (m["id"], z["produkt_id"], jetzt - (TAGE + 4) * 86400))]
        fenster, letztes = [], None
        for h in FENSTER:
            bis = z["quellzeit"] + h * 3600
            preise = [p for t, p in reihen[z["produkt_id"]] if z["quellzeit"] + NACH < t <= bis]
            f = dict(stunden=h, fertig=jetzt >= bis, punkte=len(preise), anteil=None, median=None, ergebnis=None)
            if preise:
                f["anteil"] = sum(1 for p in preise if p >= z["mindestpreis"]) / len(preise)
                f["median"] = int(statistics.median(preise))
                f["ergebnis"] = rechnen.netto_aus_brutto(max(0, f["median"] - 1) * z["stueck"]) - z["kosten"]
            fenster.append(f)
            if f["fertig"]:
                letztes = f
        if letztes is None:
            status, ergebnis, anteil = "offen", None, None
        elif not letztes["punkte"]:
            status, ergebnis, anteil = "ohne_daten", None, None
        else:
            ergebnis, anteil = letztes["ergebnis"], letztes["anteil"]
            status = "aufgegangen" if ergebnis > 0 else "nicht_aufgegangen"
        d.update(fenster=fenster, status_damals=z["status"], status=status, ergebnis=ergebnis, anteil=anteil)
        aus.append(d)
    return aus


def _leer():
    return dict(faelle=0, aufgegangen=0, nicht=0, offen=0, ohne_daten=0)


def verdichtung(con, konfig, jetzt, m=None, faelle=None):
    """Zaehlt die Faelle (Rezept und Tag) nach ihrem Ausgang.

    Gibt dict(je_rezept={zauber: {urteil: zaehler, 'seit': erste Quellzeit}}, je_urteil={urteil: zaehler}, faelle=n) zurueck.
    zaehler: dict(faelle, aufgegangen, nicht, offen, ohne_daten); 'faelle' sind die entschiedenen (aufgegangen + nicht).
    """
    faelle = ausgang(con, konfig, jetzt, m) if faelle is None else faelle
    je_rezept, je_urteil = {}, {}
    for a in faelle:
        r = je_rezept.setdefault(a["zauber"], dict(seit=a["quellzeit"]))
        r["seit"] = min(r["seit"], a["quellzeit"])
        if a["status"] == "ohne_rechnung":
            continue
        for ziel in (r.setdefault(a["urteil"], _leer()), je_urteil.setdefault(a["urteil"], _leer())):
            if a["status"] == "aufgegangen":
                ziel["aufgegangen"] += 1
                ziel["faelle"] += 1
            elif a["status"] == "nicht_aufgegangen":
                ziel["nicht"] += 1
                ziel["faelle"] += 1
            elif a["status"] == "offen":
                ziel["offen"] += 1
            else:
                ziel["ohne_daten"] += 1
    return dict(je_rezept=je_rezept, je_urteil=je_urteil, faelle=len(faelle))


def bilanz_text(z):
    """Die eine Zeile fuer die Karte: wie oft 'geht auf' fuer dieses Rezept spaeter aufging."""
    if not z or not (z["faelle"] or z["offen"]):
        return "Bisher keine frühere Rechnung „geht auf“ für dieses Rezept."
    offen = (", %d noch keine 24 Stunden alt" % z["offen"]) if z["offen"] else ""
    if z["faelle"] < MIN_FAELLE:
        return "Zu wenig Fälle für eine Trefferquote: bisher %d entschiedene Rechnung%s „geht auf“, davon %d aufgegangen%s." % (
            z["faelle"], "" if z["faelle"] == 1 else "en", z["aufgegangen"], offen)
    return "Bisher %d Rechnungen „geht auf“, davon %d später aufgegangen (%d %%)%s." % (z["faelle"], z["aufgegangen"], round(100 * z["aufgegangen"] / z["faelle"]), offen)


def buchungen_danach(con, produkt_id, zutaten_ids, seit):
    """Was Rob laut TSM-Buchhaltung seit einem Zeitpunkt wirklich getan hat: Kaeufe der Zutaten am AH und Verkaeufe des Produkts.
    Nur Fakten; ob ein Kauf zu einer bestimmten Rechnung gehoert, wird nicht geraten."""
    def summe(art, ids):
        stueck = kupfer = buchungen = 0
        for i in ids:
            for z in con.execute("SELECT quantity, price FROM buchung WHERE art=? AND source='Auction' AND fehlt_seit IS NULL AND (item=? OR item LIKE ?) AND time>?",
                                 (art, "i:%d" % i, "i:%d::%%" % i, seit)):
                stueck += z[0]
                kupfer += z[0] * z[1]
                buchungen += 1
        return dict(buchungen=buchungen, stueck=stueck, kupfer=kupfer)
    try:
        return dict(seit=seit, kaeufe=summe("kauf", zutaten_ids), verkaeufe=summe("verkauf", [produkt_id]))
    except sqlite3.OperationalError:
        return None
