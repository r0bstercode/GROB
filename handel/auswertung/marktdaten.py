"""Auswertung der oeffentlichen Marktdaten (Tabellen oeff_*): Marktuebersicht, Preisreihen, Mischpreis aus Preisstufen,
marktweite Chancen, drei Fallrechnungen und die Pruefliste fuer den naechsten AH-Besuch.

Hier wird nur gelesen und gerechnet. Was eine Zahl ist, steht dabei:
  Beobachtung  Angebotspreise und gelistete Mengen eines Marktstands (fremde Marktbeobachtung, Quelle und Zeit dabei)
  Modell       Marktwert und Verkaeufe je Tag des Anbieters. 'Verkauft' ist dort geschaetzt: verschwundene Auktionen mit
               mindestens zwei Stunden Restzeit, also gekauft ODER abgebrochen.
  Eigen        Robs eigene Abschluesse aus der TSM-Buchhaltung (netto je Stueck).
Nichts hier ist eine Kaufempfehlung: Jede Chance nennt die Pruefung am AH als naechsten Schritt und einen Grund, sie zu verwerfen.
"""

import math
import re
import sqlite3
import statistics

from .. import rechenlauf, sprache
from ..sammler import oeffentlich
from . import lager, rechnen

ALT_AB = 150 * 60              # ein Marktstand, der aelter ist, gilt als zu alt fuer eine Entscheidung
ABSCHLAG = 0.80                # "guenstig": 10. Perzentil hoechstens 80 % des Marktwerts
BREIT = 0.90                   # liegt auch der Median unter 90 %, ist der ganze Markt billiger und nicht nur ein Angebot
MIN_VERKAEUFE = 5.0            # geschaetzte Verkaeufe je Tag, ab denen eine Ware als gaengig gilt
MIN_AUKTIONEN = 5
ANTEIL_TAG = 0.10              # je Geschaeft hoechstens 10 % der geschaetzten Tagesverkaeufe (wie Plan 7.6)
FAELLT = -15.0                 # Trend des Anbieters in Prozent, ab dem der Marktwert als ueberholt gilt
UMSCHLAG_UNGLAUBWUERDIG = 3.0  # "verkauft je Tag" ueber dem Dreifachen des gelisteten Bestands: Umlisten zaehlt mit
VARIANTEN_KLASSEN = (2, 4)     # Waffen und Ruestung: Zufallsverzauberungen teilen sich beim Anbieter eine Item-Nummer
EIGEN_AB = 3                   # ab so vielen selbst verkauften Stueck zaehlt der eigene Median als zweiter Verkaufspreis


def rechnen_geld(kupfer):
    """Kupfer als Text nach der Geldregel (handel\\geld.py, wie Seite und Spiel): "893g 48s", "17s 61c"; ohne Betrag "–"."""
    from .. import geld
    return geld.text(kupfer)


def markt(con, konfig):
    return oeffentlich.markt_lokal(con, konfig)


def letzter_stand(con, m):
    return con.execute("SELECT * FROM oeff_stand WHERE markt_id=? AND vollstaendig=1 ORDER BY quellzeit DESC LIMIT 1", (m["id"],)).fetchone()


FENSTER_ERSTER_STAND = 3600    # ohne frueheren Stand: so weit vor der Quellzeit duerfen die Punkte eines Stands liegen


def stand_fenster(con, m, quellzeit):
    """(von, bis) fuer die Punkte eines Marktstands: nach dem vorigen Stand (beliebig, auch unvollstaendig) bis zur Quellzeit.

    Die Punkte eines Stands tragen die Zeit, zu der der Anbieter das Item zuletzt gesehen hat, nicht alle die Quellzeit
    (01.12.2026: im Stand 1796114628 hatten 5.699 von 7.046 Items die Zeit 161 s davor, im Stand 1796073836 5.829 von 7.196 rund
    eine Stunde davor). Alles nach dem vorigen Stand gehoert zu diesem. Ohne vorigen Stand gilt FENSTER_ERSTER_STAND."""
    vor = con.execute("SELECT MAX(quellzeit) FROM oeff_stand WHERE markt_id=? AND quellzeit<?", (m["id"], quellzeit - 5)).fetchone()[0]
    return (vor + 5 if vor is not None else quellzeit - FENSTER_ERSTER_STAND), quellzeit + 5


@rechenlauf.gemerkt(kopie=lambda u: {i: dict(d) for i, d in u.items()})
def uebersicht(con, m, quellzeit=None):
    """Alle zur Quellzeit angebotenen Items mit Preisen, Mengen, Kennzahlen und Stammdaten: item_id -> dict. In einem Rechenlauf
    (rechenlauf.einmal) einmal je Markt und Quellzeit; jeder Aufrufer bekommt eigene dicts (sie enthalten nur Werte).

    Je Item der juengste Punkt des Stands (stand_fenster): Punkte der Marktuebersicht, dazu ein nachgeladener Punkt genau zur
    Quellzeit (er belegt dann denselben Platz). Nachgeladene Historie frueherer Stunden zaehlt nicht als angeboten. zeit ist die Quellzeit."""
    if quellzeit is None:
        s = letzter_stand(con, m)
        if s is None:
            return {}
        quellzeit = s["quellzeit"]
    von, bis = stand_fenster(con, m, quellzeit)
    aus = {}
    for z in con.execute(
            "SELECT p.item_id, p.min_unit, p.p10_unit, p.median_unit, p.mean_unit, p.menge, p.auktionen, i.name, i.quality, i.klasse, i.unterklasse, "
            "i.class_id, i.item_level, i.sell_price, i.purchase_price FROM oeff_preis p LEFT JOIN oeff_item i ON i.item_id=p.item_id "
            "WHERE p.markt_id=? AND p.aufloesung='h' AND p.zeit>? AND p.zeit<=? AND (p.herkunft='uebersicht' OR p.zeit>=?) ORDER BY p.zeit",
            (m["id"], von, bis, quellzeit - 5)):
        aus[z["item_id"]] = dict(item_id=z["item_id"], min=z["min_unit"], p10=z["p10_unit"], median=z["median_unit"], mittel=z["mean_unit"], menge=z["menge"],
                                 auktionen=z["auktionen"], name=z["name"] or ("Item %d" % z["item_id"]), qualitaet=z["quality"], klasse=z["klasse"],
                                 unterklasse=z["unterklasse"], class_id=z["class_id"], stufe=z["item_level"], H=z["sell_price"] or 0, HE=z["purchase_price"],
                                 mv=None, hv=None, vpt=None, trend=None, tage=None, zeit=quellzeit)
    for z in con.execute(
            "SELECT k.item_id, k.market_value, k.historical_value, k.sold_per_day, k.trend_pct, k.days_seen FROM oeff_kennzahl k JOIN "
            "(SELECT item_id, MAX(zeit) z FROM oeff_kennzahl WHERE markt_id=? AND zeit<=? GROUP BY item_id) l ON l.item_id=k.item_id AND l.z=k.zeit WHERE k.markt_id=?",
            (m["id"], quellzeit + 5, m["id"])):
        d = aus.get(z["item_id"])
        if d is not None:
            d.update(mv=z["market_value"], hv=z["historical_value"], vpt=z["sold_per_day"], trend=z["trend_pct"], tage=z["days_seen"])
    ohne = [d for d in aus.values() if d["name"].startswith("Item ")]
    for d in ohne:                       # der Anbieter kennt den Namen nicht: aus der lokalen Itemtabelle
        z = con.execute("SELECT i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel=?", ("i:%d" % d["item_id"],)).fetchone()
        if z and z[0]:
            d["name"] = z[0]
    return aus


def reihe(con, m, item_id, aufloesung="h", seit=0):
    """Preisreihe eines Items, aufsteigend nach Zeit."""
    return [dict(zeit=z[0], min=z[1], p10=z[2], median=z[3], menge=z[4], auktionen=z[5], herkunft=z[6], bekannt_seit=z[7]) for z in con.execute(
        "SELECT zeit, min_unit, p10_unit, median_unit, menge, auktionen, herkunft, bekannt_seit FROM oeff_preis "
        "WHERE markt_id=? AND item_id=? AND aufloesung=? AND zeit>=? ORDER BY zeit", (m["id"], item_id, aufloesung, seit))]


def buch(con, m, item_id):
    """Das juengste Orderbuch eines Items: dict(quellzeit, zeilen [(preis, menge, auktionen, kurz)], menge, abgeschnitten, alt) oder None.

    alt: Das Orderbuch stammt von vor dem juengsten Marktstand. Seine Preisstufen koennen ueberholt sein; Mengen daraus sind
    dann eine Schaetzung, und am AH ist erneut zu pruefen.
    """
    b = con.execute("SELECT * FROM oeff_buch WHERE markt_id=? AND item_id=? ORDER BY quellzeit DESC LIMIT 1", (m["id"], item_id)).fetchone()
    if b is None:
        return None
    zeilen = [tuple(z) for z in con.execute("SELECT preis, menge, auktionen, kurz FROM oeff_buch_zeile WHERE buch_id=? ORDER BY preis", (b["id"],))]
    s = letzter_stand(con, m)
    return dict(quellzeit=b["quellzeit"], bekannt_seit=b["bekannt_seit"], zeilen=zeilen, menge=b["menge"], menge_gespeichert=b["menge_gespeichert"],
                auktionen=b["auktionen"], abgeschnitten=bool(b["abgeschnitten"]), alt=bool(s) and b["quellzeit"] < s["quellzeit"] - 5)


def mischpreis(zeilen, menge, grenze=None):
    """Was menge Stueck kosten, wenn man die Preisstufen von unten kauft. zeilen: (preis, vorrat, ...), aufsteigend.

    grenze: hoechster Stueckpreis, bis zu dem gekauft wird. Gibt dict(gedeckt, rest, kupfer, grenzpreis, schnitt, stufen) zurueck;
    rest ist der Bedarf, den das Orderbuch (bis zur Grenze) nicht deckt.
    """
    rest, kupfer, stufen, grenzpreis = int(menge), 0, [], None
    for z in sorted(zeilen):
        preis, vorrat = z[0], z[1]
        if rest <= 0 or (grenze is not None and preis > grenze):
            break
        nimm = min(rest, vorrat)
        if nimm > 0:
            stufen.append((preis, nimm))
            kupfer += nimm * preis
            rest -= nimm
            grenzpreis = preis
    gedeckt = int(menge) - rest
    return dict(menge=int(menge), gedeckt=gedeckt, rest=rest, kupfer=kupfer, grenzpreis=grenzpreis, schnitt=(kupfer // gedeckt) if gedeckt else None, stufen=stufen)


def einkauf(con, m, zeile, menge, haendler=None, buecher=None):
    """Kosten fuer menge Stueck eines Items, Stueck fuer Stueck aus der billigsten Quelle: Preisstufen des Orderbuchs, solange sie
    unter dem Haendlerpreis liegen, der Rest beim Haendler. Ohne Orderbuch geschaetzt mit dem 10. Perzentil.

    haendler: Einkaufspreis beim Haendler oder None. Ob der Haendler unbegrenzt Vorrat hat, ist nicht geprueft; der Text sagt das.
    Gibt dict(kupfer, gedeckt, rest, art, zeit, text, schnitt, grenzpreis, ah_stueck, haendler_stueck, alt, geschaetzt) zurueck.
    art: 'orderbuch', 'gemischt', 'geschaetzt', 'haendler' oder 'unbekannt'. grenzpreis und ah_stueck gelten fuer den Teil vom AH.
    alt: Das Orderbuch ist aelter als der Marktstand. geschaetzt: Die Menge vom AH ist nicht belegt (alt oder ohne Orderbuch).
    buecher: Zwischenspeicher item_id -> Orderbuch fuer viele Aufrufe in einer Rechnung (der Investitionsdurchlauf).
    """
    def aus(kupfer, ah, vom_haendler, rest, art, zeit, text, grenzpreis, alt=False):
        gedeckt = ah + vom_haendler
        if vom_haendler and ah:
            text += ", %d Stück beim Händler (Vorrat nicht geprüft)" % vom_haendler
        return dict(kupfer=kupfer, gedeckt=gedeckt, rest=rest, art=art, zeit=zeit, text=text, schnitt=(kupfer // gedeckt) if gedeckt else None, grenzpreis=grenzpreis,
                    ah_stueck=ah, haendler_stueck=vom_haendler, alt=alt, geschaetzt=bool(ah) and (alt or art == "geschaetzt"))

    if menge <= 0:
        return aus(0, 0, 0, 0, "nichts", None, "nichts zu kaufen", None)
    b = None
    if zeile and buecher is not None:
        if zeile["item_id"] not in buecher:
            buecher[zeile["item_id"]] = buch(con, m, zeile["item_id"])
        b = buecher[zeile["item_id"]]
    elif zeile:
        b = buch(con, m, zeile["item_id"])
    if haendler and (not zeile or not zeile.get("min") or haendler <= zeile["min"]):
        return aus(haendler * menge, 0, menge, 0, "haendler", None, "Händler, Vorrat nicht geprüft", None)
    if b and b["zeilen"]:
        x = mischpreis(b["zeilen"], menge, grenze=(haendler - 1) if haendler else None)
        vom_haendler = x["rest"] if haendler else 0
        if not x["gedeckt"] and vom_haendler:                # das Orderbuch hat unter dem Haendlerpreis nichts mehr
            return aus(haendler * menge, 0, menge, 0, "haendler", None, "Händler, Vorrat nicht geprüft", None)
        text = ("Orderbuch, %d Preisstufe%s" % (len(x["stufen"]), "" if len(x["stufen"]) == 1 else "n")) + (
            ", %d Stück nicht gedeckt" % x["rest"] if x["rest"] and not haendler else "") + (", Resttiefe abgeschnitten" if b["abgeschnitten"] and not haendler else "") + (
            ", älter als der Marktstand: erneut prüfen, Menge geschätzt" if b["alt"] else "")
        return aus(x["kupfer"] + vom_haendler * (haendler or 0), x["gedeckt"], vom_haendler, x["rest"] - vom_haendler, "gemischt" if vom_haendler else "orderbuch",
                   b["quellzeit"], text, x["grenzpreis"], b["alt"])
    if zeile and zeile.get("p10"):
        if haendler and haendler <= zeile["p10"]:            # nur das billigste Angebot liegt unter dem Haendler; seine Menge ist unbekannt
            return aus(haendler * menge, 0, menge, 0, "haendler", None, "Händler, Vorrat nicht geprüft", None)
        ah = min(menge, zeile.get("menge") or 0)
        vom_haendler = (menge - ah) if haendler else 0
        return aus(ah * zeile["p10"] + vom_haendler * (haendler or 0), ah, vom_haendler, menge - ah - vom_haendler, "geschaetzt", zeile["zeit"],
                   "geschätzt mit dem 10. Perzentil, Markttiefe unbekannt", None)
    return aus(0, 0, 0, menge, "unbekannt", None, "nicht angeboten oder kein Preis", None)


MUSTER_TAGE = 7                # so viele Tage Stundenhistorie braucht ein Tageszeitmuster mindestens
MUSTER_PROZENT = 7.0           # und so viel Abweichung vom Tagesmedian: mehr als Provision plus Gebuehr


@rechenlauf.gemerkt(kopie=list)
def zeitfenster(con, m, item_id):
    """Die Tageszeitfenster eines Items, die als Muster gelten: [(von_stunde, prozent, tage)], Ortszeit, je vier Stunden.

    Ein Fenster gilt nur, wenn seine Abweichung vom Tagesmedian groesser ist als die Streuung und als MUSTER_PROZENT und
    mindestens MUSTER_TAGE Tage vorliegen (dieselbe Regel wie die fett gesetzten Fenster der Itemseite). Meist ist die Liste
    leer: Dann sagt die Tageszeit nichts, und 'jetzt oder spaeter' ist egal. In einem Rechenlauf (rechenlauf.einmal) je Item einmal.
    """
    mu = muster(con, m, item_id)
    if not mu or mu["tage"] < MUSTER_TAGE:
        return []
    return [(f, round(med, 1), n) for f, med, st, n in mu["fenster"] if abs(med) > st and abs(med) >= MUSTER_PROZENT]


def ablauf(con, konfig, item_id, gebuehr, eigen=None):
    """Robs eigene Erfahrung mit einem Produkt am AH und was sie kostet: dict(verkauft, abgelaufen, p, verloren).

    verkauft und abgelaufen zaehlen seine Einstellungen laut TSM-Buchhaltung. p ist die eigene Verkaufschance je Einstellung
    (rechnen.eigene_chance, erst ab rechnen.EIGEN_AB Einstellungen, sonst None). verloren: erwartete verlorene
    Einstellgebuehren, bis der Posten verkauft ist, also (1 - p) / p mal die Gebuehr; None ohne eigene Erfahrung.
    eigen: das Ergebnis von lager.eigene_einstellungen, wenn es der Aufrufer schon hat.
    """
    eigen = eigen if eigen is not None else lager.eigene_einstellungen(con, konfig)
    v, a = eigen.get("i:%d" % item_id, (0, 0))
    p = rechnen.eigene_chance(v, a)
    return dict(verkauft=v, abgelaufen=a, p=p, verloren=int(round((1 - p) / p * gebuehr)) if p else None)


def eigene_verkaeufe(con, item_id):
    """Robs eigene Verkaeufe am AH: dict(buchungen, stueck, median netto je Stueck, zuletzt, letzter Preis)."""
    z = con.execute("SELECT price, quantity, time FROM buchung WHERE art='verkauf' AND source='Auction' AND fehlt_seit IS NULL AND (item=? OR item LIKE ?) ORDER BY time",
                    ("i:%d" % item_id, "i:%d::%%" % item_id)).fetchall()
    if not z:
        return dict(buchungen=0, stueck=0, median=None, zuletzt=None, letzter=None)
    preise = [r["price"] for r in z for _ in range(min(r["quantity"], 50))]
    return dict(buchungen=len(z), stueck=sum(r["quantity"] for r in z), median=int(statistics.median(preise)), zuletzt=z[-1]["time"], letzter=z[-1]["price"])


def _varianten(d):
    return d.get("class_id") in VARIANTEN_KLASSEN and d.get("qualitaet") not in (None, "POOR", "COMMON")


# ---------------------------------------------------------------------------
# Marktweit entdecken
# ---------------------------------------------------------------------------

def chancen(con, konfig, jetzt, m=None, u=None):
    """Marktweite Chancen aus dem juengsten Marktstand, sortiert nach erwartetem Gold. Jede traegt Menge, Kaufgrenze, Einsatz,
    naechste Handlung und einen Grund, sie zu verwerfen. Gibt (liste, verworfen{grund: anzahl}) zurueck."""
    m = m or markt(con, konfig)
    if m is None:
        return [], {}
    u = u if u is not None else uebersicht(con, m)
    order = konfig["order"]
    marge, mindestgewinn, einsatz_max = float(order["marge_min"]), int(order["gewinn_je_order_min"]), int(order["einsatz_ohne_eigene_verkaeufe"])
    aus, verworfen = [], {}

    def weg(grund):
        verworfen[grund] = verworfen.get(grund, 0) + 1

    for d in u.values():
        if not d["min"] or not d["menge"]:
            continue
        # A: unter dem Haendlerwert. Sicherer Abnehmer, aber die Menge zum Mindestpreis kennt nur das Orderbuch.
        if d["H"] and d["min"] < d["H"]:
            b = buch(con, m, d["item_id"])
            kaufgrenze = d["H"] - 1
            # Auch hier gilt der Hoechsteinsatz: Menge mal Stueckpreisgrenze darf ihn nicht uebersteigen.
            if b:
                x = mischpreis(b["zeilen"], einsatz_max // kaufgrenze, grenze=kaufgrenze)
                gold, menge, einsatz = x["gedeckt"] * d["H"] - x["kupfer"], x["gedeckt"], x["kupfer"]
            elif d["min"] <= einsatz_max:
                gold, menge, einsatz = d["H"] - d["min"], 1, d["min"]          # sicher ist nur ein Stueck
            else:
                gold, menge, einsatz = 0, 0, 0
            if gold >= 2000:
                frisch = bool(b) and not b["alt"]
                aus.append(dict(art="haendler", item_id=d["item_id"], name=d["name"], menge=menge, kaufgrenze=kaufgrenze, gesamt=min(einsatz_max, menge * kaufgrenze),
                                einsatz=einsatz, gold=gold, absatz="Händler nimmt jede Menge", sicher=frisch, zeit=b["quellzeit"] if b else d["zeit"],
                                grund=sprache.t("Billigstes Angebot %s unter dem Händlerwert", "Cheapest offer %s below vendor value") % rechnen_geld(d["H"] - d["min"]),
                                handlung="Am AH prüfen, ob das Angebot noch steht; bis %d Stück kaufen, höchstens %d Kupfer je Stück und zusammen höchstens %s, beim Händler verkaufen" % (
                                    menge, kaufgrenze, rechnen_geld(min(einsatz_max, menge * kaufgrenze))),
                                verwerfen="Angebot weg oder Stückpreis ab %d Kupfer: dann bleibt nichts übrig" % d["H"],
                                beleg=dict(min=d["min"], haendler=d["H"], menge_gelistet=d["menge"], orderbuch=frisch, orderbuch_alt=bool(b) and b["alt"])))
            continue
        if not d["mv"] or not d["p10"] or d["p10"] > ABSCHLAG * d["mv"]:
            continue
        # B: deutlich unter dem Marktwert des Anbieters
        if (d["vpt"] or 0) < MIN_VERKAEUFE:
            weg("unter %d geschätzten Verkäufen je Tag" % MIN_VERKAEUFE)
            continue
        if (d["auktionen"] or 0) < MIN_AUKTIONEN:
            weg("weniger als %d Auktionen" % MIN_AUKTIONEN)
            continue
        if (d["tage"] or 0) < 7:
            weg("Marktwert aus weniger als 7 Tagen")
            continue
        if _varianten(d):
            weg("Waffe oder Rüstung mit möglichen Varianten: Preise verschiedener Verzauberungen sind vermischt")
            continue
        if (d["trend"] or 0) <= FAELLT:
            weg("Markt fällt (Trend des Anbieters unter %d %%): der Marktwert hinkt nach" % FAELLT)
            continue
        if d["vpt"] > UMSCHLAG_UNGLAUBWUERDIG * d["menge"]:
            weg("Absatz unglaubwürdig: geschätzte Verkäufe je Tag über dem Dreifachen des gelisteten Bestands (Umlisten zählt mit)")
            continue
        # Verkaufsziel: hoechstens, was die anderen heute verlangen (Median), und hoechstens der vorsichtigere Marktwert
        ziel = min(x for x in (d["mv"], d["hv"], d["median"]) if x)
        erloes = rechnen.netto_aus_brutto(ziel)
        kaufgrenze = int(erloes / (1 + marge))
        if d["p10"] > kaufgrenze:
            weg("Abstand zum heutigen Median kleiner als Provision plus %d %% Marge" % round(marge * 100))
            continue
        if d["p10"] > einsatz_max:
            weg("ein Stück kostet mehr als der Höchsteinsatz von %d g je Geschäft ohne eigene Verkäufe" % (einsatz_max // 10000))
            continue
        breit = bool(d["median"]) and d["median"] <= BREIT * d["mv"]
        # Die Menge gilt bis zur Stueckpreisgrenze: Auch dort darf sie den Hoechsteinsatz nicht uebersteigen (kaufgrenze >= p10).
        menge = max(1, min(int(math.ceil(d["menge"] * 0.10)), int(d["vpt"] * ANTEIL_TAG), einsatz_max // max(1, kaufgrenze)))
        b = buch(con, m, d["item_id"])
        if b:
            x = mischpreis(b["zeilen"], menge, grenze=kaufgrenze)
            menge, einsatz = x["gedeckt"], x["kupfer"]
        else:
            einsatz = menge * d["p10"]
        gold = menge * erloes - einsatz
        if menge <= 0 or gold < mindestgewinn:
            weg("erwarteter Gewinn unter %d g je Geschäft" % (mindestgewinn // 10000))
            continue
        frisch = bool(b) and not b["alt"]
        gesamt = min(einsatz_max, menge * kaufgrenze)
        aus.append(dict(art="breit" if breit else "duenn", item_id=d["item_id"], name=d["name"], menge=menge, kaufgrenze=kaufgrenze, gesamt=gesamt, einsatz=einsatz, gold=gold,
                        absatz="geschätzt %.0f je Tag, gelistet %d" % (d["vpt"], d["menge"]), sicher=False, zeit=b["quellzeit"] if b else d["zeit"],
                        grund=(sprache.t("Ganzer Markt billiger: Median %d %% des Marktwerts", "Whole market cheaper: median %d %% of market value")
                               % round(100 * d["median"] / d["mv"])) if breit else
                              (sprache.t("Einzelne billige Angebote: 10. Perzentil %d %% des Marktwerts, Median %d %%",
                                         "Some cheap offers: 10th percentile %d %% of market value, median %d %%")
                               % (round(100 * d["p10"] / d["mv"]), round(100 * (d["median"] or 0) / d["mv"]))),
                        handlung="Am AH scannen; bis %d Stück kaufen, solange der Stückpreis höchstens %d Kupfer ist und alles zusammen höchstens %s kostet" % (
                            menge, kaufgrenze, rechnen_geld(gesamt)),
                        verwerfen=("Der ganze Markt steht unter seinem Marktwert (Trend %+.0f %%): verwerfen, wenn der Mindestpreis beim nächsten Stand weiter fällt" % (d["trend"] or 0))
                                  if breit else "Billige Stück schon weg oder teurer als die Kaufgrenze",
                        beleg=dict(min=d["min"], p10=d["p10"], median=d["median"], marktwert=d["mv"], verkaufsziel=ziel, verkaeufe_je_tag=d["vpt"], menge_gelistet=d["menge"],
                                   auktionen=d["auktionen"], trend=d["trend"], orderbuch=frisch, orderbuch_alt=bool(b) and b["alt"])))
    rang = {"haendler": 0, "duenn": 1, "breit": 2}
    aus.sort(key=lambda c: (rang[c["art"]], -c["gold"]))
    return aus, verworfen


def herstellchancen(con, konfig, m=None, u=None, hoechstens=25):
    """Produkte, deren Fertigware am AH mehr bringt als die Zutaten kosten: alle Rezepte der Rezeptdatei, bepreist mit dem
    10. Perzentil (Kauf der Zutaten) und dem 10. Perzentil minus Provision (Verkauf des Produkts). kann: Rob kennt das Rezept."""
    m = m or markt(con, konfig)
    if m is None:
        return []
    u = u if u is not None else uebersicht(con, m)
    haendler = {z[0]: z[1] for z in con.execute("SELECT s.schluessel, i.vendor_buy FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.vendor_buy>0")}
    kann = {z[0] for z in con.execute("SELECT zauber FROM rezept_kann")}
    zutaten = {}
    for z in con.execute("SELECT zauber, item, menge FROM rezept_alle_zutat"):
        zutaten.setdefault(z[0], []).append((z[1], z[2]))
    aus = []
    for r in con.execute("SELECT zauber, beruf, name, produkt, ausbeute FROM rezept_alle WHERE produkt IS NOT NULL"):
        g = re.fullmatch(r"i:(\d+)", r["produkt"] or "")
        p = u.get(int(g.group(1))) if g else None
        if not p or not p["p10"] or (p["vpt"] or 0) < 2 or not zutaten.get(r["zauber"]) or _varianten(p):
            continue
        kosten, luecke = 0, None
        for item, menge in zutaten[r["zauber"]]:
            g2 = re.fullmatch(r"i:(\d+)", item)
            z = u.get(int(g2.group(1))) if g2 else None
            preise = [x for x in (haendler.get(item), z["p10"] if z else None) if x]
            if not preise:
                luecke = item
                break
            kosten += min(preise) * menge
        if luecke:
            continue
        erloes = rechnen.netto_aus_brutto(p["p10"]) * r["ausbeute"]
        if erloes - kosten < 5000 or erloes < 1.15 * kosten:
            continue
        abklingzeit = (r["name"] or "").startswith("Transmute") or r["name"] in ("Mooncloth", "Cured Rugged Hide", "Refined Deeprock Salt")
        aus.append(dict(zauber=r["zauber"], beruf=r["beruf"], rezept=r["name"], item_id=p["item_id"], name=p["name"], kosten=kosten, erloes=erloes,
                        spanne=erloes - kosten, kann=r["zauber"] in kann, verkaeufe=p["vpt"], abklingzeit=abklingzeit, gelistet=p["menge"], ausbeute=r["ausbeute"]))
    aus.sort(key=lambda x: (not x["kann"], x["abklingzeit"], -x["spanne"]))
    aus = aus[:hoechstens]
    for x in aus:
        # Der zweite Verkaufspreis: Robs eigener Median (netto je Stueck). Liegt die Spanne damit auf der anderen Seite der Null,
        # ist der Verkaufspreis zu pruefen und nicht die Herstellung zu empfehlen.
        v = eigene_verkaeufe(con, x["item_id"])
        x["spanne_eigen"] = (v["median"] * x["ausbeute"] - x["kosten"]) if v["stueck"] >= EIGEN_AB and v["median"] else None
        x["eigen_stueck"] = v["stueck"]
        x["pruefen"] = x["spanne_eigen"] is not None and x["spanne_eigen"] <= 0
    return aus


def knappheit(con, konfig, m=None, jetzt=None):
    """Items mit Stundenhistorie, deren Angebot gegen die letzten sieben Tage deutlich geschrumpft ist. Nur fuer Items der
    Warteschlange moeglich, weil nur sie eine Historie haben."""
    m = m or markt(con, konfig)
    if m is None:
        return []
    s = letzter_stand(con, m)
    if s is None:
        return []
    aus = []
    von, bis = stand_fenster(con, m, s["quellzeit"])
    for w in con.execute("SELECT item_id FROM oeff_warteschlange WHERE markt_id=? AND hist_geladen IS NOT NULL", (m["id"],)).fetchall():
        r = [p for p in reihe(con, m, w[0], "h", s["quellzeit"] - 7 * 86400) if p["menge"] and p["zeit"] <= bis]
        if len(r) < 48 or r[-1]["zeit"] <= von:          # der juengste Punkt muss zum juengsten Stand gehoeren (stand_fenster)
            continue
        menge, preis = statistics.median(p["menge"] for p in r), statistics.median(p["min"] for p in r if p["min"])
        jetzt_p = r[-1]
        if jetzt_p["menge"] <= 0.5 * menge and jetzt_p["min"] and jetzt_p["min"] >= 1.10 * preis:
            name = con.execute("SELECT name FROM oeff_item WHERE item_id=?", (w[0],)).fetchone()
            aus.append(dict(item_id=w[0], name=name[0] if name else str(w[0]), menge=jetzt_p["menge"], menge_median=int(menge), min=jetzt_p["min"], min_median=int(preis),
                            punkte=len(r)))
    aus.sort(key=lambda x: x["menge"] / max(1, x["menge_median"]))
    return aus


def signale(con, konfig, m):
    """Die zehn groessten Chancen des juengsten Marktstands, fuer Rang 4 der Warteschlange (Historie und Orderbuch nachladen)."""
    liste, _ = chancen(con, konfig, None, m)
    aus = [(c["item_id"], "Marktsignal: " + {"haendler": "unter Händlerwert", "breit": "Markt unter Marktwert", "duenn": "billige Einzelangebote"}[c["art"]]) for c in liste[:10]]
    try:
        from . import investition              # Produkte und Zutaten der besten Herstellungen: Preisstufen zu jedem Marktstand
        aus += investition.signale(con, konfig, m)
    except Exception:
        pass
    return aus


# ---------------------------------------------------------------------------
# Das Programm am Ergebnis messen: Chancen festhalten und spaeter gegen den Preisverlauf stellen
# ---------------------------------------------------------------------------

AUSGANG_STUNDEN = 72           # so lange hat ein Hinweis Zeit, sein Verkaufsziel zu erreichen


def halte_chancen(con, konfig, jetzt, m=None):
    """Schreibt die zehn groessten Chancen des juengsten Marktstands fest (damaliger Wissensstand). Ein Item bekommt je Tag eine Zeile;
    taucht es wieder auf, zaehlen nur 'zuletzt' und 'gesehen' weiter. Gibt die Zahl neuer Zeilen zurueck. Braucht eine schreibende Verbindung."""
    import time as _t
    m = m or markt(con, konfig)
    if m is None or not m.get("geprueft"):
        return 0
    s = letzter_stand(con, m)
    if s is None:
        return 0
    liste, _ = chancen(con, konfig, jetzt, m)
    tag = _t.strftime("%Y-%m-%d", _t.localtime(s["quellzeit"]))
    neu = 0
    with con:
        for c in liste[:10]:
            ziel = c["beleg"].get("verkaufsziel") or c["beleg"].get("haendler")
            if not con.execute("SELECT 1 FROM oeff_chance WHERE markt_id=? AND item_id=? AND tag=?", (m["id"], c["item_id"], tag)).fetchone():
                neu += 1
            con.execute(
                "INSERT INTO oeff_chance (markt_id, item_id, tag, art, name, quellzeit, bekannt_seit, zuletzt, menge, kaufgrenze, einsatz, gold, ziel, min_unit, orderbuch, methode) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(markt_id, item_id, tag) DO UPDATE SET "
                "gesehen=gesehen+(excluded.quellzeit>zuletzt), zuletzt=MAX(zuletzt, excluded.quellzeit)",
                (m["id"], c["item_id"], tag, c["art"], c["name"], s["quellzeit"], jetzt, s["quellzeit"], c["menge"], c["kaufgrenze"], c["einsatz"], c["gold"], ziel,
                 c["beleg"].get("min"), 1 if c["beleg"].get("orderbuch") else 0, oeffentlich.METHODE))
    return neu


def chancen_ausgang(con, konfig, jetzt, m=None):
    """Was aus den festgehaltenen Chancen wurde, aus den spaeteren Stundenpunkten des Items. Eine historische Simulation, kein Abschluss:
    'Ziel erreicht' heisst nur, dass das billigste fremde Angebot spaeter mindestens am Verkaufsziel lag, ein eigenes Angebot zum Ziel also
    das billigste gewesen waere. Bei 'haendler' ist der Abnehmer sicher; dort zaehlt, ob das Angebot beim naechsten Stand noch dastand.

    status: offen (noch keine 72 Stunden und Ziel nicht erreicht), erreicht, verfehlt, ohne_daten. ergebnis: Kupfer zum Verkaufsziel (erreicht)
    oder zum letzten Mindestpreis bewertet (verfehlt), jeweils nach Provision und abzueglich Einsatz.
    """
    m = m or markt(con, konfig)
    aus = []
    if m is None:
        return aus
    try:
        zeilen = con.execute("SELECT * FROM oeff_chance WHERE markt_id=? ORDER BY quellzeit DESC, gold DESC", (m["id"],)).fetchall()
    except Exception:
        return aus
    for z in zeilen:
        r = [p for p in reihe(con, m, z["item_id"], "h", z["quellzeit"] + 600) if p["min"] and p["zeit"] <= z["quellzeit"] + AUSGANG_STUNDEN * 3600]
        d = dict(item_id=z["item_id"], name=z["name"], art=z["art"], quellzeit=z["quellzeit"], bekannt_seit=z["bekannt_seit"], menge=z["menge"], kaufgrenze=z["kaufgrenze"],
                 einsatz=z["einsatz"], erwartet=z["gold"], ziel=z["ziel"], gesehen=z["gesehen"], orderbuch=bool(z["orderbuch"]), punkte=len(r),
                 noch_da=None, status="ohne_daten", nach_stunden=None, ergebnis=None)
        if r:
            d["noch_da"] = r[0]["min"] <= z["kaufgrenze"]                    # war der Preis beim naechsten Stand noch unter der Kaufgrenze?
            abgelaufen = jetzt - z["quellzeit"] >= AUSGANG_STUNDEN * 3600
            if z["art"] == "haendler":
                d["status"] = "erreicht" if d["noch_da"] else "verfehlt"
                d["ergebnis"] = z["gold"] if d["noch_da"] else 0
            else:
                treffer = next((p for p in r if z["ziel"] and p["min"] >= z["ziel"]), None)
                if treffer:
                    d.update(status="erreicht", nach_stunden=round((treffer["zeit"] - z["quellzeit"]) / 3600, 1),
                             ergebnis=rechnen.netto_aus_brutto(z["ziel"] * z["menge"]) - z["einsatz"])
                elif abgelaufen:
                    d.update(status="verfehlt", ergebnis=rechnen.netto_aus_brutto(r[-1]["min"] * z["menge"]) - z["einsatz"])
                else:
                    d["status"] = "offen"
        aus.append(d)
    return aus


# ---------------------------------------------------------------------------
# Fallrechnungen
# ---------------------------------------------------------------------------

def _zeile(u, con, m, item_id):
    d = u.get(item_id)
    if d is None:
        z = con.execute("SELECT name, sell_price, purchase_price FROM oeff_item WHERE item_id=?", (item_id,)).fetchone()
        return dict(item_id=item_id, name=z["name"] if z else "Item %d" % item_id, min=None, p10=None, median=None, menge=0, auktionen=0, mv=None, vpt=None,
                    H=(z["sell_price"] if z else 0) or 0, zeit=None, angeboten=False)
    return dict(d, angeboten=True)


# Reine Sammelberufe zaehlen bei der Ableitung nicht: Ihre Ausbeute kommt aus der Welt, nicht aus einem Rezept mit Zutaten, das sich
# gegen den Rohverkauf rechnen liesse. Bergbau bleibt drin (Verhuetten: Erz zu Barren ist ein Rezept mit Zutaten).
SAMMELBERUFE = frozenset(("herbalism", "skinning", "fishing"))


def beruf_schluessel(name):
    """Ein Berufsname in der Schreibweise von rezept_alle.beruf: 'Blacksmithing' -> 'blacksmithing', 'First Aid' -> 'first-aid'."""
    return "-".join(str(name or "").lower().split())


def herstellberufe(con, konfig):
    """Die Berufe, fuer die das Programm Herstellung rechnet (Schluessel wie rezept_alle.beruf). Aus [herstellung] berufe; ist die Liste
    leer, die Herstellungsberufe der eigenen Charaktere (charakter_beruf und die Berufe gelernter Rezepte in rezept_kann) ohne reine
    Sammelberufe. Eine leere Menge heisst: Ueber die eigenen Berufe ist nichts bekannt."""
    eingetragen = (getattr(konfig, "werte", konfig).get("herstellung") or {}).get("berufe") or []
    if eingetragen:
        return {beruf_schluessel(b) for b in eingetragen}
    gefunden = set()
    for sql in ("SELECT beruf FROM charakter_beruf", "SELECT r.beruf FROM rezept_kann k JOIN rezept_alle r ON r.zauber=k.zauber"):
        try:
            gefunden |= {beruf_schluessel(z[0]) for z in con.execute(sql)}
        except sqlite3.OperationalError:
            pass                  # Datenbank ohne diese Tabellen
    return gefunden - SAMMELBERUFE - {""}


def ist_schmieden(beruf):
    """True, wenn ein Beruf (Name oder Schluessel) Schmiedekunst ist. Nur dann sagen die Texte 'Schmiede' statt 'Herstellung'."""
    return beruf_schluessel(beruf) == "blacksmithing"


def nur_schmieden(berufe):
    """True, wenn die Herstellung nur Schmiedekunst umfasst (Ergebnis von herstellberufe oder Liste von Berufen eines Falls)."""
    berufe = {beruf_schluessel(b) for b in berufe or []}
    return bool(berufe) and all(ist_schmieden(b) for b in berufe)


def fall_schmied(con, konfig, jetzt, rezeptname=None, anzahl=1, m=None, u=None, alle=False):
    """Ein hergestelltes Produkt gegen den Rohverkauf seiner Zutaten: was fehlt und was der Zukauf ueber die Preisstufen kostet, was
    die eigenen Zutaten roh braechten, was das Produkt bringt (eigene Abschluesse, Marktstand, Modell). Ohne Namen das umsatzstaerkste
    eigene Produkt aus [quellen] start_rezepte, beschraenkt auf die Berufe aus herstellberufe (ist darueber nichts bekannt, zaehlt
    jedes Rezept der Startliste). Der Name 'schmied' ist geblieben, weil die Schluessel daran haengen (Export, Empfehlungen)."""
    m = m or markt(con, konfig)
    if m is None:
        return None
    u = u if u is not None else uebersicht(con, m)
    namen = [rezeptname] if rezeptname else list(konfig["quellen"]["start_rezepte"])
    berufe = set() if rezeptname else herstellberufe(con, konfig)
    rezepte = []
    for n in namen:
        for r in con.execute("SELECT zauber, beruf, name, produkt, ausbeute FROM rezept_alle WHERE name=? COLLATE NOCASE", (n,)):
            i = oeffentlich._id(r["produkt"])
            if i and (rezeptname or not berufe or beruf_schluessel(r["beruf"]) in berufe):
                rezepte.append((eigene_verkaeufe(con, i), r, i))
    if not rezepte:
        return None
    if alle:
        faelle = [fall_schmied(con, konfig, jetzt, r["name"], anzahl, m, u) for _, r, _ in rezepte]
        # Vorn steht nur, was vollstaendig bepreist ist und dessen zwei Verkaufspreise sich nicht widersprechen.
        return sorted([f for f in faelle if f], key=lambda f: (not f["auswahl"], -(f["vorteil"] if f["vorteil"] is not None else -10**12)))
    verkauf, r, produkt_id = max(rezepte, key=lambda x: (x[0]["median"] or 0) * x[0]["stueck"])
    p = _zeile(u, con, m, produkt_id)
    frei = lager.freier_bestand(con, konfig)
    haendler = {z[0]: z[1] for z in con.execute("SELECT s.schluessel, i.vendor_buy FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.vendor_buy>0")}
    zutaten, zukauf, roh, offen, fehlend = [], 0, 0, [], []
    for z in con.execute("SELECT item, menge FROM rezept_alle_zutat WHERE zauber=? ORDER BY menge DESC", (r["zauber"],)).fetchall():
        i = oeffentlich._id(z["item"])
        d = _zeile(u, con, m, i)
        bedarf = z["menge"] * anzahl
        habe = min(bedarf, frei.get(z["item"], {}).get("menge", 0))
        k = einkauf(con, m, d if d["angeboten"] else None, bedarf - habe, haendler.get(z["item"]))
        # Rohverkauf der eigenen Stueck: zum 10. Perzentil, nach Provision. Eigene Zutaten sind nicht gratis.
        roh_wert = rechnen.netto_aus_brutto(habe * d["p10"]) if d["p10"] else (habe * d["H"])
        if k["rest"]:
            offen.append("%s: %d Stück nicht gedeckt" % (d["name"], k["rest"]))
            fehlend.append("%d × %s" % (k["rest"], d["name"]))
        if k["alt"]:
            offen.append("%s: Orderbuch älter als der Marktstand, am AH erneut prüfen (Menge geschätzt)" % d["name"])
        if habe and not d["p10"]:
            offen.append("%s: kein Marktpreis für den Rohverkauf, gerechnet mit dem Händlerwert" % d["name"])
        zukauf += k["kupfer"]
        roh += roh_wert
        # Vorstufe: Kann ein eigener Charakter die Zutat selbst herstellen, und waere das billiger als der Kauf? Nur als Hinweis, nicht in der Summe.
        selbst = None
        for v in con.execute("SELECT r2.zauber, r2.name, r2.ausbeute FROM rezept r2 WHERE r2.produkt=?", (z["item"],)).fetchall():
            teile = con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=?", (v["zauber"],)).fetchall()
            preise = [(_zeile(u, con, m, oeffentlich._id(t["item"])) if oeffentlich._id(t["item"]) else {}).get("p10") or haendler.get(t["item"]) for t in teile]
            if teile and all(preise) and bedarf - habe > 0:
                kosten = sum(pr * t["menge"] for pr, t in zip(preise, teile)) * (bedarf - habe) // max(1, v["ausbeute"])
                if selbst is None or kosten < selbst["kupfer"]:
                    selbst = dict(rezept=v["name"], kupfer=kosten, spart=k["kupfer"] - kosten)
        zutaten.append(dict(item_id=i, name=d["name"], bedarf=bedarf, habe=habe, fehlt=bedarf - habe, kauf=k, roh=roh_wert, p10=d["p10"], min=d["min"], selbst=selbst))
    stueck = anzahl * r["ausbeute"]
    preis_markt = (p["min"] - 1) if p["min"] else None
    erloes = dict(eigen=(verkauf["median"] * stueck) if verkauf["median"] else None,
                  markt=rechnen.netto_aus_brutto(preis_markt * stueck) if preis_markt else None,
                  modell=rechnen.netto_aus_brutto(p["mv"] * stueck) if p.get("mv") else None)
    gebuehr = rechnen.gebuehr(p["H"], stueck, 24)
    basis = erloes["markt"] if erloes["markt"] is not None else erloes["eigen"]
    # Fehlt eine Pflichtzutat, stuenden Teilkosten gegen den Erloes des ganzen Produkts: Dann bleibt der Vorteil offen.
    vollstaendig = not fehlend

    # Robs eigene Erfahrung mit diesem Produkt: Lief es oft ab, gehen die verlorenen Einstellgebuehren vom Vorteil ab.
    ab = ablauf(con, konfig, produkt_id, gebuehr)

    def gegen(erloes_):
        return (erloes_ - zukauf - roh - (ab["verloren"] or 0)) if erloes_ is not None and vollstaendig else None
    vorteil = gegen(basis)
    # Zwei Verkaufspreise nebeneinander: was die anderen heute verlangen, und was Rob selbst erzielt hat (ab EIGEN_AB Stueck).
    vorteil_markt = gegen(erloes["markt"])
    vorteil_eigen = gegen(erloes["eigen"]) if verkauf["stueck"] >= EIGEN_AB else None
    widerspruch = vorteil_markt is not None and vorteil_eigen is not None and (vorteil_markt > 0) != (vorteil_eigen > 0)
    urteil = "unvollstaendig" if not vollstaendig else ("verkaufspreis_pruefen" if widerspruch else ("offen" if vorteil is None else ("lohnt" if vorteil > 0 else "lohnt_nicht")))
    return dict(rezept=r["name"], beruf=r["beruf"], produkt=p, anzahl=anzahl, stueck=stueck, zutaten=zutaten, zukauf=zukauf, roh=roh, erloes=erloes, gebuehr=gebuehr,
                verkauf=verkauf, vorteil=vorteil, basis="markt" if erloes["markt"] is not None else ("eigen" if erloes["eigen"] is not None else None), offen=offen,
                vollstaendig=vollstaendig, fehlend=fehlend, vorteil_markt=vorteil_markt, vorteil_eigen=vorteil_eigen, urteil=urteil,
                auswahl=vorteil is not None and not widerspruch, ablauf=ab,
                absatz=p.get("vpt"), zeit=p["zeit"], alt=bool(p["zeit"]) and jetzt - p["zeit"] > ALT_AB)


def raidkorb_liste(con, konfig):
    """Der Korb: Zeilen offener Raids von der Seite Raidkorb, sonst der Vorschlag aus [quellen]. Gibt (herkunft, [(item_id, name, soll)]) zurueck."""
    zeilen = []
    try:
        from . import listen
        for item, menge in sorted(listen.wagen_summe(con).items()):
            i = oeffentlich._id(item)
            if i:
                zeilen.append((i, None, menge))
    except Exception:
        pass
    if zeilen:
        return "offene Raids der Seite Raidkorb", zeilen
    for name, menge in konfig["quellen"]["raidkorb_vorschlag"]:
        i = oeffentlich.finde(con, name)
        if i:
            zeilen.append((i, name, menge))
    return "Vorschlag aus einstellungen.toml (Mengen sind eine Annahme)", zeilen


def fall_raidkorb(con, konfig, jetzt, m=None, u=None):
    """Der Tank-Raidkorb: Soll, eigener Bestand, Einkaufsmenge und ihr Preis ueber die Preisstufen heute; dazu der Preis des ganzen
    Korbs zu jedem frueheren Marktstand. Rueckwirkend liefert der Anbieter keine Preisstufen, nur Mindestpreis, 10. Perzentil und
    Median: Der fruehere Korbpreis ist deshalb mit dem 10. Perzentil gerechnet und eine Naeherung."""
    m = m or markt(con, konfig)
    if m is None:
        return None
    u = u if u is not None else uebersicht(con, m)
    herkunft, liste = raidkorb_liste(con, konfig)
    if not liste:
        return None
    bestand = lager.bestand_je_item(con)
    zeilen, summe, offen = [], 0, []
    for item_id, name, soll in liste:
        d = _zeile(u, con, m, item_id)
        habe = bestand.get("i:%d" % item_id, {}).get("menge", 0)
        fehlt = max(0, soll - habe)
        k = einkauf(con, m, d if d["angeboten"] else None, fehlt)
        if k["rest"]:
            offen.append("%s: %d Stück nicht gedeckt" % (d["name"], k["rest"]))
        if fehlt and k["art"] == "geschaetzt":
            offen.append("%s: Markttiefe unbekannt (kein Orderbuch)" % d["name"])
        if k["alt"]:
            offen.append("%s: Orderbuch älter als der Marktstand, erneut prüfen" % d["name"])
        summe += k["kupfer"]
        zeilen.append(dict(item_id=item_id, name=d["name"], soll=soll, habe=habe, fehlt=fehlt, kauf=k, p10=d["p10"], min=d["min"]))
    # Korbpreis ueber die Zeit: volle Sollmengen zum 10. Perzentil, nur Marktstaende, an denen jedes Item einen Punkt hat
    reihen = {i: {p["zeit"] // 600: p for p in reihe(con, m, i, "h")} for i, _, _ in liste}
    gemeinsam = set.intersection(*(set(r) for r in reihen.values())) if reihen else set()
    verlauf = []
    for k in sorted(gemeinsam):
        if all(reihen[i][k]["p10"] for i, _, _ in liste):
            verlauf.append(dict(zeit=reihen[liste[0][0]][k]["zeit"], kupfer=sum(reihen[i][k]["p10"] * soll for i, _, soll in liste),
                                kupfer_min=sum((reihen[i][k]["min"] or reihen[i][k]["p10"]) * soll for i, _, soll in liste)))
    aus = dict(herkunft=herkunft, zeilen=zeilen, einkauf=summe, offen=offen, verlauf=verlauf, soll_wert=None, guenstig=None, teuer=None, rang=None)
    if verlauf:
        werte = [v["kupfer"] for v in verlauf]
        heute = verlauf[-1]
        aus.update(soll_wert=heute["kupfer"], guenstig=min(verlauf, key=lambda v: v["kupfer"]), teuer=max(verlauf, key=lambda v: v["kupfer"]),
                   median=int(statistics.median(werte)), rang=sum(1 for w in werte if w <= heute["kupfer"]) / len(werte), punkte=len(verlauf),
                   tage=len({v["zeit"] // 86400 for v in verlauf}))
    return aus


def fall_gelegenheit(con, konfig, jetzt, m=None, u=None):
    """Die groesste marktweite Chance mit Kaufgrenze, oder der begruendete Verzicht, wenn keine die Regeln uebersteht."""
    m = m or markt(con, konfig)
    if m is None:
        return None
    liste, verworfen = chancen(con, konfig, jetzt, m, u)
    s = letzter_stand(con, m)
    alt = s is None or jetzt - s["quellzeit"] > ALT_AB
    return dict(chance=liste[0] if liste else None, weitere=liste[1:6], anzahl=len(liste), verworfen=verworfen, alt=alt, zeit=s["quellzeit"] if s else None,
                geprueft=bool(m.get("geprueft")))


def pruefliste(con, konfig, jetzt, m=None, u=None):
    """Was Rob beim naechsten AH-Besuch anklickt: Item, Menge, Stueckpreis-Grenze, Gesamteinsatz und wofuer. Hoechstens zwoelf Zeilen.

    gesamt: Was alle Stueck dieser Zeile zusammen hoechstens kosten duerfen. Menge mal Stueckpreis-Grenze liegt nie darueber;
    stehen am AH andere Angebote als erwartet, rechnet das Addon die bezahlbare Menge aus dem Gesamteinsatz neu.
    """
    m = m or markt(con, konfig)
    if m is None:
        return []
    u = u if u is not None else uebersicht(con, m)
    aus = []

    def bedarf(z, wofuer, hinweis):
        """Eine Fehlmenge: nur der Teil, der vom AH kommt. Was der Haendler liefert, steht im Hinweis und braucht keine Pruefung am AH."""
        k = z["kauf"]
        menge = k["ah_stueck"] + k["rest"]
        grenze = k.get("grenzpreis") or z["p10"]
        if menge > 0:
            aus.append(dict(item_id=z["item_id"], name=z["name"], menge=menge, grenze=grenze, gesamt=(menge * grenze) if grenze else None, wofuer=wofuer, hinweis=hinweis))

    from . import investition                     # hier und nicht oben: investition baut auf diesem Modul auf
    aus.extend((investition.durchlauf(con, konfig, jetzt, m=m, u=u) or {}).get("pruefzeilen", []))
    # Nur der Korb offener Raids (wie empfehlungen._aus_pruefliste): Den Beispielkorb aus einstellungen.toml ersetzt der
    # Einkaufszettel der Versorgung; als eigene Zeile stuende dasselbe Item mit zweiter Grenze im Addon (F7).
    korb = fall_raidkorb(con, konfig, jetzt, m, u)
    if korb and korb["herkunft"].startswith("offene Raids"):
        for z in korb["zeilen"]:
            if z["fehlt"]:
                bedarf(z, sprache.t("Raidkorb", "Raid basket"), "zusammen %s; %s" % (rechnen_geld(z["kauf"]["kupfer"]), z["kauf"]["text"]))
    # Nur ein auswahlfaehiger, lohnender Herstellungsfall (wie empfehlungen._aus_schmiede); unvollstaendig heisst: keine Zeile (F1).
    schmiede = fall_schmied(con, konfig, jetzt, None, 1, m, u, alle=True)
    schmied = next((f for f in schmiede or [] if f["auswahl"] and (f["vorteil"] or 0) > 0), None)
    for z in (schmied or {}).get("zutaten", []):
        if z["fehlt"]:
            bedarf(z, sprache.t("Zutat für ", "Reagent for ") + schmied["rezept"], z["kauf"]["text"])
    if schmied and schmied["produkt"].get("angeboten"):
        aus.append(dict(item_id=schmied["produkt"]["item_id"], name=schmied["produkt"]["name"], menge=1, grenze=None, gesamt=None, wofuer=sprache.t("Verkaufspreis prüfen", "Check sell price"),
                        hinweis="billigstes fremdes Angebot und Zahl der Angebote ansehen, bevor du herstellst"))
    liste, _ = chancen(con, konfig, jetzt, m, u)
    for c in liste[:3]:
        aus.append(dict(item_id=c["item_id"], name=c["name"], menge=c["menge"], grenze=c["kaufgrenze"], gesamt=c["gesamt"], wofuer="Chance: " + c["grund"],
                        hinweis=("Orderbuch älter als der Marktstand, Menge geschätzt. " if c["beleg"].get("orderbuch_alt") else "") + c["verwerfen"]))
    return aus[:12]


# ---------------------------------------------------------------------------
# Muster: Tageszeit und Wochentag, nur mit Zahl der Tage, fehlenden Stunden und Streuung
# ---------------------------------------------------------------------------

def muster(con, m, item_id):
    """Mindestpreis je Tageszeitfenster (sechs Fenster zu vier Stunden, Ortszeit) relativ zum Median des jeweiligen Tages.
    Gibt dict(tage, punkte, fehlend, fenster=[(von, median %, streuung %, tage)]) zurueck; None unter drei Tagen."""
    import time as _t
    r = [p for p in reihe(con, m, item_id, "h") if p["min"]]
    if not r:
        return None
    je_tag = {}
    for p in r:
        lt = _t.localtime(p["zeit"])
        je_tag.setdefault((lt.tm_year, lt.tm_yday), []).append((lt.tm_hour // 4, p["min"]))
    tage = {k: v for k, v in je_tag.items() if len(v) >= 12}
    if len(tage) < 3:
        return None
    fenster = {}
    for v in tage.values():
        mitte = statistics.median(x[1] for x in v)
        for f in range(6):
            w = [x[1] for x in v if x[0] == f]
            if w and mitte:
                fenster.setdefault(f, []).append(statistics.median(w) / mitte * 100 - 100)
    erwartet = int((r[-1]["zeit"] - r[0]["zeit"]) / 3600) + 1
    return dict(tage=len(tage), punkte=len(r), fehlend=max(0, erwartet - len(r)),
                fenster=[(f * 4, statistics.median(w), statistics.pstdev(w) if len(w) > 1 else 0.0, len(w)) for f, w in sorted(fenster.items())])
