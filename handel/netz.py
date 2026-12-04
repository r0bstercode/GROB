"""Netzschranke: Jede ausgehende Verbindung des Programms laeuft durch hole() oder neueste_fassung() in dieser Datei (Plan 17.6).

Erlaubt sind nur lesende Abrufe (GET) einer festen Adressliste, und nur wenn Schalter 2 ([schalter] oeffentliche_quellen)
eingeschaltet ist. Die Anfrage enthaelt nichts von Rob: keine Namen, keine Bestaende, kein Konto. In der Adresse stehen
nur Marktschluessel, Item-Nummern, Zeitraeume und Seitenangaben. Jeder Versuch wird mit Zeit, Ziel, Status, Groesse und
Dauer in der Tabelle netz_abruf protokolliert. Kein anderes Modul darf urllib.request, http.client oder socket benutzen.

Dazu genau eine weitere Adresse (IN7/I5, Rob 04.12.2026): GET UPDATE_ADRESSE (GitHub, neueste Fassung von GROB), nur mit dem
eigenen Schalter [schalter] update_pruefung, ueber neueste_fassung(). GitHub antwortet mit einer Umleitung auf die Seite des
neuesten Release; gelesen wird nur die Fassung aus dem Location-Kopf, der Umleitung wird nicht gefolgt. Heruntergeladen oder
ausgefuehrt wird nichts.
"""

import http.client
import json
import re
import threading
import time
import urllib.parse

from .daten import db as dbm

# Anbieter -> (Rechner, Pfadanfang). Nichts ausserhalb dieser Liste ist erreichbar.
ERLAUBT = {
    "foreverah": ("forever-ah.com", "/v1/"),
}
QUELLENANGABE = {
    "foreverah": "Forever AH (forever-ah.com), Daten aus Blizzards Battle.net API",
}
KENNUNG = "WoWTrader-lokal/0.1 (privater Lesezugriff, hoechstens eine Anfrage je Sekunde)"
ABSTAND = 1.1            # Sekunden zwischen zwei Anfragen (der Anbieter bittet um etwa eine je Sekunde)
ZEITLIMIT = 40
WARTE_HOECHSTENS = 120   # so lange wird ein Retry-After hoechstens abgewartet
RE_PFAD = re.compile(r"^[A-Za-z0-9/_-]{1,120}$")
RE_WERT = re.compile(r"^[A-Za-z0-9:,._-]{1,400}$")

# Update-Pruefung (IN7): die einzige Adresse ausserhalb von ERLAUBT, genau so und nur lesend.
UPDATE_ANBIETER = "github"
UPDATE_ADRESSE = "https://github.com/r0bstercode/GROB/releases/latest"
UPDATE_TAG = "https://github.com/r0bstercode/GROB/releases/tag/v"          # Anfang des erwarteten Umleitungsziels
UPDATE_OHNE_RELEASE = ("https://github.com/r0bstercode/GROB/releases", "https://github.com/r0bstercode/GROB/releases/")
RE_FASSUNG = re.compile(r"^\d{1,4}(\.\d{1,4}){1,3}$")
UPDATE_KENNUNG = "GROB-Updatepruefung (einmal am Tag)"
UPDATE_ZEITLIMIT = 20

_sperre = threading.Lock()
_zuletzt = [0.0]


class NetzSperre(PermissionError):
    """Der Abruf ist nicht erlaubt: Schalter aus, Adresse nicht in der Liste oder unzulaessige Angabe."""


class NetzFehler(OSError):
    """Der Abruf ist gescheitert. status ist der HTTP-Status oder None (keine Antwort)."""

    def __init__(self, status, text, ziel):
        super().__init__("%s: %s (%s)" % (status if status is not None else "keine Antwort", text, ziel))
        self.status = status
        self.text = text
        self.ziel = ziel


_verbindung = {}             # Rechner -> offene Verbindung. Gehalten, weil der Aufbau je Abruf rund vier Sekunden kostete (gemessen am 29.11.2026).


def _transport(url, zeitlimit):
    """Der einzige Ort, an dem wirklich eine Verbindung entsteht. Gibt (status, kopf, bytes) zurueck.

    Eine Verbindung je Rechner bleibt offen und wird wiederverwendet. Umleitungen werden nicht verfolgt: Eine Antwort 3xx
    kommt als Status zurueck und gilt als Fehler, weil sie aus der Adressliste herausfuehren koennte.
    """
    teile = urllib.parse.urlsplit(url)
    if url == UPDATE_ADRESSE:
        # Update-Pruefung: eine frische Verbindung, danach zu (einmal am Tag). Accept text/html: Mit application/json antwortet
        # GitHub hier nicht mit der Umleitung, sondern mit Daten.
        con = http.client.HTTPSConnection(teile.hostname, timeout=zeitlimit)
        try:
            con.request("GET", teile.path, headers={"User-Agent": UPDATE_KENNUNG, "Accept": "text/html", "Connection": "close"})
            antwort = con.getresponse()
            return antwort.status, dict(antwort.getheaders()), antwort.read(4096)
        finally:
            con.close()
    if teile.scheme != "https" or teile.hostname not in {r for r, _ in ERLAUBT.values()}:
        raise NetzSperre("Adresse ausserhalb der Liste: %s" % url)
    ziel = teile.path + (("?" + teile.query) if teile.query else "")
    for versuch in (0, 1):
        con = _verbindung.get(teile.hostname)
        if con is None:
            con = _verbindung[teile.hostname] = http.client.HTTPSConnection(teile.hostname, timeout=zeitlimit)
        try:
            con.request("GET", ziel, headers={"User-Agent": KENNUNG, "Accept": "application/json", "Connection": "keep-alive"})
            antwort = con.getresponse()
            return antwort.status, dict(antwort.getheaders()), antwort.read()
        except (http.client.HTTPException, OSError):
            # die gehaltene Verbindung war vom Anbieter geschlossen: einmal mit einer frischen versuchen
            try:
                con.close()
            finally:
                _verbindung.pop(teile.hostname, None)
            if versuch:
                raise


TRANSPORT = _transport      # Tests setzen hier eine Attrappe ein
SCHLAF = time.sleep


def an(konfig):
    return konfig["schalter"].get("oeffentliche_quellen") is True


def update_an(konfig):
    """Schalter der Update-Pruefung ([schalter] update_pruefung), unabhaengig von Schalter 2."""
    return konfig["schalter"].get("update_pruefung") is True


def fassung_aus_umleitung(ort):
    """Die Fassung aus dem Location-Kopf der Antwort auf UPDATE_ADRESSE: "0.35.0" fuer .../releases/tag/v0.35.0, None fuer
    .../releases (noch kein Release). Alles andere loest NetzFehler aus (streng: nur dieses Repository, danach nur Ziffern und Punkte)."""
    ort = (ort or "").strip()
    if ort in UPDATE_OHNE_RELEASE:
        return None
    if ort.startswith(UPDATE_TAG):
        fassung = ort[len(UPDATE_TAG):]
        if RE_FASSUNG.match(fassung):
            return fassung
    raise NetzFehler(None, "unerwartetes Umleitungsziel: %s" % ort[:120], UPDATE_ADRESSE)


def neueste_fassung(konfig, con):
    """Fragt GitHub einmal nach der neuesten Fassung (UPDATE_ADRESSE) und gibt sie als Text zurueck, z. B. "0.35.0"; None, wenn
    es noch kein Release gibt (404 oder Umleitung auf die Release-Liste). Ein Versuch, keine Wiederholung, der Umleitung wird
    nicht gefolgt. Loest NetzSperre aus, wenn [schalter] update_pruefung aus ist, und NetzFehler bei allem Unerwarteten (keine
    Antwort, Zeitlimit, anderer Status, fremdes Umleitungsziel). Jeder Versuch steht in netz_abruf (anbieter "github")."""
    if not update_an(konfig):
        raise NetzSperre("Schalter update_pruefung ist aus: kein Abruf")
    with _sperre:
        rest = ABSTAND - (time.monotonic() - _zuletzt[0])
        if rest > 0:
            SCHLAF(rest)
        beginn = time.monotonic()
        try:
            status, kopf, daten = TRANSPORT(UPDATE_ADRESSE, UPDATE_ZEITLIMIT)
            fehler = None
        except NetzSperre:
            raise
        except Exception as ex:             # keine Antwort: Namensaufloesung, Zeitueberschreitung, Verbindungsabbruch
            status, kopf, daten, fehler = None, {}, b"", "%s: %s" % (type(ex).__name__, ex)
        _zuletzt[0] = time.monotonic()
        dauer = int((_zuletzt[0] - beginn) * 1000)
    daten = daten or b""
    try:
        if fehler is not None:
            raise NetzFehler(None, fehler[:200], UPDATE_ADRESSE)
        if status == 404:
            return None
        if status in (301, 302, 303, 307, 308):
            ort = {str(k).lower(): v for k, v in (kopf or {}).items()}.get("location")
            return fassung_aus_umleitung(ort)
        raise NetzFehler(status, "unerwartete Antwort", UPDATE_ADRESSE)
    except NetzFehler as ex:
        fehler = ex.text
        raise
    finally:
        _protokolliere(con, UPDATE_ANBIETER, UPDATE_ADRESSE, status, len(daten), dauer, fehler[:300] if fehler else None)


def adresse(anbieter, pfad, parameter=None):
    """Baut die Adresse aus der Erlaubnisliste. Loest NetzSperre aus, wenn etwas nicht passt."""
    if anbieter not in ERLAUBT:
        raise NetzSperre("Unbekannter Anbieter: %s" % anbieter)
    rechner, anfang = ERLAUBT[anbieter]
    pfad = str(pfad).lstrip("/")
    if not RE_PFAD.match(pfad) or ".." in pfad or "//" in pfad:
        raise NetzSperre("Unzulaessiger Pfad: %s" % pfad)
    paare = []
    for name, wert in (parameter or {}).items():
        wert = str(wert)
        if not re.fullmatch(r"[a-z_]{1,20}", name) or not RE_WERT.match(wert):
            raise NetzSperre("Unzulaessige Angabe in der Anfrage: %s" % name)
        paare.append((name, wert))
    return "https://%s%s%s%s" % (rechner, anfang, pfad, ("?" + urllib.parse.urlencode(paare)) if paare else "")


def _protokolliere(con, anbieter, ziel, status, groesse, dauer_ms, fehler):
    if con is None:
        return
    try:
        with con:
            con.execute("INSERT INTO netz_abruf (zeit, anbieter, ziel, status, bytes, dauer_ms, fehler) VALUES (?,?,?,?,?,?,?)",
                        (dbm.jetzt(), anbieter, ziel, status, groesse, dauer_ms, fehler))
    except Exception:
        pass             # das Protokoll darf den Abruf nicht verhindern; der Aufrufer meldet Fehler selbst


def hole(konfig, con, anbieter, pfad, parameter=None, versuche=3):
    """Ruft eine Adresse der Erlaubnisliste lesend ab und gibt das JSON zurueck.

    Haelt den Abstand zwischen zwei Anfragen ein, wartet bei 429 das Retry-After ab und versucht es bei 5xx und
    Zeitueberschreitung erneut. Loest NetzSperre aus, wenn der Schalter aus ist, und NetzFehler, wenn es nicht klappt.
    """
    if not an(konfig):
        raise NetzSperre("Schalter 2 (oeffentliche_quellen) ist aus: kein Abruf")
    ziel = adresse(anbieter, pfad, parameter)
    letzter = None
    for versuch in range(versuche):
        with _sperre:
            rest = ABSTAND - (time.monotonic() - _zuletzt[0])
            if rest > 0:
                SCHLAF(rest)
            beginn = time.monotonic()
            try:
                status, kopf, daten = TRANSPORT(ziel, ZEITLIMIT)
                fehler = None
            except Exception as ex:         # keine Antwort: Namensaufloesung, Zeitueberschreitung, Verbindungsabbruch
                status, kopf, daten, fehler = None, {}, b"", "%s: %s" % (type(ex).__name__, ex)
            _zuletzt[0] = time.monotonic()
            dauer = int((_zuletzt[0] - beginn) * 1000)
        if status == 200:
            try:
                inhalt = json.loads(daten.decode("utf-8"))
            except ValueError as ex:
                _protokolliere(con, anbieter, ziel, status, len(daten), dauer, "kein JSON: %s" % ex)
                raise NetzFehler(status, "Antwort ist kein JSON", ziel) from None
            _protokolliere(con, anbieter, ziel, status, len(daten), dauer, None)
            return inhalt
        text = fehler or daten[:200].decode("utf-8", "replace")
        _protokolliere(con, anbieter, ziel, status, len(daten), dauer, text[:300])
        letzter = NetzFehler(status, text[:200], ziel)
        if status == 429:
            try:
                warte = float({k.lower(): v for k, v in kopf.items()}.get("retry-after", "10"))
            except ValueError:
                warte = 10.0
            if warte > WARTE_HOECHSTENS:
                break
            SCHLAF(max(1.0, warte))
        elif status is None or status >= 500:
            SCHLAF(2.0 * (versuch + 1))
        else:
            break                           # 4xx: ein neuer Versuch aendert nichts
    raise letzter
