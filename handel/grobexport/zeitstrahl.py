"""GROB-Export S12: Zeitstrahl im Spiel (addon\\RobsHandel\\GrobAnalysen.lua, Reiter Analysen › Zeitstrahl).

Die Wahrheit ist die Seite /zeitstrahl (handel\\fenster\\zeitstrahlseiten.py) mit auswertung.zeitstrahl dahinter; hier wird nichts
neu gerechnet, nur gekuerzt. Gold aller Charaktere und Lagerwert der letzten KOPF_TAGE Tage stehen schon im Abschnitt "kopf"
(kopfdaten.abschnitt, kopf.tage.g und kopf.tage.l, gleiche Tage); das Addon liest sie von dort. Hier stehen die Linien je Charakter,
Summe und Lagerwert nur fuer die Tage davor (vs, vl) und die Marken.

Ein freiwilliger Abschnitt "zeitstrahl" (schema und addon_ab bleiben):
  v    Fassung (2; 1 bis 0.35.0: 30 Tage, Marken schon gebuendelt mit a = "mix")
  ab   erster Tag "JJJJ-MM-TT" (heute - TAGE + 1, Ortszeit des Rechners), n = TAGE (90). Das Addon zeigt 7, 30 oder 90 Tage.
  c    hoechstens MAX_CHARAKTERE Namen (ohne Realm), nach dem letzten bekannten Gold im Zeitraum, der reichste zuerst
  g    je Name in c EINE Zeichenkette mit n ganzen Goldbetraegen, mit "," getrennt, aeltester Tag zuerst; leer = kein Stand an dem
       Tag (gerundet: TSM kennt ohnehin nur ganzes Gold, und fuers Zeichnen reicht es). Beispiel ",0,3,1,9" (erster Tag ohne Stand).
  vs   Gold aller Charaktere je Tag fuer die ersten n - KOPF_TAGE Tage (die der Kopf nicht hat), gleiche Schreibweise wie g
  vl   Lagerwert je Tag fuer dieselben Tage (ganzes Gold)
  m    Marken als Gruppen je Tag und Art (NICHT gebuendelt: das Addon buendelt nach dem Filter wie die Seite, zeitstrahl.je_tag).
       Je Gruppe ein flaches dict, nach Tag und Reihenfolge der Seite (zeitstrahl.ARTEN):
         d   Tag als Platz 1..n          a   Art (sammeln, dungeon, drop, verkauf, kauf, herstellen, rezept)
         k   Platz des Charakters in c (fehlt: nicht unter den ersten MAX_CHARAKTERE oder ohne Charakter; dann ggf. cn = Name)
         s   Begriff im Symbolsatz (GB.Sym), nur wenn kein Bild und nicht das Standardsymbol der Art (zeitstrahl.ART_SYMBOL)
         b   Bild (Dateinummer der Textur) des Items, wenn die Marke eines hat (Drop, Handel, Herstellung)
         t   kurzer Text der wichtigsten Marke der Gruppe in der Spielsprache (sprache.t), hoechstens TEXT Zeichen
         w   Wert der wichtigsten Marke: Kupfer (sammeln, dungeon, drop: geschaetzt = Potenzial; verkauf: eingenommen; kauf: ausgegeben)
             oder Anzahl (herstellen: Herstellungen, rezept: Rezepte)
         n   Zahl der Marken in der Gruppe (nur > 1); t2, t3 die Texte der naechsten zwei
       Gedeckelt nach Bytes (BUDGET minus RESERVE): reicht das nicht, fallen die aeltesten Gruppen weg; dann sagt
  mab  ab welchem Tag (Platz) die Marken vollstaendig sind (fehlt, wenn nichts weggefallen ist).
  alle Zahl der Marken im Zeitraum (vor dem Deckel)
Gleiche Daten und Sprache ergeben dieselben Bytes (keine Uhrzeit im Abschnitt, feste Reihenfolge).
Gemessen auf Robs Daten am 04.12.2026 (Client englisch): Fassung 1 (30 Tage, gebuendelt) 2.242 Bytes, Fassung 2 (90 Tage, je Tag
und Art) 3.328 Bytes (deutsch 3.347); 24 Gruppen, 60 Marken (die Daten reichen erst gut drei Wochen zurueck). Schlimmster Fall
(tests\\test_grob_zeitstrahl.py): 9.710 Bytes, dann bleiben nur die neuesten Gruppen (mab).
"""

import datetime

TAGE = 90                         # laengster Zeitraum im Spiel (7, 30, 90; die Seite hat dazu "alles")
KOPF_TAGE = 30                    # so viele letzte Tage hat kopf.tage (max(kopfdaten.ZEITRAEUME)); davor stehen vs und vl hier
MAX_CHARAKTERE = 4
TEXTE_JE_GRUPPE = 3               # t, t2, t3
TEXT = 30
NAME = 16                         # cn: Name eines Charakters ausserhalb von c
FASSUNG = 2
BUDGET = {"zeitstrahl": 10000}
RESERVE = 200                     # Luft unter dem Budget (Rundung, Einzug)

# Ware einer Sammeltaetigkeit (zeitstrahl.SAMMELN) in beiden Sprachen (Rueckfall fuer Marken ohne titel_en)
WARE = {"angeln": ("Fisch", "Fish"), "bergbau": ("Erz", "Ore")}


def _kurz(s):
    s = str(s or "").strip()
    return s if len(s) <= TEXT else s[:TEXT - 1].rstrip() + "…"


def text(mk):
    """Der kurze Text einer Marke in der Spielsprache: Item mit Menge, Instanz, "Fish: big haul", "Recipe: Name"."""
    from handel import sprache
    art = mk.get("art")
    if mk.get("item_name"):
        n = int(mk.get("stueck") or 0)
        return _kurz("%s%s" % (mk["item_name"], (" ×%d" % n) if n > 1 else ""))
    if art == "rezept":
        namen = mk.get("rezepte") or []
        if len(namen) == 1:
            return _kurz(sprache.t("Rezept: %s", "Recipe: %s") % namen[0])
        n = len(namen) or int(mk.get("wert") or 1)
        return _kurz(sprache.t("%d Rezepte gelernt" % n, "%d recipes learned" % n))
    if art == "sammeln" and not mk.get("titel_en"):
        de, en = WARE.get(mk.get("runde_art"), (str(mk.get("runde_art") or "").capitalize(),) * 2)
        return _kurz(sprache.t("%s: viel gesammelt" % de, "%s: big haul" % en))
    return _kurz(sprache.t(mk.get("titel"), mk.get("titel_en") or mk.get("titel")))


def wert(mk):
    """Der Wert einer Marke (Modulkopf, Feld w)."""
    art = mk.get("art")
    if art in ("sammeln", "dungeon", "drop"):
        return int(mk.get("geschaetzt") or 0)
    if art in ("verkauf", "kauf"):
        return abs(int(mk.get("gold") or 0))
    return int(mk.get("wert") or 0)


def _rang(mk):
    """Die wichtigste Marke einer Gruppe zuerst: groesster Wert, dann frueher, dann nach Text und Charakter (feste Reihenfolge)."""
    return (-wert(mk), mk.get("zeit") or 0, str(mk.get("titel") or ""), str(mk.get("charakter") or ""))


def charaktere(linien):
    """Die hoechstens MAX_CHARAKTERE Charaktere [(schluessel, name)] nach dem letzten bekannten Gold, der reichste zuerst."""
    def letzt(reihe):
        return next((w for w in reversed(reihe) if w is not None), None)
    alle = []
    for c in linien["charaktere"]:
        w = letzt(linien["gold"][c["schluessel"]])
        if w is not None:
            alle.append((-w, c["name"], c["schluessel"]))
    alle.sort()
    return [(s, n) for _, n, s in alle[:MAX_CHARAKTERE]]


def gold_reihe(reihe):
    """[Kupfer oder None] -> ",0,3,1" (ganzes Gold, leer = kein Stand)."""
    return ",".join("" if w is None else str(int(round(w / 10000.0))) for w in reihe)


def gruppe(gr, d, art, k_index):
    """Die Marken eines Tages und einer Art als flaches dict (Modulkopf)."""
    from handel.auswertung import zeitstrahl as zs
    gr = sorted(gr, key=_rang)
    vorn = gr[0]
    e = dict(d=d, a=art)
    k = k_index.get(vorn.get("charakter"))
    if k:
        e["k"] = k
    elif vorn.get("name"):
        e["cn"] = _kurz(vorn["name"])[:NAME]
    if vorn.get("bild"):
        e["b"] = int(vorn["bild"])
    elif vorn.get("symbol") and vorn["symbol"] != zs.ART_SYMBOL.get(art):
        e["s"] = vorn["symbol"]
    e["t"] = text(vorn)
    e["w"] = wert(vorn)
    if len(gr) > 1:
        e["n"] = len(gr)
    for i, mk in enumerate(gr[1:TEXTE_JE_GRUPPE]):
        e["t%d" % (i + 2)] = text(mk)
    return e


def _groesse(a):
    """Bytes der Zeile des Abschnitts in Daten.lua (wie addon_export.groessen)."""
    from handel import addon_export as ae
    return len(("  zeitstrahl = %s,\n" % ae._lua(a, 2)).encode("utf8"))


def _groesse_gruppe(e):
    """Bytes einer Gruppe in der Liste m (Einzug, Inhalt, Komma, Zeilenende), wie _groesse sie zaehlt."""
    from handel import addon_export as ae
    return len(("      %s,\n" % ae._lua(e, 4)).encode("utf8"))


def deckel(a, gruppen):
    """Setzt a["m"] auf die neuesten Gruppen, die zusammen mit dem Rest unter BUDGET - RESERVE bleiben; fehlen aeltere, steht in
    a["mab"] der erste vollstaendige Tag."""
    grenze = BUDGET["zeitstrahl"] - RESERVE
    a["m"] = []
    rest = grenze - _groesse(a)
    behalten = []
    for e in reversed(gruppen):
        g = _groesse_gruppe(e)
        if g > rest:
            break
        rest -= g
        behalten.append(e)
    behalten.reverse()
    a["m"] = behalten
    if len(behalten) < len(gruppen):
        # der aelteste Tag der behaltenen ist nur vollstaendig, wenn von ihm nichts weggefallen ist
        weg = gruppen[len(gruppen) - len(behalten) - 1]["d"]
        a["mab"] = weg + 1
    return a


def abschnitt(daten):
    """Der Abschnitt aus dem Ergebnis von zeitstrahl.zeitstrahl(..., TAGE); None ohne Linie je Charakter und ohne Marke."""
    from handel.auswertung import zeitstrahl as zs
    tage = daten["tage"]
    n = len(tage)
    index = {t.isoformat(): i + 1 for i, t in enumerate(tage)}
    gewaehlt = charaktere(daten["linien"])
    k_index = {s: i + 1 for i, (s, _) in enumerate(gewaehlt)}
    je = {}
    for mk in daten["marken"]:
        if mk.get("tag") in index:
            je.setdefault((index[mk["tag"]], mk["art"]), []).append(mk)
    reihe = {a: i for i, a in enumerate(zs.ARTEN)}
    gruppen = [gruppe(gr, d, art, k_index) for (d, art), gr in sorted(je.items(), key=lambda x: (x[0][0], reihe.get(x[0][1], 99), x[0][1]))]
    if not gewaehlt and not gruppen:
        return None
    a = dict(v=FASSUNG, ab=tage[0].isoformat(), n=n, c=[_kurz(name) for _, name in gewaehlt],
             g=[gold_reihe(daten["linien"]["gold"][s]) for s, _ in gewaehlt])
    vorher = max(0, n - KOPF_TAGE)
    l = daten["linien"]
    if vorher and any(w is not None for w in (l.get("summe") or [])[:vorher]):
        a["vs"] = gold_reihe(l["summe"][:vorher])
    if vorher and any(w is not None for w in (l.get("lager") or [])[:vorher]):
        a["vl"] = gold_reihe(l["lager"][:vorher])
    a["alle"] = len(daten["marken"])
    deckel(a, gruppen)
    # feste Reihenfolge der Schluessel: m und mab vor alle (alle zuletzt wie in Fassung 1)
    alle = a.pop("alle")
    a["alle"] = alle
    return a


def _melde(teil):
    try:
        from handel import protokoll
        protokoll.fehler("GROB-Export Zeitstrahl: %s nicht gebaut" % teil)
    except Exception:
        pass


def abschnitte(con, konfig, jetzt, kontext):
    from handel.auswertung import zeitstrahl as zs
    kontext = kontext or {}
    try:
        daten = zs.zeitstrahl(con, konfig, jetzt, TAGE, runden=kontext.get("runden"), markt=kontext.get("markt"))
        heute = datetime.date.fromtimestamp(jetzt)
        if daten["tage"][-1] != heute or len(daten["tage"]) != TAGE:
            return {}
        a = abschnitt(daten)
    except Exception:
        _melde("Zeitstrahl")
        return {}
    return {"zeitstrahl": a} if a else {}
