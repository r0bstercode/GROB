"""GROB-Export (Luecken des Spielfensters, 03.12.2026, Teil D): der Raidzettel fuer Versorgung > Raidzettel im Spiel
(addon\\RobsHandel\\GrobVersorgung.lua), gerechnet wie die Seite (handel\\fenster\\versorgungseiten._reiter_raidzettel, raidkorb.stand,
besuch.gold_je_charakter). Nur offene Raids; abgeschlossene zeigt die Seite. Beschrieben in doku\\Spielfenster-Exportfelder-2026-12-03.md.

  versRaid = dict(o Zahl offener Raids, f Zeilen mit Fehlmenge, k Raidkasse (guenstigster Weg je Zeile, Kupfer), g Gold aller Charaktere
             (Kupfer; "Danach frei" = g - k), gs 1 = teils geschaetzt, op Zahl der Zeilen ohne Preis,
             r [je offenem Raid: id ("L<id>" wie listen), n Name, fr Frist "JJJJ-MM-TT" (fehlt ohne), k heute (Kupfer), a ausgegeben (Kupfer),
                gs 1 = teils geschaetzt, z [je Zeile: id Item-ID, s Soll, v Im Lager, d fuer diesen Raid, f fehlt, w Weg (k kaufen,
                h herstellen, x kein Preis; fehlt ohne Fehlmenge), k Kosten des Weges (Kupfer), gk gekauft (Stueck), gb bezahlt (Kupfer),
                vb Verbrauch]])
Die Tage bis zur Frist rechnet das Addon aus fr. Hoechstens MAX_RAIDS Raids und MAX_ZEILEN Zeilen je Raid.
"""

BUDGET = {"versRaid": 8500}   # schlimmster Fall MAX_RAIDS x MAX_ZEILEN volle Zeilen (tests\test_spielfenster_exportfelder.py)
MAX_RAIDS = 3
MAX_ZEILEN = 20
WEG = {"kaufen": "k", "herstellen": "h"}


def _ganz(x):
    return isinstance(x, int) and not isinstance(x, bool)


def abschnitte(con, konfig, jetzt, kontext):
    from handel import addon_export as ae
    from handel.auswertung import besuch, lager, raidkorb
    kontext = kontext or {}
    markt = kontext.get("markt") or lager.Markt(con, konfig)
    raids = raidkorb.stand(con, konfig, markt, jetzt, mit_erledigten=0)
    offen = [r for r in raids if r.get("erledigt") is None]
    if not offen:
        return {}
    gold = sum(k or 0 for k, _ in besuch.gold_je_charakter(con).values())
    aus_r = []
    for r in offen[:MAX_RAIDS]:
        zeilen = []
        for z in (r.get("zeilen") or ())[:MAX_ZEILEN]:
            nummer = ae._nummer(str(z.get("item") or ""))
            if nummer is None:
                continue
            e = dict(id=nummer, s=ae._zahl(z.get("soll")), v=ae._zahl(z.get("vorhanden")), d=ae._zahl(z.get("gedeckt")), f=ae._zahl(z.get("fehlt")))
            w = z.get("wege")
            if w:
                e["w"] = WEG.get(w.get("guenstigster"), "x")
                if _ganz(w.get("kosten")):
                    e["k"] = w["kosten"]
            if z.get("gekauft"):
                e.update(gk=ae._zahl(z["gekauft"]), gb=ae._zahl(z.get("gekauft_kupfer")))
            if z.get("verbrauch"):
                e["vb"] = ae._zahl(z["verbrauch"])
            zeilen.append(e)
        e = dict(id="L%d" % r["id"], n=ae._text(r.get("name"), 40), k=ae._zahl(r.get("kosten")), a=ae._zahl(r.get("ausgegeben")), z=zeilen)
        if r.get("frist"):
            e["fr"] = ae._text(r["frist"], 10)
        if r.get("geschaetzt"):
            e["gs"] = 1
        aus_r.append(e)
    d = dict(o=len(offen), f=sum(ae._zahl(r.get("fehlend")) for r in offen), k=sum(ae._zahl(r.get("kosten")) for r in offen), g=ae._zahl(gold), r=aus_r)
    if any(r.get("geschaetzt") for r in offen):
        d["gs"] = 1
    ohne = sum(len(r.get("unbekannt") or ()) for r in offen)
    if ohne:
        d["op"] = ohne
    return {"versRaid": d}
