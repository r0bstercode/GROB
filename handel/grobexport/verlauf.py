"""GROB-Export S3: Preisverlauf der letzten 14 Tage je Item fuer die kleinen Preisgraphen im Spiel (doku\\Preisverlauf-Daten-2026-12-03.md).

Ein freiwilliger Abschnitt "preisVerlauf" (schema und addon_ab bleiben). Rechnung: auswertung.preisverlauf.tageswerte, dieselbe wie die
Preisgraphen der Seite (bausteine.sparkline/preisgraph) und "gegen 14 Tage" auf /markt.

Welche Items (hoechstens MAX_ITEMS, in dieser Rangfolge; ohne jeden Tageswert fallen sie weg):
  dieselben Quellen wie marktSuche (grobexport.markt.kandidaten: Listen, Beobachtung, Lager, Empfehlungen der letzten Tage), aber
  ohne dessen Deckel von 250 und dazu der Einkaufszettel der Versorgung (kontext zettel). Damit hat jedes Item, das in einer Itemzeile
  des GROB-Fensters stehen kann, seinen Graphen; marktSuche ist eine Teilmenge (solange MAX_ITEMS nicht greift).

Abschnitt: dict(v, ab, bis, n, stand, items={item_id: text}).
  v      Fassung (1)
  ab/bis erster und letzter Tag ("JJJJ-MM-TT", bis = heute, Ortszeit des Rechners); n = Zahl der Tage (14)
  stand  Quellzeit des juengsten Marktstands (0: keiner)
  items  je Item EINE Zeichenkette mit 7 Feldern, mit "," getrennt (leer = kein Wert):
           1 lage   g guenstig | n normal | t teuer | leer = zu wenig Daten (wie preisverlauf.lage)
           2 gegen  Preis jetzt gegen die Mitte der letzten 14 Tage in ganzen Prozent (z. B. -18), nur mit lage
           3 p      Preis jetzt (billigstes Angebot im juengsten Marktstand), Kupfer, Basis 36, auf 3 gueltige Stellen gerundet
           4 lo     kleinster Wert beider Reihen, Kupfer, Basis 36 (genau)
           5 hi     groesster Wert beider Reihen, Kupfer, Basis 36 (genau)
           6 normal n Zeichen, aeltester Tag zuerst: Normalpreis je Tag, relativ zwischen lo und hi in STUFEN Stufen
                    (Zeichen aus ZEICHEN, Stelle k = lo + k * (hi - lo) / (STUFEN - 1)); "." = Luecke
           7 mindest  ebenso fuer den Mindestpreis je Tag
         Beispiel: "g,-18,15j,12w,1sx,....HCeSzv...,....A7a6..."
Reihenfolge der Items: aufsteigende Nummer (gleicher Datenstand -> gleiche Bytes; keine Uhrzeit im Abschnitt).
"""

TAGE = 14
MAX_ITEMS = 1000
STUFEN = 62
ZEICHEN = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
LUECKE = "."
LAGE_KURZ = {"günstig": "g", "normal": "n", "teuer": "t"}
# Budget: MAX_ITEMS Items zu hoechstens rund 70 Bytes (sechsstellige Nummer, grosse Betraege, alle Felder belegt) = 70 KB plus Kopf;
# tests\test_preisverlauf.py prueft 1.000 solche Items. Gemessen auf Robs Daten am 03.12.2026: 367 Items, 21,4 KB.
# (Plan GROB-Eigenstaendig rechnete mit 1.000 Items etwa 90 KB.)
BUDGET = {"preisVerlauf": 75000}


def b36(n):
    from .markt import b36 as f
    return f(n)


def reihe_text(werte, lo, hi):
    """[Kupfer oder None] -> Zeichen je Tag relativ zwischen lo und hi ('.' = Luecke)."""
    spanne = hi - lo
    aus = []
    for w in werte:
        if w is None:
            aus.append(LUECKE)
        else:
            k = 0 if spanne <= 0 else int(round((w - lo) * (STUFEN - 1) / float(spanne)))
            aus.append(ZEICHEN[max(0, min(STUFEN - 1, k))])
    return "".join(aus)


def reihe_werte(text, lo, hi):
    """Gegenstueck zu reihe_text (wie das Addon liest): Zeichen -> Kupfer (float) oder None."""
    return [None if z == LUECKE else lo + ZEICHEN.index(z) * (hi - lo) / float(STUFEN - 1) for z in text]


def eintrag(v):
    """Ein Verlauf (preisverlauf.tageswerte, gekuerzt auf TAGE) -> Zeichenkette des Abschnitts, oder None ohne jeden Tageswert."""
    from .markt import gerundet
    normal, mindest = v["normal"][-TAGE:], v["mindest"][-TAGE:]
    alle = [w for w in normal + mindest if w is not None]
    if not any(w is not None for w in normal) or not alle:
        return None
    lo, hi = min(alle), max(alle)
    lage = LAGE_KURZ.get(v.get("lage"), "")
    gegen = str(int(round(v["abstand"] * 100))) if lage and v.get("abstand") is not None else ""
    preis = b36(gerundet(v["preis"])) if v.get("preis") else ""
    return ",".join((lage, gegen, preis, b36(lo), b36(hi), reihe_text(normal, lo, hi), reihe_text(mindest, lo, hi)))


def item_menge(con, jetzt, kontext):
    """[item_id] in der Rangfolge von markt.kandidaten (liste, beob, lager, auftrag; dieselben Abfragen) und danach der Posten des
    Einkaufszettels (kontext zettel), ohne Doppelte, hoechstens MAX_ITEMS."""
    from handel import addon_export as ae
    from . import markt as gm
    aus, gesehen = [], set()

    def nimm(schluessel):
        nr = schluessel if isinstance(schluessel, int) and not isinstance(schluessel, bool) else ae._nummer(str(schluessel or ""))
        if nr is not None and nr > 0 and nr not in gesehen and len(aus) < MAX_ITEMS:
            gesehen.add(nr)
            aus.append(nr)

    def aus_sql(sql, werte=()):
        try:
            for z in con.execute(sql, werte):
                nimm(z[0])
        except Exception:
            pass                  # Datenbank ohne diese Tabelle: nur diese Quelle fehlt
    aus_sql("SELECT z.item FROM liste_zeile z JOIN liste l ON l.id=z.liste_id WHERE z.geloescht IS NULL AND l.geloescht IS NULL "
            "AND l.erledigt IS NULL GROUP BY z.item ORDER BY MIN(z.id)")
    aus_sql("SELECT item FROM beobachtung WHERE entfernt_seit IS NULL GROUP BY item ORDER BY MIN(bekannt_seit)")
    for p in sorted((p for p in kontext.get("posten") or () if isinstance(p, dict)),
                    key=lambda p: -(ae._zahl(p.get("N")) * ae._zahl(p.get("gesamt", p.get("menge"))))):
        nimm(p.get("item"))
    aus_sql("SELECT item FROM empfehlung WHERE zuletzt>=? GROUP BY item ORDER BY MAX(zuletzt) DESC", (jetzt - gm.AUFTRAG_TAGE * 86400,))
    zettel = kontext.get("zettel")
    for z in (zettel.get("posten") or ()) if isinstance(zettel, dict) else ():
        if isinstance(z, dict):
            nimm(z.get("item_id"))
    return aus


def abschnitte(con, konfig, jetzt, kontext):
    from handel.auswertung import marktdaten, preisverlauf
    from .markt import _grenzen
    kontext = kontext or {}
    m = marktdaten.markt(con, konfig)
    if m is None:
        return {}
    nummern = item_menge(con, jetzt, kontext)
    if not nummern:
        return {}
    verlauf = preisverlauf.tageswerte(con, konfig, jetzt, nummern, tage=TAGE, m=m)
    items = {}
    for nr in sorted(verlauf):
        e = eintrag(verlauf[nr])
        if e is not None:
            items[nr] = e
    if not items:
        return {}
    s = marktdaten.letzter_stand(con, m)
    _, ab, bis = _grenzen(jetzt)
    return {"preisVerlauf": dict(v=1, ab=ab.isoformat(), bis=bis.isoformat(), n=TAGE, stand=int(s["quellzeit"]) if s is not None else 0, items=items)}
