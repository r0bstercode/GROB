"""Gemeinsamer Katalog aller Verbrauchsgueter (Consumable-Advisor-Plan, Stufe CA1).

verbrauchsgueter.toml steht neben einstellungen.toml und beschreibt, WAS ein Item ist: Itemnummer, Platz, Wirkung, Dauer, Regeln
(Schadensschule, Zonen fuer Natural-Flasks, Waffenplatz, Klassen). Mengen stehen weiter in den Vorlagen bzw. versorgung.toml.
Ein Eintrag dort mit aus_katalog = true erbt fehlende Felder von hier (versorgung._erbe).

Regeln: id ist Pflicht und eindeutig, Name eindeutig (ohne Gross/Klein). Forever hat alte Itemnummern umbenannt (9206, 13445,
21546), deshalb wird zuerst nach id gesucht. Die Pruefung der Felder ist dieselbe wie in versorgung.pruefe. Fehler loesen keine
Ausnahme aus; sie stehen als Saetze in fehler.
"""

import tomllib

from . import versorgung


def pfad(konfig):
    return versorgung.pfad(konfig, versorgung.GEMEINSAM)


def lade(konfig):
    """dict(items[], fehler[], nach_id{id: eintrag}, roh_nach_id{id: roh}, roh_nach_name{name_klein: roh}); nie eine Ausnahme."""
    aus = dict(items=[], fehler=[], nach_id={}, roh_nach_id={}, roh_nach_name={})
    datei = versorgung.GEMEINSAM
    try:
        text = pfad(konfig).read_text(encoding="utf8")
        if text.startswith("﻿"):
            text = text[1:]
        roh = tomllib.loads(text)
    except FileNotFoundError:
        aus["fehler"].append("Die Datei %s fehlt; Einträge mit aus_katalog erben nichts." % datei)
        return aus
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, OSError) as e:
        aus["fehler"].append("%s ist nicht lesbar: %s" % (datei, e))
        return aus
    return pruefe(roh, datei)


def pruefe(roh, datei="verbrauchsgueter.toml"):
    """Prueft den gelesenen Katalog; Aufbau des Ergebnisses wie lade."""
    aus = dict(items=[], fehler=[], nach_id={}, roh_nach_id={}, roh_nach_name={})
    f = aus["fehler"]
    items = roh.get("item", [])
    if not isinstance(items, list):
        f.append("%s: item muss als [[item]] geschrieben sein." % datei)
        return aus
    gut = []
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            continue
        name = it.get("name") if isinstance(it.get("name"), str) else "Item %d" % i
        if "verbrauch" in it or "mindest" in it or "ziel" in it or "hoechst" in it or "aus_katalog" in it:
            f.append("%s (%s): Mengen und aus_katalog gehören in die Vorlage, nicht in den gemeinsamen Katalog; der Eintrag fällt weg." % (name, datei))
            continue
        iid = it.get("id")
        if isinstance(iid, bool) or not isinstance(iid, int) or iid <= 0:
            f.append("%s (%s): id fehlt; im gemeinsamen Katalog ist die Itemnummer Pflicht. Der Eintrag fällt weg." % (name, datei))
            continue
        if iid in aus["roh_nach_id"]:
            f.append("%s (%s): Itemnummer %d steht doppelt; nur der erste Eintrag zählt." % (name, datei, iid))
            continue
        klein = name.strip().lower()
        if klein in aus["roh_nach_name"]:
            f.append("%s (%s): Name steht doppelt; nur der erste Eintrag zählt." % (name, datei))
            continue
        aus["roh_nach_id"][iid] = it
        aus["roh_nach_name"][klein] = it
        gut.append(it)
    geprueft = versorgung.pruefe(dict(item=gut), None, datei)
    for fe in geprueft["fehler"]:
        f.append("%s: %s" % (datei, fe) if not fe.startswith(datei) else fe)
    aus["items"] = geprueft["items"]
    aus["nach_id"] = {e["id"]: e for e in aus["items"] if e["id"]}
    # Eintraege, die die Pruefung verworfen hat (z. B. ohne platz), erben auch nicht.
    behalten = set(aus["nach_id"])
    aus["roh_nach_id"] = {k: v for k, v in aus["roh_nach_id"].items() if k in behalten}
    aus["roh_nach_name"] = {k: v for k, v in aus["roh_nach_name"].items() if v.get("id") in behalten}
    return aus


def suche(katalog, item_id=None, name=None):
    """Ein gepruefter Eintrag nach id, sonst nach Name; None, wenn keiner passt."""
    if item_id is not None and item_id in katalog["nach_id"]:
        return katalog["nach_id"][item_id]
    if name:
        roh = katalog["roh_nach_name"].get(name.strip().lower())
        if roh is not None:
            return katalog["nach_id"].get(roh.get("id"))
    return None
