"""Gemeinsame Empfehlungen (Plan 12, "Cockpit und gemeinsame Empfehlungen", Schritte C0 und C1). Hier wird nur gelesen und gerechnet.

Eine Stelle sammelt, was die bestehenden Rechnungen empfehlen, bringt es in ein Format, loest Konflikte und ordnet. Neu gerechnet
wird hier nichts: Jede Quelle wird aufgerufen, ihr Ergebnis nur uebertragen. Das Format steht in doku\\Empfehlungsformat.md.

  Quellen      besuch (einstellen), lager (zum Haendler, behalten, pruefen, herstellen aus dem Lager), versorgung (kaufen fuer den
               Vorrat, farmen, Mindestbestand behalten), investition (herstellen, Zutaten nachsehen), schmiede (Herstellungsfall der Berufe aus [herstellung]),
               pruefliste (marktweite Chancen, Raidkorb offener Raids), listen (Profile-Listen-Plan P7: Vorrat, Wunsch, Wagen,
               Hinweis "fertig billiger als herstellen"; Format in doku\\Empfehlungsformat.md Abschnitt 6), engine (Wirtschaftsengine:
               die geltende Entscheidung je Einheit; fuer deren Items ersetzt sie die Zeilen von besuch, lager, listen und versorgung,
               die dann unter "verdraengt" stehen; auch Urteil "egal" ersetzt sie, ohne eigene Zeile). Jede Quelle fuer sich in
               try/except: Scheitert eine, bleibt der Rest, und ein Satz steht in fehler.
  Konflikte    in dieser Reihenfolge (Plan, Punkt 7):
    0. Keine Kaufzeile ohne Preisgrenze und Hoechsteinsatz (Plan 15): sie wird zu "pruefen" ohne Topf.
    1. Der reservierte Mindestbestand der Versorgung geht vor Verkauf und Verarbeitung desselben Items: Menge kleiner oder weg.
    1b. Eine lohnende Verarbeitung geht dem Rohverkauf ihrer eigenen Zutaten vor (wie lager.aktionen): Verkauf kleiner oder weg.
    2. Je Item hoechstens eine Kaufzeile. Der hoechste Rang bestimmt Zweck und Grenze, die Menge reicht bis zum groesseren Zielbestand;
       die Herkunft (Listen) beider Zeilen bleibt.
    3. Toepfe: Handel ohne festen Deckel (S20/S21: das Verfuegbare begrenzt; ordne(budget=...) setzt einen, was dann nicht mehr passt,
       faellt weg und steht unter verdraengt, ein Satz in fehler).
       Versorgung und Berufe nach [budget] (Standard: ohne Obergrenze): Zeilen darueber bleiben und sagen es im Warum.
    4. Dieselbe Kennung erscheint nur einmal.
  Rang         Stufen: Mindestbestand mit naher Frist, Verkauf aus dem Lager, Auffuellen des Vorrats, Herstellen, Handelskaeufe,
               der Rest. Innerhalb der Stufe nach Wert. Die fertige Liste ist durchnummeriert (1 = zuerst).
  Datenstand   Jede Zeile traegt datenstand und datenstand_grund (datenstand.zustand_aus_werten aus den Marktwerten ihres Items,
               _datenstand). Innerhalb einer Stufe rueckt eine eingeschraenkte Zeile nicht ueber eine gleichwertige mit vollen
               Daten (datenstand.sortiere). Sind alle voll (mit frischer Preisdatei), bleibt die Reihenfolge genau wie vorher.

"Nichts zu tun" ist ein gueltiges Ergebnis: Die Liste wird nie aufgefuellt.
"""

import datetime
import time

from .. import rechenlauf
from ..sprache import englisch, t
from ..sprache import t as _t          # in Funktionen mit einer eigenen Variablen t

FELDER = ("kennung", "aktion", "item", "item_id", "name", "qualitaet", "charakter", "menge", "zielbestand", "bestand", "grenze", "einsatz",
          "zweck", "topf", "rang", "grund", "warum", "preisstand", "gueltig_bis", "beleg", "faelle", "frist", "alternative", "ausgang", "quelle",
          "kurz", "herkunft", "fortschritt", "prioritaet", "bezahlbar",
          # Wirtschaftsengine (Quelle engine, doku\Wirtschaftsengine-Plan-2026-12-01.md Abschnitt 3); leer bei den anderen Quellen
          "alternativen", "grenzpreis", "rueckfall", "qualitaet_daten", "naechste_pruefung", "entscheidung",
          # Datenstand (VT7f, doku\Autonomie-Marktquelle-2026-12-01.md 5.3): voll, eingeschraenkt oder noch_nicht, dazu ein Satz
          "datenstand", "datenstand_grund")
KURZ_MAX = 60                      # kurz: hoechstens so viele Zeichen, Stichworte statt Satz (UX2, doku\Empfehlungsformat.md)
ZWECK_KURZ = {"versorgung": "Versorgung", "handel": "Handel", "lager": "Überschuss", "berufe": "Beruf"}
# Stichworte (Feld kurz, Risikowort der Engine) auf Englisch fuer Daten.lua (handel\sprache.py); die Seite bleibt deutsch.
STICHWORT_EN = {"Versorgung": "Supply", "Handel": "Trade", "Überschuss": "Surplus", "Beruf": "Profession", "wartet": "waiting", "halten": "hold",
                "ungeprüft": "unchecked", "verarbeiten": "process", "Mindestbestand": "minimum stock", "Zielbestand": "target stock",
                "Investition": "Investment", "Zutat": "Reagent", "Schmieden": "Smithing", "Herstellen": "Crafting", "Marktchance": "Market chance",
                "Raidzettel": "Raid sheet", "Fertig billiger": "cheaper ready-made", "Wiederverkauf": "Resale", "unter Zielpreis": "under target price",
                "Engine": "Engine", "Vorstufe": "Intermediate", "Bedarf": "needed", "offen": "open", "Produktion": "Production", "Zusatz": "Extra",
                "Wette": "Bet", "Wette (unsicher)": "Bet (uncertain)", "sicher": "sure", "unsicher": "uncertain", "egal": "no matter",
                "gleichwertig": "equal", "Daten dünn": "thin data", "Vorrat": "Supply", "kein Preis": "no price", "Item unbekannt": "unknown item",
                "wird gefarmt": "farmed", "Questitem": "quest item", "gebunden": "bound", "Raidstart": "raid start",
                # Woerter der Engine (entscheide.WORT)
                "verkaufen": "sell", "zum Händler": "vendor", "verarbeiten und verkaufen": "process and sell", "zukaufen (Investition)": "buy (investment)",
                "für den Bedarf herstellen": "craft for needs", "roh verkaufen und fertig kaufen": "sell raw, buy ready-made", "nichts tun": "do nothing",
                "gleichwertig, halten möglich": "equal, holding is fine", "unklar, halten möglich": "unclear, holding is fine"}
# Preislage (vorratskauf.preislage zustand) als Wort
LAGE_EN = {"teuer": "expensive", "günstig": "cheap", "normal": "normal", "zu wenig Daten": "too little data"}


def stichwort(w):
    """Ein Stichwort der geltenden Sprache: deutsch unveraendert, englisch nach STICHWORT_EN (unbekannt: unveraendert, z. B. Namen)."""
    return STICHWORT_EN.get(w, w) if englisch() and isinstance(w, str) else w
AKTIONEN = ("kaufen", "einstellen", "herstellen", "behalten", "haendler", "farmen", "pruefen")
ZWECKE = ("versorgung", "handel", "lager", "berufe")
AUSGAENGE = ("offen", "erledigt", "teilweise", "verfallen", "abgelehnt")
QUELLEN = ("besuch", "lager", "pruefliste", "versorgung", "investition", "schmiede", "listen", "engine")

# Stufen des Rangs; die Zahl ist der Rang vor dem Durchnummerieren.
FRIST, VERKAUF, AUFFUELLEN, HERSTELLEN, HANDEL, REST = 100, 200, 300, 400, 500, 600
GUELTIG_MARKT = 150 * 60          # so lange gilt eine Zeile nach ihrem Marktstand (wie marktdaten.ALT_AB)


ZUSTAND_FOLGE = ("offen", "gemeldet", "bestaetigt", "in_post", "unbekannt", "im_bestand")   # wie listen.ZUSTAENDE


def _tag(zeit):
    return time.strftime("%Y-%m-%d", time.localtime(zeit))


def _tagesende(zeit):
    """Mitternacht nach dem Tag von zeit (Ortszeit)."""
    d = datetime.date.fromtimestamp(zeit) + datetime.timedelta(days=1)
    return int(time.mktime(d.timetuple()))


def _tagesanfang(tag):
    return int(time.mktime(datetime.date.fromisoformat(tag).timetuple()))


def _nummer(schluessel):
    """Item-ID aus 'i:123'; Varianten ('i:1::2:3') bekommen die Nummer der Grundform."""
    try:
        return int(schluessel[2:].split("::")[0]) if schluessel and schluessel.startswith("i:") else None
    except ValueError:
        return None


def _geld(kupfer):
    """Betrag nach der Geldregel (handel\\geld.py, wie Seite und Spiel): "893g 48s", "17s 61c"; ohne Betrag "–"."""
    from handel import geld
    return geld.text(kupfer)


def neu(aktion, item, name, jetzt, quelle, zweck, grund, rang=REST, **felder):
    """Ein Datensatz im gemeinsamen Format. Fehlende Felder bekommen ihren leeren Wert; kennung entsteht aus Aktion, Item und Tag."""
    r = dict.fromkeys(FELDER)
    r.update(aktion=aktion, item=item, item_id=_nummer(item), name=name or item, zweck=zweck, quelle=quelle, grund=grund, rang=rang,
             warum=[], ausgang="offen", gueltig_bis=_tagesende(jetzt), herkunft=[])
    for k, w in felder.items():
        r[k] = w
    if not r["kennung"]:
        r["kennung"] = "%s|%s|%s" % (aktion, item or name, _tag(jetzt))
    return r


def kurz_text(*teile):
    """Stichworte fuer das Feld kurz: Teile mit Komma verbunden, leere fallen weg, hoechstens KURZ_MAX Zeichen. Keine Betraege
    und keine Stueckzahl (die stehen in eigenen Feldern und koennten sich durch Kuerzen aendern), kein Satz. Englisch: bekannte
    Stichworte nach STICHWORT_EN."""
    s = ", ".join(" ".join(str(stichwort(x)).split()) for x in teile if x and str(x).strip())
    if len(s) > KURZ_MAX:
        s = s[:KURZ_MAX - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return s


def _kurz_ersatz(r):
    """kurz fuer einen Datensatz ohne eigenes kurz (Quelle ohne Stichwort, von Hand gebaute Zeilen): der Zweck als ein Wort."""
    return kurz_text(ZWECK_KURZ.get(r.get("zweck"), r.get("zweck") or ""))


def _kauf(r):
    """Eine Zeile, die Gold ausgibt: kaufen oder nachsehen mit Topf."""
    return r["aktion"] in ("kaufen", "pruefen") and r["topf"] is not None


def _sauber(r):
    aus = {k: r.get(k) for k in FELDER}
    if not aus["kurz"]:
        aus["kurz"] = _kurz_ersatz(aus)
    if aus["herkunft"] is None:
        aus["herkunft"] = []
    return aus


# ---------------------------------------------------------------------------
# Quellen
# ---------------------------------------------------------------------------

def _einstellen_warum(netto, haendler, chance, wert, gebuehr):
    """Die drei Rechenzeilen einer Einstellung im Warum (auch nach dem Kuerzen neu geschrieben, _kuerze)."""
    return ["Erwartet nach Provision und Gebühren: %s; beim Händler: %s." % (_geld(netto), _geld(haendler)),
            "Verkaufschance %d %%; das Mehr gegenüber dem Händler, gewichtet: %s." % (round(chance * 100), _geld(wert)),
            "Einstellgebühr %s." % _geld(gebuehr)]


def _netto(menge, stueckpreis, chance, haendlerpreis, stunden):
    """rechnen.erwartetes_netto mit der Verkaufschance p statt der Quote (dieselbe Formel: R = (1 - p) / p). Gibt (netto, D) zurueck."""
    from . import rechnen
    d = rechnen.gebuehr(haendlerpreis, menge, stunden)
    return rechnen.netto_aus_brutto(int(menge * stueckpreis)) - int(round((1 - chance) / chance * d)), d


def _aus_besuch(con, konfig, jetzt, markt, posten, b):
    from . import pruefregel
    je_item = {p["item"]: p for p in posten}
    aus = []
    for c in b["charaktere"]:
        wer = c["name"].split("-")[0]
        for warten, liste in ((False, c["einstellungen"]), (True, c["wartet"])):
            for x in liste:
                p = je_item.get(x["item"], {})
                ab = pruefregel.untergrenze(p.get("H") or 0, p["N"]) if p.get("N") else None
                grund = t("%d Stück für %s je Stück einstellen, %d Std.", "Post %d at %s each, %d h.") % (x["menge"], _geld(x["preis"]), x["laufzeit"] or 0)
                warum = _einstellen_warum(x["netto"], x["haendler"], x["chance"], x["wert"], x["gebuehr"]) + [
                         "Preis am AH geprüft." if x["geprueft"] else "Preis aus der Preisdatei, am AH nicht geprüft."]
                if ab:
                    warum.append("Nicht unter %s je Stück einstellen (Untergrenze)." % _geld(ab))
                if warten:
                    grund += t(" Wartet: Die Einstellgebühr passt nicht mehr in das Gold von %s.", " Waiting: %s has not enough gold left for the deposit.") % wer
                r = neu("einstellen", x["item"], x["name"], jetzt, "besuch", "lager", grund, rang=VERKAUF + (50 if warten else 0), charakter=wer,
                        qualitaet=x.get("qualitaet"), menge=x["menge"], bestand=p.get("gesamt"), grenze=ab, preisstand=b["preisstand"],
                        gueltig_bis=(b["preisstand"] or jetzt) + GUELTIG_MARKT, beleg="gemessen" if x["geprueft"] else "geschätzt",
                        faelle=(p.get("verkaeufe") or (None,))[0], alternative="Händler: %s" % _geld(x["haendler"]), warum=warum,
                        kurz=kurz_text("Überschuss", "wartet" if warten else ""))
                r["_wert"] = x["wert"]
                r["_zahlen"] = dict(potenzial=x["wert"], markt=p.get("min"), preis=x["preis"], laufzeit=x["laufzeit"], gebuehr=x["gebuehr"], erloes=x["netto"],
                                    haendler=x["haendler"], chance=x["chance"], frei=p.get("menge"), geprueft=x["geprueft"], wartet=warten)
                aus.append(r)
    return aus


def _basis(p):
    """Was _kuerze braucht, um einen Posten aus dem Lager fuer eine kleinere Menge neu zu rechnen (wie lager.bewerte_posten)."""
    from . import rechnen
    return dict(H=p.get("H") or 0, chance=p.get("p"), stueckpreis=(p["N"] * rechnen.S_MITTEL) if p.get("N") else 0)


def _aus_lager(con, konfig, jetzt, markt, posten, rezepte):
    stand = markt.zeit.get("min")
    bis = (stand or jetzt) + GUELTIG_MARKT
    aus = []
    for p in posten:
        if p.get("markierung") in ("behalten", "reserviert"):
            continue
        wer = max(sorted(p["orte"]), key=lambda k: p["orte"][k])[0].split("-")[0] if p.get("orte") else None
        gemein = dict(qualitaet=p.get("qualitaet"), menge=p["menge"], bestand=p.get("gesamt"), preisstand=stand, gueltig_bis=bis, charakter=wer)
        if p["aktion"] == "haendler" and (p.get("haendler") or 0) > 0:
            r = neu("haendler", p["item"], p["name"], jetzt, "lager", "lager", _haendler_grund(p["menge"], p["haendler"]), rang=VERKAUF,
                    beleg="gemessen", alternative="Am AH einstellen: erwartet %s" % _geld(p.get("netto")), warum=[p.get("text") or ""],
                    kurz=kurz_text("Überschuss"), **gemein)
            r["_wert"] = p["haendler"]
            r["_zahlen"] = dict(potenzial=p["haendler"], markt=p.get("min"), erloes=p["haendler"], haendler=p["haendler"], ah_erwartet=p.get("netto"), frei=p["menge"])
            r["_basis"] = _basis(p)
        elif p["aktion"] == "halten":
            r = neu("behalten", p["item"], p["name"], jetzt, "lager", "lager", _halten_grund(p), rang=REST + 50,
                    beleg="geschätzt", alternative=("Händler: %s" % _geld(p["menge"] * p["H"])) if p.get("H") else None, warum=[],
                    kurz=kurz_text("Überschuss", "halten"), **gemein)
            r["_wert"] = 0
            r["_zahlen"] = dict(markt=p.get("min"), frei=p["menge"], haendler=(p["menge"] * p["H"]) if p.get("H") else None)
        elif p["aktion"] == "ah_pruefen":
            r = neu("pruefen", p["item"], p["name"], jetzt, "lager", "lager", t("Lohnt sich vermutlich am AH; erst den Preis dort ansehen.",
                                                                               "Probably worth it at the AH; check the price there first."), rang=REST,
                    beleg="geschätzt", warum=[p.get("text") or "", "Erwartet ohne Prüfung: %s mehr als beim Händler." % _geld(p.get("vorteil"))],
                    kurz=kurz_text("Überschuss", "ungeprüft"), **gemein)
            r["_wert"] = p.get("vorteil") or 0
            r["_zahlen"] = dict(potenzial=p.get("vorteil"), markt=p.get("min"), erloes=p.get("netto"), frei=p["menge"])
            r["_basis"] = _basis(p)
        else:
            continue                                   # "ah" kommt ueber besuch, sammeln und Unklares bleiben draussen
        aus.append(r)
    for x in rezepte:
        if not x["lohnt"]:
            continue
        wer = ", ".join(n.split("-")[0] for n in x.get("kann") or []) or None
        r = neu("herstellen", x["produkt"]["item"], x["produkt"]["name"], jetzt, "lager", "lager",
                t("%d × %s herstellen, bringt %s mehr als die Zutaten roh.", "Craft %d × %s, brings %s more than the raw reagents.") % (
                    x["mal"], x["rezept"], _geld(x["vorteil"])), rang=HERSTELLEN,
                charakter=wer, qualitaet=x["produkt"].get("qualitaet"), menge=x["stueck"], preisstand=stand, gueltig_bis=bis, beleg="geschätzt",
                alternative="Zutaten direkt verkaufen: %s" % _geld(x["aufgegeben"]), kurz=kurz_text("Überschuss", "verarbeiten"),
                warum=["Produkt nach Provision und Gebühren: %s." % _geld(x["netto"]), "Zutaten roh: %s; beim Händler zu kaufen: %s." % (_geld(x["aufgegeben"]), _geld(x["kauf"]))]
                + ["%d × %s (%s)" % (t["menge"], t["name"], t["weg"]) for t in x["teile"]])
        r["_wert"] = x["vorteil"]
        r["_zutaten"] = [(t["item"], t["menge"]) for t in x["teile"] if "haendler" in t]
        r["_zahlen"] = dict(potenzial=x["vorteil"], kosten=x["aufgegeben"] + x["kauf"], erloes=x["netto"], aufgegeben=x["aufgegeben"], kauf=x["kauf"],
                            fehlt=sum(t["menge"] for t in x["teile"] if "haendler" not in t), mal=x["mal"])
        aus.append(r)
    return aus


def _haendler_grund(menge, kupfer):
    return t("%d Stück zum Händler, bringt %s.", "Vendor %d, brings %s.") % (menge, _geld(kupfer))


def _halten_grund(p):
    """Grund einer Zeile "behalten" aus dem Lager. Deutsch mit dem Satz der Lagerliste; englisch nach der Regel (der Satz der Lagerliste
    ist deutsch und kann aus einer gespeicherten Entscheidung der Engine stammen)."""
    if not englisch():
        return "Nicht verkaufen: " + (p.get("text") or "Preis steht unter dem Üblichen.")
    if p.get("regel") == 6:
        return "Do not sell: the price is well below usual, and it sells well otherwise."
    if p.get("regel") == 7:
        return "Do not sell: offers are below your price floor."
    if p.get("engine"):
        return "Do not sell: the engine says hold."
    return "Do not sell: the price is below usual."


BELEG_KATALOG = {"gemessen": "gemessen", "nachgelesen": "nachgelesen", "vermutet": "vermutet"}


def _aus_versorgung(con, konfig, jetzt, stand, zettel):
    from . import vorratskauf
    v = konfig["versorgung"]
    frist = zettel["frist"]
    nah = frist["tage"] is not None and frist["tage"] <= v["frist_nah_tage"]
    katalog = {it["schluessel"]: it for it in stand["items"] if it["schluessel"]}
    aus = []
    for i, z in enumerate(zettel["posten"]):
        it = katalog.get(z["schluessel"], {})
        grenze = z["grenze"]
        einsatz = z["kosten"] if z["kosten"] is not None else (z["menge"] * grenze if grenze is not None else None)
        warum = ["Bestand %d · Mindest %d · Ziel %d · Höchst %d." % (z["bestand"], z["mindest"], z["ziel"], z["hoechst"]),
                 "Regel: %s; Preislage: %s%s." % (z["regel"], z["zustand_preis"], (", %d %% gegen die Mitte von %s" % (round(z["abstand"] * 100), _geld(z["mitte"])))
                                                   if z["abstand"] is not None else ""),
                 "Bedarf im Katalog: %s." % BELEG_KATALOG.get(it.get("beleg"), "unbekannt")]
        if z.get("fuer"):                               # Zutat einer Herstell-Aufgabe des Zettels (S10, herstellweg)
            warum = [z["grund"]]
        if z["kosten"] is None:
            warum.append("Das Orderbuch deckt die Menge nicht ganz; der Höchsteinsatz ist Menge mal Grenze.")
        r = neu("kaufen", z["schluessel"], z["name"], jetzt, "versorgung", "versorgung", z["grund"],
                rang=FRIST if z["regel"] == "mindest" and nah else AUFFUELLEN, qualitaet=z["qualitaet"], menge=z["menge"],
                zielbestand=z["bestand"] + z["menge"], bestand=z["bestand"], grenze=grenze, einsatz=einsatz, topf="versorgung",
                preisstand=z["geprueft"], beleg="gemessen" if z["geprueft"] else "geschätzt", faelle=z["tage"] or None,
                frist=frist["datum"] if z["regel"] == "mindest" else None, warum=warum, kurz=z.get("kurz") or vorratskauf.kurz_zeile(z))
        r["_wert"] = -i                                 # Reihenfolge des Zettels: Regel, dann teuerster Posten zuerst
        r["_zahlen"] = dict(markt=z["preis"], preislage=z["zustand_preis"], abstand=z["abstand"], mitte=z["mitte"], regel=z["regel"])
        if z.get("fuer"):
            r["_zutat_menge"] = z.get("fuer_menge") or z["menge"]       # so viel ist Zutat einer Herstell-Aufgabe (_engine_ersetzt)
            r["_zutat_fuer"] = z["fuer"]
        aus.append(r)
    # Herstell-Aufgaben des Zettels (S10, herstellweg): selbst herstellen ist billiger als fertig kaufen; die fehlenden Zutaten stehen
    # als eigene Posten oben. _zutaten: was aus dem eigenen Lager verarbeitet wird (geht vor dem Rohverkauf, Regel 1b in ordne).
    for i, z in enumerate(zettel.get("herstellen") or []):
        r = neu("herstellen", z["schluessel"], z["name"], jetzt, "versorgung", "versorgung", z["grund"],
                rang=FRIST if z["regel"] == "mindest" and nah else AUFFUELLEN, qualitaet=z["qualitaet"], menge=z["menge"],
                zielbestand=z["bestand"] + z["menge"], bestand=z["bestand"], topf="versorgung", preisstand=z["geprueft"], beleg="geschätzt",
                frist=frist["datum"] if z["regel"] == "mindest" else None, kurz=z.get("kurz") or vorratskauf.kurz_zeile(z),
                warum=["Bestand %d · Mindest %d · Ziel %d · Höchst %d." % (z["bestand"], z["mindest"], z["ziel"], z["hoechst"]),
                       "Herstellen: %s (%d Herstellungen); fertig kaufen: %s." % (_geld(z["kosten_herstellen"]), z["herstellungen"] or 0, _geld(z["kosten_fertig"]))]
                + ["Zutat %s: %d gebraucht, %d aus dem Lager, %d kaufen." % (x["name"], x["bedarf"], x["eigen"], x["fehlt"]) for x in z["zutaten"]])
        r["_wert"] = -i
        r["_zutaten"] = [(x["item"], x["eigen"]) for x in z["zutaten"] if x["eigen"]]
        r["_zahlen"] = dict(kosten=z["kosten_herstellen"], mal=z["herstellungen"], zukauf=sum(x["kupfer"] for x in z["zutaten"]),
                            aufgegeben=sum(x["wert"] for x in z["zutaten"]), fehlt=sum(x["fehlt"] for x in z["zutaten"]))
        aus.append(r)
    # Posten einer ungeprueften Vorlage (vorratskauf.zettel, ungeprueft): nie eine gesicherte Kaufempfehlung, nur nachsehen
    # (ohne Topf: verplant kein Gold), wie die ungeprueften Vorratszeilen der Listen (_eigenbedarf).
    vl = stand.get("vorlage") or {}
    for i, z in enumerate(zettel.get("ungeprueft") or []):
        grenze = z["grenze"]
        r = neu("pruefen", z["schluessel"], z["name"], jetzt, "versorgung", "versorgung",
                _ungeprueft_grund(z["menge"]),
                rang=REST + 20, qualitaet=z["qualitaet"], menge=z["menge"], zielbestand=z["bestand"] + z["menge"], bestand=z["bestand"],
                grenze=grenze, einsatz=z["kosten"] if z["kosten"] is not None else (z["menge"] * grenze if grenze is not None else None),
                preisstand=z["geprueft"], beleg="vermutet",
                warum=["Bestand %d · Mindest %d · Ziel %d · Höchst %d." % (z["bestand"], z["mindest"], z["ziel"], z["hoechst"]),
                       "Ungeprüft: Wirkung und Menge der Vorlage %s sind im Spiel nicht belegt." % (vl.get("name") or "")],
                kurz=kurz_text("Versorgung", "ungeprüft"), kennung="pruefen|%s|%s|ungeprueft" % (z["schluessel"], _tag(jetzt)))
        r["_wert"] = -i
        aus.append(r)
    for z in zettel["warten"]:
        it = katalog.get(z["schluessel"], {})
        if it.get("herkunft") == "farmen" and z["bestand"] < z["mindest"]:
            r = neu("farmen", z["schluessel"], z["name"], jetzt, "versorgung", "versorgung", t("%d Stück farmen bis zum Mindestbestand %d.", "Farm %d up to the minimum stock of %d.") % (
                    z["mindest"] - z["bestand"], z["mindest"]),
                    rang=FRIST if nah else REST, qualitaet=z["qualitaet"], menge=z["mindest"] - z["bestand"], zielbestand=z["mindest"], bestand=z["bestand"],
                    beleg="geschätzt", frist=frist["datum"], warum=[z["grund"]], kurz=kurz_text("Mindestbestand"),
                    kennung="farmen|%s|%s" % (z["schluessel"] or z["name"], _tag(jetzt)))
            r["_wert"] = 0
            aus.append(r)
    # Der Mindestbestand, soweit er im Lager liegt, bleibt liegen: die Vorrat-Reserve aus listen.bedarf (dieselbe Zahl wie
    # versorgung.reserviert und lager.raid_bedarf; ohne Listen der alte Rechenweg).
    try:
        from . import listen
        reserve = {i: b["vorrat_reserve"] for i, b in listen.bedarf(con, konfig, jetzt).items()}
    except Exception:
        reserve = None
    for it in stand["items"]:
        n = min(it["bestand"], reserve.get(it["schluessel"], it["mindest"]) if reserve is not None else it["mindest"])
        if not it["schluessel"] or n <= 0:
            continue
        r = neu("behalten", it["schluessel"], it["name"], jetzt, "versorgung", "versorgung", t("%d Stück für die Versorgung behalten (Mindestbestand %d).",
                                                                                              "Keep %d for your supplies (minimum stock %d).") % (n, it["mindest"]),
                rang=REST + 40, qualitaet=it["qualitaet"], menge=n, zielbestand=it["mindest"], bestand=it["bestand"],
                beleg="geschätzt", warum=["Bestand %d · Mindest %d · Ziel %d." % (it["bestand"], it["mindest"], it["ziel"])], kurz=kurz_text("Mindestbestand"))
        r["_wert"] = 0
        aus.append(r)
    return aus


def _ungeprueft_grund(menge):
    return t("%d Stück nachsehen: die Vorlage ist ungeprüft, darum keine gesicherte Empfehlung.",
             "Check %d: the template is unchecked, so this is no safe recommendation.") % menge


def _aus_investition(con, konfig, jetzt, d):
    """Die Pruefzeilen des Investitionsdurchlaufs: Zutaten nachsehen (Topf Handel) und das Produkt herstellen."""
    if not d:
        return []
    rezepte = {x["produkt"]["item_id"]: x for x in d["rezepte"] if x.get("status") == "gewaehlt" and x.get("zauber")}
    bis = (d["zeit"] or jetzt) + GUELTIG_MARKT
    aus = []
    for i, z in enumerate(d["pruefzeilen"]):
        schluessel = "i:%d" % z["item_id"]
        if z["grenze"] is None:
            x = rezepte.get(z["item_id"]) or {}
            bilanz = x.get("bilanz") or {}
            r = neu("herstellen", schluessel, z["name"], jetzt, "investition", "handel",
                    (t("%d × %s herstellen und für mindestens %s je Stück verkaufen.", "Craft %d × %s and sell for at least %s each.") % (
                        x["n"], x["rezept"], _geld(x["mindestpreis"]))) if x else z["hinweis"],
                    rang=HERSTELLEN, menge=z["menge"], preisstand=d["zeit"], gueltig_bis=bis, beleg="geschätzt",
                    faelle=(bilanz.get("zaehler") or {}).get("faelle") or None, charakter=", ".join(x.get("kann") or []) or None,
                    warum=([x["satz"], "Einkauf %s für %d Stück." % (_geld(x["kosten"]), x["stueck"])] if x else []) + [z["hinweis"]]
                    + ([bilanz["text"]] if bilanz.get("text") else []),
                    alternative="Nicht herstellen: nichts einkaufen", kurz=kurz_text("Handel", "Investition"))
            r["_wert"] = x.get("ueberschuss_markt") or 0
            um = x.get("ueberschuss_markt")
            r["_zahlen"] = dict(potenzial=um, kosten=x.get("kosten"), erloes=(x["kosten"] + um) if um is not None and x.get("kosten") is not None else None,
                                markt=x.get("preis_markt"), mindestpreis=x.get("mindestpreis"), fehlt=sum(t.get("rest") or 0 for t in x.get("teile") or ()) if x else None)
        else:
            r = neu("pruefen", schluessel, z["name"], jetzt, "investition", "handel", t("%s: bis %d Stück, höchstens %s je Stück.", "%s: up to %d, at most %s each.") % (
                    z["wofuer"], z["menge"], _geld(z["grenze"])),
                    rang=HANDEL, menge=z["menge"], grenze=z["grenze"], einsatz=z["gesamt"], topf="handel", preisstand=d["zeit"], gueltig_bis=bis,
                    beleg="geschätzt", warum=[z["hinweis"], "Investitionsdurchlauf mit %s Budget." % _geld(d["budget"])], kurz=kurz_text("Handel", "Zutat"))
            r["_wert"] = -i
            r["_kosten"] = z.get("kosten")              # wirklicher Einkauf ueber die Preisstufen: daran misst Regel 3 den Topf
        r["_rezept"] = z.get("rezept")                   # Regel 3 behaelt oder streicht alle Zeilen eines Rezepts gemeinsam
        aus.append(r)
    return aus


def _aus_schmiede(con, konfig, jetzt, faelle):
    """Der beste Herstellungsfall (Quelle 'schmiede', der Schluessel bleibt): das Produkt herstellen und fehlende Zutaten nachsehen
    (wie marktdaten.pruefliste). 'Schmieden' steht nur im Text, wenn das Rezept zur Schmiedekunst gehoert."""
    f = next((f for f in faelle or [] if f["auswahl"] and (f["vorteil"] or 0) > 0), None)
    if f is None:
        return []
    from . import marktdaten
    p = f["produkt"]
    bis = (f["zeit"] or jetzt) + GUELTIG_MARKT
    schmieden = marktdaten.ist_schmieden(f.get("beruf"))
    aus = []
    r = neu("herstellen", "i:%d" % p["item_id"], p["name"], jetzt, "schmiede", "handel", t("%s %s: bringt %s mehr als der Rohverkauf der Zutaten.",
                                                                                         "%s (%s): brings %s more than selling the reagents raw.") % (
                f["rezept"], t("schmieden" if schmieden else "herstellen", "smith" if schmieden else "craft"), _geld(f["vorteil"])),
            rang=HERSTELLEN, menge=f["stueck"], preisstand=f["zeit"], gueltig_bis=bis, beleg="gemessen" if f["verkauf"].get("stueck") else "geschätzt",
            faelle=f["verkauf"].get("stueck") or None, alternative="Zutaten roh verkaufen: %s" % _geld(f["roh"]),
            warum=["Zukauf %s, eigene Zutaten roh %s." % (_geld(f["zukauf"]), _geld(f["roh"]))] + list(f["offen"]), kurz=kurz_text("Handel", "Schmieden" if schmieden else "Herstellen"))
    r["_wert"] = f["vorteil"]
    r["_zutaten"] = [("i:%d" % z["item_id"], z["habe"]) for z in f["zutaten"] if z["habe"] > 0]
    r["_zahlen"] = dict(potenzial=f["vorteil"], kosten=(f["zukauf"] or 0) + (f["roh"] or 0), erloes=(f.get("erloes") or {}).get("markt"), zukauf=f["zukauf"],
                        aufgegeben=f["roh"], fehlt=sum(z["fehlt"] for z in f["zutaten"]))
    aus.append(r)
    for i, z in enumerate(f["zutaten"]):
        k = z["kauf"]
        menge = k["ah_stueck"] + k["rest"]
        grenze = k.get("grenzpreis") or z["p10"]
        if menge <= 0:
            continue
        r = neu("pruefen", "i:%d" % z["item_id"], z["name"], jetzt, "schmiede", "handel", t("Zutat für %s: bis %d Stück, höchstens %s je Stück.",
                                                                                           "Reagent for %s: up to %d, at most %s each.") % (f["rezept"], menge, _geld(grenze)),
                rang=HANDEL + 30, menge=menge, grenze=grenze, einsatz=(menge * grenze) if grenze else None, topf="handel", preisstand=f["zeit"], gueltig_bis=bis,
                beleg="geschätzt", warum=[k.get("text") or ""], kurz=kurz_text("Handel", "Zutat"))
        r["_wert"] = -i
        aus.append(r)
    return aus


def _aus_pruefliste(con, konfig, jetzt, m, u):
    """Marktweite Chancen (die drei besten, wie marktdaten.pruefliste) und der Raidkorb offener Raids. Der Beispielkorb aus
    einstellungen.toml zaehlt nicht: Der Katalog der Versorgung ersetzt ihn."""
    from . import marktdaten
    s = marktdaten.letzter_stand(con, m)
    zeit = s["quellzeit"] if s else None
    bis = (zeit or jetzt) + GUELTIG_MARKT
    aus = []
    liste, _ = marktdaten.chancen(con, konfig, jetzt, m, u)
    for i, c in enumerate(liste[:3]):
        r = neu("pruefen", "i:%d" % c["item_id"], c["name"], jetzt, "pruefliste", "handel", t("Chance: %s. Bis %d Stück, höchstens %s je Stück.",
                                                                                             "Chance: %s. Up to %d, at most %s each.") % (c["grund"], c["menge"], _geld(c["kaufgrenze"])),
                rang=HANDEL + 60, menge=c["menge"], grenze=c["kaufgrenze"], einsatz=c["gesamt"], topf="handel", preisstand=zeit, gueltig_bis=bis, beleg="geschätzt",
                warum=["Erwartet: %s." % _geld(c.get("gold")), "Dagegen spricht: %s" % c["verwerfen"]]
                + (["Orderbuch älter als der Marktstand, Menge geschätzt."] if c["beleg"].get("orderbuch_alt") else []), kurz=kurz_text("Handel", "Marktchance"))
        r["_wert"] = c.get("gold") or 0
        r["_zahlen"] = dict(potenzial=c.get("gold"), markt=(c.get("beleg") or {}).get("min"),
                            erloes=(c["einsatz"] + c["gold"]) if c.get("einsatz") is not None and c.get("gold") is not None else None)
        aus.append(r)
    korb = marktdaten.fall_raidkorb(con, konfig, jetzt, m, u)
    if korb and korb["herkunft"].startswith("offene Raids"):
        for z in korb["zeilen"]:
            k = z["kauf"]
            menge = k["ah_stueck"] + k["rest"]
            grenze = k.get("grenzpreis") or z["p10"]
            if not z["fehlt"] or menge <= 0:
                continue
            r = neu("kaufen", "i:%d" % z["item_id"], z["name"], jetzt, "pruefliste", "versorgung", t("Für den Raid: %d Stück fehlen, höchstens %s je Stück.",
                                                                                                    "For the raid: %d missing, at most %s each.") % (menge, _geld(grenze)),
                    rang=AUFFUELLEN, menge=menge, zielbestand=z["soll"], bestand=z["habe"], grenze=grenze, einsatz=(menge * grenze) if grenze else None, topf="versorgung",
                    preisstand=zeit, beleg="geschätzt", warum=["Soll %d, im Lager %d; zusammen etwa %s." % (z["soll"], z["habe"], _geld(k["kupfer"])), k.get("text") or ""],
                    kurz=kurz_text("Raidzettel"))
            r["_wert"] = 0
            r["_zahlen"] = dict(markt=z.get("p10"))
            aus.append(r)
    return aus


# ---------------------------------------------------------------------------
# Quelle "listen" (Profile-Listen-Plan P7): jede persoenliche Liste ist eine Quelle der Engine
# ---------------------------------------------------------------------------

# Topf und Zweck je Zweck eines Wagens. Vorrat, Wunsch und Auffuell-Wagen gehoeren immer zur Versorgung.
LISTEN_TOPF = dict(raid="versorgung", versorgung="versorgung", frei="versorgung", produktion="handel", verkauf="handel", beruf="berufe")
ART_WORT = dict(vorrat="Vorrat", wagen="Wagen", wunsch="Wunsch")
ART_WORT_EN = dict(vorrat="Supply", wagen="Cart", wunsch="Wish")
LEER_PREIS = dict(preis=None, mitte=None, abstand=None, tage=0, zustand="zu wenig Daten", zeit=None, teuer_ab=None, guenstig_bis=None)


def _preise(con, konfig, jetzt, mk, schluessel):
    """Preis heute und Preislage eines Items wie im Einkaufszettel (vorratskauf.preislage), dazu teuer_ab (hoechster Preis, der
    noch nicht teuer ist) und guenstig_bis (hoechster Preis, der noch guenstig ist). Ohne oeffentlichen Marktstand gilt der Preis
    der TSM-Preisdatei (Mindestpreis); ein Haendler, der billiger verkauft, gilt vor dem AH."""
    import math
    from . import vorratskauf
    v = konfig["versorgung"]
    try:
        pl = dict(LEER_PREIS, **vorratskauf.preislage(con, konfig, _nummer(schluessel), jetzt))
    except Exception:
        pl = dict(LEER_PREIS)
    z = mk.zeile(schluessel) if mk is not None else {}
    if pl["preis"] is None and z.get("min"):
        pl.update(preis=z["min"], zeit=mk.zeit.get("min"))
    if z.get("HE") and (pl["preis"] is None or z["HE"] < pl["preis"]):
        pl.update(preis=z["HE"], zeit=pl["zeit"] or jetzt, haendler=True)
    mitte = pl["mitte"] if pl["zustand"] != "zu wenig Daten" else None
    if mitte:
        pl["teuer_ab"] = int(math.ceil(mitte * (1 + v["teuer_ueber"]))) - 1
        pl["guenstig_bis"] = int(math.floor(mitte * (1 - v["guenstig_unter"])))
    pl["name"], pl["qualitaet"] = z.get("name"), z.get("qualitaet")
    return pl


def _abgedeckt(con, konfig, jetzt):
    """Vorratslisten, die schon der Einkaufszettel rechnet (Quelle versorgung): die Liste des Standardprofils, ohne Profil der
    Katalog versorgung.toml (liste_id None)."""
    from . import listen, vorlagen
    if not vorlagen.profile(con):
        return {None}
    p = vorlagen.standard_profil(con, konfig)
    if p is None:
        return set()
    return {l["id"] for l in listen.offene_listen(con, "vorrat", jetzt) if l["profil_id"] == p["id"]}


def _item_nach_name(con, name):
    z = con.execute("SELECT s.schluessel FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.name=? AND s.schluessel NOT LIKE '%::%'",
                    (name,)).fetchall()
    return z[0][0] if len(z) == 1 else None


def _ungeprueft(con, konfig, jetzt):
    """Was nie als gesicherte Empfehlung gilt: (Listen, Items je Liste). Eine Vorratsliste ist ungeprueft, wenn die Vorlage ihres
    Profils nicht geprueft ist (vorlagen.toml geprueft = false oder fehlt); in einer gepruefen Vorlage gilt ein Item als ungeprueft,
    wenn dort ausdruecklich geprueft = false steht. Listen ohne Profil hat Rob selbst angelegt: sie gelten als geprueft."""
    from . import listen, vorlagen
    ganze, items = set(), {}
    je_profil = {}
    for l in listen.offene_listen(con, "vorrat", jetzt):
        if l["profil_id"]:
            je_profil.setdefault(l["profil_id"], []).append(l["id"])
    for p in vorlagen.profile(con):
        lids = je_profil.get(p["id"]) or []
        v = vorlagen.finde(konfig, p["vorlage"])
        if not lids or v is None:
            continue
        if not v["geprueft"]:
            ganze.update(lids)
            continue
        schl = set()
        for it in v["roh"].get("item") or []:
            if isinstance(it, dict) and it.get("geprueft") is False:
                s = ("i:%d" % it["id"]) if isinstance(it.get("id"), int) else _item_nach_name(con, it.get("name"))
                if s:
                    schl.add(s)
        for lid in lids:
            items[lid] = schl
    return ganze, items


def _katalog_art(con, konfig):
    """{item: herkunft} aus den Katalogen aller Profile (ohne Profil: versorgung.toml): farmen, quest, gebunden oder herstellen (S10:
    Ausgangsweg des Vergleichs in herstellweg); sonst fehlt das Item."""
    from . import versorgung, vorlagen
    aus = {}
    for p in vorlagen.profile(con) or [None]:
        try:
            _, zz = versorgung._grundlage(con, konfig, p)
        except Exception:
            continue
        for z in zz:
            e = z["e"]
            art = e["herkunft"] if e["herkunft"] in ("farmen", "quest") else ("gebunden" if e["gebunden"] else (
                "herstellen" if e["herkunft"] == "herstellen" else None))
            if z["schluessel"] and art:
                aus.setdefault(z["schluessel"], art)
    return aus


def _beleg_zustaende(con):
    try:
        return {z[0]: z[1] for z in con.execute("SELECT id, zustand FROM kauf_beleg")}
    except Exception:
        return {}


def _herkunft(l, z_id, bedarf, menge=None):
    return dict(liste_id=l.get("liste_id", l.get("id")), zeile_id=z_id, liste=l.get("liste") or l.get("name"), art=l["art"], zweck=l.get("zweck"),
                bedarf=bedarf, menge=menge)


def _vereinige(a, b):
    """Herkunftslisten zweier Zeilen ohne Doppel (je Liste, Zeile und Bedarfsart einmal)."""
    aus, schon = [], set()
    for h in list(a or []) + list(b or []):
        k = (h.get("liste_id"), h.get("zeile_id"), h.get("bedarf"))
        if k not in schon:
            schon.add(k)
            aus.append(h)
    return aus


def _ziele(vorrat):
    """Mindest, Ziel, Hoechst aus Vorratszeilen eines Items: gemeinsamer Vorrat zaehlt mit dem groessten Wert, exklusive Zeilen
    werden addiert, je Alternativgruppe einmal (wie listen.bedarf)."""
    geteilt = [v for v in vorrat if not v["exklusiv"]]
    gruppen = {}
    for v in vorrat:
        if v["exklusiv"]:
            gruppen.setdefault(v["gruppe"] or ("zeile", v["zeile_id"], v["liste"]), []).append(v)
    werte = {}
    for f in ("min", "ziel", "max"):
        werte[f] = max((v[f] or 0 for v in geteilt), default=0) + sum(max(v[f] or 0 for v in g) for g in gruppen.values())
    return werte


def _bedarf_item(vorrat, auff, B):
    """Menge fuer ein Item aus Vorrat und Auffuell-Wagen. B: Bestand plus unterwegs, ohne Gekauftes fuer Zusatzbedarf.
    Gibt dict(min, ziel, max, mindest (fehlt bis zum Mindestbestand), auffuellen (Wagen, offen und nicht durch Bestand gedeckt),
    grund (das groessere von beiden), luecke (bis zum Ziel, nie ueber das Hoechst)) zurueck."""
    t = _ziele(vorrat)
    mindest = max(0, t["min"] - B)
    soll = sum(w["menge"] for w in auff)
    a = min(sum(w["offen"] for w in auff), max(0, soll - B))
    grund = max(mindest, a)
    luecke = max(0, min(t["ziel"], t["max"]) - B - grund)
    return dict(t, mindest=mindest, auffuellen=a, grund=grund, luecke=luecke)


def _auffuellen_preis(konfig, pl, n):
    """Ob das Auffuellen bis zum Ziel heute lohnt (Regeln billig und guenstig des Einkaufszettels): (regel, grenze) oder (None, None).
    billig: alle n Stueck zusammen hoechstens [versorgung] billig_grenze_kupfer und der Preis nicht teuer. guenstig: Preislage
    guenstig, Grenze der hoechste Preis, der noch guenstig ist."""
    if n <= 0 or pl["preis"] is None or pl["zustand"] == "teuer":
        return None, None
    if n * pl["preis"] <= konfig["versorgung"]["billig_grenze_kupfer"]:
        return "billig", pl["teuer_ab"] or pl["preis"]
    if pl["zustand"] == "günstig" and pl["guenstig_bis"]:
        return "günstig", pl["guenstig_bis"]
    return None, None


def _lage_kurz(pl):
    if pl["zustand"] in ("teuer", "günstig") and pl["abstand"] is not None:
        zustand = LAGE_EN.get(pl["zustand"], pl["zustand"]) if englisch() else pl["zustand"]
        return "%s %s%d %%" % (zustand, "+" if pl["abstand"] >= 0 else "−", int(round(abs(pl["abstand"]) * 100)))
    return ""


def _listen_namen(herkunft):
    namen = []
    art_wort = ART_WORT_EN if englisch() else ART_WORT
    for h in herkunft:
        n = "%s %s" % (art_wort.get(h["art"], h["art"]), h["liste"]) if h.get("liste") else art_wort.get(h["art"], h["art"])
        if n not in namen:
            namen.append(n)
    return " + ".join(namen[:2]) + (" +%d" % (len(namen) - 2) if len(namen) > 2 else "")


def _produkt_des_wagens(con, l, items):
    """Rezept eines Produktionswagens: aus liste.herkunft ('rezept:<zauber>' oder 'zauber:<zauber>', dahinter optional ':<anzahl>'),
    sonst das eine Rezept, dessen Zutaten alle Zeilen des Wagens enthalten. Gibt (zauber, anzahl) oder (None, None) zurueck."""
    import re
    m = re.search(r"(?:rezept|zauber)[:=](\d+)(?::(\d+))?", l.get("herkunft") or "")
    if m:
        return int(m.group(1)), int(m.group(2)) if m.group(2) else None
    if not items:
        return None, None
    je = {}
    for z in con.execute("SELECT zauber, item FROM rezept_zutat"):
        je.setdefault(z[0], set()).add(z[1])
    treffer = [k for k, zz in je.items() if set(items) <= zz]
    return (treffer[0], None) if len(treffer) == 1 else (None, None)


def _fertig_billiger(con, konfig, jetzt, mk, l, items):
    """Hinweis "Fertigprodukt billiger als Herstellen" fuer einen Wagen mit Zweck Produktion: Marktpreis des Produkts unter den
    Kosten der Zutaten je Stueck (alle Zutaten zum heutigen Preis, geteilt durch die Ausbeute). Gibt einen Datensatz oder None zurueck."""
    zauber, anzahl = _produkt_des_wagens(con, l, items)
    if zauber is None:
        return None
    r = None
    for tabelle in ("rezept", "rezept_alle"):
        try:
            r = con.execute("SELECT zauber, name, produkt, ausbeute FROM %s WHERE zauber=?" % tabelle, (zauber,)).fetchone()
        except Exception:
            r = None
        if r is not None:
            break
    if r is None or not r["produkt"]:
        return None
    zutaten = con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=?", (zauber,)).fetchall()
    if not zutaten:
        return None
    kosten, stand = 0, []
    for z in zutaten:
        p = _preise(con, konfig, jetzt, mk, z["item"])
        if p["preis"] is None:
            return None
        kosten += z["menge"] * p["preis"]
        if p["zeit"]:
            stand.append(p["zeit"])
    je_stueck = kosten / max(1, r["ausbeute"] or 1)
    pp = _preise(con, konfig, jetzt, mk, r["produkt"])
    if pp["preis"] is None or pp["preis"] >= je_stueck:
        return None
    menge = anzahl * (r["ausbeute"] or 1) if anzahl else None
    h = [dict(liste_id=l["id"], zeile_id=None, liste=l["name"], art="wagen", zweck=l["zweck"], bedarf="zusatz", menge=menge)]
    x = neu("pruefen", r["produkt"], pp["name"] or r["produkt"], jetzt, "listen", "handel",
            t("Fertig kaufen ist billiger als Herstellen: %s kostet %s je Stück, die Zutaten für %s kosten %s je Stück.",
              "Buying ready-made is cheaper than crafting: %s costs %s each, the reagents for %s cost %s each.") % (
                pp["name"] or r["produkt"], _geld(pp["preis"]), r["name"] or t("das Rezept", "the recipe"), _geld(int(round(je_stueck)))),
            rang=HANDEL + 80, qualitaet=pp["qualitaet"], menge=menge, preisstand=min(stand + [pp["zeit"]]) if pp["zeit"] else (min(stand) if stand else None),
            beleg="geschätzt", herkunft=h, alternative="Herstellen wie geplant: %s je Stück" % _geld(int(round(je_stueck))),
            warum=["Wagen %s plant %s." % (l["name"], r["name"] or "ein Rezept"), "Produkt heute: %s je Stück." % _geld(pp["preis"]),
                   "Zutaten heute: %s je Herstellung, Ausbeute %d." % (_geld(kosten), r["ausbeute"] or 1),
                   "Nur ein Hinweis: der Wagen bleibt, bis du ihn änderst."],
            kurz=kurz_text(t("Wagen %s", "Cart %s") % l["name"], "Fertig billiger"))
    x["_wert"] = int(round(je_stueck - pp["preis"]))
    return x


def _aus_listen(con, konfig, jetzt, mk=None, verbraucht=None):
    """Alle persoenlichen Listen als Quelle (Modulkopf, doku\\Empfehlungsformat.md Abschnitt 6). Gibt (datensaetze, beobachten,
    abgedeckt) zurueck: beobachten sind Wunschzeilen ueber dem Zielpreis (keine Aktion), abgedeckt {item: [herkunft]} die
    Vorratszeilen, die schon der Einkaufszettel rechnet (ihre Herkunft bekommen die Zeilen der Quelle versorgung).
    verbraucht: {item: Stueck} eigenes Lager, das die Herstell-Aufgaben des Einkaufszettels schon nehmen (zettel["verbraucht"]); die
    Herstellvergleiche hier nehmen den Rest der Reihe nach (Items sortiert)."""
    from . import kaufbelege, lager, listen, versorgung
    if mk is None:
        mk = lager.Markt(con, konfig)
    nah_tage = konfig["versorgung"]["frist_nah_tage"]
    deckt = _abgedeckt(con, konfig, jetzt)
    ung_listen, ung_items = _ungeprueft(con, konfig, jetzt)
    art_katalog = _katalog_art(con, konfig)
    unterwegs = kaufbelege.unterwegs(con, jetzt)
    zuteilung = listen.zuteilung(con, jetzt)
    zustaende = _beleg_zustaende(con)
    je = {}

    def item(s):
        return je.setdefault(s, dict(vorrat=[], auff=[], zusatz=[], verkauf=[], wunsch=[], aus_lager=0))

    # Vorratszeilen (Profile, Katalog, Handlisten) mit den Angaben ihrer Zeile
    vorrat = listen._vorratszeilen(con, konfig, jetzt)
    zeilen_ids = [v["zeile_id"] for v in vorrat if v["zeile_id"]]
    info = {}
    for i in range(0, len(zeilen_ids), 500):
        teil = zeilen_ids[i:i + 500]
        for z in con.execute("SELECT id, kauflimit, prioritaet, weg FROM liste_zeile WHERE id IN (%s)" % ",".join("?" * len(teil)), teil):
            info[z["id"]] = dict(z)
    ungepruefte_zeilen = set()
    for v in vorrat:
        z = info.get(v["zeile_id"]) or {}
        v.update(art="vorrat", kauflimit=z.get("kauflimit"), prioritaet=z.get("prioritaet") or 0, weg=z.get("weg"), abgedeckt=v["liste_id"] in deckt,
                 geprueft=not (v["liste_id"] in ung_listen or v["item"] in ung_items.get(v["liste_id"], ())))
        if not v["geprueft"] and v["zeile_id"]:
            ungepruefte_zeilen.add(v["zeile_id"])
        item(v["item"])["vorrat"].append(v)

    # Wagen: offen = Menge minus belegte Kaeufe (listen.zuteilung; Ware in der Post zaehlt als gekauft)
    listen_je = {l["id"]: l for l in listen.offene_listen(con, None, jetzt)}
    produktion = []
    for l in listen_je.values():
        if l["art"] not in ("wagen", "wunsch"):
            continue
        zz = listen.zeilen(con, l["id"])
        if l["art"] == "wagen" and l["zweck"] == "produktion":
            produktion.append((l, [z["item"] for z in zz]))
        for z in zz:
            n = z["menge"] or 0
            if l["art"] == "wunsch":
                a = zuteilung.get(z["id"]) or dict(gekauft=0)
                item(z["item"])["wunsch"].append(dict(z, liste=l["name"], liste_id=l["id"], zeile_id=z["id"], art="wunsch", zweck=l["zweck"],
                                                      besitzer=l["besitzer"], frist=l["frist"], gekauft=a["gekauft"]))
                continue
            if z["aus_lager"] and not z["exklusiv"] and not (z["fuellt"] or l["zweck"] in listen.AUFFUELL_ZWECKE):
                item(z["item"])["aus_lager"] += z["aus_lager"]           # eingeplanter eigener Bestand eines Produktionswagens
            if n <= 0:
                continue
            a = zuteilung.get(z["id"]) or dict(gekauft=0, belege=[], zustand="offen")
            post = sum(m for i, m in a["belege"] if zustaende.get(i) != "im_bestand")
            w = dict(liste=l["name"], liste_id=l["id"], zeile_id=z["id"], art="wagen", zweck=l["zweck"], frist=l["frist"], menge=n, gekauft=a["gekauft"],
                     unterwegs=post, offen=max(0, n - a["gekauft"]), zustand=a["zustand"], kauflimit=z["kauflimit"], prioritaet=z["prioritaet"] or 0,
                     weg=z["weg"], geprueft=not (z["fuellt"] in ungepruefte_zeilen))
            if z["exklusiv"]:
                w["art_bedarf"] = "exklusiv"
                item(z["item"])["zusatz"].append(w)
            elif z["fuellt"] or l["zweck"] in listen.AUFFUELL_ZWECKE:
                w["art_bedarf"] = "auffuellen"
                item(z["item"])["auff"].append(w)
            elif l["zweck"] == "verkauf":
                w["art_bedarf"] = "zusatz"
                item(z["item"])["verkauf"].append(w)
            else:
                w["art_bedarf"] = "zusatz"
                item(z["item"])["zusatz"].append(w)

    lager_alle = versorgung.bestand_alle(con, set(je))
    aus, beobachten, abgedeckt = [], [], {}
    kaeufer = []                                          # herstellweg.Kaeufer, einmal je Lauf (erst wenn ein Vergleich noetig ist)
    verbraucht = dict(verbraucht or {})                   # gemeinsames eigenes Lager der Herstellvergleiche (Kopie: der Zettel bleibt, wie er ist)
    for s, d in sorted(je.items()):
        pl = None
        wagen = d["auff"] + d["zusatz"] + d["verkauf"]
        B_lager = max([v["bestand"] for v in d["vorrat"]] or [lager_alle.get(s, {}).get("menge", 0)])
        u = unterwegs.get(s, 0)
        # Fuer Produktion oder Verkauf Gekauftes und der eingeplante eigene Bestand eines Produktionswagens stehen dem Vorrat nicht zur Verfuegung
        fuer_zusatz = sum(w["gekauft"] for w in d["zusatz"] + d["verkauf"]) + d["aus_lager"]
        B = max(0, B_lager + u - fuer_zusatz)
        abgedeckt[s] = [_herkunft(v, v["zeile_id"], "exklusiv" if v["exklusiv"] else "vorrat", v["min"]) for v in d["vorrat"] if v["abgedeckt"]]
        eigen = [v for v in d["vorrat"] if not v["abgedeckt"]] + wagen
        if not eigen and not d["wunsch"]:
            continue                                          # rechnet allein der Einkaufszettel
        if eigen:
            pl = _preise(con, konfig, jetzt, mk, s)
            wahl = _herstellwahl(con, konfig, jetzt, mk, s, kaeufer, verbraucht)
            aus += _eigenbedarf(konfig, jetzt, s, d, B, B_lager, u, pl, art_katalog.get(s), nah_tage, wahl=wahl)
        if d["wunsch"]:
            pl = pl or _preise(con, konfig, jetzt, mk, s)
            r, b = _wunsch(con, jetzt, s, d["wunsch"], B_lager, pl)
            aus += r
            beobachten += b
    for l, items in produktion:
        try:
            x = _fertig_billiger(con, konfig, jetzt, mk, l, items)
        except Exception:
            x = None
        if x is not None:
            aus.append(x)
    return aus, beobachten, abgedeckt


def _grenze(limits, markt):
    """Preisgrenze: das kleinste Kauflimit der beteiligten Zeilen und die Grenze aus dem Markt (die kleinere), sonst was da ist."""
    werte = [x for x in list(limits) + [markt] if x]
    return min(werte) if werte else None


def _herstellwahl(con, konfig, jetzt, mk, s, kaeufer, verbraucht=None):
    """Der Vergleich herstellweg.vergleiche fuer ein Item als Funktion wahl(stueck, basis, hand) fuer _eigenbedarf, oder None, wenn kein
    eigener Charakter das Item herstellen kann und kein Weg von Hand herstellen sagt (dann bleibt alles wie bisher). verbraucht: das
    gemeinsame eigene Lager des Laufs (herstellweg.vergleiche)."""
    from . import herstellweg, ziele

    def wahl(stueck, basis, hand=None):
        if hand != "herstellen" and ziele.eigenes_rezept(con, s) is None:
            return None
        if not kaeufer:
            kaeufer.append(herstellweg.Kaeufer(con, konfig))
        try:
            return herstellweg.vergleiche(con, konfig, mk, s, stueck, jetzt, basis=basis, hand=hand, kaeufer=kaeufer[0], verbraucht=verbraucht)
        except Exception:
            return None                                   # ein Fehler im Vergleich laesst die Zeile, wie sie war
    return wahl if mk is not None else None


def _eigenbedarf(konfig, jetzt, s, d, B, B_lager, u, pl, katalog_art, nah_tage, wahl=None):
    """Kaufzeile (oder Herstellen, Farmen) fuer Vorrat, Auffuell-Wagen und Zusatzbedarf eines Items, dazu eine Pruefzeile fuer
    den Teil, den nur ungepruefte Vorlagen verlangen, und eine Pruefzeile fuer Wiederverkauf (Wagen mit Zweck verkauf).
    wahl (S10, _herstellwahl): kann ein eigener Charakter das Item herstellen, entscheidet herstellweg.vergleiche zwischen kaufen und
    herstellen (ein Weg von Hand gilt); bei herstellen kommen die fehlenden Zutaten als eigene Kaufzeilen dazu ("für n × Produkt")."""
    aus = []
    name = pl.get("name") or s
    markt_grenze = pl["teuer_ab"] or pl["preis"]
    stand = pl["zeit"]

    def rechne(nur_geprueft):
        vorrat = [v for v in d["vorrat"] if v["geprueft"] or not nur_geprueft]
        auff = [w for w in d["auff"] if w["geprueft"] or not nur_geprueft]
        b = _bedarf_item(vorrat, auff, B)
        b["zusatz"] = sum(w["offen"] for w in d["zusatz"])
        regel, grenze_auff = _auffuellen_preis(konfig, pl, b["luecke"])
        b["regel"], b["grenze_auff"] = regel, grenze_auff
        b["auf"] = b["luecke"] if regel else 0
        b["summe"] = b["grund"] + b["auf"] + b["zusatz"]
        b["vorrat"], b["auff"] = vorrat, auff
        return b

    alle, geprueft = rechne(False), rechne(True)
    teile = d["vorrat"] + d["auff"] + d["zusatz"]
    wichtig = sorted(teile, key=lambda x: -(x.get("prioritaet") or 0))
    hand = next((x["weg"] for x in wichtig if x.get("weg")), None)
    weg = hand or "kaufen"
    if katalog_art == "farmen" and weg == "kaufen" and not d["zusatz"]:
        weg = "farmen"
    vgl = None
    if wahl is not None and weg in ("kaufen", "herstellen") and katalog_art not in ("farmen", "quest", "gebunden"):
        n_v = geprueft["grund"] + geprueft["zusatz"]            # dieselbe Menge, die eine Herstellzeile haette (ohne Auffuellen bei gutem Preis)
        if n_v > 0:
            vgl = wahl(n_v, "herstellen" if katalog_art == "herstellen" else "kaufen", hand if hand in ("kaufen", "herstellen") else None)
            if vgl is not None:
                weg = vgl["weg"]
    limits = [x["kauflimit"] for x in teile if x.get("kauflimit")]
    fristen = [x["frist"] for x in d["auff"] + d["zusatz"] if x.get("frist")]
    frist = min(fristen) if fristen else None
    nah = False
    if frist:
        try:
            nah = (_tagesanfang(frist) + 86400 - jetzt) / 86400 <= nah_tage
        except ValueError:
            nah = False
    herkunft = ([_herkunft(v, v["zeile_id"], "exklusiv" if v["exklusiv"] else "vorrat", v["min"]) for v in d["vorrat"]]
                + [_herkunft(w, w["zeile_id"], w["art_bedarf"], w["offen"]) for w in d["auff"] + d["zusatz"]])
    prio = max([x.get("prioritaet") or 0 for x in teile] or [0])
    wagen = d["auff"] + d["zusatz"]
    fortschritt = dict(bestand=B_lager, unterwegs=u, min=alle["min"], ziel=alle["ziel"], max=alle["max"],
                       soll=sum(w["menge"] for w in wagen), gekauft=sum(w["gekauft"] for w in wagen), in_post=sum(w["unterwegs"] for w in wagen),
                       offen=sum(w["offen"] for w in wagen),
                       zustand=min((w["zustand"] for w in wagen), key=lambda z: ZUSTAND_FOLGE.index(z) if z in ZUSTAND_FOLGE else 0) if wagen else None)
    # Topf: Vorrat und Auffuellen gehoeren zur Versorgung; reiner Zusatzbedarf zum Topf des Zwecks seiner wichtigsten Zeile.
    topf = "versorgung"
    if d["zusatz"] and not (d["vorrat"] or d["auff"]):
        topf = LISTEN_TOPF.get(sorted(d["zusatz"], key=lambda x: -(x.get("prioritaet") or 0))[0]["zweck"] or "frei", "versorgung")
    warum = ["Bestand %d, unterwegs %d%s." % (B_lager, u, ("; %d Stück davon sind schon für Produktion oder Verkauf gekauft oder eingeplant" % (B_lager + u - B))
                                              if B_lager + u > B else "")]
    for v in d["vorrat"]:
        warum.append("Vorrat %s: Mindest %d · Ziel %d · Höchst %d (%s)%s." % (v["liste"], v["min"] or 0, v["ziel"] or 0, v["max"] or 0,
                     "exklusiv, addiert" if v["exklusiv"] else "gemeinsam: es zählt der größte", "" if v["geprueft"] else ", Vorlage ungeprüft"))
    for w in wagen:
        warum.append("Wagen %s: %d Stück, gekauft %d%s, offen %d (%s)." % (w["liste"], w["menge"], w["gekauft"],
                     (" (davon %d in der Post oder unterwegs)" % w["unterwegs"]) if w["unterwegs"] else "", w["offen"],
                     dict(auffuellen="füllt den Vorrat auf", zusatz="Zusatzbedarf, addiert", exklusiv="exklusiv, addiert")[w["art_bedarf"]]))
    if pl["preis"] is not None:
        warum.append("Preis heute %s je Stück%s." % (_geld(pl["preis"]), (", Preislage %s" % pl["zustand"]) + ((" (%s)" % _lage_kurz(pl)) if _lage_kurz(pl) else "")))
    else:
        warum.append("Kein Preis bekannt: ohne Preisgrenze wird nicht gekauft.")
    if alle["luecke"] and not alle["regel"]:
        warum.append("Bis zum Ziel fehlen %d Stück; aufgefüllt wird nur bei gutem Preis (billig oder günstig), nie über das Höchst." % alle["luecke"])

    def satz(b):
        teile_ = []
        if b["mindest"]:
            teile_.append(t("%d bis zum Mindestbestand", "%d to minimum stock") % b["mindest"])
        if b["auffuellen"] > b["mindest"]:
            teile_.append(t("%d offen im Wagen", "%d open in the cart") % b["auffuellen"])
        if b["auf"]:
            teile_.append(t("%d bis zum Ziel (%s)", "%d to target (%s)") % (b["auf"], t(b["regel"], {"günstig": "cheap"}.get(b["regel"], b["regel"]))))
        if b["zusatz"]:
            teile_.append(t("%d für %s", "%d for %s") % (b["zusatz"], ", ".join(sorted({t("Wagen ", "Cart ") + w["liste"] for w in d["zusatz"] if w["offen"]}))))
        return "; ".join(teile_)

    def wort(b):
        if b["mindest"]:
            return "Mindestbestand"
        if b["auffuellen"]:
            return "offen"
        if b["auf"]:
            return "Zielbestand"
        return {"produktion": "Produktion", "beruf": "Beruf"}.get((d["zusatz"][0]["zweck"] if d["zusatz"] else None), "Zusatz")

    def rang(b):
        if b["grund"] and nah:
            return FRIST
        if b["grund"]:
            return AUFFUELLEN
        return AUFFUELLEN + (20 if b["auf"] and not b["zusatz"] else 30)

    if katalog_art in ("quest", "gebunden") and weg == "kaufen":
        return []                                                     # nicht im AH zu haben (wie warten im Einkaufszettel)
    if weg == "beobachten":
        return []
    b = geprueft
    if weg in ("herstellen", "farmen"):
        n = b["grund"] + b["zusatz"]
        if n > 0:
            r = neu(weg, s, name, jetzt, "listen", topf, t("%d Stück %s: %s.", "%d to %s: %s.") % (
                    n, t("herstellen", "craft") if weg == "herstellen" else t("farmen", "farm"), satz(dict(b, auf=0))), rang=rang(b), qualitaet=pl.get("qualitaet"),
                    menge=n, zielbestand=B + n, bestand=B, preisstand=stand, beleg="geschätzt", frist=frist, warum=warum, herkunft=herkunft,
                    fortschritt=fortschritt, prioritaet=prio, kurz=kurz_text(_listen_namen(herkunft), wort(b)))
            r["_wert"] = prio
            aus.append(r)
            if weg == "herstellen" and vgl is not None:
                aus += _zutaten_kaufen(jetzt, r, vgl, n, topf, rang(b), frist, prio)
    elif b["summe"] > 0:
        g = _grenze(limits, markt_grenze)
        g_auf = _grenze(limits, b["grenze_auff"]) if b["auf"] else None
        if b["grund"] + b["zusatz"] == 0:
            g = g_auf
        einsatz = None
        if g is not None and (not b["auf"] or g_auf is not None):
            einsatz = (b["grund"] + b["zusatz"]) * g + (b["auf"] * g_auf if b["auf"] else 0)
        w = list(warum)
        if g is not None and pl["preis"] is not None and pl["preis"] > g:
            w.append("Der Preis heute liegt über der Grenze von %s: nur Angebote bis zur Grenze kaufen, sonst warten." % _geld(g))
        if b["auf"] and g_auf is not None and g is not None and g_auf != g:
            w.append("Bis zum Mindestbestand höchstens %s je Stück, das Auffüllen bis zum Ziel höchstens %s." % (_geld(g), _geld(g_auf)))
        if d["zusatz"] and pl["zustand"] == "günstig":
            w.append("Zutat günstig für die geplante Produktion.")
        r = neu("kaufen", s, name, jetzt, "listen", topf, t("%d Stück kaufen: %s.", "Buy %d: %s.") % (b["summe"], satz(b)), rang=rang(b), qualitaet=pl.get("qualitaet"),
                menge=b["summe"], zielbestand=B + b["summe"], bestand=B, grenze=g, einsatz=einsatz, topf=topf, preisstand=stand,
                beleg="gemessen" if pl.get("mitte") else "geschätzt", frist=frist, warum=w, herkunft=herkunft, fortschritt=fortschritt, prioritaet=prio,
                kurz=kurz_text(_listen_namen(herkunft), wort(b), _lage_kurz(pl)))
        r["_wert"] = prio
        r["_zahlen"] = dict(markt=pl["preis"], preislage=pl["zustand"], abstand=pl["abstand"], mitte=pl["mitte"], regel=b["regel"] or ("mindest" if b["mindest"] else None))
        if vgl is not None and vgl["grund"]:
            r["warum"].append(t("Kaufen statt herstellen: %s.", "Buy instead of craft: %s.") % vgl["grund"])
            r["kurz"] = kurz_text(_listen_namen(herkunft), vgl["kurz"])
        aus.append(r)
    # Was nur ungepruefte Vorlagen verlangen: nie als gesicherte Empfehlung, nur nachsehen (ohne Topf: verplant kein Gold)
    extra = alle["summe"] - b["summe"] if weg == "kaufen" else 0
    if extra > 0:
        g = _grenze(limits, markt_grenze)
        h = [x for x in herkunft if any(v["zeile_id"] == x["zeile_id"] and not v["geprueft"] for v in d["vorrat"] + d["auff"])] or herkunft
        r = neu("pruefen", s, name, jetzt, "listen", "versorgung", _ungeprueft_grund(extra),
                rang=REST + 20, qualitaet=pl.get("qualitaet"), menge=extra, zielbestand=B + alle["summe"], bestand=B, grenze=g,
                einsatz=extra * g if g else None, preisstand=stand, beleg="vermutet", warum=warum + ["Ungeprüft: Wirkung und Menge sind im Spiel nicht belegt."],
                herkunft=h, fortschritt=fortschritt, prioritaet=prio, kurz=kurz_text(_listen_namen(h), "ungeprüft"),
                kennung="pruefen|%s|%s|ungeprueft" % (s, _tag(jetzt)))
        r["_wert"] = prio
        aus.append(r)
    # Wiederverkauf: bleibt "pruefen" mit Topf Handel, bis das Papierkonto einen Gewinn belegt (Plan 15)
    if d["verkauf"]:
        n = sum(w["offen"] for w in d["verkauf"])
        if n > 0:
            g = _grenze([w["kauflimit"] for w in d["verkauf"] if w.get("kauflimit")], markt_grenze)
            h = [_herkunft(w, w["zeile_id"], "zusatz", w["offen"]) for w in d["verkauf"]]
            vf = dict(soll=sum(w["menge"] for w in d["verkauf"]), gekauft=sum(w["gekauft"] for w in d["verkauf"]),
                      in_post=sum(w["unterwegs"] for w in d["verkauf"]), offen=n, bestand=B_lager, unterwegs=u, zustand=None)
            r = neu("pruefen", s, name, jetzt, "listen", "handel", t("%d Stück zum Wiederverkauf: erst am AH nachsehen.", "%d for resale: check at the AH first.") % n,
                    rang=HANDEL + 70,
                    qualitaet=pl.get("qualitaet"), menge=n, zielbestand=B + max(0, b["summe"]) + n, bestand=B, grenze=g, einsatz=n * g if g else None,
                    topf="handel", preisstand=stand, beleg="geschätzt", herkunft=h, fortschritt=vf, prioritaet=max(w["prioritaet"] for w in d["verkauf"]),
                    warum=["Wagen %s: %d Stück, gekauft %d, offen %d." % (w["liste"], w["menge"], w["gekauft"], w["offen"]) for w in d["verkauf"]]
                    + ["Käufe zum Wiederverkauf bleiben „prüfen“, bis das Papierkonto einen Gewinn belegt."],
                    kurz=kurz_text(_listen_namen(h), "Wiederverkauf"))
            r["_wert"] = r["prioritaet"]
            aus.append(r)
    return aus


def _zutaten_kaufen(jetzt, r, v, n, topf, rang, frist, prio):
    """Zur Herstellzeile r (n Stueck) die Kaufzeilen der fehlenden Zutaten aus dem Vergleich v (herstellweg.vergleiche): Menge, Grenze
    (hoechste benutzte Preisstufe) und Einsatz aus denselben Preisstufen; kurz sagt, wofuer. Dazu traegt r den Vergleich im Warum und
    in _zutaten das, was aus dem eigenen Lager verarbeitet wird."""
    from .herstellweg import fuer_text, herstell_satz, zutat_kurz
    r["_zutaten"] = [(z["item"], z["eigen"]) for z in v["zutaten"] if z["eigen"]]
    r["warum"] = list(r["warum"]) + [herstell_satz(v) + "."]
    if v["grund"]:
        r["kurz"] = kurz_text(_listen_namen(r.get("herkunft") or []), v["kurz"])
    aus = []
    for z in v["zutaten"]:
        if z["fehlt"] <= 0:
            continue
        x = neu("kaufen", z["item"], z["name"], jetzt, "listen", topf, t("%d Stück kaufen %s.", "Buy %d %s.") % (z["fehlt"], fuer_text(n, v["name"])),
                rang=rang, menge=z["fehlt"], grenze=z["grenze"], einsatz=z["kupfer"] or None, topf=topf, preisstand=z.get("geprueft"),
                beleg="geschätzt" if z["geschaetzt"] or not z.get("geprueft") else "gemessen", frist=frist, prioritaet=prio,
                warum=[t("Zutat für %d × %s: %d gebraucht, %d aus dem Lager, %d kaufen.", "Reagent for %d × %s: %d needed, %d from stock, %d to buy.") % (
                    n, v["name"], z["bedarf"], z["eigen"], z["fehlt"])],
                kurz=kurz_text(zutat_kurz([v["name"]])))
        x["_wert"] = prio
        x["_zutat_menge"], x["_zutat_fuer"] = z["fehlt"], [[n, v["name"]]]
        aus.append(x)
    return aus


def _wunsch(con, jetzt, s, zeilen, bestand, pl):
    """Wunschzeilen eines Items: unter dem Zielpreis eine Kaufzeile (Grenze = Zielpreis), sonst bleibt es beim Beobachten (keine
    Aktion; die Zeile steht in beobachten). Mehrere Listen mit demselben Wunsch: es zaehlt die groesste offene Menge (wie Vorrat).
    Gekauft = was der Zeile von den Kaufbelegen zugeteilt ist (listen.zuteilung, Gesamtreview B1): ein Beleg zaehlt nur fuer eine
    Zeile, Wagen gehen vor (Ware in der Post zaehlt als gekauft)."""
    name = pl.get("name") or s
    beob, offen = [], []
    for z in zeilen:
        gekauft = z.get("gekauft") or 0
        n = max(0, (z["menge"] or 1) - gekauft)
        if n <= 0:
            continue
        unter = z["zielpreis"] is not None and pl["preis"] is not None and pl["preis"] <= z["zielpreis"]
        x = dict(z, gekauft=gekauft, offen=n)
        if unter:
            offen.append(x)
        else:
            beob.append(dict(item=s, name=name, liste=z["liste"], liste_id=z["liste_id"], zeile_id=z["zeile_id"], menge=n, zielpreis=z["zielpreis"],
                             preis=pl["preis"], preisstand=pl["zeit"],
                             grund="ohne Zielpreis" if z["zielpreis"] is None else ("kein Preis bekannt" if pl["preis"] is None else "über dem Zielpreis")))
    if not offen:
        return [], beob
    n = max(x["offen"] for x in offen)
    g = min(min(x["zielpreis"], x["kauflimit"] or x["zielpreis"]) for x in offen)
    h = [_herkunft(x, x["zeile_id"], "wunsch", x["offen"]) for x in offen]
    r = neu("kaufen", s, name, jetzt, "listen", "versorgung", t("%d Stück kaufen: der Preis liegt unter dem Zielpreis von %s.",
                                                                "Buy %d: the price is below your target price of %s.") % (n, _geld(g)),
            rang=AUFFUELLEN + 40, qualitaet=pl.get("qualitaet"), menge=n, zielbestand=bestand + n, bestand=bestand, grenze=g, einsatz=n * g, topf="versorgung",
            preisstand=pl["zeit"], beleg="geschätzt", herkunft=h, prioritaet=max(x["prioritaet"] or 0 for x in offen),
            fortschritt=dict(soll=max(x["menge"] or 1 for x in offen), gekauft=max(x["gekauft"] for x in offen), offen=n, bestand=bestand, unterwegs=None, zustand=None),
            warum=["Wunsch %s: %d Stück, Zielpreis %s; heute %s je Stück." % (x["liste"], x["menge"] or 1, _geld(x["zielpreis"]), _geld(pl["preis"])) for x in offen],
            kurz=kurz_text(_listen_namen(h), "unter Zielpreis"))
    r["_wert"] = r["prioritaet"]
    r["_zahlen"] = dict(markt=pl["preis"])
    return [r], beob


def beobachten(con, konfig, jetzt):
    """Wunschzeilen, die heute keine Aktion sind (ueber dem Zielpreis, ohne Zielpreis oder ohne Preis): fuer Seiten, die sie
    neben der Liste zeigen wollen. Nie eine Ausnahme: bei einem Fehler []."""
    try:
        return _aus_listen(con, konfig, jetzt)[1]
    except Exception:
        return []


ENGINE_ERSETZT = ("besuch", "lager", "listen", "versorgung")
ENGINE_ERSETZT_AUTO = ("besuch", "lager")          # Rollout: Bedarf (Listen, Versorgung) bleibt bei seinen Quellen, die Engine ersetzt Verkauf/Halten


def _aus_engine(con, konfig, jetzt):
    """Die geltenden, zustaendigen Entscheidungen der Wirtschaftsengine (engine.offene) als Zeilen: je Teil der gewaehlten Aufteilung
    eine (einstellen, zum Haendler, herstellen, kaufen, Zutat kaufen, Bedarf behalten), dazu "behalten" fuer Gehaltenes bei den
    eingetragenen Einheiten, wenn das Urteil halten, gleichwertig oder unklar ist. Urteil "nichts" (egal) gibt keine eigene Zeile,
    ersetzt aber die alten Regeln fuer seine Items. Wetten (Zukauf zum Wiederverkauf) sind echte Kaufzeilen mit erwartetem Gewinn,
    Einsatz und hoechstem Verlust; unsichere tragen das Wort im kurz. Gibt (zeilen, {item: (satz, quellen)}) zurueck."""
    from . import engine
    from .engine import entscheide as ent
    zeilen, items = [], {}
    for einheit, d in engine.offene(con, konfig, jetzt).items():
        e = d["einheit_def"]
        eingetragen = d.get("rolle", "einheit") == "einheit"
        wort = ent.WORT.get(d["aktion"], d["aktion"])
        risiko = d.get("risiko") or ""
        zustaendig = d.get("items_zustaendig")
        if zustaendig is None:
            zustaendig = ([e["produkt"]] + [z for z, _ in e["zutaten"]]) if e["art"] == "kette" else [e["item"]]
        for i in zustaendig:
            items[i] = ("Wirtschaftsengine entscheidet %s: %s (%s)." % (d["name"], wort, d["kennung"]), ENGINE_ERSETZT if eingetragen else ENGINE_ERSETZT_AUTO)
        ein = d.get("eingaben") or {}
        pr, be = ein.get("preise") or {}, ein.get("bestand") or {}
        stand = max([(p or {}).get("zeit") or 0 for p in pr.values()] or [0]) or None
        gemein = dict(preisstand=stand, gueltig_bis=min(x for x in (d.get("naechste_pruefung"), d["horizont_bis"]) if x), entscheidung=d["kennung"],
                      alternativen=[dict(name=a["name"], wert=a.get("wert"), ausgeschlossen=a.get("ausgeschlossen")) for a in d.get("alternativen") or []],
                      grenzpreis=d.get("grenzpreis"), rueckfall=d.get("rueckfall"), qualitaet_daten=d.get("qualitaet"),
                      naechste_pruefung=d.get("naechste_pruefung"), beleg="geschätzt",
                      # bringt die Engine ihren Datenstand mit (Paket B: preisbild), gilt er; sonst rechnet _datenstand ihn aus den Marktwerten
                      datenstand=d.get("datenstand"), datenstand_grund=d.get("datenstand_grund"))
        warum = [d.get("grund") or wort] + (["Rückfall: %s." % d["rueckfall"]] if d.get("rueckfall") else []) + \
                ["Entscheidung %s, Daten %s, Risiko %s, Horizont %s." % (d["kennung"], d.get("qualitaet"), risiko or d.get("urteil"),
                                                                        time.strftime("%d.%m. %H:%M", time.localtime(d["horizont_bis"])))]
        wette = d.get("wette")
        if wette:
            warum.insert(1, "Wette: erwartet %s bis zum Horizont, Einsatz %s, höchstens %s Verlust (alles nur zum Händlerpreis los)."
                         % (_geld(wette["gewinn"]), _geld(wette["einsatz"]), _geld(wette["max_verlust"])))
        wer = ", ".join(sorted({c.split("-")[0] for c in ein.get("wer") or []})) or None
        kurzwort = risiko if risiko in ("unsicher", "Wette", "Wette (unsicher)") else wort

        def name(i):
            return (pr.get(i) or {}).get("name") or i

        def hat(i):
            return (be.get(i) or {}).get("bestand")
        raid = d.get("raid") or {}
        raid_halten = (raid.get("menge") or {}) if raid.get("halten") else {}
        for i, n in sorted(raid_halten.items()):
            if n > 0:
                r = _raid_halten_zeile(d, raid, i, name(i), n, hat(i), jetzt, gemein)
                r["warum"] = _raid_warum(raid, i) + list(warum)
                zeilen.append(r)
        for t in d.get("mix") or []:
            i, n, teil = t["item"], t["menge"], t["teil"]
            if not n:
                continue
            k = kurz_text("Engine", kurzwort)
            extra = []
            if teil == "verkaufen":
                r = neu("einstellen", i, name(i), jetzt, "engine", "lager", _t("%d Stück für %s je Stück einstellen.", "Post %d at %s each.") % (n, _geld(t.get("preis"))),
                        rang=VERKAUF, menge=n, bestand=hat(i), kurz=k, **gemein)
                r["_wert"] = t.get("netto") or 0
                if i in (raid.get("verkauf") or {}) and (raid.get("einstellen") or raid.get("trotzdem")):
                    r["grund"] += " " + _raid_einstellen_satz(raid)
                    r["_raid_warum"] = _raid_warum(raid, i)
            elif teil == "haendler":
                r = neu("haendler", i, name(i), jetzt, "engine", "lager", _haendler_grund(n, t.get("netto")), rang=VERKAUF,
                        menge=n, bestand=hat(i), kurz=k, **gemein)
                r["_wert"] = t.get("netto") or 0
            elif teil in ("verarbeiten_verkaufen", "verarbeiten_behalten"):
                bedarf = teil == "verarbeiten_behalten"
                r = neu("herstellen", i, name(i), jetzt, "engine", "versorgung" if bedarf else "lager",
                        _t("%d × %s herstellen (%s).", "Craft %d × %s (%s).") % (
                            t.get("herstellungen") or n, name(i), _t("für den Bedarf" if bedarf else "zum Verkauf", "for needs" if bedarf else "to sell")),
                        rang=FRIST if bedarf else HERSTELLEN, menge=n, charakter=wer, kurz=k, **gemein)
                r["_zutaten"] = [(t["zutat"], t["zutat_menge"])] if t.get("zutat") else []
                r["_wert"] = d.get("gewinn") or 0
            elif teil in ("kaufen_fertig", "kaufen_jetzt"):
                topf = "versorgung" if teil == "kaufen_fertig" else "handel"
                if topf == "handel" and wette:
                    grund = _t("Wette: %d Stück kaufen, höchstens %s je Stück; erwartet %s, Einsatz %s, höchstens %s Verlust.",
                               "Bet: buy %d, at most %s each; expected %s, stake %s, at most %s loss.") % (
                        n, _geld(t.get("grenze")), _geld(wette["gewinn"]), _geld(wette["einsatz"]), _geld(wette["max_verlust"]))
                else:
                    grund = _t("%d Stück kaufen, höchstens %s je Stück (%s).", "Buy %d, at most %s each (%s).") % (
                        n, _geld(t.get("grenze")), _t("Bedarf", "needed") if topf == "versorgung" else _t("Investition", "investment"))
                r = neu("kaufen", i, name(i), jetzt, "engine", topf, grund, rang=AUFFUELLEN if topf == "versorgung" else HANDEL, menge=n, topf=topf,
                        grenze=t.get("grenze"), einsatz=t.get("einsatz"), bestand=hat(i), kurz=k, **gemein)
                r["_kosten"] = t.get("einsatz")
                r["_wert"] = (wette or {}).get("gewinn") or 0
                if teil == "kaufen_jetzt" and e["art"] == "kette" and t.get("herstellungen"):
                    p = e["produkt"]
                    h = neu("herstellen", p, name(p), jetzt, "engine", "handel", _t("%d × %s aus den gekauften Zutaten herstellen und verkaufen.",
                                                                                    "Craft %d × %s from the bought reagents and sell.") % (t["herstellungen"], name(p)),
                            rang=HERSTELLEN, menge=t["herstellungen"] * (e.get("ausbeute") or 1), charakter=wer, kurz=k, kennung="herstellen|%s|wette|%s" % (p, _tag(jetzt)),
                            **gemein)
                    h["_wert"] = (wette or {}).get("gewinn") or 0
                    extra.append(h)
            elif teil == "kaufen_zutat":
                fuer = name(e.get("produkt")) if e.get("produkt") else d["name"]
                if t.get("selbst"):
                    r = neu("herstellen", i, name(i), jetzt, "engine", "lager", _t("%d × %s selbst herstellen (Vorstufe für %s, Zutaten kaufen: %s).",
                                                                                  "Craft %d × %s yourself (intermediate for %s, buy reagents: %s).") % (
                            n, name(i), fuer, ", ".join("%d × %s" % (m * n, name(z)) for z, m in t.get("vorstufe_zutaten") or [])),
                            rang=HERSTELLEN, menge=n, charakter=wer, kurz=kurz_text("Engine", "Vorstufe"), kennung="herstellen|%s|vorstufe|%s" % (i, _tag(jetzt)), **gemein)
                else:
                    r = neu("kaufen", i, name(i), jetzt, "engine", "handel", _t("%d Stück als Zutat für %s kaufen, höchstens %s je Stück.",
                                                                               "Buy %d as reagent for %s, at most %s each.") % (n, fuer, _geld(t.get("grenze"))),
                            rang=HERSTELLEN + 50, menge=n, topf="handel", grenze=t.get("grenze"), einsatz=t.get("einsatz"), bestand=hat(i), kurz=kurz_text("Engine", "Zutat"),
                            kennung="kaufen|%s|zutat|%s|%s" % (i, d["einheit"], _tag(jetzt)), **gemein)
                    r["_kosten"] = t.get("einsatz")
            elif teil == "behalten":
                r = neu("behalten", i, name(i), jetzt, "engine", "versorgung", _t("%d Stück für den Bedarf behalten.", "Keep %d for your needs.") % n, rang=FRIST,
                        menge=n, bestand=hat(i),
                        kurz=kurz_text("Engine", "Bedarf"), **gemein)
            elif teil == "halten" and d["aktion"] in ("halten", "gleichwertig", "unklar") and eingetragen and i not in raid_halten:
                r = neu("behalten", i, name(i), jetzt, "engine", "lager", _t("%d Stück halten (%s).", "Hold %d (%s).") % (n, stichwort(wort)), rang=REST, menge=n,
                        bestand=hat(i), kurz=k,
                        **gemein)
            else:
                continue
            for x in [r] + extra:
                x["warum"] = (x.pop("_raid_warum", None) or []) + list(warum)
                zeilen.append(x)
    return zeilen, items


# ---------------------------------------------------------------------------
# Raidtermin (S16): die Zeilen zu entscheide._raidtermin. Gerechnet ist alles in der Engine; hier nur Saetze in der Sprache.
# ---------------------------------------------------------------------------

RAID_KENNUNG = "|raid|"            # Kennung einer Zeile "halten bis Raidstart": behalten|<item>|raid|<tag> (Seite und Addon erkennen sie daran)
MONATE_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def ist_raid_halten(r):
    """Ist die Zeile "halten bis Raidstart" (Aktion behalten, Kennung mit RAID_KENNUNG)?"""
    return bool(r) and r.get("aktion") == "behalten" and RAID_KENNUNG in str(r.get("kennung") or "")


def _raid_datum(iso):
    try:
        j, m, tg = str(iso)[:10].split("-")
        return _t("%d.%d.", "%s %d") % ((int(tg), int(m)) if not englisch() else (MONATE_EN[int(m) - 1], int(tg)))
    except (ValueError, IndexError):
        return str(iso or "")


def _raid_zeit(ts):
    """Zeitstempel als "8.12. 21:00" (englisch "Dec 8, 21:00"), Ortszeit."""
    if not ts:
        return "–"
    lt = time.localtime(ts)
    if englisch():
        return "%s %d, %02d:%02d" % (MONATE_EN[lt.tm_mon - 1], lt.tm_mday, lt.tm_hour, lt.tm_min)
    return "%d.%d. %02d:%02d" % (lt.tm_mday, lt.tm_mon, lt.tm_hour, lt.tm_min)


def _raid_wann(tage):
    if tage is None:
        return ""
    if tage <= 0:
        return _t("heute", "today")
    if tage == 1:
        return _t("morgen", "tomorrow")
    return _t("in %d Tagen", "in %d days") % tage


def _raid_beleg(raid, i):
    b = (raid.get("beleg") or {}).get(i)
    if b and b.get("prozent") is not None:
        return _t("beim letzten Termin %+d %%", "last time %+d %%") % b["prozent"]
    return _t("Vermutung", "guess")


def _raid_einstellen_satz(raid):
    t = raid.get("termin") or {}
    if raid.get("einstellen"):
        return _t("Raidstart %s (%s): %d Std. Laufzeit, die Auktion läuft bis %s.", "Raid start %s (%s): %d h duration, the auction runs until %s.") % (
            _raid_wann(raid.get("tage")), _raid_datum(t.get("beginn")), raid.get("laufzeit") or 24, _raid_zeit(raid.get("auktion_bis")))
    return _t("Trotzdem jetzt eingestellt (deine Wahl), Raidstart %s.", "Posted anyway (your choice), raid start %s.") % _raid_wann(raid.get("tage"))


def _raid_warum(raid, i):
    """Saetze fuer das Warum einer Zeile mit Raidtermin (halten, jetzt einstellen, trotzdem)."""
    t = raid.get("termin") or {}
    titel = (t.get("titel_en") if englisch() else None) or t.get("titel") or t.get("kennung") or ""
    aus = [_t("Termin: %s, %s (%s, Kalender: %s).", "Date: %s, %s (%s, calendar: %s).") % (
        _raid_datum(t.get("beginn")), titel, _raid_wann(raid.get("tage")), t.get("sicherheit") or _t("Vermutung", "guess"))]
    if raid.get("halten"):
        aus.append(_t("Zum Raidstart wohl teurer: %s.", "Likely dearer at raid start: %s.") % _raid_beleg(raid, i))
        aus.append(_t("Das Warten bindet %s (gehaltene Menge zum Einstellpreis von heute). Ohne den Termin hieße es %s, laut Rechnung %s mehr bis "
                      "zum Horizont; die Rechnung kennt den Raideffekt nicht.",
                      "Waiting ties up %s (held amount at today's posting price). Without the date it would be %s, %s more by the horizon by the "
                      "numbers; the numbers do not know the raid effect.") % (
            _geld(raid.get("gebunden")), stichwort(WORT_ENGINE.get(raid.get("ohne"), raid.get("ohne") or "")), _geld(raid.get("kosten"))))
        aus.append(_t("Ab %s: jetzt einstellen, %d Std. Laufzeit; die Auktion läuft dann bis %s, über den Raidbeginn (%s) hinaus.",
                      "From %s: post now, %d h duration; the auction then runs until %s, past the raid start (%s).") % (
            _raid_zeit(t.get("kipp")), raid.get("laufzeit") or 24, _raid_zeit(t.get("auktion_bis") or ((t["kipp"] + 24 * 3600) if t.get("kipp") else None)),
            _raid_zeit(t.get("raidbeginn")) + ("" if t.get("uhrzeit") else _t(", angenommen", ", assumed"))))
        aus.append(_t("Eigener Bedarf geht vor: Was für Listen, Raidwagen oder Festlegungen reserviert ist, bleibt liegen und zählt hier nicht.",
                      "Own needs first: what is reserved for lists, raid carts or your settings stays and does not count here."))
    elif raid.get("trotzdem"):
        aus.append(_t("Du hast „trotzdem jetzt einstellen“ gewählt; „wieder halten“ nimmt das zurück.",
                      "You chose \"post now anyway\"; \"hold again\" undoes it."))
    return aus


WORT_ENGINE = {"verkaufen": "verkaufen", "verarbeiten_verkaufen": "verarbeiten und verkaufen", "haendler": "zum Händler"}


def _raid_halten_zeile(d, raid, i, name, n, bestand, jetzt, gemein):
    """Die Zeile "halten bis Raidstart" (Aktion behalten, Zweck lager) fuer ein Item der Engine-Entscheidung d."""
    t = raid.get("termin") or {}
    grund = _t("Halten bis Raidstart (%s, %s): zum Raid wohl teurer (%s); bindet %s.", "Hold until raid start (%s, %s): likely dearer for the raid (%s); ties up %s.") % (
        _raid_wann(raid.get("tage")), _raid_datum(t.get("beginn")), _raid_beleg(raid, i), _geld(raid.get("gebunden")))
    g = dict(gemein)
    if t.get("kipp") and (g.get("gueltig_bis") is None or t["kipp"] < g["gueltig_bis"]):
        g["gueltig_bis"] = t["kipp"]                     # ab dem Kipp (Vortag abends) gilt "jetzt einstellen"
    r = neu("behalten", i, name, jetzt, "engine", "lager", grund, rang=VERKAUF + 90, menge=n, bestand=bestand, kurz=kurz_text("Raidstart", "halten"),
            kennung="behalten|%s|raid|%s" % (i, _tag(jetzt)), frist=t.get("beginn"),
            alternative=_t("Trotzdem jetzt einstellen: laut Rechnung %s mehr bis zum Horizont (ohne Raideffekt)",
                           "Post now anyway: %s more by the horizon by the numbers (without raid effect)") % _geld(raid.get("kosten")), **g)
    r["_wert"] = 0
    return r


def _engine_ersetzt(roh, items):
    """Markiert die Zeilen der alten Regeln fuer Items, ueber die die Engine entschieden hat; ordne stellt sie unter verdraengt.
    items: {item: satz} (alle Quellen aus ENGINE_ERSETZT) oder {item: (satz, quellen)}. Eine Herstellzeile zaehlt auch, wenn eine
    ihrer Zutaten ein Engine-Item ist.
    Ausnahme (S10): Eine Kaufzeile, die als Zutat einer Herstell-Aufgabe entsteht (_zutat_menge, "für n × Produkt"), bleibt; ist
    nur ein Teil von ihr Zutat (Posten des Zettels mit eigenem Vorratsbedarf), bleibt nur dieser Teil, ueber den Rest entscheidet
    die Engine. Kauft die Engine dasselbe Item auch, legt Regel 2 in ordne beide zu einer Zeile zusammen (die groessere Menge,
    nicht die Summe): gekauft wird nicht doppelt. Faellt die Herstell-Aufgabe selbst weg (ihr Produkt oder eine Zutat aus dem
    eigenen Lager ist ein Engine-Item), fallen ihre Zutat-Kaufzeilen mit."""
    zutat = []
    for r in roh:
        if r.get("quelle") == "engine":
            continue
        treffer = [r.get("item")] + [i for i, _ in r.get("_zutaten") or ()]
        for i in treffer:
            x = items.get(i)
            if x is None:
                continue
            satz, quellen = (x, ENGINE_ERSETZT) if isinstance(x, str) else x
            if r.get("quelle") in quellen:
                if r.get("_zutat_menge") and r["aktion"] == "kaufen":
                    zutat.append((r, satz))
                else:
                    r["_ersetzt"] = satz
                break
    weg = {}                                              # Produkte (Name) weggefallener Herstell-Aufgaben: {name: satz}
    for r in roh:
        if r.get("_ersetzt") and r["aktion"] == "herstellen" and r.get("quelle") in ("versorgung", "listen"):
            weg.setdefault(r["name"], r["_ersetzt"])
    for r in roh:
        fuer = [name for _, name in r.get("_zutat_fuer") or ()]
        nur_zutat = (r.get("_zutat_menge") or 0) >= (r.get("menge") or 0)        # ein Posten mit eigenem Vorratsbedarf bleibt
        if fuer and nur_zutat and not r.get("_ersetzt") and all(name in weg for name in fuer):
            r["_ersetzt"] = weg[fuer[0]]
    for r, satz in zutat:
        if not r.get("_ersetzt"):
            _nur_zutat(r, satz)
    return roh


def _nur_zutat(r, satz):
    """Eine Zutat-Kaufzeile fuer ein Engine-Item: Sie bleibt, gekuerzt auf die Zutat-Menge, mit einem Satz im Warum."""
    from .herstellweg import fuer_text, zutat_kurz
    n = int(r["_zutat_menge"])
    fuer = r.get("_zutat_fuer") or []
    if n < (r["menge"] or 0):
        r["menge"] = n
        if r.get("bestand") is not None:
            r["zielbestand"] = r["bestand"] + n
        if r.get("grenze") is not None:
            r["einsatz"] = n * r["grenze"]
        r.pop("_kosten", None)
        r["grund"] = t("%d Stück kaufen %s.", "Buy %d %s.") % (n, ", ".join(fuer_text(m, name) for m, name in fuer))
        r["kurz"] = kurz_text(zutat_kurz(sorted({name for _, name in fuer})))
    r["warum"] = list(r.get("warum") or []) + [t("Zutat einer Herstell-Aufgabe: bleibt, obwohl gilt: %s", "Reagent of a crafting task: stays, although: %s") % satz]


def _herkunft_ergaenzen(roh, abgedeckt):
    """Die Zeilen der Quelle versorgung tragen die Herkunft der Vorratszeilen, die der Einkaufszettel rechnet."""
    for r in roh:
        if r["quelle"] == "versorgung" and not r.get("herkunft") and abgedeckt.get(r["item"]):
            r["herkunft"] = list(abgedeckt[r["item"]])


@rechenlauf.gemerkt(kopie=True)
def sammle(con, konfig, jetzt):
    """Alle Empfehlungen aller Quellen im gemeinsamen Format, noch ohne Konfliktloesung. Gibt (roh, fehler) zurueck.
    Jede Quelle steht fuer sich: Scheitert sie, fehlt nur ihr Teil, und ein Satz steht in fehler. In einem Rechenlauf
    (rechenlauf.einmal) einmal gerechnet (liste und liste_mit_zahlen teilen es); jeder Aufrufer bekommt eine eigene Kopie."""
    from . import besuch, investition, lager, marktdaten, versorgung, vorratskauf
    roh, fehler = [], []

    def versuch(name, f):
        try:
            return f()
        except Exception as x:                          # eine kaputte Quelle darf die Liste nicht leeren
            fehler.append("%s: Diese Quelle ist ausgefallen (%s: %s); ihre Empfehlungen fehlen." % (name, type(x).__name__, x))
            return None
    grund = versuch("Lager", lambda: lager.lagerliste(con, konfig, jetzt))
    mk = grund[0] if grund else None
    if grund:
        markt, posten = grund
        b = versuch("Besuch", lambda: besuch.bewerte(con, konfig, jetzt, posten, markt))
        if b:
            roh += versuch("Besuch", lambda: _aus_besuch(con, konfig, jetzt, markt, posten, b)) or []
        rezepte = versuch("Herstellen aus dem Lager", lambda: lager.herstellen(con, konfig, markt)) or []
        roh += versuch("Lager", lambda: _aus_lager(con, konfig, jetzt, markt, posten, rezepte)) or []
    stand = versuch("Versorgung", lambda: versorgung.stand(con, konfig, jetzt))
    zettel = None
    if stand:
        zettel = versuch("Einkaufszettel", lambda: vorratskauf.zettel(con, konfig, jetzt, stand))
        if zettel:
            fehler += ["Einkaufszettel: " + f for f in zettel["fehler"]]
            roh += versuch("Versorgung", lambda: _aus_versorgung(con, konfig, jetzt, stand, zettel)) or []
    # Gemeinsame Zutaten (S10): die Listen nehmen das eigene Lager erst nach den Herstell-Aufgaben des Zettels
    aus_listen = versuch("Listen", lambda: _aus_listen(con, konfig, jetzt, mk, (zettel or {}).get("verbraucht")))
    if aus_listen:
        roh += aus_listen[0]
        _herkunft_ergaenzen(roh, aus_listen[2])
    eng = versuch("Wirtschaftsengine", lambda: _aus_engine(con, konfig, jetzt))
    if eng and eng[1]:
        roh = _engine_ersetzt(roh, eng[1]) + eng[0]
    m = versuch("Marktdaten", lambda: marktdaten.markt(con, konfig))
    s = versuch("Marktdaten", lambda: marktdaten.letzter_stand(con, m)) if m else None
    # "Schmiede" nur, wenn die Herstellung nur Schmiedekunst umfasst ([herstellung] berufe oder die eigenen Berufe)
    wort = "Schmiede" if marktdaten.nur_schmieden(versuch("Herstellung", lambda: marktdaten.herstellberufe(con, konfig))) else "Herstellung"
    if m is None or s is None:
        fehler.append("Keine öffentlichen Marktdaten: Investition, %s und Chancen fehlen." % wort)
    elif not m.get("geprueft") or jetzt - s["quellzeit"] > marktdaten.ALT_AB:
        fehler.append("Der Marktstand ist ungeprüft oder älter als %d Minuten: Investition, %s und Chancen fehlen." % (marktdaten.ALT_AB // 60, wort))
    else:
        u = versuch("Marktdaten", lambda: marktdaten.uebersicht(con, m))
        if u is not None:
            # S20/S21: ohne budget= rechnet der Durchlauf mit dem Verfuegbaren (Gold minus eiserne Reserve), kein 300-g-Deckel mehr
            d = versuch("Investition", lambda: investition.durchlauf(con, konfig, jetzt, m=m, u=u))
            roh += versuch("Investition", lambda: _aus_investition(con, konfig, jetzt, d)) or []
            if d and d.get("ohne_zeilen"):
                fehler.append("Investition: %d gewählte Rezepte (Einkauf zusammen %s) haben keine Zeile in dieser Liste; sie zeigt höchstens %d Prüfzeilen "
                              "und nur ganze Rezepte. Die Rezepte stehen auf der Seite Investition." % (d["ohne_zeilen"], _geld(d["ohne_zeilen_kosten"]), investition.PRUEFZEILEN))
            roh += versuch(wort, lambda: _aus_schmiede(con, konfig, jetzt, marktdaten.fall_schmied(con, konfig, jetzt, None, 1, m, u, alle=True))) or []
            roh += versuch("Prüfliste", lambda: _aus_pruefliste(con, konfig, jetzt, m, u)) or []
    versuch("Datenstand", lambda: _datenstand(con, konfig, roh, jetzt))
    return roh, fehler


# Worauf eine Zeile beruht (Groessen der Marktquelle). Kaeufe fuer Vorrat und Berufe brauchen nur Preise, Verkauf und Handel
# auch die Verkaufszahlen. Behalten und Farmen fuer die Versorgung haengen an keinem Marktwert.
NOETIG_VERKAUF = ("min", "N", "vpt", "vq")
NOETIG_KAUF = ("min", "N")


def _noetig(r):
    if r["quelle"] == "versorgung" and r["aktion"] in ("behalten", "farmen"):
        return ()
    if r["aktion"] == "farmen":
        return ()
    if r["aktion"] in ("kaufen", "pruefen") and r.get("topf") in ("versorgung", "berufe"):
        return NOETIG_KAUF
    return NOETIG_VERKAUF


def _datenstand(con, konfig, roh, jetzt=None, mk=None):
    """Setzt datenstand und datenstand_grund jeder Zeile, die sie noch nicht hat (die Engine kann sie mitbringen): aus den
    Marktwerten ihres Items (Marktquelle.viele, eine Massenabfrage) mit datenstand.zustand_aus_werten. Zeilen ohne Item oder ohne
    noetige Marktwerte (Behalten, Farmen der Versorgung) sind voll.

    Die Marktquelle wird hier mit jetzt gebaut (dieselben Schalter wie lager.Markt): Ob ein Wert frisch ('gemessen') ist, haengt am
    Zeitpunkt der Liste, nicht an der Uhr. mk: eine fertige Quelle mit viele() (Tests)."""
    from . import datenstand, lager, marktquelle
    offen = [r for r in roh if not r.get("datenstand")]
    items = sorted({r["item"] for r in offen if r.get("item") and _noetig(r)})
    werte = {}
    if items:
        if mk is None:
            mk = marktquelle.Marktquelle(con, konfig, jetzt=jetzt, ergaenzen=lager.ergaenzen_aus(konfig))
        werte = mk.viele(items, als="werte")
    for r in offen:
        noetig = _noetig(r)
        if not noetig or not r.get("item"):
            r["datenstand"], r["datenstand_grund"] = datenstand.VOLL, None
        else:
            r["datenstand"], r["datenstand_grund"] = datenstand.zustand_aus_werten(werte[r["item"]], noetig)
    return roh


# ---------------------------------------------------------------------------
# Konflikte und Rang
# ---------------------------------------------------------------------------

def _weg(r, durch, verdraengt):
    r = dict(r)
    r["verdraengt_durch"] = durch
    verdraengt.append(r)


def _kuerze(r, menge):
    """Setzt eine kleinere Menge. Beginnt der Grund mit der alten Stueckzahl ("107 Stück für ..."), steht dort danach die neue.
    Alle Zahlen der Zeile gelten danach fuer die neue Menge (F6): _zahlen (ein neues dict, roh bleibt unberuehrt), _wert,
    alternative und die Rechenzeilen im Warum. Gerechnet wird wie in der Quelle: Einstellen wie besuch.teile_auf (Preis,
    Laufzeit und Chance bleiben), Haendler und Nachsehen aus dem Lager wie lager.bewerte_posten (Normalpreis, 24 Std.)."""
    vorher = r["menge"]
    if englisch():
        # Englisch steht die Stueckzahl nicht vorn ("Post 107 at ..."): die erste Zahl des Grunds, wenn sie die alte Menge ist
        import re
        m = re.match(r"^(\D*?)(?<![\d.,])%d(?![\d.,]*\d)(?![gsc]\b)" % vorher, r["grund"] or "")
        if m:
            r["grund"] = m.group(1) + "%d" % menge + r["grund"][m.end():]
    else:
        alt = "%d Stück" % vorher
        if (r["grund"] or "").startswith(alt):
            r["grund"] = "%d Stück" % menge + r["grund"][len(alt):]
    r["menge"] = menge
    z = dict(r.get("_zahlen") or {})
    if not vorher or not z:
        return
    if r["aktion"] == "einstellen" and z.get("preis") and z.get("laufzeit") and z.get("chance") and z.get("haendler") is not None:
        H = z["haendler"] // vorher                               # haendler = Menge x Haendlerpreis (besuch.teile_auf)
        netto, d = _netto(menge, z["preis"], z["chance"], H, z["laufzeit"])
        wert = int(round(z["chance"] * (netto - menge * H)))
        ersatz = dict(zip(("Erwartet nach", "Verkaufschance", "Einstellgebühr"), _einstellen_warum(netto, menge * H, z["chance"], wert, d)))
        r["warum"] = [next((n for k, n in ersatz.items() if w.startswith(k)), w) for w in r["warum"]]
        r["alternative"] = "Händler: %s" % _geld(menge * H)
        z.update(potenzial=wert, erloes=netto, gebuehr=d, haendler=menge * H)
        r["_wert"] = wert
    elif r.get("_basis") and r["aktion"] in ("haendler", "pruefen"):
        b = r["_basis"]
        haendler = menge * b["H"]
        netto = _netto(menge, b["stueckpreis"], b["chance"], b["H"], 24)[0] if b.get("chance") else None
        if r["aktion"] == "haendler":
            r["grund"] = _haendler_grund(menge, haendler)
            if netto is not None:
                r["alternative"] = "Am AH einstellen: erwartet %s" % _geld(netto)
            z.update(potenzial=haendler, erloes=haendler, haendler=haendler, ah_erwartet=netto, frei=menge)
            r["_wert"] = haendler
        elif netto is not None:
            vorteil = netto - haendler
            r["warum"] = [("Erwartet ohne Prüfung: %s mehr als beim Händler." % _geld(vorteil)) if w.startswith("Erwartet ohne Prüfung") else w for w in r["warum"]]
            z.update(potenzial=vorteil, erloes=netto, frei=menge)
            r["_wert"] = vorteil
    r["_zahlen"] = z


def _rohverkauf(r):
    """Eine Zeile, die ein Item aus dem Lager roh abgibt: einstellen, zum Haendler, oder am AH nachsehen ohne Topf (Lager)."""
    return r["aktion"] in ("einstellen", "haendler") or (r["aktion"] == "pruefen" and r["topf"] is None and r["quelle"] == "lager")


def _verarbeiten_vor_rohverkauf(alle, reserve, verdraengt):
    """Regel 1b, dieselbe wie in lager.aktionen und zeitplan.bloecke: Eine lohnende Verarbeitung geht dem Rohverkauf ihrer
    eigenen Zutaten vor. Was die Herstellzeilen der Liste an eigenen Zutaten brauchen (_zutaten), wird nicht roh verkauft:
    Je Item bleibt fuer Verkaeufe nur Bestand minus Mindestbestand der Versorgung minus Bedarf der Herstellung. Der Verkauf
    wird kleiner oder faellt weg; der verdraengte Teil steht in verdraengt, die Kuerzung im Warum."""
    bedarf, wer, je_kennung = {}, {}, {}
    for r in alle:
        if r["aktion"] == "herstellen":
            for item, menge in r.get("_zutaten") or ():
                if menge > 0:
                    # Zwei Zeilen mit derselben Kennung (Einkaufszettel und Liste fuer dasselbe Produkt, S10) sind eine Aufgabe: es
                    # zaehlt die groessere, nicht die Summe (Regel 4 behaelt spaeter nur eine).
                    alt = je_kennung.get((r["kennung"], item), 0)
                    if menge > alt:
                        bedarf[item] = bedarf.get(item, 0) + menge - alt
                        je_kennung[(r["kennung"], item)] = menge
                    wer.setdefault(item, []).append(r["name"])
    if not bedarf:
        return alle
    rest, bleibt = {}, []
    for r in alle:
        item = r["item"]
        if not _rohverkauf(r) or item not in bedarf or not r["menge"]:
            bleibt.append(r)
            continue
        if item not in rest:
            n = reserve[item][0] if item in reserve else 0
            rest[item] = max(0, (r["bestand"] or 0) - n - bedarf[item]) if r["bestand"] is not None else 0
        frei = min(r["menge"], rest[item])
        fuer = ", ".join(sorted(set(wer[item])))
        if frei <= 0:
            _weg(r, "Verarbeiten geht vor: %s braucht %d Stück davon." % (fuer, bedarf[item]), verdraengt)
            continue
        if frei < r["menge"]:
            _weg(dict(r, menge=r["menge"] - frei, warum=list(r["warum"])),"Verarbeiten geht vor: %s braucht %d Stück davon." % (fuer, bedarf[item]), verdraengt)
            r["warum"].append("Menge von %d auf %d gekürzt: %d Stück braucht %s." % (r["menge"], frei, bedarf[item], fuer))
            _kuerze(r, frei)
        rest[item] -= frei
        bleibt.append(r)
    return bleibt


def _nach_datenstand(alle):
    """Innerhalb jeder Rangstufe: eine eingeschraenkte Zeile rueckt nicht ueber eine gleichwertige (Wert hoechstens 10 % darunter)
    mit vollen Daten (datenstand.sortiere). alle ist schon nach (rang, -Wert, kennung) sortiert; eine Stufe, in der alle Zeilen voll
    sind (oder keinen Datenstand tragen, etwa von Hand gebaute), bleibt unberuehrt."""
    from . import datenstand

    def zustand(r):
        return r.get("datenstand") or datenstand.VOLL
    aus, i = [], 0
    while i < len(alle):
        j = i
        while j < len(alle) and alle[j]["rang"] == alle[i]["rang"]:
            j += 1
        stufe = alle[i:j]
        if any(zustand(r) != datenstand.VOLL for r in stufe):
            stufe = datenstand.sortiere(stufe, lambda r: r.get("_wert") or 0, zustand)
        aus += stufe
        i = j
    return aus


def ordne(roh, konfig, jetzt, budget=None, zahlen=None):
    """Loest die Konflikte (Modulkopf, Regeln 0 bis 4) und ordnet. Gibt (liste, verdraengt, toepfe) zurueck.
    liste: Datensaetze nach Rang, rang durchnummeriert ab 1. verdraengt: was wegfiel oder kleiner wurde, je mit verdraengt_durch.
    zahlen: ein dict, das je Kennung der Liste die Zahlen der Zeile bekommt (nach dem Kuerzen), oder None."""
    grenze_handel = int(budget) if budget is not None else None     # S20/S21: kein festes Handelsbudget mehr; None = kein Deckel
    verdraengt = []
    alle = []
    for x in roh:
        r = dict(x)
        r["warum"] = list(r.get("warum") or [])
        alle.append(r)

    # Wo die Wirtschaftsengine entschieden hat, gelten die alten Regeln fuer dieses Item nicht (sammle markiert sie mit _ersetzt)
    bleibt = []
    for r in alle:
        if r.get("_ersetzt"):
            _weg(r, r["_ersetzt"], verdraengt)
        else:
            bleibt.append(r)
    alle = bleibt

    # 0. Keine Kaufzeile ohne Preisgrenze und Hoechsteinsatz (Plan 15)
    for r in alle:
        if (r["aktion"] == "kaufen" or _kauf(r)) and (r["grenze"] is None or r["einsatz"] is None):
            r.update(aktion="pruefen", topf=None, kennung=r["kennung"].replace("kaufen|", "pruefen|", 1) if r["kennung"].startswith("kaufen|") else r["kennung"])
            r["warum"].append("Ohne Preisgrenze oder Höchsteinsatz wird nicht gekauft: nur am AH nachsehen.")

    def reihe(r):
        return (r["rang"], -(r.get("_wert") or 0), r["kennung"])
    alle.sort(key=reihe)
    alle = _nach_datenstand(alle)

    # 1. Mindestbestand der Versorgung vor Verkauf und Verarbeitung desselben Items
    reserve = {}
    for r in alle:
        if r["aktion"] == "behalten" and r["zweck"] == "versorgung" and r["item"] and r["menge"]:
            reserve[r["item"]] = (r["menge"], r["bestand"], r["kennung"])
    bleibt = []
    for r in alle:
        # "halten bis Raidstart" (S16) zaehlt wie ein Verkauf: Reserviertes wird nicht als "halten zum Verkauf" gezaehlt
        if (r["aktion"] in ("einstellen", "haendler") or ist_raid_halten(r)) and r["item"] in reserve and r["menge"]:
            n, bestand, kennung = reserve[r["item"]]
            frei = max(0, (bestand if bestand is not None else r["bestand"] or 0) - n)
            if r["menge"] > frei:
                if frei <= 0:
                    _weg(r, "Mindestbestand der Versorgung: %d Stück bleiben liegen (%s)." % (n, kennung), verdraengt)
                    continue
                r["warum"].append("Menge von %d auf %d gekürzt: %d Stück sind Mindestbestand der Versorgung." % (r["menge"], frei, n))
                if ist_raid_halten(r):
                    r["menge"] = frei                    # der Grund nennt keine Stueckzahl; gebunden bleibt die Zahl der Engine
                else:
                    _kuerze(r, frei)
        if r["aktion"] == "herstellen":
            knapp = [(i, m) for i, m in r.get("_zutaten") or () if i in reserve and m > max(0, (reserve[i][1] or 0) - reserve[i][0])]
            if knapp:
                _weg(r, "Mindestbestand der Versorgung: Zutat %s bleibt liegen." % ", ".join(i for i, _ in knapp), verdraengt)
                continue
        bleibt.append(r)
    alle = bleibt
    alle = _verarbeiten_vor_rohverkauf(alle, reserve, verdraengt)

    # 2. Je Item hoechstens eine Kaufzeile; der hoechste Rang gewinnt, die Menge reicht bis zum groesseren Zielbestand
    erste, bleibt = {}, []
    for r in alle:
        if not _kauf(r) or not r["item"]:
            bleibt.append(r)
            continue
        w = erste.get(r["item"])
        if w is None:
            erste[r["item"]] = r
            bleibt.append(r)
            continue
        bestand = w["bestand"] if w["bestand"] is not None else r["bestand"]
        # Zielbestand je Zeile; ohne Ziel gilt Bestand plus Menge (eine Handelsmenge kommt zum Bestand dazu)
        ziele = [x["zielbestand"] if x["zielbestand"] is not None else (bestand + (x["menge"] or 0) if bestand is not None else None) for x in (w, r)]
        ziele = [x for x in ziele if x is not None]
        if ziele and bestand is not None:
            w["zielbestand"] = max(ziele)
            menge = max(w["menge"] or 0, w["zielbestand"] - bestand)
        else:
            menge = max(w["menge"] or 0, r["menge"] or 0)
        if menge > (w["menge"] or 0):
            w["warum"].append("Zusammengelegt mit %s (%s): Menge von %d auf %d." % (r["kennung"], r["zweck"], w["menge"] or 0, menge))
            w["menge"] = menge
            w["einsatz"] = min(max(w["einsatz"], r["einsatz"]), menge * w["grenze"])
            w.pop("_kosten", None)                       # der wirkliche Einkauf galt fuer die alte Menge; Regel 3 nimmt dann den Einsatz
        else:
            w["warum"].append("Zusammengelegt mit %s (%s); die Menge reicht schon." % (r["kennung"], r["zweck"]))
        # Die Zeile traegt danach die Herkunft beider (zwei Listen auf demselben Item = eine Zeile mit beiden Herkuenften)
        w["herkunft"] = _vereinige(w.get("herkunft"), r.get("herkunft"))
        if w.get("fortschritt") is None and r.get("fortschritt") is not None:
            w["fortschritt"] = r["fortschritt"]
        if r.get("prioritaet") is not None:
            w["prioritaet"] = max(w.get("prioritaet") or 0, r["prioritaet"])
        _weg(r, "Eine Kaufzeile je Item: %s geht vor (Zweck %s)." % (w["kennung"], w["zweck"]), verdraengt)
    alle = bleibt

    # 3. Zwei Toepfe: Versorgung ohne Obergrenze, Handel bis zum Budget. Eine Zutatzeile des Investitionsdurchlaufs zaehlt mit
    #    ihrem wirklichen Einkauf ueber die Preisstufen (_kosten), nicht mit Menge mal hoechster Stufe. Faellt eine Zeile eines
    #    Rezepts weg (_rezept), fallen alle Zeilen dieses Rezepts weg, auch "herstellen", und ihr Einsatz geht zurueck in den Topf.
    #    Versorgung und Berufe ([budget] versorgung_kupfer, berufe_kupfer; 0 = ohne Obergrenze) streichen nichts: Eine Zeile, die
    #    ueber ihren Topf geht, bleibt und sagt es im Warum; der Topf bekommt erschoepft = True und die Liste einen Satz in fehler.
    b = konfig["budget"] if "budget" in getattr(konfig, "werte", {}) else {}
    toepfe = dict(versorgung=dict(einsatz=0), handel=dict(einsatz=0, grenze=grenze_handel), berufe=dict(einsatz=0, grenze=int(b.get("berufe_kupfer") or 0) or None))
    if int(b.get("versorgung_kupfer") or 0):
        toepfe["versorgung"]["grenze"] = int(b["versorgung_kupfer"])
    bleibt, rezept_weg = [], {}
    for r in alle:
        if _kauf(r) and r["topf"] in toepfe:
            t = toepfe[r["topf"]]
            kosten = r["_kosten"] if r.get("_kosten") is not None else r["einsatz"]
            if r["topf"] == "handel" and grenze_handel is not None and t["einsatz"] + kosten > grenze_handel:
                _weg(r, "Topf Handel voll: %s von %s vergeben, diese Zeile bräuchte %s." % (_geld(t["einsatz"]), _geld(grenze_handel), _geld(kosten)), verdraengt)
                if r.get("_rezept"):
                    rezept_weg.setdefault(r["_rezept"], r["kennung"])
                continue
            if r["topf"] != "handel" and t.get("grenze") is not None and t["einsatz"] + kosten > t["grenze"]:
                r["warum"].append("Topf %s erschöpft: %s von %s vergeben, diese Zeile bräuchte %s. Sie bleibt in der Liste; kauf sie nur, wenn du das Budget erhöhst."
                                  % (ZWECK_KURZ.get(r["topf"], r["topf"]), _geld(t["einsatz"]), _geld(t["grenze"]), _geld(kosten)))
                t["erschoepft"] = True
                t["darueber"] = t.get("darueber", 0) + 1
            t["einsatz"] += kosten
            r["_im_topf"] = kosten
        bleibt.append(r)
    alle = []
    for r in bleibt:
        if r.get("_rezept") in rezept_weg:
            if r.get("_im_topf") is not None:
                toepfe[r["topf"]]["einsatz"] -= r["_im_topf"]
            _weg(r, "Topf Handel voll für %s: %s passt nicht mehr, darum fällt das ganze Rezept weg." % (r["_rezept"], rezept_weg[r["_rezept"]]), verdraengt)
            continue
        alle.append(r)

    # 4. Dieselbe Kennung nur einmal
    schon, liste = {}, []
    for r in alle:
        if r["kennung"] in schon:
            _weg(r, "Doppelt: dieselbe Kennung steht schon in der Liste (%s)." % schon[r["kennung"]], verdraengt)
            continue
        schon[r["kennung"]] = r["quelle"]
        liste.append(r)
    if zahlen is not None:                               # die Zahlen der behaltenen Zeilen, nach dem Kuerzen (liste_mit_zahlen)
        zahlen.update((r["kennung"], r["_zahlen"]) for r in liste if r.get("_zahlen") is not None)
    liste = [_sauber(r) for r in liste]
    for i, r in enumerate(liste, 1):
        r["rang"] = i
    verdraengt = [dict(_sauber(r), verdraengt_durch=r["verdraengt_durch"]) for r in verdraengt]
    return liste, verdraengt, toepfe


def budget(con, konfig, empf):
    """Alle offenen Kaufzeilen zusammen gegen das Gold aller Charaktere und die Toepfe aus [budget] (listen.budget). Streicht nichts:
    was das Gold uebersteigt, steht in zeilen_ueber, und fehler bekommt einen Satz, damit es nicht unbemerkt bleibt."""
    from . import besuch, listen
    try:
        gold = sum(k for k, _ in besuch.gold_je_charakter(con).values())
    except Exception:
        gold = None
    return listen.budget(konfig, empf, gold)


def _budget_saetze(b):
    aus = []
    if b["fehlt"]:
        aus.append("Budget: Die offenen Käufe brauchen %s, verfügbar sind %s (Gold %s, eiserne Reserve %s). Bezahlbar mit deinem Gold jetzt: %d Zeilen; "
                   "zurückgestellt: %d Zeilen." % (_geld(b["verplant"]), _geld(b["verfuegbar"]), _geld(b["gold"]), _geld(b["reserve"]),
                                                  len(b.get("bezahlbar") or ()), len(b["zeilen_ueber"])))
    for name, t in sorted(b["toepfe"].items()):
        if t["ueber"]:
            aus.append("Budget: Topf %s ist überschritten (%s von %s)." % (name, _geld(t["einsatz"]), _geld(t["grenze"])))
    return aus


def _topf_saetze(toepfe, weg):
    """Ein erschoepfter Topf wird gezeigt, nicht still verschwiegen: Handel (Zeilen fallen weg und stehen unter Verdraengt),
    Versorgung und Berufe (Zeilen bleiben und sagen es im Warum; den Satz in fehler schreibt _budget_saetze aus listen.budget)."""
    voll = [r for r in weg if (r.get("verdraengt_durch") or "").startswith("Topf Handel voll")]
    if not voll:
        return []
    return ["Topf Handel erschöpft: %d Zeilen passen nicht mehr hinein (Budget %s); sie stehen unter „Verdrängt“."
            % (len(voll), _geld((toepfe.get("handel") or {}).get("grenze")))]


def _gold_markieren(empf, b):
    """Gesamtreview B8: Jede Kaufzeile bekommt bezahlbar (True: passt jetzt ins Gold nach der eisernen Reserve; False: zurueckgestellt;
    None: Gold unbekannt). Zurueckgestellte sagen im Warum, wie viel Gold ihnen fehlt. Gestrichen wird nichts."""
    zurueck = {z["kennung"]: z for z in b.get("zurueckgestellt") or ()}
    bezahlbar = set(b.get("bezahlbar") or ())
    for r in empf:
        if r["kennung"] in zurueck:
            r["bezahlbar"] = False
            from . import reserve
            fehlt = zurueck[r["kennung"]]["fehlt"]
            r["warum"] = list(r["warum"] or []) + ["%s: Das Gold nach der eisernen Reserve (%s) ist für Wichtigeres verplant (Versorgung vor Berufen "
                                                   "vor Handel). Erst kaufen, wenn Gold da ist." % (reserve.grund(fehlt, reserve=b.get("reserve")),
                                                                                                  _geld(b.get("verfuegbar")))]
        elif r["kennung"] in bezahlbar:
            r["bezahlbar"] = True
        elif r.get("aktion") in ("kaufen", "pruefen") and r.get("topf"):
            r["bezahlbar"] = None


def liste(con, konfig, jetzt):
    """Die geordnete Liste fuer Seite und Addon: dict(fehler, empfehlungen, verdraengt, toepfe, erzeugt, budget)."""
    roh, fehler = sammle(con, konfig, jetzt)
    empf, weg, toepfe = ordne(roh, konfig, jetzt)
    b = budget(con, konfig, empf)
    _gold_markieren(empf, b)
    return dict(fehler=fehler + _topf_saetze(toepfe, weg) + _budget_saetze(b), empfehlungen=empf, verdraengt=weg, toepfe=toepfe, erzeugt=jetzt, budget=b)


# Zahlen je Zeile fuer die Arbeitsansicht "Handeln" (UX3, Plan 5.1 "Zahlen statt Saetze"). Das Format der Datensaetze (29 Felder)
# bleibt unberuehrt: Die Zahlen liegen neben der Liste, je Kennung. Alle Felder sind optional; Betraege in Kupfer.
#   potenzial  was die Zeile voraussichtlich mehr bringt als ihre Alternative (der Rangwert der Quelle): Einstellen gegen Haendler
#              nach Verkaufschance, Herstellen gegen Rohverkauf, Haendler der sichere Erloes, Chance der erwartete Ueberschuss
#   markt      Preis je Stueck heute (billigstes Angebot, beim Vorrat der Preis des Einkaufszettels)
#   preis, laufzeit, gebuehr, erloes, haendler, chance, frei, geprueft, wartet   Einstellen (aus besuch)
#   kosten, erloes, fehlt, aufgegeben, kauf, zukauf, mal, mindestpreis           Herstellen (Kosten = Zutaten roh + Zukauf)
#   preislage, abstand, mitte, regel                                              Kaufen fuer den Vorrat (aus vorratskauf)
ZAHLEN = ("potenzial", "markt", "preis", "laufzeit", "gebuehr", "erloes", "haendler", "ah_erwartet", "chance", "frei", "geprueft", "wartet",
          "kosten", "fehlt", "aufgegeben", "kauf", "zukauf", "mal", "mindestpreis", "preislage", "abstand", "mitte", "regel")


def liste_mit_zahlen(con, konfig, jetzt):
    """Wie liste, dazu die Zahlen je Zeile: (daten, zahlen) mit zahlen = {kennung: dict}. Die Kennung einer Kaufzeile, die Regel 0
    zu 'pruefen' macht, findet ihre Zahlen ebenso; bei doppelter Kennung gilt die Zeile, die ordne behaelt (die erste nach Rang)."""
    roh, fehler = sammle(con, konfig, jetzt)
    je = {}
    for r in sorted(roh, key=lambda r: (r["rang"], -(r.get("_wert") or 0), r["kennung"])):
        z = r.get("_zahlen") or {}
        je.setdefault(r["kennung"], z)
        if r["kennung"].startswith("kaufen|"):
            je.setdefault(r["kennung"].replace("kaufen|", "pruefen|", 1), z)
    behalten = {}
    empf, weg, toepfe = ordne(roh, konfig, jetzt, zahlen=behalten)
    zahlen = {r["kennung"]: dict(je.get(r["kennung"]) or {}) for r in weg + empf}
    zahlen.update((k, dict(z)) for k, z in behalten.items())     # gekuerzte Zeilen tragen ihre eigenen Zahlen (F6)
    b = budget(con, konfig, empf)
    _gold_markieren(empf, b)
    return dict(fehler=fehler + _topf_saetze(toepfe, weg) + _budget_saetze(b), empfehlungen=empf, verdraengt=weg, toepfe=toepfe, erzeugt=jetzt, budget=b), zahlen


# ---------------------------------------------------------------------------
# Ausgang aus den Fakten in der Datenbank
# ---------------------------------------------------------------------------

def _seit(r, jetzt):
    tag = r["kennung"].rsplit("|", 1)[-1] if r.get("kennung") else ""
    try:
        return _tagesanfang(tag)
    except ValueError:
        return _tagesanfang(_tag(jetzt))


def _buchung(con, konfig, art, item, seit, quelle=None, bis=None):
    """Stueck laut TSM-Buchhaltung seit seit (bis bis, wenn angegeben); quelle 'Auction', 'nicht Auction' oder None."""
    sql = "SELECT COALESCE(SUM(quantity),0) FROM buchung WHERE realm=? AND art=? AND fehlt_seit IS NULL AND (item=? OR item LIKE ?) AND time>=?"
    werte = [konfig["markt"]["tsm_realm"], art, item, item + "::%", seit]
    if bis is not None:
        sql += " AND time<=?"
        werte.append(bis)
    if quelle == "Auction":
        sql += " AND source='Auction'"
    elif quelle:
        sql += " AND source<>'Auction'"
    return con.execute(sql, werte).fetchone()[0]


def _bestand(con, item, bis=None):
    """Bestand aller Charaktere. bis: aus der letzten Aufnahme je Charakter, die das Programm bis zu diesem Zeitpunkt kannte."""
    from . import bestandswahl, versorgung
    if bis is None:
        return versorgung.bestand_alle(con, {item}).get(item, {}).get("menge", 0)
    return con.execute("SELECT COALESCE(SUM(b.menge),0) FROM bestand b WHERE b.ort<>'auktion' AND (b.item=? OR b.item LIKE ?) AND b.aufnahme_id IN "
                       + bestandswahl.id_liste(con, bis), (item, item + "::%")).fetchone()[0]


def ende_gueltig(r):
    """Ende der Gueltigkeit einer Empfehlung: gueltig_bis, sonst vier Tage nach dem Ende ihres Tages (wie FENSTER_AUSGANG der Historie)."""
    if r.get("gueltig_bis") is not None:
        return r["gueltig_bis"]
    tag = r["kennung"].rsplit("|", 1)[-1] if r.get("kennung") else ""
    try:
        return _tagesanfang(tag) + 5 * 86400
    except ValueError:
        return None


def ausgang(con, konfig, jetzt, r, bis=None):
    """Der Ausgang einer Empfehlung aus Fakten, die schon in der Datenbank stehen: erledigt, teilweise, verfallen oder offen.
    "abgelehnt" kann nur Rob sagen und bleibt, wenn es schon dasteht.

      kaufen, pruefen mit Topf  belegte Kaeufe (Buchhaltung, kauf_beleg) seit Beginn des Tages der Kennung; erledigt, wenn die
                                Menge gekauft ist. Ein Bestand ueber dem Zielbestand allein zaehlt nicht mehr (seit P2).
      einstellen                vom Addon beobachtete Einstellungen dieses Charakters, sonst Verkaeufe am AH.
      haendler                  Verkaeufe ausserhalb des AH laut Buchhaltung.
      herstellen                angelegte, nicht stornierte Chargen des Produkts.
      farmen, behalten          Bestand gegen Zielbestand oder Menge.
    Was nichts davon zeigt, ist nach gueltig_bis verfallen, vorher offen.
    bis: Ende der Gueltigkeit. Liegt es vor jetzt, zaehlt nur, was bis dahin geschah, und der Bestand der letzten Aufnahme bis dahin
    (so aendert ein spaeterer Kauf den Ausgang nicht mehr)."""
    if r.get("ausgang") == "abgelehnt":
        return "abgelehnt"
    item, menge, seit = r.get("item"), r.get("menge") or 0, _seit(r, jetzt)
    bis = bis if bis is not None and jetzt > bis else None
    getan = 0
    voll = False
    try:
        if item and (r["aktion"] == "kaufen" or (r["aktion"] == "pruefen" and r.get("topf"))):
            # Nur belegte Kaeufe zaehlen (TSM, Kaeufer-Abrechnung, Kaufereignis des Addons; kaufbelege, jeder Kauf einmal). Ein
            # gestiegener Bestand allein bestaetigt keinen Kauf (Profile-Listen-Plan, Abschnitt 6).
            from . import kaufbelege
            getan = max(_buchung(con, konfig, "kauf", item, seit, bis=bis), kaufbelege.gekauft(con, item, seit, bis))
            voll = menge > 0 and getan >= menge
        elif item and r["aktion"] == "einstellen":
            from ..sammler import addon
            wer = (r.get("charakter") or "").lower()
            try:
                getan = sum(x["menge"] for x in addon.einstellungen(con) if x["item"] == item and x["zeit"] >= seit and (bis is None or x["zeit"] <= bis)
                            and (not wer or x["charakter"].lower().startswith(wer)))
            except Exception:
                getan = 0                                # Datenbank ohne Journal des Addons
            getan = max(getan, _buchung(con, konfig, "verkauf", item, seit, "Auction", bis))
            voll = menge > 0 and getan >= menge
        elif item and r["aktion"] == "haendler":
            getan = _buchung(con, konfig, "verkauf", item, seit, "nicht Auction", bis)
            voll = menge > 0 and getan >= menge
        elif item and r["aktion"] == "herstellen":
            getan = con.execute("SELECT COALESCE(SUM(stueck),0) FROM charge WHERE produkt=? AND zeit>=? AND zeit<=? AND COALESCE(storniert,0)=0",
                                (item, seit, bis if bis is not None else 2 ** 62)).fetchone()[0]
            voll = menge > 0 and getan >= menge
        elif item and r["aktion"] in ("farmen", "behalten"):
            jetzt_bestand = _bestand(con, item, bis)
            ziel = r.get("zielbestand") if r["aktion"] == "farmen" else menge
            voll = ziel is not None and jetzt_bestand >= ziel and (r["aktion"] == "farmen" or jetzt >= (r.get("gueltig_bis") or 0))
            getan = max(0, jetzt_bestand - (r.get("bestand") or 0)) if r["aktion"] == "farmen" else 0
    except Exception:
        pass                                             # fehlende Tabelle: dann zaehlt nur die Zeit
    if voll:
        return "erledigt"
    if getan > 0:
        return "teilweise"
    if r.get("gueltig_bis") is not None and jetzt >= r["gueltig_bis"]:
        return "verfallen"
    return "offen"
