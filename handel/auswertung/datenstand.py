"""Datenstand je Funktion und Uebersicht "Was das Programm schon weiss" (VT7f, Plan Verteilung Abschnitt 10). Nur lesen.

Drei Zustaende, gleich in Seite und Addon:
  voll            alle Quellen da, genug Tage
  eingeschraenkt  mit Grund in einem einfachen Satz ("Preisverlauf erst 3 von 14 Tagen")
  noch_nicht      mit dem, was fehlt ("eigene Verkaufsquote ab 5 eigenen Angeboten")
Ohne TSM fehlt nicht alles, sondern Bestimmtes: Darum gibt es keinen pauschalen Hinweis, sondern einen Zustand je Funktion.

Hier stehen nur Daten und Texte (Python-Strukturen), keine Seite. Jede Tabelle darf fehlen (frische oder fremde Datenbank).
Dazu die Hilfen fuer Empfehlungen (Abschnitt 10 Punkt 6): zustand_aus_werten macht aus den Marktwerten einer Empfehlung
(marktquelle.Wert) einen Zustand, sortiere haelt eingeschraenkte Empfehlungen sichtbar, aber nicht ueber gleichwertigen mit vollen Daten.
"""

import time

from . import marktquelle, rechnen
from .. import sprache
from ..sprache import t as T

VOLL, EINGESCHRAENKT, NOCH_NICHT = "voll", "eingeschraenkt", "noch_nicht"
RANG = {VOLL: 0, EINGESCHRAENKT: 1, NOCH_NICHT: 2}
TEXT = {VOLL: "voll", EINGESCHRAENKT: "eingeschränkt", NOCH_NICHT: "noch nicht"}

FUNKTIONEN = (
    ("preise", "Preise"),
    ("preisverlauf", "Preisverlauf"),
    ("verkaufschance", "Verkaufschance"),
    ("eigene_quote", "Eigene Verkaufsquote"),
    ("bestaende", "Bestände"),
    ("rezepte", "Rezepte"),
    ("buchhaltung", "Buchhaltung"),
    ("gold_je_stunde", "Gold je Stunde"),
)

PREISE_FRISCH = 3 * 3600         # juenger: Preise gelten als aktuell
VERLAUF_TAGE = 14
REGION_FRISCH = 3 * 86400
EIGENE_QUOTE_VOLL = 10           # ab so vielen Items mit eigener Quote gilt die Funktion als voll
BUCHHALTUNG_TAGE = 14
GOLD_RUNDEN = 3                  # wie rundenhistorie.MIN_RUNDEN
ORTE = (("tasche", "Taschen"), ("bank", "Bank"), ("post", "Post"))
# Englisch (Daten.lua in der Sprache des Spiels, handel\sprache.py); die Seite bleibt deutsch.
TITEL_EN = {"preise": "Prices", "preisverlauf": "Price history", "verkaufschance": "Sell chance", "eigene_quote": "Own sell rate",
            "bestaende": "Stock", "rezepte": "Recipes", "buchhaltung": "Bookkeeping", "gold_je_stunde": "Gold per hour"}
ORTE_EN = {"tasche": "bags", "bank": "bank", "post": "mailbox"}

# Gruende zum Datenstand einer Empfehlung (marktquelle.Wert.grund, zustand_aus_werten, kandidaten.datenstand_von, engine), deutsch und
# englisch: grund_text uebersetzt damit auch Gruende, die deutsch gespeichert sind (Tabelle entscheidung der Engine).
_TSM = marktquelle.GRUND_TSM_FEHLT                 # "keine Verkaufszahlen der Region (TSM fehlt)"
_TSM_EN = "no regional sales data (TSM missing)"
GRUENDE = [
    ("Preisdatei (TSM) ist %s alt", "Price file (TSM) is %s old"),
    ("Preisverlauf erst %d von %d Tagen", "Price history only %d of %d days"),
    ("Verkaufszahl geschätzt aus Angeboten: " + _TSM, "Sales estimated from offers: " + _TSM_EN),
    ("aus verschwundenen Angeboten mit Abschlag: " + _TSM, "From vanished offers, discounted: " + _TSM_EN),
    ("Verkaufschance geschätzt: " + _TSM, "Sell chance estimated: " + _TSM_EN),
    (_TSM, _TSM_EN),
    ("Regionsvergleich fehlt (TSM fehlt)", "No regional comparison (TSM missing)"),
    ("Wert der Grundform (Varianten teilt sich der Marktanbieter)", "Value of the base item (the market source merges variants)"),
    ("Güte der Marktwerte unbekannt", "Quality of the market values unknown"),
    ("keine Marktdaten", "no market data"),
    ("kein Normalpreis bekannt", "no normal price known"),
    ("nicht im Stand der Preisdatei", "not in the price file"),
    ("keine Preisdatei (TSM)", "no price file (TSM)"),
    ("Normalpreis der Region gibt es nur aus der Preisdatei (TSM)", "The regional normal price comes only from the price file (TSM)"),
    ("keine Verkaufszahlen bekannt", "no sales numbers known"),
    ("keine Verkaufsquote bekannt", "no sell rate known"),
    ("kein Preis bekannt", "no price known"),
    ("%s fehlt", "%s missing"),
    ("%s geschätzt", "%s estimated"),
]
_DAUER = {"Minuten": "minutes", "Stunden": "hours", "Tage": "days", "Tagen": "days"}


def _teil(w):
    """Ein Platzhalter eines gespeicherten Grunds auf Englisch: eine Dauer ("12 Stunden") oder ein Kuerzel ("vpt"); sonst None."""
    import re
    m = re.fullmatch(r"(\d+) (Minuten|Stunden|Tagen?)", w)
    if m:
        return "%s %s" % (m.group(1), _DAUER[m.group(2)])
    if re.fullmatch(r"\d+ (minutes|hours|days)", w) or re.fullmatch(r"[A-Za-z_]{1,12}", w):
        return w
    return None


def grund_text(grund):
    """Ein Grund zum Datenstand einer Empfehlung in der geltenden Sprache. Deutsch: unveraendert. Englisch: nach GRUENDE, auch mit
    einem Itemnamen davor ("Black Lotus: Preisverlauf erst 3 von 14 Tagen", engine.entscheide.datenstand_von). Unbekannt: None (dann
    steht im Spiel nur der Zustand, kein deutscher Satz)."""
    if not grund or not sprache.englisch():
        return grund
    s = str(grund)
    x = sprache.uebersetze(s, GRUENDE, _teil)
    if x is not None:
        return x
    teile = s.split(": ")
    for i in range(1, len(teile)):                       # "Name: Grund"; Namen koennen selbst ": " enthalten ("Recipe: ...")
        x = sprache.uebersetze(": ".join(teile[i:]), GRUENDE, _teil)
        if x is not None:
            return "%s: %s" % (": ".join(teile[:i]), x)
    return None


OHNE_REZEPTFENSTER = {"herbalism", "skinning", "fishing"}     # Sammelberufe ohne Herstellfenster
GLEICHWERTIG = 0.10              # Empfehlungen, deren Wert hoechstens 10 % auseinander liegt, gelten als gleichwertig


def _tabelle_da(con, name):
    try:
        return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None
    except Exception:
        return False


def _eins(con, sql, args=(), standard=None):
    try:
        z = con.execute(sql, args).fetchone()
        return z[0] if z is not None and z[0] is not None else standard
    except Exception:
        return standard


def _dauer(sekunden):
    if sekunden < 2 * 3600:
        return T("%d Minuten", "%d minutes") % max(1, sekunden // 60)
    if sekunden < 2 * 86400:
        return T("%d Stunden", "%d hours") % (sekunden // 3600)
    return T("%d Tage", "%d days") % (sekunden // 86400)


def _stand(zustand, grund=None, wert=None, ziel=None, einheit=None, tipp=None, nutzen=0, quellen=None, teile=None):
    """Ein Datenstand. fortschritt: (wert, ziel, einheit) fuer einen Balken; tipp: der eine Satz, der hier am meisten bringt; nutzen: wie viel
    der Tipp bringt (0..100, fuer die Auswahl des einen Tipps der Uebersicht)."""
    return dict(zustand=zustand, text=TEXT[zustand], grund=grund, fortschritt=dict(wert=wert, ziel=ziel, einheit=einheit) if ziel else None,
                tipp=tipp, nutzen=nutzen if zustand != VOLL else 0, quellen=quellen or [], teile=teile or [])


# ---------------------------------------------------------------------- je Funktion

def _tsm_zeit(con, konfig, tag, markt_art="realm"):
    try:
        markt = konfig["markt"]["realm"] if markt_art == "realm" else konfig["markt"]["region"]
    except Exception:
        return None
    return _eins(con, "SELECT MAX(download_time) FROM stand WHERE tag=? AND markt=? AND ausgewertet>0 AND abweichend=0", (tag, markt))


def _oeff_markt_id(con, konfig):
    try:
        from ..sammler import oeffentlich
        m = oeffentlich.markt_lokal(con, konfig)
        return m["id"] if m else None
    except Exception:
        return None


def preise(con, konfig, jetzt, ohne_tsm=False):
    tsm = None if ohne_tsm else _tsm_zeit(con, konfig, "AUCTIONDB_NON_COMMODITY_DATA")
    mid = _oeff_markt_id(con, konfig)
    oeff = _eins(con, "SELECT MAX(quellzeit) FROM oeff_stand WHERE markt_id=? AND vollstaendig=1", (mid,)) if mid else None
    scan = _eins(con, "SELECT MAX(zeit) FROM scan")
    scan_items = _eins(con, "SELECT COUNT(DISTINCT item) FROM scan WHERE zeit>?", (jetzt - 14 * 86400,), 0)
    quellen = [q for q, z in (("tsm", tsm), ("oeffentlich", oeff), ("scan", scan)) if z]
    markt = max([z for z in (tsm, oeff) if z] or [0])
    if markt:
        alter = jetzt - markt
        if alter <= PREISE_FRISCH:
            return _stand(VOLL, quellen=quellen)
        return _stand(EINGESCHRAENKT, T("Die Preise sind %s alt.", "Prices are %s old.") % _dauer(alter), quellen=quellen, nutzen=60,
                      tipp=T("Das Programm (Sammler) laufen lassen, damit die Preise aktuell bleiben.", "Keep the program (collector) running so prices stay current."))
    if scan:
        return _stand(EINGESCHRAENKT, T("Preise nur aus deinen eigenen Besuchen am Auktionshaus (%d Items).", "Prices only from your own AH visits (%d items).")
                      % scan_items, scan_items, None, "Items", quellen=quellen, nutzen=70,
                      tipp=T("Die öffentliche Marktquelle einschalten oder öfter am Auktionshaus vorbeischauen.",
                             "Turn on the public market source or visit the auction house more often."))
    return _stand(NOCH_NICHT, T("Preise gibt es ab dem ersten Besuch am Auktionshaus oder mit der öffentlichen Marktquelle.",
                                "Prices come with your first AH visit or with the public market source."), nutzen=100,
                  tipp=T("Einmal das Auktionshaus öffnen oder die öffentliche Marktquelle einschalten.", "Open the auction house once or turn on the public market source."))


def _verlauf_tage(con, konfig):
    """Tage eigener Preisgeschichte je Quelle: dict(quelle -> Tage)."""
    aus = {}
    mid = _oeff_markt_id(con, konfig)
    if mid:
        a = con.execute("SELECT MIN(quellzeit), MAX(quellzeit) FROM oeff_stand WHERE markt_id=? AND vollstaendig=1", (mid,)).fetchone() if _tabelle_da(con, "oeff_stand") else None
        if a and a[0] is not None:
            aus["oeffentlich"] = (a[1] - a[0]) / 86400      # marktweit; die nachgeladene Historie einzelner Items zaehlt hier nicht
    try:
        realm = konfig["markt"]["realm"]
        t = con.execute("SELECT MIN(download_time), MAX(download_time) FROM stand WHERE tag='AUCTIONDB_NON_COMMODITY_DATA' AND markt=? AND ausgewertet>0", (realm,)).fetchone()
        if t and t[0] is not None:
            aus["tsm"] = (t[1] - t[0]) / 86400
    except Exception:
        pass
    s = con.execute("SELECT MIN(zeit), MAX(zeit) FROM scan").fetchone() if _tabelle_da(con, "scan") else None
    if s and s[0] is not None:
        aus["scan"] = (s[1] - s[0]) / 86400
    return aus


def preisverlauf(con, konfig, jetzt, ohne_tsm=False):
    tsm_mv = None if ohne_tsm else _tsm_zeit(con, konfig, "AUCTIONDB_NON_COMMODITY_SCAN_STAT")
    tage = _verlauf_tage(con, konfig)
    if ohne_tsm:
        tage.pop("tsm", None)
    if tsm_mv and jetzt - tsm_mv <= 86400:
        return _stand(VOLL, quellen=sorted(set(["tsm"]) | set(tage)))      # TSM rechnet Normalpreis (14 Tage) und Langzeitwert (60 Tage) selbst
    n = int(max(tage.values() or [0]))
    if n >= VERLAUF_TAGE:
        return _stand(VOLL, wert=VERLAUF_TAGE, ziel=VERLAUF_TAGE, einheit="Tage", quellen=sorted(tage))
    hat_kennzahl = _eins(con, "SELECT COUNT(*) FROM oeff_kennzahl", (), 0) > 0 if _tabelle_da(con, "oeff_kennzahl") else False
    if n >= 1 or hat_kennzahl:
        grund = T("Preisverlauf erst %d von %d Tagen.", "Price history only %d of %d days.") % (n, VERLAUF_TAGE)
        if hat_kennzahl:
            grund += T(" Bis dahin kommt der Normalpreis vom Marktanbieter.", " Until then the normal price comes from the market source.")
        return _stand(EINGESCHRAENKT, grund, n, VERLAUF_TAGE, "Tage", quellen=sorted(tage), nutzen=20,
                      tipp=T("Abwarten: Der Preisverlauf wächst mit jedem Tag, an dem das Programm läuft.", "Wait: the price history grows with every day the program runs."))
    return _stand(NOCH_NICHT, T("Ein Preisverlauf entsteht ab dem ersten Tag mit Preisen.", "A price history starts with the first day of prices."), 0, VERLAUF_TAGE,
                  "Tage", nutzen=30, tipp=T("Das Programm laufen lassen: Der Preisverlauf beginnt mit dem ersten Marktstand.",
                                            "Keep the program running: the price history starts with the first market data."))


def verkaufschance(con, konfig, jetzt, ohne_tsm=False):
    tsm = None if ohne_tsm else _tsm_zeit(con, konfig, "AUCTIONDB_REGION_SALE", "region")
    if tsm and jetzt - tsm <= REGION_FRISCH:
        return _stand(VOLL, quellen=["tsm"])
    mid = _oeff_markt_id(con, konfig)
    kennzahl = _eins(con, "SELECT MAX(zeit) FROM oeff_kennzahl WHERE markt_id=? AND sold_per_day IS NOT NULL", (mid,)) if mid else None
    eigen = _eins(con, "SELECT COUNT(*) FROM buchung WHERE art='verkauf' AND source='Auction'", (), 0)
    tipp = T("TSM mit der TSM-App installieren: Verkaufschancen werden dann gemessen statt geschätzt.",
             "Install TSM with the TSM app: sell chances are then measured instead of estimated.")
    if tsm:
        return _stand(EINGESCHRAENKT, T("Die Verkaufszahlen der Region sind %s alt.", "The regional sales numbers are %s old.") % _dauer(jetzt - tsm),
                      quellen=["tsm"], nutzen=50, tipp=T("Die TSM-App laufen lassen, damit die Verkaufszahlen der Region aktuell bleiben.",
                                                         "Keep the TSM app running so the regional sales numbers stay current."))
    if kennzahl or eigen:
        return _stand(EINGESCHRAENKT, T("Verkaufschance geschätzt: " + marktquelle.GRUND_TSM_FEHLT + ".", "Sell chance estimated: " + _TSM_EN + "."),
                      quellen=[q for q, x in (("oeffentlich", kennzahl), ("eigen", eigen)) if x], nutzen=80, tipp=tipp)
    return _stand(NOCH_NICHT, T("Eine Verkaufschance gibt es ab den ersten Marktdaten.", "A sell chance comes with the first market data."), nutzen=40, tipp=tipp)


def eigene_quote(con, konfig, jetzt):
    try:
        from . import lager
        eigen = lager.eigene_einstellungen(con, konfig)
    except Exception:
        eigen = {}
    basis = {k: v for k, v in eigen.items() if "::" not in k}
    genug = sum(1 for v, a in basis.values() if v + a >= rechnen.EIGEN_AB)
    hoechst = max([v + a for v, a in basis.values()] or [0])
    if genug == 0:
        return _stand(NOCH_NICHT, T("Eigene Verkaufsquote ab %d eigenen Angeboten eines Items (bisher höchstens %d).",
                                    "Own sell rate from %d own auctions of an item (so far at most %d).") % (rechnen.EIGEN_AB, hoechst),
                      0, EIGENE_QUOTE_VOLL, "Items", quellen=["eigen"] if basis else [], nutzen=25,
                      tipp=T("Weiter selbst verkaufen: Ab %d Angeboten eines Items zählt deine eigene Quote.",
                             "Keep selling: from %d auctions of an item your own rate counts.") % rechnen.EIGEN_AB)
    if genug < EIGENE_QUOTE_VOLL:
        return _stand(EINGESCHRAENKT, T("Eigene Verkaufsquote erst für %d Item%s.", "Own sell rate only for %d item%s.") % (genug, "" if genug == 1 else "s"),
                      genug, EIGENE_QUOTE_VOLL, "Items", quellen=["eigen"], nutzen=10,
                      tipp=T("Weiter selbst verkaufen: Jede eigene Auktion macht die Quote genauer.", "Keep selling: every own auction makes the rate more accurate."))
    return _stand(VOLL, wert=genug, ziel=EIGENE_QUOTE_VOLL, einheit="Items", quellen=["eigen"])


def _charaktere(con):
    namen = set()
    for sql in ("SELECT schluessel FROM charakter", "SELECT DISTINCT charakter FROM bestand_aufnahme"):
        try:
            namen |= {z[0] for z in con.execute(sql)}
        except Exception:
            pass
    return sorted(namen)


def bestaende(con, konfig, jetzt):
    """Welche Charaktere mit Taschen, Bank und Post schon gesehen sind (eigene Erfassung: bestand_teil; fremde: Zeilen der Aufnahmen)."""
    gesehen = {}                     # (charakter, ort) -> Zeit
    if _tabelle_da(con, "bestand_teil"):
        for z in con.execute("SELECT charakter, ort, MAX(zeit) FROM bestand_teil GROUP BY charakter, ort"):
            gesehen[(z[0], z[1])] = z[2]
    try:
        for z in con.execute("SELECT a.charakter, b.ort, MAX(a.datei_mtime) FROM bestand b JOIN bestand_aufnahme a ON a.id=b.aufnahme_id GROUP BY a.charakter, b.ort"):
            k = (z[0], z[1])
            gesehen[k] = max(gesehen.get(k) or 0, z[2] or 0)
    except Exception:
        pass
    quellen = []
    try:
        quellen = [z[0] for z in con.execute("SELECT DISTINCT quelle FROM bestand_aufnahme ORDER BY quelle")]
    except Exception:
        pass
    chars = [c for c in _charaktere(con)]
    if not chars:
        return _stand(NOCH_NICHT, T("Bestände gibt es, sobald ein Charakter mit dem Addon eingeloggt war.", "Stock appears once a character has logged in with the addon."),
                      nutzen=90, tipp=T("Mit jedem Charakter einmal einloggen.", "Log in once with every character."))
    teile, fehlt = [], []
    for c in chars:
        orte = {o: gesehen.get((c, o)) for o, _ in ORTE}
        teile.append(dict(charakter=c, orte=orte))
        for o, text in ORTE:
            if not orte[o]:
                fehlt.append((c, o, text))
    ziel = len(chars) * len(ORTE)
    wert = ziel - len(fehlt)
    if not fehlt:
        return _stand(VOLL, wert=wert, ziel=ziel, einheit="Orte", quellen=quellen, teile=teile)
    c, o, text = sorted(fehlt, key=lambda x: (["tasche", "bank", "post"].index(x[1]), x[0]))[0]
    name = c.rsplit("-", 1)[0] if "-" in c else c
    if sprache.englisch():
        tipp = {"tasche": "Log in once with %s." % name, "bank": "Open the bank of %s once." % name, "post": "Open the mailbox of %s once." % name}[o]
        grund = "Not seen yet: " + ", ".join("%s of %s" % (ORTE_EN[ort], x.rsplit("-", 1)[0] if "-" in x else x) for x, ort, _ in fehlt[:4]) + (
            " and more" if len(fehlt) > 4 else "") + "."
    else:
        tipp = {"tasche": "Mit %s einmal einloggen." % name, "bank": "Die Bank von %s einmal öffnen." % name,
                "post": "Den Briefkasten von %s einmal öffnen." % name}[o]
        grund = "Noch nicht gesehen: " + ", ".join("%s von %s" % (t, x.rsplit("-", 1)[0] if "-" in x else x) for x, _, t in fehlt[:4]) + (" und weitere" if len(fehlt) > 4 else "") + "."
    return _stand(EINGESCHRAENKT, grund, wert, ziel, "Orte", quellen=quellen, teile=teile, tipp=tipp,
                  nutzen=75 if o == "tasche" else 65 if o == "bank" else 35)


def _norm_beruf(b):
    return (b or "").lower().replace(" ", "").replace("-", "").replace("_", "")


def rezepte(con, konfig, jetzt):
    """Welche Berufsfenster schon geoeffnet wurden: je Charakter und Beruf, ob gelernte Rezepte bekannt sind."""
    berufe = []
    try:
        berufe = [(z[0], z[1]) for z in con.execute("SELECT charakter, beruf FROM charakter_beruf ORDER BY charakter, beruf")]
    except Exception:
        pass
    berufe = [(c, b) for c, b in berufe if _norm_beruf(b) not in OHNE_REZEPTFENSTER]
    bekannt = set()                  # (charakter, beruf) mit gelernten Rezepten, Charakter wie charakter.schluessel
    try:
        from .engine import fall
        eng = {}
        try:
            eng = konfig["engine"]
        except Exception:
            pass
        roh = {}
        for tabelle in ("rezept", "rezept_alle"):
            if not _tabelle_da(con, tabelle):
                continue
            for z in con.execute("SELECT DISTINCT k.charakter, r.beruf FROM rezept_kann k JOIN %s r ON r.zauber=k.zauber" % tabelle):
                roh.setdefault(z[0], set()).add(_norm_beruf(z[1]))
        zuordnung = {r: fall.rezeptbesitzer(con, eng, r) for r in roh}
        # Zweiter Durchgang: Ein Besitzer, den die Bruecke nicht eindeutig zuordnet (zwei Charaktere mit passendem Namen und Beruf),
        # bekommt den einen passenden Charakter, den kein anderer Besitzer schon hat.
        vergeben = {c for c in zuordnung.values() if c}
        for r, c in list(zuordnung.items()):
            if c:
                continue
            name = r.split("--")[0] if "--" in r else r.rsplit("-", 1)[0]
            passend = []
            for s in con.execute("SELECT schluessel FROM charakter WHERE name LIKE ?", (name + "%",)).fetchall():
                hat = {_norm_beruf(z[0]) for z in con.execute("SELECT beruf FROM charakter_beruf WHERE charakter=?", (s[0],))}
                if roh[r] <= hat and s[0] not in vergeben:
                    passend.append(s[0])
            if len(passend) == 1:
                zuordnung[r] = passend[0]
                vergeben.add(passend[0])
        for r, bs in roh.items():
            c = zuordnung.get(r) or r
            for b in bs:
                bekannt.add((c, b))
    except Exception:
        pass
    if not berufe:
        if bekannt:
            return _stand(VOLL, quellen=["rezept_kann"])
        return _stand(NOCH_NICHT, T("Rezepte gibt es, sobald ein Berufsfenster einmal geöffnet war.", "Recipes appear once a profession window was opened."),
                      nutzen=45, tipp=T("Bei jedem Charakter mit Beruf einmal das Berufsfenster öffnen.", "Open the profession window once on every character with a profession."))
    teile = [dict(charakter=c, beruf=b, gesehen=(c, _norm_beruf(b)) in bekannt) for c, b in berufe]
    offen = [t for t in teile if not t["gesehen"]]
    wert, ziel = len(teile) - len(offen), len(teile)
    if not offen:
        return _stand(VOLL, wert=wert, ziel=ziel, einheit="Berufe", teile=teile, quellen=["rezept_kann"] if bekannt else [])
    t = offen[0]
    name = t["charakter"].rsplit("-", 1)[0] if "-" in t["charakter"] else t["charakter"]
    return _stand(EINGESCHRAENKT if wert else NOCH_NICHT, T("Berufsfenster noch nicht geöffnet: ", "Profession window not opened yet: ") + ", ".join(
        "%s (%s)" % (x["beruf"], x["charakter"].rsplit("-", 1)[0] if "-" in x["charakter"] else x["charakter"]) for x in offen[:4]) + ".",
                  wert, ziel, "Berufe", teile=teile, quellen=["rezept_kann"] if bekannt else [], nutzen=55,
                  tipp=T("Bei %s einmal das Berufsfenster %s öffnen.", "On %s, open the %s window once.") % (name, t["beruf"]))


def buchhaltung(con, konfig, jetzt):
    """Eigene Verkaeufe und Kaeufe: TSM-Buchhaltung (buchung) und, wenn es sie gibt, die eigene Erfassung (eigen_buchung)."""
    quellen, n, erste = [], 0, None
    a = con.execute("SELECT COUNT(*), MIN(time) FROM buchung").fetchone() if _tabelle_da(con, "buchung") else None
    if a and a[0]:
        quellen.append("buchung")
        n += a[0]
        erste = a[1]
    if _tabelle_da(con, "eigen_buchung"):
        spalten = {z[1] for z in con.execute("PRAGMA table_info(eigen_buchung)")}
        zeit = next((s for s in ("zeit", "time") if s in spalten), None)
        b = con.execute("SELECT COUNT(*)%s FROM eigen_buchung" % (", MIN(%s)" % zeit if zeit else "")).fetchone()
        if b and b[0]:
            quellen.append("eigen_buchung")
            n += b[0]
            if zeit and b[1] is not None:
                erste = min(erste or b[1], b[1])
    if not n:
        return _stand(NOCH_NICHT, T("Die Buchhaltung beginnt mit deinem ersten Verkauf oder Kauf am Auktionshaus.",
                                    "Bookkeeping starts with your first sale or purchase at the auction house."), 0, BUCHHALTUNG_TAGE, "Tage",
                      nutzen=30, tipp=T("Etwas am Auktionshaus verkaufen oder kaufen; das Addon schreibt es mit.", "Sell or buy something at the AH; the addon records it."))
    tage = int((jetzt - erste) / 86400) if erste else 0
    if tage < BUCHHALTUNG_TAGE:
        return _stand(EINGESCHRAENKT, T("Buchhaltung erst seit %d von %d Tagen (%d Einträge).", "Bookkeeping only for %d of %d days (%d entries).") % (
                          tage, BUCHHALTUNG_TAGE, n), tage, BUCHHALTUNG_TAGE, "Tage",
                      quellen=quellen, nutzen=10, tipp=T("Abwarten: Mit jedem Handelstag wird die Buchhaltung aussagekräftiger.",
                                                         "Wait: every trading day makes the bookkeeping more meaningful."))
    return _stand(VOLL, wert=BUCHHALTUNG_TAGE, ziel=BUCHHALTUNG_TAGE, einheit="Tage", quellen=quellen)


def gold_je_stunde(con, konfig, jetzt):
    runden = None
    try:
        from . import beschaffung
        runden = beschaffung.gold_je_stunde(con, konfig, jetzt)["runden"]
    except Exception:
        runden = _eins(con, "SELECT COUNT(*) FROM runde WHERE ende IS NOT NULL", (), 0)
    runden = runden or 0
    if runden < GOLD_RUNDEN:
        return _stand(NOCH_NICHT, T("Gold je Stunde ab %d Runden (bisher %d).", "Gold per hour from %d runs (so far %d).") % (GOLD_RUNDEN, runden), runden,
                      GOLD_RUNDEN, "Runden", nutzen=15, tipp=T("Eine Runde farmen oder angeln; das Addon misst sie selbst.", "Do a farming or fishing run; the addon measures it."))
    return _stand(VOLL, wert=runden, ziel=GOLD_RUNDEN, einheit="Runden", quellen=["runde"])


PRUEFER = dict(preise=preise, preisverlauf=preisverlauf, verkaufschance=verkaufschance, eigene_quote=eigene_quote,
               bestaende=bestaende, rezepte=rezepte, buchhaltung=buchhaltung, gold_je_stunde=gold_je_stunde)
MIT_TSM_SCHALTER = ("preise", "preisverlauf", "verkaufschance")


def datenstand(con, konfig, jetzt=None, ohne_tsm=None):
    """Zustand je Funktion: {funktion: dict(titel, zustand, text, grund, fortschritt, tipp, nutzen, quellen, teile)}. Ein Fehler in einer
    Funktion macht nur diese 'noch_nicht' (mit Grund), nie die ganze Uebersicht kaputt."""
    jetzt = int(jetzt if jetzt is not None else time.time())
    ohne = marktquelle.ohne_tsm_wirksam(con, konfig) if ohne_tsm is None else bool(ohne_tsm)
    aus = {}
    for name, titel in FUNKTIONEN:
        try:
            f = PRUEFER[name]
            d = f(con, konfig, jetzt, ohne) if name in MIT_TSM_SCHALTER else f(con, konfig, jetzt)
        except Exception as e:      # eine fehlende Spalte darf die Uebersicht nicht verhindern
            d = _stand(NOCH_NICHT, T("Noch nicht lesbar (%s).", "Not readable yet (%s).") % type(e).__name__)
        d["titel"] = T(titel, TITEL_EN.get(name, titel))
        aus[name] = d
    return aus


def uebersicht(con, konfig, jetzt=None, ohne_tsm=None):
    """"Was das Programm schon weiss": dict(bereiche [je Funktion in fester Reihenfolge], zaehler {zustand: Anzahl}, tipp (der eine mit dem
    groessten Nutzen oder None), satz (ein Satz zum Gesamtstand))."""
    stand = datenstand(con, konfig, jetzt, ohne_tsm)
    bereiche = [dict(funktion=n, **stand[n]) for n, _ in FUNKTIONEN]
    zaehler = {z: sum(1 for b in bereiche if b["zustand"] == z) for z in RANG}
    kandidaten = [b for b in bereiche if b["zustand"] != VOLL and b["tipp"]]
    bester = max(kandidaten, key=lambda b: b["nutzen"]) if kandidaten else None
    tipp = dict(funktion=bester["funktion"], titel=bester["titel"], text=bester["tipp"]) if bester else None
    if zaehler[VOLL] == len(bereiche):
        satz = T("Das Programm hat alle Daten, die es braucht.", "The program has all the data it needs.")
    else:
        satz = T("%d von %d Bereichen haben volle Daten; %d sind eingeschränkt, %d noch nicht da.",
                 "%d of %d areas have full data; %d are limited, %d not there yet.") % (
            zaehler[VOLL], len(bereiche), zaehler[EINGESCHRAENKT], zaehler[NOCH_NICHT])
    return dict(bereiche=bereiche, zaehler=zaehler, tipp=tipp, satz=satz)


# ---------------------------------------------------------------------- Empfehlungen (Abschnitt 10 Punkt 6)

def zustand_aus_werten(werte, noetig=("min", "N", "vpt", "vq")):
    """Zustand einer Empfehlung aus den Marktwerten, auf denen sie beruht ({groesse: marktquelle.Wert}).

    Alles gemessen -> voll. Etwas geschaetzt oder ein Teil fehlt -> eingeschraenkt mit dem ersten Grund. Fehlt alles Noetige -> noch_nicht.
    Gibt (zustand, grund) zurueck."""
    da = [werte[g] for g in noetig if g in werte]
    if not da or all(w.guete == "fehlt" for w in da):
        return NOCH_NICHT, next((w.grund for w in da if w.grund), "keine Marktdaten")
    schwach = [w for w in da if w.guete != "gemessen"]
    if not schwach:
        return VOLL, None
    w = schwach[0]
    return EINGESCHRAENKT, w.grund or ("%s fehlt" % next(g for g in noetig if g in werte and werte[g] is w))


def sortiere(eintraege, wert, zustand, toleranz=GLEICHWERTIG):
    """Sortiert Empfehlungen nach Wert (absteigend). Eine eingeschraenkte Empfehlung rueckt nicht ueber eine gleichwertige (Wert hoechstens
    toleranz darunter) mit vollen Daten; sie bleibt aber in der Liste. wert, zustand: Funktionen eintrag -> Zahl bzw. Zustand."""
    liste = sorted(eintraege, key=lambda e: (-(wert(e) or 0), RANG.get(zustand(e), 2)))
    geaendert = True
    while geaendert:
        geaendert = False
        for i in range(len(liste) - 1):
            a, b = liste[i], liste[i + 1]
            wa, wb = wert(a) or 0, wert(b) or 0
            if RANG.get(zustand(a), 2) > RANG.get(zustand(b), 2) and wb >= wa - abs(wa) * toleranz:
                liste[i], liste[i + 1] = b, a
                geaendert = True
    return liste
