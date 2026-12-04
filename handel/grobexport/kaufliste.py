"""GROB "Ein Fenster": die eine ausfuehrbare Kaufliste (Abschnitt "kaufliste"; Vertrag im gemeinsamen Auftrag "Ein Fenster",
doku\\GROB-Ein-Fenster-Plan-2026-12-02.md, Datenwege doku\\Ein-Fenster-Bestand-2026-12-02.md Teil 2 und 3).

JE ITEM GENAU EINE ZEILE, je Herkunft ein Teil. Quellen:
  vorrat  der Einkaufszettel des Vorrats (vorratskauf.zettel, Liste des Standardprofils; kontext["zettel"], sonst aus den Zeilen der
          Engine gelesen, zettel_aus_engine, damit der Zettel nur einmal gerechnet wird; Menge nach den Regeln des Zettels, Limit =
          seine Grenze, kleiner gemacht durch ein Kauflimit der Listenzeile) und Vorratszeilen anderer Profile/Handlisten, fuer die die
          Engine eine Kaufzeile hat (offen = Mindest der Zeile minus Bestand laut Engine-Zeile; Limit = Kauflimit, sonst Grenze der Engine)
  wagen   Wagenzeilen aus der Herkunft der Engine-Kaufzeile (offen laut Engine = Menge minus zugeteilte Kaeufe; Limit = Kauflimit,
          sonst Grenze der Engine). Auffuell-Wagen zaehlen wie Vorrat (Maximum), andere Wagen addieren.
  wunsch  alle offenen Wunschlisten (listen, art wunsch): offen = Menge minus zugeteilte Kaeufe (listen.zuteilung, Post zaehlt als
          gekauft; Bestand zaehlt nicht, Wunsch ist Zusatzware wie in der Engine), Limit = min(Zielpreis, Kauflimit). Addiert.
  wette   Kaufzeilen der Engine ohne Listenherkunft (Wette, Zutat, Investition; Topf handel; topf versorgung ohne Herkunft wird
          "vorrat" ohne Liste). offen = Menge der Engine, Limit = Grenze der Engine. Addiert.
  Hat die Engine eine Kaufzeile, die nach diesen Regeln 0 Stueck ergaebe, gilt ihre Menge (Rueckfall, damit nichts verloren geht).

bedarf = max(Vorrat-Teile, Auffuell-Wagen) + Summe(uebrige Wagen, Wunsch, Wette). Jeder Teil behaelt offen, limit und ok (ok: der
aktuelle Preis ist bekannt und <= limit; ein Teil ohne Limit ist ok, ausser Wunsch: ohne Zielpreis wird nicht gekauft).
limit der Zeile = hoechstes Limit unter den ok-Teilen, sonst das hoechste Limit ueberhaupt.

Preise: das neuere von eigenem Scan (scan/scan_zeile, ohne eigene Auktionen) und oeffentlichem Orderbuch (oeff_buch des Markts
aus konfig), bq = "scan" | "markt", bz = seine Zeit. preis = billigste Stufe, ohne Orderbuch laut Preisdaten (lager.Markt min).
unter/kosten: Stueck je Preisstufe <= Limit, und zwar je Teil gegen SEIN Limit (Teile mit kleinem Limit nehmen zuerst die
billigsten Stufen, dann die anderen; Vorrat-Gruppe als ein Bedarf mit ihrem hoechsten Limit). Nur ein Teil ok (der Fall "nur ein
Limit erfuellt"): limit der Zeile = Limit des ok-Teils, unter/kosten zaehlen nur den ok-Teil, der andere Teil sagt ok=false.
Nie die ganze Menge zum billigsten Preis. Ohne Orderbuch: unter/kosten fehlen, die Zeile zaehlt als "ohne Preis" (teil = true).

warten: Items, deren Teile alle Wunsch-Teile mit ok=false sind (Preis ueber Limit, ohne Limit oder ohne Preis); gleiche Felder.

Herstellen statt kaufen (S10, auswertung\\herstellweg.py, ein Vergleich fuer Vorrat, Vorlagen und Wagen): Kann ein eigener Charakter ein
Item herstellen und ist das billiger (Schwelle [herstellen_oder_kaufen]), steht das Item nicht hier, sondern als Aufgabe "herstellen" in
der Liste der Engine; hier stehen dann seine FEHLENDEN Zutaten (Posten des Zettels mit fuer, Kaufzeilen der Engine aus _eigenbedarf).
warum einer solchen Zutat: "für 29 × Heavy Runecloth Bandage". Bleibt das fertige Item eine Kaufzeile nach einem Vergleich, sagt warum
"fertig billiger als herstellen (x gegen y)" (aus dem Zettel; ohne Zettel das Stichwort der Engine).
rang/bez/zgrund/kid/warum aus der Engine-Kaufzeile (empfehlungen.liste: rang, bezahlbar, budget.zurueckgestellt, kennung, kurz).
zgrund (S21, reserve.grund): "Kauf würde eiserne Reserve anbrechen (Rang n, fehlt x)"; mit Reserve 0 "Gold reicht nicht (...)".
Kopf: gold = verfuegbar (Gold aller Charaktere minus eiserne Reserve), reserve = eiserne Reserve; damit prueft das Addon live nach.
Packen wie die anderen grobexport-Module: kurze Schluessel, None/leer fehlt, Kupfer und Unix-Zeit als ganze Zahlen.
Texte (warum, zgrund) in der geltenden Sprache (handel\\sprache.py: deutsch, im Export nach Daten.lua die Sprache des Spiels).
"""

from handel.auswertung import reserve
from handel.sprache import englisch, t as _t

MAX_ZEILEN = 120               # zeilen + warten zusammen
MAX_STUFEN = 6
NAME_LAENGE = 40
WARUM_LAENGE = 80
BUDGET = {"kaufliste": 45000}   # gemessen 02.12.2026: 30 KB fuer 45 Zeilen
ARTEN = ("vorrat", "wagen", "wunsch", "wette")
WARUM_ART = dict(vorrat="Vorrat unter Ziel", wagen="Wagen offen", wunsch="Wunsch unter Limit", wette="Engine: Kauf")
WARUM_ART_EN = dict(vorrat="Supply below target", wagen="Cart open", wunsch="Wish under limit", wette="Engine: buy")


def _ganz(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _ohne_leere(d):
    return {k: v for k, v in d.items() if v is not None and v != "" and v != [] and v != {}}


def _nummer(s):
    try:
        return int(s[2:].split("::")[0]) if isinstance(s, str) and s.startswith("i:") else None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Orderbuch und Rechnung
# ---------------------------------------------------------------------------

def orderbuch(con, m, schluessel):
    """Das neueste Orderbuch eines Items: (stufen [(preis, menge)] billigste zuerst, nur fremde; bq; bz) oder ([], None, None).
    Eigener Scan (ohne eigene Auktionen), wenn er neuer ist als das oeffentliche Orderbuch, sonst das oeffentliche (Markt m)."""
    scan = buch = None
    try:
        s = con.execute("SELECT id, zeit FROM scan WHERE item=? ORDER BY zeit DESC, id DESC LIMIT 1", (schluessel,)).fetchone()
        if s is not None:
            scan = (s[1], [(z[0], z[1]) for z in con.execute("SELECT preis, menge FROM scan_zeile WHERE scan_id=? AND eigene=0 AND menge>0 "
                                                             "ORDER BY preis, lfd", (s[0],))])
    except Exception:
        scan = None
    nr = _nummer(schluessel)
    if m is not None and nr is not None:
        try:
            b = con.execute("SELECT id, quellzeit FROM oeff_buch WHERE markt_id=? AND item_id=? ORDER BY quellzeit DESC LIMIT 1", (m["id"], nr)).fetchone()
            if b is not None:
                buch = (b[1], [(z[0], z[1]) for z in con.execute("SELECT preis, menge FROM oeff_buch_zeile WHERE buch_id=? AND menge>0 ORDER BY preis",
                                                                 (b[0],))])
        except Exception:
            buch = None
    if scan is not None and (buch is None or scan[0] >= buch[0]):
        return _zusammen(scan[1]), "scan", int(scan[0])
    if buch is not None:
        return _zusammen(buch[1]), "markt", int(buch[0])
    return [], None, None


def _zusammen(zeilen):
    """Gleiche Preise zu einer Stufe, billigste zuerst."""
    je = {}
    for p, n in zeilen:
        if _ganz(p) and p > 0 and n and n > 0:
            je[p] = je.get(p, 0) + int(n)
    return sorted(je.items())


def verteile(stufen, bedarfe):
    """Wie viele Stueck die Bedarfe [(menge, limit oder None)] im Orderbuch bekommen und was sie kosten: (stueck, kupfer). Jeder Bedarf
    nur Stufen <= seinem Limit; Bedarfe mit kleinerem Limit nehmen zuerst die billigsten Stufen (so bekommt jeder, was er bekommen
    kann). Nie die ganze Menge zum billigsten Preis: jede Stufe nur so oft, wie sie Stueck hat."""
    rest = [[p, n] for p, n in stufen]
    stueck = kupfer = 0
    for menge, limit in sorted(((m, l) for m, l in bedarfe if m > 0), key=lambda x: (x[1] is None, x[1] or 0)):
        offen = menge
        for s in rest:
            if offen <= 0:
                break
            if limit is not None and s[0] > limit:
                break
            x = min(offen, s[1])
            if x > 0:
                s[1] -= x
                offen -= x
                stueck += x
                kupfer += x * s[0]
    return stueck, kupfer


def anzeige_stufen(stufen, bedarf):
    """Bis MAX_STUFEN Stufen {p, m}, bis die Menge bedarf erreicht oder ueberschritten ist."""
    aus, summe = [], 0
    for p, n in stufen:
        if len(aus) >= MAX_STUFEN or (summe >= bedarf and aus):
            break
        aus.append(dict(p=int(p), m=int(n)))
        summe += n
    return aus


def _ok(t, preis):
    if preis is None:
        return False
    if t["limit"] is None:
        return t["art"] != "wunsch"
    return preis <= t["limit"]


def rechne_zeile(item, name, q, teile, stufen, preis, bq=None, bz=None):
    """Eine Zeile aus ihren Teilen (je Teil art, l, n, zweck, offen, limit, gruppe "max"|"add", rang). Gibt das Zeilen-dict (ohne
    Engine-Felder) zurueck oder None, wenn nichts offen ist."""
    teile = [dict(t) for t in teile if (t.get("offen") or 0) > 0]
    if not teile:
        return None
    for t in teile:
        t["ok"] = _ok(t, preis)
    gruppe = [t for t in teile if t["gruppe"] == "max"]
    add = [t for t in teile if t["gruppe"] != "max"]
    bedarf = max((t["offen"] for t in gruppe), default=0) + sum(t["offen"] for t in add)
    ok_teile = [t for t in teile if t["ok"]]
    limits_ok = [t["limit"] for t in ok_teile if t["limit"] is not None]
    limits = [t["limit"] for t in teile if t["limit"] is not None]
    limit = max(limits_ok) if limits_ok else (max(limits) if limits else None)
    z = dict(item=item, name=(name or "")[:NAME_LAENGE], q=q, bedarf=int(bedarf), limit=limit, preis=preis)
    if stufen:
        # Nur die ok-Teile kaufen; die Vorrat-Gruppe ist ein Bedarf (Maximum) mit dem hoechsten Limit ihrer ok-Teile (ohne Limit: keins).
        bedarfe = []
        g_ok = [t for t in gruppe if t["ok"]]
        if g_ok:
            gl = [t["limit"] for t in g_ok]
            bedarfe.append((max(t["offen"] for t in g_ok), None if any(x is None for x in gl) else max(gl)))
        bedarfe += [(t["offen"], t["limit"]) for t in add if t["ok"]]           # ein ok-Wunsch hat immer ein Limit
        unter, kosten = verteile(stufen, bedarfe)
        z.update(unter=int(unter), kosten=int(kosten), stufen=anzeige_stufen(stufen, bedarf), bq=bq, bz=bz)
    rang_von = {a: i for i, a in enumerate(ARTEN)}
    teile.sort(key=lambda t: (t.get("rang") is None, t.get("rang") or 0, rang_von.get(t["art"], 9), t.get("n") or ""))
    z["teile"] = [_ohne_leere(dict(art=t["art"], l=t.get("l"), n=(t.get("n") or "")[:NAME_LAENGE], zweck=t.get("zweck"), offen=int(t["offen"]),
                                   limit=t["limit"], ok=t["ok"], rang=t.get("rang"))) for t in teile]
    z["_nur_wunsch_ueber"] = all(t["art"] == "wunsch" and not t["ok"] for t in teile)
    return z


# ---------------------------------------------------------------------------
# Teile sammeln
# ---------------------------------------------------------------------------

def _kauflimits(con, zeilen_ids):
    ids = [i for i in zeilen_ids if i]
    aus = {}
    for i in range(0, len(ids), 400):
        teil = ids[i:i + 400]
        for z in con.execute("SELECT id, kauflimit FROM liste_zeile WHERE id IN (%s)" % ",".join("?" * len(teil)), teil):
            if z[1]:
                aus[z[0]] = int(z[1])
    return aus


def _min(*werte):
    w = [x for x in werte if x is not None]
    return min(w) if w else None


def sammle(con, konfig, jetzt, engine, zettel):
    """{schluessel: dict(teile=[...], r=Engine-Kaufzeile oder None, name, q, kurz)} aus Zettel, Engine und Wunschlisten."""
    from handel.auswertung import listen, versorgung, vorlagen
    je = {}

    def item(s):
        return je.setdefault(s, dict(teile=[], r=None, name=None, q=None, kurz=None, text=None))

    kauf = {}
    for r in (engine or {}).get("empfehlungen") or ():
        if isinstance(r, dict) and r.get("aktion") == "kaufen" and isinstance(r.get("item"), str) and r["item"].startswith("i:"):
            kauf.setdefault(r["item"], r)
    verdraengt = {r.get("item") for r in (engine or {}).get("verdraengt") or () if isinstance(r, dict) and r.get("quelle") == "versorgung"}
    try:
        from handel.auswertung import empfehlungen
        deckt = empfehlungen._abgedeckt(con, konfig, jetzt)
    except Exception:
        deckt = set()
    try:
        prof = vorlagen.standard_profil(con, konfig)
        liste_p = versorgung._liste_des_profils(con, prof, jetzt)
    except Exception:
        liste_p = None

    # Engine-Zeilen: Name, Rang, Kennung; Teile fuer Wagen, fremde Vorratslisten und Zeilen ohne Listenherkunft
    zeilen_ids = [h.get("zeile_id") for r in kauf.values() for h in r.get("herkunft") or ()]
    eigene_ids = []
    if liste_p is not None:
        eigene_ids = [z["id"] for z in listen.zeilen(con, liste_p["id"])]
    limits = _kauflimits(con, zeilen_ids + eigene_ids)
    try:
        zwecke = {l["id"]: l.get("zweck") for l in listen.offene_listen(con, None, jetzt)}
    except Exception:
        zwecke = {}
    for s, r in kauf.items():
        d = item(s)
        d.update(r=r, name=r.get("name"), q=r.get("qualitaet"), kurz=r.get("kurz"))
        rang = r.get("rang") if _ganz(r.get("rang")) else None
        herkunft = r.get("herkunft") or []
        for h in herkunft:
            art, lid = h.get("art"), h.get("liste_id")
            if art == "vorrat":
                if lid in deckt:
                    continue                                    # rechnet der Einkaufszettel
                offen = max(0, (h.get("menge") or 0) - (r.get("bestand") or 0))
                d["teile"].append(dict(art="vorrat", l=lid, n=h.get("liste"), zweck=h.get("zweck") or zwecke.get(lid), offen=offen,
                                       limit=_min(limits.get(h.get("zeile_id"))) or r.get("grenze"),
                                       gruppe="add" if h.get("bedarf") == "exklusiv" else "max", rang=rang))
            elif art == "wagen":
                d["teile"].append(dict(art="wagen", l=lid, n=h.get("liste"), zweck=h.get("zweck") or zwecke.get(lid), offen=h.get("menge") or 0,
                                       limit=limits.get(h.get("zeile_id")) or r.get("grenze"),
                                       gruppe="max" if h.get("bedarf") == "auffuellen" else "add", rang=rang))
        if not herkunft and r.get("quelle") != "versorgung":
            handel = r.get("topf") == "handel"
            d["teile"].append(dict(art="wette" if handel else "vorrat", l=None, n="Engine: " + (r.get("kurz") or _stichwort(r.get("zweck")) or ""),
                                   zweck=r.get("zweck"), offen=r.get("menge") or 0, limit=r.get("grenze"), gruppe="add" if handel else "max",
                                   rang=rang, _engine=True))

    # Einkaufszettel des Vorrats (Standardprofil)
    lid = liste_p["id"] if liste_p else None
    lname = liste_p["name"] if liste_p else _t("Versorgung", "Supply")
    lzweck = (liste_p.get("zweck") if liste_p else None) or "versorgung"
    eigene_zeile = {}
    if liste_p is not None:
        eigene_zeile = {z["item"]: z["id"] for z in listen.zeilen(con, liste_p["id"])}
    for p in (zettel or {}).get("posten") or ():
        s = p.get("schluessel")
        if not s or not (p.get("menge") or 0) > 0:
            continue
        if s in verdraengt and s not in kauf:
            continue                                            # die Engine hat dieses Item anders entschieden
        d = item(s)
        d["name"] = d["name"] or p.get("name")
        d["q"] = d["q"] if d["q"] is not None else p.get("qualitaet")
        d["kurz"] = d["kurz"] or p.get("kurz")
        d["text"] = d["text"] or _weg_text(p)
        r = kauf.get(s)
        d["teile"].append(dict(art="vorrat", l=lid, n=lname, zweck=lzweck, offen=int(p["menge"]),
                               limit=_min(p.get("grenze"), limits.get(eigene_zeile.get(s))), gruppe="max",
                               rang=r.get("rang") if r and _ganz(r.get("rang")) else None))

    # Wunschlisten: alle offenen Zeilen, auch ueber dem Limit (dann warten)
    try:
        zut = listen.zuteilung(con, jetzt)
    except Exception:
        zut = {}
    for l in listen.offene_listen(con, "wunsch", jetzt):
        for z in listen.zeilen(con, l["id"]):
            gekauft = (zut.get(z["id"]) or {}).get("gekauft") or 0
            offen = max(0, (z["menge"] or 1) - gekauft)
            if offen <= 0 or not str(z["item"]).startswith("i:"):
                continue
            r = kauf.get(z["item"])
            drin = r is not None and any(h.get("liste_id") == l["id"] for h in r.get("herkunft") or ())
            item(z["item"])["teile"].append(dict(art="wunsch", l=l["id"], n=l["name"], zweck=l.get("zweck"), offen=offen,
                                                 limit=_min(z["zielpreis"], z["kauflimit"]), gruppe="add",
                                                 rang=r.get("rang") if drin and _ganz(r.get("rang")) else None))

    # Rueckfall: eine Kaufzeile der Engine, die nach den Regeln oben nichts offen haette
    for s, r in kauf.items():
        d = je[s]
        if any((t.get("offen") or 0) > 0 for t in d["teile"]) or not (r.get("menge") or 0) > 0:
            continue
        h = (r.get("herkunft") or [{}])[0]
        art = h.get("art") if h.get("art") in ARTEN else ("wette" if r.get("topf") == "handel" else "vorrat")
        d["teile"].append(dict(art=art, l=h.get("liste_id"), n=h.get("liste") or "Engine", zweck=h.get("zweck") or r.get("zweck"),
                               offen=r["menge"], limit=r.get("grenze"), gruppe="max" if art == "vorrat" else "add",
                               rang=r.get("rang") if _ganz(r.get("rang")) else None))
    return je


# ---------------------------------------------------------------------------
# Abschnitt
# ---------------------------------------------------------------------------

def _weg_text(p):
    """warum aus dem Vergleich herstellen/kaufen eines Zettelpostens (S10): wofuer eine Zutat gekauft wird oder warum fertig kaufen
    bleibt; sonst None."""
    if p.get("fuer"):
        from handel.auswertung.herstellweg import fuer_text
        return ", ".join(fuer_text(n, name) for n, name in p["fuer"])
    v = p.get("vergleich")
    if isinstance(v, dict) and v.get("grund"):
        return v["grund"]
    return None


def _stichwort(zweck):
    """Der Zweck als Wort fuer "Engine: ..." (deutsch wie bisher der Schluessel, englisch das Stichwort)."""
    if not englisch() or not zweck:
        return zweck
    from handel.auswertung import empfehlungen
    return empfehlungen.stichwort(empfehlungen.ZWECK_KURZ.get(zweck, zweck))


def _geld(kupfer):
    """Betrag nach der Geldregel (handel\\geld.py, wie Seite und Spiel): "893g 48s", "17s 61c"; ohne Betrag "–"."""
    from handel import geld
    return geld.text(kupfer)


def zettel_aus_engine(engine):
    """Die Posten des Einkaufszettels, wie die Engine sie bekam (ihre Zeilen der Quelle versorgung), ohne den Zettel ein zweites Mal
    zu rechnen (addon_export rechnet ihn genau einmal fuer Datei und Festhalten). Eine Zettelzeile, die beim Zusammenlegen je Item
    verlor, steht unter verdraengt mit ihrer Menge; gewann sie, nennt ihr Warum die Menge vor dem Zusammenlegen."""
    import re
    aus = []
    kauf_items = {r.get("item") for r in (engine or {}).get("empfehlungen") or () if isinstance(r, dict) and r.get("aktion") == "kaufen"}
    for quelle, liste in (("empf", (engine or {}).get("empfehlungen")), ("weg", (engine or {}).get("verdraengt"))):
        for r in liste or ():
            if not isinstance(r, dict) or r.get("aktion") != "kaufen" or r.get("quelle") != "versorgung" or not r.get("item"):
                continue
            if quelle == "weg" and r["item"] not in kauf_items:
                continue                                    # von der Engine anders entschieden, nicht zusammengelegt
            menge = r.get("menge") or 0
            for w in r.get("warum") or ():
                x = re.match(r"Zusammengelegt mit .*: Menge von (\d+) auf \d+\.$", str(w))
                if x:
                    menge = int(x.group(1))
                    break
            aus.append(dict(schluessel=r["item"], name=r.get("name"), qualitaet=r.get("qualitaet"), menge=menge, grenze=r.get("grenze"),
                            kurz=r.get("kurz")))
    return dict(posten=aus)


def baue(con, konfig, jetzt, markt=None, engine=None, zettel=None):
    """Der Abschnitt kaufliste (Modulkopf); ohne Zeilen nur stand und summe (der Abschnitt steht immer da). engine: schon gerechnete
    empfehlungen.liste (sonst rechnet baue sie); zettel: schon gerechneter vorratskauf.zettel, sonst aus den Zeilen der Engine
    (zettel_aus_engine)."""
    from handel.auswertung import lager, marktdaten
    if engine is None:
        try:
            from handel.auswertung import empfehlungen         # ohne Engine (Modul fehlt oder scheitert): nur Wunschlisten
            engine = empfehlungen.liste(con, konfig, jetzt)
        except Exception:
            engine = {}
    if zettel is None:
        zettel = zettel_aus_engine(engine)
    je = sammle(con, konfig, jetzt, engine, zettel)
    if markt is None:
        try:
            markt = lager.Markt(con, konfig)
        except Exception:
            markt = None
    try:
        m = marktdaten.markt(con, konfig)
    except Exception:
        m = None
    engine = engine if isinstance(engine, dict) else {}
    b = engine.get("budget") or {}
    zurueck = {z.get("kennung"): z for z in b.get("zurueckgestellt") or () if isinstance(z, dict)}
    zeilen, warten = [], []
    for s, d in je.items():
        nr = _nummer(s)
        if nr is None:
            continue
        stufen, bq, bz = orderbuch(con, m, s)
        preis = stufen[0][0] if stufen else None
        mz = None
        if markt is not None:
            try:
                mz = markt.zeile(s)
            except Exception:
                mz = None
        if preis is None and mz is not None and _ganz(mz.get("min")) and mz["min"] > 0:
            preis = mz["min"]
        name = d["name"] or (mz or {}).get("name") or s
        q = d["q"] if _ganz(d["q"]) else ((mz or {}).get("qualitaet") if _ganz((mz or {}).get("qualitaet")) else None)
        z = rechne_zeile(nr, name, q, d["teile"], stufen, preis, bq, bz)
        if z is None:
            continue
        r = d["r"]
        if r is not None:
            z["rang"] = r.get("rang") if _ganz(r.get("rang")) else None
            z["kid"] = r.get("kennung") or None
            if r.get("bezahlbar") is not None:
                z["bez"] = bool(r["bezahlbar"])
            if r.get("kennung") in zurueck:
                # S21: "Kauf würde eiserne Reserve anbrechen"; ohne Reserve (0) ehrlich "Gold reicht nicht" (reserve.grund)
                z["zgrund"] = reserve.grund(zurueck[r["kennung"]].get("fehlt") or 0, z["rang"] or 0,
                                            b.get("reserve") if _ganz(b.get("reserve")) else None)
        nur_ueber = z.pop("_nur_wunsch_ueber")
        if nur_ueber:
            z["warum"] = _t("wartet: Preis über Limit", "waiting: price over limit") if preis is not None else _t("wartet: kein Preis", "waiting: no price")
        else:
            z["warum"] = (d["text"] or d["kurz"] or (WARUM_ART_EN if englisch() else WARUM_ART).get(z["teile"][0]["art"], ""))[:WARUM_LAENGE] or None
        (warten if nur_ueber else zeilen).append(z)

    def ordnung(z):
        return (z.get("rang") is None, z.get("rang") or 0, z.get("name") or "")
    zeilen.sort(key=ordnung)
    warten.sort(key=ordnung)
    zeilen = zeilen[:MAX_ZEILEN]
    warten = warten[:max(0, MAX_ZEILEN - len(zeilen))]
    summe = sum(z.get("kosten") or 0 for z in zeilen)
    teil = any(z.get("kosten") is None for z in zeilen)
    # Kopf fuer die Live-Pruefung im Spiel (KaufLage.lua): gold = verfuegbar (Gold aller Charaktere minus eiserne Reserve), reserve.
    # Ohne Budget der Engine kommen beide aus reserve.py, damit das Addon die Reserve immer kennt.
    gold, res = b.get("verfuegbar"), b.get("reserve")
    if not _ganz(res):
        try:
            lage = reserve.lage(con, konfig)
            res = lage["reserve"]
            if not _ganz(gold) and lage["gold"] is not None:
                gold = lage["verfuegbar"]
        except Exception:
            res = None
    return _ohne_leere(dict(stand=int(jetzt), gold=int(gold) if _ganz(gold) else None, reserve=int(res) if _ganz(res) else None,
                            summe=int(summe), teil=True if teil else None, zeilen=[_ohne_leere(z) for z in zeilen],
                            warten=[_ohne_leere(z) for z in warten]))


def abschnitte(con, konfig, jetzt, kontext):
    kontext = kontext or {}
    z = kontext.get("zettel")
    return {"kaufliste": baue(con, konfig, jetzt, kontext.get("markt"), zettel=z if isinstance(z, dict) else None)}
