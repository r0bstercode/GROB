"""GROB-Export Welle 4: Markt › Suche (doku\\Paritaet.md, Zeile "Markt › Suche"; Seite /markt?r=suche in fenster\\marktansicht.py).

Ein Abschnitt "marktSuche" fuer die Itemsuche im GROB-Fenster (addon\\RobsHandel\\GrobMarkt.lua): je Item, das Rob betrifft, der Preis
jetzt, der Normalpreis, "gegen 14 Tage" wie auf der Seite und ein Mini-Verlauf ueber 14 Tage. Ganzes AH gibt es im Spiel nicht.

Welche Items (hoechstens MAX_ITEMS, in dieser Rangfolge; je Item zaehlt der erste Grund):
  liste    Zeilen offener Listen (Kaufen, Vorrat, Wagen ...)
  beob     beobachtete Items (Tabelle beobachtung)
  lager    eigener Bestand (kontext posten), wertvollste zuerst
  auftrag  Empfehlungen der letzten AUFTRAG_TAGE Tage (Tabelle empfehlung), juengste zuerst
Items ohne jeden Preis (kein Verlauf, kein Angebot, kein Normalpreis) fallen weg.

Abschnitt: dict(ab, bis, stand, items={item_id: eintrag}). ab/bis: erster und letzter Tag des Verlaufs ("JJJJ-MM-TT", bis = heute),
stand: Quellzeit des juengsten Marktstands (0: keiner). Eintrag mit kurzen Schluesseln (fehlt, wenn unbekannt):
  r     Verlauf: TAGE Zahlen zur Basis 36, mit "," getrennt, aeltester Tag zuerst, leer = kein Wert an diesem Tag. Ein Tageswert ist
        der Median der stuendlichen Mindestpreise (oeff_preis, Aufloesung h, Regel wie marktansicht.mitten), auf STELLEN gueltige
        Stellen gerundet (Kupfer). Das ist der billigste Stueckpreis des oeffentlichen Marktstands je Stunde, kein Verkaufspreis.
  rn    Zahl der Stundenstaende von heute (letzter Tag in r), nur wenn heute einen Wert hat und weniger als 24 Stundenstaende:
        damit zeigt das Addon heute als Teiltag ("2 von 24 Std."). Fehlt: heute voll oder ohne Wert.
  p     Preis jetzt: billigstes Angebot im juengsten Marktstand (Kupfer je Stueck)
  n     Normalpreis (lager.Markt N, wie tooltip[id].n)
  g     gegen 14 Tage in ganzen Prozent: Preis jetzt gegen die Mitte der letzten Tage ohne heute (marktansicht.mitten), erst ab
        vorratskauf.MIN_TAGE Tagen Verlauf (wie die Seite)
  l     Preislage nach den Schwellen der Versorgung: "guenstig" oder "teuer" (normal fehlt)
  v     verkauft je Tag laut Anbieter (Modell, geschaetzt), eine Nachkommastelle
  a     angebotene Stueck im juengsten Marktstand
  k     warum das Item dabei ist: liste | beob | auftrag | lager
  b     eigener Bestand gesamt: alle Charaktere, Taschen, Bank und Post laut letzter Aufnahme, ohne laufende Auktionen
        (versorgung.bestand_alle, wie auftraege.bestand); fehlt bei 0
  c     Kategorie: Itemklasse des Spiels (TSM class_id = classID: 0 Verbrauchsgut, 7 Handwerkswaren ...; Namen wie lagerseiten.KATEGORIE)
  name  Name als Rueckfall fuer die Suche, solange der Client den Namen nicht kennt (angezeigt wird der Name des Clients)
"""

import bisect
import datetime
import statistics
import time

TAGE = 14
MAX_ITEMS = 250
AUFTRAG_TAGE = 3
STELLEN = 3                      # gueltige Stellen der Tageswerte (fuer die Linie und Min/Max reicht das)
NAME_LAENGE = 40
BUDGET = {"marktSuche": 60000}

_ZIFFERN = "0123456789abcdefghijklmnopqrstuvwxyz"


def b36(n):
    """Nicht negative ganze Zahl zur Basis 36 (Lua: tonumber(s, 36))."""
    n = int(n)
    if n <= 0:
        return "0"
    s = ""
    while n:
        n, r = divmod(n, 36)
        s = _ZIFFERN[r] + s
    return s


def gerundet(x, stellen=STELLEN):
    """Auf `stellen` gueltige Stellen gerundet, als ganze Zahl (Kupfer)."""
    x = int(round(x))
    if x <= 0:
        return 0
    teiler = 10 ** max(0, len(str(x)) - stellen)
    return int(round(x / teiler)) * teiler


def verlauf_text(werte):
    """[Kupfer oder None] -> "a1,,b2,..." (leer = kein Wert)."""
    return ",".join("" if w is None else b36(gerundet(w)) for w in werte)


def _grenzen(jetzt):
    """Tagesgrenzen in Ortszeit (wie marktansicht.mitten): TAGE + 1 Zeitpunkte, der letzte ist morgen 0 Uhr; dazu erster und letzter Tag."""
    heute = datetime.date.fromtimestamp(jetzt)
    tage = [heute - datetime.timedelta(days=TAGE - 1 - i) for i in range(TAGE + 1)]
    return [int(time.mktime(t.timetuple())) for t in tage], tage[0], heute


def tagesreihen(con, markt_id, nummern, jetzt):
    """item_id -> [TAGE Tageswerte oder None]: Median der stuendlichen Mindestpreise je Tag, aeltester Tag zuerst."""
    return {nr: [statistics.median(t) if t else None for t in tage] for nr, tage in stundenwerte(con, markt_id, nummern, jetzt).items()}


def stundenwerte(con, markt_id, nummern, jetzt):
    """item_id -> [TAGE Listen der stuendlichen Mindestpreise], aeltester Tag zuerst (leere Liste = kein Stundenstand)."""
    grenzen, _, _ = _grenzen(jetzt)
    werte = {}
    sql = ("SELECT item_id, zeit, min_unit FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND min_unit IS NOT NULL AND zeit>=? AND zeit<?"
           " AND item_id IN (%s)")
    nummern = sorted(nummern)
    for i in range(0, len(nummern), 400):
        teil = nummern[i:i + 400]
        for nr, zeit, preis in con.execute(sql % ",".join("?" * len(teil)), [markt_id, grenzen[0], grenzen[-1]] + teil):
            j = bisect.bisect_right(grenzen, zeit) - 1
            if 0 <= j < TAGE:
                werte.setdefault(nr, {}).setdefault(j, []).append(preis)
    return {nr: [t.get(j, []) for j in range(TAGE)] for nr, t in werte.items()}


def kandidaten(con, jetzt, posten):
    """[(item_id, grund)] in der Rangfolge liste, beob, lager, auftrag, ohne Doppelte, hoechstens MAX_ITEMS."""
    from handel import addon_export as ae
    aus, gesehen = [], set()

    def nimm(schluessel, grund):
        nr = ae._nummer(str(schluessel or ""))
        if nr is not None and nr > 0 and nr not in gesehen and len(aus) < MAX_ITEMS:
            gesehen.add(nr)
            aus.append((nr, grund))

    def aus_sql(grund, sql, werte=()):
        try:
            for z in con.execute(sql, werte):
                nimm(z[0], grund)
        except Exception:
            pass                  # Datenbank ohne diese Tabelle: nur dieser Grund fehlt

    aus_sql("liste", "SELECT z.item FROM liste_zeile z JOIN liste l ON l.id=z.liste_id WHERE z.geloescht IS NULL AND l.geloescht IS NULL "
                     "AND l.erledigt IS NULL GROUP BY z.item ORDER BY MIN(z.id)")
    aus_sql("beob", "SELECT item FROM beobachtung WHERE entfernt_seit IS NULL GROUP BY item ORDER BY MIN(bekannt_seit)")
    lager = sorted((p for p in posten or () if isinstance(p, dict)),
                   key=lambda p: -(ae._zahl(p.get("N")) * ae._zahl(p.get("gesamt", p.get("menge")))))
    for p in lager:
        nimm(p.get("item"), "lager")
    aus_sql("auftrag", "SELECT item FROM empfehlung WHERE zuletzt>=? GROUP BY item ORDER BY MAX(zuletzt) DESC", (jetzt - AUFTRAG_TAGE * 86400,))
    return aus


def _name(x, markt, nr):
    name = x.get("name")
    if (not name or str(name).startswith("Item ")) and markt is not None:
        try:
            name = markt.zeile("i:%d" % nr).get("name")
        except Exception:
            name = None
    if not name or str(name).startswith(("i:", "Item ")):
        return None
    return str(name)[:NAME_LAENGE]


def _klasse(markt, nr):
    """Itemklasse (classID) aus der Itemtabelle (lager.Markt), None ohne Angabe."""
    if markt is None:
        return None
    try:
        k = markt.zeile("i:%d" % nr).get("klasse")
    except Exception:
        return None
    return k if isinstance(k, int) and not isinstance(k, bool) and k >= 0 else None


def abschnitte(con, konfig, jetzt, kontext):
    from handel import addon_export as ae
    from handel.auswertung import marktdaten, vorratskauf
    from handel.fenster import marktansicht
    kontext = kontext or {}
    liste = kandidaten(con, jetzt, kontext.get("posten"))
    if not liste:
        return {}
    markt = kontext.get("markt")
    nummern = [nr for nr, _ in liste]
    u, reihen, stunden, mi, stand = {}, {}, {}, {}, 0
    m = marktdaten.markt(con, konfig)
    if m is not None:
        s = marktdaten.letzter_stand(con, m)
        stand = int(s["quellzeit"]) if s is not None else 0
        if stand:
            alle = marktdaten.uebersicht(con, m, stand)
            u = {nr: alle[nr] for nr in nummern if nr in alle}
        stunden = stundenwerte(con, m["id"], nummern, jetzt)
        reihen = {nr: [statistics.median(t) if t else None for t in tage] for nr, tage in stunden.items()}
        mi = marktansicht.mitten(con, konfig, m, jetzt, nummern)
    try:
        from handel.auswertung import versorgung
        bestand = {k: ae._zahl(v.get("menge")) for k, v in versorgung.bestand_alle(con, {"i:%d" % nr for nr in nummern}).items()}
    except Exception:
        bestand = {}
    items = {}
    for nr, grund in liste:
        e = {}
        r = reihen.get(nr)
        if r and any(w is not None for w in r):
            e["r"] = verlauf_text(r)
            heute = len(stunden[nr][-1])
            if r[-1] is not None and heute < 24:
                e["rn"] = heute
        x = u.get(nr) or {}
        preis = ae._zahl(x.get("min"))
        if preis > 0:
            e["p"] = preis
        n = 0
        if markt is not None:
            try:
                n = ae._zahl(markt.zeile("i:%d" % nr).get("N"))
            except Exception:
                n = 0
        if n > 0:
            e["n"] = n
        if not e:
            continue
        mitte, tage = mi.get(nr, (None, 0))
        if preis > 0 and mitte and tage >= vorratskauf.MIN_TAGE:
            gegen = preis / mitte - 1
            e["g"] = int(round(gegen * 100))
            wort = marktansicht._lage_wort(gegen, konfig)
            if wort != "normal":
                e["l"] = "guenstig" if wort == "günstig" else "teuer"
        if isinstance(x.get("vpt"), (int, float)):
            e["v"] = round(float(x["vpt"]), 1)
        if ae._zahl(x.get("menge")) > 0:
            e["a"] = ae._zahl(x["menge"])
        e["k"] = grund
        if bestand.get("i:%d" % nr):
            e["b"] = bestand["i:%d" % nr]
        klasse = _klasse(markt, nr)
        if klasse is not None:
            e["c"] = klasse
        name = _name(x, markt, nr)
        if name:
            e["name"] = name
        items[nr] = e
    if not items:
        return {}
    _, ab, bis = _grenzen(jetzt)
    return {"marktSuche": dict(ab=ab.isoformat(), bis=bis.isoformat(), stand=stand, items=items)}
