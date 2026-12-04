"""Entscheidungshistorie (Review 2): Was hat das Programm wann empfohlen, und was ist daraus geworden?

Festgehalten wird je Empfehlung und Kalendertag eine Zeile (Tabelle empfehlung): Zeitpunkt, Datenstand, Fassung der Regeln,
Menge, Preis, erwartetes Ergebnis, Alternative. Auch das Uebersprungene steht da: Posten, die die Regel "halten" laesst.
Die Werte einer Zeile sind die vom ersten Mal an diesem Tag; spaeter zaehlt nur "zuletzt" und "gesehen" weiter.

Der Ausgang wird beim Lesen zugeordnet, nicht gespeichert:
  einstellen   ausgefuehrt = das Addon hat eine Einstellung dieses Items durch diesen Charakter beobachtet (binnen 36 Stunden);
               Ausgang = Verkaeufe am AH laut TSM-Buchhaltung (binnen 4 Tagen).
  haendler     Ausgang = Verkauf beim Haendler laut TSM-Buchhaltung (binnen 4 Tagen).
  verarbeiten  ausgefuehrt = eine Charge mit diesem Rezept wurde angelegt (binnen 4 Tagen).
  halten       spaeter = ob das Item an einem spaeteren Tag zum Einstellen empfohlen wurde.

Zugeordnet wird nach Item, Charakter und Zeit, nicht nach einzelner Auktion. Jede Buchung zaehlt nur einmal: bei der
juengsten Empfehlung davor.

Gemeinsame Empfehlungen (Cockpit C4, halte_fest_liste): Jede Zeile der geordneten Liste aus empfehlungen.liste steht genau
einmal je Tag in der Historie, mit Zweck, Topf, Quelle, Grenze, Einsatz, Zielbestand, Bestand, gueltig bis, Beleg und Warum.
Doppelt zaehlen soll nichts, darum gilt:
  Was halte_fest schon festhaelt (Einstellen aus dem Besuch, zum Haendler, Halten, Herstellen aus dem Lager), bekommt keine
  eigene Zeile. Die Felder der Engine werden in die Zeile von halte_fest geschrieben (dieselbe Kennung E|, H|, X|; beim
  Herstellen die Zeile "verarbeiten" desselben Produkts und Tages). Fehlt sie, legt halte_fest_liste sie unter dieser Kennung
  an. Ihr Ausgang bleibt der von oben (Addon, Buchhaltung, Chargen).
  Alles andere (kaufen, farmen, behalten fuer die Versorgung, nachsehen, herstellen aus Investition und Schmiede) steht unter
  der Kennung der Engine und mit ihrer Aktion als art. Den Ausgang dieser Zeilen liefert empfehlungen.ausgang: offen,
  erledigt, teilweise, verfallen. halte_ausgang_fest (vom Sammler) schreibt ihn in die Zeile, sobald er endgueltig ist; ab dann
  gilt der gespeicherte Wert und spaetere Kaeufe aendern ihn nicht mehr.
Fuer die neuen Felder gilt wie oben der Stand vom ersten Mal am Tag. Die Probe-Kandidaten bleiben im Probekonto.
"""

import json
import sqlite3

from . import besuch, kandidaten, lager

ART_NAME = {"einstellen": "Am AH einstellen", "haendler": "Zum Händler", "verarbeiten": "Verarbeiten", "halten": "Halten (übersprungen)",
            "kaufen": "Kaufen", "farmen": "Farmen", "behalten": "Behalten", "pruefen": "Am AH nachsehen", "herstellen": "Herstellen"}
ALTE_ARTEN = ("einstellen", "haendler", "verarbeiten", "halten")       # Zeilen von halte_fest; ihr Ausgang wird unten zugeordnet
# (Quelle, Aktion) der Engine -> art der Zeile, die halte_fest dafuer schon schreibt
VON_HALTE_FEST = {("besuch", "einstellen"): "einstellen", ("lager", "haendler"): "haendler", ("lager", "behalten"): "halten", ("lager", "herstellen"): "verarbeiten"}
NEUE_FELDER = ("zweck", "topf", "quelle", "grenze", "einsatz", "zielbestand", "bestand", "gueltig_bis", "beleg", "warum")
FENSTER_EINSTELLUNG = 36 * 3600
FENSTER_AUSGANG = 4 * 86400


def halte_fest(con, konfig, jetzt, posten=None, markt=None, rezepte=None, b=None):
    """Schreibt die Empfehlungen des Augenblicks in die Historie. Gibt die Zahl der neuen Zeilen zurueck."""
    if posten is None:
        markt, posten = lager.lagerliste(con, konfig, jetzt)
    if rezepte is None:
        rezepte = lager.herstellen(con, konfig, markt)
    if b is None:
        b = besuch.bewerte(con, konfig, jetzt, posten, markt)
    tag = kandidaten.tag(jetzt)
    stand = markt.zeit.get("min")
    regel = konfig.sha256[:12]
    zeilen = []
    for c in b["charaktere"]:
        wer = c["name"].split("-")[0]
        for x in c["einstellungen"] + c["wartet"]:
            zeilen.append(dict(kennung="E|%s|%s|%s" % (x["item"], tag, wer), art="einstellen", item=x["item"], name=x["name"], charakter=wer, menge=x["menge"], preis=x["preis"],
                               erwartet=x["wert"], netto=x["netto"], alternative="Händler", alternative_kupfer=x["haendler"],
                               grund="Preis am AH geprüft" if x["geprueft"] else "Preis aus der Preisdatei, nicht geprüft"))
    for p in posten:
        if p.get("markierung") in ("behalten", "reserviert"):
            continue
        if p["aktion"] == "haendler" and (p.get("haendler") or 0) > 0:
            zeilen.append(dict(kennung="H|%s|%s" % (p["item"], tag), art="haendler", item=p["item"], name=p["name"], charakter=None, menge=p["menge"], preis=p["H"],
                               erwartet=p["haendler"], netto=p["haendler"], alternative="Am AH einstellen", alternative_kupfer=p.get("netto"), grund=p.get("text") or ""))
        elif p["aktion"] == "halten":
            zeilen.append(dict(kennung="X|%s|%s" % (p["item"], tag), art="halten", item=p["item"], name=p["name"], charakter=None, menge=p["menge"], preis=p.get("min"),
                               erwartet=None, netto=None, alternative="Händler", alternative_kupfer=(p["menge"] * p["H"]) if p.get("H") else None, grund=p.get("text") or ""))
    for r in rezepte:
        if r["lohnt"]:
            zeilen.append(dict(kennung="R|%d|%s" % (r["zauber"], tag), art="verarbeiten", item=r["produkt"]["item"], name=r["rezept"], charakter=", ".join(n.split("-")[0] for n in r.get("kann") or []) or None,
                               menge=r["stueck"], preis=None, erwartet=r["vorteil"], netto=r["netto"], alternative="Zutaten direkt verkaufen", alternative_kupfer=r["aufgegeben"],
                               grund="%d Herstellungen, Rezept %d" % (r["mal"], r["zauber"])))
    neu = 0
    with con:
        for z in zeilen:
            cur = con.execute("INSERT OR IGNORE INTO empfehlung (kennung, art, item, name, charakter, tag, erstmals, zuletzt, gesehen, datenstand, regel, menge, preis, erwartet, netto, "
                              "alternative, alternative_kupfer, grund) VALUES (?,?,?,?,?,?,?,?,1,?,?,?,?,?,?,?,?,?)",
                              (z["kennung"], z["art"], z["item"], z["name"], z["charakter"], tag, jetzt, jetzt, stand, regel, z["menge"], z["preis"], z["erwartet"], z["netto"],
                               z["alternative"], z["alternative_kupfer"], z["grund"]))
            if cur.rowcount:
                neu += 1
            else:
                con.execute("UPDATE empfehlung SET zuletzt=?, gesehen=gesehen+1 WHERE kennung=?", (jetzt, z["kennung"]))
    return neu


def _neue_werte(r):
    return (r["zweck"], r["topf"], r["quelle"], r["grenze"], r["einsatz"], r["zielbestand"], r["bestand"], r["gueltig_bis"], r["beleg"],
            json.dumps(list(r["warum"] or []), ensure_ascii=False))


def _alte_kennung(art, r, tag):
    if art == "einstellen":
        return "E|%s|%s|%s" % (r["item"], tag, r["charakter"])
    return "%s|%s|%s" % ("H" if art == "haendler" else "X", r["item"], tag)


def halte_fest_liste(con, konfig, jetzt, d):
    """Schreibt die geordnete Liste der Engine (d = empfehlungen.liste) in die Historie, je Zeile und Tag einmal (Modulkopf).
    Gibt die Zahl der neuen Zeilen zurueck. Verdraengtes wird nicht festgehalten: Es stand nie in der Liste."""
    tag = kandidaten.tag(jetzt)
    regel = konfig.sha256[:12]
    setze = ", ".join("%s=?" % f for f in NEUE_FELDER)
    neu = 0
    with con:
        for r in (d or {}).get("empfehlungen") or ():
            if not r.get("item") and not r.get("name"):
                continue
            werte = _neue_werte(r)
            art = VON_HALTE_FEST.get((r["quelle"], r["aktion"]))
            if art == "verarbeiten":
                z = con.execute("SELECT id FROM empfehlung WHERE art='verarbeiten' AND item=? AND tag=? ORDER BY id LIMIT 1", (r["item"], tag)).fetchone()
                if z is not None:
                    con.execute("UPDATE empfehlung SET %s WHERE id=? AND quelle IS NULL" % setze, werte + (z[0],))
                    con.execute("UPDATE empfehlung SET zuletzt=MAX(zuletzt, ?) WHERE id=?", (jetzt, z[0]))
                    continue
                art = None                                      # keine Zeile von halte_fest: unter der Kennung der Engine
            if art:
                kennung = _alte_kennung(art, r, tag)
            else:
                art, kennung = r["aktion"], r["kennung"]
            cur = con.execute("INSERT OR IGNORE INTO empfehlung (kennung, art, item, name, charakter, tag, erstmals, zuletzt, gesehen, datenstand, regel, menge, preis, "
                              "erwartet, netto, alternative, alternative_kupfer, grund, %s) VALUES (?,?,?,?,?,?,?,?,1,?,?,?,?,NULL,NULL,?,NULL,?,%s)" % (
                                  ", ".join(NEUE_FELDER), ",".join("?" * len(NEUE_FELDER))),
                              (kennung, art, r["item"] or r["name"], r["name"], r["charakter"], tag, jetzt, jetzt, r["preisstand"], regel, r["menge"],
                               r["grenze"], r["alternative"], r["grund"]) + werte)
            if cur.rowcount:
                neu += 1
            elif art in ALTE_ARTEN:
                # Zeile von halte_fest: nur die Felder der Engine nachtragen (einmal); gesehen zaehlt halte_fest selbst
                con.execute("UPDATE empfehlung SET %s WHERE kennung=? AND quelle IS NULL" % setze, werte + (kennung,))
                con.execute("UPDATE empfehlung SET zuletzt=MAX(zuletzt, ?) WHERE kennung=?", (jetzt, kennung))
            else:
                con.execute("UPDATE empfehlung SET zuletzt=?, gesehen=gesehen+1 WHERE kennung=?", (jetzt, kennung))
    return neu


def _ausgang_neu(con, konfig, jetzt, z):
    """Ausgang einer Zeile der Engine (art nicht aus halte_fest): der festgehaltene, sonst mit empfehlungen.ausgang bis zum Ende der Gueltigkeit."""
    if z.get("ausgang"):
        return z["ausgang"]
    from . import empfehlungen
    r = _als_empfehlung(z)
    try:
        return empfehlungen.ausgang(con, konfig, jetzt, r, bis=empfehlungen.ende_gueltig(r))
    except Exception:
        return "offen"


def _als_empfehlung(z):
    return dict(kennung=z["kennung"], aktion=z["art"], item=z["item"], menge=z["menge"], charakter=z["charakter"], topf=z.get("topf"),
                zielbestand=z.get("zielbestand"), bestand=z.get("bestand"), gueltig_bis=z.get("gueltig_bis"), ausgang=z.get("ausgang"))


ENDGUELTIG = ("erledigt", "verfallen", "abgelehnt")


def halte_ausgang_fest(con, konfig, jetzt):
    """Schreibt den Ausgang der Zeilen der Engine fest, sobald er endgueltig ist (H9): erledigt, verfallen oder abgelehnt sofort,
    teilweise und offen erst nach dem Ende der Gueltigkeit (empfehlungen.ende_gueltig). Gezaehlt wird nur bis zu diesem Ende,
    der Bestand stammt aus der letzten Aufnahme bis dahin. Danach aendert sich die Zeile nie mehr. Gibt die Zahl der Zeilen zurueck."""
    from . import empfehlungen
    try:
        zeilen = [dict(z) for z in con.execute("SELECT * FROM empfehlung WHERE ausgang IS NULL AND art NOT IN (%s)" % ",".join("?" * len(ALTE_ARTEN)), ALTE_ARTEN)]
    except sqlite3.OperationalError:
        return 0
    fest = 0
    with con:
        for z in zeilen:
            r = _als_empfehlung(z)
            ende = empfehlungen.ende_gueltig(r)
            try:
                a = empfehlungen.ausgang(con, konfig, jetzt, r, bis=ende)
            except Exception:
                continue
            vorbei = ende is not None and jetzt >= ende
            if a not in ENDGUELTIG and not vorbei:
                continue
            bestand = None
            if z["item"]:
                try:
                    bestand = empfehlungen._bestand(con, z["item"], min(jetzt, ende) if ende is not None else None)
                except Exception:
                    bestand = None
            fest += con.execute("UPDATE empfehlung SET ausgang=?, ausgang_zeit=?, ausgang_bestand=? WHERE id=? AND ausgang IS NULL",
                                (a, jetzt, bestand, z["id"])).rowcount
    return fest


def _juengste_davor(zeilen, zeit, fenster):
    """Die juengste Empfehlung, die hoechstens 'fenster' Sekunden vor 'zeit' zum ersten Mal da war."""
    beste = None
    for z in zeilen:
        if z["erstmals"] <= zeit <= z["erstmals"] + fenster and (beste is None or z["erstmals"] > beste["erstmals"]):
            beste = z
    return beste


def liste(con, konfig, jetzt, tage=30):
    """Die Empfehlungen der letzten Tage, juengste zuerst, je Zeile mit 'ausgefuehrt' und 'ausgang'."""
    seit = jetzt - tage * 86400
    try:
        zeilen = [dict(z) for z in con.execute("SELECT * FROM empfehlung WHERE erstmals>=? ORDER BY erstmals DESC, id DESC", (seit,))]
    except sqlite3.OperationalError:
        return None
    for z in zeilen:
        z.update(ausgefuehrt=None, eingestellt=0, verkauft=0, erloes=0, charge=None, spaeter=None)
    je = {}
    for z in zeilen:
        je.setdefault((z["art"], z["item"]), []).append(z)
    # Beobachtete Einstellungen des Addons
    try:
        from ..sammler import addon
        for x in addon.einstellungen(con):
            if x["zeit"] < seit:
                continue
            z = _juengste_davor([y for y in je.get(("einstellen", x["item"]), []) if y["charakter"] == x["charakter"]], x["zeit"], FENSTER_EINSTELLUNG)
            if z is not None:
                z["eingestellt"] += x["menge"]
                z["ausgefuehrt"] = x["zeit"] if z["ausgefuehrt"] is None else min(z["ausgefuehrt"], x["zeit"])
    except sqlite3.OperationalError:
        pass
    # Verkaeufe laut TSM-Buchhaltung
    for x in con.execute("SELECT item, quantity, price, time, source, player FROM buchung WHERE realm=? AND art='verkauf' AND fehlt_seit IS NULL AND time>=? ORDER BY time",
                         (konfig["markt"]["tsm_realm"], seit)):
        item = x["item"].split("::")[0]
        if x["source"] == "Auction":
            z = _juengste_davor([y for y in je.get(("einstellen", item), []) if y["charakter"] == x["player"]], x["time"], FENSTER_AUSGANG)
        else:
            z = _juengste_davor(je.get(("haendler", item), []), x["time"], FENSTER_AUSGANG)
        if z is not None:
            z["verkauft"] += x["quantity"]
            z["erloes"] += x["quantity"] * x["price"]
    # Chargen zu empfohlenen Verarbeitungen
    try:
        chargen_ = con.execute("SELECT id, zauber, zeit FROM charge WHERE storniert=0 AND zeit>=?", (seit,)).fetchall()
    except sqlite3.OperationalError:
        chargen_ = []
    for c in chargen_:
        z = _juengste_davor([y for y in zeilen if y["art"] == "verarbeiten" and y["kennung"].split("|")[1] == str(c["zauber"])], c["zeit"], FENSTER_AUSGANG)
        if z is not None and z["charge"] is None:
            z["charge"] = c["id"]
            z["ausgefuehrt"] = c["zeit"]
    # Uebersprungenes: Kam das Item spaeter doch zum Einstellen?
    for z in zeilen:
        if z["art"] == "halten":
            danach = [y["erstmals"] for y in je.get(("einstellen", z["item"]), []) if y["erstmals"] > z["erstmals"]]
            z["spaeter"] = min(danach) if danach else None
    for z in zeilen:
        z["offen"] = jetzt - z["erstmals"] < FENSTER_AUSGANG
        if z["art"] == "einstellen":
            z["status"] = "verkauft" if z["verkauft"] else ("eingestellt" if z["eingestellt"] else ("offen" if z["offen"] else "nicht ausgeführt"))
        elif z["art"] == "haendler":
            z["status"] = "verkauft" if z["verkauft"] else ("offen" if z["offen"] else "nicht ausgeführt")
        elif z["art"] == "verarbeiten":
            z["status"] = "ausgeführt" if z["charge"] else ("offen" if z["offen"] else "nicht ausgeführt")
        elif z["art"] == "halten":
            z["status"] = "später empfohlen" if z["spaeter"] else "gehalten"
        else:
            z["status"] = _ausgang_neu(con, konfig, jetzt, z)          # Zeilen der Engine: offen, erledigt, teilweise, verfallen
    return zeilen


def summen(zeilen):
    """Kennzahlen: Zahl je Status und, fuer verkaufte Einstellungen, erwartetes gegen erzieltes Netto je verkauftem Stueck."""
    aus = dict(alle=len(zeilen), einstellen=0, eingestellt=0, verkauft=0, uebersprungen=0, nicht=0, erwartet=0, erzielt=0, stueck=0)
    for z in zeilen:
        if z["art"] == "halten":
            aus["uebersprungen"] += 1
            continue
        if z["status"] == "nicht ausgeführt":
            aus["nicht"] += 1
        if z["art"] != "einstellen":
            continue
        aus["einstellen"] += 1
        if z["eingestellt"] or z["verkauft"]:
            aus["eingestellt"] += 1
        if z["verkauft"] and z["netto"] and z["menge"]:
            aus["verkauft"] += 1
            stueck = min(z["verkauft"], z["menge"])
            aus["stueck"] += stueck
            aus["erwartet"] += z["netto"] * stueck // z["menge"]
            aus["erzielt"] += z["erloes"] * stueck // z["verkauft"]
    return aus
