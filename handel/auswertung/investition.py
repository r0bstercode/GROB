"""Investitionsdurchlauf (Plan 12, "Rechenkorrekturen und Investitionsdurchlauf", Stufe 2 und 3): Was laesst sich heute mit dem
verfuegbaren Gold (Gold aller Charaktere minus eiserne Reserve, reserve.py; seit S20/S21 kein festes Handelsbudget mehr) und leerem
Inventar herstellen, und was muesste stimmen, damit der Einkauf aufgeht?

Je Rezept eine Rechnung von der Kasse bis zum noetigen Verkaufspreis:
  - Einkauf der Zutaten ueber die Preisstufen (marktdaten.einkauf: AH und Haendler gemischt, altes Orderbuch als Schaetzung),
  - so viele Herstellungen, wie Budget, Orderbuch und vorsichtiger Absatz hergeben,
  - Einstand je Stueck und der Verkaufspreis, ab dem der Einkauf nach 5 % Provision aufgeht,
  - daneben, was die anderen heute verlangen, und Robs eigener Median (ab marktdaten.EIGEN_AB verkauften Stueck).
Gerechnet werden die Rezepte aus [investition] rezepte und, mit eigene_rezepte, die besten einer groben Vorauswahl aller Rezepte,
die ein eigener Charakter kann. Mehrere Rezepte teilen sich das Budget: Wer je eingesetztem Kupfer mehr uebrig laesst, bekommt
zuerst. Ist ein Raid angelegt, geht sein Einkauf vorher vom Budget ab (raid_zuerst).

Nichts hier ist eine Kaufempfehlung und nichts kauft: Jede Karte nennt die Pruefung am AH als naechsten Schritt (Plan 15).
Eigener Bestand zaehlt nicht mit; die Rechnung beantwortet die Frage fuer ein leeres Inventar.
Was aus frueheren Rechnungen wurde, steht in invest_historie.
"""

import math
import re
import statistics
import time

from . import lager, marktdaten, rechnen
from .. import sprache

METHODE = "investition-2"
SIGNALE = 10                    # Produkte und Zutaten so vieler bester Kandidaten bekommen Preisstufen zu jedem Marktstand
SIGNAL_ITEMS = 30
PRUEFZEILEN = 6                 # so viele Pruefzeilen hoechstens, nur ganze Rezepte (das erste gewaehlte Rezept immer ganz)
WOCHENTAGE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
MUSTER_TAGE = 3                 # ab so vielen beobachteten Tagen eines Wochentags kann es ein Muster sein
MUSTER_PROZENT = 5.0            # und die Abweichung muss groesser sein als die Provision
ABKLINGZEIT = ("Mooncloth", "Cured Rugged Hide", "Refined Deeprock Salt")

URTEIL = {"lohnt": "Geht nach heutigem Stand auf", "lohnt_nicht": "Geht heute nicht auf", "verkaufspreis_pruefen": "Verkaufspreis prüfen",
          "unvollstaendig": "Nicht vollständig bepreist", "budget_zu_klein": "Budget reicht für keine Herstellung", "offen": "Kein Verkaufspreis",
          "unbekannt": "Rezept unbekannt", "nebensache": "Geht rechnerisch auf, aber zu klein oder Absatz unglaubwürdig"}


def _id(schluessel):
    g = re.fullmatch(r"i:(\d+)", schluessel or "")
    return int(g.group(1)) if g else None


def _zutaten(con, zauber):
    return [(z["item"], z["menge"]) for z in con.execute("SELECT item, menge FROM rezept_alle_zutat WHERE zauber=? ORDER BY menge DESC, item", (zauber,))]


def _rezept(con, name):
    r = con.execute("SELECT zauber, beruf, name, produkt, ausbeute FROM rezept_alle WHERE name=? COLLATE NOCASE ORDER BY zauber", (name,)).fetchone()
    if r is None or not _id(r["produkt"]):
        return None, []
    return r, _zutaten(con, r["zauber"])


def hat_abklingzeit(name):
    return (name or "").startswith("Transmute") or name in ABKLINGZEIT


def kandidaten(con, konfig, m, u, haendler, ausser=()):
    """Grobe Vorauswahl unter den Rezepten, die ein eigener Charakter kann: Produkt heute angeboten, kein Artikel mit Varianten,
    keine Abklingzeit, jede Zutat mit Preis (10. Perzentil oder Haendler). Sortiert nach Spanne je eingesetztem Kupfer, die
    besten [investition] kandidaten_hoechstens. Gibt [(rezept, zutaten, grobe Rendite)] zurueck."""
    hoechstens = int(konfig["investition"]["kandidaten_hoechstens"])
    if hoechstens <= 0:
        return []
    aus = []
    for r in con.execute("SELECT zauber, beruf, name, produkt, ausbeute FROM rezept_alle WHERE produkt IS NOT NULL AND zauber IN (SELECT zauber FROM rezept_kann) ORDER BY zauber").fetchall():
        i = _id(r["produkt"])
        p = u.get(i) if i else None
        if r["zauber"] in ausser or not p or not p["min"] or marktdaten._varianten(p) or hat_abklingzeit(r["name"]):
            continue
        zutaten = _zutaten(con, r["zauber"])
        kosten = 0
        for item, menge in zutaten:
            z = u.get(_id(item)) if _id(item) else None
            preise = [x for x in (haendler.get(item), z["p10"] if z else None) if x]
            if not preise:
                kosten = 0
                break
            kosten += min(preise) * menge
        if kosten <= 0 or not zutaten:
            continue
        aus.append((r, zutaten, (rechnen.netto_aus_brutto(p["min"] - 1) * r["ausbeute"] - kosten) / kosten))
    aus.sort(key=lambda x: (-x[2], x[0]["zauber"]))
    return aus[:hoechstens]


def _charge(con, m, u, haendler, zutaten, n, verbraucht, buecher):
    """Was die Zutaten fuer n Herstellungen kosten, wenn verbraucht[item] Stueck der billigsten Stufen schon vergeben sind."""
    teile, kupfer, rest = [], 0, 0
    for item, menge in zutaten:
        i = _id(item)
        d = marktdaten._zeile(u, con, m, i)
        zeile = d if d["angeboten"] else None
        von, bedarf = verbraucht.get(i, 0), n * menge
        k = marktdaten.einkauf(con, m, zeile, von + bedarf, haendler.get(item), buecher)
        v = marktdaten.einkauf(con, m, zeile, von, haendler.get(item), buecher) if von else dict(kupfer=0, rest=0, ah_stueck=0, haendler_stueck=0)
        t = dict(item_id=i, name=d["name"], je_herstellung=menge, menge=bedarf, kupfer=k["kupfer"] - v["kupfer"], rest=max(0, k["rest"] - v["rest"]),
                 ah_stueck=k["ah_stueck"] - v["ah_stueck"], haendler_stueck=k["haendler_stueck"] - v["haendler_stueck"], grenzpreis=k["grenzpreis"],
                 p10=d["p10"], text=k["text"], zeit=k["zeit"], alt=k["alt"], geschaetzt=k["geschaetzt"])
        kupfer += t["kupfer"]
        rest += t["rest"]
        teile.append(t)
    return dict(kupfer=kupfer, rest=rest, teile=teile)


def _groesste_charge(con, m, u, haendler, zutaten, budget, hoechstens, verbraucht, buecher):
    """Die groesste Zahl an Herstellungen, die vollstaendig gedeckt ist und ins Budget passt. Gibt (n, charge, grund) zurueck;
    grund sagt, was begrenzt: 'budget', 'orderbuch' oder 'absatz'. n = 0: nicht einmal eine geht (charge ist dann die fuer eine)."""
    eine = _charge(con, m, u, haendler, zutaten, 1, verbraucht, buecher)
    if eine["rest"] or eine["kupfer"] > budget or eine["kupfer"] <= 0:
        return 0, eine, ("orderbuch" if eine["rest"] else "budget")

    def geht(n):
        c = _charge(con, m, u, haendler, zutaten, n, verbraucht, buecher)
        return (c if not c["rest"] and c["kupfer"] <= budget else None), c
    oben = max(1, min(hoechstens, budget // eine["kupfer"]))          # eine Herstellung wird nie billiger als die erste
    beste, tief, hoch = (1, eine), 1, oben
    while tief <= hoch:
        mitte = (tief + hoch) // 2
        c, _ = geht(mitte)
        if c:
            beste, tief = (mitte, c), mitte + 1
        else:
            hoch = mitte - 1
    n, charge = beste
    if n >= hoechstens:
        return n, charge, "absatz"
    _, naechste = geht(n + 1)
    return n, charge, ("orderbuch" if naechste["rest"] else "budget")


def mindestpreis(einstand_je_stueck):
    """Der kleinste Stueckpreis, bei dem nach 5 % Provision mindestens der Einstand bleibt."""
    p = max(1, einstand_je_stueck * 100 // (100 - rechnen.PROVISION_PROZENT))
    while rechnen.netto_aus_brutto(p) < einstand_je_stueck:
        p += 1
    while p > 1 and rechnen.netto_aus_brutto(p - 1) >= einstand_je_stueck:
        p -= 1
    return p


def beobachtete_tage(con, m, item_id):
    """Wie viel Stundenhistorie es fuer ein Item gibt: (Tage, davon Freitage), nach Ortszeit."""
    tage = {time.strftime("%Y-%m-%d %w", time.localtime(z[0])) for z in con.execute(
        "SELECT zeit FROM oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='h'", (m["id"], item_id))}
    return len(tage), sum(1 for t in tage if t.endswith(" 5"))


def wochentage(con, m, item_id):
    """Mindestpreis je Wochentag gegen den Median aller Tage. Ein Tag zaehlt mit mindestens zwoelf Stundenpunkten und geht mit
    dem Median seiner Mindestpreise ein. Gibt None zurueck (keine Tage) oder dict(tage, median, je=[dict(tag, name, n, prozent,
    streuung, muster)]). muster: mindestens MUSTER_TAGE Tage dieses Wochentags, und die Abweichung ist groesser als die Streuung
    dieses Wochentags und groesser als die Provision. Sonst ist es eine Hypothese mit n Tagen."""
    je_tag = {}
    for z in con.execute("SELECT zeit, min_unit FROM oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='h' AND min_unit IS NOT NULL", (m["id"], item_id)):
        lt = time.localtime(z[0])
        je_tag.setdefault((lt.tm_year, lt.tm_yday, lt.tm_wday), []).append(z[1])
    voll = {k: statistics.median(v) for k, v in je_tag.items() if len(v) >= 12}
    if not voll:
        return None
    mitte = statistics.median(voll.values())
    if not mitte:
        return None
    je = {}
    for (_, _, wd), wert in voll.items():
        je.setdefault(wd, []).append(100.0 * wert / mitte - 100)
    aus = []
    for wd in sorted(je):
        w = je[wd]
        prozent, streuung = statistics.median(w), (statistics.pstdev(w) if len(w) > 1 else 0.0)
        aus.append(dict(tag=wd, name=WOCHENTAGE[wd], n=len(w), prozent=prozent, streuung=streuung,
                        muster=len(w) >= MUSTER_TAGE and abs(prozent) > streuung and abs(prozent) > MUSTER_PROZENT))
    return dict(tage=len(voll), median=int(mitte), je=aus)


def gold(con, konfig):
    """Das Gold der eigenen Charaktere, wie das Programm es zuletzt gelesen hat, und der Charakter, der einkauft
    ([investition] charakter, sonst der reichste). None, wenn kein Goldstand bekannt ist."""
    from . import besuch
    try:
        je = besuch.gold_je_charakter(con)
    except Exception:
        return None
    if not je:
        return None
    wunsch = (konfig["investition"]["charakter"] or "").strip().lower()
    name = next((c for c in sorted(je) if wunsch and c.lower().startswith(wunsch)), None)
    gesetzt = name is not None
    if name is None:
        name = max(je, key=lambda c: je[c][0])
    return dict(charakter=name.split("-")[0], kupfer=je[name][0], zeit=je[name][1], festgelegt=gesetzt, summe=sum(v[0] for v in je.values()),
                je=[(c.split("-")[0], v[0], v[1]) for c, v in sorted(je.items())])


def _rechne(con, konfig, jetzt, m, u, haendler, kann, r, zutaten, budget, verbraucht, buecher):
    produkt_id = _id(r["produkt"])
    p = marktdaten._zeile(u, con, m, produkt_id)
    verkauf = marktdaten.eigene_verkaeufe(con, produkt_id)
    # Vorsichtiger Absatz wie bei den Chancen: hoechstens ein Zehntel dessen, was gelistet ist und was am Tag ungefaehr weggeht.
    grenzen = [x for x in (math.ceil((p.get("menge") or 0) * 0.10), int((p.get("vpt") or 0) * marktdaten.ANTEIL_TAG)) if x > 0]
    hoechstens = max(1, (min(grenzen) if grenzen else 1) // r["ausbeute"])
    n, charge, grund = _groesste_charge(con, m, u, haendler, zutaten, budget, hoechstens, verbraucht, buecher)
    mal = max(1, n)
    stueck = mal * r["ausbeute"]
    kosten = charge["kupfer"]
    aus = dict(rezept=r["name"], zauber=r["zauber"], beruf=r["beruf"], kann=sorted(kann.get(r["zauber"], [])), produkt=p, ausbeute=r["ausbeute"], n=n, stueck=stueck if n else 0,
               kosten=kosten if n else 0, teile=charge["teile"], begrenzt_durch=grund, hoechstens=hoechstens, verkauf=verkauf, budget=budget,
               gelistet=p.get("menge"), auktionen=p.get("auktionen"), absatz=p.get("vpt"),
               absatz_unsicher=bool(p.get("vpt") and p.get("menge") and p["vpt"] > marktdaten.UMSCHLAG_UNGLAUBWUERDIG * p["menge"]),
               geschaetzt=any(t["geschaetzt"] for t in charge["teile"]), zeit=p["zeit"], alt=bool(p["zeit"]) and jetzt - p["zeit"] > marktdaten.ALT_AB,
               einstand=None, mindestpreis=None, preis_markt=None, ueberschuss_markt=None, ueberschuss_eigen=None, verlust_hoechstens=None, gebuehr=None, rendite=None,
               ablauf=None, fehlend=["%d × %s" % (t["rest"], t["name"]) for t in charge["teile"] if t["rest"]], tage=0, freitage=0, wochentag=None, bilanz=None, danach=None)
    if charge["rest"]:
        aus.update(urteil="unvollstaendig", satz="Für eine Herstellung fehlen am AH: %s. Ohne vollständigen Einkauf gibt es keine Rechnung." % ", ".join(aus["fehlend"]))
    elif n == 0:
        aus.update(urteil="budget_zu_klein", satz="Eine Herstellung kostet %s, frei sind %s." % (marktdaten.rechnen_geld(kosten), marktdaten.rechnen_geld(budget)))
    else:
        einstand = -(-kosten // stueck)                              # aufgerundet: je Stueck mindestens so viel
        aus.update(einstand=einstand, mindestpreis=mindestpreis(einstand), gebuehr=rechnen.gebuehr(p["H"], stueck, 24),
                   verlust_hoechstens=max(0, kosten - (p["H"] or 0) * stueck))
        # Robs eigene Erfahrung mit dem Produkt: erwartete verlorene Einstellgebuehren, bis alles verkauft ist.
        if "_eigen" not in buecher:
            buecher["_eigen"] = lager.eigene_einstellungen(con, konfig)
        aus["ablauf"] = marktdaten.ablauf(con, konfig, produkt_id, aus["gebuehr"], buecher["_eigen"])
        verloren = aus["ablauf"]["verloren"] or 0
        if p.get("min"):
            aus["preis_markt"] = p["min"] - 1
            aus["ueberschuss_markt"] = rechnen.netto_aus_brutto(aus["preis_markt"] * stueck) - kosten - verloren
            aus["rendite"] = aus["ueberschuss_markt"] / kosten
        if verkauf["stueck"] >= marktdaten.EIGEN_AB and verkauf["median"]:
            aus["ueberschuss_eigen"] = verkauf["median"] * stueck - kosten - verloren
        um, ue = aus["ueberschuss_markt"], aus["ueberschuss_eigen"]
        g = marktdaten.rechnen_geld
        if um is None:
            aus.update(urteil="offen", satz="Geht auf, wenn du %d Stück für mindestens %s je Stück verkaufst. Heute bietet niemand das Produkt an; einen Vergleichspreis gibt es nicht." % (
                stueck, g(aus["mindestpreis"])))
        elif ue is not None and (um > 0) != (ue > 0):
            aus.update(urteil="verkaufspreis_pruefen", satz="Mit dem heutigen Angebotspreis von %s bleiben %s übrig, mit dem Median deiner eigenen Verkäufe (%s) %s. "
                       "Sieh am AH nach, zu welchem Preis wirklich verkauft wird, bevor du einkaufst." % (g(aus["preis_markt"]), g(um), g(verkauf["median"]), g(ue)))
        elif um > 0:
            aus.update(urteil="lohnt", satz="Geht auf, wenn du %d Stück für mindestens %s je Stück verkaufst. Der Billigste verlangt heute %s; unterbietest du ihn um ein Kupfer, bleiben %s übrig." % (
                stueck, g(aus["mindestpreis"]), g(p["min"]), g(um)))
        else:
            hoeher = 100.0 * aus["mindestpreis"] / max(1, aus["preis_markt"]) - 100
            billiger = 100.0 - 100.0 * rechnen.netto_aus_brutto(aus["preis_markt"] * stueck) / kosten
            aus.update(urteil="lohnt_nicht", satz="Ein Stück kostet dich %s, verkaufen müsstest du für mindestens %s. Der Billigste verlangt heute %s. "
                       "Aufgehen würde es erst, wenn der Verkaufspreis um %.0f %% steigt oder die Zutaten um %.0f %% billiger werden." % (
                           g(einstand), g(aus["mindestpreis"]), g(p["min"]), math.ceil(hoeher), math.ceil(billiger)))
    aus["auswahl"] = aus["urteil"] == "lohnt"
    return aus


def _raid(con, konfig, jetzt, m, u):
    """Der Raidbedarf neben dem Budget: dict(herkunft, einkauf, echt, abgezogen, zeilen). echt: Auf der Seite Raidkorb ist ein
    Raid angelegt; nur dann geht der Einkauf vom Budget ab. Beim Beispielkorb aus der Einstellung steht nur da, was er kosten wuerde."""
    korb = marktdaten.fall_raidkorb(con, konfig, jetzt, m, u)
    if not korb:
        return None
    echt = korb["herkunft"].startswith("offene Raids")
    return dict(herkunft=korb["herkunft"], einkauf=korb["einkauf"], echt=echt, abgezogen=0, offen=list(korb["offen"]),
                zeilen=[dict(item_id=z["item_id"], name=z["name"], fehlt=z["fehlt"], kupfer=z["kauf"]["kupfer"], ah_stueck=z["kauf"]["ah_stueck"]) for z in korb["zeilen"] if z["fehlt"]])


def durchlauf(con, konfig, jetzt, budget=None, rezepte=None, m=None, u=None, eigene=None):
    """Der ganze Durchlauf. Gibt None zurueck, wenn es keinen Marktstand oder keine Rezepte gibt, sonst
    dict(budget, frei, gebunden, raid, gold, rezepte=[...], pruefzeilen=[...], ohne_zeilen, ohne_zeilen_kosten, kandidaten, zeit, alt,
    dauer_ms). ohne_zeilen: gewaehlte Rezepte, deren Zeilen nicht mehr in die Pruefzeilen passten (nur ganze Rezepte). Die Rezepte stehen
    in der Reihenfolge der Karten: erst, was aufgeht (hoechster Ueberschuss je eingesetztem Kupfer zuerst), dann der Rest.

    rezepte: Namen statt [investition] rezepte. eigene: die Rezepte eigener Charaktere dazunehmen (None = [investition] eigene_rezepte).

    budget (S20/S21): Ohne Angabe rechnet der Durchlauf mit dem Verfuegbaren (Gold aller Charaktere minus eiserne Reserve,
    reserve.verfuegbar_kupfer); [investition] budget_kupfer wird nicht mehr gelesen. Ein angegebenes Budget (Vorhaben, Replay, Test)
    gilt, ist aber nie groesser als das Verfuegbare, sobald ein Goldstand bekannt ist. budget_herkunft im Ergebnis:
    "verfuegbar" | "angegeben" | "angegeben, gekappt".
    """
    from . import reserve as reserve_m
    beginn = time.time()
    inv = konfig["investition"]
    r_lage = reserve_m.lage(con, konfig)
    if budget is None:
        budget, herkunft = r_lage["verfuegbar"], "verfuegbar"
    else:
        budget, herkunft = int(budget), "angegeben"
        if r_lage["gold"] is not None and budget > r_lage["verfuegbar"]:
            budget, herkunft = r_lage["verfuegbar"], "angegeben, gekappt"
    namen = list(inv["rezepte"] if rezepte is None else rezepte)
    eigene = bool(inv["eigene_rezepte"]) if eigene is None else eigene
    m = m or marktdaten.markt(con, konfig)
    if m is None:
        return None
    s = marktdaten.letzter_stand(con, m)
    if s is None:
        return None
    u = u if u is not None else marktdaten.uebersicht(con, m)
    haendler = {z[0]: z[1] for z in con.execute("SELECT s.schluessel, i.vendor_buy FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.vendor_buy>0")}
    kann = {}
    for z in con.execute("SELECT zauber, charakter FROM rezept_kann"):
        kann.setdefault(z[0], []).append(z[1].split("-")[0])
    liste, unbekannt, schon = [], [], set()
    for name in namen:
        r, zutaten = _rezept(con, name)
        if r is None or not zutaten:
            unbekannt.append(dict(rezept=name, zauber=None, urteil="unbekannt", auswahl=False, satz="Die Rezeptdatei kennt kein Rezept mit diesem Namen.", n=0, kosten=0,
                                  teile=[], rendite=None, status="nicht_gewaehlt", fest=True))
        elif r["zauber"] not in schon:
            schon.add(r["zauber"])
            liste.append((r, zutaten, True))
    vorauswahl = kandidaten(con, konfig, m, u, haendler, schon) if eigene else []
    liste += [(r, zutaten, False) for r, zutaten, _ in vorauswahl]
    if not liste and not unbekannt:
        return None
    buecher = {}
    # 0. Raidbedarf: Ist ein Raid angelegt, geht sein Einkauf zuerst vom Budget ab und nimmt die billigen Preisstufen mit.
    raid = _raid(con, konfig, jetzt, m, u)
    start, basis = budget, {}
    if raid and raid["echt"] and inv["raid_zuerst"]:
        raid["abgezogen"] = min(budget, raid["einkauf"])
        start = budget - raid["abgezogen"]
        for z in raid["zeilen"]:
            basis[z["item_id"]] = basis.get(z["item_id"], 0) + z["ah_stueck"]

    mindestgewinn = int(konfig["order"]["gewinn_je_order_min"])

    def rechne(r, zutaten, fest, frei, verbraucht):
        x = _rechne(con, konfig, jetzt, m, u, haendler, kann, r, zutaten, frei, verbraucht, buecher)
        x["fest"] = fest
        # Rezepte aus der Vorauswahl muessen dieselben Huerden nehmen wie die marktweiten Chancen: der Mindestgewinn je Geschaeft
        # und eine glaubwuerdige Absatzschaetzung. Was Rob selbst eingetragen hat, bleibt davon unberuehrt.
        if not fest and x["urteil"] == "lohnt":
            gruende = []
            if x["ueberschuss_markt"] < mindestgewinn:
                gruende.append("der Überschuss von %s liegt unter dem Mindestgewinn von %s je Geschäft" % (
                    marktdaten.rechnen_geld(x["ueberschuss_markt"]), marktdaten.rechnen_geld(mindestgewinn)))
            if x["absatz_unsicher"]:
                gruende.append("die Absatzschätzung ist unglaubwürdig (mehr als das Dreifache des gelisteten Bestands, Umlisten zählt mit)")
            if gruende:
                x.update(urteil="nebensache", auswahl=False, satz="Rechnerisch geht es auf, aber %s. %s" % (" und ".join(gruende), x["satz"]))
        return x
    # 1. Jedes Rezept fuer sich mit dem ganzen (nach dem Raid freien) Budget: So sind sie direkt vergleichbar.
    allein = [(rechne(r, zutaten, fest, start, dict(basis)), r, zutaten, fest) for r, zutaten, fest in liste]
    # 2. Zuteilen: Was aufgeht, bekommt der Reihe nach vom Budget; billige Preisstufen gibt es nur einmal.
    frei, verbraucht, aus, erster = start, dict(basis), [], True
    for x, r, zutaten, fest in sorted([a for a in allein if a[0]["auswahl"]], key=lambda a: (-a[0]["rendite"], a[0]["zauber"])):
        y = x if erster else rechne(r, zutaten, fest, frei, verbraucht)
        if y["auswahl"] and y["n"] > 0:
            erster = False
            y["status"] = "gewaehlt"
            frei -= y["kosten"]
            for t in y["teile"]:
                verbraucht[t["item_id"]] = verbraucht.get(t["item_id"], 0) + t["menge"]
            aus.append(y)
        else:
            x["status"] = "wartet"                                   # geht fuer sich auf, aber das Budget ist vergeben
            aus.append(x)
    rest = [a[0] for a in allein if not a[0]["auswahl"]]
    for x in rest:
        x["status"] = "nicht_gewaehlt"
    # Was nicht aufgeht: erst die fest eingetragenen Rezepte (Rob will sie sehen), dann nach dem kleinsten Verlust je Kupfer.
    rest.sort(key=lambda x: (not x["fest"], -(x["rendite"] if x["rendite"] is not None else -10**9)))
    aus += rest + unbekannt
    # 3. Erfolgskontrolle und Wochentage: was aus frueheren Rechnungen wurde. Fehlt die Tabelle noch, bleibt das leer.
    try:
        from . import invest_historie
        verdichtet = invest_historie.verdichtung(con, konfig, jetzt, m)
    except Exception:
        invest_historie, verdichtet = None, dict(je_rezept={}, je_urteil={}, faelle=0)
    for nr, x in enumerate(aus):
        if not x.get("zauber"):
            continue
        x["tage"], x["freitage"] = beobachtete_tage(con, m, x["produkt"]["item_id"])
        je = verdichtet["je_rezept"].get(x["zauber"])
        if invest_historie is not None:
            x["bilanz"] = dict(zaehler=(je or {}).get("lohnt"), text=invest_historie.bilanz_text((je or {}).get("lohnt")))
        if nr < 6 or x["fest"]:                                      # nur was auf einer Karte stehen kann
            teuer = max(x["teile"], key=lambda t: t["kupfer"]) if x["teile"] else None
            x["wochentag"] = dict(produkt=wochentage(con, m, x["produkt"]["item_id"]),
                                  zutat=dict(name=teuer["name"], muster=wochentage(con, m, teuer["item_id"])) if teuer else None)
            if je and invest_historie is not None:
                x["danach"] = invest_historie.buchungen_danach(con, x["produkt"]["item_id"], [t["item_id"] for t in x["teile"]], je["seit"])
    # Pruefzeilen: hoechstens PRUEFZEILEN, und nur ganze Rezepte (alle Zutatzeilen und die Produktzeile oder keine, F3).
    # gesamt bleibt die Hoechstgrenze Menge mal Grenzpreis; kosten ist der wirkliche Einkauf ueber die Preisstufen (ohne den
    # Haendlerteil), daran misst die Engine den Topf Handel (F2). rezept haelt die Zeilen eines Rezepts zusammen.
    zeilen, ohne = [], []
    for x in aus:
        if x["status"] != "gewaehlt":
            continue
        eigene = []
        for t in x["teile"]:
            grenze = t["grenzpreis"] or t["p10"]
            if t["ah_stueck"] > 0 and grenze:
                ah_kupfer = t["kupfer"] - t["haendler_stueck"] * (haendler.get("i:%d" % t["item_id"]) or 0)
                eigene.append(dict(item_id=t["item_id"], name=t["name"], menge=t["ah_stueck"], grenze=grenze, gesamt=t["ah_stueck"] * grenze, kosten=ah_kupfer,
                                   rezept=x["rezept"], wofuer=sprache.t("Zutat für ", "Reagent for ") + x["rezept"],
                                   hinweis="zusammen %s; %s" % (marktdaten.rechnen_geld(t["kupfer"]), t["text"])))
        eigene.append(dict(item_id=x["produkt"]["item_id"], name=x["produkt"]["name"], menge=x["stueck"], grenze=None, gesamt=None, rezept=x["rezept"], wofuer=sprache.t("Verkaufspreis prüfen", "Check sell price"),
                           hinweis="geht nur auf, wenn du für mindestens %s je Stück verkaufst" % marktdaten.rechnen_geld(x["mindestpreis"])))
        if len(zeilen) + len(eigene) <= PRUEFZEILEN or not zeilen:
            zeilen += eigene
            x["pruefzeilen"] = True
        else:
            x["pruefzeilen"] = False                                 # gewaehlt, aber ohne Zeile: steht in ohne_zeilen
            ohne.append(x)
    return dict(budget=budget, budget_herkunft=herkunft, reserve=r_lage["reserve"], verfuegbar=r_lage["verfuegbar"],
                frei=frei, gebunden=start - frei, raid=raid, gold=gold(con, konfig), rezepte=aus, pruefzeilen=zeilen,
                ohne_zeilen=len(ohne), ohne_zeilen_kosten=sum(x["kosten"] for x in ohne),
                kandidaten=len(vorauswahl), gerechnet=len(liste), erfolg=verdichtet["je_urteil"], erfolg_faelle=verdichtet["faelle"],
                zeit=s["quellzeit"], alt=jetzt - s["quellzeit"] > marktdaten.ALT_AB, dauer_ms=int((time.time() - beginn) * 1000))


def signale(con, konfig, m):
    """Produkte und Zutaten der besten Kandidaten fuer die Warteschlange des Sammlers: Sie bekommen Historie und Preisstufen zu
    jedem Marktstand, damit die naechste Rechnung auf belegten Mengen steht. Hoechstens SIGNAL_ITEMS Items, nur was am AH steht."""
    s = marktdaten.letzter_stand(con, m)
    if s is None:
        return []
    u = marktdaten.uebersicht(con, m)
    d = durchlauf(con, konfig, s["quellzeit"], m=m, u=u)
    aus, schon = [], set()
    for x in (d or {}).get("rezepte", [])[:SIGNALE]:
        if not x.get("zauber"):
            continue
        for i in [x["produkt"]["item_id"]] + [t["item_id"] for t in x["teile"]]:
            if i in u and i not in schon and len(aus) < SIGNAL_ITEMS:
                schon.add(i)
                aus.append((i, "Herstellung: " + x["rezept"]))
    return aus
