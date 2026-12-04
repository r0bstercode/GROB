"""Hilfen der Versorgung (Stufen V2 bis V4) fuer die Arbeitsansicht Versorgung (versorgungseiten.py, dort als `alt`):
Zustandswoerter gegen Mindest-, Ziel- und Hoechstbestand, Zahlen- und Zeitformate, Itembilder, Bezugswege und das spaete Laden
von auswertung.vorratskauf (Einkaufszettel und Verlauf).

Die alten Seiten "Versorgung" und "Buff-Beweise" und der Hinweis fuer die alte Seite "Heute" sind in der Arbeitsansicht
aufgegangen und hier entfernt (D-1, 03.12.2026); ihre Adressen leiten weiter (seiten.ALT_ADRESSEN)."""

import sqlite3
import time
from importlib import import_module

from .. import protokoll
from .seiten import e, zahl


def _dauer(sekunden):
    if not sekunden:
        return "–"
    return "%d Min." % round(sekunden / 60) if sekunden < 5400 else "%s Std." % ("%.1f" % (sekunden / 3600)).rstrip("0").rstrip(".")


# ---------------------------------------------------------------------------
# Versorgung (Stufe V2)
# ---------------------------------------------------------------------------

# Zustand eines Items gegen seine Grenzen: Wort, Farbe, Zeichen. Eigene Woerter, damit seiten.ZUSTAND unveraendert bleibt.
V_ZUSTAND = {
    "fehlt": ("Fehlt", "rot", "✗"),
    "unter Mindest": ("Unter Mindest", "rot", "−"),
    "unter Ziel": ("Unter Ziel", "gelb", "−"),
    "gedeckt": ("Gedeckt", "gruen", "✓"),
    "über Höchst": ("Über Höchst", "blau", "+"),
    "kein Bedarf": ("Kein Bedarf", "grau", ""),
}
EINHEIT_MEHRZAHL = {"Abend": "Abende", "Run": "Runs", "Stunde": "Stunden"}
HERKUNFT = {"ah": "Auktionshaus", "haendler": "Händler", "herstellen": "herstellen", "farmen": "farmen", "quest": "Quest"}


def _komma(x):
    """Zahl mit hoechstens einer Nachkommastelle, ab 10 ganz."""
    if x is None:
        return "–"
    if x >= 10 or float(x).is_integer():
        return zahl(int(x))
    return ("%.1f" % x).replace(".", ",")


def _marke(zustand):
    wort, farbe, zeichen = V_ZUSTAND.get(zustand, (zustand or "?", "grau", ""))
    return "<span class='zustand %s'>%s%s</span>" % (farbe, (zeichen + " ") if zeichen else "", e(wort))


def _minuten(m):
    if not m:
        return "–"
    return "%d Min." % m if m < 90 else "%s Std." % ("%.1f" % (m / 60)).rstrip("0").rstrip(".").replace(".", ",")


def _texturen(con, items):
    """Bildnummer je Item-ID aus den Stammdaten; ohne Stammdaten leer."""
    ids = sorted({i["item_id"] for i in items if isinstance(i.get("item_id"), int)})
    if con is None or not ids:
        return {}
    try:
        return {int(z[0][2:]): z[1] for z in con.execute(
            "SELECT s.schluessel, i.texture FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel IN (%s)" % ",".join("?" * len(ids)),
            ["i:%d" % n for n in ids])}
    except (sqlite3.Error, ValueError):
        return {}


def _weg(i):
    """Wie das Item in den Bestand kommt, in wenigen Worten."""
    h = i.get("herkunft")
    if h == "farmen":
        return "selbst farmen, nicht kaufen"
    if h == "quest":
        return "über eine Quest holen, nicht kaufen"
    if h == "herstellen":
        return "herstellen oder kaufen"
    if h == "haendler":
        return "beim Händler"
    return "am Auktionshaus"


# ---------------------------------------------------------------------------
# Einkaufszettel (Stufen V3 und V4): was heute gekauft wird, was warten kann, was eine Raidstunde kostet
# ---------------------------------------------------------------------------

VORRATSKAUF = "..auswertung.vorratskauf"


def _ganz(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _tag(datum):
    """'2026-12-07' oder Zeitstempel als '7.12.'; anderes, wie es dasteht."""
    if _ganz(datum) and datum > 10 ** 8:
        t = time.localtime(datum)
        return "%d.%d." % (t.tm_mday, t.tm_mon)
    try:
        t = time.strptime(str(datum)[:10], "%Y-%m-%d")
        return "%d.%d." % (t.tm_mday, t.tm_mon)
    except (TypeError, ValueError):
        return e(datum)


def _je_item(items):
    """Items des Stands je Item-ID und je Schluessel. Der Zettel nennt keine Herkunft; die steht im Stand."""
    aus = {}
    for i in items:
        for k in (i.get("item_id"), i.get("schluessel")):
            if k is not None:
                aus[k] = i
    return aus


def _aus_stand(je_item, z):
    return je_item.get(z.get("item_id")) or je_item.get(z.get("schluessel")) or {}


def _bild(z, i):
    """Zeile des Zettels mit der Qualitaet aus dem Stand, wenn der Zettel keine nennt."""
    return dict(z, qualitaet=z.get("qualitaet") if _ganz(z.get("qualitaet")) else i.get("qualitaet"))


def _lade_vorratskauf():
    """Das Rechenmodul des Einkaufszettels, oder None, solange es fehlt. Ein Fehler beim Laden steht im Protokoll."""
    try:
        return import_module(VORRATSKAUF, __package__)
    except ImportError as f:
        if getattr(f, "name", None) != "handel.auswertung.vorratskauf":
            protokoll.fehler("Versorgung: Einkaufszettel nicht geladen")
        return None
    except Exception:
        protokoll.fehler("Versorgung: Einkaufszettel nicht geladen")
        return None


def _zettel(modul, con, konfig, jetzt, stand):
    if modul is None:
        return None
    try:
        z = modul.zettel(con, konfig, jetzt, stand=stand)
    except Exception:
        protokoll.fehler("Versorgung: Einkaufszettel nicht berechnet")
        return None
    return z if isinstance(z, dict) else None


def _verlauf(modul, con, konfig, jetzt):
    if modul is None or not hasattr(modul, "verlauf"):
        return []
    try:
        v = modul.verlauf(con, konfig, jetzt, tage=30)
    except Exception:
        protokoll.fehler("Versorgung: Verlauf der Empfehlungen nicht gelesen")
        return []
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _zeilen(zettel, wo):
    return [z for z in (zettel or {}).get(wo) or () if isinstance(z, dict)]


