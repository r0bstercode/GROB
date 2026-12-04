"""Zielmodus "Was brauche ich dafür?" (doku\\Profile-Listen-Plan-2026-11-30.md, Stufe Z: Herstellen und Verkaufen).

  herstellen  "20 x Flask of the Titans": ein Rezept aus allen Rezepten (rezept_alle, dazu die eigenen aus rezept), der Zutatenbedarf
              minus freiem, erreichbarem Bestand (listen.frei_fuer: was andere Listen zuruecklegen, bleibt liegen), die Kosten des
              Rests ueber die Preisstufen des Orderbuchs (lager.einkauf, wie chargen.plan) und daneben der Kauf des Fertigprodukts.
              Kann kein eigener Charakter das Rezept, steht das im Ergebnis, mit den Charakteren, die den Beruf haben.
              Eine Zutat, die ein eigener Charakter selbst herstellen kann, ist eine Option (selbst); Standard ist kaufen.
  verkaufen   herstellen wie oben, dazu der Verkaufsplan: erwarteter Erloes nach Provision und verlorenen Einstellgebuehren
              (rechnen.erwartetes_netto, dieselbe Rechnung wie chargen.plan), wie viele je Einstellung und je Tag der Markt aufnimmt
              (regionale Tageszahl, sonst eigene Verkaeufe; immer als Schaetzung gekennzeichnet) und die Gewinnschwelle je Stueck.
  speichere   das Ergebnis als Wagen mit Zweck produktion: eigenstaendiger Zusatzbedarf, listen.bedarf addiert ihn zum Vorrat. Die
              Menge einer Zeile ist nur die Fehlmenge (gekauft wird nur sie); der eingeplante eigene Bestand steht daneben in aus_lager
              und wird ebenso reserviert, damit ein zweiter Auftrag mit derselben Zutat ihn nicht noch einmal als frei sieht
              (Gesamtreview, gemeinsame Zutaten). Eine Zutat ganz aus dem Lager bekommt eine Zeile mit Menge 0 und aus_lager.
              Beim Verkaufen traegt eine Zeile des Produkts (Menge 0, reserviert nichts) den Verkaufsplan als Notiz.

Vorrat halten, Wunsch und "Klasse fuer N Raids" sind nur Wege in die bestehenden Ablaeufe (listenseiten). Berufsleveln rechnet
berufleveln.py (Ziel-Art beruf).
Nichts hier kauft oder stellt ein.
"""

import math

from . import chargen, investition, lager, listen, rechnen

ARTEN = ("herstellen", "verkaufen", "vorrat", "wunsch", "klasse", "beruf")
ART_WORT = {"herstellen": "Herstellen", "verkaufen": "Herstellen und verkaufen", "vorrat": "Vorrat halten", "wunsch": "Wunsch beobachten",
            "klasse": "Klasse für N Raids", "beruf": "Beruf leveln"}
TIEFE = 2                     # so viele Stufen selbst hergestellter Zutaten hoechstens (Barren aus Erz, daraus das Produkt)
HOECHSTENS = 10000            # Stueck je Ziel


def rezepte(con, produkt):
    """Alle Rezepte fuer ein Produkt: [dict(zauber, beruf, name, ausbeute, fertigkeit, kann[Charaktere], bekannt)]. bekannt: ein eigener
    Charakter kann es (rezept_kann oder Tabelle rezept, die aus den eigenen Berufsfenstern kommt). Bekannte zuerst."""
    aus = {}
    for r in con.execute("SELECT zauber, beruf, name, ausbeute, fertigkeit FROM rezept_alle WHERE produkt=? ORDER BY zauber", (produkt,)):
        aus[r["zauber"]] = dict(zauber=r["zauber"], beruf=r["beruf"], name=r["name"], ausbeute=max(1, r["ausbeute"] or 1), fertigkeit=r["fertigkeit"], eigen=False)
    for r in con.execute("SELECT zauber, beruf, name, ausbeute FROM rezept WHERE produkt=? ORDER BY zauber", (produkt,)):
        d = aus.setdefault(r["zauber"], dict(zauber=r["zauber"], beruf=r["beruf"], name=r["name"], ausbeute=max(1, r["ausbeute"] or 1), fertigkeit=None))
        d["eigen"] = True
    for d in aus.values():
        # rezept_kann nennt den Charakter wie FojjiCore ("Tom--00B1C2D3"); gezeigt wird der Name davor
        d["kann"] = sorted({str(z[0]).split("--", 1)[0] for z in con.execute("SELECT charakter FROM rezept_kann WHERE zauber=?", (d["zauber"],))})
        eigen = d.pop("eigen")
        d["bekannt"] = bool(d["kann"]) or eigen
    return sorted(aus.values(), key=lambda d: (not d["bekannt"], d["zauber"]))


def zutaten(con, zauber):
    """[(item, menge je Herstellung)]: aus rezept_zutat (eigene Berufsfenster), sonst aus rezept_alle_zutat."""
    zz = con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=? ORDER BY item", (zauber,)).fetchall()
    if not zz:
        zz = con.execute("SELECT item, menge FROM rezept_alle_zutat WHERE zauber=? ORDER BY item", (zauber,)).fetchall()
    return [(z[0], z[1]) for z in zz if z[1] and z[1] > 0]


def lernbar(con, beruf, fertigkeit=None):
    """Eigene Charaktere mit diesem Beruf: [dict(charakter, rang, max, reicht)]; reicht: Rang mindestens die Fertigkeit des Rezepts
    (None, wenn eins von beiden unbekannt ist). Hoechster Rang zuerst."""
    from ..sammler import charaktere
    aus = []
    for c in charaktere.sicht(con):
        for name, (rang, max_) in c["berufe"].items():
            if str(name).lower() == str(beruf or "").lower():
                aus.append(dict(charakter=c["schluessel"], rang=rang, max=max_, reicht=(rang >= fertigkeit) if rang is not None and fertigkeit else None))
    return sorted(aus, key=lambda x: -(x["rang"] or 0))


def eigenes_rezept(con, item):
    """Das erste Rezept fuer item, das ein eigener Charakter kann, oder None."""
    return next((r for r in rezepte(con, item) if r["bekannt"]), None)


def kauf(con, markt, item, menge, jetzt):
    """lager.einkauf mit den Daten von heute; dazu wort: gemessen (Orderbuch geprueft), geschaetzt (Mindestpreis), Händler, keine Daten."""
    m = markt.zeile(item)
    scan = lager.neuester_scan(con, item, jetzt)
    k = lager.einkauf(menge, m["HE"], scan["zeilen"] if scan else None, m["min"])
    if k["rest"]:
        k["wort"] = "kein Angebot" if scan else "keine Daten"
    elif k["geschaetzt"]:
        k["wort"] = "geschätzt"
    elif set(k["quellen"]) == {"Händler"}:
        k["wort"] = "Händler"
    else:
        k["wort"] = "gemessen" if k["menge"] else "–"
    return k


def _geld(kupfer):
    """Betrag nach der Geldregel (handel\\geld.py, wie Seite und Spiel): "893g 48s", "17s 61c"; ohne Betrag "–"."""
    from handel import geld
    return geld.text(kupfer)


def herstellen(con, konfig, markt, produkt, stueck, jetzt, zauber=None, selbst=(), besitzer="account", kaufe=None, verbraucht=None):
    """Das Ziel "stueck x produkt herstellen". zauber: ein bestimmtes Rezept (sonst das erste bekannte, sonst das erste ueberhaupt).
    selbst: Zutaten, die ein eigener Charakter selbst herstellen soll, statt sie zu kaufen. besitzer: wessen Bestand zaehlt.
    kaufe: wie kauf (con, markt, item, menge, jetzt); herstellweg gibt die Preisstufen des Einkaufszettels mit (S10). Standard: kauf.
    verbraucht: {item: Stueck}, die andere Herstell-Aufgaben desselben Laufs schon aus dem freien Lager nehmen (herstellweg); sie
    zaehlen hier nicht mehr als frei. Standard: nichts.

    Gibt dict zurueck: art, produkt, name, stueck, rezept, rezepte, herstellungen, teile (flach, Unterstufen gleich nach ihrer
    Zutat; je Teil item, name, bedarf, eigen, fehlt, ebene, fuer, weg, kauf, alternativ, herstellbar), wagen (je Item bedarf, eigen,
    fehlt, nur was gekauft werden muss), zukauf, ohne_angebot, geschaetzt, alternativ, kosten, fertig (Kauf des Fertigprodukts),
    fertig_billiger, hinweise, lernbar."""
    stueck = max(1, min(int(stueck), HOECHSTENS))
    kaufe = kaufe or kauf
    mp = markt.zeile(produkt)
    rr = rezepte(con, produkt)
    r = next((x for x in rr if x["zauber"] == zauber), None) if zauber else None
    r = r or (rr[0] if rr else None)
    aus = dict(art="herstellen", produkt=produkt, name=mp["name"], stueck=stueck, rezept=r, rezepte=rr, herstellungen=0, teile=[], wagen=[], zukauf=0,
               ohne_angebot=0, geschaetzt=0, alternativ=0, kosten=None, fertig=kaufe(con, markt, produkt, stueck, jetzt), fertig_billiger=False,
               hinweise=[], lernbar=[], besitzer=besitzer, preisstand=markt.zeit.get("min"))
    if r is None:
        aus["hinweise"].append("Für %s kennt das Programm kein Rezept. Es lässt sich nur kaufen." % mp["name"])
        return aus
    if not r["bekannt"]:
        aus["lernbar"] = ll = lernbar(con, r["beruf"], r["fertigkeit"])
        braucht = (" (braucht %d)" % r["fertigkeit"]) if r["fertigkeit"] else ""
        if ll:
            wer = ", ".join("%s mit %s %s" % (x["charakter"], r["beruf"], x["rang"] if x["rang"] is not None else "?") for x in ll[:3])
            aus["hinweise"].append("Kein eigener Charakter kann %s. Lernen könnte es: %s%s. Bis dahin muss das Rezept gelernt oder das Fertigprodukt gekauft werden."
                                   % (r["name"], wer, braucht))
        else:
            aus["hinweise"].append("Kein eigener Charakter kann %s, und keiner hat %s%s. Das Fertigprodukt muss gekauft werden." % (r["name"], r["beruf"], braucht))
    mal = -(-stueck // r["ausbeute"])
    aus["herstellungen"] = mal
    bd = listen.bedarf(con, konfig, jetzt)
    frei_cache = {}

    def frei(item):
        if item not in frei_cache:
            frei_cache[item] = max(0, listen.frei_fuer(con, konfig, {item}, besitzer, jetzt, bd)[item]["frei"] - (verbraucht or {}).get(item, 0))
        return frei_cache[item]
    rest_frei = {}
    selbst = set(selbst or ())

    def teil(item, bedarf, ebene, fuer, kette):
        mz = markt.zeile(item)
        if item not in rest_frei:
            rest_frei[item] = frei(item)
        eigen = min(bedarf, rest_frei[item])
        rest_frei[item] -= eigen
        t = dict(item=item, name=mz["name"], bedarf=bedarf, eigen=eigen, fehlt=bedarf - eigen, ebene=ebene, fuer=fuer, weg="kaufen", kauf=None, alternativ=0,
                 herstellbar=None, herstellungen=0)
        if eigen:
            t["alternativ"] = lager.bester_direkterloes(mz, eigen)[0]
        h = eigenes_rezept(con, item) if ebene < TIEFE and item not in kette else None
        t["herstellbar"] = h
        aus["teile"].append(t)
        if t["fehlt"] and h and item in selbst:
            t["weg"] = "herstellen"
            t["herstellungen"] = n = -(-t["fehlt"] // h["ausbeute"])
            for zi, zm in zutaten(con, h["zauber"]):
                teil(zi, n * zm, ebene + 1, item, kette | {item})
        elif t["fehlt"]:
            t["kauf"] = kaufe(con, markt, item, t["fehlt"], jetzt)
        return t
    for zi, zm in zutaten(con, r["zauber"]):
        teil(zi, mal * zm, 0, produkt, {produkt})
    if not aus["teile"]:
        aus["hinweise"].append("Zu %s sind keine Zutaten bekannt." % r["name"])
    wagen = {}
    for t in aus["teile"]:
        aus["alternativ"] += t["alternativ"]
        if t["kauf"] is not None:
            aus["zukauf"] += t["kauf"]["kupfer"]
            aus["geschaetzt"] += t["kauf"]["geschaetzt"]
            aus["ohne_angebot"] += 1 if t["kauf"]["rest"] else 0
        if t["weg"] == "kaufen":
            w = wagen.setdefault(t["item"], dict(item=t["item"], name=t["name"], bedarf=0, eigen=0, fehlt=0))
            for f in ("bedarf", "eigen", "fehlt"):
                w[f] += t[f]
    aus["wagen"] = list(wagen.values())
    if not aus["ohne_angebot"]:
        aus["kosten"] = aus["zukauf"] + aus["alternativ"]
        f = aus["fertig"]
        if f["rest"] == 0 and f["kupfer"] > 0 and f["kupfer"] < aus["kosten"]:
            aus["fertig_billiger"] = True
            aus["hinweise"].append("Fertig kaufen ist billiger: %s statt %s (Zutaten kaufen plus Wert der eigenen Zutaten)%s." % (
                _geld(f["kupfer"]), _geld(aus["kosten"]), ", Preis geschätzt" if f["geschaetzt"] else ""))
    else:
        aus["hinweise"].append("Für %d Zutat%s gibt es nicht genug Angebot; die Kosten sind unvollständig." % (
            aus["ohne_angebot"], "" if aus["ohne_angebot"] == 1 else "en"))
    for t in aus["teile"]:
        if t["herstellbar"] and t["weg"] == "kaufen" and t["fehlt"] and t["ebene"] < TIEFE:
            aus["hinweise"].append("%s kann %s selbst herstellen (%s); gerechnet ist Kaufen." % (
                ", ".join(t["herstellbar"]["kann"]) or "ein eigener Charakter", t["name"], t["herstellbar"]["name"]))
    return aus


def verkaufen(con, konfig, markt, produkt, stueck, jetzt, **kw):
    """Das Ziel "stueck x produkt herstellen und verkaufen": herstellen() und dazu verkauf = dict(preis, netto, spanne, gebuehr, verloren,
    je_einstellung, je_tag, tage, je_tag_quelle, eigen (Absatz), gewinn, schwelle, geschaetzt[...]) oder verkauf = None ohne Preisdaten."""
    aus = herstellen(con, konfig, markt, produkt, stueck, jetzt, **kw)
    aus["art"] = "verkaufen"
    stueck = aus["stueck"]
    m = markt.zeile(produkt)
    eigen = chargen.absatz(con, konfig["markt"]["tsm_realm"], produkt)
    v = dict(N=m["N"], vq=m["vq"], vpt=m["vpt"], preis=None, netto=None, spanne=None, gebuehr=None, verloren=None, je_einstellung=None, je_tag=None,
             je_tag_quelle=None, tage=None, eigen=eigen, gewinn=None, schwelle=None, geschaetzt=[])
    aus["verkauf"] = v
    if not m["N"] or m["vq"] is None:
        aus["hinweise"].append("Für %s fehlen Preis oder Verkaufsquote in der Preisdatei. Erst am AH prüfen." % m["name"])
        return aus
    v["preis"] = int(m["N"] * rechnen.S_MITTEL)
    v["netto"], v["gebuehr"], v["verloren"] = rechnen.erwartetes_netto(stueck, m["N"] * rechnen.S_MITTEL, m["vq"], m["H"], 24)
    v["spanne"] = tuple(rechnen.erwartetes_netto(stueck, m["N"] * s, m["vq"], m["H"], 24)[0] for s in (rechnen.S_NIEDRIG, rechnen.S_HOCH))
    # Wie viel der Markt aufnimmt: je Einstellung hoechstens ein Viertel der regionalen Tageszahl (wie lager.bewerte_posten); je Tag
    # aus eigenen Verkaeufen, wenn es genug gibt, sonst eine 24-Stunden-Einstellung am Tag mal Verkaufschance. Beides geschaetzt.
    if m["vpt"]:
        v["je_einstellung"] = max(1, min(stueck, int(m["vpt"] * lager.ANTEIL_TAGESMENGE)))
        v["geschaetzt"].append("je Einstellung: ein Viertel der regionalen Verkäufe je Tag (%s)" % ("%.1f" % m["vpt"]).replace(".", ","))
    if eigen["stueck"] >= chargen.MIN_VERKAEUFE and eigen["je_woche"] > 0:
        v["je_tag"], v["je_tag_quelle"] = eigen["je_woche"] / 7, "eigene Verkäufe"
    elif v["je_einstellung"]:
        v["je_tag"], v["je_tag_quelle"] = v["je_einstellung"] * rechnen.chance(m["vq"]), "eine Einstellung am Tag mal Verkaufschance"
    if v["je_tag"]:
        v["tage"] = math.ceil(stueck / v["je_tag"])
        v["geschaetzt"].append("je Tag: %s" % v["je_tag_quelle"])
    if aus["kosten"] is not None:
        v["gewinn"] = v["netto"] - aus["kosten"]
        # Gewinnschwelle: der Stueckpreis, bei dem nach 5 % Provision Einstand und erwartete verlorene Gebuehren gedeckt sind
        v["schwelle"] = investition.mindestpreis(-(-(aus["kosten"] + v["verloren"]) // stueck))
        if v["gewinn"] <= 0:
            aus["hinweise"].append("Beim üblichen Preis bleibt nichts übrig: Verkaufspreis müsste mindestens %s je Stück sein." % _geld(v["schwelle"]))
    return aus


def rechne(con, konfig, markt, art, produkt, stueck, jetzt, **kw):
    if art == "verkaufen":
        return verkaufen(con, konfig, markt, produkt, stueck, jetzt, **kw)
    return herstellen(con, konfig, markt, produkt, stueck, jetzt, **kw)


def notiz(erg):
    """Der Verkaufsplan in einem Satz (Notiz am Produkt im Wagen)."""
    v = erg.get("verkauf") or {}
    teile = ["Verkaufsplan %d Stück" % erg["stueck"]]
    if v.get("preis"):
        teile.append("üblicher Preis %s" % _geld(v["preis"]))
    if v.get("schwelle"):
        teile.append("nicht unter %s" % _geld(v["schwelle"]))
    if v.get("je_einstellung"):
        teile.append("je Einstellung %d (geschätzt)" % v["je_einstellung"])
    if v.get("tage"):
        teile.append("etwa %d Tag%s" % (v["tage"], "" if v["tage"] == 1 else "e"))
    return ", ".join(teile)[:200]


def eigen_je_item(erg):
    """Eingeplanter eigener Bestand je Zutat (Summe von eigen ueber alle Teile, auch Unterstufen): {item: Stueck}."""
    aus = {}
    for t in erg.get("teile") or []:
        if t.get("eigen"):
            aus[t["item"]] = aus.get(t["item"], 0) + t["eigen"]
    return aus


def speichere(con, erg, zeilen, jetzt, name=None, frist=None):
    """Speichert ein Ziel als Wagen mit Zweck produktion. zeilen: [dict(item, menge, kauflimit, weg, aus_lager)] (die Fehlmengen, wie
    im Formular bearbeitet; aus_lager fehlt: der eigene Bestand aus erg). Eine Zeile mit Menge 0 bleibt nur, wenn sie eigenen Bestand
    reserviert. Beim Verkaufen kommt eine Zeile des Produkts mit Menge 0 und dem Plan als Notiz dazu. Gibt die Nummer der Liste
    zurueck. Loest ValueError aus, wenn weder etwas zu kaufen noch zu reservieren ist und es kein Verkaufsplan ist."""
    eigen = eigen_je_item(erg)
    rows = []
    for z in zeilen:
        z = dict(z, aus_lager=max(0, int(z["aus_lager"] if z.get("aus_lager") is not None else eigen.get(z["item"], 0))))
        if (z.get("menge") or 0) > 0 or z["aus_lager"] > 0:
            rows.append(z)
    # Selbst hergestellte Zwischenstufen stehen nicht im Formular (nur Kaufzeilen); ihr eigener Bestand wird trotzdem reserviert.
    im_formular = {w["item"] for w in erg.get("wagen") or []} | {z["item"] for z in zeilen}
    for item, n in sorted(eigen.items()):
        if item not in im_formular and n > 0:
            rows.append(dict(item=item, menge=0, aus_lager=n, weg="herstellen"))
    if not rows and erg["art"] != "verkaufen":
        raise ValueError("Nichts zu kaufen: Alle Zutaten liegen frei im Lager")
    wort = "Verkaufen" if erg["art"] == "verkaufen" else "Herstellen"
    name = " ".join(str(name or "").split())[:60] or "%s %d× %s" % (wort, erg["stueck"], erg["name"])
    herkunft = "ziel:%s:%s:%d" % (erg["art"], erg["produkt"], erg["stueck"])
    if (erg.get("rezept") or {}).get("zauber"):
        herkunft += ";rezept:%d" % erg["rezept"]["zauber"]          # so findet die Empfehlung das Produkt ("Fertig billiger")
    lid = listen.lege_liste_an(con, "wagen", name, jetzt, besitzer=erg.get("besitzer") or "account", zweck="produktion", frist=frist or None, herkunft=herkunft)
    fuer = "für %d× %s" % (erg["stueck"], erg["name"])
    for z in rows:
        listen.setze_zeile(con, lid, z["item"], jetzt, menge=z.get("menge") or 0, aus_lager=z["aus_lager"], kauflimit=z.get("kauflimit"),
                           weg=z.get("weg") or "kaufen", herkunft="ziel", notiz=fuer)
    if erg["art"] == "verkaufen" and not any(z["item"] == erg["produkt"] for z in rows):
        listen.setze_zeile(con, lid, erg["produkt"], jetzt, menge=0, weg="herstellen", herkunft="ziel", notiz=notiz(erg))
    return lid
