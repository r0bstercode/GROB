"""Schreibschranke: Jede Schreiboperation des Programms laeuft hier durch.

Erlaubt ist der Projektordner. Im Spielordner ist genau ein Ordner erlaubt, Interface\\AddOns\\RobsHandel, und dort
fuer das laufende Tool nur Daten.lua (und Daten.lua.neu beim Schreiben). Die uebrigen Dateien des Addons legt allein der
Kopierschritt dorthin, mit einer festen Namensliste. Seit dem 1.12.2026 kommt ein zweiter Ordner dazu, der Datenordner
Interface\\AddOns\\RobsHandelDaten (VT1): dort nur seine TOC und Daten.lua. Alles andere loest SchreibSperre aus.
Lesen ist nicht beschraenkt und geht nicht durch diese Datei.
"""

from pathlib import Path

PROJEKT = Path(__file__).resolve().parent.parent


class SchreibSperre(PermissionError):
    """Ein Schreibzugriff ausserhalb der Erlaubnisliste wurde verhindert."""


def erlaubt(pfad, wurzel=None):
    """Gibt den aufgeloesten Pfad zurueck, wenn er im Projektordner liegt. Sonst SchreibSperre."""
    wurzel = Path(wurzel or PROJEKT).resolve()
    ziel = Path(pfad).resolve()
    if ziel != wurzel and wurzel not in ziel.parents:
        raise SchreibSperre("Schreiben ausserhalb des Projektordners ist gesperrt: %s" % ziel)
    return ziel


def ordner(pfad):
    """Legt einen Ordner im Projekt an (falls noetig) und gibt ihn zurueck."""
    ziel = erlaubt(pfad)
    ziel.mkdir(parents=True, exist_ok=True)
    return ziel


def oeffne(pfad, modus="w", **kw):
    """Oeffnet eine Datei zum Schreiben. Nur im Projektordner."""
    if not any(z in modus for z in "wax+"):
        raise ValueError("oeffne() ist nur fuer Schreibzugriffe gedacht")
    ziel = erlaubt(pfad)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    return open(ziel, modus, **kw)


def schreibe_bytes(pfad, daten):
    """Schreibt eine Datei in einem Zug: erst daneben, dann umbenennen."""
    ziel = erlaubt(pfad)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    neu = ziel.with_name(ziel.name + ".neu")
    erlaubt(neu)
    with open(neu, "wb") as f:
        f.write(daten)
    neu.replace(ziel)
    return ziel


def loesche(pfad):
    """Loescht eine Datei im Projektordner."""
    ziel = erlaubt(pfad)
    if ziel.exists():
        ziel.unlink()


# ---------------------------------------------------------------------------
# Der Addon-Ordner im Spiel: Interface\\AddOns\\RobsHandel und sonst nichts
# ---------------------------------------------------------------------------

ADDON_NAME = "RobsHandel"
ADDON_DATEN = ("Daten.lua", "Daten.lua.neu")


def ist_spielordner(pfad):
    """True, wenn pfad ein Spielordner ist (der Ordner _forever_: mit Ordner WTF oder Datei Wow.exe; wie einrichtung._ist_client)."""
    p = Path(pfad)
    return (p / "WTF").is_dir() or (p / "Wow.exe").is_file()


def lege_addons_ordner_an(spielordner):
    """Nur fuer den Kopierschritt auf einem frischen Client: legt im erkannten Spielordner (ist_spielordner) die Ordner Interface und
    Interface\\AddOns an, falls sie fehlen, und sonst nichts. Gibt den Ordner AddOns zurueck. SchreibSperre, wenn spielordner kein
    Spielordner ist oder an der Stelle von Interface/AddOns etwas anderes als ein Ordner liegt."""
    spiel = Path(spielordner).resolve()
    if not spiel.is_dir() or not ist_spielordner(spiel):
        raise SchreibSperre("Kein Spielordner (weder WTF noch Wow.exe): %s" % spiel)
    interface = spiel / "Interface"
    addons = interface / "AddOns"
    for o in (interface, addons):
        if not o.exists():
            o.mkdir()
        if o.resolve() != o or not o.is_dir():        # keine Verknuepfung nach draussen, keine Datei mit dem Namen
            raise SchreibSperre("Hier erwartet der Kopierschritt einen Ordner: %s" % o)
    return addons


def _addons_fuer(ordner):
    """Der Ordner AddOns ueber einem Addon- oder Datenordner (schon geprueft auf ...\\Interface\\AddOns\\<Name>). Fehlt er, legt ihn
    lege_addons_ordner_an im Spielordner darueber an, wenn das ein Spielordner ist; sonst SchreibSperre."""
    if not ordner.parent.is_dir():
        if not ist_spielordner(ordner.parent.parent.parent):
            raise SchreibSperre("Der Ordner AddOns fehlt: %s" % ordner.parent)
        lege_addons_ordner_an(ordner.parent.parent.parent)
    return ordner.parent


def addon_ordner(pfad):
    """Gibt den aufgeloesten Pfad zurueck, wenn er auf ...\\Interface\\AddOns\\RobsHandel endet. Sonst SchreibSperre."""
    ziel = Path(pfad).resolve()
    if ziel.name != ADDON_NAME or ziel.parent.name != "AddOns" or ziel.parent.parent.name != "Interface":
        raise SchreibSperre("Kein Addon-Ordner von GROB (Ordner RobsHandel): %s" % ziel)
    return ziel


def _addon_datei(pfad, name, erlaubte):
    ziel = addon_ordner(pfad)
    if name not in erlaubte or Path(name).name != name or name in (".", ".."):
        raise SchreibSperre("Diese Datei darf nicht in den Addon-Ordner: %s" % name)
    return ziel / name


def schreibe_addon_daten(pfad, daten, anlegen=False):
    """Schreibt Daten.lua im Addon-Ordner: erst Daten.lua.neu, dann umbenennen. Ohne anlegen=True nur in einen vorhandenen Ordner."""
    ziel = _addon_datei(pfad, ADDON_DATEN[0], ADDON_DATEN)
    neu = _addon_datei(pfad, ADDON_DATEN[1], ADDON_DATEN)
    if not ziel.parent.is_dir():
        if not anlegen or not ziel.parent.parent.is_dir():
            raise SchreibSperre("Der Addon-Ordner fehlt: %s" % ziel.parent)
        ziel.parent.mkdir()
    with open(neu, "wb") as f:
        f.write(daten)
    neu.replace(ziel)
    return ziel


def installiere_addon_datei(pfad, name, daten, erlaubte):
    """Nur fuer den Kopierschritt: legt eine Datei aus der Namensliste der TOC in den Addon-Ordner."""
    if name in ADDON_DATEN or not name.endswith((".lua", ".toc")):
        raise SchreibSperre("Diese Datei legt der Kopierschritt nicht an: %s" % name)
    ziel = _addon_datei(pfad, name, erlaubte)
    if not ziel.parent.is_dir():
        _addons_fuer(ziel.parent)                       # frischer Client: Interface\\AddOns im Spielordner anlegen
        ziel.parent.mkdir()
    with open(ziel, "wb") as f:
        f.write(daten)
    return ziel


def entferne_addon_datei(pfad, name):
    """Nur fuer den Kopierschritt: entfernt eine Datei, die er frueher selbst dorthin gelegt hat."""
    if name in ADDON_DATEN or not name.endswith((".lua", ".toc")):
        raise SchreibSperre("Diese Datei entfernt der Kopierschritt nicht: %s" % name)
    ziel = addon_ordner(pfad) / Path(name).name
    if ziel.is_file():
        ziel.unlink()


# ---------------------------------------------------------------------------
# Der Datenordner im Spiel (VT1): Interface\\AddOns\\RobsHandelDaten. Dort liegen nur die TOC und Daten.lua des Programms.
# Den Ordner legt allein der Kopierschritt an; das laufende Tool schreibt nur Daten.lua in einen vorhandenen Ordner.
# ---------------------------------------------------------------------------

DATENORDNER_NAME = "RobsHandelDaten"
DATENORDNER_DATEIEN = ("RobsHandelDaten.toc", "Daten.lua")


def datenordner(pfad):
    """Gibt den aufgeloesten Pfad zurueck, wenn er auf ...\\Interface\\AddOns\\RobsHandelDaten endet. Sonst SchreibSperre."""
    ziel = Path(pfad).resolve()
    if ziel.name != DATENORDNER_NAME or ziel.parent.name != "AddOns" or ziel.parent.parent.name != "Interface":
        raise SchreibSperre("Kein Datenordner von GROB (Ordner RobsHandelDaten): %s" % ziel)
    return ziel


def schreibe_datenordner(pfad, name, daten, anlegen=False):
    """Schreibt die TOC oder Daten.lua im Datenordner: erst name.neu, dann umbenennen. Ohne anlegen=True nur in einen vorhandenen Ordner."""
    ordner = datenordner(pfad)
    if name not in DATENORDNER_DATEIEN:
        raise SchreibSperre("Diese Datei darf nicht in den Datenordner: %s" % name)
    if not ordner.is_dir():
        if not anlegen:
            raise SchreibSperre("Der Datenordner fehlt: %s" % ordner)
        _addons_fuer(ordner)                            # frischer Client: Interface\\AddOns im Spielordner anlegen
        ordner.mkdir()
    ziel, neu = ordner / name, ordner / (name + ".neu")
    with open(neu, "wb") as f:
        f.write(daten)
    neu.replace(ziel)
    return ziel


def entferne_alte_addon_daten(pfad):
    """Nur fuer den Kopierschritt (VT1): entfernt Daten.lua (und ein liegengebliebenes Daten.lua.neu) aus dem Addon-Ordner, aber nur,
    wenn der Datenordner daneben schon eine Daten.lua hat."""
    ordner = addon_ordner(pfad)
    if not (ordner.parent / DATENORDNER_NAME / "Daten.lua").is_file():
        raise SchreibSperre("Daten.lua ist noch nicht im Datenordner; die alte bleibt: %s" % ordner)
    for name in ADDON_DATEN:
        if (ordner / name).is_file():
            (ordner / name).unlink()
