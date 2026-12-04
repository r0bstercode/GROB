"""Auftrag aus dem Spiel: "Für Beruf leveln einkaufen" (S4 mit Robs Klarstellung zu S20/S21, Entscheidungen O4, O5, O11).

Das Addon legt die Liste nicht selbst an. Es schreibt einen Eintrag der Art ART ("berufsliste") in RobsHandelDB.eintraege
(ListenEdit.lua, RH.Liste.BerufsAuftrag), der Sammler legt ihn unveraendert in addon_eintrag ab (sammler\\addon.py). Hier wird er
verarbeitet: dieselbe Rechnung wie die Seite Listen > Für Beruf leveln einkaufen (berufleveln.vorschau, dann berufleveln.speichere),
also Wagen mit Zweck beruf, Vorhaben mit Ziel und (beim Gold-Budget) Budget. Die Antwort geht ueber den Export (grobexport\\berufsvorlage.py,
Feld a) zurueck ins Spiel; bis dahin zeigt das Spiel "wird vom Programm angelegt".

Eintrag (inhalt): c Charakter-Schluessel ("Name-Realm" wie charaktere.sicht), b Beruf (Kennung wie rezept_alle, z. B. "tailoring"),
z Ziel (berufleveln.ZIELE: "300", "plus100", "rang", "gold"), g Gold-Budget in Kupfer (nur bei "gold").

Einmal je Eintrag: Jeder Auftrag hat eine Kennung (Generation, Charakter, nr, zeit; dieselbe Zeile in addon_eintrag ist UNIQUE ueber
nr, zeit, charakter, art). Bevor eine Liste entsteht, steht die Kennung in meta (META, Zustand "laeuft"); ein zweites Lesen desselben
Eintrags findet sie und legt nichts an. Bricht ein Lauf mitten im Anlegen ab, bleibt der Zustand "laeuft": Dann sucht der naechste
Lauf die Liste mit diesem Auftrag im Vorhaben (Feld auftrag) und antwortet mit ihr; findet er keine, antwortet er "unterbrochen"
(lieber einmal neu klicken als zwei Listen). Zweimal geklickt (zwei Eintraege mit gleichem Charakter, Beruf, Ziel und Budget innerhalb
von DOPPELT_SEKUNDEN): der zweite bekommt die Liste des ersten, solange sie offen ist.

Antworten (antworten): je Auftrag dict(nr, t, l "L<id>" oder f Fehlercode, bis, k erwartete Kosten); Fehlercodes FEHLER. Die Saetze
dazu baut das Addon (DE und EN).

Einstieg nach dem Einlesen: nach_einlesen(con, konfig, jetzt) (wirft nie, gibt einen kurzen Text fuer den Hinweis zurueck).
"""

import json

from ..daten import db as dbm
from . import berufleveln as bl, listen

ART = "berufsliste"
META = "berufsauftrag:%s"
DOPPELT_SEKUNDEN = 600
ANTWORT_TAGE = 14
MAX_ANTWORTEN = 10
FEHLER = ("unbekannt", "fertig", "kein_weg", "nichts", "budget", "unterbrochen", "fehler")


def kennung(generation, charakter, nr, zeit):
    return "%s|%s|%d|%d" % (generation or "", charakter or "", int(nr), int(zeit))


def _lies(con, k):
    try:
        w = dbm.meta_lies(con, META % k)
        d = json.loads(w) if w else None
    except (ValueError, TypeError):
        return None
    return d if isinstance(d, dict) else None


def _merke(con, k, d):
    with con:
        dbm.meta_setze(con, META % k, json.dumps(d, sort_keys=True, ensure_ascii=False))


class AuftragFehler(ValueError):
    def __init__(self, code, text=""):
        ValueError.__init__(self, text or code)
        self.code = code


def _ganz(w):
    return isinstance(w, int) and not isinstance(w, bool)


def pruefe(con, inhalt):
    """Prueft den Inhalt eines Eintrags. Gibt (charakter, beruf, ziel, budget) zurueck; AuftragFehler sonst."""
    if not isinstance(inhalt, dict):
        raise AuftragFehler("unbekannt", "Eintrag ohne Inhalt")
    c, b, z, g = inhalt.get("c"), inhalt.get("b"), inhalt.get("z"), inhalt.get("g")
    if not isinstance(c, str) or not isinstance(b, str) or z not in bl.ZIELE:
        raise AuftragFehler("unbekannt", "Charakter, Beruf oder Ziel fehlen")
    kennungen = [k for k, _ in bl.berufe(con)]
    beruf = next((k for k in kennungen if bl.norm(k) == bl.norm(b)), None)
    rang, _ = bl.charakter_skill(con, c, b)
    if beruf is None or rang is None:
        raise AuftragFehler("unbekannt", "%s hat den Beruf %s nicht (oder es gibt keine Rezeptdaten)" % (c, b))
    budget = None
    if z == "gold":
        if not _ganz(g) or g <= 0 or g > 10 ** 10:
            raise AuftragFehler("budget", "Gold-Budget fehlt")
        budget = g
    return c, beruf, z, budget


def _name(beruf, erg, budget):
    """Name der Liste in der Sprache des Spiels (das Spiel zeigt ihn); die Seite legt ihren deutschen Namen selbst an."""
    from .. import geld, sprache
    if not sprache.englisch():
        return None                                # berufleveln.speichere schlaegt den deutschen Namen vor
    wort = " ".join(w.capitalize() for w in bl.norm(beruf).split())
    if budget:
        return ("%s for %s (to about %d)" % (wort, geld.text(budget), erg["bis"]))[:60]
    return ("%s %d-%d" % (wort, erg["von"], erg["bis"]))[:60]


def lege_an(con, konfig, markt, inhalt, jetzt, auftrag=None):
    """Rechnet wie die Seite (berufleveln.vorschau, server-seitig neu) und legt die Liste an. Gibt dict(l Listennummer, bis,
    k erwartete Kosten, budget) zurueck; AuftragFehler mit Code aus FEHLER sonst."""
    c, beruf, ziel, budget = pruefe(con, inhalt)
    v = bl.vorschau(con, konfig, markt, c, beruf, jetzt, ziel, budget)
    if v["von"] >= bl.OBEN:
        raise AuftragFehler("fertig", "Beruf schon bei %d" % v["von"])
    g = v["gewaehlt"]
    if ziel == "gold" and not v["budget"]:
        raise AuftragFehler("budget", "kein verfuegbares Gold")
    if g is None or not g["erg"]["schritte"]:
        raise AuftragFehler("kein_weg", (v["hinweise"] or ["kein Weg"])[-1])
    erg = g["erg"]
    budget = v["budget"] if ziel == "gold" else None
    try:
        lid = bl.speichere(con, erg, bl.zeilen_aus(erg), jetzt, name=_name(beruf, erg, budget), ziel=ziel, budget=budget)
    except ValueError as ex:
        raise AuftragFehler("nichts", str(ex))
    if auftrag:
        vh = listen.vorhaben(con, lid) or {}
        vh["auftrag"] = auftrag                    # damit ein abgebrochener Lauf die Liste wiederfindet
        listen.setze_vorhaben(con, lid, vh)
    return dict(l=lid, bis=erg["bis"], k=(erg.get("kosten") or {}).get("erwartet"), budget=budget)


def _liste_offen(con, lid):
    z = con.execute("SELECT geloescht, erledigt FROM liste WHERE id=?", (int(lid),)).fetchone()
    return z is not None and z["geloescht"] is None and z["erledigt"] is None


def _liste_mit_auftrag(con, k):
    for z in con.execute("SELECT schluessel, wert FROM meta WHERE schluessel LIKE 'vorhaben:L%'"):
        try:
            d = json.loads(z["wert"])
        except (ValueError, TypeError):
            continue
        if isinstance(d, dict) and d.get("auftrag") == k:
            return int(z["schluessel"].split(":L", 1)[1])
    return None


def _doppelt(con, inhalt, zeit, charakter):
    """Ein frueherer Auftrag mit gleichem Charakter, Beruf, Ziel und Budget, kurz davor, dessen Liste noch offen ist: seine Antwort."""
    for z in con.execute("SELECT nr, zeit, charakter, inhalt, generation FROM addon_eintrag WHERE art=? AND zeit>=? AND zeit<=? ORDER BY zeit, nr",
                         (ART, int(zeit) - DOPPELT_SEKUNDEN, int(zeit))):
        try:
            alt = json.loads(z["inhalt"])
        except (ValueError, TypeError):
            continue
        if not isinstance(alt, dict) or any(alt.get(f) != inhalt.get(f) for f in ("c", "b", "z", "g")):
            continue
        a = _lies(con, kennung(z["generation"], z["charakter"], z["nr"], z["zeit"]))
        if a and a.get("l") and _liste_offen(con, a["l"]):
            return a
    return None


def verarbeite_offene(con, konfig, jetzt, markt=None):
    """Alle Auftraege aus addon_eintrag, die noch keine Antwort haben. Gibt dict(neu, doppelt, fehler) zurueck."""
    aus = dict(neu=0, doppelt=0, fehler=0)
    try:
        zeilen = con.execute("SELECT nr, zeit, charakter, inhalt, generation FROM addon_eintrag WHERE art=? ORDER BY zeit, nr", (ART,)).fetchall()
    except Exception:
        return aus
    for z in zeilen:
        k = kennung(z["generation"], z["charakter"], z["nr"], z["zeit"])
        alt = _lies(con, k)
        if alt is not None and alt.get("zustand") != "laeuft":
            continue
        basis = dict(nr=int(z["nr"]), t=int(z["zeit"]), char=z["charakter"])
        if alt is not None:                        # ein frueherer Lauf brach mitten im Anlegen ab
            lid = _liste_mit_auftrag(con, k)
            _merke(con, k, dict(basis, l=lid, zeit=jetzt) if lid else dict(basis, f="unterbrochen", zeit=jetzt))
            aus["fehler" if lid is None else "neu"] += 1
            continue
        try:
            inhalt = json.loads(z["inhalt"])
        except (ValueError, TypeError):
            inhalt = None
        d = _doppelt(con, inhalt, z["zeit"], z["charakter"]) if isinstance(inhalt, dict) else None
        if d is not None:
            _merke(con, k, dict(basis, l=d["l"], bis=d.get("bis"), k=d.get("k"), d=1, zeit=jetzt))
            aus["doppelt"] += 1
            continue
        _merke(con, k, dict(basis, zustand="laeuft", zeit=jetzt))
        try:
            if markt is None:
                from . import lager
                markt = lager.Markt(con, konfig)
            r = lege_an(con, konfig, markt, inhalt, jetzt, auftrag=k)
            _merke(con, k, dict(basis, l=r["l"], bis=r["bis"], k=r["k"], zeit=jetzt))
            aus["neu"] += 1
        except AuftragFehler as ex:
            _merke(con, k, dict(basis, f=ex.code, text=str(ex)[:200], zeit=jetzt))
            aus["fehler"] += 1
        except Exception as ex:
            _merke(con, k, dict(basis, f="fehler", text=("%s: %s" % (type(ex).__name__, ex))[:200], zeit=jetzt))
            aus["fehler"] += 1
            try:
                from .. import protokoll
                protokoll.fehler("Berufsauftrag aus dem Spiel nicht angelegt (%s)" % k)
            except Exception:
                pass
    return aus


def nach_einlesen(con, konfig, jetzt):
    """Einstieg fuer sammler\\addon.verarbeite nach dem Einlesen der SavedVariables: verarbeitet offene Auftraege in der Sprache des
    Spiels (Listenname). Wirft nie; gibt "" oder einen kurzen Text fuer den Hinweis des Einlesens zurueck."""
    try:
        from .. import sprache
        with sprache.mit_sprache(sprache.spiel(konfig)):
            n = verarbeite_offene(con, konfig, jetzt)
    except Exception as ex:
        return ", Berufsaufträge nicht verarbeitet: %s" % ex
    if not any(n.values()):
        return ""
    return ", Berufsaufträge: %d angelegt, %d doppelt, %d nicht angelegt" % (n["neu"], n["doppelt"], n["fehler"])


def antworten(con, jetzt, anzahl=MAX_ANTWORTEN):
    """Die letzten Antworten fuer das Spiel (juengste zuerst, hoechstens anzahl (None: alle), nicht aelter als ANTWORT_TAGE): [dict(nr, t, l "L<id>"
    | f Fehlercode, bis, k, d 1 = derselbe Auftrag schon angelegt)]. Laufende (noch ohne Ergebnis) fehlen."""
    aus = []
    try:
        zeilen = con.execute("SELECT wert FROM meta WHERE schluessel LIKE ?", (META % "%",)).fetchall()
    except Exception:
        return aus
    for z in zeilen:
        try:
            d = json.loads(z["wert"])
        except (ValueError, TypeError):
            continue
        if not isinstance(d, dict) or d.get("zustand") == "laeuft" or not _ganz(d.get("nr")) or not _ganz(d.get("t")):
            continue
        if _ganz(d.get("zeit")) and d["zeit"] < jetzt - ANTWORT_TAGE * 86400:
            continue
        e = dict(nr=d["nr"], t=d["t"])
        if _ganz(d.get("l")):
            e["l"] = "L%d" % d["l"]
            for f in ("bis", "k"):
                if _ganz(d.get(f)):
                    e[f] = d[f]
            if d.get("d"):
                e["d"] = 1
        else:
            e["f"] = d.get("f") if d.get("f") in FEHLER else "fehler"
        aus.append(e)
    aus.sort(key=lambda e: (-e["t"], -e["nr"]))
    return aus if anzahl is None else aus[:anzahl]
