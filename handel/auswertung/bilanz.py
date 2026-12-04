"""Echte Bilanz aus der TSM-Buchhaltung (Plan 7.2 und 8.3). Hier wird nur gelesen und gerechnet.

Je Item werden Kaeufe und Verkaeufe in zeitlicher Folge durch einen Posten gebucht; der aelteste Einkauf geht zuerst raus.
Was verkauft wurde, ohne dass ein Einkauf dazu bekannt ist (gefunden, hergestellt, vor Beginn der Aufzeichnung gekauft),
bekommt keinen geratenen Einstand: Dort steht "Gewinn offen".

Grenzen: TSM bucht die Einstellgebuehr nicht. Verlorene Gebuehren abgelaufener Auktionen stehen deshalb getrennt und sind
eine Schaetzung mit 24 Stunden Laufzeit. Gekaufte Ware, die verarbeitet wurde, bleibt hier als Bestand stehen.
"""

from . import rechnen


def je_item(con, realm, markt=None):
    """Gibt eine Liste dicts je Item zurueck, sortiert nach Nettoerloes am AH."""
    posten = {}
    daten = {}

    def d(item):
        if item not in daten:
            posten[item] = rechnen.Posten()
            daten[item] = dict(item=item, gekauft=0, einkauf=0, verkauft_ah=0, erloes_ah=0, verkauft_haendler=0, erloes_haendler=0,
                               abgelaufen=0, abgelaufen_stueck=0, gebuehr_geschaetzt=0, erster=None, letzter=None)
        return daten[item]

    for z in con.execute("SELECT art, item, quantity, price, time, source FROM buchung WHERE realm=? AND fehlt_seit IS NULL ORDER BY time, id", (realm,)):
        e = d(z["item"])
        summe = z["quantity"] * z["price"]
        if z["art"] == "kauf":
            posten[z["item"]].kaufe(z["quantity"], summe)
            e["gekauft"] += z["quantity"]
            e["einkauf"] += summe
        else:
            posten[z["item"]].verkaufe_netto(z["quantity"], summe)      # TSM bucht Auktionsverkaeufe schon netto
            if z["source"] == "Auction":
                e["verkauft_ah"] += z["quantity"]
                e["erloes_ah"] += summe
                e["erster"] = z["time"] if e["erster"] is None else e["erster"]
                e["letzter"] = z["time"]
            else:
                e["verkauft_haendler"] += z["quantity"]
                e["erloes_haendler"] += summe
    for z in con.execute("SELECT item, stack_size, quantity FROM auktion_ende WHERE realm=? AND art='abgelaufen' AND fehlt_seit IS NULL", (realm,)):
        e = d(z["item"])
        einstellungen = max(1, z["quantity"] // max(1, z["stack_size"]))
        e["abgelaufen"] += einstellungen
        e["abgelaufen_stueck"] += z["quantity"]
        if markt is not None:
            h = markt.zeile(z["item"].split("::")[0])["H"]
            if h:
                e["gebuehr_geschaetzt"] += einstellungen * rechnen.gebuehr(h, max(1, z["stack_size"]), 24)
    aus = []
    for item, e in daten.items():
        p = posten[item]
        e.update(einstand_verkauft=p.einstand_verkauft, gewinn=p.realisierter_gewinn, offen=p.gewinn_offen,
                 offen_stueck=p.verkauft_ohne_einstand, offen_erloes=p.erloes_ohne_einstand,
                 rest_stueck=p.bestand, rest_einstand=p.einstand_bestand)
        m = markt.zeile(item.split("::")[0]) if markt is not None else None
        e["name"] = m["name"] if m is not None else item
        # Zahlen statt Saetze (UX6): geschaetzte Provision der AH-Verkaeufe (TSM bucht netto) und der heutige Wert des offenen
        # Restbestands (Potenzial, kein Gewinn): der hoehere aus Normalpreis nach Provision und Haendlerpreis, None ohne Preis.
        e["provision_geschaetzt"] = provision_aus_netto(e["erloes_ah"])
        e["rest_wert"] = rest_wert(m, p.bestand)
        aus.append(e)
    aus.sort(key=lambda e: (-e["erloes_ah"], e["item"]))
    return aus


def provision_aus_netto(netto):
    """Geschaetzte Provision zu einem Nettoerloes am AH (Brutto = Netto / 0,95, gerundet), wie tagesabschluss sie rechnet."""
    brutto = int(round((netto or 0) * 100 / (100 - rechnen.PROVISION_PROZENT)))
    return brutto - (netto or 0)


def rest_wert(m, stueck):
    """Heutiger Wert eines Restbestands: der hoehere aus Normalpreis nach Provision und Haendlerpreis. None ohne Preis oder ohne Rest."""
    if not stueck or stueck <= 0 or m is None:
        return None
    kandidaten = []
    if m.get("N"):
        kandidaten.append(rechnen.netto_aus_brutto(int(m["N"]) * stueck))
    if m.get("H"):
        kandidaten.append(int(m["H"]) * stueck)
    return max(kandidaten) if kandidaten else None


def summen(zeilen):
    felder = ("einkauf", "erloes_ah", "erloes_haendler", "einstand_verkauft", "gewinn", "offen_erloes", "gebuehr_geschaetzt", "rest_einstand", "abgelaufen")
    aus = {f: sum(z[f] for z in zeilen) for f in felder}
    # UX6: Provision (geschaetzt), Restbestand in Stueck und sein heutiger Wert (Potenzial); fehlende Felder zaehlen als 0
    aus["provision_geschaetzt"] = sum(z.get("provision_geschaetzt") or 0 for z in zeilen)
    aus["rest_stueck"] = sum(z.get("rest_stueck") or 0 for z in zeilen)
    aus["rest_wert"] = sum(z.get("rest_wert") or 0 for z in zeilen)
    aus["rest_ohne_preis"] = sum(1 for z in zeilen if (z.get("rest_stueck") or 0) > 0 and z.get("rest_wert") is None)
    return aus


def je_woche(con, realm):
    """Je Kalenderwoche (Montag bis Sonntag, Ortszeit): Erloese, Einkaeufe und der realisierte Gewinn der Verkaeufe dieser Woche.

    Der Gewinn einer Woche ist der Erloes ihrer Verkaeufe minus deren Einstand, soweit ein Einkauf dazu bekannt ist.
    Gibt eine Liste dicts zurueck, neueste Woche zuerst.
    """
    import time
    posten = {}
    wochen = {}

    def w(t):
        jahr, woche, _ = time.strftime("%G %V %u", time.localtime(t)).split()
        k = (int(jahr), int(woche))
        if k not in wochen:
            wochen[k] = dict(jahr=k[0], woche=k[1], erloes_ah=0, erloes_haendler=0, einkauf_ah=0, einkauf_haendler=0, einstand_verkauft=0,
                             gewinn=0, offen_erloes=0, verkaeufe=0, abgelaufen=0)
        return wochen[k]

    for z in con.execute("SELECT art, item, quantity, price, time, source FROM buchung WHERE realm=? AND fehlt_seit IS NULL ORDER BY time, id", (realm,)):
        e = w(z["time"])
        summe = z["quantity"] * z["price"]
        p = posten.setdefault(z["item"], rechnen.Posten())
        if z["art"] == "kauf":
            p.kaufe(z["quantity"], summe)
            e["einkauf_ah" if z["source"] == "Auction" else "einkauf_haendler"] += summe
        else:
            vor = (p.einstand_verkauft, p.erloes_ohne_einstand)
            p.verkaufe_netto(z["quantity"], summe)
            einstand, offen = p.einstand_verkauft - vor[0], p.erloes_ohne_einstand - vor[1]
            e["erloes_ah" if z["source"] == "Auction" else "erloes_haendler"] += summe
            e["verkaeufe"] += 1
            e["einstand_verkauft"] += einstand
            e["offen_erloes"] += offen
            e["gewinn"] += summe - offen - einstand
    for z in con.execute("SELECT time, stack_size, quantity FROM auktion_ende WHERE realm=? AND art='abgelaufen' AND fehlt_seit IS NULL", (realm,)):
        w(z["time"])["abgelaufen"] += max(1, z["quantity"] // max(1, z["stack_size"]))
    return [wochen[k] for k in sorted(wochen, reverse=True)]


def offene_lose(con, realm):
    """Einkaeufe, die laut Buchhaltung noch nicht wieder verkauft sind: item -> Liste (menge, kupfer, zeit, quelle), aeltester zuerst.

    Was davon verarbeitet, verbraucht oder verschenkt wurde, weiss die Buchhaltung nicht.
    """
    from collections import deque
    lose = {}
    for z in con.execute("SELECT art, item, quantity, price, time, source FROM buchung WHERE realm=? AND fehlt_seit IS NULL ORDER BY time, id", (realm,)):
        q = lose.setdefault(z["item"], deque())
        if z["art"] == "kauf":
            q.append([z["quantity"], z["quantity"] * z["price"], z["time"], z["source"]])
            continue
        rest = z["quantity"]
        while rest > 0 and q:
            los = q[0]
            nimm = min(rest, los[0])
            anteil = los[1] * nimm // los[0] if nimm < los[0] else los[1]
            los[0] -= nimm
            los[1] -= anteil
            rest -= nimm
            if los[0] == 0:
                q.popleft()
    return {item: [tuple(l) for l in q] for item, q in lose.items() if q}


def eichung(con, realm, markt, mindestens=5):
    """Vergleicht die Preisschaetzung mit Robs echten Verkaeufen (Plan M6): je Item mit mindestens fuenf verkauften Stueck in
    mindestens zwei Buchungen der erzielte Nettopreis je Stueck gegen die Schaetzung 0,95 x Normalpreis nach Provision.

    Das ist ein Preisvergleich ueber zwei Zeitraeume: Die Verkaeufe liegen in der Vergangenheit, der Normalpreis ist von heute.
    Gibt (zeilen, zusammenfassung) zurueck. Abweichung = Schaetzung / erzielt - 1.
    """
    je = {}
    for z in con.execute("SELECT item, quantity, price, time FROM buchung WHERE realm=? AND art='verkauf' AND source='Auction' AND fehlt_seit IS NULL", (realm,)):
        if "::" in z["item"]:
            continue                       # Varianten teilen sich in der Preisdatei einen Preis; sie eignen sich nicht zum Eichen
        e = je.setdefault(z["item"], dict(stueck=0, netto=0, buchungen=0, erster=z["time"], letzter=z["time"]))
        e["stueck"] += z["quantity"]
        e["netto"] += z["quantity"] * z["price"]
        e["buchungen"] += 1
        e["erster"], e["letzter"] = min(e["erster"], z["time"]), max(e["letzter"], z["time"])
    zeilen = []
    for item, e in je.items():
        m = markt.zeile(item)
        if e["stueck"] < mindestens or e["buchungen"] < 2 or not m["N"]:
            continue
        erzielt = e["netto"] / e["stueck"]
        schaetzung = rechnen.netto_aus_brutto(int(m["N"] * rechnen.S_MITTEL))
        zeilen.append(dict(item=item, name=m["name"], qualitaet=m["qualitaet"], stueck=e["stueck"], buchungen=e["buchungen"], erzielt=erzielt, schaetzung=schaetzung, normal=m["N"],
                           abweichung=schaetzung / erzielt - 1, faktor=(erzielt / 0.95) / m["N"], erster=e["erster"], letzter=e["letzter"], erloes=e["netto"]))
    zeilen.sort(key=lambda z: -z["erloes"])
    if not zeilen:
        return zeilen, None
    betraege = sorted(abs(z["abweichung"]) for z in zeilen)
    faktoren = sorted(z["faktor"] for z in zeilen)

    def quantil(liste, q):
        return liste[min(len(liste) - 1, int(q * len(liste)))]
    gewicht = sum(z["erloes"] for z in zeilen)
    return zeilen, dict(items=len(zeilen), mittel_betrag=sum(betraege) / len(betraege), median_betrag=quantil(betraege, 0.5),
                        gewichtet=sum(abs(z["abweichung"]) * z["erloes"] for z in zeilen) / gewicht,
                        faktor_unten=quantil(faktoren, 0.25), faktor_mitte=quantil(faktoren, 0.5), faktor_oben=quantil(faktoren, 0.75),
                        zu_hoch=sum(1 for z in zeilen if z["abweichung"] > 0.10), zu_tief=sum(1 for z in zeilen if z["abweichung"] < -0.10))
