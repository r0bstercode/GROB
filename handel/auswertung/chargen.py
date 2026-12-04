"""Chargen: eine Herstellung von der Entscheidung bis zur Verkaufspost nachrechnen (Review 2, erster Ausbau).

Drei Dinge bleiben getrennt:
  - die Rechnung vor dem Herstellen (plan): freie Zutaten, Fehlmenge, Einkauf ueber Preisstufen, was die eigenen Zutaten
    direkt gebracht haetten, was das Produkt voraussichtlich bringt;
  - die gespeicherte Charge (lege_an): Rezept, Stueckzahl, echte Einsatzmengen mit Herkunft und, soweit bekannt, Einstand,
    dazu die Rechnung von damals als Momentaufnahme;
  - der Ausgang (liste): Verkaeufe aus der TSM-Buchhaltung nach dem Anlegen, aelteste Charge zuerst.

Verkaeufe von vor dem Anlegen einer Charge sind Ausgangsdaten fuer Absatz und Preis. Aus ihnen entsteht kein Gewinn:
Ihr Einstand ist unbekannt. Lag beim Anlegen schon Ware desselben Produkts im Lager oder im AH, gehen spaetere Verkaeufe
zuerst auf diesen Altbestand; die Charge ist dann als mehrdeutig gekennzeichnet.
"""

import json
from statistics import median

from . import bilanz, lager, positionen, rechnen

MIN_VERKAEUFE = 3            # ab so vielen selbst verkauften Stueck bekommt ein herstellbares Produkt eine Karte
KLEINE_CHARGE = 2            # mehr schlaegt das Programm nicht vor, solange der Absatz ungewiss ist
HERKUNFT = {"gekauft": "gekauft (Einstand aus der TSM-Buchhaltung)", "unklar": "eigener Bestand, Herkunft unklar (gefunden, gefarmt oder alt)",
            "zukauf": "muss gekauft werden"}


def _absatz(con, realm, item):
    """Eigene Verkaeufe eines Produkts am AH: Stueck, Buchungen, Erloes, Zeitraum, letzter Preis, Median."""
    zeilen = con.execute("SELECT quantity, price, time FROM buchung WHERE realm=? AND art='verkauf' AND source='Auction' AND fehlt_seit IS NULL AND item=? ORDER BY time",
                         (realm, item)).fetchall()
    if not zeilen:
        return dict(stueck=0, buchungen=0, erloes=0, erster=None, letzter=None, letzter_preis=None, median_preis=None, je_woche=0.0)
    stueck = sum(z["quantity"] for z in zeilen)
    preise = [z["price"] for z in zeilen for _ in range(min(z["quantity"], 50))]
    wochen = max(1.0, (zeilen[-1]["time"] - zeilen[0]["time"]) / (7 * 86400))
    return dict(stueck=stueck, buchungen=len(zeilen), erloes=sum(z["quantity"] * z["price"] for z in zeilen), erster=zeilen[0]["time"], letzter=zeilen[-1]["time"],
                letzter_preis=zeilen[-1]["price"], median_preis=int(median(preise)), je_woche=stueck / wochen)


def absatz(con, realm, item):
    """Eigene Verkaeufe eines Produkts am AH (fuer den Zielmodus Verkaufen, ziele.py); wie _absatz."""
    return _absatz(con, realm, item)


def einstand_bekannt(con, realm, item, menge, schon=0):
    """Einstand fuer menge Stueck einer Zutat, soweit ein Einkauf in der Buchhaltung offen ist. Gibt (stueck_mit_einstand, kupfer) zurueck.

    schon: Stueck, die fruehere Chargen aus diesen Einkaeufen schon verbraucht haben.
    """
    lose = bilanz.offene_lose(con, realm).get(item, [])
    stueck = sum(l[0] for l in lose)
    kosten = sum(l[1] for l in lose)
    gedeckt = min(menge, max(0, stueck - schon))
    return gedeckt, (kosten * gedeckt // stueck) if stueck and gedeckt else 0


def plan(con, konfig, markt, zauber, anzahl, jetzt, frei=None):
    """Die Rechnung vor dem Herstellen fuer anzahl Herstellungen. Gibt None zurueck, wenn das Rezept unbekannt ist."""
    r = con.execute("SELECT * FROM rezept WHERE zauber=?", (zauber,)).fetchone()
    if r is None or not r["produkt"] or anzahl < 1:
        return None
    frei = frei if frei is not None else lager.freier_bestand(con, konfig)
    prod = markt.zeile(r["produkt"])
    stueck = anzahl * r["ausbeute"]
    netto = gebuehr = verloren = None
    if prod["N"] and prod["vq"] is not None:
        netto, gebuehr, verloren = rechnen.erwartetes_netto(stueck, prod["N"] * rechnen.S_MITTEL, prod["vq"], prod["H"], 24)
    teile, alternativ, zukauf, geschaetzt, unbekannt = [], 0, 0, 0, []
    rest_frei = {item: b["menge"] for item, b in frei.items()}       # was innerhalb dieser Rechnung noch nicht verplant ist
    zutaten = con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=? ORDER BY item", (zauber,)).fetchall()
    for z in zutaten:
        bedarf = anzahl * z["menge"]
        rest_frei[z["item"]] = rest_frei.get(z["item"], 0) - min(bedarf, rest_frei.get(z["item"], 0))
    for z in zutaten:
        mz = markt.zeile(z["item"])
        bedarf = anzahl * z["menge"]
        b = frei.get(z["item"], {})
        eigen = min(bedarf, b.get("menge", 0))
        fehlt = bedarf - eigen
        t = dict(item=z["item"], name=mz["name"], bedarf=bedarf, eigen=eigen, fehlt=fehlt, orte=b.get("orte", {}), alternativ=0, alternativ_weg="", kauf=None, vorstufe=None)
        if eigen:
            t["alternativ"], t["alternativ_weg"] = lager.bester_direkterloes(mz, eigen)
            alternativ += t["alternativ"]
        if fehlt:
            # Eine Vorstufe: Was fehlt, aber aus freiem Material mit einem bekannten Rezept herstellbar ist (Erz zu Barren),
            # wird selbst gemacht statt gekauft. Es kostet dann, was dieses Material direkt gebracht haette.
            v = _vorstufe(con, markt, z["item"], fehlt, rest_frei, frei)
            if v:
                t["vorstufe"] = v
                t["fehlt"] = fehlt = fehlt - v["menge"]
                alternativ += v["alternativ"]
        if fehlt:
            scan = lager.neuester_scan(con, z["item"], jetzt)
            k = lager.einkauf(fehlt, mz["HE"], scan["zeilen"] if scan else None, mz["min"])
            t["kauf"] = k
            zukauf += k["kupfer"]
            geschaetzt += k["geschaetzt"]
            if k["rest"] > 0:
                unbekannt.append(mz["name"])
        teile.append(t)
    vorteil = (netto - alternativ - zukauf) if netto is not None and not unbekannt else None
    return dict(zauber=zauber, rezept=r["name"], beruf=r["beruf"], produkt=r["produkt"], name=prod["name"], qualitaet=prod["qualitaet"], anzahl=anzahl, stueck=stueck,
                netto=netto, gebuehr=gebuehr, normal=prod["N"], vq=prod["vq"], vpt=prod["vpt"], teile=teile, alternativ=alternativ, zukauf=zukauf,
                geschaetzt=geschaetzt, unbekannt=unbekannt, vorteil=vorteil, preisstand=markt.zeit.get("min"),
                # Zahlen statt Saetze (UX5, Seite Produktion): erwartete verlorene Einstellgebuehren und die Zahl der Zutaten, die
                # am AH gekauft werden muessten (Haendlerware zaehlt nicht).
                verloren=verloren, fehlt_am_ah=sum(1 for t in teile if t["kauf"] is not None and set(t["kauf"]["quellen"]) - {"Händler"} or
                                                   (t["kauf"] is not None and t["kauf"]["rest"] > 0)))


def _vorstufe(con, markt, item, fehlt, rest_frei, frei):
    """Stellt fehlende Stueck einer Zutat aus freiem Material her, wenn ein bekanntes Rezept sie liefert. Aendert rest_frei.

    Gibt None zurueck oder dict(rezept, herstellungen, menge, alternativ, zutaten=[(item, name, menge, alternativ, orte)]).
    """
    for r in con.execute("SELECT zauber, name, ausbeute FROM rezept WHERE produkt=? ORDER BY zauber", (item,)).fetchall():
        zutaten = con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=?", (r["zauber"],)).fetchall()
        if not zutaten:
            continue
        mal = min(rest_frei.get(z["item"], 0) // z["menge"] for z in zutaten)
        mal = min(mal, -(-fehlt // r["ausbeute"]))
        if mal < 1:
            continue
        teile, summe = [], 0
        for z in zutaten:
            n = mal * z["menge"]
            rest_frei[z["item"]] -= n
            mz = markt.zeile(z["item"])
            wert, _ = lager.bester_direkterloes(mz, n)
            summe += wert
            teile.append((z["item"], mz["name"], n, wert, frei.get(z["item"], {}).get("orte", {})))
        return dict(zauber=r["zauber"], rezept=r["name"], herstellungen=mal, menge=min(fehlt, mal * r["ausbeute"]), alternativ=summe, zutaten=teile)
    return None


def moeglich(con, zauber, frei, markt):
    """Wie viele Herstellungen die freien Zutaten ohne Zukauf am AH hergeben (Haendlerzutaten begrenzen nicht)."""
    mal = None
    for z in con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=?", (zauber,)):
        if markt.zeile(z["item"])["HE"]:
            continue
        n = frei.get(z["item"], {}).get("menge", 0) // z["menge"]
        mal = n if mal is None else min(mal, n)
    return mal or 0


def produkte(con, konfig, markt, jetzt):
    """Herstellbare Produkte mit eigenem Absatz, nach Erloes sortiert: je Produkt Absatz, Bestand und die Rechnung fuer ein weiteres Stueck."""
    realm = konfig["markt"]["tsm_realm"]
    frei = lager.freier_bestand(con, konfig)
    bestand = lager.bestand_je_item(con)
    laufend = positionen.auktionen_je_item(con)
    mit_charge = {z[0] for z in con.execute("SELECT DISTINCT produkt FROM charge WHERE storniert=0")}
    aus = []
    for r in con.execute("SELECT zauber, beruf, name, produkt, ausbeute FROM rezept WHERE produkt IS NOT NULL ORDER BY name").fetchall():
        a = _absatz(con, realm, r["produkt"])
        if a["stueck"] < MIN_VERKAEUFE and r["produkt"] not in mit_charge:
            continue
        im_lager, in_auktion = bestand.get(r["produkt"], {}).get("menge", 0), laufend.get(r["produkt"], 0)
        kann = moeglich(con, r["zauber"], frei, markt)
        # Vorschlag: der Absatz einer Woche abzueglich dessen, was schon da ist, aber hoechstens KLEINE_CHARGE Stueck. Der bisherige
        # Absatz stammt aus wenigen Tagen; erst wenn eine Charge abverkauft ist, lohnt eine groessere.
        vorschlag = min(KLEINE_CHARGE, max(0, int(a["je_woche"] + 0.999) - im_lager - in_auktion))
        aus.append(dict(zauber=r["zauber"], beruf=r["beruf"], rezept=r["name"], produkt=r["produkt"], absatz=a, im_lager=im_lager, in_auktion=in_auktion,
                        moeglich=kann, vorschlag=vorschlag, plan=plan(con, konfig, markt, r["zauber"], 1, jetzt, frei)))
    aus.sort(key=lambda x: (-x["absatz"]["erloes"], x["rezept"] or ""))
    return aus


def lege_an(con, konfig, zauber, anzahl, jetzt, markt=None):
    """Speichert eine Charge mit der Rechnung von jetzt. Gibt ihre Nummer zurueck. Loest ValueError aus, wenn das Rezept fehlt."""
    markt = markt or lager.Markt(con, konfig)
    p = plan(con, konfig, markt, zauber, anzahl, jetzt)
    if p is None:
        raise ValueError("Dieses Rezept kennt das Programm nicht")
    realm = konfig["markt"]["tsm_realm"]
    vorbestand = lager.bestand_je_item(con).get(p["produkt"], {}).get("menge", 0) + positionen.auktionen_je_item(con).get(p["produkt"], 0)
    kurz = {k: p[k] for k in ("netto", "gebuehr", "normal", "vq", "vpt", "alternativ", "zukauf", "geschaetzt", "unbekannt", "vorteil", "preisstand")}
    with con:
        cur = con.execute("INSERT INTO charge (zauber, produkt, rezept, zeit, anzahl, stueck, vorbestand, entscheidung, storniert, angelegt) VALUES (?,?,?,?,?,?,?,?,0,?)",
                          (zauber, p["produkt"], p["rezept"], jetzt, anzahl, p["stueck"], vorbestand, json.dumps(kurz, ensure_ascii=False), jetzt))
        nr = 0
        for t in p["teile"]:
            if t["eigen"]:
                schon = con.execute("SELECT COALESCE(SUM(z.menge),0) FROM charge_zutat z JOIN charge c ON c.id=z.charge_id WHERE z.item=? AND z.herkunft='gekauft' AND c.storniert=0",
                                    (t["item"],)).fetchone()[0]
                gedeckt, kupfer = einstand_bekannt(con, realm, t["item"], t["eigen"], schon)
                anteil = lambda n: t["alternativ"] * n // t["eigen"]
                if gedeckt:
                    nr += 1
                    con.execute("INSERT INTO charge_zutat (charge_id, lfd, item, menge, herkunft, einstand, alternativ, geschaetzt) VALUES (?,?,?,?,'gekauft',?,?,0)",
                                (cur.lastrowid, nr, t["item"], gedeckt, kupfer, anteil(gedeckt)))
                if t["eigen"] - gedeckt:
                    nr += 1
                    con.execute("INSERT INTO charge_zutat (charge_id, lfd, item, menge, herkunft, einstand, alternativ, geschaetzt) VALUES (?,?,?,?,'unklar',NULL,?,0)",
                                (cur.lastrowid, nr, t["item"], t["eigen"] - gedeckt, t["alternativ"] - anteil(gedeckt)))
            if t["vorstufe"]:
                for item, _, menge, wert, _ in t["vorstufe"]["zutaten"]:
                    schon = con.execute("SELECT COALESCE(SUM(z.menge),0) FROM charge_zutat z JOIN charge c ON c.id=z.charge_id WHERE z.item=? AND z.herkunft='gekauft' AND c.storniert=0",
                                        (item,)).fetchone()[0]
                    gedeckt, kupfer = einstand_bekannt(con, realm, item, menge, schon)
                    if gedeckt:
                        nr += 1
                        con.execute("INSERT INTO charge_zutat (charge_id, lfd, item, menge, herkunft, einstand, alternativ, geschaetzt) VALUES (?,?,?,?,'gekauft',?,?,0)",
                                    (cur.lastrowid, nr, item, gedeckt, kupfer, wert * gedeckt // menge))
                    if menge - gedeckt:
                        nr += 1
                        con.execute("INSERT INTO charge_zutat (charge_id, lfd, item, menge, herkunft, einstand, alternativ, geschaetzt) VALUES (?,?,?,?,'unklar',NULL,?,0)",
                                    (cur.lastrowid, nr, item, menge - gedeckt, wert - wert * gedeckt // menge))
            if t["fehlt"]:
                nr += 1
                k = t["kauf"]
                con.execute("INSERT INTO charge_zutat (charge_id, lfd, item, menge, herkunft, einstand, alternativ, geschaetzt) VALUES (?,?,?,?,'zukauf',?,0,?)",
                            (cur.lastrowid, nr, t["item"], t["fehlt"], k["kupfer"] if k["rest"] == 0 else None, 1 if (k["geschaetzt"] or k["rest"]) else 0))
    return cur.lastrowid


def storniere(con, nummer, jetzt):
    with con:
        return con.execute("UPDATE charge SET storniert=? WHERE id=? AND storniert=0", (jetzt, nummer)).rowcount > 0


def liste(con, konfig, markt, jetzt):
    """Alle Chargen mit ihrem Ausgang, neueste zuerst.

    Verkaeufe eines Produkts nach dem Anlegen seiner ersten Charge gehen zuerst auf den Altbestand von damals, dann auf die
    Chargen in der Reihenfolge ihres Anlegens. Jede Buchung zaehlt genau einmal; ein erneutes Einlesen aendert nichts.
    """
    realm = konfig["markt"]["tsm_realm"]
    chargen = [dict(z) for z in con.execute("SELECT * FROM charge ORDER BY zeit, id")]
    for c in chargen:
        c["entscheidung"] = json.loads(c["entscheidung"])
        c["zutaten"] = [dict(z) for z in con.execute("SELECT * FROM charge_zutat WHERE charge_id=? ORDER BY lfd", (c["id"],))]
        c.update(verkauft=0, erloes=0, verkaufszeiten=[], abgelaufen=0, verlorene=0)
    je_produkt = {}
    for c in chargen:
        if not c["storniert"]:
            je_produkt.setdefault(c["produkt"], []).append(c)
    for produkt, cs in je_produkt.items():
        start = cs[0]["zeit"]
        alt = cs[0]["vorbestand"]
        h = markt.zeile(produkt)["H"]
        for v in con.execute("SELECT quantity, price, time FROM buchung WHERE realm=? AND art='verkauf' AND source='Auction' AND fehlt_seit IS NULL AND item=? AND time>? ORDER BY time, id",
                             (realm, produkt, start)):
            rest = v["quantity"]
            nimm = min(rest, alt)
            alt -= nimm
            rest -= nimm
            for c in cs:
                if rest <= 0:
                    break
                if c["zeit"] < v["time"] and c["verkauft"] < c["stueck"]:
                    n = min(rest, c["stueck"] - c["verkauft"])
                    c["verkauft"] += n
                    c["erloes"] += n * v["price"]
                    c["verkaufszeiten"].extend([v["time"]] * n)
                    rest -= n
        for a in con.execute("SELECT stack_size, quantity, time FROM auktion_ende WHERE realm=? AND art='abgelaufen' AND fehlt_seit IS NULL AND item=? AND time>? ORDER BY time, id",
                             (realm, produkt, start)):
            offen = [c for c in cs if c["zeit"] < a["time"] and c["verkauft"] < c["stueck"]]
            if offen:
                n = max(1, a["quantity"] // max(1, a["stack_size"]))
                offen[0]["abgelaufen"] += n
                offen[0]["verlorene"] += n * rechnen.gebuehr(h, max(1, a["stack_size"]), 24)      # geschaetzt mit 24 Stunden
    for c in chargen:
        e = c["entscheidung"]
        anteil = (c["verkauft"] / c["stueck"]) if c["stueck"] else 0
        bekannt = sum(z["einstand"] or 0 for z in c["zutaten"])
        c["einstand_bekannt"] = bekannt
        c["einstand_offen"] = [z for z in c["zutaten"] if z["einstand"] is None]
        c["rest"] = c["stueck"] - c["verkauft"]
        c["mehrdeutig"] = c["vorbestand"] > 0
        c["tage_bis_verkauf"] = (sum(t - c["zeit"] for t in c["verkaufszeiten"]) / len(c["verkaufszeiten"]) / 86400) if c["verkaufszeiten"] else None
        # Geld: was hereinkam, minus was die verkauften Stueck nachweislich gekostet haben, minus verlorene Gebuehren.
        c["ueberschuss"] = c["erloes"] - int(bekannt * anteil) - c["verlorene"]
        # Entscheidung: was hereinkam, minus was die Zutaten direkt gebracht haetten (Rechnung von damals), minus Zukauf und Gebuehren.
        c["mehrwert"] = c["erloes"] - int(((e.get("alternativ") or 0) + (e.get("zukauf") or 0)) * anteil) - c["verlorene"]
        c["gebunden"] = int(bekannt * (1 - anteil))
        c["status"] = "storniert" if c["storniert"] else ("verkauft" if c["rest"] == 0 else ("teilweise verkauft" if c["verkauft"] else "offen"))
    chargen.reverse()
    return chargen
