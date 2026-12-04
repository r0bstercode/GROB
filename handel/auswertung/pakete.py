"""Pakete (Consumable-Advisor-Plan, Stufe CA2): wiederverwendbare Buff-Plaetze fuer Vorlagen.

Ein Paket steht in verbrauchsgueter.toml als [[paket]] mit kennung, name, rolle und Plaetzen ([[paket.platz]]). Jeder Platz nennt
seine Alternativen als Itemnummern aus dem Katalog; die Reihenfolge ist der Rang (0 = staerkste Wahl). Dazu optional verbrauch
(Stueck je Einheit einer Aktivitaet) und nur_aktivitaet (der Platz zaehlt nur dort).

Eine Vorlage mit pakete = [...] bekommt beim Aufklappen (aufklappen, aufgerufen von vorlagen.katalog) je Alternative einen
Item-Eintrag, als stuende er in der Vorlage:
  {id, aus_katalog = true, wahl_gruppe = "<paket>/<platz>", wahl_rang = i, verbrauch = ...}
  - Rang 0 bekommt den verbrauch des Platzes (ohne Angabe {}: fuer die Hauptaktivitaet greift dann die Abendregel); bei
    nur_aktivitaet bekommen alle anderen Aktivitaeten der Vorlage 0.
  - Alle anderen Alternativen bekommen 0 fuer jede Aktivitaet der Vorlage (so greift die Abendregel bei ihnen nicht).
  - Hat das Katalog-Item keinen ausschluss, gilt die wahl_gruppe als ausschluss.
  - Derselbe Platz in zwei Paketen: die Alternativen werden aneinandergehaengt (doppelte fallen weg); verbrauch, nur_aktivitaet
    und wahl_gruppe kommen vom ersten Paket.
  - Ein eigener Eintrag der Vorlage mit derselben id (oder demselben Namen) gewinnt ganz; der Paket-Eintrag faellt weg.
  - Verbrauch fuer eine Aktivitaet, die die Vorlage nicht hat, faellt still weg (ein Paket gilt fuer viele Vorlagen).
Fehler loesen keine Ausnahme aus; sie stehen als deutsche Saetze in fehler.
"""

import tomllib

from . import versorgung


def lade(konfig):
    """Alle Pakete aus verbrauchsgueter.toml: dict(pakete={kennung: paket}, fehler=[], gemeinsam=<verbrauchsgueter.pruefe>).
    paket = dict(kennung, name, rolle, plaetze=[dict(platz, alternativen=[ids], verbrauch={}, nur_aktivitaet=[...] oder None)]).
    Nie eine Ausnahme."""
    from . import verbrauchsgueter
    datei = versorgung.GEMEINSAM
    try:
        text = verbrauchsgueter.pfad(konfig).read_text(encoding="utf8")
        roh = tomllib.loads(text[1:] if text.startswith("﻿") else text)
    except FileNotFoundError:
        return dict(pakete={}, fehler=["Die Datei %s fehlt; es gibt keine Pakete." % datei], gemeinsam=None)
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, OSError) as e:
        return dict(pakete={}, fehler=["%s ist nicht lesbar: %s" % (datei, e)], gemeinsam=None)
    return pruefe(roh, verbrauchsgueter.pruefe(roh, datei), datei)


def _zahl(w):
    return not isinstance(w, bool) and isinstance(w, (int, float)) and 0 <= w <= 100000


def pruefe(roh, gemeinsam, datei=versorgung.GEMEINSAM):
    """Prueft die [[paket]]-Abschnitte gegen den geprueften Katalog gemeinsam (verbrauchsgueter.pruefe). Aufbau wie lade."""
    aus = dict(pakete={}, fehler=[], gemeinsam=gemeinsam)
    f = aus["fehler"]
    pakete = roh.get("paket", [])
    if not isinstance(pakete, list):
        f.append("%s: paket muss als [[paket]] geschrieben sein." % datei)
        return aus
    nach_id = (gemeinsam or {}).get("nach_id") or {}
    for i, p in enumerate(pakete, 1):
        k = p.get("kennung") if isinstance(p, dict) else None
        if not isinstance(k, str) or not k.strip() or " " in k or k in aus["pakete"]:
            f.append("Paket %d (%s): kennung fehlt, ist doppelt oder enthält Leerzeichen; das Paket fällt weg." % (i, datei))
            continue
        plaetze, gesehen = [], set()
        roh_plaetze = p.get("platz", [])
        if not isinstance(roh_plaetze, list):
            f.append("Paket %s: platz muss als [[paket.platz]] geschrieben sein." % k)
            roh_plaetze = []
        for j, pl in enumerate(roh_plaetze, 1):
            name = pl.get("platz") if isinstance(pl, dict) else None
            if not isinstance(name, str) or not name.strip():
                f.append("Paket %s, Platz %d: platz fehlt; der Platz fällt weg." % (k, j))
                continue
            name = name.strip()
            if name in gesehen:
                f.append("Paket %s: Platz %s steht doppelt; nur der erste zählt." % (k, name))
                continue
            alternativen = []
            alt = pl.get("alternativen")
            if not isinstance(alt, list):
                f.append("Paket %s, Platz %s: alternativen muss eine Liste von Itemnummern sein; der Platz fällt weg." % (k, name))
                continue
            for iid in alt:
                if isinstance(iid, bool) or not isinstance(iid, int) or iid <= 0:
                    f.append("Paket %s, Platz %s: %r ist keine Itemnummer." % (k, name, iid))
                elif iid not in nach_id:
                    f.append("Paket %s, Platz %s: Itemnummer %d steht nicht im gemeinsamen Katalog; sie fällt weg." % (k, name, iid))
                elif nach_id[iid]["platz"] != name:
                    f.append("Paket %s, Platz %s: %s (%d) steht im Katalog auf dem Platz %s; es fällt weg."
                             % (k, name, nach_id[iid]["name"], iid, nach_id[iid]["platz"]))
                elif iid not in alternativen:
                    alternativen.append(iid)
            if not alternativen:
                f.append("Paket %s, Platz %s: keine gültige Alternative; der Platz fällt weg." % (k, name))
                continue
            verbrauch = pl.get("verbrauch", {})
            if not isinstance(verbrauch, dict) or not all(isinstance(a, str) and _zahl(m) for a, m in verbrauch.items()):
                f.append("Paket %s, Platz %s: verbrauch muss eine Tabelle aus Zahlen ab 0 sein, zum Beispiel {dungeon = 1}; es gilt {}." % (k, name))
                verbrauch = {}
            nur = pl.get("nur_aktivitaet")
            if nur is not None and not (isinstance(nur, list) and nur and all(isinstance(a, str) and a.strip() for a in nur)):
                f.append("Paket %s, Platz %s: nur_aktivitaet muss eine Liste von Aktivitäten sein; der Platz zählt überall." % (k, name))
                nur = None
            gesehen.add(name)
            plaetze.append(dict(platz=name, alternativen=alternativen, verbrauch=dict(verbrauch), nur_aktivitaet=[a.strip() for a in nur] if nur else None))
        aus["pakete"][k] = dict(kennung=k, name=str(p.get("name") or k), rolle=p.get("rolle") if isinstance(p.get("rolle"), str) else None,
                                plaetze=plaetze)
    return aus


def aufklappen(vorlage, geladen):
    """Klappt die Pakete einer Vorlage auf. vorlage: Eintrag aus vorlagen.lade (mit pakete und roh); geladen: Ergebnis von lade.
    Gibt dict(items=[roh-Eintraege fuer versorgung.pruefe], plaetze=[Plaetze der Pakete in ihrer Reihenfolge], fehler=[]) zurueck.
    Die eigenen [[vorlage.item]] stehen danach in items (hinter den Paket-Eintraegen)."""
    f = []
    roh = vorlage.get("roh") or {}
    eigene = [it for it in (roh.get("item") or []) if isinstance(it, dict)] if isinstance(roh.get("item"), list) else []
    aktivitaeten = [a["kennung"] for a in (roh.get("aktivitaet") or []) if isinstance(a, dict) and isinstance(a.get("kennung"), str)] \
        if isinstance(roh.get("aktivitaet"), list) else []
    gemeinsam = geladen.get("gemeinsam") or {}
    nach_id = gemeinsam.get("nach_id") or {}

    # Plaetze sammeln: gleicher Platz in zwei Paketen -> Alternativen aneinanderhaengen, Rest vom ersten Paket.
    plaetze = {}
    for kennung in vorlage.get("pakete") or []:
        paket = geladen["pakete"].get(kennung)
        if paket is None:
            f.append("Vorlage %s: das Paket %s gibt es nicht; es fällt weg." % (vorlage.get("kennung"), kennung))
            continue
        for pl in paket["plaetze"]:
            da = plaetze.get(pl["platz"])
            if da is None:
                plaetze[pl["platz"]] = dict(pl, alternativen=list(pl["alternativen"]), gruppe="%s/%s" % (kennung, pl["platz"]))
            else:
                da["alternativen"] += [a for a in pl["alternativen"] if a not in da["alternativen"]]

    # Eigene Eintraege gewinnen ganz: nach id, sonst nach Name.
    eigene_ids = {it["id"] for it in eigene if isinstance(it.get("id"), int) and not isinstance(it.get("id"), bool)}
    eigene_namen = {it["name"].strip().lower() for it in eigene if isinstance(it.get("name"), str)}

    items = []
    for name, pl in plaetze.items():
        nur = pl["nur_aktivitaet"]
        for rang, iid in enumerate(pl["alternativen"]):
            kat = nach_id.get(iid)
            if kat is None:
                f.append("Paket-Platz %s: Itemnummer %d steht nicht im gemeinsamen Katalog; sie fällt weg." % (pl["gruppe"], iid))
                continue
            if iid in eigene_ids or kat["name"].strip().lower() in eigene_namen:
                continue
            if rang == 0:
                v = {a: m for a, m in pl["verbrauch"].items() if a in aktivitaeten}
                if nur:
                    for a in aktivitaeten:
                        if a not in nur:
                            v[a] = 0
            else:
                v = {a: 0 for a in aktivitaeten}
            e = dict(id=iid, aus_katalog=True, wahl_gruppe=pl["gruppe"], wahl_rang=rang, verbrauch=v)
            if not kat.get("ausschluss"):
                e["ausschluss"] = pl["gruppe"]
            items.append(e)
    return dict(items=items + eigene, plaetze=list(plaetze), fehler=f)
