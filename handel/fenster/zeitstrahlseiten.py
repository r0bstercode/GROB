"""Zeitstrahl (S12): die grosse Historie als eigene Seite /zeitstrahl. Gerechnet wird in auswertung.zeitstrahl; hier wird nur
gezeichnet, als SVG vom Server wie der Gold-Graph der Uebersicht (karten.goldbild) und der Preisgraph (bausteine.preisgraph), ohne
eigenes Skript.

Aufbau: Kennzahlen, Filterleiste (Zeitraum, Stand oder Gewinn je Tag, Linien, Marken), der Graph mit Tagesstreifen (wie S7),
Hilfslinien, Linien je Charakter, Summe, Lagerwert und Vermoegen, Terminen als senkrechte Linie und Marken als Symbol an der Linie
des Charakters (Kurzinfo bei Maus, Klick fuehrt zum Tag) mit einer feinen senkrechten Ereignislinie vom Fuss bis zur untersten Marke
des Tages (wie im Spiel), darunter die Ereignisse als Tabelle und "So wird gerechnet".

Adresse: /zeitstrahl?t=7|30|90|alle&m=stand|gewinn&l=<Linien>&k=<Marken>. l und k sind Listen mit Komma; fehlt ein Parameter, gilt
die Vorgabe (Linien: Summe, Lagerwert und alle Charaktere; Marken: alle). "-" heisst: keine.
"""

import datetime
import time

from .. import symbole
from ..auswertung import zeitstrahl as zs
from . import bausteine as b, seiten
from .analyseseiten import adresse, teil, wahl
from .seiten import e, geld, rahmen, zahl

PFAD = "/zeitstrahl"
BREITE, HOEHE = 1100, 360
OBEN, UNTEN = 74, 30                 # oben Platz fuer die Marken ueber der hoechsten Linie, unten fuer die Tage
F = b.FARBE
ZEITRAUM = (("7", "7 Tage", 7), ("30", "30 Tage", 30), ("90", "90 Tage", 90), ("alle", "alles", 0))
ANSICHT = (("stand", "Stand"), ("gewinn", "Gewinn je Tag"))
# Charakterlinien in der Textfarbe, unterschieden am Strich (Farben nur aus der Tabelle der Gestaltungsregeln)
STRICHE = (("", "━"), ("6 4", "╍"), ("2 3", "┅"), ("10 3 2 3", "─"))
LINIE_STANDARD = ("summe", "lager")      # dazu alle Charaktere


# ---------------------------------------------------------------------------
# Adressen
# ---------------------------------------------------------------------------

def _liste(text):
    return [x for x in (text or "").split(",") if x and x != "-"]


def zeitraum(q):
    """(schluessel, tage) des Zeitraums aus der Adresse; tage 0 = alles."""
    t = wahl(q, "t", 5)
    t = t if t in [z[0] for z in ZEITRAUM] else str(zs.STANDARD_ZEITRAUM)
    return t, dict((z[0], z[2]) for z in ZEITRAUM)[t]


def _zustand(q, charaktere):
    """(zeitraum_schluessel, tage, ansicht, linien set, marken set) aus der Adresse."""
    t, tage = zeitraum(q)
    m = wahl(q, "m", 10)
    m = m if m in dict(ANSICHT) else "stand"
    roh_l = (q or {}).get("l")
    linien = set(_liste(wahl(q, "l", 120))) if roh_l is not None else set(LINIE_STANDARD) | {"c%d" % i for i in range(len(charaktere))}
    roh_k = (q or {}).get("k")
    marken = set(_liste(wahl(q, "k", 120))) & set(zs.ARTEN) if roh_k is not None else set(zs.ARTEN)
    return t, tage, m, linien, marken


def _adresse(t, m, linien, marken, anzahl_c):
    standard_l = set(LINIE_STANDARD) | {"c%d" % i for i in range(anzahl_c)}
    werte = dict(t="" if t == str(zs.STANDARD_ZEITRAUM) else t, m="" if m == "stand" else m)
    if set(linien) != standard_l:
        werte["l"] = ",".join(sorted(linien)) or "-"
    if set(marken) != set(zs.ARTEN):
        werte["k"] = ",".join(a for a in zs.ARTEN if a in marken) or "-"
    return adresse(PFAD, **werte)


def ziel(mk):
    """Wohin ein Klick auf eine Marke fuehrt: Runden zu den Aktivitaeten (Taetigkeit, Charakter, Tag), alles andere zum Tag unter
    Analysen (Tagesabschluss)."""
    if mk.get("runde_art"):
        return adresse("/aktivitaeten", r="runden", a=mk["runde_art"], c=mk.get("name") or "", tag=mk["tag"])
    return adresse("/analysen", r="tag", tag=mk["tag"])


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

WOCHENTAG = b.WOCHENTAG_KURZ


def _kurz(d):
    return "%d.%d." % (d.day, d.month)


def _reihen(daten, ansicht, linien):
    """[(schluessel, name, werte, farbe, dicke, strich, deckkraft)] der gezeigten Linien, Summe zuletzt (oben)."""
    l = daten["linien"]
    g = "_gewinn" if ansicht == "gewinn" else ""
    aus = []
    for i, c in enumerate(l["charaktere"]):
        k = "c%d" % i
        if k in linien:
            aus.append((k, c["name"], l["gold" + g][c["schluessel"]], F["text"], 1.3, STRICHE[i % len(STRICHE)][0], 0.75))
    if "lager" in linien:
        aus.append(("lager", "Lagerwert", l["lager" + g], F["blau"], 1.6, "", 1))
    if "verm" in linien:
        aus.append(("verm", "Vermögen", l["vermoegen" + g], F["gruen"], 1.6, "", 1))
    if "summe" in linien:
        aus.append(("summe", "Gold, alle", l["summe" + g], F["gold"], 2.2, "", 1))
    return aus


def _beschriftungs_schritt(n):
    return 1 if n <= 7 else (2 if n <= 14 else (5 if n <= 31 else (7 if n <= 62 else 14)))


def _symbol_svg(konfig, mk, cx, cy, g):
    """Das Bild einer Marke: Item-Bild (Drop, Handel) oder der Begriff aus dem Symbolsatz; ohne Bild ein Punkt."""
    datei = None
    if mk.get("bild") and konfig is not None and (konfig.daten / "icons" / ("%d.png" % mk["bild"])).exists():
        datei = mk["bild"]
    eintrag = symbole.eintrag(mk.get("symbol")) if datei is None and mk.get("symbol") else None
    if eintrag and "datei" in eintrag and konfig is not None and (konfig.daten / "icons" / ("%d.png" % eintrag["datei"])).exists():
        datei = eintrag["datei"]
    rahmen_ = "<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' rx='3' fill='%s' stroke='%s' stroke-width='1'/>" % (
        cx - g / 2 - 1.5, cy - g / 2 - 1.5, g + 3, g + 3, F["grund"], F["rand"])
    if datei:
        return rahmen_ + "<image href='/icon/%d.png' x='%.1f' y='%.1f' width='%d' height='%d'/>" % (datei, cx - g / 2, cy - g / 2, g, g)
    if eintrag and "zeichen" in eintrag:
        farbe = {"gruen": F["gruen"], "gelb": F["gelb"], "rot": F["rot"], "leise": F["leise"], "blau": F["blau"], "text": F["text"],
                 "gold": F["gold"]}.get(eintrag.get("farbe"), F["text"])
        return rahmen_ + "<text x='%.1f' y='%.1f' fill='%s' font-size='%d' text-anchor='middle'>%s</text>" % (cx, cy + g * 0.35, farbe, g, e(eintrag["zeichen"]))
    return "<circle cx='%.1f' cy='%.1f' r='%.1f' fill='%s' stroke='%s' stroke-width='1.5'/>" % (cx, cy, g / 3, F["gold"], F["grund"])


def _marke_text(mk):
    kopf = "%s · %s%s" % (zs.ART_NAME.get(mk["art"], mk["art"]), mk["titel"], (" · " + mk["name"]) if mk.get("name") else "")
    return "\n".join([kopf] + list(mk["zeilen"]))


def graph(daten, konfig, jetzt, ansicht="stand", linien=(), marken_arten=zs.ARTEN):
    """Der grosse Graph als Inline-SVG (Modulkopf). Ohne Werte in den gezeigten Linien: ein leerer Zustand."""
    tage = daten["tage"]
    n = len(tage)
    heute = datetime.date.fromtimestamp(jetzt)
    reihen = _reihen(daten, ansicht, linien)
    werte = [w for r in reihen for w in r[2] if w is not None]
    if not werte:
        return b.leer("Für diese Linien gibt es im Zeitraum keine Werte. Wähle oben eine Linie oder einen längeren Zeitraum.")
    lo, hi = min(werte), max(werte)
    if ansicht == "gewinn":
        lo, hi = min(lo, 0), max(hi, 0)
    if hi == lo:
        lo, hi = lo - 10000, hi + 10000
    pad = (hi - lo) * 0.06
    lo, hi = (lo - pad if ansicht == "gewinn" else max(0, lo - pad)), hi + pad
    sp = BREITE / float(n)
    unten_y = HOEHE - UNTEN

    def x(i):
        return sp * (i + 0.5)

    def y(w):
        return OBEN + (unten_y - OBEN) * (1 - (w - lo) / (hi - lo))
    s = [b.tagesstreifen(tage, heute, BREITE, HOEHE)]
    for w in b.hilfswerte(lo, hi):
        s.append("<line x1='0' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='1' stroke-dasharray='3 4'/>" % (BREITE, y(w), y(w), F["rand"]))
        s.append("<text x='3' y='%.1f' fill='%s' font-size='11'>%s</text>" % (y(w) - 3, F["leise"], e(geld(int(w), "kurz") if w else "0")))
    if ansicht == "gewinn" and lo < 0 < hi:
        s.append("<line x1='0' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='1'/>" % (BREITE, y(0), y(0), F["leise"]))
    # Termine: senkrechte Linie am Tag
    index = {d.isoformat(): i for i, d in enumerate(tage)}
    for tm in daten.get("termine") or ():
        i = index.get(tm["tag"])
        if i is None:
            continue
        s.append("<g class='termin'><title>%s</title><line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='1.5' stroke-dasharray='5 3'/>"
                 "<text x='%.1f' y='%d' fill='%s' font-size='11'>%s</text></g>" % (
                     e("%s am %s: %s" % (tm["art"] or "Termin", _kurz(tage[i]), tm["titel"])), x(i), x(i), 4, unten_y, F["gelb"], x(i) + 4, 14, F["gelb"],
                     e(b.kuerze(tm["art"] or tm["titel"], 24))))
    # Kurzinfo je Tag (unter Linien und Marken)
    je_tag = zs.je_tag([mk for mk in daten["marken"] if mk["art"] in marken_arten], n)
    for i, d in enumerate(tage):
        teile = ["%s %s%s" % (WOCHENTAG[d.weekday()], _kurz(d), " (heute)" if d == heute else "")]
        for r in reversed(reihen):
            w = r[2][i]
            teile.append("%s %s" % (r[1], ("+" if ansicht == "gewinn" and w > 0 else "") + geld(w, "kurz") if w is not None else "unbekannt"))
        anz = len((je_tag.get(d.isoformat()) or {}).get("marken") or ())
        if anz:
            teile.append("%d %s" % (anz, "Ereignis" if anz == 1 else "Ereignisse"))
        s.append("<rect class='tag' x='%.1f' y='0' width='%.1f' height='%d' fill='#ffffff' fill-opacity='0'><title>%s</title></rect>" % (
            i * sp, sp, HOEHE, e("\n".join(teile))))
    # Linien; Luecken brechen die Linie
    for k, name, reihe, farbe, dicke, strich, deck in reihen:
        lauf = []
        for i, w in enumerate(list(reihe) + [None]):
            if w is not None:
                lauf.append((x(i), y(w)))
                continue
            if len(lauf) > 1:
                s.append("<polyline class='%s' fill='none' stroke='%s' stroke-width='%s'%s stroke-opacity='%s' stroke-linejoin='round' points='%s'/>" % (
                    e(k), farbe, dicke, (" stroke-dasharray='%s'" % strich) if strich else "", deck, " ".join("%.1f,%.1f" % p for p in lauf)))
            elif lauf:
                s.append("<circle cx='%.1f' cy='%.1f' r='2' fill='%s'/>" % (lauf[0][0], lauf[0][1], farbe))
            lauf = []
    # Marken an der Linie des Charakters (sonst an der Summe, sonst oben); gebuendelt als Zahl
    anker_reihe = {r[0]: r[2] for r in reihen}
    c_index = {c["schluessel"]: "c%d" % i for i, c in enumerate(daten["linien"]["charaktere"])}
    g = int(max(9, min(16, sp - 3)))
    belegt = {}
    unterste = {}                    # je Tag die Unterkante der untersten Marke (fuer die Ereignislinie)
    marken_svg = []
    for tag, d in sorted(je_tag.items()):
        i = index.get(tag)
        if i is None:
            continue

        def anker(mk):
            for k in (c_index.get(mk.get("charakter")), "summe"):
                w = (anker_reihe.get(k) or [None] * n)[i] if k else None
                if w is not None:
                    return y(w)
            return OBEN - 4
        for gruppe in d["gruppen"]:
            a = min(anker(mk) for mk in gruppe)
            stufe = belegt.get(i, 0)
            belegt[i] = stufe + 1
            cy = max(g / 2 + 3, a - g / 2 - 5 - stufe * (g + 4))
            unterste[i] = max(unterste.get(i, 0), cy + g / 2 + 2)
            if len(gruppe) == 1:
                mk = gruppe[0]
                marken_svg.append("<a href='%s' class='marke %s'><title>%s</title>%s</a>" % (e(ziel(mk)), e(mk["art"]), e(_marke_text(mk) + "\nKlick: zum Tag"),
                                                                                  _symbol_svg(konfig, mk, x(i), cy, g)))
                continue
            arten = {mk["art"] for mk in gruppe}
            kopf = ("%s ×%d" % (zs.ART_NAME.get(gruppe[0]["art"], gruppe[0]["art"]), len(gruppe))) if len(arten) == 1 else "%d Ereignisse" % len(gruppe)
            text = "%s am %s\n" % (kopf, _kurz(tage[i])) + "\n".join(
                "• %s%s%s" % ("" if len(arten) == 1 else zs.ART_NAME.get(mk["art"], mk["art"]) + ": ", mk["titel"], (" (%s)" % mk["name"]) if mk.get("name") else "")
                for mk in gruppe[:14])
            if len(gruppe) > 14:
                text += "\n… und %d weitere" % (len(gruppe) - 14)
            text += "\nKlick: zum Tag"
            if len(arten) == 1:
                # eine Art: ihr Symbol (das Bild der wertvollsten Marke) mit der Zahl daneben
                vorn = max(gruppe, key=lambda mk: mk.get("wert") or 0)
                ziel_ = ziel(vorn) if all(ziel(mk) == ziel(vorn) for mk in gruppe) else adresse("/analysen", r="tag", tag=tag)
                marken_svg.append("<a href='%s' class='marke gruppe %s'><title>%s</title>%s<circle cx='%.1f' cy='%.1f' r='6' fill='%s' stroke='%s' stroke-width='1'/>"
                         "<text x='%.1f' y='%.1f' fill='%s' font-size='9' font-weight='600' text-anchor='middle'>%d</text></a>" % (
                             e(ziel_), e(vorn["art"]), e(text), _symbol_svg(konfig, vorn, x(i), cy, g), x(i) + g / 2 + 1, cy - g / 2, F["grund"], F["gold"],
                             x(i) + g / 2 + 1, cy - g / 2 + 3, F["text"], len(gruppe)))
            else:
                marken_svg.append("<a href='%s' class='marke buendel'><title>%s</title><circle cx='%.1f' cy='%.1f' r='%.1f' fill='%s' stroke='%s' stroke-width='1.5'/>"
                         "<text x='%.1f' y='%.1f' fill='%s' font-size='%d' font-weight='600' text-anchor='middle'>%d</text></a>" % (
                             e(adresse("/analysen", r="tag", tag=tag)), e(text), x(i), cy, g / 2 + 1.5, F["grund"], F["gold"],
                             x(i), cy + g * 0.3, F["text"], max(8, g - 5), len(gruppe)))
    # Ereignislinien: fein und senkrecht vom Fuss bis zur untersten Marke des Tages, unter den Marken
    for i, oben in sorted(unterste.items()):
        if oben < unten_y:
            s.append("<line class='ereignislinie' x1='%.1f' x2='%.1f' y1='%.1f' y2='%d' stroke='%s' stroke-opacity='0.45' stroke-width='1'/>" % (
                x(i), x(i), oben, unten_y, F["leise"]))
    s.extend(marken_svg)
    # Tage am Fuss
    schritt = _beschriftungs_schritt(n)
    for i, d in enumerate(tage):
        if (n - 1 - i) % schritt:
            continue
        text = "%s %s" % (WOCHENTAG[d.weekday()], _kurz(d)) if n <= 14 else _kurz(d)
        s.append("<text x='%.1f' y='%d' fill='%s' font-size='11' text-anchor='middle'%s>%s</text>" % (
            x(i), HOEHE - 9, F["text"] if d == heute else F["leise"], " font-weight='600'" if d == heute else "", e(text)))
    svg = "<svg width='%d' height='%d' viewBox='0 0 %d %d' role='img' aria-label='Zeitstrahl: %s je Tag mit Ereignissen'>%s</svg>" % (
        BREITE, HOEHE, BREITE, HOEHE, "Gewinn" if ansicht == "gewinn" else "Gold und Lagerwert", "".join(s))
    return b.Html("<div class='goldbild'>%s</div>" % svg)


def legende(daten, ansicht, linien):
    """Die Linien mit ihrem letzten Wert (Stand) bzw. der Summe im Zeitraum (Gewinn)."""
    teile = []
    for k, name, reihe, farbe, dicke, strich, deck in reversed(_reihen(daten, ansicht, linien)):
        da = [w for w in reihe if w is not None]
        if ansicht == "gewinn":
            w = sum(da) if da else None
            wert = (("+" if w > 0 else "") + geld(w, "kurz")) if w is not None else "–"
        else:
            wert = geld(da[-1], "kurz") if da else "–"
        if k == "summe":
            zeichen = "<i class='linie'></i>"
        elif k == "lager":
            zeichen = "<i class='linie lager'></i>"
        elif k == "verm":
            zeichen = "<span class='t-gruen' aria-hidden='true'>━</span> "
        else:
            zeichen = "<span aria-hidden='true'>%s</span> " % STRICHE[int(k[1:]) % len(STRICHE)][1]
        teile.append("<span>%s%s <b>%s</b></span>" % (zeichen, e(name), e(wert)))
    return b.Html("<div class='goldbild'><p class='legende'>%s%s</p></div>" % (
        "".join(teile), "<span class='leise'>%s</span>" % ("Summe im Zeitraum" if ansicht == "gewinn" else "letzter Stand")))


# ---------------------------------------------------------------------------
# Teile der Seite
# ---------------------------------------------------------------------------

def _filter(daten, t, m, linien, marken):
    c = daten["linien"]["charaktere"]
    n = len(c)

    def kipp(menge, k):
        return (set(menge) - {k}) if k in menge else (set(menge) | {k})
    gruppen = [("Zeitraum", [(name, _adresse(k, m, linien, marken, n), k == t) for k, name, _ in ZEITRAUM]),
               ("Ansicht", [(name, _adresse(t, k, linien, marken, n), k == m) for k, name in ANSICHT])]
    l = [("Gold, alle", "summe"), ("Lagerwert", "lager"), ("Vermögen", "verm")] + [(x["name"], "c%d" % i) for i, x in enumerate(c)]
    gruppen.append(("Linien", [(name, _adresse(t, m, kipp(linien, k), marken, n), k in linien) for name, k in l]))
    gruppen.append(("Ereignisse", [(b.wort(zs.ART_NAME[a], zs.ART_SYMBOL.get(a)), _adresse(t, m, linien, kipp(marken, a), n), a in marken) for a in zs.ARTEN]))
    return b.filterleiste(gruppen)


def _kacheln(daten):
    l = daten["linien"]

    def letzt(reihe):
        return next((w for w in reversed(reihe) if w is not None), None)

    def erst(reihe):
        return next((w for w in reihe if w is not None), None)

    def unter(reihe):
        a, z = erst(reihe), letzt(reihe)
        if a is None or z is None:
            return "keine Werte im Zeitraum"
        return "%s%s im Zeitraum" % ("+" if z - a > 0 else "", geld(z - a, "kurz"))
    anzahl = len(daten["marken"])
    return seiten.kacheln([
        ("Gold, alle Charaktere", e(geld(letzt(l["summe"]))) if letzt(l["summe"]) is not None else "–", unter(l["summe"])),
        ("Lagerwert", e(geld(letzt(l["lager"]))) if letzt(l["lager"]) is not None else "–", unter(l["lager"])),
        ("Vermögen", e(geld(letzt(l["vermoegen"]))) if letzt(l["vermoegen"]) is not None else "–", "Gold und Lagerwert"),
        ("Ereignisse", zahl(anzahl), "im Zeitraum, alle Arten")])


def tabelle(daten, konfig, marken_arten):
    """Die Ereignisse des Zeitraums, neueste zuerst; geschaetzt (Potenzial) und Gold (eingenommen/ausgegeben) getrennt."""
    zeilen = []
    for mk in sorted((m for m in daten["marken"] if m["art"] in marken_arten), key=lambda m: -(m["zeit"] or 0)):
        d = datetime.date.fromisoformat(mk["tag"])
        art = b.Html("%s%s" % (symbole.marke(mk.get("symbol") or zs.ART_SYMBOL.get(mk["art"]), 16, konfig, titel=False), e(zs.ART_NAME.get(mk["art"], mk["art"]))))
        was = b.Html("%s%s" % (seiten.icon(konfig, mk["bild"], mk.get("qualitaet"), mk["titel"], True) if mk.get("bild") else "", e(mk["titel"])))
        detail = b.Html("<ul>%s</ul>%s" % ("".join("<li>%s</li>" % e(z) for z in mk["zeilen"]), b.verweis("zum Tag", ziel(mk))))
        zeilen.append(b.zeile((e("%s %s" % (WOCHENTAG[d.weekday()], _kurz(d))), mk["tag"] + time.strftime(" %H:%M", time.localtime(mk["zeit"] or 0))),
                              mk.get("name") or None, art, was, mk["geschaetzt"], mk["gold"] if mk["gold"] else None, detail=detail))
    return b.tabelle([b.spalte("Tag"), b.spalte("Charakter"), b.spalte("Art"), b.spalte("Was"),
                      b.spalte("geschätzt", "geld", "Münzen und Beute zum heutigen Preis: Potenzial, kein ausgezahltes Gold."),
                      b.spalte("Gold", "geld", "Echtes Gold: eingenommen (Verkauf, ausgezahlter Teil der Beute) oder ausgegeben (Kauf, mit Minus).")],
                     zeilen, titel="Ereignisse im Zeitraum", stand="%s Einträge" % zahl(len(zeilen)), sortierbar=True, filterbar=len(zeilen) > 12,
                     leer_text="Keine Ereignisse in diesem Zeitraum und Filter.", kennung="zeitstrahl-ereignisse")


def _so_gerechnet(daten):
    s = daten["schwellen"]
    p = lambda a: "%d %%" % round((1 - a) * 100)
    saetze = [
        "<p>Gold: je Charakter der Stand am Ende jedes Tages (heute: bisher), wie im Tagesabschluss; die Goldstände von TSM sind auf ganze Gold gerundet. "
        "Gewinn je Tag: Gold am Tagesende minus Gold vor Tagesbeginn. Lagerwert: der gespeicherte Wert des Tages, wie auf der Lagerseite. "
        "Vermögen: Gold und Lagerwert zusammen, nur an Tagen, an denen beides bekannt ist.</p>",
        "<p>Ereignisse: „viel“ und „groß“ misst das Programm an deinem eigenen Verlauf. Sammeltag: der geschätzte Ertrag des Tages liegt im "
        "obersten Viertel deiner Tage dieser Tätigkeit, über deinem Schnitt und bei mindestens %s. Großer Drop: der Stückwert liegt in den obersten %s deiner Funde, "
        "mindestens %s je Stück. Großer Verkauf oder Kauf: die Summe eines Items an einem Tag liegt in den obersten %s, mindestens %s. "
        "Massenherstellung: eine Charge mit mindestens %d Herstellungen. Bei weniger als %d Vergleichswerten gilt nur der Mindestwert.</p>" % (
            e(geld(s["sammeln"][1])), p(s["drop"][0]), e(geld(s["drop"][1])), p(s["handel"][0]), e(geld(s["handel"][1])), s["herstellen"], s["min_werte"]),
        "<p>„Geschätzt“ bewertet Beute zum heutigen Preis, wie unter Aktivitäten; das ist Potenzial, kein ausgezahltes Gold. „Gold“ ist echtes Gold. "
        "Ein Rezept zählt als gelernt, wenn das Programm es bei einem Charakter neu sieht, dessen Beruf es schon kannte; der Tag ist der Tag, an dem es "
        "das bemerkt hat. Bei mehr als %d Tagen im Zeitraum stehen mehrere Ereignisse eines Tages als Zahl, sonst ab %d.</p>" % (zs.BUENDEL_LANG, zs.BUENDEL_MAX + 1),
        "<p>Noch nicht im Zeitstrahl, weil Daten fehlen:</p><ul>%s</ul>" % "".join("<li><b>%s</b>: %s</li>" % (e(n), e(t)) for n, t in daten["fehlt"]),
    ]
    return b.detail("So wird gerechnet", b.Html("".join(saetze)))


def _termin_zeile(daten):
    nt = daten.get("naechster_termin")
    if not nt:
        return ""
    d = datetime.date.fromisoformat(nt["tag"])
    return "<p class='leise klein'>Nächster Termin: %s am %s %s (in %d %s): %s</p>" % (
        e(nt["art"] or "Termin"), WOCHENTAG[d.weekday()], _kurz(d), nt["in_tagen"], "Tag" if nt["in_tagen"] == 1 else "Tagen", e(nt["titel"]))


def _inhalt(con, konfig, jetzt, q):
    daten = zs.zeitstrahl(con, konfig, jetzt, zeitraum(q)[1])
    t, _, m, linien, marken = _zustand(q, daten["linien"]["charaktere"])
    teile = [_kacheln(daten), _filter(daten, t, m, linien, marken), legende(daten, m, linien), graph(daten, konfig, jetzt, m, linien, marken),
             _termin_zeile(daten), tabelle(daten, konfig, marken), _so_gerechnet(daten)]
    return "".join(str(x or "") for x in teile)


def seite_zeitstrahl(con, konfig, jetzt, token=None, reiter="", q=None):
    """Die Seite /zeitstrahl (Modulkopf). q: erste Werte der Adressparameter (t, m, l, k)."""
    kopf = ("<h1>Zeitstrahl%s</h1>" % b.info("Deine Historie Tag für Tag: Gold je Charakter, Lagerwert und Vermögen, dazu Symbole an Tagen mit etwas "
                                               "Besonderem. Maus über einem Tag oder Symbol zeigt, was war; ein Klick führt zum Tag."))
    return rahmen("Zeitstrahl", kopf + str(teil("Zeitstrahl", _inhalt, con, konfig, jetzt, q or {}) or ""), neu_laden=0, nav="zeitstrahl")
