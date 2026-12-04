"""Tagesabschluss (Cockpit C7, Plan 12 "Liste aus Abschnitt 7"): ein Tag auf einen Blick. Hier wird nur gelesen; nur Fakten.

Der Tag laeuft von Mitternacht bis Mitternacht (Ortszeit), heute bis jetzt.

  gold        je Charakter der letzte bekannte Stand vor Tagesbeginn und der letzte bis Tagesende, aus gold_stand (genau) und
              gold_verlauf (TSM, auf ganze Gold gerundet), der juengere Punkt zaehlt. Gibt es vor Tagesbeginn keinen Stand, gilt der
              erste des Tages (der Charakter steht dann in ohne_anfang). Summe ueber alle Charaktere und Unterschied.
  verkauft    Verkaeufe am AH laut TSM-Buchhaltung. TSM bucht netto; brutto ist daraus zurueckgerechnet (netto / 0,95), die
              Provision ist brutto minus netto. Verkaeufe an Haendler stehen getrennt.
  gekauft     Kaeufe des Tages, getrennt nach Versorgung (Items des Katalogs versorgung.toml) und Anderem.
  gebuehren   abgelaufene Auktionen des Tages mit geschaetzter Einstellgebuehr bei 24 Stunden (TSM bucht die Gebuehr nicht).
  geld        Porto, Reparatur und Ueberweisungen des Tages (geldbewegung).
  erklaert    verkauft netto + Haendlerverkauf + Geldeingaenge - Kaeufe - Geldausgaben. rest = Unterschied - erklaert: Beute,
              Questgold und alles, was keine Buchung hat (auch die nicht gebuchten Einstellgebuehren).
  runden      Runden des Tages je Taetigkeit mit Gold je Stunde (rundenhistorie).
  empfehlungen  Empfehlungen des Tages mit ihrem Ausgang (historie.liste).
  zettel      der Einkaufszettel der Versorgung dieses Tages (vorrat_empfehlung) neben den Kaeufen derselben Items am selben Tag.
  ungenutzt   Hinweise, die das Programm an diesem Tag selbst gemeldet hatte (oeff_chance), deren Menge aus dem Orderbuch kaufbar war,
              die spaeter aufgegangen waeren (marktdaten.chancen_ausgang) und von denen Rob an diesem Tag nichts gekauft hat.
              Andere "verpasste Chancen" gibt es nicht (Plan 12 Punkt 8).
  verbrauch   benutzte Verbrauchsgueter des Tages laut Journal des Addons (Ereignis nutz).
"""

import datetime
import sqlite3
import time

from . import bestandswahl, rechnen


def _grenzen(jetzt, tag):
    d = datetime.date.fromisoformat(tag) if tag else datetime.date.fromtimestamp(jetzt)
    von = int(time.mktime(d.timetuple()))
    bis = int(time.mktime((d + datetime.timedelta(days=1)).timetuple()))
    return d, von, bis


def _gold_punkte(con, bis):
    """Alle Goldpunkte vor bis je Charakter: {charakter: [(zeit, rang, kupfer)]}, rang 1 = genauer Stand (gold_stand), 0 = TSM-Verlauf."""
    punkte = {}
    karte = bestandswahl.schluessel_karte(con)         # eigene Erfassung ohne Realm: derselbe Charakter wie "Name-Realm"
    try:
        for z in con.execute("SELECT charakter, zeit, kupfer, quelle FROM gold_stand WHERE zeit<?", (bis,)):
            k = karte.get(z[0], z[0]) if z[3] == bestandswahl.EIGEN else z[0]
            punkte.setdefault(k, []).append((z[1], 1, z[2]))
        for z in con.execute("SELECT charakter, minute*60, kupfer FROM gold_verlauf WHERE minute*60<?", (bis,)):
            punkte.setdefault(z[0], []).append((z[1], 0, z[2]))
    except sqlite3.OperationalError:
        pass
    return punkte


def _gold(con, von, bis):
    """Goldstaende: dict(anfang, ende, differenz, je_charakter, ohne_anfang). Kupfer; None, wenn kein Stand bekannt ist."""
    return _gold_aus(_gold_punkte(con, bis), von, bis)


def gold_je_tag(con, tage):
    """Dieselbe Rechnung wie _gold fuer mehrere Tage, mit einmal gelesenen Punkten (Graph der Uebersicht, Kopf-Abschnitt im Export).
    tage: [(schluessel, von, bis)]. Gibt {schluessel: Ergebnis wie _gold} zurueck."""
    if not tage:
        return {}
    punkte = _gold_punkte(con, max(b for _, _, b in tage))
    return {s: _gold_aus(punkte, von, bis) for s, von, bis in tage}


def _gold_aus(punkte, von, bis):
    je, ohne = [], []
    for charakter, p in sorted(punkte.items()):
        p = sorted(x for x in p if x[0] < bis)     # Zeit, bei gleicher Zeit der genaue Stand zuletzt
        vor = [x for x in p if x[0] < von]
        im = [x for x in p if x[0] >= von]
        if vor:
            anfang = vor[-1][2]
        elif im:
            anfang = im[0][2]
            ohne.append(charakter)
        else:
            continue
        ende = p[-1][2]
        je.append(dict(charakter=charakter, anfang=anfang, ende=ende, differenz=ende - anfang, bewegt=bool(im)))
    if not je:
        return dict(anfang=None, ende=None, differenz=None, je_charakter=[], ohne_anfang=[])
    a, e = sum(x["anfang"] for x in je), sum(x["ende"] for x in je)
    return dict(anfang=a, ende=e, differenz=e - a, je_charakter=je, ohne_anfang=ohne)


def _versorgung_items(con, konfig):
    try:
        from . import versorgung
        _, zeilen = versorgung._grundlage(con, konfig)
        return {z["schluessel"] for z in zeilen if z["schluessel"]}
    except Exception:
        return set()


def _name(markt, item):
    return markt.zeile(item.split("::")[0])["name"] if markt is not None else item


def abschluss(con, konfig, jetzt, tag=None):
    """Ein Tag auf einen Blick (siehe Modulkopf). tag: 'JJJJ-MM-TT', sonst heute. Gibt ein dict zurueck; nie eine Ausnahme wegen
    fehlender Daten (fehlende Teile bleiben leer)."""
    from . import lager
    d, von, bis = _grenzen(jetzt, tag)
    realm = konfig["markt"]["tsm_realm"]
    try:
        markt = lager.Markt(con, konfig)
    except sqlite3.OperationalError:
        markt = None
    aus = dict(tag=d.isoformat(), von=von, bis=min(bis, max(von, jetzt)), laeuft=von <= jetzt < bis)
    aus["gold"] = _gold(con, von, bis)

    v = dict(anzahl=0, stueck=0, netto=0, brutto=0, provision=0, items=[])
    hv = dict(anzahl=0, stueck=0, kupfer=0)
    vers = _versorgung_items(con, konfig)
    kv = dict(anzahl=0, stueck=0, kupfer=0, items=[])
    ka = dict(anzahl=0, stueck=0, kupfer=0, items=[])
    gekauft_je = {}
    try:
        buchungen = con.execute("SELECT art, item, quantity, price, source, player, time FROM buchung WHERE realm=? AND fehlt_seit IS NULL AND time>=? AND time<? "
                                "ORDER BY time, id", (realm, von, bis)).fetchall()
    except sqlite3.OperationalError:
        buchungen = []
    je_v, je_kv, je_ka = {}, {}, {}
    for z in buchungen:
        summe = z["quantity"] * z["price"]
        if z["art"] == "verkauf":
            if z["source"] == "Auction":
                v["anzahl"] += 1
                v["stueck"] += z["quantity"]
                v["netto"] += summe
                x = je_v.setdefault(z["item"], [0, 0])
                x[0] += z["quantity"]
                x[1] += summe
            else:
                hv["anzahl"] += 1
                hv["stueck"] += z["quantity"]
                hv["kupfer"] += summe
            continue
        basis = z["item"].split("::")[0]
        ziel, je = (kv, je_kv) if (z["item"] in vers or basis in vers) else (ka, je_ka)
        ziel["anzahl"] += 1
        ziel["stueck"] += z["quantity"]
        ziel["kupfer"] += summe
        x = je.setdefault(z["item"], [0, 0, z["source"]])
        x[0] += z["quantity"]
        x[1] += summe
        if z["source"] == "Auction":
            gekauft_je[basis] = gekauft_je.get(basis, 0) + z["quantity"]
    v["brutto"] = int(round(v["netto"] * 100 / (100 - rechnen.PROVISION_PROZENT)))
    v["provision"] = v["brutto"] - v["netto"]
    v["items"] = sorted((dict(item=i, name=_name(markt, i), stueck=s, netto=k) for i, (s, k) in je_v.items()), key=lambda x: -x["netto"])
    for ziel, je in ((kv, je_kv), (ka, je_ka)):
        ziel["items"] = sorted((dict(item=i, name=_name(markt, i), stueck=s, kupfer=k, quelle="AH" if q == "Auction" else "Händler") for i, (s, k, q) in je.items()),
                               key=lambda x: -x["kupfer"])
    aus.update(verkauft=v, haendler_verkauf=hv, gekauft=dict(versorgung=kv, andere=ka, kupfer=kv["kupfer"] + ka["kupfer"]))

    g = dict(abgelaufen=0, kupfer=0, abgebrochen=0, geschaetzt=True)
    try:
        for z in con.execute("SELECT item, art, stack_size, quantity FROM auktion_ende WHERE realm=? AND fehlt_seit IS NULL AND time>=? AND time<?", (realm, von, bis)):
            n = max(1, z["quantity"] // max(1, z["stack_size"]))
            if z["art"] == "abgelaufen":
                g["abgelaufen"] += n
                h = markt.zeile(z["item"].split("::")[0])["H"] if markt is not None else 0
                if h:
                    g["kupfer"] += n * rechnen.gebuehr(h, max(1, z["stack_size"]), 24)
            else:
                g["abgebrochen"] += n
    except sqlite3.OperationalError:
        pass
    aus["gebuehren"] = g

    geld = dict(einnahmen=0, ausgaben=0, je_typ=[])
    try:
        je_typ = {}
        for z in con.execute("SELECT art, typ, SUM(amount), COUNT(*) FROM geldbewegung WHERE realm=? AND fehlt_seit IS NULL AND time>=? AND time<? GROUP BY art, typ",
                             (realm, von, bis)):
            geld["einnahmen" if z[0] == "einnahme" else "ausgaben"] += z[2]
            je_typ[(z[0], z[1])] = (z[2], z[3])
        geld["je_typ"] = [dict(art=a, typ=t, kupfer=k, anzahl=n) for (a, t), (k, n) in sorted(je_typ.items())]
    except sqlite3.OperationalError:
        pass
    aus["geld"] = geld
    erklaert = v["netto"] + hv["kupfer"] + geld["einnahmen"] - aus["gekauft"]["kupfer"] - geld["ausgaben"]
    aus["erklaert"] = erklaert
    aus["rest"] = aus["gold"]["differenz"] - erklaert if aus["gold"]["differenz"] is not None else None

    # Runden des Tages
    try:
        from . import rundenhistorie
        h = rundenhistorie.auswertung(con, konfig, jetzt)
        aus["runden"] = [x for x in h["tage"] if x["tag"] == aus["tag"]]
    except Exception:
        aus["runden"] = []

    # Empfehlungen des Tages mit Ausgang
    try:
        from . import historie
        tage = max(1, int((jetzt - von) // 86400) + 2)
        zeilen = [z for z in (historie.liste(con, konfig, jetzt, tage=tage) or []) if z["tag"] == aus["tag"]]
    except sqlite3.OperationalError:
        zeilen = []
    status = {}
    for z in zeilen:
        status[z["status"]] = status.get(z["status"], 0) + 1
    aus["empfehlungen"] = dict(zeilen=zeilen, je_status=status)

    # Einkaufszettel der Versorgung dieses Tages
    try:
        zettel = [dict(z) for z in con.execute("SELECT * FROM vorrat_empfehlung WHERE tag=? ORDER BY id", (aus["tag"],))]
    except sqlite3.OperationalError:
        zettel = []
    for z in zettel:
        z["gekauft"] = gekauft_je.get(z["item"].split("::")[0], 0)
    aus["zettel"] = zettel

    # Hinweise des Programms an diesem Tag, die kaufbar waren, aufgegangen waeren und nicht genutzt wurden
    ungenutzt = []
    try:
        from . import marktdaten
        m = marktdaten.markt(con, konfig)
        if m is not None:
            for c in marktdaten.chancen_ausgang(con, konfig, jetzt, m):
                if not c["orderbuch"] or c["status"] != "erreicht" or not (von <= c["bekannt_seit"] < bis):
                    continue
                if gekauft_je.get("i:%d" % c["item_id"], 0) > 0:
                    continue
                ungenutzt.append(c)
    except sqlite3.OperationalError:
        pass
    aus["ungenutzt"] = ungenutzt

    # Verbrauchsgueter laut Journal
    verbrauch = {}
    try:
        from . import journal
        for _charakter, liste in journal.ereignisse(con).items():
            for e in liste:
                if e.get("e") == "nutz" and isinstance(e.get("l"), int) and von <= e["zeit"] < bis:
                    verbrauch[e["l"]] = verbrauch.get(e["l"], 0) + 1
    except sqlite3.OperationalError:
        pass
    aus["verbrauch"] = sorted((dict(item="i:%d" % i, name=_name(markt, "i:%d" % i), anzahl=n) for i, n in verbrauch.items()), key=lambda x: (-x["anzahl"], x["name"]))
    return aus
