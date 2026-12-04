"""Sammler-Status (S1, doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md Abschnitt 3): laeuft der Sammler, und wie frisch sind
die Preise? Eine Funktion (lage) fuer den Block oben auf der Uebersicht und den Punkt im Seitenkopf.

Herzschlag: Der Dienst schreibt je Takt daten\\herzschlag.json (schreibe; zeit, takt, start, pid, version, quellen) und jede Minute
lauf.herzschlag in der Datenbank. Massgeblich ist der juengere der beiden, solange der Lauf nicht abgemeldet ist.

Ehrlich bei nur lesender Seite: Die Seite laeuft meist im selben Prozess wie der Sammler. Rot entsteht deshalb nur aus dem Alter des
Herzschlags (Takt haengt, Sammler beendet, oder ein Vorschau-Server liest die Datenbank ohne laufenden Sammler), nie daraus, dass
die Seite antwortet.

  gruen  Herzschlag hoechstens HERZ_ROT alt, Preise hoechstens PREIS_GELB alt, keine Quelle mit Fehler
  gelb   laeuft, aber: Preise alt; TSM-Preisdatei seit PREISDATEI_ALT nicht neu (TSM-App aus?); oeffentliche Quelle seit
         OEFFENTLICH_ALT ohne neuen Marktstand; eine Datei liess sich zuletzt nicht lesen
  rot    kein Herzschlag seit HERZ_ROT oder Lauf abgemeldet
"""

import json
import os
import time

from . import schranke

DATEI = "herzschlag.json"
HERZ_ROT = 180                   # Sekunden ohne Herzschlag: der Sammler gilt als stehend (Takt 5 s, Datenbank jede Minute)
PREIS_GELB = 75 * 60             # Preise aelter: gelb (wie bisher der Punkt im Kopf)
PREISDATEI_ALT = 3 * 3600        # TSM-Preisdatei seit so lange ohne neuen Stand: gelb (die App schreibt stuendlich)
OEFFENTLICH_ALT = 150 * 60       # oeffentliche Quelle: so lange ohne neuen Marktstand (stuendlicher Abruf) gilt sie als ausgefallen
FEHLER_ERGEBNISSE = ("fehler",)  # Ergebnis einer Quelle im Herzschlag, das gelb macht


# ---------------------------------------------------------------------------
# Herzschlag-Datei (Dienst)
# ---------------------------------------------------------------------------

def schreibe(daten, takt, start, quellen=None, jetzt=None):
    """Schreibt den Herzschlag in einem Zug (erst daneben, dann umbenennen). quellen: Liste von wache.Quelle (Name, letztes
    Ergebnis, Zeit). Fehler beim Schreiben gibt es nach oben (der Dienst faengt sie)."""
    q = {}
    for x in quellen or ():
        if getattr(x, "letztes_zeit", None):
            e = x.letztes or {}
            q[x.name] = dict(zeit=int(x.letztes_zeit), ergebnis=str(e.get("ergebnis") or ""), hinweis=str(e.get("hinweis") or "")[:200])
    info = dict(zeit=int(jetzt or time.time()), takt=int(takt), start=int(start or 0), pid=os.getpid(), quellen=q)
    try:
        from . import VERSION
        info["version"] = VERSION
    except ImportError:
        pass
    return schranke.schreibe_bytes(daten / DATEI, json.dumps(info, ensure_ascii=False, sort_keys=True).encode("utf8"))


def lies(daten):
    """Der zuletzt geschriebene Herzschlag als dict, sonst {}."""
    try:
        d = json.loads((daten / DATEI).read_text(encoding="utf8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


# ---------------------------------------------------------------------------
# Lage
# ---------------------------------------------------------------------------

def _hhmm(t, jetzt):
    if not t:
        return "–"
    heute = time.localtime(jetzt)[:3] == time.localtime(t)[:3]
    return time.strftime("%H:%M" if heute else "%d.%m. %H:%M", time.localtime(t))


def _dauer(s):
    s = int(max(0, s))
    if s < 90:
        return "%d s" % s
    if s < 2 * 3600:
        return "%d min" % (s // 60)
    if s < 48 * 3600:
        return "%d h" % (s // 3600)
    return "%d Tagen" % (s // 86400)


def _wert(con, sql, args=()):
    try:
        z = con.execute(sql, args).fetchone()
        return z[0] if z else None
    except Exception:
        return None


def _oeffentlich_an(konfig):
    try:
        from . import netz
        return bool(netz.an(konfig))
    except Exception:
        return False


def lage(con, konfig, jetzt, herz=None):
    """Zustand fuer Kopfblock und Kopfpunkt: dict(farbe gruen|gelb|rot, text (eine Zeile), kurz (fuer den Punkt), laeuft,
    herzschlag (Zeit), alter (s), takt, preise (Zeit des neuesten Preisstands), preise_tsm, preise_oeffentlich, gruende [Text],
    start). herz: Herzschlag-dict (Tests), sonst aus daten\\herzschlag.json."""
    herz = lies(konfig.daten) if herz is None else herz
    lauf = None
    try:
        lauf = con.execute("SELECT start, herzschlag, ende, pid FROM lauf ORDER BY id DESC LIMIT 1").fetchone()
    except Exception:
        pass
    offen = lauf is not None and lauf["ende"] is None
    if lauf is not None and not offen:
        schlag = lauf["ende"]                       # abgemeldet: der letzte Lauf endete dann
    else:
        schlag = lauf["herzschlag"] if lauf is not None else None
        if herz.get("zeit") and lauf is not None and (not lauf["pid"] or herz.get("pid") == lauf["pid"]):
            schlag = max(schlag or 0, int(herz["zeit"]))        # die Datei je Takt, nur vom selben Prozess
    alter = jetzt - schlag if schlag else None
    laeuft = offen and alter is not None and alter <= HERZ_ROT

    tsm = _wert(con, "SELECT MAX(download_time) FROM stand WHERE tag='AUCTIONDB_NON_COMMODITY_DATA' AND ausgewertet>0")
    tsm_gesehen = _wert(con, "SELECT 1 FROM datei_version WHERE quelle='preisdatei' LIMIT 1") is not None
    oeff_an = _oeffentlich_an(konfig)
    oeff = _wert(con, "SELECT MAX(quellzeit) FROM oeff_stand") if oeff_an else None
    oeff_bekannt = _wert(con, "SELECT MAX(bekannt_seit) FROM oeff_stand") if oeff_an else None
    preise = max([t for t in (tsm, oeff) if t] or [0]) or None

    gruende = []
    if preise is None:
        gruende.append("keine Preisdaten")
    elif jetzt - preise > PREIS_GELB:
        gruende.append("Preise seit %s nicht neu" % _dauer(jetzt - preise))
    if tsm_gesehen and tsm and jetzt - tsm > PREISDATEI_ALT and (preise is None or jetzt - preise <= PREIS_GELB):
        gruende.append("Preisdatei seit %s nicht neu – TSM-App aus?" % _dauer(jetzt - tsm))
    if oeff_an and (oeff_bekannt is None or jetzt - oeff_bekannt > OEFFENTLICH_ALT):
        letzte = None
        try:
            letzte = con.execute("SELECT stufe, text FROM zustand WHERE quelle='oeffentlich' ORDER BY id DESC LIMIT 1").fetchone()
        except Exception:
            pass
        if letzte is not None and letzte["stufe"] in ("warnung", "fehler"):
            gruende.append("öffentliche Quelle antwortet nicht")
        elif oeff_bekannt is not None:
            gruende.append("öffentliche Quelle seit %s ohne neuen Stand" % _dauer(jetzt - oeff_bekannt))
    for name, q in sorted((herz.get("quellen") or {}).items()):
        if isinstance(q, dict) and q.get("ergebnis") in FEHLER_ERGEBNISSE:
            gruende.append("%s ließ sich nicht lesen" % name)

    preis_text = "Preise von %s" % _hhmm(preise, jetzt) if preise else "keine Preise"
    if not laeuft:
        farbe = "rot"
        if schlag:
            text = "Sammler läuft nicht – letzter Lauf %s" % _hhmm(schlag, jetzt)
        else:
            text = "Sammler läuft nicht – noch nie gelaufen"
        if offen and schlag:
            gruende.insert(0, "seit %s kein Herzschlag" % _dauer(alter))
        kurz = "Sammler aus"
    elif gruende:
        farbe = "gelb"
        text = "Sammler läuft, aber %s" % gruende[0]
        kurz = preis_text
    else:
        farbe = "gruen"
        text = "Sammler läuft – letzter Lauf vor %s, %s" % (_dauer(alter), preis_text)
        kurz = preis_text
    return dict(farbe=farbe, text=text, kurz=kurz, laeuft=laeuft, herzschlag=schlag, alter=alter, takt=herz.get("takt"),
                start=lauf["start"] if lauf is not None else None, preise=preise, preise_tsm=tsm, preise_oeffentlich=oeff,
                preis_text=preis_text, gruende=gruende)


def kopfpunkt(lage_, jetzt, dauer):
    """(farbe, kurz, titel) fuer den Punkt im Seitenkopf (seiten.kopf.status): dieselbe Farbe und derselbe Satz wie der Block oben
    auf der Uebersicht (titel); sichtbar kurz das Alter der Preise. dauer: Formatierer fuer Sekunden (seiten.dauer)."""
    kurz = ("Preise %s alt" % dauer(jetzt - lage_["preise"])) if lage_["preise"] else "keine Preisdaten"
    return lage_["farbe"], kurz, lage_["text"]
