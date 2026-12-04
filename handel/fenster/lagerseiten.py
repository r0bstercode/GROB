"""Bereich Lager (UX5; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 3.1 und 4.5): eine Arbeitsansicht mit vier Reitern.

Die Reiter sind Sichten auf dieselben Daten und haben dieselbe Tabellenform (Item · Menge · Charakter · Ort vorn, die Eckdaten
des Reiters dahinter, die Rechnung in der Aufklappzeile):
  Bestand             alles, was die Charaktere laut Bestandsaufnahme (eigene Erfassung oder Syndicator) haben, ein Posten je Item (Seite "Mein Zeug" bis UX5)
  Reserviert          was Versorgung (Mindestbestand), Raidzettel oder deine Festlegung zurueckhalten, mit dem Grund als Wort
  Liegt lange         die Lagerhueter-Regel als Spalten (auswertung.lagerhueter; Seite "Lagerhüter" bis UX5)
  Gebundenes Kapital  am AH gekaufte Ware mit Einstand und heutigem Wert (auswertung.positionen; Seite "Positionen" bis UX5)

Ein Posten je Item, nicht je Ort: Frei, reserviert, Wert und Empfehlung gelten fuer das ganze Item (die Reservierung kennt keinen
Ort), und nur 8 von 106 Items liegen an mehr als einem Ort (30.11.2026). Die Orte stehen in der Aufklappzeile; die Filter
Charakter und Ort zeigen die Items, die (auch) dort liegen, und die Spalte "dort" die Menge an diesem Ort.

Adresse: /lager?r=<reiter>, Filter c (Charakter), o (Ort), k (Kategorie), h (handelbar: ja, nein, alle), res (reserviert),
z (Zweck), e (Empfehlung), g (Grund), u (Urteil), d (Deckung). Alles ueber die Adresse, ohne Skript.
Die Festlegung (behalten, reserviert, verkaufen) geht wie auf der Item-Seite an POST /markierung mit dem Sitzungsschluessel.
"""

from urllib.parse import urlencode

from .. import protokoll
from ..auswertung import bestandswahl, besuch, lager, lagerhueter, lagerwert, positionen, raidkorb
from . import bausteine as b
from . import seiten as s
from .karten import AKTION_NAME, MARKE_NAME

PFAD = "/lager"
NAV = "lager"
REITER = (("bestand", "Bestand"), ("reserviert", "Reserviert"), ("lange", "Liegt lange"), ("kapital", "Gebundenes Kapital"))
ORTE = (("tasche", "Taschen"), ("bank", "Bank"), ("post", "Post"), ("auktion", "Auktion"))
ORT_NAME = dict(ORTE)
# Itemklassen des Spiels (class_id in der Itemtabelle von TSM)
KATEGORIE = {0: "Verbrauchsgut", 1: "Behälter", 2: "Waffe", 3: "Edelstein", 4: "Rüstung", 5: "Reagenz", 6: "Munition", 7: "Handwerkswaren",
             8: "Generisch", 9: "Rezept", 10: "Geld", 11: "Köcher", 12: "Quest", 13: "Schlüssel", 14: "Dauerhaft", 15: "Verschiedenes", -1: "unbekannt"}
# Die Empfehlung der Lagerliste (lager.bewerte_posten) als ein Wort; der volle Name steht in der Aufklappzeile
EMPFEHLUNG = (("ah", "Einstellen"), ("ah_pruefen", "Prüfen"), ("halten", "Halten"), ("haendler", "Händler"),
              ("haendler_oder_behalten", "Händler/behalten"), ("sammeln", "Sammeln"), ("pruefen", "kein Preis"))
EMPFEHLUNG_WORT = dict(EMPFEHLUNG)
GRUENDE = ("Versorgung", "Raid", "behalten")
ZWECKE = (("eigen", "Eigenbedarf"), ("handel", "Handelsware"), ("unbekannt", "unbekannt"))
ZWECK_NAME = dict(ZWECKE)
URTEIL_FARBE = {"Lagerhüter": "gelb", "liegt": "grau", "läuft": "gruen"}
# "über Einstand +5 %": Schaetzung zum heutigen Preis (positionen.ZIEL), kein realisierter Gewinn (F5)
DECKUNG = (("mit_gewinn", "über Einstand +5 %", "gruen"), ("deckt", "deckt", "grau"), ("unter_einstand", "unter Einstand", "gelb"),
           ("raus", "alt, unter Einstand", "rot"), ("behalten", "behalten", "grau"), ("pruefen", "kein Preis", "grau"))
DECKUNG_WORT = {k: (w, f) for k, w, f in DECKUNG}
FILTER = ("c", "o", "k", "h", "res", "z", "e", "g", "u", "d")
BLEIBEN = ("c", "o", "k")            # Filter, die beim Wechsel des Reiters erhalten bleiben


# ---------------------------------------------------------------------------
# Daten: ein Posten je Item, dazu die Listen der Lagerhueter und Positionen
# ---------------------------------------------------------------------------

def _teil(d, name, f, *args):
    """Ein Teil der Daten. Scheitert er, steht der Fehler im Protokoll und auf der Seite (Kurzinfo), der Rest kommt trotzdem."""
    try:
        return f(*args)
    except Exception:
        protokoll.fehler("Lager: Teil '%s' nicht gebaut" % name)
        d["fehler"].append(name)
        return None


def _orte_alle(con):
    """Geltende Aufnahme je Charakter mit laufenden Auktionen und Gebundenem: (item, handelbar) -> {(charakter, ort): menge}.
    Die Rechnung steht in auswertung\\lagerwert.py (dieselbe fuer Lagerwert, Uebersicht und Daten.lua)."""
    return lagerwert.orte_alle(con)


def _versorgung(con, konfig):
    from ..auswertung import versorgung
    return versorgung.reserviert(con, konfig)


def _basis(item):
    return str(item).split("::")[0]


def _grund(item, reserviert, fest, vers, raid):
    """(Wort, Saetze) fuer Zurueckgehaltenes: behalten (deine Festlegung), Raid (Raidzettel) oder Versorgung (Mindestbestand)."""
    f = fest.get(item)
    v, r = vers.get(item, 0), raid.get(item, 0)
    saetze = []
    if f and f[0] == "behalten":
        saetze.append("Deine Festlegung „behalten“: alles bleibt im Lager.")
    elif f and f[0] == "reserviert":
        saetze.append(("Deine Festlegung „reserviert“: %s Stück zurückgehalten." % s.zahl(f[1])) if f[1] else "Deine Festlegung „reserviert“: alles zurückgehalten.")
    if v:
        saetze.append("Mindestbestand der Versorgung: %s Stück (versorgung.toml)." % s.zahl(v))
    if r:
        saetze.append("Offene Raidzettel: %s Stück." % s.zahl(r))
    if v and r:
        saetze.append("Von Versorgung und Raidzettel gilt die größere Menge, nicht die Summe.")
    if reserviert <= 0:
        return None, saetze
    if f and f[0] in ("behalten", "reserviert"):
        return "behalten", saetze
    return ("Raid" if r > v else "Versorgung"), saetze


def _zweck(item, handelbar, reserviert, fest, vers, raid, m):
    """(Schluessel, Begruendung): Eigenbedarf, Handelsware oder unbekannt. Siehe Kurzinfo am Filter."""
    f = fest.get(item)
    if not handelbar:
        return "eigen", "gebunden, nicht handelbar"
    if reserviert > 0 or vers.get(item) or raid.get(item) or (f and f[0] in ("behalten", "reserviert")):
        return "eigen", "zurückgehalten für Versorgung, Raid oder von dir"
    if f and f[0] == "verkaufen":
        return "handel", "von dir als „verkaufen“ festgelegt"
    eigen = m.get("quote_eigen")
    if eigen and eigen[0]:
        return "handel", "du hast es schon am AH verkauft"
    return "unbekannt", ""


def daten(con, konfig, jetzt):
    """Alles, was die vier Reiter zeigen. Jeder Teil faellt einzeln aus (fehler nennt ihn)."""
    d = dict(fehler=[], markt=None, posten=[], bestand=[], lange=[], kapital=[], stand_lager=None, gold={}, kasse=None)
    ll = _teil(d, "Lagerliste", lager.lagerliste, con, konfig, jetzt)
    if ll:
        d["markt"], d["posten"] = ll
    markt = d["markt"] or _teil(d, "Markt", lager.Markt, con, konfig)
    d["markt"] = markt
    orte = _teil(d, "Orte", _orte_alle, con) or {}
    fest = _teil(d, "Festlegungen", lager.festlegungen, con) or {}
    vers = _teil(d, "Versorgung", _versorgung, con, konfig) or {}
    raid = _teil(d, "Raidzettel", lager.raid_bedarf, con) or {}
    seit = _teil(d, "Liegt seit", lagerhueter.liegt_seit, con) or {}
    d["stand_lager"] = _teil(d, "Lagerstand", bestandswahl.juengster_lagerstand, con)
    d["quelle_lager"] = _teil(d, "Lagerquelle", bestandswahl.quelle_text, con) or "Syndicator"
    je_posten = {p["item"]: p for p in d["posten"]}
    schluessel = set(orte) | {(i, True) for i in je_posten}
    for item, handelbar in sorted(schluessel, key=lambda k: (k[0], not k[1])):
        p = je_posten.get(item) if handelbar else None
        o = orte.get((item, handelbar)) or (dict(p["orte"]) if p else {})
        m = markt.zeile(item) if markt is not None else dict(item=item, name=item, qualitaet=None, textur=None, klasse=None, N=None, H=0, quote_eigen=None)
        w = lagerwert.posten_wert(handelbar, p, o, m)              # Mengen und Werte: dieselbe Rechnung wie Uebersicht und Daten.lua
        menge, frei, reserviert, in_auktion, preis = w["menge"], w["frei"], w["reserviert"], w["in_auktion"], w["preis"]
        grund, grund_saetze = _grund(item, reserviert, fest, vers, raid) if handelbar else (None, [])
        zweck, zweck_grund = _zweck(item, handelbar, reserviert, fest, vers, raid, m)
        st = seit.get(item) or seit.get(_basis(item))
        d["bestand"].append(dict(
            item=item, name=m.get("name") or item, qualitaet=m.get("qualitaet"), textur=m.get("textur"), klasse=m.get("klasse") if m.get("klasse") is not None else -1,
            handelbar=handelbar, orte=o, menge=menge, frei=frei, reserviert=reserviert, in_auktion=in_auktion, preis=preis,
            wert=w["wert"], wert_frei=w["wert_frei"], wert_res=w["wert_res"],
            seit_tagen=(jetzt - st[0]) / 86400 if st else None, seit_beginn=bool(st and st[1]), p=p, m=m,
            aktion=p["aktion"] if p and frei > 0 else None, grund=grund, grund_saetze=grund_saetze, festlegung=fest.get(item),
            zweck=zweck, zweck_grund=zweck_grund))
    d["bestand"].sort(key=lambda x: (-(x["wert"] or 0), x["name"]))
    if markt is not None:
        d["lange"] = _teil(d, "Liegt lange", lagerhueter.liste, con, konfig, jetzt, (markt, d["posten"])) or []
        d["kapital"] = _teil(d, "Gebundenes Kapital", positionen.liste, con, konfig, jetzt, markt, d["posten"]) or []
        d["kasse"] = _teil(d, "Raidkasse", raidkorb.raidkasse, con, konfig, markt, jetzt)
    d["gold"] = _teil(d, "Gold", besuch.gold_je_charakter, con) or {}
    d["orte"] = orte
    return d


# ---------------------------------------------------------------------------
# Filter ueber die Adresse
# ---------------------------------------------------------------------------

def _filter(q, d):
    q = q or {}
    charaktere = {c for x in d["bestand"] for c, _ in x["orte"]}
    klassen = {x["klasse"] for x in d["bestand"]}
    w = lambda k: str(q.get(k) or "")[:80]
    k = w("k")
    f = dict(c=w("c") if w("c") in charaktere else "", o=w("o") if w("o") in ORT_NAME else "",
             k=int(k) if k.lstrip("-").isdigit() and int(k) in klassen else None,
             h=w("h") if w("h") in ("nein", "alle") else "ja", res=w("res") if w("res") in ("ja", "nein") else "",
             z=w("z") if w("z") in ZWECK_NAME else "", e=w("e") if w("e") in EMPFEHLUNG_WORT else "",
             g=w("g") if w("g") in GRUENDE else "", u=w("u") if w("u") in lagerhueter.URTEILE else "", d=w("d") if w("d") in DECKUNG_WORT else "")
    return f


def _href(reiter, f, **neu):
    w = dict(f)
    w.update(neu)
    teile = [("r", reiter)] if reiter != REITER[0][0] else []
    for k in FILTER:
        v = w.get(k)
        if v is None or v == "" or (k == "h" and v == "ja"):
            continue
        teile.append((k, str(v)))
    return PFAD + ("?" + urlencode(teile) if teile else "")


def _ortsfilter(f, orte):
    """Menge an den Orten, die zu Charakter- und Ortsfilter passen; None, wenn keiner gesetzt ist."""
    if not f["c"] and not f["o"]:
        return None
    return sum(n for (c, o), n in orte.items() if (not f["c"] or c == f["c"]) and (not f["o"] or o == f["o"]))


def _passt(f, orte, klasse):
    dort = _ortsfilter(f, orte)
    if dort is not None and dort <= 0:
        return False
    return f["k"] is None or klasse == f["k"]


def _aktion(text, aktion):
    """Wort einer Empfehlung der Lagerliste mit dem Symbol davor (S13; wie im Spiel GrobLager.lua: symbol = "aktion_" .. e)."""
    return b.wort(text, "aktion_%s" % aktion) if aktion else b.html(text)


def _wahl(titel, schluessel, werte, reiter, f, alle="alle"):
    """Eine Filtergruppe: 'alle' und je Wert ein Link; werte [(wert, text)]."""
    return (titel, [(alle, _href(reiter, f, **{schluessel: ""}), f.get(schluessel) in ("", None))]
            + [(text, _href(reiter, f, **{schluessel: wert}), f.get(schluessel) == wert) for wert, text in werte])


def _filter_orte(reiter, f, zeilen_orte, klassen):
    """Charakter, Ort und Kategorie: nur Werte, die es in den Zeilen des Reiters gibt."""
    chars = sorted({c for o in zeilen_orte for c, _ in o})
    orte = [k for k, _ in ORTE if any(o == k for oo in zeilen_orte for _, o in oo)]
    je_klasse = set(klassen)
    gruppen = []
    if len(chars) > 1 or f["c"]:
        gruppen.append(_wahl("Charakter", "c", [(c, _name(c)) for c in chars], reiter, f))
    if len(orte) > 1 or f["o"]:
        gruppen.append(_wahl("Ort", "o", [(o, ORT_NAME[o]) for o in orte], reiter, f))
    if len(je_klasse) > 1 or f["k"] is not None:
        gruppen.append(_wahl("Kategorie", "k", [(k, KATEGORIE.get(k, str(k))) for k in sorted(je_klasse, key=lambda k: KATEGORIE.get(k, str(k)))], reiter, f))
    return gruppen


# ---------------------------------------------------------------------------
# Zellen und Aufklappzeilen
# ---------------------------------------------------------------------------

def _name(charakter):
    return str(charakter).split("-")[0]


def _betrag(kupfer):
    return s.e(s.geld(kupfer))


def _item(konfig, markt, x):
    return b.item(konfig, x["item"], x.get("name"), x.get("qualitaet"), x.get("textur"), markt=markt)


def _charakter(orte):
    chars = sorted({c for c, _ in orte})
    if not chars:
        return None
    if len(chars) == 1:
        return (_name(chars[0]), _name(chars[0]))
    return ("%d Charaktere" % len(chars), "~%d" % len(chars))


def _ort(orte):
    da = {o for _, o in orte}
    namen = [n for k, n in ORTE if k in da] + sorted(ORT_NAME.get(o, o) for o in da if o not in ORT_NAME)
    return ", ".join(namen) if namen else None


def _seit(tage, beginn):
    """Tage im Lager als Zahl; '≥', wenn es schon in der ersten Aufnahme lag (Untergrenze)."""
    if tage is None:
        return None
    n = int(tage)
    if n == 0:
        return ("< 1", tage)
    return (("≥ %s" if beginn else "%s") % s.zahl(n), tage)


def _null_leer(n):
    return (None, 0) if not n else n


def _marke(wort, farbe, info_text=None):
    return b.Html("<span class='zustand %s'>%s</span>%s" % (farbe, s.e(wort), b.info(info_text) if info_text else ""))


def _dl(fakten):
    fakten = [(t, w) for t, w in fakten if w not in (None, "")]
    return "<dl>%s</dl>" % "".join("<dt>%s</dt><dd>%s</dd>" % (s.e(t), w) for t, w in fakten) if fakten else ""


def _orte_text(orte):
    """Je Charakter und Ort die Menge (fuer die Aufklappzeile)."""
    folge = {k: i for i, (k, _) in enumerate(ORTE)}
    return " · ".join("%s, %s %s" % (s.e(_name(c)), s.e(ORT_NAME.get(o, o)), s.zahl(n))
                      for (c, o), n in sorted(orte.items(), key=lambda kv: (kv[0][0], folge.get(kv[0][1], 9))))


def _formular(token, item, festlegung):
    """Die Festlegung wie auf der Item-Seite: POST /markierung mit token, item, zustand, menge (server.py, karten.speichere_markierung)."""
    if token is None or not str(item)[:2] in ("i:", "p:"):
        return ""
    marke = festlegung[0] if festlegung else None
    if festlegung and festlegung[0] == "reserviert" and festlegung[1]:
        marke = "%s Stück reserviert" % s.zahl(festlegung[1])
    return ("<form method='post' action='/markierung'><input type='hidden' name='token' value='%s'><input type='hidden' name='item' value='%s'>"
            "<p>Deine Festlegung: <b>%s</b> · ändern: <button name='zustand' value='verkaufen'>verkaufen</button> <button name='zustand' value='behalten'>behalten</button> "
            "<button name='zustand' value='reserviert'>reserviert</button> <input type='text' name='menge' size='5' placeholder='Stück' aria-label='Stückzahl für reserviert'>%s</p></form>") % (
        s.e(token), s.e(item), s.e(MARKE_NAME.get(marke, marke or "keine")),
        b.info("„reserviert“ mit Stückzahl hält so viele für dich zurück, der Rest bleibt frei zum Verkaufen und Verarbeiten. Ohne Zahl ist alles "
               "reserviert. Behaltenes und Reserviertes wird weder verkauft noch verarbeitet. Nach dem Speichern öffnet sich die Item-Seite."))


def _empfehlung_fakten(p):
    """Die Rechnung der Lagerliste zu einem Posten (vorher Spalten der Seite Mein Zeug)."""
    if not p:
        return []
    vorschlag = None
    if p["aktion"] == "ah" and p.get("preis"):
        vorschlag = "%s × %s, %d h" % (s.zahl(p["einstell_menge"]), _betrag(p["preis"]), p["laufzeit"] or 0)
    erwartet = None
    if p.get("netto") is not None:
        erwartet = _betrag(p["netto"])
        if p.get("netto_spanne"):
            erwartet += " <span class='leise'>(Spanne %s bis %s)</span>" % (_betrag(p["netto_spanne"][0]), _betrag(p["netto_spanne"][2]))
    quote = ("%.0f %%" % (p["vq"] * 100)) if p.get("vq") is not None else None
    je_tag = ("%.1f" % p["vpt"]).replace(".", ",") if p.get("vpt") is not None else None
    return [("Empfehlung", "%s%s" % (_aktion(AKTION_NAME.get(p["aktion"], p["aktion"] or "–"), p["aktion"]), (" · Regel %s" % p["regel"]) if p.get("regel") else "")),
            ("Warum", s.e(p.get("text"))),
            ("Vorschlag", vorschlag),
            ("Erwartet am AH, ganzer Posten", erwartet),
            ("Beim Händler", _betrag(p["haendler"]) if p.get("H") else None),
            ("Quote · je Tag · Auktionen", "%s · %s · %s" % (quote or "–", je_tag or "–", s.zahl(p.get("n")))),
            ("Zustand", s.posten_zustand(p) or None),
            ("Beleg", s.e(p.get("evidenz")))]


# ---------------------------------------------------------------------------
# Die vier Reiter
# ---------------------------------------------------------------------------

SP_MENGE = ("Menge", "zahl", "Stück an allen Orten zusammen, laufende Auktionen eingeschlossen.")
SP_DORT = ("dort", "zahl", "Stück an dem Charakter und Ort aus dem Filter.")
SP_CHAR = ("Charakter", "text", "Bei mehreren Charakteren: ihre Zahl; die Orte stehen unter ▸.")
SP_ORT = ("Ort", "text", "Taschen, Bank, Post oder Auktion (laufend). Die Mengen je Ort stehen unter ▸.")
SP_SEIT = ("liegt seit", "zahl", "In Tagen: so lange liegt es im Lager, aus den Bestandsaufnahmen (eigene Erfassung oder Syndicator); laufende Auktionen zählen mit. "
                                        "≥ heißt: Es lag schon in der ersten Aufnahme, die Aufzeichnung beginnt erst mit dem Sammler.")


def _kopf_spalten(f):
    sp = [b.spalte("Item", "item"), b.spalte(*SP_MENGE)]
    if f["c"] or f["o"]:
        sp.append(b.spalte(*SP_DORT))
    return sp + [b.spalte(*SP_CHAR), b.spalte(*SP_ORT)]


def _kopf_zellen(konfig, markt, x, menge, orte, f):
    z = [_item(konfig, markt, x), menge]
    dort = _ortsfilter(f, orte)
    if dort is not None:
        z.append(dort)
    return z + [_charakter(orte), _ort(orte)]


def _kopf(titel, info_text, anzahl, wort, summe=None, mehr=()):
    """Kopfzeile der Tabelle: Titel mit Kurzinfo (die Regel), dahinter Zahl und Summe der gezeigten Zeilen."""
    teile = ["%s %s" % (s.zahl(anzahl), wort)] + (["Wert %s" % s.geld(summe)] if summe is not None else []) + list(mehr)
    return b.Html(s.e(titel) + b.info(info_text)), b.Html("<span class='stand'>%s</span>" % s.e(" · ".join(teile)))


def _bestand_zeile(konfig, markt, x, f, token):
    p = x["p"]
    wort = EMPFEHLUNG_WORT.get(x["aktion"]) if x["aktion"] else None
    empf = None
    if wort:
        belegwort = None
        if x["aktion"] == "ah":
            belegwort = "gemessen" if p.get("scan") else "geschätzt"
        elif x["aktion"] == "pruefen":
            belegwort = "keine Daten"
        empf = (b.Html(_aktion(wort, x["aktion"]) + (" " + b.beleg(belegwort) if belegwort else "") + b.info(p.get("text"))), wort)
    fakten = [("Orte", _orte_text(x["orte"])),
              ("Handelbar", None if x["handelbar"] else "nein, gebunden" + ((" · Händler zahlt %s je Stück" % _betrag(x["m"]["H"])) if x["m"].get("H") else "")),
              ("In Auktion", s.zahl(x["in_auktion"]) if x["in_auktion"] else None),
              ("Preis je Stück", ("%s %s" % (_betrag(x["preis"]), "Normalpreis" if x["m"].get("N") else "Händler")) if x["preis"] else None),
              ("Reserviert", s.e(" ".join(x["grund_saetze"])) if x["grund_saetze"] else None),
              ("Zweck", s.e(ZWECK_NAME[x["zweck"]] + (": " + x["zweck_grund"] if x["zweck_grund"] else ""))),
              ("Kategorie", s.e(KATEGORIE.get(x["klasse"], str(x["klasse"])))),
              ("Liegt", s.e(lagerhueter.seit_text(x["seit_tagen"], x["seit_beginn"])) if x["seit_tagen"] is not None else None)]
    if p and not x["aktion"]:
        fakten.append(("Empfehlung", "keine: ganz zurückgehalten" if x["reserviert"] else None))
    from .listenseiten import plus_link
    detail = (_dl(fakten + (_empfehlung_fakten(p) if x["aktion"] else [])) + (_formular(token, x["item"], x["festlegung"]) if x["handelbar"] and p else "")
              + "<p>%s</p>" % plus_link(x["item"]))
    return b.zeile(*_kopf_zellen(konfig, markt, x, x["menge"], x["orte"], f), x["frei"] if x["handelbar"] else _null_leer(0), _null_leer(x["reserviert"]),
                   x["wert"], _seit(x["seit_tagen"], x["seit_beginn"]), empf, detail=b.Html(detail))


def _reiter_bestand(konfig, d, f, token, jetzt):
    markt = d["markt"]
    alle = [x for x in d["bestand"] if f["h"] == "alle" or x["handelbar"] == (f["h"] == "ja")]
    vorher = alle
    zeilen = [x for x in alle if _passt(f, x["orte"], x["klasse"])
              and (not f["res"] or (x["reserviert"] > 0) == (f["res"] == "ja"))
              and (not f["z"] or x["zweck"] == f["z"]) and (not f["e"] or x["aktion"] == f["e"])]
    zaehle = lambda a: sum(1 for x in vorher if x["aktion"] == a)
    gruppen = _filter_orte("bestand", f, [x["orte"] for x in vorher], [x["klasse"] for x in vorher]) + [
        ("handelbar", [(w, _href("bestand", f, h=w), f["h"] == w) for w in ("ja", "nein", "alle")]),
        _wahl("reserviert", "res", [("ja", "ja"), ("nein", "nein")], "bestand", f),
        _wahl("Zweck", "z", list(ZWECKE), "bestand", f),
        _wahl("Empfehlung", "e", [(k, _aktion("%s %d" % (w, zaehle(k)), k)) for k, w in EMPFEHLUNG if zaehle(k)], "bestand", f)]
    quelle = d.get("quelle_lager") or "Syndicator"
    if not d.get("stand_lager"):
        leer = "Im Lager liegt nichts, oder es gibt noch keine Bestandsaufnahme (eigene Erfassung oder Syndicator)."
    elif quelle == "Syndicator":
        leer = "Im Lager liegt nichts, oder Syndicator hat noch nichts geschrieben."
    else:
        leer = "Im Lager liegt nichts laut %s." % quelle
    titel, zusatz = _kopf("Bestand", "Alles, was deine Charaktere laut " + quelle + " haben, ein Posten je Item. Ohne Filter nur Handelbares; laufende "
                                     "Auktionen zählen zur Menge, aber nicht zu frei. Je Posten gilt die erste zutreffende Regel der Lagerliste; "
                                     "die Rechnung steht unter ▸. Quote und Verkäufe je Tag sind regionale Mittel je Auktionshaus (TSM).",
                          len(zeilen), "Posten", sum(x["wert"] or 0 for x in zeilen))
    spalten = _kopf_spalten(f) + [
        b.spalte("frei", "zahl", "Darf verkauft oder verarbeitet werden: ohne Reserviertes und ohne laufende Auktionen."),
        b.spalte("reserviert", "zahl", "Zurückgehalten für Versorgung, Raid oder von dir; der Grund steht unter ▸ und im Reiter Reserviert."),
        b.spalte("Wert", "geld", "Menge × Normalpreis (der vorsichtigere aus Marktwert 14 Tage und Wert 60 Tage), ohne Normalpreis × Händlerpreis. "
                                 "Ein Wert, kein Erlös: Am AH gehen Provision und Gebühren ab."),
        b.spalte(*SP_SEIT),
        b.spalte("Empfehlung", "aktion", "Was die Lagerliste mit dem freien Teil vorschlägt; der Grund steht am Info-Zeichen, die Rechnung unter ▸. "
                                         "gemessen: am AH geprüft. geschätzt: aus Preisdatei und Modell.")]
    return gruppen, b.tabelle(spalten, [_bestand_zeile(konfig, markt, x, f, token) for x in zeilen], titel=titel, stand=_stand(d, jetzt),
                              leer_text=_leer_text(d, vorher, leer),
                              sortierbar=True, filterbar=True, kennung="lager", kopf_zusatz=zusatz)


def _reiter_reserviert(konfig, d, f, token, jetzt):
    markt = d["markt"]
    vorher = [x for x in d["bestand"] if x["handelbar"] and x["reserviert"] > 0]
    zeilen = [x for x in vorher if _passt(f, x["orte"], x["klasse"]) and (not f["g"] or x["grund"] == f["g"])]
    gruppen = _filter_orte("reserviert", f, [x["orte"] for x in vorher], [x["klasse"] for x in vorher]) + [
        _wahl("Grund", "g", [(g, "%s %d" % (g, sum(1 for x in vorher if x["grund"] == g))) for g in GRUENDE if any(x["grund"] == g for x in vorher)], "reserviert", f)]
    titel, zusatz = _kopf("Reserviert", "Was nicht verkauft und nicht verarbeitet wird: der Mindestbestand der Versorgung, soweit er im Lager liegt, "
                                        "die Mengen offener Raidzettel und was du als „behalten“ oder „reserviert“ festgelegt hast. Reserviertes "
                                        "erscheint nie als Verkaufschance.", len(zeilen), "Posten", sum(x["wert_res"] or 0 for x in zeilen))
    spalten = _kopf_spalten(f) + [
        b.spalte("frei", "zahl", "Der Rest, der verkauft oder verarbeitet werden darf."),
        b.spalte("reserviert", "zahl"),
        b.spalte("Grund", "text", "Versorgung: Mindestbestand aus versorgung.toml. Raid: offene Raidzettel. behalten: deine Festlegung. "
                                  "Die Mengen stehen am Info-Zeichen."),
        b.spalte("Wert", "geld", "Wert des reservierten Teils: Stück × Normalpreis, sonst × Händlerpreis."),
        b.spalte(*SP_SEIT)]
    rows = []
    for x in zeilen:
        fakten = [("Orte", _orte_text(x["orte"])), ("Grund", s.e(" ".join(x["grund_saetze"]))),
                  ("Der freie Rest", (_aktion(AKTION_NAME.get(x["aktion"], x["aktion"]), x["aktion"]) + b.info(x["p"].get("text"))) if x["aktion"] else None)]
        rows.append(b.zeile(*_kopf_zellen(konfig, markt, x, x["menge"], x["orte"], f), _null_leer(x["frei"]), x["reserviert"],
                            (b.Html(s.e(x["grund"]) + b.info(" ".join(x["grund_saetze"]))), x["grund"]), x["wert_res"], _seit(x["seit_tagen"], x["seit_beginn"]),
                            detail=b.Html(_dl(fakten) + _formular(token, x["item"], x["festlegung"]))))
    return gruppen, b.tabelle(spalten, rows, titel=titel, stand=_stand(d, jetzt),
                              leer_text=_leer_text(d, vorher, "Nichts ist reserviert: Alles im Lager ist frei."),
                              sortierbar=True, filterbar=True, kennung="lager", kopf_zusatz=zusatz)


def _reiter_lange(konfig, d, f, token, jetzt):
    markt = d["markt"]
    klasse = {x["item"]: x["klasse"] for x in d["bestand"] if x["handelbar"]}
    vorher = d["lange"]
    zeilen = [x for x in vorher if _passt(f, x["orte"], klasse.get(x["item"], -1)) and (not f["u"] or x["urteil"] == f["u"])]
    gruppen = _filter_orte("lange", f, [x["orte"] for x in vorher], [klasse.get(x["item"], -1) for x in vorher]) + [
        _wahl("Urteil", "u", [(u, "%s %d" % (u, sum(1 for x in vorher if x["urteil"] == u))) for u in lagerhueter.URTEILE], "lange", f)]
    regel = ("Lagerhüter: seit dem letzten eigenen Verkauf mindestens %d Mal eingestellt und abgelaufen, oder nie eingestellt und seit mindestens %d Tagen "
             "im Lager. läuft: ein eigener Verkauf in den letzten %d Tagen. liegt: alles andere. Nur der freie Bestand: Reserviertes und Behaltenes fehlt. "
             "Die Gebühren sind geschätzt mit 24 Stunden Laufzeit, weil TSM sie nicht bucht.") % (
        lagerhueter.EINGESTELLT_OHNE_VERKAUF, lagerhueter.LIEGT_TAGE, lagerhueter.LAEUFT_TAGE)
    titel, zusatz = _kopf("Liegt lange", regel, len(zeilen), "Posten", sum(x["wert"] or 0 for x in zeilen),
                          ["Gebühren verloren %s" % s.geld(sum(x["gebuehren_verloren"] for x in zeilen))])
    spalten = _kopf_spalten(f) + [
        b.spalte("Wert", "geld", "Freie Menge × Normalpreis, ohne Normalpreis × Händlerpreis."),
        b.spalte("eingestellt", "zahl", "Eigene Einstellungen laut TSM: verkauft, abgelaufen und abgebrochen."),
        b.spalte("verkauft", "zahl"), b.spalte("abgelaufen", "zahl"),
        b.spalte("Gebühren", "geld", "Verlorene Gebühren: geschätzte Einstellgebühr der abgelaufenen Auktionen, 24 Stunden Laufzeit."),
        b.spalte(*SP_SEIT),
        b.spalte("Urteil", "zustand", "Die Regel steht am Info-Zeichen der Kopfzeile, der Grund je Zeile am Info-Zeichen daneben."),
        b.spalte("Empfehlung", "aktion", "Das Urteil der Lagerliste über den freien Teil (Reiter Bestand).")]
    rows = []
    for x in zeilen:
        em = x["empfehlung"]
        lv = x.get("letzter_verkauf")
        fakten = [("Orte", _orte_text(x["orte"])),
                  ("Im Lager", "%s Stück%s" % (s.zahl(x["gesamt"]), (", davon %s reserviert" % s.zahl(x["reserviert"])) if x["reserviert"] else "")),
                  ("Bezahlt", ("%s für %s Stück" % (_betrag(x["einstand"]), s.zahl(x["einstand_stueck"]))) if x["einstand"] is not None else None),
                  ("Abgebrochen", s.zahl(x["abgebrochen"]) if x["abgebrochen"] else None),
                  ("Abgelaufen seit dem letzten Verkauf", s.zahl(x["abgelaufen_seit_verkauf"]) if x["abgelaufen_seit_verkauf"] else None),
                  ("Letzter eigener Verkauf", ("%s (vor %s Tagen)" % (s.uhr(lv), s.zahl(x.get("tage_seit_verkauf") or 0))) if lv else None),
                  ("Liegt", s.e(lagerhueter.seit_text(x["seit_tagen"], x["seit_beginn"])) if x["seit_tagen"] is not None else None),
                  ("Urteil", s.e(x["text"])),
                  ("Lagerliste sagt", "%s%s" % (_aktion(AKTION_NAME.get(em["aktion"], em["aktion"] or "–"), em["aktion"]), (": " + s.e(em["text"])) if em.get("text") else ""))]
        rows.append(b.zeile(*_kopf_zellen(konfig, markt, x, x["menge"], x["orte"], f), x["wert"], x["eingestellt"], x["verkauft"], x["abgelaufen"],
                            _null_leer(x["gebuehren_verloren"]), _seit(x["seit_tagen"], x["seit_beginn"]),
                            (_marke(x["urteil"], URTEIL_FARBE.get(x["urteil"], "grau"), x["text"]), lagerhueter.URTEILE.index(x["urteil"]) if x["urteil"] in lagerhueter.URTEILE else 9),
                            (b.Html(_aktion(EMPFEHLUNG_WORT.get(em["aktion"], em["aktion"] or "–"), em["aktion"]) + b.info(em.get("text"))), EMPFEHLUNG_WORT.get(em["aktion"], "")),
                            detail=b.Html(_dl(fakten))))
    return gruppen, b.tabelle(spalten, rows, titel=titel, stand=_stand(d, jetzt),
                              leer_text=_leer_text(d, vorher, "Im freien Lager liegt nichts."),
                              sortierbar=True, filterbar=True, kennung="lager", kopf_zusatz=zusatz)


def _kapital_info(d):
    """Was die Seite Positionen oben zeigte: Einordnung, Regel, freies Gold, Raidkasse."""
    gold = d["gold"]
    teile = ["Was du am AH gekauft und laut TSM-Buchhaltung nicht wieder verkauft hast, soweit es noch im Lager oder in einer Auktion liegt. "
             "Ob ein Kauf für den Handel oder für dich selbst war, weiß das Programm nicht; das meiste dürfte Eigenbedarf sein. Für den Handel gekauft: nichts, "
             "das Programm hat noch keine Kaufempfehlung gegeben, zu der ein Kauf gehören könnte.",
             "Einstand: was die noch vorhandenen Stück gekostet haben; liegt weniger im Lager als gekauft, gelten die jüngsten Einkäufe als die verbliebenen. "
             "Wert heute: das Bessere aus erwartetem Erlös am AH (nach Provision und erwarteten Gebühren) und Händler. „über Einstand“ ab %d %% über der "
             "Kostendeckung (geschätzt zum heutigen Preis, noch kein Gewinn), „alt“ ab %d Tagen (Plan 7.7)." % (round((positionen.ZIEL - 1) * 100), positionen.ALT_TAGE)]
    if gold:
        teile.append("Freies Gold: %s (%s)." % (s.geld(sum(k for k, _ in gold.values())), " · ".join("%s %s" % (_name(c), s.geld(k)) for c, (k, _) in sorted(gold.items()))))
    kasse = d.get("kasse")
    if kasse and kasse.get("raids"):
        teile.append("Für %d offene Raids sind noch %s zu beschaffen%s; das ist kein Handelskapital. Danach bleiben %s." % (
            kasse["raids"], s.geld(kasse["kupfer"]), " (teils geschätzt)" if kasse.get("geschaetzt") else "",
            s.geld(sum(k for k, _ in gold.values()) - kasse["kupfer"])))
    return b.Html("<br>".join(s.e(t) for t in teile))


def _reiter_kapital(konfig, d, f, token, jetzt):
    markt = d["markt"]
    klasse = {x["item"]: x["klasse"] for x in d["bestand"] if x["handelbar"]}
    orte = {item: o for (item, handelbar), o in d.get("orte", {}).items() if handelbar}
    vorher = d["kapital"]
    zeilen = [x for x in vorher if _passt(f, orte.get(x["item"], {}), klasse.get(x["item"], -1)) and (not f["d"] or x["aktion"] == f["d"])]
    gruppen = _filter_orte("kapital", f, [orte.get(x["item"], {}) for x in vorher], [klasse.get(x["item"], -1) for x in vorher]) + [
        _wahl("Urteil", "d", [(k, "%s %d" % (w, sum(1 for x in vorher if x["aktion"] == k))) for k, w, _ in DECKUNG if any(x["aktion"] == k for x in vorher)], "kapital", f)]
    einstand = sum(x["einstand"] for x in zeilen)
    wert = sum(x["wert"] or 0 for x in zeilen)
    titel, zusatz = _kopf("Gebundenes Kapital", _kapital_info(d), len(zeilen), "Items", None,
                          ["Einstand %s" % s.geld(einstand), "Wert heute %s" % s.geld(wert)])
    spalten = _kopf_spalten(f) + [
        b.spalte("Einstand", "geld", "Was die noch vorhandenen Stück am AH gekostet haben (TSM-Buchhaltung)."),
        b.spalte("Wert heute", "geld", "Das Bessere aus erwartetem Erlös am AH (nach Provision und Gebühren) und Händler, ganzer Posten."),
        b.spalte("Differenz", "geld", "Wert heute minus Einstand."),
        b.spalte("Urteil", "zustand", "Ob ein Verkauf heute den Einstand deckt; der Grund steht am Info-Zeichen."),
        b.spalte("Tage", "zahl", "Tage seit dem ältesten der verbliebenen Einkäufe.")]
    rows = []
    for x in zeilen:
        wort, farbe = DECKUNG_WORT.get(x["aktion"], (x["aktion"] or "–", "grau"))
        o = orte.get(x["item"], {})
        fakten = [("Orte", _orte_text(o) or None),
                  ("Im Lager · in Auktion", "%s · %s" % (s.zahl(x["im_lager"]), s.zahl(x["in_auktion"]))),
                  ("Einstand je Stück", _betrag(x.get("einstand_stueck", x["einstand"] // max(1, x["menge"])))),
                  ("Preis heute je Stück", _betrag(x["preis"]) if x.get("preis") else None),
                  ("Brutto zum heutigen Preis", _betrag(x["brutto"]) if x.get("brutto") is not None else None),
                  ("Nötig für die Deckung", (_betrag(x["deckung"]) + " <span class='leise'>(Einstand und erwartete Gebühren, vor 5 % Provision)</span>") if x.get("deckung") else None),
                  ("Deckung", ("%.0f %%" % (x["deckung_quote"] * 100)) if x.get("deckung_quote") is not None else None),
                  ("Gekauft und offen", "%s Stück" % s.zahl(x["gekauft_offen"])),
                  ("Ältester Einkauf", s.uhr(x["seit"])),
                  ("Festlegung", s.e(x["markierung"]) if x.get("markierung") else None),
                  ("Urteil", s.e(x["text"]))]
        rows.append(b.zeile(*_kopf_zellen(konfig, markt, x, x["menge"], o, f), x["einstand"], x["wert"], x.get("differenz"),
                            (_marke(wort, farbe, x["text"]), wort), (int(x["tage"]), x["tage"]), detail=b.Html(_dl(fakten))))
    return gruppen, b.tabelle(spalten, rows, titel=titel, stand=_stand(d, jetzt),
                              leer_text=_leer_text(d, vorher, "Keine offenen Einkäufe im Lager."),
                              sortierbar=True, filterbar=True, kennung="lager", kopf_zusatz=zusatz)


def _stand(d, jetzt):
    markt = d["markt"]
    teile = [b.datenstand("Marktstand", markt.zeit.get("min") if markt is not None else None, jetzt), b.datenstand("Lager", d["stand_lager"], jetzt)]
    return " · ".join(teile)


def _leer_text(d, vorher, text):
    return "Kein Posten passt zu diesem Filter." if vorher else text


# ---------------------------------------------------------------------------
# Kennzahlen und Seite
# ---------------------------------------------------------------------------

def _kacheln(d):
    w = lagerwert.summe(d["bestand"])                  # dieselbe Summe wie oben auf der Uebersicht
    if not w["posten"]:
        return ""
    ah = [p for p in d["posten"] if p["aktion"] == "ah" and p.get("markierung") not in ("behalten", "reserviert")]
    haendler = [p for p in d["posten"] if p["aktion"] == "haendler" and p.get("markierung") not in ("behalten", "reserviert")]
    in_auktion = w["in_auktion"]
    return s.kacheln([
        ("Lagerwert", _betrag(w["wert"]), "%s Posten%s" % (s.zahl(w["posten"]), (", %s in Auktion" % s.geld(in_auktion, "kurz")) if in_auktion else ""), "", "bereich_lager"),
        ("davon frei", _betrag(w["frei"]), "%s Posten" % s.zahl(w["posten_frei"])),
        ("reserviert", _betrag(w["reserviert"]), "%s Posten zurückgehalten" % s.zahl(w["posten_res"]), "", "zustand_reserviert"),
        ("Fürs AH", _betrag(sum(p["netto"] or 0 for p in ah)), "%s Posten, erwartet nach Gebühren" % s.zahl(len(ah)), "gruen" if ah else "", "aktion_ah"),
        ("Für den Händler", _betrag(sum(p["haendler"] or 0 for p in haendler if p.get("H"))), "%s Posten" % s.zahl(len(haendler)), "", "aktion_haendler")])


BAUER = {"bestand": _reiter_bestand, "reserviert": _reiter_reserviert, "lange": _reiter_lange, "kapital": _reiter_kapital}


def seite_lager(con, konfig, jetzt, token=None, reiter="", q=None, daten_=None):
    """Die Arbeitsansicht Lager. reiter: bestand, reserviert, lange, kapital (unbekannt: der erste). q: erste Werte der Adressparameter.
    daten_: fertiges Ergebnis von daten() (Tests), sonst wird es hier gerechnet."""
    q = dict(q or {})
    if reiter not in BAUER:
        reiter = q.get("r") if q.get("r") in BAUER else REITER[0][0]
    d = daten_ if daten_ is not None else daten(con, konfig, jetzt)
    f = _filter(q, d)
    t = ["<h1>Lager%s</h1>" % b.info("Woher die Zahlen kommen: Lager und Orte laut " + (d.get("quelle_lager") or "Syndicator") + " (beim Ausloggen und bei /reload geschrieben), Preise aus der "
                                     "TSM-Preisdatei, Einstand und eigene Auktionen aus der TSM-Buchhaltung, Reservierungen aus versorgung.toml, "
                                     "den Raidzetteln und deinen Festlegungen.")]
    t.append(_kacheln(d))
    t.append(b.reiter([(k, n, _href(k, {x: f[x] for x in BLEIBEN})) for k, n in REITER], reiter))
    gruppen, tabelle = BAUER[reiter](konfig, d, f, token, jetzt)
    gruppen = [g for g in gruppen if len(g[1]) > 1]
    if gruppen:
        t.append(b.filterleiste(gruppen))
    if d["fehler"]:
        t.append("<p class='leise'>%s</p>" % b.info(b.Html("<br>".join(s.e(x) for x in d["fehler"])), "Datenlage unvollständig"))
    t.append(tabelle)
    return s.rahmen("Lager", "".join(t), neu_laden=0, nav=NAV)
