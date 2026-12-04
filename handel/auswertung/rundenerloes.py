"""Aktivitaetsjournal, Stufe 2: echte Erloese (Haendler und AH) je Runde und je Fund.

Regel (auch in doku\\Journal.md, Abschnitt "Stufe 2"):
  - Je Charakter und Item stehen alle Stuecke in einer Schlange, aeltestes vorn. Der Loot einer Runde kommt mit seiner Menge
    zum Zeitpunkt des ersten Funds hinten an. Ein Verkauf (TSM-Buchhaltung: Haendler oder AH) nimmt die Stuecke von vorn (FIFO).
    Was dabei aus einer Runde stammt, gehoert dieser Runde, hoechstens so viel, wie sie davon erbeutet hat. Eine Zeitgrenze
    gibt es nicht: Ein Verkauf Wochen spaeter gehoert noch zur Runde, solange ihre Stuecke vorn in der Schlange liegen.
  - Was der Charakter schon besass, steht vor dem Loot in der Schlange und wird zuerst verkauft, ohne Zuordnung. Den Besitz
    liefern die Bestandsaufnahmen (eigene Erfassung oder Syndicator, Verlauf laut bestandswahl; Taschen, Bank, Post, laufende
    Auktionen): Zeigt eine Aufnahme mehr Stuecke, als die
    Schlange hat, kommt der Rest als fremder Bestand hinten an (gekauft, hergestellt, per Post bekommen); zeigt sie weniger,
    sind die vordersten Stuecke weg (verbraucht, verschickt, zerstoert) und werden als "weg" gezaehlt, nicht als verkauft.
    Die erste Aufnahme nach einem Quellenwechsel (wechsel) gleicht die Schlange nur an: Fehlende Stuecke zaehlen dort nicht als
    "weg" (der Unterschied kann an den Quellen liegen), die Zuordnung heisst dann aber geschaetzt.
    Aufnahmen waehrend einer Runde des Charakters zaehlen nicht: Darin steckt nur ein Teil des Loots. AH-Kaeufe stehen sofort
    als fremder Bestand hinten an.
  - Ein Item zaehlt mit seiner Grundform (Varianten mit Zufallsverzauberung gemeinsam). Verkaeufe eines anderen Charakters
    gehoeren nie zu einer Runde; Verkaeufe vor dem ersten Fund auch nicht.
  - AH-Erloese sind netto, wie TSM sie bucht (nach 5 % Provision). Abgelaufene oder abgebrochene Auktionen von Stuecken einer
    Runde kosten die Einstellgebuehr; die Laufzeit kennt die Buchhaltung nicht, gerechnet wird mit 24 Stunden (rechnen.gebuehr).
    Das ist eine Schaetzung und steht getrennt, nicht in "realisiert".
  - "geschaetzt" heisst die Zuordnung eines Funds, wenn die Daten sie nicht eindeutig machen: keine Aufnahme des Charakters
    vor der Runde (der Vorbesitz ist unbekannt), beim Verkauf lagen noch andere Stuecke desselben Items in der Schlange
    (welches Stueck verkauft wurde, entscheidet die Regel, nicht ein Beleg), oder eine Aufnahme hat Stuecke als weg gezaehlt.
    Der klare Fall, gebundener Loot beim Haendler ohne weiteren Bestand, ist belegt.
Alles ist eine reine Funktion der gespeicherten Runden, Buchungen und Aufnahmen: Neu rechnen ergibt dasselbe.
"""

from . import bestandswahl, rechnen


def basis(item):
    """Grundform eines Item-Schluessels ('i:10111::1:12726' -> 'i:10111')."""
    return (item or "").split("::")[0]


def _name(charakter):
    """Charaktername ohne Realm ('Tom Eiche-PvP' -> 'Tom Eiche')."""
    return (charakter or "").rsplit("-", 1)[0] if "-" in (charakter or "") else (charakter or "")


def zuordnen(lose, buchungen, aufnahmen=(), spannen=None, enden=(), haendler=None):
    """Ordnet Verkaeufe den Funden zu (Regel im Modulkopf). Rein gerechnet, ohne Datenbank.

    lose       Funde: dict(runde, charakter, item, herkunft, menge, zeit, beginn); zeit = erster Fund.
    buchungen  dict(id, art 'kauf'|'verkauf', source 'Vendor'|'Auction', player, item, quantity, price (je Stueck, AH netto), time).
    aufnahmen  dict(charakter, zeit, bestand{grundform: menge}, wechsel optional) aus bestandswahl.verlauf, je Charakter vollstaendig.
    spannen    charakter -> [(beginn, ende)] der Runden; Aufnahmen darin zaehlen nicht.
    enden      abgelaufene oder abgebrochene Auktionen: dict(player, item, quantity, time).
    haendler   grundform -> Haendlerpreis je Stueck (fuer die geschaetzte Einstellgebuehr).
    Gibt (runde, item, herkunft) -> dict(haendler_stueck, haendler, ah_stueck, ah, weg_stueck, gebuehren, geschaetzt) zurueck."""
    spannen = spannen or {}
    haendler = haendler or {}
    aus = {}
    paare = {}
    for l in lose:
        paare.setdefault((l["charakter"], basis(l["item"])), []).append(l)
    vorher_bekannt = {}
    for a in aufnahmen:
        vorher_bekannt.setdefault(_name(a["charakter"]), []).append(a["zeit"])
    for (charakter, b), eigene in paare.items():
        ereignisse = []
        for a in aufnahmen:
            if _name(a["charakter"]) != charakter:
                continue
            if any(von <= a["zeit"] <= (bis if bis is not None else float("inf")) for von, bis in spannen.get(charakter, ())):
                continue
            ereignisse.append((a["zeit"], 0, 0, "aufnahme", (a["bestand"].get(b, 0), bool(a.get("wechsel")))))
        for l in sorted(eigene, key=lambda l: (l["zeit"] or 0, l["runde"], l["item"], l["herkunft"])):
            ereignisse.append((l["zeit"] or 0, 2, 0, "los", l))
        for z in buchungen:
            if z["player"] != charakter or basis(z["item"]) != b:
                continue
            if z["art"] == "kauf":
                ereignisse.append((z["time"], 1, z["id"], "kauf", z["quantity"]))
            elif z["art"] == "verkauf" and z["source"] in ("Vendor", "Auction"):
                ereignisse.append((z["time"], 3, z["id"], "verkauf", z))
        for i, z in enumerate(enden):
            if z["player"] == charakter and basis(z["item"]) == b:
                ereignisse.append((z["time"], 4, i, "ende", z["quantity"]))
        ereignisse.sort(key=lambda x: x[:3])
        schlange = []          # [rest, schluessel oder None (fremd)]
        for zeit, _, _, art, x in ereignisse:
            if art == "aufnahme":
                x, wechsel = x
                summe = sum(s[0] for s in schlange)
                if x > summe:
                    schlange.append([x - summe, None])
                elif x < summe:
                    weg = summe - x
                    for s in schlange:
                        n = min(weg, s[0])
                        if n and s[1] is not None:
                            d = aus[s[1]]
                            if not wechsel:                   # beim Quellenwechsel ist ein Unterschied kein Abgang
                                d["weg_stueck"] += n
                            d["geschaetzt"] = True
                        s[0] -= n
                        weg -= n
                        if not weg:
                            break
                    schlange = [s for s in schlange if s[0] > 0]
            elif art == "kauf":
                schlange.append([x, None])
            elif art == "los":
                k = (x["runde"], x["item"], x["herkunft"])
                aus[k] = dict(haendler_stueck=0, haendler=0, ah_stueck=0, ah=0, weg_stueck=0, gebuehren=0,
                              geschaetzt=not any(t < x["beginn"] for t in vorher_bekannt.get(charakter, ())))
                schlange.append([x["menge"], k])
            elif art == "verkauf":
                rest = x["quantity"]
                andere = sum(1 for s in schlange if s[0] > 0) > 1
                for s in schlange:
                    n = min(rest, s[0])
                    if n and s[1] is not None:
                        d = aus[s[1]]
                        feld = "haendler" if x["source"] == "Vendor" else "ah"
                        d[feld + "_stueck"] += n
                        d[feld] += n * x["price"]
                        if andere:
                            d["geschaetzt"] = True
                    s[0] -= n
                    rest -= n
                    if not rest:
                        break
                schlange = [s for s in schlange if s[0] > 0]
            elif art == "ende":
                rest = x                                      # die Stuecke kommen zurueck; nur die Gebuehr ist weg
                for s in schlange:
                    n = min(rest, s[0])
                    if n and s[1] is not None:
                        aus[s[1]]["gebuehren"] += rechnen.gebuehr(haendler.get(b, 0), n, 24)
                    rest -= n
                    if not rest:
                        break
    return aus


def gebunden_aus(aufnahmen_zeilen):
    """(charakter, grundform) -> True/False aus der neuesten Aufnahme, die das Item enthaelt. Gebunden nur, wenn dort alle
    Stapel gebunden sind. aufnahmen_zeilen: (aufnahme_id, charakter, item, gebunden)."""
    neueste = {}
    for aid, charakter, item, gb in aufnahmen_zeilen:
        k = (_name(charakter), basis(item))
        alt = neueste.get(k)
        if alt is None or aid > alt[0]:
            neueste[k] = [aid, bool(gb)]
        elif aid == alt[0]:
            alt[1] = alt[1] and bool(gb)
    return {k: v[1] for k, v in neueste.items()}


def aus_datenbank(con, runden, jetzt):
    """Liest Buchungen, Aufnahmen und Auktionsenden fuer die Funde der Runden und ordnet zu.
    runden: Zeilen der Tabelle runde (id, charakter, beginn, ende, letzte_aktivitaet), items je Runde: dict id -> [runde_item-Zeilen].
    Gibt (zuordnung, gebunden) zurueck; gebunden: (charakter, grundform) -> bool aus den Bestandsaufnahmen."""
    lose, spannen = [], {}
    for r, items in runden:
        spannen.setdefault(r["charakter"], []).append((r["beginn"], r["ende"] if r["ende"] is not None else jetzt))
        for z in items:
            lose.append(dict(runde=r["id"], charakter=r["charakter"], item=z["item"], herkunft=z["herkunft"], menge=z["menge"],
                             zeit=z["erste"] if z["erste"] is not None else r["beginn"], beginn=r["beginn"]))
    if not lose:
        return {}, {}
    grund = {basis(l["item"]) for l in lose}
    namen = {l["charakter"] for l in lose}
    buchungen = [dict(z) for z in con.execute("SELECT id, art, source, player, item, quantity, price, time FROM buchung WHERE fehlt_seit IS NULL ORDER BY time, id")
                 if z["player"] in namen and basis(z["item"]) in grund]
    try:
        enden = [dict(z) for z in con.execute("SELECT player, item, quantity, time FROM auktion_ende WHERE fehlt_seit IS NULL ORDER BY time, id")
                 if z["player"] in namen and basis(z["item"]) in grund]
    except Exception:
        enden = []
    aufnahmen, zeilen = {}, []
    for a in bestandswahl.verlauf(con):
        if _name(a["schluessel"]) in namen:
            aufnahmen[a["id"]] = dict(charakter=a["schluessel"], zeit=a["datei_mtime"], bestand={}, wechsel=a["wechsel"])
    if aufnahmen:
        for z in con.execute("SELECT b.aufnahme_id, b.item, b.menge, b.gebunden FROM bestand b JOIN bestand_aufnahme a ON a.id=b.aufnahme_id WHERE a.quelle IN ('eigen','syndicator')"):
            a = aufnahmen.get(z["aufnahme_id"])
            g = basis(z["item"])
            if a is None or g not in grund:
                continue
            a["bestand"][g] = a["bestand"].get(g, 0) + z["menge"]
            zeilen.append((z["aufnahme_id"], a["charakter"], g, z["gebunden"]))
    haendler = {}
    for z in con.execute("SELECT s.schluessel, i.vendor_sell FROM item i JOIN item_schluessel s ON s.nr=i.item_nr"):
        if z[0] in grund:
            haendler[z[0]] = z[1] or 0
    zuordnung = zuordnen(lose, buchungen, list(aufnahmen.values()), spannen, enden, haendler)
    return zuordnung, gebunden_aus(zeilen)
