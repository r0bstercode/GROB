"""Wahl nach Kostenstrategie (Consumable Advisor, Stufe CA5): je Platz eines Pakets genau eine Alternative.

Ein aufgeklappter Katalog (vorlagen.katalog) hat je Paket-Platz mehrere Items mit derselben wahl_gruppe. Bisher traegt die
Alternative mit Rang 0 den Verbrauch, die anderen 0. waehle verteilt das neu: Genau ein Item je Gruppe bekommt den Verbrauch,
den bisher Rang 0 hatte, alle anderen 0. Items ohne wahl_gruppe bleiben, wie sie sind. Der Katalog wird nur gelesen; zurueck
kommt eine Kopie.

Wer in Frage kommt:
  Ausschluss    nur_klasse passt nicht zur angegebenen Klasse: kommt nie in Frage.
  Notloesung    wirkt_nur_in gesetzt und versorgung.wirkt_hier(e, zone) falsch (auch bei unbekannter Zone): kommt nur in Frage,
                wenn kein voll wirkendes Item uebrig ist.

Strategien:
  maximum         der beste Rang (kleinste wahl_rang).
  sparsam         der kleinste Preis je Wirkstunde: Preis x 60 / dauer_min; ohne Wirkdauer (dauer_min 0) der Preis je Stueck.
  preis-leistung  Rang und Preis abgewogen. Jeder Rang hinter dem besten Kandidaten macht ein Item um AUFSCHLAG_JE_RANG teurer:
                  bewertet = Preis je Wirkstunde x (1 + AUFSCHLAG_JE_RANG x Rangabstand); das kleinste gewinnt. Bei 0,5 muss ein
                  Item einen Rang dahinter also mindestens ein Drittel billiger sein, zwei Raenge dahinter mindestens halb so teuer.
                  Bei Gleichstand gewinnt der bessere Rang. Eigener Bestand als Preis 0 gewinnt damit immer.
Ohne Preis: Verglichen werden nur Items mit Preis; hat keines einen Preis, entscheidet der Rang. Der Grund sagt das dazu.
Gleichstand: besserer Rang, dann kleinere Itemnummer.

preise_fuer holt die Preise wie versorgung.stand und beschaffung: lager.einkauf fuer ein Stueck aus Haendler, eigener Pruefung am
AH (lager.neuester_scan) und sonst dem Mindestpreis der Preisdatei. Gebundene Items muss der Aufrufer selbst auf None setzen.
"""

import copy

from . import lager, marktdaten, versorgung

STRATEGIEN = ("sparsam", "preis-leistung", "maximum")
AUFSCHLAG_JE_RANG = 0.5          # preis-leistung: so viel teurer zaehlt jeder Rang hinter dem besten Kandidaten


def _geld(kupfer):
    """Betrag nach der Geldregel (handel\\geld.py, wie Seite und Spiel): "893g 48s", "17s 61c"; ohne Betrag "–"."""
    from handel import geld
    return geld.text(kupfer)


def _je_stunde(e, preis):
    """Preis je Wirkstunde, ohne Wirkdauer je Stueck. None ohne Preis."""
    if preis is None:
        return None
    d = e.get("dauer_min") or 0
    return preis * 60.0 / d if d > 0 else float(preis)


def _rang(e):
    r = e.get("wahl_rang")
    return r if isinstance(r, int) else 0


def _ordnung(e):
    return (_rang(e), e.get("id") or 0, e.get("name") or "")


def _zonen_text(e):
    return ", ".join(e.get("wirkt_nur_in") or [])


def _waehle_gruppe(kandidaten, preise, strategie):
    """Gibt (gewaehltes Item, Satzteil mit dem Grund) fuer nicht leere kandidaten zurueck."""
    kandidaten = sorted(kandidaten, key=_ordnung)
    if strategie == "maximum":
        return kandidaten[0], "weil es die stärkste passende Wahl ist"
    kosten = {id(e): _je_stunde(e, preise.get(e.get("id")) if e.get("id") else None) for e in kandidaten}
    bepreist = [e for e in kandidaten if kosten[id(e)] is not None]
    ohne = [e["name"] for e in kandidaten if kosten[id(e)] is None]
    if not bepreist:
        return kandidaten[0], "weil für keine Wahl ein Preis bekannt ist und es die stärkste ist"
    einheit = lambda e: "je Stunde Wirkung" if (e.get("dauer_min") or 0) > 0 else "je Stück"
    if strategie == "sparsam":
        e = min(bepreist, key=lambda x: (kosten[id(x)],) + _ordnung(x))
        satz = "weil es %s am wenigsten kostet (%s)" % (einheit(e), _geld(kosten[id(e)]))
    else:
        bester = min(_rang(x) for x in bepreist)
        bewertet = {id(x): kosten[id(x)] * (1 + AUFSCHLAG_JE_RANG * (_rang(x) - bester)) for x in bepreist}
        e = min(bepreist, key=lambda x: (bewertet[id(x)],) + _ordnung(x))
        if _rang(e) == bester:
            satz = "weil es die stärkste Wahl mit Preis ist und keine schwächere deutlich billiger ist (%s %s)" % (_geld(kosten[id(e)]), einheit(e))
        else:
            satz = "weil es deutlich billiger ist als die stärkeren Wahlen (%s %s) und der kleine Verlust an Wirkung sich lohnt" % (
                _geld(kosten[id(e)]), einheit(e))
    if ohne:
        satz += "; ohne Preis und darum nicht verglichen: %s" % ", ".join(ohne)
    return e, satz


def waehle(katalog, preise, strategie, zone=None, klasse=None):
    """Waehlt je wahl_gruppe ein Item (siehe Modulkopf). preise: {itemnummer: Kupfer je Stueck oder None}.
    Gibt dict(katalog=<Kopie>, gruende=[dict(wahl_gruppe, gewaehlt_id, text)]) zurueck, Gruppen in der Reihenfolge des Katalogs."""
    if strategie not in STRATEGIEN:
        raise ValueError("Unbekannte Strategie %r, erlaubt: %s" % (strategie, ", ".join(STRATEGIEN)))
    preise = preise or {}
    kat = copy.deepcopy(katalog)
    gruppen = {}
    for e in kat.get("items", []):
        if e.get("wahl_gruppe"):
            gruppen.setdefault(e["wahl_gruppe"], []).append(e)
    aktivitaeten = [p["kennung"] for p in kat.get("profile", []) if p.get("kennung")]
    gruende = []
    for gruppe, items in gruppen.items():
        # Der Verbrauch, den bisher der beste Rang hatte (Rang 0), und eine Null fuer jede bekannte Aktivitaet.
        vorher = min(items, key=_ordnung)
        verbrauch = dict(vorher.get("verbrauch") or {})
        schluessel = list(aktivitaeten)
        for e in items:
            schluessel += [k for k in (e.get("verbrauch") or {}) if k not in schluessel]
        null = {k: 0 for k in schluessel}

        passend = [e for e in items if not (klasse and e.get("nur_klasse") and klasse not in e["nur_klasse"])]
        ausgeschlossen = [e["name"] for e in items if all(e is not x for x in passend)]
        voll = [e for e in passend if versorgung.wirkt_hier(e, zone)]
        notloesung = [e for e in passend if all(e is not x for x in voll)]
        teile = []
        if voll:
            gewaehlt, satz = _waehle_gruppe(voll, preise, strategie)
        elif notloesung:
            gewaehlt, satz = _waehle_gruppe(notloesung, preise, strategie)
            satz += ". Es wirkt nur in %s, aber keine andere Wahl passt" % _zonen_text(gewaehlt)
        else:
            gewaehlt, satz = None, None
        for e in items:
            e["verbrauch"] = dict(verbrauch) if e is gewaehlt else dict(null)

        if gewaehlt is None:
            teile.append("%s: Keine Wahl passt zu dieser Klasse, darum wird hier nichts eingeplant" % gruppe)
        else:
            teile.append("%s: %s, %s" % (gruppe, gewaehlt["name"], satz))
            weg = [e["name"] for e in notloesung if e is not gewaehlt] if voll else []
            if weg:
                teile.append("nicht genommen, weil nur in bestimmten Gebieten wirksam: %s" % ", ".join(weg))
            if ausgeschlossen:
                teile.append("nicht für diese Klasse: %s" % ", ".join(ausgeschlossen))
        gruende.append(dict(wahl_gruppe=gruppe, gewaehlt_id=gewaehlt.get("id") if gewaehlt else None, text="; ".join(teile) + "."))
    return dict(katalog=kat, gruende=gruende)


def preise_fuer(con, konfig, ids, jetzt, markt=None):
    """Kupfer je Stueck fuer Itemnummern: {itemnummer: kupfer oder None}. Rechnet wie versorgung.stand den Kauf eines Stuecks
    (lager.einkauf: Haendler, eigene Pruefung am AH, sonst Mindestpreis der Preisdatei). markt: lager.Markt, sonst neu gelesen."""
    ids = [i for i in dict.fromkeys(ids or []) if i]
    if not ids:
        return {}
    if markt is None:
        markt = lager.Markt(con, konfig)
    aus = {}
    for i in ids:
        s = "i:%d" % i
        m = markt.zeile(s)
        scan = lager.neuester_scan(con, s, jetzt)
        k = lager.einkauf(1, m["HE"], scan["zeilen"] if scan else None, m["min"])
        aus[i] = k["kupfer"] if k["rest"] == 0 else None
    return aus
