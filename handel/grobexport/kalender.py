"""GROB-Export Welle 4: Bereich Kalender (Reiter Woche, Termine, Ziele) fuer addon\\RobsHandel\\GrobKalender.lua.

Die Wahrheit ist die Seite /kalender (handel\\fenster\\kalenderseiten.py) mit wochenplan.plan und merkliste.stand dahinter; das Addon
zeigt eine kompakte Fassung (doku\\Paritaet.md: Kalender kompakt). Nur Woerter und Zahlen, die Saetze baut das Addon in DE und EN.
Ein Aufruf von wochenplan.plan (TERMINE_TAGE Tage, mit Mustern) liefert Woche und Termine zugleich.

  kalWoche    7 Tage, heute zuerst: [dict(t "JJJJ-MM-TT", e [Eintrag], mf Zahl weiterer fester Eintraege, m Zahl weiterer
              Preisfenster)]. Je Tag hoechstens FEST_JE_TAG feste Eintraege (Frist der Versorgung, Kalender; ohne kz) und hoechstens
              MUSTER_JE_TAG Preisfenster, beides in der Reihenfolge der Seite.
  kalTermine  die festen Eintraege (ohne Preisfenster) der naechsten DANACH_TAGE Tage (ab heute, hoechstens MAX_TERMINE_DANACH), mindestens
              aber die naechsten MAX_TERMINE, nach Datum: dict(z [Eintrag], alle Zahl). Bis 03.12.2026 nur die naechsten MAX_TERMINE.
              Eintraege nach den ersten MAX_TERMINE kommen ohne kz.
  kalZiele    Robs Ziele aus merkliste.toml: dict(z [Ziel], alle Zahl, fh Zahl der Hinweise zur Datei).

Eintrag (Woche und Termine), nur Felder mit Wert:
  h   Herkunft: kal (ereignisse.toml), vers (Frist der Versorgung), wt (Preis je Wochentag), tz (Preis je Tageszeit)
  k   Art wie auf der Seite: bestaetigt, vermutet, eigen (eigener Termin, Raidabend), aktion (geplante Aktion = Frist), fenster (Preisfenster)
  d   Beginn JJJJ-MM-TT (nur Termine; in der Woche gilt der Tag), e Ende ("laeuft" zaehlt das Addon selbst)
  n   Titel aus ereignisse.toml (gekuerzt; in der Woche fehlt er, wenn er laenger als LANG ist und ea da ist), ea Art aus der Datei (Reset, Raidöffnung ...), u Uhrzeit, kz Feld kurz (gekuerzt)
      n und kz im englischen Export aus titel_en/kurz_en, wenn die Datei sie hat (handel\\sprache.py)
  b   betrifft in ein, zwei Woertern (Versorgung, Lager oder aus der Datei)
  vers   po Posten, g gedeckt, ko Kosten des Rests in Kupfer (fehlt, wenn unbekannt)
  wt/tz  i Item-ID, p Prozent (gerundet, mit Vorzeichen: < 0 billiger), w Wochen Daten, v erste Stunde des Fensters (nur tz)
Fristen der Raid-Wagen (Raidkorb) stehen nicht im Export: Das Addon kennt seine Listen selbst (RH.ListenSicht, Feld frist) und
zeigt sie auch ohne Companion, mit seinen eigenen Aenderungen.
Ziel: n Titel, a Art (item, gold, ruf, beruf, text), s Soll, ist, f fehlt, ko Kosten (Kupfer), bis JJJJ-MM-TT, i Item-ID, no Notiz.
  Bei gold sind s, ist, f Kupfer. ist fehlt, wenn das Programm den Stand nicht kennt (ruf, beruf, text).
"""

import datetime

BUDGET = dict(kalWoche=5200, kalTermine=8500, kalZiele=2700)

TERMINE_TAGE = 366               # wie der Reiter Termine der Seite
MAX_TERMINE = 12
DANACH_TAGE = 21                 # kalTermine: alle Termine der naechsten drei Wochen (Woche und "Danach" im Spiel)
MAX_TERMINE_DANACH = 30
MAX_ZIELE = 10
MUSTER_JE_TAG = 3                # wie kalenderseiten.MUSTER_JE_TAG
FEST_JE_TAG = 3                  # feste Eintraege je Tag in der Woche (die Seite zeigt alle; der Rest steht unter Termine)
TITEL = 50
TITEL_WOCHE = 40               # in der Woche steht ein langer Kalendertitel ohnehin als seine Art
KURZ = 64
ART = 20
NOTIZ = 32
ZIEL_TITEL = 32
LANG = 26                        # wie kalenderseiten.TITEL_LAENGE: laenger steht in der Woche als Art
HERKUNFT = dict(kalender="kal", versorgung="vers", wochentag="wt", tageszeit="tz")


def _ganz(w):
    return isinstance(w, int) and not isinstance(w, bool)


def _art(x):
    """Die Art in einem Wort wie kalenderseiten._art: fenster, aktion, vermutet, eigen oder bestaetigt."""
    if x.get("herkunft") in ("wochentag", "tageszeit") or x.get("art") == "muster":
        return "fenster"
    if x.get("art") == "frist":
        return "aktion"
    if x.get("sicherheit") != "bestätigt":
        return "vermutet"
    if x.get("art") == "raidabend" or str(x.get("quelle_adresse") or "").strip().lower() == "rob":
        return "eigen"
    return "bestaetigt"


def _eintrag(x, mit_datum):
    """Ein Eintrag des Wochenplans in kurzen Feldern; None fuer Herkunft raidkorb (das Addon kennt seine Listen selbst)."""
    from handel import addon_export as ae
    from handel import sprache
    h = HERKUNFT.get(x.get("herkunft"))
    if h is None:
        return None
    e = dict(h=h, k=_art(x))
    if h == "kal":
        en = sprache.englisch()          # titel_en/kurz_en: freiwillige englische Felder aus ereignisse.toml (sonst der deutsche Text)
        e["n"] = ae._text((en and x.get("titel_en")) or x.get("titel"), TITEL)
        if x.get("ereignis_art"):
            e["ea"] = ae._text(x["ereignis_art"], ART)
        if x.get("uhrzeit"):
            e["u"] = ae._text(x["uhrzeit"], 12)
        kurz = (en and x.get("kurz_en")) or x.get("kurz")
        if kurz:
            e["kz"] = ae._text(kurz, KURZ)
        if mit_datum:
            e["d"] = ae._text(x.get("beginn"), 10)
            if x.get("ende"):
                e["e"] = ae._text(x["ende"], 10)
    elif h == "vers":
        for feld, kurz in (("posten", "po"), ("gedeckt", "g"), ("kosten", "ko")):
            if _ganz(x.get(feld)):
                e[kurz] = x[feld]
    else:
        if not _ganz(x.get("item_id")):
            return None
        e.update(i=x["item_id"], p=int(round(x.get("prozent") or 0)), w=ae._zahl(x.get("wochen")))
        if h == "tz":
            e["v"] = ae._zahl(x.get("von"))
    if x.get("betrifft_kurz"):
        e["b"] = ae._text(x["betrifft_kurz"], 20)
    return e


def woche_und_termine(con, konfig, jetzt):
    """(kalWoche, kalTermine) aus einem Aufruf von wochenplan.plan; je None, wenn leer."""
    from handel.auswertung import wochenplan
    plan = wochenplan.plan(con, konfig, jetzt, tage=TERMINE_TAGE)
    woche = []
    for tag in plan[:7]:
        eintraege = tag.get("eintraege") or []
        fest = [x for x in eintraege if x.get("art") != "muster"]
        muster = [x for x in eintraege if x.get("art") == "muster"]
        fest = [e for e in (_eintrag(x, False) for x in fest) if e]
        zeilen = fest[:FEST_JE_TAG] + [e for e in (_eintrag(x, False) for x in muster[:MUSTER_JE_TAG]) if e]
        for e in zeilen:
            e.pop("kz", None)            # der Satz aus der Datei steht unter Termine
            if "n" in e and len(e["n"]) > LANG and e.get("ea"):
                del e["n"]               # das Addon zeigt die Art (Raidreset ...) wie die Seite
            elif "n" in e:
                e["n"] = e["n"][:TITEL_WOCHE]
        d = dict(t=tag["tag"], e=zeilen)
        if len(fest) > FEST_JE_TAG:
            d["mf"] = len(fest) - FEST_JE_TAG
        if len(muster) > MUSTER_JE_TAG:
            d["m"] = len(muster) - MUSTER_JE_TAG
        woche.append(d)
    termine, gesehen = [], set()
    for tag in plan:
        for x in tag.get("eintraege") or ():
            if x.get("art") == "muster":
                continue
            schluessel = x.get("kennung") or (x.get("herkunft"), x.get("titel"))
            if schluessel in gesehen:
                continue
            gesehen.add(schluessel)
            e = _eintrag(x, True)
            if e is None:
                continue
            e.setdefault("d", tag["tag"])
            termine.append(e)
    termine.sort(key=lambda e: e["d"])
    hat_woche = any(d["e"] for d in woche)
    # "Danach" im Spiel zeigt die vollen DANACH_TAGE Tage: alle Termine bis dahin (hoechstens MAX_TERMINE_DANACH), mindestens die naechsten MAX_TERMINE
    grenze = (datetime.date.fromtimestamp(jetzt) + datetime.timedelta(days=DANACH_TAGE - 1)).isoformat()
    n = min(MAX_TERMINE_DANACH, max(MAX_TERMINE, sum(1 for e in termine if e["d"] <= grenze)))
    for e in termine[MAX_TERMINE:n]:
        e.pop("kz", None)                # ueber die ersten MAX_TERMINE hinaus ohne den Satz aus der Datei (Groesse; der Titel bleibt)
    return (woche if hat_woche else None,
            dict(z=termine[:n], alle=len(termine)) if termine else None)


def ziele(con, konfig, jetzt):
    """kalZiele aus merkliste.stand; None ohne Ziele und ohne Hinweise zur Datei."""
    from handel import addon_export as ae
    from handel.auswertung import merkliste
    d = merkliste.stand(con, konfig, jetzt)
    aus = []
    for x in d["ziele"][:MAX_ZIELE]:
        z = dict(n=ae._text(x.get("titel"), ZIEL_TITEL), a=ae._text(x.get("art"), 6))
        for feld, kurz in (("soll", "s"), ("ist", "ist"), ("fehlt", "f"), ("kosten", "ko")):
            if _ganz(x.get(feld)):
                z[kurz] = x[feld]
        if x.get("bis"):
            z["bis"] = ae._text(x["bis"], 10)
        nummer = ae._nummer(x["schluessel"]) if x.get("schluessel") else None
        if nummer is not None:
            z["i"] = nummer
        if x.get("notiz"):
            z["no"] = ae._text(x["notiz"], NOTIZ)
        aus.append(z)
    fehler = len(d.get("fehler") or ())
    if not aus and not fehler:
        return None
    teil = dict(z=aus, alle=len(d["ziele"]))
    if fehler:
        teil["fh"] = fehler
    return teil


def _melde(teil):
    try:
        from handel import protokoll
        protokoll.fehler("GROB-Export Kalender: %s nicht gebaut" % teil)
    except Exception:
        pass


def abschnitte(con, konfig, jetzt, kontext):
    aus = {}
    try:
        woche, termine = woche_und_termine(con, konfig, jetzt)
    except Exception:
        _melde("Woche und Termine")
        woche, termine = None, None
    if woche:
        aus["kalWoche"] = woche
    if termine:
        aus["kalTermine"] = termine
    try:
        z = ziele(con, konfig, jetzt)
    except Exception:
        _melde("Ziele")
        z = None
    if z:
        aus["kalZiele"] = z
    return aus
