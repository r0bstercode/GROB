"""Was passt in 5, 15 oder 30 Minuten? Dritter Ausbau aus Review 2. Hier wird nur gelesen und gerechnet.

Bausteine ("Bloecke"), jeder mit Minuten und Gold:

  ah          je Charakter ein Gang ans Auktionshaus: Sockel (Wechsel, Post, Blick ins AH) plus Zeit je Posten.
              Gold = erwartetes Mehr gegenueber dem Haendler, nach Verkaufschance (wie auf der Seite "Besuch").
  verarbeiten je lohnendem Rezept: Herstellungen x Sekunden, danach das Produkt einstellen.
              Gold = Mehr gegenueber dem Direktverkauf der Zutaten (wie auf der Seite "Herstellen").
  haendler    ein Gang zum Haendler mit allen Posten, die dorthin gehoeren. Gold = sicherer Erloes.

Die drei Goldgroessen messen gegen verschiedene Alternativen. Die Reihenfolge nach Gold je Minute ist darum eine Faustregel.
Alle Zeiten sind Schaetzwerte aus einstellungen.toml, [besuch]. Gekauft wird nichts; Angeln, Mining und Flipping kennt
diese Rechnung nicht.
"""

import math

BUDGETS = (5, 15, 30)


def bloecke(konfig, b, posten, rezepte):
    """Alle Bausteine aus der Besuchsbewertung b, der Lagerliste und den Rezepten."""
    k = konfig["besuch"]
    sockel = k["minuten_wechsel"] + k["minuten_post"] + k["minuten_scan"]
    je = k["minuten_je_einstellung"]
    aus = []
    # Eine lohnende Verarbeitung geht dem Rohverkauf ihrer Zutaten vor (wie lager.aktionen), aber nur, wenn sie auch je Minute
    # ueber der Schwelle liegt. Sonst bleiben ihre Zutaten im Gang ans AH.
    vorrang = set()
    for r in rezepte:
        if r["lohnt"] and r["vorteil"] > 0:
            minuten = r["mal"] * k["sekunden_je_herstellung"] / 60.0 + je
            if minuten > 0 and r["vorteil"] / minuten >= k["schwelle_kupfer_je_minute"]:
                vorrang.update(t["item"] for t in r["teile"] if "haendler" in t)
            aus.append(dict(art="verarbeiten", minuten=minuten, wert=r["vorteil"], rezept=r["rezept"], beruf=r["beruf"], mal=r["mal"], stueck=r["stueck"],
                            produkt=r["produkt"]["name"], item=r["produkt"]["item"], kann=list(r.get("kann") or [])))
    for c in b["charaktere"]:
        teile = [t for t in c["einstellungen"] if t["item"] not in vorrang and t["wert"] > 0]
        if teile:
            aus.append(dict(art="ah", charakter=c["name"], sockel=sockel, je=je, teile=sorted(teile, key=lambda t: (-t["wert"], t["name"]))))
    haendler = [p for p in posten if p["aktion"] == "haendler" and p.get("markierung") not in ("behalten", "reserviert") and p["item"] not in vorrang and (p.get("haendler") or 0) > 0]
    if haendler:
        aus.append(dict(art="haendler", minuten=k["minuten_haendler"], wert=sum(p["haendler"] for p in haendler),
                        teile=sorted(haendler, key=lambda p: (-p["haendler"], p["name"]))))
    return aus


def _angebot(block, rest):
    """Was der Baustein in 'rest' Minuten bringt: (wert, minuten, schritt) oder None."""
    if block["art"] == "ah":
        if block["je"] <= 0:
            n = len(block["teile"]) if rest >= block["sockel"] else 0
        else:
            n = min(len(block["teile"]), int(math.floor((rest - block["sockel"]) / block["je"] + 1e-9)))
        if n <= 0:
            return None
        teile = block["teile"][:n]
        minuten = block["sockel"] + block["je"] * n
        return sum(t["wert"] for t in teile), minuten, dict(block, teile=teile, alle=len(block["teile"]))
    if block["minuten"] > rest + 1e-9:
        return None
    return block["wert"], block["minuten"], dict(block)


def plan(alle, minuten, schwelle=0):
    """Fuellt 'minuten' der Reihe nach mit dem Baustein, der je Minute am meisten bringt.

    Ein Baustein unter der Schwelle (Kupfer je Minute) bleibt draussen. Gibt dict(minuten, schritte, gebraucht, wert, je_minute, draussen) zurueck;
    jeder Schritt traegt minuten, wert, je_minute und die Felder seines Bausteins.
    """
    rest = float(minuten)
    offen = list(alle)
    schritte = []
    while offen:
        beste = None
        for block in offen:
            a = _angebot(block, rest)
            if a is None or a[1] <= 0:
                continue
            rate = a[0] / a[1]
            if rate < schwelle:
                continue
            if beste is None or (rate, a[0]) > (beste[0], beste[1][0]):
                beste = (rate, a, block)
        if beste is None:
            break
        rate, (wert, zeit, schritt), block = beste
        schritt.update(minuten=zeit, wert=wert, je_minute=int(rate))
        schritte.append(schritt)
        rest -= zeit
        offen.remove(block)
    gebraucht = sum(s["minuten"] for s in schritte)
    wert = sum(s["wert"] for s in schritte)
    draussen = []
    for block in offen:
        voll = _angebot(block, 10 ** 6)
        if voll is None:
            continue
        if voll[1] > 0 and voll[0] / voll[1] < schwelle:
            grund = "unter der Schwelle"
        else:
            grund = "passt nicht mehr in die Zeit"
        draussen.append(dict(block, wert=voll[0], minuten=voll[1], grund=grund))
    for s in schritte:
        if s["art"] == "ah" and len(s["teile"]) < s["alle"]:
            draussen.append(dict(art="ah", charakter=s["charakter"], wert=None, minuten=None, grund="%d weitere Posten passen nicht mehr in die Zeit" % (s["alle"] - len(s["teile"]))))
    return dict(minuten=minuten, schritte=schritte, gebraucht=gebraucht, wert=wert, je_minute=int(wert / gebraucht) if gebraucht else 0, draussen=draussen)


AKTION_DER_ART = {"ah": "einstellen", "verarbeiten": "herstellen", "haendler": "haendler"}


def zuordnung(p):
    """Die Schritte eines Plans als Zeilen der gemeinsamen Empfehlungen (UX3, Filter "Zeit" der Arbeitsansicht Handeln):
    {(aktion, item, charakter_kurz oder None): schritt_nr}. Einstellen gehoert zu einem Charakter, Haendler und Herstellen nicht."""
    aus = {}
    for nr, s in enumerate(p["schritte"], 1):
        aktion = AKTION_DER_ART[s["art"]]
        if s["art"] == "verarbeiten":
            aus.setdefault((aktion, s["item"], None), nr)
            continue
        wer = s["charakter"].split("-")[0] if s["art"] == "ah" else None
        for t in s["teile"]:
            aus.setdefault((aktion, t["item"], wer), nr)
    return aus


def alle_plaene(konfig, b, posten, rezepte):
    """Die drei Plaene fuer 5, 15 und 30 Minuten."""
    bausteine = bloecke(konfig, b, posten, rezepte)
    schwelle = konfig["besuch"]["schwelle_kupfer_je_minute"]
    return [plan(bausteine, m, schwelle) for m in BUDGETS], bausteine
