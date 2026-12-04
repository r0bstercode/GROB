"""Startseite "Übersicht", die "Warum?"-Tabelle einer Empfehlung (für die Item-Seite) und die zwei schreibenden Eingaben der
Item-Seite (Prüfung am AH, Festlegung). Plan 7.3, 7.4, 9.2.

Die übrigen Seiten von vor dem Umbau (Mein Zeug, Herstellen, Bilanz, Itemseite usw.) sind in den Arbeitsansichten aufgegangen
(UX3 bis UX6) und hier entfernt (D-1, 03.12.2026); ihre Adressen leiten weiter (seiten.ALT_ADRESSEN).
Jede Zahl nennt Markt, Einheit und Zeit ihres Stands. Kaufzeilen gibt es auf der Startseite nur so, wie die gemeinsame Liste
(auswertung.empfehlungen) sie liefert: mit Preisgrenze und Hoechsteinsatz, gekauft wird von Hand.
"""

import datetime
from importlib import import_module

from ..auswertung import bestandswahl, besuch, lager
from .. import abfragen, begruessung, konfig as konfigm, protokoll
from . import seiten
from .seiten import e, geld, rahmen, uhr, zahl, zustand


ORT = {"tasche": "Taschen", "bank": "Bank", "post": "Post"}
AKTION_NAME = {"ah": "Am AH einstellen", "haendler": "Zum Händler", "haendler_oder_behalten": "Händler oder behalten", "sammeln": "Sammeln oder Händler",
               "halten": "Halten", "ah_pruefen": "Erst am AH prüfen", "pruefen": "Kein Preis, selbst prüfen"}
MARKE_NAME = {"verkaufen": "verkaufen", "behalten": "behalten", "reserviert": "reserviert"}


def prozent(x):
    return "–" if x is None else ("%.0f %%" % (x * 100))


def kommazahl(x, stellen=1):
    return "–" if x is None else ("%.*f" % (stellen, x)).replace(".", ",")


def wo(orte):
    return " · ".join("%s: %s %s" % (e(c.split("-")[0]), ORT.get(o, o), zahl(n)) for (c, o), n in sorted(orte.items()))


def sicherheit(p, markt, jetzt):
    """Drei Stufen nach Plan 7.3. Gibt (stufe, gruende) zurueck."""
    stufe, gruende = 1, []
    alter = jetzt - markt.zeit.get("min", 0)
    if alter > 75 * 60:
        stufe -= 1
        gruende.append("Preisstand älter als 75 Minuten")
    if p["mv14"] and p["rmv"] and not 0.60 <= p["mv14"] / p["rmv"] <= 1.55:
        stufe -= 1
        gruende.append("unser Marktwert weicht stark vom regionalen ab")
    if (p["n"] or 0) < 10:
        stufe -= 1
        gruende.append("weniger als 10 Auktionen im AH")
    stufe -= 1
    gruende.append("noch keine 14 Tage eigene Historie")
    if not p["verkaeufe"][0]:
        stufe -= 1
        gruende.append("du hast dieses Item noch nie am AH verkauft")
    if p.get("scan"):
        stufe += 1
        gruende.append("Orderbuch von dir geprüft")
    return ("niedrig", "mittel", "hoch")[max(0, min(2, stufe))], gruende


def quelle(p, groesse, tsm_da=True, vorn=""):
    """Woher ein Wert einer Marktzeile kommt, als HTML: 'TSM', 'Marktanbieter', 'deine Prüfung', 'eigene Verkäufe'; bei geschaetzter
    Guete mit dem Zusatz 'geschätzt' (der Grund als Titeltext). vorn steht davor, wenn es etwas zu nennen gibt (z. B. ', ')."""
    name, geschaetzt, grund = abfragen.herkunft(p, groesse, tsm_da)
    if not name:
        return ""
    zusatz = ""
    if geschaetzt:
        zusatz = (", <span title='%s'>geschätzt</span>" % e(grund)) if grund else ", geschätzt"
    return vorn + e(name) + zusatz


def warum(p, markt, jetzt, token=None):
    """Die Eingangswerte einer Empfehlung, jede mit Markt, Einheit und Zeit."""
    z = markt.zeit
    tsm_da = abfragen.markt_tsm_da(markt)
    zeiten = p.get("zeiten") or {}
    r = ["<table><tr><th>Größe</th><th class=z>Wert</th><th>Markt, Einheit</th><th>Stand</th></tr>"]

    def zeile(name, wert, markt_text, zeit):
        r.append("<tr><td>%s</td><td class=z>%s</td><td class='leise'>%s</td><td class='leise n'>%s</td></tr>" % (name, wert, markt_text, uhr(zeit) if zeit else "–"))

    def stand(g, kurz):
        # Mit TSM die Zeit des Stands wie bisher; aus einer anderen Quelle die Zeit dieses Werts
        return z.get(kurz) if abfragen.ist_tsm(p, g, tsm_da) else (zeiten.get(g) or z.get(kurz))

    def ohne_tsm(g):
        # Quelle nur nennen, wenn der Wert nicht aus der Preisdatei kommt (mit TSM bleibt der Text wie bisher)
        return "" if abfragen.ist_tsm(p, g, tsm_da) else quelle(p, g, tsm_da, ", ")
    zeile("Menge im Lager", zahl(p["menge"]), "Stück, handelbar, ohne laufende Auktionen · " + wo(p["orte"]), None)
    zeile("Mindestpreis", geld(p["min"], "genau"), "unser AH, je Stück" + ohne_tsm("min"), stand("min", "min"))
    zeile("Auktionen", zahl(p["n"]), "unser AH, Zahl der Auktionen, nicht Stück" + ohne_tsm("n"), stand("n", "n"))
    zeile("Aktueller Wert", geld(p["akt"]), "unser AH, je Stück" + quelle(p, "akt", tsm_da, ", "), stand("akt", "akt"))
    zeile("Marktwert 14 Tage", geld(p["mv14"]), "unser AH, je Stück" + quelle(p, "mv14", tsm_da, ", "), stand("mv14", "mv14"))
    zeile("Wert 60 Tage", geld(p["h60"]), "unser AH, je Stück" + quelle(p, "h60", tsm_da, ", "), stand("h60", "h60"))
    zeile("<b>Normalpreis N</b>", "<b>%s</b>" % geld(p["N"]), "der kleinere aus 14 und 60 Tagen (vorsichtig)" + ohne_tsm("N"), None)
    zeile("Regionaler Marktwert", geld(p["rmv"]), "Region, je Stück", z.get("rmv"))
    if abfragen.ist_tsm(p, "vpt", tsm_da):
        zeile("Verkauft je Tag", kommazahl(p["vpt"]), "Region, Mittel je Auktionshaus, Stück", z.get("vpt_t"))
    else:
        zeile("Verkauft je Tag", kommazahl(p["vpt"]), "unser AH, Stück" + quelle(p, "vpt", tsm_da, ", "), zeiten.get("vpt"))
    if abfragen.ist_tsm(p, "vq", tsm_da):
        zeile("Verkaufsquote", prozent(p["vq"]), "Region, Anteil der Einstellungen, die verkauft werden", z.get("vq_t"))
    else:
        zeile("Verkaufsquote", prozent(p["vq"]), "Anteil der Einstellungen, die verkauft werden" + quelle(p, "vq", tsm_da, ", "), zeiten.get("vq"))
    zeile("Händler zahlt", geld(p["H"]) if p["H"] else "nichts", "je Stück, TSM-Itemtabelle", None)
    if p["netto"] is not None:
        zeile("Verkaufschance je Einstellung", prozent(p["p"]), "aus deinen bisherigen Auktionen dieser Quotenklasse; %s Fehlversuche je Verkauf" % kommazahl(p["R"], 2), None)
        zeile("Einstellgebühr, ganzer Posten, 24 h", geld(p["gebuehr"], "genau"), "gemessen: Händlerpreis × Menge × 60 %", None)
        zeile("Erwartete verlorene Gebühren", geld(p["verloren"]), "Fehlversuche × Gebühr", None)
        zeile("<b>Modellwert zum Normalpreis, ganzer Posten</b>", "<b>%s</b>" % geld(p["netto"]),
              "kein Angebotspreis: Menge × 0,95 × N, minus 5 %% Provision, minus verlorene Gebühren · Spanne %s bis %s" % (geld(p["netto_spanne"][0]), geld(p["netto_spanne"][2])), None)
        zeile("<b>Beim Händler, ganzer Posten</b>", "<b>%s</b>" % geld(p["haendler"]), "sicher, sofort", None)
    r.append("</table>")
    stufe, gruende = sicherheit(p, markt, jetzt)
    r.append("<p>Regel %s: %s</p><p>Sicherheit <b>%s</b>: %s.</p>" % (p["regel"], e(p["text"]), stufe, e("; ".join(gruende))))
    r.append("<p class='leise klein'>Belegt an einer Abrechnung vom 29.11.: 5 % Provision; die Einstellgebühr kommt beim Verkauf zurück. "
             "Die Verkaufschance stammt aus deinen Auktionen mit meist 8 oder 24 Stunden.</p>")
    return "".join(r)


def frage_knopf(item, token):
    return ("<form method='post' action='/frage'><input type='hidden' name='token' value='%s'><input type='hidden' name='item' value='%s'>"
            "<button title='Schreibt alle Zahlen zu diesem Item als Text in den Ordner berichte und in die Zwischenablage.'>Claude fragen</button></form>") % (e(token), e(item))


def rezept_warum(x):
    r = ["<table><tr><th>Posten</th><th class=z>Menge</th><th class=z>Betrag</th><th>Erklärung</th></tr>"]
    r.append("<tr><td>%s</td><td class=z>%s</td><td class=z>%s</td><td class='leise'>erwartet am AH: Menge × 0,95 × Normalpreis %s, minus 5 %% Provision, minus erwartete verlorene Gebühren %s</td></tr>" % (
        e(x["produkt"]["name"]), zahl(x["stueck"]), geld(x["netto"]), geld(x["produkt"]["N"]), geld(x["verloren"])))
    for t in x["teile"]:
        r.append("<tr><td>%s</td><td class=z>%s</td><td class=z>−%s</td><td class='leise'>%s</td></tr>" % (e(t["name"]), zahl(t["menge"]), geld(t["kupfer"]), e(t["weg"])))
    r.append("<tr><td><b>Vorteil</b></td><td></td><td class=z><b>%s</b></td><td class='leise'>empfohlen ab 1g und 10 %% des aufgegebenen Erlöses, Quote ab 25 %%, mindestens 1 Verkauf je Tag</td></tr></table>" % geld(x["vorteil"]))
    return "".join(r)


# ---------------------------------------------------------------------------
# Startseite "Übersicht" als Dashboard (UX2; doku\UX-Redesign-Plan-2026-11-30.md, Abschnitt 4.1). Vorher: Cockpit C4.
#
# Von oben nach unten: Kennzahlen in einer Reihe (Gold, Lagerwert, Versorgung, Raid, naechster Termin; "Handelsgold frei" ist seit
# S20 weg, der Platz bleibt fuer das Drop-Highlight der Gilde); links "Heute handeln"
# (eine Tabelle, hoechstens acht Zeilen aus der Engine) und die Woche als Streifen; rechts Versorgung (Balken je Profil, die drei
# knappsten Posten), Markt-Radar (nur Items, die Rob betreffen) und Gold ueber sieben Tage; unten eine Zeile mit Links und ihrer
# Kennzahl (Besuch, Lager, Haendler, eigene Stunde, Alter der Quellen). Kein Satz ueber eine Zeile: Begruendungen stehen in
# Kurzinfos, Rechnungen in Aufklappzeilen, alles Weitere auf den Arbeitsseiten. Nur Anzeige; einzige Ausnahme ist das Markt-Radar
# (S17): je Zeile "ausblenden / nicht mehr beobachten" und die Liste "Ausgeblendet" zum Zurueckholen (Eingabe /radar).
# Jeder Teil steht fuer sich; scheitert er, fehlt er, und der Fehler steht im Protokoll.
# ---------------------------------------------------------------------------

# Gruppen der Handlungen in dieser Reihenfolge; Farmen fuellt den Vorrat wie ein Kauf und steht darum bei "Einkaufen".
# Behalten ist keine Handlung: Es steht nur unter "Alle Empfehlungen".
GRUPPEN = (("Einkaufen", ("kaufen", "farmen")), ("Verkaufen", ("einstellen", "haendler")), ("Herstellen", ("herstellen",)), ("Prüfen", ("pruefen",)))
HOECHSTENS_GRUPPEN = 3
HOECHSTENS_ZEILEN = 8
HOECHSTENS_RADAR = 5
RADAR_AB = 0.05                   # Markt-Radar: gezeigt ab 5 % Aenderung
RADAR_MIN_PUNKTE = 3              # Stundenpreise je Vergleichsfenster, mindestens
RAID_TAGE = 3                     # der Taschencheck erscheint, wenn eine Frist oder ein Raidabend hoechstens so viele Tage entfernt ist
NEU_LADEN = 300                   # Sekunden; laenger als bei den Arbeitsseiten, damit offene Aufklappzeilen nicht staendig zuklappen
AKTION_WORT = {"kaufen": "Kaufen", "farmen": "Farmen", "einstellen": "Einstellen", "haendler": "Zum Händler", "herstellen": "Herstellen",
               "pruefen": "Nachsehen", "behalten": "Behalten"}
WOCHENTAG_KURZ = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
EINHEIT_MEHRZAHL = {"Abend": "Abende", "Woche": "Wochen", "Tag": "Tage", "Stunde": "Stunden", "Run": "Runs", "Runde": "Runden"}


def _teil(name, f, *args, ersatz=None):
    """Ein Teil der Startseite. Scheitert er, steht der Fehler im Protokoll, und der Teil fehlt einfach (die Seite bricht nie)."""
    try:
        return f(*args)
    except Exception:
        protokoll.fehler("Jetzt: Teil '%s' nicht gebaut" % name)
        return ersatz


def _versorgung_modul():
    # ueber import_module, damit die Seite dasselbe Modul sieht wie vorratseiten (und Tests es ersetzen koennen)
    return import_module("..auswertung.versorgung", __package__)


def _tag_kurz(datum):
    try:
        d = datetime.date.fromisoformat(str(datum)[:10])
        return "%d.%d." % (d.day, d.month)
    except ValueError:
        return str(datum)


def _komma(x):
    if x is None:
        return "–"
    return zahl(int(round(x))) if x >= 10 or float(x).is_integer() else ("%.1f" % x).replace(".", ",")


def _betrag(kupfer, art="regel"):
    """Ein Betrag fuer die Seite: immer ueber geld (Geldregel, art regel/genau/kurz), maskiert."""
    return e(geld(kupfer, art))


# ---- Kennzahlen ----

def _kachel_gold(con, konfig, jetzt):
    """Gold aller Charaktere mit der Aenderung seit Mitternacht (tagesabschluss)."""
    from ..auswertung import tagesabschluss
    _, von, bis = tagesabschluss._grenzen(jetzt, None)
    g = tagesabschluss._gold(con, von, bis)
    if g["ende"] is None:
        return None
    d = g["differenz"] or 0
    heute = ("heute +%s" % geld(d, "kurz")) if d > 0 else ("heute %s" % geld(d, "kurz")) if d < 0 else "heute unverändert"
    return ("Gold, alle Charaktere", _betrag(g["ende"]), heute, "gruen" if d > 0 else "")


def _kachel_lager(lw):
    """Lagerwert (S7): dieselbe Rechnung wie die Kachel der Lagerseite (auswertung.lagerwert), darunter davon frei und die
    Aenderung seit gestern (aus lagerwert_tag)."""
    if not lw or not lw["posten"]:
        return None
    klein = "davon frei %s" % geld(lw["frei"], "kurz")
    if lw["aenderung"] is not None:
        d = lw["aenderung"]
        klein += " · seit gestern %s" % (("+" + geld(d, "kurz")) if d > 0 else geld(d, "kurz") if d < 0 else "gleich")
    return ("Lagerwert", _betrag(lw["wert"]), klein)


def _posten(stand):
    return [x for x in (stand or {}).get("items") or () if x.get("zustand") != "kein Bedarf"]


def _fehlt(stand):
    return [x for x in _posten(stand) if (x.get("bestand") or 0) < (x.get("mindest") or 0)]


def _kachel_versorgung(stand):
    """Wie viele Posten den Mindestbestand haben (keine Prozentzahl, Plan 12 Punkt 3), darunter, was der Rest kostet."""
    posten = _posten(stand)
    if not posten:
        return None
    fehlt = _fehlt(stand)
    # Titel und Wert lesen sich zusammen "Posten gedeckt: 4 von 16"; der Wert bleibt so kurz, dass er auch bei 1366 Pixeln in die Kachel passt
    wert = "%d von %d" % (len(posten) - len(fehlt), len(posten))
    if not fehlt:
        return ("Posten gedeckt", wert, "nichts fehlt", "gruen", "bereich_versorgung")     # Symbol wie im Spiel (GrobKopf.lua)
    ohne = [x for x in fehlt if x.get("kosten_mindest") is None]
    if len(ohne) == len(fehlt):
        rest = "Rest: kein Preis bekannt"
    else:
        rest = "Rest %s%s" % (geld(sum(x.get("kosten_mindest") or 0 for x in fehlt), "kurz"), (", %d ohne Preis" % len(ohne)) if ohne else "")
    return ("Posten gedeckt", wert, rest, "gelb", "bereich_versorgung")


def _raid_profil(stand):
    profile = [p for p in (stand or {}).get("profile") or () if isinstance(p, dict)]
    raid = [p for p in profile if p.get("haupt") and p.get("einheit") == "Abend"] or [p for p in profile if p.get("einheit") == "Abend"]
    return raid[0] if raid and isinstance(raid[0].get("reicht"), (int, float)) else None


def _reicht(p):
    r = p["reicht"]
    einheit = p.get("einheit") or "Abend"
    return "reicht für %s %s" % (_komma(max(0, r)), einheit if r == 1 else EINHEIT_MEHRZAHL.get(einheit, einheit))


def _kachel_raid(stand):
    """Wie lange der Raidvorrat reicht, mit dem knappsten Item (versorgung.stand, Profil des Raids)."""
    p = _raid_profil(stand)
    if p is None:
        return None
    return ("Raid", e(_reicht(p)), ("knapp: %s" % p["engpass"]) if p.get("engpass") else "", "rot" if p["reicht"] < 1 else "")


def _feststehend(plan):
    """Erster Eintrag, der kein Muster ist: (tag, eintrag) oder None."""
    for tag in plan or ():
        for x in tag.get("eintraege") or ():
            if x.get("art") != "muster":
                return tag, x
    return None


def _kachel_termin(con, konfig, jetzt, plan, stand):
    """Der naechste feststehende Eintrag des Wochenplans (Frist, Raidabend, Termin), auch hinter den sieben Tagen."""
    from ..auswertung import wochenplan
    treffer = _feststehend(plan)
    if treffer is None:
        treffer = _feststehend(wochenplan.plan(con, konfig, jetzt, tage=42, stand=stand, mit_mustern=False))
    if treffer is None:
        return ("Nächster Termin", "keiner", "in den nächsten sechs Wochen")
    tag, x = treffer
    n = (datetime.date.fromisoformat(tag["tag"]) - datetime.date.fromtimestamp(jetzt)).days
    wann = "heute" if n <= 0 else ("morgen" if n == 1 else "in %d Tagen" % n)
    return ("Nächster Termin", e(wann), seiten.kuerze(x.get("titel"), 34) + ("" if x.get("sicherheit") == "bestätigt" else " · vermutet"))


# ---- Heute handeln ----

def _auswahl(liste):
    """Die wichtigsten Gruppen (nach ihrer besten Zeile), gezeigt in der festen Reihenfolge; zusammen hoechstens HOECHSTENS_ZEILEN
    Zeilen, reihum je Gruppe eine. Gibt ([(titel, zeilen)], gezeigt) zurueck."""
    gruppen = [(titel, [r for r in liste if r["aktion"] in aktionen]) for titel, aktionen in GRUPPEN]
    gruppen = [(titel, teil) for titel, teil in gruppen if teil]
    wichtig = sorted(gruppen, key=lambda g: min(r["rang"] for r in g[1]))[:HOECHSTENS_GRUPPEN]
    gruppen = [g for g in gruppen if g in wichtig]
    anzahl = [0] * len(gruppen)
    gezeigt = 0
    while gezeigt < HOECHSTENS_ZEILEN:
        weiter = False
        for i, (_, teil) in enumerate(gruppen):
            if anzahl[i] < len(teil) and gezeigt < HOECHSTENS_ZEILEN:
                anzahl[i] += 1
                gezeigt += 1
                weiter = True
        if not weiter:
            break
    return [(titel, teil[:n]) for (titel, teil), n in zip(gruppen, anzahl)], gezeigt


def _status(con, konfig, jetzt, r):
    """'veraltet' (gueltig_bis vorbei), 'erledigt' (Ausgang laut Datenbank) oder None."""
    if r.get("gueltig_bis") is not None and jetzt >= r["gueltig_bis"]:
        return "veraltet"
    try:
        from ..auswertung import empfehlungen
        if empfehlungen.ausgang(con, konfig, jetzt, r) == "erledigt":
            return "erledigt"
    except Exception:
        pass
    return None


def _handlung_detail(r):
    """Die Aufklappzeile: die Rechenzeilen (warum) und die Eckdaten, die nicht in die Zeile passen."""
    teile = []
    warum = [w for w in r.get("warum") or () if w]
    if warum:
        teile.append("<ul>%s</ul>" % "".join("<li>%s</li>" % e(w) for w in warum))
    fakten = []
    if r.get("charakter"):
        fakten.append(("Charakter", e(r["charakter"])))
    if r.get("zielbestand") is not None and r["aktion"] in ("kaufen", "farmen"):
        fakten.append(("Zielbestand", "%s Stück%s" % (zahl(r["zielbestand"]), (", jetzt %s" % zahl(r["bestand"])) if r.get("bestand") is not None else "")))
    if r.get("einsatz") is not None:
        fakten.append(("Höchsteinsatz", _betrag(r["einsatz"], "genau")))
    if r.get("frist"):
        fakten.append(("Frist", e(_tag_kurz(r["frist"]))))
    if r.get("alternative"):
        fakten.append(("Alternative", e(r["alternative"])))
    if r.get("topf"):
        fakten.append(("Topf", e(r["topf"])))
    if r.get("faelle"):
        fakten.append(("Fälle", zahl(r["faelle"])))
    if r.get("preisstand"):
        fakten.append(("Preisstand", uhr(r["preisstand"])))
    fakten.append(("Quelle", e(r.get("quelle"))))
    teile.append("<dl>%s</dl>" % "".join("<dt>%s</dt><dd>%s</dd>" % f for f in fakten))
    return seiten.Html("".join(teile))


def _handlung(konfig, markt, r, status):
    grenze = None
    if r["grenze"] is not None:
        grenze = (seiten.Html("%s %s" % ("≥" if r["aktion"] == "einstellen" else "≤", _betrag(r["grenze"], "genau"))), r["grenze"])
    zweck = seiten.Html(e(r.get("kurz") or "") + seiten.info(r["grund"]) if r.get("grund") else e(r.get("kurz") or ""))
    if status == "veraltet":
        beleg = seiten.beleg("veraltet", "Der Preisstand ist zu alt. Erst wieder ansehen, wenn neue Preise da sind.")
    elif status == "erledigt":
        beleg = seiten.Html("<span class='beleg'>✓ erledigt</span>")
    else:
        beleg = seiten.beleg(r.get("beleg") or "keine Daten")
    return seiten.zeile(AKTION_WORT.get(r["aktion"], r["aktion"]), seiten.item(konfig, r["item"], r["name"], r.get("qualitaet"), markt=markt),
                        r["menge"], grenze, zweck, beleg, detail=_handlung_detail(r), leise=status is not None)


def _block_handeln(con, konfig, jetzt, d, markt):
    """'Heute handeln': eine Tabelle aus der Liste der Engine, darunter der Weg zu allen und die zwei Toepfe in einer Zeile."""
    liste = d.get("empfehlungen") or []
    auswahl, _ = _auswahl(liste)
    zeilen, fristen = [], set()
    for _, teil in auswahl:
        for r in teil:
            zeilen.append(_handlung(konfig, markt, r, _status(con, konfig, jetzt, r)))
            if r.get("frist") and r["aktion"] in ("kaufen", "farmen"):
                fristen.add(r["frist"])
    zusatz = []
    if len(fristen) == 1:
        zusatz.append("<span class='stand'>Frist Versorgung %s</span>" % e(_tag_kurz(next(iter(fristen)))))
    if d.get("fehler"):
        zusatz.append(seiten.info(seiten.Html("<br>".join(e(f) for f in d["fehler"])), "Datenlage unvollständig"))
    stand = markt.zeit.get("min") if markt is not None else None
    t = ["<section class='block'><h2>Heute handeln%s</h2>" % seiten.info(
        "Gekauft, eingestellt und hergestellt wird von Hand im Spiel; hier gibt es keine Knöpfe und keine Meldungen. Höchstens acht Zeilen aus "
        "den wichtigsten drei Gruppen (Einkaufen, Verkaufen, Herstellen, Prüfen). Erledigte und veraltete Zeilen sind grau und stehen unten.")]
    t.append(seiten.tabelle(
        [seiten.spalte("Aktion", "aktion"), seiten.spalte("Item", "item"), seiten.spalte("Menge", "zahl"),
         seiten.spalte("Grenze", "geld", "Je Stück: höchstens beim Kaufen und Nachsehen, mindestens beim Einstellen. Eine Preisgrenze ist eine Grenze, "
                                         "kein Preis von jetzt: Vor dem Kauf zeigt das AH, was es wirklich kostet."),
         seiten.spalte("Zweck", "text", "Wofür, in Stichworten. Der Grund steht am Info-Zeichen, die Rechnung unter ▸."),
         seiten.spalte("Zustand", "zustand", "gemessen: am AH geprüft oder eigene Verkäufe. geschätzt: aus %s und Modell. veraltet: der Preisstand "
                                             "ist zu alt. erledigt: laut Buchhaltung, Bestand oder Chargen getan." % (
                                                 "Preisdatei" if markt is None or abfragen.markt_tsm_da(markt) else "Marktanbieter"))],
        zeilen, stand=seiten.datenstand("Marktstand", stand, jetzt) if stand else None, leer_text="Nichts zu tun. Weiterspielen.",
        sortierbar=True, kennung="handeln", kopf_zusatz=" ".join(zusatz) or None))
    toepfe = d.get("toepfe") or {}
    v, h = toepfe.get("versorgung") or {}, toepfe.get("handel") or {}
    unten = [seiten.verweis(("Alle %s Aktionen" % zahl(len(liste))) if len(liste) > 1 else "Alle Aktionen", "/empfehlungen")] if liste else []
    if v or h:
        unten.append("<span>Gold dafür: Versorgung %s eingeplant%s</span>" % (_betrag(v.get("einsatz") or 0), "" if d.get("ohne_handel") else
                     " · Handel %s von %s" % (_betrag(h.get("einsatz") or 0), _betrag(h.get("grenze")))))
    if unten:
        t.append("<p class='unter-tabelle'>%s</p>" % "".join(unten))
    t.append("</section>")
    return "".join(t)


# ---- Woche ----

def _block_woche(plan, jetzt):
    """Die naechsten sieben Tage als Streifen: je Tag hoechstens zwei kurze Eintraege, Feststehendes zuerst; Muster nur als
    Vermutung und hoechstens zwei in der Woche. Der volle Titel und der Text stehen in der Kurzinfo, alles Weitere unter /woche."""
    tage, muster, irgendwas = [], 0, False
    heute = datetime.date.fromtimestamp(jetzt)
    for tag in (plan or ())[:7]:
        d = datetime.date.fromisoformat(tag["tag"])
        alle = sorted(tag.get("eintraege") or (), key=lambda x: x.get("art") == "muster")
        gezeigt, rest = [], 0
        for x in alle:
            if len(gezeigt) >= 2:
                rest += 1
            elif x.get("art") == "muster":
                if muster < 2:
                    muster += 1
                    gezeigt.append(x)
            else:
                gezeigt.append(x)
        irgendwas = irgendwas or bool(gezeigt)
        zeilen = []
        for x in gezeigt:
            vermutet = x.get("art") == "muster" or x.get("sicherheit") != "bestätigt"
            zeilen.append("<li>%s%s%s</li>" % (e(seiten.kuerze(x.get("titel"), 30)), (" " + seiten.beleg("vermutet")) if vermutet else "",
                                                seiten.info(". ".join(t for t in (str(x.get("titel") or "").rstrip("."), x.get("text"), x.get("quelle")) if t))))
        if rest:
            zeilen.append("<li><a href='/woche'>+%d weitere</a></li>" % rest)
        tage.append("<li class='%s'><div class='tag'><b>%s</b>%s</div>%s</li>" % (
            "heute" if d == heute else "", WOCHENTAG_KURZ[d.weekday()], _tag_kurz(tag["tag"]),
            ("<ul>%s</ul>" % "".join(zeilen)) if zeilen else "<div class='nichts'>–</div>"))
    inhalt = ("<ol class='woche'>%s</ol>" % "".join(tage)) if irgendwas else seiten.leer("Diese Woche steht nichts fest.")
    return "<section class='block'><h2>Diese Woche %s</h2>%s</section>" % (seiten.verweis("Woche", "/woche"), inhalt)


# ---- Versorgung ----

def _raid_nah(plan):
    return any(x.get("art") in ("frist", "raidabend") for tag in (plan or ())[:RAID_TAGE + 1] for x in tag.get("eintraege") or ())


def _taschencheck(con, konfig, jetzt, plan, stand):
    """Eine Zeile Taschencheck (verbrauch.fuer_taschen), nur wenn eine Frist oder ein Raidabend nah ist."""
    if not _raid_nah(plan):
        return ""
    from ..auswertung import verbrauch
    zeilen = verbrauch.fuer_taschen(con, konfig, jetzt, stand=stand)
    if not zeilen:
        return ""
    fehlt = [z for z in zeilen if z.get("fehlt")]
    wer = next((z["charakter"] for z in zeilen if z.get("charakter")), None)
    kopf = "Taschencheck%s" % ((" " + e(wer)) if wer else "")
    if fehlt:
        text = "%s: %d Posten %s für einen Abend%s" % (kopf, len(fehlt), "fehlt" if len(fehlt) == 1 else "fehlen",
                                                        seiten.info(seiten.Html("<br>".join(e(z.get("text")) for z in fehlt))))
    else:
        text = "%s: alles für einen Abend in den Taschen" % kopf
    return "<p class='unter-tabelle'><span>%s</span>%s</p>" % (text, seiten.verweis("Verbrauch", "/verbrauch"))


def _block_versorgung(con, konfig, jetzt, stand, plan, markt):
    """Je Profil ein Balken (Deckung des Ziels) mit 'reicht fuer', darunter die drei knappsten Posten unter dem Mindestbestand."""
    posten = _posten(stand)
    profile = [p for p in (stand or {}).get("profile") or () if isinstance(p, dict) and isinstance(p.get("deckung"), (int, float))]
    if not posten and not profile:
        return ""
    t = ["<section class='block'><h2>Versorgung %s</h2>" % seiten.verweis("Vorrat und Einkauf", "/versorgung")]
    if profile:
        t.append("<ul class='profile'>%s</ul>" % "".join(
            "<li><span>%s</span>%s<span class='balken-text'>%s%s</span></li>" % (
                e(p.get("name") or str(p.get("kennung") or "").capitalize()), seiten.balken(round(p["deckung"] * 100), None, 100, beschriftung="Deckung des Ziels in Prozent"),
                e(_reicht(p)) if isinstance(p.get("reicht"), (int, float)) else seiten.beleg("keine Daten"),
                seiten.info("Am knappsten: %s. Der Balken zeigt, wie weit der Bestand das Ziel dieses Profils deckt." % p["engpass"]) if p.get("engpass") else "")
            for p in profile))
    fehlt = _fehlt(stand)
    knapp = sorted(fehlt, key=lambda x: ((x.get("bestand") or 0) / max(1, x.get("mindest") or 1), -(x.get("kosten_mindest") or 0), x.get("name") or ""))[:3]
    zeilen = [seiten.zeile(seiten.item(konfig, x.get("schluessel"), x.get("name"), x.get("qualitaet"), markt=markt), (x.get("mindest") or 0) - (x.get("bestand") or 0),
                           x["kosten_mindest"] if x.get("kosten_mindest") is not None else seiten.beleg("keine Daten")) for x in knapp]
    t.append(seiten.tabelle([seiten.spalte("Item", "item"), seiten.spalte("fehlt", "zahl", "Stück bis zum Mindestbestand."),
                             seiten.spalte("kostet", "geld", "Was die fehlenden Stück heute am AH kosten (Orderbuch oder Preisdatei).")],
                            zeilen, stand="Unter Mindestbestand: %d von %d Posten%s" % (len(fehlt), len(posten), ", die knappsten drei" if len(fehlt) > 3 else ""),
                            leer_text="Alle Posten haben ihren Mindestbestand.", kennung="knapp"))
    t.append(_teil("Taschencheck", _taschencheck, con, konfig, jetzt, plan, stand, ersatz="") or "")
    t.append("</section>")
    return "".join(t)


# ---- Markt-Radar ----

def _radar(con, konfig, jetzt, stand, posten, liste):
    """Items, die Rob betreffen (offene Kauf- und Verkaufszeilen, Katalog der Versorgung, Lagerware), mit der Aenderung des
    billigsten Stundenpreises: Median der letzten 24 Stunden gegen denselben Zeitraum vor 7 Tagen (Quelle wie
    vorratskauf.preislage: oeff_preis, Aufloesung h). Gibt [dict(schluessel, name, qualitaet, aenderung, wort, kauf)] zurueck.
    Ohne die Items, die Rob ausgeblendet hat, und ohne Verkaufs- und Lagerzeilen, die keine Handelsware sind (S17, radarwahl)."""
    import statistics
    from ..auswertung import marktdaten
    m = marktdaten.markt(con, konfig)
    if m is None:
        return []
    grund = {}

    def merke(nr, rang, wort, schluessel, name, qualitaet):
        if isinstance(nr, int) and nr > 0 and (nr not in grund or rang < grund[nr]["rang"]):
            grund[nr] = dict(rang=rang, wort=wort, schluessel=schluessel or "i:%d" % nr, name=name, qualitaet=qualitaet)
    for r in liste or ():
        if r["aktion"] == "kaufen" or (r["aktion"] == "pruefen" and r.get("topf")):
            merke(r.get("item_id"), 0, "Einkauf", r["item"], r["name"], r.get("qualitaet"))
        elif r["aktion"] in ("einstellen", "haendler"):
            merke(r.get("item_id"), 1, "Verkauf", r["item"], r["name"], r.get("qualitaet"))
    for x in _posten(stand):
        merke(x.get("item_id"), 2, "Eigenbedarf", x.get("schluessel"), x.get("name"), x.get("qualitaet"))
    vpt = {}
    for p in posten or ():
        wert = (p.get("menge") or 0) * (p.get("N") or 0)
        basis = str(p.get("item") or "").split("::")[0]
        if basis.startswith("i:") and basis[2:].isdigit():
            vpt.setdefault(int(basis[2:]), p.get("vpt"))
            if wert >= 10000:
                merke(int(basis[2:]), 3, "Lagerware", basis, p.get("name"), p.get("qualitaet"))
    # S17: was Rob ausgeblendet hat, fehlt; Verkauf und Lagerware nur als Handelsware (radarwahl.handelsware), Einkauf und
    # Eigenbedarf immer
    from ..auswertung import radarwahl
    for nr in radarwahl.ausgeblendet(con) & set(grund):
        del grund[nr]
    pruefen = {nr: vpt.get(nr) for nr, g in grund.items() if g["rang"] in (1, 3)}
    for nr in set(pruefen) - radarwahl.handelsware(con, pruefen):
        del grund[nr]
    if not grund:
        return []
    s = marktdaten.letzter_stand(con, m)
    bezug = s["quellzeit"] if s is not None else jetzt         # vom neuesten Marktstand aus, nicht von der Uhr: alte Daten verschieben nur den Vergleich
    seit, grenze_alt, grenze_neu = bezug - 8 * 86400, bezug - 7 * 86400, bezug - 86400
    alt, neu = {}, {}
    nummern = sorted(grund)
    for i in range(0, len(nummern), 400):
        teil = nummern[i:i + 400]
        for z in con.execute("SELECT item_id, zeit, min_unit FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND min_unit IS NOT NULL AND zeit>=? AND zeit<=? "
                             "AND item_id IN (%s)" % ",".join("?" * len(teil)), [m["id"], seit, bezug + 5] + teil):
            if z[1] < grenze_alt:
                alt.setdefault(z[0], []).append(z[2])
            elif z[1] > grenze_neu:
                neu.setdefault(z[0], []).append(z[2])
    aus = []
    for nr, g in grund.items():
        a, n = alt.get(nr, []), neu.get(nr, [])
        if len(a) < RADAR_MIN_PUNKTE or len(n) < RADAR_MIN_PUNKTE:
            continue
        ma, mn = statistics.median(a), statistics.median(n)
        if ma < 100:                                    # unter einem Silber: Rauschen
            continue
        aenderung = mn / ma - 1
        if abs(aenderung) >= RADAR_AB:
            aus.append(dict(g, aenderung=aenderung, kauf=g["rang"] in (0, 2)))
    aus.sort(key=lambda x: (-abs(x["aenderung"]), x["rang"], x["name"] or ""))
    return aus[:HOECHSTENS_RADAR]


def _radar_formular(token, schluessel, name, knoepfe):
    """Ein kleines Formular an /radar (S17). knoepfe: [(was, Beschriftung, Kurzinfo)]."""
    felder = "".join("<input type='hidden' name='%s' value='%s'>" % (n, e(w)) for n, w in (("token", token or ""), ("item", schluessel), ("name", name or "")))
    return "<form method='post' action='/radar'>%s%s</form>" % (felder, "".join(
        "<button name='was' value='%s' title='%s'>%s</button>" % (was, e(tipp), e(text)) for was, text, tipp in knoepfe))


def _radar_wahl(token, x):
    """Der kleine Knopf, der beim Hover ueber einer Radarzeile erscheint, mit den zwei Moeglichkeiten (S17)."""
    return ("<details class='radar-wahl'><summary title='Ausblenden oder nicht mehr beobachten' aria-label='Ausblenden oder nicht mehr beobachten'>⋯</summary>"
            "<div class='radar-menue'>%s</div></details>" % _radar_formular(token, x["schluessel"], x["name"], (
                ("aus", "Ausblenden", "Erscheint nicht mehr im Markt-Radar. Die Daten bleiben; zurückholen unter „Ausgeblendet“."),
                ("beobachten", "Nicht mehr beobachten", "Ausblenden und zusätzlich aus beobachtung.toml streichen, falls es dort steht."))))


def _radar_ausgeblendet(konfig, markt, token, liste):
    """Aufklappbare Liste "Ausgeblendet" unter dem Radar, je Item ein Knopf "zurückholen" (S17)."""
    if not liste:
        return ""
    zeilen = []
    for x in liste:
        name = x["name"]
        if not name and markt is not None:            # im Spiel ausgeblendet: der Eintrag traegt nur die Item-ID
            try:
                name = (markt.zeile(x["schluessel"]) or {}).get("name") or ""
            except Exception:
                name = ""
        art = "nicht mehr beobachten" if x["art"] == "beobachten" else ("im Spiel ausgeblendet" if x["quelle"] == "spiel" else "ausgeblendet")
        zeilen.append("<li>%s <span class='leise'>%s, %s</span>%s</li>" % (
            seiten.item(konfig, x["schluessel"], name or None, markt=markt), e(art), uhr(x["zeit"]),
            _radar_formular(token, x["schluessel"], name, (("zurueck", "zurückholen", "Wieder im Markt-Radar zeigen."),))))
    return "<details class='detail radar-aus'><summary>Ausgeblendet (%d)</summary><ul>%s</ul></details>" % (len(liste), "".join(zeilen))


def _block_radar(konfig, markt, radar, token=None, ausgeblendet=None):
    """Markt-Radar: hoechstens fuenf Zeilen, je Zeile beim Hover der Knopf "ausblenden / nicht mehr beobachten" (S17); darunter die
    aufklappbare Liste "Ausgeblendet". Faellt weg, wenn sich nichts Rob Betreffendes nennenswert bewegt hat und nichts ausgeblendet ist."""
    if not radar and not ausgeblendet:
        return ""
    zeilen = []
    for x in radar or ():
        p = x["aenderung"] * 100
        schlecht = (p > 0) == x["kauf"]                  # steigt, was man kaufen muss, oder faellt, was man verkaufen will
        wort = seiten.Html(e(x["wort"]) + (_radar_wahl(token, x) if token else ""))
        zeilen.append(seiten.zeile(seiten.item(konfig, x["schluessel"], x["name"], x["qualitaet"], markt=markt),
                                   (seiten.Html("<span class='%s'>%s%d %%</span>" % ("t-rot" if schlecht else "t-gruen", "+" if p > 0 else "−", round(abs(p)))), p),
                                   (wort, x["wort"])))
    return "<section class='block'><h2>Markt-Radar %s</h2>%s%s</section>" % (seiten.verweis("Markt", "/markt"), seiten.tabelle(
        [seiten.spalte("Item", "item"), seiten.spalte("7 Tage", "zahl", "Billigstes Angebot je Stück, Median der letzten 24 Stunden gegen dieselben 24 Stunden "
                                                       "vor 7 Tagen. Gezeigt ab ±5 %. Rot: ungünstig für dich (teurer beim Kaufen, billiger beim Verkaufen)."),
         seiten.spalte("betrifft dich als", "text", "Einkauf: offene Kaufzeile. Verkauf: offene Verkaufszeile. Eigenbedarf: im Katalog der Versorgung. "
                                                    "Lagerware: liegt im Lager, mindestens 1 g wert. Verkauf und Lagerware nur als Handelsware: stapelbar "
                                                    "und regional mindestens %d Stück am Tag verkauft. Maus auf die Zeile: ausblenden." % _radar_min())],
        zeilen, stand="Mindestpreis heute gegen vor 7 Tagen", sortierbar=True, kennung="radar",
        leer_text="Nichts, das dich betrifft, hat sich um 5 % oder mehr bewegt."), _radar_ausgeblendet(konfig, markt, token, ausgeblendet))


def _radar_min():
    from ..auswertung import radarwahl
    return int(radarwahl.MIN_VERKAUFT_JE_TAG)


# ---- Gold ----

def _gold_tage(con, jetzt, tage=7):
    """Gold aller Charaktere am Ende jedes der letzten Tage (heute: bisher). Gibt ([(zeit, kupfer, datum)], Tage mit Daten);
    gerechnet in kopfdaten.gold_tage (dieselbe Rechnung fuer Daten.lua)."""
    from .. import kopfdaten
    return kopfdaten.gold_tage(con, jetzt, tage)


def _hilfslinien(lo, hi):
    """2 bis 3 runde Goldwerte (in Kupfer) zwischen lo und hi: Schritt 1, 2 oder 5 mal einer Zehnerpotenz in Gold."""
    spanne = max(1.0, (hi - lo) / 10000.0)
    schritt = 1.0
    for _ in range(12):
        for f in (1, 2, 5):
            s_ = f * schritt
            if spanne / s_ <= 3:
                werte = [k * s_ * 10000 for k in range(int(lo // (s_ * 10000)) + 1, int(hi // (s_ * 10000)) + 1)]
                return [int(w) for w in werte if lo < w < hi][:3]
        schritt *= 10
    return []


def goldbild(tage, jetzt, breite=520, hoehe=132):
    """Graph Gold und Lagerwert je Tag (S7) als Inline-SVG: dezente Tagesstreifen (Wochenende etwas kraeftiger, heute in Gold),
    2 bis 3 Hilfslinien bei runden Goldwerten, Linien fuer Gold und Lagerwert (Luecken brechen die Linie), je Tag eine Kurzinfo
    (SVG title). tage: kopfdaten.tageswerte. Die Tagesbeschriftung steht als Liste darunter (goldbild_tage)."""
    n = len(tage)
    werte = [t[k] for t in tage for k in ("gold", "lager") if t[k] is not None]
    lo, hi = min(werte), max(werte)
    if hi == lo:
        lo, hi = lo * 0.9, hi * 1.1 + 10000
    pad = (hi - lo) * 0.10
    lo, hi = max(0, lo - pad), hi + pad
    oben, unten = 4, 4
    sp = breite / float(n)
    heute = datetime.date.fromtimestamp(jetzt)

    def x(i):
        return sp * (i + 0.5)

    def y(w):
        return oben + (hoehe - oben - unten) * (1 - (w - lo) / (hi - lo))
    s = []
    for i, t in enumerate(tage):
        d = t["datum"]
        if d == heute:
            s.append('<rect x="%.1f" y="0" width="%.1f" height="%d" fill="#c9a65a" opacity="0.10"/>' % (i * sp, sp, hoehe))
        elif d.weekday() >= 5:
            s.append('<rect x="%.1f" y="0" width="%.1f" height="%d" fill="#e6e8eb" opacity="0.06"/>' % (i * sp, sp, hoehe))
        elif i % 2 == 0:
            s.append('<rect x="%.1f" y="0" width="%.1f" height="%d" fill="#e6e8eb" opacity="0.03"/>' % (i * sp, sp, hoehe))
    for w in _hilfslinien(lo, hi):
        s.append('<line x1="0" x2="%d" y1="%.1f" y2="%.1f" stroke="#2c313a" stroke-width="1" stroke-dasharray="3 4"/>' % (breite, y(w), y(w)))
        s.append('<text x="3" y="%.1f" fill="#9aa3ad" font-size="10">%s</text>' % (y(w) - 3, e(geld(w, "kurz"))))
    for feld, farbe, dicke in (("lager", "#7ab2ff", 1.6), ("gold", "#c9a65a", 2)):
        lauf = []
        for i, t in enumerate(list(tage) + [None]):
            if t is not None and t[feld] is not None:
                lauf.append((x(i), y(t[feld])))
                continue
            if len(lauf) > 1:
                s.append('<polyline class="%s" fill="none" stroke="%s" stroke-width="%s" stroke-linejoin="round" points="%s"/>' % (
                    feld, farbe, dicke, " ".join("%.1f,%.1f" % p for p in lauf)))
            for px, py in lauf:
                s.append('<circle cx="%.1f" cy="%.1f" r="%s" fill="%s"/>' % (px, py, 2.2 if n <= 14 else 1.6, farbe))
            lauf = []
    for i, t in enumerate(tage):
        d = t["datum"]
        teile = ["%s %s%s" % (WOCHENTAG_KURZ[d.weekday()], _tag_kurz(d.isoformat()), " (heute)" if d == heute else "")]
        teile.append("Gold %s" % geld(t["gold"], "kurz") if t["gold"] is not None else "Gold unbekannt")
        teile.append("Lagerwert %s" % geld(t["lager"], "kurz") if t["lager"] is not None else "Lagerwert unbekannt")
        s.append('<rect class="tag" x="%.1f" y="0" width="%.1f" height="%d" fill="#ffffff" fill-opacity="0"><title>%s</title></rect>' % (
            i * sp, sp, hoehe, e(" · ".join(teile))))
    return '<svg width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="Gold und Lagerwert je Tag">%s</svg>' % (
        breite, hoehe, breite, hoehe, "".join(s))


def goldbild_tage(tage, jetzt):
    """Wochentag und Datum klein unter dem Graphen, eine Spalte je Tag; bei 14 und 30 Tagen nur jeder zweite bzw. fuenfte Tag,
    gezaehlt von heute (heute steht immer da und ist hervorgehoben)."""
    n = len(tage)
    schritt = 1 if n <= 7 else (2 if n <= 14 else 5)
    heute = datetime.date.fromtimestamp(jetzt)
    li = []
    for i, t in enumerate(tage):
        d = t["datum"]
        if (n - 1 - i) % schritt:
            li.append("<li></li>")
            continue
        text = "%s<br>%s" % (WOCHENTAG_KURZ[d.weekday()], _tag_kurz(d.isoformat())) if n <= 14 else _tag_kurz(d.isoformat())
        li.append("<li%s>%s</li>" % (" class='heute'" if d == heute else "", text))
    return "<ol class='tage n%d'>%s</ol>" % (n, "".join(li))


def _zeitraum(tage):
    """?g=7|14|30 aus der Adresse; sonst 7."""
    from .. import kopfdaten
    return tage if tage in kopfdaten.ZEITRAEUME else 7


def _block_gold(con, jetzt, tage=7, lw=None):
    """Gold und Lagerwert ueber 7, 14 oder 30 Tage (S7): Legende mit den Endwerten, der Graph (goldbild), darunter die Tage. Nur mit
    Daten an mindestens zwei Tagen (Gold mit Bewegung oder gespeicherter Lagerwert). lw: lagerkennzahl (heutiger Lagerwert live)."""
    from .. import kopfdaten
    tage = _zeitraum(tage)
    punkte, mit = _gold_tage(con, jetzt, tage)
    reihe = kopfdaten.tageswerte(con, jetzt, tage, lw["wert"] if lw else None, gold=(punkte, mit))
    mit_lager = sum(1 for t in reihe if t["lager"] is not None)
    gold_da = mit >= 2 and len(punkte) >= 2
    if not gold_da and mit_lager < 2:
        return ""
    if not gold_da:
        for t in reihe:
            t["gold"] = None
    if mit_lager < 2:
        for t in reihe:
            t["lager"] = None
    legende = []
    letzt = lambda feld: next((t[feld] for t in reversed(reihe) if t[feld] is not None), None)
    if gold_da:
        legende.append("<span><i class='linie'></i>Gold <b>%s</b></span>" % _betrag(letzt("gold"), "kurz"))
    if mit_lager >= 2:
        legende.append("<span><i class='linie lager'></i>Lagerwert <b>%s</b></span>" % _betrag(letzt("lager"), "kurz"))
    wahl = "".join("<a%s href='/%s'>%d</a>" % (" class='an'" if z == tage else "", "" if z == 7 else "?g=%d" % z, z) for z in kopfdaten.ZEITRAEUME)
    return ("<section class='block'><h2>Gold, %d Tage%s<span class='zeitraum'>%s</span></h2><div class='goldbild'><p class='legende'>%s</p>%s%s</div></section>" % (
        tage, seiten.info("Gold aller Charaktere am Ende jedes Tages (heute: bisher), aus den Goldständen der eigenen Erfassung, von Syndicator und TSM. "
                          "Lagerwert: Wert der handelbaren Posten zum Normalpreis des Tages, wie auf der Lagerseite; er ändert sich auch, wenn sich nur Preise ändern. "
                          "Maus über einen Tag zeigt seine Werte."),
        wahl, "".join(legende), goldbild(reihe, jetzt), goldbild_tage(reihe, jetzt)))


# ---- Kopf: Sammler-Status und Versionen (S1, S6) ----

def _neue_fassung(con, konfig):
    """Hinweis im Kopf, nur wenn die Update-Pruefung (handel\\updatepruefung.py) eine neuere Fassung kennt; sonst "". Der Link
    geht mit target=_blank in den Standardbrowser (auch aus dem Programmfenster); geladen wird erst, wenn Rob klickt."""
    from .. import updatepruefung
    h = updatepruefung.hinweis(con, konfig)
    if not h:
        return ""
    return ("<span class='t-gelb'>Neue Fassung %s ist da – <a href='%s' target='_blank' rel='noopener noreferrer' title='Öffnet im Browser'>"
            "Herunterladen</a></span> Setup starten, deine Daten bleiben erhalten.%s · " % (e(h["fassung"]), e(h["adresse"]), seiten.info(
                "Du hast Fassung %s. GROB-Setup.exe herunterladen und starten: Es beendet GROB kurz, ersetzt das Programm, bringt das "
                "Addon im Spiel auf den neuen Stand (am besten bei geschlossenem Spiel) und startet den Sammler wieder. "
                "GROB fragt einmal am Tag bei GitHub nach einer neuen Fassung und lädt nichts von selbst. Abschalten: "
                "in einstellungen.toml unter [schalter] update_pruefung = false." % h["eigene"])))


def _block_kopf(con, konfig, jetzt):
    """Oberster Block der Uebersicht, eine Zeile: laeuft der Sammler, von wann sind die Preise (sammlerstatus.lage, dieselbe
    Rechnung wie der Punkt im Seitenkopf), rechts Programm- und Addon-Version mit Verweis auf "Was ist neu"; passt das Addon im
    Spielordner nicht zum Projekt, steht der Hinweis zum Installieren dabei."""
    from .. import kopfdaten, sammlerstatus
    sl = getattr(seiten.kopf, "lage", None) or sammlerstatus.lage(con, konfig, jetzt)
    teile = []
    if sl["herzschlag"]:
        teile.append("Letzter Herzschlag %s%s." % (uhr(sl["herzschlag"]), (", Takt %s" % zahl(sl["takt"])) if sl.get("takt") else ""))
    if sl.get("start") and sl["laeuft"]:
        teile.append("Läuft seit %s." % uhr(sl["start"]))
    for name, z in (("TSM-Preisdatei", sl["preise_tsm"]), ("öffentliche Quelle", sl["preise_oeffentlich"])):
        if z:
            teile.append("%s: Stand %s." % (name, uhr(z)))
    teile += ["%s." % g[:1].upper() + g[1:] for g in sl["gruende"][1 if sl["farbe"] == "gelb" else 0:]]
    if not sl["laeuft"]:
        teile.append("Starten: GROB im Startmenü öffnen." if konfigm.installiert() else "Starten: Start.cmd doppelklicken.")
    links = "<p><i class='punkt %s'></i>%s%s</p>" % (sl["farbe"], e(sl["text"]), seiten.info(" ".join(teile)))
    v = kopfdaten.versionen(konfig)
    rechts = "<a href='/aenderungen'>Programm %s · Addon %s</a>" % (e(v["programm"]), e(v["addon"] or "–"))
    if not v["passt"]:
        rechts = "<a class='t-gelb' href='/einrichtung#addon'>%s</a>%s · %s" % (e(seiten._addon_hinweis(v)), seiten.info(
            "Auf der Seite Einrichtung „Addon installieren / aktualisieren“ drücken: GROB kopiert das passende Addon ins Spiel und "
            "sagt, ob im Spiel /reload genügt oder WoW ganz neu starten muss." + (
                "" if konfigm.installiert() else " Aus dem Projektordner geht es auch mit python -m handel addon installieren.")), rechts)
    # Welle 6: der Weg zur Seite Einrichtung (Addon ins Spiel bringen, nach neuer Fassung suchen), auch ohne Hinweis
    rechts = _neue_fassung(con, konfig) + rechts + " · <a href='/einrichtung' title='Addon ins Spiel bringen, nach neuer Fassung suchen'>Einrichtung</a>"
    return "<div class='banner kopfzeile%s'>%s<p class='rechts'>%s</p></div>" % ("" if sl["farbe"] == "gelb" else " " + sl["farbe"], links, rechts)


# ---- Leiste unten ----

def _leiste(con, konfig, jetzt, markt, posten, lager_da=True):
    """Was die alte Startseite unter "Dein Lager auf einen Blick" bot, als eine Zeile Links mit ihrer Kennzahl, dazu das Alter
    der Quellen. Die Einzelheiten stehen unter /besuch, /zeug und /aktivitaeten."""
    t = []
    if markt is not None and lager_da:
        b = _teil("Besuch", besuch.bewerte, con, konfig, jetzt, posten, markt)
        c = b["bester"] if b else None
        if c is not None and c["einstellungen"]:
            t.append("<li><a href='/besuch'>Besuch am AH</a> <b>+%s</b>%s</li>" % (_betrag(c["wert"]), seiten.info(
                "%s: %d Posten, etwa %d Minuten%s. Erwartet mehr als beim Händler, nach Provision und Gebühren." % (
                    c["name"].split("-")[0], len(c["einstellungen"]), max(1, round(c["minuten"])), ", lohnt sich" if b["lohnt"] else ", lohnt sich noch nicht"))))
        elif b:
            t.append("<li><a href='/besuch'>Besuch am AH</a> <span>nichts</span>%s</li>" % seiten.info("Kein Posten, der am AH mehr brächte als beim Händler."))
        rest_ah = [p for p in posten if p["aktion"] == "ah" and p["markierung"] not in ("behalten", "reserviert")]
        haendler = [p for p in posten if p["aktion"] == "haendler" and p["markierung"] not in ("behalten", "reserviert")]
        t.append("<li><a href='/zeug'>Fürs AH im Lager</a> <b>%s</b> %s Posten%s</li>" % (
            _betrag(sum(p["netto_einstellung"] for p in rest_ah)), zahl(len(rest_ah)), seiten.info("Erwarteter Erlös nach Provision und Gebühren.")))
        t.append("<li><a href='/zeug'>Für den Händler</a> <b>%s</b> %s Posten</li>" % (_betrag(sum(p["haendler"] for p in haendler)), zahl(len(haendler))))
    from ..auswertung import beschaffung
    s = _teil("Stunde", beschaffung.gold_je_stunde, con, konfig, jetzt)
    if s and s.get("wert") is not None:
        t.append("<li><a href='/aktivitaeten'>Deine Stunde</a> <b>%s</b>%s</li>" % (_betrag(s["wert"]), seiten.info("Gemessen an %d eigenen Runden." % s["runden"])))
    stand = markt.zeit.get("min") if markt is not None else None
    alter = jetzt - stand if stand else None
    farbe = "rot" if alter is None or alter > 150 * 60 else ("gelb" if alter > 75 * 60 else "gruen")
    quellen = ["Preise %s<i class='punkt %s'></i>" % (uhr(stand) if stand else "fehlen", farbe)]
    for quelle, name in (("syndicator", "Lager"), ("tsm", "Buchhaltung")):
        if quelle == "syndicator":                    # Lager: Syndicator.lua oder die Datei der eigenen Erfassung (bestandswahl)
            z = bestandswahl.lagerdatei_zeit(con)
        else:
            z = con.execute("SELECT MAX(mtime) FROM datei_version WHERE quelle=? AND ergebnis='ok'", (quelle,)).fetchone()[0]
        if not z and quelle == "tsm" and con.execute("SELECT 1 FROM datei_version WHERE quelle='tsm' LIMIT 1").fetchone() is None:
            quellen.append("%s –<i class='punkt'></i>" % name)        # TSM nie gesehen: freiwillige Quelle, kein Fehler (grau statt rot)
            continue
        quellen.append("%s %s<i class='punkt %s'></i>" % (name, uhr(z) if z else "–", "rot" if not z else ("gelb" if jetzt - z > 24 * 3600 else "gruen")))
    preise = ("Preise: Zeit des neuesten Stundenstands der TSM-App." if markt is None or abfragen.markt_tsm_da(markt)
              else "Preise: Zeit des neuesten Marktstands des Marktanbieters (keine TSM-Preisdatei).")
    t.append("<li><a href='/status'>Stand</a> %s%s</li>" % (" · ".join(quellen), seiten.info(
        "Lager und Buchhaltung schreibt das Spiel beim Ausloggen und bei /reload. " + preise)))
    return "<ul class='leiste'>%s</ul>" % "".join(t)


def _erinnerung_vergleich(con, konfig, jetzt):
    """Eine ruhige Zeile, wenn die Vergleichsmaerkte laenger laufen als [vergleich] erinnern_nach_tagen. Sonst nichts."""
    from ..sammler import vergleich
    text = vergleich.erinnerung_text(vergleich.lage(con, konfig, jetzt))
    if not text:
        return ""
    frage = "Weiter aufzeichnen?"
    return "<p class='hinweis'>%s <a href='/analysen?r=vergleich'>%s</a>%s</p>" % (e(text[:-len(frage)].strip()), e(frage), seiten.info(
        "Abschalten: in einstellungen.toml unter [vergleich] an = false eintragen. Später erinnern: unter [vergleich] "
        "erinnern_nach_tagen eine größere Zahl eintragen (0 = nie). Ein Neustart ist nicht nötig."))


# ---- die Seite ----

def seite_jetzt(con, konfig, jetzt, token, daten=None, q=None):
    """Die Startseite als Dashboard (UX2). daten: Ergebnis von empfehlungen.liste; ohne Angabe wird es hier gerechnet.
    q: Adressparameter; g = 7, 14 oder 30 waehlt den Zeitraum des Graphen (S7). Bei der Wahl "nur Ordnung" (begruessung.zeigt) fehlen
    das Markt-Radar und unter "Heute handeln" die Kaufchancen (Zeilen und Topf des Handelsteils, begruessung.handelszeile)."""
    t = ["<h1 class='unsichtbar'>Übersicht</h1>"]
    t.append(_teil("Kopf", _block_kopf, con, konfig, jetzt, ersatz="") or "")
    zeitraum = str((q or {}).get("g") or "")
    zeitraum = int(zeitraum) if zeitraum.isdigit() else 7
    lagerdaten = _teil("Lager", lager.lagerliste, con, konfig, jetzt)
    markt, posten = lagerdaten if lagerdaten else (None, [])
    stand_preis = markt.zeit.get("min") if markt is not None else None
    aufnahme = _teil("Lager", bestandswahl.juengster_lagerstand, con)
    if not stand_preis or not aufnahme:
        t.append("<p class='banner rot'><b>Keine Daten.</b> Es fehlt noch der Preisstand oder das Lager. <a href='/status'>Status →</a></p>")
    elif jetzt - stand_preis > 150 * 60:
        frage = "Läuft die TSM-App?" if abfragen.markt_tsm_da(markt) else "Läuft der Sammler?"     # ohne Preisdatei kommen die Preise vom Marktanbieter
        t.append("<p class='banner'><b>Daten alt seit %s.</b> %s %s Alle Zahlen unten sind entsprechend unsicher.</p>" % (
            uhr(stand_preis), seiten.beleg("veraltet"), frage))
    t.append(_teil("Vergleichsmärkte", _erinnerung_vergleich, con, konfig, jetzt, ersatz="") or "")
    vstand =_teil("Versorgung", lambda: _versorgung_modul().stand(con, konfig, jetzt))
    if daten is None:
        from ..auswertung import empfehlungen
        daten = _teil("Empfehlungen", empfehlungen.liste, con, konfig, jetzt)
    handel = begruessung.zeigt(konfig, con, "handel")
    if not handel and isinstance(daten, dict):
        daten = dict(daten, empfehlungen=[r for r in daten.get("empfehlungen") or [] if not begruessung.handelszeile(r)],
                     toepfe={k: v for k, v in (daten.get("toepfe") or {}).items() if k != "handel"}, ohne_handel=True)
    from ..auswertung import wochenplan
    plan = _teil("Woche", lambda: wochenplan.plan(con, konfig, jetzt, stand=vstand if vstand and vstand.get("items") else None))
    # ---- Kennzahlen ----
    from .. import kopfdaten
    lw = _teil("Lagerwert", kopfdaten.lagerkennzahl, con, konfig, jetzt, lagerdaten) if lagerdaten else None
    # "Handelsgold frei" steht nicht mehr hier (S20, Robs Klarstellung vom 03.12.2026); der Platz ist fuer das Drop-Highlight der Gilde
    kacheln = [_teil("Gold", _kachel_gold, con, konfig, jetzt),
               _teil("Lagerwert", _kachel_lager, lw),
               _teil("Versorgung", _kachel_versorgung, vstand) if vstand else None, _teil("Raid", _kachel_raid, vstand) if vstand else None,
               _teil("Termin", _kachel_termin, con, konfig, jetzt, plan, vstand if vstand and vstand.get("items") else None)]
    kacheln = [k for k in kacheln if k]
    if kacheln:
        t.append(seiten.kacheln(kacheln))
    # ---- links: handeln und Woche; rechts: Versorgung, Markt-Radar, Gold ----
    links, rechts = [], []
    if daten is not None:
        links.append(_teil("Heute handeln", _block_handeln, con, konfig, jetzt, daten, markt, ersatz="") or "")
    if plan is not None:
        links.append(_teil("Woche", _block_woche, plan, jetzt, ersatz="") or "")
    if vstand:
        rechts.append(_teil("Versorgung", _block_versorgung, con, konfig, jetzt, vstand, plan, markt, ersatz="") or "")
    if handel:
        radar = _teil("Markt-Radar", _radar, con, konfig, jetzt, vstand, posten, (daten or {}).get("empfehlungen"))
        from ..auswertung import radarwahl
        ausgeblendet = _teil("Markt-Radar ausgeblendet", radarwahl.liste, con) or []
        rechts.append(_teil("Markt-Radar", _block_radar, konfig, markt, radar, token, ausgeblendet, ersatz="") or "")
    rechts.append(_teil("Gold", _block_gold, con, jetzt, zeitraum, lw, ersatz="") or "")
    t.append("<div class='dash'><div>%s</div><div>%s</div></div>" % ("".join(links), "".join(rechts)))
    t.append(_teil("Leiste", _leiste, con, konfig, jetzt, markt, posten, bool(stand_preis and aufnahme), ersatz="") or "")
    return rahmen("Übersicht", "".join(t), neu_laden=NEU_LADEN, nav="jetzt")


# ---------------------------------------------------------------------------
# Schreibende Eingaben aus dem Fenster
# ---------------------------------------------------------------------------

def speichere_pruefung(con, schluessel, text, jetzt):
    zeilen = lager.lies_orderbuch(text)
    with con:
        cur = con.execute("INSERT INTO scan (item, zeit, quelle, bekannt_seit) VALUES (?,?,'hand',?)", (schluessel, jetzt, jetzt))
        con.executemany("INSERT INTO scan_zeile (scan_id, lfd, preis, menge) VALUES (?,?,?,?)", [(cur.lastrowid, i, p, m) for i, (p, m) in enumerate(zeilen)])
    return len(zeilen)


def speichere_markierung(con, schluessel, zustand, jetzt, menge=None):
    """Festlegung zu einem Item. Bei 'reserviert' wahlweise mit Stueckzahl: So viele bleiben fuer den eigenen Gebrauch, der Rest ist frei."""
    if zustand not in MARKE_NAME:
        raise ValueError("unbekannte Festlegung")
    stueck = None
    if zustand == "reserviert" and str(menge or "").strip():
        if not str(menge).strip().isdigit() or not 0 < int(menge) <= 1000000:
            raise ValueError("Die Stückzahl muss eine ganze Zahl über 0 sein")
        stueck = int(menge)
    with con:
        con.execute("INSERT INTO markierung (item, zustand, zeit, menge) VALUES (?,?,?,?)", (schluessel, zustand, jetzt, stueck))
