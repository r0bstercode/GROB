"""Analysen › Marktvergleich (/analysen?r=vergleich): Wiederholt sich die Bewegung unseres Markts in anderen Auktionshaeusern?

Nach den Regeln der Arbeitsansicht (doku\\UX-Redesign-Plan-2026-11-30.md, 2 und 5): hoechstens fuenf Kennzahlen, eine Tabelle mit
einer Zeile je Item, kein Satz in einer Zelle, die Begruendung am Info-Zeichen, Verlaeufe und Betraege in der Aufklappzeile, die
Regel in einem zugeklappten Abschnitt. Gerechnet wird in handel\\auswertung\\vergleich.py. Keine Prognose, keine Empfehlung.
"""

from .. import netz
from ..auswertung import lager, vergleich as vg
from . import bausteine as b, seiten
from .seiten import e, geld, uhr, vor, zahl

BEFUND_FARBE = {"überall": "blau", "nur bei uns": "gelb", "uneinheitlich": "grau", "zu wenig Daten": "grau"}
VORLAUF = ("Alle Realms öffnen die Raids am selben Tag. Darum zeigt der Vergleich, ob sich eine Bewegung anderswo wiederholt, "
           "nicht, was bei uns später kommt.")


def _prozent(x):
    if x is None:
        return None
    text = ("%+.0f %%" % (x * 100)).replace("-", "−")
    return (b.Html("<span class='%s'>%s</span>" % ("rauf" if x >= vg.SCHWELLE else ("runter" if x <= -vg.SCHWELLE else "leise"), e(text))), x)


def _verlauf(werte):
    """Die normierten Tageswerte als kleiner Verlauf (seiten.spark); Tage ohne Wert unterbrechen die Linie."""
    return seiten.spark([dict(zeit=t, min=(w * 100 if w is not None else None), da=w is not None, ausgewertet=False) for t, w in werte])


def _detail(x, d):
    zeilen = []
    for schluessel, name in [("eigen", "Unser Markt")] + [(m["id"], m["kurz"]) for m in d["maerkte"]]:
        w = x["je_markt"].get(schluessel) or {}
        teile = ["jetzt %s" % geld(round(w["jetzt"])) if w.get("jetzt") else "jetzt keine Daten"]
        if w.get("referenz"):
            teile.append("Bezug %s" % geld(round(w["referenz"])))
        if w.get("seit_referenz") is not None:
            teile.append(("seit Bezug %+.0f %%" % (w["seit_referenz"] * 100)).replace("-", "−"))
        n = ((d.get("nachladen") or {}).get(schluessel) or {}).get("items", {}).get(x["item_id"])
        if n:
            teile.append("Verlauf zuletzt %s" % (uhr(n["erfolg"]) if n["erfolg"] else "noch nie"))
            if n["ruht"]:
                teile.append("pausiert nach 5 Fehlern")
        zeilen.append("<dt>%s</dt><dd>%s %s</dd>" % (e(name), _verlauf(x["normiert"].get(schluessel) or []), e(" · ".join(teile))))
    bezug = ("Bezug ab %s, %d Tage; Linie: Tageswert durch Bezug." % (uhr(x["bezug_von"]), d["referenz_tage"])) if x["bezug_von"] else \
        "Noch kein gemeinsamer Bezug: Nicht alle Märkte haben Punkte für dieses Item."
    return b.Html("<dl>%s</dl><p class='leise'>%s</p>" % ("".join(zeilen), e(bezug)))


def _methode(d):
    regeln = [("Preis", "Billigstes Angebot je Stück aus den Stundenpunkten, wie im Rest des Programms."),
              ("Jetzt", "Median der Stundenpreise der letzten 24 Stunden eines Markts."),
              ("7 Tage", "Jetzt gegen den Median der 24 Stunden, die 7 Tage früher enden."),
              ("Bezug", "Die ersten %d Tage, in denen alle Märkte Punkte haben. Er bleibt fest." % d["referenz_tage"]),
              ("Befund", "Eine Bewegung zählt ab %d %% in 7 Tagen. überall: Jeder Vergleichsmarkt geht in dieselbe Richtung wie wir, "
                         "ruhig zählt als Richtung. nur bei uns: Wir bewegen uns, kein anderer in dieselbe Richtung. uneinheitlich: alles andere. "
                         "zu wenig Daten: Uns oder mindestens zwei Märkten fehlt die Änderung." % round(vg.SCHWELLE * 100)),
              ("Quelle", "Forever AH, dieselben Abrufe wie für unseren Markt. Fremde Preise gehen in keine andere Zahl des Programms ein."),
              ("Nicht enthalten", "Keine Prognose, keine Wahrscheinlichkeit, keine Empfehlung.")]
    if d["nicht_gefunden"]:
        regeln.append(("Nicht im Korb", ", ".join(d["nicht_gefunden"])))
    return b.detail("Regel und Methode", b.Html("<dl>%s</dl>" % "".join("<dt>%s</dt><dd>%s</dd>" % (e(k), e(v)) for k, v in regeln)))


def reiter_vergleich(con, konfig, jetzt, q=None):
    """Inhalt des Reiters (fuer analyseseiten.seite_analysen)."""
    d = vg.auswerten(con, konfig, jetzt)
    t = ["<p class='leise'>Wiederholung, kein Vorlauf %s</p>" % b.info(VORLAUF)]
    if not d["maerkte"] or d["seit"] is None:
        if not netz.an(konfig):
            grund = "Keine Vergleichsdaten: Schalter 2 (öffentliche Marktdaten) ist aus."
        elif not konfig["vergleich"]["an"] or not konfig["vergleich"]["maerkte"]:
            grund = "Keine Vergleichsdaten: In einstellungen.toml ist [vergleich] aus oder ohne Märkte."
        else:
            grund = "Noch keine Vergleichsdaten. Der Sammler holt sie nach unserem Markt, einmal je Stunde."
        return "".join(t) + b.leer(grund)
    mit_daten = sum(1 for x in d["items"] if any((w or {}).get("preis") for k, w in x["je_markt"].items() if k != "eigen"))
    t.insert(0, seiten.kacheln([
        ("Vergleichsmärkte", zahl(len(d["maerkte"])), ", ".join(m["kurz"] for m in d["maerkte"])),
        ("Items", zahl(mit_daten), "mit Preisen, Korb %s" % zahl(d["korb"])),
        ("Daten seit", e(uhr(d["seit"])), "Stundenpreise"),
        ("Letzter Import", e(vor(d["letzter_import"], jetzt)), "Korb %s" % uhr(d["letzter_korb"]) if d["letzter_korb"] else "noch kein Korb")]))
    from .analyseseiten import wort
    reihen = []
    markt = lager.Markt(con, konfig)  # Bild und Qualitaet der Items
    ordnung = {w: n for n, w in enumerate(vg.BEFUNDE)}
    for x in sorted(d["items"], key=lambda x: (ordnung.get(x["befund"], 9), -abs(x["eigen"]["aenderung"] or 0), x["name"] or "")):
        if not any(w.get("preis") for w in x["je_markt"].values()):
            continue
        reihen.append(b.zeile(b.item(konfig, x["schluessel"], x["name"] or x["schluessel"], markt=markt), x["eigen"]["preis"], _prozent(x["eigen"]["aenderung"]),
                              *[_prozent(x["je_markt"][m["id"]]["aenderung"]) for m in d["maerkte"]],
                              (wort(x["befund"], BEFUND_FARBE.get(x["befund"], "grau")), ordnung.get(x["befund"], 9)), detail=_detail(x, d)))
    spalten = [b.spalte("Item", "item"), b.spalte("Preis bei uns", "geld", "Billigstes Angebot je Stück, jüngster Stundenpunkt."),
               b.spalte("7 Tage bei uns", "zahl", "Median der letzten 24 Stunden gegen den vor 7 Tagen.")]
    spalten += [b.spalte(m["kurz"], "zahl", "Änderung über 7 Tage in %s (%s)." % (m["kennung"], m["name"] or "–")) for m in d["maerkte"]]
    spalten.append(b.spalte("Befund", "zustand", "Wiederholt sich unsere Bewegung anderswo? Die Regel steht unten unter „Regel und Methode“."))
    t.append(b.tabelle(spalten, reihen, titel="Unser Markt gegen die Vergleichsmärkte", stand=b.datenstand("Korb", d["letzter_korb"], jetzt),
                       leer_text="Noch keine Preise für die Items des Korbs.", sortierbar=True, filterbar=True, kennung="vergleich"))
    t.append(_nachladen_zeile(d, jetzt))
    t.append(_methode(d))
    return "".join(str(x) for x in t)


def _nachladen_zeile(d, jetzt):
    """Eine leise Zeile: letzter erfolgreicher Verlauf je Markt und wie viele Items nach 5 Fehlern bis zum Wiederversuch ruhen."""
    teile = []
    for m in d["maerkte"]:
        n = (d.get("nachladen") or {}).get(m["id"])
        if not n:
            continue
        t = "%s: Verlauf zuletzt %s" % (m["kurz"], vor(n["erfolg"], jetzt) if n["erfolg"] else "noch nie")
        if n["ruht"]:
            t += ", %d Item%s pausiert bis %s" % (n["ruht"], "" if n["ruht"] == 1 else "s", uhr(n["wieder"]))
        teile.append(t)
    return "<p class='leise'>%s</p>" % e(" · ".join(teile)) if teile else ""


