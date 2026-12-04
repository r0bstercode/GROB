"""GROB-Export Welle 4 "luecken": die letzten "kommt"-Reiter in Versorgung, Handeln und Listen (doku\\Paritaet.md, kompakt).

Abschnitte (alle freiwillig, kurze Feldnamen, Woerter statt Saetze; die Saetze baut das Addon in DE und EN):

  versVerbrauch  Versorgung > Verbrauch (wie handel\\fenster\\versorgungseiten.py _reiter_verbrauch, Auswertung verbrauch.auswertung):
             dict(n = gemessene Raidabende, k = Kosten je Abend gemessen, kk = laut Katalog, runs = gemessene Dungeon-Runs,
             letzt = Beginn des letzten Raidabends, i = [je Item: id, name, kat (Katalog je Abend), m (gemessen je Abend, Mittel),
             l (am letzten Abend benutzt), a (Abende), b (Bestand laut Stand), r (reicht fuer so viele Abende), rq ("m" gemessen
             oder "k" Katalog: woraus r gerechnet ist), u (Urteil als Wort: passt, hoch, niedrig, wenig, nie), v (Vorschlag),
             sp ([wenigste, meiste] Stueck an einem gemessenen Abend, Spalte Spanne der Seite; fehlt ohne Messung)]).
             Hoechstens MAX_VERBRAUCH Items, das knappste zuerst.
  versBuffs  Versorgung > Buffs (Ergebnis von buffbeweis.stand ohne Nachweise): dict(n = gemessene Raidabende, i = [je Item des
             Katalogs: id, name, buff (Name des Buffs, nur einer mit Dauer), d (Dauer s), ab (an so vielen Raidabenden benutzt),
             nz (benutzt gesamt), nr (davon im Raid), raid (haelt, faellt, beides), tod (bleibt, verloren, beides),
             x (Items, die diesen Buff ueberschreiben oder von ihm ueberschrieben werden)]).
  handelnChancen  Handeln > Chancen, nur Marktchancen (wie handelnseiten._tabelle_marktchancen, marktdaten.chancen):
             dict(g = 1 Ankerpruefung bestanden / 0 nicht (dann ohne Zeilen, wie die Seite), n = Chancen gesamt, z = Marktstand,
             i = [id, name, a (Art: haendler, breit, duenn), m (Menge), g (Kaufgrenze je Stueck), e (Einsatz), p (Potenzial =
             erwarteter Ueberschuss), ob (1 Orderbuch, 2 Orderbuch aelter als der Marktstand, 0 geschaetzt), t (Tage fuer den
             Verkauf, eine Nachkommastelle), z (Zeit)]). Hoechstens MAX_CHANCEN (die Seite zeigt ebenso viele).
  listenZiele  Listen > Ziel: die gespeicherten Ziele (Wagen aus dem Zielmodus, Herkunft "ziel:herstellen|verkaufen:<item>:<stueck>"),
             neu gerechnet mit ziele.rechne wie die Seite: [je Ziel: l (Liste "L<id>"), id, name, art (h oder v), s (Stueck),
             h (Herstellungen), k (Kosten), zk (Zukauf), f (Fertigprodukt kaufen), fb (1: fertig billiger), oa (Zutaten ohne
             Angebot), kann (1: ein eigener Charakter kann das Rezept, 0: nicht, fehlt: kein Rezept bekannt), zu (fehlende Zutaten),
             vg (Gewinn), vs (Gewinnschwelle je Stueck), vt (Tage fuer den Verkauf), t (Runde 2: die Zutatentabelle der Seite, hoechstens
             MAX_TEILE Zeilen wie erg["wagen"]: [dict(id, b Bedarf, fr frei, fe fehlt (Bedarf - frei, wie die Seite), m Markt je Stueck (Kupfer, fehlt ohne Preis), li Limit je Stueck (Kupfer, fehlt ohne), k Kosten der Fehlmenge bis
             zum Limit (Kupfer; fehlt, wenn ein Teil nicht zu haben ist), w Weg (kaufen, herstellen, farmen, beobachten))])]. Hoechstens MAX_ZIELE.
Listen > Itemsuche braucht keinen Abschnitt: das Addon sucht in den Items, die es aus Paket und Listen schon kennt.
"""

import math

MAX_VERBRAUCH = 30
MAX_BUFFS = 30
MAX_CHANCEN = 15
MAX_ZIELE = 8
MAX_TEILE = 6          # Zutaten je Ziel (Runde 2)

BUDGET = dict(versVerbrauch=9000, versBuffs=12000, handelnChancen=7000, listenZiele=9400)       # zusammen 37.400 von 40.000 Bytes (Runde 2: +3400 fuer t)

URTEIL = {"passt": "passt", "Katalog zu hoch": "hoch", "Katalog zu niedrig": "niedrig", "zu wenig Abende": "wenig", "nie benutzt": "nie"}
RAID = {"hält": "haelt", "fällt ab": "faellt", "beides gesehen": "beides"}
TOD = {"bleibt": "bleibt", "geht verloren": "verloren", "beides gesehen": "beides"}
ART = ("haendler", "breit", "duenn")


def _ganz(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _zahl1(x):
    """Eine Nachkommastelle; ganze Zahlen bleiben ganz (kuerzer im Paket)."""
    if x is None or isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    r = round(float(x), 1)
    return int(r) if r.is_integer() else r


def _ohne_leere(d):
    return {k: v for k, v in d.items() if v is not None and v != "" and v != []}


# ---------------------------------------------------------------------------
# Versorgung > Verbrauch und Buffs
# ---------------------------------------------------------------------------

def _raidabende(a):
    """Die gemessenen Raidabende (ohne die vor Addon 0.19.0), aeltester zuerst."""
    return sorted([s for s in a.get("abende") or () if s.get("art") == "raid" and not s.get("alt")], key=lambda s: s.get("beginn") or 0)


def verbrauchsliste(a, stand):
    """a: verbrauch.auswertung, stand: versorgung.stand. Der Abschnitt verbrauch oder None (kein Item im Katalog)."""
    from handel import addon_export as ae
    raid = _raidabende(a)
    letzter = raid[-1] if raid else None
    bestand = {i.get("item_id"): i.get("bestand") for i in stand.get("items") or () if _ganz(i.get("item_id"))}
    zeilen = []
    for x in a.get("je_item") or ():
        l = x.get("item_id")
        if not _ganz(l) or l <= 0:
            continue
        kat = _zahl1(x.get("katalog_je_abend")) or 0
        m = _zahl1(x.get("gemessen_je_abend"))
        b = ae._zahl(bestand.get(l))
        je, rq = (m, "m") if m else ((kat, "k") if kat else (None, None))
        z = dict(id=l, name=ae._text(x.get("name"), 60), kat=kat, m=m, a=ae._zahl(x.get("abende")), b=b, u=URTEIL.get(x.get("urteil")),
                 v=x.get("vorschlag") if _ganz(x.get("vorschlag")) else None)
        if letzter is not None:
            z["l"] = ae._zahl((letzter.get("nutzung") or {}).get(l, 0))
        if je:
            z["r"], z["rq"] = int(math.floor(b / je + 1e-9)), rq
        sp = x.get("spanne")
        if isinstance(sp, (list, tuple)) and len(sp) == 2 and all(_zahl1(w) is not None for w in sp):
            z["sp"] = [_zahl1(sp[0]), _zahl1(sp[1])]          # Spanne der gemessenen Abende: wenigste und meiste Stueck an einem Abend
        zeilen.append(_ohne_leere(z))
    if not zeilen:
        return None
    zeilen.sort(key=lambda z: (z.get("r") is None, z.get("r") or 0, z.get("name", "")))
    summe = a.get("summe") or {}
    runs = sum(1 for s in a.get("abende") or () if s.get("art") == "dungeon" and not s.get("alt"))
    return _ohne_leere(dict(n=ae._zahl(summe.get("abende")), k=summe.get("kosten_je_abend") if _ganz(summe.get("kosten_je_abend")) else None,
                            kk=ae._zahl(summe.get("katalog_kosten_je_abend")) or None, runs=runs,
                            letzt=ae._zahl(letzter.get("beginn")) if letzter else None, i=zeilen[:MAX_VERBRAUCH]))


def buffliste(a, stand, bb):
    """a: verbrauch.auswertung, stand: versorgung.stand, bb: buffbeweis.stand. Je Item des Katalogs mit Raidverbrauch oder gesehenem
    Buff: wie oft es an Raidabenden benutzt wurde, der Buff (nur einer mit Dauer: Auren und Reittiere, die zufaellig nach einer
    Benutzung kamen, fallen weg), haelt im Raid, nach dem Tod und was sich gegenseitig ueberschreibt. None ohne solches Item."""
    from handel import addon_export as ae
    raid = _raidabende(a)
    katalog = {i["item_id"]: i for i in stand.get("items") or () if _ganz(i.get("item_id"))}
    beste = {}
    for x in bb.get("buffs") or ():
        l = x.get("item")
        if not _ganz(l) or l not in katalog or not _ganz(x.get("dauer")) or x["dauer"] <= 0:
            continue
        if l not in beste or (x.get("wirkung_n") or 0) > (beste[l].get("wirkung_n") or 0):
            beste[l] = x
    nutzung = {x.get("item"): x for x in bb.get("nutzung") or () if _ganz(x.get("item"))}
    gegner = {}
    for p in bb.get("paare") or ():
        if p.get("urteil") == "überschreibt" and _ganz(p.get("item_a")) and _ganz(p.get("item_b")) and p["item_a"] != p["item_b"]:
            gegner.setdefault(p["item_a"], set()).add(p["item_b"])
            gegner.setdefault(p["item_b"], set()).add(p["item_a"])
    ids = {l for l, i in katalog.items() if (i.get("je_abend") or 0) > 0} | set(beste)
    zeilen = []
    for l in ids:
        if l <= 0:
            continue
        x = beste.get(l) or {}
        n = nutzung.get(l) or {}
        z = dict(id=l, name=ae._text(katalog[l].get("name"), 60), buff=ae._text(x.get("buff"), 40) or None, d=x.get("dauer"),
                 ab=sum(1 for s in raid if (s.get("nutzung") or {}).get(l)), nz=ae._zahl(n.get("n")) or None, nr=ae._zahl(n.get("raid")) or None,
                 raid=RAID.get(x.get("raid")), tod=TOD.get(x.get("tod")), x=sorted(gegner.get(l, ()))[:4])
        zeilen.append(_ohne_leere(z))
    if not zeilen:
        return None
    zeilen.sort(key=lambda z: (-z.get("ab", 0), "buff" not in z, -(z.get("nz") or 0), z.get("name", "")))
    return dict(n=len(raid), i=zeilen[:MAX_BUFFS])


def _versorgung(con, konfig, jetzt):
    from handel.auswertung import verbrauch, versorgung
    stand = versorgung.stand(con, konfig, jetzt)
    a = verbrauch.auswertung(con, konfig, jetzt, stand=stand)       # liest das Journal selbst (im Rechenlauf einmal fuer alle)
    aus = dict(versVerbrauch=verbrauchsliste(a, stand))
    try:
        aus["versBuffs"] = buffliste(a, stand, versorgung.buffstand(con, konfig))
    except Exception:
        pass
    return aus


# ---------------------------------------------------------------------------
# Handeln > Chancen
# ---------------------------------------------------------------------------

def chancenliste(liste, geprueft, gesamt=None):
    """liste: marktdaten.chancen (schon sortiert). Ohne bestandene Ankerpruefung nur g = 0 (die Seite zeigt dann auch keine)."""
    from handel import addon_export as ae
    if not geprueft:
        return dict(g=0)
    zeilen = []
    for c in liste or ():
        l = c.get("item_id")
        if not _ganz(l) or l <= 0:
            continue
        beleg = c.get("beleg") or {}
        ob = 1 if beleg.get("orderbuch") else 2 if beleg.get("orderbuch_alt") else 0
        je_tag = beleg.get("verkaeufe_je_tag")
        menge = ae._zahl(c.get("menge"))
        tage = _zahl1(menge / je_tag) if menge and isinstance(je_tag, (int, float)) and je_tag > 0 else None
        zeilen.append(_ohne_leere(dict(id=l, name=ae._text(c.get("name"), 60), a=c.get("art") if c.get("art") in ART else None, m=menge,
                                       g=ae._zahl(c.get("kaufgrenze")), e=ae._zahl(c.get("einsatz")), p=ae._zahl(c.get("gold")), ob=ob, t=tage,
                                       z=ae._zahl(c.get("zeit")) or None)))
        if len(zeilen) >= MAX_CHANCEN:
            break
    zeit = max([z.get("z", 0) for z in zeilen] or [0]) or None
    return _ohne_leere(dict(g=1, n=gesamt if gesamt is not None else len(liste or ()), z=zeit, i=zeilen))


def _chancen(con, konfig, jetzt):
    from handel.auswertung import marktdaten
    m = marktdaten.markt(con, konfig)
    if m is None or marktdaten.letzter_stand(con, m) is None:
        return None                       # noch kein Marktstand: Abschnitt weglassen, das Addon sagt es ruhig
    if not m.get("geprueft"):
        return chancenliste([], False)
    liste, _ = marktdaten.chancen(con, konfig, jetzt, m, marktdaten.uebersicht(con, m))
    return chancenliste(liste, True, len(liste))


# ---------------------------------------------------------------------------
# Listen > Ziel
# ---------------------------------------------------------------------------

def ziel_aus_herkunft(h):
    """'ziel:verkaufen:i:13510:20;rezept:17635' -> (art, produkt, stueck, zauber) oder None (kein Herstell- oder Verkaufsziel)."""
    h = str(h or "")
    if not h.startswith("ziel:"):
        return None
    teile = h[5:].split(";")
    zauber = None
    for t in teile[1:]:
        if t.startswith("rezept:") and t[7:].isdigit():
            zauber = int(t[7:])
    art, _, rest = teile[0].partition(":")
    produkt, _, stueck = rest.rpartition(":")
    if art not in ("herstellen", "verkaufen") or not produkt or not stueck.isdigit():
        return None
    return art, produkt, int(stueck), zauber


def zielzeile(lid, erg):
    from handel import addon_export as ae
    nummer = ae._nummer(erg.get("produkt"))
    if nummer is None:
        return None
    r = erg.get("rezept")
    v = erg.get("verkauf") or {}
    f = erg.get("fertig") or {}
    z = dict(l="L%d" % lid, id=nummer, name=ae._text(erg.get("name"), 60), art="v" if erg.get("art") == "verkaufen" else "h", s=ae._zahl(erg.get("stueck")),
             h=ae._zahl(erg.get("herstellungen")) or None, k=erg.get("kosten") if _ganz(erg.get("kosten")) else None, zk=ae._zahl(erg.get("zukauf")) or None,
             f=ae._zahl(f.get("kupfer")) if not f.get("rest") and f.get("kupfer") else None, fb=1 if erg.get("fertig_billiger") else None,
             oa=ae._zahl(erg.get("ohne_angebot")) or None, kann=(1 if r.get("bekannt") else 0) if r else None,
             zu=sum(1 for w in erg.get("wagen") or () if (w.get("fehlt") or 0) > 0) or None,
             vg=v.get("gewinn") if _ganz(v.get("gewinn")) else None, vs=v.get("schwelle") if _ganz(v.get("schwelle")) else None,
             vt=v.get("tage") if _ganz(v.get("tage")) else None)
    return _ohne_leere(z)


def ziel_teile(con, lid, erg, preise):
    """Die Zutatentabelle eines gespeicherten Ziels wie listenseiten._ziel_ergebnis: je Zeile von erg["wagen"] Bedarf, frei, fehlt, Markt,
    Limit, Kosten und Weg; Limit, Weg und die eingetragene Menge aus der Wagenzeile der Liste lid."""
    from handel import addon_export as ae
    from handel.fenster import listenseiten
    zeilen = {}
    for z in con.execute("SELECT item, menge, kauflimit, weg FROM liste_zeile WHERE liste_id=? AND geloescht IS NULL", (lid,)):
        zeilen.setdefault(z["item"], z)
    aus = []
    for w in (erg.get("wagen") or ())[:MAX_TEILE]:
        nummer = ae._nummer(str(w.get("item") or ""))
        if nummer is None:
            continue
        z = zeilen.get(w["item"])
        fehlt = max(0, int(w.get("bedarf") or 0) - int(w.get("eigen") or 0))
        limit = z["kauflimit"] if z is not None and _ganz(z["kauflimit"]) else None
        p = preise(w["item"])
        k, rest = listenseiten.kosten(fehlt, p, limit)
        e = dict(id=nummer, b=ae._zahl(w.get("bedarf")), fr=ae._zahl(w.get("eigen")), fe=fehlt,
                 m=p["preis"] if _ganz(p.get("preis")) else None, li=limit, k=k if not rest else None,
                 w=z["weg"] if z is not None and z["weg"] in listenseiten.WEGE else "kaufen")
        aus.append(_ohne_leere(e))
    return aus


def _ziele(con, konfig, jetzt, markt):
    from handel.auswertung import lager, listen, ziele
    aus, preise = [], None
    for l in listen.offene_listen(con, "wagen", jetzt):
        z = ziel_aus_herkunft(l.get("herkunft"))
        if z is None:
            continue
        art, produkt, stueck, zauber = z
        if markt is None:
            markt = lager.Markt(con, konfig)
        try:
            erg = ziele.rechne(con, konfig, markt, art, produkt, stueck, jetzt, zauber=zauber, besitzer=l.get("besitzer") or "account")
        except Exception:
            continue                       # ein kaputtes Ziel kostet nur seine Zeile
        zeile = zielzeile(l["id"], erg)
        if zeile:
            try:
                if preise is None:
                    from handel.fenster import listenseiten
                    preise = listenseiten.Preise(con, konfig, jetzt, markt)
                t = ziel_teile(con, l["id"], erg, preise)
                if t:
                    zeile["t"] = t
            except Exception:
                pass                       # ohne Zutatentabelle bleibt die Zeile
            aus.append(zeile)
        if len(aus) >= MAX_ZIELE:
            break
    return aus or None


# ---------------------------------------------------------------------------

def abschnitte(con, konfig, jetzt, kontext):
    kontext = kontext or {}
    teile = (lambda: _versorgung(con, konfig, jetzt),
             lambda: dict(handelnChancen=_chancen(con, konfig, jetzt)),
             lambda: dict(listenZiele=_ziele(con, konfig, jetzt, kontext.get("markt"))))
    aus = {}
    for f in teile:
        try:
            aus.update(f() or {})          # ein Fehler kostet nur diesen Teil
        except Exception:
            continue
    return {k: v for k, v in aus.items() if v is not None}
