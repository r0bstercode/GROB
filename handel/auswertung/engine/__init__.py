"""Wirtschaftsengine, erste Stufe (doku\\Wirtschaftsengine-Plan-2026-12-01.md, MVP Abschnitt 9). Nur lesen und rechnen; geschrieben
wird allein die Tabelle entscheidung (lauf, mit einer schreibenden Verbindung des Sammlers).

  fall.py        baue_fall: Bestand, unterwegs, Bedarf, Gold, Topf, Rezept und wer es kann
  preise.py      preisbild: aktueller Preis, Erwartung am Horizont, Streuung, Absatz, Orderbuch, Datenqualitaet
  bewertung.py   eine Bewertung fuer alle Alternativen (Netto bis zum Horizont)
  entscheide.py  alle Aufteilungen, beste Alternative, Grenzpreis, Rueckfall, Urteil
  halte.py       Hysterese, Speicherung, Ausgang (belegt, simuliert, Preisaenderung)

  umfang.py      Rollout: alle Einheiten eines Laufs (Lager, Rezeptketten, Wetten), Zustaendigkeit je Item, gemeinsamer Kontext

Einstellungen in [engine] (einstellungen.toml); fehlt ein Wert, gilt STANDARD. Mit umfang = "alles" (Standard seit dem Rollout
1.12.2026) entscheidet die Engine jedes Item im Bestand, jedes eigene Rezept und die besten Marktchancen (Wetten); die alte
Lagerregel bleibt nur fuer Items ohne jeden Preis. Mit umfang = "einheiten" nur die eingetragenen Einheiten (MVP).
risiko = "mutig" (Standard) halbiert lambda und erlaubt unsichere kleine Empfehlungen bei duennen Daten (nicht fuer Lagerposten);
"vorsichtig" = MVP.
"""

import hashlib
import json
import math

from ... import rechenlauf
from . import entscheide as _entscheide
from . import fall as _fall
from . import halte as _halte
from . import preise as _preise
from . import umfang as _umfang

# Abgleich mit dem Backtest (doku\Wirtschaftsengine-Backtest-2026-12-01.md, 1.12.2026): lambda 1,0 (mutig wirksam 0,5), Streuung bis
# zum Horizont, Wesentlichkeit 1 g fuer Auto-Einheiten, Zukaeufe mit Absatzanteil 0,05 und hoechstens 25 g Einsatz je Wette.
STANDARD = dict(an=True, horizont_tage=7, wesentlich_kupfer=5000, wesentlich_kupfer_auto=10000, wesentlich_anteil=0.02, hysterese_sigma=0.5,
                anteil_absatz=0.10, anteil_absatz_zukauf=0.05, einheiten=[], rezept_besitzer={}, risiko="mutig", umfang="alles", wetten=10,
                wette_kandidaten=40, wette_min_absatz=3.0, unsicher_anteil=0.34, wette_anteil_topf=0.25, wette_anteil_markt=0.10,
                wette_max_einsatz_kupfer=250000, **{"lambda": 1.0})
PRUEFEN_STUNDEN = 24             # sichere Entscheidung: spaetestens nach einem Tag neu rechnen
PRUEFEN_UNSICHER_STUNDEN = 12    # gleichwertig, unklar, egal, unsicher
PRUEFEN_WETTE_STUNDEN = 6        # Wetten: Marktchancen verfallen schneller


def einstellungen(konfig):
    """[engine] mit den Standardwerten fuer fehlende Eintraege."""
    w = getattr(konfig, "werte", None) or {}
    aus = dict(STANDARD)
    aus.update(w.get("engine") or {})
    return aus


def einheiten(con, konfig):
    """Die eingetragenen Einheiten, aufgeloest (fall.einheit). Unbekannte fehlen."""
    aus = []
    for t in einstellungen(konfig)["einheiten"]:
        e = _fall.einheit(con, t)
        if e and e["kennung"] not in {x["kennung"] for x in aus}:
            aus.append(e)
    return aus


def items_der_einheiten(con, konfig):
    """{item: einheit-kennung} fuer alle Items aller eingetragenen Einheiten (Produkt und Zutaten)."""
    aus = {}
    for e in einheiten(con, konfig):
        for i in ([e["produkt"]] + [z for z, _ in e["zutaten"]]) if e["art"] == "kette" else [e["item"]]:
            aus.setdefault(i, e["kennung"])
    return aus


def _eingaben(fall, pb, d):
    preise = {}
    for i, p in pb.items():
        preise[i] = dict(name=p["name"], akt=p["akt"], p10=p["p10"], zeit=p["zeit"], mv=p["mv"], lang=p["lang"], trend=round(p["trend"], 4), e_h=p["e_h"],
                         sigma=p["sigma"], tagespunkte=p["tagespunkte"], tage=p["tage"], vpt=round(p["vpt"], 2) if p["vpt"] is not None else None,
                         chance=round(p["chance"], 3), H=p["H"], HE=p["HE"], qualitaet=p["qualitaet"], buch=p["buch"]["quellzeit"] if p["buch"] else None,
                         buch_stufen=[list(z[:2]) for z in p["buch"]["zeilen"][:12]] if p["buch"] else None, stand_bis=p["stand_bis"])
    bestand = {i: dict(bestand=x["bestand"], im_lager=x["im_lager"], unterwegs=x["unterwegs"], festgelegt=x["festgelegt"], bedarf=x["bedarf"], frist=x["frist"],
                       aufnahmen=x["aufnahmen"]) for i, x in fall["je"].items()}
    # Datenstand (VT7f): mit der Entscheidung gespeichert, damit offene() ihn ohne neue Rechnung kennt; zaehlt nicht im Fingerabdruck
    stand = dict(zustand=d.get("datenstand"), grund=d.get("datenstand_grund"),
                 je_item={i: [p.get("datenstand"), p.get("datenstand_grund")] for i, p in pb.items() if p.get("datenstand")})
    aus = dict(bis=fall["bis"], preise=preise, bestand=bestand, gold=fall["gold"], gold_zeit=fall["gold_zeit"], verfuegbar=fall["verfuegbar"],
               topf_handel=fall["topf_handel"], kann=fall["kann"], wer=fall["wer"], horizont_tage=round(fall["tage"], 3), datenstand=stand)
    # Raidtermin (S16): Phase, Termin und Ausnahmen tragen die Entscheidung; ein neuer Termin, Raidwagen oder "trotzdem jetzt einstellen"
    # rechnet sofort neu statt erst zur naechsten Pruefung. Nur wenn es eine Raid-Lage gibt (sonst bleibt der Fingerabdruck wie bisher).
    lage = fall.get("raid")
    if lage:
        t = lage.get("termin") or {}
        aus["raid"] = dict(termin=t.get("kennung"), beginn=t.get("beginn"), kipp=t.get("kipp"), phase=lage.get("phase"),
                           items=sorted(lage.get("items") or []), ausnahme=sorted(lage.get("ausnahme") or []))
    return aus


def fingerabdruck(eingaben, ke):
    """SHA-256 der Eingaben, die eine Entscheidung tragen (ohne Uhrzeiten): Gleich heisst, es gibt nichts neu zu rechnen. Zeiten der
    Marktstaende und Nummern der Bestandsaufnahmen zaehlen nicht: Ein neuer Stand mit denselben Preisen oder eine neue Aufnahme mit
    demselben Bestand ist keine neue Entscheidung (sonst schriebe jeder Stand eine Zeile je Einheit)."""
    x = dict(eingaben)
    x.pop("horizont_tage", None)
    x.pop("datenstand", None)                                  # folgt aus den Preisen; zaehlt nicht (Fingerabdruck wie vor VT7f)
    x["gold"] = (x.get("gold") or 0) // 10000                  # Gold auf ganze Goldstuecke: Kleingeld aendert keine Entscheidung
    x.pop("gold_zeit", None)
    x.pop("verfuegbar", None)
    if x.get("topf_handel") is not None:                       # S20/S21: Gold minus Reserve; wie gold auf ganze Goldstuecke, sonst
        x["topf_handel"] = x["topf_handel"] // 10000           # aenderte jedes Kupfer Gold den Fingerabdruck jeder Einheit
    x["preise"] = {i: {k: v for k, v in (p or {}).items() if k not in ("zeit", "buch", "stand_bis")} for i, p in (x.get("preise") or {}).items()}
    x["bestand"] = {i: {k: v for k, v in (b or {}).items() if k != "aufnahmen"} for i, b in (x.get("bestand") or {}).items()}
    x["einstellungen"] = {k: ke[k] for k in sorted(ke) if k != "einheiten"}
    return hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode("utf8")).hexdigest()


def kontext(con, konfig, jetzt, bis=None):
    """Ein gemeinsamer Kontext fuer viele Einheiten desselben Zeitpunkts (umfang.Kontext): Preisdatei, Markt, Bestand, Listen, Gold
    werden einmal gelesen. Fuer rechne(..., kontext=...)."""
    return _umfang.Kontext(con, konfig, jetzt, bis)


def rechne(con, konfig, jetzt, einheit, bis=None, kontext=None):
    """Eine Entscheidung fuer eine Einheit (Kennung, Rezept- oder Itemname, oder ein dict aus fall.einheit), ohne zu speichern.
    bis: Wissensstand fuer den Rueckblick. kontext: ein Kontext desselben Zeitpunkts (kontext()), sonst wird alles einzeln gelesen.
    Gibt das dict aus entscheide.entscheide mit eingaben und fingerabdruck zurueck, oder None."""
    from .. import lager, marktdaten
    k = kontext if (kontext is not None and kontext.bis == bis) else None
    ke = k.ke if k is not None else einstellungen(konfig)
    e = einheit if isinstance(einheit, dict) else _fall.einheit(con, einheit)
    if e is None:
        return None
    f = _fall.baue_fall(con, konfig, jetzt, e, ke, bis, kontext=k)
    alle = list(f["items"])
    if e["art"] == "kette":
        alle += [i for i, _ in e["zutaten"] if i not in alle]
    for v in (f.get("zwischen") or {}).values():
        alle += [i for i, _ in v["zutaten"] if i not in alle]
    if k is not None:
        pb = {i: k.preisbild(i, f["tage"]) for i in alle}
    else:
        tsm = lager.Markt(con, konfig, bis=bis)
        m = marktdaten.markt(con, konfig)
        werte = tsm.viele(alle)                    # Massenabfrage statt je Item (ohne TSM sonst je Item ein Nachladen)
        pb = {i: _preise.preisbild(con, konfig, i, jetzt, bis, tsm, m, horizont_tage=f["tage"], werte=werte.get(i)) for i in alle}
    for i in alle:
        f["je"].setdefault(i, dict(item=i, bestand=0, im_lager=0, unterwegs=0, orte={}, aufnahmen=[], festgelegt=0, bedarf=0, frist=None, bedarf_teile=[]))
    d = _entscheide.entscheide(f, pb, ke)
    d["eingaben"] = _eingaben(f, pb, d)
    d["fingerabdruck"] = fingerabdruck(d["eingaben"], ke)
    d["rolle"] = e.get("rolle") or "einheit"
    d["einheit_def"] = {x: e[x] for x in ("kennung", "art", "name", "item", "zauber", "produkt", "ausbeute", "zutaten") if x in e}
    if d.get("wirkung") == "kaufen_jetzt":
        stunden = PRUEFEN_WETTE_STUNDEN
    else:
        stunden = PRUEFEN_STUNDEN if d["urteil"] == "sicher" else PRUEFEN_UNSICHER_STUNDEN
    d["naechste_pruefung"] = min(d["horizont_bis"], (bis if bis is not None else jetzt) + stunden * 3600)
    return d


# Schnellweg im Sammler: derselbe Prozess merkt sich je Datenbank den Marker des letzten Laufs. Hat sich nichts geaendert, was eine
# Entscheidung beeinflussen kann (Marktstand, Orderbuch, Bestand, Preisdatei, Kaufbelege, Rezepte, Gold, Festlegungen, Listen,
# Einstellungen), rechnet der naechste Lauf nur die Einheiten, deren Pruefzeit da ist.
_LETZTER = {}


def lauf(con, konfig, jetzt, einheiten_liste=None):
    """Rechnet alle Einheiten des Umfangs (umfang.universum; mit umfang = "einheiten" nur die eingetragenen), wenn sich ihre Eingaben
    geaendert haben oder die Pruefzeit da ist; Hysterese; speichern. Danach den Ausgang abgelaufener Entscheidungen festhalten.
    Gibt dict(neu, gleich, fehler, ausgang, einheiten, sekunden, uebersprungen) zurueck. Schreibende Verbindung."""
    import time as _t
    t0 = _t.perf_counter()
    ke = einstellungen(konfig)
    aus = dict(neu=0, gleich=0, fehler=[], ausgang=0, einheiten=0, uebersprungen=0, sekunden=0.0)
    if not ke.get("an", True):
        return aus
    k = _umfang.Kontext(con, konfig, jetzt, ke=ke)
    try:
        liste = einheiten_liste if einheiten_liste is not None else _umfang.universum(k, einheiten(con, konfig))
    except Exception as x:
        aus["fehler"].append("Umfang: %s: %s" % (type(x).__name__, x))
        liste = [dict(e, rolle="einheit") for e in einheiten(con, konfig)]
    aus["einheiten"] = len(liste)
    try:
        marker = k.marker()
    except Exception:
        marker = None
    schluessel = _db_schluessel(con)
    vorher = _LETZTER.get(schluessel)
    letzte = _halte.letzte_alle(con)
    for e in liste:
        try:
            alt = letzte.get(e["kennung"])
            neu_methode = alt is not None and alt.get("methode") != _halte.METHODE     # andere Rechnung: einmal neu schreiben
            if marker is not None and vorher == marker and alt and not neu_methode and jetzt < (alt["naechste_pruefung"] or 0) and \
                    (alt.get("gewaehlt") or {}).get("rolle", "einheit") == (e.get("rolle") or "einheit"):
                aus["gleich"] += 1
                aus["uebersprungen"] += 1
                continue
            d = rechne(con, konfig, jetzt, e, kontext=k)
            if d is None:
                continue
            h = _halte.hysterese(d, alt)
            if alt and not neu_methode and jetzt < (alt["naechste_pruefung"] or 0) and (alt.get("gewaehlt") or {}).get("rolle", "einheit") == d["rolle"] and \
                    (alt["fingerabdruck"] == d["fingerabdruck"] or (d["rolle"] != "einheit" and not _anders(h, alt))):
                aus["gleich"] += 1
                continue
            _halte.speichere(con, h, jetzt)
            aus["neu"] += 1
        except Exception as x:                       # eine kaputte Einheit haelt die anderen nicht auf
            aus["fehler"].append("%s: %s: %s" % (e["kennung"], type(x).__name__, x))
    if marker is not None:
        _LETZTER[schluessel] = marker
    try:
        aus["ausgang"] = _halte.ausgang(con, konfig, jetzt)
    except Exception as x:
        aus["fehler"].append("Ausgang: %s: %s" % (type(x).__name__, x))
    aus["sekunden"] = round(_t.perf_counter() - t0, 2)
    return aus


PREIS_SPRUNG = 0.03          # Auto-Einheiten: neue Zeile erst, wenn sich ein Preis um mehr als 3 % bewegt oder die Entscheidung kippt


def _anders(d, alt):
    """Fuer Auto-Einheiten (Lager, Kette, Wette): Ist die neue Rechnung so anders, dass sie eine neue Zeile braucht? Ja, wenn Wirkung,
    Urteil oder die Mengen der Aufteilung wechseln, ein Bestand sich aendert oder ein aktueller Preis um mehr als PREIS_SPRUNG
    springt. Sonst bleibt die offene Zeile (die Tabelle waechst nicht mit jedem Stundenstand um jede Einheit)."""
    if (d.get("wirkung"), d.get("urteil"), d.get("urteil_kandidat")) != (alt.get("wirkung"), alt.get("urteil"), alt.get("urteil_kandidat")):
        return True

    def mengen(mix):
        return sorted((t["teil"], t["item"], t["menge"]) for t in mix or [])
    if mengen(d.get("mix")) != mengen(alt.get("mix")):
        return True
    neu_e, alt_e = d.get("eingaben") or {}, alt.get("eingaben") or {}
    nb = {i: (b or {}).get("bestand") for i, b in (neu_e.get("bestand") or {}).items()}
    ab = {i: (b or {}).get("bestand") for i, b in (alt_e.get("bestand") or {}).items()}
    if nb != ab:
        return True
    ap = alt_e.get("preise") or {}
    for i, p in (neu_e.get("preise") or {}).items():
        a, n = (ap.get(i) or {}).get("akt"), (p or {}).get("akt")
        if (a is None) != (n is None):
            return True
        if a and n and abs(n - a) > PREIS_SPRUNG * a:
            return True
    return False


def _db_schluessel(con):
    try:
        z = con.execute("PRAGMA database_list").fetchone()
        return z[2] or id(con)
    except Exception:
        return id(con)


def _erweitert(con, konfig):
    """Rechnet die Marktquelle mit mehr als der Preisdatei (ohne TSM oder [markt] ergaenzen)? Nur dann ordnet der Datenstand die
    Wetten (mit TSM und den Vorgaben bleibt alles wie vor VT7f)."""
    try:
        from .. import marktquelle
        return marktquelle.erweitert(con, konfig)
    except Exception:
        return False


@rechenlauf.gemerkt(kopie=True)
def offene(con, konfig, jetzt):
    """Die geltenden, zustaendigen Live-Entscheidungen (juengste je Einheit, Horizont nicht vorbei): {einheit: dict}.
    Jede traegt einheit_def, rolle, items_zustaendig (fuer diese Items spricht sie), mix (nur die zustaendigen Teile; voll in mix_voll),
    wette (Gewinn, Einsatz, hoechster Verlust, wenn sie zu den gewaehlten Wetten gehoert), risiko (Wort fuer die Anzeige) und
    datenstand/datenstand_grund (voll | eingeschraenkt | noch_nicht mit Satz; None bei Entscheidungen von vor VT7f).
    Eingetragene Einheiten zaehlen immer; die uebrigen nach umfang.zustaendig. Bei einem Fehler {}."""
    try:
        ke = einstellungen(konfig)
        eingetragen = {e["kennung"]: e for e in einheiten(con, konfig)}
        zeilen = _halte.letzte_alle(con, jetzt)
        bestand = set()
        rezepte = set()
        if ke.get("umfang", "alles") == "alles":
            k = _umfang.Kontext(con, konfig, jetzt, ke=ke)
            bestand = set(k.bestand_alle())
            try:
                rezepte = {"r:%d" % z[0] for z in con.execute("SELECT DISTINCT zauber FROM rezept_kann")}
            except Exception:
                rezepte = set()
        auswahl = {}
        for kenn, d in zeilen.items():
            if d["horizont_bis"] <= jetzt:
                continue
            g = d.get("gewaehlt") or {}
            if kenn in eingetragen:
                d["rolle"], d["einheit_def"] = "einheit", eingetragen[kenn]
            elif ke.get("umfang", "alles") != "alles":
                continue
            else:
                rolle = g.get("rolle")
                e = g.get("einheit_def")
                if rolle not in ("kette", "lager", "wette") or not e:
                    continue
                if rolle == "kette" and kenn not in rezepte:
                    continue
                if rolle == "lager" and kenn not in bestand:
                    continue
                if rolle == "wette" and (kenn in bestand or (d.get("naechste_pruefung") or 0) <= jetzt):
                    continue
                d["rolle"], d["einheit_def"] = rolle, e
            stand = (d.get("eingaben") or {}).get("datenstand") or {}
            d["datenstand"], d["datenstand_grund"] = stand.get("zustand"), stand.get("grund")
            auswahl[kenn] = d
        from .. import reserve
        return _umfang.zustaendig(auswahl, eingetragen, bestand, ke, reserve.verfuegbar_kupfer(con, konfig),     # S20/S21: Gold minus Reserve
                                  nach_datenstand=_erweitert(con, konfig))
    except Exception:
        return {}


def posten_urteile(con, konfig, jetzt):
    """Das Engine-Urteil je Item fuer die Lagerliste (lager.lagerliste uebernimmt es statt der alten Regel): {item: dict(aktion, menge,
    preis, grund, urteil, risiko, kennung)}. aktion: verkaufen | haendler | halten | verarbeiten. Nur zustaendige Entscheidungen mit
    Preisdaten. Bei einem Fehler {}."""
    aus = {}
    for kenn, d in offene(con, konfig, jetzt).items():
        if d.get("qualitaet") == "keine":
            continue
        for i in d.get("items_zustaendig") or []:
            teile = {}
            for t in d.get("mix") or []:
                if t["item"] == i and t.get("menge"):
                    teile.setdefault(t["teil"], []).append(t)
                if t.get("zutat") == i and t["teil"].startswith("verarbeiten") and t.get("menge"):
                    teile.setdefault("zutat", []).append(t)
            wort = _entscheide.WORT.get(d.get("aktion"), d.get("aktion"))
            x = dict(urteil=d.get("urteil"), risiko=d.get("risiko"), kennung=d["kennung"], grund=d.get("grund") or wort, grenzpreis=d.get("grenzpreis"),
                     schluessel_item=d.get("schluessel_item"), name=d.get("name"), datenstand=d.get("datenstand"),
                     datenstand_grund=d.get("datenstand_grund"))
            if "verkaufen" in teile and d.get("wirkung") != "halten":
                v = teile["verkaufen"]
                x.update(aktion="verkaufen", menge=sum(t["menge"] for t in v), preis=v[0].get("preis"))
            elif "zutat" in teile:
                x.update(aktion="verarbeiten", menge=sum(t.get("zutat_menge") or 0 for t in teile["zutat"]), fuer=d.get("name"))
            elif "haendler" in teile:
                x.update(aktion="haendler", menge=sum(t["menge"] for t in teile["haendler"]))
            else:
                x.update(aktion="halten", menge=sum(t["menge"] for t in teile.get("halten") or []))
            aus[i] = x
    return aus


def warteschlange(con, konfig, hoechstens=80):
    """Items fuer die Warteschlange der oeffentlichen Quelle, Rang 2 (Plan, Abschnitte 4 und 9): Produkt und Zutaten jeder
    eingetragenen Einheit, dazu die Items mit duennen Daten der zustaendigen Entscheidungen (eigener Bestand zuerst, dann Ketten und
    Wetten), hoechstens hoechstens Items. Gibt [(item_id, grund)] zurueck."""
    import time as _t
    aus, schon = [], set()

    def nimm(i, grund):
        n = _preise._id(i)
        if n and n not in schon and len(aus) < hoechstens:
            schon.add(n)
            aus.append((n, grund))
    try:
        for e in einheiten(con, konfig):
            for i in ([e["produkt"]] + [z for z, _ in e["zutaten"]]) if e["art"] == "kette" else [e["item"]]:
                nimm(i, "Wirtschaftsengine: %s" % e["name"])
            d = _halte.letzte(con, e["kennung"])
            for i in ((d or {}).get("gewaehlt") or {}).get("warteschlange") or ():
                nimm(i, "eigener Bestand, Entscheidung offen (Daten dünn)")
        alle = offene(con, konfig, int(_t.time()))
        reihe = sorted(alle.values(), key=lambda d: ({"einheit": 0, "lager": 1, "kette": 2, "wette": 3}.get(d.get("rolle"), 4), d["einheit"]))
        for d in reihe:
            for i in ((d.get("gewaehlt") or {}).get("warteschlange") or ()):
                nimm(i, "eigener Bestand, Entscheidung offen (Daten dünn)" if d.get("rolle") == "lager" else "Wirtschaftsengine: %s (Daten dünn)" % d["name"])
    except Exception:
        return aus
    return aus
