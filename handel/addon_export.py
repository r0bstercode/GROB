"""Schreibt die Liste fuer das Addon: Interface\\AddOns\\RobsHandelDaten\\Daten.lua (Plan 10.2, VT1), solange der Datenordner
noch nicht installiert ist wie bisher Interface\\AddOns\\RobsHandel\\Daten.lua (exportziele).

Das Spiel liest die Datei bei Login und /reload. Sie enthaelt Grenzen, keine Befehle: was sich einzustellen lohnt und
ab welchem Preis, und welche Kandidaten des Probekontos am AH nachzusehen waeren (ausdruecklich kein Kauf).
Geschrieben wird nur, wenn der Ordner schon da ist (der Kopierschritt legt ihn an), und nur diese eine Datei.

Datenvertrag (VT2): schema 2, tool (Fassung des Programms), addon_ab (aelteste Addon-Fassung, die das Paket ganz versteht),
herkunft. Neu in schema 2 sind nur freiwillige Felder (datenstand, ds/dg je Zeile; b im Tooltip-Urteil "schmieden" = Wort mit dem
Beruf, ab Addon 0.26.1); ein Addon, das sie nicht kennt, uebergeht sie.

Groesse (GS3, doku\\GROB-Eigenstaendig-Plan-2026-12-02.md Abschnitt 2 und 6): paket() misst jede Ausgabe je Abschnitt (Bytes und
Lua-Konstanten), warnt ueber den Budgets und kuerzt bei Ueberlauf der harten Grenze nach KUERZEN_REIHENFOLGE (vermerkt in
datenstand.gekuerzt). Unterhalb der harten Grenze ist die Ausgabe Byte fuer Byte die von als_lua().

Schema 3 (vorbereitet, Schalter GEPACKT, heute aus): Ist der Schalter an, werden die grossen Tabellen aus PACKBAR je als EINE
Zeichenkette im Format RH1 geschrieben (packe_abschnitt, Beschreibung dort; Gegenstueck in Lua: addon\\RobsHandel\\Entpacken.lua,
RH.Abschnitt(name) entpackt beim ersten Gebrauch). Dann gilt schema = 3 und addon_ab = ADDON_AB_GEPACKT, und das Paket nennt seine
gepackten Abschnitte in "gepackt". Ein Addon mit RH.SCHEMA_BIS = 2 (0.26.x) liest so ein Paket nicht (Lage "zu_neu", leere Daten)
statt an einer Zeichenkette zu scheitern. Bevor der Schalter angeht, braucht das Addon: Entpacken.lua in der TOC, RH.SCHEMA_BIS = 3
und jeden Lesezugriff auf einen Abschnitt aus PACKBAR ueber RH.Abschnitt(name) statt RH.daten[name].
"""

import json
import math
import re
import types

from . import VERSION as TOOL_VERSION, rechenlauf, schranke, sprache
from .auswertung import besuch, kandidaten, lager, papier, pruefregel, rechnen
from .daten import db as dbm

MAX_TOOLTIP = 1000
MAX_PROBEN = 12
MAX_PRUEFEN = 12
MAX_RUNDEN = 5
MAX_EINKAUF = 25
MAX_AUFTRAEGE = 60
MAX_BEREICHE = 10                 # Datenstand: so viele Bereiche hoechstens
MAX_GRUND = 120                   # Datenstand: ein Grund, ein Satz

SCHEMA = 2                        # Schemaversion des Pakets; das Addon ab 0.26.0 versteht 1 und 2
ADDON_AB = "0.26.0"               # aelteste Addon-Fassung, die dieses Paket ganz versteht
HERKUNFT = "companion"            # wer geschrieben hat
DATEN = "Daten.lua"
DATEN_TOC = "RobsHandelDaten.toc"

_NEU = object()                   # baue(): den Einkaufszettel selbst rechnen


def einkaufszettel(con, konfig, jetzt):
    """Der Einkaufszettel fuer den Vorrat (auswertung.vorratskauf.zettel), oder None, wenn es das Modul nicht gibt oder es
    scheitert. Ein Fehler dort darf die Liste fuer das AH nicht verhindern."""
    try:
        from .auswertung import vorratskauf
        return vorratskauf.zettel(con, konfig, jetzt)
    except Exception:
        return None


def einkaufsliste(zettel):
    """Die Posten des Zettels fuer das Addon: (einkauf, einkaufSumme, einkaufFrist). Je Posten id, name, menge, grenze
    (hoechster Stueckpreis in Kupfer, 0 = keine), kosten (0 = unbekannt), regel, lage (Preiszustand) und grund. Nur zum
    Nachsehen im AH; gekauft wird von Hand. Ohne Zettel: ([], 0, "")."""
    try:
        if not isinstance(zettel, dict):
            return [], 0, ""
        aus = []
        for z in zettel.get("posten") or []:
            if len(aus) >= MAX_EINKAUF:
                break
            nummer = z.get("item_id")
            if not isinstance(nummer, int) or isinstance(nummer, bool) or nummer <= 0 or int(z.get("menge") or 0) <= 0:
                continue
            aus.append(dict(id=nummer, name=str(z.get("name") or "Item %d" % nummer), menge=int(z.get("menge") or 0), grenze=int(z.get("grenze") or 0),
                            kosten=int(z.get("kosten") or 0), regel=str(z.get("regel") or ""), lage=str(z.get("zustand_preis") or ""), grund=str(z.get("grund") or "")[:120]))
        summe = int((zettel.get("summe") or {}).get("kosten") or 0)
        frist = str((zettel.get("frist") or {}).get("datum") or "")
        return aus, summe, frist
    except Exception:
        return [], 0, ""


def _geld_text(kupfer):
    from . import geld
    return geld.text(kupfer)


def _zahl(wert):
    """Ganze Zahl fuer das Addon; None, Wahrheitswerte und Unsinn werden 0."""
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        return 0
    return int(wert)


def _text(wert, laenge=None):
    if wert is None:
        return ""
    s = str(wert)
    return s[:laenge] if laenge else s


def _orte(con, schluessel):
    """Bestand je Item fuer die Rechnung "noch N" im Addon: Schluessel -> (gesamt, [dict(n, t, b)]). gesamt zaehlt alle
    Charaktere und Orte ohne laufende Auktionen (versorgung.bestand_alle, wie die Engine). Die Liste nennt je Charakter
    (Name ohne Realm) Taschen (t) und Bank (b): genau das, was der Client des eingeloggten Charakters selbst zaehlen kann.
    Post und andere Charaktere bleiben im Rest. Ohne Daten oder bei einem Fehler: {}."""
    try:
        from .auswertung import versorgung
        roh = versorgung.bestand_alle(con, set(schluessel))
    except Exception:
        return {}
    aus = {}
    for s, d in roh.items():
        je = {}
        for (charakter, ort), n in (d.get("orte") or {}).items():
            if ort not in ("tasche", "bank"):
                continue
            kurz = str(charakter).split("-")[0]
            e = je.setdefault(kurz, dict(n=kurz, t=0, b=0))
            e["t" if ort == "tasche" else "b"] += int(n or 0)
        aus[s] = (int(d.get("menge") or 0), [je[k] for k in sorted(je)])
    return aus


def _engine_liste(engine, con, konfig, jetzt):
    """(Liste der Engine, Zahlen je Kennung): liste_mit_zahlen ist liste plus die Zahlen (fuer pot) im selben Durchgang. Ist liste
    ersetzt (Tests mit eigener Liste) oder fehlt liste_mit_zahlen, gilt liste ohne Zahlen; pot fehlt dann."""
    echt = isinstance(engine.liste, types.FunctionType) and engine.liste.__module__ == engine.__name__
    if echt and callable(getattr(engine, "liste_mit_zahlen", None)):
        return engine.liste_mit_zahlen(con, konfig, jetzt)
    return engine.liste(con, konfig, jetzt), {}


def auftragsliste(con, konfig, jetzt):
    """(auftraege, erzeugt) wie _auftragsliste, ohne die Engine-Daten fuer handeln_zusatz."""
    aus, erzeugt, _ = _auftragsliste(con, konfig, jetzt)
    return aus, erzeugt


def _auftragsliste(con, konfig, jetzt):
    """Die geordnete Liste der Engine (auswertung.empfehlungen.liste) fuer das Addon, Cockpit C2: (auftraege, erzeugt, roh).
    roh: dict(daten, zahlen, zeilen (die gewaehlten Zeilen der Engine, in derselben Reihenfolge wie auftraege), engine) fuer
    handeln_zusatz, oder None bei einem Fehler.

    Hoechstens MAX_AUFTRAEGE Datensaetze mit kurzen Schluesseln. Zeilen "kaufen" kommen immer mit (das Addon zeigt sie im
    Block "Einkauf fuer den Vorrat"), der Rest nach Rang bis zur Grenze; die Reihenfolge bleibt die des Rangs.
    Den Rest "noch N" rechnet das Addon selbst: ziel minus (bestand minus das, was der eingeloggte Charakter laut orte in
    Taschen und Bank hatte) minus das, was er jetzt live hat. Ein fester Wert "fremd" geht nicht, weil das Programm nicht
    weiss, welcher Charakter sich einloggt. pot (freiwillig, GROB Handeln): erwarteter Mehrertrag der Zeile in Kupfer aus den Zahlen der
    Engine (nur potenzial; empfehlungen.liste_mit_zahlen), fehlt, wenn er unbekannt ist. Ohne Engine oder bei einem Fehler: ([], 0)."""
    try:
        from .auswertung import empfehlungen as engine
        d, zahlen = _engine_liste(engine, con, konfig, jetzt)
        roh = [r for r in (d.get("empfehlungen") or []) if isinstance(r, dict)]
        kaufen = [i for i, r in enumerate(roh) if r.get("aktion") == "kaufen"][:MAX_AUFTRAEGE]
        rest = [i for i, r in enumerate(roh) if r.get("aktion") != "kaufen"][:MAX_AUFTRAEGE - len(kaufen)]
        gewaehlt = [roh[i] for i in sorted(kaufen + rest)]
        orte = _orte(con, {r["item"] for r in gewaehlt if isinstance(r.get("item"), str) and r["item"]})
        try:
            fehlt_gold = {z.get("kennung"): _zahl(z.get("fehlt")) for z in (d.get("budget") or {}).get("zurueckgestellt") or ()}
        except Exception:
            fehlt_gold = {}
        aus = []
        for r in gewaehlt:
            gesamt, je = orte.get(r.get("item"), (None, []))
            aus.append(dict(id=_text(r.get("kennung")), a=_text(r.get("aktion")), item=_zahl(r.get("item_id")), name=_text(r.get("name")),
                            q=_zahl(r.get("qualitaet")), menge=_zahl(r.get("menge")), ziel=_zahl(r.get("zielbestand")),
                            bestand=_zahl(gesamt if gesamt is not None else r.get("bestand")), orte=je, charakter=_text(r.get("charakter")),
                            grenze=_zahl(r.get("grenze")), einsatz=_zahl(r.get("einsatz")), zweck=_text(r.get("zweck")), topf=_text(r.get("topf")),
                            rang=_zahl(r.get("rang")), grund=_text(r.get("grund"), 120), bis=_zahl(r.get("gueltig_bis")), stand=_zahl(r.get("preisstand")),
                            beleg=_text(r.get("beleg")), frist=_text(r.get("frist"))))
            if r.get("bezahlbar") is not None:           # B8: 1 = bezahlbar mit deinem Gold jetzt, 0 = zurueckgestellt; fehlt: Gold unbekannt
                aus[-1]["bezahlbar"] = 1 if r["bezahlbar"] else 0
                if not r["bezahlbar"] and fehlt_gold.get(r.get("kennung")):
                    aus[-1]["fg"] = fehlt_gold[r.get("kennung")]      # so viel Gold fehlt der zurueckgestellten Zeile (Kupfer)
            aus[-1].update(datenstand_felder(r))
            z = (zahlen or {}).get(r.get("kennung")) or {}
            pot = z.get("potenzial")                    # nur Potenzial (Mehrertrag); erloes ist eine andere Groesse und wird nicht gemischt
            if isinstance(pot, (int, float)) and not isinstance(pot, bool):
                aus[-1]["pot"] = int(pot)               # erwarteter Mehrertrag der Zeile in Kupfer (Engine: potenzial); fehlt unbekannt
            _zahlen_der_zeile(aus[-1], z)
        return aus, _zahl(d.get("erzeugt")) or jetzt, dict(daten=d, zahlen=zahlen or {}, zeilen=gewaehlt, engine=engine)
    except Exception:
        return [], 0, None        # ein Fehler in der Engine darf die Liste fuer das AH nicht verhindern


def _ganz_oder_none(x):
    return int(round(x)) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _zahlen_der_zeile(a, z):
    """Freiwillige Zahlen je Auftrag aus den Zahlen der Engine (empfehlungen.ZAHLEN, wie die Spalten der Seite Handeln), je nur, wenn
    bekannt (doku\\Spielfenster-Exportfelder-2026-12-03.md): frei (Stueck frei im Lager), markt (Preis je Stueck heute, Kupfer), chance
    (Verkaufschance je Einstellung in ganzen Prozent), kosten (Herstellen: Zutaten roh plus Zukauf, Kupfer), erloes (Erloes nach
    Abzug, Kupfer), fehlt (Herstellen: Stueck Zutaten zu kaufen)."""
    if not isinstance(z, dict):
        return
    c = z.get("chance")
    _setze(a, frei=_ganz_oder_none(z.get("frei")), markt=_ganz_oder_none(z.get("markt")), kosten=_ganz_oder_none(z.get("kosten")),
           erloes=_ganz_oder_none(z.get("erloes")), fehlt=_ganz_oder_none(z.get("fehlt")),
           chance=_ganz_oder_none(c * 100) if isinstance(c, (int, float)) and not isinstance(c, bool) else None)


def _setze(a, **felder):
    """Traegt die Felder ein, die nicht None sind (freiwillige Felder fehlen, wenn unbekannt)."""
    a.update({k: v for k, v in felder.items() if v is not None})


MAX_VERDRAENGT = 40               # Handeln > Verdraengt: so viele Zeilen hoechstens (nach Rang)
# Warum eine Zeile verdraengt ist, als Schluessel (der Satz der Engine ist deutsch; das Addon baut den Text in seiner Sprache).
VERDRAENGT_GRUND = (("Mindestbestand der Versorgung", "mindest"), ("Verarbeiten geht vor", "verarbeiten"), ("Eine Kaufzeile je Item", "kaufzeile"),
                    ("Topf Handel voll für", "rezept_topf"), ("Topf Handel voll", "topf"), ("Doppelt", "doppelt"))


def verdraengt_schluessel(satz):
    """Der Schluessel zu einem Satz aus empfehlungen.ordne (verdraengt_durch); alles andere (Entscheidung der Engine) ist "engine"."""
    s = str(satz or "")
    for anfang, k in VERDRAENGT_GRUND:
        if s.startswith(anfang):
            return k
    return "engine"


def handeln_zusatz(con, konfig, jetzt, auftraege, roh, b=None, markt=None, posten=None):
    """GROB Handeln, Luecken des Spielfensters (doku\\Spielfenster-Exportfelder-2026-12-03.md, Teil A): ergaenzt auftraege um freiwillige
    Felder und gibt die freiwilligen Abschnitte {handelnWeg, handelnPlan} zurueck (je nur mit Inhalt). Gerechnet wie handel\\fenster\\
    handelnseiten.py: einstand je Stueck aus positionen.liste, erledigt aus empfehlungen.ausgang, Zeitplan aus zeitplan.bloecke/plan/
    zuordnung mit der schon gerechneten Besuchsbewertung b, Besuch am AH aus b (_besuch_reihe). Jeder Teil faellt fuer sich aus."""
    aus = {}
    if not roh:
        return aus
    zeilen, engine = roh.get("zeilen") or [], roh.get("engine")
    paare = list(zip(auftraege, zeilen))
    # Einstand je Stueck (Spalte Einstand im Reiter Verkaufen) und erledigt (Spalte Zustand: "erledigt")
    try:
        if markt is not None and posten is not None and any(r.get("aktion") in ("einstellen", "haendler") for _, r in paare):
            from .auswertung import positionen
            je_stueck = {p["item"]: p["einstand"] // p["menge"] for p in positionen.liste(con, konfig, jetzt, markt, posten)
                         if p.get("menge") and p.get("einstand") is not None}
            for a, r in paare:
                if r.get("aktion") in ("einstellen", "haendler") and je_stueck.get(r.get("item")) is not None:
                    _setze(a, einstand=_zahl(je_stueck[r["item"]]))
    except Exception:
        pass
    try:
        ausgang = getattr(engine, "ausgang", None)
        if callable(ausgang):
            for a, r in paare:
                if (r.get("gueltig_bis") is None or jetzt < r["gueltig_bis"]) and ausgang(con, konfig, jetzt, r) == "erledigt":
                    _setze(a, erledigt=_zahl(1))
    except Exception:
        pass
    # Verdraengt: Zeilen, die nicht in der Liste stehen (handelnseiten._verdraengt)
    try:
        weg = []
        for r in ((roh.get("daten") or {}).get("verdraengt") or [])[:MAX_VERDRAENGT]:
            if not isinstance(r, dict):
                continue
            e = dict(a=_text(r.get("aktion"), 12), item=_zahl(r.get("item_id")), name=_text(r.get("name"), 40), menge=_zahl(r.get("menge")),
                     w=verdraengt_schluessel(r.get("verdraengt_durch")))
            if r.get("grenze") is not None:
                e["grenze"] = _zahl(r["grenze"])
            if r.get("zweck"):
                e["zweck"] = _text(r["zweck"], 12)
            if not e["item"]:
                e.pop("item")
            weg.append(e)
        if weg:
            aus["handelnWeg"] = weg
    except Exception:
        pass
    # Zeitplan 5/15/30 Minuten und Besuch am AH: nur mit der schon gerechneten Besuchsbewertung (sonst zu teuer)
    try:
        if b is not None and markt is not None and posten is not None:
            aus.update(_handeln_plan(con, konfig, b, markt, posten, paare))
    except Exception:
        pass
    return aus


def _zahl_liste(werte):
    return [_zahl(w) for w in werte]


def _minuten10(m):
    """Minuten auf eine Nachkommastelle, ganze Zahlen ganz."""
    r = round(float(m or 0), 1)
    return int(r) if r.is_integer() else r


def _handeln_plan(con, konfig, b, markt, posten, paare):
    """{handelnPlan: dict(s Schwelle je Minute, p [Plan je 5/15/30 Minuten], besuch dict)}; setzt je Auftrag zt und bn (siehe Doku)."""
    from .auswertung import lager as lager_m, zeitplan
    k = konfig["besuch"]
    rezepte = lager_m.herstellen(con, konfig, markt)
    bausteine = zeitplan.bloecke(konfig, b, posten, rezepte or [])
    plaene, nr_je = [], []
    for minuten in zeitplan.BUDGETS:
        p = zeitplan.plan(bausteine, minuten, k["schwelle_kupfer_je_minute"])
        schritte = []
        for s in p["schritte"]:
            e = dict(a=s["art"], w=_zahl(s["wert"]), m=_minuten10(s["minuten"]), jm=_zahl(s["je_minute"]))
            if s["art"] == "ah":
                e.update(c=_text(str(s.get("charakter") or "").split("-")[0], 24), n=len(s["teile"]), al=_zahl(s.get("alle")))
            elif s["art"] == "verarbeiten":
                e.update(i=_zahl(_nummer(str(s.get("item") or "")) or 0), mal=_zahl(s.get("mal")), st=_zahl(s.get("stueck")))
            else:
                e.update(n=len(s.get("teile") or ()))
            schritte.append(e)
        plaene.append(dict(min=minuten, w=_zahl(p["wert"]), g=_minuten10(p["gebraucht"]), jm=_zahl(p["je_minute"]), s=schritte, d=len(p["draussen"])))
        nr_je.append(zeitplan.zuordnung(p))
    for a, r in paare:
        wer = r.get("charakter") if r.get("aktion") == "einstellen" else None
        zt = [nr.get((r.get("aktion"), r.get("item"), wer)) or 0 for nr in nr_je]
        if r.get("aktion") == "herstellen" and r.get("quelle") != "lager":
            zt = [0, 0, 0]
        if any(zt):
            _setze(a, zt=_zahl_liste(zt))
    aus = dict(s=_zahl(k["schwelle_kupfer_je_minute"]), p=plaene)
    # Besuch am AH (handelnseiten._besuch_kacheln/_besuch_reihe): der beste Charakter und je Charakter die Zahlen
    bester = b.get("bester")
    erst = bester["name"] if bester else None
    reihe, nr = {}, 0
    chars = []
    for c in sorted(b.get("charaktere") or (), key=lambda c: (c["name"] != erst, -c["wert"], c["name"])):
        kurz = str(c["name"]).split("-")[0]
        for x in list(c["einstellungen"]) + list(c["wartet"]):
            nr += 1
            reihe.setdefault((x["item"], kurz), nr)
        chars.append(dict(n=_text(kurz, 24), p=len(c["einstellungen"]), w=_zahl(c["wert"]), m=_minuten10(c["minuten"]), jm=_zahl(c["je_minute"]),
                          wa=len(c["wartet"]), k=_zahl(c.get("gold")), gb=_zahl(c.get("gebuehren")), l=1 if c.get("lohnt") else 0))
    besuch_d = dict(l=1 if b.get("lohnt") else 0, s=_zahl(b.get("schwelle")), mw=_zahl(b.get("mindestwert")), c=chars)
    if bester is not None:
        besuch_d["b"] = _text(str(bester["name"]).split("-")[0], 24)
    aus["besuch"] = besuch_d
    if not chars and not any(p["s"] for p in plaene):
        return {}                     # nichts zu planen und kein Charakter: der Abschnitt fehlt (freiwillig, nur mit Inhalt)
    for a, r in paare:
        if r.get("aktion") == "einstellen" and reihe.get((r.get("item"), r.get("charakter"))):
            _setze(a, bn=_zahl(reihe[(r["item"], r["charakter"])]))
    return {"handelnPlan": aus}


def datenstand_felder(r):
    """ds/dg einer Zeile fuer das Addon (VT2): nur, wenn ihr Datenstand nicht "voll" ist. ds: "eingeschraenkt" | "noch_nicht",
    dg: der Grund in einem Satz (hoechstens MAX_GRUND Zeichen, fehlt ohne Grund) in der geltenden Sprache. Der Grund kann deutsch aus der
    Datenbank kommen (Entscheidungen der Engine); datenstand.grund_text uebersetzt die bekannten Saetze, ein unbekannter fehlt dann im
    englischen Paket (das Addon zeigt den Zustand ds selbst). Ohne Angabe oder bei Unsinn: {}."""
    try:
        z = r.get("datenstand")
        if not isinstance(z, str) or not z or z == "voll":
            return {}
        aus = dict(ds=_text(z, 20))
        if r.get("datenstand_grund"):
            from .auswertung import datenstand
            grund = datenstand.grund_text(r["datenstand_grund"])
            if grund:
                aus["dg"] = _text(grund, MAX_GRUND)
        return aus
    except Exception:
        return {}


def datenstandblock(con, konfig, jetzt):
    """Der Datenstand fuer das Addon (VT2) aus auswertung.datenstand.uebersicht: dict(satz, tipp, bereiche [dict(n, z, g)]).
    n: Name des Bereichs, z: "voll" | "eingeschraenkt" | "noch_nicht", g: Grund (ein Satz, nur wenn nicht voll); tipp fehlt ohne
    Tipp. Reihenfolge wie auf der Seite Datenstand, hoechstens MAX_BEREICHE. Bei einem Fehler: None (das Feld fehlt dann ganz)."""
    try:
        from .auswertung import datenstand
        u = datenstand.uebersicht(con, konfig, jetzt)
        bereiche = []
        for b in (u.get("bereiche") or [])[:MAX_BEREICHE]:
            z = _text(b.get("zustand"), 20)
            e = dict(n=_text(b.get("titel") or b.get("funktion"), 40), z=z)
            if z != "voll" and b.get("grund"):
                e["g"] = _text(b["grund"], MAX_GRUND)
            e.update(_bereich_zusatz(b))
            bereiche.append(e)
        aus = dict(satz=_text(u.get("satz"), 160), bereiche=bereiche)
        tipp = (u.get("tipp") or {}).get("text") if isinstance(u.get("tipp"), dict) else None
        if tipp:
            aus["tipp"] = _text(tipp, 160)
            if u["tipp"].get("titel"):
                aus["tippT"] = _text(u["tipp"]["titel"], 40)      # Runde 2: Titel des Bereichs, zu dem der Tipp gehoert
            if u["tipp"].get("funktion"):
                aus["tippK"] = _text(u["tipp"]["funktion"], 20)
        return aus
    except Exception:
        return None               # ein Fehler beim Datenstand darf den Export nie verhindern


EINHEIT_SCHLUESSEL = {"Tage": "tage", "Items": "items", "Orte": "orte", "Berufe": "berufe", "Runden": "runden"}


def _bereich_zusatz(b):
    """Runde 2 der Spielfenster-Exportfelder (doku\\Spielfenster-Exportfelder-2026-12-03.md), je nur mit Wert: k Kennung des Bereichs
    (datenstand.FUNKTIONEN), f Fortschritt [wert, ziel, einheit (Schluessel: tage, items, orte, berufe, runden)], q Quellen (Schluessel wie
    datenstandseiten.QUELLE_WORT: tsm, oeffentlich, scan, eigen, buchung, ...)."""
    aus = {}
    if b.get("funktion"):
        aus["k"] = _text(b["funktion"], 20)
    f = b.get("fortschritt")
    if isinstance(f, dict) and f.get("ziel"):
        einheit = str(f.get("einheit") or "")
        aus["f"] = [_zahl(f.get("wert")), _zahl(f["ziel"]), EINHEIT_SCHLUESSEL.get(einheit, _text(einheit.lower(), 12))]
    if b.get("quellen"):
        aus["q"] = [_text(q, 14) for q in b["quellen"]][:4]
    return aus


MAX_DS_CHARAKTERE = 12
DS_THEMEN_FARBE = ("gruen", "gelb", "rot", "blau", "grau")
DS_THEMEN_OHNE = ("spieldaten",)  # zu teuer je Export (siehe datenstand_tabellen)


def datenstand_tabellen(con, konfig, jetzt):
    """Runde 2: die Tabellen Je Charakter und Je Thema der Seite System > Datenstand (datenstandseiten.spielstand und beweise) in
    kleiner Form, als freiwilliger Abschnitt datenstandTab (der Abschnitt datenstand bleibt, wie er war):
      c [je Charakter, hoechstens MAX_DS_CHARAKTERE: n Name ohne Realm, l eingeloggt, ba Bank, po Briefkasten, au Auktionen, h Haendler
         (je 1 = gesehen, 0 = offen), bf Berufsfenster offen (Zahl), bg Berufe mit Fenster (Zahl)]
      t [je Thema: k Kennung (bestand, rezepte, buchhaltung, markt), f Urteil als Farbe (gruen bestaetigt, gelb, rot, blau nur
         eigene Daten, grau noch nichts oder nicht verfuegbar), e 1 = eigene Daten da]
    Der Satz zum Urteil und "Was noch fehlt" sind deutsche Saetze der Seite und fehlen mit Absicht. Das Thema spieldaten fehlt: sein
    Abgleich kostet je Export etwa 0,14 s (spieldaten.abgleich), die Seite rechnet ihn bei Bedarf. Bei einem Fehler: None."""
    try:
        from .fenster import datenstandseiten as dss
        stand = dss.spielstand(con)
        c = []
        for s in stand[:MAX_DS_CHARAKTERE]:
            c.append(dict(n=_text(s["name"], 24), l=1 if s["login"] else 0, ba=1 if s["orte"].get("bank") else 0, po=1 if s["orte"].get("post") else 0,
                          au=1 if s["orte"].get("auktion") else 0, h=1 if s["haendler"] else 0, bf=sum(1 for _, z in s["berufe"] if not z), bg=len(s["berufe"])))
        t = []
        schritte = dss.offene_schritte(stand)
        for kennung, _thema, _gegen, f in dss.THEMEN:
            if kennung in DS_THEMEN_OHNE:
                continue
            try:
                x = f(con, konfig, jetzt, schritte, **(dict(rechnen=False) if kennung == "markt" else {}))
            except Exception:
                x = dict(farbe="grau", eigen=False)       # wie die Seite: "nicht verfuegbar"
            t.append(dict(k=_text(kennung, 16), f=x.get("farbe") if x.get("farbe") in DS_THEMEN_FARBE else "grau", e=1 if x.get("eigen") else 0))
        aus = {}
        if c:
            aus["c"] = c
        if t:
            aus["t"] = t
        return aus or None
    except Exception:
        return None


def listen_budget(roh):
    """Runde 2: Budget der Seite Listen (listenseiten._tabelle_budget, empfehlungen.liste -> listen.budget) aus der schon gerechneten
    Liste der Engine: dict(t {versorgung|handel|berufe: dict(einsatz (verplant, Kupfer), grenze (Kupfer, fehlt: ohne Grenze), u 1 = ueber
    der Grenze, f frei (nach allen bezahlbaren Kaeufen, nie negativ; fehlt ohne Gold und Grenze), fe fehlt (fuer zurueckgestellte Zeilen))}, reserve (Kupfer), gold (aller Charaktere, fehlt unbekannt), verplant, fehlt (fehlt bei 0), bz bezahlbar (Zahl der Zeilen,
    fehlt ohne Gold), zr zurueckgestellt (Zahl)). Ohne Budget: None."""
    try:
        bu = ((roh or {}).get("daten") or {}).get("budget")
        if not isinstance(bu, dict) or not isinstance(bu.get("toepfe"), dict):
            return None
        t = {}
        for name in ("versorgung", "handel", "berufe"):
            x = bu["toepfe"].get(name) or dict(einsatz=0, grenze=None, ueber=False)
            e = dict(einsatz=_zahl(x.get("einsatz")))
            if x.get("grenze") is not None:
                e["grenze"] = _zahl(x["grenze"])
            if x.get("ueber"):
                e["u"] = 1
            if x.get("frei") is not None:                  # wie die Seite: was nach allen bezahlbaren Kaeufen uebrig ist, nie negativ
                e["f"] = _zahl(x["frei"])
            if x.get("fehlt"):                             # fehlt fuer die zurueckgestellten Zeilen dieses Topfs
                e["fe"] = _zahl(x["fehlt"])
            t[name] = e
        aus = dict(t=t, reserve=_zahl(bu.get("reserve")), verplant=_zahl(bu.get("verplant")))
        if bu.get("gold") is not None:
            aus["gold"] = _zahl(bu["gold"])
        if bu.get("fehlt"):
            aus["fehlt"] = _zahl(bu["fehlt"])
        if bu.get("bezahlbar") is not None:
            aus["bz"] = len(bu["bezahlbar"])
        if bu.get("zurueckgestellt"):
            aus["zr"] = len(bu["zurueckgestellt"])
        return aus
    except Exception:
        return None


MAX_VERSORGUNG = 60              # Vorrat im Spiel: so viele Items hoechstens
# Zustand und Aktion als kurze Schluessel (das Addon uebersetzt sie); gerechnet wie die Seite Versorgung > Vorrat.
VERSORGUNG_ZUSTAND = {"fehlt": "fehlt", "unter Mindest": "unter_mindest", "unter Ziel": "unter_ziel", "gedeckt": "gedeckt", "über Höchst": "ueber_hoechst"}


def _versorgung_aktion(i, posten, warten):
    """Wie versorgungseiten._aktion, als Wort: kaufen (steht heute auf dem Zettel), farmen/quest, warten, ueberschuss oder ""."""
    schl = [k for k in (i.get("item_id"), i.get("schluessel"), i.get("name")) if k is not None]
    if posten is not None and any(k in posten for k in schl):
        return "kaufen"
    unter = i.get("zustand") in ("fehlt", "unter Mindest", "unter Ziel")
    if i.get("herkunft") in ("farmen", "quest") and (unter or any(k in warten for k in schl)):
        return i["herkunft"]
    if any(k in warten for k in schl):
        return "warten"
    if unter and posten is None:
        return "kaufen"
    if i.get("zustand") == "über Höchst":
        return "ueberschuss"
    return ""


def versorgungsliste(con, konfig, jetzt, zettel=None):
    """Der Vorrat fuer den Bereich Versorgung im GROB-Fenster (GrobVersorgung.lua), aus denselben Funktionen wie die Seite
    /versorgung (versorgung.stand, Aktion nach dem Einkaufszettel). dict(profil, vorlage, kostenMindest, kostenZiel, items) mit je Item
    id, name, platz, bestand, min, ziel, max, fehlt (bis Ziel), kosten (bis Ziel in Kupfer, 0 = nichts oder unbekannt), ohnePreis
    (true: es fehlt etwas, aber kein Preis bekannt), zustand (VERSORGUNG_ZUSTAND), aktion (_versorgung_aktion) und orte (je Charakter
    Taschen t und Bank b laut Aufnahme, nur wenn etwas da liegt; damit zaehlt das Addon den eingeloggten Charakter live nach).
    Items ohne Bedarf fehlen. Freiwilliger Abschnitt (schema 2): ein Addon, das ihn nicht kennt, uebergeht ihn. Ohne Vorrat
    oder bei einem Fehler: None (dann fehlt der Abschnitt)."""
    try:
        from .auswertung import versorgung
        st = versorgung.stand(con, konfig, jetzt)
    except Exception:
        return None
    try:
        posten = warten = None
        warte_zeile = {}                                   # Zeile "warten" des Zettels je Item-ID: Preislage und Warum (Noch warten)
        if isinstance(zettel, dict):
            posten, warten = {}, {}
            for ziel, name in ((posten, "posten"), (warten, "warten")):
                for z in zettel.get(name) or []:
                    if isinstance(z, dict):
                        for k in (z.get("item_id"), z.get("schluessel"), z.get("name")):
                            if k is not None:
                                ziel[k] = True
                        if name == "warten" and isinstance(z.get("item_id"), int):
                            warte_zeile.setdefault(z["item_id"], z)
        items = []
        for i in st.get("items") or []:
            nummer = i.get("item_id")
            zustand = VERSORGUNG_ZUSTAND.get(i.get("zustand"))
            if not isinstance(nummer, int) or isinstance(nummer, bool) or nummer <= 0 or zustand is None:
                continue
            if len(items) >= MAX_VERSORGUNG:
                break
            bestand, ziel = _zahl(i.get("bestand")), _zahl(i.get("ziel"))
            fehlt = max(0, ziel - bestand)
            kosten = i.get("kosten_ziel")
            zeile = dict(id=nummer, name=_text(i.get("name"), 60) or "Item %d" % nummer, platz=_text(i.get("platz"), 30), bestand=bestand,
                         min=_zahl(i.get("mindest")), ziel=ziel, max=_zahl(i.get("hoechst")), fehlt=fehlt, kosten=_zahl(kosten),
                         zustand=zustand, aktion=_versorgung_aktion(i, posten, warten or {}))
            if fehlt > 0 and kosten is None:
                zeile["ohnePreis"] = True
            je = {}
            for (charakter, ort), n in (i.get("orte") or {}).items():
                if ort in ("tasche", "bank") and _zahl(n) > 0:
                    kurz = str(charakter).split("-")[0]
                    e = je.setdefault(kurz, dict(n=kurz, t=0, b=0))
                    e["t" if ort == "tasche" else "b"] += _zahl(n)
            if je:
                zeile["orte"] = [je[k] for k in sorted(je)]
            pr = sorted(str(k) for k, v in (i.get("verbrauch") or {}).items() if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0)
            if pr:
                zeile["pr"] = pr                           # Profile, die dieses Item verbrauchen (Filter Profil der Seite)
            if zeile["aktion"] == "warten":
                zeile.update(_warte_felder(warte_zeile.get(nummer), i))
            items.append(zeile)
        if not items:
            return None
        summe = st.get("summe") or {}
        profil, vorlage = st.get("profil") or {}, st.get("vorlage") or {}
        aus = dict(profil=_text(profil.get("name"), 40), vorlage=_text(vorlage.get("name"), 40), kostenMindest=_zahl(summe.get("kosten_mindest")),
                   kostenZiel=_zahl(summe.get("kosten_ziel")), items=items)
        aus.update(_versorgung_kacheln(st))
        try:
            aus.update(_versorgung_tabellen(st, zettel))
        except Exception:
            pass
        return aus
    except Exception:
        return None


# Warum ein Posten wartet (versorgungseiten._warum_wort), als Schluessel; das Addon baut das Wort in seiner Sprache.
WARTEN_WARUM = ("farmen", "quest", "gebunden", "unbekannt", "kein_preis", "teuer", "abwarten")


def _warte_felder(z, i):
    """Noch warten (versorgungseiten._tabelle_warten): lage (Preislage wie einkauf.lage: guenstig/normal/teuer/"zu wenig Daten", das
    Wort des Zettels), abst (Abstand zur Mitte der letzten Tage in ganzen Prozent, fehlt ohne Wert), warum (WARTEN_WARUM)."""
    z = z if isinstance(z, dict) else {}
    aus = {}
    if i.get("herkunft") == "farmen":
        warum = "farmen"
    elif i.get("herkunft") == "quest":
        warum = "quest"
    elif i.get("gebunden"):
        warum = "gebunden"
    elif (not z.get("schluessel") and not z.get("item_id")) or str(z.get("kurz") or "").startswith("Item unbekannt"):
        warum = "unbekannt"
    elif "kein Preis" in str(z.get("kurz") or "") or "no price" in str(z.get("kurz") or ""):
        warum = "kein_preis"
    elif z.get("zustand_preis") == "teuer":
        warum = "teuer"
    else:
        warum = "abwarten"
    aus["warum"] = warum
    if z.get("zustand_preis") and i.get("herkunft") not in ("farmen", "quest"):
        aus["lage"] = _text(z["zustand_preis"], 20)
        a = z.get("abstand")
        if isinstance(a, (int, float)) and not isinstance(a, bool) and z["zustand_preis"] != "zu wenig Daten":
            aus["abst"] = int(round(a * 100))
    return aus


def _versorgung_kacheln(st):
    """Kacheln der Seite Versorgung > Vorrat (versorgungseiten._reiter_vorrat), soweit nicht schon im Abschnitt: pf (Profile fuer den Filter:
    [dict(k Kennung, n Name)]), plaetze (Taschen- und Bankplaetze fuer das Ziel), kostenAbend und kostenWoche (ein Raidabend und eine Woche
    zu heutigen Preisen, Kupfer), abendeWoche (Raidabende je Woche des Hauptprofils, eine Nachkommastelle). Je nur mit Wert."""
    aus = {}
    pf = []
    for p in st.get("profile") or ():
        if isinstance(p, dict) and p.get("kennung"):
            pf.append(dict(k=_text(p["kennung"], 30), n=_text(p.get("name") or p["kennung"], 40)))
    if pf:
        aus["pf"] = pf
    summe = st.get("summe") or {}
    for feld, name in (("plaetze", "plaetze"), ("kosten_je_abend", "kostenAbend"), ("kosten_je_woche", "kostenWoche")):
        w = summe.get(feld)
        if isinstance(w, int) and not isinstance(w, bool):
            aus[name] = w
    profile = [p for p in st.get("profile") or () if isinstance(p, dict)]
    raid = [p for p in profile if p.get("haupt") and p.get("einheit") == "Abend"] or [p for p in profile if p.get("einheit") == "Abend"]
    je = raid[0].get("einheiten_je_woche") if raid else None
    if isinstance(je, (int, float)) and not isinstance(je, bool) and "kostenAbend" in aus:
        aus["abendeWoche"] = _kurz(round(float(je), 1))
    return aus


MAX_RAIDSTUNDE = 30              # Zeilen der Tabelle "Was eine Raidstunde kostet" hoechstens
MAX_HERSTELLEN = 15              # Herstell-Aufgaben des Zettels hoechstens
RAIDSTUNDE_BELEG = {"gemessen: stapelt": "stapelt", "gemessen: überschreibt": "ueberschreibt", "gemessen: widersprüchlich": "widerspruch"}


def _versorgung_tabellen(st, zettel):
    """Zwei Tabellen der Seite Versorgung: raidstunde (Vorrat, _tabelle_raidstunde) und herstellen (Einkauf, _tabelle_herstellen).
    raidstunde: [dict(g Gruppe (Name aus versorgung.toml), b Beleg der Gruppe: stapelt/ueberschreibt/widerspruch/vermutet, z [dict(id, d Dauer
    in Minuten, p Preis je Stueck, k Kosten je Raidstunde (Kupfer, fehlt ohne Preis), gp 1 = geplant)])].
    herstellen: [dict(id, menge, kosten (selbst herstellen, Kupfer), fertig (gegen fertig kaufen, Kupfer; fehlt: nicht zu haben), regel
    (wie einkauf.regel: mindest, billig, günstig, horten))]."""
    aus = {}
    belege = {k.get("gruppe"): k.get("beleg") or "vermutet" for k in st.get("konflikte") or () if isinstance(k, dict)}
    gruppen, n = [], 0
    for g in st.get("alternativen") or ():
        if not isinstance(g, dict) or not g.get("zeilen"):
            continue
        z = []
        for x in g["zeilen"]:
            if not isinstance(x, dict) or not isinstance(x.get("item_id"), int) or n >= MAX_RAIDSTUNDE:
                continue
            e = dict(id=x["item_id"])
            for feld, kurz in (("dauer_min", "d"), ("preis", "p"), ("kosten_je_stunde", "k")):
                w = x.get(feld)
                if isinstance(w, (int, float)) and not isinstance(w, bool):
                    e[kurz] = _kurz(w)
            if x.get("gewaehlt"):
                e["gp"] = 1
            z.append(e)
            n += 1
        if z:
            gruppen.append(dict(g=_text(g.get("gruppe") or "", 40), b=RAIDSTUNDE_BELEG.get(belege.get(g.get("gruppe"), "vermutet"), "vermutet"), z=z))
    if gruppen:
        aus["raidstunde"] = gruppen
    hz = []
    for z in (zettel or {}).get("herstellen") or () if isinstance(zettel, dict) else ():
        if not isinstance(z, dict) or not isinstance(z.get("item_id"), int) or len(hz) >= MAX_HERSTELLEN:
            continue
        e = dict(id=z["item_id"], menge=_zahl(z.get("menge")), regel=_text(z.get("regel"), 12))
        for feld, kurz in (("kosten_herstellen", "kosten"), ("kosten_fertig", "fertig")):
            if isinstance(z.get(feld), int) and not isinstance(z.get(feld), bool):
                e[kurz] = z[feld]
        hz.append(e)
    if hz:
        aus["herstellen"] = hz
    return aus


MAX_LAGERHUETER = 60             # Lager > Liegt lange: so viele Items hoechstens (Lagerhueter zuerst, dann nach Wert)
MAX_KAPITAL = 60                 # Lager > Gebundenes Kapital: so viele Items hoechstens (groesster Einstand zuerst)
MAX_FARMRADAR = 30               # Aktivitaeten > Farm-Radar: so viele Orte hoechstens
# Urteile als kurze Schluessel (das Addon uebersetzt sie); gerechnet wie die Seiten Lager > Liegt lange und Aktivitaeten > Farm-Radar.
LAGERHUETER_URTEIL = {"Lagerhüter": "lagerhueter", "liegt": "liegt", "läuft": "laeuft"}
FARMRADAR_URTEIL = {"am meisten": "am_meisten", "weniger": "weniger", "kein Vergleich": "kein_vergleich", "zu wenig Runden": "zu_wenig"}


def lagerhueterliste(con, konfig, jetzt, lagerliste):
    """Lager > Liegt lange im GROB-Fenster (GrobLager.lua), aus derselben Funktion wie die Seite /lager?r=lange (lagerhueter.liste):
    dict(anzahl, wert, gebuehren, zahl {lagerhueter, liegt, laeuft}, items). Summen und Zahlen ueber ALLE freien Posten, items nur die
    ersten MAX_LAGERHUETER (Lagerhueter zuerst, dann nach Wert) mit id, name, q, menge, tage (ganze Tage im Lager, fehlt unbekannt),
    seitBeginn (true: lag schon in der ersten Aufnahme, also mindestens), urteil (LAGERHUETER_URTEIL), regel (lagerhueter.REGELN), wert
    (0 = kein Preis), gebuehren (verlorene Gebuehren, geschaetzt), eingestellt, verkauft, abgelaufen, seitVerkauf (abgelaufen seit dem
    letzten Verkauf), tageVerkauf (Tage seit dem letzten eigenen Verkauf, fehlt ohne Verkauf), empfehlung (Aktion der Lagerliste),
    einstand (Kupfer, fehlt unbekannt). Den Satz baut das Addon aus regel und Zahlen in seiner Sprache. Freiwilliger Abschnitt (schema 2).
    Ohne freien Bestand oder bei einem Fehler: None."""
    try:
        from .auswertung import lagerhueter
        roh = lagerhueter.liste(con, konfig, jetzt, lagerliste)
        if not roh:
            return None
        zahl = dict(lagerhueter=0, liegt=0, laeuft=0)
        items = []
        for x in roh:
            u = LAGERHUETER_URTEIL.get(x.get("urteil"))
            if u is None:
                continue
            zahl[u] += 1
            nummer = _nummer(str(x.get("item") or ""))
            if nummer is None or len(items) >= MAX_LAGERHUETER:
                continue
            e = dict(id=nummer, name=_text(x.get("name"), 60) or "Item %d" % nummer, q=_zahl(x.get("qualitaet")), menge=_zahl(x.get("menge")),
                     urteil=u, regel=_text(x.get("regel"), 30), wert=_zahl(x.get("wert")), gebuehren=_zahl(x.get("gebuehren_verloren")),
                     eingestellt=_zahl(x.get("eingestellt")), verkauft=_zahl(x.get("verkauft")), abgelaufen=_zahl(x.get("abgelaufen")),
                     seitVerkauf=_zahl(x.get("abgelaufen_seit_verkauf")), empfehlung=_text((x.get("empfehlung") or {}).get("aktion"), 30))
            if x.get("seit_tagen") is not None:
                e["tage"] = int(x["seit_tagen"])
                if x.get("seit_beginn"):
                    e["seitBeginn"] = True
            if x.get("tage_seit_verkauf") is not None:
                e["tageVerkauf"] = _zahl(x["tage_seit_verkauf"])
            if x.get("einstand") is not None:
                e["einstand"] = _zahl(x["einstand"])
            items.append(e)
        return dict(anzahl=sum(zahl.values()), wert=sum(_zahl(x.get("wert")) for x in roh), gebuehren=sum(_zahl(x.get("gebuehren_verloren")) for x in roh),
                    zahl=zahl, items=items)
    except Exception:
        return None


def kapitalliste(con, konfig, jetzt, lagerliste):
    """Lager > Gebundenes Kapital im GROB-Fenster (GrobLager.lua), aus derselben Funktion wie die Seite /lager?r=kapital (positionen.liste):
    dict(anzahl, einstand, wert, jeCharakter, items). Summen ueber ALLE Posten, items nur die ersten MAX_KAPITAL (groesster Einstand
    zuerst) mit id, name, q, menge, lager (davon im Lager), ah (davon in laufenden Auktionen), einstand, wert (Wert heute, fehlt ohne
    Preis), preis (heutiger Stueckpreis), deckung (noetiges Brutto), quote (Brutto zum heutigen Preis durch die Deckung in ganzen
    Prozent), urteil (positionen: mit_gewinn, deckt, unter_einstand, raus, behalten, pruefen), tage (seit dem aeltesten verbliebenen
    Einkauf). jeCharakter: [dict(n Name ohne Realm, einstand, wert)], anteilig nach den Stueck je Charakter laut Lagerliste (Taschen, Bank,
    Post); was nur in Auktionen liegt, zaehlt dort nicht mit. Freiwilliger Abschnitt (schema 2). Ohne Posten oder bei einem Fehler: None."""
    try:
        from .auswertung import positionen
        markt, posten = lagerliste
        roh = positionen.liste(con, konfig, jetzt, markt, posten)
        if not roh:
            return None
        je_item = {p["item"]: p for p in posten}
        je_char = {}
        items = []
        for x in roh:
            einstand, wert = _zahl(x.get("einstand")), _zahl(x.get("wert"))
            orte = [(str(c).split("-")[0], _zahl(n)) for (c, _ort), n in ((je_item.get(x.get("item")) or {}).get("orte") or {}).items() if _zahl(n) > 0]
            # Teiler: ganze Menge des Postens (mindestens die Stueck im Lager), damit der Teil im AH keinem Charakter zufaellt.
            gesamt = max(sum(n for _, n in orte), _zahl(x.get("menge")))
            for c, n in orte:
                d = je_char.setdefault(c, [0, 0])
                d[0] += einstand * n / gesamt
                d[1] += wert * n / gesamt
            nummer = _nummer(str(x.get("item") or ""))
            if nummer is None or len(items) >= MAX_KAPITAL:
                continue
            e = dict(id=nummer, name=_text(x.get("name"), 60) or "Item %d" % nummer, q=_zahl(x.get("qualitaet")), menge=_zahl(x.get("menge")),
                     lager=_zahl(x.get("im_lager")), ah=_zahl(x.get("in_auktion")), einstand=einstand, urteil=_text(x.get("aktion"), 20),
                     tage=int(x.get("tage") or 0))
            if x.get("wert") is not None:
                e["wert"] = wert
            if x.get("preis"):
                e["preis"] = _zahl(x["preis"])
            if x.get("deckung"):
                e["deckung"] = _zahl(x["deckung"])
            if x.get("deckung_quote") is not None:
                e["quote"] = int(round(x["deckung_quote"] * 100))
            items.append(e)
        return dict(anzahl=len(roh), einstand=sum(_zahl(x.get("einstand")) for x in roh), wert=sum(_zahl(x.get("wert")) for x in roh),
                    jeCharakter=[dict(n=c, einstand=int(round(d[0])), wert=int(round(d[1]))) for c, d in sorted(je_char.items(), key=lambda kv: (-kv[1][0], kv[0]))],
                    items=items)
    except Exception:
        return None


def _satzweise(text, laenge):
    """text, hoechstens laenge Zeichen; wird gekuerzt, dann am letzten Satz- oder Teilsatzende (". " oder "; ") mit Punkt."""
    s = _text(text)
    if len(s) <= laenge:
        return s
    s = s[:laenge]
    ende = max(s.rfind(". "), s.rfind("; "))
    return (s[:ende] + ".") if ende > laenge // 4 else s


def farmradarliste(con, konfig, jetzt, markt=None, runden=None):
    """Aktivitaeten > Farm-Radar im GROB-Fenster (GrobAktivitaeten.lua), aus denselben Funktionen wie die Seite /aktivitaeten?r=radar
    (beschaffung.farmradar, beschaffung.gold_je_stunde): (farmRadar, deineStunde).
    farmRadar: hoechstens MAX_FARMRADAR Orte in der Reihenfolge der Seite, je art, zone, runden (gewertet), alle (alle Runden), stunden
    (eine Nachkommastelle), heute und damals (Gold je Stunde in Kupfer, fehlt ohne Wert), absetzbar, eigen, muenzen (je Stunde), urteil
    (FARMRADAR_URTEIL), grund (der Satz der Seite, deutsch, hoechstens 200 Zeichen, satzweise gekuerzt), gedeckelt [Itemnamen, die der Markt nicht ganz
    aufnimmt, hoechstens 3].
    deineStunde: dict(wert (fehlt unter dem Minimum), runden, stunden, min (Mindestzahl gewerteter Runden), jeArt {art: dict(wert, runden)}).
    Freiwillige Abschnitte (schema 2). Ohne Runden oder bei einem Fehler: (None, None)."""
    try:
        from .auswertung import aktivitaet, beschaffung
        runden = aktivitaet.runden(con, konfig, jetzt) if runden is None else runden
        if not runden:
            return None, None
        st = beschaffung.gold_je_stunde(con, konfig, jetzt, runden)
        stunde = dict(runden=_zahl(st.get("runden")), stunden=round(float(st.get("stunden") or 0), 1), min=beschaffung.MIN_RUNDEN,
                      jeArt={a: dict(runden=_zahl(d.get("runden")), **({"wert": _zahl(d["wert"])} if d.get("wert") is not None else {}))
                             for a, d in (st.get("je_art") or {}).items() if isinstance(a, str) and a.isidentifier()})
        if st.get("wert") is not None:
            stunde["wert"] = _zahl(st["wert"])
        radar = []
        for z in beschaffung.farmradar(con, konfig, jetzt, None, markt, runden)[:MAX_FARMRADAR]:
            e = dict(art=_text(z.get("art"), 20), zone=_text(z.get("zone"), 60), runden=_zahl(z.get("runden")), alle=_zahl(z.get("runden_alle", z.get("runden"))),
                     stunden=round(float(z.get("stunden") or 0), 1), absetzbar=_zahl(z.get("absetzbar_je_stunde")), eigen=_zahl(z.get("eigenbedarf_je_stunde")),
                     muenzen=_zahl(z.get("muenzen_je_stunde")), urteil=FARMRADAR_URTEIL.get(z.get("urteil"), ""), grund=_satzweise(z.get("grund"), 200),
                     gedeckelt=[_text(g.get("name"), 40) for g in (z.get("gedeckelt") or [])[:3] if isinstance(g, dict) and g.get("name")])
            if z.get("gold_je_stunde_heute") is not None:
                e["heute"] = _zahl(z["gold_je_stunde_heute"])
            if z.get("gold_je_stunde_damals") is not None:
                e["damals"] = _zahl(z["gold_je_stunde_damals"])
            radar.append(e)
        return radar, stunde
    except Exception:
        return None, None


def raidliste(con, konfig, jetzt):
    """Taschencheck vor dem Raid fuer /rh raid (auswertung.verbrauch.fuer_taschen): (raid, raidCharakter).
    Je Item id, name, je (Stueck fuer einen Abend, aufgerundet) und anderswo ("5 Bank Tom Eiche, 6 Post Lager Dienst":
    wo sonst etwas liegt, Stand der letzten Aufnahme). Die Taschen zaehlt das Addon live. Ohne Modul oder bei Fehler: ([], "")."""
    try:
        from .auswertung import verbrauch
        zeilen = verbrauch.fuer_taschen(con, konfig, jetzt)
        aus, charakter = [], ""
        worte = {"tasche": sprache.t("Tasche", "bags"), "bank": sprache.t("Bank", "bank"), "post": sprache.t("Post", "mail")}
        for z in zeilen or []:
            nummer = z.get("item_id")
            if not isinstance(nummer, int) or isinstance(nummer, bool) or nummer <= 0:
                continue
            charakter = charakter or _text(z.get("charakter"))
            wo = sorted((z.get("anderswo") or {}).items(), key=lambda x: (-x[1], str(x[0])))
            anderswo = ", ".join("%d %s %s" % (n, worte.get(o, str(o)), c) for (c, o), n in wo if n)
            aus.append(dict(id=nummer, name=_text(z.get("name")) or "Item %d" % nummer, je=_zahl(z.get("noetig")), anderswo=anderswo[:160]))
        return aus, charakter
    except Exception:
        return [], ""


def orte_der_zeile(p, charakter):
    """Wo die Items einer Zeile "einstellen" laut der letzten Aufnahme liegen, fuer die Reihenfolge im Addon: dict(t, b, p, x, bei).
    t, b, p: Taschen, Bank und Post des Charakters der Zeile (voller Name wie in p["orte"]); x: Stueck bei anderen Charakteren,
    bei: der andere Charakter mit den meisten (Name ohne Realm), sonst "". Das Addon zaehlt Taschen und Bank live; live gewinnt."""
    t = b = post = 0
    andere = {}
    for (c, ort), n in (p.get("orte") or {}).items():
        n = _zahl(n)
        if c == charakter:
            if ort == "tasche":
                t += n
            elif ort == "bank":
                b += n
            elif ort == "post":
                post += n
        elif n > 0:
            kurz = str(c).split("-")[0]
            andere[kurz] = andere.get(kurz, 0) + n
    bei = max(sorted(andere), key=lambda k: andere[k]) if andere else ""
    return dict(t=t, b=b, p=post, x=sum(andere.values()), bei=bei)


def bekannte_items(posten):
    """Welche Items das Programm je Charakter zuletzt gesehen hat (Taschen, Bank, Post; ungebunden, ohne laufende Auktionen):
    [dict(n=Name ohne Realm, ids=[Item-IDs aufsteigend])]. Varianten zaehlen mit ihrer Grund-ID. Das Addon zeigt damit Items,
    die seit der letzten Aufnahme neu in die Taschen kamen (gecraftet, gekauft, aus der Post). Bei einem Fehler: []."""
    try:
        je = {}
        for p in posten:
            teile = str(p.get("item")).split(":")
            if len(teile) < 2 or teile[0] != "i" or not teile[1].isdigit():
                continue
            for (c, _ort), n in (p.get("orte") or {}).items():
                if _zahl(n) > 0:
                    je.setdefault(str(c).split("-")[0], set()).add(int(teile[1]))
        return [dict(n=k, ids=sorted(je[k])) for k in sorted(je)]
    except Exception:
        return []


def baue(con, konfig, jetzt, zettel=_NEU):
    """Der Inhalt von Daten.lua als dict. zettel: ein schon gerechneter Einkaufszettel (oder None); ohne Angabe rechnet baue ihn selbst.
    Alles laeuft in einem Rechenlauf (rechenlauf.einmal): Was mehrere Abschnitte gleich rechnen, wird nur einmal gerechnet."""
    with rechenlauf.einmal():
        return _baue(con, konfig, jetzt, zettel)


def _baue(con, konfig, jetzt, zettel):
    if zettel is _NEU:
        zettel = einkaufszettel(con, konfig, jetzt)
    einkauf, einkauf_summe, einkauf_frist = einkaufsliste(zettel)
    auftraege, auftraege_erzeugt, auftraege_roh = _auftragsliste(con, konfig, jetzt)
    raid, raid_charakter = raidliste(con, konfig, jetzt)
    markt, posten = lager.lagerliste(con, konfig, jetzt)
    je_item = {p["item"]: p for p in posten}
    b = besuch.bewerte(con, konfig, jetzt, posten, markt)
    empfehlungen = []
    eng = engine_teile(con, konfig, jetzt)
    for c in b["charaktere"]:
        for x in c["einstellungen"] + c["wartet"]:
            p = je_item[x["item"]]
            nummer = _nummer(x["item"])
            if nummer is None:
                continue
            if x["item"] in eng and "verkaufen" not in eng[x["item"]]["teile"]:
                continue                  # die Wirtschaftsengine entscheidet dieses Item und verkauft es nicht
            kann_varianten = p.get("klasse") in kandidaten.VARIANTEN_KLASSEN and (p["qualitaet"] or 0) >= 2
            zeile = dict(id="V|%s|%s" % (x["item"], kandidaten.tag(jetzt)), aktion="einstellen", item=nummer, name=x["name"], charakter=c["name"].split("-")[0],
                         menge=x["menge"], preis=x["preis"], ab=pruefregel.untergrenze(p["H"], p["N"]), hoch=int(p["N"] * lager.OBERGRENZE_MIT_SCAN), leer=int(p["N"] * rechnen.S_HOCH),
                         stunden=x["laufzeit"], gebuehr=x["gebuehr"], haendler=p["H"], scan=not kann_varianten)
            zeile.update(orte_der_zeile(p, c["name"]))
            empfehlungen.append(zeile)
    lst = listen(con, konfig, jetzt)
    funde = kandidaten.finde(markt, konfig, jetzt, papier.verkauft_bis(con, jetzt), papier.scans_bis(con, jetzt))
    konto = papier.lade(con)
    kasse = konto["konten"]["normal"]["bar"] if konto else int(konfig["papier"]["startkapital"])
    proben = list(funde["kandidaten"]) + [k for k in funde["abgelehnt"] if k.get("obergrenze") and k["obergrenze"] >= konfig["order"]["gewinn_je_order_min"]]
    for k in proben[:MAX_PROBEN]:
        nummer = _nummer(k["item"])
        if nummer is None or "wunsch" not in k:
            continue
        grenze, _ = kandidaten.kaufgrenze(markt.zeile(k["item"]), k["wunsch"], konfig["order"])
        empfehlungen.append(dict(id=k["kennung"], aktion="probe", item=nummer, name=k["name"], signal=k["signal"], kaufBis=grenze, maxMenge=k["wunsch"],
                                 normal=k["eingang"]["N"], kasse=kasse, gueltigBis=k.get("gueltig_bis", 0), **datenstand_felder(k)))
    # Ein Item, das schon im Einkaufszettel der Versorgung steht, bekommt keine zweite Pruefzeile mit eigener Grenze (F7).
    empfehlungen.extend(pruefliste(con, konfig, jetzt, {e["item"] for e in empfehlungen} | {e["id"] for e in einkauf}))
    tooltip = {}
    vorlagen_aus, vorlage_preise = vorlagenliste(con, konfig, jetzt, markt)
    # Items der Listen zuerst: Fuer Kaufen, Vorrat und Beobachten braucht das Addon ihren Normalpreis (Zustand ohne Scan).
    wichtig = ["i:%d" % z["item"] for z in lst["zeilen"]] + ["i:%d" % n for n in sorted(vorlage_preise)]
    wichtig += [p["item"] for p in posten] + ["i:%d" % e["id"] for e in einkauf] + ["i:%d" % a["item"] for a in auftraege if a["item"] > 0]
    wichtig += [z[0] for z in con.execute("SELECT DISTINCT item FROM beobachtung WHERE entfernt_seit IS NULL")] + [k["item"] for k in proben]
    try:
        # Was Rob in frueheren Runden erbeutet hat: Damit kann die Leiste im Spiel die laufende Runde schaetzen, auch wenn nichts davon im Lager liegt.
        wichtig += [z[0] for z in con.execute("SELECT item FROM runde_item GROUP BY item ORDER BY MAX(letzte) DESC")]
    except Exception:
        pass                      # Datenbank ohne die Rundentabellen
    urteil = urteile(con, konfig, markt, posten, jetzt)
    fenster = zeitfenster(con, konfig, [_nummer(p["item"]) for p in posten])
    for schluessel in wichtig:
        nummer = _nummer(schluessel)
        m = markt.zeile(schluessel)
        if nummer is None or nummer in tooltip or len(tooltip) >= MAX_TOOLTIP or not (m["N"] or nummer in urteil):
            continue
        eintrag = dict(n=m["N"], ab=pruefregel.untergrenze(m["H"], m["N"])) if m["N"] else {}
        eintrag.update(urteil.get(nummer, {}))
        if nummer in fenster:
            eintrag["zeit"] = fenster[nummer]
        tooltip[nummer] = eintrag
    try:
        from .auswertung import aktivitaet
        alle_runden = aktivitaet.runden(con, konfig, jetzt)       # einmal fuer Leiste und Farm-Radar
    except Exception:
        alle_runden = None
    runden, schnitt = rundenliste(con, konfig, jetzt, alle_runden)
    handeln = handeln_zusatz(con, konfig, jetzt, auftraege, auftraege_roh, b, markt, posten)    # GROB Handeln: Felder je Auftrag, Plan, Verdraengt
    aus = dict(schema=SCHEMA, erzeugt=jetzt, tool=TOOL_VERSION, addon_ab=ADDON_AB, herkunft=HERKUNFT,
               konfig=konfig.sha256[:12], quittung=int(dbm.meta_lies(con, "addon_quittung", 0) or 0),
               generation=str(dbm.meta_lies(con, "addon_generation", "") or ""), preisstand=markt.zeit.get("min") or 0,
               empfehlungen=empfehlungen, tooltip=tooltip, runden=runden, rundenSchnitt=schnitt,
               einkauf=einkauf, einkaufSumme=einkauf_summe, einkaufFrist=einkauf_frist,
               auftraege=auftraege, auftraegeErzeugt=auftraege_erzeugt, raid=raid, raidCharakter=raid_charakter, bekannt=bekannte_items(posten),
               listen=lst, listenBestand=listen_bestand(con, lst, vorlage_preise), vorlagen=vorlagen_aus, vorlagePreise=vorlage_preise,
               charaktere=charakterliste(con))
    stand = datenstandblock(con, konfig, jetzt)
    if stand is not None:
        aus["datenstand"] = stand
    tab = datenstand_tabellen(con, konfig, jetzt)            # Runde 2 der Spielfenster-Exportfelder (freiwillig)
    if tab:
        aus["datenstandTab"] = tab
    lb = listen_budget(auftraege_roh)
    if lb is not None:
        aus["listenBudget"] = lb
    vorrat = versorgungsliste(con, konfig, jetzt, zettel)
    if vorrat is not None:
        aus["versorgung"] = vorrat
    # GROB Welle 3: Lager > Liegt lange und Gebundenes Kapital, Aktivitaeten > Farm-Radar (freiwillige Abschnitte, schema 2)
    huter = lagerhueterliste(con, konfig, jetzt, (markt, posten))
    if huter is not None:
        aus.update(lagerhueter=huter)
    kapital = kapitalliste(con, konfig, jetzt, (markt, posten))
    if kapital is not None:
        aus.update(kapital=kapital)
    if alle_runden:
        radar, stunde = farmradarliste(con, konfig, jetzt, markt, alle_runden)
        if radar is not None:
            aus.update(farmRadar=radar, deineStunde=stunde)
    # GROB ab Welle 4: je Bereich ein Modul in handel/grobexport (freiwillige Abschnitte, schema 2)
    from handel import grobexport
    aus.update(grobexport.alle(con, konfig, jetzt, dict(markt=markt, posten=posten, runden=alle_runden, zettel=zettel)))
    kopf = kopfabschnitt(con, konfig, jetzt, (markt, posten))
    if kopf is not None:
        aus["kopf"] = kopf
    aus.update(handeln)
    return aus


def kopfabschnitt(con, konfig, jetzt, lagerdaten):
    """Abschnitt "kopf" (S1/S6/S7, freiwillig, schema 2): derselbe Kopf wie oben auf der Uebersicht, fuer das GROB-Fenster.
    Inhalt und Einheiten: kopfdaten.abschnitt und doku\\Kopf-Abschnitt-Daten-2026-12-03.md. Ein Fehler kostet nur diesen Abschnitt."""
    try:
        from . import kopfdaten
        return kopfdaten.abschnitt(con, konfig, jetzt, lagerdaten)
    except Exception:
        return None


def listen_bestand(con, lst, weitere=()):
    """Bestand je Item der Vorrats- und Wunschlisten fuer die Reiter Vorrat und Beobachten im Addon (0.23.0):
    {Item-Nummer: dict(g=gesamt, orte=[dict(n, t, b)])}, gerechnet wie bei auftraege (_orte): g zaehlt alle Charaktere und
    Orte, orte nennt je Charakter Taschen und Bank, die das Addon live zaehlt. Wagenzeilen brauchen das nicht (dort zaehlt
    nur der Kaufbeleg). weitere: Item-Nummern, die dazukommen (die Items der Vorlagen fuer den Profilassistenten, 0.24.0).
    Ohne Daten oder bei einem Fehler: {}."""
    try:
        arten = {l["id"]: l["art"] for l in lst.get("listen") or []}
        nummern = sorted({z["item"] for z in lst.get("zeilen") or [] if arten.get(z.get("liste")) in ("vorrat", "wunsch")} | set(weitere or ()))
        orte = _orte(con, {"i:%d" % n for n in nummern})
        aus = {}
        for n in nummern:
            if "i:%d" % n in orte:
                gesamt, je = orte["i:%d" % n]
                aus[n] = dict(g=gesamt, orte=je)
        return aus
    except Exception:
        return {}


LISTEN_SCHEMA = 1
LISTEN_WEG_TAGE = 60          # Grabsteine so lange mitschicken; danach kennt das Addon die Zeile ohnehin nicht mehr
LISTEN_ANTWORTEN = 200        # so viele letzte Antworten auf Addon-Aenderungen


def listen(con, konfig, jetzt):
    """Die Listen fuer das Addon (doku\\Austauschformat-Listen.md): dict(schema, stand, listen, zeilen, weg, ids, antworten).
    listen/zeilen: alle offenen Listen und ihre offenen Zeilen mit rev; Vorratszeilen eines Profils tragen die gerechneten
    Mengen (gerechnet = true, solange keine eigene Zahl eingetragen ist). Wagenzeilen tragen gekauft, unterwegs und zustand.
    weg: Grabsteine {id: rev}. ids: vorlaeufige Id des Addons -> Id im Programm. antworten: was aus den letzten Addon-Aenderungen wurde.
    Ein Fehler geht an den Aufrufer weiter (ListenFehler): Listen und Quittung sind eine Einheit, eine leere Fassung mit gueltiger
    Quittung liesse das Addon seine noch nicht gelesenen Aenderungen verwerfen (Gesamtreview B6a). schreibe() schreibt dann nicht."""
    from .auswertung import kaufbelege, listen as listenm
    leer = dict(schema=LISTEN_SCHEMA, stand=jetzt, listen=[], zeilen=[], weg={}, ids={}, antworten=[])
    try:
        offen = listenm.offene_listen(con, None, jetzt)
        gerechnet = {}
        try:
            for v in listenm._vorratszeilen(con, konfig, jetzt):
                if v["liste_id"]:
                    gerechnet[(v["liste_id"], v["item"])] = v
        except Exception:
            pass
        kaeufe = listenm.zuteilung(con, jetzt)
        unterwegs = kaufbelege.unterwegs(con, jetzt)
        aus = dict(leer)
        aus["listen"] = [dict(id="L%d" % l["id"], art=l["art"], name=_text(l["name"], 80), besitzer=l["besitzer"] or "account", zweck=l["zweck"] or "",
                              frist=l["frist"] or "", rev=l["rev"]) for l in offen]
        for e, l in zip(aus["listen"], offen):
            h = str(l.get("herkunft") or "")
            if l["art"] == "wagen" and h.startswith("auffuellen:L") and h[12:].isdigit():
                e["fuer"] = "L" + h[12:]                   # Auffuell-Wagen dieser Vorratsliste (Profilassistent, 0.24.0)
            if l.get("profil_id"):
                e.update(_profil_felder(con, konfig, l["profil_id"]))
            e.update(listenm.budget_export(con, l["id"], jetzt))   # S4/O11: budget, ausgegeben (Kupfer), nur Listen mit Gold-Budget
        zeilen = []
        for l in offen:
            for z in listenm.zeilen(con, l["id"]):
                nummer = _nummer(z["item"])
                if nummer is None:
                    continue
                if l["art"] == "wagen" and not z["menge"] and z["min"] is None and z["ziel"] is None:
                    continue                           # Notizzeile ohne Menge (Verkaufsplan des Zielmodus): im Spiel nur "0/0"
                e = dict(id="Z%d" % z["id"], liste="L%d" % l["id"], item=nummer, rev=z["rev"])
                v = gerechnet.get((l["id"], z["item"]))
                for f in ("min", "ziel", "max", "menge", "verbraucht", "kauflimit", "zielpreis", "prioritaet"):
                    w = z[f]
                    if w is None and v is not None and f in ("min", "ziel", "max"):
                        w, e["gerechnet"] = v[f], True
                    if w is not None:
                        e[f] = int(w)
                if z["weg"]:
                    e["weg"] = z["weg"]
                if z["notiz"]:
                    e["notiz"] = _text(_notiz_sprache(z), 200)
                if z["exklusiv"]:
                    e["exklusiv"] = True
                if l["art"] == "wagen":
                    k = kaeufe.get(z["id"]) or {}
                    e.update(gekauft=int(k.get("gekauft", 0)), zustand=k.get("zustand", "offen"))
                if unterwegs.get(z["item"]):
                    e["unterwegs"] = int(unterwegs[z["item"]])
                zeilen.append(e)
        aus["zeilen"] = zeilen
        seit = jetzt - LISTEN_WEG_TAGE * 86400
        weg = {}
        for z in con.execute("SELECT id, rev FROM liste WHERE (geloescht IS NOT NULL AND geloescht>=?) OR (erledigt IS NOT NULL AND erledigt>=? AND geloescht IS NULL)",
                             (seit, seit)):
            weg["L%d" % z["id"]] = z["rev"]
        for z in con.execute("SELECT z.id, z.rev FROM liste_zeile z JOIN liste l ON l.id=z.liste_id WHERE z.geloescht IS NOT NULL AND z.geloescht>=?", (seit,)):
            weg["Z%d" % z["id"]] = z["rev"]
        aus["weg"] = weg
        ids = {}
        for z in con.execute("SELECT temp_id, id FROM liste WHERE temp_id IS NOT NULL"):
            ids[z["temp_id"]] = "L%d" % z["id"]
        for z in con.execute("SELECT temp_id, id FROM liste_zeile WHERE temp_id IS NOT NULL"):
            ids[z["temp_id"]] = "Z%d" % z["id"]
        for z in con.execute("SELECT text, ziel FROM liste_aenderung WHERE op IN ('neu', 'neue_liste', 'neues_profil') AND ziel IS NOT NULL AND text LIKE '[A|%'"):
            ids.setdefault(z["text"][1:z["text"].index("]")], z["ziel"])
        aus["ids"] = ids
        aus["antworten"] = [dict(nr=z["nr"], char=z["charakter"], zeit=z["zeit"], ergebnis=z["ergebnis"], ziel=z["ziel"] or "", text=_text(z["text"] or "", 300))
                            for z in con.execute("SELECT * FROM liste_aenderung ORDER BY id DESC LIMIT ?", (LISTEN_ANTWORTEN,))]
        return aus
    except Exception as ex:
        raise ListenFehler("Listenblock für das Addon nicht gebaut: %s: %s" % (type(ex).__name__, ex)) from ex


class ListenFehler(RuntimeError):
    """Der Listenblock liess sich nicht bauen; Daten.lua bleibt in diesem Lauf, wie sie ist."""


def _profil_felder(con, konfig, profil_id):
    """Was der Profilassistent im Spiel ueber die Vorratsliste eines Profils wissen muss: vorlage, aktivitaet (Hauptaktivitaet) und
    abende (Einheiten je Woche mal Zielwochen: fuer so viele Abende reicht das Ziel). Ein Fehler hier laesst nur diese Felder weg."""
    try:
        from .auswertung import versorgung, vorlagen
        p = vorlagen.profil(con, profil_id)
        if p is None:
            return {}
        aus = dict(vorlage=p["vorlage"])
        if p.get("reserve_wochen") is not None:           # Profiltabelle der Seite Listen: Reserve in Wochen (fehlt: wie die Vorlage)
            aus["reserve"] = _kurz(p["reserve_wochen"])
        if konfig is not None:
            kat, hinweis = vorlagen.profil_katalog(con, konfig, p)
            stand = profil_stand(p, hinweis, vorlagen.HINWEIS_GEAENDERT)
            if stand:
                aus["stand"] = stand
            h = versorgung.haupt_aktivitaet(kat.get("profile") or [])
            if h is not None:
                aus["aktivitaet"] = h["kennung"]
                aus["abende"] = int(round(float(h["einheiten_je_woche"]) * float(kat["allgemein"]["ziel_wochen"])))
        return aus
    except Exception:
        return {}


def profil_stand(p, hinweis, geaendert):
    """Spalte Stand der Profiltabelle (listenseiten._reiter_profile) als Schluessel: geaendert (Vorlage geaendert, uebernehmen?), fehlt
    (Vorlage fehlt), folgt (folgt der Vorlage, kein eigener Stand); None: eigener Stand ohne Hinweis (die Seite zeigt nichts)."""
    if hinweis == geaendert:
        return "geaendert"
    if hinweis:
        return "fehlt"
    if not p.get("vorlage_stand"):
        return "folgt"
    return None


MAX_VORLAGEN = 12
MAX_VORLAGE_ITEMS = 80


def _kurz(x):
    """Zahl fuer Daten.lua: ganze Zahlen ganz, sonst auf vier Stellen."""
    x = float(x or 0)
    return int(x) if x == int(x) else round(x, 4)


def _preis_fuer(con, markt, schluessel, jetzt):
    """Stueckpreis fuer die Vorschau des Profilassistenten, nach derselben Regel wie die Seite Listen (listenseiten.Preise): billigstes
    fremdes Angebot einer geltenden Pruefung am AH, sonst der Mindestpreis der Preisdatei (geschaetzt, nach 3 Std. veraltet), der
    Haendler, wenn er billiger ist. Gibt dict(p, w) zurueck; p fehlt ohne Preis, w ist das Wort dazu."""
    from .auswertung import lager
    m = markt.zeile(schluessel) if markt is not None else {}
    scan = lager.neuester_scan(con, schluessel, jetzt)
    he, mi = m.get("HE") or None, m.get("min")
    if scan:
        stufen = sorted(p for p, n, eigene in scan["zeilen"] if eigene == 0 and n > 0)
        preis, wort = (stufen[0], "gemessen") if stufen else (None, "kein Angebot")
    elif mi:
        zeit = markt.zeit.get("min") if markt is not None else None
        preis, wort = mi, ("veraltet" if not zeit or jetzt - zeit > 3 * 3600 else "geschaetzt")
    else:
        preis, wort = None, "keine Daten"
    if he and (preis is None or he < preis):
        preis, wort = he, "Haendler"
    aus = dict(w=wort)
    if preis:
        aus["p"] = int(preis)
    return aus


def vorlagenliste(con, konfig, jetzt, markt=None):
    """Die Vorlagen fuer den Profilassistenten im Spiel (Addon 0.24.0, Gesamtreview B7): (vorlagen, preise).

    vorlagen: [dict(k Kennung, n Name, kl Klasse, r Rolle, g geprueft 1/0, mw/zw/hw Mindest-/Ziel-/Hoechstwochen, akt[dict(k, n,
    e Einheit, je Einheiten je Woche)], pl[Plaetze], items[dict(id, n, pl, g, h Herkunft, fz festes Ziel, v{Aktivitaet: {a, r}})])].
    Je Aktivitaet als Hauptaktivitaet (vorlagen.wende_an) und Item: a = Verbrauch je Einheit (mit der Abendregel), r = Verbrauch der
    uebrigen Aktivitaeten je Woche. Fuer N Abende rechnet das Addon das Ziel wie das Programm fuer ein Profil mit N / zw Einheiten je
    Woche: ceil(a * N + r * zw) (oder fz). preise: {Item-Nummer: dict(p Kupfer je Stueck, w Wort)}. Nur Items mit bekannter
    Itemnummer. Bei einem Fehler: ([], {}) - der Assistent fehlt dann, alles andere bleibt."""
    try:
        from .auswertung import lager, versorgung, vorlagen as vorlagenm
        if markt is None:
            markt = lager.Markt(con, konfig)
        aus, nummern = [], set()
        for v in vorlagenm.lade(konfig)["vorlagen"][:MAX_VORLAGEN]:
            kat = vorlagenm.katalog(konfig, v)
            g = kat["allgemein"]
            schl = versorgung._schluessel(con, kat) if kat["items"] else {}
            je_akt = {}
            for a in kat["profile"]:
                k2 = vorlagenm.wende_an(kat, dict(aktivitaet=a["kennung"], name=v["name"]))
                je_akt[a["kennung"]] = (k2["allgemein"], k2["profile"])
            items = []
            for e in kat["items"]:
                nummer = _nummer(schl.get(e["name"], (None, None))[0] or "")
                if nummer is None or len(items) >= MAX_VORLAGE_ITEMS:
                    continue
                verbrauch = {}
                for k, (allgemein, profile) in je_akt.items():
                    vv, je, woche, _ = versorgung._mengen(e, allgemein, profile)
                    a_wert = float(vv.get(k, 0))
                    r_wert = float(woche) - float(je.get(k, 0))
                    if a_wert > 0 or r_wert > 0:
                        verbrauch[k] = [_kurz(a_wert), _kurz(r_wert)]
                it = dict(id=nummer, n=_text(e["name"], 60), pl=_text(e["platz"], 30), g=1 if e.get("geprueft") else 0, h=e.get("herkunft") or "ah")
                if e.get("ziel") is not None:
                    it["fz"] = int(e["ziel"])
                if verbrauch:
                    it["v"] = verbrauch
                items.append(it)
                nummern.add(nummer)
            aus.append(dict(k=v["kennung"], n=_text(v["name"], 60), kl=str(v["klasse"] or "").upper(), r=_text(v["rolle"] or "", 30), g=1 if v["geprueft"] else 0,
                            mw=_kurz(g["mindest_wochen"]), zw=_kurz(g["ziel_wochen"]), hw=_kurz(g["hoechst_wochen"]),
                            akt=[dict(k=a["kennung"], n=_text(a["name"], 30), e=a["einheit"], je=_kurz(a["einheiten_je_woche"])) for a in kat["profile"]],
                            pl=[_text(x, 30) for x in kat.get("plaetze") or []], items=items))
        preise = {n: _preis_fuer(con, markt, "i:%d" % n, jetzt) for n in sorted(nummern)}
        return aus, preise
    except Exception:
        return [], {}


MAX_BERUFE_JE_CHARAKTER = 8


def charakterliste(con):
    """Die Charaktere mit ihrer Klasse fuer den Profilassistenten (s Schluessel Name-Realm, k Klassenkennung des Spiels in Grossbuchstaben; von Hand
    vor Import). Freiwillig b: Berufe wie die Seite Listen > Charaktere sie liest (charaktere.sicht, von Hand vor Import): [dict(n Beruf
    (englischer Name klein, z. B. "first aid", wie berufleveln.BERUF_WORT), s Stufe, m Hoechststufe (fehlt unbekannt), h 1 = von Hand)],
    nach Name; fehlt ohne Beruf (doku\\Spielfenster-Exportfelder-2026-12-03.md, Runde 2). Bei einem Fehler: []."""
    try:
        from .sammler import charaktere
        aus = [dict(s=_text(c["schluessel"], 80), k=str(c.get("klasse") or "").upper()) for c in charaktere.sicht(con)][:40]
    except Exception:
        return []
    try:
        hand = {(z[0], z[1]) for z in con.execute("SELECT charakter, beruf FROM charakter_beruf WHERE hand_rang IS NOT NULL OR hand_max IS NOT NULL")}
        je = {}
        for c in charaktere.sicht(con):
            for beruf, (rang, hoechst) in sorted(c.get("berufe", {}).items()):
                e = dict(n=_text(str(beruf).lower(), 24), s=_zahl(rang))
                if hoechst is not None:
                    e["m"] = _zahl(hoechst)
                if (c["schluessel"], beruf) in hand:
                    e["h"] = 1
                je.setdefault(c["schluessel"], []).append(e)
        for e in aus:
            if je.get(e["s"]):
                e["b"] = je[e["s"]][:MAX_BERUFE_JE_CHARAKTER]
    except Exception:
        pass                      # ohne Berufe bleibt die Liste, wie sie war
    return aus


def zeitfenster(con, konfig, nummern):
    """Tageszeitmuster fuer den Tooltip: Item-Nummer -> [{von, pz}], nur Fenster, die als Muster gelten (marktdaten.zeitfenster).
    von ist die Anfangsstunde eines Vier-Stunden-Fensters in Ortszeit, pz die Abweichung vom Tagesmedian in ganzen Prozent.
    Das Addon vergleicht mit der Uhrzeit im Spiel. Items ohne Stundenhistorie oder ohne Muster fehlen."""
    aus = {}
    try:
        from .auswertung import marktdaten
        m = marktdaten.markt(con, konfig)
        if m is None:
            return aus
        for nummer in nummern:
            if nummer is None or nummer in aus:
                continue
            f = marktdaten.zeitfenster(con, m, nummer)
            if f:
                aus[nummer] = [dict(von=von, pz=int(round(prozent))) for von, prozent, _ in f]
    except Exception:
        return {}                 # Datenbank ohne die Tabellen der oeffentlichen Quelle
    return aus


def herstell_wort(beruf):
    """Das Wort im Tooltip fuer die Empfehlung "schmieden" (Feld b, ab Addon 0.26.1): "Schmieden" bei Schmiedekunst, sonst
    "Herstellen (Beruf)"; bei einem unbekannten Beruf nur "Herstellen". Aeltere Addons uebergehen b und zeigen ihr festes Wort."""
    from .auswertung import beschaffung, marktdaten
    s = marktdaten.beruf_schluessel(beruf)
    if marktdaten.ist_schmieden(s):
        return sprache.t("Schmieden", "Smithing")
    if sprache.englisch():
        name = s.replace("-", " ").title() if s in beschaffung.BERUF else None
        return "Crafting (%s)" % name if name else "Crafting"
    name = beschaffung.BERUF.get(s)
    return "Herstellen (%s)" % name if name else "Herstellen"


def schmiedefaelle(con, konfig, jetzt):
    """Rezepte der Startliste aus den Herstellungsberufen ([herstellung] berufe, sonst die eigenen; marktdaten.herstellberufe), die nach
    heutigem Marktstand mehr bringen als der Rohverkauf ihrer Zutaten (vollstaendig bepreist, beide Verkaufspreise einig, verlorene
    Gebuehren abgezogen). Leer ohne frischen, geprueften Marktstand. Name und Exportschluessel 'schmieden' bleiben (das Addon liest sie)."""
    try:
        from .auswertung import marktdaten
        m = marktdaten.markt(con, konfig)
        s = marktdaten.letzter_stand(con, m) if m else None
        if s is None or not m.get("geprueft") or jetzt - s["quellzeit"] > marktdaten.ALT_AB:
            return []
        return [f for f in (marktdaten.fall_schmied(con, konfig, jetzt, alle=True, m=m) or []) if f["auswahl"] and f["vorteil"] > 0]
    except Exception:
        return []


def engine_teile(con, konfig, jetzt):
    """Die Items der geltenden Entscheidungen der Wirtschaftsengine: Schluessel -> dict(d (die Entscheidung), teile {teil: Mixeintrag}).
    Die Zutat einer Verarbeitung steht unter "zutat". Bei einem Fehler oder ohne Engine: {}."""
    aus = {}
    try:
        import time as _t
        from .auswertung import engine
        for d in engine.offene(con, konfig, jetzt if jetzt is not None else int(_t.time())).values():
            e = d["einheit_def"]
            zustaendig = d.get("items_zustaendig")
            if zustaendig is None:
                zustaendig = ([e["produkt"]] + [z for z, _ in e["zutaten"]]) if e["art"] == "kette" else [e["item"]]
            for i in zustaendig:
                aus.setdefault(i, dict(d=d, teile={}))
            for t in d.get("mix") or []:
                if not t.get("menge"):
                    continue
                if t["item"] in zustaendig and aus[t["item"]]["d"] is d:
                    aus[t["item"]]["teile"][t["teil"]] = t
                if t.get("zutat") in zustaendig and t["teil"].startswith("verarbeiten") and aus[t["zutat"]]["d"] is d:
                    aus[t["zutat"]]["teile"]["zutat"] = t
    except Exception:
        return {}
    return aus


def _engine_urteil(item, x):
    """Tooltip-Urteil aus einer Engine-Entscheidung (ohne Aenderung am Addon: dieselben Schluessel u, z, w)."""
    from .auswertung import empfehlungen, marktdaten
    d, t = x["d"], x["teile"]
    geld = marktdaten.rechnen_geld
    T = sprache.t
    if d.get("wirkung") not in ("halten",) and "verkaufen" in t:
        v = t["verkaufen"]
        return dict(u="verkaufen", z=int(v.get("preis") or 0), w=(T("Engine: %d einstellen, %s", "Engine: post %d, %s") % (
            v["menge"], empfehlungen.stichwort(d.get("risiko") or "sicher")))[:60])
    if "zutat" in t:
        return dict(u="zutat", z=int(d.get("vorteil") or 0), w=(T("Engine: für %s verarbeiten", "Engine: process for %s") % d["name"])[:60])
    if "haendler" in t:
        return dict(u="haendler", w=(T("Engine: %d zum Händler", "Engine: vendor %d") % t["haendler"]["menge"])[:60])
    wort = {"nichts": "egal", "gleichwertig": "gleichwertig", "unklar": "Daten dünn"}.get(d.get("urteil"), "halten")
    grenze = (T(", Grenze %s", ", limit %s") % geld(d["grenzpreis"])) if d.get("grenzpreis") and d.get("schluessel_item") == item else ""
    return dict(u="lagern", w=("Engine: %s%s" % (empfehlungen.stichwort(wort), grenze))[:60])


def urteile(con, konfig, markt, posten, jetzt=None):
    """Das Urteil je Item im Bestand fuer den Tooltip im Spiel (Plan 12, "Item-Urteil im Tooltip", Stufe 1): Item-Nummer ->
    dict(u, z, w). u ist der Schluessel des Urteils, z die eine Zahl in Kupfer (fehlt, wenn es keine gibt), w der Grund in wenigen Worten.

    Reihenfolge, wenn mehreres zutrifft: Raid, von Rob festgelegt, Zutat einer lohnenden Verarbeitung, dann die Regel der
    Lagerliste (lager.bewerte_posten). Ohne Daten (Aktion 'pruefen') gibt es kein Urteil. Varianten ('of the Beast') teilen
    sich die Nummer der Grundform; das Urteil gilt dann fuer die Grundform.
    """
    einstand = lager.einstand_bestand(con, konfig, {p["item"]: p.get("gesamt") or p["menge"] for p in posten})
    zutat = {}
    try:
        for r in lager.herstellen(con, konfig, markt):
            if r["lohnt"] and r["vorteil"] > 0:
                for t in r["teile"]:
                    if "haendler" in t and t["item"] not in zutat:
                        zutat[t["item"]] = r
    except Exception:
        pass                      # ohne Rezeptdaten gibt es kein Zutaten-Urteil
    aus = {}
    T = sprache.t
    for p in posten:
        nummer = _nummer(p["item"])
        if nummer is None or nummer in aus:
            continue
        aktion, stueck = p["aktion"], max(1, p["menge"] or p.get("gesamt") or 1)
        if p.get("raid"):
            d = dict(u="raid", w=T("Raid braucht %d, du hast %d", "Raid needs %d, you have %d") % (p["raid"], p.get("gesamt") or p["menge"]))
        elif p.get("markierung") == "behalten":
            d = dict(u="behalten", w=T("von dir festgelegt", "set by you"))
        elif p.get("markierung") == "reserviert":
            d = dict(u="behalten", w=(T("%d reserviert", "%d reserved") % p["reserviert"]) if p.get("reserviert") else T("von dir reserviert", "reserved by you"))
        elif p["item"] in zutat:
            r = zutat[p["item"]]
            d = dict(u="zutat", z=int(r["vorteil"]), w=(T("für %s, bringt so mehr als roh", "for %s, brings more than raw") % r["rezept"])[:60])
        elif aktion == "ah":
            d = dict(u="verkaufen", z=int(p["preis"]), w=T("je Stück, %d einstellen für %d Std.", "each, post %d for %d h") % (p["einstell_menge"], p["laufzeit"]))
        elif aktion == "ah_pruefen":
            d = dict(u="pruefen", w=T("lohnt am AH, erst den Preis dort prüfen", "worth it at the AH, check the price there first"))
            if p.get("N"):
                d["z"] = int(p["N"])
        elif aktion == "halten":
            d = dict(u="lagern", w=T("Preis steht gerade unter dem Üblichen", "price is below usual right now") if p["regel"] == 6 else
                     T("Angebote liegen unter deiner Preisgrenze", "offers are below your price floor"))
        elif aktion == "sammeln":
            d = dict(u="sammeln", w=T("Posten unter %s, erst mehr sammeln", "stack worth under %s, collect more first") % _geld_text(lager.MIN_POSTENWERT))
        elif aktion in ("haendler", "haendler_oder_behalten"):
            d = dict(u="haendler", w=T("bringt dort mehr als am AH", "brings more there than at the AH") if aktion == "haendler" else
                     T("verkauft sich am AH kaum", "hardly sells at the AH"))
            if p.get("H"):
                d["z"] = int(p["H"])
        else:
            continue
        # Einstand: was Rob fuer diese Stueck bezahlt hat (lager.einstand_bestand). e je Stueck, nb der Verkaufspreis, ab dem
        # nach Provision nichts verloren ist, v das Ergebnis der Empfehlung gegen den Einstand fuer die gedeckten Stueck.
        # Die Empfehlung selbst aendert das nicht: Bezahltes Gold ist weg, es zaehlt, was die Ware heute bringt. Aber Rob
        # sieht, ob er mit Verlust verkauft.
        e = einstand.get(p["item"])
        if e:
            d["e"] = e["je_stueck"]
            d["nb"] = -(-e["je_stueck"] * 100 // (100 - rechnen.PROVISION_PROZENT))
            n = e["stueck"]
            if d["u"] == "verkaufen":
                d["v"] = rechnen.netto_aus_brutto(int(p["preis"]) * n) - e["kupfer"]
            elif d["u"] == "pruefen" and p.get("N"):
                d["v"] = rechnen.netto_aus_brutto(int(p["N"]) * n) - e["kupfer"]
            elif d["u"] == "haendler" and p.get("H"):
                d["v"] = int(p["H"]) * n - e["kupfer"]
            elif d["u"] == "zutat":
                r = zutat[p["item"]]
                eigen = 0                                             # was die eigenen Zutaten gekostet haben oder roh braechten
                for t in r["teile"]:
                    if "haendler" not in t:
                        continue
                    if t["item"] == p["item"]:
                        gedeckt = min(t["menge"], n)
                        eigen += e["kupfer"] * gedeckt // n + (t["kupfer"] * (t["menge"] - gedeckt) // t["menge"] if t["menge"] else 0)
                    else:
                        eigen += t["kupfer"]
                d["v"] = int(r["netto"] - r["kauf"] - eigen)
        aus[nummer] = d
    # Herstellen statt Rohverkauf (Schluessel u="schmieden" fuer jeden Beruf, b das Wort mit dem Beruf): Wer eine Zutat sonst verkaufen
    # wuerde, sieht, dass ein Rezept der Startliste mehr bringt.
    # Das beste Rezept zuerst; Raid, Festlegungen und Zutaten einer lohnenden Verarbeitung bleiben, wie sie sind.
    for f in (schmiedefaelle(con, konfig, jetzt) if jetzt is not None else []):
        for z in f["zutaten"]:
            alt = aus.get(z["item_id"])
            if z["habe"] > 0 and alt and alt["u"] in ("verkaufen", "pruefen", "lagern", "sammeln", "haendler"):
                aus[z["item_id"]] = dict(u="schmieden", z=int(f["vorteil"]), w=(sprache.t("%d für %s, mehr als Rohverkauf", "%d for %s, more than selling raw") % (
                    z["bedarf"], f["rezept"]))[:60])
                if f.get("beruf"):
                    aus[z["item_id"]]["b"] = herstell_wort(f["beruf"])
    # Wirtschaftsengine: Fuer ihre Items gilt ihr Urteil (Raid und eigene Festlegungen bleiben); der Einstand (e, nb) bleibt stehen.
    bestand = {_nummer(p["item"]) for p in posten}
    for item, x in engine_teile(con, konfig, jetzt).items():
        nummer = _nummer(item)
        if nummer is None or nummer not in bestand or (aus.get(nummer) or {}).get("u") in ("raid", "behalten"):
            continue
        d = _engine_urteil(item, x)
        alt = aus.get(nummer) or {}
        for k in ("e", "nb"):
            if k in alt:
                d[k] = alt[k]
        aus[nummer] = d
    return aus


def rundenliste(con, konfig, jetzt, alle=None):
    """Die letzten Runden und der Schnitt je Taetigkeit ueber sieben Tage, fuer die Leiste im Spiel: (runden, rundenSchnitt).

    runden: hoechstens MAX_RUNDEN Eintraege mit art, zone, beginn, dauer (Sekunden), wert (Schaetzwert der Beute), muenzen und,
    ab der Mindestdauer, jeStunde (geschaetzt: Beute plus Muenzen); freiwillig re (realisiert: Muenzen, Haendler, AH netto, Kupfer) und
    c (Charakter ohne Realm). rundenSchnitt: art -> jeStunde, runden. Nur Zahlen und kurze
    Texte; ein Addon vor 0.15.0 uebergeht beide Felder. Leer, wenn es keine Runden gibt oder die Tabellen fehlen.
    """
    try:
        from .auswertung import aktivitaet, rundenhistorie
        alle = aktivitaet.runden(con, konfig, jetzt) if alle is None else alle
        runden = []
        # re (realisiert: Muenzen, Haendler, AH netto, Kupfer) und c (Charakter ohne Realm) aus den Runden selbst (wie die Seite)
        je = {(x.get("art"), int(x["beginn"])): x for x in alle or () if not x.get("offen") and x.get("beginn")}
        for r in rundenhistorie.letzte(con, konfig, jetzt, MAX_RUNDEN, alle):
            d = dict(art=r["art"], zone=r["zone"], beginn=r["beginn"], dauer=r["dauer"], wert=r["wert"], muenzen=r["muenzen"])
            if r["je_stunde"] is not None:
                d["jeStunde"] = r["je_stunde"]
            x = je.get((r["art"], r["beginn"])) or {}
            if isinstance(x.get("realisiert"), (int, float)) and not isinstance(x.get("realisiert"), bool):
                d["re"] = int(x["realisiert"])
            if x.get("charakter"):
                d["c"] = _text(str(x["charakter"]).split("-")[0], 24)
            if r["dauer"] < aktivitaet.KURZ_S:                          # S22: Kurzrunde, im Spiel ausgeblendet (freiwillig)
                d["kurz"] = 1 if r.get("kurz") else 0
            runden.append(d)
        schnitt = {a: dict(jeStunde=s["je_stunde"], runden=s["runden"]) for a, s in rundenhistorie.schnitt(con, konfig, jetzt, 7, alle).items() if a.isalpha()}
        return runden, schnitt
    except Exception:
        return [], {}             # ein Fehler in der Historie darf die Liste fuer das AH nicht verhindern


def pruefliste(con, konfig, jetzt, schon=()):
    """Die Pruefliste aus den oeffentlichen Marktdaten als Eintraege 'pruefen': Item, Menge, Stueckpreis-Grenze (bis) und
    Gesamteinsatz (gesamt, 0 = keiner). Nur nachsehen. Ein Addon vor 0.12.0 kennt 'gesamt' nicht und uebergeht das Feld.

    Leer, wenn es keine geprueften Marktdaten gibt oder der Marktstand zu alt ist: Dann waeren Menge und Grenze irrefuehrend.
    """
    try:
        from .auswertung import marktdaten
        m = marktdaten.markt(con, konfig)
        s = marktdaten.letzter_stand(con, m) if m else None
        if s is None or not m.get("geprueft") or jetzt - s["quellzeit"] > marktdaten.ALT_AB:
            return []
        aus = []
        for p in marktdaten.pruefliste(con, konfig, jetzt, m):
            if p["item_id"] in schon or len(aus) >= MAX_PRUEFEN:
                continue
            aus.append(dict(id="P|i:%d|%s" % (p["item_id"], kandidaten.tag(jetzt)), aktion="pruefen", item=p["item_id"], name=p["name"], menge=int(p["menge"]),
                            bis=int(p["grenze"] or 0), gesamt=int(p.get("gesamt") or 0), wofuer=p["wofuer"][:60], stand=s["quellzeit"]))
        return aus
    except Exception:
        return []                 # Datenbank ohne die Tabellen der oeffentlichen Quelle, oder ein Fehler dort: die uebrige Liste bleibt


def _nummer(schluessel):
    """Die Item-ID aus einem schlichten Schluessel 'i:123'. Varianten ('i:1::2:3') bekommen keine Zeile."""
    teile = schluessel.split(":")
    return int(teile[1]) if len(teile) == 2 and teile[0] == "i" and teile[1].isdigit() else None


def _lua(wert, tiefe=1):
    if isinstance(wert, bool):
        return "true" if wert else "false"
    if isinstance(wert, (int, float)):
        return repr(wert)
    if isinstance(wert, str):
        sauber = "".join(z for z in wert if ord(z) >= 32)
        return json.dumps(sauber, ensure_ascii=False)
    einzug = "  " * tiefe
    if isinstance(wert, (list, tuple)):
        return "{\n" + "".join("%s%s,\n" % (einzug, _lua(x, tiefe + 1)) for x in wert) + "  " * (tiefe - 1) + "}"
    if isinstance(wert, dict):
        def name(k):
            if isinstance(k, int):
                return "[%d]" % k
            # Schluessel, die kein Lua-Bezeichner sind (Z12 ist einer, "A|Tom Eiche-PvP|812" nicht), stehen in eckigen Klammern.
            return k if k.isidentifier() and k.isascii() else "[%s]" % _lua(k)
        if all(not isinstance(v, (dict, list, tuple)) for v in wert.values()):
            return "{ " + ", ".join("%s = %s" % (name(k), _lua(v, tiefe + 1)) for k, v in wert.items()) + " }"
        return "{\n" + "".join("%s%s = %s,\n" % (einzug, name(k), _lua(v, tiefe + 1)) for k, v in wert.items()) + "  " * (tiefe - 1) + "}"
    raise TypeError("nicht darstellbar: %r" % (wert,))


def als_lua(d):
    return ("-- Geschrieben vom Handelsassistenten. Das Spiel liest diese Datei bei Login und /reload. Nicht von Hand aendern.\n"
            "-- Grenzen und Vorschlaege, keine Befehle. \"probe\" heisst: nur nachsehen, nicht kaufen. \"pruefen\" ebenso: nachsehen, ob Menge und Preis stimmen.\n"
            "-- \"einkauf\" ist der Einkaufszettel fuer den Vorrat: nur zum Nachsehen im AH, gekauft wird von Hand.\n"
            "-- \"auftraege\" ist die geordnete Liste der Empfehlungen; \"kaufen\" darin heisst ebenso: nachsehen, gekauft wird von Hand.\n"
            "RobsHandelDaten = " + _lua(d) + "\n")


# ---------------------------------------------------------------------------
# Groesse je Abschnitt (GS3): Budgets, Bericht, Kuerzen bei Ueberlauf
# ---------------------------------------------------------------------------

# Gewuenschte Konfigschluessel (konfig.py gehoert gerade einem anderen Schritt): [addon] budget_weich_kb, budget_hart_kb, gepackt.
BUDGET_WEICH = 1130 * 1000        # Ziel fuer die ganze Datei (Bytes): darueber nur eine Warnung (02.12.2026: +50 KB fuer kaufliste;
                                  # 03.12.2026: +75 KB fuer preisVerlauf, grobexport/verlauf.py; 04.12.2026: +5 KB fuer den Abschnitt erfolg)
BUDGET_HART = 3000 * 1000         # Obergrenze: darueber wird gekuerzt (KUERZEN_REIHENFOLGE), notfalls gar nicht geschrieben
KONSTANTEN_HART = 200000          # verschiedene Lua-Konstanten der Datei; Lua 5.1 erlaubt je Funktion 262.143 ("constant table overflow")
# Weiches Budget je Abschnitt in Bytes (gemessen 02.12.2026 auf Robs Daten, etwa das Dreifache; zusammen unter BUDGET_WEICH).
# 03.12.2026 (Spielfenster-Exportfelder): tooltip 200000 -> 160000 (gemessen 18,6 KB, wird bei Ueberlauf ohnehin zuerst gekuerzt), dafuer
# handelnWeg, handelnPlan und die neuen grobexport-Abschnitte lagerZweck, versRaid, rundenZonen, sysStatus, mehr kalTermine.
# Runde 2: einkauf 30000 -> 12800 (hoechstens MAX_EINKAUF = 25 Posten, schlimmster Fall 12,7 KB, gemessen 0,7 KB), datenstand 5000 -> 7300 (Fortschritt,
# Quellen; schlimmster Fall 7,3 KB); dafuer bilanz, tagesabschluss, listenBudget, datenstandTab und Zutaten je Ziel (listenZiele).
ABSCHNITT_BUDGET = dict(auftraege=120000, vorlagen=150000, tooltip=140000, listen=100000, empfehlungen=30000, einkauf=12800,
                        vorlagePreise=30000, listenBestand=30000, bekannt=30000, raid=10000, runden=5000, rundenSchnitt=5000,
                        datenstand=7300, charaktere=5000, versorgung=30000, lagerhueter=30000, kapital=25000, farmRadar=15000,
                        deineStunde=2000, kopf=3500,     # kopf: Kopf der Uebersicht (kopfdaten.abschnitt, 30 Tage Gold und Lagerwert)
                        handelnWeg=9000, handelnPlan=4000,   # GROB Handeln: Verdraengt und Zeitplan/Besuch (handeln_zusatz, 03.12.2026)
                        listenBudget=450, datenstandTab=1200)   # Runde 2 der Spielfenster-Exportfelder (03.12.2026)
_NOTIZ_BERUF = (("Rezept kaufen für %s %d–%d", "buy recipe for %s %d–%d"), ("für %s %d–%d", "for %s %d–%d"))
_NOTIZ_ZIEL = (("für %d× %s", "for %d× %s"),)


def _beruf_englisch(wort):
    from .auswertung import berufleveln
    for en, de in berufleveln.BERUF_WORT.items():
        if de == wort:
            return en.title()
    return wort


def _notiz_sprache(z):
    """Notiz einer Listenzeile in der Spielsprache: nur vom Programm erzeugte Texte (herkunft "ziel": berufleveln, ziele) werden
    uebersetzt; getippte Notizen und alles, was auf kein Muster passt, bleiben, wie sie sind."""
    n = z["notiz"]
    try:
        if z["herkunft"] != "ziel":
            return n
    except (KeyError, IndexError):
        return n
    return sprache.uebersetze(n, _NOTIZ_BERUF, teil=_beruf_englisch) or sprache.uebersetze(n, _NOTIZ_ZIEL) or n


def _grob_budgets():
    from handel import grobexport
    return grobexport.budgets()


ABSCHNITT_BUDGET.update(_grob_budgets())   # GROB ab Welle 4 (handel/grobexport)
ABSCHNITT_BUDGET_STANDARD = 2000  # alle uebrigen Abschnitte (einzelne Zahlen und Texte)
# Bei Ueberlauf der harten Grenze fallen diese Abschnitte in dieser Reihenfolge weg (der unwichtigste zuerst); der Abschnitt bleibt mit
# leerem Wert gleichen Typs stehen, damit das Addon ihn wie "keine Daten" behandelt. "tooltip" wird erst halbiert (die Eintraege
# stehen nach Wichtigkeit, die hinteren fallen zuerst), bis es passt. Nie gekuerzt werden: Kopf und Quittung, listen (mit der Quittung
# eine Einheit, Gesamtreview B6a), empfehlungen, auftraege, einkauf, raid, datenstand, charaktere, versorgung, lagerhueter, kapital,
# farmRadar, deineStunde und kopf (klein und gedeckelt, GROB-Fenster).
KUERZEN_REIHENFOLGE = (("vorlagen", "vorlagePreise"), ("bekannt",), ("runden", "rundenSchnitt"), ("listenBestand",), ("tooltip",))

# Schema 3 (siehe Kopf des Moduls). Gewuenschter Konfigschluessel: [addon] gepackt = false.
GEPACKT = False                   # Schalter: aus = Schema 2, Ausgabe unveraendert
SCHEMA_GEPACKT = 3
ADDON_AB_GEPACKT = "0.27.0"       # die erste Fassung mit Entpacken.lua und RH.SCHEMA_BIS = 3 (noch nicht gebaut)
PACKBAR = ("tooltip", "auftraege", "listenBestand", "vorlagePreise")

LETZTER_BERICHT = None            # der Bericht des letzten paket() in schreibe(), fuer Anzeigen und Fehlersuche


def _sammle_konstanten(wert, menge):
    """Traegt die Konstanten ein, die Lua 5.1 fuer wert in die Konstantentabelle der Datei legt: Zahlen und Zeichenketten,
    auch die Schluessel (Name oder [Zahl]); gleiche Werte nur einmal. Listenplaetze und true/false zaehlen nicht."""
    if isinstance(wert, bool):
        return
    if isinstance(wert, (int, float)):
        menge.add(("n", float(wert)))
    elif isinstance(wert, str):
        menge.add(("s", "".join(z for z in wert if ord(z) >= 32)))
    elif isinstance(wert, (list, tuple)):
        for x in wert:
            _sammle_konstanten(x, menge)
    elif isinstance(wert, dict):
        for k, v in wert.items():
            menge.add(("n", float(k)) if isinstance(k, int) else ("s", k))
            _sammle_konstanten(v, menge)


def groessen(d):
    """Die Groesse der Datei als_lua(d) je Abschnitt: dict(gesamt (Bytes), konstanten (verschieden, ganze Datei), abschnitte {name:
    dict(bytes, konstanten, budget)}). bytes ist die Zeile des Abschnitts in der Datei, wie als_lua sie schreibt."""
    alle, abschnitte = set(), {}
    for name, wert in d.items():
        eigene = {("s", name)}
        _sammle_konstanten(wert, eigene)
        alle |= eigene
        zeile = "  %s = %s,\n" % (name if name.isidentifier() and name.isascii() else "[%s]" % _lua(name), _lua(wert, 2))
        abschnitte[name] = dict(bytes=len(zeile.encode("utf8")), konstanten=len(eigene),
                                budget=ABSCHNITT_BUDGET.get(name, ABSCHNITT_BUDGET_STANDARD))
    return dict(gesamt=len(als_lua(d).encode("utf8")), konstanten=len(alle), abschnitte=abschnitte)


def _leer_wie(wert):
    return [] if isinstance(wert, (list, tuple)) else {} if isinstance(wert, dict) else "" if isinstance(wert, str) else 0


def _vermerke_kuerzung(d, gekuerzt):
    """Schreibt die gekuerzten Abschnitte in den Datenstand: gekuerzt = [Namen] und ein Bereich "Daten.lua" (eingeschraenkt), den
    schon das Addon 0.26.x anzeigt. Fehlt der Datenstand, entsteht ein kleiner."""
    stand = dict(d.get("datenstand") or dict(satz="Daten.lua war zu groß und wurde gekürzt.", bereiche=[]))
    stand["bereiche"] = list(stand.get("bereiche") or []) + [dict(n="Daten.lua", z="eingeschraenkt",
                                                                  g=_text("Zu groß, gekürzt: %s." % ", ".join(gekuerzt), MAX_GRUND))]
    stand["gekuerzt"] = list(gekuerzt)
    d["datenstand"] = stand


def paket(d, gepackt=None, hart=None, weich=None, konstanten_hart=None):
    """Daten.lua aus dem Inhalt d (baue): (roh in UTF-8 oder None, bericht).

    gepackt: Schema 3 mit gepackten Abschnitten (ohne Angabe: GEPACKT). Liegt die Datei unter der harten Grenze (Bytes und Konstanten),
    ist roh genau als_lua(d) bzw. als_lua(gepackt(d)). Sonst fallen Abschnitte nach KUERZEN_REIHENFOLGE weg, bis es passt; passt es
    auch dann nicht, ist roh None (schreibe() laesst die letzte gute Datei stehen). d selbst bleibt unveraendert.
    bericht: groessen() der geschriebenen Fassung, dazu warnungen [Text], gekuerzt [Name], gepackt [Name], schema."""
    gepackt = GEPACKT if gepackt is None else gepackt
    hart = BUDGET_HART if hart is None else hart
    weich = BUDGET_WEICH if weich is None else weich
    konstanten_hart = KONSTANTEN_HART if konstanten_hart is None else konstanten_hart
    arbeit, gekuerzt = dict(d), []
    schritte = [n for gruppe in KUERZEN_REIHENFOLGE for n in gruppe]

    def fassung():
        aus, namen = (packe(arbeit) if gepackt else (arbeit, []))
        return aus, namen, groessen(aus)

    aus, namen, g = fassung()
    while g["gesamt"] > hart or g["konstanten"] > konstanten_hart:
        if not schritte:
            break
        naechster = schritte[0]
        wert = arbeit.get(naechster)
        if naechster == "tooltip" and isinstance(wert, dict) and len(wert) > 1:
            arbeit[naechster] = dict(list(wert.items())[:len(wert) // 2])      # halbieren, die wichtigen vorne bleiben
        else:
            schritte.pop(0)
            if naechster in arbeit and wert:
                arbeit[naechster] = _leer_wie(wert)
            else:
                continue                                                      # nichts zu holen: gleich der naechste
        if naechster not in gekuerzt:
            gekuerzt.append(naechster)
        if d.get("datenstand") is None:                                       # vom Original aus neu vermerken, nie doppelt anhaengen
            arbeit.pop("datenstand", None)
        else:
            arbeit["datenstand"] = d["datenstand"]
        _vermerke_kuerzung(arbeit, gekuerzt)
        aus, namen, g = fassung()
    warnungen = []
    passt = g["gesamt"] <= hart and g["konstanten"] <= konstanten_hart
    if not passt:
        warnungen.append("Daten.lua zu groß (%d KB, %d Konstanten) auch nach dem Kürzen: nicht geschrieben." % (g["gesamt"] // 1000, g["konstanten"]))
    elif gekuerzt:
        warnungen.append("Daten.lua über der Obergrenze (%d KB): gekürzt um %s." % (hart // 1000, ", ".join(gekuerzt)))
    if g["gesamt"] > weich:
        warnungen.append("Daten.lua %d KB, Ziel höchstens %d KB." % (g["gesamt"] // 1000, weich // 1000))
    for name, a in g["abschnitte"].items():
        if a["bytes"] > a["budget"]:
            warnungen.append("Abschnitt %s %d KB, Budget %d KB." % (name, a["bytes"] // 1000, a["budget"] // 1000))
    g.update(warnungen=warnungen, gekuerzt=gekuerzt, gepackt=namen, schema=aus.get("schema"))
    return (als_lua(aus).encode("utf8") if passt else None), g


# ---------------------------------------------------------------------------
# Gepackte Abschnitte, Format RH1 (Schema 3; Gegenstueck in Lua: addon\RobsHandel\Entpacken.lua)
# ---------------------------------------------------------------------------
#
# Ein gepackter Abschnitt ist EINE Zeichenkette (eine Lua-Konstante statt tausender). Aufbau:
#
#   RH1,<art>,<feld>,<feld>...|<satz>|<satz>...
#
#   art   "m=z" Tabelle mit Zahlschluesseln, "m=s" mit Textschluesseln (erste Zelle jedes Satzes ist der Schluessel), "l" Liste.
#   feld  "name=typ": typ z Zahl, s Text, b Wahrheitswert (1/0), oder "name=[u=typ:u=typ...]" fuer eine Liste flacher Unter-
#         saetze (Untertypen z, s, b). Namen sind Lua-Bezeichner.
#   satz  Zellen mit "," getrennt in der Reihenfolge der Felder; leere Zelle = Feld fehlt (nil); leere Zellen am Ende entfallen.
#         Text: "~" ist der leere Text, sonst sind % | , ; : ~ und Steuerzeichen als %XX (zwei Hexziffern) geschrieben.
#         Unterliste: "~" ist die leere Liste, sonst Untersaetze mit ";" getrennt, deren Zellen mit ":" (alle Zellen, leer = nil).
#
# Kein zlib: Lua 5.1 im Spiel kann nicht billig entpacken; dieses Format zerlegt Lua mit string.gmatch. packe_abschnitt prueft jede
# Packung mit entpacke() gegen das Original und laesst den Abschnitt ungepackt, wenn etwas nicht genau zurueckkommt.

RH1 = "RH1"
_SONDER = set("%|,;:~")
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_GANZ = re.compile(r"^-?\d+$")


def _art(wert):
    if isinstance(wert, bool):
        return "b"
    if isinstance(wert, int):
        return "z"
    if isinstance(wert, float):
        return "z" if math.isfinite(wert) else None
    if isinstance(wert, str):
        return "s"
    if isinstance(wert, list) and all(isinstance(x, dict) for x in wert):
        return "l"
    return None


def _maskiere(s):
    s = "".join(z for z in s if ord(z) >= 32)          # wie _lua: Steuerzeichen fallen weg
    if s == "":
        return "~"
    return "".join("%%%02X" % ord(z) if z in _SONDER else z for z in s)


def _zelle(wert, typ):
    if typ == "b":
        return "1" if wert else "0"
    if typ == "z":
        return str(wert) if isinstance(wert, int) else repr(float(wert))
    return _maskiere(wert)


def _typen(saetze, erlaubt):
    """Feldname -> Typ ueber alle Saetze (Reihenfolge des ersten Auftretens), oder None, wenn ein Feld nicht passt."""
    typen = {}
    for s in saetze:
        for k, v in s.items():
            t = _art(v)
            if not isinstance(k, str) or not _NAME.match(k) or t is None or t not in erlaubt or typen.setdefault(k, t) != t:
                return None
    return typen


def packe_abschnitt(wert):
    """Ein Abschnitt als RH1-Text (siehe oben), oder None, wenn er sich nicht (genau) packen laesst: kein Satz, unpassende Werte
    oder Typen, gemischte Schluessel, oder entpacke() liefert nicht dasselbe zurueck."""
    try:
        if isinstance(wert, dict) and wert:
            schluessel = {_art(k) for k in wert}
            if len(schluessel) != 1 or schluessel - {"z", "s"} or not all(isinstance(v, dict) for v in wert.values()):
                return None
            kt = schluessel.pop()
            art, saetze = "m=" + kt, list(wert.values())
        elif isinstance(wert, list) and wert and all(isinstance(v, dict) for v in wert):
            art, kt, saetze = "l", None, wert
        else:
            return None
        typen = _typen(saetze, {"z", "s", "b", "l"})
        if typen is None:
            return None
        unter = {}
        for f, t in typen.items():
            if t == "l":
                u = _typen([x for s in saetze for x in s.get(f) or []], {"z", "s", "b"})
                if u is None:
                    return None
                unter[f] = u
        kopf = [RH1, art] + ["%s=[%s]" % (f, ":".join("%s=%s" % x for x in unter[f].items())) if t == "l" else "%s=%s" % (f, t) for f, t in typen.items()]
        zeilen = [",".join(kopf)]
        paare = wert.items() if kt else ((None, s) for s in wert)
        for k, s in paare:
            zellen = [_zelle(k, kt)] if kt else []
            for f, t in typen.items():
                if f not in s:
                    zellen.append("")
                elif t == "l":
                    zellen.append(";".join(":".join(_zelle(x[u], ut) if u in x else "" for u, ut in unter[f].items()) for x in s[f]) or "~")
                else:
                    zellen.append(_zelle(s[f], t))
            while zellen and zellen[-1] == "":
                zellen.pop()
            zeilen.append(",".join(zellen))
        text = "|".join(zeilen)
        return text if entpacke(text) == _sauber(wert) else None
    except Exception:
        return None


def _sauber(wert):
    """wert, wie er nach _lua im Spiel ankommt (Steuerzeichen in Texten fallen weg); fuer den Vergleich beim Packen."""
    if isinstance(wert, str):
        return "".join(z for z in wert if ord(z) >= 32)
    if isinstance(wert, (list, tuple)):
        return [_sauber(x) for x in wert]
    if isinstance(wert, dict):
        return {k: _sauber(v) for k, v in wert.items()}
    return wert


def _wert(zelle, typ):
    if zelle == "":
        return None
    if typ == "z":
        return int(zelle) if _GANZ.match(zelle) else float(zelle)
    if typ == "b":
        return zelle == "1"
    if zelle == "~":
        return ""
    return re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), zelle)


def entpacke(text):
    """Python-Referenz zu RH.Entpacke (Entpacken.lua): RH1-Text -> dict oder list. Fehlende Felder fehlen im Satz. ValueError bei
    einem unbekannten Kopf."""
    zeilen = text.split("|")
    kopf = zeilen[0].split(",")
    if len(kopf) < 2 or kopf[0] != RH1 or kopf[1] not in ("m=z", "m=s", "l"):
        raise ValueError("kein RH1-Abschnitt")
    felder = []
    for f in kopf[2:]:
        name, _, typ = f.partition("=")
        if typ.startswith("[") and typ.endswith("]"):
            typ = [tuple(u.split("=", 1)) for u in typ[1:-1].split(":") if u]
        felder.append((name, typ))
    karte = kopf[1] != "l"
    aus = {} if karte else []
    for zeile in zeilen[1:]:
        zellen = zeile.split(",")
        satz = {}
        if karte:
            k = _wert(zellen.pop(0), kopf[1][2])
        for (name, typ), zelle in zip(felder, zellen):
            if isinstance(typ, list):
                if zelle == "":
                    continue
                liste = []
                if zelle != "~":
                    for u in zelle.split(";"):
                        x = {}
                        for (un, ut), uz in zip(typ, u.split(":")):
                            w = _wert(uz, ut)
                            if w is not None:
                                x[un] = w
                        liste.append(x)
                satz[name] = liste
            else:
                w = _wert(zelle, typ)
                if w is not None:
                    satz[name] = w
        if karte:
            if k is not None:
                aus[k] = satz
        else:
            aus.append(satz)
    return aus


def packe(d):
    """Schema 3: die Abschnitte aus PACKBAR, die sich packen lassen, als RH1-Text. (neues dict, [gepackte Namen]). Laesst sich
    keiner packen, bleibt d, wie es ist (Schema 2)."""
    aus, namen = dict(d), []
    for name in PACKBAR:
        text = packe_abschnitt(d.get(name))
        if text is not None:
            aus[name] = text
            namen.append(name)
    if namen:
        aus.update(schema=SCHEMA_GEPACKT, addon_ab=ADDON_AB_GEPACKT, gepackt=namen)
    return aus, namen


def entpacken_testfaelle():
    """Gemeinsame Faelle fuer den Python- und den Lua-Entpacker: [(name, wert)]. Der Text entsteht mit packe_abschnitt."""
    return [
        ("Tooltip mit Zahlschluesseln", {2589: dict(n=1200, ab=900, u="verkaufen", z=1150, w="je Stück, 20 einstellen für 24 Std."),
                                         2592: dict(n=3400, zeit=[dict(von=16, pz=12), dict(von=20, pz=-8)]), 14047: dict(u="lagern", w="")}),
        ("Sonderzeichen im Text", {7: dict(w="a|b,c;d:e~f%g", x=1)}),
        ("Liste mit Unterliste und Luecken", [dict(id="A|1", a="kaufen", item=12, orte=[dict(n="Rob", t=3, b=0), dict(n="Liefer", t=0, b=5)]),
                                              dict(id="A|2", a="einstellen", orte=[]), dict(item=5, fg=0.25, bezahlbar=True)]),
        ("Textschluessel", {"farmen": dict(jeStunde=12345, runden=3), "mining": dict(jeStunde=-4, runden=1)}),
        ("Kommazahlen und negativ", {1: dict(a=0.5, b=-12, c=1e-05, d=2.0)}),
        ("leerer Satz in der Liste", [dict(), dict(a=1)]),
        ("Umlaute bleiben roh", {9: dict(w="Grüner Stahl – fünf")}),
    ]


def entpacken_testfaelle_lua():
    """Inhalt von tests\\daten\\entpacken_faelle.lua: je Fall name, text (RH1) und soll (die Tabelle, die Lua daraus machen muss).
    Laeuft mit tests\\daten\\pruefe_entpacken.lua, sobald ein Lua 5.1 da ist."""
    faelle = []
    for name, wert in entpacken_testfaelle():
        text = packe_abschnitt(wert)
        if text is None:
            raise ValueError("Testfall laesst sich nicht packen: %s" % name)
        faelle.append(dict(name=name, text=text, soll=entpacke(text)))
    return ("-- Erzeugt aus handel\\addon_export.py (entpacken_testfaelle). Nicht von Hand aendern.\n"
            "-- Gemeinsame Faelle des Entpackers (Format RH1) fuer Python und Lua: tests\\daten\\pruefe_entpacken.lua\n"
            "ENTPACKEN_FAELLE = " + _lua(faelle) + "\n")


def halte_zettel(con, zettel, jetzt):
    """Haelt die Posten des heutigen Einkaufszettels fest (vorratskauf.halte, mehrfach am Tag ohne Folgen). Ein Fehler dort
    aendert nichts an Daten.lua."""
    if zettel is None:
        return
    try:
        from .auswertung import vorratskauf
        vorratskauf.halte(con, zettel, jetzt)
    except Exception:
        pass


def exportziele(konfig):
    """Wohin Daten.lua geht (VT1): [(art, ordner)], das erste Ziel ist das massgebliche.
      Datenordner installiert (RobsHandelDaten.toc da)  -> [("datenordner", ...)], dazu ("addon", ...), solange im Addon-Ordner noch
                                                           eine alte Daten.lua liegt: Ein laufender Client mit der alten TOC laedt bei
                                                           /reload diese. Beide bekommen denselben Inhalt; nie zwei verschiedene Staende.
      nur das Addon installiert (Fassung bis 0.25.x)    -> [("addon", ...)] wie bisher.
      nichts installiert                                -> [] (es wird nichts geschrieben).
    Faellt der Datenordner weg, waehrend das Addon schon die neue TOC hat (ohne Daten.lua), liest niemand eine Daten.lua im
    Addon-Ordner: Dann wird nichts geschrieben (das Addon zeigt "fehlt"), ausser dort liegt noch eine alte fuer einen laufenden Client."""
    addon, daten = konfig.addon_ordner, konfig.addon_daten_ordner
    alt_da = (addon / DATEN).is_file()
    if (daten / DATEN_TOC).is_file() and hasattr(schranke, "schreibe_datenordner"):
        return [("datenordner", daten)] + ([("addon", addon)] if alt_da else [])
    if alt_da or _toc_liest_daten(addon / "RobsHandel.toc"):
        return [("addon", addon)]
    return []


def _toc_liest_daten(toc):
    """True, wenn die installierte TOC des Addons Daten.lua noch selbst laedt (Fassung bis 0.25.x)."""
    try:
        return any(z.strip() == DATEN for z in toc.read_text(encoding="utf8", errors="replace").splitlines())
    except OSError:
        return False


_GEMELDET = ()                    # die zuletzt gemeldeten Warnungen: dieselben nicht bei jedem Export neu ins Protokoll


def _paket_mit_meldung(con, inhalt, jetzt):
    """paket() fuer schreibe(): merkt den Bericht in LETZTER_BERICHT und meldet neue Warnungen einmal (Quelle "addon").
    Scheitert das Messen selbst, gilt als_lua wie bisher. None: zu gross, nicht schreiben."""
    global LETZTER_BERICHT, _GEMELDET
    try:
        roh, bericht = paket(inhalt)
    except Exception:
        return als_lua(inhalt).encode("utf8")
    LETZTER_BERICHT = bericht
    warnungen = tuple(bericht["warnungen"])
    if warnungen and warnungen != _GEMELDET:
        try:
            with con:
                dbm.melde(con, "addon", "warnung", " ".join(warnungen), jetzt)
        except Exception:
            pass
    _GEMELDET = warnungen
    return roh


def schreibe(con, konfig, jetzt):
    """Schreibt Daten.lua, wenn das Addon installiert ist (exportziele). Gibt den Pfad des massgeblichen Ziels zurueck, sonst None.
    Den Einkaufszettel haelt es danach fest, auch ohne Addon: Er gilt fuer den Tag, nicht fuer das Spiel.
    Groesse (GS3): paket() misst und kuerzt bei Ueberlauf; ist die Datei auch gekuerzt zu gross, bleibt die letzte gute stehen (None)."""
    ziele = exportziele(konfig)
    pfad = None
    fehler = inhalt = None
    # Zettel und Liste in einem Rechenlauf (der Zettel rechnet vieles, was die Liste wieder braucht) und in der Sprache des Spiels
    # (handel\sprache.py). Meldungen ins Protokoll bleiben deutsch; halte_zettel speichert nur Zahlen und Kennworte.
    with sprache.mit_sprache(sprache.spiel(konfig)), rechenlauf.einmal():
        zettel = einkaufszettel(con, konfig, jetzt)
        if ziele:
            try:
                inhalt = baue(con, konfig, jetzt, zettel)
            except ListenFehler as ex:
                fehler = ex
    if ziele:
        if fehler is not None:
            # Listen und Quittung bleiben eine Einheit: lieber die letzte gute Daten.lua als leere Listen mit neuer Quittung.
            with con:
                dbm.melde(con, "addon", "warnung", "%s. Daten.lua bleibt beim letzten guten Stand." % fehler, jetzt)
        roh = None
        if inhalt is not None:
            roh = _paket_mit_meldung(con, inhalt, jetzt)
        if roh is not None:
            for art, ordner in ziele:
                if pfad is None:
                    pfad = schranke.schreibe_datenordner(ordner, DATEN, roh) if art == "datenordner" else schranke.schreibe_addon_daten(ordner, roh)
                    continue
                try:                  # die Uebergangskopie im Addon-Ordner: derselbe Inhalt wie im Datenordner
                    schranke.schreibe_addon_daten(ordner, roh)
                except Exception as ex:
                    try:
                        with con:
                            dbm.melde(con, "addon", "warnung", "Daten.lua im Addon-Ordner von GROB (Ordner RobsHandel) nicht mitgeschrieben (%s: %s). Bitte das Addon neu installieren, wenn WoW zu ist."
                                      % (type(ex).__name__, ex), jetzt)
                    except Exception:
                        pass
    halte_zettel(con, zettel, jetzt)
    return pfad
