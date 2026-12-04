"""Exportabschnitte der GROB-Bereiche ab Welle 4, je Bereich ein Modul (damit parallele Arbeit nicht in addon_export.py kollidiert).

Jedes Modul in MODULE hat:
- BUDGET: dict {abschnittsname: Bytes}, landet in addon_export.ABSCHNITT_BUDGET (nie gekuerzt, also klein und gedeckelt halten).
- abschnitte(con, konfig, jetzt, kontext) -> dict {abschnittsname: wert}; nur Abschnitte mit Daten, sonst weglassen.
  kontext: dict(markt=..., posten=..., runden=...) wie in addon_export.baue schon gerechnet (wiederverwenden statt neu rechnen).
Alle Abschnitte sind freiwillig (schema 2 bleibt, aeltere Addons uebergehen sie). Ein Fehler in einem Modul kostet nur dessen Abschnitte.
"""

import importlib

MODULE = ("produktion", "kalender", "markt", "luecken", "kaufliste", "verlauf", "uebersicht",   # verlauf: preisVerlauf (S3, Preisgraphen)
          "lagerzweck", "raidzettel", "zonen", "systemstatus",
          "analysen", "zeitstrahl", "berufsvorlage", "erfolgsquote")   # Runde 2 (03.12.2026): Analysen > Bilanz und Tag   # Luecken des Spielfensters (doku\\Spielfenster-Exportfelder-2026-12-03.md)


def _modul(name):
    try:
        return importlib.import_module("handel.grobexport." + name)
    except Exception:                 # auch Syntax-/Namensfehler eines Moduls duerfen addon_export nicht brechen
        return None


def budgets():
    aus = {}
    for name in MODULE:
        m = _modul(name)
        aus.update(getattr(m, "BUDGET", None) or {})
    return aus


def alle(con, konfig, jetzt, kontext):
    aus = {}
    for name in MODULE:
        m = _modul(name)
        f = getattr(m, "abschnitte", None)
        if f is None:
            continue
        try:
            teil = f(con, konfig, jetzt, kontext) or {}
        except Exception:
            continue
        erlaubt = getattr(m, "BUDGET", None) or {}
        aus.update({k: v for k, v in teil.items() if k in erlaubt and v is not None})
    return aus
