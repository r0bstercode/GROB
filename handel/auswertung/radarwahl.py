"""Markt-Radar der Uebersicht: was Rob ausgeblendet hat (S17, doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md Abschnitt 6l).

Ausblenden: Das Item erscheint nicht mehr im Markt-Radar (Seite und Spiel; spaeter auch im Markt-Ticker), bleibt aber in allen Daten.
Nicht mehr beobachten: zusaetzlich fliegt es aus beobachtung.toml, falls es dort steht. Zurueckholen: die Liste "Ausgeblendet" unter
dem Radar auf der Uebersicht.

Zwei Quellen, je Item gilt die juengste Wahl:
  Seite  Tabelle meta, Schluessel META: JSON {item-id: {"aus": 1|0, "zeit": t, "name": "...", "art": "aus"|"beobachten"}}.
  Spiel  Rechtsklick auf eine Radarzeile schreibt im Addon einen Eintrag der Art ART_SPIEL ({item = id}) in RobsHandelDB.eintraege,
         "zurückholen" unten in der Radar-Karte einen der Art ART_SPIEL_EIN; der Sammler legt jeden Eintrag unveraendert in addon_eintrag ab (sammler\\addon.py). Hier wird er nur gelesen.
Ausserdem hier: welche Items das Radar von sich aus weglaesst, weil sie keine Handelsware sind (handelsware).
"""

import json
import re

META = "radar_wahl"
ART_SPIEL = "radar_aus"
ART_SPIEL_EIN = "radar_ein"         # im Spiel zurueckgeholt ("n ausgeblendet · zurückholen" unten in der Radar-Karte)
ARTEN = ("aus", "beobachten")
# Handelsware (Vorschlag aus S17): Verkaufs- und Lagerzeilen erscheinen im Radar nur, wenn das Item stapelbar ist (kein Einzelstueck
# wie eine Waffe) und regional mindestens so viele Stueck am Tag verkauft werden. Einkauf und Eigenbedarf betreffen Rob immer.
MIN_VERKAUFT_JE_TAG = 5.0
RE_ITEMZEILE = re.compile(r'^\s*\[?\s*"i:(\d+)"')


def _nummer(schluessel):
    """Item-ID aus 'i:123' oder 'i:123::...' (sonst None)."""
    basis = str(schluessel or "").split("::")[0]
    if basis.startswith("i:") and basis[2:].isdigit() and int(basis[2:]) > 0:
        return int(basis[2:])
    return None


def _seite(con):
    try:
        z = con.execute("SELECT wert FROM meta WHERE schluessel=?", (META,)).fetchone()
        roh = json.loads(z[0]) if z and z[0] else {}
    except Exception:
        return {}
    aus = {}
    for k, v in (roh.items() if isinstance(roh, dict) else ()):
        if str(k).isdigit() and isinstance(v, dict) and isinstance(v.get("zeit"), int):
            aus[int(k)] = v
    return aus


def _spiel(con):
    """{item-id: (zeit, charakter, aus)} aus den Eintraegen des Addons: der juengste je Item (radar_aus = ausblenden,
    radar_ein = im Spiel zurueckgeholt). Bei gleicher Sekunde entscheidet die Reihenfolge des Einlesens."""
    aus = {}
    try:
        zeilen = con.execute("SELECT zeit, charakter, inhalt, art FROM addon_eintrag WHERE art IN (?,?) ORDER BY zeit, id",
                             (ART_SPIEL, ART_SPIEL_EIN)).fetchall()
    except Exception:
        return aus
    for zeit, charakter, inhalt, art in zeilen:
        try:
            nr = json.loads(inhalt).get("item")
        except Exception:
            continue
        if isinstance(nr, int) and not isinstance(nr, bool) and nr > 0:
            aus[nr] = (int(zeit or 0), charakter, art == ART_SPIEL)
    return aus


def stand(con):
    """Je Item die gueltige Wahl: {item-id: dict(aus, zeit, name, art, quelle 'seite'|'spiel')}; nur Items, zu denen es eine gibt."""
    aus = {}
    for nr, v in _seite(con).items():
        aus[nr] = dict(aus=bool(v.get("aus")), zeit=v["zeit"], name=str(v.get("name") or ""), art=v.get("art") if v.get("art") in ARTEN else "aus",
                       quelle="seite")
    for nr, (zeit, charakter, weg) in _spiel(con).items():
        if nr not in aus or zeit > aus[nr]["zeit"]:
            aus[nr] = dict(aus=weg, zeit=zeit, name=(aus.get(nr) or {}).get("name") or "", art="aus", quelle="spiel", charakter=charakter)
    return aus


def ausgeblendet(con):
    """Die Item-IDs, die Radar (und Ticker) nicht zeigen."""
    return {nr for nr, v in stand(con).items() if v["aus"]}


def liste(con):
    """Die ausgeblendeten Items fuer die Liste "Ausgeblendet", juengste zuerst: [dict(item, schluessel, name, zeit, art, quelle)]."""
    aus = [dict(v, item=nr, schluessel="i:%d" % nr) for nr, v in stand(con).items() if v["aus"]]
    aus.sort(key=lambda x: (-x["zeit"], x["item"]))
    return aus


def setze(con, nr, aus, jetzt, name="", art="aus"):
    """Eine Wahl von der Seite merken (aus=True ausblenden, False zurueckholen)."""
    if not isinstance(nr, int) or nr <= 0:
        raise ValueError("Unbekanntes Item")
    with con:
        z = con.execute("SELECT wert FROM meta WHERE schluessel=?", (META,)).fetchone()
        try:
            roh = json.loads(z[0]) if z and z[0] else {}
        except ValueError:
            roh = {}
        if not isinstance(roh, dict):
            roh = {}
        alt = roh.get(str(nr)) if isinstance(roh.get(str(nr)), dict) else {}
        roh[str(nr)] = dict(aus=1 if aus else 0, zeit=int(jetzt), name=str(name or alt.get("name") or "")[:80], art=art if art in ARTEN else "aus")
        con.execute("INSERT INTO meta (schluessel, wert) VALUES (?,?) ON CONFLICT(schluessel) DO UPDATE SET wert=excluded.wert",
                    (META, json.dumps(roh, ensure_ascii=False, sort_keys=True)))


def streiche_beobachtung(text, nr):
    """beobachtung.toml ohne die Zeilen des Items nr. Gibt (neuer Text, Zahl gestrichener Zeilen) zurueck. Gestrichen wird nur eine
    Zeile, die genau ein Item traegt ('["i:123", "Name"],' oder '"i:123",'); steht das Item zusammen mit anderen in einer Zeile,
    loest das ValueError aus (dann bitte von Hand). Kommentare und alles andere bleiben, wie sie sind."""
    zeilen = text.splitlines(keepends=True)
    bleibt, weg = [], 0
    for z in zeilen:
        treffer = re.findall(r'"i:(\d+)"', z)
        if str(nr) in treffer:
            if len(treffer) != 1 or not RE_ITEMZEILE.match(z):
                raise ValueError("Das Item steht in beobachtung.toml zusammen mit anderen in einer Zeile; bitte dort von Hand streichen")
            weg += 1
            continue
        bleibt.append(z)
    return "".join(bleibt), weg


def nicht_beobachten(konfig, nr):
    """Streicht das Item aus beobachtung.toml (der Sammler uebernimmt die neue Fassung und hebt die alte auf). Gibt die Zahl der
    gestrichenen Zeilen zurueck (0: stand nicht drin oder es gibt keine Datei). Die neue Fassung wird vor dem Schreiben geprueft."""
    from ..sammler import handdateien
    pfad = konfig.beobachtung
    try:
        roh = pfad.read_bytes()
    except FileNotFoundError:
        return 0
    bom = roh.startswith(b"\xef\xbb\xbf")
    text = roh.decode("utf-8-sig")
    neu, weg = streiche_beobachtung(text, nr)
    if not weg:
        return 0
    handdateien.lies_beobachtung(neu)            # wirft, wenn die Datei danach nicht mehr lesbar waere; dann bleibt sie, wie sie war
    from .. import schranke
    schranke.schreibe_bytes(pfad, (b"\xef\xbb\xbf" if bom else b"") + neu.encode("utf-8"))      # nur im Projektordner, erst daneben
    return weg


def handelsware(con, kandidaten):
    """Welche der Kandidaten {item-id: verkauft je Tag (Region) oder None} das Radar als Handelsware zeigt: stapelbar und mindestens
    MIN_VERKAUFT_JE_TAG am Tag. Fehlt eine Angabe, bleibt das Item (ohne Daten wird nichts versteckt). Gibt die Menge der IDs zurueck."""
    if not kandidaten:
        return set()
    stapel = {}
    nummern = sorted(kandidaten)
    for i in range(0, len(nummern), 400):
        teil = nummern[i:i + 400]
        for s, n in con.execute("SELECT s.schluessel, i.max_stack FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel IN (%s)"
                                % ",".join("?" * len(teil)), ["i:%d" % x for x in teil]):
            stapel[_nummer(s)] = n
    aus = set()
    for nr, vpt in kandidaten.items():
        st = stapel.get(nr)
        if isinstance(st, int) and st <= 1:
            continue                                # Einzelstueck (Waffe, Ruestung, Werkzeug)
        if isinstance(vpt, (int, float)) and not isinstance(vpt, bool) and vpt < MIN_VERKAUFT_JE_TAG:
            continue
        aus.add(nr)
    return aus


def verarbeite(con, konfig, item, was, name, jetzt):
    """Eingabe /radar der Uebersicht. was: aus, beobachten oder zurueck. Gibt die Meldung fuer die Seite zurueck."""
    nr = _nummer(item)
    if nr is None:
        raise ValueError("Unbekanntes Item")
    if was == "zurueck":
        setze(con, nr, False, jetzt, name)
        return "Wieder im Markt-Radar: %s." % (name or item)
    if was not in ARTEN:
        raise ValueError("Unbekannte Wahl")
    weg, problem = 0, None
    if was == "beobachten":
        try:
            weg = nicht_beobachten(konfig, nr)
        except Exception as ex:                  # ausgeblendet wird trotzdem; die Datei bleibt, wie sie war
            problem = str(ex)
            from .. import protokoll
            protokoll.log("Markt-Radar: %s nicht aus beobachtung.toml gestrichen: %s" % (item, ex), "warnung")
    setze(con, nr, True, jetzt, name, was)
    text = "Ausgeblendet: %s. Es steht nicht mehr im Markt-Radar; die Daten bleiben." % (name or item)
    if was == "beobachten":
        text += (" Nicht aus beobachtung.toml gestrichen: %s." % problem) if problem else (
            " Aus beobachtung.toml gestrichen." if weg else " In beobachtung.toml stand es nicht.")
    return text
