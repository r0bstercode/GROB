"""Instanzen und Aktivitaetszusaetze (Consumable-Advisor-Plan, Stufe CA4).

instanzen.toml steht neben einstellungen.toml. [[instanz]] beschreibt einen Ort (Raid, Dungeon oder Zone) mit dem Zonennamen aus
dem Spiel und den Schadensschulen, fuer die Schutztraenke dort situativ sinnvoll sind. [[zusatz]] nennt Itemnummern aus dem
gemeinsamen Katalog (verbrauchsgueter.toml), die eine Taetigkeit zusaetzlich nahelegt (Angeln, Elitegegner, Unterwasser ...).

Fehler loesen keine Ausnahme aus; sie stehen als Saetze in fehler. Ein fehlerhaftes Feld bekommt seinen Standardwert, ein Eintrag
ohne gueltige kennung faellt weg.
"""

import re
import tomllib

from . import verbrauchsgueter, versorgung

DATEI = "instanzen.toml"
ARTEN = ("Raid", "Dungeon", "Zone")
BELEGE = ("nachgelesen", "vermutet")       # gemessen gibt es fuer Orte nicht
SCHUTZ_PLATZ = "Schutztrank"

INSTANZ_FELDER = {"kennung", "name", "art", "zone", "schutz", "spieler", "offen_ab", "hinweis", "beleg", "quelle"}
ZUSATZ_FELDER = {"kennung", "name", "items", "hinweis", "quelle"}

_KENNUNG = re.compile(r"^\S+$")
_DATUM = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def pfad(konfig):
    return versorgung.pfad(konfig, DATEI)


def _leer():
    return dict(instanzen={}, zusaetze={}, fehler=[])


def lade(konfig, gemeinsam=None):
    """dict(instanzen={kennung: instanz}, zusaetze={kennung: zusatz}, fehler[]); nie eine Ausnahme.

    Itemnummern der Zusaetze werden gegen den gemeinsamen Katalog geprueft (ohne Angabe: verbrauchsgueter.lade(konfig)).
    """
    aus = _leer()
    try:
        text = pfad(konfig).read_text(encoding="utf8")
        if text.startswith("﻿"):
            text = text[1:]
        roh = tomllib.loads(text)
    except FileNotFoundError:
        aus["fehler"].append("Die Datei %s fehlt; es sind keine Instanzen und Zusätze bekannt." % DATEI)
        return aus
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, OSError) as e:
        aus["fehler"].append("%s ist nicht lesbar: %s" % (DATEI, e))
        return aus
    if gemeinsam is None:
        gemeinsam = verbrauchsgueter.lade(konfig)
    return pruefe(roh, DATEI, gemeinsam)


def _text(it, feld, name, f, datei, standard=""):
    w = it.get(feld, standard)
    if isinstance(w, str):
        return w.strip()
    f.append("%s (%s): %s muss Text sein." % (name, datei, feld))
    return standard


def _kennung(it, i, art_wort, f, datei, schon):
    k = it.get("kennung")
    name = it.get("name") if isinstance(it.get("name"), str) and it.get("name").strip() else None
    zeige = name or (k if isinstance(k, str) else "%s %d" % (art_wort, i))
    if not isinstance(k, str) or not _KENNUNG.match(k):
        f.append("%s (%s): kennung fehlt oder enthält Leerzeichen; der Eintrag fällt weg." % (zeige, datei))
        return None, zeige
    if k.lower() in schon:
        f.append("%s (%s): kennung %s steht doppelt; nur der erste Eintrag zählt." % (zeige, datei, k))
        return None, zeige
    return k, zeige


def _liste(roh, schluessel, f, datei):
    eintraege = roh.get(schluessel, [])
    if not isinstance(eintraege, list):
        f.append("%s: %s muss als [[%s]] geschrieben sein." % (datei, schluessel, schluessel))
        return []
    return [e for e in eintraege if isinstance(e, dict)]


def pruefe(roh, datei=DATEI, gemeinsam=None):
    """Prueft die gelesene Datei; Aufbau des Ergebnisses wie lade. Ohne (gefuellten) gemeinsamen Katalog werden Itemnummern nicht
    nachgeschlagen."""
    aus = _leer()
    f = aus["fehler"]
    # Ein leerer oder fehlender Katalog meldet seinen Fehler selbst; dann wird hier nicht nachgeschlagen.
    nach_id = (gemeinsam or {}).get("nach_id") or {}
    schon = set()
    for i, it in enumerate(_liste(roh, "instanz", f, datei), 1):
        k, name = _kennung(it, i, "Instanz", f, datei, schon)
        if k is None:
            continue
        for feld in sorted(set(it) - INSTANZ_FELDER):
            f.append("%s (%s): unbekanntes Feld %s wird nicht gelesen." % (name, datei, feld))
        e = dict(kennung=k, name=_text(it, "name", name, f, datei, k) or k, art="Zone", zone=None, schutz=[], spieler=None, offen_ab=None,
                 hinweis=_text(it, "hinweis", name, f, datei), beleg="vermutet", quelle=_text(it, "quelle", name, f, datei))
        art = it.get("art", "Zone")
        if art in ARTEN:
            e["art"] = art
        else:
            f.append("%s (%s): art muss einer von %s sein; es gilt Zone." % (name, datei, ", ".join(ARTEN)))
        zone = it.get("zone")
        if isinstance(zone, str) and zone.strip():
            e["zone"] = zone.strip()
        else:
            f.append("%s (%s): zone fehlt; das Programm kann diese Instanz keinem Ort im Spiel zuordnen." % (name, datei))
        schutz = it.get("schutz", [])
        if isinstance(schutz, list):
            for s in schutz:
                if s in versorgung.SCHULEN and s not in e["schutz"]:
                    e["schutz"].append(s)
                elif s not in e["schutz"]:
                    f.append("%s (%s): schutz %r ist keine Schadensschule (%s) und fällt weg." % (name, datei, s, ", ".join(versorgung.SCHULEN)))
        else:
            f.append("%s (%s): schutz muss eine Liste sein, z. B. [\"feuer\"]." % (name, datei))
        if "spieler" in it:
            sp = it["spieler"]
            if isinstance(sp, int) and not isinstance(sp, bool) and sp > 0:
                e["spieler"] = sp
            else:
                f.append("%s (%s): spieler muss eine ganze Zahl größer 0 sein." % (name, datei))
        if "offen_ab" in it:
            od = it["offen_ab"]
            if isinstance(od, str) and _DATUM.match(od):
                e["offen_ab"] = od
            else:
                f.append("%s (%s): offen_ab muss ein Datum JJJJ-MM-TT sein." % (name, datei))
        if "beleg" in it:
            if it["beleg"] in BELEGE:
                e["beleg"] = it["beleg"]
            else:
                f.append("%s (%s): beleg muss einer von %s sein; es gilt vermutet." % (name, datei, ", ".join(BELEGE)))
        schon.add(k.lower())
        aus["instanzen"][k] = e

    schon = set()
    for i, it in enumerate(_liste(roh, "zusatz", f, datei), 1):
        k, name = _kennung(it, i, "Zusatz", f, datei, schon)
        if k is None:
            continue
        for feld in sorted(set(it) - ZUSATZ_FELDER):
            f.append("%s (%s): unbekanntes Feld %s wird nicht gelesen." % (name, datei, feld))
        e = dict(kennung=k, name=_text(it, "name", name, f, datei, k) or k, items=[],
                 hinweis=_text(it, "hinweis", name, f, datei), quelle=_text(it, "quelle", name, f, datei))
        items = it.get("items", [])
        if isinstance(items, list):
            for nr in items:
                if isinstance(nr, bool) or not isinstance(nr, int) or nr <= 0:
                    f.append("%s (%s): %r ist keine Itemnummer und fällt weg." % (name, datei, nr))
                elif nach_id and nr not in nach_id:
                    f.append("%s (%s): Itemnummer %d steht nicht im gemeinsamen Katalog %s und fällt weg." % (name, datei, nr, versorgung.GEMEINSAM))
                elif nr not in e["items"]:
                    e["items"].append(nr)
        else:
            f.append("%s (%s): items muss eine Liste von Itemnummern sein." % (name, datei))
        schon.add(k.lower())
        aus["zusaetze"][k] = e
    return aus


def instanz_fuer_zone(daten, zone):
    """Die Instanz zu einem Zonennamen aus dem Spiel (ohne Gross/Klein), sonst None. Teilen sich zwei Instanzen eine Zone
    (obere und untere Blackrock Spire), gilt die zuerst genannte."""
    if not isinstance(zone, str) or not zone.strip():
        return None
    klein = zone.strip().lower()
    for e in daten.get("instanzen", {}).values():
        if e.get("zone") and e["zone"].lower() == klein:
            return e
    return None


def schutz_items(gemeinsam, instanz):
    """Katalogeintraege mit Platz Schutztrank und einer Schule, die die Instanz verlangt; Reihenfolge wie im Katalog.
    Ohne Instanz oder ohne schutz: leer (Schutztraenke nie pauschal)."""
    if not instanz:
        return []
    schulen = set(instanz.get("schutz") or [])
    if not schulen:
        return []
    return [e for e in gemeinsam.get("items", []) if e.get("platz") == SCHUTZ_PLATZ and e.get("schule") in schulen]


def zusatz_items(gemeinsam, zusatz):
    """Katalogeintraege zu den Itemnummern eines Zusatzes, in dessen Reihenfolge; unbekannte Nummern fallen weg."""
    if not zusatz:
        return []
    nach_id = gemeinsam.get("nach_id", {})
    return [nach_id[nr] for nr in zusatz.get("items", []) if nr in nach_id]
