"""GROB-Export (Spielfenster-Exportfelder, Runde 2, 03.12.2026): Analysen > Bilanz und Analysen > Tag fuer das Spiel, gerechnet wie die
Seiten (handel\\fenster\\analyseseiten._reiter_bilanz mit bilanz.je_item/summen/je_woche, _reiter_tag mit tagesabschluss.abschluss).
Nur Zahlen und Schluessel; Geld in Kupfer. Beschrieben in doku\\Spielfenster-Exportfelder-2026-12-03.md.

  bilanz = dict(
    s  Summen ueber alle Items: n Items, r realisiert (FIFO), oe Erloes ohne Einstand, e Erloes am AH netto, eh Erloes bei Haendlern,
       ek Einkauf, pv Provision (geschaetzt), gv Gebuehren verloren (geschaetzt, 24 h), ab abgelaufene Auktionen, rs offen (Stueck),
       rw offener Wert (heute), re Einstand des offenen Bestands, ro offene Items ohne Preis
    i  die MAX_ITEMS wichtigsten Items (meistes bewegtes Geld: das Groesste aus Erloes, Einkauf und offenem Wert; dann Item):
       [dict(id, g gekauft, ek Einstand, v verkauft am AH, e Erloes am AH, eh Erloes Haendler, r realisiert (fehlt ohne verkauften
       Einstand), os verkauft ohne Einstand (Stueck), oe Erloes ohne Einstand, rs offen (Stueck), rw offener Wert (fehlt ohne Preis),
       ab abgelaufen)] - Felder mit 0 fehlen; Varianten zaehlen mit ihrer Grund-ID (dann va = 1)
    x  die uebrigen Items als eine Summenzeile "weitere": dict(n, e, ek, r, rw)
    w  je Woche, neueste zuerst, hoechstens MAX_WOCHEN: [dict(j Jahr, k Kalenderwoche, e, eh, ka Einkauf AH, kh Einkauf Haendler,
       r realisiert, oe Erloes ohne Einstand, v Verkaufsbuchungen, ab abgelaufen)])

  tagesabschluss = [je Tag, heute zuerst, TAGE Tage: dict(
    d   Tag "JJJJ-MM-TT", l 1 = laeuft noch (heute)
    g   Gold aller Charaktere: a Morgen, e Abend/jetzt, u Unterschied (fehlt ohne Goldstand)
    v   verkauft am AH: n Verkaeufe, s Stueck, ne netto, br brutto, pr Provision;  hv an Haendler: n, s, k
    k   gekauft: v Versorgung {n, s, k}, a anderes {n, s, k};  gb Gebuehren: ab abgelaufen, k verloren (geschaetzt), x abgebrochen
    ge  Post und Sonstiges: ei Einnahmen, au Ausgaben;  er erklaert durch Buchungen, re Rest (fehlt ohne Goldstand)
    vi  die MAX_ZEILEN groessten Verkaeufe [dict(id, s, k)];  ki die groessten Kaeufe [dict(id, s, k, z v/a (Zweck), q a/h (AH/Haendler))]
    ru  Runden je Taetigkeit [dict(a, n, s aktive Sekunden, m Muenzgold, w Beute geschaetzt, h je Stunde (fehlt: zu kurz))]
    em  Empfehlungen des Tages je Ausgang {Schluessel: Zahl} (STATUS: verkauft, ausgefuehrt, erledigt, eingestellt, spaeter, teilweise,
        offen, nicht_ausgefuehrt, gehalten, verfallen, abgelehnt)
    ze  Einkaufszettel der Versorgung [dict(id, r Regel, m Menge, g bis je Stueck, gk am selben Tag gekauft)]
    vb  verbraucht laut Journal [dict(id, n)];  un Nachrechnung: nicht genutzte Hinweise [dict(id, m, kg Kaufgrenze, ei Einsatz, er erwartet)]
  )] - leere Teile fehlen.
"""

import datetime

BUDGET = {"bilanz": 10100, "tagesabschluss": 5000}
MAX_ITEMS = 47
MAX_WOCHEN = 8
TAGE = 2                  # heute und gestern: abschluss kostet je Tag etwa 0,12 s im Export (journal.ereignisse liest das ganze Journal
                          # je Aufruf neu); sieben Tage waeren +0,85 s auf etwa 3 s. Aeltere Tage zeigt die Seite.
MAX_ZEILEN = 4            # Verkaeufe, Kaeufe, Zettel, Verbrauch je Tag
MAX_UNGENUTZT = 3
STATUS = {"verkauft": "verkauft", "ausgeführt": "ausgefuehrt", "erledigt": "erledigt", "eingestellt": "eingestellt", "später empfohlen": "spaeter",
          "teilweise": "teilweise", "offen": "offen", "nicht ausgeführt": "nicht_ausgefuehrt", "gehalten": "gehalten", "verfallen": "verfallen",
          "abgelehnt": "abgelehnt"}


def _z(x):
    return int(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else 0


def _ohne_null(d):
    return {k: v for k, v in d.items() if v not in (None, 0, [], {}, "")}


def _id(item):
    teile = str(item or "").split("::")[0].split(":")
    return int(teile[1]) if len(teile) == 2 and teile[0] == "i" and teile[1].isdigit() else None


def _wichtig(z):
    return max(_z(z.get("erloes_ah")) + _z(z.get("erloes_haendler")), _z(z.get("einkauf")), _z(z.get("rest_wert")))


def bilanz(con, konfig, markt):
    from handel.auswertung import bilanz as bil
    realm = konfig["markt"]["tsm_realm"]
    alle = bil.je_item(con, realm, markt)
    if not alle:
        return None
    s = bil.summen(alle)
    aus = dict(s=_ohne_null(dict(n=len(alle), r=_z(s["gewinn"]), oe=_z(s["offen_erloes"]), e=_z(s["erloes_ah"]), eh=_z(s["erloes_haendler"]),
                                 ek=_z(s["einkauf"]), pv=_z(s["provision_geschaetzt"]), gv=_z(s["gebuehr_geschaetzt"]), ab=_z(s["abgelaufen"]),
                                 rs=_z(s["rest_stueck"]), rw=_z(s["rest_wert"]), re=_z(s["rest_einstand"]), ro=_z(s["rest_ohne_preis"]))))
    reihe = sorted((z for z in alle if _id(z["item"]) is not None), key=lambda z: (-_wichtig(z), z["item"]))
    items = []
    for z in reihe[:MAX_ITEMS]:
        e = dict(id=_id(z["item"]), g=_z(z["gekauft"]), ek=_z(z["einkauf"]), v=_z(z["verkauft_ah"]), e=_z(z["erloes_ah"]), eh=_z(z["erloes_haendler"]),
                 os=_z(z.get("offen_stueck")), oe=_z(z.get("offen_erloes")), rs=_z(z.get("rest_stueck")), ab=_z(z.get("abgelaufen")))
        e = _ohne_null(e)
        if z.get("einstand_verkauft"):
            e["r"] = _z(z["gewinn"])
        if z.get("rest_wert") is not None:
            e["rw"] = _z(z["rest_wert"])
        if "::" in str(z["item"]):
            e["va"] = 1
        items.append(e)
    aus["i"] = items
    rest = reihe[MAX_ITEMS:] + [z for z in alle if _id(z["item"]) is None]
    if rest:
        aus["x"] = dict(n=len(rest), e=sum(_z(z["erloes_ah"]) for z in rest), ek=sum(_z(z["einkauf"]) for z in rest),
                        r=sum(_z(z["gewinn"]) for z in rest), rw=sum(_z(z.get("rest_wert")) for z in rest))
    wochen = []
    for w in bil.je_woche(con, realm)[:MAX_WOCHEN]:
        wochen.append(dict(j=w["jahr"], k=w["woche"], **_ohne_null(dict(e=_z(w["erloes_ah"]), eh=_z(w["erloes_haendler"]), ka=_z(w["einkauf_ah"]),
                                                                          kh=_z(w["einkauf_haendler"]), r=_z(w["gewinn"]), oe=_z(w["offen_erloes"]),
                                                                          v=_z(w["verkaeufe"]), ab=_z(w["abgelaufen"])))))
    if wochen:
        aus["w"] = wochen
    return aus


def tag(a):
    """Ein Tag aus tagesabschluss.abschluss als Zahlen und Schluessel (siehe Modulkopf)."""
    e = dict(d=str(a["tag"]))
    if a.get("laeuft"):
        e["l"] = 1
    g = a.get("gold") or {}
    if g.get("differenz") is not None:
        e["g"] = dict(a=_z(g["anfang"]), e=_z(g["ende"]), u=_z(g["differenz"]))
    v, hv = a.get("verkauft") or {}, a.get("haendler_verkauf") or {}
    if v.get("anzahl"):
        e["v"] = dict(n=_z(v["anzahl"]), s=_z(v["stueck"]), ne=_z(v["netto"]), br=_z(v["brutto"]), pr=_z(v["provision"]))
        e["vi"] = [dict(id=_id(x["item"]), s=_z(x["stueck"]), k=_z(x["netto"])) for x in v.get("items") or () if _id(x["item"])][:MAX_ZEILEN]
    if hv.get("anzahl"):
        e["hv"] = dict(n=_z(hv["anzahl"]), s=_z(hv["stueck"]), k=_z(hv["kupfer"]))
    k = a.get("gekauft") or {}
    kk, ki = {}, []
    for schl, wort in (("v", "versorgung"), ("a", "andere")):
        t = k.get(wort) or {}
        if t.get("anzahl"):
            kk[schl] = dict(n=_z(t["anzahl"]), s=_z(t["stueck"]), k=_z(t["kupfer"]))
            ki += [dict(id=_id(x["item"]), s=_z(x["stueck"]), k=_z(x["kupfer"]), z=schl, q="a" if x.get("quelle") == "AH" else "h")
                   for x in t.get("items") or () if _id(x["item"])]
    if kk:
        e["k"] = kk
        e["ki"] = sorted(ki, key=lambda x: (-x["k"], x["id"]))[:MAX_ZEILEN]
    gb = a.get("gebuehren") or {}
    gbx = _ohne_null(dict(ab=_z(gb.get("abgelaufen")), k=_z(gb.get("kupfer")), x=_z(gb.get("abgebrochen"))))
    if gbx:
        e["gb"] = gbx
    ge = a.get("geld") or {}
    gex = _ohne_null(dict(ei=_z(ge.get("einnahmen")), au=_z(ge.get("ausgaben"))))
    if gex:
        e["ge"] = gex
    if a.get("erklaert"):
        e["er"] = _z(a["erklaert"])
    if a.get("rest") is not None:
        e["re"] = _z(a["rest"])
    ru = []
    for r in a.get("runden") or ():
        x = dict(a=str(r.get("art") or "")[:20], n=_z(r.get("runden")), s=_z(r.get("zeit_s")), m=_z(r.get("muenzen")), w=_z(r.get("wert")))
        if r.get("je_stunde_geschaetzt") is not None:
            x["h"] = _z(r["je_stunde_geschaetzt"])
        ru.append(x)
    if ru:
        e["ru"] = ru
    je = (a.get("empfehlungen") or {}).get("je_status") or {}
    em = {}
    for s, n in sorted(je.items()):
        schl = STATUS.get(s, "sonst")
        em[schl] = em.get(schl, 0) + _z(n)
    if em:
        e["em"] = em
    ze = [_ohne_null(dict(id=_id(z.get("item")), r=str(z.get("regel") or "")[:12], m=_z(z.get("menge")), g=_z(z.get("grenze")), gk=_z(z.get("gekauft"))))
          for z in a.get("zettel") or () if _id(z.get("item"))][:MAX_ZEILEN]
    if ze:
        e["ze"] = ze
    vb = [dict(id=_id(x["item"]), n=_z(x["anzahl"])) for x in a.get("verbrauch") or () if _id(x["item"])][:MAX_ZEILEN]
    if vb:
        e["vb"] = vb
    un = [_ohne_null(dict(id=_z(c.get("item_id")), m=_z(c.get("menge")), kg=_z(c.get("kaufgrenze")), ei=_z(c.get("einsatz")), er=_z(c.get("erwartet"))))
          for c in a.get("ungenutzt") or ()][:MAX_UNGENUTZT]
    if un:
        e["un"] = un
    return e


def tagesabschluss(con, konfig, jetzt):
    from handel.auswertung import tagesabschluss as ta
    heute = datetime.date.fromtimestamp(jetzt)
    aus = []
    for i in range(TAGE):
        try:
            a = ta.abschluss(con, konfig, jetzt, None if i == 0 else (heute - datetime.timedelta(days=i)).isoformat())
        except Exception:
            continue                       # ein kaputter Tag kostet nur seine Zeile
        e = tag(a)
        if len(e) > 1 + ("l" in e):
            aus.append(e)
    return aus or None


def abschnitte(con, konfig, jetzt, kontext):
    from handel.auswertung import lager
    kontext = kontext or {}
    aus = {}
    try:
        markt = kontext.get("markt") or lager.Markt(con, konfig)
        aus["bilanz"] = bilanz(con, konfig, markt)
    except Exception:
        pass
    try:
        aus["tagesabschluss"] = tagesabschluss(con, konfig, jetzt)
    except Exception:
        pass
    return {k: v for k, v in aus.items() if v}
