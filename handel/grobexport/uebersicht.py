"""GROB-Export S2d: was die Uebersicht im Spiel (addon\\RobsHandel\\Grob.lua, GrobKopf.lua) braucht, um wie die Startseite zu sein
(handel\\fenster\\karten.seite_jetzt) und das noch nicht in Daten.lua steht: die Kacheln Versorgung, Raid und Termin, die Profilbalken
und die knappsten drei der Versorgung, das Markt-Radar, die zwei Toepfe unter "Heute handeln" und zwei Zahlen der Leiste.

Gerechnet wird mit denselben Funktionen wie die Seite (karten._posten, _fehlt, _raid_profil, _feststehend, _radar; versorgung.stand,
empfehlungen.liste und wochenplan.plan, im Rechenlauf gemerkt). Der Abschnitt hat nur Zahlen und Schluessel, keine fertigen Saetze: die
Woerter baut das Addon in Deutsch und Englisch (GrobSprache.lua). Ein Teil, der scheitert oder leer ist, fehlt; das Addon laesst dann den
Block weg. Schema 2 bleibt (freiwilliger Abschnitt). Gleicher Datenstand -> gleiche Bytes (keine Uhrzeit, feste Reihenfolgen).

  uebersicht = dict(v=1, ...) mit, je wenn es Daten gibt:
    vers    Kachel "Posten gedeckt": po Posten, g gedeckt, ko Kosten des Rests (Kupfer, nur Posten mit Preis), op Posten ohne Preis
    raid    Kachel "Raid": r reicht fuer (x 10, ganzzahlig, nie unter 0), e Einheit (abend, woche, tag, stunde, run, runde), en knappstes Item
    termin  Kachel "Nächster Termin": t Tage bis dahin (0 heute), e Eintrag wie kalWoche (grobexport.kalender._eintrag, mit d), v 1 = vermutet;
            ohne Termin in sechs Wochen: dict(t=-1)
    prof    Profile der Versorgung (hoechstens MAX_PROFILE): [dict(n Name, d Deckung in %, r reicht x 10, e Einheit, en knappstes Item)]
    knapp   dict(f Posten unter dem Mindestbestand, po Posten, z [dict(i Item-ID, n Name, q Qualitaet, f fehlt, k kostet (Kupfer, fehlt ohne Preis))])
    radar   Markt-Radar (hoechstens karten.HOECHSTENS_RADAR): [dict(i, n, q, p Aenderung in ganzen %, w Wort-Schluessel einkauf/verkauf/
            eigenbedarf/lagerware, k 1 = Kaufseite (steigend ist ungünstig))]. Ohne ausgeblendete Items (S17, auswertung.radarwahl: auf
            der Seite oder im Spiel per Rechtsklick; was das Addon seit der letzten Quittung ausgeblendet hat, blendet es selbst aus)
    toepfe  "Gold dafür": ve Versorgung eingeplant, he Handel eingesetzt, hg Grenze Handel (Kupfer; hg fehlt ohne Grenze)
    leiste  "Fürs AH im Lager": ah Erloes, ahn Posten; "Für den Händler": hd Erloes, hdn Posten (wie karten._leiste)

Eintragen in handel\\grobexport\\__init__.py (MODULE) macht der Koordinator: MODULE = (..., "verlauf", "uebersicht").
"""

import datetime

MAX_PROFILE = 3                     # = PROFILE_MAX in Grob.lua (so viele Profile passen nebeneinander)
NAME = 40
EINHEIT = {"Abend": "abend", "Woche": "woche", "Tag": "tag", "Stunde": "stunde", "Run": "run", "Runde": "runde"}
WORT = {"Einkauf": "einkauf", "Verkauf": "verkauf", "Eigenbedarf": "eigenbedarf", "Lagerware": "lagerware"}
# Gemessen auf Robs Daten am 03.12.2026: rund 1,1 KB. Gedeckelt: 4 Profile, 3 knappe, 5 Radarzeilen, Namen <= 40 Zeichen.
BUDGET = {"uebersicht": 3000}


def _zahl(x):
    return int(round(x or 0))


def _nummer(x):
    from handel import addon_export as ae
    nr = x.get("item_id")
    if isinstance(nr, int) and not isinstance(nr, bool) and nr > 0:
        return nr
    s = x.get("schluessel") or x.get("item")
    return ae._nummer(str(s)) if s else None


def _name(x):
    from handel import addon_export as ae
    return ae._text(x.get("name"), NAME)


def _einheit(p):
    return EINHEIT.get(p.get("einheit") or "Abend", str(p.get("einheit") or "abend").lower()[:12])


def _reicht(p):
    r = p.get("reicht")
    return _zahl(max(0.0, float(r)) * 10) if isinstance(r, (int, float)) and not isinstance(r, bool) else None


def _versorgung(karten, stand):
    aus = {}
    posten = karten._posten(stand)
    if posten:
        fehlt = karten._fehlt(stand)
        mit = [x for x in fehlt if x.get("kosten_mindest") is not None]
        v = dict(po=len(posten), g=len(posten) - len(fehlt))
        if mit:
            v["ko"] = _zahl(sum(x["kosten_mindest"] for x in mit))
        if len(mit) < len(fehlt):
            v["op"] = len(fehlt) - len(mit)
        aus["vers"] = v
        knapp = sorted(fehlt, key=lambda x: ((x.get("bestand") or 0) / max(1, x.get("mindest") or 1), -(x.get("kosten_mindest") or 0), x.get("name") or ""))[:3]
        z = []
        for x in knapp:
            e = dict(i=_nummer(x) or 0, n=_name(x), f=_zahl((x.get("mindest") or 0) - (x.get("bestand") or 0)))
            if isinstance(x.get("qualitaet"), int):
                e["q"] = x["qualitaet"]
            if x.get("kosten_mindest") is not None:
                e["k"] = _zahl(x["kosten_mindest"])
            z.append(e)
        aus["knapp"] = dict(f=len(fehlt), po=len(posten), z=z)
    p = karten._raid_profil(stand)
    if p is not None:
        raid = dict(r=_reicht(p), e=_einheit(p))
        if p.get("engpass"):
            raid["en"] = _name(dict(name=p["engpass"]))
        aus["raid"] = raid
    prof = []
    for p in (stand or {}).get("profile") or ():
        if not isinstance(p, dict) or not isinstance(p.get("deckung"), (int, float)):
            continue
        e = dict(n=_name(dict(name=p.get("name") or str(p.get("kennung") or "").capitalize())), d=_zahl(p["deckung"] * 100), e=_einheit(p))
        if _reicht(p) is not None:
            e["r"] = _reicht(p)
        if p.get("engpass"):
            e["en"] = _name(dict(name=p["engpass"]))
        prof.append(e)
    if prof:
        aus["prof"] = prof[:MAX_PROFILE]
    return aus


def _termin(con, konfig, jetzt, karten, stand):
    from handel.auswertung import wochenplan
    from handel.grobexport import kalender
    st = stand if stand and stand.get("items") else None
    treffer = karten._feststehend(wochenplan.plan(con, konfig, jetzt, stand=st))
    if treffer is None:
        treffer = karten._feststehend(wochenplan.plan(con, konfig, jetzt, tage=42, stand=st, mit_mustern=False))
    if treffer is None:
        return dict(t=-1)
    tag, x = treffer
    n = (datetime.date.fromisoformat(tag["tag"]) - datetime.date.fromtimestamp(jetzt)).days
    e = kalender._eintrag(x, True)
    if e is None:                                  # Fristen der Raid-Wagen: nur der Titel (das Addon kennt seine Listen)
        from handel import addon_export as ae
        e = dict(h="kal", k=kalender._art(x), n=ae._text(x.get("titel"), kalender.TITEL), d=tag["tag"])
    e.setdefault("d", tag["tag"])
    t = dict(t=max(0, n), e=e)
    if x.get("sicherheit") != "bestätigt":
        t["v"] = 1
    return t


def _radar(con, konfig, jetzt, karten, stand, posten, liste):
    aus = []
    for x in karten._radar(con, konfig, jetzt, stand, posten, liste) or ():
        e = dict(i=_nummer(x) or 0, n=_name(x), p=_zahl(x["aenderung"] * 100), w=WORT.get(x.get("wort"), str(x.get("wort") or "").lower()[:12]),
                 k=1 if x.get("kauf") else 0)
        if isinstance(x.get("qualitaet"), int):
            e["q"] = x["qualitaet"]
        aus.append(e)
    return aus


def _toepfe(d):
    t = (d or {}).get("toepfe") or {}
    v, h = t.get("versorgung") or {}, t.get("handel") or {}
    if not v and not h:
        return None
    aus = dict(ve=_zahl(v.get("einsatz")), he=_zahl(h.get("einsatz")))
    if h.get("grenze") is not None:
        aus["hg"] = _zahl(h["grenze"])
    return aus


def _leiste(posten):
    rest_ah = [p for p in posten if p.get("aktion") == "ah" and p.get("markierung") not in ("behalten", "reserviert")]
    haendler = [p for p in posten if p.get("aktion") == "haendler" and p.get("markierung") not in ("behalten", "reserviert")]
    return dict(ah=_zahl(sum(p.get("netto_einstellung") or 0 for p in rest_ah)), ahn=len(rest_ah),
                hd=_zahl(sum(p.get("haendler") or 0 for p in haendler)), hdn=len(haendler))


def abschnitt(con, konfig, jetzt, kontext=None):
    """Der Abschnitt "uebersicht" (siehe Modulkopf) oder None, wenn kein Teil Daten hat. Jeder Teil in eigenem try."""
    from handel.auswertung import empfehlungen, versorgung
    from handel.fenster import karten
    kontext = kontext or {}
    aus = {}
    stand = None
    try:
        stand = versorgung.stand(con, konfig, jetzt)
        aus.update(_versorgung(karten, stand))
    except Exception:
        stand = None
    try:
        aus["termin"] = _termin(con, konfig, jetzt, karten, stand)
    except Exception:
        pass
    d = None
    try:
        d = empfehlungen.liste(con, konfig, jetzt)
        t = _toepfe(d)
        if t:
            aus["toepfe"] = t
    except Exception:
        d = None
    posten = kontext.get("posten")
    if posten is None:
        try:
            from handel.auswertung import lager
            _, posten = lager.lagerliste(con, konfig, jetzt)
        except Exception:
            posten = []
    try:
        r = _radar(con, konfig, jetzt, karten, stand, posten, (d or {}).get("empfehlungen"))
        if r:
            aus["radar"] = r
    except Exception:
        pass
    try:
        if kontext.get("markt") is not None and posten:
            aus["leiste"] = _leiste(posten)
    except Exception:
        pass
    if not aus:
        return None
    aus["v"] = 1
    return aus


def abschnitte(con, konfig, jetzt, kontext):
    a = abschnitt(con, konfig, jetzt, kontext)
    return {"uebersicht": a} if a else {}
