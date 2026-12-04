"""GROB-Export Welle 4: Bereich "Produktion" (addon\\RobsHandel\\GrobProduktion.lua), kompakt aus denselben Rechnungen wie die Seite
/produktion (handel\\fenster\\produktionseiten.py) und dem Zielmodus "Beruf leveln" (auswertung\\berufleveln.py).

  prodRezepte  Reiter Rezepte: die besten MAX_REZEPTE Rezepte deiner Charaktere (Zweck Handel, sortiert wie die Seite nach Potenzial),
               je Produkt, wer es kann, Kosten, Erloes nach Abzug, Potenzial, Urteil als Schluessel und die Zahlen fuer den Grund.
               Dazu die Zahlen ueber alle bekannten Rezepte (zahl je Urteil, anzahl, ausLager, lohntSumme).
               Seit 03.12.2026 (doku\\Spielfenster-Exportfelder-2026-12-03.md): je Rezept bl (Beleg der Kosten: g gemessen, s geschaetzt, k keine Daten), die Kachel
               "Mit gekauften Zutaten im Plus" (plus von plusVon, plusHuerde erfuellen die Huerde) und eigen (Zweck Eigenbedarf, siehe eigenbedarf).
  prodChargen  Reiter Chargen: deine Chargen (laufende zuerst, sonst neueste, hoechstens MAX_CHARGEN) und die Produkte mit eigenem
               Absatz als Vorschlag fuer die naechste Charge (nach Potenzial, hoechstens MAX_PRODUKTE).
  prodWege     Reiter Kaufen oder herstellen: je Verbrauchsgut mit Verbrauch je Woche ein Urteil (billigster belegter Weg) und je Weg
               die Kosten je Woche (Zeit mit dem Wert deiner Stunde bewertet), Zeit und Beleg.
  prodBeruf    Reiter Rezept oder Beruf: je eigenem Charakter und Beruf unter dem Hoechstrang die naechsten MAX_SCHRITTE Schritte zum
               Leveln (berufleveln.rechne bis zum Hoechstrang), dazu wie die Seite die Rezepte, die dir fehlen (Ersparnis je Woche,
               Rezeptpreis, bezahlt nach Wochen) und je Beruf die Summe.

Woerter und Saetze baut das Addon (Deutsch und Englisch) aus Schluesseln und Zahlen; Itemnamen nur als Vorgabe (der Client hat sie).
Berufe als Kennung der Fertigkeit (l, wie Berufe.lua) und englischer Name (b). Betraege in Kupfer. Abschnitte ohne Daten fehlen.
Jeder Abschnitt wird fuer sich gerechnet: Ein Fehler kostet nur ihn.
"""

BUDGET = dict(prodRezepte=18000, prodChargen=5000, prodWege=9500, prodBeruf=7500)   # 03.12.2026: +3000 fuer eigen und bl (Spielfenster-Exportfelder), von prodBeruf (schlimmster Fall 6,8 KB)

MAX_REZEPTE = 40
MAX_EIGEN = 20         # Rezepte fuer Eigenbedarf (Zweck Eigenbedarf der Seite)
MAX_CHARGEN = 10
MAX_PRODUKTE = 15
MAX_WEGE = 24
MAX_LEVEL = 6          # Charakter-Beruf-Paare
MAX_SCHRITTE = 4
MAX_FEHLT = 10
MAX_BERUFE = 6
NAME = 40

STAND = {"offen": "offen", "teilweise verkauft": "teilweise", "verkauft": "verkauft", "storniert": "storniert"}
WEG = {"kaufen": "k", "herstellen": "h", "herstellen lassen": "l", "farmen": "f"}
WEG_URTEIL = {"kaufen": "kaufen", "herstellen": "herstellen", "herstellen lassen": "lassen", "farmen": "farmen", "offen": "offen"}
BELEG = {"gemessen": "g", "geschätzt": "s", "Vermutung": "v", "vermutet": "v"}
FARBE = {"orange": "orange", "gelb": "gelb", "grün": "gruen", "grau": "grau"}
LERNEN = ("bekannt", "lehrer", "haendler", "ah")
REZEPT_QUELLE = {"ah": "ah", "nicht im AH": "nicht"}


def _ae():
    from handel import addon_export as ae
    return ae


def _zahl(x):
    return _ae()._zahl(x)


def _id(schluessel):
    return _ae()._nummer(schluessel) if schluessel else None


def _text(x, laenge):
    return _ae()._text(x, laenge)


def _name(x):
    return _text(x, NAME)


def _wert(d, k, x):
    """Traegt eine Zahl ein, wenn es sie gibt (ganze Kupfer); None bleibt weg."""
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        d[k] = int(round(x))


def _komma(x):
    return round(float(x), 1) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _beruf_felder(beruf):
    """{l: Kennung der Fertigkeit} zu 'Alchemy', 'first-aid', 'First Aid'; ohne bekannte Kennung {b: englischer Name}."""
    from handel.auswertung import berufleveln as bl
    from handel.sammler import eigen_rezepte
    n = bl.norm(beruf)
    for linie, name in eigen_rezepte.LINIE.items():
        if bl.norm(name) == n:
            return dict(l=linie)
    return dict(b=_text(" ".join(w.capitalize() for w in n.split()), 30))


# ---------------------------------------------------------------------------
# Rezepte
# ---------------------------------------------------------------------------

def urteil(z):
    """(Urteil, Grund, Zahlen) in denselben Zweigen wie produktionseiten._handel_urteil (Wort -> Schluessel, Satz -> Grund)."""
    from handel.auswertung import lager
    prod = z["prod"]
    if z["netto"] is None:
        return "pruefen", "kein_preis", {}
    if z["potenzial"] is None:
        return "offen", "zutat", {}
    kosten = z["kosten"] or 0
    if z["potenzial"] <= 0:
        return "nicht", "minus", {}
    grenze = max(lager.S2_MIN_VORTEIL, kosten // 10)
    if z["potenzial"] < grenze:
        return "klein", "klein", dict(gr=int(grenze))
    if (prod["vq"] or 0) < lager.S2_MIN_VQ or (prod["vpt"] or 0) < lager.S2_MIN_VPT:
        return "nicht", "selten", dict(vq=int(round((prod["vq"] or 0) * 100)), vpt=_komma(prod["vpt"] or 0))
    if prod["min"] and z["ab_preis"] and prod["min"] < z["ab_preis"]:
        return "pruefen", "billiger", {}
    return "lohnt", "", {}


def _besitzer(con):
    """rezept_kann.charakter ('Tom--00B1C2D3') -> Name des Charakters ('Tom Eiche'), ueber eigen_beruf; sonst gilt der Vorname."""
    aus = {}
    try:
        for c, n in con.execute("SELECT DISTINCT e.besitzer, k.name FROM eigen_beruf e JOIN charakter k ON k.schluessel=e.charakter"):
            if c and n:
                aus[c] = n
    except Exception:
        pass
    return aus


def rezepte(con, konfig, jetzt, markt):
    from handel.fenster import produktionseiten as ps
    zeilen = ps.rezepte_daten(con, konfig, jetzt, markt)
    if not zeilen:
        return None
    namen = _besitzer(con)
    zahl = dict(lohnt=0, klein=0, nicht=0, pruefen=0, offen=0)
    aus_lager, lohnt_summe = 0, 0
    bewertet = []
    for z in zeilen:
        u, r, mehr = urteil(z)
        zahl[u] += 1
        if z["aus_lager"] and not z["fehlt"] and not z["unbekannt"]:
            aus_lager += 1
        if u == "lohnt":
            lohnt_summe += z["potenzial"]
        bewertet.append((z, u, r, mehr))
    bewertet.sort(key=lambda t: (t[0]["potenzial"] is None, -(t[0]["potenzial"] or 0), t[0]["prod"]["name"] or ""))
    items = []
    for z, u, r, mehr in bewertet:
        nummer = _id(z["produkt"])
        if nummer is None:
            continue
        prod = z["prod"]
        wer = sorted({namen.get(c) or ps._person(c) for c in z["charaktere"]})
        e = dict(id=nummer, name=_name(prod["name"]), q=_zahl(prod["qualitaet"]), wer=[_text(w, 24) for w in wer[:3]], n=_zahl(z["stueck"]), u=u)
        if z["mal"] > 1:
            e["m"] = _zahl(z["mal"])
        if z["fehlt"]:
            e["f"] = _zahl(z["fehlt"])
        e.update(_beruf_felder(z["beruf"]))
        if r:
            e["r"] = r
        e.update(mehr)
        _wert(e, "k", z["kosten"])
        _wert(e, "e", z["netto"])
        _wert(e, "p", z["potenzial"])
        if r == "billiger":
            _wert(e, "ab", z["ab_preis"])
            _wert(e, "min", prod["min"])
        if z["aus_lager"]:
            e["al"] = _zahl(z["aus_lager"])
        if z["katalog"]:
            e["eig"] = True
        if u == "offen" and z["unbekannt"]:
            e["ohne"] = [_text(x, 24) for x in z["unbekannt"][:2]]
        e["bl"] = beleg(z)
        items.append(e)
        if len(items) >= MAX_REZEPTE:
            break
    aus = dict(anzahl=len(zeilen), zahl=zahl, ausLager=aus_lager, lohntSumme=int(lohnt_summe), items=items)
    # Kachel "Mit gekauften Zutaten im Plus" (produktionseiten._reiter_rezepte): plus von plusVon Rezepten mit vollstaendigen Preisen
    zukauf = [z["zukauf"] for z in zeilen if z.get("zukauf")]
    aus.update(plus=sum(1 for x in zukauf if (x.get("marge") or 0) > 0), plusVon=len(zukauf), plusHuerde=sum(1 for x in zukauf if x.get("erfuellt")))
    eigen = eigenbedarf(zeilen)
    if eigen:
        aus["eigen"] = eigen
    return aus


def beleg(z):
    """Beleg der Kosten wie produktionseiten._beleg_kosten: g gemessen, s geschaetzt (Zutaten zum Mindestpreis der Preisdatei), k keine Daten."""
    if z["netto"] is None or (z["potenzial"] is None and z["netto"] is not None):
        return "k"
    return "s" if z.get("geschaetzt") else "g"


def eigenbedarf(zeilen):
    """Rezepte > Zweck Eigenbedarf (produktionseiten._rezepte_zeilen_eigen): je Produkt aus dem Versorgungskatalog id, name, q, hs (Herstellung
    je Stueck, Kupfer; fehlt ohne Preis fuer eine Zutat), kp (AH-Kauf je Stueck, Kupfer; fehlt: nicht zu haben), gb 1 = gebunden (nur ohne kp),
    bl Beleg (g, s, k). Ersparnis = kp - hs und die Aktion (Herstellen, wenn hs < kp oder kein kp; sonst Kaufen) rechnet das Addon.
    Sortiert wie die Seite (ohne Herstellpreis zuletzt, sonst nach Name), hoechstens MAX_EIGEN."""
    aus = []
    for z in sorted((z for z in zeilen if z.get("katalog")), key=lambda z: (z["kosten"] is None, z["prod"]["name"] or "")):
        nummer = _id(z["produkt"])
        if nummer is None:
            continue
        e = dict(id=nummer, name=_name(z["prod"]["name"]), q=_zahl(z["prod"]["qualitaet"]))
        if z["kosten"] is not None and z["stueck"]:
            e["hs"] = int(round(z["kosten"] / z["stueck"]))
        kp = z["katalog"].get("preis")
        if isinstance(kp, (int, float)) and not isinstance(kp, bool):
            e["kp"] = int(round(kp))
        elif z["katalog"].get("gebunden"):
            e["gb"] = 1
        e["bl"] = beleg(z)
        aus.append(e)
        if len(aus) >= MAX_EIGEN:
            break
    return aus


# ---------------------------------------------------------------------------
# Chargen
# ---------------------------------------------------------------------------

def chargenliste(con, konfig, jetzt, markt):
    from handel.auswertung import chargen
    produkte = chargen.produkte(con, konfig, markt, jetzt)
    liste = chargen.liste(con, konfig, markt, jetzt)          # neueste zuerst
    if not produkte and not liste:
        return None
    laufend = [c for c in liste if not c["storniert"] and c["rest"]]
    mit_verkauf = [c for c in liste if c["verkauft"] > 0 and not c["storniert"]]
    eigene = []
    for c in sorted(liste, key=lambda c: (bool(c["storniert"]), not c["rest"]))[:MAX_CHARGEN]:
        ent = c["entscheidung"] or {}
        e = dict(nr=_zahl(c["id"]), name=_name(markt.zeile(c["produkt"])["name"]), n=_zahl(c["stueck"]), v=_zahl(c["verkauft"]),
                 ein=_zahl((ent.get("alternativ") or 0) + (ent.get("zukauf") or 0)), s=STAND.get(c["status"], "offen"), t=_zahl(c["zeit"]))
        nummer = _id(c["produkt"])
        if nummer is not None:
            e["id"] = nummer
        if c["verkauft"]:
            e["erl"] = _zahl(c["erloes"])
            e["ue"] = _zahl(c["ueberschuss"])
        if c["rest"] and not c["storniert"]:
            e["geb"] = _zahl(c["gebunden"])
        if ent.get("vorteil") is not None:
            e["erw"] = _zahl(ent["vorteil"])
        eigene.append(e)
    vorschlaege = []
    for x in produkte:
        nummer = _id(x["produkt"])
        if nummer is None:
            continue
        a, p = x["absatz"], x["plan"]
        e = dict(id=nummer, name=_name(p["name"] if p else markt.zeile(x["produkt"])["name"]), verk=_zahl(a["stueck"]), woche=_komma(a["je_woche"]) or 0,
                 best=_zahl(x["im_lager"]) + _zahl(x["in_auktion"]), mgl=_zahl(x["moeglich"]), vs=_zahl(x["vorschlag"]))
        _wert(e, "mitte", a["median_preis"])
        if p:
            _wert(e, "p", p["vorteil"])
        vorschlaege.append(e)
    vorschlaege.sort(key=lambda e: ("p" not in e, -e.get("p", 0), -e["woche"]))
    aus = dict(angelegt=len(liste), offen=len(laufend), mitVerkauf=len(mit_verkauf), chargen=eigene, produkte=vorschlaege[:MAX_PRODUKTE],
               produkteAlle=len(vorschlaege))
    if laufend:
        aus["gebunden"] = _zahl(sum(c["gebunden"] or 0 for c in laufend))
    if mit_verkauf:
        aus["ueberschuss"] = _zahl(sum(c["ueberschuss"] for c in mit_verkauf))
    return aus


# ---------------------------------------------------------------------------
# Kaufen oder herstellen (auswertung.beschaffung.wege)
# ---------------------------------------------------------------------------

def _beschaffung(con, konfig, jetzt, markt, runden):
    """(stand, stunde, wege) wie beschaffung.alles, aber mit Markt und Runden aus dem Export und ohne Farm-Radar."""
    from handel.auswertung import aktivitaet, beschaffung, versorgung
    stand = versorgung.stand(con, konfig, jetzt, markt)
    runden = aktivitaet.runden(con, konfig, jetzt) if runden is None else runden
    stunde = beschaffung.gold_je_stunde(con, konfig, jetzt, runden)
    orte = beschaffung._orte(con, konfig, jetzt, runden, stand, markt)
    return stand, stunde, beschaffung.wege(con, konfig, jetzt, stand, markt, runden, stunde, orte)


def wegeliste(stunde, wege):
    if not wege:
        return None
    items = []
    for x in wege[:MAX_WEGE]:
        e = dict(name=_name(x.get("name")), q=_zahl(x.get("qualitaet")), wo=_komma(x.get("je_woche")) or 0, u=WEG_URTEIL.get(x.get("urteil"), "offen"))
        nummer = x.get("item_id") if isinstance(x.get("item_id"), int) else _id(x.get("schluessel"))
        if nummer:
            e["id"] = nummer
        if x.get("gebunden"):
            e["geb"] = True
        je = {}
        for w in x.get("wege") or ():
            k = WEG.get(w.get("art")) if isinstance(w, dict) else None
            if not k or k in je:
                continue
            d = dict(b=BELEG.get(w.get("beleg"), "v"))
            _wert(d, "g", w.get("gesamt_je_woche"))
            _wert(d, "kw", w.get("kosten_je_woche"))
            _wert(d, "z", w.get("zeit_je_woche_min"))
            je[k] = d
        e["w"] = je
        items.append(e)
    aus = dict(items=items, anzahl=len(wege))
    if isinstance(stunde, dict):
        _wert(aus, "stunde", stunde.get("wert"))
    return aus


# ---------------------------------------------------------------------------
# Rezept oder Beruf: Leveln (berufleveln) und fehlende Rezepte (beschaffung.rezept_lohnt)
# ---------------------------------------------------------------------------

def _schritte(erg):
    """Die ersten Schritte: Skill von/bis, Produkt (id; ohne Produkt der Name des Rezepts), wie man es lernt (w, x Kosten), Farbe am
    Anfang und am Ende (f, f2), erwartete Herstellungen (h) und Kosten je Punkt (jp)."""
    aus = []
    for st in erg["schritte"][:MAX_SCHRITTE]:
        r = st["rezept"]
        farben = [FARBE.get(f, "grau") for f in st["farben"]] or ["grau"]
        e = dict(v=_zahl(st["von"]), bis=_zahl(st["bis"]), w=r["weg"] if r["weg"] in LERNEN else "bekannt", f=farben[0],
                 h=_zahl(st["herstellungen"]["erwartet"]), jp=_zahl(st["je_punkt"]))
        if farben[-1] != farben[0]:
            e["f2"] = farben[-1]
        nummer = _id(r["produkt"])
        if nummer is not None:
            e["id"] = nummer
        else:
            e["name"] = _text(r["name"], 32)
        if r.get("fix"):
            e["x"] = _zahl(r["fix"])
        aus.append(e)
    return aus


def levelliste(con, konfig, jetzt, markt):
    """Je eigenem Charakter und Beruf unter dem Hoechstrang (mit Rezepten im Programm): die naechsten Schritte bis zum Hoechstrang,
    gerechnet wie das Ziel "Beruf leveln" ohne Verkauf der Produkte."""
    from handel.auswertung import berufleveln as bl
    from handel.sammler import charaktere
    kennungen = [k for k, _ in bl.berufe(con)]
    aus = []
    for c in charaktere.sicht(con):
        for name, (rang, hoechst) in sorted(c["berufe"].items()):
            beruf = next((k for k in kennungen if bl.norm(k) == bl.norm(name)), None)
            if beruf is None or rang is None or (hoechst and rang >= hoechst) or rang >= bl.HOECHSTER_SKILL:
                continue
            bis = hoechst if hoechst and hoechst > rang else min(bl.HOECHSTER_SKILL, rang + 75)
            try:
                erg = bl.rechne(con, konfig, markt, beruf, rang, bis, c["schluessel"], jetzt)
            except Exception:
                continue
            if not erg["schritte"]:
                continue
            e = dict(c=_text(c.get("name") or c["schluessel"], 24), r=_zahl(rang), bis=_zahl(bis), s=_schritte(erg),
                     mehr=max(0, len(erg["schritte"]) - MAX_SCHRITTE))
            e.update(_beruf_felder(name))
            _wert(e, "mx", hoechst)
            k = erg.get("kosten") or {}
            _wert(e, "k", k.get("erwartet"))
            _wert(e, "kg", k.get("gut"))
            _wert(e, "ks", k.get("schlecht"))
            if erg.get("herstellungen"):
                _wert(e, "n", erg["herstellungen"].get("erwartet"))
            if erg["luecken"]:
                e["lu"] = len(erg["luecken"])
                e["lu1"] = _zahl(erg["luecken"][0])
            if erg["lernen"]:
                e["neu"] = len(erg["lernen"])
            aus.append(e)
            if len(aus) >= MAX_LEVEL:
                return aus
    return aus


def fehltliste(rez):
    """Wie der Reiter "Rezept oder Beruf" der Seite: Rezepte fuer Verbrauchsgueter, die keiner deiner Charaktere kann, und je Beruf
    die Summe. Gibt (items, berufe) zurueck."""
    rez = rez if isinstance(rez, dict) else {}
    items = []
    for x in [x for x in rez.get("items") or () if isinstance(x, dict)][:MAX_FEHLT]:
        e = dict(name=_text(x.get("name"), 32), wo=_komma(x.get("je_woche")) or 0, rq=REZEPT_QUELLE.get(x.get("rezept_quelle"), "unbekannt"))
        e.update(_beruf_felder(x.get("beruf")))
        nummer = x.get("item_id") if isinstance(x.get("item_id"), int) else _id(x.get("schluessel"))
        if nummer:
            e["id"] = nummer
        _wert(e, "fert", x.get("fertigkeit"))
        _wert(e, "spart", x.get("ersparnis_je_woche"))
        _wert(e, "sps", x.get("ersparnis_je_stueck"))
        _wert(e, "rp", x.get("rezept_preis"))
        ri = x.get("rezept_item") if isinstance(x.get("rezept_item"), dict) else None
        if ri and isinstance(ri.get("item_id"), int):
            e["rid"] = ri["item_id"]
        if x.get("amortisation_wochen") is not None:
            e["am"] = _komma(x["amortisation_wochen"])
        if x.get("preise_fehlen"):
            e["ohne"] = len(x["preise_fehlen"])
        items.append(e)
    berufe = []
    for y in [y for y in rez.get("berufe") or () if isinstance(y, dict)][:MAX_BERUFE]:
        e = _beruf_felder(y.get("beruf"))
        _wert(e, "fert", y.get("fertigkeit"))
        _wert(e, "spart", y.get("ersparnis_je_woche"))
        _wert(e, "rp", y.get("rezepte_preis"))
        e["n"] = len(y.get("items") or ())
        berufe.append(e)
    return items, berufe


def abschnitte(con, konfig, jetzt, kontext):
    from handel.auswertung import beschaffung, lager
    kontext = kontext or {}
    markt = kontext.get("markt") or lager.Markt(con, konfig)
    aus = {}
    for name, f in (("prodRezepte", rezepte), ("prodChargen", chargenliste)):
        try:
            wert = f(con, konfig, jetzt, markt)
        except Exception:
            wert = None
        if wert:
            aus[name] = wert
    stand = None
    try:
        stand, stunde, wege = _beschaffung(con, konfig, jetzt, markt, kontext.get("runden"))
        w = wegeliste(stunde, wege)
        if w:
            aus["prodWege"] = w
    except Exception:
        pass
    beruf = {}
    try:
        level = levelliste(con, konfig, jetzt, markt)
        if level:
            beruf["level"] = level
    except Exception:
        pass
    try:
        items, berufe = fehltliste(beschaffung.rezept_lohnt(con, konfig, jetzt, stand, markt))
        if items:
            beruf["fehlt"] = items
        if berufe:
            beruf["berufe"] = berufe
    except Exception:
        pass
    if beruf:
        aus["prodBeruf"] = beruf
    return aus
