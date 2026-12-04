"""Positionen: am Auktionshaus gekaufte Ware, die laut Buchhaltung noch nicht wieder verkauft ist und noch im Lager liegt.

Ob ein Kauf fuer den Handel oder fuer den eigenen Gebrauch war, weiss das Programm nicht: Es hat bisher keine Kaufempfehlung
gegeben, zu der ein Kauf gehoeren koennte (Plan 8.4). Die Liste sagt deshalb nur, was jeder Posten gekostet hat und was
er heute braechte. Die Regel fuer die Spalte "Wenn du verkaufst" steht in Plan 7.7.

Neben dem Satz (text) traegt jede Zeile die Zahlen dazu (UX5, Plan 5.1): einstand_stueck, differenz (Wert heute minus Einstand),
deckung_quote (Brutto zum heutigen Preis durch die Kostendeckung; ab ZIEL "mit Gewinn"). Alles bleibt JSON-tauglich
(bericht.baue schreibt die Liste nach /stand.json).
"""

from . import bestandswahl, bilanz, lager, rechnen

ZIEL = 1.05            # Erloes >= Kostendeckung x 1,05: mit Gewinn
ALT_TAGE = 10          # aelter als 10 Tage: raus zum besten Preis


def auktionen_je_item(con):
    aus = {}
    for z in con.execute("SELECT b.item, SUM(b.menge) FROM bestand b WHERE b.ort='auktion' AND b.aufnahme_id IN "
                         + bestandswahl.id_liste(con) + " GROUP BY b.item"):
        aus[z[0]] = z[1]
    return aus


def liste(con, konfig, jetzt, markt=None, posten=None):
    """Gibt eine Liste dicts zurueck, groesster Einstand zuerst."""
    if posten is None:
        markt, posten = lager.lagerliste(con, konfig, jetzt)
    je_item = {p["item"]: p for p in posten}
    laufend = auktionen_je_item(con)
    aus = []
    for item, lose in bilanz.offene_lose(con, konfig["markt"]["tsm_realm"]).items():
        lose = [l for l in lose if l[3] == "Auction"]
        p = je_item.get(item)
        im_lager = (p.get("gesamt", p["menge"]) if p else 0)
        da = im_lager + laufend.get(item, 0)
        if not lose or da <= 0:
            continue
        # Liegt weniger im Lager, als gekauft und nicht verkauft wurde, gelten die juengsten Einkaeufe als die verbliebenen.
        rest, einstand, aeltester = da, 0, None
        for menge, kupfer, zeit, _ in reversed(lose):
            nimm = min(rest, menge)
            einstand += kupfer * nimm // menge
            aeltester = zeit
            rest -= nimm
            if rest == 0:
                break
        menge = da - rest
        m = markt.zeile(item)
        e = dict(item=item, name=m["name"], qualitaet=m["qualitaet"], menge=menge, im_lager=min(im_lager, menge), in_auktion=min(laufend.get(item, 0), menge),
                 gekauft_offen=sum(l[0] for l in lose), einstand=einstand, seit=aeltester, tage=(jetzt - aeltester) / 86400,
                 markierung=p["markierung"] if p else None, wert=None, preis=None, deckung=None, aktion="", text="",
                 einstand_stueck=einstand // max(1, menge), differenz=None, deckung_quote=None)
        if m["N"] is None or m["vq"] is None:
            e.update(aktion="pruefen", text="Kein Preis in der Preisdatei.")
        else:
            netto, d, verloren = rechnen.erwartetes_netto(menge, m["N"] * rechnen.S_MITTEL, m["vq"], m["H"], 24)
            preis = p["preis"] if p and p["preis"] else int(m["N"] * rechnen.S_MITTEL)
            deckung = int((einstand + verloren) / 0.95) + 1          # so viel muss der Posten brutto bringen
            brutto = menge * preis
            e.update(wert=max(netto, menge * m["H"]), preis=preis, deckung=deckung, brutto=brutto, deckung_quote=brutto / deckung if deckung else None)
            e["differenz"] = e["wert"] - einstand
            if p and p.get("raid") and p["raid"] >= im_lager:
                e.update(aktion="behalten", text="Für einen Raid vorgesehen: Eigenbedarf, kein Handelsposten.")
            elif e["markierung"] in ("behalten", "reserviert"):
                e.update(aktion="behalten", text="Von dir als „%s“ festgelegt." % e["markierung"])
            elif brutto >= deckung * ZIEL:
                e.update(aktion="mit_gewinn", text="Zum heutigen Preis deckt der Verkauf Einstand, Provision und erwartete Gebühren mit mindestens 5 % Abstand.")
            elif brutto >= deckung:
                e.update(aktion="deckt", text="Zum heutigen Preis kommt der Einstand gerade wieder herein.")
            elif e["tage"] > ALT_TAGE:
                e.update(aktion="raus", text="Seit über %d Tagen im Bestand und unter Einstand. Als Handelsposten wäre das ein Fall für „raus zum besten Preis“." % ALT_TAGE)
            else:
                e.update(aktion="unter_einstand", text="Zum heutigen Preis läge der Verkauf unter dem Einstand.")
        aus.append(e)
    aus.sort(key=lambda e: (-e["einstand"], e["name"]))
    return aus
