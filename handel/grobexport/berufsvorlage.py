"""GROB-Export Welle 4 (S4): Vorlagen "Für Beruf leveln einkaufen" fuer den Bereich Listen im Spiel (addon\\RobsHandel\\GrobListen.lua).

Gerechnet wie die Seite /listen?r=beruf (handel\\auswertung\\berufleveln.vorschau): je Charakter und Beruf, den er gelernt hat und der
unter 300 steht, die Vorlagen "bis 300", "+100" und "bis zum naechsten Lehrer-Rang" (O4), vorberechnet, damit die Auswahl im Spiel
sofort da ist. Angelegt wird die Liste nicht im Spiel, sondern vom Programm (Auftrag "berufsliste", auswertung\\berufsauftrag.py); die
Antworten darauf stehen hier in a. Dazu der Weg der offenen Berufslisten fuer den Listenkopf (lw).

  berufVorlage = dict(
    st  Stand (Sekunden), gv verfuegbares Gold (Gold aller Charaktere minus eiserne Reserve, Kupfer; fehlt, wenn unbekannt),
    p   [je Paar, hoechstens MAX_PAARE, Hauptberufe zuerst: c Charakter-Schluessel "Name-Realm", b Beruf (Kennung wie rezept_alle,
         "first-aid"), r Skill, m Hoechststufe (fehlt unbekannt), cl Charakterstufe (fehlt unbekannt; Welle 5), ku Kostenkurve fuer
         ein Gold-Budget (Text, s. u.),
         w [je Vorlage: z Ziel ("300", "plus100", "rang"), dann entweder gl Ziel, dem sie gleicht (gleicher Ziel-Skill), oder
            b Ziel-Skill, k Kosten erwartet, kg gut, ks schlecht (Kupfer; Zukauf plus Lernen, eigener Bestand abgezogen),
            r Rueckverkauf der Produkte (vorsichtig, eigene Zahl, nicht abgezogen; O5), ru davon Produkte mit duennem, altem oder
            geschaetztem Preis (nur > 0; Welle 5), n Zahl der Schritte, h Herstellungen erwartet,
            re Rezepte zu lernen/kaufen, rk deren Kosten, lu Skillpunkte ohne Rezept, oa Zutaten ohne genug Angebot (nur > 0),
            s Schritte (Text, s. u.; hoechstens MAX_SCHRITTE bei "bis 300", sonst MAX_SCHRITTE_KURZ, der Rest zusammengefasst)]],
    pn  Zahl aller Paare (mehr als in p: die Seite zeigt sie),
    a   Antworten auf Auftraege aus dem Spiel (berufsauftrag.antworten): [dict(nr, t, l "L<id>" | f Fehlercode, bis, k, d)],
    ag  nur wenn a gekuerzt ist: Zeit t der aeltesten gelieferten Antwort. Fuer aeltere Auftraege steht keine Antwort mehr im Export;
        das Addon zeigt sie dann als "nicht mehr im Export" und raeumt sie ab, statt sie als unbeantwortet stehen zu lassen.
    lw  Weg der offenen Berufslisten ab dem heutigen Skill: {"L<id>": dict(v von, b bis, s Schritte, n Zahl der Schritte, f 1 = fertig)}
        (hoechstens MAX_LISTEN).
  )
Schritte (Text): Schritte durch Leerzeichen getrennt, je Schritt "ID:von:bis:Anzahl[:Lernen]". ID ist die Item-ID des Produkts oder
"z" und die Zauber-ID (Rezept ohne Produkt, z. B. Verzauberungen; den Namen holt das Addon aus dem Spiel). Anzahl: Herstellungen
erwartet. Lernen: 1 beim Lehrer oder Haendler, 2 Rezept im AH. Mehr Schritte als erlaubt: die letzten werden zu einem Schritt "r:von:bis:Anzahl"
zusammengefasst. Namen stehen nicht im Export (Item- und Zaubernamen kennt das Spiel).
Kostenkurve (Text): "Skill:Kupfer" durch Leerzeichen, erwartete Kosten bis zu diesem Skill (berufleveln.kostenkurve, auf die echten
Kosten bis 300 umgerechnet wie reicht_bis), alle KURVE_SCHRITT Punkte und am Ende. Damit schaetzt das Addon, wie weit ein Gold-Budget
reicht; genau rechnet das Programm beim Anlegen.
Lehrer-Raenge (Welle 5): Die Daten kennen weder ihre Kosten noch die noetige Charakterstufe. Das Addon rechnet die Raenge einer Vorlage
aus r, m und b mit derselben vermuteten Tabelle wie berufleveln.RAENGE (Test prueft die Gleichheit), nennt sie im Fuss und warnt, wenn
cl dafuer nicht reicht (berufleveln.stufe_warnung); die Rangkosten nennt es als nicht eingerechnet.
Laufzeit auf Robs Daten (03.12.2026, 4 Paare): 0,4 bis 0,6 s; darum kein Zwischenspeicher.
"""

BUDGET = {"berufVorlage": 10000}  # weich; schlimmster Fall 9.849 Bytes (tests\test_berufsvorlage_spiel.py: MAX_PAARE x 3 volle Vorlagen
                                  # mit Hoechstwerten, MAX_LISTEN Wege, 10 Antworten); Robs Daten 03.12.2026: 3.530 Bytes.
                                  # Welle 5 (cl, ru): MAX_SCHRITTE 11 statt 12, damit der schlimmste Fall im Budget bleibt
MAX_PAARE = 6
MAX_SCHRITTE = 11             # "bis 300"
MAX_SCHRITTE_KURZ = 8         # "+100", "naechster Rang" und der Weg einer Liste
MAX_LISTEN = 3
KURVE_SCHRITT = 25
ZIELE = ("300", "plus100", "rang")
NEBENBERUFE = ("cooking", "first aid", "fishing")
LERNEN = {"lehrer": 1, "haendler": 1, "ah": 2}


def _ganz(w):
    return isinstance(w, int) and not isinstance(w, bool)


def schritte_text(erg, grenze=MAX_SCHRITTE):
    """Die Schritte eines Ergebnisses von berufleveln.rechne als kurzer Text (s. Kopf). Gibt (text, zahl) zurueck."""
    from handel import addon_export as ae
    teile = []
    ss = erg.get("schritte") or []
    for i, st in enumerate(ss):
        if i == grenze - 1 and len(ss) > grenze:
            rest = ss[i:]
            teile.append("r:%d:%d:%d" % (rest[0]["von"], rest[-1]["bis"], sum(x["herstellungen"]["erwartet"] for x in rest)))
            break
        r = st["rezept"]
        nummer = ae._nummer(str(r.get("produkt") or ""))
        kopf = str(nummer) if nummer is not None else "z%d" % int(r["zauber"])
        t = "%s:%d:%d:%d" % (kopf, st["von"], st["bis"], st["herstellungen"]["erwartet"])
        lern = LERNEN.get(r.get("weg"))
        if lern:
            t += ":%d" % lern
        teile.append(t)
    return " ".join(teile), len(ss)


def kurve_text(voll):
    """Die Kostenkurve bis 300 (s. Kopf) als Text; "" ohne Weg."""
    from handel.auswertung import berufleveln as bl
    kurve = bl.kostenkurve(voll)
    if not kurve or not voll.get("kosten"):
        return ""
    ende = max(kurve)
    faktor = 1.0
    if kurve[ende][1] > 0 and voll["kosten"]["erwartet"] > 0:
        faktor = voll["kosten"]["erwartet"] / float(kurve[ende][1])
    punkte = [s for s in sorted(kurve) if s % KURVE_SCHRITT == 0 or s == ende]
    return " ".join("%d:%d" % (s, int(round(kurve[s][1] * faktor))) for s in punkte)


def vorlage(spalte, grenze=MAX_SCHRITTE):
    """Eine Vorlage aus einer Spalte von berufleveln.vorschau."""
    erg = spalte["erg"]
    k = spalte["kosten"]
    s, n = schritte_text(erg, grenze)
    d = dict(z=spalte["ziel"], b=int(spalte["bis"]), k=int(k["erwartet"]), kg=int(k["gut"]), ks=int(k["schlecht"]), r=int(spalte["rueckverkauf"] or 0),
             n=n, h=int(spalte["herstellungen"] or 0))
    ru = sum(1 for x in spalte.get("rueck_posten") or [] if x["unsicher"])
    if ru:
        d["ru"] = ru
    if spalte["rezepte"]:
        d.update(re=int(spalte["rezepte"]), rk=int(spalte["rezepte_kosten"] or 0))
    if spalte["luecken"]:
        d["lu"] = int(spalte["luecken"])
    if spalte["ohne_angebot"]:
        d["oa"] = int(spalte["ohne_angebot"])
    d["s"] = s
    return d


def paare(con):
    """Charakter und Beruf, die sich leveln lassen (Beruf gelernt, unter 300, mit Rezeptdaten): [(schluessel, kennung, rang, hoechst)],
    Hauptberufe zuerst, dann nach Charakter und Beruf."""
    from handel.auswertung import berufleveln as bl
    from handel.sammler import charaktere
    kennungen = [k for k, _ in bl.berufe(con)]
    aus = []
    for c in charaktere.sicht(con):
        for name, (rang, hoechst) in sorted(c["berufe"].items()):
            k = next((x for x in kennungen if bl.norm(x) == bl.norm(name)), None)
            if k is None or rang is None or rang >= bl.OBEN:
                continue
            aus.append((c["schluessel"], k, int(rang), hoechst))
    aus.sort(key=lambda x: (bl.norm(x[1]) in NEBENBERUFE, x[0], x[1]))
    return aus


def paar(con, konfig, markt, c, b, rang, hoechst, jetzt):
    """Ein Eintrag von p (s. Kopf) oder None, wenn es keinen Weg gibt."""
    from handel.auswertung import berufleveln as bl
    v = bl.vorschau(con, konfig, markt, c, b, jetzt)
    if not v["spalten"]:
        return None, v
    nach_bis = {}
    w = []
    for z in ZIELE:
        bis = bl.ziel_bis(z, v["von"])
        if bis in nach_bis:
            w.append(dict(z=z, gl=nach_bis[bis]))
            continue
        sp = next((x for x in v["spalten"] if x["ziel"] == z), None)
        if sp is None:
            continue
        nach_bis[bis] = z
        w.append(vorlage(sp, MAX_SCHRITTE if z == "300" else MAX_SCHRITTE_KURZ))
    e = dict(c=c, b=b, r=int(v["von"]))
    if _ganz(hoechst):
        e["m"] = hoechst
    stufe = bl.charakter_stufe(con, c)
    if _ganz(stufe) and stufe > 0:
        e["cl"] = stufe
    voll = next((x["erg"] for x in v["spalten"] if x["ziel"] == "300"), None)
    ku = kurve_text(voll) if voll else ""
    if ku:
        e["ku"] = ku
    e["w"] = w
    return e, v


def wege(con, konfig, markt, jetzt):
    """lw: der Weg der offenen Berufslisten ab dem heutigen Skill (wie berufleveln.rest_neu, ohne etwas zu aendern)."""
    from handel.auswertung import berufleveln as bl, listen
    aus = {}
    for l in listen.offene_listen(con, None, jetzt):
        if len(aus) >= MAX_LISTEN:
            break
        v = listen.vorhaben(con, l["id"])
        if not v or v.get("art") != "beruf" or not _ganz(v.get("bis")):
            continue
        rang, _ = bl.charakter_skill(con, v.get("charakter"), v["beruf"]) if v.get("charakter") else (None, None)
        von = max(int(v.get("von_neu") or v.get("von") or 1), int(rang or 0))
        bis = int(v["bis"])
        if von >= bis:
            aus["L%d" % l["id"]] = dict(v=von, b=bis, f=1)
            continue
        erg = bl.rechne(con, konfig, markt, v["beruf"], von, bis, v.get("charakter"), jetzt, ohne_liste=int(l["id"]))
        s, n = schritte_text(erg, MAX_SCHRITTE_KURZ)
        if n:
            aus["L%d" % l["id"]] = dict(v=von, b=bis, n=n, s=s)
    return aus


def antworten(con, jetzt):
    """a und ag (s. Kopf): hoechstens berufsauftrag.MAX_ANTWORTEN Antworten, juengste zuerst, nie nur ein Teil der gleich alten
    (sonst fehlen sie ganz und ag liegt eine Sekunde hinter ihnen): ag trennt eindeutig. ag nur, wenn gekuerzt wurde."""
    from handel.auswertung import berufsauftrag
    alle = berufsauftrag.antworten(con, jetzt, anzahl=None)
    if len(alle) <= berufsauftrag.MAX_ANTWORTEN:
        return alle, None
    ag = alle[berufsauftrag.MAX_ANTWORTEN - 1]["t"]
    a = [x for x in alle if x["t"] >= ag]
    if len(a) > berufsauftrag.MAX_ANTWORTEN:   # gleich alte ueber den Deckel: ohne sie, die Grenze eine Sekunde spaeter
        a = [x for x in alle if x["t"] > ag]
        ag += 1
    return a, ag


def berufvorlage(con, konfig, jetzt, kontext=None):
    from handel.auswertung import berufleveln as bl, berufsauftrag, lager
    kontext = kontext or {}
    markt = kontext.get("markt") or lager.Markt(con, konfig)
    alle = paare(con)
    p, gold = [], None
    for c, b, rang, hoechst in alle[:MAX_PAARE]:
        e, v = paar(con, konfig, markt, c, b, rang, hoechst, jetzt)
        gold = gold or (v or {}).get("gold")
        if e is not None:
            p.append(e)
    if gold is None:
        gold = bl.verfuegbar(con, konfig)
    a, ag = antworten(con, jetzt)
    lw = wege(con, konfig, markt, jetzt)
    if not p and not a and not lw:
        return None
    d = dict(st=int(jetzt))
    if _ganz((gold or {}).get("verfuegbar")):
        d["gv"] = gold["verfuegbar"]
    d.update(p=p, pn=len(alle))
    if a:
        d["a"] = a
    if ag:
        d["ag"] = ag
    if lw:
        d["lw"] = lw
    return d


def _melde(teil):
    try:
        from handel import protokoll
        protokoll.fehler("GROB-Export Berufsvorlage: %s nicht gebaut" % teil)
    except Exception:
        pass


def abschnitte(con, konfig, jetzt, kontext):
    try:
        d = berufvorlage(con, konfig, jetzt, kontext)
    except Exception:
        _melde("berufVorlage")
        return {}
    return {"berufVorlage": d} if d else {}
