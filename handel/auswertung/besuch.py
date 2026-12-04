"""Lohnt sich ein Gang ans Auktionshaus? Plan 9.3. Hier wird nur gelesen und gerechnet.

Bewertet wird je Charakter, weil ein Charakter nur einstellen kann, was er selbst bei sich hat.

  Besuchswert V = Summe ueber die Einstellungen:  p(vq) x (Netto der Einstellung - Menge x Haendlerpreis)
  Aktive Minuten M = Wechsel + Post + Blick ins AH + Zeit je Einstellung
  Der Besuch lohnt, wenn V / M >= Schwelle je Minute und V >= Mindestwert.

Kaeufe und Kandidaten gibt es noch nicht; sie tragen nichts bei. Die Einstellgebuehren aller gezaehlten Posten muessen
zusammen in das Gold passen, das der Charakter bei sich hat (gemeinsames Budget, Plan 7.6). Was nicht passt, wartet.
"""

from . import bestandswahl, lager, rechnen


def gold_je_charakter(con):
    """Letzter genauer Goldstand je Charakter (eigene Erfassung oder Syndicator, sonst TSM; bestandswahl): charakter -> (kupfer, zeit)."""
    return bestandswahl.gold_je_charakter(con)


def lage_je_charakter(con):
    """Was je Charakter in Post und Auktionshaus liegt: charakter -> dict(post, auktionen, aufnahme)."""
    aus = {}
    for z in con.execute("SELECT a.charakter, a.datei_mtime, SUM(b.ort='post') post, SUM(b.ort='auktion') auktionen FROM bestand_aufnahme a "
                         "LEFT JOIN bestand b ON b.aufnahme_id=a.id WHERE a.id IN " + bestandswahl.id_liste(con) + " "
                         "GROUP BY a.id"):
        aus[z["charakter"]] = dict(post=z["post"] or 0, auktionen=z["auktionen"] or 0, aufnahme=z["datei_mtime"])
    return aus


def teile_auf(p, charakter_menge):
    """Die Einstellung eines Postens fuer einen Charakter: so viel, wie er selbst hat, hoechstens die empfohlene Menge."""
    menge = min(p["einstell_menge"], charakter_menge)
    if menge <= 0:
        return None
    netto, d, verloren = rechnen.erwartetes_netto(menge, p["preis"], p["vq"], p["H"], p["laufzeit"])
    chance = rechnen.chance(p["vq"])
    mehr = netto - menge * p["H"]
    return dict(item=p["item"], name=p["name"], qualitaet=p["qualitaet"], menge=menge, preis=p["preis"], laufzeit=p["laufzeit"], netto=netto, gebuehr=d,
                haendler=menge * p["H"], chance=chance, wert=int(round(chance * mehr)), geprueft=p.get("scan") is not None)


def bewerte(con, konfig, jetzt, posten=None, markt=None):
    """Gibt dict(charaktere=[...], bester=..., lohnt=bool, preisstand=..., schwelle=..., mindestwert=...) zurueck.

    Jeder Charakter: name, gold, einstellungen (gezaehlt), wartet (passt nicht ins Gold), wert, minuten, je_minute, lohnt, post, auktionen.
    """
    if posten is None:
        markt, posten = lager.lagerliste(con, konfig, jetzt)
    b = konfig["besuch"]
    gold = gold_je_charakter(con)
    lage = lage_je_charakter(con)
    je = {}
    for p in posten:
        if p["aktion"] != "ah" or p.get("markierung") in ("behalten", "reserviert"):
            continue
        mengen = {}
        for (charakter, ort), n in p["orte"].items():
            mengen[charakter] = mengen.get(charakter, 0) + n
        # Die empfohlene Menge wird nur einmal vergeben: an den Charakter, der am meisten davon hat.
        charakter = max(sorted(mengen), key=lambda c: mengen[c])
        t = teile_auf(p, mengen[charakter])
        if t is not None and t["wert"] > 0:
            je.setdefault(charakter, []).append(t)
    charaktere = []
    for name in sorted(set(je) | set(lage)):
        kasse = gold.get(name, (None, None))[0]
        frei = kasse
        zaehlt, wartet = [], []
        for t in sorted(je.get(name, []), key=lambda t: (-t["wert"], t["name"])):
            if frei is None or t["gebuehr"] <= frei:
                zaehlt.append(t)
                if frei is not None:
                    frei -= t["gebuehr"]
            else:
                wartet.append(t)
        wert = sum(t["wert"] for t in zaehlt)
        minuten = (b["minuten_wechsel"] + b["minuten_post"] + b["minuten_scan"] + b["minuten_je_einstellung"] * len(zaehlt)) if zaehlt else 0.0
        je_minute = int(wert / minuten) if minuten else 0
        l = lage.get(name, dict(post=0, auktionen=0, aufnahme=None))
        charaktere.append(dict(name=name, gold=kasse, gebuehren=sum(t["gebuehr"] for t in zaehlt), einstellungen=zaehlt, wartet=wartet, wert=wert,
                               minuten=minuten, je_minute=je_minute, post=l["post"], auktionen=l["auktionen"], aufnahme=l["aufnahme"],
                               lohnt=bool(zaehlt) and je_minute >= b["schwelle_kupfer_je_minute"] and wert >= b["mindestwert_kupfer"]))
    lohnend = [c for c in charaktere if c["lohnt"]]
    bester = max(lohnend, key=lambda c: c["wert"]) if lohnend else (max(charaktere, key=lambda c: c["wert"]) if charaktere else None)
    return dict(charaktere=charaktere, bester=bester, lohnt=bool(lohnend), preisstand=markt.zeit.get("min") if markt is not None else None,
                schwelle=b["schwelle_kupfer_je_minute"], mindestwert=b["mindestwert_kupfer"])
