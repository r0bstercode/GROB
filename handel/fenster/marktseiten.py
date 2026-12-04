"""Hilfen zu den oeffentlichen Marktdaten fuer die Arbeitsansichten: Datenstand-Hinweis, Itembilder, schlichtes HTML aus dem
Markdown der Berichte und die Teile der Investitionsrechnung (Handeln › Chancen, handelnseiten.py) sowie der oeffentliche
Preisverlauf der Item-Seite (marktansicht.py).

Die alten Seiten (ganzes AH, Chancen, Aktivitaeten, Importprotokoll) sind in den Arbeitsansichten aufgegangen und hier entfernt
(D-1, 03.12.2026); ihre Adressen leiten weiter (seiten.ALT_ADRESSEN).

Drei Zeichen, ueberall gleich:  ■ fremde Marktbeobachtung (Angebotspreise eines Marktstands)  ◇ Modell (Marktwert des Anbieters)
● eigener Verkauf (▼ eigener Kauf) aus der TSM-Buchhaltung.
"""

import re

from .. import netz
from ..auswertung import investition, marktdaten
from ..sammler import oeffentlich
from .seiten import e, geld, zahl, uhr, vor

QUELLE = "Marktdaten: Forever AH (forever-ah.com), aus Blizzards Battle.net API."

# S18: Adresse der Itemseite bei Wowhead (Fassung Forever; leitet auf die Itemseite weiter). Dieselbe Adresse steht im Addon
# (GrobMarkt.lua, WOWHEAD_ITEM). Das Programm baut nur den Link und ruft selbst nichts ab (netz.py bleibt unberuehrt).
WOWHEAD_ITEM = "https://www.wowhead.com/forever/item=%d"


def wowhead_adresse(nr):
    """Adresse der Itemseite bei Wowhead fuer eine Item-Nummer, oder None ohne gueltige Nummer."""
    try:
        nr = int(nr)
    except (TypeError, ValueError):
        return None
    return WOWHEAD_ITEM % nr if nr > 0 else None


def wowhead_link(nr):
    """Link "Auf Wowhead ansehen" fuer die Item-Seite, oder "" ohne gueltige Nummer. target=_blank: im Browser ein neuer Reiter, im
    Programmfenster der Standardbrowser (programmfenster: OPEN_EXTERNAL_LINKS_IN_BROWSER); das GROB-Fenster bleibt auf der Seite."""
    adresse = wowhead_adresse(nr)
    if not adresse:
        return ""
    return "<a href='%s' target='_blank' rel='noopener noreferrer' title='Öffnet im Browser'>Auf Wowhead ansehen ↗</a>" % e(adresse)


def _texturen(con):
    aus = {}
    for z in con.execute("SELECT s.schluessel, i.texture, i.quality FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.texture IS NOT NULL"):
        g = re.fullmatch(r"i:(\d+)", z[0])
        if g:
            aus[int(g.group(1))] = (z[1], z[2])
    return aus


def stand_hinweis(con, konfig, jetzt, m):
    """Eine Zeile zum Datenstand: Zeit, Alter und ob der Markt geprueft ist. Rot, wenn zu alt oder ungeprueft."""
    s = marktdaten.letzter_stand(con, m) if m else None
    if s is None:
        return "<p class='hinweis'>Noch keine öffentlichen Marktdaten. Schalter 2 ist %s. Abruf: %s</p>" % ("an" if netz.an(konfig) else "aus", e(abruf_text()))
    alt = jetzt - s["quellzeit"]
    t = "Marktstand %s (%s), %s" % (uhr(s["quellzeit"]), vor(s["quellzeit"], jetzt), e(m["kennung"]))
    if alt > marktdaten.ALT_AB:
        t = "<span class='t-rot'>%s – zu alt für eine Entscheidung</span>" % t
    if not m.get("geprueft"):
        t += " · <span class='t-rot'>Markt nicht gegen TSM geprüft: keine Hinweise aus diesen Daten</span>"
    return "<p class='leise'>%s · %s</p>" % (t, e(QUELLE))


# ---------------------------------------------------------------------------
# Item-Seite: oeffentlicher Preisverlauf
# ---------------------------------------------------------------------------

def verlauf_svg(reihe, marktwert, marken, breite=1100, hoehe=340):
    """Preisverlauf aus den oeffentlichen Stundenpunkten: ■ Mindestpreis (Linie mit Quadraten) und Median (grau), ◇ Marktwert als
    gestrichelte Linie mit Raute, ● eigene Verkaeufe und ▼ eigene Kaeufe. Unten die gelistete Menge als Flaeche."""
    punkte = [p for p in reihe if p["min"]]
    marken = [x for x in marken if x[1]]
    if not punkte:
        return "<p class='leise'>Keine öffentlichen Stundenpunkte für dieses Item.</p>"
    t0, t1 = punkte[0]["zeit"], punkte[-1]["zeit"]
    marken = [x for x in marken if t0 - 3 * 86400 <= x[0] <= t1 + 86400]
    t0, t1 = min([t0] + [x[0] for x in marken]), max([t1] + [x[0] for x in marken])
    werte = sorted([p["min"] for p in punkte] + [p["median"] for p in punkte if p["median"]])
    lo, hi = werte[0], werte[min(len(werte) - 1, int(len(werte) * 0.98))]      # einzelne Mondpreise sprengen die Achse nicht
    for w in [x[1] for x in marken] + ([marktwert] if marktwert else []):
        lo, hi = min(lo, w), max(hi, w)
    if hi == lo:
        hi = lo + 1
    lo, hi = max(0, lo - (hi - lo) * 0.08), hi + (hi - lo) * 0.08
    links, rechts, oben, unten, mengenhoehe = 96, 16, 14, 30, 46
    yb = hoehe - unten - mengenhoehe - 8

    def x(t):
        return links + (breite - links - rechts) * ((t - t0) / (t1 - t0) if t1 > t0 else 0.5)

    def y(w):
        return oben + (yb - oben) * (1 - (min(w, hi) - lo) / (hi - lo))

    s = []
    for i in range(5):
        w = lo + (hi - lo) * i / 4
        s.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#2c313a"/><text x="%d" y="%.1f" fill="#9aa3ad" font-size="13" text-anchor="end">%s</text>' % (
            links, breite - rechts, y(w), y(w), links - 8, y(w) + 4, e(geld(int(w), "kurz"))))
    groesste = max(p["menge"] or 0 for p in punkte) or 1
    flaeche = ["%.1f,%d" % (x(punkte[0]["zeit"]), hoehe - unten)] + ["%.1f,%.1f" % (x(p["zeit"]), hoehe - unten - mengenhoehe * (p["menge"] or 0) / groesste) for p in punkte] + [
        "%.1f,%d" % (x(punkte[-1]["zeit"]), hoehe - unten)]
    s.append('<polygon class="menge" points="%s" fill="#7ab2ff" opacity="0.18"/><text x="%d" y="%d" fill="#9aa3ad" font-size="12">■ gelistete Stück, höchstens %s</text>' % (
        " ".join(flaeche), links + 6, hoehe - unten - mengenhoehe + 10, zahl(groesste)))
    for feld, farbe, dicke in (("median", "#9aa3ad", 1.2), ("min", "#7ab2ff", 2)):
        lauf, vor_zeit = [], None
        for p in punkte + [None]:
            # eine Luecke von mehr als 90 Minuten unterbricht die Linie: dort fehlt ein Marktstand
            if p is not None and p[feld] and (vor_zeit is None or p["zeit"] - vor_zeit <= oeffentlich.LUECKE):
                lauf.append("%.1f,%.1f" % (x(p["zeit"]), y(p[feld])))
            else:
                if len(lauf) > 1:
                    s.append('<polyline fill="none" stroke="%s" stroke-width="%s" points="%s"/>' % (farbe, dicke, " ".join(lauf)))
                lauf = ["%.1f,%.1f" % (x(p["zeit"]), y(p[feld]))] if p is not None and p[feld] else []
            vor_zeit = p["zeit"] if p is not None else None
    schritt = max(1, len(punkte) // 60)
    for p in punkte[::schritt]:
        s.append('<rect class="beobachtung" x="%.1f" y="%.1f" width="5" height="5" fill="#7ab2ff"><title>■ %s: Mindestpreis %s, Median %s, %s Stück</title></rect>' % (
            x(p["zeit"]) - 2.5, y(p["min"]) - 2.5, e(uhr(p["zeit"])), e(geld(p["min"])), e(geld(p["median"])), zahl(p["menge"])))
    if marktwert:
        s.append('<line class="modell" x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#c79bff" stroke-width="1.4" stroke-dasharray="6 5"/>' % (links, breite - rechts, y(marktwert), y(marktwert)))
        cx, cy = breite - rechts - 8, y(marktwert)
        s.append('<path class="modell" d="M%.1f %.1f l6 -6 l6 6 l-6 6 z" fill="none" stroke="#c79bff" stroke-width="1.6"><title>◇ Modell: Marktwert des Anbieters %s</title></path>' % (cx - 6, cy, e(geld(marktwert))))
    for zeit, preis, art in marken:
        cx, cy = x(zeit), y(preis)
        if art == "kauf":
            s.append('<path class="kauf" d="M%.1f %.1f l-6 -10 l12 0 z" fill="#ee6a5f"><title>▼ von dir gekauft zu %s je Stück am %s</title></path>' % (cx, cy, e(geld(preis, "genau")), e(uhr(zeit))))
        else:
            s.append('<circle class="verkauf" cx="%.1f" cy="%.1f" r="5" fill="#5cc46b" stroke="#14161a" stroke-width="1.5"><title>● von dir verkauft zu %s netto je Stück am %s</title></circle>' % (
                cx, cy, e(geld(preis)), e(uhr(zeit))))
    s.append('<text x="%d" y="%d" fill="#9aa3ad" font-size="13">%s</text><text x="%d" y="%d" fill="#9aa3ad" font-size="13" text-anchor="end">%s</text>' % (
        links, hoehe - 9, e(uhr(t0)), breite - rechts, hoehe - 9, e(uhr(t1))))
    return '<svg class="diagramm" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="Öffentlicher Preisverlauf">%s</svg>' % (breite, hoehe, breite, hoehe, "".join(s))


# ---------------------------------------------------------------------------
# Chancen: Bericht als HTML und Teile der Investitionsrechnung
# ---------------------------------------------------------------------------

def _md(text):
    """Wandelt das selbst erzeugte Markdown der Berichte in schlichtes HTML: Ueberschriften, Tabellen, Listen, fett, Code."""
    def zeile(x):
        x = e(x)
        x = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", x)
        # {{...}}: Herkunft einer Zahl, aufklappbar statt in der Zeile (kein Skript noetig)
        x = re.sub(r"\s*\{\{(.+?)\}\}", r"<details class='herkunft'><summary class='leise klein'>Herkunft</summary><span class='leise klein'>\1</span></details>", x)
        return re.sub(r"`(.+?)`", r"<code>\1</code>", x)
    aus, tabelle, liste = [], False, False
    for roh in text.split("\n"):
        ist_tabelle, ist_liste = roh.startswith("|"), roh.startswith("- ")
        if tabelle and not ist_tabelle:
            aus.append("</table>")
            tabelle = False
        if liste and not ist_liste:
            aus.append("</ul>")
            liste = False
        if ist_tabelle:
            zellen = [c.strip() for c in roh.strip().strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in zellen):
                continue
            if not tabelle:
                aus.append("<table><tr>%s</tr>" % "".join("<th>%s</th>" % zeile(c) for c in zellen))
                tabelle = True
            else:
                aus.append("<tr>%s</tr>" % "".join("<td>%s</td>" % zeile(c) for c in zellen))
        elif ist_liste:
            if not liste:
                aus.append("<ul>")
                liste = True
            aus.append("<li>%s</li>" % zeile(roh[2:]))
        elif roh.startswith("#"):
            stufe = len(roh) - len(roh.lstrip("#"))
            aus.append("<h%d>%s</h%d>" % (min(3, stufe), zeile(roh[stufe:].strip()), min(3, stufe)))
        elif roh.strip():
            aus.append("<p>%s</p>" % zeile(roh))
    return "".join(aus + (["</table>"] if tabelle else []) + (["</ul>"] if liste else []))


def _investition_kopf(inv):
    """Womit der Durchlauf gerechnet hat: Raidbedarf, Gold des einkaufenden Charakters, Zahl der gerechneten Rezepte, Erfolgskontrolle."""
    z = []
    r = inv.get("raid")
    if r and r["echt"] and r["abgezogen"]:
        z.append("<b>Raidbedarf zuerst:</b> %s für %s gehen vorher vom Budget ab (%s)." % (
            geld(r["abgezogen"]), e(", ".join("%d × %s" % (x["fehlt"], x["name"]) for x in r["zeilen"])), e(r["herkunft"])))
    elif r and r["echt"]:
        z.append("<b>Raidbedarf:</b> %s" % ("Für den angelegten Raid fehlt heute nichts." if not r["einkauf"] else
                                            "Der Einkauf für den angelegten Raid (%s) ist nicht abgezogen, weil <code>raid_zuerst</code> aus ist." % geld(r["einkauf"])))
    elif r:
        z.append("<b>Raidbedarf:</b> Es ist kein Raid angelegt, abgezogen ist nichts. Der Beispielkorb aus der Einstellung würde heute %s kosten (Mengen angenommen)." % geld(r["einkauf"]))
    g = inv.get("gold")
    if g:
        z.append("<b>Gold:</b> %s hat laut letzter Lesung %s (%s)%s.%s" % (
            e(g["charakter"]), geld(g["kupfer"]), uhr(g["zeit"]), "" if g["festgelegt"] else ", der reichste Charakter",
            (" <span class='t-rot'>Das Budget liegt darüber.</span>") if inv["budget"] > g["kupfer"] else ""))
    else:
        z.append("<b>Gold:</b> Kein Goldstand bekannt; das Budget ist nicht gegen echtes Gold geprüft.")
    if inv.get("kandidaten"):
        z.append("<b>Gerechnet:</b> %s Rezepte, davon %s aus der Vorauswahl deiner eigenen Rezepte. Hier stehen die besten drei, alle im Marktbericht." % (
            zahl(inv["gerechnet"]), zahl(inv["kandidaten"])))
    lohnt = (inv.get("erfolg") or {}).get("lohnt")
    if lohnt and lohnt["faelle"]:
        z.append("<b>Erfolgskontrolle:</b> Von %s früheren Rechnungen „geht auf“ ging%s %s später wirklich auf (historische Simulation mit Angebotspreisen)." % (
            zahl(lohnt["faelle"]), "" if lohnt["aufgegangen"] == 1 else "en", zahl(lohnt["aufgegangen"])))
    else:
        z.append("<b>Erfolgskontrolle:</b> Noch keine entschiedenen Fälle. Jede Rechnung wird festgehalten und nach 24 Stunden am Preisverlauf gemessen.")
    return "<p class='leise klein'>%s</p>" % "<br>".join(z)


def _wochentage_html(w, tage):
    """Die Wochentage eines Rezepts fuer das aufklappbare Detail: je Wochentag die Abweichung, mit Zahl der Tage; Muster fett."""
    if not w:
        return "Preisverlauf des Produkts: %d %s.<br>" % (tage, "Tag" if tage == 1 else "Tage")
    zeilen = []
    zutat = w.get("zutat") or {}
    for name, d in (("Produkt", w.get("produkt")), (zutat.get("name"), zutat.get("muster"))):
        if not name:
            continue
        if not d:
            zeilen.append("%s: noch kein voller Tag Preisverlauf, kein Wochentag auswertbar." % e(name))
            continue
        teile = []
        for x in d["je"]:
            text = "%s %+.0f %% (%d)" % (x["name"], x["prozent"], x["n"])
            teile.append("<b>%s</b>" % text if x["muster"] else text)
        zeilen.append("%s, Mindestpreis je Wochentag gegen den Median aus %d Tagen (in Klammern die beobachteten Tage): %s. %s" % (
            e(name), d["tage"], ", ".join(teile),
            "Fett ist ein Muster: mindestens %d Tage, größer als die Streuung und als die Provision." % investition.MUSTER_TAGE if any(x["muster"] for x in d["je"]) else
            "Keines davon ist ein Muster, alles Hypothesen."))
    return "<br>".join(zeilen) + "<br>"


def _danach_html(d):
    """Was Rob seit der ersten Rechnung dieses Rezepts laut TSM-Buchhaltung wirklich gekauft und verkauft hat. Nur Fakten."""
    if not d or not (d["kaeufe"]["buchungen"] or d["verkaeufe"]["buchungen"]):
        return ""
    return "Seit der ersten Rechnung (%s) laut TSM-Buchhaltung: Zutaten gekauft %s Stück für %s, Produkt verkauft %s Stück für %s. Ob das zusammengehört, ist nicht belegt.<br>" % (
        uhr(d["seit"]), zahl(d["kaeufe"]["stueck"]), geld(d["kaeufe"]["kupfer"]), zahl(d["verkaeufe"]["stueck"]), geld(d["verkaeufe"]["kupfer"]))




def abruf_text():
    """Der Abruf-Hinweis je nach Installationsart (konfig.befehl)."""
    from .. import konfig as _k
    return _k.befehl("import")
