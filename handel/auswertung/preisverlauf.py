"""Preisverlauf je Tag fuer viele Items auf einmal (S3, doku\\Preisverlauf-Daten-2026-12-03.md): Grundlage der kleinen Preisgraphen
(bausteine.sparkline) in jeder Itemzeile, des grossen Graphen (bausteine.preisgraph) und des Abschnitts preisVerlauf in Daten.lua
(grobexport\\verlauf.py). Hier wird nur gelesen und gerechnet.

Quelle und Definition (dieselbe wie "gegen 14 Tage" auf /markt, die Preislage der Versorgung und der Mini-Verlauf marktSuche):
  Stundenwerte    oeff_preis, Aufloesung h: das billigste Angebot je Stueck (min_unit) jedes oeffentlichen Marktstands. Das ist die
                  blaue Linie "Oeffentlicher Marktverlauf" der Item-Seite.
  normal[i]       Normalpreis des Tags i = Median der Stundenwerte dieses Tags (Ortszeit, Tagesgrenzen wie marktansicht.mitten).
  mindest[i]      Mindestpreis des Tags i = kleinster Stundenwert dieses Tags. Gibt es fuer einen Tag keinen Stundenwert, aber einen
                  Tageswert (Aufloesung d: Tageswert des Anbieters oder nach 90 Tagen verdichtet, min_unit = Tagestief), gilt der fuer
                  mindest; normal bleibt dann leer (aus einem Tagestief laesst sich kein Median machen).
  stunden[i]      Zahl der Stundenwerte des Tags (heute: bisher; weniger als 24 heisst Teiltag).
  Luecken bleiben None. Der letzte Tag ist heute (bisher).
  preis           Preis jetzt: billigstes Angebot im juengsten vollstaendigen Marktstand (wie marktdaten.uebersicht, also die Spalte
                  "Preis" auf /markt); fehlt das Item darin, None. Der Aufrufer kann eigene Preise uebergeben (preise=).
  mitte, mitte_tage  Median der Tagesmediane ueber die letzten [versorgung] vergleich_tage Tage ohne heute und die Zahl der Tage
                  mit Werten (genau marktansicht.mitten).
  abstand, lage   preis / mitte - 1; lage "günstig" ab guenstig_unter darunter, "teuer" ab teuer_ueber darueber, sonst "normal",
                  erst ab vorratskauf.MIN_TAGE Tagen (sonst None = zu wenig Daten). Schwellen aus [versorgung] wie
                  vorratskauf.preislage und marktansicht._lage_wort.

Warum nicht der Normalpreis N (lager.Markt / marktquelle): N ist ein Wert ueber 14 bzw. 60 Tage zum Zeitpunkt jetzt, keine
Tagesreihe; die TSM-Preisdatei hat keinen Tagesverlauf fuer alle Items, und eigene Scans gibt es nur fuer wenige Items und Stunden.
Die oeffentlichen Stundenwerte gibt es fuer jedes Item im AH, stuendlich, seit dem ersten Sammeln (Robs Daten: ab 13.11.2026).

Geschwindigkeit: je Item-Menge eine Abfrage der Stundenwerte (in Teilen zu 400 Items; ab 1.000 Items ein Lauf ueber den Zeitindex)
und eine fuer den juengsten Stand. Zwischengespeichert je Datenbank, Markt, Tag und Marktstand (wie marktansicht.mitten), darin je
Zeitraum (14 und 30 Tage nebeneinander; 14 Tage werden aus 30 geschnitten). Der Dienst waermt den Speicher nach einem neuen
Marktstand fuer 14 Tage und alle Items vor (vorwaermen).
"""

import bisect
import datetime
import statistics
import threading
import time

from . import marktdaten

TAGE_KURZ = 14                    # kleiner Graph und Daten.lua
TAGE_LANG = 30                    # grosser Graph: 14 oder 30
LAGEN = ("günstig", "normal", "teuer")
TEIL = 400                        # Items je IN-Liste
GANZ_AB = 1000                    # ab so vielen Items ein Lauf ueber den Zeitindex statt IN-Listen


def lage_wort(abstand, konfig):
    """günstig, teuer oder normal nach den Schwellen der Versorgung (wie vorratskauf.preislage); None ohne abstand."""
    if abstand is None:
        return None
    v = konfig["versorgung"]
    if abstand <= -v["guenstig_unter"]:
        return "günstig"
    if abstand >= v["teuer_ueber"]:
        return "teuer"
    return "normal"


def _grenzen(jetzt, tage):
    """tage + 1 Mitternachten (Ortszeit), die letzte ist morgen 0 Uhr; dazu die Tage selbst (aeltester zuerst, der letzte ist heute)."""
    heute = datetime.date.fromtimestamp(jetzt)
    liste = [heute - datetime.timedelta(days=tage - 1 - i) for i in range(tage + 1)]
    return [int(time.mktime(t.timetuple())) for t in liste], liste[:-1]


def _db_datei(con):
    try:
        return con.execute("PRAGMA database_list").fetchone()[2] or str(id(con))
    except Exception:
        return str(id(con))


# Zwischenspeicher: {(db, markt, tag, vergleich_tage, stand): {tage: {item_id: verlauf}}}. Je Zeitraum ein eigener Speicher; ein
# neuer Tag oder Marktstand (anderer Schluessel) leert alles. Fehlt ein Item fuer 14 Tage, liegt es aber fuer einen laengeren
# Zeitraum vor (Item-Seite mit "30 Tage"), wird es daraus geschnitten (kurz): die letzten Tage, Preis und Mitte sind dieselben.
_SPEICHER = {}
_SPERRE = threading.Lock()
_GEWAERMT = (None, 0)              # (Schluessel, Zahl der Items) des letzten vorwaermen


def _speicher_holen(con, m, jetzt, tage, vergleich, stand, nummern):
    """Der Speicher fuer tage (dict item_id -> verlauf), mit allem aus laengeren Zeitraeumen fuer nummern schon geschnitten."""
    kenn = (_db_datei(con), m["id"], datetime.date.fromtimestamp(jetzt).isoformat(), vergleich, stand)
    with _SPERRE:
        je_tage = _SPEICHER.get(kenn)
        if je_tage is None:
            _SPEICHER.clear()
            je_tage = _SPEICHER[kenn] = {}
        speicher = je_tage.setdefault(tage, {})
        laenger = [je_tage[t] for t in sorted(je_tage) if t > tage]
        if laenger:
            for nr in nummern:
                if nr not in speicher:
                    for sp in laenger:
                        if nr in sp:
                            speicher[nr] = kurz(sp[nr], tage)
                            break
        return speicher


def vorwaermen(con, konfig, jetzt, tage=TAGE_KURZ):
    """Rechnet den Verlauf fuer alle Items mit Stundenwerten im Zeitraum vorab in den Speicher (der Dienst nach einem neuen
    Marktstand), damit der erste Seitenaufruf danach nicht wartet. Rund 2 s fuer 7.500 Items, einmal je Marktstand.
    Gibt die Zahl der Items zurueck; Fehler landen im Protokoll und halten nichts auf."""
    global _GEWAERMT
    try:
        m = marktdaten.markt(con, konfig)
        if m is None:
            return 0
        s = marktdaten.letzter_stand(con, m)
        kenn = (_db_datei(con), m["id"], datetime.date.fromtimestamp(jetzt).isoformat(), int(konfig["versorgung"]["vergleich_tage"]),
                int(s["quellzeit"]) if s is not None else None, int(tage))
        if kenn == _GEWAERMT[0] and kenn[:5] in _SPEICHER:
            return _GEWAERMT[1]                                     # derselbe Stand ist schon gewaermt
        grenzen, _ = _grenzen(jetzt, tage)
        nummern = [z[0] for z in con.execute("SELECT DISTINCT item_id FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND zeit>=? AND zeit<?",
                                             (m["id"], grenzen[0], grenzen[-1]))]
        n = len(tageswerte(con, konfig, jetzt, nummern, tage=tage, m=m))
        _GEWAERMT = (kenn, n)
        return n
    except Exception:
        from .. import protokoll
        protokoll.fehler("Preisverlauf: Speicher nicht vorgewaermt")
        return 0


def _zeilen(con, sql, werte, nummern):
    """Zeilen einer Abfrage mit 'AND item_id IN (...)' am Ende von sql: in Teilen zu TEIL Items, ab GANZ_AB Items ohne IN-Liste
    (ein Lauf ueber den Zeitindex, gefiltert in Python)."""
    if len(nummern) >= GANZ_AB:
        gesucht = set(nummern)
        for z in con.execute(sql, werte):
            if z[0] in gesucht:
                yield z
        return
    for i in range(0, len(nummern), TEIL):
        teil = nummern[i:i + TEIL]
        yield from con.execute(sql + " AND item_id IN (%s)" % ",".join("?" * len(teil)), list(werte) + teil)


def _rechne(con, m, jetzt, nummern, tage, vergleich_tage, stand):
    """item_id -> dict ohne Lage (die haengt an der Konfiguration und an preise=)."""
    n = max(tage, vergleich_tage + 1)
    grenzen, tage_liste = _grenzen(jetzt, n)
    stunden, tagesmin = {}, {}
    sql_h = "SELECT item_id, zeit, min_unit FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND min_unit IS NOT NULL AND zeit>=? AND zeit<?"
    for nr, zeit, preis in _zeilen(con, sql_h, (m["id"], grenzen[0], grenzen[-1]), nummern):
        j = bisect.bisect_right(grenzen, zeit) - 1
        if 0 <= j < n:
            stunden.setdefault(nr, {}).setdefault(j, []).append(preis)
    sql_d = "SELECT item_id, zeit, min_unit FROM oeff_preis WHERE markt_id=? AND aufloesung='d' AND min_unit IS NOT NULL AND zeit>=? AND zeit<?"
    for nr, zeit, preis in _zeilen(con, sql_d, (m["id"], grenzen[0] - 86400, grenzen[-1]), nummern):
        # Tageswerte stehen auf 0 Uhr UTC; ihr Tag ist der Ortstag der Tagesmitte (UTC 12 Uhr).
        j = bisect.bisect_right(grenzen, zeit - zeit % 86400 + 43200) - 1
        if 0 <= j < n:
            tagesmin.setdefault(nr, {})[j] = min(preis, tagesmin.get(nr, {}).get(j, preis))
    preise = {}
    if stand is not None:
        von, bis = marktdaten.stand_fenster(con, m, stand)
        sql_p = ("SELECT item_id, min_unit, zeit FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND zeit>? AND zeit<=? "
                 "AND (herkunft='uebersicht' OR zeit>=?)")
        for nr, preis, _ in sorted(_zeilen(con, sql_p, (m["id"], von, bis, stand - 5), nummern), key=lambda z: z[2]):
            preise[nr] = preis                                  # wie uebersicht: der juengste Punkt des Stands zaehlt
    aus = {}
    erst = n - tage                                             # die ersten Tage dienen nur der Mitte
    for nr in nummern:
        st = stunden.get(nr, {})
        tm = tagesmin.get(nr, {})
        roh = [statistics.median(st[j]) if j in st else None for j in range(n)]
        normal = [None if w is None else int(round(w)) for w in roh]
        mindest = [min(st[j]) if j in st else tm.get(j) for j in range(n)]
        vor = [roh[j] for j in range(n - 1 - vergleich_tage, n - 1) if j >= 0 and roh[j] is not None]
        mitte = int(statistics.median(vor)) if vor else None     # wie marktansicht.mitten (ungerundete Tagesmediane, dann int)
        aus[nr] = dict(tage=tage_liste[erst:], normal=normal[erst:], mindest=mindest[erst:], stunden=[len(st.get(j, ())) for j in range(erst, n)],
                       preis=preise.get(nr), mitte=mitte, mitte_tage=len(vor))
    return aus


def tageswerte(con, konfig, jetzt, nummern, tage=TAGE_LANG, m=None, preise=None):
    """item_id -> Verlauf (dict) fuer jede Nummer in nummern (Grundformen, ganze Zahlen; anderes wird uebergangen):

      tage        [datetime.date] Laenge tage, aeltester zuerst, der letzte ist heute
      normal      [Kupfer oder None] Normalpreis je Tag (Median der Stundenwerte)
      mindest     [Kupfer oder None] Mindestpreis je Tag
      stunden     [Zahl] Stundenwerte je Tag
      preis       Kupfer oder None: Preis jetzt (juengster Marktstand; preis= des Aufrufers geht vor)
      mitte       Kupfer oder None: Median der Tagesmediane der letzten vergleich_tage Tage ohne heute; mitte_tage: Tage mit Werten
      abstand     preis / mitte - 1 oder None
      lage        "günstig" | "normal" | "teuer" | None (unter vorratskauf.MIN_TAGE Tagen oder ohne Preis)

    Ohne oeffentliche Marktdaten: {}. Ein Item ohne jeden Wert hat ueberall None. Die Listen gehoeren dem Aufrufer (Kopien)."""
    from .vorratskauf import MIN_TAGE
    nummern = sorted({x for x in nummern if isinstance(x, int) and not isinstance(x, bool) and x > 0})
    m = m if m is not None else marktdaten.markt(con, konfig)
    if m is None or not nummern:
        return {}
    tage = int(tage)
    vergleich = int(konfig["versorgung"]["vergleich_tage"])
    s = marktdaten.letzter_stand(con, m)
    stand = int(s["quellzeit"]) if s is not None else None
    speicher = _speicher_holen(con, m, jetzt, tage, vergleich, stand, nummern)
    fehlt = [nr for nr in nummern if nr not in speicher]
    if fehlt:
        neu = _rechne(con, m, jetzt, fehlt, tage, vergleich, stand)
        with _SPERRE:
            speicher.update(neu)
    aus = {}
    for nr in nummern:
        v = speicher[nr]
        v = dict(v, tage=list(v["tage"]), normal=list(v["normal"]), mindest=list(v["mindest"]), stunden=list(v["stunden"]))
        if preise is not None and preise.get(nr):
            v["preis"] = preise[nr]
        v["abstand"] = v["preis"] / v["mitte"] - 1 if v["preis"] and v["mitte"] else None
        v["lage"] = lage_wort(v["abstand"], konfig) if v["mitte_tage"] >= MIN_TAGE else None
        aus[nr] = v
    return aus


def kurz(v, tage=TAGE_KURZ):
    """Die letzten tage Tage eines Verlaufs (fuer den kleinen Graphen); preis, mitte und lage bleiben."""
    return dict(v, tage=v["tage"][-tage:], normal=v["normal"][-tage:], mindest=v["mindest"][-tage:], stunden=v["stunden"][-tage:])


def leer(jetzt, tage=TAGE_KURZ):
    """Ein Verlauf ohne Werte (fuer Items ohne oeffentliche Marktdaten): gleiche Form wie tageswerte."""
    _, liste = _grenzen(jetzt, tage)
    return dict(tage=liste, normal=[None] * tage, mindest=[None] * tage, stunden=[0] * tage, preis=None, mitte=None, mitte_tage=0,
                abstand=None, lage=None)
