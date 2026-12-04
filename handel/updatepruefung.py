"""Update-Pruefung (IN7, doku\\Installation-fuer-Laien-Plan-2026-12-03.md; Freigabe I5 von Rob am 04.12.2026).

Hoechstens einmal je 24 Stunden fragt GROB bei GitHub, welche Fassung die neueste ist (netz.neueste_fassung: genau die eine
Adresse netz.UPDATE_ADRESSE, nur mit [schalter] update_pruefung, Standard an). Ist sie neuer als die eigene, zeigt der Kopf der
Uebersicht einen Link auf den festen Download (DOWNLOAD). Heruntergeladen oder installiert wird nichts; das macht Rob selbst.

Zeitpunkt und Ergebnis stehen in der Datenbank (meta, Schluessel META, JSON): zeit (letzter Versuch), neueste (zuletzt gefundene
Fassung, bleibt bei einem Fehler stehen), fehler (Text des letzten Fehlers oder None). Fehler (kein Netz, Zeitlimit, unerwartete
Antwort) stoeren nie: Sie werden still gemerkt, der naechste Versuch kommt nach 24 Stunden.

Eigene Fassung: handel.VERSION, die eine Fassung von Programm und Addon (oberster Eintrag mit Nummer in handel\\aenderungen.py,
wie die Release-Marke v<Fassung>). Dieselbe Zahl steht im Kopf der Uebersicht, in daten\\lauf.json und im Installer.
Im Spiel: kopfdaten.abschnitt setzt kopf.neu (nur mit Hinweis), GrobKopf.lua zeigt dann "Neue Fassung x – /grob hallo".
"""

import json
import threading

from . import netz, protokoll
from .daten import db as dbm

DOWNLOAD = "https://github.com/r0bstercode/GROB/releases/latest/download/GROB-Setup.exe"
META = "update_pruefung"
ABSTAND = 24 * 3600              # Sekunden zwischen zwei Versuchen
FRUEHESTENS_NACH = 300           # Sekunden Laufzeit des Sammlers vor dem ersten Versuch (erst die eigenen Quellen)

VON_HAND_ABSTAND = 60           # Sekunden: "Jetzt nach neuer Fassung suchen" hoechstens einmal je Minute (GitHub nicht fluten)

_laeuft = threading.Lock()       # hoechstens ein Versuch zugleich
_versucht = [0]                  # Zeit des letzten Versuchs in diesem Prozess (falls die Datenbank ihn nicht aufnehmen konnte)


def eigene_fassung():
    """Die Fassung dieses Programms als Text, z. B. "0.35.0" (handel.VERSION, die eine Fassung von Programm und Addon), oder None."""
    from . import VERSION
    return VERSION if als_tupel(VERSION) is not None else None


def als_tupel(fassung):
    """"0.34.10" -> (0, 34, 10, 0); auf vier Stellen aufgefuellt, damit 0.35 und 0.35.0 gleich sind. None, wenn es keine Fassung ist."""
    if not isinstance(fassung, str) or not netz.RE_FASSUNG.match(fassung.strip()):
        return None
    teile = [int(x) for x in fassung.strip().split(".")]
    return tuple(teile + [0] * (4 - len(teile)))


def ist_neuer(fassung, eigene):
    """True, wenn fassung neuer ist als eigene (als Zahlen verglichen: 0.34.10 > 0.34.9). Unlesbares ist nie neuer."""
    a, b = als_tupel(fassung), als_tupel(eigene)
    return a is not None and b is not None and a > b


def zustand(con):
    """dict(zeit, neueste, fehler) aus der Datenbank oder None (noch nie geprueft oder unlesbar)."""
    try:
        roh = dbm.meta_lies(con, META)
        z = json.loads(roh) if roh else None
    except Exception:
        return None
    if not isinstance(z, dict) or not isinstance(z.get("zeit"), int):
        return None
    neueste = z.get("neueste")
    return dict(zeit=z["zeit"], neueste=neueste if als_tupel(neueste) is not None else None,
                fehler=z.get("fehler") if isinstance(z.get("fehler"), str) else None)


def faellig(con, konfig, jetzt=None):
    """True, wenn der Schalter an ist und der letzte Versuch mindestens ABSTAND her ist (oder in der Zukunft liegt: Uhr verstellt)."""
    if not netz.update_an(konfig):
        return False
    jetzt = jetzt or dbm.jetzt()
    z = zustand(con)
    return z is None or not 0 <= jetzt - z["zeit"] < ABSTAND


def _merke(con, jetzt, neueste, fehler):
    with con:
        dbm.meta_setze(con, META, json.dumps(dict(zeit=int(jetzt), neueste=neueste, fehler=fehler), ensure_ascii=False))


def pruefe_wenn_faellig(con, konfig, jetzt=None):
    """Hoechstens einmal je ABSTAND: fragt nach der neuesten Fassung und merkt das Ergebnis. Gibt den neuen Zustand zurueck oder
    None (nicht faellig, Schalter aus, laeuft schon). Loest nie eine Ausnahme aus."""
    if not _laeuft.acquire(blocking=False):
        return None
    try:
        jetzt = jetzt or dbm.jetzt()
        if not faellig(con, konfig, jetzt):
            return None
        if 0 <= jetzt - _versucht[0] < ABSTAND:
            return None
        alt = zustand(con)
        neueste, fehler = (alt or {}).get("neueste"), None
        _versucht[0] = int(jetzt)
        try:
            neueste = netz.neueste_fassung(konfig, con)
        except netz.NetzSperre:
            return None
        except Exception as ex:                       # NetzFehler und alles Unerwartete: still merken, morgen wieder
            fehler = str(ex)[:300] or type(ex).__name__
        try:
            _merke(con, jetzt, neueste, fehler)
        except Exception:
            return None
        if fehler:
            protokoll.log("Update-Prüfung: keine Antwort von GitHub (%s); nächster Versuch in 24 Stunden" % fehler[:120])
        elif ist_neuer(neueste, eigene_fassung()):
            protokoll.log("Update-Prüfung: neue Fassung %s ist da (eigene %s)" % (neueste, eigene_fassung()))
        return zustand(con)
    except Exception:
        return None
    finally:
        _laeuft.release()


def pruefe_jetzt(con, konfig, jetzt=None):
    """"Jetzt nach neuer Fassung suchen" (Seite Einrichtung, Symbol im Infobereich): fragt sofort, ohne die 24 Stunden abzuwarten,
    aber nur mit eingeschaltetem Schalter, ueber dieselbe Netzschranke (netz.neueste_fassung) und hoechstens einmal je
    VON_HAND_ABSTAND Sekunden (gezaehlt ab dem letzten Versuch, auch dem taeglichen). Merkt das Ergebnis wie die taegliche
    Pruefung (der Kopf der Uebersicht zeigt dann den Link). Gibt dict(art, ...) zurueck, nie eine Ausnahme:
      art "aus" (Schalter aus), "laeuft" (eine Pruefung laeuft gerade), "zu_oft" (gerade erst gefragt; zustand dabei),
      "neu" (fassung, eigene, adresse), "aktuell" (eigene), "kein_release", "fehler" (text)."""
    if not netz.update_an(konfig):
        return dict(art="aus")
    if not _laeuft.acquire(blocking=False):
        return dict(art="laeuft")
    try:
        jetzt = int(jetzt or dbm.jetzt())
        alt = zustand(con)
        zuletzt = max(_versucht[0], alt["zeit"] if alt else 0)
        if 0 <= jetzt - zuletzt < VON_HAND_ABSTAND:
            return dict(art="zu_oft", zustand=alt, warte=VON_HAND_ABSTAND - (jetzt - zuletzt))
        _versucht[0] = jetzt
        neueste, fehler = (alt or {}).get("neueste"), None
        try:
            neueste = netz.neueste_fassung(konfig, con)
        except netz.NetzSperre:
            return dict(art="aus")
        except Exception as ex:
            fehler = str(ex)[:300] or type(ex).__name__
        try:
            _merke(con, jetzt, neueste, fehler)
        except Exception:
            protokoll.fehler("Update-Prüfung von Hand: Ergebnis nicht gespeichert")
        protokoll.log("Update-Prüfung von Hand: %s" % (("keine Antwort von GitHub (%s)" % fehler[:120]) if fehler else (neueste or "noch kein Release")))
        return ergebnis(dict(zeit=jetzt, neueste=neueste, fehler=fehler))
    except Exception:
        protokoll.fehler("Update-Prüfung von Hand fehlgeschlagen")
        return dict(art="fehler", text="unerwarteter Fehler")
    finally:
        _laeuft.release()


def ergebnis(z):
    """Ein gemerkter Zustand (zustand()) als Ergebnis wie pruefe_jetzt: art "neu", "aktuell", "kein_release", "fehler" oder
    "nie" (noch nie gefragt)."""
    eigene = eigene_fassung()
    if not z:
        return dict(art="nie", eigene=eigene)
    if z.get("fehler"):
        return dict(art="fehler", text=z["fehler"], zeit=z["zeit"], eigene=eigene, neueste=z.get("neueste"))
    if ist_neuer(z.get("neueste"), eigene):
        return dict(art="neu", fassung=z["neueste"], eigene=eigene, adresse=DOWNLOAD, zeit=z["zeit"])
    if z.get("neueste") is None:
        return dict(art="kein_release", eigene=eigene, zeit=z["zeit"])
    return dict(art="aktuell", eigene=eigene, zeit=z["zeit"])


def ergebnis_text(erg):
    """Ein Satz in einfacher Sprache zu einem Ergebnis von pruefe_jetzt/ergebnis (ohne Link; fuer das Symbol im Infobereich)."""
    art = (erg or {}).get("art")
    if art == "neu":
        return "Neue Fassung %s ist da (du hast %s). Herunterladen: Übersicht oder Seite Einrichtung." % (erg["fassung"], erg.get("eigene") or "?")
    if art == "aktuell":
        return "Du hast die neueste Fassung %s." % (erg.get("eigene") or "?")
    if art == "kein_release":
        return "Bei GitHub gibt es noch keine Fassung zum Herunterladen."
    if art == "fehler":
        return "GitHub nicht erreichbar. Später noch einmal versuchen."
    if art == "zu_oft":
        return "Gerade erst nachgesehen. In einer Minute geht es wieder."
    if art == "laeuft":
        return "Die Suche läuft gerade."
    if art == "aus":
        return "Die Suche nach neuen Fassungen ist ausgeschaltet."
    return "Noch nie nach einer neuen Fassung gesucht."


def hinweis(con, konfig):
    """Fuer den Kopf der Uebersicht: dict(fassung, eigene, adresse), wenn GitHub eine neuere Fassung gemeldet hat, sonst None.
    Mit ausgeschaltetem Schalter kein Hinweis (der gemerkte Stand koennte alt sein)."""
    try:
        if not netz.update_an(konfig):
            return None
        z = zustand(con)
        eigene = eigene_fassung()
        if z is None or not ist_neuer(z["neueste"], eigene):
            return None
        return dict(fassung=z["neueste"], eigene=eigene, adresse=DOWNLOAD)
    except Exception:
        return None


def _faden(konfig):
    con = None
    try:
        con = dbm.verbinde(konfig.db_pfad)
        pruefe_wenn_faellig(con, konfig)
    except Exception:
        pass
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass


def im_takt(con, konfig, gestartet, jetzt=None):
    """Aufruf aus dem Sammlertakt (dienst.py, einmal je Minute): Ist eine Pruefung faellig (und der Sammler laeuft schon
    FRUEHESTENS_NACH Sekunden), laeuft sie in einem eigenen Faden mit eigener Verbindung, damit ein Zeitlimit den Takt nicht
    aufhaelt. Gibt den Faden zurueck oder None. Nie mit Ausnahme."""
    try:
        jetzt = jetzt or dbm.jetzt()
        if jetzt - gestartet < FRUEHESTENS_NACH or _laeuft.locked() or not faellig(con, konfig, jetzt):
            return None
        f = threading.Thread(target=_faden, args=(konfig,), name="updatepruefung", daemon=True)
        f.start()
        return f
    except Exception:
        return None
