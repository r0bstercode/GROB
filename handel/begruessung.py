"""Antworten der Begruessung im Spiel (IN3, doku\\Installation-fuer-Laien-Plan-2026-12-03.md Abschnitt 4 Weg B Punkt 4 und Abschnitt 5).

Das Addon fragt beim ersten Oeffnen des GROB-Fensters (addon\\RobsHandel\\GrobBegruessung.lua) und legt die Antworten in seine
SavedVariables: RobsHandelDB.begruessung = { v = 1, stand, zeit, gezeigt, zweck = "ordnung"|"handel", zweckZeit, reserve = Kupfer,
reserveZeit, programm = "ja"|"nein", programmZeit }. Dieses Modul liest sie (wie der Sammler und die Einrichtung: lua_tabelle) und
macht daraus einen Vorschlag fuer die Einrichtung des Programms, damit nichts doppelt gefragt wird.

Grundsatz: nur lesen. Eine vorhandene einstellungen.toml gewinnt immer und wird nie still geaendert; weicht die Antwort im Spiel
ab, sagt abweichungen() das nur (die Seite /einrichtung zeigt es als Hinweis).

Der Zweck ("wofuer nutzt du GROB?": Ordnung oder Ordnung und Handels-Empfehlungen) hat keinen Schluessel in einstellungen.toml.
Die Seite /einrichtung zeigt ihn als Einstellung und laesst ihn aendern; die Wahl auf der Seite steht in der Datenbank (meta,
Schluessel META_ZWECK, mit Zeitstempel). Es gilt die juengere Wahl, ob im Spiel oder auf der Seite (wirksamer_zweck).

Wirkung (Welle 7): Bei der Wahl "ordnung" blendet die Seite den Handelsteil aus (zeigt(konfig, con, "handel") ist dann falsch).
Ausblenden heisst nur: Reiter, Karten und Zeilen fehlen; jede Adresse antwortet bei direktem Aufruf weiter und zeigt oben einen
Hinweis (seiten.ausgeblendet_hinweis). Ohne Wahl ist alles sichtbar wie bisher. Was dazugehoert, steht in HANDEL_TEIL; ob eine
Zeile der Empfehlungen dazugehoert, sagt handelszeile(). Das Spielfenster weiss davon noch nichts.
"""

from pathlib import Path

ZWECKE = ("ordnung", "handel")
PROGRAMM = ("ja", "nein")
STAENDE = ("neu", "bestand", "gezeigt", "fertig")
RESERVE_BIS = 10 ** 10                 # wie handel\\geld.py BIS und das Addon (1.000.000 Gold)
META_ZWECK = "zweck_wahl"           # Wahl auf der Seite /einrichtung: JSON {"zweck": ..., "zeit": ...}
ZWECK_TEXT = {"ordnung": "Ordnung (AH-Besuch, Raidkorb, Einkaufspreise)", "handel": "Ordnung und Handels-Empfehlungen"}
PROGRAMM_TEXT = {"ja": "Programm gewünscht", "nein": "nur das Addon"}


def _zeit(w):
    """Ein Zeitstempel (Sekunden) oder None."""
    if isinstance(w, bool) or not isinstance(w, (int, float)) or w <= 0:
        return None
    return int(w)


def aus_db(db):
    """Die Antworten aus einer gelesenen RobsHandelDB (dict) oder None, wenn es keine Begruessung gibt.

    Ergebnis: dict(stand, zweck, zweck_zeit, reserve_kupfer, reserve_zeit, programm, programm_zeit, zeit). Unbrauchbare Werte (falscher
    Typ, unbekanntes Wort, Reserve ausserhalb 0 .. 1.000.000 Gold) gelten als nicht beantwortet (None)."""
    if not isinstance(db, dict):
        return None
    b = db.get("begruessung")
    if not isinstance(b, dict):
        return None
    aus = dict(stand=b.get("stand") if b.get("stand") in STAENDE else None, zeit=_zeit(b.get("zeit")))
    aus["zweck"] = b.get("zweck") if b.get("zweck") in ZWECKE else None
    aus["zweck_zeit"] = _zeit(b.get("zweckZeit")) if aus["zweck"] else None
    r = b.get("reserve")
    if isinstance(r, float) and r.is_integer():
        r = int(r)
    aus["reserve_kupfer"] = r if isinstance(r, int) and not isinstance(r, bool) and 0 <= r <= RESERVE_BIS else None
    aus["reserve_zeit"] = _zeit(b.get("reserveZeit")) if aus["reserve_kupfer"] is not None else None
    aus["programm"] = b.get("programm") if b.get("programm") in PROGRAMM else None
    aus["programm_zeit"] = _zeit(b.get("programmZeit")) if aus["programm"] else None
    return aus


def beantwortet(antworten):
    """True, wenn wenigstens eine Frage beantwortet ist."""
    return bool(antworten) and any(antworten.get(k) is not None for k in ("zweck", "reserve_kupfer", "programm"))


def lies(sv_ordner, db=None):
    """Die Antworten aus <SavedVariables>\\RobsHandel.lua (oder aus einem schon gelesenen db) oder None. Liest nur; eine fehlende oder
    kaputte Datei gibt None."""
    if db is None:
        if not sv_ordner:
            return None
        from .sammler import lua_tabelle
        try:
            daten = (Path(sv_ordner) / "RobsHandel.lua").read_bytes()
            db = lua_tabelle.lies_datei_bytes(daten).get("RobsHandelDB")
        except (OSError, lua_tabelle.LuaFehler, RecursionError, ValueError):
            return None
    return aus_db(db)


def vorschlag(sv_ordner=None, db=None):
    """Der Vorschlag fuer die Einrichtung: dict(reserve_kupfer, zweck, zweck_zeit, programm, zeit, herkunft) mit nur den beantworteten Werten
    (fehlende sind None), oder None ohne Antworten. zeit: die juengste Antwort."""
    a = lies(sv_ordner, db)
    if not beantwortet(a):
        return None
    zeiten = [t for t in (a["zweck_zeit"], a["reserve_zeit"], a["programm_zeit"]) if t]
    zeit = max(zeiten) if zeiten else a.get("zeit")
    return dict(reserve_kupfer=a["reserve_kupfer"], zweck=a["zweck"], zweck_zeit=a["zweck_zeit"], programm=a["programm"], zeit=zeit,
                herkunft="gefunden in RobsHandel.lua (Begrüßung im Spiel%s)" % (", " + datum(zeit) if zeit else ""))


def datum(t):
    import datetime
    return datetime.datetime.fromtimestamp(t).strftime("%d.%m.%Y %H:%M")


def abweichungen(vorschlag_, konfig):
    """Wo die Antwort im Spiel von einer vorhandenen einstellungen.toml abweicht: [(Name, in der Datei, im Spiel)] in einfachen
    Worten. Die Datei gewinnt; das ist nur ein Hinweis. Heute vergleichbar: die eiserne Reserve (der Zweck hat noch keinen Schluessel
    in einstellungen.toml)."""
    if not vorschlag_ or konfig is None:
        return []
    from . import geld
    from .auswertung import reserve
    aus = []
    r = vorschlag_.get("reserve_kupfer")
    if r is not None:
        datei = reserve.reserve_kupfer(konfig)
        if datei != r:
            aus.append(("Eiserne Reserve", geld.text(datei, "genau") if datei else "keine (0)", geld.text(r, "genau") if r else "keine (0)"))
    return aus


def gemerkter_zweck(con):
    """Die Wahl auf der Seite /einrichtung: dict(zweck, zeit) oder None (nie gewaehlt, unlesbar)."""
    import json
    from .daten import db as dbm
    try:
        roh = dbm.meta_lies(con, META_ZWECK)
        w = json.loads(roh) if roh else None
    except Exception:
        return None
    if not isinstance(w, dict) or w.get("zweck") not in ZWECKE:
        return None
    return dict(zweck=w["zweck"], zeit=_zeit(w.get("zeit")))


def merke_zweck(con, zweck, jetzt):
    """Speichert die Wahl der Seite /einrichtung. ValueError bei einem unbekannten Zweck."""
    import json
    from .daten import db as dbm
    if zweck not in ZWECKE:
        raise ValueError("Unbekannte Wahl")
    with con:
        dbm.meta_setze(con, META_ZWECK, json.dumps(dict(zweck=zweck, zeit=int(jetzt))))


def wirksamer_zweck(spiel=None, gemerkt=None):
    """Welcher Zweck gilt: die juengere Wahl aus dem Spiel (vorschlag()/aus_db: zweck, zweck_zeit) und von der Seite
    (gemerkter_zweck). Gibt dict(zweck, zeit, quelle "spiel"|"seite") oder None (noch nie gewaehlt) zurueck. Bei gleicher Zeit
    gewinnt die Seite. Ohne Zeitstempel im Spiel gilt die Antwort im Spiel als aelter als jede Wahl auf der Seite."""
    kandidaten = []
    if spiel and spiel.get("zweck") in ZWECKE:
        kandidaten.append((spiel.get("zweck_zeit") or 0, 0, dict(zweck=spiel["zweck"], zeit=spiel.get("zweck_zeit"), quelle="spiel")))
    if gemerkt and gemerkt.get("zweck") in ZWECKE:
        kandidaten.append((gemerkt.get("zeit") or 0, 1, dict(zweck=gemerkt["zweck"], zeit=gemerkt.get("zeit"), quelle="seite")))
    if not kandidaten:
        return None
    return max(kandidaten, key=lambda k: (k[0], k[1]))[2]


# ---------------------------------------------------------------------------
# Wirkung der Wahl auf die Seite (die eine Stelle; die Seiten fragen nur zeigt())
# ---------------------------------------------------------------------------

TEILE = ("handel",)
# Was die Wahl "ordnung" auf der Seite ausblendet (nur zur Auskunft und fuer Tests; die Seiten pruefen jeweils zeigt(..., "handel")).
HANDEL_TEIL = (("handeln", "Reiter Kaufen, Herstellen und Chancen; Wetten und Zukauf zum Wiederverkauf in den uebrigen Reitern"),
               ("uebersicht", "Markt-Radar; Kaufchancen (Zeilen des Handelstopfs) und Handelstopf unter \"Heute handeln\""),
               ("analysen", "Reiter Erfolgsquote"),
               ("produktion", "Rezepte mit Zweck Handel (Potenzial, Lohnt, gekaufte Zutaten); Voreinstellung dort Eigenbedarf"))
_SPIEL_PUFFER = {}                    # (Pfad, mtime_ns, Groesse) -> vorschlag(); RobsHandel.lua wird nur nach einer Aenderung neu gelesen


def _spiel_vorschlag(sv_ordner):
    """vorschlag(sv_ordner), aber je Dateistand nur einmal gelesen (die Datei ist gross, die Seite fragt bei jedem Aufruf)."""
    if not sv_ordner:
        return None
    datei = Path(sv_ordner) / "RobsHandel.lua"
    try:
        st = datei.stat()
    except OSError:
        return None
    schluessel = (str(datei), st.st_mtime_ns, st.st_size)
    if schluessel not in _SPIEL_PUFFER:
        _SPIEL_PUFFER.clear()
        _SPIEL_PUFFER[schluessel] = vorschlag(sv_ordner)
    return _SPIEL_PUFFER[schluessel]


def zweck_jetzt(konfig=None, con=None):
    """Der gerade gueltige Zweck (wirksamer_zweck aus Spiel und Seite) oder None. Faellt nie aus: Fehler gelten als "nicht gewaehlt"."""
    try:
        spiel = _spiel_vorschlag(getattr(konfig, "sv_ordner", None)) if konfig is not None else None
    except Exception:
        spiel = None
    gemerkt = gemerkter_zweck(con) if con is not None else None
    try:
        return wirksamer_zweck(spiel, gemerkt)
    except Exception:
        return None


def zeigt(konfig=None, con=None, teil="handel"):
    """Soll die Seite diesen Teil zeigen? Falsch nur fuer teil "handel", wenn der gueltige Zweck "ordnung" ist; ohne Wahl,
    bei "handel" und bei jedem Fehler wahr (alles sichtbar wie bisher). ValueError bei einem unbekannten Teil."""
    if teil not in TEILE:
        raise ValueError("Unbekannter Teil: %r" % (teil,))
    w = zweck_jetzt(konfig, con)
    return not (w and w.get("zweck") == "ordnung")


def handelszeile(r):
    """Gehoert eine Zeile der Empfehlungen (auswertung.empfehlungen, gemeinsames Format) zum Handelsteil? Ja bei Topf oder Zweck
    "handel": Zukauf zum Wiederverkauf (Wette, Marktchance, Investition) und das Herstellen daraus. Versorgung, Listen, Berufe
    und der Verkauf aus dem Lager gehoeren zur Ordnung."""
    return isinstance(r, dict) and (r.get("topf") == "handel" or r.get("zweck") == "handel")
