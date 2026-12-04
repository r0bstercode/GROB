"""Gemeinsame Bausteine aller Seiten (UX1; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 2 und 5).

Drei Ebenen: Das Dashboard zeigt, was wichtig ist, die Arbeitsansicht, was man tun kann, das Detail, warum genau. Jede Seite
baut ihre Tabellen, Items, Kurzinfos, Aufklappbereiche, Balken, Reiter, Filter und leeren Zustaende nur mit diesen Funktionen;
Betraege nur mit seiten.geld, Zahlen mit seiten.zahl, Zustaende mit seiten.zustand, Kennzahlen mit seiten.kacheln.

Alle Bausteine geben Html zurueck (eine Unterklasse von str). Gewoehnlicher Text wird beim Einsetzen immer maskiert; nur Html
wird unveraendert uebernommen. Jede Seite bleibt ohne Skript lesbar: Kurzinfos oeffnen per CSS bei Maus, Fokus und Klick,
Aufklappzeilen sind <details>, und das Skript aus seiten.SKRIPT ergaenzt nur Sortieren, Filtern und Escape.
Die Musterseite /muster (seite_muster) zeigt jeden Baustein mit Beispieldaten und den Regeln dazu.
"""

import datetime
import itertools
import re
import time

from . import seiten as _s


class Html(str):
    """Fertiges HTML: Bausteine setzen es unveraendert ein. Alles andere wird maskiert."""
    __slots__ = ()


def html(x):
    """Text als Html (maskiert); Html bleibt, wie es ist."""
    if isinstance(x, Html):
        return x
    return Html(_s.e(x))


def _e(x):
    return x if isinstance(x, Html) else _s.e(x)


# ---------------------------------------------------------------------------
# Belegwoerter: Unsicherheit steht als Wort in der Zeile (Regel 2.2.4)
# ---------------------------------------------------------------------------

BELEGE = ("gemessen", "nachgelesen", "geschätzt", "vermutet", "veraltet", "keine Daten")
_BELEG_AUS = {"gemessen": "gemessen", "nachgelesen": "nachgelesen", "geschätzt": "geschätzt", "geschaetzt": "geschätzt",
              "vermutet": "vermutet", "vermutung": "vermutet", "veraltet": "veraltet", "alt": "veraltet",
              "keine daten": "keine Daten", "unbekannt": "keine Daten", "": "keine Daten"}


def beleg_wort(wort):
    """Das feste Belegwort zu einem Wort der Rechenmodule ('Vermutung' -> 'vermutet'); None, wenn es keins ist."""
    return _BELEG_AUS.get(str(wort or "").strip().lower())


def beleg(wort, info_text=None):
    """Ein Belegwort in der einen leisen Form. Unbekannte Woerter erscheinen, wie sie sind (nichts geht verloren)."""
    w = beleg_wort(wort)
    w = w if w is not None else str(wort)
    warn = " warn" if w in ("veraltet", "keine Daten") else ""
    return Html("<span class='beleg%s'>%s</span>%s" % (warn, _s.e(w), info(info_text) if info_text else ""))


# ---------------------------------------------------------------------------
# Kleine Bausteine
# ---------------------------------------------------------------------------

def kuerze(text, n=40):
    """Text auf hoechstens n Zeichen, an einer Wortgrenze, mit '…'. Den vollen Text traegt dann eine Kurzinfo."""
    t = " ".join(str(text or "").split())
    if len(t) <= n:
        return t
    schnitt = t[:n - 1]
    if t[n - 1] not in " :,;·." and " " in schnitt[n // 2:]:          # mitten im Wort: bis zur letzten Wortgrenze
        schnitt = schnitt.rsplit(" ", 1)[0]
    return schnitt.rstrip(" ,;:·-") + "…"


def datenstand(wort, zeit, jetzt=None):
    """'Marktstand 07:32' (heute) oder 'Marktstand 29.11. 07:32'; einmal je Tabelle im Kopf."""
    if not zeit:
        return "%s: keine Daten" % wort
    heute = datetime.date.fromtimestamp(jetzt or time.time())
    tag = datetime.date.fromtimestamp(zeit)
    return "%s %s" % (wort, time.strftime("%H:%M" if tag == heute else "%d.%m. %H:%M", time.localtime(zeit)))


def info(text, wort=None):
    """Kurzinfo am Info-Zeichen. Erreichbar per Maus (Hover), Klick und Tastatur (Tab, Fokus); ohne Skript per CSS. Das Skript
    schliesst sie zusaetzlich mit Escape und beim zweiten Klick. wort: ein sichtbares Wort davor, z. B. 'unvollständig'."""
    inhalt = _e(text)
    if not inhalt:
        return Html("")
    vorn = ("<span class='info-wort'>%s</span>" % _s.e(wort)) if wort else ""
    return Html("%s<span class='info' tabindex='0' aria-label='Kurzinfo'><span aria-hidden='true'>i</span><span class='info-text' role='tooltip'>%s</span></span>"
                % (vorn, inhalt))


def symbol(begriff, groesse=16):
    """Das Symbol eines Begriffs aus dem einen Symbolsatz (S13, symbole.toml; im Spiel GB.Sym): 16 px im Text und in Tabellenzeilen,
    18 im Menue, 22 in der Itemzeile. Unbekannt oder ohne Bild: leer."""
    from .. import symbole
    return Html(symbole.marke(begriff, groesse))


def wort(text, begriff=None, gruppen=None, groesse=16):
    """Symbol vor dem Wort (Regel: immer davor, nie dahinter). begriff: fester Begriff ('aktion_kaufen'); sonst wird das Wort im
    Symbolsatz gesucht (gruppen wie symbole.WORT_GRUPPEN, z. B. ('taetigkeit',)). Ohne Symbol nur das Wort. text darf Html sein."""
    from .. import symbole
    if begriff is None and not isinstance(text, Html):
        begriff = symbole.nach_wort(text, gruppen or symbole.WORT_GRUPPEN)
    return Html(symbole.marke(begriff, groesse, titel=False) + _e(text)) if begriff else html(text)     # das Wort steht daneben: kein Tooltip


def detail(titel, inhalt, offen=False):
    """Aufklappbereich (<details>) fuer Rechnung und Herleitung."""
    return Html("<details class='detail'%s><summary>%s</summary><div class='detail-inhalt'>%s</div></details>" % (" open" if offen else "", _s.e(titel), _e(inhalt)))


def leer(text):
    """Leerer Zustand in einem Satz."""
    return Html("<p class='leer'>%s</p>" % _e(text))


def verweis(text, href):
    """Ein Link 'weiter' zur Arbeitsansicht ('Alle 82 Aktionen →')."""
    return Html("<a class='weiter' href='%s'>%s →</a>" % (_s.e(href), _e(text)))


def item(konfig, schluessel, name, qualitaet=None, textur=None, markt=None, link=True):
    """Icon, Name in Qualitaetsfarbe, Link zur Item-Seite. Fehlen Qualitaet oder Bild, kommen sie aus markt (lager.Markt)."""
    z = {}
    if markt is not None and schluessel and (not isinstance(qualitaet, int) or textur is None):
        try:
            z = markt.zeile(str(schluessel).split("::")[0]) or {}
        except Exception:
            z = {}
    q = qualitaet if isinstance(qualitaet, int) else z.get("qualitaet")
    q = q if isinstance(q, int) and 0 <= q <= 5 else 1
    t = textur if textur is not None else z.get("textur")
    bild = _s.icon(konfig, t, q, name or schluessel, True)
    text = _s.e(name or schluessel or "?")
    if link and schluessel and str(schluessel)[:2] in ("i:", "p:"):
        return Html("<span class='item'>%s<a class='q%d' href='/item?s=%s'>%s</a>%s</span>" % (bild, q, _s.e(schluessel), text, _spark_marke(schluessel)))
    return Html("<span class='item'>%s<span class='q%d'>%s</span></span>" % (bild, q, text))


# ---------------------------------------------------------------------------
# Kleine Preisgraphen in den Itemzeilen (S3 Teil 2): item() setzt hinter den Namen eine unsichtbare Marke; fuelle_sparks ersetzt nach
# dem Bau einer Seite alle Marken in ihren Tabellen mit einem einzigen Aufruf von preisverlauf.tageswerte. So bekommt jede Itemzeile
# jeder Seite ihren Graphen, ohne dass eine Seite selbst Nummern sammelt. Ausserhalb von Tabellen (Ueberschriften) faellt die Marke weg.
# ---------------------------------------------------------------------------

_RE_TEIL = re.compile(r"<!--ps:(\d+)-->|<table[\s>]|</table>")
SPARK_HOECHSTENS = 600          # mehr Items je Seite: der Rest ohne Graphen (tageswerte bleibt so unter 0,1 s, doku\Preisverlauf-Daten)


def _spark_marke(schluessel):
    """Marke fuer den kleinen Preisgraphen hinter dem Namen, nur fuer Items ('i:123', auch mit Zusatz wie 'i:123::bonus')."""
    s = str(schluessel)
    if not s.startswith("i:"):
        return ""
    ziffern = re.match(r"\d+", s[2:])
    return "<!--ps:%s-->" % int(ziffern.group(0)) if ziffern else ""


def _marken_in_tabellen(html_text):
    """[(match, in_tabelle)] fuer jede Marke; in_tabelle heisst: zwischen <table> und </table> (auch verschachtelt)."""
    tiefe = 0
    aus = []
    for m in _RE_TEIL.finditer(html_text):
        t = m.group(0)
        if t.startswith("<!--"):
            aus.append((m, tiefe > 0))
        elif t.startswith("</"):
            tiefe = max(0, tiefe - 1)
        else:
            tiefe += 1
    return aus


def spark_nummern(html_text):
    """Item-Nummern der Marken in den Tabellen einer Seite, in der Reihenfolge des Auftretens, ohne Doppelte."""
    gesehen = {}
    for m, drin in _marken_in_tabellen(html_text):
        if drin:
            gesehen.setdefault(int(m.group(1)), None)
    return list(gesehen)


def fuelle_sparks(html_text, con, konfig, jetzt, verlauf=None):
    """Ersetzt die Marken von item() in den Tabellen der fertigen Seite durch kleine Preisgraphen (sparkline, 14 Tage). Ein Aufruf
    von preisverlauf.tageswerte fuer alle Items der Seite. Marken ausserhalb von Tabellen, ohne Marktdaten oder ueber
    SPARK_HOECHSTENS fallen ersatzlos weg. verlauf: fertige Werte {item_id: verlauf} (Tests); sonst gerechnet."""
    if "<!--ps:" not in html_text:
        return html_text
    marken = _marken_in_tabellen(html_text)
    nummern = list(dict.fromkeys(int(m.group(1)) for m, drin in marken if drin))[:SPARK_HOECHSTENS]
    if verlauf is None:
        verlauf = {}
        if nummern:
            try:
                from ..auswertung import preisverlauf
                verlauf = preisverlauf.tageswerte(con, konfig, jetzt, nummern, tage=14)
            except Exception:
                from .. import protokoll
                protokoll.fehler("Seite: kleine Preisgraphen nicht gerechnet")
                verlauf = {}
    erlaubt = set(nummern)
    fertig = {}
    teile, ab = [], 0
    for m, drin in marken:
        nr = int(m.group(1))
        if drin and nr in erlaubt and nr not in fertig:
            v = verlauf.get(nr)
            fertig[nr] = sparkline(v) if v is not None else ""
        teile.append(html_text[ab:m.start()])
        teile.append(fertig.get(nr, "") if drin and nr in erlaubt else "")
        ab = m.end()
    teile.append(html_text[ab:])
    return "".join(teile)


def balken(ist, mindest=None, ziel=None, text=None, beschriftung="Bestand"):
    """Bestandsbalken: Fuellung bis ist, Strich bei Mindest und Ziel. Rot unter Mindest, gelb unter Ziel, sonst gruen.
    Als SVG ohne eigene Stilangaben; text steht leise daneben."""
    if not isinstance(ist, (int, float)):
        return Html("<span class='balken'>%s</span>" % beleg("keine Daten"))
    werte = [w for w in (ist, mindest, ziel) if isinstance(w, (int, float)) and w > 0]
    skala = max(werte) if werte else 1
    if isinstance(ziel, (int, float)) and ziel > 0 and ist > ziel:
        skala = max(ziel * 1.25, min(ist, ziel * 2))           # ueber dem Ziel: voller Balken, Ziel bleibt sichtbar
    farbe = "rot" if isinstance(mindest, (int, float)) and ist < mindest else ("gelb" if isinstance(ziel, (int, float)) and ist < ziel else "gruen")
    breite = max(0.0, min(ist, skala)) / skala * 100
    marken = "".join("<rect class='b-marke' x='%.1f' width='0.9' height='8'/>" % min(99.1, w / skala * 100)
                     for w in (mindest, ziel) if isinstance(w, (int, float)) and 0 < w <= skala)
    teile = ["%s %s" % (beschriftung, _zahl(ist))]
    if isinstance(mindest, (int, float)):
        teile.append("Mindest %s" % _zahl(mindest))
    if isinstance(ziel, (int, float)):
        teile.append("Ziel %s" % _zahl(ziel))
    svg = ("<svg viewBox='0 0 100 8' preserveAspectRatio='none' role='img' aria-label='%s'><rect class='b-grund' width='100' height='8' rx='2'/>"
           "<rect class='b-%s' width='%.1f' height='8' rx='2'/>%s</svg>") % (_s.e(", ".join(teile)), farbe, breite, marken)
    return Html("<span class='balken'>%s%s</span>" % (svg, ("<span class='balken-text'>%s</span>" % _e(text)) if text else ""))


def _zahl(x):
    if isinstance(x, float) and not x.is_integer():
        return ("%.1f" % x).replace(".", ",")
    return _s.zahl(x)


def reiter(eintraege, aktiv):
    """Reiter ueber die Adresse (ohne Skript): eintraege [(schluessel, titel, href)]; der aktive traegt aria-current."""
    return Html("<nav class='reiter' aria-label='Reiter'>%s</nav>" % "".join(
        "<a class='%s' href='%s'%s>%s</a>" % ("an" if k == aktiv else "", _s.e(h), " aria-current='page'" if k == aktiv else "", _e(t)) for k, t, h in eintraege))


def beruf(konfig, kennung, name=None, zusatz=""):
    """Ein Beruf mit seinem Bild aus dem Berufsfenster des Spiels und dem Namen. kennung wie in den Rezeptdaten ('alchemy',
    'First Aid'); ohne bekanntes Bild nur der Name. zusatz steht hinter dem Namen (z. B. die noetige Fertigkeit)."""
    from .. import icons
    text = name or kennung or "?"
    nummer = icons.beruf_bild(kennung)
    bild = _s.icon(konfig, nummer, 1, text, True) if nummer else ""
    return Html("<span class='beruf'>%s%s%s</span>" % (bild, _s.e(text), (" " + _s.e(zusatz)) if zusatz else ""))


FILTER_GRUPPEN = ("aktion", "taetigkeit", "beruf", "instanz")      # Woerter einer Filterleiste, die ein Symbol bekommen (S13)


def filterleiste(gruppen):
    """Filter ueber die Adresse (ohne Skript): gruppen [(beschriftung, [(text, href, an)])]. Ein Text, der eine Aktion, Taetigkeit,
    einen Beruf oder eine Instanz nennt ('Kaufen', 'Angeln', 'Alchemie'), bekommt sein Symbol davor (S13); Html bleibt, wie es ist."""
    teile = []
    for beschriftung, wahl in gruppen:
        teile.append("<span>%s %s</span>" % (_e(beschriftung), " ".join(
            "<a class='%s' href='%s'%s>%s</a>" % ("an" if an else "", _s.e(h), " aria-current='true'" if an else "", wort(t, gruppen=FILTER_GRUPPEN))
            for t, h, an in wahl)))
    return Html("<div class='filterleiste'>%s</div>" % "".join(teile))


# ---------------------------------------------------------------------------
# Preisgraphen (S3; Daten aus auswertung.preisverlauf, doku\Preisverlauf-Daten-2026-12-03.md)
# ---------------------------------------------------------------------------

# Farben wie STIL in seiten.py (SVG-Attribute koennen keine CSS-Variablen lesen): Lage gruen/rot wie die Zelle "gegen 14 Tage",
# normal blau wie die Preislinie der Item-Seite, ohne Lage (zu wenig Daten) leise.
FARBE = dict(gruen="#5cc46b", rot="#ee6a5f", gelb="#e3b341", blau="#7ab2ff", gold="#c9a65a", leise="#9aa3ad", text="#e6e8eb", rand="#2c313a",
             grund="#14161a")
LAGE_FARBE = {"günstig": FARBE["gruen"], "teuer": FARBE["rot"], "normal": FARBE["blau"], None: FARBE["leise"]}
WOCHENTAG_KURZ = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
SPARK_BREITE, SPARK_HOEHE = 64, 18


def _datum_kurz(d):
    return "%d.%d." % (d.day, d.month)


def hilfswerte(lo, hi, hoechstens=3):
    """Hoechstens `hoechstens` runde Werte (Kupfer) echt zwischen lo und hi: Schritt 1, 2 oder 5 mal einer Zehnerpotenz Kupfer, der
    kleinste Schritt mit hoechstens so vielen Linien. Ab einer Spanne von 3 g dieselben Linien wie karten._hilfslinien (dort Schritt
    immer ab 1 g); darunter auch Silber- und Kupferschritte, damit billige Items Hilfslinien bekommen."""
    if not hi > lo:
        return []
    schritt = 1
    for _ in range(16):
        for f in (1, 2, 5):
            s = f * schritt
            if (hi - lo) / s <= hoechstens:
                return [k * s for k in range(int(lo // s) + 1, int(hi // s) + 1) if lo < k * s < hi][:hoechstens]
        schritt *= 10
    return []


def tagesstreifen(tage, heute, breite, hoehe):
    """Dezente Tagesstreifen hinter einem Graphen (wie karten.goldbild): heute leicht golden, Wochenende etwas kraeftiger, sonst jeder
    zweite Tag sehr leicht getoent. tage: [datetime.date]. Gibt SVG-Teile (Text)."""
    sp = breite / float(len(tage) or 1)
    s = []
    for i, d in enumerate(tage):
        if d == heute:
            s.append('<rect x="%.1f" y="0" width="%.1f" height="%d" fill="%s" opacity="0.10"/>' % (i * sp, sp, hoehe, FARBE["gold"]))
        elif d.weekday() >= 5:
            s.append('<rect x="%.1f" y="0" width="%.1f" height="%d" fill="%s" opacity="0.06"/>' % (i * sp, sp, hoehe, FARBE["text"]))
        elif i % 2 == 0:
            s.append('<rect x="%.1f" y="0" width="%.1f" height="%d" fill="%s" opacity="0.03"/>' % (i * sp, sp, hoehe, FARBE["text"]))
    return "".join(s)


def tagesleiste(tage, heute):
    """Wochentag und Datum klein unter einem Graphen (wie karten.goldbild_tage, CSS .goldbild .tage): bei 14 und 30 Tagen nur jeder
    zweite bzw. fuenfte Tag, gezaehlt von heute; heute hervorgehoben."""
    n = len(tage)
    schritt = 1 if n <= 7 else (2 if n <= 14 else 5)
    li = []
    for i, d in enumerate(tage):
        if (n - 1 - i) % schritt:
            li.append("<li></li>")
            continue
        text = "%s<br>%s" % (WOCHENTAG_KURZ[d.weekday()], _datum_kurz(d)) if n <= 14 else _datum_kurz(d)
        li.append("<li%s>%s</li>" % (" class='heute'" if d == heute else "", text))
    return Html("<ol class='tage n%d'>%s</ol>" % (n, "".join(li)))


def _laeufe(werte):
    """[(i, wert)] je zusammenhaengendem Stueck ohne Luecke (None bricht)."""
    lauf = []
    for i, w in enumerate(list(werte) + [None]):
        if w is not None:
            lauf.append((i, w))
        elif lauf:
            yield lauf
            lauf = []


def _als_verlauf(verlauf, lage, heute):
    """(werte, lage, heute) aus einem Verlauf von preisverlauf.tageswerte (dict) oder einer Liste von Werten."""
    if isinstance(verlauf, dict):
        return (list(verlauf.get("normal") or ()), verlauf.get("lage") if lage is None else lage,
                verlauf.get("preis") if heute is None else heute)
    return list(verlauf or ()), lage, heute


def sparkline(verlauf, lage=None, heute=None, tage=14, breite=SPARK_BREITE, hoehe=SPARK_HOEHE):
    """Kleiner Preisgraph fuer eine Itemzeile als Inline-SVG (kein Skript, keine Stilangaben noetig).

    verlauf  ein Verlauf aus preisverlauf.tageswerte (es zaehlen normal, lage, preis) oder eine Liste Tageswerte (Kupfer oder None).
    lage     "günstig" | "normal" | "teuer" | None: Farbe der Linie (gruen, blau, rot; ohne Lage leise).
    heute    Preis jetzt fuer die Kurzinfo; ohne: der letzte Tageswert.
    Gezeigt werden die letzten `tage` Werte; Luecken unterbrechen die Linie, ein einzelner Wert zwischen Luecken ist ein Punkt, der
    letzte Wert ist hervorgehoben. Weniger als 2 Werte: ein leerer Platzhalter derselben Groesse (Spalten springen nicht).
    Kurzinfo (<title>): '14 Tage: von 14 s 0 c bis 23 s 69 c, heute 15 s 19 c'."""
    werte, lage, heute = _als_verlauf(verlauf, lage, heute)
    werte = [w if isinstance(w, (int, float)) and not isinstance(w, bool) else None for w in werte[-tage:]]
    da = [w for w in werte if w is not None]
    rahmen = "<svg class='preis-spark' width='%d' height='%d' viewBox='0 0 %d %d' role='img' aria-label='%s'><title>%s</title>%s</svg>"
    if len(da) < 2:
        text = "%d Tage: zu wenig Verlauf" % tage
        return Html(rahmen % (breite, hoehe, breite, hoehe, _s.e(text), _s.e(text), ""))
    lo, hi = min(da), max(da)
    rand = 2.5
    n = len(werte)

    def x(i):
        return rand + (breite - 2 * rand) * (i / float(n - 1) if n > 1 else 0.5)

    def y(w):
        return hoehe / 2.0 if hi == lo else rand + (hoehe - 2 * rand) * (1 - (w - lo) / float(hi - lo))
    farbe = LAGE_FARBE.get(lage, FARBE["leise"])
    s = []
    for lauf in _laeufe(werte):
        if len(lauf) > 1:
            s.append("<polyline fill='none' stroke='%s' stroke-width='1.3' stroke-linejoin='round' points='%s'/>" % (
                farbe, " ".join("%.1f,%.1f" % (x(i), y(w)) for i, w in lauf)))
        else:
            i, w = lauf[0]
            s.append("<circle cx='%.1f' cy='%.1f' r='1' fill='%s'/>" % (x(i), y(w), farbe))
    i_letzt = max(i for i, w in enumerate(werte) if w is not None)
    s.append("<circle class='letzter' cx='%.1f' cy='%.1f' r='2.2' fill='%s'/>" % (x(i_letzt), y(werte[i_letzt]), farbe))
    jetzt = heute if heute else werte[i_letzt]
    text = "%d Tage: von %s bis %s, heute %s%s" % (tage, _s.geld(lo), _s.geld(hi), _s.geld(jetzt), (" (%s)" % lage) if lage in ("günstig", "teuer") else "")
    return Html(rahmen % (breite, hoehe, breite, hoehe, _s.e(text), _s.e(text), "".join(s)))


def _legende_strich(art):
    """Strich vor einem Legendeneintrag mit den Klassen aus STIL (.goldbild .linie ist blau mit .lager; grau ohne eigene Klasse als
    Zeichen in leiser Farbe). Kein SVG: .goldbild svg ist volle Breite."""
    return "<i class='linie lager'></i>" if art == "normal" else "<span class='leise' aria-hidden='true'>━</span> "


def preisgraph(verlauf, jetzt, tage=14, marken=(), breite=520, hoehe=132):
    """Grosser Preisgraph eines Items im Stil des Gold-Graphen der Uebersicht (karten._block_gold): Legende mit den letzten Werten,
    Graph mit Tagesstreifen, 2 bis 3 Hilfslinien bei runden Betraegen, Normalpreis (blau) und Mindestpreis (leise) je Tag, Luecken
    brechen die Linie; darunter die Tage. Maus ueber einem Tag zeigt seine Werte.

    verlauf  ein Verlauf aus preisverlauf.tageswerte (tage, normal, mindest, stunden; mit tage=30 gerechnet, hier gekuerzt).
    tage     14 oder 30.
    marken   eigene Geschaefte [(zeit, preis je Stueck, 'kauf'|'verkauf'[, adresse])], wie seiten.diagramm: ▼ rot gekauft, ● gruen
             verkauft; nur die im Zeitraum. Mit adresse (z. B. '/chargen#c3') ist ein Verkaufspunkt ein Link dorthin.
    Ohne zwei Werte in einer der Linien und ohne Marken: ein leerer Zustand in einem Satz."""
    tage_l = list(verlauf.get("tage") or ())[-tage:]
    normal = list(verlauf.get("normal") or ())[-tage:]
    mindest = list(verlauf.get("mindest") or ())[-tage:]
    stunden = list(verlauf.get("stunden") or ())[-tage:] or [None] * len(tage_l)
    n = len(tage_l)
    heute = datetime.date.fromtimestamp(jetzt)
    if n:
        start = int(time.mktime(tage_l[0].timetuple()))
        ende = int(time.mktime((tage_l[-1] + datetime.timedelta(days=1)).timetuple()))
        marken = [(int(mk[0]), mk[1], mk[2], mk[3] if len(mk) > 3 else None) for mk in (tuple(mk) for mk in marken or ()) if mk[1] and start <= mk[0] < ende]
    else:
        marken = []
    mit_n = sum(1 for w in normal if w is not None)
    mit_m = sum(1 for w in mindest if w is not None)
    if n == 0 or (mit_n < 2 and mit_m < 2 and not marken):
        return leer("In den letzten %d Tagen gibt es zu wenig Marktstände für einen Verlauf." % tage)
    werte = [w for w in normal + mindest if w is not None] + [mk[1] for mk in marken]
    lo, hi = min(werte), max(werte)
    if hi == lo:
        lo, hi = lo * 0.9, hi * 1.1 + 1
    pad = (hi - lo) * 0.10
    lo, hi = max(0, lo - pad), hi + pad
    oben, unten = 4, 4
    sp = breite / float(n)

    def x(i):
        return sp * (i + 0.5)

    def y(w):
        return oben + (hoehe - oben - unten) * (1 - (w - lo) / (hi - lo))
    s = [tagesstreifen(tage_l, heute, breite, hoehe)]
    for w in hilfswerte(lo, hi):
        s.append('<line x1="0" x2="%d" y1="%.1f" y2="%.1f" stroke="%s" stroke-width="1" stroke-dasharray="3 4"/>' % (breite, y(w), y(w), FARBE["rand"]))
        s.append('<text x="3" y="%.1f" fill="%s" font-size="10">%s</text>' % (y(w) - 3, FARBE["leise"], _s.e(_s.geld(int(w), "kurz"))))
    linien = []
    if mit_m >= 2:
        linien.append(("mindest", mindest, FARBE["leise"], 1.3))
    if mit_n >= 2:
        linien.append(("normal", normal, FARBE["blau"], 2))
    for klasse, reihe, farbe, dicke in linien:
        for lauf in _laeufe(reihe):
            if len(lauf) > 1:
                s.append('<polyline class="%s" fill="none" stroke="%s" stroke-width="%s" stroke-linejoin="round" points="%s"/>' % (
                    klasse, farbe, dicke, " ".join("%.1f,%.1f" % (x(i), y(w)) for i, w in lauf)))
            for i, w in lauf:
                s.append('<circle cx="%.1f" cy="%.1f" r="%s" fill="%s"/>' % (x(i), y(w), (2.2 if n <= 14 else 1.6) if klasse == "normal" else 1.2, farbe))
    for zeit, preis, art, ziel in marken:
        cx = (zeit - start) / float(ende - start) * breite
        cy = y(preis)
        if art == "kauf":
            s.append('<path class="kauf" d="M%.1f %.1f l-5 -8 l10 0 z" fill="%s"><title>gekauft zu %s je Stück am %s</title></path>' % (
                cx, cy, FARBE["rot"], _s.e(_s.geld(preis, "genau")), _s.e(_s.uhr(zeit))))
        else:
            punkt = ('<circle class="verkauf" cx="%.1f" cy="%.1f" r="4" fill="%s" stroke="%s" stroke-width="1.5"><title>verkauft zu %s netto je Stück am %s'
                     '</title></circle>' % (cx, cy, FARBE["gruen"], FARBE["grund"], _s.e(_s.geld(preis, "genau")), _s.e(_s.uhr(zeit))))
            s.append('<a href="%s">%s</a>' % (_s.e(ziel), punkt) if ziel else punkt)
    for i, d in enumerate(tage_l):
        teile = ["%s %s%s" % (WOCHENTAG_KURZ[d.weekday()], _datum_kurz(d), " (heute)" if d == heute else "")]
        teile.append("Normalpreis %s" % _s.geld(normal[i]) if normal[i] is not None else "Normalpreis unbekannt")
        teile.append("Mindestpreis %s" % _s.geld(mindest[i]) if mindest[i] is not None else "Mindestpreis unbekannt")
        if stunden[i]:
            teile.append("%d Stundenstände" % stunden[i] if stunden[i] != 1 else "1 Stundenstand")
        s.append('<rect class="tag" x="%.1f" y="0" width="%.1f" height="%d" fill="#ffffff" fill-opacity="0"><title>%s</title></rect>' % (
            i * sp, sp, hoehe, _s.e(" · ".join(teile))))
    svg = '<svg width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="Normalpreis und Mindestpreis je Tag">%s</svg>' % (
        breite, hoehe, breite, hoehe, "".join(s))
    letzt = lambda r: next((w for w in reversed(r) if w is not None), None)
    legende = []
    if mit_n >= 2:
        legende.append("<span>%sNormalpreis <b>%s</b></span>" % (_legende_strich("normal"), _s.e(_s.geld(letzt(normal), "kurz"))))
    if mit_m >= 2:
        legende.append("<span>%sMindestpreis <b>%s</b></span>" % (_legende_strich("mindest"), _s.e(_s.geld(letzt(mindest), "kurz"))))
    if any(mk[2] == "kauf" for mk in marken):
        legende.append("<span>▼ gekauft</span>")
    if any(mk[2] != "kauf" for mk in marken):
        legende.append("<span>● verkauft</span>")
    return Html("<div class='goldbild preisgraph'><p class='legende'>%s</p>%s%s</div>" % ("".join(legende), svg, tagesleiste(tage_l, heute)))


# ---------------------------------------------------------------------------
# Die eine Tabelle
# ---------------------------------------------------------------------------

ARTEN = ("text", "zahl", "geld", "item", "zustand", "aktion")
_KLASSE = {"text": "", "zahl": "z", "geld": "z", "item": "i", "zustand": "s", "aktion": "a"}   # z: rechtsbuendig, feste Ziffernbreite
_nummer = itertools.count(1)


AKTION_GRUPPEN = ("aktion", "zustand", "taetigkeit")      # Gruppen fuer Aktionswoerter, wenn eine Seite sie selbst setzt (symbole=AKTION_GRUPPEN)


def spalte(titel, art="text", info=None, sortierbar=True, geldart="regel", symbole=None):
    """Eine Spalte: Titel, Art (bestimmt Ausrichtung und Format), optional eine kurze Kurzinfo am Kopf.
    geldart (nur Art geld): "regel", "genau" (bis aufs Kupfer: Limit, Preisstufe, Einstellpreis, Gebuehr, Kosten eines Kaufs) oder "kurz".
    symbole: Gruppen des Symbolsatzes, in denen ein Zellentext (kein Html) gesucht wird; gefunden steht das Symbol davor (S13).
    Vorgabe: keine. Die Spalte aktion bleibt reiner Text (<td class='a'>Kaufen</td>); das Symbol davor setzt das Skript der Seite
    aus demselben Symbolsatz (seiten.SKRIPT). Beispiel: symbole=('taetigkeit',) fuer Woerter, die das Skript nicht eindeutig zuordnet."""
    if art not in ARTEN:
        raise ValueError("Spaltenart %r unbekannt (erlaubt: %s)" % (art, ", ".join(ARTEN)))
    if geldart not in _s.GELDARTEN:
        raise ValueError("Geldart %r unbekannt (erlaubt: %s)" % (geldart, ", ".join(_s.GELDARTEN)))
    if symbole is None:
        symbole = ()
    return dict(titel=titel, art=art, info=info, sortierbar=sortierbar, geldart=geldart, symbole=tuple(symbole))


def zeile(*zellen, detail=None, leise=False, kennung=None):
    """Eine Tabellenzeile. detail: Inhalt der Aufklappzeile (Html oder Text). leise: grau und am Ende (erledigt, veraltet).
    kennung: id der Zeile (Sprungziel einer Adresse wie /chargen#c3)."""
    return dict(zellen=list(zellen), detail=detail, leise=leise, kennung=kennung)


def _id(z):
    return (" id='%s'" % _s.e(z["kennung"])) if z.get("kennung") else ""


def _zelle(wert, art, geldart="regel", symbole=()):
    """(html, sortwert). Ein Wert (anzeige, sortwert) setzt den Sortierwert selbst; geld und zahl formatieren Zahlen hier.
    symbole: Gruppen fuer das Symbol vor einem Zellentext (spalte(..., symbole=))."""
    sort = None
    if isinstance(wert, tuple):
        wert, sort = wert
    if wert is None:
        return "<span class='leise'>–</span>", sort
    if isinstance(wert, (int, float)) and not isinstance(wert, bool):
        if art == "geld":
            return _s.e(_s.geld(wert, geldart)), wert if sort is None else sort
        if art == "zahl":
            return _s.e(_zahl(wert)), wert if sort is None else sort
    if symbole and isinstance(wert, str) and not isinstance(wert, Html):
        return wort(wert, gruppen=symbole), sort
    return _e(wert), sort


def tabelle(spalten, zeilen, titel=None, stand=None, leer_text="Keine Einträge.", sortierbar=False, filterbar=False, kennung=None, kopf_zusatz=None,
            klasse=None):
    """Die eine Tabelle fuer alles.

    spalten   [spalte(...)] oder Tupel (titel, art[, info]); art: text, zahl, geld, item, zustand, aktion.
    zeilen    [zeile(...)] oder Listen von Zellen. Zellen: Html, Text (wird maskiert), Zahl (zahl/geld formatieren selbst),
              None ('–'), oder (anzeige, sortwert).
    titel, stand  stehen einmal in der Kopfzeile (caption): 'Heute handeln · Marktstand 07:32'. kopf_zusatz: Html dahinter.
    sortierbar    Klick auf den Spaltenkopf sortiert (Skript); Zahlen nach data-s. filterbar: ein Filterfeld (nur mit Skript sichtbar).
    Hat eine Zeile ein detail, bekommt jede Zeile rechts ein Aufklappzeichen (<details>); die Aufklappzeile steht darunter.
    Ohne Zeilen: die Kopfzeile und ein Satz (leer_text)."""
    zusatz_klasse = (" " + _s.e(klasse)) if klasse else ""         # klasse: weitere Klasse der Tabelle (z. B. "wagen" fuer das Skript)
    spalten = [s if isinstance(s, dict) else spalte(*s) for s in spalten]
    zeilen = [z if isinstance(z, dict) else zeile(*z) for z in zeilen]
    kopf = ""
    if titel or stand or kopf_zusatz:
        kopf = "%s%s%s" % (("<span class='titel'>%s</span>" % _e(titel)) if titel else "", ("<span class='stand'>%s</span>" % _e(stand)) if stand else "",
                           (" " + kopf_zusatz) if kopf_zusatz else "")
    if not zeilen:
        return Html("<div class='tabelle-leer'>%s%s</div>" % (("<p class='kopf'>%s</p>" % kopf) if kopf else "", leer(leer_text)))
    mit_detail = any(z["detail"] for z in zeilen)
    kennung = kennung or "tab%d" % next(_nummer)
    # graue Zeilen (erledigt, veraltet) stehen immer am Ende
    zeilen = [z for z in zeilen if not z["leise"]] + [z for z in zeilen if z["leise"]]
    k = ["<thead><tr>"]
    for s in spalten:
        klasse = _KLASSE[s["art"]]
        k.append("<th scope='col'%s%s%s>%s%s</th>" % ((" class='%s'" % klasse) if klasse else "", " data-sort" if sortierbar and s["sortierbar"] else "",
                                                 " data-art='geld'" if s["art"] == "geld" else "",          # fuer das Skript: in dieser Spalte stehen Betraege (Muenzen)
                                                     _e(s["titel"]), info(s["info"]) if s["info"] else ""))
    if mit_detail:
        k.append("<th class='auf'><span class='unsichtbar'>Einzelheiten</span></th>")
    k.append("</tr></thead>")
    rumpf = []
    for z in zeilen:
        zellen = list(z["zellen"]) + [None] * (len(spalten) - len(z["zellen"]))
        tds = []
        for s, wert in zip(spalten, zellen):
            inhalt, sort = _zelle(wert, s["art"], s.get("geldart", "regel"), s.get("symbole", ()))
            klasse = _KLASSE[s["art"]]
            tds.append("<td%s%s>%s</td>" % ((" class='%s'" % klasse) if klasse else "",
                                            (" data-s='%s'" % _s.e(sort if sort is not None else "")) if s["art"] in ("zahl", "geld") or sort is not None else "", inhalt))
        if mit_detail:
            tds.append("<td class='auf'>%s</td>" % ("<details><summary aria-label='Einzelheiten zeigen' title='Einzelheiten'></summary></details>" if z["detail"] else ""))
            unter = ("<tr class='detail'><td colspan='%d'>%s</td></tr>" % (len(spalten) + 1, _e(z["detail"]))) if z["detail"] else ""
            rumpf.append("<tbody%s%s><tr>%s</tr>%s</tbody>" % (_id(z), " class='leise'" if z["leise"] else "", "".join(tds), unter))
        else:
            rumpf.append("<tr%s%s>%s</tr>" % (_id(z), " class='leise'" if z["leise"] else "", "".join(tds)))
    if not mit_detail:
        rumpf = ["<tbody>%s</tbody>" % "".join(rumpf)]
    feld = ("<input type='search' class='filter' data-tabelle='%s' placeholder='Filtern …' aria-label='Tabelle filtern' hidden>" % kennung) if filterbar else ""
    return Html("%s<table class='tab%s%s' id='%s'>%s%s%s</table>" % (feld, " sortierbar" if sortierbar else "", zusatz_klasse, kennung,
                                                                 ("<caption>%s</caption>" % kopf) if kopf else "", "".join(k), "".join(rumpf)))


# ---------------------------------------------------------------------------
# Musterseite /muster: jeder Baustein mit Beispieldaten und seinen Regeln (Dokumentation fuer die, die Seiten umbauen)
# ---------------------------------------------------------------------------

def _muster_abschnitt(titel, signatur, regel, beispiel):
    return ("<section class='muster'><h2>%s</h2><p><code>%s</code></p><p class='leise'>%s</p><div class='muster-beispiel'>%s</div></section>"
            % (_s.e(titel), _s.e(signatur), _s.e(regel), beispiel))


_MUSTER_SPARKS = (
    ("günstig", [2107, 1970, 1828, 1884, 2369, 2277, 2017, 2134, 2075, 1995, 1849, 1929, 1868, 1803], "günstig", 1519),
    ("normal, mit Lücke", [410, 420, None, None, 405, 398, 415, 430, 425, 418, None, 402, 409, 412], "normal", 411),
    ("teuer", [24000, 23500, 23900, 24100, 25000, 25500, 26000, 25800, 26500, 27000, 27500, 28200, 29000, 30500], "teuer", 31000),
    ("zu wenig Daten", [None] * 11 + [880, 905, 930], None, None),
    ("ein Wert: Platzhalter", [None] * 13 + [1200], None, None),
)


def _muster_verlauf(jetzt):
    """Fester Beispielverlauf ueber 30 Tage fuer die Musterseite (die Daten haengen nur am Datum von jetzt)."""
    heute = datetime.date.fromtimestamp(jetzt)
    normal = [None] * 10 + [2107, 1970, 1828, 1884, 2369, 2277, 2017, 2134, 2075, 1995, 1849, 1929, 1868, 1803, 1811, 1820, None, 1627, 1520, 1506]
    mindest = [None] * 10 + [1868, 1698, 1698, 1798, 1800, 2049, 1890, 2019, 1997, 1887, 1500, 1650, 1672, 1400, 1748, 1764, None, 1481, 1400, 1501]
    return dict(tage=[heute - datetime.timedelta(days=29 - i) for i in range(30)], normal=normal, mindest=mindest,
                stunden=[0] * 10 + [24] * 16 + [0, 21, 18, 4], preis=1519, mitte=1858, mitte_tage=14, abstand=-0.18, lage="günstig")


def seite_muster(con, konfig, jetzt, token=None):
    """Die Musterseite: jeder Baustein mit realistischen Beispieldaten (fest, nicht aus der Datenbank) und einem Absatz Regeln."""
    G = 10000
    t = ["<h1>Muster der Bausteine</h1>",
         "<p class='leise'>Für alle, die Seiten umbauen (UX3 bis UX6). Jede Seite benutzt nur diese Bausteine aus "
         "<code>handel\\fenster\\bausteine.py</code>; Beträge nur über <code>geld</code>, Items nur über <code>item</code>. Die Beispieldaten sind fest "
         "und stammen nicht aus der Datenbank.</p>"]
    t.append(_muster_abschnitt(
        "Drei Ebenen", "Dashboard · Arbeitsansicht · Detail",
        "Das Dashboard (nur die Startseite) zeigt Kennzahlen und höchstens acht Handlungen, je eine Zeile. Die Arbeitsansicht listet: eine Tabelle, eine "
        "Zeile je Sache, sortierbar, filterbar. Das Detail erklärt: ein Satz in der Kurzinfo, die Rechnung in der Aufklappzeile, alles Weitere auf der "
        "Item-Seite. Eine Information hat genau eine Heimat. Karten nur für Kennzahlen, Listen sind Tabellen. Kein Satz in einer Tabellenzelle; was in "
        "jeder Zeile gleich lautet, ist eine Spaltenüberschrift oder steht einmal in der Kopfzeile.", ""))
    raster = "".join("<tr><td><code>--%s</code></td><td>%s</td></tr>" % (n, w) for n, w in (
        ("s1", "12 px: Platzhalter-Icons, Kleinstes"), ("s2", "13 px: Kopfzeilen, Kurzinfos, Nebenzeilen"), ("s3", "14 px: Grundschrift, Tabellen"),
        ("s4", "16 px: Abschnittsüberschriften"), ("s5", "22 px: Seitentitel, Kennzahlen")))
    farben = "".join("<tr><td><code>--%s</code></td><td><span class='%s'>■</span> %s</td></tr>" % (n, k, w) for n, k, w in (
        ("gruen", "t-gruen", "in Ordnung, gedeckt, mehr"), ("gelb", "t-gelb", "Achtung, unter Ziel, veraltet"), ("rot", "t-rot", "fehlt, unter Mindestbestand, weniger"),
        ("blau", "", "Links"), ("gold", "gold", "der eine Akzent: aktiver Bereich, heute, gewählter Reiter")))
    t.append(_muster_abschnitt(
        "Gestaltung", "STIL in seiten.py: Farben, fünf Schriftgrößen, Zeilenhöhe 32 px",
        "Keine eigenen Schriftgrößen und keine style-Attribute an einzelnen Elementen; nur die Variablen und Klassen aus STIL. Dunkel, ruhig, ohne Zierrahmen. "
        "Farbe trägt Bedeutung, nie Schmuck. Gold ist der einzige Akzent.",
        "<div class='zweispaltig'><div><table class='tab'><thead><tr><th>Größe</th><th>Wofür</th></tr></thead><tbody>%s</tbody></table></div>"
        "<div><table class='tab'><thead><tr><th>Farbe</th><th>Bedeutung</th></tr></thead><tbody>%s</tbody></table></div></div>" % (raster, farben)))
    t.append(_muster_abschnitt(
        "Kennzahlen", "seiten.kacheln([(titel, wert_html, hinweis[, farbe])])",
        "Nur für Kennzahlen, höchstens fünf auf dem Dashboard, kein Satz: ein Titel, ein Wert, eine kurze zweite Zeile. Die Farbe (gruen, gelb, rot) färbt nur "
        "die zweite Zeile. Beträge über geld.",
        _s.kacheln([("Gold, alle Charaktere", _s.geld(893 * G + 4800), "heute +%s" % _s.geld(15 * G + 3700, "kurz"), "gruen"),
                    ("Lagerwert", _s.geld(1418 * G + 2500), "davon frei %s" % _s.geld(612 * G, "kurz")),
                    ("Versorgung", "4 von 16 Posten gedeckt", "Rest %s" % _s.geld(172 * G + 9000, "kurz"), "gelb"),
                    ("Raid", "reicht für 0 Abende", "knapp: Flask of the Titans", "rot"),
                    ("Nächster Termin", "in 7 Tagen", "Mindestbestand bis 7.12.")])))
    beispiel = [zeile("Kaufen", item(konfig, "i:13510", "Flask of the Titans", 1), 4, (Html("≤ " + _s.e(_s.geld(24 * G + 9900, "genau"))), 24 * G + 9900),
                      Html("Mindestbestand, teuer +14 % " + info("Bestand 0, Mindestbestand 4: 4 Stück kaufen, obwohl der Preis 14 % über der Mitte der letzten 14 Tage liegt.")),
                      beleg("geschätzt"),
                      detail=Html("<ul><li>Bestand 0 · Mindest 4 · Ziel 8 · Höchst 16.</li><li>Regel: mindest; Preislage: teuer, 14 % gegen die Mitte von 22g 00s.</li></ul>")),
                zeile("Einstellen", item(konfig, "i:12359", "Thorium Bar", 1), 87, (Html("≥ " + _s.e(_s.geld(1607, "genau"))), 1607),
                      Html("Überschuss " + info("87 Stück für 17s 61c je Stück einstellen, 8 Std.")), beleg("gemessen"),
                      detail="Erwartet nach Provision und Gebühren: 17g 80s; beim Händler: 6g 42s."),
                zeile("Zum Händler", item(konfig, "i:7067", "Elemental Earth", 2), 2, None, "Überschuss", beleg("veraltet"), leise=True)]
    t.append(_muster_abschnitt(
        "Tabelle", "tabelle(spalten, zeilen, titel=, stand=, leer_text=, sortierbar=, filterbar=, kopf_zusatz=)",
        "Eine Tabelle für alles. Die Spaltenart bestimmt Ausrichtung und Format: zahl und geld rechtsbündig mit festen Ziffernbreiten (geld und zahl formatieren "
        "Zahlen selbst, sortiert wird nach dem Wert, nicht nach dem Text), item mit Icon, aktion fett, zustand für Belegwörter. Der Datenstand steht einmal in "
        "der Kopfzeile; nur Abweichler tragen ihn in der Zeile. Die Begründung (ein Satz) gehört in eine Kurzinfo, die Rechnung in die Aufklappzeile (detail=). "
        "Graue Zeilen (erledigt, veraltet) stehen am Ende. Der Spaltenkopf hat höchstens eine Kurzinfo. Leer: die Kopfzeile und ein Satz.",
        tabelle([spalte("Aktion", "aktion"), spalte("Item", "item"), spalte("Menge", "zahl"), spalte("Grenze", "geld", "Höchstpreis beim Kauf, Mindestpreis beim Einstellen, je Stück.", geldart="genau"),
                 spalte("Zweck"), spalte("Beleg", "zustand")], beispiel, titel="Heute handeln", stand="Marktstand 07:21", sortierbar=True, filterbar=True)
        + "<p></p>" + tabelle([("Item", "item"), ("fehlt", "zahl"), ("kostet", "geld")], [], titel="Unter Mindestbestand", leer_text="Alle Posten haben ihren Mindestbestand.")))
    t.append(_muster_abschnitt(
        "Item", "item(konfig, schluessel, name, qualitaet=None, textur=None, markt=None, link=True)",
        "Icon (nur aus daten\\icons, sonst Anfangsbuchstaben), Name in Qualitätsfarbe, Link zur Item-Seite. Fehlen Qualität oder Bild, holt item sie aus markt.",
        " &nbsp; ".join(item(konfig, s, n, q) for s, n, q in (("i:12359", "Thorium Bar", 1), ("i:7067", "Elemental Earth", 2), ("i:12360", "Arcanite Bar", 2),
                                                             ("i:13510", "Flask of the Titans", 1)))))
    t.append(_muster_abschnitt(
        "Beträge und Zahlen", "seiten.geld(kupfer, art) · seiten.zahl(n) · spalte(..., \"geld\", geldart=)",
        "Jeder Betrag geht durch geld, jede Stückzahl durch zahl (Geldregel D-G3, gleich wie im Spiel). art \"regel\": ab 1 g Gold und Silber; "
        "\"genau\" bis aufs Kupfer für alles, wonach am AH gehandelt wird (Limit, Preisstufe, Einstellpreis, Gebühr, Kosten eines Kaufs); "
        "\"kurz\" ab 100 g ganzes Gold für Achsen, Legenden und die kleine Zeile einer Kennzahl. Potenzial heißt nie Gewinn, solange nichts verkauft ist.",
        "%s · %s · %s · %s · %s · %s Stück" % (_s.geld(893 * G + 4812), _s.geld(893 * G + 4812, "genau"), _s.geld(893 * G + 4812, "kurz"), _s.geld(1761),
                                            _s.geld(46), _s.zahl(12345))))
    t.append(_muster_abschnitt(
        "Kurzinfo", "info(text, wort=None)",
        "Ein Satz am Info-Zeichen: per Maus, per Klick und per Tastatur (Tab) erreichbar, ohne Skript lesbar; Escape schließt. Für die Begründung einer Zeile, "
        "die Erklärung eines Spaltenkopfs, die Quelle einer Zahl. Nie für etwas, das man zum Handeln braucht: Unsicherheit steht als Wort davor (wort=).",
        "Grenze %s &nbsp; Datenlage %s" % (info("Eine Preisgrenze ist eine Grenze, kein Preis von jetzt: Vor dem Kauf zeigt das AH, was es wirklich kostet."),
                                           info("Keine öffentlichen Marktdaten: Investition, Schmiede und Chancen fehlen.", "unvollständig"))))
    t.append(_muster_abschnitt(
        "Belegwörter", "beleg(wort, info_text=None) · BELEGE",
        "Feste Wörter, eine leise Form: gemessen, nachgelesen, geschätzt, vermutet, veraltet, keine Daten. 'Vermutung' wird 'vermutet'. veraltet und keine Daten "
        "sind gelb. Das Wort steht sichtbar in der Zeile; die Erklärung darf in die Kurzinfo.",
        " · ".join(beleg(w) for w in BELEGE)))
    t.append(_muster_abschnitt(
        "Zustand", "seiten.zustand(schluessel, wert=None, zusatz='')",
        "Die gemeinsame Zustandssprache von Seite und Addon: Symbol aus dem Symbolsatz (zustand_<schlüssel>, wie GB.Status im Spiel), Wort, Farbe. "
        "Fehlt das Bild, steht das alte Zeichen.",
        " ".join(_s.zustand(k) for k in ("bereit", "pruefen", "unter_grenze", "reserviert", "haendler"))))
    t.append(_muster_abschnitt(
        "Symbole", "symbol(begriff, groesse=16) · wort(text, begriff=None, gruppen=None) · spalte(..., symbole=) · kacheln([(..., farbe, begriff)])",
        "Ein Symbolsatz für Seite und Spiel (symbole.toml, im Spiel GB.Sym). Das Symbol steht immer vor dem Wort, bei Beträgen die Münze hinter "
        "der Zahl. Größe je Zeilenart: 16 px in Text und Tabellen, 18 im Menü, 22 in der Itemzeile. Spalten der Art aktion und Filterleisten "
        "setzen es von selbst, wenn das Wort im Symbolsatz steht; sonst wort(text, 'aktion_kaufen'). Wo Platz ist, steht das Wort dabei.",
        " &nbsp; ".join(wort(w, k) for w, k in (("Kaufen", "aktion_kaufen"), ("Einstellen", "aktion_einstellen"), ("Herstellen", "aktion_herstellen"),
                                                 ("Angeln", "taetigkeit_angeln"), ("Alchemie", "beruf_alchemy"), ("Onyxia's Lair", "instanz_onyxia"),
                                                 ("in der Post", "zustand_post"), ("unterwegs", "zustand_unterwegs"), ("Fehler", "zustand_fehler")))
        + " &nbsp; " + _s.e(_s.geld(893 * G + 4812, "genau"))))
    t.append(_muster_abschnitt(
        "Aufklappen", "detail(titel, inhalt, offen=False)",
        "Ein Aufklappbereich für Rechnung, Herleitung, Quellen. In Tabellen übernimmt das die Aufklappzeile (zeile(..., detail=)).",
        detail("Rechnung ansehen", Html("Menge × 0,95 × Normalpreis, minus 5 % Provision, minus erwartete verlorene Gebühren."))))
    t.append(_muster_abschnitt(
        "Bestandsbalken", "balken(ist, mindest=None, ziel=None, text=None)",
        "Schmaler Balken für Bestand gegen Mindest- und Zielbestand: rot unter Mindest, gelb unter Ziel, sonst grün; Striche zeigen Mindest und Ziel. "
        "Die Zahlen stehen daneben oder in der Kurzinfo; der Balken ersetzt keine Zahl.",
        "<ul class='profile'><li>Flask %s</li><li>Elixir %s</li><li>Juju %s</li><li>Ohne Zahl %s</li></ul>" % (
            balken(0, 4, 8, "0 von 4"), balken(6, 4, 8, "6 von 8"), balken(12, 4, 8, "12, Ziel 8"), balken(None))))
    t.append(_muster_abschnitt(
        "Kleiner Preisgraph", "sparkline(verlauf, lage=None, heute=None, tage=14)",
        "In jeder Itemzeile, 64 × 18 px: Normalpreis je Tag der letzten 14 Tage (Median der stündlichen Mindestpreise, wie „gegen 14 Tage“), "
        "der letzte Punkt hervorgehoben. Farbe nach Lage gegen die Mitte der letzten 14 Tage: grün günstig, blau normal, rot teuer, grau zu "
        "wenig Daten. Lücken unterbrechen die Linie. Unter zwei Werten bleibt ein leerer Platz gleicher Breite. Maus darüber: von, bis, heute. "
        "Daten: auswertung.preisverlauf.tageswerte (eine Abfrage für alle Items der Seite).",
        "<ul class='profile'>%s</ul>" % "".join("<li>%s %s</li>" % (_s.e(n), sparkline(w, l, h)) for n, w, l, h in _MUSTER_SPARKS)))
    t.append(_muster_abschnitt(
        "Großer Preisgraph", "preisgraph(verlauf, jetzt, tage=14, marken=())",
        "Auf der Item-Seite, im Stil des Gold-Graphen der Übersicht: Normalpreis (blau) und Mindestpreis (grau) je Tag über 14 oder 30 Tage, "
        "Tagesstreifen, Hilfslinien bei runden Beträgen, eigene Käufe (▼) und Verkäufe (●) als Punkte, darunter die Tage. Maus über einem "
        "Tag zeigt seine Werte. Gleiche Quelle wie der kleine Graph.",
        preisgraph(_muster_verlauf(jetzt), jetzt, 14, marken=[(jetzt - 2 * 86400, 1480, "kauf"), (jetzt - 5 * 86400, 2290, "verkauf")])
        + preisgraph(_muster_verlauf(jetzt), jetzt, 30)))
    t.append(_muster_abschnitt(
        "Reiter und Filter", "reiter([(schluessel, titel, href)], aktiv) · filterleiste([(beschriftung, [(text, href, an)])])",
        "Reiter und Filter gehen über die Adresse (z. B. /empfehlungen?r=kaufen) und funktionieren ohne Skript; der Server liest den Wert und rendert. "
        "Das Textfilterfeld einer Tabelle (filterbar=True) ist eine Bequemlichkeit des Skripts und ohne Skript verborgen.",
        reiter([("alle", "Alle", "/muster"), ("kaufen", "Kaufen", "/muster?r=kaufen"), ("verkaufen", "Verkaufen", "/muster?r=verkaufen")], "alle")
        + filterleiste([("Zweck", [("alle", "/muster", True), ("Versorgung", "/muster?z=versorgung", False), ("Handel", "/muster?z=handel", False)]),
                        ("Zeit", [("5 min", "/muster?t=5", False), ("15 min", "/muster?t=15", False)])])))
    t.append(_muster_abschnitt(
        "Leerer Zustand", "leer(text)", "Ein Satz, der sagt, was das bedeutet. „Nichts zu tun“ ist ein gültiger Zustand.",
        leer("Nichts zu tun. Weiterspielen.")))
    t.append(_muster_abschnitt(
        "Skript", "seiten.SKRIPT (vom Rahmen eingebettet), seiten.ohne_skript(html)",
        "Selbst geschrieben, in der Seite, lädt nichts. Es sortiert Tabellen mit sortierbar=True (Zahlen nach data-s), filtert Tabellen mit filterbar=True und "
        "schließt Kurzinfos mit Escape oder zweitem Klick. Sonst nichts. Jede Seite muss ohne das Skript vollständig lesbar sein; der Test dafür nimmt "
        "ohne_skript. Die Inhaltsrichtlinie des Servers erlaubt nur genau dieses Skript (Hash).", ""))
    return _s.rahmen("Muster", "".join(t), neu_laden=0, nav="muster")
