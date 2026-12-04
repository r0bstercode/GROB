"""Preisbild eines Items fuer die Wirtschaftsengine (Plan Wirtschaftsengine, Abschnitt 2 und 4). Nur lesen und rechnen.

Ein Preisbild sagt, was ein Item jetzt bringt und kostet und was es bis zum Horizont voraussichtlich wert ist:
  akt       billigstes Angebot des juengsten Marktstands (oeff_preis, Stundenpunkt); eingestellt wird 1 Kupfer darunter
  mv, lang  Marktwert (14 Tage) und Langzeitwert (60 Tage) des Anbieters, sonst TSM (N, h60), sonst Median der Tagespunkte
  e_h       erwarteter Preis beim Horizont: gewichtetes Mittel aus akt, mv und lang, Trend (kein Vorhersagemodell). Backtest
            1.12.2026: der heutige Preis schaetzt am besten, der Langzeitwert ist im fallenden Markt +31 % zu hoch. Darum akt 0,7 /
            mv 0,2 / lang 0,1, bei fallendem Trend (unter -10 %) 0,8 / 0,2 / 0; eine Preisspitze (akt ueber 1,5 x mv) zaehlt nur 0,3.
  sigma     Streuung der Tagespunkte von Tag zu Tag (10. Perzentil je Tag, hoechstens 14 Tage); ohne genug Tage ein Viertel des
            Preises (geschaetzt). Auf den Horizont skaliert wird in bewertung.Bewertung.sigma (x Wurzel der Tage).
  vpt       Verkaeufe je Tag: das Kleinste aus Anbieter, gelisteter Menge und TSM-Regionsverkaeufen je Tag (Mittel je Realm; der
            Anbieter zaehlt Umlisten mit und meldet bis 25-mal mehr, Backtest 1.12.2026). Ohne TSM-Zahl die geeichte Zahl der
            Marktquelle (marktquelle, "geschaetzt") statt des rohen Anbieterwerts
  chance    Verkaufschance je Einstellung (rechnen.chance; Robs eigene Quote, wenn es genug davon gibt); ohne TSM aus der
            geschaetzten Quote der Marktquelle
  datenstand, datenstand_grund   voll | eingeschraenkt | noch_nicht mit Satz (datenstand.zustand_aus_werten)
  buch      juengstes Orderbuch, wie marktdaten.buch, aber nur mit dem, was zum Wissensstand bekannt war
  qualitaet keine | duenn | ok (Abschnitt 4: duenn = unter 5 Tagespunkten, unter 7 Tagen Spanne oder ohne Orderbuch)

bis: Wissensstand fuer den Rueckblick. Gelesen wird dann nur, was das Programm bis dahin kannte (bekannt_seit <= bis und Zeit <= bis).
"""

import statistics

from .. import lager, marktdaten, rechnen

ALT_STUNDEN = 72                 # ein Stundenpunkt, der aelter ist, gilt nicht mehr als aktueller Preis
TAGE_SIGMA = 14
GEWICHTE = (("akt", 0.7), ("mv", 0.2), ("lang", 0.1))
GEWICHTE_FALLEND = (("akt", 0.8), ("mv", 0.2), ("lang", 0.0))
GEWICHTE_SPITZE = (("akt", 0.3), ("mv", 0.7), ("lang", 0.0))
FAELLT = -0.10                   # Trend unter -10 %: fallender Markt, der Langzeitwert zaehlt nicht
SPITZE = 1.5                     # akt ueber 1,5 x Marktwert: Preisspitze, die Erwartung zieht zum Marktwert
TREND_DAEMPFUNG = 1.0
TREND_KAPPE = 0.20               # der Trend verschiebt den Erwartungswert hoechstens um 20 %
SIGMA_ERSATZ = 0.25              # ohne Tagesreihe: Streuung als Anteil des Preises (Annahme)
CHANCE_ERSATZ = 0.67             # ohne Verkaufsquote: Klasse 0,25-0,40 (Annahme)
DUENN_TAGESPUNKTE = 5
DUENN_TAGE = 7


def _id(schluessel):
    try:
        return int(schluessel[2:].split("::")[0])
    except (TypeError, ValueError):
        return None


def _buch(con, m, item_id, grenze, juengster_stand):
    """Juengstes Orderbuch bis zum Wissensstand, im Format von marktdaten.buch (fuer marktdaten.einkauf als Zwischenspeicher)."""
    b = con.execute("SELECT * FROM oeff_buch WHERE markt_id=? AND item_id=? AND quellzeit<=? AND bekannt_seit<=? ORDER BY quellzeit DESC LIMIT 1",
                    (m["id"], item_id, grenze, grenze)).fetchone()
    if b is None:
        return None
    zeilen = [tuple(z) for z in con.execute("SELECT preis, menge, auktionen, kurz FROM oeff_buch_zeile WHERE buch_id=? ORDER BY preis", (b["id"],))]
    return dict(quellzeit=b["quellzeit"], bekannt_seit=b["bekannt_seit"], zeilen=zeilen, menge=b["menge"], menge_gespeichert=b["menge_gespeichert"],
                auktionen=b["auktionen"], abgeschnitten=bool(b["abgeschnitten"]), alt=bool(juengster_stand) and b["quellzeit"] < juengster_stand - 5)


def _werte(tsm, schluessel):
    """{groesse: marktquelle.Wert} aus lager.Markt.werte_von; ein Markt ohne werte_von (alte Nachbildungen) liefert {}."""
    f = getattr(tsm, "werte_von", None)
    if f is None:
        return {}
    try:
        return f(schluessel) or {}
    except Exception:
        return {}


def preisbild(con, konfig, schluessel, jetzt, bis=None, tsm=None, m=None, horizont_tage=7, werte=None):
    """Das Preisbild eines Items (Modulkopf). tsm: lager.Markt zum selben Wissensstand (wird sonst gebaut). werte: die Marktwerte
    des Items mit Guete (tsm.werte_von, z. B. vorab ueber tsm.viele geladen; sonst einzeln gelesen). Gibt ein dict zurueck;
    fehlende Werte sind None, und annahmen nennt, was geschaetzt ist. datenstand/datenstand_grund: wie belastbar die Marktwerte
    sind (datenstand.zustand_aus_werten).

    Absatz und Chance: Kommt die Verkaufszahl aus der TSM-Preisdatei (oder fehlt sie), wird gerechnet wie bisher. Sonst (ohne TSM
    oder [markt] ergaenzen) zaehlt die geeichte Zahl der Marktquelle statt des rohen sold_per_day des Anbieters, und die Chance kommt
    aus der geschaetzten Quote (Baender) statt der festen Annahme."""
    from .. import datenstand
    grenze = bis if bis is not None else jetzt
    tsm = tsm or lager.Markt(con, konfig, bis=bis)
    t = tsm.zeile(schluessel)
    w = werte if werte is not None else _werte(tsm, schluessel)
    w_vpt, w_vq = w.get("vpt"), w.get("vq")
    absatz_ersatz = w_vpt is not None and w_vpt.herkunft not in (None, "tsm")
    item_id = _id(schluessel)
    m = m if m is not None else marktdaten.markt(con, konfig)
    annahmen = []
    pb = dict(item=schluessel, item_id=item_id, name=t["name"], H=t["H"] or 0, HE=t["HE"], akt=None, p10=None, median=None, menge=None, auktionen=None,
              zeit=None, mv=None, lang=None, trend=0.0, tage=0, tagespunkte=0, sigma=None, sigma_geschaetzt=True, vpt=None, chance=None, buch=None,
              e_h=None, qualitaet="keine", quellen=[], annahmen=annahmen, stand_bis=None, item_qualitaet=t.get("qualitaet"))
    stand_bis = 0
    if m is not None and item_id is not None:
        s = con.execute("SELECT MAX(quellzeit) FROM oeff_stand WHERE markt_id=? AND vollstaendig=1 AND quellzeit<=? AND bekannt_seit<=?",
                        (m["id"], grenze, grenze)).fetchone()[0]
        h = con.execute("SELECT zeit, min_unit, p10_unit, median_unit, menge, auktionen, bekannt_seit FROM oeff_preis WHERE markt_id=? AND item_id=? "
                        "AND aufloesung='h' AND zeit<=? AND bekannt_seit<=? ORDER BY zeit DESC LIMIT 1", (m["id"], item_id, grenze, grenze)).fetchone()
        if h is not None and grenze - h["zeit"] <= ALT_STUNDEN * 3600 and h["min_unit"]:
            pb.update(akt=h["min_unit"], p10=h["p10_unit"], median=h["median_unit"], menge=h["menge"], auktionen=h["auktionen"], zeit=h["zeit"])
            pb["quellen"].append("Marktstand %d" % h["zeit"])
            stand_bis = max(stand_bis, h["zeit"], h["bekannt_seit"])
        k = con.execute("SELECT zeit, market_value, historical_value, trend_pct, days_seen, sold_per_day, bekannt_seit FROM oeff_kennzahl WHERE markt_id=? "
                        "AND item_id=? AND zeit<=? AND bekannt_seit<=? ORDER BY zeit DESC LIMIT 1", (m["id"], item_id, grenze, grenze)).fetchone()
        if k is not None:
            pb.update(mv=k["market_value"], lang=k["historical_value"], trend=(k["trend_pct"] or 0.0) / 100.0)
            if k["sold_per_day"] is not None:
                pb["vpt"] = float(k["sold_per_day"])
            stand_bis = max(stand_bis, k["zeit"], k["bekannt_seit"])
        seit = grenze - TAGE_SIGMA * 86400
        tage = [z for z in con.execute("SELECT zeit, p10_unit, median_unit, bekannt_seit FROM oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='d' "
                                       "AND zeit>? AND zeit<=? AND bekannt_seit<=? ORDER BY zeit", (m["id"], item_id, seit, grenze, grenze)) if z["p10_unit"]]
        reihe = [z["p10_unit"] for z in tage]
        if tage:
            stand_bis = max(stand_bis, max(max(z["zeit"], z["bekannt_seit"]) for z in tage))
            pb["tage"] = (tage[-1]["zeit"] - tage[0]["zeit"]) // 86400 + 1
        else:
            # Ohne Tageswerte: je Tag der Median der Stundenpunkte (10. Perzentil), damit wenigstens eine Streuung da ist
            je_tag = {}
            for z in con.execute("SELECT zeit, p10_unit, bekannt_seit FROM oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='h' AND zeit>? AND zeit<=? "
                                 "AND bekannt_seit<=?", (m["id"], item_id, seit, grenze, grenze)):
                if z["p10_unit"]:
                    je_tag.setdefault(z["zeit"] // 86400, []).append(z["p10_unit"])
            reihe = [int(statistics.median(v)) for _, v in sorted(je_tag.items())]
            pb["tage"] = (max(je_tag) - min(je_tag) + 1) if je_tag else 0
            if reihe:
                annahmen.append("%s: keine Tageswerte, Streuung aus Stundenpunkten" % pb["name"])
        pb["tagespunkte"] = len(reihe)
        if len(reihe) >= 3:
            pb["sigma"] = int(statistics.pstdev(reihe))
            pb["sigma_geschaetzt"] = False
        if pb["lang"] is None and reihe:
            pb["lang"] = int(statistics.median(reihe))
        pb["buch"] = _buch(con, m, item_id, grenze, s)
        if pb["buch"]:
            stand_bis = max(stand_bis, pb["buch"]["quellzeit"], pb["buch"]["bekannt_seit"])
    # TSM als zweite Quelle: Normalpreis und Langzeitwert, regionale Verkaeufe, Verkaufsquote
    if pb["mv"] is None and t.get("N"):
        pb["mv"] = t["N"]
        pb["quellen"].append("TSM-Normalpreis")
    if pb["lang"] is None and t.get("h60"):
        pb["lang"] = t["h60"]
    if pb["akt"] is None and t.get("min"):
        pb["akt"] = t["min"]
        pb["quellen"].append("TSM-Mindestpreis")
        annahmen.append("%s: kein öffentlicher Marktstand, Preis aus der TSM-Preisdatei" % pb["name"])
    if absatz_ersatz:
        # Ohne TSM-Zahl: die geeichte Verkaufszahl der Marktquelle (der rohe Anbieterwert zaehlt Umlisten mit, im Median 6,6-mal zu hoch)
        pb["vpt"] = absatz_je_tag(None, pb["menge"], w_vpt.wert)
        if w_vpt.grund:
            annahmen.append("%s: %s" % (pb["name"], w_vpt.grund))
    else:
        if pb["vpt"] is None and t.get("vpt") is not None:
            annahmen.append("%s: Absatz aus den regionalen TSM-Zahlen" % pb["name"])
        pb["vpt"] = absatz_je_tag(pb["vpt"], pb["menge"], t.get("vpt"))
    if t.get("vq") is not None:
        pb["chance"] = rechnen.chance(t["vq"])
        if w_vq is not None and w_vq.herkunft not in (None, "tsm") and w_vq.grund:
            annahmen.append("%s: %s" % (pb["name"], w_vq.grund))
    else:
        pb["chance"] = CHANCE_ERSATZ
        annahmen.append("%s: keine Verkaufsquote, Chance %d %% angenommen" % (pb["name"], round(CHANCE_ERSATZ * 100)))
    if w:
        pb["datenstand"], pb["datenstand_grund"] = datenstand.zustand_aus_werten(w)
    else:
        pb["datenstand"], pb["datenstand_grund"] = datenstand.EINGESCHRAENKT, "Güte der Marktwerte unbekannt"
    for name in ("min", "akt", "N", "h60"):
        if tsm.zeit.get(name):
            stand_bis = max(stand_bis, tsm.zeit[name])
    pb["stand_bis"] = stand_bis or None
    ref = pb["akt"] or pb["mv"] or pb["lang"]
    if pb["sigma"] is None and ref:
        pb["sigma"] = int(ref * SIGMA_ERSATZ)
        annahmen.append("%s: zu wenige Tagespunkte, Streuung %d %% des Preises angenommen" % (pb["name"], round(SIGMA_ERSATZ * 100)))
    # Datenqualitaet (Abschnitt 4)
    if ref is None:
        pb["qualitaet"] = "keine"
    elif pb["tagespunkte"] < DUENN_TAGESPUNKTE or pb["tage"] < DUENN_TAGE or not pb["buch"]:
        pb["qualitaet"] = "duenn"
    else:
        pb["qualitaet"] = "ok"
    pb["horizont_tage"] = horizont_tage
    erwartung(pb)
    return pb


def absatz_je_tag(anbieter, gelistet, tsm_region):
    """Verkaeufe je Tag fuer den Absatz: das Kleinste aus Anbieter (zaehlt Umlisten mit), heute gelisteter Menge und TSM-Regionsverkaeufen
    je Tag (region_sold_per_day_t / 1000, Mittel je Realm). Fehlende Werte zaehlen nicht; ohne Anbieter und TSM None."""
    werte = [float(x) for x in (anbieter, tsm_region) if x is not None]
    if not werte:
        return None
    if gelistet:
        werte.append(float(gelistet))
    return min(werte)


def erwartung(pb):
    """Setzt e_h, den erwarteten Stueckpreis beim Horizont (Modulkopf). Fehlt ein Teil, zaehlen die uebrigen anteilig."""
    trend = pb.get("trend") or 0.0
    gewichte = GEWICHTE_FALLEND if trend < FAELLT else GEWICHTE
    if pb.get("akt") and pb.get("mv") and pb["akt"] > SPITZE * pb["mv"]:
        gewichte = GEWICHTE_SPITZE
    teile = [(pb[n], g) for n, g in gewichte if pb.get(n) and g > 0]
    if not teile:
        pb["e_h"] = None
        return pb
    basis = sum(w * g for w, g in teile) / sum(g for _, g in teile)
    schub = TREND_DAEMPFUNG * trend * min(pb.get("horizont_tage") or 7, TAGE_SIGMA) / TAGE_SIGMA
    schub = max(-TREND_KAPPE, min(TREND_KAPPE, schub))
    pb["e_h"] = int(basis * (1 + schub))
    return pb


def mit_preis(pb, akt):
    """Dasselbe Preisbild mit einem anderen aktuellen Preis (fuer Grenzpreise): Orderbuch und Erwartung ziehen im selben Verhaeltnis mit."""
    neu = dict(pb)
    if not pb.get("akt") or akt is None:
        return neu
    f = akt / pb["akt"]
    neu["akt"] = int(akt)
    if pb.get("buch"):
        b = dict(pb["buch"])
        b["zeilen"] = [(max(1, int(z[0] * f)),) + tuple(z[1:]) for z in pb["buch"]["zeilen"]]
        neu["buch"] = b
    if pb.get("p10"):
        neu["p10"] = max(1, int(pb["p10"] * f))
    return erwartung(neu)


def verkaufspreis(pb):
    """Einstellpreis je Stueck: 1 Kupfer unter dem billigsten Angebot. None ohne Preis."""
    return max(1, pb["akt"] - 1) if pb.get("akt") else None


def einkauf(pb, menge):
    """Was menge Stueck jetzt kosten (marktdaten.einkauf mit dem Orderbuch dieses Wissensstands): dict(kupfer, gedeckt, rest, art, geschaetzt, grenzpreis)."""
    if menge <= 0:
        return dict(kupfer=0, gedeckt=0, rest=0, art="nichts", geschaetzt=False, grenzpreis=None, text="nichts zu kaufen")
    zeile = None
    if pb.get("akt"):
        zeile = dict(item_id=pb["item_id"], min=pb["akt"], p10=pb.get("p10") or pb["akt"], menge=pb.get("menge") or 0, zeit=pb.get("zeit"))
    buecher = {pb["item_id"]: pb.get("buch")}
    return marktdaten.einkauf(None, None, zeile, menge, pb.get("HE"), buecher=buecher)
