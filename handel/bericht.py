"""Stand.md und stand.json (Plan 11 und 17.2): derselbe Inhalt zum Lesen und fuer Programme, ohne Vorwissen verstaendlich.

Dazu der Textblock fuer "Claude fragen" (Plan 9.4). Geschrieben wird nur in den Ordner berichte im Projekt.
Die Dateien bleiben auf diesem Rechner; sie enthalten Charakternamen.
"""

import json
import time

from . import VERSION, abfragen, alarm, geld, schranke
from .auswertung import besuch, bilanz, lager, papier, positionen, probe, versuch

SCHEMA = "handel-stand/1"

FELDER = {
    "min": "Mindestpreis je Stück in Kupfer, unser Auktionshaus, Preisdatei der TSM-App (Stundenstand)",
    "n": "Zahl der Auktionen (nicht Stück), unser Auktionshaus, Stundenstand",
    "akt": "aktueller Wert je Stück in Kupfer laut TSM, unser Auktionshaus, Stundenstand",
    "mv14": "Marktwert über 14 Tage je Stück in Kupfer, unser Auktionshaus, Stundenstand",
    "h60": "historischer Wert über 60 Tage je Stück in Kupfer, unser Auktionshaus, Tagesstand",
    "N": "Normalpreis je Stück in Kupfer: der kleinere aus mv14 und h60",
    "rmv": "regionaler Marktwert je Stück in Kupfer, Tagesstand",
    "vpt": "regional verkaufte Stück je Tag, Mittel je Auktionshaus, Tagesstand",
    "vq": "regionale Verkaufsquote als Anteil 0 bis 1: Anteil der Einstellungen, die verkauft werden, Tagesstand",
    "H": "Händler zahlt je Stück in Kupfer, TSM-Itemtabelle",
}
# Dieselben Felder, wenn es keine TSM-Preisdatei gibt (Werte vom Marktanbieter, aus eigenen Prüfungen oder eigenen Verkäufen)
FELDER_OHNE_TSM = dict(FELDER, **{
    "min": "Mindestpreis je Stück in Kupfer, unser Auktionshaus, Marktanbieter oder deine letzte Prüfung am AH",
    "n": "Zahl der Auktionen (nicht Stück), unser Auktionshaus, Marktanbieter oder deine letzte Prüfung am AH",
    "akt": "10. Perzentil der Angebote je Stück in Kupfer, unser Auktionshaus, Marktanbieter",
    "mv14": "Normalpreis über 14 Tage je Stück in Kupfer: aus dem eigenen Preisverlauf (ab 7 Tagen) oder dem Wert des Marktanbieters, auf TSM geeicht",
    "h60": "Langzeitwert je Stück in Kupfer: aus dem eigenen Preisverlauf oder dem Wert des Marktanbieters, auf TSM geeicht",
    "rmv": "regionaler Marktwert je Stück in Kupfer: gibt es nur mit der TSM-Preisdatei",
    "vpt": "verkaufte Stück je Tag, geschätzt aus den Angeboten des Marktanbieters oder deinen Verkäufen",
    "vq": "Verkaufsquote als Anteil 0 bis 1, geschätzt aus den Verkaufszahlen des Marktanbieters oder deinen eigenen Einstellungen",
})
GROESSEN = ("min", "n", "akt", "mv14", "h60", "N", "rmv", "vpt", "vq")


def preisquelle(markt):
    """Woher die Preise kommen, als kurzer Satz fuer Stand.md, stand.json und die Frage an Claude."""
    if abfragen.markt_tsm_da(markt):
        return "TSM-Preisdatei (Stundenstände der TSM-App)"
    if getattr(getattr(markt, "quelle", None), "erweitern", True):
        return "Marktanbieter und deine Prüfungen am AH (keine TSM-Preisdatei)"
    return "keine: es gibt keine TSM-Preisdatei, und der Marktanbieter ist nicht eingeschaltet ([markt] ohne_tsm oder ergaenzen)"


def _quellen_der_werte(p):
    """{groesse: 'Marktanbieter, geschätzt'} fuer jeden Wert, der nicht aus der Preisdatei kommt; leer mit TSM (dann bleibt alles wie bisher)."""
    if not isinstance(p.get("herkunft"), dict):
        return {}
    return {g: abfragen.herkunft_text(p, g) for g in GROESSEN if not abfragen.ist_tsm(p, g) and abfragen.herkunft_text(p, g)}

# Pflichtfelder der JSON-Fassung mit ihrem Typ. pruefe() haelt jede Abweichung fest.
AUFBAU = {
    "schema": str, "erzeugt": int, "erzeugt_text": str, "einheiten": dict, "felder": dict,
    "kopf": {"version": str, "markt": dict, "sammler": (dict, type(None)), "zeitraum": dict, "quellen": list, "dateien": list, "luecken": list,
             "nicht_ausgewertet": int, "staende": dict, "regeln_fassung": str, "ereignisse_fassung": (str, type(None)), "modell": type(None)},
    "ereignisse": list, "versuche": list,
    "besuch": {"lohnt": bool, "schwelle_kupfer_je_minute": int, "mindestwert_kupfer": int, "charaktere": list},
    "empfehlungen": {"jetzt": list, "lager": list, "herstellen": list, "kandidaten": list, "abgelehnte_kandidaten": list, "hinweis": str},
    "positionen": {"hinweis": str, "gold": list, "posten": list},
    "abschluesse": {"summen": dict, "je_woche": list, "je_item": list, "hinweis": str},
    "papierkonto": {"hinweis": str, "status": dict, "konten": dict, "positionen": list, "preisverlauf": list, "stundenstaende": int},
    "zeit": {"status": str, "alarme": list},
}


def pruefe(d, aufbau=None, pfad=""):
    """Prueft ein Stand-dict gegen AUFBAU. Gibt die Liste der Abweichungen zurueck; leer heisst in Ordnung."""
    aufbau = AUFBAU if aufbau is None else aufbau
    fehler = []
    if not isinstance(d, dict):
        return ["%s: kein Objekt" % (pfad or "Wurzel")]
    for name, typ in aufbau.items():
        hier = "%s.%s" % (pfad, name) if pfad else name
        if name not in d:
            fehler.append("%s fehlt" % hier)
        elif isinstance(typ, dict):
            fehler.extend(pruefe(d[name], typ, hier))
        elif not isinstance(d[name], typ) or (typ is int and isinstance(d[name], bool)):
            fehler.append("%s hat den falschen Typ %s" % (hier, type(d[name]).__name__))
    if not pfad and d.get("schema") != SCHEMA:
        fehler.append("schema ist nicht %s" % SCHEMA)
    return fehler


def _uhr(t):
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(t)) if t else "–"


def _g(kupfer):
    """Betrag im Bericht nach der Geldregel (handel/geld.py, wie Seite und Spiel), mit Buchstaben: "893g 48s"."""
    return geld.text(kupfer)


def posten_dict(p):
    """Eine Lagerempfehlung mit allen Eingangswerten."""
    d = dict(item=p["item"], name=p["name"], menge=p["menge"],
             orte=[dict(charakter=c, ort=o, menge=n) for (c, o), n in sorted(p.get("orte", {}).items())],
             aktion=p["aktion"], regel=p["regel"], begruendung=p["text"], festlegung=p.get("markierung"), evidenz=p.get("evidenz"),
             eingang={k: p.get(k) for k in ("min", "n", "akt", "mv14", "h60", "N", "rmv", "vpt", "vq", "H")},
             rechnung=None, vorschlag=None, pruefung_am_ah=None)
    quellen = _quellen_der_werte(p)
    if quellen:
        d["quellen"] = quellen          # nur ohne TSM-Wert: woher die Eingangswerte kommen
    if p.get("netto") is not None:
        d["rechnung"] = dict(netto_ganzer_posten_24h=p["netto"], spanne=list(p["netto_spanne"]), einstellgebuehr_24h=p["gebuehr"],
                             erwartete_verlorene_gebuehren=p["verloren"], haendler_ganzer_posten=p["haendler"],
                             verkaufschance_je_einstellung=p["p"], fehlversuche_je_verkauf=round(p["R"], 3))
    if p["aktion"] == "ah":
        d["vorschlag"] = dict(menge=p["einstell_menge"], preis_je_stueck=p["preis"], laufzeit_stunden=p["laufzeit"], netto_erwartet=p["netto_einstellung"],
                              einstellgebuehr=p["gebuehr_einstellung"], mehr_als_haendler=p["vorteil"])
    if p.get("scan"):
        d["pruefung_am_ah"] = dict(zeit=p["scan"]["zeit"], zeilen=[dict(preis=a, menge=b, eigene=bool(c)) for a, b, c in p["scan"]["zeilen"]])
    return d


def rezept_dict(x):
    return dict(zauber=x["zauber"], beruf=x["beruf"], rezept=x["rezept"], produkt=x["produkt"]["item"], produkt_name=x["produkt"]["name"], herstellungen=x["mal"],
                stueck=x["stueck"], netto_produkt=x["netto"], zutaten_direkt=x["aufgegeben"], einkauf_haendler=x["kauf"], vorteil=x["vorteil"], lohnt=x["lohnt"],
                zutaten=[dict(item=t["item"], name=t["name"], menge=t["menge"], kupfer=t["kupfer"], weg=t["weg"]) for t in x["teile"]])


def baue(con, konfig, jetzt):
    """Der ganze Stand als dict nach AUFBAU."""
    markt, posten = lager.lagerliste(con, konfig, jetzt)
    rezepte = lager.herstellen(con, konfig, markt)
    akt = lager.aktionen(posten, rezepte, 3)
    b = besuch.bewerte(con, konfig, jetzt, posten, markt)
    q = abfragen.quellen(con, konfig, jetzt)
    lauf = abfragen.letzter_lauf(con)
    realm = konfig["markt"]["realm"]
    staende = abfragen.stunden_staende(con, realm)
    bz = bilanz.je_item(con, konfig["markt"]["tsm_realm"], markt)
    ereignis_fassung = con.execute("SELECT sha256 FROM konfig_version WHERE datei='ereignisse.toml' ORDER BY id DESC LIMIT 1").fetchone()
    try:
        alarme = [dict(zeit=a["zeit"], charakter=a["charakter"], wert=a["wert"], minuten=a["minuten"], laut=bool(a["laut"]), text=a["text"]) for a in alarm.letzte(con, 20)]
    except Exception:
        alarme = []           # Tabelle fehlt in einer Datenbank, die noch kein neuer Sammler geoeffnet hat
    gold = besuch.gold_je_charakter(con)
    pr = probe.lage(con, konfig, jetzt, markt)
    tsm_da = abfragen.markt_tsm_da(markt)
    papier_bereit = papier.bereit(con, konfig)
    try:
        versuche = [{k: v for k, v in x.items()} for x in versuch.alle(con, konfig, jetzt)]
    except Exception:
        versuche = []
    return dict(
        schema=SCHEMA, erzeugt=jetzt, erzeugt_text=_uhr(jetzt),
        einheiten=dict(geld="Kupfer als ganze Zahl; 10000 Kupfer = 1 Gold. Preise gelten je Stück, Beträge mit „ganzer Posten“ für die ganze Menge.",
                       zeit="Unix-Sekunden. Der Zeitbezug jeder Marktzahl steht in kopf.staende unter ihrem Feldnamen.",
                       markt="Auktionshaus %s, Region %s" % (realm, konfig["markt"]["region"]),
                       annahmen="5 % Provision vom Bruttoerlös (abgerundet) und Rückzahlung der Einstellgebühr beim Verkauf: belegt an einer Abrechnung vom 29.11.2026. "
                                "Einstellgebühr gemessen: Händlerpreis × Menge × 2,5 % je Stunde."),
        felder=FELDER if tsm_da else FELDER_OHNE_TSM,
        kopf=dict(version=VERSION, markt=dict(realm=realm, region=konfig["markt"]["region"]), preisquelle=preisquelle(markt),
                  sammler=dict(start=lauf["start"], herzschlag=lauf["herzschlag"], laeuft=lauf["ende"] is None) if lauf else None,
                  zeitraum=dict(erster_stundenstand=staende[0]["download_time"] if staende else None, letzter_stundenstand=staende[-1]["download_time"] if staende else None,
                                stundenstaende=len(staende)),
                  quellen=[dict(tag=p["name"], markt=p["markt"], staende=p["staende"], zeit=p["zeit"], alter_s=p["alter"], pruefung=p["pruefung"], ampel=p["ampel"]) for p in q["preis"]],
                  dateien=[dict(quelle=d["quelle"], zeit=d["mtime"], ergebnis=d["ergebnis"], fassungen=d["fassungen"]) for d in q["dateien"]],
                  luecken=[dict(tag=l["tag"], von=l["von"], bis=l["bis"], dauer_s=l["dauer"], offen=l["offen"], ursache=l["ursache"]) for l in abfragen.luecken(con, konfig, jetzt)],
                  nicht_ausgewertet=con.execute("SELECT COUNT(*) FROM stand WHERE pruefung LIKE 'nicht ausgewertet%'").fetchone()[0],
                  staende=dict(markt.zeit), regeln_fassung=konfig.sha256, ereignisse_fassung=ereignis_fassung[0] if ereignis_fassung else None, modell=None),
        ereignisse=[dict(kennung=z["kennung"], titel=z["titel"], art=z["art"], beginn=z["beginn"], ende=z["ende"], uhrzeit=z["uhrzeit"], zeitzone=z["zeitzone"],
                         markt=z["markt"], quelle=z["quelle"], abgerufen=z["abgerufen"], sicherheit=z["sicherheit"], anmerkung=z["anmerkung"],
                         bekannt_seit=z["erstmals"], fassung=z["fassung"]) for z in abfragen.termine(con)],
        versuche=versuche,
        besuch=dict(lohnt=b["lohnt"], schwelle_kupfer_je_minute=b["schwelle"], mindestwert_kupfer=b["mindestwert"], preisstand=b["preisstand"],
                    charaktere=[dict(name=c["name"], gold=c["gold"], wert=c["wert"], minuten=round(c["minuten"], 1), je_minute=c["je_minute"], lohnt=c["lohnt"],
                                     einstellgebuehren=c["gebuehren"], post=c["post"], laufende_auktionen=c["auktionen"], lager_von=c["aufnahme"],
                                     einstellungen=c["einstellungen"], wartet_auf_kasse=c["wartet"]) for c in b["charaktere"]]),
        empfehlungen=dict(
            jetzt=[dict(art=a["art"], wert=a["wert"], inhalt=rezept_dict(a["daten"]) if a["art"] == "verarbeiten" else posten_dict(a["daten"])) for a in akt],
            lager=[posten_dict(p) for p in posten],
            herstellen=[rezept_dict(x) for x in rezepte],
            kandidaten=pr["funde"]["kandidaten"],
            abgelehnte_kandidaten=[dict(item=k["item"], name=k["name"], signal=k["signal"], grund=k["grund"], eingang=k["eingang"], obergrenze=k.get("obergrenze")) for k in pr["funde"]["abgelehnt"]],
            hinweis="Empfohlen wird nur Verkaufen und Verarbeiten aus dem Lager. „kandidaten“ sind ungeprüfte Kaufkandidaten aus der Preisdatei für das Probekonto, "
                    "keine Kaufempfehlungen: gesichert ist ohne Prüfung am AH ein Stück."),
        positionen=dict(
            hinweis="Am Auktionshaus gekauft, laut TSM-Buchhaltung nicht wieder verkauft und noch im Lager. Ob Handel oder Eigenbedarf, ist unbekannt.",
            gold=[dict(charakter=c, kupfer=k, zeit=t) for c, (k, t) in sorted(gold.items())],
            posten=positionen.liste(con, konfig, jetzt, markt, posten)),
        abschluesse=dict(summen=bilanz.summen(bz), je_woche=bilanz.je_woche(con, konfig["markt"]["tsm_realm"]),
                         je_item=[{k: z[k] for k in ("item", "name", "verkauft_ah", "erloes_ah", "gekauft", "einkauf", "einstand_verkauft", "gewinn", "offen", "offen_stueck",
                                                     "offen_erloes", "abgelaufen", "gebuehr_geschaetzt", "rest_stueck", "rest_einstand")} for z in bz[:60]],
                         hinweis="Aus der TSM-Buchhaltung, Verkäufe netto. „offen“ heißt: verkauft ohne bekannten Einkauf, der Gewinn wird nicht geraten. "
                                 "Verlorene Gebühren sind geschätzt und im Gewinn nicht abgezogen. Gezeigt sind die 60 Items mit dem höchsten Erlös."),
        papierkonto=dict(
            hinweis=("Simulierter Handel mit gerechnetem Gold und offen ausgewiesenen Annahmen (Plan 8.1). Kein Beleg für Gewinn. „preisverlauf“ ist die getrennte Beobachtung, "
                     "wohin der Mindestpreis nach jedem Signal ging; eigene Abschlüsse stehen im Block abschluesse.") if papier_bereit
            else "%s %s" % (papier.NOCH_NICHT, papier.NOCH_NICHT_GRUND), bereit=papier_bereit,
            status=pr["status"], konten=pr["konten"], positionen=pr["zustand"]["konten"]["normal"]["positionen"], preisverlauf=pr["preisverlauf"],
            stundenstaende=pr["zustand"]["staende"], luecken=pr["zustand"]["luecken"], start=pr["zustand"]["start"], zaehler=pr["funde"]["zaehler"]),
        zeit=dict(status="Aktive Minuten misst erst das Addon (Meilenstein 5). Die Minuten im Block besuch sind Schätzwerte aus einstellungen.toml.", alarme=alarme))


# ---------------------------------------------------------------------------
# Lesefassung
# ---------------------------------------------------------------------------

def _tabelle(kopf, zeilen):
    aus = ["| " + " | ".join(kopf) + " |", "|" + "---|" * len(kopf)]
    for z in zeilen:
        aus.append("| " + " | ".join(str(x).replace("|", "/") for x in z) + " |")
    return aus


def _posten_md(d):
    e, r, v = d["eingang"], d["rechnung"], d["vorschlag"]
    aus = ["**%s** (%s), %d Stück: %s" % (d["name"], d["item"], d["menge"], ", ".join("%s %s %d" % (o["charakter"], o["ort"], o["menge"]) for o in d["orte"]) or "–"),
           "", "- Empfehlung: %s (Regel %s). %s" % (d["aktion"], d["regel"], d["begruendung"])]
    if v:
        aus.append("- Vorschlag: %d Stück zu %s je Stück, %d Stunden. Erwartet %s, Einstellgebühr %s, das sind %s mehr als beim Händler." % (
            v["menge"], _g(v["preis_je_stueck"]), v["laufzeit_stunden"], _g(v["netto_erwartet"]), _g(v["einstellgebuehr"]), _g(v["mehr_als_haendler"])))
    aus.append("- Eingangswerte: Mindestpreis %s, Auktionen %s, aktueller Wert %s, Marktwert 14 Tage %s, Wert 60 Tage %s, Normalpreis %s, regionaler Marktwert %s, "
               "regional verkauft je Tag %s, Verkaufsquote %s, Händler %s." % (
                   _g(e["min"]), e["n"] if e["n"] is not None else "–", _g(e["akt"]), _g(e["mv14"]), _g(e["h60"]), _g(e["N"]), _g(e["rmv"]),
                   ("%.1f" % e["vpt"]).replace(".", ",") if e["vpt"] is not None else "–", ("%.0f %%" % (e["vq"] * 100)) if e["vq"] is not None else "–", _g(e["H"])))
    if d.get("quellen"):
        aus.append("- Herkunft der Eingangswerte (nicht aus TSM): " + ", ".join("%s %s" % (g, q) for g, q in d["quellen"].items()) + ".")
    if r:
        aus.append("- Rechnung für den ganzen Posten bei 24 Stunden: erwartet %s (Spanne %s bis %s), Gebühr %s, erwartete verlorene Gebühren %s, Verkaufschance je Einstellung %.0f %%, beim Händler %s." % (
            _g(r["netto_ganzer_posten_24h"]), _g(r["spanne"][0]), _g(r["spanne"][2]), _g(r["einstellgebuehr_24h"]), _g(r["erwartete_verlorene_gebuehren"]),
            r["verkaufschance_je_einstellung"] * 100, _g(r["haendler_ganzer_posten"])))
    if d["pruefung_am_ah"]:
        aus.append("- Prüfung am AH von %s: %s" % (_uhr(d["pruefung_am_ah"]["zeit"]), ", ".join("%d × %s" % (z["menge"], _g(z["preis"])) for z in d["pruefung_am_ah"]["zeilen"])))
    if d["festlegung"]:
        aus.append("- Festlegung von Rob: %s" % d["festlegung"])
    aus.append("- Evidenz: %s" % (d["evidenz"] or "–"))
    return aus


def _rezept_md(x):
    return ["**%s × %s herstellen** (Rezept „%s“, %s, %d-mal): Produkt bringt erwartet %s, die Zutaten brächten direkt %s%s. Vorteil %s. %s" % (
        x["stueck"], x["produkt_name"], x["rezept"], x["beruf"], x["herstellungen"], _g(x["netto_produkt"]), _g(x["zutaten_direkt"]),
        (", Einkauf beim Händler %s" % _g(x["einkauf_haendler"])) if x["einkauf_haendler"] else "", _g(x["vorteil"]),
        "Lohnt nach der Regel." if x["lohnt"] else "Lohnt nach der Regel nicht."),
        "", "Zutaten: " + ", ".join("%d × %s (%s, %s)" % (t["menge"], t["name"], _g(t["kupfer"]), t["weg"]) for t in x["zutaten"])]


def als_markdown(d):
    k = d["kopf"]
    t = ["# Stand des Handelsassistenten", "",
         "Erzeugt am %s, Version %s. %s. Diese Datei und `stand.json` enthalten dasselbe." % (d["erzeugt_text"], k["version"], d["einheiten"]["markt"]),
         "", "Alle Beträge unten in Gold (g). %s" % d["einheiten"]["annahmen"], "",
         "## Kopf", ""]
    s = k["sammler"]
    t.append("- Sammler: %s" % ("läuft seit %s" % _uhr(s["start"]) if s and s["laeuft"] else "läuft nicht"))
    if k.get("preisquelle") and not k["preisquelle"].startswith("TSM"):
        t.append("- Quelle der Preise: %s" % k["preisquelle"])          # mit TSM steht das in den Feldern unten (wie bisher)
    z = k["zeitraum"]
    t.append("- Stundenstände: %d, von %s bis %s" % (z["stundenstaende"], _uhr(z["erster_stundenstand"]), _uhr(z["letzter_stundenstand"])))
    t.append("- Lücken: %d, nicht ausgewertete Stände: %d" % (len(k["luecken"]), k["nicht_ausgewertet"]))
    t.append("- Fassung der Einstellungen: %s, der Ereignisse: %s, Modell: keines" % (k["regeln_fassung"][:12], (k["ereignisse_fassung"] or "–")[:12]))
    t += [""] + _tabelle(("Quelle", "Markt", "Stände", "Neuester Stand", "Prüfung"), [(q["tag"], q["markt"], q["staende"], _uhr(q["zeit"]), q["pruefung"]) for q in k["quellen"]])
    t += [""] + _tabelle(("Datei", "Fassung vom", "Ergebnis"), [(x["quelle"], _uhr(x["zeit"]), x["ergebnis"]) for x in k["dateien"]])
    t += ["", "Zeitbezug der Marktzahlen: " + ", ".join("%s von %s" % (n, _uhr(v)) for n, v in sorted(k["staende"].items())) + ".", "",
          "Bedeutung der Felder:", ""] + ["- `%s`: %s" % (n, v) for n, v in d["felder"].items()]
    t += ["", "## Ereignisse", ""]
    if d["ereignisse"]:
        t += _tabelle(("Beginn", "Was", "Sicherheit", "Quelle", "Bekannt seit"), [(e["beginn"], e["titel"], e["sicherheit"], e["quelle"], _uhr(e["bekannt_seit"])) for e in d["ereignisse"]])
    else:
        t.append("Keine Einträge.")
    b = d["besuch"]
    t += ["", "## Besuch am Auktionshaus", "",
          "Lohnt gerade: **%s**. Schwelle: %s je aktiver Minute und mindestens %s je Besuch (Startwerte). Gezählt wird der erwartete Mehrerlös gegenüber dem Händler, "
          "gewichtet mit der Verkaufschance." % ("ja" if b["lohnt"] else "nein", _g(b["schwelle_kupfer_je_minute"]), _g(b["mindestwert_kupfer"])), ""]
    t += _tabelle(("Charakter", "Gold", "Einstellungen", "Wert", "Minuten", "je Minute", "Lohnt", "Post", "Laufende Auktionen"),
                  [(c["name"], _g(c["gold"]), len(c["einstellungen"]), _g(c["wert"]), ("%.1f" % c["minuten"]).replace(".", ","), _g(c["je_minute"]),
                    "ja" if c["lohnt"] else "nein", c["post"], c["laufende_auktionen"]) for c in b["charaktere"]])
    em = d["empfehlungen"]
    t += ["", "## Empfehlungen", "", em["hinweis"], "", "### Jetzt (höchstens drei)", ""]
    if not em["jetzt"]:
        t.append("Gerade lohnt nichts.")
    for a in em["jetzt"]:
        t += (_rezept_md(a["inhalt"]) if a["art"] == "verarbeiten" else _posten_md(a["inhalt"])) + [""]
    t += ["### Ganzes Lager", ""]
    t += _tabelle(("Item", "Menge", "Empfehlung", "Regel", "Vorschlag", "Erwartet am AH", "Händler", "Quote", "je Tag", "Auktionen", "Festlegung"),
                  [(p["name"], p["menge"], p["aktion"], p["regel"],
                    ("%d × %s, %d h" % (p["vorschlag"]["menge"], _g(p["vorschlag"]["preis_je_stueck"]), p["vorschlag"]["laufzeit_stunden"])) if p["vorschlag"] else "–",
                    _g(p["rechnung"]["netto_ganzer_posten_24h"]) if p["rechnung"] else "–", _g(p["rechnung"]["haendler_ganzer_posten"]) if p["rechnung"] else "–",
                    ("%.0f %%" % (p["eingang"]["vq"] * 100)) if p["eingang"]["vq"] is not None else "–",
                    ("%.1f" % p["eingang"]["vpt"]).replace(".", ",") if p["eingang"]["vpt"] is not None else "–",
                    p["eingang"]["n"] if p["eingang"]["n"] is not None else "–", p["festlegung"] or "–") for p in em["lager"]])
    t += ["", "### Herstellen aus dem Lager", ""]
    if em["herstellen"]:
        t += _tabelle(("Produkt", "Stück", "Rezept", "Produkt am AH", "Zutaten direkt", "Einkauf Händler", "Vorteil", "Lohnt"),
                      [(x["produkt_name"], x["stueck"], x["rezept"], _g(x["netto_produkt"]), _g(x["zutaten_direkt"]), _g(x["einkauf_haendler"]), _g(x["vorteil"]),
                        "ja" if x["lohnt"] else "nein") for x in em["herstellen"]])
    else:
        t.append("Für kein bekanntes Rezept liegen alle Zutaten im Lager.")
    po = d["positionen"]
    t += ["", "## Positionen", "", po["hinweis"], "", "Gold: " + ", ".join("%s %s" % (g["charakter"], _g(g["kupfer"])) for g in po["gold"]) + ".", ""]
    if po["posten"]:
        t += _tabelle(("Item", "Menge", "Einstand", "Wert heute", "Tage", "Wenn du verkaufst"),
                      [(p["name"], p["menge"], _g(p["einstand"]), _g(p["wert"]), "%d" % p["tage"], p["text"]) for p in po["posten"]])
    else:
        t.append("Keine.")
    ab = d["abschluesse"]
    s = ab["summen"]
    t += ["", "## Abschlüsse", "", ab["hinweis"], "",
          "Erlös am AH netto %s, an Händler %s, Einkäufe %s, realisierter Gewinn %s, Erlös mit offenem Gewinn %s, geschätzte verlorene Gebühren %s." % (
              _g(s["erloes_ah"]), _g(s["erloes_haendler"]), _g(s["einkauf"]), _g(s["gewinn"]), _g(s["offen_erloes"]), _g(s["gebuehr_geschaetzt"])), ""]
    t += _tabelle(("Woche", "Erlös AH netto", "Erlös Händler", "Einkauf AH", "Realisierter Gewinn", "Erlös, Gewinn offen", "Abgelaufen"),
                  [("%d-W%02d" % (w["jahr"], w["woche"]), _g(w["erloes_ah"]), _g(w["erloes_haendler"]), _g(w["einkauf_ah"]), _g(w["gewinn"]), _g(w["offen_erloes"]), w["abgelaufen"])
                   for w in ab["je_woche"]])
    t += [""] + _tabelle(("Item", "Verkauft", "Erlös netto", "Gekauft", "Einkauf", "Realisierter Gewinn", "Offen"),
                         [(z["name"], z["verkauft_ah"], _g(z["erloes_ah"]), z["gekauft"], _g(z["einkauf"]), _g(z["gewinn"]) if z["einstand_verkauft"] else "–",
                           ("%d Stück, %s" % (z["offen_stueck"], _g(z["offen_erloes"]))) if z["offen"] else "") for z in ab["je_item"]])
    t += ["", "## Papierkonto", ""] + _papier_md(d) + ["", "## Zeit", "", d["zeit"]["status"], ""]
    if d["zeit"]["alarme"]:
        t += _tabelle(("Zeit", "Laut", "Text"), [(_uhr(a["zeit"]), "ja" if a["laut"] else "nein (ausgeschaltet)", a["text"]) for a in d["zeit"]["alarme"]])
    else:
        t.append("Bisher kein Alarm.")
    return "\n".join(t) + "\n"


def _papier_md(d):
    pk, em = d["papierkonto"], d["empfehlungen"]
    if pk.get("bereit") is False:
        return [pk["hinweis"]]
    t = [pk["hinweis"], "", "Status je Signalart: " + "; ".join("%s %s (%d abgeschlossen, %d offen%s)" % (
        art, s["status"], s["faelle"], s["offen"], (", es fehlen: " + ", ".join(s["gruende"])) if s["gruende"] else "") for art, s in pk["status"].items()) + ".", ""]
    t += _tabelle(("Annahme", "Frei", "Gebunden", "Offen", "Geschlossen", "Ergebnis"), [(n, _g(u["bar"]), _g(u["gebunden"]), u["offen"], u["geschlossen"], _g(u["ergebnis"])) for n, u in pk["konten"].items()])
    t += ["", "Kaufkandidaten im neuesten Preisstand (keine Kaufempfehlung): %d, abgelehnt: %d." % (len(em["kandidaten"]), len(em["abgelehnte_kandidaten"])), ""]
    if em["kandidaten"]:
        t += _tabelle(("Item", "Art", "Mindestpreis", "Kaufgrenze", "Normalpreis", "Gesichert", "Bis zu", "Potenzial gesichert", "Gebunden"),
                      [(k["name"], k["signal"], _g(k["eingang"]["min"]), _g(k["grenze"]), _g(k["eingang"]["N"]), k["menge"], k["wunsch"], _g(k["gewinn"][1]), _g(k["gebunden"])) for k in em["kandidaten"]]) + [""]
    if pk["positionen"]:
        t += _tabelle(("Papierkauf", "Item", "Art", "Menge", "Einstand", "Zustand", "Ergebnis"),
                      [(_uhr(p["kauf_zeit"]), p["name"], p["signal"], p["menge"], _g(p["einstand"]), p["status"], _g(p.get("gewinn"))) for p in pk["positionen"]])
    else:
        t.append("Noch kein Papierkauf.")
    return t


def woche_text(con, konfig, jahr, woche, jetzt):
    """Wochenbericht nach Plan 11: was lief, was nicht lief, und welche eine Schwelle als Naechstes zu pruefen waere."""
    markt = lager.Markt(con, konfig)
    wochen = {(w["jahr"], w["woche"]): w for w in bilanz.je_woche(con, konfig["markt"]["tsm_realm"])}
    w = wochen.get((jahr, woche))
    von = int(time.mktime(time.strptime("%d %d 1" % (jahr, woche), "%G %V %u")))
    bis = von + 7 * 86400
    t = ["# Wochenbericht %d, Woche %d" % (jahr, woche), "", "Zeitraum %s bis %s, geschrieben am %s. Beträge in Gold. Quelle der Geschäfte ist die TSM-Buchhaltung." % (_uhr(von), _uhr(bis - 1), _uhr(jetzt)), "",
         "## Was lief", ""]
    if w:
        t += ["- Erlös am AH netto %s in %d Verkaufsbuchungen, an Händler %s." % (_g(w["erloes_ah"]), w["verkaeufe"], _g(w["erloes_haendler"])),
              "- Einkäufe am AH %s, bei Händlern %s." % (_g(w["einkauf_ah"]), _g(w["einkauf_haendler"])),
              "- Realisierter Gewinn %s (nur Verkäufe mit bekanntem Einkauf); Erlös mit offenem Gewinn %s." % (_g(w["gewinn"]), _g(w["offen_erloes"])),
              "- Eine Trennung nach Flippen, Herstellen und Lagerverkauf, Besuche und Gold je aktiver Minute gibt es erst mit dem Addon."]
    else:
        t.append("- Keine Buchung in dieser Woche.")
    t += ["", "## Was nicht lief", "", "- Abgelaufene Einstellungen: %d." % (w["abgelaufen"] if w else 0)]
    luecken = [l for l in abfragen.luecken(con, konfig, jetzt) if l["von"] < bis and (l["bis"] or jetzt) > von and l["takt"] == "stunde"]
    t.append("- Datenlücken in den Stundenständen: %d%s." % (len({(l["von"], l["bis"]) for l in luecken}), (", zusammen %d Minuten" % (sum(l["dauer"] for l in luecken) // 120)) if luecken else ""))
    try:
        n_alarm = con.execute("SELECT COUNT(*), COALESCE(SUM(laut),0) FROM alarm WHERE zeit>=? AND zeit<?", (von, bis)).fetchone()
        t.append("- Alarme: %d, davon %d mit Ton. Fehlfahrten werden erst mit dem Addon erfasst." % (n_alarm[0], n_alarm[1]))
    except Exception:
        pass
    if not papier.bereit(con, konfig):
        # Probekonto und Schwellen-Replay sind Rueckblicke auf TSM-Staende: ohne einen einzigen Stand nur der Hinweis
        t += ["", "## Probekonto (kein echtes Gold)", "", "- %s %s" % (papier.NOCH_NICHT, papier.NOCH_NICHT_GRUND), "",
              "Quelle der Preise: %s." % preisquelle(markt), ""]
        for v in versuch.alle(con, konfig, jetzt):
            t += ["## Ereignisversuch: %s" % (v["titel"] or v["kennung"]), "", "%s. %s" % (v["status"], v["text"]), ""]
        return "\n".join(t) + "\n"
    pr = probe.lage(con, konfig, jetzt, markt)
    z = pr["zustand"]
    faelle = [f for f in z["faelle"].values() if von <= f["erste_zeit"] < bis]
    t += ["", "## Probekonto (kein echtes Gold)", "", "- Gelegenheiten in dieser Woche: %d (%s)." % (len(faelle), ", ".join(sorted({f["name"] for f in faelle})) or "keine"),
          "- Status: " + "; ".join("%s %s (%d abgeschlossen, %d offen)" % (a, s["status"], s["faelle"], s["offen"]) for a, s in pr["status"].items()) + ".",
          "- Konto: frei %s, gebunden %s, Ergebnis abgeschlossener Fälle %s; mit halber Stundenzahl %s, mit doppelter %s." % (
              _g(pr["konten"]["normal"]["bar"]), _g(pr["konten"]["normal"]["gebunden"]), _g(pr["konten"]["normal"]["ergebnis"]), _g(pr["konten"]["halb"]["ergebnis"]), _g(pr["konten"]["doppelt"]["ergebnis"])),
          "- Abgelehnte Kandidaten im neuesten Preisstand: " + (", ".join("%s: %d" % kv for kv in sorted(probe.gruende(pr["funde"]).items(), key=lambda kv: -kv[1])) or "keine") + "."]
    t += ["", "## Welche Schwelle als Nächstes zu prüfen wäre", "",
          "Der Abschlag für die Preisdelle (heute %.2f). Replay des Probekontos über alle gespeicherten Stundenstände mit drei Werten:" % konfig["order"]["abschlag_delle"], ""]
    vergleich = probe.schwellenvergleich(con, konfig)
    t += _tabelle(("Abschlag", "Gelegenheiten", "Offen", "Geschlossen", "Ergebnis", "Gebunden"),
                  [("%.2f%s" % (v["abschlag"], " (heute)" if v["live"] else ""), v["gelegenheiten"], v["offen"], v["geschlossen"], _g(v["ergebnis"]), _g(v["gebunden"])) for v in vergleich])
    genug = any(s["status"] != "zu wenig Fälle" for s in pr["status"].values())
    t += ["", "Ein Vorschlag folgt daraus erst, wenn genug abgeschlossene Fälle vorliegen. " + ("Das ist der Fall; die Tabelle zeigt, welcher Wert im Replay am besten abschneidet. Ändern entscheidest du."
          if genug else "Das ist noch nicht der Fall: Es bleibt bei den Startwerten."), ""]
    for v in versuch.alle(con, konfig, jetzt):
        t += ["## Ereignisversuch: %s" % (v["titel"] or v["kennung"]), "", "%s. %s" % (v["status"], v["text"]), ""]
    return "\n".join(t) + "\n"


def schreibe_woche(con, konfig, jahr, woche, jetzt):
    pfad = schranke.ordner(konfig.berichte) / ("Woche_%d-W%02d.md" % (jahr, woche))
    return schranke.schreibe_bytes(pfad, woche_text(con, konfig, jahr, woche, jetzt).encode("utf8"))


def schreibe_woche_wenn_faellig(con, konfig, jetzt):
    """Fuer den Sammler: schreibt montags den Bericht der vergangenen Woche, wenn es ihn noch nicht gibt."""
    if time.localtime(jetzt).tm_wday != 0:
        return None
    jahr, woche = (int(x) for x in time.strftime("%G %V", time.localtime(jetzt - 7 * 86400)).split())
    if (konfig.berichte / ("Woche_%d-W%02d.md" % (jahr, woche))).exists():
        return None
    return schreibe_woche(con, konfig, jahr, woche, jetzt)


def schreibe(con, konfig, jetzt):
    """Schreibt berichte\\Stand.md und berichte\\stand.json. Gibt (pfad_md, pfad_json) zurueck. Loest ValueError aus, wenn der Aufbau nicht stimmt."""
    d = baue(con, konfig, jetzt)
    fehler = pruefe(d)
    if fehler:
        raise ValueError("stand.json entspricht nicht dem Aufbau: " + "; ".join(fehler[:5]))
    ordner = schranke.ordner(konfig.berichte)
    md = schranke.schreibe_bytes(ordner / "Stand.md", als_markdown(d).encode("utf8"))
    js = schranke.schreibe_bytes(ordner / "stand.json", json.dumps(d, ensure_ascii=False, indent=1).encode("utf8"))
    return md, js


# ---------------------------------------------------------------------------
# "Claude fragen"
# ---------------------------------------------------------------------------

def frage_text(con, konfig, schluessel, jetzt):
    """Ein Textblock zu einem Item, den eine Claude-Sitzung ohne Vorwissen lesen kann (Plan 9.4)."""
    markt, posten = lager.lagerliste(con, konfig, jetzt)
    m = markt.zeile(schluessel)
    t = ["# Frage zu %s (%s)" % (m["name"], schluessel), "",
         "Aus dem Handelsassistenten für WoW: Forever, Auktionshaus %s, Stand %s. Beträge in Gold (g), Preise je Stück." % (konfig["markt"]["realm"], _uhr(jetzt)),
         "Belegt an einer Abrechnung: 5 % Provision vom Bruttoerlös; die Einstellgebühr kommt beim Verkauf zurück. Gemessen: Einstellgebühr = Händlerpreis × Menge × 2,5 % je Stunde.",
         "", "**Meine Frage:** (hier eintragen)", "", "## Empfehlung des Programms", ""]
    p = next((p for p in posten if p["item"] == schluessel), None)
    if p is not None:
        t += _posten_md(posten_dict(p))
    else:
        t.append("Das Item liegt nicht im handelbaren Lager. Marktwerte: Mindestpreis %s, aktueller Wert %s, Normalpreis %s, Verkaufsquote %s, regional verkauft je Tag %s, Händler %s." % (
            _g(m["min"]), _g(m["akt"]), _g(m["N"]), ("%.0f %%" % (m["vq"] * 100)) if m["vq"] is not None else "–", m["vpt"] if m["vpt"] is not None else "–", _g(m["H"])))
    t += ["", "Zeitbezug: " + ", ".join("%s von %s" % (n, _uhr(v)) for n, v in sorted(markt.zeit.items())) + "."]
    if not abfragen.markt_tsm_da(markt):
        t.append("Quelle der Preise: %s.%s" % (preisquelle(markt), "".join(
            " %s: %s." % (g, q) for g, q in _quellen_der_werte(m).items()) if p is None else ""))
    rez = [x for x in lager.herstellen(con, konfig, markt) if x["produkt"]["item"] == schluessel or any(tl["item"] == schluessel for tl in x["teile"])]
    if rez:
        t += ["", "## Roh verkaufen oder verarbeiten", ""]
        for x in rez:
            t += _rezept_md(rezept_dict(x)) + [""]
    gold = besuch.gold_je_charakter(con)
    t += ["", "## Kasse", "", ", ".join("%s %s" % (c, _g(k)) for c, (k, _) in sorted(gold.items())) or "unbekannt"]
    pos = [x for x in positionen.liste(con, konfig, jetzt, markt, posten) if x["item"] == schluessel]
    t += ["", "## Offene Positionen in diesem Item", ""]
    t.append("; ".join("%d Stück, Einstand %s, seit %d Tagen. %s" % (x["menge"], _g(x["einstand"]), x["tage"], x["text"]) for x in pos) if pos else "Keine: kein offener Einkauf am AH.")
    bz = [z for z in bilanz.je_item(con, konfig["markt"]["tsm_realm"], markt) if z["item"].split("::")[0] == schluessel]
    t += ["", "## Bisherige Geschäfte mit diesem Item (TSM-Buchhaltung)", ""]
    if bz:
        for z in bz:
            t.append("- Verkauft am AH %d Stück für %s netto, gekauft %d Stück für %s, realisierter Gewinn %s%s, abgelaufene Einstellungen %d." % (
                z["verkauft_ah"], _g(z["erloes_ah"]), z["gekauft"], _g(z["einkauf"]), _g(z["gewinn"]) if z["einstand_verkauft"] else "nicht bestimmbar",
                (", Gewinn offen für %d Stück" % z["offen_stueck"]) if z["offen"] else "", z["abgelaufen"]))
    else:
        t.append("Keine Buchung.")
    reihe = abfragen.verlauf(con, konfig["markt"]["realm"], schluessel, konfig=konfig)[-24:]
    if reihe:
        tsm_reihe = reihe[0].get("quelle", "tsm") == "tsm"
        t += ["", "## Die letzten Stundenstände" if tsm_reihe else "## Die letzten Stundenpunkte des Marktanbieters", ""] + _tabelle(
            ("Stand", "Mindestpreis", "Auktionen", "Aktueller Wert" if tsm_reihe else "10. Perzentil"),
                                                                [(_uhr(r["zeit"]), _g(r["min"]) if r["da"] else "nicht angeboten", r["n"] if r["da"] else "–", _g(r["akt"]) if r["da"] else "–") for r in reihe])
    return "\n".join(t) + "\n"


def in_zwischenablage(text):
    """Legt den Text in die Windows-Zwischenablage. Gibt True zurueck, wenn es geklappt hat."""
    try:
        import ctypes
        from ctypes import wintypes
        u32, k32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GlobalAlloc.restype = wintypes.HGLOBAL
        k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        k32.GlobalLock.restype = ctypes.c_void_p
        k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        k32.GlobalFree.argtypes = [wintypes.HGLOBAL]
        u32.OpenClipboard.argtypes = [wintypes.HWND]
        u32.SetClipboardData.restype = wintypes.HANDLE
        u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        daten = text.encode("utf-16-le") + b"\x00\x00"
        for _ in range(10):                      # ein anderes Programm kann die Zwischenablage kurz belegen
            if u32.OpenClipboard(None):
                break
            time.sleep(0.05)
        else:
            return False
        try:
            u32.EmptyClipboard()
            griff = k32.GlobalAlloc(0x0002, len(daten))          # GMEM_MOVEABLE
            if not griff:
                return False
            ziel = k32.GlobalLock(griff)
            ctypes.memmove(ziel, daten, len(daten))
            k32.GlobalUnlock(griff)
            if not u32.SetClipboardData(13, griff):              # CF_UNICODETEXT
                k32.GlobalFree(griff)
                return False
            return True
        finally:
            u32.CloseClipboard()
    except Exception:
        return False


def schreibe_frage(con, konfig, schluessel, jetzt, zwischenablage=True):
    """Schreibt berichte\\Frage_<Zeit>.md. Gibt (pfad, in_der_zwischenablage) zurueck."""
    text = frage_text(con, konfig, schluessel, jetzt)
    pfad = schranke.ordner(konfig.berichte) / ("Frage_%s.md" % time.strftime("%Y-%m-%d_%H%M%S", time.localtime(jetzt)))
    schranke.schreibe_bytes(pfad, text.encode("utf8"))
    return pfad, (in_zwischenablage(text) if zwischenablage else False)
