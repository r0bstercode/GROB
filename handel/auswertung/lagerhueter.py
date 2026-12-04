"""Lagerhueter (Cockpit C7, Plan 12 "Liste aus Abschnitt 7"): Bestand, der sich nicht bewegt. Hier wird nur gelesen und gerechnet.

Grundlage ist die Lagerliste (lager.lagerliste): der handelbare Bestand aller Charaktere laut Bestandsaufnahme, ohne Gebundenes.
Was ganz fuer die Versorgung reserviert, fuer einen Raid vorgesehen oder als "behalten" oder "reserviert" festgelegt ist, fehlt
hier. Ist nur ein Teil reserviert, zaehlt nur der freie Rest.

Eigene Einstellungen je Item laut TSM-Buchhaltung, Varianten bei ihrer Grundform:
  verkauft     Verkaufsbuchungen am AH (eine Buchung ist eine verkaufte Einstellung, wie in lager.eigene_einstellungen)
  abgelaufen   abgelaufene Auktionen (Stueck durch Stapelgroesse)
  eingestellt  verkauft + abgelaufen + abgebrochen
  gebuehren_verloren  geschaetzte Einstellgebuehr der abgelaufenen Auktionen mit 24 Stunden Laufzeit. TSM bucht die Gebuehr nicht;
               die echte Laufzeit ist unbekannt (wie in bilanz.je_item).

Seit wann es im Lager liegt (seit_tagen): aus den Bestandsaufnahmen (eigene Erfassung oder Syndicator, Verlauf laut bestandswahl).
Je Charakter gilt seine juengste Aufnahme bis zur naechsten; laufende Auktionen zaehlen als Bestand. Gezaehlt wird ab dem Beginn
der juengsten ununterbrochenen Strecke, in der irgendein Charakter das Item hatte. Lag es schon in der ersten Aufnahme, ist das
eine Untergrenze (seit_beginn = True): Die Aufzeichnung beginnt erst mit dem Sammler. Beim Wechsel der Quelle eines Charakters
endet keine Strecke; was erst dort auftaucht, gilt ebenfalls als Untergrenze (es kann schon vorher dagelegen haben).

Urteil, die erste zutreffende Regel:
  Lagerhüter   seit dem letzten eigenen Verkauf mindestens EINGESTELLT_OHNE_VERKAUF Mal abgelaufen,
               oder nie eingestellt und seit mindestens LIEGT_TAGE Tagen im Lager.
  läuft        ein eigener Verkauf am AH in den letzten LAEUFT_TAGE Tagen.
  liegt        alles andere.
Neben dem Satz (text) traegt jede Zeile die Regel als Kennwort (regel, siehe REGELN) und die Tage seit dem letzten eigenen
Verkauf (tage_seit_verkauf), damit eine Seite Zahlen statt Saetze zeigen kann (UX5, Plan 5.1).
Verkaufsrat gibt es hier keinen eigenen: empfehlung ist das Urteil der Lagerliste (lager.bewerte_posten), unveraendert.
wert ist der heutige Wert: Menge mal Normalpreis (der vorsichtigere aus 14-Tage-Marktwert und 60-Tage-Wert), ohne Normalpreis
Menge mal Haendlerpreis, sonst None. einstand ist, was Rob laut Buchhaltung dafuer bezahlt hat (lager.einstand_bestand), sonst None.
"""

import sqlite3

from . import bestandswahl, lager, rechnen

EINGESTELLT_OHNE_VERKAUF = 3
LIEGT_TAGE = 14
LAEUFT_TAGE = 14
URTEILE = ("Lagerhüter", "liegt", "läuft")
# Kennwort der Regel, die das Urteil traegt (Feld regel), in der Reihenfolge der Pruefung
REGELN = ("abgelaufen_nach_verkauf", "abgelaufen_nie_verkauft", "nie_eingestellt_lange", "verkauf_kuerzlich", "nie_eingestellt",
          "kein_verkauf_kuerzlich", "eingestellt_ohne_verkauf")


def _basis(item):
    return item.split("::")[0]


def einstellungen(con, konfig, markt=None):
    """Eigene Einstellungen je Grundform: item -> dict(verkauft, abgelaufen, abgebrochen, letzter_verkauf, abgelaufen_seit_verkauf, gebuehren_verloren)."""
    realm = konfig["markt"]["tsm_realm"]
    aus = {}

    def d(item):
        return aus.setdefault(_basis(item), dict(verkauft=0, abgelaufen=0, abgebrochen=0, letzter_verkauf=None, abgelaufen_seit_verkauf=0, gebuehren_verloren=0))
    try:
        verkaeufe = con.execute("SELECT item, time FROM buchung WHERE realm=? AND art='verkauf' AND source='Auction' AND fehlt_seit IS NULL", (realm,)).fetchall()
        enden = con.execute("SELECT item, art, stack_size, quantity, time FROM auktion_ende WHERE realm=? AND fehlt_seit IS NULL", (realm,)).fetchall()
    except sqlite3.OperationalError:
        return aus
    for z in verkaeufe:
        x = d(z["item"])
        x["verkauft"] += 1
        x["letzter_verkauf"] = max(x["letzter_verkauf"] or 0, z["time"])
    for z in enden:
        x = d(z["item"])
        n = max(1, z["quantity"] // max(1, z["stack_size"]))
        if z["art"] == "abgelaufen":
            x["abgelaufen"] += n
            if markt is not None:
                h = markt.zeile(_basis(z["item"]))["H"]
                if h:
                    x["gebuehren_verloren"] += n * rechnen.gebuehr(h, max(1, z["stack_size"]), 24)
        else:
            x["abgebrochen"] += n
    for z in enden:
        x = aus[_basis(z["item"])]
        if z["art"] == "abgelaufen" and z["time"] > (x["letzter_verkauf"] or 0):
            x["abgelaufen_seit_verkauf"] += max(1, z["quantity"] // max(1, z["stack_size"]))
    return aus


def liegt_seit(con):
    """Seit wann jedes Item ununterbrochen im Bestand liegt (siehe Modulkopf): item -> (zeit, seit_beginn). Grundform und genauer
    Schluessel stehen beide drin."""
    try:
        aufnahmen = bestandswahl.verlauf(con)
    except sqlite3.OperationalError:
        return {}
    if not aufnahmen:
        return {}
    gilt = {a["id"] for a in aufnahmen}
    inhalt = {}
    for z in con.execute("SELECT b.aufnahme_id, b.item FROM bestand b JOIN bestand_aufnahme a ON a.id=b.aufnahme_id WHERE a.quelle IN ('eigen','syndicator') AND b.menge>0"):
        if z[0] not in gilt:
            continue
        s = inhalt.setdefault(z[0], set())
        s.add(z[1])
        s.add(_basis(z[1]))
    erste = aufnahmen[0]["zeit"]
    je_char = {}
    seit = {}
    untergrenze = set()                        # erst beim Quellenwechsel aufgetaucht: Beginn unbekannt, wie in der ersten Aufnahme
    for a in aufnahmen:
        je_char[a["schluessel"]] = inhalt.get(a["id"], set())
        da = set().union(*je_char.values())
        for item in da:
            if item not in seit:
                seit[item] = a["zeit"]
                if a["wechsel"]:
                    untergrenze.add(item)
        if a["wechsel"]:
            continue                           # ein Quellenwechsel beendet keine Strecke (Modulkopf von bestandswahl)
        for item in list(seit):
            if item not in da:
                del seit[item]                 # die Strecke ist unterbrochen: beim naechsten Auftauchen beginnt sie neu
                untergrenze.discard(item)
    return {item: (t, t == erste or item in untergrenze) for item, t in seit.items()}


def seit_text(tage, seit_beginn=False):
    """'seit 3 Tagen', 'seit weniger als einem Tag', mit 'mindestens', wenn es schon in der ersten Aufnahme lag."""
    if tage is None:
        return ""
    n = int(tage)
    if n == 0:
        return "seit weniger als einem Tag" if not seit_beginn else "seit Beginn der Aufzeichnung (unter einem Tag)"
    return "seit %s%d Tag%s" % ("mindestens " if seit_beginn else "", n, "" if n == 1 else "en")


def _regel(e, tage, jetzt):
    """Kennwort der Regel, die _urteil anwendet (dieselbe Reihenfolge)."""
    if e["abgelaufen_seit_verkauf"] >= EINGESTELLT_OHNE_VERKAUF:
        return "abgelaufen_nach_verkauf" if e["verkauft"] else "abgelaufen_nie_verkauft"
    eingestellt = e["verkauft"] + e["abgelaufen"] + e["abgebrochen"]
    if eingestellt == 0 and tage is not None and tage >= LIEGT_TAGE:
        return "nie_eingestellt_lange"
    if e["letzter_verkauf"] and jetzt - e["letzter_verkauf"] <= LAEUFT_TAGE * 86400:
        return "verkauf_kuerzlich"
    if eingestellt == 0:
        return "nie_eingestellt"
    return "kein_verkauf_kuerzlich" if e["verkauft"] else "eingestellt_ohne_verkauf"


def _urteil(e, tage, jetzt, seit_beginn=False):
    if e["abgelaufen_seit_verkauf"] >= EINGESTELLT_OHNE_VERKAUF:
        if e["verkauft"]:
            return "Lagerhüter", "Seit dem letzten Verkauf %d Mal eingestellt und abgelaufen." % e["abgelaufen_seit_verkauf"]
        return "Lagerhüter", "%d Mal eingestellt und abgelaufen, nie verkauft." % e["abgelaufen_seit_verkauf"]
    eingestellt = e["verkauft"] + e["abgelaufen"] + e["abgebrochen"]
    if eingestellt == 0 and tage is not None and tage >= LIEGT_TAGE:
        return "Lagerhüter", "Liegt %s im Lager und war nie eingestellt." % seit_text(tage, seit_beginn)
    if e["letzter_verkauf"] and jetzt - e["letzter_verkauf"] <= LAEUFT_TAGE * 86400:
        t = int((jetzt - e["letzter_verkauf"]) // 86400)
        return "läuft", "Zuletzt am AH verkauft %s." % ("heute" if t == 0 else "gestern" if t == 1 else "vor %d Tagen" % t)
    if eingestellt == 0:
        return "liegt", "Nie eingestellt%s." % ((", liegt %s im Lager" % seit_text(tage, seit_beginn)) if tage is not None else "")
    if e["verkauft"]:
        return "liegt", "Kein eigener Verkauf in den letzten %d Tagen." % LAEUFT_TAGE
    return "liegt", "%d Mal eingestellt, noch kein Verkauf." % eingestellt


def liste(con, konfig, jetzt, lagerliste=None):
    """Der freie handelbare Bestand mit Urteil (siehe Modulkopf), Lagerhueter zuerst, dann nach Wert. lagerliste: (markt, posten)
    aus lager.lagerliste, wenn der Aufrufer es schon hat. Gibt eine Liste dicts zurueck."""
    markt, posten = lagerliste if lagerliste is not None else lager.lagerliste(con, konfig, jetzt)
    eigen = einstellungen(con, konfig, markt)
    seit = liegt_seit(con)
    frei = [p for p in posten if p["menge"] > 0 and p.get("markierung") not in ("behalten", "reserviert") and p.get("reserviert", 0) < p.get("gesamt", p["menge"])]
    try:
        einstand = lager.einstand_bestand(con, konfig, {p["item"]: p["menge"] for p in frei})
    except sqlite3.OperationalError:
        einstand = {}
    leer = dict(verkauft=0, abgelaufen=0, abgebrochen=0, letzter_verkauf=None, abgelaufen_seit_verkauf=0, gebuehren_verloren=0)
    aus = []
    for p in frei:
        e = eigen.get(_basis(p["item"]), leer)
        s = seit.get(p["item"]) or seit.get(_basis(p["item"]))
        tage = (jetzt - s[0]) / 86400 if s else None
        urteil, text = _urteil(e, tage, jetzt, bool(s and s[1]))
        if p["N"]:
            wert = p["menge"] * p["N"]
        elif p["H"]:
            wert = p["menge"] * p["H"]
        else:
            wert = None
        es = einstand.get(p["item"])
        aus.append(dict(item=p["item"], name=p["name"], qualitaet=p["qualitaet"], textur=p.get("textur"), menge=p["menge"], gesamt=p.get("gesamt", p["menge"]),
                        reserviert=p.get("reserviert", 0), orte=p.get("orte", {}), wert=wert,
                        seit_tagen=tage, seit_beginn=bool(s and s[1]), eingestellt=e["verkauft"] + e["abgelaufen"] + e["abgebrochen"],
                        verkauft=e["verkauft"], abgelaufen=e["abgelaufen"], abgebrochen=e["abgebrochen"], abgelaufen_seit_verkauf=e["abgelaufen_seit_verkauf"],
                        letzter_verkauf=e["letzter_verkauf"], gebuehren_verloren=e["gebuehren_verloren"],
                        einstand=es["kupfer"] if es else None, einstand_stueck=es["stueck"] if es else None,
                        urteil=urteil, text=text, empfehlung=dict(aktion=p["aktion"], text=p["text"]),
                        regel=_regel(e, tage, jetzt),
                        tage_seit_verkauf=int((jetzt - e["letzter_verkauf"]) // 86400) if e["letzter_verkauf"] else None))
    aus.sort(key=lambda x: (URTEILE.index(x["urteil"]), -(x["wert"] or 0), x["name"]))
    return aus
