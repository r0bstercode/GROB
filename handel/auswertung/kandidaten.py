"""S3-Kandidaten: guenstig kaufen, teurer verkaufen (Plan 7.4 und 7.5). Hier wird nur gerechnet.

Ein Kandidat kommt aus der Preisdatei und ist KEINE Kaufempfehlung. Die Preisdatei kennt die Menge zum Mindestpreis
nicht; gesichert ist ohne Pruefung am AH genau ein Stueck (Abnahmefall 2). Kandidaten speisen das Papierkonto.

finde() ist eine reine Funktion: Sie liest nur, was ihr uebergeben wird (Marktwerte zu einem Zeitpunkt, Einstellungen,
eigene Verkaeufe, Pruefungen am AH). So liefert ein Replay dieselben Ergebnisse wie der laufende Betrieb (Plan 8.2).


Ohne TSM (VT7f, doku\\Autonomie-Marktquelle-2026-12-01.md Paket C): Der Regionsvergleich (rmv) kommt nur aus der Preisdatei.
Fehlt er, weil es keine Preisdatei gibt, faellt das Item nicht heraus; der Kandidat traegt dann datenstand 'eingeschraenkt'
mit dem Grund REGION_FEHLT. Fehlt er bei vorhandener Preisdatei, bleibt der Filter wie bisher. Unterschieden wird ueber die
Herkunft der Werte (zeile['herkunft']), nicht ueber die Guete. Den Langzeitwert h60 liefert die Marktquelle ohne TSM schon aus
ihrem Ersatz (eigener Verlauf oder geeichter Anbieterwert); "keine_geschichte" heisst darum: auch der Ersatz fehlt.
"""

import time

from . import datenstand, pruefregel, rechnen

GUELTIG_KANDIDAT = 75 * 60        # Sekunden nach dem Preisstand
GUELTIG_GEPRUEFT = 10 * 60        # Sekunden nach einer Pruefung am AH
VARIANTEN_KLASSEN = (2, 4)        # Waffen und Ruestungen; ab Qualitaet 2 koennen sie Zufallsverzauberungen tragen (Plan 2.5)
REGION_FEHLT = "Regionsvergleich fehlt (TSM fehlt)"
DATENSTAND_GROESSEN = ("min", "N", "h60", "vpt", "vq")      # worauf ein Kandidat beruht (ohne rmv, das REGION_FEHLT abdeckt)

# Reihenfolge der Pflichtfilter; der erste, an dem ein Item haengen bleibt, wird gezaehlt.
FILTER = (
    ("variante", "Schlüssel mit Variante"),
    ("kein_preis", "kein Mindestpreis, kein Normalpreis oder keine regionalen Zahlen"),
    ("gebunden", "nicht handelbar"),
    ("kann_varianten", "Waffe oder Rüstung, die Varianten haben kann"),
    ("wenig_auktionen", "zu wenige Auktionen im AH"),
    ("dreht_nicht", "regional zu wenig Umsatz oder zu niedrige Verkaufsquote"),
    ("keine_geschichte", "kein Wert über 60 Tage"),
    ("realm_region", "unser Marktwert weicht zu stark vom regionalen ab"),
)


def tag(zeit):
    return time.strftime("%Y-%m-%d", time.localtime(zeit))


def pflichtfilter(m, o, l):
    """Der erste Pflichtfilter, an dem das Item haengen bleibt, oder None. m: Zeile aus lager.Markt, o: [order], l: [liquide]."""
    if "::" in m["item"] or not m["item"].startswith("i:"):
        return "variante"
    if not m["min"] or not m["N"] or m["vq"] is None or m["vpt"] is None or not m["akt"]:
        return "kein_preis"
    if m.get("bop"):
        return "gebunden"
    if m.get("klasse") in VARIANTEN_KLASSEN and (m["qualitaet"] or 0) >= 2:
        return "kann_varianten"
    if (m["n"] or 0) < o["auktionen_min"]:
        return "wenig_auktionen"
    if m["vpt"] < l["verkaeufe_pro_tag_min"] or m["vq"] < l["verkaufsquote_min"]:
        return "dreht_nicht"
    if not m["h60"]:
        return "keine_geschichte"              # h60 ist ohne TSM schon der Ersatz der Marktquelle: hier fehlt auch er
    if not m["mv14"]:
        return "realm_region"
    if not m["rmv"]:
        return None if ohne_preisdatei(m) else "realm_region"      # ohne TSM: kein Vergleich moeglich, Kandidat eingeschraenkt
    if not o["realm_region_min"] <= m["mv14"] / m["rmv"] <= o["realm_region_max"]:
        return "realm_region"
    return None


def ohne_preisdatei(m):
    """True, wenn kein Wert der Zeile aus der Preisdatei stammt (Marktquelle ohne TSM). Zeilen ohne herkunft (alte Form,
    Ersatz im Test) gelten als mit Preisdatei: Dann bleibt alles wie vor der Umstellung."""
    h = m.get("herkunft")
    return bool(h) and "tsm" not in h.values()


def datenstand_von(m):
    """(zustand, grund) eines Kandidaten wie datenstand.zustand_aus_werten: voll, wenn alles gemessen ist; sonst eingeschraenkt mit dem
    ersten Grund. Fehlt der Regionsvergleich mangels TSM, ist das der Grund (REGION_FEHLT). Zeilen ohne guete gelten als voll."""
    if not m.get("rmv") and ohne_preisdatei(m):
        return datenstand.EINGESCHRAENKT, REGION_FEHLT
    guete, gruende = m.get("guete") or {}, m.get("grund") or {}
    for g in DATENSTAND_GROESSEN:
        if guete.get(g) not in (None, "gemessen"):
            return datenstand.EINGESCHRAENKT, gruende.get(g) or "%s geschätzt" % g
    return datenstand.VOLL, None


def signal(m, o):
    """'S3b' (Ausreisser), 'S3a' (Preisdelle) oder None."""
    if m["min"] <= o["ausreisser"] * m["akt"] and m["akt"] >= o["akt_min"] * m["N"]:
        return "S3b"
    if m["min"] <= o["abschlag_delle"] * m["N"]:
        return "S3a"
    return None


def kaufgrenze(m, menge, o):
    """L je Stueck: (0,85 x N x 0,95 - R x D / Menge) / (1 + Mindestmarge). Gibt (L, D) zurueck."""
    d = rechnen.gebuehr(m["H"], menge, 24)
    r = rechnen.fehlversuche(m["vq"])
    return int((rechnen.S_NIEDRIG * m["N"] * 0.95 - r * d / menge) / (1 + o["marge_min"])), d


def gewinn(m, menge, einstand):
    """Gewinn der Order als Spanne (niedrig, mittel, hoch): abgerundet(Menge x S x 0,95) - Einstand - R x D."""
    d = rechnen.gebuehr(m["H"], menge, 24)
    verloren = int(round(rechnen.fehlversuche(m["vq"]) * d))
    return tuple(rechnen.netto_aus_brutto(int(menge * m["N"] * s)) - einstand - verloren for s in (rechnen.S_NIEDRIG, rechnen.S_MITTEL, rechnen.S_HOCH))


def bewerte(m, o, stand_zeit, hat_verkauft=False, scan=None, jetzt=None):
    """Bewertet ein Item, das die Pflichtfilter bestanden hat und ein Signal traegt. Gibt (kandidat_oder_None, ablehnung_oder_None) zurueck.

    Mit Pruefung am AH entscheidet pruefregel.kauf, dieselbe Regel wie im Addon (Regel.lua). jetzt: Zeitpunkt der Entscheidung;
    eine Pruefung, die dann aelter ist als zehn Minuten, bestaetigt nichts mehr und wird nur vermerkt.
    """
    art = signal(m, o)
    abgelaufen = None
    if scan is not None and jetzt is not None and jetzt - scan["zeit"] > GUELTIG_GEPRUEFT:
        abgelaufen, scan = scan["zeit"], None
    k = dict(kennung="%s|%s|%s" % (art, m["item"], tag(stand_zeit)), signal=art, item=m["item"], name=m["name"], qualitaet=m["qualitaet"],
             eingang={f: m[f] for f in ("min", "n", "akt", "mv14", "h60", "N", "rmv", "vpt", "vq", "H")}, stand=stand_zeit,
             hat_verkauft=bool(hat_verkauft), bestaetigt=False, grund="", pruefung_abgelaufen=abgelaufen)
    k["datenstand"], k["datenstand_grund"] = datenstand_von(m)
    preis = m["min"]
    wunsch = max(1, int(m["vpt"] * o["anteil_tagesmenge"]))
    wunsch = min(wunsch, o["je_item_hoechstens"] // preis)
    if not hat_verkauft:
        wunsch = min(wunsch, o["einsatz_ohne_eigene_verkaeufe"] // preis)
    if wunsch < 1:
        k["grund"] = "Ein Stück kostet mehr als das Limit je Item oder mehr als %s ohne eigene Verkäufe." % _g(o["einsatz_ohne_eigene_verkaeufe"])
        return None, k
    grenze, _ = kaufgrenze(m, wunsch, o)
    if scan is not None:
        # Mit Pruefung: die gemeinsame Kaufregel. Sie nimmt nur, was wirklich bis zur Kaufgrenze im Orderbuch liegt,
        # und lehnt einen Ausreisser ab, hinter dem der Preis nicht wieder beim Ueblichen steht.
        ok, menge, einstand, urteil = pruefregel.kauf(scan["zeilen"], grenze, wunsch, 1 << 60, m["N"], art)
        k.update(bestaetigt=True, geprueft=scan["zeit"], gueltig_bis=scan["zeit"] + GUELTIG_GEPRUEFT, urteil=urteil)
        if not ok:
            k["bestaetigt"] = False
            if menge == 0:
                k.update(wunsch=wunsch, grenze=grenze, grund="Laut deiner Prüfung liegt nichts bis zur Kaufgrenze von %s im AH." % _g(grenze))
            else:
                k.update(wunsch=wunsch, grenze=grenze, grund="Laut deiner Prüfung steht hinter dem billigen Angebot der nächste Preis unter 90 % des Normalpreises. "
                                                             "Der Ausreißer ist dann kein einzelnes Schnäppchen: Der Markt steht tiefer.")
            return None, k
    else:
        menge, einstand = rechnen.kaufbare_menge(None, grenze, wunsch), preis        # ohne Pruefung: ein Stueck
        k["gueltig_bis"] = stand_zeit + GUELTIG_KANDIDAT
    grenze_menge, d = kaufgrenze(m, menge, o)
    ober = gewinn(m, wunsch, wunsch * preis)[1]
    k.update(wunsch=wunsch, menge=menge, einstand=einstand, grenze=grenze_menge, gebuehr=d, gebunden=einstand + d, gewinn=gewinn(m, menge, einstand),
             obergrenze=ober, je_gebunden=0.0)
    if einstand > grenze_menge * menge:
        k["grund"] = "Der Mindestpreis (%s) liegt über der Kaufgrenze (%s)." % (_g(preis), _g(grenze_menge))
        return None, k
    if k["gewinn"][1] < o["gewinn_je_order_min"]:
        k["grund"] = "Mit der gesicherten Menge von %d Stück bleiben %s; nötig sind %s je Order." % (menge, _g(k["gewinn"][1]), _g(o["gewinn_je_order_min"]))
        return None, k
    k["je_gebunden"] = k["gewinn"][1] / k["gebunden"]
    return k, None


def _g(kupfer):
    """Betrag nach der Geldregel (handel\\geld.py, wie Seite und Spiel): "893g 48s", "17s 61c"."""
    from handel import geld
    return geld.text(kupfer)


def finde(markt, konfig, jetzt, verkauft=frozenset(), scans=None):
    """Alle Kandidaten zu den Marktwerten in markt. Reine Funktion.

    verkauft: Menge der Item-Schluessel, die Rob schon am AH verkauft hat. scans: item -> {zeit, zeilen} noch gueltiger Pruefungen.
    Gibt dict(stand, alt, kandidaten, abgelehnt, zaehler) zurueck. zaehler: geprueft, je Filter, bestanden, S3a, S3b.
    """
    o, l = konfig["order"], konfig["liquide"]
    stand = markt.zeit.get("min")
    aus = dict(stand=stand, alt=False, kandidaten=[], abgelehnt=[], zaehler={"geprueft": 0, "bestanden": 0, "S3a": 0, "S3b": 0})
    if not stand or jetzt - stand > GUELTIG_KANDIDAT:
        aus["alt"] = True                      # Fallenfilter "alte Daten": keine Kandidaten bei altem Stand
        return aus
    scans = scans or {}
    # Eine Massenabfrage statt je Item einer (ohne TSM laedt die Marktquelle Verlauf und Scans sonst Item fuer Item)
    viele = getattr(markt, "viele", None)
    zeilen = viele(list(markt.nr), als="zeile") if viele is not None else None
    for schluessel in markt.nr:
        m = zeilen[schluessel] if zeilen is not None else markt.zeile(schluessel)
        if not m["im_stand"]:
            continue
        aus["zaehler"]["geprueft"] += 1
        haengt = pflichtfilter(m, o, l)
        if haengt:
            aus["zaehler"][haengt] = aus["zaehler"].get(haengt, 0) + 1
            continue
        aus["zaehler"]["bestanden"] += 1
        art = signal(m, o)
        if art is None:
            continue
        aus["zaehler"][art] += 1
        k, nein = bewerte(m, o, stand, schluessel in verkauft, scans.get(schluessel), jetzt)
        if k is not None:
            aus["kandidaten"].append(k)
        else:
            aus["abgelehnt"].append(nein)
    aus["kandidaten"].sort(key=lambda k: (-k["je_gebunden"], k["item"]))
    aus["abgelehnt"].sort(key=lambda k: (-(k.get("obergrenze") or 0), k["item"]))
    return aus
