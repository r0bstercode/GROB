"""Aktivitaeten: Runden (Angeln, spaeter Bergbau und Dungeon) mit Dauer, Beute und deren Wert.

Stand: Die einzige Quelle ist FishFry (handel/sammler/fishfry.py). Gerechnet wird hier nur, was diese Quelle traegt:
  - Dauer: die aktive Angelzeit laut FishFry, daneben die Spanne von Beginn bis Ende.
  - Beute: Stueckzahl je Item in der Runde.
  - Wert: ein Schaetzwert der ganzen Beute zum heutigen Preis, als waere nichts verkauft (Potenzial). Gebundene Beute laesst sich
    nur beim Haendler verkaufen und zaehlt deshalb nur zum Haendlerpreis (gebunden laut neuester Bestandsaufnahme).
  - Realisiert (Stufe 2, rundenerloes.py): Muenzen plus die Haendler- und AH-Erloese, die nach der FIFO-Regel den Funden der
    Runde zugeordnet sind. Was noch nicht verkauft ist, steht als "offen" mit Stueckzahl und Schaetzwert daneben.
Ueberlappende Runden desselben Charakters aus zwei Quellen zaehlen einmal (runde.gehoert_zu); die Tageszeit wird einmal gezaehlt.
"""

import re

from .. import rechenlauf
from . import lager, marktdaten, rechnen, rundenerloes

MIN_DAUER = 300      # unter fuenf Minuten aktiver Zeit bleibt die Rate offen

# Kurzrunden (S22): unter "Aktivitaeten" standardmaessig ausgeblendet, zaehlen aber weiter in allen Summen.
KURZ_S = 60          # kuerzer als so viele Sekunden aktiver Zeit
KURZ_WERT = 20000    # ... und Ertrag (Beute geschaetzt plus Muenzen) hoechstens 2 g
KURZ_QUALITAET = 3   # ... und kein Item ab dieser Qualitaet (3 = selten)
KURZ_MERKEN = "aktivitaeten_kurzrunden_zeigen"   # meta: "1" = alle anzeigen (die Wahl auf der Seite)


def kurzrunde(r):
    """True, wenn die Runde unter "Aktivitaeten" standardmaessig ausgeblendet ist: abgeschlossen, kuerzer als KURZ_S, Ertrag hoechstens
    KURZ_WERT und kein Item ab Qualitaet "selten". r wie aus runden(); laufende Runden bleiben immer sichtbar."""
    if r.get("offen"):
        return False
    if (r.get("dauer_s") or 0) >= KURZ_S:
        return False
    if (r.get("wert") or 0) + (r.get("muenzen") or 0) > KURZ_WERT:
        return False
    return not any((i.get("qualitaet") or 0) >= KURZ_QUALITAET for i in r.get("items") or ())


def kurzrunden_zeigen(con):
    """Die gemerkte Wahl: True = alle Runden anzeigen, False = Kurzrunden ausblenden (Vorgabe)."""
    try:
        z = con.execute("SELECT wert FROM meta WHERE schluessel=?", (KURZ_MERKEN,)).fetchone()
    except Exception:
        return False
    return bool(z) and z[0] == "1"


def merke_kurzrunden_zeigen(con, zeigen):
    """Merkt die Wahl "alle anzeigen" (True) oder "Kurzrunden ausblenden" (False)."""
    from ..daten import db as dbm
    with con:
        dbm.meta_setze(con, KURZ_MERKEN, "1" if zeigen else "0")


def _basis(item):
    g = re.match(r"i:(\d+)", item or "")
    return int(g.group(1)) if g else None


def wert(item, menge, u, markt, gebunden=False):
    """Schaetzwert von menge Stueck heute: (kupfer, art, preis je Stueck). art: 'ah' (10. Perzentil des oeffentlichen Stands nach
    Provision), 'tsm' (Normalpreis der Preisdatei nach Provision, wenn es keinen oeffentlichen Preis gibt), 'haendler', 'unbekannt',
    'gebunden' (gebunden und ohne Haendlerpreis: 0). Der Haendlerwert gilt, wenn er hoeher ist. Varianten (Zufallsverzauberung)
    und gebundene Items werden nur mit dem Haendlerwert bewertet: Sie lassen sich nicht am AH verkaufen."""
    m = markt.zeile(item) if markt else None
    haendler = (m["H"] if m else 0) or 0
    d = u.get(_basis(item)) if u else None
    if not haendler and d:
        haendler = d["H"] or 0
    kandidaten = [(haendler * menge, "haendler", haendler)] if haendler else []
    if gebunden:
        return kandidaten[0] if kandidaten else (0, "gebunden", 0)
    if "::" not in item:
        if d and d["p10"]:
            kandidaten.append((rechnen.netto_aus_brutto(d["p10"] * menge), "ah", d["p10"]))
        elif m and m.get("N"):
            kandidaten.append((rechnen.netto_aus_brutto(int(m["N"]) * menge), "tsm", int(m["N"])))
    return max(kandidaten) if kandidaten else (0, "unbekannt", None)


@rechenlauf.gemerkt(kopie=True)
def runden(con, konfig, jetzt):
    """Alle Runden, neueste zuerst, mit Beute und Schaetzwert. Zusammengefuehrte Doppel (gehoert_zu) erscheinen nicht.

    Je Runde: muenzen (= realisiert_muenzen), realisiert_haendler, realisiert_ah, realisiert (die Summe der drei; bis Stufe 2 nur
    Muenzen), verkauft_stueck, offen_stueck und offen_wert (noch nicht verkauft, zum Schaetzwert: Potenzial, kein Gewinn),
    weg_stueck, gebuehren_geschaetzt (nicht in realisiert), weg_plunder_wert (grauer Plunder, der ohne Buchung verschwand: TSM bucht
    Haendlerverkaeufe von Plunder nicht; vermutlich verkauft, deshalb nur geschaetzt und nicht in realisiert), zuordnung_geschaetzt; je Item dieselbe Aufteilung und geschaetzt."""
    try:
        zeilen = con.execute("SELECT * FROM runde WHERE gehoert_zu IS NULL ORDER BY beginn DESC").fetchall()
    except Exception:
        return []
    if not zeilen:
        return []
    markt = lager.Markt(con, konfig)
    m = marktdaten.markt(con, konfig)
    u = marktdaten.uebersicht(con, m) if m else {}
    preisstand = next(iter(u.values()))["zeit"] if u else markt.zeit.get("min")
    item_zeilen = {r["id"]: con.execute("SELECT item, herkunft, menge, erste, letzte FROM runde_item WHERE runde_id=? ORDER BY menge DESC", (r["id"],)).fetchall()
                   for r in zeilen}
    zuordnung, gebunden = rundenerloes.aus_datenbank(con, [(r, item_zeilen[r["id"]]) for r in zeilen], jetzt)
    aus = []
    for r in zeilen:
        items, summe, unbekannt = [], 0, 0
        for z in item_zeilen[r["id"]]:
            mz = markt.zeile(z["item"])
            gb = gebunden.get((r["charakter"], rundenerloes.basis(z["item"])))
            if gb is None:
                gb = bool(mz.get("bop"))                     # nie in einer Aufnahme gesehen: Stammdaten (TSM-Cache), oft unbekannt
            kupfer, art, preis = wert(z["item"], z["menge"], u, markt, gb)
            seitdem = con.execute("SELECT COALESCE(SUM(quantity),0), COALESCE(SUM(price*quantity),0) FROM buchung WHERE art='verkauf' AND source='Auction' AND fehlt_seit IS NULL "
                                  "AND item=? AND time>=?", (z["item"], z["erste"] or r["beginn"])).fetchone()
            name = mz["name"] if mz["name"] != z["item"] else ((u.get(_basis(z["item"])) or {}).get("name") or z["item"])
            v = zuordnung.get((r["id"], z["item"], z["herkunft"])) or dict(haendler_stueck=0, haendler=0, ah_stueck=0, ah=0, weg_stueck=0, gebuehren=0, geschaetzt=False)
            verkauft = v["haendler_stueck"] + v["ah_stueck"]
            offen_stueck = max(0, z["menge"] - verkauft - v["weg_stueck"])
            items.append(dict(item=z["item"], name=name, qualitaet=mz["qualitaet"], textur=mz.get("textur"), menge=z["menge"], herkunft=z["herkunft"], kupfer=kupfer,
                              bewertung=art, preis=preis, erste=z["erste"], letzte=z["letzte"], seitdem_stueck=seitdem[0], seitdem_kupfer=seitdem[1],
                              gebunden=gb, verkauft_stueck=verkauft, haendler_stueck=v["haendler_stueck"], ah_stueck=v["ah_stueck"],
                              realisiert_haendler=v["haendler"], realisiert_ah=v["ah"], realisiert=v["haendler"] + v["ah"], weg_stueck=v["weg_stueck"],
                              offen_stueck=offen_stueck, offen_wert=kupfer * offen_stueck // z["menge"] if z["menge"] else 0,
                              gebuehren_geschaetzt=v["gebuehren"],
                              weg_plunder_wert=v["weg_stueck"] * (mz["H"] or 0) if mz["qualitaet"] == 0 else 0,
                              geschaetzt=bool(v["geschaetzt"]) and (verkauft > 0 or v["weg_stueck"] > 0)))
            summe += kupfer
            unbekannt += 1 if art == "unbekannt" else 0
        items.sort(key=lambda i: -i["kupfer"])
        aktiv = r["aktiv_s"]
        spanne = ((r["ende"] or r["letzte_aktivitaet"] or r["beginn"]) - r["beginn"]) if r["beginn"] else None
        dauer = aktiv if aktiv else spanne
        ohne = summe - (items[0]["kupfer"] if items else 0)
        je_herkunft = {}
        for i in items:
            h = je_herkunft.setdefault(i["herkunft"], dict(stueck=0, kupfer=0))
            h["stueck"] += i["menge"]
            h["kupfer"] += i["kupfer"]
        journal = r["quelle"] == "robshandel"
        muenzen = r["muenzen"] or 0
        haendler = sum(i["realisiert_haendler"] for i in items)
        ah = sum(i["realisiert_ah"] for i in items)
        realisiert = muenzen + haendler + ah
        doppel = [z[0] for z in con.execute("SELECT quelle FROM runde WHERE gehoert_zu=?", (r["id"],))]
        aus.append(dict(id=r["id"], art=r["art"], charakter=r["charakter"], zone=r["zone"], unterzone=r["unterzone"], beginn=r["beginn"], ende=r["ende"], quelle=r["quelle"],
                        aktiv_s=aktiv, spanne_s=spanne, dauer_s=dauer,
                        dauer_art=("aktive Zeit ohne Offline und AFK" if journal else "aktive Angelzeit laut FishFry") if aktiv else "Beginn bis Ende",
                        muenzen=muenzen, realisiert=realisiert, realisiert_muenzen=muenzen, realisiert_haendler=haendler, realisiert_ah=ah,
                        verkauft_stueck=sum(i["verkauft_stueck"] for i in items), offen_stueck=sum(i["offen_stueck"] for i in items),
                        offen_wert=sum(i["offen_wert"] for i in items), weg_stueck=sum(i["weg_stueck"] for i in items),
                        gebuehren_geschaetzt=sum(i["gebuehren_geschaetzt"] for i in items), weg_plunder_wert=sum(i["weg_plunder_wert"] for i in items),
                        zuordnung_geschaetzt=any(i["geschaetzt"] for i in items),
                        nebenfunde=r["nebenfunde"] or 0, unsicher=bool(r["unsicher"]), erste_nr=r["erste_nr"], teilbar_nr=r["teilbar_nr"],
                        offline_s=r["offline_s"] or 0, afk_s=r["afk_s"] or 0, je_herkunft=je_herkunft, auch_in=doppel,
                        realisiert_je_stunde=int(realisiert * 3600 / dauer) if (journal or realisiert) and dauer and dauer >= MIN_DAUER else None,
                        auswuerfe=r["auswuerfe"], faenge=r["faenge"], stueck=r["stueck"], start_durch=r["start_durch"], offen=r["ende"] is None,
                        items=items, wert=summe, unbekannt=unbekannt, preisstand=preisstand,
                        je_stunde=int(summe * 3600 / dauer) if dauer and dauer >= MIN_DAUER else None,
                        teuerster=items[0] if items else None, je_stunde_ohne_teuersten=int(ohne * 3600 / dauer) if dauer and dauer >= MIN_DAUER and items else None))
    return aus


def einmal_gezaehlt(intervalle):
    """Summe der Sekunden ueberlappender Intervalle [(von, bis)], jede Sekunde einmal."""
    summe, ende = 0, None
    for von, bis in sorted((a, b) for a, b in intervalle if a is not None and b is not None and b > a):
        if ende is None or von > ende:
            summe += bis - von
            ende = bis
        elif bis > ende:
            summe += bis - ende
            ende = bis
    return summe


def ausserhalb(con):
    """Was FishFry insgesamt gezaehlt hat gegen das, was in Runden steht: Faenge ohne Runde zeigen, wie viel ohne gestartete Sitzung fehlt."""
    try:
        gesamt = con.execute("SELECT COALESCE(SUM(gefangen),0), COUNT(*) FROM fang_gesamt WHERE quelle='fishfry'").fetchone()
        in_runden = con.execute("SELECT COALESCE(SUM(i.menge),0) FROM runde_item i JOIN runde r ON r.id=i.runde_id WHERE r.quelle='fishfry' AND r.gehoert_zu IS NULL").fetchone()[0]
        zaehler = con.execute("SELECT wert FROM meta WHERE schluessel='fishfry_faenge_gesamt'").fetchone()
    except Exception:
        return None
    return dict(stueck_gesamt=gesamt[0], items=gesamt[1], stueck_in_runden=in_runden, faenge_gesamt=int(zaehler[0]) if zaehler else None)


def ohne_runde(con):
    """Was das Journal ausserhalb jeder Runde aufgezeichnet hat: dict(loot, kupfer, geheim) oder None."""
    import json
    try:
        z = con.execute("SELECT wert FROM meta WHERE schluessel='journal_ohne_runde'").fetchone()
        return json.loads(z[0]) if z else None
    except Exception:
        return None
