"""Vergleichsmaerkte (doku\\Marktdaten-H1-H9-2026-11-30.md, Weg B): dieselben Items in anderen Auktionshaeusern beim selben Anbieter.

Nur zum Vergleich auf der Seite Analysen › Marktvergleich. Alles steht in eigenen Tabellen vgl_* und nie in oeff_*: Keine
Abfrage des eigenen Markts kennt diese Tabellen, ein fremder Preis kann dort also schon vom Aufbau her nicht ankommen.

Je Runde des Sammlers (nach dem eigenen Markt, oeffentlich.schleife(danach=runde)), alles ueber die Netzschranke und mit
derselben Abrufregel wie der eigene Import (netz.hole: eine Anfrage je 1,1 s, nur forever-ah.com/v1/, nur mit Schalter 2):
  1. Haeuserliste (eine Anfrage): Jeder eingetragene Markt muss dort als echtes Haus ('real') mit derselben Kennung stehen.
     Das Sammelhaus "All Auction Houses" ('unified') und das eigene Haus werden abgewiesen.
  2. Korb je Markt: eine Anfrage houses/{key}/market?ids=... mit allen Items aus [quellen] vorrat_items und [vergleich]
     items_zusatz, nur wenn der Anbieter einen neueren Stand hat und der letzte Korb mindestens 55 Minuten alt ist (hoechstens
     einmal je Stunde und Markt).
  3. Orderbuecher der [vergleich] buch_items zu jedem neuen Stand. Sie lassen sich nicht nachholen und bleiben dauerhaft.
  4. Verlauf je Markt und Item einmal am Tag: Stundenpunkte (der Anbieter haelt 62 Tage; beim ersten Mal also alles ab seinem
     Beginn) und Tageswerte. So schliessen sich Luecken, auch wenn der Rechner aus war.
Jede Runde hat ein eigenes Zeitbudget ([vergleich] sekunden_je_runde). Was nicht fertig wird, folgt in der naechsten Runde.
Nichts wird doppelt gespeichert: Jede Zeile hat einen eindeutigen Schluessel (Markt, Item, Zeit).
"""

import json
import time

from .. import netz, protokoll
from ..daten import db as dbm
from . import oeffentlich as oe

ANBIETER = oe.ANBIETER
METHODE = "vergleich-1"     # Methodenfassung dieses Imports; bei geaenderter Speicherung hochzaehlen
KORB_HOECHSTENS = 60        # Item-Nummern je Korbanfrage (netz.RE_WERT erlaubt 400 Zeichen, also rund 65 Nummern)
ABSTAND_KORB = 55 * 60      # hoechstens ein Korb je Markt in dieser Zeit
NEU_NACH = 20 * 3600        # Verlauf je Item einmal am Tag
VERSUCHE = 2                # je Anfrage; der eigene Markt nimmt 3
AUSFALL_NACH = 3            # so viele Fehlschlaege in Folge ohne Antwort beenden die Runde
FEHLER_HOECHSTENS = 5       # danach ruht ein Item eines Markts, bis WIEDER_NACH seit dem letzten Fehler vergangen ist
WIEDER_NACH = 24 * 3600     # dann ein neuer Versuch; scheitert er, ruht das Item wieder so lange


def an(konfig):
    """Wird etwas geholt? Nur mit Schalter 2, [vergleich] an und mindestens einem Markt."""
    v = konfig["vergleich"]
    return netz.an(konfig) and v.get("an") is True and bool(v.get("maerkte"))


def lage(con, konfig, jetzt):
    """Kurzlage fuer das Symbol im Infobereich, die Startseite und System › Status (nur lesend): laeuft der Vergleich, mit wie
    vielen Maerkten, seit wann (erster Korb), letzter Import, und ist die Erinnerung faellig ([vergleich] erinnern_nach_tagen,
    0 = nie)? Ohne Tabelle (alte Datenbank) gilt: noch keine Daten."""
    try:
        z = con.execute("SELECT MIN(bekannt_seit), MAX(bekannt_seit), COUNT(*) FROM vgl_stand").fetchone()
    except Exception:
        z = (None, None, 0)
    laeuft = an(konfig)
    seit = z[0]
    grenze = konfig["vergleich"].get("erinnern_nach_tagen", 0) or 0
    return dict(an=laeuft, maerkte=len(konfig["vergleich"]["maerkte"]) if laeuft else 0, seit=seit, letzter=z[1], importe=z[2],
                tage=int((jetzt - seit) // 86400) if seit else None, grenze=grenze,
                erinnern=bool(laeuft and seit and grenze > 0 and jetzt - seit >= grenze * 86400))


def erinnerung_text(l):
    """Die eine ruhige Zeile, wenn die Erinnerung faellig ist; sonst None."""
    if not l.get("erinnern"):
        return None
    return "Vergleichsmärkte laufen seit %d Tagen (%d %s). Weiter aufzeichnen?" % (l["tage"], l["maerkte"], "Realm" if l["maerkte"] == 1 else "Realms")


def eigene_kennung(konfig):
    q = konfig["quellen"]
    return "%s-%d-%d" % (q["region"], q["ruleset"], q["haus"])


def korb_abfrage(con):
    """SQL-Teilabfrage (eine Spalte item_id) aller Items des Vergleichskorbs, fuer andere Module, die sie schonen muessen
    (daten/verdichtung.py). Fehlen die Tabellen noch, eine leere Abfrage. So bleiben die Tabellennamen in diesem Modul."""
    da = {z[0] for z in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('vgl_schlange', 'vgl_preis')")}
    if len(da) < 2:
        return "SELECT NULL WHERE 0"
    return "SELECT item_id FROM vgl_schlange UNION SELECT item_id FROM vgl_preis"


def korb(con, konfig):
    """Die Item-Nummern des Korbs: [quellen] vorrat_items (Namen) und [vergleich] items_zusatz. Gibt (nummern, nicht gefunden) zurueck."""
    ids, fehlt = set(konfig["vergleich"]["items_zusatz"]), []
    for name in konfig["quellen"].get("vorrat_items", ()):
        i = oe.finde(con, name)
        if i:
            ids.add(i)
        else:
            fehlt.append(name)
    return sorted(ids), fehlt


def fraktion(name):
    n = str(name or "").lower()
    return "Allianz" if "alliance" in n else ("Horde" if "horde" in n else ("neutral" if n else None))


# ---------------------------------------------------------------------------
# Maerkte pruefen
# ---------------------------------------------------------------------------

def pruefe_maerkte(con, konfig, haeuser, jetzt):
    """Prueft jeden eingetragenen Markt gegen die Haeuserliste und traegt ihn in vgl_markt ein. Gibt (maerkte, abgewiesen) zurueck."""
    je = {}
    for h in haeuser if isinstance(haeuser, list) else []:
        if isinstance(h, dict) and oe._ganz(h.get("house_key")) is not None:
            je[h["house_key"]] = h
    eigen = eigene_kennung(konfig)
    maerkte, abgewiesen = [], []
    for e in konfig["vergleich"]["maerkte"]:
        h = je.get(e["schluessel"])
        kennung = ("%s-%s-%s" % (h.get("region"), h.get("ruleset_id"), h.get("house_id"))) if h else None
        grund = None
        if h is None:
            grund = "steht nicht in der Haeuserliste"
        elif h.get("house_type") != "real":
            grund = "ist kein einzelnes Haus (%s), etwa das Sammelhaus" % h.get("house_type")
        elif kennung != e["kennung"]:
            grund = "heisst beim Anbieter %s, eingetragen ist %s" % (kennung, e["kennung"])
        elif kennung == eigen:
            grund = "ist der eigene Markt"
        if grund:
            abgewiesen.append("%s (Schluessel %s) %s" % (e["name"], e["schluessel"], grund))
            continue
        with con:
            con.execute("INSERT OR IGNORE INTO vgl_markt (anbieter, schluessel, kennung, region, ruleset, haus, name, fraktion, kurz, bekannt_seit) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?)", (ANBIETER, str(e["schluessel"]), kennung, h["region"], h["ruleset_id"], h["house_id"], h.get("name"),
                                                        fraktion(h.get("name")), e["name"], jetzt))
            con.execute("UPDATE vgl_markt SET name=?, fraktion=?, kurz=? WHERE anbieter=? AND schluessel=?",
                        (h.get("name"), fraktion(h.get("name")), e["name"], ANBIETER, str(e["schluessel"])))
        z = con.execute("SELECT id FROM vgl_markt WHERE anbieter=? AND schluessel=?", (ANBIETER, str(e["schluessel"]))).fetchone()
        maerkte.append(dict(id=z[0], schluessel=str(e["schluessel"]), kennung=kennung, name=e["name"], snapshot=oe.zeit(h.get("last_snapshot"))))
    return maerkte, abgewiesen


# ---------------------------------------------------------------------------
# Korb, Orderbuch, Verlauf
# ---------------------------------------------------------------------------

def hole_korb(con, konfig, m, ids):
    """Holt den Korb eines Markts (bei mehr als KORB_HOECHSTENS Items in Teilen). Gibt (quellzeit, zeilen) zurueck."""
    quellzeit, zeilen = None, []
    for i in range(0, len(ids), KORB_HOECHSTENS):
        teil = ids[i:i + KORB_HOECHSTENS]
        d = netz.hole(konfig, con, ANBIETER, "houses/%s/market" % m["schluessel"], {"ids": ",".join(str(x) for x in teil), "limit": 200}, versuche=VERSUCHE)
        z = oe.zeit(d.get("as_of")) if isinstance(d, dict) else None
        if z is None or not isinstance(d.get("rows"), list):
            raise oe.QuellFehler("Der Korb hat nicht den erwarteten Aufbau (as_of, rows)")
        h = d.get("house") or {}
        if h and (str(h.get("house_key")) != m["schluessel"] or h.get("house_type") != "real"):
            raise oe.QuellFehler("Der Korb kam fuer Haus %s (%s), erwartet war %s" % (h.get("house_key"), h.get("house_type"), m["schluessel"]))
        if quellzeit is not None and z != quellzeit:
            raise oe.QuellFehler("Der Marktstand wechselte waehrend des Korbs; naechster Versuch in der naechsten Runde")
        quellzeit = z
        zeilen += [r for r in d["rows"] if isinstance(r, dict) and isinstance(r.get("item"), dict) and r["item"].get("item_id") in teil]
    return quellzeit, zeilen


def speichere_korb(con, m, quellzeit, zeilen, angefragt, jetzt):
    """Schreibt einen Korb in einer Transaktion: Stundenpunkte, Kennzahlen (nur bei Aenderung), den Stand. Gibt dict(neu, preise, kennzahlen) zurueck."""
    if con.execute("SELECT 1 FROM vgl_stand WHERE markt_id=? AND quellzeit=?", (m["id"], quellzeit)).fetchone():
        return dict(neu=False, preise=0, kennzahlen=0)
    alt = {z[0]: tuple(z[1:]) for z in con.execute(
        "SELECT k.item_id, k.market_value, k.historical_value, k.sold_per_day, k.methode_anbieter FROM vgl_kennzahl k JOIN "
        "(SELECT item_id, MAX(zeit) z FROM vgl_kennzahl WHERE markt_id=? GROUP BY item_id) l ON l.item_id=k.item_id AND l.z=k.zeit WHERE k.markt_id=?",
        (m["id"], m["id"]))}
    preise = kennzahlen = 0
    with con:
        for r in zeilen:
            i, c, s = r["item"]["item_id"], r.get("current") or {}, r.get("stats") or {}
            preise += con.execute("INSERT OR IGNORE INTO vgl_preis (markt_id, item_id, zeit, min_unit, p10_unit, median_unit, mean_unit, menge, auktionen, herkunft, bekannt_seit) "
                                  "VALUES (?,?,?,?,?,?,?,?,?,'korb',?)",
                                  (m["id"], i, oe.zeit(c.get("ts")) or quellzeit, oe._ganz(c.get("min_unit")), oe._ganz(c.get("p10_unit")), oe._ganz(c.get("median_unit")),
                                   oe._ganz(c.get("mean_unit")), oe._ganz(c.get("quantity")), oe._ganz(c.get("listings")), jetzt)).rowcount
            if not s:
                continue
            neu = (oe._ganz(s.get("market_value")), oe._ganz(s.get("historical_value")), s.get("sold_per_day"), oe.methode_anbieter(s))
            a = alt.get(i)
            if a is None or a[0] != neu[0] or a[1] != neu[1] or a[3] != neu[3] or (
                    (a[2] or 0) != (neu[2] or 0) and abs((neu[2] or 0) - (a[2] or 0)) > 0.05 * max(abs(a[2] or 0), 1.0)):
                kennzahlen += con.execute("INSERT OR IGNORE INTO vgl_kennzahl (markt_id, item_id, zeit, market_value, historical_value, trend_pct, days_seen, sold_per_day, "
                                          "methode_anbieter, bekannt_seit) VALUES (?,?,?,?,?,?,?,?,?,?)",
                                          (m["id"], i, quellzeit, neu[0], neu[1], s.get("trend_pct"), oe._ganz(s.get("days_seen")), neu[2], neu[3], jetzt)).rowcount
        con.execute("INSERT OR IGNORE INTO vgl_stand (markt_id, quellzeit, bekannt_seit, items, angefragt, methode, anbieter_methode) VALUES (?,?,?,?,?,?,?)",
                    (m["id"], quellzeit, jetzt, len(zeilen), angefragt, METHODE, oe.kennzahl_methode(zeilen)))
    return dict(neu=True, preise=preise, kennzahlen=kennzahlen)


def hole_buch(con, konfig, m, item_id, jetzt):
    """Holt ein Orderbuch und speichert es als Preisstufen. Gibt 1 zurueck, wenn es neu war."""
    d = netz.hole(konfig, con, ANBIETER, "houses/%s/items/%d/auctions" % (m["schluessel"], item_id), {"limit": 1000}, versuche=VERSUCHE)
    quellzeit = oe.zeit(d.get("as_of")) if isinstance(d, dict) else None
    if quellzeit is None or not isinstance(d.get("rows"), list):
        raise oe.QuellFehler("Das Orderbuch hat nicht den erwarteten Aufbau (as_of, rows)")
    if any(isinstance(r, dict) and r.get("house_key") is not None and str(r.get("house_key")) != m["schluessel"] for r in d["rows"]):
        raise oe.QuellFehler("Das Orderbuch enthaelt Auktionen eines anderen Hauses")
    zeilen, menge, _ = oe.stufen(d["rows"])
    gesamt = oe._ganz(d.get("total_auctions"))
    geliefert = sum((oe._ganz(r.get("count")) or 1) for r in d["rows"])
    with con:
        cur = con.execute("INSERT OR IGNORE INTO vgl_buch (markt_id, item_id, quellzeit, bekannt_seit, auktionen, menge, menge_gespeichert, abgeschnitten) VALUES (?,?,?,?,?,?,?,?)",
                          (m["id"], item_id, quellzeit, jetzt, gesamt, oe._ganz(d.get("total_quantity")), menge, 1 if geliefert < (gesamt or 0) else 0))
        if not cur.rowcount:
            return 0
        con.executemany("INSERT INTO vgl_buch_zeile (buch_id, preis, menge, auktionen, kurz) VALUES (?,?,?,?,?)", [(cur.lastrowid,) + s for s in zeilen])
    return 1


def ruht(z, jetzt):
    """Ob ein Item eines Markts gerade nicht nachgeladen wird: nach FEHLER_HOECHSTENS gezaehlten Fehlern bis WIEDER_NACH nach dem
    letzten. Ohne Zeit des Fehlers (Zeile von vor dem Umbau) gilt der naechste Lauf als Wiederversuch."""
    if z["versuche"] < FEHLER_HOECHSTENS or not z["fehler"]:
        return False
    t = z["fehler_zeit"] if "fehler_zeit" in z.keys() else None
    return t is not None and jetzt - t < WIEDER_NACH


def faellige(con, m, ids, jetzt):
    """Eintraege des Nachladens fuer diesen Markt, die heute noch Verlauf brauchen: [(zeile, stunden?, tage?)]."""
    with con:
        con.executemany("INSERT OR IGNORE INTO vgl_schlange (markt_id, item_id) VALUES (?,?)", [(m["id"], i) for i in ids])
    aus = []
    for z in con.execute("SELECT * FROM vgl_schlange WHERE markt_id=? ORDER BY hist_geladen IS NOT NULL, item_id", (m["id"],)).fetchall():
        if z["item_id"] not in ids or ruht(z, jetzt):
            continue
        stunden = z["hist_geladen"] is None or jetzt - z["hist_geladen"] > NEU_NACH
        tage = z["tage_geladen"] is None or jetzt - z["tage_geladen"] > NEU_NACH
        if stunden or tage:
            aus.append((z, stunden, tage))
    return aus


def hole_verlauf(con, konfig, m, z, stunden, tage, jetzt):
    """Stundenpunkte ab dem letzten bekannten (beim ersten Mal 61 Tage zurueck) und Tageswerte eines Items. Gibt die Zahl neuer Zeilen zurueck."""
    pfad = "houses/%s/items/%d/history" % (m["schluessel"], z["item_id"])
    h = d = None
    if stunden:
        ab = max(jetzt - oe.STUNDEN_TAGE * 86400, (z["stunden_bis"] or 0) - 3600)
        h = netz.hole(konfig, con, ANBIETER, pfad, {"from": oe.iso(ab), "resolution": "hour"}, versuche=VERSUCHE)
        if h.get("resolution") != "hour":
            raise oe.QuellFehler("Stundenverlauf angefordert, geliefert wurde '%s'" % h.get("resolution"))
    if tage:
        d = netz.hole(konfig, con, ANBIETER, pfad, {"from": oe.TAGE_AB, "resolution": "day"}, versuche=VERSUCHE)
    neu = 0
    with con:
        felder, werte = ["versuche=0", "fehler=NULL", "fehler_zeit=NULL", "erfolg=?"], [jetzt]
        for antwort, tabelle in ((h, "vgl_preis"), (d, "vgl_tag")):
            if antwort is None:
                continue
            zeiten = []
            for p in antwort.get("points") or []:
                t = oe.zeit(p.get("ts")) if isinstance(p, dict) else None
                if t is None:
                    continue
                zeiten.append(t)
                werte_p = (m["id"], z["item_id"], t, oe._ganz(p.get("min_unit")), oe._ganz(p.get("p10_unit")), oe._ganz(p.get("median_unit")),
                           oe._ganz(p.get("mean_unit")), oe._ganz(p.get("quantity")), oe._ganz(p.get("listings")), jetzt)
                if tabelle == "vgl_preis":
                    neu += con.execute("INSERT OR IGNORE INTO vgl_preis (markt_id, item_id, zeit, min_unit, p10_unit, median_unit, mean_unit, menge, auktionen, "
                                       "herkunft, bekannt_seit) VALUES (?,?,?,?,?,?,?,?,?,'historie',?)", werte_p).rowcount
                else:
                    # der Wert des laufenden Tages aendert sich noch: spaeter geladene Tageswerte ersetzen fruehere
                    alt = con.execute("SELECT min_unit, p10_unit, median_unit, mean_unit, menge, auktionen FROM vgl_tag WHERE markt_id=? AND item_id=? AND zeit=?",
                                      werte_p[:3]).fetchone()
                    if alt is None or tuple(alt) != werte_p[3:9]:
                        neu += con.execute("INSERT OR REPLACE INTO vgl_tag (markt_id, item_id, zeit, min_unit, p10_unit, median_unit, mean_unit, menge, auktionen, "
                                           "bekannt_seit) VALUES (?,?,?,?,?,?,?,?,?,?)", werte_p).rowcount
            if tabelle == "vgl_preis":
                felder += ["hist_geladen=?", "stunden_bis=COALESCE(MAX(stunden_bis, ?), stunden_bis, ?)"]
                bis = max(zeiten) if zeiten else None
                werte += [jetzt, bis, bis]
            else:
                felder.append("tage_geladen=?")
                werte.append(jetzt)
        con.execute("UPDATE vgl_schlange SET %s WHERE markt_id=? AND item_id=?" % ", ".join(felder), werte + [m["id"], z["item_id"]])
    return neu


# ---------------------------------------------------------------------------
# Eine Runde
# ---------------------------------------------------------------------------

def runde(con, konfig, stopp=None, jetzt=None, uhr=time.monotonic):
    """Eine Runde fuer alle Vergleichsmaerkte (Modulkopf). Gibt die Zahlen zurueck (auch in vgl_lauf). Ohne Schalter, ohne
    [vergleich] an oder ohne Maerkte geschieht nichts, auch keine Anfrage."""
    aus = dict(methode=METHODE, beginn=jetzt or dbm.jetzt(), ausfall=None, maerkte=[], abgewiesen=[], koerbe=0, preise=0, kennzahlen=0, buecher=0,
               verlauf=0, verlauf_zeilen=0, fehler=[], nicht_gefunden=[], abgebrochen=False)
    if not an(konfig):
        aus["ausfall"] = "aus"
        return aus
    start = uhr()
    frist = start + int(konfig["vergleich"]["sekunden_je_runde"])

    def genug():
        if uhr() > frist or (stopp is not None and stopp()) or not netz.an(konfig) or konfig["vergleich"].get("an") is not True:
            aus["abgebrochen"] = True
            return True
        return False

    erster = con.execute("SELECT COALESCE(MAX(id),0) FROM netz_abruf").fetchone()[0]
    with con:
        lauf_id = con.execute("INSERT INTO vgl_lauf (beginn) VALUES (?)", (aus["beginn"],)).lastrowid
    in_folge = [0]

    def versuche(was, m, item, f, *args):
        """Fuehrt einen Abruf aus. Fehler werden gezaehlt; nach AUSFALL_NACH ohne Antwort in Folge endet die Runde."""
        try:
            e = f(*args)
            in_folge[0] = 0
            return e
        except (netz.NetzFehler, oe.QuellFehler, KeyError, TypeError, ValueError, AttributeError) as ex:
            text = ("%s: %s" % (type(ex).__name__, ex))[:200]
            aus["fehler"].append(dict(art=was, markt=m["kennung"], item=item, status=getattr(ex, "status", None), text=text))
            status = getattr(ex, "status", "x")
            netzfehler = status is None or status == 429 or (isinstance(status, int) and status >= 500)
            if was == "verlauf":
                with con:
                    if netzfehler:
                        # Netz oder Server: kein Fehler des Items; nur der Text bleibt zum Nachsehen, gezaehlt wird nicht.
                        con.execute("UPDATE vgl_schlange SET fehler=? WHERE markt_id=? AND item_id=?", (text, m["id"], item))
                    else:
                        con.execute("UPDATE vgl_schlange SET versuche=versuche+1, fehler=?, fehler_zeit=? WHERE markt_id=? AND item_id=?",
                                    (text, dbm.jetzt(), m["id"], item))
            in_folge[0] = in_folge[0] + 1 if netzfehler else 0
            if in_folge[0] >= AUSFALL_NACH:
                raise netz.NetzFehler(status if isinstance(status, int) else None, "Quelle antwortet nicht (%s)" % text[:120], was)
            return None

    try:
        haeuser = netz.hole(konfig, con, ANBIETER, "houses", versuche=VERSUCHE)
        maerkte, aus["abgewiesen"] = pruefe_maerkte(con, konfig, haeuser, dbm.jetzt())
        aus["maerkte"] = [m["kennung"] for m in maerkte]
        ids, aus["nicht_gefunden"] = korb(con, konfig)
        buch = [i for i in konfig["vergleich"]["buch_items"]]
        # 1. Koerbe: hoechstens einer je Markt und Stunde, nur bei neuerem Stand
        for m in maerkte:
            if genug():
                break
            letzter = con.execute("SELECT MAX(quellzeit), MAX(bekannt_seit) FROM vgl_stand WHERE markt_id=?", (m["id"],)).fetchone()
            if (m["snapshot"] and letzter[0] and m["snapshot"] <= letzter[0]) or (letzter[1] and dbm.jetzt() - letzter[1] < ABSTAND_KORB):
                continue
            k = versuche("korb", m, None, hole_korb, con, konfig, m, ids)
            if k:
                e = speichere_korb(con, m, k[0], k[1], len(ids), dbm.jetzt())
                if e["neu"]:
                    m["neu"] = k[0]
                    aus["koerbe"] += 1
                    aus["preise"] += e["preise"]
                    aus["kennzahlen"] += e["kennzahlen"]
        # 2. Orderbuecher zu jedem neuen Stand
        for m in maerkte:
            for i in buch if m.get("neu") else ():
                if genug():
                    break
                aus["buecher"] += versuche("buch", m, i, hole_buch, con, konfig, m, i, dbm.jetzt()) or 0
        # 3. Verlauf einmal am Tag je Markt und Item
        for m in maerkte:
            for z, stunden, tage in faellige(con, m, ids, dbm.jetzt()):
                if genug():
                    break
                n = versuche("verlauf", m, z["item_id"], hole_verlauf, con, konfig, m, z, stunden, tage, dbm.jetzt())
                if n is not None:
                    aus["verlauf"] += 1
                    aus["verlauf_zeilen"] += n
    except netz.NetzSperre as ex:
        aus["ausfall"] = "gesperrt: %s" % ex
    except netz.NetzFehler as ex:
        aus["ausfall"] = "Quelle %s: HTTP %s, %s" % (ANBIETER, ex.status if ex.status is not None else "keine Antwort", ex.text)
    except oe.QuellFehler as ex:
        aus["ausfall"] = "Quelle %s: %s" % (ANBIETER, ex)
    n = con.execute("SELECT COUNT(*), COALESCE(SUM(bytes),0), SUM(status IS NULL OR status<>200) FROM netz_abruf WHERE id>?", (erster,)).fetchone()
    aus.update(abrufe=n[0], bytes=n[1], abrufe_fehler=n[2] or 0, dauer_s=round(uhr() - start, 1))
    text = "Vergleichsmaerkte: %d Abrufe, %d Koerbe, %d Orderbuecher, %d Verlaeufe%s%s" % (
        aus["abrufe"], aus["koerbe"], aus["buecher"], aus["verlauf"], ", Rest in der naechsten Runde" if aus["abgebrochen"] else "",
        ("; " + aus["ausfall"]) if aus["ausfall"] else (("; %d Fehler" % len(aus["fehler"])) if aus["fehler"] else ""))
    with con:
        con.execute("UPDATE vgl_lauf SET ende=?, ergebnis=? WHERE id=?", (dbm.jetzt(), json.dumps(aus), lauf_id))
        for grund in aus["abgewiesen"]:
            dbm.melde(con, "vergleich", "warnung", "Vergleichsmarkt abgewiesen: %s" % grund)
        dbm.melde(con, "vergleich", "warnung" if aus["ausfall"] else "ok", text)
    protokoll.log(text, "warnung" if aus["ausfall"] else "info")
    return aus
