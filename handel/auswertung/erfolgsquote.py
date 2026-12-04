"""Erfolgsquote je Empfehlungsart (Roadmap C1, doku\\Stand-und-Roadmap-2026-12-01.md Phase C). Nur Anzeige: Die Quote wirkt
weder auf den Rang noch auf die Empfehlungen; nichts hier wird geschrieben.

Gemessen wird nur mit Ausgaengen, die das Programm schon festhaelt (kein neuer Messweg):

  engine       Tabelle entscheidung, Spalten ausgang_* (engine.halte.ausgang, Horizont 7 Tage). Ein Fall ist die erste Entscheidung
               einer Einheit je Kalendertag und Art (stuendliche Fassungen desselben Tages sind fast dieselbe Beobachtung).
               richtig: wie im Backtest (engine.backtest.bewerte, label_richtig), aber nur gegen den Zweitbesten, den der Ausgang
               festhaelt: sicher/unsicher -> gewaehlt >= zweitbester - Wesentlichkeit; "egal" (nichts) -> Abstand unter der
               Wesentlichkeit; gleichwertig -> Abstand hoechstens max(Streuung, Wesentlichkeit). "unklar" hat kein Urteil.
               messbar ist ein Fall nur, wenn der festgehaltene Ausgang mindestens einen Teil mit dem Angebotspreis (niedrigstes Angebot) am Horizont
               bewertet hat (Teil "halten" mit Preis danach). Kauf, Verkauf und Herstellung gelten dort "wie gerechnet": Eine Wette
               ohne gehaltenen Teil traegt also keine Wirklichkeit und zaehlt als nicht messbar.
               von dir getan: laut ausgang_belegt (Buchhaltung und Kaufbelege bis zum Horizont): verkauft bei Verkaufsarten,
               gekauft bei der Wette, nichts verkauft bei Halten und Egal.
  investition  Tabelle inv_rechnung ueber invest_historie.ausgang (ein Fall je Rezept und Tag). Empfohlen = Urteil "lohnt".
               richtig = nach 72 Stunden "aufgegangen" (Verkauf zum Median der spaeteren billigsten Angebote haette den Einkauf
               nach Provision gedeckt). Eine Zuordnung zu echten Kaeufen raet invest_historie bewusst nicht: kein "getan".
  chance       Tabelle oeff_chance ueber marktdaten.chancen_ausgang (ein Fall je Item und Tag). richtig = Verkaufsziel binnen 72
               Stunden erreicht (bei Haendler-Chancen: Angebot beim naechsten Stand noch da). Kein "getan".
  einstellen   Historie (historie.liste): vom Addon beobachtete Einstellung oder Verkauf; richtig = binnen vier Tagen verkauft.
               Nur fuer das, was du getan hast (was nicht eingestellt wurde, kann nicht verkauft sein).
Umsetzung (umsetzung): je Art der Historie, wie oft du eine Empfehlung umgesetzt hast (eingefrorener Ausgang erledigt,
teilweise, verfallen; bei Einstellen, Haendler und Verarbeiten die Zuordnung der Historie). Das sagt nichts ueber richtig.

Unter MIN_FAELLE abgeschlossenen, messbaren Faellen gibt es keine Quote (None; die Seite sagt "zu wenig Fälle").
"""

import json
import sqlite3
import time

from . import historie, invest_historie, marktdaten
from .engine import halte

MIN_FAELLE = 5                  # darunter keine Quote: "zu wenig Fälle"
TAGE = 45                       # so weit zurueck wird gezaehlt (wie invest_historie)
ENGINE_HORIZONT_TEXT = "7 Tage"
INV_STUNDEN = invest_historie.FENSTER[-1]
CHANCE_STUNDEN = marktdaten.AUSGANG_STUNDEN

# Arten in der Reihenfolge der Seite: (schluessel, Name, Quelle, Messweg kurz, was richtig heisst, was "von dir getan" heisst)
ARTEN = (
    ("einstellen", "Einstellen", "engine", "Engine, 7 Tage",
     "Verkaufen lag, Halten mit dem Angebotspreis (niedrigstes Angebot) am Horizont bewertet, nicht um mehr als die Wesentlichkeit hinter dem Zweitbesten (meist Halten).",
     "Ein Item der Einheit wurde laut Buchhaltung bis zum Horizont verkauft."),
    ("halten", "Halten", "engine", "Engine, 7 Tage",
     "Halten, mit dem Angebotspreis (niedrigstes Angebot) am Horizont bewertet, lag nicht um mehr als die Wesentlichkeit hinter dem Zweitbesten "
     "(meist Verkaufen). Nur Urteil „sicher“ oder „unsicher“; „halten“ mit dem Urteil „kein Unterschied“ steht unter Egal.",
     "Bis zum Horizont wurde laut Buchhaltung nichts davon verkauft."),
    ("egal", "Egal", "engine", "Engine, 7 Tage",
     "Das Programm sagte „kein wesentlicher Unterschied“ (auch wenn die Aktion „halten“ hieß); am Horizont lagen gewählter und zweitbester Plan wirklich näher als die Wesentlichkeit "
     "(bei „gleichwertig“: höchstens Streuung oder Wesentlichkeit).",
     "Bis zum Horizont wurde laut Buchhaltung nichts davon verkauft."),
    ("herstellen", "Herstellen und verkaufen", "engine", "Engine, 7 Tage",
     "Wie Einstellen: der Plan gegen den Zweitbesten, gehaltene Teile mit dem Angebotspreis (niedrigstes Angebot) am Horizont.",
     "Ein Item der Einheit wurde laut Buchhaltung bis zum Horizont verkauft."),
    ("wette", "Kaufen (Wette)", "engine", "Engine, 7 Tage",
     "Wie Einstellen. Kauf und Verkauf einer Wette gelten im festgehaltenen Ausgang aber „wie gerechnet“; messbar ist eine Wette nur, wenn ein Teil "
     "gehalten und mit dem Angebotspreis (niedrigstes Angebot) bewertet wurde.",
     "Laut Kaufbelegen wurde bis zum Horizont etwas davon gekauft."),
    ("haendler", "Zum Händler", "engine", "Engine, 7 Tage",
     "Der Ausgang hält beim Händler keinen Zweitbesten fest; ein Vergleich ist darum nur selten möglich.",
     "Ein Item der Einheit wurde laut Buchhaltung bis zum Horizont verkauft."),
    ("investition", "Herstellen (Investition)", "investition", "Rechnung, 72 Std.",
     "Rechnung „lohnt“: Nach 72 Stunden hätte der Verkauf zum Median der späteren billigsten Angebote (minus 1 Kupfer, nach Provision) den Einkauf gedeckt.",
     None),
    ("chance", "Marktchance", "chance", "Marktstand, 72 Std.",
     "Das billigste fremde Angebot lag binnen 72 Stunden mindestens beim Verkaufsziel (Händler-Chance: beim nächsten Stand noch zu haben).",
     None),
    ("eingestellt", "Eingestellt und verkauft", "einstellen", "Addon und Buchhaltung, 4 Tage",
     None,
     "Das Addon hat die Einstellung beobachtet (binnen 36 Stunden nach der Empfehlung); richtig heißt: binnen vier Tagen verkauft. "
     "Verkäufe ohne beobachtete Einstellung zählen nicht mit, sonst zählten nur die Treffer."),
)
ART = {a[0]: a for a in ARTEN}
ENGINE_ART = {"verkaufen": "einstellen", "haendler": "haendler", "verarbeiten_verkaufen": "herstellen", "kaufen_jetzt": "wette"}
VERKAUF_ARTEN = ("einstellen", "herstellen", "haendler")


def quote(richtig, faelle):
    """Anteil richtig oder None unter MIN_FAELLE Faellen."""
    return (richtig / faelle) if faelle >= MIN_FAELLE else None


def _tag(zeit):
    return time.strftime("%Y-%m-%d", time.localtime(zeit))


def _json(v):
    if not v:
        return None
    try:
        return json.loads(halte._text(v))
    except (ValueError, TypeError):
        return None


def _leer(schluessel):
    a = ART[schluessel]
    return dict(schluessel=schluessel, name=a[1], quelle=a[2], messweg=a[3], richtig_heisst=a[4], getan_heisst=a[5],
                faelle=0, richtig=0, offen=0, nicht_messbar=0, ohne_urteil=0, getan_faelle=None if a[2] in ("investition", "chance") else 0,
                getan_richtig=0, erster=None, letzter=None, naechster=None, quote=None, getan_quote=None, empfohlen=None if a[2] == "einstellen" else 0)


def _zeit(r, zeit):
    r["erster"] = zeit if r["erster"] is None else min(r["erster"], zeit)
    r["letzter"] = zeit if r["letzter"] is None else max(r["letzter"], zeit)


def _offen(r, abschluss):
    r["offen"] += 1
    if abschluss is not None:
        r["naechster"] = abschluss if r["naechster"] is None else min(r["naechster"], abschluss)


# ---------------------------------------------------------------------------
# Engine (Tabelle entscheidung)
# ---------------------------------------------------------------------------

def engine_art(g):
    """Die Art einer Entscheidung aus ihrem gewaehlt-JSON: einstellen, haendler, herstellen, wette, halten, egal oder unklar."""
    w, u = g.get("wirkung"), g.get("urteil")
    if w in ENGINE_ART:
        return ENGINE_ART[w]
    if u == "unklar":
        return "unklar"
    if u in ("nichts", "gleichwertig"):
        return "egal"
    return "halten"


def _korrigiert(mix, preis):
    """True, wenn halte.ausgang einen Teil dieses Plans mit dem Angebotspreis am Horizont bewertet hat (gleiche Bedingung wie dort)."""
    return any(t.get("teil") == "halten" and (preis.get(t.get("item")) or {}).get("nachher") and t.get("erwartet") for t in mix or ())


def engine_fall(z, g):
    """Bewertet eine Entscheidung mit festgehaltenem Ausgang. Gibt (status, getan) zurueck; status: richtig, falsch, nicht_messbar, ohne_urteil."""
    art = engine_art(g)
    if art == "unklar":
        return "ohne_urteil", None
    sim, preis, belegt = _json(z["ausgang_simuliert"]) or {}, _json(z["ausgang_preis"]) or {}, _json(z["ausgang_belegt"]) or {}
    verkauft = sum((b or {}).get("verkauft") or 0 for b in belegt.values())
    gekauft = sum((b or {}).get("gekauft") or 0 for b in belegt.values())
    getan = gekauft > 0 if art == "wette" else (verkauft > 0 if art in VERKAUF_ARTEN else verkauft == 0)
    gw, zw = sim.get("gewaehlt"), sim.get("zweitbeste")
    if gw is None or zw is None:
        return "nicht_messbar", getan
    alt = _json(z["alternativen"]) or []
    zmix = next((a.get("mix") for a in alt if a.get("name") == sim.get("zweitbeste_name", g.get("zweitbeste"))), None)
    if not (_korrigiert(g.get("mix"), preis) or _korrigiert(zmix, preis)):
        return "nicht_messbar", getan
    wes = g.get("wesentlich") or 0
    diff = gw - zw
    if g.get("urteil") == "nichts":
        ok = abs(diff) < max(1, wes)
    elif g.get("urteil") == "gleichwertig":
        ok = abs(diff) <= max(z["sigma"] or 0, wes)
    else:
        ok = diff >= -wes
    return ("richtig" if ok else "falsch"), getan


def _engine(con, jetzt, seit, je):
    try:
        zeilen = con.execute("SELECT id, einheit, zeit, horizont_bis, sigma, gewaehlt, alternativen, ausgang_belegt, ausgang_simuliert, ausgang_preis, ausgang_zeit "
                             "FROM entscheidung WHERE bis IS NULL AND zeit>=? ORDER BY id", (seit,))
    except sqlite3.OperationalError:
        return 0
    gesehen, unklar = set(), 0
    for z in zeilen:
        g = _json(z["gewaehlt"]) or {}
        art = engine_art(g)
        schluessel = (z["einheit"], _tag(z["zeit"]), art)
        if schluessel in gesehen:
            continue
        gesehen.add(schluessel)
        if art == "unklar":
            unklar += 1
            continue
        r = je[art]
        r["empfohlen"] += 1
        _zeit(r, z["zeit"])
        if z["ausgang_zeit"] is None:
            _offen(r, z["horizont_bis"] if z["horizont_bis"] > jetzt else None)
            continue
        status, getan = engine_fall(z, g)
        if status == "nicht_messbar":
            r["nicht_messbar"] += 1
            continue
        r["faelle"] += 1
        r["richtig"] += status == "richtig"
        if getan:
            r["getan_faelle"] += 1
            r["getan_richtig"] += status == "richtig"
    return unklar


# ---------------------------------------------------------------------------
# Investition, Marktchancen, Einstellen (vorhandene Ausgaenge)
# ---------------------------------------------------------------------------

def _investition(con, konfig, jetzt, r):
    for a in invest_historie.ausgang(con, konfig, jetzt):
        if a.get("urteil") != "lohnt":
            continue
        r["empfohlen"] += 1
        _zeit(r, a["quellzeit"])
        ende = a["quellzeit"] + INV_STUNDEN * 3600
        if a["status"] == "ohne_rechnung":
            r["nicht_messbar"] += 1
        elif jetzt < ende or a["status"] == "offen":
            _offen(r, ende)
        elif a["status"] == "ohne_daten":
            r["nicht_messbar"] += 1
        else:
            r["faelle"] += 1
            r["richtig"] += a["status"] == "aufgegangen"


def _chancen(con, konfig, jetzt, seit, r):
    for a in marktdaten.chancen_ausgang(con, konfig, jetzt):
        if a["quellzeit"] < seit:
            continue
        r["empfohlen"] += 1
        _zeit(r, a["quellzeit"])
        ende = a["quellzeit"] + CHANCE_STUNDEN * 3600
        if jetzt < ende or a["status"] == "offen":
            _offen(r, ende)             # erst nach dem Fenster abgeschlossen, auch ein frueher Treffer (sonst zaehlten Treffer vor Fehlschlaegen)
        elif a["status"] == "ohne_daten":
            r["nicht_messbar"] += 1
        else:
            r["faelle"] += 1
            r["richtig"] += a["status"] == "erreicht"


def _eingestellt(zeilen, r):
    for z in zeilen or ():
        if z["art"] != "einstellen" or not z["eingestellt"]:
            continue                    # nur beobachtete Einstellungen: ein Verkauf ohne Beobachtung wuerde nur die Treffer zaehlen
        _zeit(r, z["erstmals"])
        if z["offen"]:                  # vier Tage noch nicht vorbei: offen, auch wenn schon verkauft (wie bei den Chancen)
            _offen(r, z["erstmals"] + historie.FENSTER_AUSGANG)
            continue
        r["getan_faelle"] += 1
        r["getan_richtig"] += 1 if z["verkauft"] else 0


# ---------------------------------------------------------------------------
# Umsetzung: was du von den Empfehlungen getan hast (Historie)
# ---------------------------------------------------------------------------

UMGESETZT = {"verkauft": "ja", "eingestellt": "ja", "ausgeführt": "ja", "erledigt": "ja", "teilweise": "teilweise",
             "nicht ausgeführt": "nein", "verfallen": "nein", "abgelehnt": "nein", "offen": "offen"}
OHNE_UMSETZUNG = ("halten", "pruefen")


def umsetzung(zeilen):
    """Je Art der Historie: empfohlen, umgesetzt (ja), teilweise, nicht (nein), offen, Zeitraum und Quote (ja + teilweise je
    abgeschlossene; None unter MIN_FAELLE). Halten fehlt (kein Auftrag), Nachsehen auch (es hinterlaesst keine Spur)."""
    je = {}
    for z in zeilen or ():
        if z["art"] in OHNE_UMSETZUNG:
            continue
        r = je.setdefault(z["art"], dict(art=z["art"], name=historie.ART_NAME.get(z["art"], z["art"]), empfohlen=0, ja=0, teilweise=0, nein=0, offen=0,
                                         erster=None, letzter=None, quote=None))
        r["empfohlen"] += 1
        _zeit(r, z["erstmals"])
        r[UMGESETZT.get(z["status"], "offen")] += 1
    aus = sorted(je.values(), key=lambda r: list(historie.ART_NAME).index(r["art"]) if r["art"] in historie.ART_NAME else 99)
    for r in aus:
        n = r["ja"] + r["teilweise"] + r["nein"]
        r["abgeschlossen"] = n
        r["quote"] = quote(r["ja"] + r["teilweise"], n)
    return aus


# ---------------------------------------------------------------------------
# Alles zusammen
# ---------------------------------------------------------------------------

def stand(con, konfig, jetzt, tage=TAGE):
    """Erfolgsquoten je Art und die Umsetzung. Gibt dict(arten=[...], umsetzung=[...], unklar, seit, tage, min_faelle) zurueck.
    Je Art: faelle (abgeschlossen und messbar), richtig, quote (None unter MIN_FAELLE), offen, naechster (fruehestes Ende eines
    offenen Falls), nicht_messbar, empfohlen, getan_faelle/getan_richtig/getan_quote (None, wo der Messweg kein Getan kennt),
    erster/letzter (Zeit des ersten und letzten Falls), Texte messweg, richtig_heisst, getan_heisst. Nur lesen."""
    seit = jetzt - tage * 86400
    je = {a[0]: _leer(a[0]) for a in ARTEN}
    unklar = _engine(con, jetzt, seit, je)
    try:
        _investition(con, konfig, jetzt, je["investition"])
    except sqlite3.OperationalError:
        pass
    try:
        _chancen(con, konfig, jetzt, seit, je["chance"])
    except sqlite3.OperationalError:
        pass
    zeilen = historie.liste(con, konfig, jetzt, tage=tage)
    _eingestellt(zeilen, je["eingestellt"])
    for r in je.values():
        r["quote"] = quote(r["richtig"], r["faelle"])
        if r["getan_faelle"] is not None:
            r["getan_quote"] = quote(r["getan_richtig"], r["getan_faelle"])
    return dict(arten=[je[a[0]] for a in ARTEN], umsetzung=umsetzung(zeilen), unklar=unklar, seit=seit, tage=tage, min_faelle=MIN_FAELLE)
