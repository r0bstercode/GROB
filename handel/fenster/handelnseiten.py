"""Arbeitsansicht "Handeln" (UX3; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 3.1 und 4.2). Adresse /handeln, Reiter ueber ?r=.

Ersetzt vier alte Seiten, ohne etwas zu verlieren:
  /empfehlungen  alle Empfehlungen der Engine        -> Reiter Alle, Kaufen, Verkaufen, Herstellen, Pruefen (eine Tabelle je Reiter)
  /zeit          Plaene fuer 5, 15, 30 Minuten        -> Filter "Zeit" (t=5|15|30) derselben Tabelle, Summe als Kennzahlen
  /besuch        ein AH-Besuch als Ablauf             -> Ansicht "Besuch am AH" (v=besuch) im Reiter Verkaufen, Summe als Kennzahlen
  /chancen       Marktchancen, Investition, Schmiede  -> Reiter Chancen: je Art eine Tabelle, die Rechnung in der Aufklappzeile

Quelle der Reiter Alle bis Pruefen ist die Engine (auswertung.empfehlungen.liste_mit_zahlen): eine Zeile je Empfehlung, die Zahlen
daneben je Kennung. Filter ueber die Adresse: z (Zweck), c (Charakter), a=1 (nur Ausfuehrbares), t (Minuten), m (Mindestbetrag in
Gold), v=besuch. Erledigte und veraltete Zeilen sind grau und stehen unten. Kaeufe zum Weiterverkauf bleiben "Pruefen", nie "Kaufen"
(die Engine macht nur Vorrat und Raid zu Kaufzeilen). Sonst nur Anzeige; einziger Knopf (S16): "trotzdem jetzt einstellen" an einer
Zeile "halten bis Raidstart" (Aktion behalten, empfehlungen.ist_raid_halten; steht auch im Reiter Verkaufen) bzw. "wieder halten" an
einer Zeile "einstellen", fuer die Rob das gewaehlt hat. POST /raid_ausnahme (server.py) -> raid_ausnahme hier: setzt oder loescht die
Ausnahme (engine.fall) und rechnet die zustaendigen Entscheidungen gleich neu.
"""

import math
import sqlite3
from urllib.parse import urlencode

from .. import alarm, begruessung, protokoll
from ..auswertung import besuch as besuch_m, berufleveln, empfehlungen, importbericht, investition, kandidaten, lager, marktdaten, papier, positionen, raidkorb, zeitplan
from ..sammler import addon as addon_daten
from . import marktseiten, seiten
from .bausteine import Html, beleg, datenstand, detail, filterleiste, info, item, leer, reiter as reiterleiste, spalte, tabelle, wort as symbol_wort, zeile
from .seiten import e, geld, kacheln, rahmen, uhr, vor, zahl

NAV = "handeln"
ADRESSE = "/handeln"
NEU_LADEN = 300                     # wie die Startseite: offene Aufklappzeilen klappen nicht staendig zu
REITER = (("alle", "Alle"), ("kaufen", "Kaufen"), ("verkaufen", "Verkaufen"), ("herstellen", "Herstellen"), ("pruefen", "Prüfen"), ("chancen", "Chancen"))
HANDEL_REITER = ("kaufen", "herstellen", "chancen")     # bei der Wahl "nur Ordnung" ausgeblendet (begruessung.zeigt)
AKTIONEN = {"alle": None, "kaufen": ("kaufen", "farmen"), "verkaufen": ("einstellen", "haendler"), "herstellen": ("herstellen",), "pruefen": ("pruefen",)}
AKTION_WORT = {"kaufen": "Kaufen", "farmen": "Farmen", "einstellen": "Einstellen", "haendler": "Zum Händler", "herstellen": "Herstellen",
               "pruefen": "Nachsehen", "behalten": "Behalten"}
ZWECK_WORT = {"versorgung": "Versorgung", "handel": "Handel", "lager": "Lager"}
QUELLE_WORT = {"besuch": "Besuch", "lager": "Lager", "pruefliste": "Prüfliste", "versorgung": "Versorgung", "investition": "Investition", "schmiede": "Schmiede", "engine": "Wirtschaftsengine"}
ZEITEN = (5, 15, 30)
BETRAEGE = (1, 5, 10, 50)           # Mindestbetrag in Gold
G = 10000
# Fakten der Aufklappzeile, nach denen Rob am AH handelt: bis aufs Kupfer (Geldregel "genau"); die uebrigen nach der Regel.
GENAU_DETAIL = frozenset(("markt", "preis", "mindestpreis", "gebuehr", "kauf", "zukauf"))

HINWEIS = ("Alles, was das Programm gerade empfiehlt, an einer Stelle und in einer Reihenfolge; Rang 1 kommt zuerst. Gekauft, eingestellt und "
           "hergestellt wird von Hand im Spiel. Eine Preisgrenze ist eine Grenze, kein Preis von jetzt. Rangfolge: Mindestbestand mit naher Frist, "
           "Verkauf aus dem Lager, Vorrat auffüllen, Herstellen, Handelskäufe, der Rest. Käufe zum Weiterverkaufen stehen immer unter Prüfen.")
INFO_GRENZE = "Je Stück: höchstens beim Kaufen und Nachsehen, mindestens beim Einstellen. Eine Preisgrenze ist eine Grenze, kein Preis von jetzt."
INFO_POTENZIAL = ("Was die Zeile voraussichtlich mehr bringt als ihre Alternative: Einstellen gegen den Händler (nach Verkaufschance), Herstellen "
                  "gegen den Rohverkauf der Zutaten, Händler der sichere Erlös, Chance der erwartete Überschuss. Geschätzt, kein Gewinn.")
INFO_ZWECK = "Wofür, in Stichworten. Der Grund steht am Info-Zeichen, die Rechnung unter ▸."
INFO_ZUSTAND = ("gemessen: am AH geprüft oder eigene Verkäufe. geschätzt: aus Preisdatei und Modell. veraltet: der Preisstand ist zu alt. "
                "erledigt: laut Buchhaltung, Bestand oder Chargen getan.")
INFO_EINSATZ = "Höchsteinsatz: so viel Gold geht für diese Zeile höchstens hinaus."


def _teil(name, f, *args, ersatz=None):
    """Ein Teil der Seite. Scheitert er, steht der Fehler im Protokoll, und der Teil fehlt (die Seite bricht nie)."""
    try:
        return f(*args)
    except Exception:
        protokoll.fehler("Handeln: Teil '%s' nicht gebaut" % name)
        return ersatz


def _prozent(x):
    return "–" if x is None else "%d %%" % round(x * 100)


def _komma(x, stellen=1):
    return "–" if x is None else ("%.*f" % (stellen, x)).replace(".", ",")


def _tag_kurz(datum):
    t = str(datum or "")
    try:
        j, m, d = t[:10].split("-")
        return "%d.%d." % (int(d), int(m))
    except ValueError:
        return t


def _kurzname(name):
    return str(name or "").split("-")[0]


# ---------------------------------------------------------------------------
# Wahl aus der Adresse
# ---------------------------------------------------------------------------

def _wahl(q, charaktere):
    """Die gueltigen Filter aus q (erste Werte der Adresse). Unbekanntes faellt still weg."""
    q = q or {}
    w = dict(z="", c="", a="", t="", m="", v="")
    if q.get("z") in ZWECK_WORT:
        w["z"] = q["z"]
    if q.get("c") in charaktere:
        w["c"] = q["c"]
    if q.get("a") == "1":
        w["a"] = "1"
    if q.get("t") in [str(t) for t in ZEITEN]:
        w["t"] = q["t"]
    if q.get("m") in [str(m) for m in BETRAEGE]:
        w["m"] = q["m"]
    if q.get("v") == "besuch":
        w["v"] = "besuch"
        w["t"] = ""
    return w


def _adresse(reiter, w, **neu):
    werte = dict(w, **neu)
    teile = [("r", reiter)] if reiter and reiter != "alle" else []
    teile += [(k, werte[k]) for k in ("z", "c", "a", "t", "m", "v") if werte.get(k)]
    return ADRESSE + (("?" + urlencode(teile)) if teile else "")


def _filter(reiter, w, charaktere, handel=True):
    """Die Filterleiste. handel=False (Wahl "nur Ordnung"): ohne den Zweck Handel."""
    gruppen = [("Zweck", [("alle", _adresse(reiter, w, z=""), not w["z"])] + [(t, _adresse(reiter, w, z=k), w["z"] == k) for k, t in ZWECK_WORT.items()
                                                                                if handel or k != "handel" or w["z"] == k])]
    if charaktere:
        gruppen.append(("Charakter", [("alle", _adresse(reiter, w, c=""), not w["c"])] + [(c, _adresse(reiter, w, c=c), w["c"] == c) for c in charaktere]))
    gruppen.append(("Zeit", [("alle", _adresse(reiter, w, t=""), not w["t"])] + [("%d min" % t, _adresse(reiter, w, t=str(t), v=""), w["t"] == str(t)) for t in ZEITEN]))
    gruppen.append(("Ansicht", [("Liste", _adresse(reiter, w, v=""), not w["v"]), ("Besuch am AH", _adresse("verkaufen", w, v="besuch", t=""), w["v"] == "besuch")]))
    gruppen.append(("Mindestens", [("alle", _adresse(reiter, w, m=""), not w["m"])] + [("%dg" % m, _adresse(reiter, w, m=str(m)), w["m"] == str(m)) for m in BETRAEGE]))
    gruppen.append(("Zeigen", [("alles", _adresse(reiter, w, a=""), not w["a"]), ("nur Ausführbares", _adresse(reiter, w, a="1"), w["a"] == "1")]))
    return filterleiste(gruppen)


# ---------------------------------------------------------------------------
# Zellen
# ---------------------------------------------------------------------------

def _status(con, konfig, jetzt, r):
    """'veraltet' (gueltig_bis vorbei), 'erledigt' (Ausgang laut Datenbank) oder None. Wie auf der Startseite."""
    if r.get("gueltig_bis") is not None and jetzt >= r["gueltig_bis"]:
        return "veraltet"
    try:
        if empfehlungen.ausgang(con, konfig, jetzt, r) == "erledigt":
            return "erledigt"
    except Exception:
        pass
    return None


def _zustand(r, status):
    if status == "veraltet":
        return beleg("veraltet", "Der Preisstand ist zu alt. Erst wieder ansehen, wenn neue Preise da sind.")
    if status == "erledigt":
        return Html("<span class='beleg'>✓ erledigt</span>")
    return beleg(r.get("beleg") or "keine Daten")


def _grenze(r):
    if r.get("grenze") is None:
        return None
    return (Html("%s %s" % ("≥" if r["aktion"] == "einstellen" else "≤", e(geld(r["grenze"], "genau")))), r["grenze"])


def _zweck(r):
    kurz = r.get("kurz") or ZWECK_WORT.get(r.get("zweck"), r.get("zweck") or "")
    return Html(e(kurz) + (info(r["grund"]) if r.get("grund") else ""))


def _item(konfig, r, markt):
    return item(konfig, r.get("item"), r.get("name"), r.get("qualitaet"), markt=markt)


def _chance(x):
    return None if x is None else (_prozent(x), x)


def _preislage(z):
    wort = z.get("preislage")
    if not wort:
        return None
    if wort == "zu wenig Daten" or z.get("abstand") is None:
        return beleg("keine Daten", "Es gibt noch zu wenig Preisverlauf für einen Vergleich.")
    p = round(z["abstand"] * 100)
    text = "%s %s%d %%" % (wort, "+" if p > 0 else ("−" if p < 0 else "±"), abs(p))
    return Html("<span>%s</span>%s" % (e(text), info("Preis heute gegen die Mitte der letzten Tage (%s)." % geld(z.get("mitte"))) if z.get("mitte") else ""))


def _betrag(r, z):
    """Der Betrag einer Zeile fuer den Filter "Mindestens": Potenzial, sonst Einsatz."""
    p = z.get("potenzial")
    if isinstance(p, (int, float)) and p > 0:
        return p
    return r.get("einsatz")


def _detail(r, z, einstand=None):
    """Die Aufklappzeile: die Rechenzeilen der Engine, dann die Eckdaten und Zahlen, die nicht in die Zeile passen."""
    teile = []
    warum = [w for w in r.get("warum") or () if w]
    if r.get("grund"):
        teile.append("<p>%s</p>" % e(r["grund"]))
    if warum:
        teile.append("<ul>%s</ul>" % "".join("<li>%s</li>" % e(w) for w in warum))
    f = [("Rang", zahl(r.get("rang"))), ("Quelle", e(QUELLE_WORT.get(r.get("quelle"), r.get("quelle")))), ("Zweck", e(ZWECK_WORT.get(r.get("zweck"), r.get("zweck"))))]
    if r.get("charakter"):
        f.append(("Charakter", e(r["charakter"])))
    if r.get("bestand") is not None:
        f.append(("Bestand", "%s Stück" % zahl(r["bestand"])))
    if r.get("zielbestand") is not None:
        f.append(("Zielbestand", "%s Stück" % zahl(r["zielbestand"])))
    for schluessel, titel in (("frei", "frei im Lager"), ("fehlt", "Zutaten zu kaufen")):
        if z.get(schluessel) is not None:
            f.append((titel, "%s Stück" % zahl(z[schluessel])))
    for schluessel, titel in (("markt", "Markt je Stück"), ("preis", "Preis je Stück"), ("mitte", "Mitte der letzten Tage"), ("mindestpreis", "verkaufen für mindestens"),
                              ("erloes", "Erlös nach Abzug"), ("ah_erwartet", "am AH erwartet"), ("haendler", "beim Händler"), ("gebuehr", "Einstellgebühr"),
                              ("kosten", "Kosten"), ("aufgegeben", "Zutaten roh"), ("kauf", "Zukauf beim Händler"), ("zukauf", "Zukauf"), ("potenzial", "Potenzial")):
        if z.get(schluessel) is not None:
            f.append((titel, e(geld(z[schluessel], "genau" if schluessel in GENAU_DETAIL else "regel"))))
    if einstand is not None:
        f.append(("Einstand je Stück", e(geld(einstand))))
    if z.get("laufzeit"):
        f.append(("Laufzeit", "%d Std." % z["laufzeit"]))
    if z.get("chance") is not None:
        f.append(("Verkaufschance", _prozent(z["chance"])))
    if r.get("einsatz") is not None:
        f.append(("Höchsteinsatz", e(geld(r["einsatz"], "genau"))))
    if r.get("frist"):
        f.append(("Frist", e(_tag_kurz(r["frist"]))))
    if r.get("alternative"):
        f.append(("Alternative", e(r["alternative"])))
    if r.get("topf"):
        f.append(("Topf", e(ZWECK_WORT.get(r["topf"], r["topf"]))))
    if r.get("faelle"):
        f.append(("Fälle", zahl(r["faelle"])))
    if r.get("preisstand"):
        f.append(("Preisstand", uhr(r["preisstand"])))
    if r.get("gueltig_bis"):
        f.append(("gültig bis", uhr(r["gueltig_bis"])))
    if r.get("verdraengt_durch"):
        f.append(("Verdrängt", e(r["verdraengt_durch"])))
    teile.append("<dl>%s</dl>" % "".join("<dt>%s</dt><dd>%s</dd>" % x for x in f))
    if r.get("item") and str(r["item"])[:2] in ("i:", "p:"):
        teile.append("<p><a class='weiter' href='/item?s=%s'>Item-Seite →</a></p>" % e(r["item"]))
    return Html("".join(teile))


# ---------------------------------------------------------------------------
# Spalten je Reiter
# ---------------------------------------------------------------------------

def _spalten(reiter, ansicht):
    zustand = spalte("Zustand", "zustand", INFO_ZUSTAND)
    vorn = []
    if ansicht == "zeit":
        vorn = [spalte("Schritt", "zahl", "Reihenfolge im Zeitplan: zuerst der Schritt, der je Minute am meisten bringt.")]
    if ansicht == "besuch":
        return [spalte("Nr.", "zahl", "Reihenfolge des Besuchs: der Charakter, der am meisten bringt, zuerst; je Charakter der wertvollste Posten zuerst."),
                spalte("Charakter", "item"), spalte("Item", "item"), spalte("Menge", "zahl"), spalte("Preis", "geld", "Vorschlag je Stück. Unter die Grenze geht es nie.", geldart="genau"),
                spalte("Gebühr", "geld", "Einstellgebühr; kommt beim Verkauf zurück.", geldart="genau"), spalte("Erlös", "geld", "Erwartet nach Provision und Gebühren, ganzer Posten."),
                spalte("Händler", "geld", "Sicherer Erlös beim Händler, ganzer Posten."), spalte("Chance", "zahl", "Verkaufschance je Einstellung."),
                spalte("Potenzial", "geld", "Mehr als beim Händler, gewichtet mit der Verkaufschance. Das zählt für den Besuch."), zustand]
    if reiter == "kaufen":
        return vorn + [spalte("Aktion", "aktion"), spalte("Item", "item"), spalte("Markt", "geld", "Preis je Stück heute laut Einkaufszettel.", geldart="genau"),
                       spalte("Grenze", "geld", INFO_GRENZE, geldart="genau"), spalte("Menge", "zahl"), spalte("Einsatz", "geld", INFO_EINSATZ, geldart="genau"), spalte("Zweck", "text", INFO_ZWECK),
                       spalte("Preislage", "zustand", "Preis heute gegen die Mitte der letzten Tage: teuer, günstig oder üblich."), spalte("Frist", "text"), zustand]
    if reiter == "verkaufen":
        return vorn + [spalte("Aktion", "aktion"), spalte("Item", "item"), spalte("Charakter", "item"), spalte("Menge", "zahl"),
                       spalte("frei", "zahl", "Handelbar im Lager, ohne laufende Auktionen und ohne Reservierung."),
                       spalte("Einstand", "geld", "Was ein Stück dich gekostet hat (eigene Käufe laut Buchhaltung)."),
                       spalte("Markt", "geld", "Billigstes Angebot je Stück heute.", geldart="genau"),
                       spalte("ab", "geld", "Untergrenze je Stück beim Einstellen.", geldart="genau"),
                       spalte("Potenzial", "geld", INFO_POTENZIAL), spalte("Chance", "zahl", "Verkaufschance je Einstellung."), zustand]
    if reiter == "herstellen":
        return vorn + [spalte("Produkt", "item"), spalte("Menge", "zahl"), spalte("Kosten", "geld", "Zutaten roh verkauft plus Zukauf."),
                       spalte("Erlös", "geld", "Erlös des Produkts nach Provision und Gebühren."), spalte("Potenzial", "geld", INFO_POTENZIAL),
                       spalte("fehlt", "zahl", "Stück Zutaten, die noch zu kaufen sind."), spalte("Charakter", "item", "Wer das Rezept kann."),
                       spalte("Zweck", "text", INFO_ZWECK), zustand]
    if reiter == "pruefen":
        return vorn + [spalte("Item", "item"), spalte("Menge", "zahl"), spalte("Grenze", "geld", INFO_GRENZE, geldart="genau"),
                       spalte("Einsatz", "geld", INFO_EINSATZ, geldart="genau"),
                       spalte("Potenzial", "geld", INFO_POTENZIAL), spalte("Zweck", "text", INFO_ZWECK), zustand]
    return vorn + [spalte("Rang", "zahl"), spalte("Aktion", "aktion"), spalte("Item", "item"), spalte("Menge", "zahl"), spalte("Grenze", "geld", INFO_GRENZE, geldart="genau"),
                   spalte("Einsatz", "geld", INFO_EINSATZ, geldart="genau"), spalte("Potenzial", "geld", INFO_POTENZIAL), spalte("Zweck", "text", INFO_ZWECK),
                   spalte("Charakter", "item"), zustand]


RAID_WEG = "/raid_ausnahme"
INFO_RAID = ("Halten bis Raidstart: ein Raid-Verbrauchsgut, das zum Raidstart wahrscheinlich teurer wird. Ab dem Vorabend (21 Uhr, bei einem "
             "Termin mit Uhrzeit 23 Std. vor Beginn) heißt es wieder „einstellen“, mit 24 Std. Laufzeit über den Raidbeginn. Grund, Beleg und gebundenes Gold stehen unter ▸.")


def _im_reiter(r, aktionen):
    """Gehoert die Zeile in einen Reiter mit diesen Aktionen? "Halten bis Raidstart" steht bei Verkaufen (es ersetzt ein Einstellen)."""
    return aktionen is None or r["aktion"] in aktionen or ("einstellen" in aktionen and empfehlungen.ist_raid_halten(r))


def _raid_knopf(token, r, ausnahmen, reiter):
    """Der Knopf an der Zeile (S16): "trotzdem jetzt einstellen" bei "halten bis Raidstart", "wieder halten" bei einer Zeile "einstellen",
    fuer die Rob das gewaehlt hat. Ohne token (keine Eingabe moeglich) leer."""
    if token is None or not str(r.get("item") or "")[:2] in ("i:", "p:"):
        return ""
    if empfehlungen.ist_raid_halten(r):
        an, text = "1", "trotzdem jetzt einstellen"
    elif r["aktion"] == "einstellen" and r["item"] in (ausnahmen or {}):
        an, text = "0", "wieder halten"
    else:
        return ""
    return ("<form method='post' action='%s' class='raid-knopf'><input type='hidden' name='token' value='%s'><input type='hidden' name='item' value='%s'>"
            "<input type='hidden' name='an' value='%s'><input type='hidden' name='r' value='%s'><button>%s</button></form>") % (
        RAID_WEG, e(token), e(r["item"]), an, e(reiter or ""), e(text))


def raid_ausnahme(con, konfig, item, an, jetzt):
    """POST /raid_ausnahme (server.py): an = True setzt "trotzdem jetzt einstellen" fuer item (bis zum Ende des naechsten Raidtermins),
    sonst wird die Ausnahme geloescht. Danach rechnet die Engine die Entscheidungen neu, die fuer item sprechen, und speichert sie
    (sonst gaelte die alte bis zur naechsten Pruefung, bis zu einem Tag). Schreibende Verbindung. Gibt den Satz fuer die Seite zurueck;
    ValueError ohne kommenden Raidtermin."""
    from ..auswertung import engine
    from ..auswertung.engine import fall as fall_m, halte
    if an:
        t = fall_m.setze_raid_ausnahme(con, item, jetzt)
        satz = "Trotzdem jetzt einstellen: gilt bis zum Ende des Raidtermins am %s." % _tag_kurz(t.get("beginn"))
    else:
        fall_m.loesche_raid_ausnahme(con, item)
        satz = "Wieder halten bis Raidstart."
    neu = 0
    for kenn, d in (engine.offene(con, konfig, jetzt) or {}).items():
        e_def = d.get("einheit_def") or {}
        items = d.get("items_zustaendig") or (([e_def.get("produkt")] + [z for z, _ in e_def.get("zutaten") or []]) if e_def.get("art") == "kette"
                                              else [e_def.get("item")])
        if item not in items:
            continue
        x = engine.rechne(con, konfig, jetzt, dict(e_def, rolle=d.get("rolle") or "einheit"))
        if x is None:
            continue
        halte.speichere(con, halte.hysterese(x, halte.letzte(con, kenn)), jetzt)
        neu += 1
    return satz + ("" if neu else " Die Engine rechnet beim nächsten Lauf neu.")


def _aktion_wort(r):
    """Das Wort der Aktion, als reiner Text: <td class='a'>Kaufen</td> bleibt (Tests und Auswertungen lesen es so); das Symbol
    davor setzt das Skript der Seite aus demselben Symbolsatz (seiten.SKRIPT, SY). Nur wo die Zelle mehr traegt (Halten mit
    Info-Zeichen), setzt die Seite es selbst."""
    return AKTION_WORT.get(r["aktion"], r["aktion"])


def _zellen(reiter, ansicht, konfig, markt, r, z, status, einstand, nr=None, nr_info=None, knopf=""):
    wort = _aktion_wort(r)
    if empfehlungen.ist_raid_halten(r):
        wort = Html(symbol_wort("Halten", "aktion_halten") + info(INFO_RAID))
    if knopf:
        wort = Html((wort if isinstance(wort, Html) else e(wort)) + knopf)
    it = _item(konfig, r, markt)
    pot = z.get("potenzial") if isinstance(z.get("potenzial"), (int, float)) and z["potenzial"] > 0 else None
    zs = _zustand(r, status)
    vorn = []
    if ansicht == "zeit":
        vorn = [(Html(zahl(nr) + (info(nr_info) if nr_info else "")), nr) if nr else None]
    if ansicht == "besuch":
        return [nr, r.get("charakter"), it, r.get("menge"), z.get("preis"), z.get("gebuehr"), z.get("erloes"), z.get("haendler"), _chance(z.get("chance")),
                z.get("potenzial"), zs]
    if reiter == "kaufen":
        return vorn + [wort, it, z.get("markt"), _grenze(r), r.get("menge"), r.get("einsatz"), _zweck(r), _preislage(z),
                       (_tag_kurz(r["frist"]), r["frist"]) if r.get("frist") else None, zs]
    if reiter == "verkaufen":
        return vorn + [wort, it, r.get("charakter"), r.get("menge"), z.get("frei"), einstand, z.get("markt"),
                       r.get("grenze") if r["aktion"] == "einstellen" else None, pot, _chance(z.get("chance")), zs]
    if reiter == "herstellen":
        return vorn + [it, r.get("menge"), z.get("kosten"), z.get("erloes"), pot, z.get("fehlt"), r.get("charakter"), _zweck(r), zs]
    if reiter == "pruefen":
        return vorn + [it, r.get("menge"), _grenze(r), r.get("einsatz"), pot, _zweck(r), zs]
    return vorn + [r.get("rang"), wort, it, r.get("menge"), _grenze(r), r.get("einsatz"), pot, _zweck(r), r.get("charakter"), zs]


# ---------------------------------------------------------------------------
# Zeit: der Zeitplan als Filter (frueher /zeit "Aufgaben")
# ---------------------------------------------------------------------------

def _schritt_text(s, konfig):
    """Der eine Satz zu einem Schritt des Plans (Kurzinfo in der Spalte Schritt)."""
    kopf = "+%s in %s min, %s je Minute." % (geld(s["wert"]), _komma(s["minuten"]), geld(s["je_minute"]))
    if s["art"] == "ah":
        mehr = (" (die besten von %d)" % s["alle"]) if len(s["teile"]) < s.get("alle", len(s["teile"])) else ""
        return "Auktionshaus %s: %d Posten einstellen%s. %s Warum: erwartetes Mehr gegenüber dem Händler, nach Verkaufschance." % (
            _kurzname(s["charakter"]), len(s["teile"]), mehr, kopf)
    if s["art"] == "verarbeiten":
        wer = ", ".join(_kurzname(n) for n in s.get("kann") or []) or "Charakter mit dem Rezept"
        return "%s · %s: „%s“ %s-mal, ergibt %s × %s, danach einstellen. %s Warum: bringt mehr als der Direktverkauf der Zutaten; Herstellzeit geschätzt (%s Sekunden je Stück)." % (
            wer, s["beruf"], s["rezept"], zahl(s["mal"]), zahl(s["stueck"]), s["produkt"], kopf, _komma(konfig["besuch"]["sekunden_je_herstellung"]))
    return "Händler: %d Posten verkaufen. %s Warum: sicheres Gold; am AH brächten diese Posten nach der Regel nicht mehr." % (len(s["teile"]), kopf)


def _zeit_rest(con, konfig, jetzt, markt, p):
    """Was die alte Seite /zeit unter dem Plan zeigte, als Aufklappbereiche: nicht im Plan, Annahmen, was nicht mitgerechnet ist."""
    k = konfig["besuch"]
    t = []
    if p["draussen"]:
        zeilen = []
        for d in p["draussen"]:
            name = {"ah": "Auktionshaus " + _kurzname(d.get("charakter")), "verarbeiten": "„%s“" % d.get("rezept", ""), "haendler": "Händler"}[d["art"]]
            zeilen.append(zeile(name, d["grund"], d["wert"], (_komma(d["minuten"]), d["minuten"]) if d["minuten"] is not None else None))
        t.append(detail("Nicht im Plan (%d)" % len(p["draussen"]), tabelle([spalte("Schritt", "item"), spalte("Grund", "zustand"), spalte("Wert", "geld"), spalte("Minuten", "zahl")], zeilen)))
    annahmen = [("Charakter wechseln, Post holen, ins AH schauen", "%s Minuten je Gang ans AH" % _komma(k["minuten_wechsel"] + k["minuten_post"] + k["minuten_scan"]), "geschätzt"),
                ("Einen Posten einstellen", "%s Minuten" % _komma(k["minuten_je_einstellung"]), "geschätzt"),
                ("Ein Gang zum Händler", "%s Minuten" % _komma(k["minuten_haendler"]), "geschätzt"),
                ("Eine Herstellung", "%s Sekunden" % _komma(k["sekunden_je_herstellung"]), "geschätzt")]
    try:
        gemessen = addon_daten.besuchszeiten(con)
    except sqlite3.OperationalError:
        gemessen = None
    if gemessen:
        annahmen.append(("Vom Addon gemessen", "%s Minuten je Besuch" % _komma(gemessen["minuten_mitte"]),
                         "gemessen: Mitte von %d Besuchen%s; ohne Wege und Charakterwechsel" % (
                             gemessen["besuche"], (", %s Minuten je Einstellung" % _komma(gemessen["minuten_je_einstellung"])) if gemessen["minuten_je_einstellung"] else "")))
    t.append(detail("Womit gerechnet wird", Html(
        tabelle([spalte("Schritt", "item"), spalte("Zeit", "zustand"), spalte("Beleg", "zustand")], [zeile(a, b, c) for a, b, c in annahmen])
        + "<p>Geschätzt aus <code>einstellungen.toml</code>, Abschnitt <code>[besuch]</code>; dort änderst du die Zeiten. Jeder Plan füllt die Zeit der Reihe nach "
          "mit dem Schritt, der je Minute am meisten bringt; was unter %s je Minute bleibt, steht nicht im Plan. Gekauft wird nichts.</p>"
          "<p>Die drei Arten von Gold sind nicht dasselbe. Am Auktionshaus zählt das erwartete Mehr gegenüber dem Händler, gewichtet mit der Verkaufschance. "
          "Beim Verarbeiten zählt das Mehr gegenüber dem Direktverkauf der Zutaten. Beim Händler zählt der sichere Erlös. Die Reihenfolge nach Gold je Minute "
          "ist darum eine Faustregel. Ein Charakter kann nur einstellen, was er selbst bei sich hat; jeder Gang ans AH zählt seinen eigenen Wechsel.</p>"
        % e(geld(k["schwelle_kupfer_je_minute"])))))
    kasse = _teil("Raidkasse", raidkorb.raidkasse, con, konfig, markt, jetzt) if markt is not None else None
    raid = ("%d offene Raids; die Fehlmengen kosten heute %s%s. Das ist Eigenbedarf und bringt kein Gold; die Wege stehen im Raidkorb." % (
        kasse["raids"], geld(kasse["kupfer"]), ", teils geschätzt" if kasse["geschaetzt"] else "")) if kasse and kasse["raids"] else "Kein offener Raid im Raidkorb."
    nicht = [("Angeln und Mining", "Nicht bewertbar. Das Programm misst nicht, wie viel du in einer Minute sammelst; ohne diese Messung wäre jede Zahl geraten.", "/aktivitaeten"),
             ("Kaufen und teurer verkaufen", "Gesperrt, bis das Probekonto eine Signalart „grün“ zeigt. Bis dahin gibt es keine Kaufempfehlung.", "/probe"),
             ("Raidvorbereitung", raid, "/raidkorb"),
             ("Herstellen mit gekauften Zutaten", "Nur Auskunft unter Herstellen; ein Kauf von Zutaten ist ein Kauf wie jeder andere.", "/herstellen")]
    t.append(detail("Was hier nicht mitgerechnet ist", Html("<dl>%s</dl>" % "".join(
        "<dt><a href='%s'>%s</a></dt><dd>%s</dd>" % (e(h), e(a), e(b)) for a, b, h in nicht))))
    return "".join(t)


def _zeit_kacheln(p, konfig):
    k = konfig["besuch"]
    if not p["schritte"]:
        return kacheln([("Plan %d Minuten" % p["minuten"], "–", "nichts passt"), ("Schwelle", e(geld(k["schwelle_kupfer_je_minute"])), "je Minute")])
    arten = {"ah": "AH", "verarbeiten": "Herstellen", "haendler": "Händler"}
    return kacheln([("Plan %d Minuten" % p["minuten"], "+" + e(geld(p["wert"])), "geschätzt", "gruen"),
                    ("Gebraucht", "%s min" % e(_komma(p["gebraucht"])), "von %d Minuten" % p["minuten"]),
                    ("Je Minute", e(geld(p["je_minute"])), "Schwelle %s" % geld(k["schwelle_kupfer_je_minute"], "kurz")),
                    ("Schritte", zahl(len(p["schritte"])), " · ".join(arten[s["art"]] for s in p["schritte"]))])


# ---------------------------------------------------------------------------
# Besuch am AH (frueher /besuch)
# ---------------------------------------------------------------------------

def _besuch_kacheln(b):
    c = b["bester"]
    schwelle = "ab %s je Minute, %s je Besuch" % (geld(b["schwelle"], "kurz"), geld(b["mindestwert"], "kurz"))
    if c is None or not c["einstellungen"]:
        return kacheln([("Besuch lohnt sich", "NEIN", "nichts bringt am AH mehr als beim Händler"), ("Schwelle", e(geld(b["schwelle"])), schwelle)])
    minuten = max(1, round(c["minuten"]))
    return kacheln([("Besuch lohnt sich", "JA" if b["lohnt"] else "NEIN", "%s · %s" % (_kurzname(c["name"]), schwelle), "gruen" if b["lohnt"] else "gelb"),
                    ("Bringt", "+" + e(geld(c["wert"])), "mehr als beim Händler", "gruen" if b["lohnt"] else ""),
                    ("Dauert", "etwa %d min" % minuten, "%d Posten einstellen" % len(c["einstellungen"])),
                    ("Je Minute", e(geld(c["je_minute"])), "Schwelle %s" % geld(b["schwelle"], "kurz")),
                    ("Kasse", e(geld(c["gold"])), "%s für Gebühren nötig" % geld(c["gebuehren"], "kurz"))])


def _besuch_reihe(b):
    """Reihenfolge des Besuchs: {(item, charakter_kurz): nr}. Der Charakter, der am meisten bringt, zuerst."""
    aus, nr = {}, 0
    erst = b["bester"]["name"] if b.get("bester") else None
    for c in sorted(b["charaktere"], key=lambda c: (c["name"] != erst, -c["wert"], c["name"])):
        for x in list(c["einstellungen"]) + list(c["wartet"]):
            nr += 1
            aus.setdefault((x["item"], _kurzname(c["name"])), nr)
    return aus


def _besuch_rest(con, konfig, jetzt, b, markt):
    """Charaktere als Tabelle und der Alarm als Aufklappbereich (beides stand auf /besuch)."""
    try:
        n_kand = len(kandidaten.finde(markt, konfig, jetzt, papier.verkauft_bis(con, jetzt), papier.scans_bis(con, jetzt))["kandidaten"])
    except Exception:
        n_kand = None
    je_min = konfig["besuch"]["minuten_je_einstellung"]
    zeilen = []
    for c in sorted(b["charaktere"], key=lambda c: -c["wert"]):
        zeilen.append(zeile(_kurzname(c["name"]), len(c["einstellungen"]), c["wert"] if c["einstellungen"] else None,
                            (_komma(c["minuten"]), c["minuten"]) if c["einstellungen"] else None, c["je_minute"] if c["einstellungen"] else None,
                            len(c["wartet"]), c["post"], c["auktionen"], c["gold"], c["gebuehren"],
                            Html("<span class='t-gruen'>lohnt</span>") if c["lohnt"] else Html("<span class='leise'>nein</span>"),
                            (uhr(c["aufnahme"]), c["aufnahme"] or 0)))
    kand = ("Kandidaten zum Kaufen: %d im Probekonto; sie zählen hier nicht mit, solange keine Signalart „grün“ ist." % n_kand) if n_kand is not None else None
    t = [tabelle([spalte("Charakter", "item"), spalte("Posten", "zahl"), spalte("Bringt", "geld", "Mehr als beim Händler, nach Verkaufschance."),
                  spalte("Minuten", "zahl", "Wechsel, Post, Blick ins AH, je Posten %s Minuten (geschätzt)." % _komma(je_min)), spalte("je Minute", "geld"),
                  spalte("wartet", "zahl", "Posten, deren Einstellgebühr nicht mehr in das Gold des Charakters passt."), spalte("Post", "zahl", "Posten in der Post."),
                  spalte("Auktionen", "zahl", "Laufende Auktionen."), spalte("Kasse", "geld", "Gold bei sich."), spalte("Gebühren", "geld", "Für die Einstellgebühren nötig.", geldart="genau"),
                  spalte("lohnt", "zustand"), spalte("Stand", "text", "Lager, Post und Auktionen: letztes Ausloggen oder /reload dieses Charakters.")],
                 zeilen, titel="Charaktere", sortierbar=True, kopf_zusatz=info("Gezählt wird je Posten: Verkaufschance × (erwarteter Erlös am AH − sicherer Erlös beim "
                                                                                "Händler). Ein Charakter kann nur einstellen, was er selbst bei sich hat; darum steht jeder für sich. "
                                                                                + (kand or "")))]
    t.append(_teil("Alarm", _alarm, con, konfig, jetzt, b, ersatz="") or "")
    return "".join(t)


def _alarm(con, konfig, jetzt, b):
    a = konfig["alarm"]
    t = ["<p>Der Alarm ist <b>%s</b>. %s</p>" % (
        "eingeschaltet" if a["an"] else "ausgeschaltet",
        "Er meldet sich mit einem kurzen Ton und einer Windows-Benachrichtigung." if a["an"] else
        "Die Tabelle zeigt, wann er sich gemeldet hätte. Einschalten: in <code>einstellungen.toml</code> unter <code>[alarm]</code> <code>an = true</code> eintragen.")]
    t.append("<p>Bedingungen: der Besuch lohnt · Preisstand höchstens %d Minuten alt · neue Lage seit dem letzten Alarm (neues Item oder Wert um die Hälfte gestiegen) · "
             "mindestens %d Minuten Abstand · höchstens %d am Tag · Ruhezeiten: %s%s.</p>" % (
                 a["preis_hoechstens_minuten"], a["abstand_minuten"], a["hoechstens_je_tag"], e(", ".join(a["ruhezeiten"]) or "keine"),
                 " · nur wenn WoW läuft" if a["nur_wenn_wow_laeuft"] else ""))
    try:
        _, grund = alarm.pruefe(con, konfig, jetzt, b, laeuft_wow=lambda: True)
        t.append("<p>Im Augenblick: %s</p>" % e(grund if grund != "Alle Bedingungen erfüllt." else "Alle Bedingungen sind erfüllt; der Sammler trägt den Alarm binnen einer Minute ein."))
        letzte = alarm.letzte(con, 15)
    except sqlite3.OperationalError:
        letzte = []
        t.append("<p>Die Alarmtabelle gibt es noch nicht. Sie entsteht beim nächsten Start des Sammlers.</p>")
    t.append(("<ul>%s</ul>" % "".join("<li>%s · %s · %s</li>" % (uhr(z["zeit"]), "mit Ton" if z["laut"] else "stumm (ausgeschaltet)", e(z["text"])) for z in letzte))
             if letzte else "<p>Bisher kein Alarm.</p>")
    return detail("Alarm: %s" % ("an" if a["an"] else "aus"), Html("".join(t)))


# ---------------------------------------------------------------------------
# Reiter Alle bis Pruefen
# ---------------------------------------------------------------------------

def _einstaende(con, konfig, jetzt, markt, posten):
    aus = {}
    for p in positionen.liste(con, konfig, jetzt, markt, posten):
        if p["menge"]:
            aus[p["item"]] = p["einstand"] // p["menge"]
    return aus


def _charaktere(liste):
    namen = set()
    for r in liste:
        for n in str(r.get("charakter") or "").split(","):
            if n.strip():
                namen.add(n.strip())
    return sorted(namen)


def _passt(r, w, betrag):
    if w["z"] and r.get("zweck") != w["z"]:
        return False
    if w["c"] and w["c"] not in [n.strip() for n in str(r.get("charakter") or "").split(",")]:
        return False
    if w["m"] and not (isinstance(betrag, (int, float)) and betrag >= int(w["m"]) * G):
        return False
    return True


def _verdraengt(konfig, markt, weg, aktionen):
    weg = [r for r in weg if aktionen is None or r["aktion"] in aktionen]
    if not weg:
        return ""
    zeilen = []
    for r in weg:
        grund = str(r.get("verdraengt_durch") or "")
        kurz = grund.split(":")[0].strip() if ":" in grund else grund
        zeilen.append(zeile(_aktion_wort(r), _item(konfig, r, markt), r.get("menge"), _grenze(r),
                            ZWECK_WORT.get(r.get("zweck"), r.get("zweck")), Html(e(seiten.kuerze(kurz, 30)) + info(grund)), detail=_detail(r, {})))
    return detail("Verdrängt (%d)" % len(weg), tabelle(
        [spalte("Aktion", "aktion"), spalte("Item", "item"), spalte("Menge", "zahl"), spalte("Grenze", "geld", geldart="genau"), spalte("Zweck", "zustand"), spalte("Grund", "zustand", "Was vorging; der ganze Satz am Info-Zeichen.")],
        zeilen, titel="Diese Zeilen stehen nicht in der Liste"))


def _reiter_liste(con, konfig, jetzt, reiter, w, daten, zahlen, token=None):
    d = daten
    from ..auswertung.engine import fall as fall_m
    ausnahmen = fall_m.raid_ausnahmen(con, jetzt) if token is not None else {}
    liste, weg, toepfe = d.get("empfehlungen") or [], d.get("verdraengt") or [], d.get("toepfe") or {}
    lagerdaten = _teil("Lager", lager.lagerliste, con, konfig, jetzt)
    markt, posten = lagerdaten if lagerdaten else (None, [])
    stand = markt.zeit.get("min") if markt is not None else None
    einstand = (_teil("Einstand", _einstaende, con, konfig, jetzt, markt, posten, ersatz={}) or {}) if markt is not None else {}
    ansicht = "besuch" if w["v"] == "besuch" else ("zeit" if w["t"] else "")
    oben, unten = [], []
    reihe, schritt_info, b = {}, {}, None
    if ansicht and markt is not None:
        b = _teil("Besuch", besuch_m.bewerte, con, konfig, jetzt, posten, markt)
    if ansicht == "besuch":
        if b is not None:
            oben.append(_besuch_kacheln(b))
            reihe = {("einstellen",) + k: n for k, n in _besuch_reihe(b).items()}
            unten.append(_teil("Besuch", _besuch_rest, con, konfig, jetzt, b, markt, ersatz="") or "")
    elif ansicht == "zeit":
        rezepte = _teil("Herstellen", lager.herstellen, con, konfig, markt, ersatz=[]) if markt is not None else []
        p = None
        if b is not None:
            bausteine = zeitplan.bloecke(konfig, b, posten, rezepte or [])
            p = zeitplan.plan(bausteine, int(w["t"]), konfig["besuch"]["schwelle_kupfer_je_minute"])
        if p is not None:
            oben.append(_zeit_kacheln(p, konfig))
            reihe = zeitplan.zuordnung(p)
            schritt_info = {nr: _schritt_text(s, konfig) for nr, s in enumerate(p["schritte"], 1)}
            unten.append(_teil("Zeit", _zeit_rest, con, konfig, jetzt, markt, p, ersatz="") or "")
    aktionen = ("einstellen",) if ansicht == "besuch" else AKTIONEN.get(reiter)
    zeilen = []
    for r in liste:
        if not (_im_reiter(r, aktionen) if ansicht != "besuch" else r["aktion"] in aktionen):
            continue
        z = zahlen.get(r["kennung"]) or {}
        if not _passt(r, w, _betrag(r, z)):
            continue
        nr = None
        if ansicht == "besuch":
            nr = reihe.get(("einstellen", r["item"], r.get("charakter")))
        elif ansicht == "zeit":
            nr = reihe.get((r["aktion"], r["item"], r.get("charakter") if r["aktion"] == "einstellen" else None))
            if nr is None or (r["aktion"] == "herstellen" and r.get("quelle") != "lager"):
                continue
        status = _status(con, konfig, jetzt, r)
        if w["a"] and status is not None:
            continue
        knopf = _raid_knopf(token, r, ausnahmen, reiter) if not ansicht and status is None else ""
        zellen = _zellen(reiter, ansicht, konfig, markt, r, z, status, einstand.get(r["item"]), nr, schritt_info.get(nr), knopf)
        zeilen.append(((nr if nr is not None else 10 ** 6, r["rang"]), zeile(*zellen, detail=_detail(r, z, einstand.get(r["item"])), leise=status is not None)))
    if ansicht:
        zeilen.sort(key=lambda x: x[0])
    zeilen = [x[1] for x in zeilen]
    # Kopfzeile: Titel, Datenstand, eine Frist, Datenlage
    titel = {"besuch": "Besuch am AH", "zeit": "Plan für %s Minuten" % w["t"]}.get(ansicht) or dict(REITER).get(reiter, "Alle")
    zusatz = []
    fristen = {r["frist"] for r in liste if r.get("frist") and r["aktion"] in ("kaufen", "farmen") and (aktionen is None or r["aktion"] in aktionen)}
    if len(fristen) == 1:
        zusatz.append("<span class='stand'>Frist Versorgung %s</span>" % e(_tag_kurz(next(iter(fristen)))))
    if d.get("fehler"):
        zusatz.append(info(Html("<br>".join(e(f) for f in d["fehler"])), "Datenlage unvollständig"))
    leer_text = {"besuch": "Kein Posten, der am AH mehr brächte als beim Händler.",
                 "zeit": "In dieser Zeit bringt kein Schritt aus diesem Reiter genug je Minute. Weiterspielen."}.get(ansicht) or (
        "Keine Zeile passt zu diesen Filtern." if any(w[k] for k in ("z", "c", "m", "a")) else "Nichts zu tun. Keine Quelle empfiehlt gerade etwas.")
    t = list(oben)
    t.append(tabelle(_spalten(reiter, ansicht), zeilen, titel=titel, stand=datenstand("Marktstand", stand, jetzt) if stand else None,
                     leer_text=leer_text, sortierbar=True, filterbar=True, kennung="handeln", kopf_zusatz=Html(" ".join(zusatz)) if zusatz else None))
    v, h = toepfe.get("versorgung") or {}, toepfe.get("handel") or {}
    quellen = sorted({r["quelle"] for r in liste})
    zeile_unten = ["<span>Gold dafür: Versorgung %s eingeplant%s</span>" % (e(geld(v.get("einsatz") or 0)), "" if d.get("ohne_handel") else
                                                                       " · Handel %s von %s" % (e(geld(h.get("einsatz") or 0)), e(geld(h.get("grenze")))))] if (v or h) else []
    zeile_unten.append("<span>%s Zeilen · erzeugt %s</span>%s" % (zahl(len(liste)), uhr(d.get("erzeugt") or jetzt),
                                                                  info("Quellen: %s." % ", ".join(QUELLE_WORT.get(q, q) for q in quellen)) if quellen else ""))
    t.append("<p class='unter-tabelle'>%s</p>" % " · ".join(zeile_unten))
    t.extend(unten)
    t.append(_verdraengt(konfig, markt, weg, aktionen))
    return "".join(t)


# ---------------------------------------------------------------------------
# Reiter Chancen (frueher /chancen)
# ---------------------------------------------------------------------------

ERGEBNIS = {"lohnt": ("lohnt", "t-gruen"), "lohnt_nicht": ("lohnt nicht", "leise"), "nebensache": ("lohnt nicht", "leise")}
ART_KURZ = {"haendler": "Händlerwert", "breit": "Marktbreit", "duenn": "Einzelangebote"}
BERUF_NAME = dict(berufleveln.BERUF_WORT, **{"cooking": "Kochen", "blacksmithing": "Schmieden", "alchemy": "Alchemie", "first aid": "Erste Hilfe"})
INFO_ZEITRAUM = "Wie lange der Verkauf dieser Menge dauert, geschätzt aus den Verkäufen je Tag laut Anbieter (enthält Abbrüche und Umlisten)."


def _ergebnis(urteil, satz):
    wort, klasse = ERGEBNIS.get(urteil, ("prüfen", "t-gelb"))
    return Html("<span class='%s'>%s</span>%s" % (klasse, e(wort), info(satz) if satz else ""))


def _zeitraum(menge, je_tag):
    if not menge or not je_tag:
        return None
    tage = menge / je_tag
    if tage < 1:
        return ("< 1 Tag", tage)
    n = int(math.ceil(tage - 1e-9))
    return ("%d Tag%s" % (n, "" if n == 1 else "e"), tage)


def _herkunft(text, alt=False):
    """Herkunft einer Zahl: kurz in der Zelle, der volle Text am Info-Zeichen."""
    return Html(e(seiten.kuerze(text, 28)) + info(text) + ((" " + beleg("veraltet", "erneut prüfen")) if alt else ""))


def _plus_link(s, menge):
    from .listenseiten import plus_link
    return plus_link(s, menge)


def _ware(konfig, tex, item_id, name, menge=None):
    textur, q = tex.get(item_id, (None, None))
    return item(konfig, "i:%d" % item_id, name, q, textur)


def _belege_text(c):
    return ", ".join("%s %s" % (a, ("%.1f" % b) if isinstance(b, float) else b) for a, b in (c.get("beleg") or {}).items() if a != "orderbuch_alt")


def _tabelle_marktchancen(konfig, d, tex, jetzt):
    gl = (d.get("faelle") or {}).get("gelegenheit") or {}
    if not d.get("geprueft", gl.get("geprueft")):
        return tabelle([("Item", "item")], [], titel="Marktchancen", leer_text="Die Ankerprüfung des Markts ist nicht bestanden: keine Hinweise aus diesen Daten.")
    zeilen = []
    for c in d.get("chancen") or []:
        alt = (c.get("beleg") or {}).get("orderbuch_alt")
        tiefe = ("aus dem Orderbuch" if (c.get("beleg") or {}).get("orderbuch") else
                 "erneut prüfen – das Orderbuch ist älter als der Marktstand, die Menge ist eine Schätzung" if alt else
                 "unbekannt – die Menge ist aus dem 10. Perzentil geschätzt; erst der Scan am AH zeigt, was wirklich dasteht")
        rechnung = ("<p>%s (%s): %s.</p><ul><li>Menge %s Stück, Kaufgrenze %s je Stück, zusammen höchstens %s, Einsatz nach heutigem Stand %s, erwarteter Überschuss %s.</li>"
                    "<li>Absatz: %s.</li><li>Nächste Handlung: %s.</li><li>Grund zu verwerfen: %s.</li><li>Belege (Stand %s): %s.</li><li>Markttiefe: %s.</li></ul>"
                    "<p><a class='weiter' href='/item?s=i:%d&amp;n=%d'>Item-Seite mit Preisstufen für diese Menge →</a> %s</p>") % (
            e(c["name"]), e(importbericht.ART_NAME.get(c["art"], c["art"])), e(c["grund"]), zahl(c["menge"]), e(geld(c["kaufgrenze"], "genau")), e(geld(c["gesamt"], "genau")),
            e(geld(c["einsatz"], "genau")), e(geld(c["gold"])), e(c["absatz"]), e(c["handlung"]), e(c["verwerfen"]), uhr(c.get("zeit")), e(_belege_text(c)), e(tiefe),
            c["item_id"], c["menge"], _plus_link("i:%d" % c["item_id"], c["menge"]))
        je_tag = (c.get("beleg") or {}).get("verkaeufe_je_tag")
        zielerloes = (c["einsatz"] + c["gold"]) if c.get("einsatz") is not None and c.get("gold") is not None else None
        zeilen.append(zeile(_ware(konfig, tex, c["item_id"], c["name"]), Html(e(ART_KURZ.get(c["art"], c["art"])) + info(c["grund"])), c["menge"],
                            c.get("einsatz"), zielerloes, c.get("gold"),
                            _ergebnis("pruefen", "Kauf zum Weiterverkaufen: erst am AH prüfen. " + c["handlung"] + "."),
                            beleg("veraltet", "Orderbuch älter als der Marktstand: erneut prüfen.") if alt else beleg("geschätzt"),
                            _zeitraum(c["menge"], je_tag), detail=Html(rechnung)))
    kopf = "%s nach den Regeln; keine ist eine Kaufempfehlung ohne Prüfung." % zahl(d.get("chancen_gesamt", 0))
    if gl.get("verworfen"):
        kopf += " Von %d Kandidaten verworfen: %s." % (gl.get("anzahl") or 0, "; ".join("%d × %s" % (n, g) for g, n in gl["verworfen"].items()))
    if gl.get("alt"):
        kopf += " Der Marktstand ist älter als 2,5 Stunden."
    return tabelle([spalte("Item", "item"), spalte("Art", "text", "Händlerwert: unter dem Händlerpreis. Marktbreit: der ganze Markt unter Marktwert. "
                                                                  "Einzelangebote: einzelne billige Angebote."),
                    spalte("Menge", "zahl"), spalte("Einsatz", "geld", "Einsatz nach heutigem Stand.", geldart="genau"), spalte("Zielerlös", "geld", "Einsatz plus erwarteter Überschuss."),
                    spalte("Potenzial", "geld", "Erwarteter Überschuss; geschätzt, kein Gewinn."), spalte("Ergebnis", "zustand", "Käufe zum Weiterverkaufen sind immer „prüfen“."),
                    spalte("Beleg", "zustand"), spalte("Zeitraum", "text", INFO_ZEITRAUM)],
                   zeilen, titel="Marktchancen", stand=datenstand("Marktstand", (d.get("chancen") or [{}])[0].get("zeit"), jetzt) if d.get("chancen") else None,
                   leer_text="Verzicht: Keine Ware übersteht die Regeln.", sortierbar=True, kennung="chancen", kopf_zusatz=info(kopf))


def _einkauf_tabelle(konfig, x, tex):
    zeilen = []
    for z in x["teile"]:
        woher = [w for w in (("%s vom AH" % zahl(z["ah_stueck"])) if z["ah_stueck"] else "", ("%s beim Händler" % zahl(z["haendler_stueck"])) if z["haendler_stueck"] else "",
                             ("%s fehlen" % zahl(z["rest"])) if z["rest"] else "") if w]
        zeilen.append(zeile(_ware(konfig, tex, z["item_id"], z["name"]), z["menge"], z["kupfer"], (z["grenzpreis"] or z["p10"]) if z["ah_stueck"] else None,
                            Html(e(" · ".join(woher)) + (" " + beleg("geschätzt", "Menge geschätzt, am AH prüfen.") if z["geschaetzt"] else "")),
                            _herkunft(z["text"] + ((", Stand " + uhr(z["zeit"])) if z["zeit"] else ""))))
    return tabelle([spalte("Zutat", "item"), spalte("Stück", "zahl"), spalte("zusammen", "geld", geldart="genau"), spalte("AH bis Stückpreis", "geld", geldart="genau"), spalte("woher", "zustand"), spalte("Herkunft", "zustand")],
                   zeilen, titel="Einkauf für %s Herstellungen" % zahl(max(1, x["n"])))


def _investition_detail(konfig, x, tex):
    p = x["produkt"]
    t = ["<p>%s</p>" % e(x["satz"])]
    t.append(_einkauf_tabelle(konfig, x, tex))
    if x["einstand"] is not None:
        grenze = {"budget": "das Budget", "orderbuch": "das Angebot am AH", "absatz": "den vorsichtigen Absatz (höchstens %s Stück)" % zahl(x["hoechstens"])}.get(x["begrenzt_durch"], x["begrenzt_durch"])
        t.append("<p>Einstand %s je Stück · verkaufen für mindestens %s · billigstes Angebot heute %s%s · gelistet %s Stück in %s Auktionen. Die Stückzahl ist begrenzt durch %s.</p>" % (
            e(geld(x["einstand"])), e(geld(x["mindestpreis"], "genau")), e(geld(p.get("min"), "genau")) if p.get("min") else "–",
            (" · mit dem Median deiner eigenen Verkäufe (%s): %s" % (e(geld(x["verkauf"]["median"])), e(geld(x["ueberschuss_eigen"])))) if x["ueberschuss_eigen"] is not None else "",
            zahl(x["gelistet"] or 0), zahl(x["auktionen"] or 0), e(grenze)))
    if x.get("bilanz"):
        t.append("<p>%s</p>" % e(x["bilanz"]["text"]))
    risiko = ("Bleibt alles liegen, bringt der Händler %s je Stück; verloren wären dann höchstens %s. Die Einstellgebühr für 24 Stunden (%s) ist nur bei Ablauf weg.<br>" % (
        e(geld(p.get("H"))), e(geld(x["verlust_hoechstens"])), e(geld(x["gebuehr"], "genau")))) if x["verlust_hoechstens"] is not None else ""
    if x.get("ablauf") and importbericht.ablauf_text(x["ablauf"]):
        risiko += e(importbericht.ablauf_text(x["ablauf"])) + "<br>"
    absatz = ("Geschätzte Verkäufe je Tag: %.0f%s.<br>" % (x["absatz"], " (unsicher: mehr als das Dreifache des Bestands, Umlisten zählt mit)" if x["absatz_unsicher"] else "")) if x["absatz"] else ""
    kopf = "%s · %s%s" % (e(BERUF_NAME.get((x["beruf"] or "").lower(), x["beruf"] or "Beruf unbekannt")),
                          ("%s kann das Rezept" % e(", ".join(x["kann"]))) if x["kann"] else "kein eigener Charakter kann das Rezept",
                          {"gewaehlt": " · im Budget", "wartet": " · wartet auf freie Kasse"}.get(x["status"], ""))
    t.append("<p>%s<br>%s%s%s%s</p>" % (kopf, risiko, absatz, marktseiten._wochentage_html(x.get("wochentag"), x["tage"]), marktseiten._danach_html(x.get("danach"))))
    return Html("".join(t))


def _tabelle_investition(konfig, inv, tex, jetzt):
    if not inv:
        return tabelle([("Item", "item")], [], titel="Investitionsdurchlauf", leer_text="Kein Investitionsdurchlauf: keine Rezepte in [investition] und keine eigenen Rezepte.")
    zeilen = []
    for x in inv["rezepte"]:
        if x["urteil"] == "unbekannt" or not x.get("produkt"):
            zeilen.append(zeile(x["rezept"], None, None, None, None, _ergebnis(x["urteil"], x.get("satz") or investition.URTEIL.get(x["urteil"])), beleg("keine Daten"),
                                None, detail=Html("<p>%s</p>" % e(x.get("satz") or ""))))
            continue
        p = x["produkt"]
        um = x["ueberschuss_markt"]
        status = {"gewaehlt": " Im Budget.", "wartet": " Wartet auf freie Kasse."}.get(x["status"], "")
        wer = "" if x["kann"] else " Kein eigener Charakter kann das Rezept."
        zeilen.append(zeile(_ware(konfig, tex, p["item_id"], p["name"]), x["stueck"] or None, x["kosten"] if x["n"] else None,
                            (x["kosten"] + um) if um is not None and x["n"] else None, um,
                            _ergebnis(x["urteil"], investition.URTEIL.get(x["urteil"], x["urteil"]) + "." + status + wer),
                            beleg("veraltet") if x.get("alt") else (beleg("gemessen", "Mit dem Median deiner eigenen Verkäufe gegengerechnet.") if x["ueberschuss_eigen"] is not None else beleg("geschätzt")),
                            _zeitraum(x["stueck"], x.get("absatz")), detail=_investition_detail(konfig, x, tex)))
    # S20/S21: kein festes Handelsbudget mehr; gerechnet wird mit dem Verfuegbaren (Gold aller Charaktere minus eiserne Reserve)
    if inv.get("verfuegbar") == 0 and inv.get("gold") is None and inv.get("budget_herkunft") == "verfuegbar":
        # ohne Goldstand ist das Verfuegbare 0: die Zeile sagt warum, statt "Verfügbar 0" ohne Erklaerung (wie listenseiten._bv_gold_satz)
        stand = "Goldstand unbekannt (noch kein Goldstand eines Charakters): darum keine Zukäufe vorgeschlagen · eiserne Reserve %s" % geld(inv.get("reserve") or 0)
    elif inv.get("verfuegbar") is not None:
        stand ="Verfügbar %s (Gold minus eiserne Reserve %s) · zugeteilt %s · frei %s" % (
            geld(inv["verfuegbar"]), geld(inv.get("reserve") or 0), geld(inv["gebunden"]), geld(inv["frei"]))
    else:
        stand = "Budget %s · zugeteilt %s · frei %s" % (geld(inv["budget"]), geld(inv["gebunden"]), geld(inv["frei"]))
    t = [tabelle([spalte("Item", "item"), spalte("Menge", "zahl", "Stück des Produkts."), spalte("Einsatz", "geld", "Einkauf der Zutaten für ein leeres Inventar."),
                  spalte("Zielerlös", "geld", "Erlös zum heutigen billigsten Angebot minus 1 Kupfer, nach Provision."),
                  spalte("Potenzial", "geld", "Überschuss mit dem heutigen Angebotspreis; geschätzt, kein Gewinn."), spalte("Ergebnis", "zustand", "lohnt, lohnt nicht oder prüfen; der Satz am Info-Zeichen."),
                  spalte("Beleg", "zustand"), spalte("Zeitraum", "text", INFO_ZEITRAUM)],
                 zeilen, titel="Investitionsdurchlauf", stand=stand, sortierbar=True, kennung="investition",
                 kopf_zusatz=info("Gerechnet für ein leeres Inventar, je Rezept für sich. Das Programm kauft nichts: Jede Zeile ist eine Rechnung, die du am AH prüfst."
                                  + (" Der Marktstand ist älter als 2,5 Stunden." if inv.get("alt") else "")))]
    t.append(detail("Womit gerechnet wurde", Html(marktseiten._investition_kopf(inv))))
    return "".join(t)


def _schmied_detail(konfig, x, tex):
    zeilen = []
    for zt in x["zutaten"]:
        k = zt["kauf"]
        selbst = ("%s: %s, spart %s" % (zt["selbst"]["rezept"], geld(zt["selbst"]["kupfer"]), geld(zt["selbst"]["spart"]))) if zt.get("selbst") and zt["selbst"]["spart"] > 0 else None
        zeilen.append(zeile(_ware(konfig, tex, zt["item_id"], zt["name"]), zt["bedarf"], zt["habe"], zt["fehlt"], k["kupfer"],
                            _herkunft(k["text"] + ((", Stand " + uhr(k["zeit"])) if k.get("zeit") else ""), k.get("alt")),
                            _herkunft(selbst) if selbst else None))
    p = x["produkt"]
    v = x["verkauf"]
    t = [tabelle([spalte("Zutat", "item"), spalte("Bedarf", "zahl"), spalte("im Lager frei", "zahl"), spalte("Zukauf", "zahl"), spalte("Kosten des Zukaufs", "geld"),
                  spalte("Herkunft", "zustand"), spalte("Vorstufe selbst", "zustand")], zeilen, titel="%s (%d Herstellung)" % (x["rezept"], x["stueck"]))]
    t.append("<ul><li>Zukauf zusammen: %s. Eigene Zutaten roh verkauft brächten: %s (10. Perzentil minus 5 %% Provision).</li>" % (e(geld(x["zukauf"])), e(geld(x["roh"]))))
    t.append("<li>Erlös netto für %d Stück: eigener Verkauf (Median aus %d Stück laut TSM, zuletzt %s) %s · fremde Marktbeobachtung (billigstes Angebot minus 1 Kupfer, Stand %s) %s · "
             "Modell (Marktwert des Anbieters) %s.</li>" % (x["stueck"], v.get("stueck") or 0, uhr(v.get("zuletzt")), e(geld(x["erloes"]["eigen"])), uhr(x["zeit"]),
                                                            e(geld(x["erloes"]["markt"])), e(geld(x["erloes"]["modell"]))))
    t.append("<li>Vorteil des Herstellens gegenüber Rohverkauf: mit dem heutigen Angebotspreis %s · mit dem Median deiner eigenen Verkäufe %s.</li>" % (
        e(geld(x["vorteil_markt"])), e(geld(x["vorteil_eigen"]))))
    t.append("<li>Urteil: %s%s.</li>" % (e(importbericht.URTEIL.get(x["urteil"], x["urteil"])), e((" – es fehlen %s" % ", ".join(x["fehlend"])) if x["fehlend"] else "")))
    t.append("<li>Risiko: Einstellgebühr %s für 24 Stunden, verloren bei Ablauf. Am AH gelistet: %s Stück in %s Auktionen; geschätzte Verkäufe je Tag %s.</li>" % (
        e(geld(x["gebuehr"], "genau")), zahl(p.get("menge")), zahl(p.get("auktionen")), ("%.0f" % x["absatz"]) if x["absatz"] else "–"))
    if importbericht.ablauf_text(x.get("ablauf")):
        t.append("<li>%s</li>" % e(importbericht.ablauf_text(x["ablauf"])))
    t.append("<li>%s</li></ul>" % e(("Offen: " + "; ".join(x["offen"])) if x["offen"] else "Alle Zutaten sind gedeckt."))
    return Html("".join(t))


def _tabelle_schmied(konfig, faelle, tex, jetzt, schmied=True):
    zeilen = []
    for x in faelle or []:
        p = x["produkt"]
        satz = importbericht.URTEIL.get(x["urteil"], x["urteil"]) + ((" – es fehlen %s" % ", ".join(x["fehlend"])) if x["fehlend"] else "")
        eigen = (x.get("verkauf") or {}).get("stueck") or 0
        zeilen.append(zeile(_ware(konfig, tex, p["item_id"], p["name"]), x["stueck"], x["zukauf"], x["erloes"]["markt"], x["vorteil_markt"],
                            _ergebnis(x["urteil"], satz),
                            beleg("veraltet") if x.get("alt") else (beleg("gemessen", "Mit %d eigenen Verkäufen gegengerechnet." % eigen) if x.get("vorteil_eigen") is not None else beleg("geschätzt")),
                            _zeitraum(x["stueck"], x.get("absatz")), detail=_schmied_detail(konfig, x, tex)))
    return tabelle([spalte("Item", "item"), spalte("Menge", "zahl"), spalte("Einsatz", "geld", "Zukauf der fehlenden Zutaten."),
                    spalte("Zielerlös", "geld", "Erlös netto zum heutigen billigsten Angebot minus 1 Kupfer."),
                    spalte("Potenzial", "geld", "Vorteil gegenüber dem Rohverkauf der eigenen Zutaten, mit dem heutigen Angebotspreis; geschätzt, kein Gewinn."),
                    spalte("Ergebnis", "zustand"), spalte("Beleg", "zustand"), spalte("Zeitraum", "text", INFO_ZEITRAUM)],
                   zeilen, titel="Schmieden gegen Rohverkauf" if schmied else "Herstellen gegen Rohverkauf", sortierbar=True, kennung="schmiede",
                   leer_text="Kein Schmiederezept in der Startliste." if schmied else "Kein Rezept der eigenen Berufe in der Startliste.")


def _raidkorb_detail(konfig, korb, tex):
    if not korb:
        return ""
    zeilen = [zeile(_ware(konfig, tex, zt["item_id"], zt["name"]), zt["soll"], zt["habe"], zt["fehlt"], zt["kauf"]["kupfer"],
                    _herkunft(zt["kauf"]["text"] + ((", Stand " + uhr(zt["kauf"]["zeit"])) if zt["kauf"].get("zeit") else ""), zt["kauf"].get("alt")))
              for zt in korb["zeilen"]]
    t = ["<p>Korb: %s.</p>" % e(korb["herkunft"]),
         tabelle([spalte("Ware", "item"), spalte("Soll", "zahl"), spalte("Bestand", "zahl"), spalte("Einkaufsmenge", "zahl"), spalte("Kosten heute", "geld", geldart="genau"), spalte("Herkunft", "zustand")], zeilen),
         "<p>Einkauf heute zusammen: %s%s.</p>" % (e(geld(korb["einkauf"])), e((" · offen: " + "; ".join(korb["offen"])) if korb.get("offen") else ""))]
    if korb.get("guenstig"):
        t.append("<p>Der ganze Korb (volle Sollmengen, 10. Perzentil) kostet heute %s. Über %d Marktstände an %d Tagen: Median %s, am günstigsten %s am %s, am teuersten %s am %s. "
                 "Heute liegt er über %d %% der beobachteten Stände. Das ist eine Preisersparnis beim Eigenbedarf und kein Handelsgewinn.</p>" % (
                     e(geld(korb["soll_wert"])), korb["punkte"], korb["tage"], e(geld(korb["median"])), e(geld(korb["guenstig"]["kupfer"])), uhr(korb["guenstig"]["zeit"]),
                     e(geld(korb["teuer"]["kupfer"])), uhr(korb["teuer"]["zeit"]), round(100 * korb["rang"])))
    return detail("Raidkorb: Einkauf heute %s (Eigenbedarf, kein Handel)" % geld(korb["einkauf"]), Html("".join(t)))


def _pruefliste_detail(konfig, liste, tex):
    if not liste:
        return ""
    zeilen = [zeile(_ware(konfig, tex, p["item_id"], p["name"]), p["menge"], p["grenze"], p.get("gesamt"), Html(e(seiten.kuerze(p["wofuer"], 28)) + info(p["wofuer"])),
                    Html(e(seiten.kuerze(p["hinweis"], 28)) + info(p["hinweis"])),
                    Html("<a href='/item?s=i:%d&amp;n=%d'>Preisstufen</a>" % (p["item_id"], p["menge"]))) for p in liste]
    return detail("Prüfliste für den nächsten AH-Besuch (%d)" % len(liste), Html(
        tabelle([spalte("Item", "item"), spalte("Menge", "zahl"), spalte("bis Stückpreis", "geld", geldart="genau"), spalte("zusammen höchstens", "geld", geldart="genau"), spalte("wofür", "zustand"), spalte("Hinweis", "zustand"), spalte("Item-Seite", "zustand")],
                zeilen)
        + "<p>Am AH zählt, was der Scan mit GROB zeigt: Stehen dort andere Preise, gilt der Gesamteinsatz, und die Menge wird kleiner.</p>"))


def _reiter_chancen(con, konfig, jetzt):
    m = marktdaten.markt(con, konfig)
    t = [marktseiten.stand_hinweis(con, konfig, jetzt, m)]
    schmied = marktdaten.nur_schmieden(marktdaten.herstellberufe(con, konfig))
    if m is None or marktdaten.letzter_stand(con, m) is None:
        t.append(leer("Noch keine öffentlichen Marktdaten: Marktchancen, Investition und %s brauchen einen Marktstand." % ("Schmiede" if schmied else "Herstellung")))
        return "".join(t)
    d = importbericht.baue(con, konfig, jetzt)
    tex = marktseiten._texturen(con)
    f = d.get("faelle") or {}
    t.append(_teil("Marktchancen", _tabelle_marktchancen, konfig, d, tex, jetzt, ersatz="") or "")
    t.append(_teil("Investition", _tabelle_investition, konfig, d.get("investition"), tex, jetzt, ersatz="") or "")
    t.append(_teil("Schmiede" if schmied else "Herstellung", _tabelle_schmied, konfig, f.get("schmied"), tex, jetzt, schmied, ersatz="") or "")
    t.append(_teil("Raidkorb", _raidkorb_detail, konfig, f.get("raidkorb"), tex, ersatz="") or "")
    t.append(_teil("Prüfliste", _pruefliste_detail, konfig, d.get("pruefliste"), tex, ersatz="") or "")
    text = importbericht.bericht_md(d, seite=True)
    start = text.find("## Fall 1")
    t.append(detail("Ganzer Marktbericht", Html(marktseiten._md(text[start:] if start >= 0 else text)
                                               + "<p>%s · Derselbe Inhalt liegt als <code>berichte\\Marktbericht.md</code> und <code>marktbericht.json</code> für eine Gegenlesung "
                                                 "bereit (<code>python -m handel import bericht</code>). Gesendet wird nichts.</p>" % e(marktseiten.QUELLE))))
    return "".join(t)


# ---------------------------------------------------------------------------
# Die Seite
# ---------------------------------------------------------------------------

def _ohne_handel(d):
    """Die Empfehlungen ohne den Handelsteil (begruessung.handelszeile) und ohne den Handelstopf: fuer die Wahl "nur Ordnung"."""
    return dict(d, empfehlungen=[r for r in d.get("empfehlungen") or [] if not begruessung.handelszeile(r)],
                verdraengt=[r for r in d.get("verdraengt") or [] if not begruessung.handelszeile(r)],
                toepfe={k: v for k, v in (d.get("toepfe") or {}).items() if k != "handel"}, ohne_handel=True)


def seite_handeln(con, konfig, jetzt, token=None, reiter="", q=None, daten=None):
    """Die Arbeitsansicht Handeln. reiter: alle, kaufen, verkaufen, herstellen, pruefen, chancen (Unbekanntes: alle).
    q: erste Werte der Adresse (z, c, a, t, m, v). daten: (liste, zahlen) wie empfehlungen.liste_mit_zahlen, sonst hier gerechnet.
    Bei der Wahl "nur Ordnung" (begruessung.zeigt) fehlen die Reiter Kaufen, Herstellen und Chancen und in den uebrigen die Zeilen des
    Handelsteils; direkt aufgerufen zeigt ein ausgeblendeter Reiter alles wie bisher, mit dem Hinweis oben."""
    reiter = reiter if reiter in dict(REITER) else "alle"
    handel = begruessung.zeigt(konfig, con, "handel")
    if daten is None:
        daten = _teil("Empfehlungen", empfehlungen.liste_mit_zahlen, con, konfig, jetzt, ersatz=None)
    if daten is None:
        d, zahlen = dict(fehler=["Die Empfehlungen ließen sich nicht berechnen; Einzelheiten stehen im Protokoll."], empfehlungen=[], verdraengt=[], toepfe={}, erzeugt=jetzt), {}
    else:
        d, zahlen = daten
    if not handel and reiter not in HANDEL_REITER:
        d = _ohne_handel(d)
    liste = d.get("empfehlungen") or []
    charaktere = _charaktere(liste)
    w = _wahl(q, charaktere)
    if w["v"] == "besuch":
        reiter = "verkaufen"                          # der Besuch ist eine Ansicht des Reiters Verkaufen
    anzahl = {k: len([r for r in liste if _im_reiter(r, a)]) for k, a in AKTIONEN.items()}
    eintraege = [(k, Html(e(titel) + ((" <span class='leise'>%s</span>" % zahl(anzahl[k])) if k in anzahl and anzahl[k] else "")),
                  _adresse(k, w if k != "chancen" else dict(z="", c="", a="", t="", m="", v=""))) for k, titel in REITER
                 if handel or k not in HANDEL_REITER or k == reiter]
    t = ["<h1>Handeln%s</h1>" % info(HINWEIS), reiterleiste(eintraege, reiter)]
    if not handel and reiter in HANDEL_REITER:
        t.append(seiten.ausgeblendet_hinweis())
    if (q or {}).get("meldung"):                        # Antwort auf den Knopf an einer Zeile (POST /raid_ausnahme)
        t.append("<p class='leise'>%s</p>" % e(q["meldung"]))
    if reiter == "chancen":
        t.append(_teil("Chancen", _reiter_chancen, con, konfig, jetzt, ersatz=leer("Die Chancen ließen sich nicht berechnen; Einzelheiten stehen im Protokoll.")))
    else:
        t.append(_filter(reiter, w, charaktere, handel or reiter in HANDEL_REITER))
        t.append(_teil("Liste", _reiter_liste, con, konfig, jetzt, reiter, w, d, zahlen, token, ersatz=leer("Die Liste ließ sich nicht aufbauen; Einzelheiten stehen im Protokoll.")))
    titel = "Handeln" if reiter == "alle" else "Handeln · %s" % dict(REITER)[reiter]
    return rahmen(titel, "".join(t), neu_laden=NEU_LADEN, nav=NAV)
