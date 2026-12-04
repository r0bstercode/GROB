"""Papierkonto (Plan 8.1) und Replay (Plan 8.2): ein simulierter Handel mit gerechnetem Gold. Es wird nichts gekauft.

Das Konto ist ein Modell mit offen ausgewiesenen Annahmen. Es belegt nicht, dass ein Handel so moeglich gewesen waere.

  Einstieg   nur mit der belegten Menge: ohne Pruefung am AH ein Stueck zum Mindestpreis ("unbestaetigt"),
             mit Pruefung Menge und Preise aus dem Orderbuch, nach derselben Kaufregel wie im Addon (pruefregel.kauf).
             Alle Kaeufe teilen sich ein Konto.
  Zeiten     Drei Zeiten bleiben getrennt: wann ein Preisstand oder Orderbuch beobachtet wurde, wann das Programm davon
             erfuhr, und wann entschieden wird. Ein unbestaetigter Kauf entsteht, wenn das Programm den Preisstand kennt
             (nicht frueher). Ein bestaetigter Kauf entsteht zum Zeitpunkt der Pruefung am AH, und nur, wenn der Kandidat
             dem Programm da schon bekannt war und die Pruefung bis zum naechsten Preisstand beim Tool angekommen ist.
             Was spaeter eintrifft, aendert keine fruehere Entscheidung; es wird als verpasste Pruefung gezaehlt.
  Ausstieg   (Annahme A1) Eingestellt wird beim naechsten angenommenen Besuch, einmal am Tag, zum Preis nach Plan 7.7.
             Verkauft gilt erst, wenn der Mindestpreis ueber eine Zahl aufeinanderfolgender Stundenstaende nicht unter dem
             eigenen Preis lag: aufgerundet(24 x Menge / vpt), mindestens 2. Fehlt das Item in einem Stand oder fehlt ein
             Stand (Luecke), zaehlt das nicht: Ein verschwundenes Angebot ist kein Verkauf (Abnahmefall 3).
             Laeuft die Auktion vorher ab, ist die Gebuehr verloren. Nach raus_nach_tagen endet die Position beim Haendler.
  Empfindlichkeit  Dieselbe Rechnung laeuft mit halber und doppelter Stundenzahl: drei Konten "halb", "normal", "doppelt".

schritt() liest nur, was ihm uebergeben wird. Der laufende Betrieb und ein Replay rufen denselben Schritt Stand fuer Stand
auf und kommen deshalb zum selben Ergebnis.
"""

import json
import math
import random
import time

from . import kandidaten, lager, rechnen

DATA = "AUCTIONDB_NON_COMMODITY_DATA"
FAKTOREN = (("halb", 0.5), ("normal", 1.0), ("doppelt", 2.0))
TAGE = (1, 3, 7)
# Fassung der Rechenregeln. Aendert sie sich, wird das Live-Konto neu aus den Staenden gerechnet.
# 2: Provision rundet ab (Beleg A4). 3: gemeinsame Kaufregel, Entscheidungszeit = Kenntniszeit, Pruefungen nur in ihrem Zeitfenster.
REGEL = 3
MIN_FAELLE, MIN_TAGE, MIN_ITEMS, MAX_ANTEIL, MIN_MITTEL = 30, 14, 10, 0.25, 10000


def neuer_zustand(konfig):
    start = int(konfig["papier"]["startkapital"])
    return dict(version=1, regel=REGEL, stand_id=0, zeit=0, start=start, staende=0, luecken=0, erste_zeit=None,
                konten={name: dict(bar=start, positionen=[], naechste_id=1, besuch_tag="") for name, _ in FAKTOREN},
                faelle={}, wartet_auf_kasse={}, vorher=None, pruefungen=dict(bestaetigt=0, abgelehnt=0, ohne_kandidat=0))


def _tag(t):
    return time.strftime("%Y-%m-%d", time.localtime(t))


def _fuehre_position(p, m, t, luecke, konto, faktor, besuch, pk):
    """Eine offene Position um einen Stand weiterfuehren."""
    for d in TAGE:
        if str(d) not in p["wert_nach"] and t >= p["kauf_zeit"] + d * 86400:
            # Alternativer Ausgang: Was waere die Position wert, haette man sie jetzt zum billigsten Preis minus 1 c losgeschlagen?
            p["wert_nach"][str(d)] = (rechnen.netto_aus_brutto(p["menge"] * (m["min"] - 1)) - p["einstand"]) if m["im_stand"] and m["min"] else None
    if p["status"] == "eingestellt":
        if luecke or not m["im_stand"] or not m["min"]:
            p["treffer"] = 0
        elif m["min"] >= p["preis"]:
            p["treffer"] += 1
        else:
            p["treffer"] = 0
        if p["treffer"] >= p["noetig"]:
            netto = rechnen.netto_aus_brutto(p["menge"] * p["preis"])
            konto["bar"] += netto + p["gebuehr"]                      # die Gebuehr kommt beim Verkauf zurueck (Beleg A4)
            p.update(status="verkauft", ende_zeit=t, erloes=netto, gewinn=netto - p["einstand"] - p["verlorene_gebuehren"])
            return
        if t >= p["eingestellt_zeit"] + p["laufzeit"] * 3600:
            p["verlorene_gebuehren"] += p["gebuehr"]
            p.update(status="wartet", treffer=0, abgelaufen=p.get("abgelaufen", 0) + 1)
    if p["status"] == "wartet" and besuch and t > p["kauf_zeit"]:
        if t - p["kauf_zeit"] > pk["raus_nach_tagen"] * 86400:
            erloes = p["menge"] * m["H"]
            konto["bar"] += erloes
            p.update(status="haendler", ende_zeit=t, erloes=erloes, gewinn=erloes - p["einstand"] - p["verlorene_gebuehren"])
            return
        if m["N"] is None or m["vq"] is None:
            return
        preis, _ = lager.preisvorschlag(m, None)
        if preis is None:
            return                                                    # kein vertretbarer Preis: beim naechsten Besuch wieder
        stunden = rechnen.laufzeit(p["menge"], preis, m["vq"], m["H"])
        d = rechnen.gebuehr(m["H"], p["menge"], stunden)
        if konto["bar"] < d:
            return
        konto["bar"] -= d
        noetig = max(2, int(math.ceil(24 * p["menge"] / m["vpt"] * faktor))) if m["vpt"] else 24
        p.update(status="eingestellt", preis=preis, laufzeit=stunden, gebuehr=d, eingestellt_zeit=t, treffer=0, noetig=noetig,
                 einstellungen=p.get("einstellungen", 0) + 1)


def _frei(konto, markt):
    """Bargeld abzueglich der Einstellgebuehren, die fuer wartende Positionen noch faellig werden."""
    return konto["bar"] - sum(rechnen.gebuehr(markt.zeile(p["item"])["H"], p["menge"], 24) for p in konto["positionen"] if p["status"] == "wartet")


def pruefe_nach(z, markt, stand_zeit, scans, konfig, verkauft=frozenset()):
    """Wendet Pruefungen am AH an, die waehrend der Gueltigkeit eines Preisstands gemacht wurden.

    markt: die Marktwerte dieses Preisstands. scans: item -> {zeit, zeilen}. Entscheidungszeit ist die Zeit der Pruefung.
    Besteht der Kandidat die gemeinsame Kaufregel, entsteht ein bestaetigter Papierkauf mit Menge und Preisen aus dem Orderbuch,
    oder eine schon vorhandene unbestaetigte Position derselben Gelegenheit wird darauf umgestellt.
    """
    o, l = konfig["order"], konfig["liquide"]
    for item in sorted(scans):
        scan = scans[item]
        m = markt.zeile(item)
        if not m["im_stand"] or kandidaten.pflichtfilter(m, o, l) or kandidaten.signal(m, o) is None:
            z["pruefungen"]["ohne_kandidat"] += 1
            continue
        k, nein = kandidaten.bewerte(m, o, stand_zeit, item in verkauft, scan)
        if k is None:
            z["pruefungen"]["abgelehnt"] += 1
            for konto in z["konten"].values():
                for p in konto["positionen"]:
                    if p["kennung"] == nein["kennung"] and p["status"] == "wartet" and not p["bestaetigt"]:
                        p["pruefung"] = nein["grund"]
            continue
        z["pruefungen"]["bestaetigt"] += 1
        for name, _ in FAKTOREN:
            konto = z["konten"][name]
            alt = next((p for p in konto["positionen"] if p["kennung"] == k["kennung"]), None)
            if alt is not None and (alt["bestaetigt"] or alt["status"] != "wartet"):
                continue
            anderes = sum(p["einstand"] for p in konto["positionen"] if p["item"] == item and p["status"] in ("wartet", "eingestellt") and p is not alt)
            mehr = k["einstand"] - (alt["einstand"] if alt else 0)
            if anderes + k["einstand"] > o["je_item_hoechstens"] or mehr + k["gebuehr"] > _frei(konto, markt) + (rechnen.gebuehr(m["H"], alt["menge"], 24) if alt else 0):
                continue
            konto["bar"] -= mehr
            if alt is not None:
                alt.update(menge=k["menge"], einstand=k["einstand"], bestaetigt=True, geprueft=scan["zeit"], erwartet=k["gewinn"][1])
            else:
                konto["positionen"].append(dict(
                    id=konto["naechste_id"], kennung=k["kennung"], signal=k["signal"], item=item, name=k["name"], menge=k["menge"], einstand=k["einstand"],
                    kauf_zeit=scan["zeit"], bestaetigt=True, geprueft=scan["zeit"], status="wartet", treffer=0, verlorene_gebuehren=0, wert_nach={},
                    erwartet=k["gewinn"][1], konfig=konfig.sha256[:12], regel=REGEL))
                konto["naechste_id"] += 1
        if k["kennung"] not in z["faelle"]:
            z["faelle"][k["kennung"]] = dict(signal=k["signal"], item=item, name=k["name"], erste_zeit=scan["zeit"], letzte_zeit=scan["zeit"], staende=0, min=k["eingang"]["min"],
                                             akt=k["eingang"]["akt"], N=k["eingang"]["N"], n=k["eingang"]["n"], menge=k["menge"], erwartet=k["gewinn"][1],
                                             bestaetigt=True, konfig=konfig.sha256[:12])
        else:
            z["faelle"][k["kennung"]].update(bestaetigt=True, menge=k["menge"])


def schritt(z, markt, stand_id, t, konfig, verkauft=frozenset(), scans=None, luecke=False, wissen=None):
    """Fuehrt den Zustand z um einen Stundenstand weiter. markt: Marktwerte, wie sie zu diesem Stand bekannt waren.

    t: Zeit des Preisstands (Beobachtung). wissen: wann das Programm ihn kannte; ein Papierkauf traegt diese Zeit, nicht die fruehere
    Beobachtungszeit. Kandidaten aus dem Preisstand sind unbestaetigt (ein Stueck). Pruefungen am AH gehen ueber pruefe_nach.
    """
    pk, o = konfig["papier"], konfig["order"]
    entscheidung = wissen if wissen is not None else t
    funde = kandidaten.finde(markt, konfig, t, verkauft, scans)
    z.update(stand_id=stand_id, zeit=t, staende=z["staende"] + 1, luecken=z["luecken"] + (1 if luecke else 0))
    if z["erste_zeit"] is None:
        z["erste_zeit"] = t
    heute = _tag(t)
    besuchszeit = time.localtime(t).tm_hour >= pk["besuch_stunde"]
    z["wartet_auf_kasse"] = {}
    for name, faktor in FAKTOREN:
        konto = z["konten"][name]
        besuch = besuchszeit and konto["besuch_tag"] != heute
        if besuch:
            konto["besuch_tag"] = heute
        for p in konto["positionen"]:
            if p["status"] in ("wartet", "eingestellt"):
                _fuehre_position(p, markt.zeile(p["item"]), t, luecke, konto, faktor, besuch, pk)
        # Neue Papierkaeufe: gemeinsames Budget, beste Order je gebundenem Kupfer zuerst (Plan 7.6).
        vorhanden = {p["kennung"] for p in konto["positionen"]}
        for k in funde["kandidaten"]:
            if k["kennung"] in vorhanden:
                continue
            offen = [p for p in konto["positionen"] if p["status"] in ("wartet", "eingestellt")]
            if sum(p["einstand"] for p in offen if p["item"] == k["item"]) + k["einstand"] > o["je_item_hoechstens"]:
                continue
            if k["einstand"] + k["gebuehr"] > _frei(konto, markt):
                if name == "normal":
                    z["wartet_auf_kasse"][k["kennung"]] = k["gebunden"]
                continue
            konto["bar"] -= k["einstand"]
            konto["positionen"].append(dict(
                id=konto["naechste_id"], kennung=k["kennung"], signal=k["signal"], item=k["item"], name=k["name"], menge=k["menge"], einstand=k["einstand"],
                kauf_zeit=entscheidung, beobachtet=t, bestaetigt=k["bestaetigt"], status="wartet", treffer=0, verlorene_gebuehren=0, wert_nach={},
                erwartet=k["gewinn"][1], konfig=konfig.sha256[:12], regel=REGEL))
            konto["naechste_id"] += 1
    for k in funde["kandidaten"]:
        f = z["faelle"].get(k["kennung"])
        if f is None:
            z["faelle"][k["kennung"]] = dict(signal=k["signal"], item=k["item"], name=k["name"], erste_zeit=t, letzte_zeit=t, staende=1, min=k["eingang"]["min"],
                                             akt=k["eingang"]["akt"], N=k["eingang"]["N"], n=k["eingang"]["n"], menge=k["menge"], erwartet=k["gewinn"][1],
                                             bestaetigt=k["bestaetigt"], konfig=konfig.sha256[:12])
        else:
            f.update(letzte_zeit=t, staende=f["staende"] + 1)
    return funde


# ---------------------------------------------------------------------------
# Laufender Betrieb und Replay
# ---------------------------------------------------------------------------

NOCH_NICHT = "Noch nicht: braucht die TSM-Preisdatei."
NOCH_NICHT_GRUND = ("Das Probekonto ist ein Rückblick auf die Stundenstände der TSM-Preisdatei. Ohne TSM gibt es nichts nachzurechnen; "
                    "die übrigen Seiten arbeiten mit dem Marktanbieter.")


def bereit(con, konfig):
    """True, wenn es mindestens einen ausgewerteten Stundenstand der TSM-Preisdatei fuer unseren Realm gibt. Ohne ihn bleibt das
    Probekonto leer, und die Seiten zeigen NOCH_NICHT statt eines leeren Kontos."""
    try:
        return con.execute("SELECT 1 FROM stand WHERE tag=? AND markt=? AND ausgewertet>0 AND abweichend=0 LIMIT 1",
                           (DATA, konfig["markt"]["realm"])).fetchone() is not None
    except Exception:
        return False


def _staende(con, konfig, nach=0, bis=None):
    return con.execute("SELECT id, download_time, bekannt_seit, luecke_s FROM stand WHERE tag=? AND markt=? AND ausgewertet>0 AND abweichend=0 "
                       "AND download_time>? AND download_time<=? ORDER BY download_time, id", (DATA, konfig["markt"]["realm"], nach, bis if bis is not None else 1 << 62)).fetchall()


def verkauft_bis(con, bis):
    """Items, die Rob am AH verkauft hat, soweit das Programm es zum Zeitpunkt bis wusste."""
    return frozenset(z[0].split("::")[0] for z in con.execute(
        "SELECT DISTINCT item FROM buchung WHERE art='verkauf' AND source='Auction' AND fehlt_seit IS NULL AND bekannt_seit<=?", (bis,)))


def scans_im_fenster(con, von, bis, wissen):
    """Pruefungen am AH, die im Zeitraum [von, bis) gemacht wurden und dem Programm spaetestens zum Zeitpunkt wissen bekannt waren.

    Gibt (item -> {zeit, zeilen}, verpasst) zurueck; je Item zaehlt die letzte. verpasst: Pruefungen aus dem Zeitraum, die erst
    spaeter beim Tool ankamen und deshalb keine Entscheidung mehr tragen.
    """
    aus = {}
    for s in con.execute("SELECT id, item, zeit FROM scan WHERE zeit>=? AND zeit<? AND COALESCE(bekannt_seit, zeit)<=? ORDER BY zeit, id", (von, bis, wissen)):
        aus[s["item"]] = dict(zeit=s["zeit"], zeilen=[(x["preis"], x["menge"], x["eigene"]) for x in con.execute(
            "SELECT preis, menge, eigene FROM scan_zeile WHERE scan_id=? ORDER BY preis, lfd", (s["id"],))])
    verpasst = con.execute("SELECT COUNT(*) FROM scan WHERE zeit>=? AND zeit<? AND COALESCE(bekannt_seit, zeit)>?", (von, bis, wissen)).fetchone()[0]
    return aus, verpasst


def scans_bis(con, bis):
    """Pruefungen am AH, die zum Zeitpunkt bis hoechstens eine Stunde alt und dem Programm bekannt waren: item -> {zeit, zeilen}.

    Fuer die Anzeige. Ob eine Pruefung noch etwas bestaetigt (zehn Minuten), entscheidet kandidaten.bewerte.
    """
    aus = {}
    for s in con.execute("SELECT id, item, zeit FROM scan WHERE zeit<=? AND zeit>? AND COALESCE(bekannt_seit, zeit)<=? ORDER BY zeit, id", (bis, bis - lager.SCAN_GUELTIG, bis)):
        aus[s["item"]] = dict(zeit=s["zeit"], zeilen=[(x["preis"], x["menge"], x["eigene"]) for x in con.execute(
            "SELECT preis, menge, eigene FROM scan_zeile WHERE scan_id=? ORDER BY preis, lfd", (s["id"],))])
    return aus


def _lauf(con, konfig, z, staende):
    schwelle = int(konfig["sammler"]["luecke_minuten"]) * 60
    for s in staende:
        luecke = bool(z["zeit"]) and s["download_time"] - z["zeit"] > schwelle
        wissen = s["bekannt_seit"]
        v = z.get("vorher")
        if v:
            # Pruefungen aus der Zeit, in der der vorige Preisstand galt: von seinem Eintreffen bis zum Eintreffen dieses Stands,
            # hoechstens 75 Minuten nach seiner Beobachtung. Sie zaehlen nur, wenn sie dem Programm jetzt bekannt sind.
            ende = min(wissen, v["zeit"] + kandidaten.GUELTIG_KANDIDAT)
            scans, verpasst = scans_im_fenster(con, v["wissen"], ende, wissen)
            z["pruefungen"]["verpasst"] = z["pruefungen"].get("verpasst", 0) + verpasst
            if scans:
                pruefe_nach(z, lager.Markt(con, konfig, bis=v["wissen"]), v["zeit"], scans, konfig, verkauft_bis(con, v["wissen"]))
        schritt(z, lager.Markt(con, konfig, bis=wissen), s["id"], s["download_time"], konfig, verkauft_bis(con, wissen), None, luecke, wissen)
        z["vorher"] = dict(zeit=s["download_time"], wissen=wissen)
    return z


def replay(con, konfig, von=0, bis=None):
    """Rechnet das Papierkonto ueber einen Zeitraum neu, Stand fuer Stand, mit der uebergebenen Konfiguration. Speichert nichts."""
    return _lauf(con, konfig, neuer_zustand(konfig), _staende(con, konfig, von, bis))


def lade(con, kennung="live"):
    try:
        z = con.execute("SELECT zustand FROM papier_lauf WHERE kennung=?", (kennung,)).fetchone()
    except Exception:
        return None                           # Tabelle fehlt in einer Datenbank, die noch kein neuer Sammler geoeffnet hat
    return json.loads(z[0]) if z else None


def fuehre_nach(con, konfig, jetzt):
    """Fuer den Sammler: verarbeitet alle Stundenstaende, die das Live-Konto noch nicht gesehen hat. Gibt ihre Zahl zurueck."""
    z = lade(con)
    veraltet = z is not None and z.get("regel") != REGEL
    if z is None or veraltet:
        z = neuer_zustand(konfig)          # bei geaenderten Rechenregeln: alles neu aus den gespeicherten Staenden
    staende = _staende(con, konfig, z["zeit"])
    if not staende and not veraltet:
        return 0
    _lauf(con, konfig, z, staende)
    with con:
        con.execute("INSERT INTO papier_lauf (kennung, konfig_sha, geaendert, stand_id, zustand) VALUES ('live',?,?,?,?) "
                    "ON CONFLICT(kennung) DO UPDATE SET konfig_sha=excluded.konfig_sha, geaendert=excluded.geaendert, stand_id=excluded.stand_id, zustand=excluded.zustand",
                    (konfig.sha256, jetzt, z["stand_id"], json.dumps(z, ensure_ascii=False, sort_keys=True)))
    return len(staende)


# ---------------------------------------------------------------------------
# Auswertung
# ---------------------------------------------------------------------------

def uebersicht(z, markt=None):
    """Kennzahlen je Konto: bar, gebunden, offene und geschlossene Positionen, Ergebnis."""
    aus = {}
    for name, _ in FAKTOREN:
        konto = z["konten"][name]
        offen = [p for p in konto["positionen"] if p["status"] in ("wartet", "eingestellt")]
        zu = [p for p in konto["positionen"] if p["status"] in ("verkauft", "haendler")]
        gebunden = sum(p["einstand"] for p in offen) + sum(p["gebuehr"] for p in offen if p["status"] == "eingestellt")
        aus[name] = dict(bar=konto["bar"], gebunden=gebunden, offen=len(offen), geschlossen=len(zu), verkauft=sum(1 for p in zu if p["status"] == "verkauft"),
                         beim_haendler=sum(1 for p in zu if p["status"] == "haendler"), ergebnis=sum(p["gewinn"] for p in zu),
                         verlorene_gebuehren=sum(p["verlorene_gebuehren"] for p in konto["positionen"]),
                         verlust_offen=sum(p["verlorene_gebuehren"] for p in offen))
    return aus


def _unteres_quantil(werte, anteil=0.10, zuege=2000, saat=20261129):
    """Bootstrap: unteres Quantil des Mittelwerts. Mit fester Saat, damit dasselbe Konto immer denselben Status bekommt."""
    zufall = random.Random(saat)
    n = len(werte)
    mittel = sorted(sum(zufall.choice(werte) for _ in range(n)) / n for _ in range(zuege))
    return mittel[int(anteil * zuege)]


def status_je_signal(z):
    """Status je Signalart nach Plan 8.1. Ein Fall ist eine abgeschlossene Gelegenheit: Item plus Signalart plus Kalendertag."""
    aus = {}
    for art in ("S3a", "S3b"):
        def faelle(konto):
            return [p for p in z["konten"][konto]["positionen"] if p["signal"] == art and p["status"] in ("verkauft", "haendler")]
        zu, zu2 = faelle("normal"), faelle("doppelt")
        offen = sum(1 for p in z["konten"]["normal"]["positionen"] if p["signal"] == art and p["status"] in ("wartet", "eingestellt"))
        gewinne = [p["gewinn"] for p in zu]
        tage = len({_tag(p["kauf_zeit"]) for p in zu})
        je_item = {}
        for p in zu:
            je_item[p["item"]] = je_item.get(p["item"], 0) + 1
        e = dict(faelle=len(zu), offen=offen, tage=tage, items=len(je_item), groesster_anteil=(max(je_item.values()) / len(zu)) if zu else 0.0,
                 mittel=(sum(gewinne) / len(gewinne)) if gewinne else None, summe=sum(gewinne), gruende=[])
        if len(zu) < MIN_FAELLE:
            e["gruende"].append("%d von %d abgeschlossenen Fällen" % (len(zu), MIN_FAELLE))
        if tage < MIN_TAGE:
            e["gruende"].append("%d von %d Kalendertagen" % (tage, MIN_TAGE))
        if len(je_item) < MIN_ITEMS:
            e["gruende"].append("%d von %d verschiedenen Items" % (len(je_item), MIN_ITEMS))
        if zu and e["groesster_anteil"] > MAX_ANTEIL:
            e["gruende"].append("ein Item stellt %.0f %% der Fälle" % (e["groesster_anteil"] * 100))
        if e["gruende"]:
            e["status"] = "zu wenig Fälle"
        else:
            unten = _unteres_quantil(gewinne)
            g2 = [p["gewinn"] for p in zu2]
            unten2 = _unteres_quantil(g2) if g2 else -1
            e["unteres_quantil"] = unten
            if unten > 0 and e["mittel"] >= MIN_MITTEL and unten2 > 0 and g2 and sum(g2) / len(g2) >= MIN_MITTEL:
                e["status"] = "grün"
            elif e["mittel"] > 0:
                e["status"] = "gelb"
            else:
                e["status"] = "rot"
        aus[art] = e
    return aus


def preisverlauf(con, konfig, z, jetzt):
    """Auswertung 1, getrennt vom Konto: wohin Mindestpreis, aktueller Wert und Auktionszahl nach jedem Signal gegangen sind.

    Das zeigt weder Kaeufer noch verkaufte Stueck. Je Fall der erste Stand mindestens 1, 3 und 7 Tage nach dem Signal.
    """
    realm = konfig["markt"]["realm"]
    aus = []
    for kennung, f in sorted(z["faelle"].items(), key=lambda kv: -kv[1]["erste_zeit"]):
        nr = con.execute("SELECT nr FROM item_schluessel WHERE schluessel=?", (f["item"],)).fetchone()
        e = dict(kennung=kennung, signal=f["signal"], item=f["item"], name=f["name"], zeit=f["erste_zeit"], staende=f["staende"], min=f["min"], akt=f["akt"], n=f["n"],
                 N=f["N"], nach={})
        for d in TAGE:
            ziel = f["erste_zeit"] + d * 86400
            if ziel > jetzt or nr is None:
                continue
            s = con.execute("SELECT s.id, s.download_time, p.min_buyout, p.mv_recent, p.num_auctions FROM stand s LEFT JOIN preis_stunde p ON p.stand_id=s.id AND p.item_nr=? "
                            "WHERE s.tag=? AND s.markt=? AND s.ausgewertet>0 AND s.abweichend=0 AND s.download_time>=? ORDER BY s.download_time LIMIT 1",
                            (nr[0], DATA, realm, ziel)).fetchone()
            if s is not None and s["download_time"] - ziel <= 3 * 3600:
                e["nach"][str(d)] = dict(zeit=s["download_time"], min=s["min_buyout"], akt=s["mv_recent"], n=s["num_auctions"])
        aus.append(e)
    return aus
