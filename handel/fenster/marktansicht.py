"""Bereich "Markt" (UX3; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 3.1 und 3.2): die Arbeitsansicht /markt mit den Reitern
Suche und Ganzes AH, und die gemeinsame Item-Seite /item, auf die jeder Bereich verlinkt (bausteine.item).

  /markt?r=suche   Suchfeld (GET, ohne Skript) und eine Tabelle: Item · Preis · gegen 14 Tage · Angebot · verkauft je Tag ·
                   eigener Bestand · betrifft dich. Ohne Suchwort die Items, die dich betreffen (Lager, Eigenbedarf, geplanter Kauf).
  /markt?r=ah      dieselbe Tabelle ueber das ganze AH (letzter oeffentlicher Marktstand), mit Seiten zu SEITE_ZEILEN Zeilen.
                   Filter und Sortierung stehen in der Adresse (q, k, u, b, o, p); das Skript des Rahmens sortiert nur, was da ist.
  /item?s=...      die Detailansicht "warum genau": Kennzahlen, Preisverlauf mit Zeitraum (z), Orderbuch, Bestand je Charakter und
                   Ort, Einstand und eigene Verkaeufe, Rezepte, Versorgungsbedarf, offene Empfehlungen mit vollem Grund, Preislage,
                   Eingaben (Festlegung, Pruefung, Claude fragen) und ganz unten Quellen und Methode.

Hier wird nur gelesen. Gerechnet wird in den Modulen unter auswertung; einzige eigene Rechnung ist die Mitte der letzten
vergleich_tage Tage fuer viele Items auf einmal (mitten), nach derselben Regel wie vorratskauf.preislage.
Jeder Block steht fuer sich (_teil): Scheitert er, fehlt er, und der Fehler steht im Protokoll.
"""

import bisect
import datetime
import re
import sqlite3
import statistics
import threading
import time
from urllib.parse import urlencode

from .. import abfragen, protokoll
from ..auswertung import lager, marktdaten
from . import bausteine as b
from . import marktseiten, seiten
from .seiten import e, geld, rahmen, uhr, vor, zahl

NAV = "markt"
REITER = (("suche", "Suche"), ("ah", "Ganzes AH"))
SEITE_ZEILEN = 100                   # Zeilen je Seite im Reiter Ganzes AH und bei vielen Treffern
SUCHE_HOECHSTENS = 400               # Treffer der Namenssuche, wie bisher
SORTEN = (("umsatz", "Umsatz"), ("gegen", "gegen 14 Tage"), ("angebot", "Angebot"), ("preis", "Preis"), ("bestand", "Bestand"),
          ("abschlag", "unter Marktwert"), ("name", "Name"))
SORT_ALIAS = {"menge": "angebot"}    # alte Adresse /marktweit?o=menge
UMSATZ = (0, 1, 5, 20)               # Filter Mindestumsatz: verkauft je Tag mindestens
BETRIFFT = ("Kauf geplant", "Eigenbedarf", "im Lager")       # Rangfolge: das erste zutreffende Wort steht in der Zeile
QUALITAET = {"POOR": 0, "COMMON": 1, "UNCOMMON": 2, "RARE": 3, "EPIC": 4, "LEGENDARY": 5}
KATEGORIE = {0: "Consumable", 1: "Container", 2: "Weapon", 3: "Gem", 4: "Armor", 5: "Reagent", 6: "Projectile", 7: "Trade Goods",
             8: "Item Enhancement", 9: "Recipe", 11: "Quiver", 12: "Quest", 13: "Key", 15: "Miscellaneous", 16: "Glyph"}
ORT = {"tasche": "Taschen", "bank": "Bank", "post": "Post"}
ZEITRAUM = (("24h", "24 h", 86400), ("7t", "7 Tage", 7 * 86400), ("30t", "30 Tage", 30 * 86400), ("alles", "alles", None))
ZEICHEN = "■ fremde Marktbeobachtung · ◇ Modell · ● eigener Verkauf · ▼ eigener Kauf"
QUELLE = "Marktdaten: Forever AH (forever-ah.com), aus Blizzards Battle.net API."


# ---------------------------------------------------------------------------
# Kleinkram
# ---------------------------------------------------------------------------

def _teil(name, f, *args, ersatz=None, **kw):
    """Ein Teil der Seite. Scheitert er, steht der Fehler im Protokoll, und der Teil fehlt (die Seite bricht nie)."""
    try:
        return f(*args, **kw)
    except Exception:
        protokoll.fehler("Markt: Teil '%s' nicht gebaut" % name)
        return ersatz


def _nr(schluessel):
    """Item-Nummer aus 'i:123' oder 'i:123::4:5' (Varianten zaehlen zur Grundform); sonst None."""
    g = re.match(r"i:(\d+)", str(schluessel or ""))
    return int(g.group(1)) if g else None


def _komma(x, stellen=1):
    if x is None:
        return "–"
    if abs(x) >= 10 or float(x).is_integer():
        return zahl(int(round(x)))
    return ("%.*f" % (stellen, x)).replace(".", ",")


def _prozent_text(x):
    """+12 % / −8 % / ±0 % aus einem Anteil (0,12)."""
    p = int(round(x * 100))
    return "±0 %" if p == 0 else "%s%d %%" % ("+" if p > 0 else "−", abs(p))


def _lage_wort(abstand, konfig):
    """günstig, teuer oder normal nach den Schwellen der Versorgung (wie vorratskauf.preislage)."""
    v = konfig["versorgung"]
    if abstand <= -v["guenstig_unter"]:
        return "günstig"
    if abstand >= v["teuer_ueber"]:
        return "teuer"
    return "normal"


def _gegen_zelle(abstand, konfig):
    """Die Zelle 'gegen 14 Tage': farbig nach Preislage (grün günstig, rot teuer), Sortierwert der Anteil."""
    if abstand is None:
        return None
    wort = _lage_wort(abstand, konfig)
    klasse = {"günstig": "t-gruen", "teuer": "t-rot"}.get(wort)
    text = e(_prozent_text(abstand))
    return (b.Html("<span class='%s'>%s</span>" % (klasse, text) if klasse else text), round(abstand, 4))


def _kv(paare):
    """Eckdaten als Liste <dl> (fuer Aufklappzeilen). paare: [(name, wert_html)]; leere Werte fallen weg."""
    return b.Html("<dl>%s</dl>" % "".join("<dt>%s</dt><dd>%s</dd>" % (e(n), w if isinstance(w, b.Html) else e(w)) for n, w in paare if w not in (None, "")))


def _werte_tabelle(paare, titel=None, stand=None, kennung=None):
    """Eckdaten eines Items als kleine Tabelle Größe · Wert (je Größe eine Zeile, keine Sätze)."""
    zeilen = [b.zeile(n, w) for n, w in paare if w not in (None, "")]
    return b.tabelle([b.spalte("Größe", "text", sortierbar=False), b.spalte("Wert", "zahl", sortierbar=False)], zeilen, titel=titel, stand=stand,
                     kennung=kennung, leer_text="Keine Daten.")


def _block(titel, inhalt, kennung=None, info_text=None, rechts=None):
    """Ein Block der Item-Seite: Überschrift (mit Kurzinfo und Verweis rechts) und Inhalt."""
    if not inhalt:
        return ""
    return "<section class='block'%s><h2>%s%s%s</h2>%s</section>" % (
        (" id='%s'" % kennung) if kennung else "", e(titel), b.info(info_text) if info_text else "", rechts or "", inhalt)


def _db_datei(con):
    try:
        return con.execute("PRAGMA database_list").fetchone()[2] or str(id(con))
    except Exception:
        return str(id(con))


# ---------------------------------------------------------------------------
# Mitte der letzten Tage fuer viele Items (Regel wie vorratskauf.preislage)
# ---------------------------------------------------------------------------

_MITTEN = {}
_SPERRE = threading.Lock()


def mitten(con, konfig, m, jetzt, nummern):
    """item_id -> (mitte, tage): Median der Tagesmediane des billigsten Angebots je Stunde ueber die letzten vergleich_tage Tage
    ohne heute (oeff_preis, Aufloesung h), wie vorratskauf.preislage, aber fuer viele Items in wenigen Abfragen. Zwischengespeichert
    je Datenbank, Tag und Marktstand: Die Tage vor heute aendern sich nur, wenn Historie nachgeladen wird, und das kommt mit einem
    neuen Marktstand. Items ohne Verlauf: (None, 0)."""
    nummern = {n for n in nummern if isinstance(n, int)}
    if m is None or not nummern:
        return {}
    tage_n = int(konfig["versorgung"]["vergleich_tage"])
    heute = datetime.date.fromtimestamp(jetzt)
    s = marktdaten.letzter_stand(con, m)
    kenn = (_db_datei(con), m["id"], heute.isoformat(), tage_n, s["quellzeit"] if s is not None else None)
    with _SPERRE:
        speicher = _MITTEN.get(kenn)
        if speicher is None:
            _MITTEN.clear()
            speicher = _MITTEN[kenn] = {}
        fehlt = sorted(n for n in nummern if n not in speicher)
    if fehlt:
        grenzen = [int(time.mktime((heute - datetime.timedelta(days=tage_n - i)).timetuple())) for i in range(tage_n + 1)]
        werte = {}

        def nimm(zeilen):
            for nr, zeit, preis in zeilen:
                i = bisect.bisect_right(grenzen, zeit) - 1
                if 0 <= i < tage_n:
                    werte.setdefault(nr, {}).setdefault(i, []).append(preis)
        sql = "SELECT item_id, zeit, min_unit FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND min_unit IS NOT NULL AND zeit>=? AND zeit<?"
        if len(fehlt) > 1000:
            gesucht = set(fehlt)
            nimm(z for z in con.execute(sql, (m["id"], grenzen[0], grenzen[-1])) if z[0] in gesucht)
        else:
            for i in range(0, len(fehlt), 400):
                teil = fehlt[i:i + 400]
                nimm(con.execute(sql + " AND item_id IN (%s)" % ",".join("?" * len(teil)), [m["id"], grenzen[0], grenzen[-1]] + teil))
        neu = {}
        for nr in fehlt:
            tage = werte.get(nr)
            neu[nr] = (int(statistics.median(statistics.median(w) for w in tage.values())), len(tage)) if tage else (None, 0)
        with _SPERRE:
            speicher.update(neu)
    return {n: speicher.get(n, (None, 0)) for n in nummern}


# ---------------------------------------------------------------------------
# Daten der Arbeitsansicht
# ---------------------------------------------------------------------------

def _bestand_basis(con):
    """Handelbarer Bestand je Grundform 'i:N': dict(menge, orte). Varianten zaehlen zur Grundform."""
    aus = {}
    for s, x in lager.bestand_je_item(con).items():
        nr = _nr(s)
        if nr is None:
            continue
        d = aus.setdefault(nr, dict(menge=0, orte={}))
        d["menge"] += x["menge"]
        for k, n in x["orte"].items():
            d["orte"][k] = d["orte"].get(k, 0) + n
    return aus


def _betrifft(con, konfig, jetzt, bestand, markt):
    """item_id -> Wort aus BETRIFFT: Kauf geplant (offene Kaufzeile der Engine), Eigenbedarf (im Katalog der Versorgung),
    im Lager (handelbarer Bestand). Faellt eine Quelle aus, fehlt nur ihr Wort."""
    wort = {}

    def merke(nr, w):
        if isinstance(nr, int) and (nr not in wort or BETRIFFT.index(w) < BETRIFFT.index(wort[nr])):
            wort[nr] = w
    for nr in bestand:
        merke(nr, "im Lager")
    from ..auswertung import versorgung
    st = _teil("Versorgung", versorgung.stand, con, konfig, jetzt, markt)
    for x in (st or {}).get("items") or ():
        merke(x.get("item_id"), "Eigenbedarf")
    from ..auswertung import empfehlungen
    d = _teil("Empfehlungen", empfehlungen.liste, con, konfig, jetzt)
    for r in (d or {}).get("empfehlungen") or ():
        if r["aktion"] == "kaufen" or (r["aktion"] == "pruefen" and r.get("topf")):
            merke(r.get("item_id"), "Kauf geplant")
    return wort


def _grundlage(con, konfig, jetzt):
    """Was beide Reiter brauchen: TSM-Markt, oeffentlicher Markt und Stand, Uebersicht, Bestand, betrifft."""
    g = dict(con=con, markt=lager.Markt(con, konfig), m=None, stand=None, u={})
    g["m"] = _teil("Marktdaten", marktdaten.markt, con, konfig)
    if g["m"] is not None:
        g["stand"] = _teil("Marktstand", marktdaten.letzter_stand, con, g["m"])
        g["u"] = _teil("Übersicht", marktdaten.uebersicht, con, g["m"], ersatz={}) or {}
    g["tsm"] = abfragen.tsm_staende_da(con, konfig["markt"]["realm"])      # je ein TSM-Stand gesehen (sonst kein "nicht gegen TSM geprüft")
    g["bestand"] = _teil("Bestand", _bestand_basis, con, ersatz={}) or {}
    g["betrifft"] = _teil("betrifft", _betrifft, con, konfig, jetzt, g["bestand"], g["markt"], ersatz={}) or {}
    return g


def _datensatz(g, nr):
    """Eine Zeile beider Reiter als dict (noch ohne Mitte): oeffentliche Uebersicht u (oder None) und TSM-Zeile t."""
    u = g["u"].get(nr)
    s = "i:%d" % nr
    t = g["markt"].zeile(s)
    name = u["name"] if u and u.get("name") and not u["name"].startswith("Item ") else (t["name"] if t["name"] != s else (u or {}).get("name") or s)
    q = t["qualitaet"] if isinstance(t["qualitaet"], int) else QUALITAET.get((u or {}).get("qualitaet"))
    kat = (u or {}).get("klasse") or KATEGORIE.get(t["klasse"])
    preis = u["min"] if u else None
    bst = g["bestand"].get(nr)
    return dict(nr=nr, schluessel=s, name=name, qualitaet=q, textur=t["textur"], kategorie=kat, preis=preis, angebot=u["menge"] if u else None,
                vpt=u["vpt"] if u else None, bestand=bst["menge"] if bst else 0, orte=bst["orte"] if bst else {}, betrifft=g["betrifft"].get(nr),
                umsatz=((u["vpt"] or 0) * (u["median"] or 0)) if u else 0, u=u, t=t, mitte=None, tage=0, gegen=None)


def _mit_mitte(g, konfig, jetzt, saetze):
    """Traegt Mitte, Tage und 'gegen' ein (gegen erst ab vorratskauf.MIN_TAGE Tagen, wie die Preislage)."""
    from ..auswertung import vorratskauf
    mi = _teil("Mitte", mitten, g["con"], konfig, g["m"], jetzt, [d["nr"] for d in saetze], ersatz={}) or {}
    for d in saetze:
        d["mitte"], d["tage"] = mi.get(d["nr"], (None, 0))
        if d["preis"] and d["mitte"] and d["tage"] >= vorratskauf.MIN_TAGE:
            d["gegen"] = d["preis"] / d["mitte"] - 1


def _abschlag(d):
    u = d["u"]
    return (u["p10"] / u["mv"]) if u and u["p10"] and u["mv"] and (u["vpt"] or 0) >= marktdaten.MIN_VERKAEUFE else 9


def _sortiere(saetze, sorte):
    """Sortierung ueber die Adresse; fehlende Werte stehen immer hinten."""
    hinten = 1e18
    schluessel = {
        "umsatz": lambda d: (-d["umsatz"], -(d["vpt"] or 0), d["name"].lower()),
        "gegen": lambda d: (d["gegen"] if d["gegen"] is not None else hinten, d["name"].lower()),
        "angebot": lambda d: (-(d["angebot"] or 0), d["name"].lower()),
        "preis": lambda d: (-(d["preis"] or 0), d["name"].lower()),
        "bestand": lambda d: (-(d["bestand"] or 0), d["name"].lower()),
        "abschlag": lambda d: (_abschlag(d), d["name"].lower()),
        "name": lambda d: (d["name"].lower(),),
    }[sorte]
    saetze.sort(key=schluessel)


def _vpt_zelle(vpt):
    return None if vpt is None else (_komma(vpt), vpt)


def _quelle_name(t, groesse, mit_tsm, ohne_tsm, tsm_da=True):
    """Name einer Groesse in den Aufklappzeilen: mit TSM der bisherige Text (mit_tsm), sonst ohne_tsm mit der Quelle in Klammern,
    z. B. 'Mindestpreis (Marktanbieter)' oder 'verkauft je Tag (Marktanbieter, geschätzt)'."""
    if abfragen.ist_tsm(t, groesse, tsm_da):
        return mit_tsm
    text = abfragen.herkunft_text(t, groesse, tsm_da)
    return "%s (%s)" % (ohne_tsm, text) if text else ohne_tsm


def _detail_zeile(d, konfig, markt=None):
    """Die Aufklappzeile einer Marktzeile: alle Zahlen, die die alten Seiten /markt und /marktweit je Zeile zeigten."""
    u, t = d["u"], d["t"]
    paare = []
    if u:
        gegen_mv = None
        if u["p10"] and u["mv"]:
            gegen_mv = _prozent_text((u["p10"] - u["mv"]) / u["mv"])
        haendler = geld(u["H"]) if u["H"] else None
        if haendler and u["min"] and u["min"] < u["H"]:
            haendler = b.Html("<span class='t-gruen'>%s</span> %s" % (e(haendler), b.info("Das billigste Angebot liegt unter dem Händlerpreis.")))
        paare += [("■ Mindestpreis", geld(u["min"], "genau")), ("■ 10. Perzentil", geld(u["p10"])), ("■ Median", geld(u["median"])),
                  ("◇ Marktwert", geld(u["mv"])), ("10. Perzentil gegen Marktwert", gegen_mv), ("■ Stück", zahl(u["menge"])),
                  ("■ Auktionen", zahl(u["auktionen"])), ("◇ verkauft je Tag", _komma(u["vpt"]) if u["vpt"] is not None else None),
                  ("◇ Trend", ("%+.0f %%" % u["trend"]) if u["trend"] is not None else None), ("Händler zahlt", haendler),
                  ("Kategorie", " · ".join(x for x in (u.get("klasse"), u.get("unterklasse")) if x) or d["kategorie"])]
    elif d["kategorie"]:
        paare.append(("Kategorie", d["kategorie"]))
    if d["mitte"]:
        paare.append(("Mitte der letzten Tage", "%s aus %s Tag%s" % (geld(d["mitte"]), zahl(d["tage"]), "" if d["tage"] == 1 else "en")))
    if t.get("N") or t.get("min") or t.get("rmv"):
        gegen_n = _prozent_text((t["akt"] - t["N"]) / t["N"]) if t.get("akt") and t.get("N") else None
        tsm_da = abfragen.markt_tsm_da(markt) if markt is not None else True
        paare += [(_quelle_name(t, "min", "Preisdatei: Mindestpreis", "Mindestpreis", tsm_da), geld(t["min"]) if t["min"] else None),
                  (_quelle_name(t, "akt", "Preisdatei: aktueller Wert", "aktueller Wert", tsm_da), geld(t["akt"]) if t["akt"] else None),
                  (_quelle_name(t, "N", "Normalpreis", "Normalpreis", tsm_da), geld(t["N"]) if t["N"] else None), ("aktueller Wert gegen normal", gegen_n),
                  ("Regionaler Marktwert", geld(t["rmv"]) if t["rmv"] else None),
                  (_quelle_name(t, "n", "Preisdatei: Auktionen", "Auktionen", tsm_da), zahl(t["n"]) if t["im_stand"] else "keine"),
                  (_quelle_name(t, "vq", "Regionale Verkaufsquote", "Verkaufsquote", tsm_da), ("%.0f %%" % (t["vq"] * 100)) if t["vq"] is not None else None),
                  (_quelle_name(t, "vpt", "Regional verkauft je Tag", "verkauft je Tag", tsm_da), _komma(t["vpt"]) if t["vpt"] is not None else None)]
        if not u and t.get("H"):
            paare.append(("Händler zahlt", geld(t["H"])))
    if d["orte"]:
        paare.append(("Im Lager", " · ".join("%s: %s %s" % (c.split("-")[0], ORT.get(o, o), zahl(n)) for (c, o), n in sorted(d["orte"].items()))))
    return _kv(paare)


def _marktzeile(konfig, markt, d):
    return b.zeile(b.item(konfig, d["schluessel"], d["name"], d["qualitaet"], d["textur"]), d["preis"], _gegen_zelle(d["gegen"], konfig),
                   d["angebot"], _vpt_zelle(d["vpt"]), d["bestand"] or None, d["betrifft"], detail=_detail_zeile(d, konfig, markt))


SPALTEN_INFO = dict(
    preis="Billigstes Angebot je Stück im letzten öffentlichen Marktstand.",
    gegen="Preis gegen die Mitte der letzten 14 Tage (Median der Tagesmediane, ohne heute), wie die Preislage der Versorgung. Grün: günstig "
          "(mindestens 5 % darunter), rot: teuer (mindestens 10 % darüber). –: weniger als 3 Tage Verlauf.",
    angebot="Gelistete Stück im letzten Marktstand (nicht Auktionen).",
    vpt="Geschätzt vom Anbieter aus verschwundenen Auktionen mit mindestens zwei Stunden Restzeit: gekauft oder abgebrochen.",
    bestand="Handelbar, alle Charaktere, ohne laufende Auktionen (Bestandsaufnahme: eigene Erfassung oder Syndicator).",
    betrifft="Kauf geplant: offene Kaufzeile der Empfehlungen. Eigenbedarf: im Katalog der Versorgung. im Lager: liegt bei dir.",
)


def _tsm_gesehen(g):
    return g.get("tsm", True)


def _markt_tabelle(konfig, g, saetze, titel, jetzt, kennung):
    s = g.get("stand")
    zusatz = []
    if s is not None and jetzt - s["quellzeit"] > marktdaten.ALT_AB:
        zusatz.append(b.beleg("veraltet", "Der Marktstand ist älter als 2,5 Stunden: zu alt für eine Entscheidung."))
    if g.get("m") is not None and not g["m"].get("geprueft") and _tsm_gesehen(g):     # ohne TSM gibt es nichts zu pruefen: kein Hinweis
        zusatz.append(b.beleg("nicht geprüft", "Markt nicht gegen TSM geprüft: keine Hinweise aus diesen Daten."))
    return b.tabelle(
        [b.spalte("Item", "item"), b.spalte("Preis", "geld", SPALTEN_INFO["preis"]), b.spalte("gegen 14 Tage", "zahl", SPALTEN_INFO["gegen"]),
         b.spalte("Angebot", "zahl", SPALTEN_INFO["angebot"]), b.spalte("verkauft je Tag", "zahl", SPALTEN_INFO["vpt"]),
         b.spalte("eigener Bestand", "zahl", SPALTEN_INFO["bestand"]), b.spalte("betrifft dich", "zustand", SPALTEN_INFO["betrifft"])],
        [_marktzeile(konfig, g["markt"], d) for d in saetze], titel=titel,
        stand=b.datenstand("Marktstand", s["quellzeit"], jetzt) if s is not None else None,
        leer_text="Nichts gefunden. Gesucht wird im englischen Itemnamen, wie ihn der Client zeigt.", sortierbar=True, filterbar=True, kennung=kennung,
        kopf_zusatz=b.Html(" ".join(zusatz)) if zusatz else None)


# ---------------------------------------------------------------------------
# Adressen, Filter, Seiten
# ---------------------------------------------------------------------------

def _wahl(q):
    """Die Werte der Adresse, geprueft: r, q (Suche), k (Kategorie), u (Mindestumsatz), b (nur was mich betrifft), o (Sortierung), p (Seite)."""
    q = q or {}
    o = SORT_ALIAS.get(q.get("o") or "", q.get("o") or "")
    try:
        u = int(q.get("u") or 0)
    except ValueError:
        u = 0
    try:
        p = max(1, min(10000, int(q.get("p") or 1)))
    except ValueError:
        p = 1
    return dict(q=" ".join(str(q.get("q") or "").split())[:60], k=str(q.get("k") or "")[:40], u=u if u in UMSATZ else 0,
                b="1" if q.get("b") in ("1", "ja", "on") else "", o=o if o in dict(SORTEN) else "umsatz", p=p)


def _adresse(reiter, w, **neu):
    """Adresse /markt mit den Werten w, geaendert um neu; Standardwerte fallen weg. Die Seite springt auf 1, wenn sich ein Filter aendert."""
    x = dict(w, **neu)
    if "p" not in neu:
        x["p"] = 1
    teile = [("r", reiter)] if reiter != REITER[0][0] else []
    for k, std in (("q", ""), ("k", ""), ("u", 0), ("b", ""), ("o", "umsatz"), ("p", 1)):
        if x.get(k) not in (std, None, ""):
            teile.append((k, x[k]))
    return "/markt" + ("?" + urlencode(teile) if teile else "")


def _filter(reiter, w, kategorien):
    gruppen = [("Sortieren", [(n, _adresse(reiter, w, o=k), w["o"] == k) for k, n in SORTEN]),
               ("Umsatz je Tag", [("alle" if x == 0 else "ab %d" % x, _adresse(reiter, w, u=x), w["u"] == x) for x in UMSATZ]),
               ("Betrifft", [("alle", _adresse(reiter, w, b=""), not w["b"]), ("nur mich", _adresse(reiter, w, b="1"), bool(w["b"]))])]
    if kategorien:
        gruppen.append(("Kategorie", [("alle", _adresse(reiter, w, k=""), not w["k"])] + [(k, _adresse(reiter, w, k=k), w["k"] == k) for k in kategorien]))
    return b.filterleiste(gruppen)


def _suchfeld(reiter, w):
    """GET-Formular ohne Skript: Suchwort; die uebrigen Filter gehen als versteckte Felder mit."""
    verdeckt = "".join("<input type='hidden' name='%s' value='%s'>" % (k, e(v)) for k, v in (("r", reiter if reiter != "suche" else ""), ("k", w["k"]),
                                                                                         ("u", w["u"] or ""), ("b", w["b"]), ("o", w["o"] if w["o"] != "umsatz" else "")) if v)
    return ("<form method='get' action='/markt' class='suche'><p><input type='search' name='q' value='%s' placeholder='Itemname, zum Beispiel Thorium' "
            "aria-label='Itemname'>%s <button>%s</button></p></form>" % (e(w["q"]), verdeckt, "Suchen" if reiter == "suche" else "Filtern"))


def _filtere(saetze, w):
    aus = []
    for d in saetze:
        if w["k"] and d["kategorie"] != w["k"]:
            continue
        if w["u"] and (d["vpt"] or 0) < w["u"]:
            continue
        if w["b"] and not d["betrifft"]:
            continue
        aus.append(d)
    return aus


def _seiten_leiste(reiter, w, gesamt):
    """Zeilen 1–100 von 7.035 · ← vorige · nächste →"""
    if gesamt <= SEITE_ZEILEN:
        return "<span>%s Zeilen</span>" % zahl(gesamt) if gesamt else ""
    seiten_n = (gesamt + SEITE_ZEILEN - 1) // SEITE_ZEILEN
    p = min(w["p"], seiten_n)
    von, bis = (p - 1) * SEITE_ZEILEN + 1, min(gesamt, p * SEITE_ZEILEN)
    links = []
    if p > 1:
        links.append("<a href='%s'>← vorige</a>" % e(_adresse(reiter, w, p=p - 1)))
    links.append("Seite %s von %s" % (zahl(p), zahl(seiten_n)))
    if p < seiten_n:
        links.append("<a href='%s'>nächste →</a>" % e(_adresse(reiter, w, p=p + 1)))
    return "<span>Zeilen %s–%s von %s</span><span>%s</span>" % (zahl(von), zahl(bis), zahl(gesamt), " · ".join(links))


def _ohne_tsm_text(markt):
    """Absatz 'Quellen und Methode', wenn die Werte nicht aus der TSM-Preisdatei kommen."""
    return ("<p>Ohne TSM-Preisdatei kommen Mindestpreis, aktueller Wert und Auktionen vom Marktanbieter (Stand %s) oder aus deiner letzten Prüfung "
            "am AH; der Normalpreis aus dem eigenen Preisverlauf (ab 7 Tagen) oder dem Wert des Marktanbieters. Verkäufe je Tag und Quote sind "
            "geschätzt. Einen regionalen Marktwert gibt es nur mit TSM. Alle Preise je Stück. „Gegen normal“ ist keine Kaufempfehlung.</p>"
            % uhr(markt.zeit.get("min")))


def _quellen_markt(g, jetzt):
    """Quellen und Methode der Arbeitsansicht (aufklappbar): alles, was die alten Seiten unter der Tabelle erklaerten."""
    markt = g["markt"]
    s = g.get("stand")
    m = g.get("m")
    teile = [
        "<p>%s</p>" % e(ZEICHEN),
        "<p>%s%s</p>" % (e(QUELLE), (" Marktstand %s (%s), %s; %s." % (uhr(s["quellzeit"]), vor(s["quellzeit"], jetzt), m["kennung"],
                                                                         "gegen TSM geprüft, derselbe Blizzard-Stand; zählt in Auswertungen einmal" if m.get("geprueft")
                                                                         else ("nicht gegen TSM geprüft: keine Hinweise aus diesen Daten" if _tsm_gesehen(g)
                                                                               else "keine TSM-Preisdatei, darum nicht gegen TSM geprüft"))) if s is not None and m else ""),
        "<p>■ Angebotspreise und gelistete Mengen eines Marktstands, je Stück. ◇ Marktwert: 14-Tage-Mittel der täglichen 10. Perzentile laut Anbieter; "
        "„verkauft je Tag“ ist dort geschätzt aus verschwundenen Auktionen mit mindestens zwei Stunden Restzeit, also gekauft oder abgebrochen. "
        "Waffen und Rüstung mit Zufallsverzauberung teilen sich eine Zeile. Grüner Händlerpreis: das billigste Angebot liegt darunter.</p>",
        "<p>„gegen 14 Tage“: Preis gegen den Median der Tagesmediane des billigsten Angebots der letzten 14 Tage ohne heute; gezeigt ab 3 Tagen Verlauf. "
        "„Unter Marktwert“ heißt: 10. Perzentil höchstens 80 % des Marktwerts. Beides ist keine Kaufempfehlung.</p>",
        ("<p>Preisdatei (TSM): Mindestpreis, aktueller Wert und Auktionen unser AH, Stand %s. Normalpreis: der kleinere aus Marktwert über 14 Tage und Wert "
         "über 60 Tage. Regional, Quote und Verkäufe je Tag: Mittel je Auktionshaus der Region, Stand %s. Alle Preise je Stück. „Gegen normal“ ist keine "
         "Kaufempfehlung.</p>" % (uhr(markt.zeit.get("min")), uhr(markt.zeit.get("vq_t")))) if abfragen.markt_tsm_da(markt) else _ohne_tsm_text(markt),
        "<p>Eigener Bestand: handelbar, alle Charaktere laut Bestandsaufnahme (eigene Erfassung oder Syndicator), ohne laufende Auktionen. Ein Klick auf ein Item zeigt den Preisverlauf mit "
        "Normalbereich, deinen Käufen und Verkäufen.</p>",
    ]
    return b.detail("Quellen und Methode", b.Html("".join(teile)))


def _reiter_leiste(aktiv, w):
    return b.reiter([(k, t, _adresse(k, dict(w, p=1)) if k == aktiv else ("/markt" if k == "suche" else "/markt?r=%s" % k)) for k, t in REITER], aktiv)


def _kein_markt(g, konfig):
    from .. import netz
    return b.leer("Noch keine öffentlichen Marktdaten. Schalter 2 ist %s. Abruf: %s" % ("an" if netz.an(konfig) else "aus", _abruf()))


def _reiter_suche(con, konfig, jetzt, g, w):
    """Suche: Treffer der Namenssuche, ohne Suchwort die Items, die dich betreffen."""
    if w["q"]:
        muster = "%" + w["q"].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        nummern = []
        for z in con.execute("SELECT s.schluessel FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.name LIKE ? ESCAPE '\\' LIMIT ?",
                             (muster, SUCHE_HOECHSTENS)):
            nr = _nr(z[0])
            if nr is not None and nr not in nummern:
                nummern.append(nr)
        if g["u"]:                                          # auch Items, die nur der Anbieter kennt
            for nr, d in g["u"].items():
                if nr not in nummern and w["q"].lower() in d["name"].lower() and len(nummern) < SUCHE_HOECHSTENS:
                    nummern.append(nr)
        saetze = [_datensatz(g, nr) for nr in nummern]
        saetze = [d for d in saetze if d["u"] or d["t"].get("N") or d["t"].get("min") or d["t"].get("rmv")]
        titel = "Treffer für „%s“" % w["q"]
    else:
        saetze = [_datensatz(g, nr) for nr in sorted(g["betrifft"])]
        titel = "Was dich betrifft"
    _mit_mitte(g, konfig, jetzt, saetze)
    kategorien = sorted({d["kategorie"] for d in saetze if d["kategorie"]})
    gezeigt = _filtere(saetze, w)
    _sortiere(gezeigt, w["o"])
    mit_preis = [d for d in saetze if d["t"].get("akt") and d["t"].get("N")]
    unter_n = sum(1 for d in mit_preis if d["t"]["akt"] <= 0.85 * d["t"]["N"])
    ueber_n = sum(1 for d in mit_preis if d["t"]["akt"] >= 1.15 * d["t"]["N"])
    guenstig = sum(1 for d in saetze if d["gegen"] is not None and _lage_wort(d["gegen"], konfig) == "günstig")
    teuer = sum(1 for d in saetze if d["gegen"] is not None and _lage_wort(d["gegen"], konfig) == "teuer")
    wort_n = "Preisdatei" if abfragen.markt_tsm_da(g["markt"]) else "Aktueller Wert gegen Normalpreis (ohne TSM, geschätzt)"
    t = [seiten.kacheln([
        ("Treffer" if w["q"] else "Betreffen dich",zahl(len(saetze)), "mit Preis" if w["q"] else "Lager, Eigenbedarf, Kauf geplant"),
        ("Angeboten", zahl(sum(1 for d in saetze if d["angebot"])), "im letzten Marktstand"),
        ("Günstig gegen 14 Tage", zahl(guenstig) + b.info("%s: %d mindestens 15 %% unter dem Normalpreis. Keine Kaufempfehlung." % (wort_n, unter_n)), "mindestens 5 % unter der Mitte",
         "gruen" if guenstig else ""),
        ("Teuer gegen 14 Tage", zahl(teuer) + b.info("%s: %d mindestens 15 %% über dem Normalpreis." % (wort_n, ueber_n)), "mindestens 10 % über der Mitte"),
        ("In deinem Lager", zahl(sum(1 for d in saetze if d["bestand"])), "von den gezeigten Items")])]
    t.append(_suchfeld("suche", w))
    t.append(_filter("suche", w, kategorien))
    p = min(w["p"], max(1, (len(gezeigt) + SEITE_ZEILEN - 1) // SEITE_ZEILEN))
    t.append(_markt_tabelle(konfig, g, gezeigt[(p - 1) * SEITE_ZEILEN:p * SEITE_ZEILEN], titel, jetzt, "markt"))
    t.append("<p class='unter-tabelle'>%s</p>" % _seiten_leiste("suche", w, len(gezeigt)))
    return "".join(t)


def _reiter_ah(con, konfig, jetzt, g, w):
    """Ganzes AH: der letzte oeffentliche Marktstand, gefiltert und sortiert ueber die Adresse, in Seiten."""
    if not g["u"]:
        return _kein_markt(g, konfig)
    u = g["u"]
    alle = [_datensatz(g, nr) for nr in u]
    if w["q"]:
        alle = [d for d in alle if w["q"].lower() in d["name"].lower()]
    kategorien = sorted({x["klasse"] for x in u.values() if x["klasse"]})
    gezeigt = _filtere(alle, w)
    if w["o"] == "gegen":
        _mit_mitte(g, konfig, jetzt, gezeigt)           # fuer diese Sortierung braucht es die Mitte aller Zeilen (zwischengespeichert)
    _sortiere(gezeigt, w["o"])
    seiten_n = max(1, (len(gezeigt) + SEITE_ZEILEN - 1) // SEITE_ZEILEN)
    p = min(w["p"], seiten_n)
    seite = gezeigt[(p - 1) * SEITE_ZEILEN:p * SEITE_ZEILEN]
    if w["o"] != "gegen":
        _mit_mitte(g, konfig, jetzt, seite)
    geprueft = bool(g["m"] and g["m"].get("geprueft"))
    t = [seiten.kacheln([
        ("Items angeboten", zahl(len(u)), "im letzten Marktstand"),
        ("Gelistete Stück", zahl(sum(d["menge"] or 0 for d in u.values())), "in %s Auktionen" % zahl(sum(d["auktionen"] or 0 for d in u.values()))),
        ("Angebotswert", geld(sum((d["median"] or 0) * (d["menge"] or 0) for d in u.values())), "Stück mal Median, ■"),
        ("Unter Marktwert", zahl(sum(1 for d in u.values() if d["p10"] and d["mv"] and d["p10"] <= marktdaten.ABSCHLAG * d["mv"])),
         "10. Perzentil höchstens 80 %; keine Kaufempfehlung"),
        ("Gegen TSM geprüft", "ja" if geprueft else "nein", "derselbe Blizzard-Stand; zählt in Auswertungen einmal", "gruen" if geprueft else "rot")
        if geprueft or _tsm_gesehen(g) else ("Gegen TSM geprüft", "–", "keine TSM-Preisdatei: nichts zu prüfen, kein Fehler")])]
    t.append(_suchfeld("ah", w))
    t.append(_filter("ah", w, kategorien))
    t.append(_markt_tabelle(konfig, g, seite, "Ganzes Auktionshaus" + ((": „%s“" % w["q"]) if w["q"] else ""), jetzt, "marktweit"))
    t.append("<p class='unter-tabelle'>%s</p>" % _seiten_leiste("ah", w, len(gezeigt)))
    return "".join(t)


def seite_markt(con, konfig, jetzt, token=None, reiter="", q=None):
    """Die Arbeitsansicht Markt mit den Reitern Suche und Ganzes AH (Reiter ueber ?r=). Unbekannter Reiter: Suche."""
    reiter = reiter if reiter in dict(REITER) else REITER[0][0]
    w = _wahl(q)
    g = _grundlage(con, konfig, jetzt)
    t = ["<h1>Markt</h1>", _reiter_leiste(reiter, w)]
    inhalt = _teil("Reiter %s" % reiter, _reiter_suche if reiter == "suche" else _reiter_ah, con, konfig, jetzt, g, w, ersatz=None)
    t.append(inhalt if inhalt is not None else b.leer("Diese Ansicht konnte nicht gebaut werden; Einzelheiten stehen in daten\\protokoll.log."))
    t.append(_teil("Quellen", _quellen_markt, g, jetzt, ersatz="") or "")
    return rahmen("Markt", "".join(t), neu_laden=0, nav=NAV)


# ---------------------------------------------------------------------------
# Item-Seite: die Detailansicht "warum genau" fuer jeden Bereich
# ---------------------------------------------------------------------------

class _Item:
    """Was die Bloecke der Item-Seite teilen: Schluessel, Nummer, TSM-Zeile, oeffentlicher Markt, Bestand und Festlegung."""

    def __init__(self, con, konfig, jetzt, schluessel):
        self.con, self.konfig, self.jetzt, self.s = con, konfig, jetzt, schluessel
        self.nr = _nr(schluessel)
        self.markt = lager.Markt(con, konfig)
        self.t = self.markt.zeile(schluessel)
        self.m = _teil("Marktdaten", marktdaten.markt, con, konfig) if self.nr else None
        self.u = None
        if self.m is not None:
            u = _teil("Übersicht", marktdaten.uebersicht, con, self.m, ersatz={}) or {}
            self.u = u.get(self.nr)
        self.bestand = lager.bestand_je_item(con).get(schluessel)
        self.fest = lager.festlegungen(con).get(schluessel)
        self.raid = (_teil("Raidbedarf", lager.raid_bedarf, con, konfig, ersatz={}) or {}).get(schluessel, 0)
        menge = self.bestand["menge"] if self.bestand else 0
        self.frei = max(0, lager.freie_menge(menge, self.fest) - self.raid) if menge else 0
        self.reserviert = menge - self.frei
        self.liste = None             # empfehlungen.liste, einmal geholt

    @property
    def name(self):
        if self.u and self.u.get("name") and not self.u["name"].startswith("Item ") and self.t["name"] == self.s:
            return self.u["name"]
        return self.t["name"]

    @property
    def qualitaet(self):
        q = self.t["qualitaet"]
        return q if isinstance(q, int) else QUALITAET.get((self.u or {}).get("qualitaet"), 1)


def _zeitraum(z):
    return next((x for x in ZEITRAUM if x[0] == z), ZEITRAUM[-1])


def _item_adresse(s, **neu):
    teile = [("s", s)] + [(k, v) for k, v in neu.items() if v not in (None, "", "alles")]
    return "/item?" + urlencode(teile)


def _kopf(x, pl):
    """Kennzahlen oben: Preis jetzt, gegen 14 Tage, Bestand, frei, reserviert."""
    preis, zeit = (pl or {}).get("preis"), (pl or {}).get("zeit")
    if preis is None and x.t.get("min"):
        preis, zeit = x.t["min"], x.markt.zeit.get("min")
    abstand = (pl or {}).get("abstand")
    gegen = "–"
    hinweis = "weniger als 3 Tage Verlauf" if pl else "keine öffentlichen Marktdaten"
    farbe = ""
    if abstand is not None and pl.get("tage", 0) >= 3:
        gegen = e(_prozent_text(abstand))
        hinweis = "%s · Mitte %s, %d Tage" % (pl["zustand"], geld(pl["mitte"]), pl["tage"])
        farbe = {"günstig": "gruen", "teuer": "rot"}.get(pl["zustand"], "")
    menge = x.bestand["menge"] if x.bestand else 0
    grund = []
    if x.fest and x.fest[0] in ("behalten", "reserviert"):
        grund.append("Festlegung")
    if x.raid:
        grund.append("Raid und Mindestbestand")
    return seiten.kacheln([
        ("Preis jetzt", e(geld(preis, "genau")) if preis else "–", ("Stand " + uhr(zeit)) if zeit else "zurzeit nicht angeboten"),
        ("gegen 14 Tage", gegen, hinweis, farbe),
        ("Bestand", zahl(menge), "handelbar, alle Charaktere"),
        ("frei", zahl(x.frei), "zum Verkaufen und Verarbeiten"),
        ("reserviert", zahl(x.reserviert), " und ".join(grund) if grund and x.reserviert else "nichts zurückgelegt", "gelb" if x.reserviert else "")])


# ---- Preisverlauf ----

PT = (14, 30)          # Tage des grossen Preisgraphen (?pt=), der erste ist die Vorgabe


def _pt(q):
    try:
        w = int((q or {}).get("pt") or PT[0])
    except ValueError:
        w = PT[0]
    return w if w in PT else PT[0]


def _block_preisgraph(x, pt, marken, n=None, z=None):
    """Der grosse Preisgraph (S3): Normalpreis und Mindestpreis je Tag der letzten 14 oder 30 Tage (pt) aus den oeffentlichen
    Stundenwerten (preisverlauf.tageswerte), eigene Kaeufe und Verkaeufe als Punkte. None ohne oeffentliche Marktdaten."""
    if x.m is None or not x.nr:
        return None
    from ..auswertung import preisverlauf
    # tage=pt: bei 14 Tagen derselbe Zwischenspeicher wie die kleinen Graphen der Seite (preisverlauf haelt nur einen Zeitraum)
    v = preisverlauf.tageswerte(x.con, x.konfig, x.jetzt, [x.nr], tage=pt, m=x.m).get(x.nr)
    if v is None:
        return None
    wahl = b.filterleiste([("Tage", [("%d Tage" % k, _item_adresse(x.s, n=n, z=z, pt=k if k != PT[0] else None), k == pt) for k in PT])])
    return "<h3>Preis je Tag%s</h3>%s%s" % (b.info(
        "Blau: Normalpreis je Tag (Median der stündlichen billigsten Angebote, wie „gegen 14 Tage“). Grau: Mindestpreis je Tag (das "
        "billigste Angebot des Tages). ▼ von dir gekauft, ● von dir verkauft (netto je Stück), beides am AH; ein Verkaufspunkt einer Charge "
        "führt beim Klick dorthin. Maus über einem Tag zeigt seine Werte. Ein Tag ohne Stundenstand bleibt eine Lücke."),
        wahl, b.preisgraph(v, x.jetzt, pt, marken=marken))


def _block_verlauf(x, z, token, pt=PT[0], n=None):
    """Der grosse Preisgraph je Tag (_block_preisgraph, ersetzt den stuendlichen oeffentlichen Verlauf). Darunter zugeklappt der
    Verlauf der Preisdatei (seiten.diagramm mit eigenen Verkaeufen und Kaeufen als Punkten) im gewaehlten Zeitraum; ohne oeffentliche
    Marktdaten steht dieser offen an seiner Stelle."""
    from .seiten import diagramm, spark
    schluessel, name_z, spanne = _zeitraum(z)
    von = x.jetzt - spanne if spanne else 0
    realm = x.konfig["markt"]["realm"]
    reihe = abfragen.verlauf(x.con, realm, x.s, konfig=x.konfig)
    tsm_reihe = not reihe or reihe[0].get("quelle", "tsm") == "tsm"
    if not tsm_reihe and x.m is not None and x.nr:
        reihe = []                    # ohne Preisdatei: dieselben Punkte zeigt unten der öffentliche Marktverlauf
    zur_charge = {}
    try:
        from ..auswertung import chargen
        for c in chargen.liste(x.con, x.konfig, x.markt, x.jetzt):
            if c["produkt"] == x.s:
                for zeit in c["verkaufszeiten"]:
                    zur_charge.setdefault(zeit, "/chargen#c%d" % c["id"])
    except Exception:
        pass
    alle_marken = [(r["time"], r["price"], r["art"], zur_charge.get(r["time"]) if r["art"] == "verkauf" else None) for r in x.con.execute(
        "SELECT time, price, art FROM buchung WHERE source='Auction' AND fehlt_seit IS NULL AND (item=? OR item LIKE ?) ORDER BY time", (x.s, x.s + "::%"))]
    r_f = [r for r in reihe if r["zeit"] >= von]
    m_f = [mk for mk in alle_marken if mk[0] >= von]
    gross = _teil("Preisgraph", _block_preisgraph, x, pt, alle_marken, n, z)
    wahl = b.filterleiste([("Zeitraum", [(nz, _item_adresse(x.s, z=k, pt=pt if pt != PT[0] else None, n=n), k == schluessel) for k, nz, _ in ZEITRAUM])])
    t = []
    if r_f or m_f:
        ereignisse = []
        for zt in abfragen.termine(x.con):
            try:
                ereignisse.append((int(time.mktime(time.strptime(zt["beginn"], "%Y-%m-%d"))), zt["titel"] or zt["kennung"]))
            except (TypeError, ValueError):
                pass
        kopf, linien = (("Preisdatei (TSM)", "Blaue Linie: Mindestpreis je Stück, geschätzt aus der Preisdatei. Grau: aktueller Wert laut TSM. ") if tsm_reihe else
                        ("Preisverlauf (Marktanbieter)" if r_f else "Deine Käufe und Verkäufe", "Blaue Linie: billigstes Angebot je Stück laut Marktanbieter. "
                                                                                               "Grau: 10. Perzentil der Angebote. "))
        t.append("<h3>%s%s</h3>" % (kopf, b.info(
            linien + "Grünes Band: Normalbereich, 85 bis 115 % "
            "des Normalpreises (gestrichelt). ● von dir verkauft (netto je Stück), ▼ von dir gekauft, beides am AH; der Betrag erscheint beim Draufzeigen. "
            "Ein Verkaufspunkt, der zu einer Charge gehört, führt beim Klick dorthin. Die graue Fläche ist die Zeit vor dem ersten Stundenstand. "
            "Gelbe Linie: Termin aus dem Kalender.")))
        t.append(diagramm(r_f, x.t["N"], m_f, ereignisse))
        if r_f:
            t.append("<p class='unter-tabelle'><span>Zahl der Auktionen</span></p>%s" % spark(r_f, "n", 900, 70))
    pub = ""
    if x.m is not None and x.nr:
        from . import marktseiten
        reihe_o = marktdaten.reihe(x.con, x.m, x.nr, "h")
        r_o = [p for p in reihe_o if p["zeit"] >= von]
        if reihe_o and (gross or r_o):
            k = x.con.execute("SELECT market_value, sold_per_day, trend_pct FROM oeff_kennzahl WHERE markt_id=? AND item_id=? ORDER BY zeit DESC LIMIT 1",
                              (x.m["id"], x.nr)).fetchone()
            from ..sammler import oeffentlich
            luecken = sum(1 for a, c in zip(reihe_o, reihe_o[1:]) if c["zeit"] - a["zeit"] > oeffentlich.LUECKE)
            nach = sum(1 for p in reihe_o if p["herkunft"] == "historie")
            zeile = "<p class='unter-tabelle'><span>%s Stundenpunkte von %s bis %s · %s Lücken · %s nachgeladen%s%s</span></p>" % (
                zahl(len(reihe_o)), uhr(reihe_o[0]["zeit"]), uhr(reihe_o[-1]["zeit"]), zahl(luecken), zahl(nach),
                (" · ◇ geschätzt %s verkauft je Tag%s" % (_komma(k["sold_per_day"]), b.info("enthält Abbrüche"))) if k and k["sold_per_day"] is not None else "",
                b.info("Nachgeladen: dem Programm erst seit dem Import bekannt. %s %s" % (ZEICHEN + ".", QUELLE)))
            if gross:
                pub = zeile                  # der stuendliche Verlauf derselben Quelle steht als Tageswerte im grossen Graphen
            else:
                marken_o = [(mk[0], mk[1], mk[2]) for mk in m_f]
                pub = "<h3>Öffentlicher Marktverlauf%s</h3>%s%s" % (
                    b.info("%s Blau: billigstes Angebot je Stück. Grau: Median der Angebote. Gestrichelt: Marktwert des Anbieters. Fläche unten: gelistete Stück. "
                           "%s" % (ZEICHEN + ".", QUELLE)), marktseiten.verlauf_svg(r_o, k["market_value"] if k else None, marken_o), zeile)
    if gross:
        aus = [gross, pub]
        if t:
            aus.append(b.detail("Stündlich: %s im Zeitraum %s" % ("Preisdatei (TSM)" if tsm_reihe and r_f else "deine Käufe und Verkäufe", name_z),
                                b.Html(wahl + "".join(t)), offen=z != ZEITRAUM[-1][0]))
        return "".join(aus)
    t = [wahl] + t + [pub]
    if len(t) == 2 and not pub:
        t.append(b.leer("Im Zeitraum %s gibt es keinen Stundenstand und kein eigenes Geschäft." % name_z))
    return "".join(t)


def _marktwerte_zeile(x, tsm_da):
    """Wie _preisdatei_zeile, wenn Normalpreis oder Mindestpreis nicht aus der TSM-Preisdatei kommen: je Wert die Quelle in der
    Kurzinfo, geschätzte Werte als Beleg mit dem Grund."""
    t = x.t
    zeiten = t.get("zeiten") or {}

    def woher(g, text):
        q = abfragen.herkunft_text(t, g, tsm_da)
        return "%s Quelle: %s." % (text, q) if q else text
    geschaetzt = [(g, abfragen.herkunft(t, g, tsm_da)[2]) for g in ("N", "min", "vpt", "vq") if abfragen.herkunft(t, g, tsm_da)[1]]
    zusatz = b.beleg("geschätzt", "; ".join(dict.fromkeys(gr for _, gr in geschaetzt if gr)) or None) if geschaetzt else None
    return b.tabelle([b.spalte("Normalpreis", "geld", woher("N", "Der kleinere aus Marktwert über 14 Tage und Wert über 60 Tage (vorsichtig).")),
                      b.spalte("Mindestpreis", "geld", woher("min", "Billigstes Angebot im letzten Stand.")), b.spalte("Auktionen", "zahl", woher("n", "Zahl der Auktionen, nicht Stück.")),
                      b.spalte("aktueller Wert", "geld", woher("akt", "10. Perzentil der Angebote.")), b.spalte("Regional", "geld", "Regionaler Marktwert; gibt es nur mit TSM."),
                      b.spalte("Quote", "zahl", woher("vq", "Verkaufsquote: Anteil der Einstellungen, die verkauft werden.")),
                      b.spalte("je Tag", "zahl", woher("vpt", "Verkauft je Tag.")), b.spalte("Händler", "geld", "Was der Händler je Stück zahlt.")],
                     [b.zeile(t["N"], t["min"], t["n"], t["akt"], t["rmv"], (("%.0f %%" % (t["vq"] * 100)), t["vq"]) if t["vq"] is not None else None,
                              _vpt_zelle(t["vpt"]), t["H"] or None)],
                     titel="Marktwerte", stand=b.datenstand("Marktstand", zeiten.get("min") or x.markt.zeit.get("min"), x.jetzt), kennung="preisdatei",
                     kopf_zusatz=zusatz)


def _preisdatei_zeile(x):
    """Die Zahlen der Preisdatei in einer Zeile: was die alten Kacheln und das 'Warum' der Itemseite zeigten."""
    t, z = x.t, x.markt.zeit
    if not (t.get("N") or t.get("min") or t.get("rmv")):
        return ""
    tsm_da = abfragen.markt_tsm_da(x.markt)
    if not (abfragen.ist_tsm(t, "N", tsm_da) and abfragen.ist_tsm(t, "min", tsm_da)):
        return _marktwerte_zeile(x, tsm_da)
    reihe = abfragen.verlauf(x.con, x.konfig["markt"]["realm"], x.s)
    letzter = next((r for r in reversed(reihe) if r["ausgewertet"] and r["da"]), None)
    return b.tabelle([b.spalte("Normalpreis", "geld", "Der kleinere aus Marktwert über 14 Tage und Wert über 60 Tage (vorsichtig)."),
                      b.spalte("Mindestpreis", "geld", "Laut letztem Stundenstand der Preisdatei."), b.spalte("Auktionen", "zahl", "Zahl der Auktionen, nicht Stück."),
                      b.spalte("aktueller Wert", "geld"), b.spalte("Regional", "geld", "Regionaler Marktwert, Mittel je Auktionshaus der Region."),
                      b.spalte("Quote", "zahl", "Regionale Verkaufsquote: Anteil der Einstellungen, die verkauft werden."),
                      b.spalte("je Tag", "zahl", "Regional verkauft je Tag, Mittel je Auktionshaus."), b.spalte("Händler", "geld", "Was der Händler je Stück zahlt.")],
                     [b.zeile(t["N"], letzter["min"] if letzter else None, letzter["n"] if letzter else None, t["akt"], t["rmv"],
                              (("%.0f %%" % (t["vq"] * 100)), t["vq"]) if t["vq"] is not None else None, _vpt_zelle(t["vpt"]), t["H"] or None)],
                     titel="Preisdatei", stand=b.datenstand("Preisstand", letzter["zeit"] if letzter else z.get("min"), x.jetzt), kennung="preisdatei")


# ---- Orderbuch ----

def _block_orderbuch(x, menge, z, pt=14):
    """Oeffentliches Orderbuch mit Preisstufen fuer eine Einkaufsmenge (Formular GET /item, n) und die eigene Pruefung am AH."""
    t = []
    if x.m is not None and x.nr:
        bu = marktdaten.buch(x.con, x.m, x.nr)
        if bu and bu["zeilen"]:
            menge = menge or 20
            mp = marktdaten.mischpreis(bu["zeilen"], menge)
            alt = x.jetzt - bu["quellzeit"] > marktdaten.ALT_AB
            t.append("<form method='get' action='/item'><input type='hidden' name='s' value='%s'>%s<p>Menge: <input type='text' name='n' value='%d' "
                     "inputmode='numeric' aria-label='Menge'> <button>Rechnen</button></p></form>" % (
                         e(x.s), ("<input type='hidden' name='z' value='%s'>" % e(z)) if z and z != "alles" else "", menge))
            if pt != PT[0]:
                t[-1] = t[-1].replace("</form>", "<input type='hidden' name='pt' value='%d'></form>" % pt)
            t.append(b.tabelle([b.spalte("Menge", "zahl"), b.spalte("zusammen", "geld", geldart="genau"), b.spalte("Schnitt je Stück", "geld", geldart="genau"),
                                b.spalte("teuerste Stufe", "geld", geldart="genau"), b.spalte("nicht gedeckt", "zahl")],
                               [b.zeile(mp["gedeckt"], mp["kupfer"], mp["schnitt"], mp["grenzpreis"], mp["rest"] or None)],
                               titel="Preisstufen für %s Stück" % zahl(menge),
                               stand="Orderbuch vom %s (%s)" % (uhr(bu["quellzeit"]), vor(bu["quellzeit"], x.jetzt)), kennung="preisstufen",
                               kopf_zusatz=b.Html(" ".join(y for y in (b.beleg("veraltet", "Zu alt: am AH neu prüfen.") if alt else "",
                                                                       b.beleg("abgeschnitten", "Die Resttiefe ist abgeschnitten: Teurere Stufen fehlen.") if bu["abgeschnitten"] else "") if y)) or None))
            t.append(seiten.angebot_balken([(zl[0], zl[1], 0) for zl in bu["zeilen"]], menge, bu["abgeschnitten"], len(bu["zeilen"])))
            t.append("<p class='unter-tabelle'><span>■ %s Stück in %s Auktionen%s</span></p>" % (zahl(bu["menge"]), zahl(bu["auktionen"]), b.info(
                "Fremde Marktbeobachtung aus dem öffentlichen Stand. Der Stand kann bis zu einer Stunde alt sein, eigene Angebote sind darin nicht "
                "gekennzeichnet. Ausführbare Preise zeigt erst der Scan mit GROB am AH.")))
    scan = lager.neuester_scan(x.con, x.s, x.jetzt)
    if scan:
        bedarf = None
        try:
            from ..auswertung import raidkorb
            bedarf = sum(zl["fehlt"] for r in raidkorb.stand(x.con, x.konfig, x.markt, x.jetzt, 0) for zl in r["zeilen"] if zl["item"] == x.s) or None
        except Exception:
            pass
        t.append("<h3>Deine Prüfung am AH, %s%s</h3>%s" % (uhr(scan["zeit"], True), b.info(
            "Blau: fremde Angebote. Grau: eigene. Gelb: Stufe mit eigenen Stück, Anteil unklar.%s" % (" Die Marke gilt deiner Fehlmenge im Raidkorb." if bedarf else "")),
            seiten.angebot_balken(scan["zeilen"], bedarf, scan.get("abgeschnitten"), scan.get("anzahl"))))
    return "".join(t)


def _block_tageszeit(x):
    if x.m is None or not x.nr:
        return ""
    mu = marktdaten.muster(x.con, x.m, x.nr)
    if not mu:
        return ""
    zeilen = [b.zeile("%02d–%02d Uhr" % (f, f + 4), (("%+.1f %%" % med).replace(".", ","), med), (("± %.1f %%" % st).replace(".", ","), st), n,
                      "Muster" if abs(med) > st and abs(med) >= 7 else None) for f, med, st, n in mu["fenster"]]
    return b.tabelle([b.spalte("Fenster (Ortszeit)"), b.spalte("Mindestpreis gegen Tagesmedian", "zahl"), b.spalte("Streuung", "zahl"), b.spalte("Tage", "zahl"),
                      b.spalte("Muster", "zustand", "Ein Fenster zählt erst als Muster, wenn die Abweichung größer ist als die Streuung und größer als Provision "
                                                     "plus Gebühr; mit so wenigen Tagen ist das ein erster Blick und kein Beleg.")],
                     zeilen, titel="Tageszeit", stand="aus %d Tagen mit %s Stundenpunkten, %s Stunden fehlen" % (mu["tage"], zahl(mu["punkte"]), zahl(mu["fehlend"])),
                     kennung="tageszeit")


# ---- Bestand, Posten, Festlegung ----

def _block_bestand(x, token):
    """Bestand je Charakter und Ort, frei und reserviert, die Lagerregel fuer den Posten (Rechnung aufklappbar) und die Festlegung."""
    from . import karten
    t = []
    if x.bestand:
        zeilen = [b.zeile(c.split("-")[0], ORT.get(o, o), n) for (c, o), n in sorted(x.bestand["orte"].items())]
        t.append(b.tabelle([b.spalte("Charakter"), b.spalte("Ort", "zustand"), b.spalte("Menge", "zahl")], zeilen,
                           titel="Bestand %s · frei %s · reserviert %s" % (zahl(x.bestand["menge"]), zahl(x.frei), zahl(x.reserviert)), kennung="bestand"))
        scan = lager.neuester_scan(x.con, x.s, x.jetzt)
        menge = x.bestand["menge"]
        frei_fest = lager.freie_menge(menge, x.fest)
        p = lager.bewerte_posten(x.t, frei_fest if 0 < frei_fest < menge else menge, scan)
        p["orte"] = x.bestand["orte"]
        p["verkaeufe"] = abfragen.bestaetigte_verkaeufe(x.con, x.s)
        stufe, _ = karten.sicherheit(p, x.markt, x.jetzt)
        ah = p["aktion"] == "ah"
        rechnung = b.Html("%s%s" % (_kv([("Laufzeit", ("%d Stunden" % p["laufzeit"]) if ah else None),
                                         ("Einstellgebühr", ("%s, kommt bei Verkauf zurück" % geld(p["gebuehr_einstellung"], "genau")) if ah else None)]),
                                    karten.warum(p, x.markt, x.jetzt)))
        t.append(b.tabelle([b.spalte("Lagerregel", "aktion"), b.spalte("Menge", "zahl"), b.spalte("je Stück", "geld", geldart="genau"),
                            b.spalte("bleibt", "geld", "Voraussichtlich, nach Provision und erwarteten verlorenen Gebühren."), b.spalte("Sicherheit", "zustand")],
                           [b.zeile(karten.AKTION_NAME.get(p["aktion"], p["aktion"]), p.get("einstell_menge") if ah else p["menge"],
                                    p.get("preis") if ah else None, p.get("netto_einstellung") if ah else None, stufe, detail=rechnung)],
                           titel="Dein Posten", kennung="posten"))
    marke = x.fest[0] if x.fest else None
    if x.fest and x.fest[0] == "reserviert" and x.fest[1]:
        marke = "%d Stück reserviert, %d frei" % (x.fest[1], lager.freie_menge(x.bestand["menge"] if x.bestand else 0, x.fest))
    if x.bestand or x.fest:
        t.append("<form method='post' action='/markierung'><input type='hidden' name='token' value='%s'><input type='hidden' name='item' value='%s'>"
                 "<p>Deine Festlegung: <b>%s</b>%s · ändern: <button name='zustand' value='verkaufen'>verkaufen</button> <button name='zustand' value='behalten'>behalten</button> "
                 "<button name='zustand' value='reserviert'>reserviert</button> <input type='text' name='menge' inputmode='numeric' placeholder='Stück' aria-label='Stück'></p></form>" % (
                     e(token), e(x.s), e(karten.MARKE_NAME.get(marke, marke or "keine")), b.info(
                         "„reserviert“ mit Stückzahl hält so viele für dich zurück, der Rest bleibt frei zum Verkaufen und Verarbeiten. Ohne Zahl ist alles "
                         "reserviert. Behaltenes und Reserviertes wird weder verkauft noch verarbeitet.")))
    if not x.bestand:
        t.append(b.leer("Nicht im handelbaren Lager."))
    return "".join(t)


def _block_einstand(x):
    """Einstand des Bestands, eigene Verkaeufe und eigene Einstellungen (verkauft, abgelaufen)."""
    from ..auswertung import rechnen
    paare = []
    if x.bestand:
        ein = lager.einstand_bestand(x.con, x.konfig, {x.s: x.bestand["menge"]}).get(x.s)
        if ein:
            paare += [("Einstand je Stück", geld(ein["je_stueck"])), ("Stück mit bekanntem Einstand", "%s von %s" % (zahl(ein["stueck"]), zahl(x.bestand["menge"]))),
                      ("Einstand zusammen", geld(ein["kupfer"]))]
    v = abfragen.bestaetigte_verkaeufe(x.con, x.s)
    paare.append(("Von dir verkauft am AH", "%s Stück in %s Buchungen" % (zahl(v[1]), zahl(v[0]))))
    if x.nr:
        ev = marktdaten.eigene_verkaeufe(x.con, x.nr)
        if ev["buchungen"]:
            paare += [("Median deiner Verkäufe, netto je Stück", geld(ev["median"])), ("Letzter Verkauf", "%s am %s" % (geld(ev["letzter"]), uhr(ev["zuletzt"])))]
    eig = x.markt.eigen.get(x.s) or x.markt.eigen.get(x.s.split("::")[0])
    if eig:
        chance = rechnen.eigene_chance(eig[0], eig[1])
        paare += [("Eigene Einstellungen verkauft", zahl(eig[0])), ("Eigene Einstellungen abgelaufen", zahl(eig[1])),
                  ("Eigene Verkaufschance je Einstellung", ("%.0f %%" % (chance * 100)) if chance is not None else "zu wenig Einstellungen")]
    gekauft = x.con.execute("SELECT COUNT(*), COALESCE(SUM(quantity),0) FROM buchung WHERE art='kauf' AND source='Auction' AND fehlt_seit IS NULL AND (item=? OR item LIKE ?)",
                            (x.s, x.s + "::%")).fetchone()
    if gekauft[0]:
        paare.append(("Von dir gekauft am AH", "%s Stück in %s Buchungen" % (zahl(gekauft[1]), zahl(gekauft[0]))))
    if len(paare) == 1 and not v[0]:
        return ""                     # nur "0 Stück verkauft": kein Block
    return _werte_tabelle(paare, titel="Einstand und eigene Geschäfte", stand="TSM-Buchhaltung", kennung="einstand")


# ---- Versorgung ----

def _block_versorgung(x):
    from ..auswertung import versorgung
    st = versorgung.stand(x.con, x.konfig, x.jetzt, x.markt)
    it = next((i for i in st["items"] if i.get("schluessel") and (i["schluessel"] == x.s or (x.nr and i.get("item_id") == x.nr))), None)
    raidzettel = (_teil("Raidzettel", lager.raid_bedarf, x.con, ersatz={}) or {}).get(x.s)
    if not it and not raidzettel:
        return ""
    paare = []
    if it:
        g = it.get("gemessen")
        gemessen = None
        if g:
            gemessen = b.Html("%s %s" % (b.beleg("gemessen"), e(" · ".join(y for y in (
                g.get("wirkung"), ("%d min" % g["dauer_min"]) if g.get("dauer_min") else None,
                ("im Raid %s" % g["raid"]) if g.get("raid") is not None else None, ("nach Tod %s" % g["tod"]) if g.get("tod") is not None else None) if y))))
        paare += [("Zustand", it["zustand"]), ("Bestand", b.Html("%s %s" % (b.balken(it["bestand"], it["mindest"], it["ziel"]), e(zahl(it["bestand"]))))),
                  ("Mindest · Ziel · Höchst", "%s · %s · %s" % (zahl(it["mindest"]), zahl(it["ziel"]), zahl(it["hoechst"]))),
                  ("Verbrauch je Abend", _komma(it["je_abend"]) if it["je_abend"] else None), ("Verbrauch je Woche", _komma(it["je_woche"]) if it["je_woche"] else None),
                  ("reicht für", ("%s Wochen" % _komma(it["reicht_wochen"])) if it["reicht_wochen"] is not None else None),
                  ("kostet bis Mindest", geld(it["kosten_mindest"]) if it["kosten_mindest"] is not None else None),
                  ("kostet bis Ziel", geld(it["kosten_ziel"]) if it["kosten_ziel"] is not None else None),
                  ("Kosten je Abend", geld(it["kosten_je_abend"]) if it["kosten_je_abend"] is not None else None),
                  ("Kosten je Raidstunde", geld(it["kosten_je_stunde"]) if it["kosten_je_stunde"] is not None else None),
                  ("Platz", it["platz"]), ("Wirkung", it["wirkung_text"] or None), ("Dauer", ("%d min" % it["dauer_min"]) if it["dauer_min"] else None),
                  ("Herkunft", it["herkunft"]), ("Beleg im Katalog", b.Html("%s%s" % (b.beleg(it["beleg"]), b.info(it["quelle"]) if it.get("quelle") else ""))),
                  ("Buff-Beweis", gemessen)]
    if raidzettel:
        paare.append(("Raidzettel offener Raids", "%s Stück" % zahl(raidzettel)))
    return _werte_tabelle(paare, titel="Versorgungsbedarf", stand="Katalog versorgung.toml", kennung="versorgung")


# ---- Empfehlungen der Engine ----

AKTION_WORT = {"kaufen": "Kaufen", "farmen": "Farmen", "einstellen": "Einstellen", "haendler": "Zum Händler", "herstellen": "Herstellen",
               "pruefen": "Nachsehen", "behalten": "Behalten"}


def _empfehlung_detail(r):
    """Die Aufklappzeile: der volle Grund, die Rechenzeilen (warum) und die Eckdaten. Hier stehen die langen Begruendungen."""
    teile = []
    if r.get("grund"):
        teile.append("<p>%s</p>" % e(r["grund"]))
    warum = [w for w in r.get("warum") or () if w]
    if warum:
        teile.append("<ul>%s</ul>" % "".join("<li>%s</li>" % e(w) for w in warum))
    if r.get("verdraengt_durch"):
        teile.append("<p>Verdrängt: %s</p>" % e(r["verdraengt_durch"]))
    teile.append(_kv([("Charakter", r.get("charakter")), ("Zielbestand", ("%s Stück%s" % (zahl(r["zielbestand"]), (", jetzt %s" % zahl(r["bestand"])) if r.get("bestand") is not None else ""))
                                                                         if r.get("zielbestand") is not None else None),
                      ("Höchsteinsatz", geld(r["einsatz"], "genau") if r.get("einsatz") is not None else None), ("Frist", r.get("frist")),
                      ("Alternative", r.get("alternative")), ("Topf", r.get("topf")), ("Zweck", r.get("zweck")), ("Fälle", zahl(r["faelle"]) if r.get("faelle") else None),
                      ("Preisstand", uhr(r["preisstand"]) if r.get("preisstand") else None), ("gilt bis", uhr(r["gueltig_bis"]) if r.get("gueltig_bis") else None),
                      ("Quelle", r.get("quelle")), ("Rang", zahl(r["rang"]) if r.get("rang") else None)]))
    return b.Html("".join(teile))


def _block_empfehlungen(x):
    if x.liste is None:
        from ..auswertung import empfehlungen
        x.liste = empfehlungen.liste(x.con, x.konfig, x.jetzt)
    passt = lambda r: r.get("item") == x.s or (x.nr is not None and r.get("item_id") == x.nr)
    offen = [r for r in x.liste.get("empfehlungen") or () if passt(r)]
    weg = [r for r in x.liste.get("verdraengt") or () if passt(r)]
    if not offen and not weg:
        return ""
    zeilen = []
    for r, leise in [(r, False) for r in offen] + [(r, True) for r in weg]:
        grenze = (b.Html("%s %s" % ("≥" if r["aktion"] == "einstellen" else "≤", e(geld(r["grenze"], "genau")))), r["grenze"]) if r.get("grenze") is not None else None
        zweck = b.Html(e(r.get("kurz") or "") + (b.info(r["grund"]) if r.get("grund") else ""))
        beleg = b.beleg("verdrängt") if leise else (b.beleg("veraltet") if r.get("gueltig_bis") and x.jetzt >= r["gueltig_bis"] else b.beleg(r.get("beleg") or "keine Daten"))
        zeilen.append(b.zeile(AKTION_WORT.get(r["aktion"], r["aktion"]), r.get("menge"), grenze, zweck, beleg, detail=_empfehlung_detail(r), leise=leise))
    return b.tabelle([b.spalte("Aktion", "aktion"), b.spalte("Menge", "zahl"), b.spalte("Grenze", "geld", "Je Stück: höchstens beim Kaufen, mindestens beim Einstellen.", geldart="genau"),
                      b.spalte("Zweck"), b.spalte("Zustand", "zustand")], zeilen, titel="Offene Empfehlungen",
                     stand="Liste der Engine, %s" % uhr(x.liste.get("erzeugt")), kennung="empfehlungen")


# ---- Preislage ----

def _block_preislage(x, pl):
    if not pl or (pl.get("preis") is None and pl.get("mitte") is None):
        return ""
    v = x.konfig["versorgung"]
    return _werte_tabelle([
        ("Preis jetzt", "%s (%s)" % (geld(pl["preis"], "genau"), uhr(pl["zeit"])) if pl.get("preis") is not None else None),
        ("Mitte der letzten Tage", geld(pl["mitte"]) if pl.get("mitte") else None), ("Tage mit Verlauf", zahl(pl["tage"])),
        ("Abstand zur Mitte", _prozent_text(pl["abstand"]) if pl.get("abstand") is not None else None),
        ("Perzentil", ("%.0f" % pl["perzentil"]) if pl.get("perzentil") is not None else None),
        ("Preislage", b.Html("%s%s" % (e(pl["zustand"]), b.info("günstig ab %d %% unter der Mitte, teuer ab %d %% darüber, ab %d Tagen Verlauf; sonst „zu wenig Daten“." % (
            round(v["guenstig_unter"] * 100), round(v["teuer_ueber"] * 100), 3))))),
        ("Hortgrenze", ("%s (Perzentil %d)" % (geld(pl["hort_grenze"], "genau"), v["hort_perzentil"])) if pl.get("hort_grenze") else None)],
        titel="Preislage", stand="letzte %d Tage ohne heute" % v["vergleich_tage"], kennung="preislage")


# ---- Rezepte ----

def _zutat_preis(x, schluessel, u_alle):
    """(preis je Stueck, woher) fuer eine Zutat: billigstes Angebot (oeffentlich oder Preisdatei) oder Haendler, wenn billiger."""
    t = x.markt.zeile(schluessel)
    nr = _nr(schluessel)
    ah = (u_alle.get(nr) or {}).get("min") if nr else None
    woher = "■ billigstes Angebot"
    if ah is None and t.get("min"):
        tsm_da = abfragen.markt_tsm_da(x.markt)
        ah, woher = t["min"], ("Preisdatei, Mindestpreis" if abfragen.ist_tsm(t, "min", tsm_da) else "%s, Mindestpreis" % abfragen.herkunft_text(t, "min", tsm_da))
    if t.get("HE") and (ah is None or t["HE"] < ah):
        return t["HE"], "Händler"
    return ah, woher if ah else "kein Preis"


def _block_rezepte(x, konfig):
    from . import karten
    from ..sammler import rezeptdatei
    try:
        her, drin = rezeptdatei.beziehungen(x.con, x.s)
    except sqlite3.OperationalError:
        her, drin = [], []
    u_alle = (_teil("Übersicht", marktdaten.uebersicht, x.con, x.m, ersatz={}) or {}) if x.m is not None else {}
    t = []
    if her:
        zeilen = []
        for r in her:
            zutaten = x.con.execute("SELECT item, menge FROM rezept_alle_zutat WHERE zauber=?", (r["zauber"],)).fetchall()
            teile, summe, vollstaendig = [], 0, True
            for zt in zutaten:
                preis, woher = _zutat_preis(x, zt["item"], u_alle)
                if preis is None:
                    vollstaendig = False
                summe += (preis or 0) * zt["menge"]
                teile.append(b.zeile(b.item(konfig, zt["item"], x.markt.zeile(zt["item"])["name"], markt=x.markt), zt["menge"], preis,
                                     preis * zt["menge"] if preis is not None else None, woher))
            unter = b.tabelle([b.spalte("Zutat", "item"), b.spalte("Menge", "zahl"), b.spalte("je Stück", "geld"), b.spalte("Summe", "geld"), b.spalte("Preis aus", "zustand")],
                              teile, leer_text="Unbekannte Zutaten.")
            zeilen.append(b.zeile(r["name"], r["beruf"], (summe, summe) if zutaten and vollstaendig else (b.beleg("keine Daten") if zutaten else None),
                                  r["ausbeute"] if r["ausbeute"] else None, r["fertigkeit"] or None, "ja" if r["kann"] else "nein", detail=unter))
        t.append(b.tabelle([b.spalte("Rezept"), b.spalte("Beruf", "zustand"), b.spalte("Zutaten kosten", "geld", "Je Herstellung, jede Zutat zum billigsten Angebot oder beim Händler; geschätzt."),
                            b.spalte("ergibt", "zahl"), b.spalte("ab Fertigkeit", "zahl"), b.spalte("kannst du", "zustand")], zeilen, titel="Entsteht durch",
                           kennung="entsteht"))
    rez = [y for y in lager.herstellen(x.con, x.konfig, x.markt) if y["produkt"]["item"] == x.s or any(tl["item"] == x.s for tl in y["teile"])]
    if rez:
        t.append(b.tabelle([b.spalte("Rezept"), b.spalte("Produkt", "item"), b.spalte("Stück", "zahl"), b.spalte("Vorteil", "geld", "Erlös des Produkts gegen den besten direkten Erlös der Zutaten."),
                            b.spalte("Urteil", "zustand")],
                           [b.zeile(y["rezept"], b.item(konfig, y["produkt"]["item"], y["produkt"]["name"], markt=x.markt), y["stueck"], y["vorteil"],
                                    "verarbeiten" if y["lohnt"] else "roh lassen", detail=b.Html(karten.rezept_warum(y))) for y in rez],
                           titel="Roh verkaufen oder verarbeiten", stand="aus dem Lager", kennung="verarbeiten"))
    if drin:
        liste = []
        for r in drin:
            p = x.markt.zeile(r["produkt"]) if r["produkt"] else None
            liste.append((-(p["vpt"] or 0) if p else 0, r, p))
        liste.sort(key=lambda y: (y[0], y[1]["name"] or ""))
        zeilen = [b.zeile(r["name"], r["beruf"], r["menge"], b.item(konfig, r["produkt"], p["name"], markt=x.markt) if p else None, p["N"] if p else None,
                          (("%.0f %%" % (p["vq"] * 100)), p["vq"]) if p and p["vq"] is not None else None, _vpt_zelle(p["vpt"]) if p else None,
                          "ja" if r["kann"] else "nein") for _, r, p in liste[:25]]
        t.append(b.tabelle([b.spalte("Rezept"), b.spalte("Beruf", "zustand"), b.spalte("Menge je Herstellung", "zahl"), b.spalte("Produkt", "item"),
                            b.spalte("Normalpreis", "geld"), b.spalte("Quote", "zahl"), b.spalte("je Tag", "zahl"), b.spalte("kannst du", "zustand")], zeilen,
                           titel="Steckt in %s Rezepten" % zahl(len(drin)), stand="gezeigt die 25 meistverkauften" if len(drin) > 25 else None, kennung="steckt",
                           sortierbar=True))
    return "".join(t)


# ---- Eingaben ----

def _block_eingaben(x, token):
    from . import karten
    scan = lager.neuester_scan(x.con, x.s, x.jetzt)
    t = ["<h3>Preise aus dem AH eintippen%s</h3>" % b.info("Je Zeile eine Preisstufe fremder Angebote: Stückpreis, dann Menge. Beispiel: 39g 0s 79c 2, 1.234g 05s 1 oder 0,26 40 (Gold). "
                                                           "Das ersetzt den Scan, bis es das Addon gibt.")]
    if scan:
        t.append("<p>Deine Prüfung von %s (gilt eine Stunde): %s</p>" % (uhr(scan["zeit"], True), e(", ".join("%s × %s" % (zahl(mg), geld(pr, "genau")) for pr, mg, _ in scan["zeilen"][:12]))))
    t.append("<form method='post' action='/pruefung'><input type='hidden' name='token' value='%s'><input type='hidden' name='item' value='%s'>"
             "<textarea name='zeilen' rows='4' cols='40' aria-label='Preisstufen'></textarea><br><button>Prüfung speichern</button></form>" % (e(token), e(x.s)))
    t.append("<h3>Rücksprache%s</h3>%s" % (b.info("Schreibt alles, was das Programm zu diesem Item weiß, als Text in den Ordner berichte und in die Zwischenablage. "
                                                  "Den Text kannst du in eine Claude-Sitzung einfügen und deine Frage dazuschreiben. Gesendet wird nichts."),
                                           karten.frage_knopf(x.s, token)))
    return "".join(t)


# ---- Quellen und Methode ----

def _block_quellen(x):
    """Ganz unten, zugeklappt: Datenherkunft, Erklaerungen und die Stundenstaende der Preisdatei."""
    realm = x.konfig["markt"]["realm"]
    reihe = abfragen.verlauf(x.con, realm, x.s, konfig=x.konfig)
    tsm_reihe = not reihe or reihe[0].get("quelle", "tsm") == "tsm"
    teile = [
        ("<p>Preisdatei (TSM, Auktionshaus %s): Mindestpreis und Auktionen je Stundenstand; Normalpreis der kleinere aus Marktwert über 14 Tage und Wert über "
         "60 Tage; Regional, Quote und Verkäufe je Tag als Mittel je Auktionshaus der Region. Alle Preise je Stück.</p>" % e(realm))
        if abfragen.markt_tsm_da(x.markt) else _ohne_tsm_text(x.markt),
        "<p>%s %s Der öffentliche Stand kann bis zu einer Stunde alt sein; eigene Angebote sind darin nicht gekennzeichnet.</p>" % (e(ZEICHEN), e(QUELLE)),
        "<p>Eigene Käufe und Verkäufe, Einstand und Einstellungen: TSM-Buchhaltung (netto nach 5 % Provision). Bestand: eigene Erfassung oder Syndicator, handelbar, ohne laufende "
        "Auktionen. Ein verschwundenes Angebot ist kein Verkauf: Es kann verkauft, abgelaufen oder zurückgezogen sein.</p>",
        "<p>Preislage: Preis heute gegen den Median der Tagesmediane der letzten %d Tage ohne heute; Perzentil: Anteil der Stundenpreise dieser Tage unter dem "
        "heutigen Preis. Rezepte: Rezeptliste des Addons FojjiCore (alle Berufe); sie kann älter sein als der Client, neue Rezepte können fehlen, und ob ein "
        "Rezept eine besondere Schmiede braucht, steht dort nicht.</p>" % x.konfig["versorgung"]["vergleich_tage"],
        "<p>Empfehlungen: die gemeinsame Liste der Engine (auswertung.empfehlungen); gekauft, eingestellt und hergestellt wird von Hand im Spiel. "
        "Das Tageszeitmuster gilt erst ab %d Tagen und %d %% Abweichung.</p>" % (marktdaten.MUSTER_TAGE, marktdaten.MUSTER_PROZENT),
    ]
    zeilen = [b.zeile((uhr(r["zeit"]), r["zeit"]), r["min"], r["n"], r["akt"], "Stand nicht ausgewertet" if not r["ausgewertet"] else (None if r["da"] else "nicht angeboten"))
              for r in list(reversed(reihe))[:500]]
    if zeilen:
        teile.append(b.tabelle([b.spalte("Stand", "zahl"), b.spalte("Mindestpreis je Stück", "geld"), b.spalte("Auktionen", "zahl"),
                                b.spalte("Aktueller Wert (TSM)" if tsm_reihe else "10. Perzentil (Marktanbieter)", "geld"),
                                b.spalte("Anmerkung", "zustand")], zeilen, titel="Stundenstände" if tsm_reihe else "Stundenpunkte des Marktanbieters",
                               stand="%s Stände, die neuesten zuerst" % zahl(len(reihe)), kennung="stundenstaende"))
    return b.detail("Quellen, Methode und Stundenstände", b.Html("".join(teile)))


def _plus_link(s, menge):
    from .listenseiten import plus_link, ziel_link
    return b.Html("%s %s" % (plus_link(s, menge), ziel_link(s, menge)))


def seite_item(con, konfig, jetzt, token=None, reiter="", q=None):
    """Die Item-Seite /item?s=<schluessel> (Adresse unveraendert). q: s (Schluessel), m (Meldung nach einer Eingabe), n (Menge fuer die
    Preisstufen), z (Zeitraum des stuendlichen Verlaufs: 24h, 7t, 30t, alles), pt (Tage des grossen Preisgraphen: 14, 30). reiter wird nicht benutzt (einheitliche Unterschrift)."""
    q = q or {}
    s = str(q.get("s") or "")
    if not re.fullmatch(r"[ip]:\d+[0-9:;i-]{0,60}", s):                     # wie server.RE_ITEM
        return rahmen("Item", "<h1>Kein Item angegeben</h1>" + b.leer("Ein Item wird über seinen Schlüssel aufgerufen, zum Beispiel /item?s=i:12359."), neu_laden=0, nav=NAV)
    n = str(q.get("n") or "")
    menge = int(n) if n.isdigit() and 0 < int(n) <= 1000000 else None
    z = _zeitraum(str(q.get("z") or ""))[0]
    x = _Item(con, konfig, jetzt, s)
    realm = konfig["markt"]["realm"]
    reihe = _teil("Verlauf", abfragen.verlauf, con, realm, s, ersatz=[], konfig=konfig) or []
    lage = abfragen.lage(reihe)
    wowhead = marktseiten.wowhead_link(_nr(s))                              # S18: nur ein Link, das Programm ruft nichts ab
    t = ["<h1 class='q%d'>%s%s</h1>" % (x.qualitaet if isinstance(x.qualitaet, int) else 1, seiten.icon(konfig, x.t.get("textur"), x.qualitaet, x.name), e(x.name)),
         "<p class='leise'>%s · Auktionshaus %s · %s Stundenstände · Lage: %s · %s%s</p>" % (e(s), e(realm), zahl(len(reihe)), seiten.LAGE_TEXT.get(lage["status"], e(lage["status"])),
                                                                                      _plus_link(s, menge), (" · " + wowhead) if wowhead else "")]
    if q.get("m"):
        t.append("<p class='banner'>%s</p>" % e(q["m"]))
    pl = None
    if x.nr:
        from ..auswertung import vorratskauf
        pl = _teil("Preislage", vorratskauf.preislage, con, konfig, x.nr, jetzt, x.m)
    t.append(_teil("Kennzahlen", _kopf, x, pl, ersatz="") or "")
    links = [_block("Preisverlauf", (_teil("Preisdatei", _preisdatei_zeile, x, ersatz="") or "") + (_teil("Preisverlauf", _block_verlauf, x, z, token, _pt(q), menge, ersatz="") or ""),
                    "verlauf"),
             _block("Angebot", _teil("Orderbuch", _block_orderbuch, x, menge, z, _pt(q), ersatz="") or "", "angebot"),
             _block("Tageszeit", _teil("Tageszeit", _block_tageszeit, x, ersatz="") or "", "tageszeit-block")]
    rechts = [_block("Empfehlungen", _teil("Empfehlungen", _block_empfehlungen, x, ersatz="") or "", "empfehlungen-block",
                     "Was die Engine heute zu diesem Item vorschlägt. Der volle Grund und die Rechnung stehen unter ▸."),
              _block("Dein Bestand", _teil("Bestand", _block_bestand, x, token, ersatz="") or "", "bestand-block"),
              _block("Einstand", _teil("Einstand", _block_einstand, x, ersatz="") or "", "einstand-block"),
              _block("Versorgung", _teil("Versorgung", _block_versorgung, x, ersatz="") or "", "versorgung-block", rechts=b.verweis("Versorgung", "/versorgung")),
              _block("Preislage", _teil("Preislage", _block_preislage, x, pl, ersatz="") or "", "preislage-block")]
    t.append("<div class='zweispaltig'><div>%s</div><div>%s</div></div>" % ("".join(links), "".join(rechts)))
    t.append(_block("Rezepte", _teil("Rezepte", _block_rezepte, x, konfig, ersatz="") or "", "rezepte"))
    t.append(_block("Eingaben", _teil("Eingaben", _block_eingaben, x, token, ersatz="") or "", "eingaben"))
    t.append(_teil("Quellen", _block_quellen, x, ersatz="") or "")
    return rahmen(x.name, "".join(t), neu_laden=0, nav=NAV)


def _abruf():
    """Der Abruf-Hinweis je nach Installationsart (konfig.befehl)."""
    from .. import konfig as _k
    return _k.befehl("import")
