"""Import aus einer oeffentlichen Marktquelle (Schalter 2): Forever AH, forever-ah.com.

Drei Dinge, alle lesend und alle ueber die Netzschranke (handel/netz.py):
  1. Marktuebersicht: alle angebotenen Items eines Auktionshauses zu einer Quellzeit (37 Seiten zu 200 Items).
  2. Historie je Item: Stundenpunkte (der Anbieter haelt hoechstens 62 Tage) und Tageswerte, nacheinander aus einer
     fortsetzbaren Warteschlange.
  3. Orderbuch je Item: Preisstufen mit Stueckzahl zur Quellzeit.

Nichts wird doppelt gespeichert: Jeder Preispunkt hat den Schluessel (Markt, Item, Aufloesung, Zeit des Marktstands). Ein
zweiter Lauf, ein Abbruch mittendrin und ein Neustart aendern deshalb keine vorhandene Zeile. bekannt_seit haelt fest, wann
das Programm einen Punkt erfuhr: Nachgeladene Historie taugt fuer Vergleiche, aber nicht als Wissen von damals.

Die Anbieter lesen dieselben stuendlichen Staende von Blizzard wie TSM. Ein Stand mit derselben Quellzeit ist dieselbe
Beobachtung und zaehlt in Auswertungen einmal (oeff_stand.gleich_tsm).
"""

import calendar
import json
import re
import time

from .. import netz, protokoll
from ..daten import db as dbm

ANBIETER = "foreverah"
METHODE = "foreverah-1"       # Methodenfassung des Imports; bei geaenderter Auswertung hochzaehlen
SEITE = 200                   # mehr liefert der Anbieter je Abruf nicht
STUNDEN_TAGE = 61             # der Anbieter gibt Stundenpunkte fuer hoechstens 62 Tage heraus
LUECKE = 5400                 # ab 90 Minuten zwischen zwei Marktstaenden fehlt mindestens einer
TAGE_AB = "2026-01-01T00:00:00Z"
GLEICHER_STAND = 600          # liegt ein TSM-Stand so nah an der Quellzeit, ist es derselbe Blizzard-Snapshot
AUSFALL_NACH = 3              # so viele Fehlschlaege in Folge ohne Antwort beenden den Lauf


class QuellFehler(RuntimeError):
    """Die Quelle hat geantwortet, aber nicht das Erwartete geliefert."""


def zeit(text):
    """'2026-11-29T17:22:41Z' (auch mit Sekundenbruchteilen) als Unix-Zeit. None, wenn der Text nicht passt."""
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)", text or "")
    return calendar.timegm(tuple(int(x) for x in m.groups()) + (0, 0, 0)) if m else None


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _ganz(x):
    return int(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


METHODE_FELDER = ("method_version", "methodology_version", "model_version", "method")


def methode_anbieter(stats):
    """Die Methodenfassung der Kennzahlen, wenn der Anbieter eine nennt (Forever AH nennt am 30.11.2026 keine); sonst None."""
    for f in METHODE_FELDER:
        w = (stats or {}).get(f)
        if isinstance(w, (str, int, float)) and not isinstance(w, bool) and str(w):
            return str(w)[:40]
    return None


def kennzahl_methode(zeilen):
    """Kennzeichen der Kennzahl-Methode eines Stands: die genannte Fassung oder, ohne Fassung, der Feldsatz der Kennzahlen.
    Aendert der Anbieter seine Schaetzung und dabei seine Felder, wird das so sichtbar."""
    fassungen = sorted({f for f in (methode_anbieter(r.get("stats")) for r in zeilen) if f})
    if fassungen:
        return ("Fassung " + ",".join(fassungen))[:200]
    felder = sorted({k for r in zeilen for k in (r.get("stats") or {})})
    return ("ohne Fassung; Felder " + ",".join(felder))[:200] if felder else None


# ---------------------------------------------------------------------------
# Markt feststellen und pruefen
# ---------------------------------------------------------------------------

def markt_lokal(con, konfig):
    """Der eingetragene Markt aus der Datenbank, ohne Abruf. None, wenn noch keiner bekannt ist."""
    q = konfig["quellen"]
    kennung = "%s-%d-%d" % (q["region"], q["ruleset"], q["haus"])
    try:
        z = con.execute("SELECT * FROM oeff_markt WHERE anbieter=? AND kennung=?", (ANBIETER, kennung)).fetchone()
    except Exception:
        return None
    return dict(id=z["id"], schluessel=z["schluessel"], kennung=z["kennung"], name=z["name"], geprueft=z["geprueft"],
                pruefung=json.loads(z["pruefung"]) if z["pruefung"] else None, snapshot=None) if z else None


def markt(con, konfig, jetzt):
    """Stellt den Markt ueber die Haeuserliste des Anbieters fest: Region, Ruleset und Hausnummer muessen genau einmal passen,
    und der Name des Hauses muss die Fraktion aus [markt] realm tragen."""
    q = konfig["quellen"]
    haeuser = netz.hole(konfig, con, ANBIETER, "houses")
    treffer = [h for h in haeuser if h.get("region") == q["region"] and h.get("ruleset_id") == q["ruleset"]
               and h.get("house_id") == q["haus"] and h.get("house_type") == "real"]
    kennung = "%s-%d-%d" % (q["region"], q["ruleset"], q["haus"])
    if len(treffer) != 1:
        raise QuellFehler("Markt %s steht %d-mal in der Haeuserliste (%d Haeuser)" % (kennung, len(treffer), len(haeuser)))
    h = treffer[0]
    fraktion = konfig["markt"]["realm"].split("-")[-1]
    if fraktion.lower() not in str(h.get("name", "")).lower():
        raise QuellFehler("Haus %s heisst '%s', erwartet war die Fraktion %s" % (kennung, h.get("name"), fraktion))
    with con:
        con.execute("INSERT OR IGNORE INTO oeff_markt (anbieter, schluessel, kennung, name, bekannt_seit) VALUES (?,?,?,?,?)",
                    (ANBIETER, str(h["house_key"]), kennung, h.get("name"), jetzt))
    m = markt_lokal(con, konfig)
    if m is None or m["schluessel"] != str(h["house_key"]):
        raise QuellFehler("Der Anbieter fuehrt %s jetzt unter einem anderen Schluessel (%s)" % (kennung, h["house_key"]))
    m["snapshot"] = zeit(h.get("last_snapshot"))
    m["haeuser"] = len(haeuser)
    return m


def anker_items(konfig):
    """Die Ankeritems der Pruefung: [sammler] anker_items, dazu [quellen] anker_items (ist die Liste leer, bleibt es bei denen aus
    [sammler]). Doppelte zaehlen einmal; die Reihenfolge bleibt."""
    aus = []
    for s in list(konfig["sammler"]["anker_items"]) + list(konfig["quellen"].get("anker_items") or []):
        if s not in aus:
            aus.append(s)
    return aus


def pruefe_anker(con, konfig, m, quellzeit, jetzt):
    """Vergleicht den Marktstand mit dem zeitgleichen TSM-Stundenstand: Ankeritems einzeln, dazu alle gemeinsamen Items.

    Preisdefinition beider Seiten: billigster Sofortkauf je Stueck in Kupfer und Zahl der Auktionen. Bestanden ist die
    Pruefung, wenn ein TSM-Stand hoechstens zehn Minuten neben der Quellzeit liegt und mindestens 90 % der gemeinsamen Items
    denselben Mindestpreis tragen. Ohne zeitgleichen TSM-Stand bleibt das Ergebnis 'nicht pruefbar'.
    """
    realm = konfig["markt"]["realm"]
    s = con.execute("SELECT id, download_time FROM stand WHERE tag='AUCTIONDB_NON_COMMODITY_DATA' AND markt=? AND ausgewertet>0 "
                    "ORDER BY ABS(download_time-?) LIMIT 1", (realm, quellzeit)).fetchone()
    aus = dict(quellzeit=quellzeit, tsm_zeit=s["download_time"] if s else None, abstand_s=abs(s["download_time"] - quellzeit) if s else None,
               einheit="Kupfer je Stueck, billigster Sofortkauf; Menge als Zahl der Auktionen", anker=[], gemeinsam=0, gleich=0, bestanden=None)
    if s is None or aus["abstand_s"] > GLEICHER_STAND:
        aus["text"] = "nicht pruefbar: kein TSM-Stundenstand innerhalb von zehn Minuten um die Quellzeit"
    else:
        tsm = {}
        for z in con.execute("SELECT k.schluessel, p.min_buyout, p.num_auctions FROM preis_stunde p JOIN item_schluessel k ON k.nr=p.item_nr WHERE p.stand_id=?", (s["id"],)):
            g = re.fullmatch(r"i:(\d+)", z[0])
            if g:
                tsm[int(g.group(1))] = (z[1], z[2])
        # Die Punkte eines Marktstands tragen nicht alle die Quellzeit (1.12.2026: nur rund ein Fuenftel; der Rest liegt Sekunden bis
        # gut eine Stunde davor). Darum je Item der juengste Punkt nach dem vorigen Stand, wie marktdaten.stand_fenster.
        vor = con.execute("SELECT MAX(quellzeit) FROM oeff_stand WHERE markt_id=? AND quellzeit<?", (m["id"], quellzeit - 5)).fetchone()[0]
        von = vor + 5 if vor is not None else quellzeit - 3600
        oeff = {z[0]: (z[1], z[2], z[3]) for z in con.execute(
            "SELECT item_id, min_unit, auktionen, menge FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND zeit>? AND zeit<=? "
            "AND (herkunft='uebersicht' OR zeit>=?) ORDER BY zeit", (m["id"], von, quellzeit + 5, quellzeit - 5))}
        gemeinsam = [i for i in oeff if i in tsm and tsm[i][0]]
        aus["gemeinsam"] = len(gemeinsam)
        aus["gleich"] = sum(1 for i in gemeinsam if oeff[i][0] == tsm[i][0])
        aus["gleich_auktionen"] = sum(1 for i in gemeinsam if oeff[i][1] == tsm[i][1])
        aus["nur_oeffentlich"] = sum(1 for i in oeff if i not in tsm)
        aus["nur_tsm"] = sum(1 for i in tsm if i not in oeff)
        for schluessel in anker_items(konfig):
            g = re.fullmatch(r"i:(\d+)", schluessel)
            i = int(g.group(1)) if g else None
            if i is None or any(a["item"] == i for a in aus["anker"]):
                continue
            o, t = oeff.get(i), tsm.get(i)
            name = con.execute("SELECT name FROM oeff_item WHERE item_id=?", (i,)).fetchone()
            aus["anker"].append(dict(item=i, name=name[0] if name else schluessel, oeff_min=o[0] if o else None, tsm_min=t[0] if t else None,
                                     oeff_auktionen=o[1] if o else None, tsm_auktionen=t[1] if t else None, oeff_menge=o[2] if o else None,
                                     abweichung=(o[0] - t[0]) if o and t and o[0] is not None and t[0] is not None else None))
        aus["bestanden"] = bool(gemeinsam) and aus["gleich"] >= 0.9 * len(gemeinsam)
        aus["text"] = "%d von %d gemeinsamen Items mit gleichem Mindestpreis, %d mit gleicher Auktionszahl; TSM-Stand %d s neben der Quellzeit" % (
            aus["gleich"], len(gemeinsam), aus["gleich_auktionen"], aus["abstand_s"])
    with con:
        if aus["bestanden"]:
            con.execute("UPDATE oeff_markt SET geprueft=?, pruefung=? WHERE id=?", (jetzt, json.dumps(aus), m["id"]))
        elif aus["bestanden"] is False:
            con.execute("UPDATE oeff_markt SET geprueft=NULL, pruefung=? WHERE id=?", (json.dumps(aus), m["id"]))
            dbm.melde(con, "oeffentlich", "warnung", "Ankerpruefung nicht bestanden: %s. Die Daten gehen nicht in Hinweise ein." % aus["text"], jetzt)
        elif m.get("pruefung") is None:
            con.execute("UPDATE oeff_markt SET pruefung=? WHERE id=?", (json.dumps(aus), m["id"]))
    return aus


# ---------------------------------------------------------------------------
# Marktuebersicht
# ---------------------------------------------------------------------------

def hole_uebersicht(con, konfig, m):
    """Holt alle Seiten der Uebersicht. Wechselt der Stand waehrend des Blaetterns, beginnt der Abruf einmal von vorn.
    Gibt (quellzeit, angekuendigt, zeilen) zurueck."""
    for runde in range(2):
        zeilen, quellzeit, gesamt, einheitlich, offset = {}, None, None, True, 0
        while True:
            d = netz.hole(konfig, con, ANBIETER, "houses/%s/market" % m["schluessel"], {"limit": SEITE, "offset": offset})
            z = zeit(d.get("as_of"))
            if z is None or not isinstance(d.get("rows"), list) or _ganz(d.get("total")) is None:
                raise QuellFehler("Die Marktuebersicht hat nicht den erwarteten Aufbau (as_of, total, rows)")
            if quellzeit is None:
                quellzeit = z
            elif z != quellzeit:
                einheitlich = False
                break
            gesamt = d["total"]
            for r in d["rows"]:
                zeilen[r["item"]["item_id"]] = r
            offset += SEITE
            if not d["rows"] or offset >= gesamt:
                break
        if einheitlich:
            return quellzeit, gesamt, list(zeilen.values())
    raise QuellFehler("Der Marktstand wechselte zweimal waehrend des Abrufs; naechster Versuch beim naechsten Lauf")


def speichere_uebersicht(con, konfig, m, quellzeit, gesamt, zeilen, jetzt):
    """Schreibt einen Marktstand in einer Transaktion. Gibt dict(neu, items, vollstaendig) zurueck; neu=False, wenn er schon da war."""
    vorhanden = con.execute("SELECT id, vollstaendig, items FROM oeff_stand WHERE markt_id=? AND quellzeit=?", (m["id"], quellzeit)).fetchone()
    if vorhanden and vorhanden["vollstaendig"]:
        return dict(neu=False, items=vorhanden["items"], vollstaendig=True, punkte=0)
    vollstaendig = 1 if len(zeilen) == gesamt else 0
    tsm = con.execute("SELECT MIN(ABS(download_time-?)) FROM stand WHERE tag='AUCTIONDB_NON_COMMODITY_DATA' AND markt=?",
                      (quellzeit, konfig["markt"]["realm"])).fetchone()[0]
    kennzahl = {z[0]: z[1:] for z in con.execute(
        "SELECT k.item_id, k.market_value, k.historical_value, k.sold_per_day FROM oeff_kennzahl k JOIN "
        "(SELECT item_id, MAX(zeit) z FROM oeff_kennzahl WHERE markt_id=? GROUP BY item_id) l ON l.item_id=k.item_id AND l.z=k.zeit WHERE k.markt_id=?",
        (m["id"], m["id"]))}
    stamm = {z[0]: tuple(z[1:]) for z in con.execute(
        "SELECT item_id, name, quality, klasse, unterklasse, class_id, subclass_id, item_level, sell_price, purchase_price FROM oeff_item")}
    am = kennzahl_methode(zeilen)
    am_vorher = con.execute("SELECT anbieter_methode FROM oeff_stand WHERE markt_id=? AND quellzeit<? AND anbieter_methode IS NOT NULL ORDER BY quellzeit DESC LIMIT 1",
                            (m["id"], quellzeit)).fetchone()
    vorher = con.total_changes
    with con:
        if vorhanden:
            con.execute("UPDATE oeff_stand SET items=?, erwartet=?, vollstaendig=?, methode=?, anbieter_methode=? WHERE id=?",
                        (len(zeilen), gesamt, vollstaendig, METHODE, am, vorhanden["id"]))
        else:
            con.execute("INSERT INTO oeff_stand (markt_id, quellzeit, bekannt_seit, items, erwartet, vollstaendig, methode, gleich_tsm, anbieter_methode) VALUES (?,?,?,?,?,?,?,?,?)",
                        (m["id"], quellzeit, jetzt, len(zeilen), gesamt, vollstaendig, METHODE, tsm, am))
        if am and am_vorher and am_vorher[0] != am:
            dbm.melde(con, "oeffentlich", "warnung", "Kennzahlen des Anbieters: Methode geaendert (%s, vorher %s). Aeltere Verkaufszahlen sind nicht mehr vergleichbar." % (am, am_vorher[0]), jetzt)
        punkte = con.total_changes
        for r in zeilen:
            it, c, s = r["item"], r.get("current") or {}, r.get("stats") or {}
            i = it["item_id"]
            con.execute("INSERT OR IGNORE INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, median_unit, mean_unit, menge, auktionen, herkunft, bekannt_seit) "
                        "VALUES (?,?,'h',?,?,?,?,?,?,?,'uebersicht',?)",
                        (m["id"], i, zeit(c.get("ts")) or quellzeit, _ganz(c.get("min_unit")), _ganz(c.get("p10_unit")), _ganz(c.get("median_unit")),
                         _ganz(c.get("mean_unit")), _ganz(c.get("quantity")), _ganz(c.get("listings")), jetzt))
        punkte = con.total_changes - punkte
        for r in zeilen:
            it, s = r["item"], r.get("stats") or {}
            i = it["item_id"]
            neu = (_ganz(s.get("market_value")), _ganz(s.get("historical_value")), s.get("sold_per_day"))
            alt = kennzahl.get(i)
            geaendert = alt is None or alt[0] != neu[0] or alt[1] != neu[1] or (
                (alt[2] or 0) != (neu[2] or 0) and abs((neu[2] or 0) - (alt[2] or 0)) > 0.05 * max(abs(alt[2] or 0), 1.0))
            if s and geaendert:
                con.execute("INSERT OR IGNORE INTO oeff_kennzahl (markt_id, item_id, zeit, market_value, historical_value, trend_pct, days_seen, sold_per_day, bekannt_seit, "
                            "methode_anbieter) VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (m["id"], i, quellzeit, neu[0], neu[1], s.get("trend_pct"), _ganz(s.get("days_seen")), neu[2], jetzt, methode_anbieter(s)))
            st = (it.get("name"), it.get("quality"), it.get("item_class"), it.get("item_subclass"), _ganz(it.get("item_class_id")), _ganz(it.get("item_subclass_id")),
                  _ganz(it.get("item_level")), _ganz(it.get("sell_price")), _ganz(it.get("purchase_price")))
            if i not in stamm:
                con.execute("INSERT INTO oeff_item (item_id, name, quality, klasse, unterklasse, class_id, subclass_id, item_level, sell_price, purchase_price, bekannt_seit) "
                            "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (i,) + st + (jetzt,))
            elif stamm[i] != st:
                con.execute("UPDATE oeff_item SET name=?, quality=?, klasse=?, unterklasse=?, class_id=?, subclass_id=?, item_level=?, sell_price=?, purchase_price=?, geaendert=? "
                            "WHERE item_id=?", st + (jetzt, i))
        if not vollstaendig:
            dbm.melde(con, "oeffentlich", "warnung", "Marktstand %s unvollstaendig: %d von %d Items" % (iso(quellzeit), len(zeilen), gesamt), jetzt)
    return dict(neu=True, items=len(zeilen), vollstaendig=bool(vollstaendig), punkte=punkte, zeilen_geschrieben=con.total_changes - vorher)


# ---------------------------------------------------------------------------
# Warteschlange
# ---------------------------------------------------------------------------

def _id(schluessel):
    g = re.match(r"i:(\d+)", schluessel or "")
    return int(g.group(1)) if g else None


def finde(con, name):
    """Item-Nummer zu einem englischen Itemnamen: erst die lokale Itemtabelle, dann die Stammdaten des Anbieters."""
    for z in con.execute("SELECT s.schluessel FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.name=? COLLATE NOCASE ORDER BY LENGTH(s.schluessel)", (name,)):
        if re.fullmatch(r"i:\d+", z[0]):
            return _id(z[0])
    z = con.execute("SELECT item_id FROM oeff_item WHERE name=? COLLATE NOCASE", (name,)).fetchone()
    return z[0] if z else None


def kandidaten(con, konfig, signale=()):
    """Welche Items einzeln geholt werden, mit Rang und Grund. Gibt (dict item_id -> (prio, grund), [nicht gefundene Namen]) zurueck."""
    q = konfig["quellen"]
    aus, fehlt = {}, []

    def nimm(item_id, prio, grund):
        if item_id is None:
            return
        alt = aus.get(item_id)
        if alt is None:
            aus[item_id] = (prio, grund)
        else:
            gruende = alt[1] if grund in alt[1] or alt[1].count(";") >= 2 else alt[1] + "; " + grund
            aus[item_id] = (min(alt[0], prio), gruende)

    for name in q["start_items"]:
        i = finde(con, name)
        nimm(i, 1, "Startliste") if i else fehlt.append(name)
    # Rezepte des Investitionsdurchlaufs zaehlen wie Startrezepte: Ihre Zutaten brauchen Preisstufen zu jedem Marktstand.
    for name in list(q["start_rezepte"]) + [n for n in konfig["investition"]["rezepte"] if n not in q["start_rezepte"]]:
        rezepte = con.execute("SELECT zauber, produkt FROM rezept_alle WHERE name=? COLLATE NOCASE", (name,)).fetchall()
        if not rezepte:
            fehlt.append("Rezept " + name)
        for r in rezepte:
            nimm(_id(r["produkt"]), 1, "Produkt: " + name)
            for z in con.execute("SELECT item FROM rezept_alle_zutat WHERE zauber=?", (r["zauber"],)).fetchall():
                nimm(_id(z[0]), 1, "Zutat von " + name)
                # eine Stufe tiefer: Zutaten, die Rob selbst herstellen kann
                for v in con.execute("SELECT z2.item FROM rezept r2 JOIN rezept_zutat z2 ON z2.zauber=r2.zauber WHERE r2.produkt=?", (z[0],)).fetchall():
                    nimm(_id(v[0]), 1, "Vorstufe fuer " + name)
    for name, _ in q["raidkorb_vorschlag"]:
        i = finde(con, name)
        nimm(i, 2, "Raidkorb (Vorschlag)") if i else fehlt.append(name)
    # Versorgung (Stufe V1): Verbrauchsgueter mit Orderbuch zu jedem Marktstand, ihre Zutaten mit Verlauf und Orderbuch einmal am Tag.
    for name in q.get("vorrat_items", ()):
        i = finde(con, name)
        if i is None:
            fehlt.append(name)
            continue
        nimm(i, 2, "Versorgung")
        for r in con.execute("SELECT zauber FROM rezept_alle WHERE produkt=?", ("i:%d" % i,)).fetchall():
            for z in con.execute("SELECT item FROM rezept_alle_zutat WHERE zauber=?", (r["zauber"],)).fetchall():
                nimm(_id(z[0]), 3, "Zutat (Versorgung): " + name)
    try:
        from ..auswertung import listen
        for item in listen.wagen_summe(con):
            nimm(_id(item), 2, "Raidkorb")
    except Exception:
        pass
    try:                                     # Wirtschaftsengine: Produkt und Zutaten jeder Einheit, eigener Bestand mit duennen Daten
        from ..auswertung import engine
        for i, grund in engine.warteschlange(con, konfig):
            nimm(i, 2, grund)
    except Exception:
        pass
    umsatz = {}
    for z in con.execute("SELECT item, SUM(price*quantity) FROM buchung WHERE art='verkauf' AND source='Auction' AND fehlt_seit IS NULL GROUP BY item"):
        i = _id(z[0])
        if i:
            umsatz[i] = umsatz.get(i, 0) + z[1]
    for i, kupfer in sorted(umsatz.items(), key=lambda x: -x[1])[:20]:
        nimm(i, 2, "eigener Umsatz %d g" % (kupfer // 10000))
    for z in con.execute("SELECT item, gruppe FROM beobachtung WHERE entfernt_seit IS NULL"):
        nimm(_id(z[0]), 3, "Beobachtungsliste " + z[1])
    for i, grund in signale:
        nimm(i, 4, grund)
    return aus, fehlt


def plane(con, konfig, m, jetzt, signale=()):
    """Traegt neue Kandidaten in die Warteschlange ein und hebt den Rang vorhandener. Bestehende Fortschritte bleiben."""
    liste, fehlt = kandidaten(con, konfig, signale)
    with con:
        for i, (prio, grund) in liste.items():
            con.execute("INSERT INTO oeff_warteschlange (markt_id, item_id, prio, grund, aufgenommen) VALUES (?,?,?,?,?) "
                        "ON CONFLICT(markt_id, item_id) DO UPDATE SET prio=MIN(prio, excluded.prio), grund=excluded.grund",
                        (m["id"], i, prio, grund[:200], jetzt))
    return dict(kandidaten=len(liste), nicht_gefunden=fehlt)


def marktzeiten(con, m, seit=0):
    """Quellzeiten aller vollstaendigen Marktstaende der Uebersicht, aufsteigend."""
    return [z[0] for z in con.execute("SELECT quellzeit FROM oeff_stand WHERE markt_id=? AND vollstaendig=1 AND quellzeit>? ORDER BY quellzeit", (m["id"], seit))]


def hat_luecke(stunden_bis, zeiten, snapshot):
    """Fehlt nach dem letzten geladenen Stundenpunkt eines Items mindestens ein Marktstand?"""
    kette = [stunden_bis] + [z for z in zeiten if z > stunden_bis]
    if snapshot and snapshot > kette[-1]:
        kette.append(snapshot)
    return any(b - a > LUECKE for a, b in zip(kette, kette[1:]))


def faellige(con, m, snapshot, jetzt, eilig=()):
    """Die Eintraege der Warteschlange, fuer die etwas zu holen ist, in Arbeitsreihenfolge. Je Eintrag (zeile, historie?, tage?, buch?).

    eilig: Item-Nummern, deren Orderbuch zu jedem neuen Marktstand geholt wird, gleich welchen Rang sie haben (die Chancen
    des juengsten Stands: Ihre Menge kommt aus dem Orderbuch, und ein aelteres gilt nur als Schaetzung). Sie stehen vorn.
    """
    zeiten = marktzeiten(con, m)
    eilig = set(eilig)
    aus, vorn = [], []
    for z in con.execute("SELECT * FROM oeff_warteschlange WHERE markt_id=? ORDER BY prio, versuche, item_id", (m["id"],)).fetchall():
        if z["versuche"] >= 5 and z["fehler"]:
            continue                # fuenfmal gescheitert: erst wieder, wenn jemand den Eintrag zuruecksetzt (import --neu)
        historie = z["hist_geladen"] is None or z["stunden_bis"] is None or hat_luecke(z["stunden_bis"], zeiten, snapshot)
        tage = z["tage_geladen"] is None or jetzt - z["tage_geladen"] > 20 * 3600
        # Orderbuch: Rang 1 und 2 zu jedem neuen Marktstand, die uebrigen einmal am Tag
        dringend = z["item_id"] in eilig and bool(snapshot) and z["buch_zeit"] is not None and z["buch_zeit"] < snapshot
        buch = z["buch_zeit"] is None or dringend or (snapshot and z["buch_zeit"] < snapshot and (z["prio"] <= 2 or snapshot - z["buch_zeit"] > 20 * 3600))
        if historie or tage or buch:
            (vorn if dringend else aus).append((z, historie, tage, buch))
    return vorn + aus


def _punkte(con, m, item_id, aufloesung, punkte, jetzt):
    vorher = con.total_changes
    sql = ("INSERT OR IGNORE INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, median_unit, mean_unit, menge, auktionen, herkunft, bekannt_seit) "
           "VALUES (?,?,?,?,?,?,?,?,?,?,'historie',?)")
    if aufloesung == "d":           # der Wert des laufenden Tages aendert sich noch: spaeter geladene Tageswerte ersetzen fruehere
        sql = sql.replace("INSERT OR IGNORE", "INSERT OR REPLACE")
    zeiten = []
    for p in punkte:
        t = zeit(p.get("ts"))
        if t is None:
            continue
        zeiten.append(t)
        con.execute(sql, (m["id"], item_id, aufloesung, t, _ganz(p.get("min_unit")), _ganz(p.get("p10_unit")), _ganz(p.get("median_unit")),
                          _ganz(p.get("mean_unit")), _ganz(p.get("quantity")), _ganz(p.get("listings")), jetzt))
    return con.total_changes - vorher, zeiten


def stufen(zeilen):
    """Fasst die Auktionen eines Items zu Preisstufen zusammen. Gibt ([(preis, menge, auktionen, kurz)], menge_gesamt, ohne_sofortkauf) zurueck."""
    je, ohne = {}, 0
    for r in zeilen:
        n = _ganz(r.get("count")) or 1
        menge = (_ganz(r.get("quantity")) or 0) * n
        preis = _ganz(r.get("unit_buyout"))
        if not preis:
            ohne += menge             # nur Gebot, kein Sofortkauf: nicht sofort kaufbar
            continue
        s = je.setdefault(preis, [0, 0, 0])
        s[0] += menge
        s[1] += n
        if r.get("time_left") == "SHORT":
            s[2] += menge
    return [(p, s[0], s[1], s[2]) for p, s in sorted(je.items())], sum(s[0] for s in je.values()), ohne


def hole_item(con, konfig, m, z, historie, tage, buch, jetzt):
    """Holt fuer einen Eintrag der Warteschlange, was faellig ist, und schreibt alles in einer Transaktion. Gibt Zaehler zurueck."""
    i = z["item_id"]
    pfad = "houses/%s/items/%d/" % (m["schluessel"], i)
    stunden = tagesw = orderbuch = None
    if historie:
        ab = max(jetzt - STUNDEN_TAGE * 86400, (z["stunden_bis"] or 0) - 3600)
        stunden = netz.hole(konfig, con, ANBIETER, pfad + "history", {"from": iso(ab), "resolution": "hour"})
        if stunden.get("resolution") != "hour":
            raise QuellFehler("Stundenhistorie angefordert, geliefert wurde '%s'" % stunden.get("resolution"))
    if tage:
        tagesw = netz.hole(konfig, con, ANBIETER, pfad + "history", {"from": TAGE_AB, "resolution": "day"})
    if buch:
        orderbuch = netz.hole(konfig, con, ANBIETER, pfad + "auctions", {"limit": 1000})
    aus = dict(stunden=0, tage=0, buch=0)
    with con:
        felder, werte = ["versuche=0", "fehler=NULL"], []
        if stunden is not None:
            aus["stunden"], zeiten = _punkte(con, m, i, "h", stunden.get("points") or [], jetzt)
            felder += ["hist_geladen=?", "stunden_von=COALESCE(MIN(stunden_von, ?), stunden_von, ?)", "stunden_bis=COALESCE(MAX(stunden_bis, ?), stunden_bis, ?)"]
            von, bis = (min(zeiten), max(zeiten)) if zeiten else (None, None)
            werte += [jetzt, von, von, bis, bis]
            aus["geliefert"] = len(zeiten)
        if tagesw is not None:
            aus["tage"], _ = _punkte(con, m, i, "d", tagesw.get("points") or [], jetzt)
            felder.append("tage_geladen=?")
            werte.append(jetzt)
        if orderbuch is not None:
            quellzeit = zeit(orderbuch.get("as_of"))
            if quellzeit:
                zeilen, menge, _ = stufen(orderbuch.get("rows") or [])
                gesamt = _ganz(orderbuch.get("total_quantity"))
                geliefert = sum((_ganz(r.get("count")) or 1) for r in orderbuch.get("rows") or [])
                cur = con.execute("INSERT OR IGNORE INTO oeff_buch (markt_id, item_id, quellzeit, bekannt_seit, auktionen, menge, menge_gespeichert, abgeschnitten) VALUES (?,?,?,?,?,?,?,?)",
                                  (m["id"], i, quellzeit, jetzt, _ganz(orderbuch.get("total_auctions")), gesamt, menge,
                                   1 if geliefert < (_ganz(orderbuch.get("total_auctions")) or 0) else 0))
                if cur.rowcount:
                    con.executemany("INSERT INTO oeff_buch_zeile (buch_id, preis, menge, auktionen, kurz) VALUES (?,?,?,?,?)", [(cur.lastrowid,) + s for s in zeilen])
                    aus["buch"] = 1
                felder.append("buch_zeit=?")
                werte.append(quellzeit)
        con.execute("UPDATE oeff_warteschlange SET %s WHERE markt_id=? AND item_id=?" % ", ".join(felder), werte + [m["id"], i])
    return aus


def arbeite(con, konfig, m, snapshot, hoechstens=None, stopp=None, eilig=()):
    """Arbeitet die Warteschlange ab, ein Item nach dem anderen. Bricht ab, wenn die Quelle mehrmals in Folge nicht antwortet."""
    aus = dict(bearbeitet=0, stunden=0, tage=0, buecher=0, fehler=[], ausfall=None)
    in_folge = 0
    for z, historie, tage, buch in faellige(con, m, snapshot, dbm.jetzt(), eilig):
        if hoechstens is not None and aus["bearbeitet"] >= hoechstens:
            break
        if stopp is not None and stopp():
            break
        if not netz.an(konfig):
            break
        try:
            e = hole_item(con, konfig, m, z, historie, tage, buch, dbm.jetzt())
            aus["bearbeitet"] += 1
            aus["stunden"] += e["stunden"]
            aus["tage"] += e["tage"]
            aus["buecher"] += e["buch"]
            in_folge = 0
        except (netz.NetzFehler, QuellFehler, KeyError, TypeError, ValueError) as ex:
            text = "%s: %s" % (type(ex).__name__, ex)
            with con:
                con.execute("UPDATE oeff_warteschlange SET versuche=versuche+1, fehler=? WHERE markt_id=? AND item_id=?", (text[:300], m["id"], z["item_id"]))
            aus["fehler"].append(dict(item=z["item_id"], status=getattr(ex, "status", None), text=text[:200]))
            status = getattr(ex, "status", "x")
            in_folge = in_folge + 1 if status is None or status == 429 or (isinstance(status, int) and status >= 500) else 0
            if in_folge >= AUSFALL_NACH:
                aus["ausfall"] = "Quelle %s antwortet nicht (%s); Rest bleibt in der Warteschlange" % (ANBIETER, text[:120])
                break
    return aus


def raeume_auf(con, konfig, jetzt):
    """Begrenzt die Rohdaten: Orderbuecher und das Abrufprotokoll nach der eingestellten Zahl von Tagen."""
    grenze = jetzt - int(konfig["quellen"]["orderbuch_tage"]) * 86400
    with con:
        con.execute("DELETE FROM oeff_buch_zeile WHERE buch_id IN (SELECT id FROM oeff_buch WHERE quellzeit<?)", (grenze,))
        con.execute("DELETE FROM oeff_buch WHERE quellzeit<?", (grenze,))
        con.execute("DELETE FROM netz_abruf WHERE zeit<?", (grenze,))


# ---------------------------------------------------------------------------
# Ein Lauf
# ---------------------------------------------------------------------------

def lauf(con, konfig, jetzt=None, hoechstens=None, stopp=None, ausloeser="hand", signale=None):
    """Ein Importlauf: Markt feststellen, neuen Marktstand holen, Anker pruefen, Warteschlange abarbeiten.

    Faellt die Quelle aus, endet der Lauf mit dem, was schon gespeichert ist; die Warteschlange setzt beim naechsten Lauf fort.
    Gibt die Zahlen des Laufs zurueck (auch in oeff_lauf gespeichert).
    """
    beginn = time.time()
    jetzt = jetzt or dbm.jetzt()
    aus = dict(anbieter=ANBIETER, quelle=netz.QUELLENANGABE[ANBIETER], methode=METHODE, beginn=jetzt, ausfall=None, uebersicht=None, anker=None,
               warteschlange=None, kennung=None)
    if not netz.an(konfig):
        aus["ausfall"] = "Schalter 2 (oeffentliche_quellen) ist aus"
        return aus
    erster = con.execute("SELECT COALESCE(MAX(id),0) FROM netz_abruf").fetchone()[0]
    with con:
        lauf_id = con.execute("INSERT INTO oeff_lauf (beginn, ausloeser) VALUES (?,?)", (jetzt, ausloeser)).lastrowid
    m = None
    eilig = set()
    try:
        m = markt(con, konfig, jetzt)
        aus["kennung"], aus["haus"], aus["snapshot"] = m["kennung"], m["name"], m["snapshot"]
        letzter = con.execute("SELECT MAX(quellzeit) FROM oeff_stand WHERE markt_id=? AND vollstaendig=1", (m["id"],)).fetchone()[0]
        if m["snapshot"] and letzter and m["snapshot"] <= letzter:
            aus["uebersicht"] = dict(neu=False, grund="Der Anbieter hat keinen neueren Stand als %s" % iso(letzter), quellzeit=letzter)
        else:
            t0 = time.time()
            quellzeit, gesamt, zeilen = hole_uebersicht(con, konfig, m)
            aus["uebersicht"] = speichere_uebersicht(con, konfig, m, quellzeit, gesamt, zeilen, dbm.jetzt())
            aus["uebersicht"].update(quellzeit=quellzeit, erwartet=gesamt, dauer_s=round(time.time() - t0, 1))
            aus["anker"] = pruefe_anker(con, konfig, m, quellzeit, dbm.jetzt())
            m["snapshot"] = max(m["snapshot"] or 0, quellzeit)
        hinweise = list(signale(con, konfig, m)) if callable(signale) else []
        eilig = {i for i, _ in hinweise}
        aus["plan"] = plane(con, konfig, m, jetzt, hinweise)
        aus["warteschlange"] = arbeite(con, konfig, m, m["snapshot"], hoechstens, stopp, eilig)
        aus["ausfall"] = aus["warteschlange"]["ausfall"]
        raeume_auf(con, konfig, jetzt)
    except netz.NetzSperre as ex:
        aus["ausfall"] = "gesperrt: %s" % ex
    except netz.NetzFehler as ex:
        aus["ausfall"] = "Quelle %s: HTTP %s, %s" % (ANBIETER, ex.status if ex.status is not None else "keine Antwort", ex.text)
    except QuellFehler as ex:
        aus["ausfall"] = "Quelle %s: %s" % (ANBIETER, ex)
    if m is not None:
        w = con.execute("SELECT COUNT(*), SUM(hist_geladen IS NULL), SUM(fehler IS NOT NULL) FROM oeff_warteschlange WHERE markt_id=?", (m["id"],)).fetchone()
        aus["schlange"] = dict(gesamt=w[0], ohne_historie=w[1] or 0, mit_fehler=w[2] or 0, noch_faellig=len(faellige(con, m, m["snapshot"], dbm.jetzt(), eilig)))
    n = con.execute("SELECT COUNT(*), COALESCE(SUM(bytes),0), SUM(status IS NULL OR status<>200) FROM netz_abruf WHERE id>?", (erster,)).fetchone()
    aus.update(abrufe=n[0], bytes=n[1], abrufe_fehler=n[2] or 0, dauer_s=round(time.time() - beginn, 1))
    with con:
        con.execute("UPDATE oeff_lauf SET ende=?, ergebnis=? WHERE id=?", (dbm.jetzt(), json.dumps(aus), lauf_id))
        if aus["ausfall"]:
            dbm.melde(con, "oeffentlich", "warnung", "Import unvollstaendig: %s" % aus["ausfall"])
        else:
            dbm.melde(con, "oeffentlich", "ok", "Import: %d Abrufe, %s" % (n[0], "neuer Marktstand" if (aus["uebersicht"] or {}).get("neu") else "kein neuer Marktstand"))
    if aus["ausfall"]:
        protokoll.log("Oeffentliche Quelle: %s" % aus["ausfall"], "warnung")
    return aus


def schleife(konfig, stopp, pause=time.sleep, danach=None):
    """Laeuft im Sammler in einem eigenen Faden mit eigener Datenbankverbindung: zuerst Luecken schliessen, dann stuendlich den
    neuen Marktstand holen. Ist Schalter 2 aus, geschieht nichts; er wird in jeder Runde neu gelesen.

    danach(con, konfig, stopp): weitere Arbeit nach dem eigenen Markt (die Vergleichsmaerkte), nur wenn dessen Lauf ohne Ausfall
    endete. Ihre Dauer geht von der Wartezeit ab, nicht obendrauf; ein Fehler darin steht im Protokoll und aendert sonst nichts."""
    con = dbm.verbinde(konfig.db_pfad)
    try:
        while not stopp():
            warte = 300
            weiter = False
            if netz.an(konfig):
                try:
                    from ..auswertung import marktdaten
                    e = lauf(con, konfig, stopp=stopp, ausloeser="sammler", signale=marktdaten.signale)
                    marktdaten.halte_chancen(con, konfig, dbm.jetzt())
                    from ..auswertung import invest_historie
                    invest_historie.halte(con, konfig, dbm.jetzt())
                    if e.get("ausfall"):
                        warte = 900              # Quelle faellt aus: in einer Viertelstunde wieder versuchen, mit den vorhandenen Daten weiterarbeiten
                    elif e.get("snapshot"):
                        # der naechste Stand kommt etwa eine Stunde nach dem letzten; etwas spaeter nachsehen, hoechstens stuendlich
                        warte = min(3600, max(300, e["snapshot"] + int(konfig["quellen"]["uebersicht_minuten"]) * 60 + 420 - dbm.jetzt()))
                    weiter = not e.get("ausfall")
                except Exception:
                    protokoll.fehler("Oeffentliche Quelle: unerwarteter Fehler im Importlauf")
                    warte = 900
            ende = time.monotonic() + warte
            if danach is not None and weiter and not stopp():
                try:
                    danach(con, konfig, stopp)
                except Exception:
                    protokoll.fehler("Vergleichsmaerkte: unerwarteter Fehler; der eigene Markt laeuft unveraendert weiter")
            while time.monotonic() < ende and not stopp():
                pause(1.0)
    finally:
        con.close()
