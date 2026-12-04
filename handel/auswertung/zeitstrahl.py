"""Zeitstrahl (S12, doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md Abschnitt 6h): die grosse Historie als Linien je Tag und
Marken an den Tagen, an denen etwas Besonderes war. Hier wird nur gelesen und gerechnet; die Seite (fenster\\zeitstrahlseiten.py)
zeichnet, das Spiel soll dieselben Funktionen spaeter wiederverwenden.

Linien je Tag (linien), Tag = Mitternacht bis Mitternacht Ortszeit, heute bis jetzt:
  gold        je Charakter das Gold am Tagesende, gerechnet wie der Tagesabschluss (tagesabschluss.gold_je_tag: gold_stand genau,
              gold_verlauf von TSM auf ganze Gold gerundet). Vor dem ersten bekannten Stand eines Charakters: None.
  summe       Gold aller Charaktere, die an dem Tag einen Stand haben (wie der Graph der Uebersicht).
  lager       gespeicherter Lagerwert des Tages (lagerwert_tag; nachgefuellte Tage zaehlen mit), sonst None.
  vermoegen   summe + lager, nur wenn beides bekannt ist.
  *_gewinn    Gewinn je Tag: Gold Tagesende minus Gold vor Tagesbeginn (wie der Tagesabschluss), Lagerwert minus Lagerwert des
              Vortags; Vermoegen = beides zusammen. Ohne Vergleichswert: None.

Marken (marken), je eine dict(art, tag, zeit, charakter, name, symbol, bild, qualitaet, titel, titel_en, zeilen, geschaetzt, gold,
wert, schwelle, runde_art, item, item_name, stueck, rezepte). geschaetzt ist Potenzial (Beute zum heutigen Preis, wie in der
Rundenhistorie), gold ist echtes Gold (+ eingenommen, - ausgegeben); beide bleiben getrennt. wert ist die Groesse, die mit der
schwelle verglichen wurde.
  titel       deutsch (die Seite); titel_en derselbe Titel englisch (der Export schreibt mit sprache.t(titel, titel_en) in der
              Spielsprache). Namen (Item, Instanz, Rezept) stehen in beiden gleich.
  item        Itemnummer (int) bei Marken, die ein Item betreffen (Drop, Verkauf, Kauf, Herstellung), sonst None; item_name sein
              Name (wie im Titel), stueck die Menge (Drop: gefunden, Handel: Summe des Tages, Herstellung: Stueck der Charge).
  rezepte     nur bei rezept: die Namen der Rezepte, sortiert.
  zeilen      Einzelheiten fuer die Seite, nur deutsch.
  sammeln     Tag einer Sammeltaetigkeit (Runden ausser Dungeon; heute Angeln = Fisch, Bergbau = Erz) je Charakter, dessen
              geschaetzter Ertrag (Muenzen + Beute) im obersten Viertel der eigenen Tage dieser Taetigkeit liegt, mindestens SAMMEL_MIN
              und ab zwei Tagen immer ueber dem eigenen Schnitt.
  dungeon     jeder Tag mit Dungeon- oder Raid-Runden, je Charakter und Instanz (Symbol der Instanz, Zahl der Laeufe).
  drop        ein Fund (Beute einer Runde, nicht "erhalten") mit hohem Stueckwert: im obersten Zehntel aller eigenen Funde,
              mindestens DROP_MIN je Stueck.
  verkauf     Verkaeufe eines Items an einem Tag je Charakter (TSM-Buchhaltung, AH netto und Haendler), Summe im obersten Zehntel,
  kauf        mindestens HANDEL_MIN; Kaeufe ebenso, getrennt gerechnet.
  herstellen  eine angelegte Charge (Produktion, Tabelle charge, nicht storniert) mit mindestens HERSTELL_MIN Herstellungen.
  rezept      Rezepte, die das Programm bei einem Charakter neu sieht, nachdem es dessen Beruf schon kannte (erste Sicht je Beruf und
              Charakter ist der Ausgangsstand und zaehlt nicht). Der Tag ist der Tag, an dem das Programm es bemerkt hat.
Schwellen: schwelle(werte, anteil, mindest) aus dem ganzen eigenen Verlauf, nicht nur aus dem gezeigten Zeitraum. Unter MIN_WERTE
Vergleichswerten gilt nur der Mindestwert.

Was es nicht gibt (FEHLT, steht auch auf der Seite): Skill-Meilensteine (nur der heutige Stand der Berufe ist bekannt),
Kraeuter- und Leder-Tage (das Journal kennt diese Taetigkeiten nicht als Runden), Funde ausserhalb von Runden (nur gezaehlt).

Termine (termine): Eintraege aus ereignisse.toml (Tabelle ereignis), deren Beginn im Zeitraum liegt; naechster_termin fuer die
Zeit danach.
"""

import datetime
import sqlite3
import time

from .. import protokoll, symbole

G = 10000
ZEITRAEUME = (7, 30, 90, 0)          # 0 = alles
STANDARD_ZEITRAUM = 30

# Schwellen fuer "viel" und "gross" (Robs eigener Verlauf; die Mindestwerte verhindern, dass am Anfang jeder Tag eine Marke bekommt)
MIN_WERTE = 4                        # unter so vielen Vergleichswerten gilt nur der Mindestwert
SAMMEL_ANTEIL, SAMMEL_MIN = 0.75, 10 * G      # oberstes Viertel der eigenen Tage dieser Taetigkeit, mindestens 10 g geschaetzt
DROP_ANTEIL, DROP_MIN = 0.90, 5 * G           # oberstes Zehntel der eigenen Funde nach Stueckwert, mindestens 5 g je Stueck
HANDEL_ANTEIL, HANDEL_MIN = 0.90, 20 * G      # oberstes Zehntel der Tagessummen je Item, mindestens 20 g
HERSTELL_MIN = 20                    # Herstellungen in einer Charge
REZEPT_RUHE = 300                    # Sekunden nach der ersten Sicht eines Berufs, die noch zum Ausgangsstand zaehlen
BUENDEL_LANG = 30                    # ab mehr Tagen im Zeitraum werden alle Marken eines Tages gebuendelt
BUENDEL_MAX = 3                      # sonst ab mehr als so vielen Marken an einem Tag

ARTEN = ("sammeln", "dungeon", "drop", "verkauf", "kauf", "herstellen", "rezept")
ART_NAME = {"sammeln": "Sammeltag", "dungeon": "Dungeon und Raid", "drop": "Großer Drop", "verkauf": "Großer Verkauf", "kauf": "Großer Kauf",
            "herstellen": "Massenherstellung", "rezept": "Rezept gelernt"}
# Symbol je Art, wenn die Marke kein eigenes hat (der Drop zeigt das Bild des Items; einen Begriff "Fund" hat der Symbolsatz nicht)
ART_SYMBOL = {"sammeln": "taetigkeit_farmen", "dungeon": "instanz_dungeon", "drop": "taetigkeit_fund", "verkauf": "aktion_verkaufen",
              "kauf": "aktion_kaufen", "herstellen": "taetigkeit_herstellen", "rezept": "taetigkeit_herstellen"}
# Sammeltaetigkeit der Runden -> (Ware, Begriff im Symbolsatz); Ware englisch fuer titel_en
SAMMELN = {"angeln": ("Fisch", "taetigkeit_angeln"), "bergbau": ("Erz", "taetigkeit_bergbau")}
WARE_EN = {"angeln": "Fish", "bergbau": "Ore"}
TAETIGKEIT = {"angeln": "Angeln", "bergbau": "Bergbau", "dungeon": "Dungeon"}

FEHLT = (
    ("Skill-Meilenstein", "Das Programm kennt von jedem Beruf nur den heutigen Stand, keinen Verlauf. Dafür müsste es jeden neuen Stand "
                          "mit Zeit festhalten (Charakter, Beruf, Stufe, Zeit), sobald er sich ändert."),
    ("Kräuter- und Ledertage", "Das Journal zeichnet nur Angeln, Bergbau und Dungeons als Runden auf. Für Kräuter und Leder müsste es "
                               "Sammeln und Kürschnern als eigene Runden erkennen."),
    ("Funde außerhalb von Runden", "Beute ohne Runde (Gegner im Freien) zählt das Journal nur zusammen; sie bekommt keine Marke."),
)


# ---------------------------------------------------------------------------
# Kleine reine Helfer
# ---------------------------------------------------------------------------

def tag_text(t):
    return time.strftime("%Y-%m-%d", time.localtime(t))


def _grenzen(d):
    von = int(time.mktime(d.timetuple()))
    return von, int(time.mktime((d + datetime.timedelta(days=1)).timetuple()))


def schwelle(werte, anteil, mindest):
    """Die Schwelle fuer "gross": das `anteil`-Quantil der eigenen Werte (linear zwischen zwei Werten), mindestens `mindest`.
    Unter MIN_WERTE Werten (oder ohne Werte) nur der Mindestwert. Werte None oder <= 0 zaehlen nicht."""
    w = sorted(x for x in werte if isinstance(x, (int, float)) and x > 0)
    if len(w) < MIN_WERTE:
        return int(mindest)
    pos = anteil * (len(w) - 1)
    i = int(pos)
    q = w[i] + (w[min(i + 1, len(w) - 1)] - w[i]) * (pos - i)
    return max(int(mindest), int(round(q)))


def charakter_karte(schluessel):
    """Name ohne Realm -> der eine Schluessel 'Name-Realm' (Runden und Buchhaltung schreiben den Namen ohne Realm). Mehrdeutige
    Namen fehlen; dann bleibt der Name, wie er ist."""
    je = {}
    for k in schluessel:
        if k and "-" in k:
            je.setdefault(k.rsplit("-", 1)[0], set()).add(k)
    return {n: next(iter(ks)) for n, ks in je.items() if len(ks) == 1}


def name_von(schluessel):
    """'Tom Eiche-PvP' -> 'Tom Eiche'."""
    return schluessel.rsplit("-", 1)[0] if schluessel and "-" in schluessel else (schluessel or "")


def _schluessel(name, karte):
    return name if not name or "-" in name else karte.get(name, name)


def tageliste(erster, heute):
    """Alle Tage von erster bis heute (beide eingeschlossen), aeltester zuerst."""
    n = max(1, (heute - erster).days + 1)
    return [erster + datetime.timedelta(days=i) for i in range(n)]


def erster_tag(con):
    """Der fruehste Tag mit Daten (Gold, Lagerwert, Runde oder Buchung) oder None."""
    zeiten = []
    for sql in ("SELECT MIN(zeit) FROM gold_stand", "SELECT MIN(minute)*60 FROM gold_verlauf", "SELECT MIN(beginn) FROM runde",
                "SELECT MIN(time) FROM buchung WHERE fehlt_seit IS NULL"):
        try:
            z = con.execute(sql).fetchone()[0]
        except sqlite3.OperationalError:
            z = None
        if z:
            zeiten.append(datetime.date.fromtimestamp(z))
    try:
        z = con.execute("SELECT MIN(tag) FROM lagerwert_tag").fetchone()[0]
        if z:
            zeiten.append(datetime.date.fromisoformat(z))
    except (sqlite3.OperationalError, ValueError):
        pass
    return min(zeiten) if zeiten else None


def tage_fuer(con, jetzt, zeitraum):
    """Die Tage eines Zeitraums (7, 30, 90 oder 0 = alles ab dem ersten Tag mit Daten, mindestens 7 Tage), heute zuletzt."""
    heute = datetime.date.fromtimestamp(jetzt)
    n = zeitraum if zeitraum in ZEITRAEUME and zeitraum else 0
    if not n:
        erster = erster_tag(con) or heute
        erster = min(erster, heute - datetime.timedelta(days=6))
    else:
        erster = heute - datetime.timedelta(days=n - 1)
    return tageliste(erster, heute)


# ---------------------------------------------------------------------------
# Linien
# ---------------------------------------------------------------------------

def linien(con, tage):
    """Gold je Charakter, Summe, Lagerwert und Vermoegen je Tag, jeweils als Stand und als Gewinn je Tag (Modulkopf).
    tage: [datetime.date], aeltester zuerst. Gibt dict(tage, charaktere=[dict(schluessel, name)], gold={schluessel: [..]},
    gold_gewinn, summe, summe_gewinn, lager, lager_gewinn, vermoegen, vermoegen_gewinn) zurueck; Listen so lang wie tage."""
    from . import lagerwert, tagesabschluss
    n = len(tage)
    je = tagesabschluss.gold_je_tag(con, [(d,) + _grenzen(d) for d in tage]) if tage else {}
    charaktere = sorted({x["charakter"] for g in je.values() for x in g["je_charakter"]})
    gold = {c: [None] * n for c in charaktere}
    gold_gewinn = {c: [None] * n for c in charaktere}
    summe, summe_gewinn = [None] * n, [None] * n
    for i, d in enumerate(tage):
        g = je[d]
        summe[i], summe_gewinn[i] = g["ende"], g["differenz"]
        for x in g["je_charakter"]:
            gold[x["charakter"]][i] = x["ende"]
            gold_gewinn[x["charakter"]][i] = x["differenz"]
    gespeichert = lagerwert.tage(con, (tage[0] - datetime.timedelta(days=1)).isoformat()) if tage else {}
    lager, lager_gewinn = [None] * n, [None] * n
    for i, d in enumerate(tage):
        w = (gespeichert.get(d.isoformat()) or {}).get("wert")
        v = (gespeichert.get((d - datetime.timedelta(days=1)).isoformat()) or {}).get("wert")
        lager[i] = w
        lager_gewinn[i] = (w - v) if w is not None and v is not None else None
    vermoegen = [s + l if s is not None and l is not None else None for s, l in zip(summe, lager)]
    vermoegen_gewinn = [s + l if s is not None and l is not None else None for s, l in zip(summe_gewinn, lager_gewinn)]
    return dict(tage=list(tage), charaktere=[dict(schluessel=c, name=name_von(c)) for c in charaktere], gold=gold, gold_gewinn=gold_gewinn,
                summe=summe, summe_gewinn=summe_gewinn, lager=lager, lager_gewinn=lager_gewinn, vermoegen=vermoegen, vermoegen_gewinn=vermoegen_gewinn)


# ---------------------------------------------------------------------------
# Marken aus Runden (Liste wie aktivitaet.runden sie liefert)
# ---------------------------------------------------------------------------

def _fertig(runden):
    return [r for r in runden or () if not r.get("offen") and r.get("beginn")]


def _marke(art, tag, zeit, charakter, symbol, titel, zeilen, geschaetzt=None, gold=None, wert=None, grenze=None, bild=None, qualitaet=None,
           runde_art=None, name=None, titel_en=None, item=None, item_name=None, stueck=None, rezepte=None):
    return dict(art=art, tag=tag, zeit=zeit, charakter=charakter, name=name if name is not None else name_von(charakter), symbol=symbol, bild=bild,
                qualitaet=qualitaet, titel=titel, titel_en=titel_en if titel_en is not None else titel, zeilen=[z for z in zeilen if z],
                geschaetzt=geschaetzt, gold=gold, wert=wert, schwelle=grenze, runde_art=runde_art, item=_nummer(item),
                item_name=item_name if item is not None else None, stueck=stueck, rezepte=rezepte)


def _nummer(item):
    """'i:123', 'i:123::...' oder 123 -> 123; sonst None."""
    if isinstance(item, int) and not isinstance(item, bool):
        return item
    from .marktquelle import item_id
    return item_id(item) if isinstance(item, str) else None


def _mal(n):
    return (" ×%d" % n) if n and n > 1 else ""


def _geld(k):
    from .. import geld
    return geld.text(k)


def _dauer(s):
    s = int(s or 0)
    return "%d min" % (s // 60) if s < 2 * 3600 else "%d h %02d min" % (s // 3600, s % 3600 // 60)


def sammel_marken(runden, karte=None):
    """Sammeltage (Modulkopf) aus fertigen Runden ausser Dungeon. Eine Marke je Tag, Taetigkeit und Charakter."""
    karte = karte or {}
    je = {}
    for r in _fertig(runden):
        if r["art"] == "dungeon":
            continue
        je.setdefault((r["art"], tag_text(r["beginn"]), r["charakter"]), []).append(r)
    aus = []
    for art in sorted({a for a, _, _ in je}):
        tage = {k: rs for k, rs in je.items() if k[0] == art}
        werte = {k: sum((r.get("wert") or 0) + (r.get("muenzen") or 0) for r in rs) for k, rs in tage.items()}
        schnitt = int(sum(werte.values()) / len(werte)) if werte else 0
        # "deutlich ueber dem eigenen Schnitt": oberstes Viertel, mindestens SAMMEL_MIN und ab zwei Tagen immer ueber dem Schnitt
        grenze = max(schwelle(werte.values(), SAMMEL_ANTEIL, SAMMEL_MIN), schnitt + 1 if len(werte) >= 2 else 0)
        ware, sym = SAMMELN.get(art, (TAETIGKEIT.get(art, art.capitalize()), "taetigkeit_" + art))
        for (_, tag, name), rs in sorted(tage.items()):
            w = werte[(art, tag, name)]
            if w < grenze:
                continue
            gold = sum(r.get("realisiert", r.get("muenzen") or 0) or 0 for r in rs)
            zeit = sum(r.get("dauer_s") or 0 for r in rs)
            zonen = sorted({r.get("zone") for r in rs if r.get("zone")})
            stueck = sum(r.get("stueck") or 0 for r in rs)
            aus.append(_marke("sammeln", tag, min(r["beginn"] for r in rs), _schluessel(name, karte), sym,
                              "%s: viel gesammelt" % ware,
                              ["%d %s, %s aktiv%s" % (len(rs), "Runde" if len(rs) == 1 else "Runden", _dauer(zeit), (", %d Stück" % stueck) if stueck else ""),
                               ("Zone: " + ", ".join(zonen)) if zonen else "",
                               "geschätzt %s (Münzen und Beute zum heutigen Preis)" % _geld(w),
                               "ausgezahlt bisher %s (Münzen, Händler, AH)" % _geld(gold),
                               "Schnitt deiner %s-Tage %s, Marke ab %s" % (TAETIGKEIT.get(art, art), _geld(schnitt), _geld(grenze))],
                              geschaetzt=w, gold=gold, wert=w, grenze=grenze, runde_art=art, name=name,
                              titel_en="%s: big haul" % WARE_EN.get(art, ware)))
    return aus


def dungeon_marken(runden, instanzdaten=None, karte=None):
    """Dungeon- und Raidtage: eine Marke je Tag, Charakter und Instanz (Zone), mit der Zahl der Laeufe."""
    from . import instanzen
    karte = karte or {}
    je = {}
    for r in _fertig(runden):
        if r["art"] != "dungeon":
            continue
        je.setdefault((tag_text(r["beginn"]), r["charakter"], r.get("zone") or "unbekannt"), []).append(r)
    aus = []
    for (tag, name, zone), rs in sorted(je.items()):
        inst = instanzen.instanz_fuer_zone(instanzdaten or {}, zone)
        raid = bool(inst and inst.get("art") == "Raid")
        sym = "instanz_raid" if raid else "instanz_dungeon"
        if inst and symbole.eintrag("instanz_" + inst["kennung"]):
            sym = "instanz_" + inst["kennung"]
        w = sum((r.get("wert") or 0) + (r.get("muenzen") or 0) for r in rs)
        gold = sum(r.get("realisiert", r.get("muenzen") or 0) or 0 for r in rs)
        n = len(rs)
        aus.append(_marke("dungeon", tag, min(r["beginn"] for r in rs), _schluessel(name, karte), sym,
                          "%s%s" % ((inst or {}).get("name") or zone, (" ×%d" % n) if n > 1 else ""),
                          ["%s, %d %s, %s aktiv" % ("Raid" if raid else "Dungeon", n, "Lauf" if n == 1 else "Läufe", _dauer(sum(r.get("dauer_s") or 0 for r in rs))),
                           "geschätzt %s (Münzen und Beute zum heutigen Preis)" % _geld(w),
                           "ausgezahlt bisher %s (Münzen, Händler, AH)" % _geld(gold)],
                          geschaetzt=w, gold=gold, wert=n, runde_art="dungeon", name=name))
    return aus


def drop_marken(runden, karte=None):
    """Grosse Drops: Funde (nicht 'erhalten') mit hohem Stueckwert, Stueckwert = Schaetzwert / Stueck."""
    karte = karte or {}
    funde = []
    for r in _fertig(runden):
        for i in r.get("items") or ():
            if i.get("herkunft") == "erhalten" or not i.get("menge") or not i.get("kupfer"):
                continue
            funde.append((r, i, i["kupfer"] // i["menge"]))
    grenze = schwelle([s for _, _, s in funde], DROP_ANTEIL, DROP_MIN)
    aus = []
    for r, i, stueckwert in funde:
        if stueckwert < grenze:
            continue
        zeit = i.get("erste") or r["beginn"]
        iname = i.get("name") or str(i["item"])
        aus.append(_marke("drop", tag_text(zeit), zeit, _schluessel(r["charakter"], karte), None,
                          "%s%s" % (iname, _mal(i["menge"])),
                          ["%s in %s (%s)" % ({"angeln": "geangelt", "bergbau": "abgebaut"}.get(i.get("herkunft"), "erbeutet"), r.get("zone") or "unbekannter Zone",
                                              TAETIGKEIT.get(r["art"], r["art"])),
                           "geschätzt %s, %s je Stück (heutiger Preis)" % (_geld(i["kupfer"]), _geld(stueckwert)),
                           ("ausgezahlt bisher %s" % _geld(i["realisiert"])) if i.get("realisiert") else "noch nicht verkauft",
                           "Marke ab %s je Stück" % _geld(grenze)],
                          geschaetzt=i["kupfer"], gold=i.get("realisiert") or 0, wert=stueckwert, grenze=grenze, bild=i.get("textur"),
                          qualitaet=i.get("qualitaet"), runde_art=r["art"], name=r["charakter"], item=i["item"], item_name=iname, stueck=i["menge"]))
    return aus


# ---------------------------------------------------------------------------
# Marken aus der Datenbank
# ---------------------------------------------------------------------------

def _item_name(markt, item):
    if markt is None:
        return item, None, None
    try:
        z = markt.zeile(item.split("::")[0]) or {}
    except Exception:
        return item, None, None
    return z.get("name") or item, z.get("textur"), z.get("qualitaet")


def handel_marken(con, realm, markt=None, karte=None):
    """Grosse Verkaeufe und Kaeufe aus der TSM-Buchhaltung: Summe je Tag, Charakter und Item, getrennt nach Verkauf und Kauf."""
    karte = karte or {}
    try:
        zeilen = con.execute("SELECT art, source, item, quantity, price, player, time FROM buchung WHERE realm=? AND fehlt_seit IS NULL ORDER BY time, id",
                             (realm,)).fetchall()
    except sqlite3.OperationalError:
        return []
    je = {}
    for z in zeilen:
        if z["art"] not in ("kauf", "verkauf"):
            continue
        k = (z["art"], tag_text(z["time"]), z["player"], z["item"])
        d = je.setdefault(k, dict(stueck=0, kupfer=0, zeit=z["time"], quellen=set()))
        d["stueck"] += z["quantity"]
        d["kupfer"] += z["quantity"] * z["price"]
        d["quellen"].add(z["source"])
    aus = []
    for art in ("verkauf", "kauf"):
        teil = {k: d for k, d in je.items() if k[0] == art}
        grenze = schwelle([d["kupfer"] for d in teil.values()], HANDEL_ANTEIL, HANDEL_MIN)
        for (_, tag, spieler, item), d in sorted(teil.items()):
            if d["kupfer"] < grenze:
                continue
            name, textur, q = _item_name(markt, item)
            wo = " und ".join({"Auction": "AH", "Vendor": "Händler"}.get(s, s) for s in sorted(d["quellen"]))
            if art == "verkauf":
                titel, titel_en = "verkauft: %s ×%d" % (name, d["stueck"]), "sold: %s ×%d" % (name, d["stueck"])
                zeilen_ = ["%s für %s%s" % (wo, _geld(d["kupfer"]), " (AH netto nach Provision)" if "Auction" in d["quellen"] else "")]
                gold = d["kupfer"]
            else:
                titel, titel_en = "gekauft: %s ×%d" % (name, d["stueck"]), "bought: %s ×%d" % (name, d["stueck"])
                zeilen_ = ["%s für %s" % (wo, _geld(d["kupfer"]))]
                gold = -d["kupfer"]
            zeilen_.append("Marke ab %s je Tag und Item" % _geld(grenze))
            aus.append(_marke(art, tag, d["zeit"], _schluessel(spieler, karte), "aktion_verkaufen" if art == "verkauf" else "aktion_kaufen", titel, zeilen_,
                              gold=gold, wert=d["kupfer"], grenze=grenze, bild=textur, qualitaet=q, name=spieler, titel_en=titel_en, item=item,
                              item_name=name, stueck=d["stueck"]))
    return aus


def herstell_marken(con, markt=None):
    """Angelegte Chargen (Produktion) mit mindestens HERSTELL_MIN Herstellungen; ohne Charakter (die Charge kennt keinen)."""
    try:
        zeilen = con.execute("SELECT id, produkt, zeit, anzahl, stueck FROM charge WHERE storniert=0 AND anzahl>=? ORDER BY zeit", (HERSTELL_MIN,)).fetchall()
    except sqlite3.OperationalError:
        return []
    aus = []
    for z in zeilen:
        name, textur, q = _item_name(markt, z["produkt"] or "")
        aus.append(_marke("herstellen", tag_text(z["zeit"]), z["zeit"], None, "taetigkeit_herstellen", "hergestellt: %s ×%d" % (name, z["stueck"]),
                          ["%d Herstellungen (Charge %d)" % (z["anzahl"], z["id"]), "Marke ab %d Herstellungen" % HERSTELL_MIN],
                          wert=z["anzahl"], grenze=HERSTELL_MIN, bild=textur, qualitaet=q, name="", titel_en="crafted: %s ×%d" % (name, z["stueck"]),
                          item=z["produkt"], item_name=name, stueck=z["stueck"]))
    return aus


def rezept_marken(con, karte=None):
    """Neu gelernte Rezepte (Modulkopf): eine Marke je Tag, Charakter und Beruf. Ausgangsstand je Besitzer und Beruf ist die erste
    Sicht (bis REZEPT_RUHE Sekunden danach)."""
    karte = karte or {}
    try:
        zeilen = con.execute("SELECT k.zauber, k.charakter AS besitzer, k.bekannt_seit, COALESCE(s.beruf, a.beruf) AS beruf, COALESCE(s.name, a.name) AS name "
                             "FROM rezept_kann k LEFT JOIN spiel_rezept s ON s.zauber=k.zauber LEFT JOIN rezept_alle a ON a.zauber=k.zauber").fetchall()
    except sqlite3.OperationalError:
        return []
    try:
        wer = {z[0]: z[1] for z in con.execute("SELECT besitzer, charakter FROM eigen_beruf")}
    except sqlite3.OperationalError:
        wer = {}
    erste = {}
    for z in zeilen:
        k = (z["besitzer"], z["beruf"] or "")
        erste[k] = min(erste.get(k, z["bekannt_seit"]), z["bekannt_seit"])
    je = {}
    for z in zeilen:
        if z["bekannt_seit"] <= erste[(z["besitzer"], z["beruf"] or "")] + REZEPT_RUHE:
            continue
        charakter = wer.get(z["besitzer"])
        if charakter is None:
            continue
        je.setdefault((tag_text(z["bekannt_seit"]), charakter, z["beruf"] or ""), []).append(z)
    aus = []
    for (tag, charakter, beruf), zs in sorted(je.items()):
        namen = sorted(z["name"] or "Rezept %d" % z["zauber"] for z in zs)
        sym = symbole.beruf_begriff(beruf) if beruf else "taetigkeit_herstellen"
        aus.append(_marke("rezept", tag, min(z["bekannt_seit"] for z in zs), _schluessel(charakter, karte), sym,
                          "%d Rezepte gelernt" % len(zs) if len(zs) > 1 else "Rezept gelernt: %s" % namen[0],
                          [", ".join(namen[:8]) + (" und %d weitere" % (len(namen) - 8) if len(namen) > 8 else ""),
                           "vom Programm bemerkt am %s" % time.strftime("%d.%m. %H:%M", time.localtime(min(z["bekannt_seit"] for z in zs)))],
                          wert=len(zs), rezepte=namen,
                          titel_en="%d recipes learned" % len(zs) if len(zs) > 1 else "Recipe learned: %s" % namen[0]))
    return aus


def termine(con, tage):
    """Termine aus ereignisse.toml, deren Beginn in den Tagen liegt: [dict(tag, titel, art)]."""
    from .. import abfragen
    if not tage:
        return []
    von, bis = tage[0].isoformat(), tage[-1].isoformat()
    try:
        alle = abfragen.termine(con)
    except sqlite3.OperationalError:
        return []
    return [dict(tag=z["beginn"], titel=z["titel"] or z["kennung"], art=z["art"] or "") for z in alle if z["beginn"] and von <= z["beginn"] <= bis]


def naechster_termin(con, jetzt):
    """Der naechste Termin nach heute: dict(tag, titel, art, in_tagen) oder None."""
    from .. import abfragen
    heute = datetime.date.fromtimestamp(jetzt)
    try:
        alle = abfragen.termine(con)
    except sqlite3.OperationalError:
        return None
    for z in alle:
        try:
            d = datetime.date.fromisoformat(z["beginn"] or "")
        except ValueError:
            continue
        if d > heute:
            return dict(tag=d.isoformat(), titel=z["titel"] or z["kennung"], art=z["art"] or "", in_tagen=(d - heute).days)
    return None


def je_tag(marken, tage_zahl):
    """Marken nach Tag zum Zeichnen: {tag: dict(marken, gruppen, gebuendelt)}. gruppen: Listen von Marken, je eine Gruppe ein Symbol.
    Bis BUENDEL_LANG Tage: mehrere Marken derselben Art an einem Tag werden eine Gruppe ("Großer Kauf ×17"); sind es danach mehr als
    BUENDEL_MAX Gruppen, wird der ganze Tag eine Gruppe. Bei mehr Tagen wird jeder Tag mit mehr als einer Marke eine Gruppe.
    gebuendelt: der Tag ist eine gemischte Gruppe ("5 Ereignisse")."""
    aus = {}
    for m in marken:
        aus.setdefault(m["tag"], dict(marken=[], gruppen=[], gebuendelt=False))["marken"].append(m)
    for d in aus.values():
        d["marken"].sort(key=lambda m: (ARTEN.index(m["art"]) if m["art"] in ARTEN else 99, m["zeit"] or 0))
        if tage_zahl > BUENDEL_LANG:
            gruppen = [d["marken"]] if len(d["marken"]) > 1 else [[m] for m in d["marken"]]
        else:
            je_art = {}
            for m in d["marken"]:
                je_art.setdefault(m["art"], []).append(m)
            gruppen = list(je_art.values())
            if len(gruppen) > BUENDEL_MAX:
                gruppen = [d["marken"]]
        d["gruppen"] = gruppen
        d["gebuendelt"] = len(gruppen) == 1 and len({m["art"] for m in gruppen[0]}) > 1
    return aus


# ---------------------------------------------------------------------------
# Alles zusammen
# ---------------------------------------------------------------------------

def _sicher(name, f, *args):
    try:
        return f(*args)
    except Exception:
        protokoll.fehler("Zeitstrahl: %s nicht gerechnet" % name)
        return []


def alle_marken(con, konfig, jetzt, runden=None, markt=None):
    """Alle Marken des ganzen Verlaufs, nach Zeit. runden: aktivitaet.runden (sonst gerechnet); markt: lager.Markt fuer Namen und Bilder."""
    from . import aktivitaet, instanzen, lager
    if runden is None:
        runden = _sicher("Runden", aktivitaet.runden, con, konfig, jetzt)
    if markt is None:
        try:
            markt = lager.Markt(con, konfig)
        except Exception:
            markt = None
    try:
        idaten = instanzen.lade(konfig)
    except Exception:
        idaten = {}
    karte = charakter_karte(bekannte_charaktere(con))
    m = []
    m += _sicher("Sammeltage", sammel_marken, runden, karte)
    m += _sicher("Dungeons", dungeon_marken, runden, idaten, karte)
    m += _sicher("Drops", drop_marken, runden, karte)
    m += _sicher("Handel", handel_marken, con, konfig["markt"]["tsm_realm"], markt, karte)
    m += _sicher("Herstellung", herstell_marken, con, markt)
    m += _sicher("Rezepte", rezept_marken, con, karte)
    m.sort(key=lambda x: (x["zeit"] or 0, ARTEN.index(x["art"]) if x["art"] in ARTEN else 99))
    return m


def bekannte_charaktere(con):
    """Alle Schluessel 'Name-Realm' aus Charakterliste und Goldstaenden."""
    aus = set()
    for sql in ("SELECT schluessel FROM charakter", "SELECT DISTINCT charakter FROM gold_stand", "SELECT DISTINCT charakter FROM gold_verlauf"):
        try:
            aus |= {z[0] for z in con.execute(sql) if z[0] and "-" in z[0]}
        except sqlite3.OperationalError:
            pass
    return aus


def zeitstrahl(con, konfig, jetzt, zeitraum=STANDARD_ZEITRAUM, runden=None, markt=None):
    """Alles fuer die Ansicht: dict(zeitraum, tage, linien, marken (nur im Zeitraum), termine, naechster_termin, schwellen, fehlt).
    zeitraum: 7, 30, 90 oder 0 (alles)."""
    zeitraum = zeitraum if zeitraum in ZEITRAEUME else STANDARD_ZEITRAUM
    tage = tage_fuer(con, jetzt, zeitraum)
    l = linien(con, tage)
    von, bis = tage[0].isoformat(), tage[-1].isoformat()
    marken = [m for m in alle_marken(con, konfig, jetzt, runden, markt) if von <= m["tag"] <= bis]
    return dict(zeitraum=zeitraum, tage=tage, linien=l, marken=marken, termine=_sicher("Termine", termine, con, tage),
                naechster_termin=_sicher("Naechster Termin", naechster_termin, con, jetzt) or None,
                schwellen=dict(sammeln=(SAMMEL_ANTEIL, SAMMEL_MIN), drop=(DROP_ANTEIL, DROP_MIN), handel=(HANDEL_ANTEIL, HANDEL_MIN),
                               herstellen=HERSTELL_MIN, min_werte=MIN_WERTE),
                fehlt=FEHLT)
