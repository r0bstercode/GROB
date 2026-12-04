"""Versorgung, Stufe V6: kaufen, herstellen oder farmen in Gold je Stunde, die Karte "Lohnt sich ein Rezept oder Beruf?" und das
Farm-Radar (Raidvorbereitung-Plan 3.1, 4.3 R5, 7.1 "Alchemie-Twink", 7.2; Plan.md, Cockpit Punkt 6).

Hier wird nur gelesen und gerechnet. Das Programm kauft nichts und empfiehlt nichts, das nur auf Vermutungen steht.

  Stundenwert  gold_je_stunde: geschaetztes Gold je aktiver Stunde aus allen gewerteten Runden (rundenhistorie.summe): Beute zum
               heutigen Preis nach 5 % Provision plus Muenzen. Unter MIN_RUNDEN gewerteten Runden gibt es keinen Wert.
               Bewusst nicht die realisierten Erloese (Stufe 2 des Journals): Die wachsen mit jedem Verkauf nachtraeglich, und eine
               frische Runde mit unverkaufter Beute wuerde die Stunde kleinrechnen. Gebundene Beute zaehlt zum Haendlerpreis (aktivitaet.wert).
  Wege         je Katalogitem mit Verbrauch je Woche:
    kaufen             einkauf ueber die Preisstufen (lager.einkauf) fuer den Wochenverbrauch.
    herstellen         nur mit einem Rezept, das ein eigener Charakter kann (rezept_kann); Kosten wie im Raidkorb (chargen.plan):
                       eigene Zutaten zu dem, was sie sonst gebracht haetten, der Rest zum Kaufpreis. Die Zeit ist nicht gemessen.
    herstellen lassen  Rezept nur in rezept_alle: Zutaten zum Kaufpreis, ein anderer stellt her. Ob es so jemanden gibt, weiss das
                       Tool nicht; der Weg ist deshalb immer eine Vermutung.
    farmen             das Item oder eine Zutat seines Rezepts kam in gewerteten Runden vor: Stueck je Stunde je Ort gemessen,
                       daraus die Zeit je Woche. Die Zeit kostet den Stundenwert, abzueglich dessen, was die uebrige Beute derselben
                       Zeit bringt (Beifang, bewertet wie im Farm-Radar). Unter MIN_RUNDEN Runden am Ort ist es eine Vermutung.
  Urteil       der billigste Weg mit Zahlen, die keine Vermutung sind. Ohne Stundenwert zaehlt nur Gold; Wege mit Zeit bleiben dann
               aussen vor, und der Satz sagt das.
  Rezept       je Katalogitem, dessen Rezept kein eigener Charakter kann: Ersparnis je Stueck (Kaufpreis minus Zutaten) mal Verbrauch
               je Woche gegen den Preis des Rezept-Items; Amortisation in Wochen. Leveln, Labor und Charakterstufe sind nicht drin.
  Farm-Radar   je Taetigkeit und Ort: Gold je Stunde damals (Preis zur Zeit der Runde, ohne Deckel) und heute. Heute: je Item hoechstens
               so viele Stueck je Stunde am AH, wie der Markt an einem Tag aufnimmt (angenommen: eine Farmstunde am Tag), der Rest
               zum Haendlerpreis. Eigenbedarf (Katalogitems mit Verbrauch) zaehlt bis zum Wochenverbrauch mit dem ersparten Kaufpreis,
               auch wenn das Item gebunden ist; ohne eigenen Preis mit dem billigsten Item derselben Ausschlussgruppe.
               Verkaeufe je Tag: oeff_kennzahl.sold_per_day des eigenen Markts (geschaetzt, auch abgebrochene Auktionen zaehlen),
               sonst TSM region_sold_per_day (Mittel je Auktionshaus der Region).
"""

import math

from .. import sprache
from . import aktivitaet, chargen, lager, marktdaten, marktquelle, rechnen, rundenhistorie, versorgung

MIN_RUNDEN = rundenhistorie.MIN_RUNDEN
ART_TEXT = dict(angeln="Angeln", bergbau="Bergbau", dungeon="Dungeon")
WEGE = ("kaufen", "herstellen", "herstellen lassen", "farmen")
BERUF = {"alchemy": "Alchemie", "blacksmithing": "Schmiedekunst", "cooking": "Kochen", "enchanting": "Verzauberkunst", "engineering": "Ingenieurskunst",
         "first-aid": "Erste Hilfe", "leatherworking": "Lederverarbeitung", "tailoring": "Schneiderei", "mining": "Bergbau", "fishing": "Angeln",
         "herbalism": "Kräuterkunde", "skinning": "Kürschnerei", "jewelcrafting": "Juwelierskunst", "inscription": "Inschriftenkunde"}
REZEPT_VORSILBEN = ("Recipe: ", "Pattern: ", "Plans: ", "Formula: ", "Schematic: ", "Manual: ")
DAMALS_HOECHSTENS = 3 * 86400    # ein Preis, der mehr als drei Tage vor der Runde liegt, gilt nicht als Preis von damals


def _geld(kupfer):
    """Betrag nach der Geldregel (handel\\geld.py, wie Seite und Spiel): "893g 48s", "17s 61c"; ohne Betrag "–"."""
    from handel import geld
    return geld.text(kupfer)


def _menge(x):
    return ("%d" % x) if float(x).is_integer() else ("%.1f" % x).replace(".", ",")


def _stunden(h):
    if h is None:
        return "–"
    if h < 1.5:
        return "%d Min." % max(1, round(h * 60))
    return "%s Std." % ("%.1f" % h).replace(".", ",").replace(",0", "")


def _basis(item):
    return (item or "").split("::")[0]


def _beruf(b):
    """Einheitliche Kennung eines Berufs: 'First Aid' und 'first-aid' sind derselbe."""
    return (b or "").strip().lower().replace(" ", "-")


def beruf_name(b):
    return BERUF.get(_beruf(b), b or "?")


def _person(charakter):
    return str(charakter or "").split("-")[0] or "?"


# ---------------------------------------------------------------------------
# Grundlagen: Runden, Orte, Preise
# ---------------------------------------------------------------------------

def _fertig(runden):
    return [r for r in runden if not r["offen"] and r["beginn"]]


def gold_je_stunde(con, konfig, jetzt, runden=None):
    """Was eine Stunde eigener Zeit wert ist, gemessen an den eigenen Runden.

    Gibt dict(wert, quelle, runden, stunden, je_art{art: dict(wert, runden)}) zurueck. wert ist None unter MIN_RUNDEN gewerteten
    Runden insgesamt; je Art ebenso unter MIN_RUNDEN Runden dieser Art.
    """
    runden = aktivitaet.runden(con, konfig, jetzt) if runden is None else runden
    fertig = _fertig(runden)
    s = rundenhistorie.summe(fertig)
    je_art = {}
    for a in [a for a in rundenhistorie.ARTEN if any(r["art"] == a for r in fertig)] + sorted({r["art"] for r in fertig} - set(rundenhistorie.ARTEN)):
        sa = rundenhistorie.summe(r for r in fertig if r["art"] == a)
        je_art[a] = dict(wert=None if sa["zu_wenig"] else sa["je_stunde_geschaetzt"], runden=sa["gewertet"])
    teile = ", ".join("%d %s" % (d["runden"], ART_TEXT.get(a, a)) for a, d in je_art.items() if d["runden"])
    stunden = sum(r["dauer_s"] for r in fertig if r["dauer_s"] and r["dauer_s"] >= aktivitaet.MIN_DAUER) / 3600
    if s["zu_wenig"]:
        quelle = "zu wenig Runden: %d von %d gewertet%s" % (s["gewertet"], MIN_RUNDEN, (" (%s)" % teile) if teile else "")
        wert = None
    else:
        wert = s["je_stunde_geschaetzt"]
        quelle = ("gemessen: Beute zum heutigen Preis nach 5 %% Provision (gebundene Beute zum Händlerpreis) plus Münzen, aus %d gewerteten Runden (%s); "
                  "nicht die tatsächlichen Verkäufe, damit der Wert nicht davon abhängt, wie viel schon verkauft ist" % (s["gewertet"], teile))
    return dict(wert=wert, quelle=quelle, runden=s["gewertet"], stunden=stunden, je_art=je_art)


GEEICHT = "Marktanbieter, geeicht"
GESCHAETZT = "geschätzt aus dem Markt"


def _absatz(markt, u, schluessel):
    """Verkaeufe je Tag eines Items und woher die Zahl stammt: (stueck oder None, quelle).

    Reihenfolge seit 1.12.2026: zuerst die Marktquelle (TSM gemessen; ohne TSM ihre geeichte Schaetzung). Die Zahl des
    Marktanbieters (sold_per_day) zaehlt Umlisten und Abbrueche mit und liegt im Median beim 6,6-Fachen von TSM; sie gilt nur
    noch, wenn die Marktquelle nichts hat, und dann geteilt durch marktquelle.KALIB_VPT."""
    w = None
    try:
        w = markt.werte_von(schluessel).get("vpt")
    except Exception:
        w = None
    if w is not None and getattr(w, "wert", None) is not None:
        return float(w.wert), "TSM Region" if getattr(w, "herkunft", None) == "tsm" else GESCHAETZT
    m = markt.zeile(schluessel)
    if m.get("vpt") is not None:
        return float(m["vpt"]), "TSM Region"
    nr = _nummer(schluessel)
    d = u.get(nr) if u and nr else None
    if d and d.get("vpt") is not None:
        return float(d["vpt"]) / marktquelle.KALIB_VPT, GEEICHT
    return None, None


def _nummer(schluessel):
    try:
        return int(schluessel[2:].split("::")[0]) if schluessel and schluessel.startswith("i:") else None
    except ValueError:
        return None


def _verkaufspreis(markt, u, schluessel):
    """Preis je Stueck am AH heute vor Provision (10. Perzentil des eigenen Markts, sonst TSM-Normalpreis) und Haendlerpreis."""
    m = markt.zeile(schluessel)
    nr = _nummer(schluessel)
    d = u.get(nr) if u and nr else None
    h = (m["H"] or 0) or ((d or {}).get("H") or 0)
    ah = None
    if "::" not in schluessel:
        if d and d.get("p10"):
            ah = d["p10"]
        elif m.get("N"):
            ah = int(m["N"])
    return ah, h, m


def _eigenwert(items):
    """Ersparter Kaufpreis je Stueck fuer Eigenbedarf: schluessel -> (preis, text). Gebundene Items ohne Preis bekommen den Preis des
    billigsten Items derselben Ausschlussgruppe; das steht im Text."""
    aus = {}
    gruppen = {}
    for i in items:
        if i.get("ausschluss") and i.get("preis") is not None:
            gruppen.setdefault(i["ausschluss"], []).append(i)
    for i in items:
        if not i.get("schluessel") or not (i.get("je_woche") or 0) > 0:
            continue
        if i.get("preis") is not None:
            aus[i["schluessel"]] = (i["preis"], None)
            continue
        andere = sorted((x for x in gruppen.get(i.get("ausschluss"), ()) if x is not i), key=lambda x: x["preis"])
        if andere:
            aus[i["schluessel"]] = (andere[0]["preis"], "so viel kostet %s für denselben Platz" % andere[0]["name"])
    return aus


def _damals(con, mo, item, zeit):
    """10. Perzentil (sonst billigstes Angebot) des eigenen Markts zur Zeit einer Runde, oder None."""
    nr = _nummer(item)
    if mo is None or nr is None or "::" in item:
        return None
    try:
        z = con.execute("SELECT zeit, COALESCE(p10_unit, min_unit) FROM oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='h' AND zeit<=? "
                        "AND COALESCE(p10_unit, min_unit) IS NOT NULL ORDER BY zeit DESC LIMIT 1", (mo["id"], nr, zeit)).fetchone()
    except Exception:
        return None
    return z[1] if z and zeit - z[0] <= DAMALS_HOECHSTENS else None


def _orte(con, konfig, jetzt, runden, stand, markt):
    """Je Taetigkeit und Ort die gewerteten Runden mit Stueck je Stunde je Item, bewertet damals und heute (siehe Modulkopf)."""
    mo = marktdaten.markt(con, konfig)
    u = marktdaten.uebersicht(con, mo) if mo else {}
    katalog = {i["schluessel"]: i for i in stand.get("items") or () if i.get("schluessel")}
    eigen = _eigenwert(stand.get("items") or ())
    gruppen = {}
    for r in _fertig(runden):
        gruppen.setdefault((r["art"], r["zone"] or "unbekannt"), []).append(r)
    aus = []
    for (art, zone), rs in gruppen.items():
        gewertet = [r for r in rs if r["dauer_s"] and r["dauer_s"] >= aktivitaet.MIN_DAUER]
        zeit = aktivitaet.einmal_gezaehlt([(r["beginn"], r["beginn"] + r["dauer_s"]) for r in gewertet])
        o = dict(art=art, zone=zone, runden=len(gewertet), runden_alle=len(rs), zeit_s=zeit, stunden=zeit / 3600, items={},
                 muenzen_je_stunde=0, damals_je_stunde=None, heute_je_stunde=None, absetzbar_je_stunde=None, eigenbedarf_je_stunde=None,
                 gedeckelt=[], ohne_absatz=[], absatz_quellen=set(), damals_mit_heute=0)
        aus.append(o)
        if not zeit:
            continue
        stueck, damals = {}, 0
        for r in gewertet:
            damals += r["muenzen"]
            for i in r["items"]:
                k = _basis(i["item"])
                stueck[k] = stueck.get(k, 0) + i["menge"]
                p = _damals(con, mo, i["item"], r["beginn"])
                if p is None:
                    damals += i["kupfer"]
                    o["damals_mit_heute"] += 1
                else:
                    h = markt.zeile(i["item"])["H"] or 0
                    damals += max(rechnen.netto_aus_brutto(p * i["menge"]), h * i["menge"])
        f = 3600 / zeit
        o["muenzen_je_stunde"] = int(sum(r["muenzen"] for r in gewertet) * f)
        o["damals_je_stunde"] = int(damals * f)
        absetzbar = eigenbedarf = 0
        for k, n in stueck.items():
            je = n * f
            ah, h, m = _verkaufspreis(markt, u, k)
            kat = katalog.get(k)
            e_n, e_wert = 0.0, 0
            if kat and k in eigen:
                e_n = min(je, kat["je_woche"])
                e_wert = int(e_n * eigen[k][0])
            rest = je - e_n
            gebunden = bool(m.get("bop")) or bool(kat and kat.get("gebunden"))
            vpt, quelle = (None, None) if gebunden or not ah else _absatz(markt, u, k)
            if quelle:
                o["absatz_quellen"].add(quelle)
            if ah and not gebunden and vpt is None:
                o["ohne_absatz"].append(m["name"])
            ah_n = min(rest, vpt) if (ah and not gebunden and vpt is not None) else 0.0
            if ah_n < rest - 1e-9 and ah and not gebunden and vpt is not None:
                o["gedeckelt"].append(dict(name=m["name"], je_stunde=je, markt_je_tag=vpt, quelle=quelle))
            netto_ah = rechnen.netto_aus_brutto(int(ah_n * ah)) if ah_n else 0
            v_wert = max(netto_ah, int(ah_n * h)) + int((rest - ah_n) * h)
            absetzbar += v_wert
            eigenbedarf += e_wert
            o["items"][k] = dict(name=m["name"], je_stunde=je, eigen_je_stunde=e_n, ah_je_stunde=ah_n, wert_je_stunde=v_wert + e_wert,
                                 eigen_wert=e_wert, verkauf_wert=v_wert, eigen_text=eigen.get(k, (None, None))[1] if e_n else None)
        o["absetzbar_je_stunde"], o["eigenbedarf_je_stunde"] = absetzbar, eigenbedarf
        o["heute_je_stunde"] = o["muenzen_je_stunde"] + absetzbar + eigenbedarf
    return aus


# ---------------------------------------------------------------------------
# Wege je Item
# ---------------------------------------------------------------------------

def _kauf(con, markt, schluessel, n, jetzt):
    """Kosten fuer n Stueck: (kupfer oder None, geschaetzt)."""
    m = markt.zeile(schluessel)
    scan = lager.neuester_scan(con, schluessel, jetzt)
    k = lager.einkauf(n, m["HE"], scan["zeilen"] if scan else None, m["min"])
    return (k["kupfer"] if k["rest"] == 0 else None), bool(k["geschaetzt"])


def _weg(art, je_stueck, je_woche, zeit_min=None, beleg="gemessen", text="", **mehr):
    kosten = int(round(je_stueck * je_woche)) if je_stueck is not None else None
    return dict(art=art, kosten_je_stueck=int(round(je_stueck)) if je_stueck is not None else None, kosten_je_woche=kosten,
                zeit_je_woche_min=zeit_min, beleg=beleg, text=text, **mehr)


def _rezepte(con):
    """Bekannte Rezepte mit Charakteren je Produkt und alle Rezepte des Clients je Produkt."""
    kann = {}
    try:
        for z in con.execute("SELECT r.zauber, r.name, r.produkt, r.ausbeute, r.beruf, k.charakter FROM rezept r JOIN rezept_kann k ON k.zauber=r.zauber "
                             "WHERE r.produkt IS NOT NULL ORDER BY r.zauber, k.charakter"):
            e = kann.setdefault(z["produkt"], {}).setdefault(z["zauber"], dict(zauber=z["zauber"], name=z["name"], ausbeute=z["ausbeute"] or 1, beruf=z["beruf"], wer=[]))
            e["wer"].append(z["charakter"])
    except Exception:
        pass
    alle = {}
    try:
        for z in con.execute("SELECT zauber, beruf, name, produkt, ausbeute, fertigkeit FROM rezept_alle WHERE produkt IS NOT NULL ORDER BY COALESCE(fertigkeit, 9999), zauber"):
            alle.setdefault(z["produkt"], []).append(dict(z))
    except Exception:
        pass
    return {k: list(v.values()) for k, v in kann.items()}, alle


def _zutaten_alle(con, zauber):
    try:
        return con.execute("SELECT item, menge FROM rezept_alle_zutat WHERE zauber=? ORDER BY item", (zauber,)).fetchall()
    except Exception:
        return []


def _zutatenkosten(con, markt, zutaten, mal, jetzt):
    """Kaufpreis aller Zutaten fuer mal Herstellungen: (kupfer oder None, geschaetzt, fehlende Namen)."""
    summe, geschaetzt, fehlt = 0, False, []
    for z in zutaten:
        k, g = _kauf(con, markt, z["item"], mal * z["menge"], jetzt)
        if k is None:
            fehlt.append(markt.zeile(z["item"])["name"])
            continue
        summe += k
        geschaetzt = geschaetzt or g
    return (summe if not fehlt else None), geschaetzt, fehlt


def _farmwege(con, markt, i, orte, rezept, zutaten, selbst, jetzt):
    """Farmwege eines Items: direkt aus der Beute oder ueber eine Zutat seines Rezepts. Gibt eine Liste Wege zurueck."""
    s, je_woche = i["schluessel"], i["je_woche"]
    ziele = [(s, je_woche, None)]
    if rezept and zutaten:
        mal = je_woche / rezept["ausbeute"]
        for z in zutaten:
            ziele.append((z["item"], mal * z["menge"], z))
    wege = []
    for ziel, bedarf, zutat in ziele:
        treffer = [o for o in orte if ziel in o["items"] and o["items"][ziel]["je_stunde"] > 0]
        if not treffer:
            continue
        # Bevorzugt ein Ort mit genug Runden, dann der schnellste.
        o = min(treffer, key=lambda o: (o["runden"] < MIN_RUNDEN, bedarf / o["items"][ziel]["je_stunde"]))
        x = o["items"][ziel]
        stunden = bedarf / x["je_stunde"]
        beifang = max(0, o["heute_je_stunde"] - x["wert_je_stunde"])
        geld = 0
        fehlt = []
        geschaetzt = False
        if zutat is not None:
            andere = [z for z in zutaten if z["item"] != ziel]
            mal = math.ceil(je_woche / rezept["ausbeute"])
            k, geschaetzt, fehlt = _zutatenkosten(con, markt, andere, mal, jetzt)
            geld = (k * je_woche / (mal * rezept["ausbeute"])) if k is not None else None
        ort = "%s in %s" % (ART_TEXT.get(o["art"], o["art"]), o["zone"])
        teile = ["%s je Woche %s: %s %s je Stunde, gemessen in %d %s" % (
            _stunden(stunden), ort, _menge(round(x["je_stunde"], 1)), x["name"], o["runden"], "Runde" if o["runden"] == 1 else "Runden")]
        if zutat is not None:
            teile.append("%s ist Zutat; %s" % (x["name"], "du stellst selbst her" if selbst else "herstellen muss jemand anderes"))
            if fehlt:
                teile.append("ohne Preis: %s" % ", ".join(fehlt))
            elif geld:
                teile.append("die übrigen Zutaten kosten %s je Woche" % _geld(int(round(geld))))
        if beifang:
            teile.append("die übrige Beute dieser Zeit bringt %s je Stunde" % _geld(beifang))
        beleg = "gemessen" if o["runden"] >= MIN_RUNDEN else "Vermutung"
        if o["runden"] < MIN_RUNDEN:
            teile.append("unter %d Runden ist das noch kein Beleg" % MIN_RUNDEN)
        if zutat is not None and not selbst:
            beleg = "Vermutung"
        if geschaetzt and beleg == "gemessen":
            beleg = "geschätzt"
        w = _weg("farmen", (geld / je_woche) if geld is not None else None, je_woche, zeit_min=stunden * 60, beleg=beleg, text="; ".join(teile) + ".",
                 ort=ort, beifang_je_stunde=beifang, ueber=None if zutat is None else x["name"])
        wege.append(w)
    wege.sort(key=lambda w: (w["beleg"] == "Vermutung", w["zeit_je_woche_min"]))
    return wege[:1]


def _gesamt(w, G):
    """Kosten eines Wegs je Woche in Gold, die Zeit mit dem Stundenwert bewertet (abzueglich Beifang). None: nicht vergleichbar."""
    if w["kosten_je_woche"] is None:
        return None
    if w["zeit_je_woche_min"]:
        if G is None:
            return None
        return w["kosten_je_woche"] + int(round(w["zeit_je_woche_min"] / 60 * max(0, G - (w.get("beifang_je_stunde") or 0))))
    return w["kosten_je_woche"]


def _wegsatz(w, n, G):
    """Ein Weg in einem Satzteil: 'Kaufen: 125 Stück je Woche kosten 2,00 g'."""
    if w["art"] == "farmen":
        satz = "Farmen: %s je Woche (%s)" % (_stunden(w["zeit_je_woche_min"] / 60), w.get("ort") or "")
        if G is not None:
            satz += "; eine Stunde deiner Zeit bringt dir sonst %s" % _geld(G)
            if w.get("beifang_je_stunde"):
                satz += ", die übrige Beute dabei %s" % _geld(w["beifang_je_stunde"])
            satz += ". Zusammen %s je Woche" % _geld(_gesamt(w, G))
        return satz
    namen = {"kaufen": "Kaufen", "herstellen": "Selbst herstellen", "herstellen lassen": "Herstellen lassen"}
    return "%s: %s Stück je Woche kosten %s" % (namen[w["art"]], _menge(n), _geld(w["kosten_je_woche"]))


def _urteil(wege, je_woche, G, stunde):
    belegt = [(g, w) for w in wege for g in [_gesamt(w, G)] if g is not None and w["beleg"] != "Vermutung"]
    vermutet = [(g, w) for w in wege for g in [_gesamt(w, G)] if g is not None and w["beleg"] == "Vermutung"]
    zeitweg = [w for w in wege if w["zeit_je_woche_min"] and w["beleg"] != "Vermutung"]
    saetze = []
    if not belegt:
        if any(w["art"] == "farmen" and w["zeit_je_woche_min"] is None for w in wege):
            saetze.append("Farmen ist noch nicht gemessen.")
        if zeitweg and G is None:
            saetze.append("%s. Deine Zeit ist noch nicht bewertet (%s), deshalb gibt es kein Urteil." % (_wegsatz(zeitweg[0], je_woche, G), stunde["quelle"]))
        for g, w in sorted(vermutet, key=lambda x: x[0]):
            saetze.append("%s, aber das ist nicht belegt." % _wegsatz(w, je_woche, G))
        if not saetze:
            saetze.append("Kein Weg hat einen bekannten Preis.")
        return "offen", " ".join(saetze)
    belegt.sort(key=lambda x: (x[0], WEGE.index(x[1]["art"])))
    g, best = belegt[0]
    satz = _wegsatz(best, je_woche, G)
    andere = [w for _, w in belegt[1:]]
    if best["art"] != "farmen":
        farm = [w for w in andere if w["art"] == "farmen"]
        if farm:
            satz += "; Farmen bräuchte %s je Woche, und eine Stunde deiner Zeit bringt dir sonst %s" % (_stunden(farm[0]["zeit_je_woche_min"] / 60), _geld(G))
            andere = [w for w in andere if w["art"] != "farmen"]
    saetze.append(satz + ".")
    for w in andere:
        saetze.append(_wegsatz(w, je_woche, G) + ".")
    if G is None:
        if zeitweg:
            saetze.append("Farmen (%s je Woche) ist nicht mitgerechnet: Deine Zeit ist noch nicht bewertet (%s), verglichen wird nur Gold."
                          % (_stunden(zeitweg[0]["zeit_je_woche_min"] / 60), stunde["quelle"]))
        else:
            saetze.append("Verglichen wird nur Gold; deine Zeit ist noch nicht bewertet (%s)." % stunde["quelle"])
    for gv, w in vermutet:
        if gv < g:
            saetze.append("%s wäre mit %s je Woche billiger, ist aber nicht belegt." % ({"herstellen lassen": "Herstellen lassen", "farmen": "Farmen"}.get(w["art"], w["art"]), _geld(gv)))
    if best["beleg"] == "geschätzt":
        saetze.append("Der Preis ist geschätzt: Das Orderbuch ist nicht geprüft.")
    return best["art"], " ".join(saetze)


def wege(con, konfig, jetzt, stand=None, markt=None, runden=None, stunde=None, orte=None):
    """Je Katalogitem mit Verbrauch je Woche die Wege kaufen, herstellen, herstellen lassen und farmen mit Urteil (siehe Modulkopf).

    Gibt eine Liste dict(item_id, schluessel, name, qualitaet, je_woche, gebunden, herkunft, wege[], urteil, grund) zurueck.
    """
    markt = markt or lager.Markt(con, konfig)
    stand = stand if stand is not None else versorgung.stand(con, konfig, jetzt, markt)
    runden = aktivitaet.runden(con, konfig, jetzt) if runden is None else runden
    stunde = stunde or gold_je_stunde(con, konfig, jetzt, runden)
    orte = orte if orte is not None else _orte(con, konfig, jetzt, runden, stand, markt)
    G = stunde["wert"]
    kann, alle = _rezepte(con)
    frei = lager.freier_bestand(con, konfig)
    aus = []
    for i in stand.get("items") or ():
        je_woche = i.get("je_woche") or 0
        if je_woche <= 0:
            continue
        s = i.get("schluessel")
        wege_ = []
        n = int(math.ceil(round(je_woche, 9)))
        if s and not i.get("gebunden"):
            k, geschaetzt = _kauf(con, markt, s, n, jetzt)
            if k is None:
                wege_.append(_weg("kaufen", None, je_woche, beleg="Vermutung", text="Kein Preis bekannt: Das Item lag zuletzt nicht im AH."))
            else:
                wege_.append(_weg("kaufen", k / n, je_woche, beleg="geschätzt" if geschaetzt else "gemessen",
                                  text="%s Stück kosten %s%s." % (_menge(n), _geld(k), ", geschätzt mit dem billigsten Preis der Preisdatei" if geschaetzt else "")))
        rezept, zutaten, selbst = None, [], False
        bekannt = kann.get(s, []) if s else []
        if bekannt:
            r = bekannt[0]
            mal = int(math.ceil(round(je_woche / r["ausbeute"], 9)))
            p = chargen.plan(con, konfig, markt, r["zauber"], mal, jetzt, frei)
            wer = ", ".join(sorted({_person(c) for c in r["wer"]}))
            if p is not None:
                rezept, selbst = r, True
                zutaten = con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=? ORDER BY item", (r["zauber"],)).fetchall()
                if p["unbekannt"]:
                    wege_.append(_weg("herstellen", None, je_woche, beleg="Vermutung", text="%s kann das Rezept; ohne Preis: %s." % (wer, ", ".join(p["unbekannt"]))))
                else:
                    k = p["alternativ"] + p["zukauf"]
                    teile = ["%s kann das Rezept. %d × herstellen: Zutaten %s" % (wer, mal, _geld(k))]
                    if p["alternativ"]:
                        teile.append("davon %s aus dem eigenen Lager (so viel hätten sie sonst gebracht)" % _geld(p["alternativ"]))
                    teile.append("die Zeit dafür ist nicht gemessen")
                    wege_.append(_weg("herstellen", k / p["stueck"], je_woche, beleg="geschätzt" if p["geschaetzt"] else "gemessen", text="; ".join(teile) + "."))
        elif s and alle.get(s):
            r = alle[s][0]
            rezept = dict(zauber=r["zauber"], name=r["name"], ausbeute=r["ausbeute"] or 1, beruf=r["beruf"])
            zutaten = _zutaten_alle(con, r["zauber"])
            mal = int(math.ceil(round(je_woche / rezept["ausbeute"], 9)))
            k, geschaetzt, fehlt = _zutatenkosten(con, markt, zutaten, mal, jetzt)
            wer = "%s%s" % (beruf_name(r["beruf"]), (" %d" % r["fertigkeit"]) if r["fertigkeit"] else "")
            if k is None:
                wege_.append(_weg("herstellen lassen", None, je_woche, beleg="Vermutung", text="Jemand mit %s stellt her; ohne Preis: %s." % (wer, ", ".join(fehlt))))
            else:
                je = k / (mal * rezept["ausbeute"])
                teile = ["Du kaufst die Zutaten (%s für %d × herstellen), jemand mit %s stellt her" % (_geld(k), mal, wer)]
                kauf = next((w for w in wege_ if w["art"] == "kaufen" and w["kosten_je_woche"] is not None), None)
                if kauf:
                    d = kauf["kosten_je_woche"] - int(round(je * je_woche))
                    teile.append(("spart gegenüber Kaufen %s je Woche" if d > 0 else "kostet %s je Woche mehr als Kaufen") % _geld(abs(d)) if d else "kostet so viel wie Kaufen")
                teile.append("ob jemand in deiner Gilde das Rezept kann, weiß das Programm nicht")
                wege_.append(_weg("herstellen lassen", je, je_woche, beleg="Vermutung", text="; ".join(teile) + "."))
        farm = _farmwege(con, markt, i, orte, rezept, zutaten, selbst, jetzt) if s else []
        if farm:
            wege_ += farm
        elif i.get("herkunft") in ("farmen", "quest") or i.get("gebunden"):
            wege_.append(dict(art="farmen", kosten_je_stueck=None, kosten_je_woche=None, zeit_je_woche_min=None, beleg="Vermutung",
                              text="noch nicht gemessen: Keine Runde hat dieses Item gebracht." if i.get("herkunft") != "quest" else
                              "noch nicht gemessen: Das Item kommt aus einer Quest; Runden dafür zeichnet das Programm noch nicht auf."))
        urteil, grund = _urteil(wege_, je_woche, G, stunde)
        for w in wege_:
            # Zahlen statt Saetze (UX5): was der Weg je Woche kostet, die Zeit mit dem Stundenwert bewertet; None: nicht vergleichbar
            w["gesamt_je_woche"] = _gesamt(w, G)
        aus.append(dict(item_id=i.get("item_id"), schluessel=s, name=i["name"], qualitaet=i.get("qualitaet"), je_woche=je_woche, gebunden=bool(i.get("gebunden")),
                        herkunft=i.get("herkunft"), wege=wege_, urteil=urteil, grund=grund, stundenwert=G))
    aus.sort(key=lambda x: (x["urteil"] == "offen", x["name"]))
    return aus


# ---------------------------------------------------------------------------
# Karte "Lohnt sich ein Rezept oder Beruf?"
# ---------------------------------------------------------------------------

def _berufe_der_charaktere(con):
    """Beruf -> Charaktere, soweit die gelesenen Rezeptbuecher es zeigen. None, wenn das Programm gar kein Rezept kennt."""
    try:
        zeilen = con.execute("SELECT DISTINCT r.beruf, k.charakter FROM rezept r JOIN rezept_kann k ON k.zauber=r.zauber").fetchall()
    except Exception:
        return None
    if not zeilen:
        return None
    aus = {}
    for b, c in zeilen:
        aus.setdefault(_beruf(b), set()).add(_person(c))
    return aus


def _rezept_item(con, markt, name, jetzt):
    """Das Item, das ein Rezept lehrt ('Recipe: Flask of the Titans'), mit Preis: dict(schluessel, name, preis) oder None."""
    if not name:
        return None
    namen = [(v + name).lower() for v in REZEPT_VORSILBEN]
    z = con.execute("SELECT s.schluessel, i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel NOT LIKE '%%::%%' AND LOWER(i.name) IN (%s) "
                    "ORDER BY s.schluessel LIMIT 1" % ",".join("?" * len(namen)), namen).fetchone()
    if z is None:
        return None
    preis, geschaetzt = _kauf(con, markt, z[0], 1, jetzt)
    return dict(schluessel=z[0], item_id=_nummer(z[0]), name=z[1], preis=preis, geschaetzt=geschaetzt)


def rezept_lohnt(con, konfig, jetzt, stand=None, markt=None):
    """Je Katalogitem mit Verbrauch je Woche, dessen Rezept kein eigener Charakter kann: was das Rezept je Woche spart und wann es
    sich bezahlt macht. Gibt dict(items[], berufe[]) zurueck; berufe fasst je Beruf zusammen (siehe Modulkopf)."""
    markt = markt or lager.Markt(con, konfig)
    stand = stand if stand is not None else versorgung.stand(con, konfig, jetzt, markt)
    kann, alle = _rezepte(con)
    berufe = _berufe_der_charaktere(con)
    items = []
    for i in stand.get("items") or ():
        s, je_woche = i.get("schluessel"), i.get("je_woche") or 0
        if not s or je_woche <= 0 or kann.get(s) or not alle.get(s):
            continue
        r = alle[s][0]
        ausbeute = r["ausbeute"] or 1
        k, geschaetzt, fehlt = _zutatenkosten(con, markt, _zutaten_alle(con, r["zauber"]), 1, jetzt)
        zutat = (k / ausbeute) if k is not None else None
        kaufpreis = i.get("preis")
        ersparnis = int(round(kaufpreis - zutat)) if kaufpreis is not None and zutat is not None else None
        je_woche_spart = int(round(ersparnis * je_woche)) if ersparnis is not None else None
        ri = _rezept_item(con, markt, r["name"], jetzt)
        rpreis = ri["preis"] if ri else None
        amort = (rpreis / je_woche_spart) if rpreis is not None and je_woche_spart and je_woche_spart > 0 else None
        b = _beruf(r["beruf"])
        bn = beruf_name(b)
        h = []
        if fehlt:
            h.append("Ohne Preis: %s. Die Ersparnis ist deshalb offen." % ", ".join(fehlt))
        elif kaufpreis is None:
            h.append("Das Item selbst hat keinen Kaufpreis; die Ersparnis ist offen.")
        elif ersparnis is not None and ersparnis <= 0:
            h.append("Herstellen spart bei heutigen Preisen nichts: Die Zutaten kosten so viel wie das fertige Item oder mehr.")
        if geschaetzt:
            h.append("Die Zutatenpreise sind geschätzt (billigster Preis der Preisdatei, Orderbuch nicht geprüft).")
        if ri is None:
            h.append("Kein Rezept-Item bekannt: Vermutlich lernt man es beim Lehrer oder aus einer Quest. Was das kostet, ist nicht drin.")
        elif rpreis is None:
            h.append("Das Rezept %s liegt zurzeit nicht im AH; sein Preis ist offen." % ri["name"])
        h.append("Nicht eingerechnet: %s auf %s zu bringen (Zeit und Material), ein Labor, falls das Rezept eines braucht, und die nötige Charakterstufe."
                 % (bn, r["fertigkeit"] if r["fertigkeit"] else "die nötige Fertigkeit"))
        if berufe is None:
            h.append("Welche Berufe deine Charaktere haben: nicht bekannt.")
        elif berufe.get(b):
            wer = ", ".join(sorted(berufe[b]))
            h.append("%s hat %s (Fertigkeit nicht bekannt). Vielleicht ist das Rezept schon bekannt und das Rezeptbuch nur noch nicht gelesen: "
                     "das Berufsfenster einmal öffnen." % (wer, bn))
        else:
            h.append("Keiner deiner Charaktere hat %s, soweit die gelesenen Rezeptbücher es zeigen." % bn)
        items.append(dict(item_id=i.get("item_id"), schluessel=s, name=i["name"], qualitaet=i.get("qualitaet"), beruf=b, beruf_name=bn, fertigkeit=r["fertigkeit"],
                          rezept=r["name"], kaufpreis=kaufpreis, zutaten_je_stueck=int(round(zutat)) if zutat is not None else None,
                          ersparnis_je_stueck=ersparnis, je_woche=je_woche, ersparnis_je_woche=je_woche_spart,
                          rezept_item=dict(name=ri["name"], item_id=ri["item_id"], preis=rpreis) if ri else None, rezept_preis=rpreis,
                          amortisation_wochen=amort, hinweise=h, charaktere=sorted((berufe or {}).get(b, ())),
                          # Zahlen statt Saetze (UX5): was in den Hinweisen steht, als Felder
                          preise_fehlen=list(fehlt), zutaten_geschaetzt=bool(geschaetzt), rezept_geschaetzt=bool(ri and ri.get("geschaetzt")),
                          rezept_quelle="ah" if rpreis is not None else ("nicht im AH" if ri else "unbekannt"),
                          beruf_vorhanden=None if berufe is None else bool(berufe.get(b))))
    items.sort(key=lambda x: (-(x["ersparnis_je_woche"] or 0), x["name"]))
    gruppen = {}
    for x in items:
        gruppen.setdefault(x["beruf"], []).append(x)
    aus_berufe = []
    for b, xs in gruppen.items():
        plus = [x for x in xs if (x["ersparnis_je_woche"] or 0) > 0]
        summe = sum(x["ersparnis_je_woche"] for x in plus)
        fertigkeit = max((x["fertigkeit"] or 0 for x in plus or xs), default=0) or None
        rezepte = [x["rezept_preis"] for x in plus if x["rezept_preis"] is not None]
        offen = [x["name"] for x in plus if x["rezept_preis"] is None]
        bn = beruf_name(b)
        if summe > 0:
            satz = "%s%s würde dir bei deinem Verbrauch je Woche %s sparen" % (bn, (" auf %d" % fertigkeit) if fertigkeit else "", _geld(summe))
            if rezepte:
                satz += "; die Rezepte dafür kosten zusammen %s" % _geld(sum(rezepte))
                if not offen:
                    satz += ", das ist nach %s Wochen bezahlt" % _menge(round(sum(rezepte) / summe, 1))
            if offen:
                satz += "; ohne Rezeptpreis: %s" % ", ".join(offen)
            satz += ". Leveln, Labor und Charakterstufe sind nicht drin."
        else:
            satz = "%s spart dir bei deinem Verbrauch und heutigen Preisen nichts." % bn
        aus_berufe.append(dict(beruf=b, name=bn, fertigkeit=fertigkeit, ersparnis_je_woche=summe, rezepte_preis=sum(rezepte) if rezepte else None,
                               items=[x["name"] for x in xs], charaktere=sorted((berufe or {}).get(b, ())), berufe_bekannt=berufe is not None, satz=satz))
    aus_berufe.sort(key=lambda x: (-x["ersparnis_je_woche"], x["name"]))
    return dict(items=items, berufe=aus_berufe)


# ---------------------------------------------------------------------------
# Farm-Radar
# ---------------------------------------------------------------------------

def farmradar(con, konfig, jetzt, stand=None, markt=None, runden=None, orte=None):
    """Je Taetigkeit und Ort aus den eigenen Runden: Gold je Stunde damals und heute, was davon absetzbar ist, was Eigenbedarf ist.

    Gibt eine Liste dict(art, zone, runden, stunden, gold_je_stunde_damals, gold_je_stunde_heute, absetzbar_je_stunde, eigenbedarf_je_stunde,
    muenzen_je_stunde, urteil, grund, gedeckelt[], absatz_quelle) zurueck, die Orte mit Urteil zuerst, nach Gold je Stunde heute.
    """
    markt = markt or lager.Markt(con, konfig)
    runden = aktivitaet.runden(con, konfig, jetzt) if runden is None else runden
    if orte is None:
        stand = stand if stand is not None else versorgung.stand(con, konfig, jetzt, markt)
        orte = _orte(con, konfig, jetzt, runden, stand, markt)
    aus = []
    for o in orte:
        z = dict(art=o["art"], zone=o["zone"], runden=o["runden"], runden_alle=o["runden_alle"], stunden=o["stunden"], gold_je_stunde_damals=o["damals_je_stunde"],
                 gold_je_stunde_heute=o["heute_je_stunde"], absetzbar_je_stunde=o["absetzbar_je_stunde"], eigenbedarf_je_stunde=o["eigenbedarf_je_stunde"],
                 muenzen_je_stunde=o["muenzen_je_stunde"], gedeckelt=o["gedeckelt"], absatz_quelle=", ".join(sorted(o["absatz_quellen"])) or None,
                 urteil=None, grund="")
        teile, T = [], sprache.t                  # grund steht auch in Daten.lua (Farm-Radar): in der Sprache des Laufs
        if o["heute_je_stunde"] is not None:
            teile.append(T("Heute %s je Stunde: %s zum Verkauf, %s Eigenbedarf, %s Münzen", "Today %s per hour: %s to sell, %s own use, %s coins") % (
                _geld(o["heute_je_stunde"]), _geld(o["absetzbar_je_stunde"]), _geld(o["eigenbedarf_je_stunde"]), _geld(o["muenzen_je_stunde"])))
            teile.append(T("zur Zeit der Runden %s%s", "at the time of the runs %s%s") % (
                _geld(o["damals_je_stunde"]), T(" (teils mit heutigem Preis, weil der alte fehlt)", " (partly at today's price, the old one is missing)") if o["damals_mit_heute"] else ""))
        for g in o["gedeckelt"][:3]:
            teile.append(T("%s: %s je Stunde gefarmt, der Markt nimmt am Tag nur %s (%s), der Rest zählt zum Händlerpreis",
                           "%s: %s farmed per hour, the market takes only %s a day (%s), the rest counts at vendor price") % (
                g["name"], _menge(round(g["je_stunde"], 1)), _menge(round(g["markt_je_tag"], 1)),
                T(g["quelle"], "estimated from the market" if g["quelle"] == GESCHAETZT else g["quelle"])))
        if o["ohne_absatz"]:
            teile.append(T("ohne Verkaufszahlen, nur zum Händlerpreis: %s", "no sales numbers, vendor price only: %s") % ", ".join(o["ohne_absatz"][:3]))
        if o["runden"] < MIN_RUNDEN:
            z["urteil"] = "zu wenig Runden"
            teile.insert(0, T("Erst %d gewertete %s; ab %d gibt es ein Urteil", "Only %d rated %s; a verdict from %d on") % (
                o["runden"], sprache.mehrzahl(o["runden"], "Runde", "Runden", "run", "runs"), MIN_RUNDEN))
        z["grund"] = ("; ".join(teile) + ".") if teile else ""
        aus.append(z)
    gewertet = sorted((z for z in aus if z["urteil"] is None), key=lambda z: -(z["gold_je_stunde_heute"] or 0))
    for n, z in enumerate(gewertet):
        if len(gewertet) == 1:
            z["urteil"] = "kein Vergleich"
            z["grund"] = sprache.t("Der einzige Ort mit genug Runden. ", "The only place with enough runs. ") + z["grund"]
        elif n == 0:
            z["urteil"] = "am meisten"
        else:
            z["urteil"] = "weniger"
            z["grund"] = sprache.t("%s weniger je Stunde als %s. %s", "%s less per hour than %s. %s") % (_geld(gewertet[0]["gold_je_stunde_heute"] - (z["gold_je_stunde_heute"] or 0)), gewertet[0]["zone"], z["grund"])
    rest = sorted((z for z in aus if z["urteil"] == "zu wenig Runden"), key=lambda z: (-z["runden"], -(z["gold_je_stunde_heute"] or 0), z["zone"]))
    return gewertet + rest


def alles(con, konfig, jetzt):
    """Alles fuer die Seite in einem Durchgang: dict(stunde, wege, rezepte, radar). Markt, Stand und Runden werden einmal gelesen."""
    markt = lager.Markt(con, konfig)
    stand = versorgung.stand(con, konfig, jetzt, markt)
    runden = aktivitaet.runden(con, konfig, jetzt)
    stunde = gold_je_stunde(con, konfig, jetzt, runden)
    orte = _orte(con, konfig, jetzt, runden, stand, markt)
    return dict(stunde=stunde, wege=wege(con, konfig, jetzt, stand, markt, runden, stunde, orte), rezepte=rezept_lohnt(con, konfig, jetzt, stand, markt),
                radar=farmradar(con, konfig, jetzt, stand, markt, runden, orte), fehler=stand.get("fehler") or [])
