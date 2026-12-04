"""Der Kopf der Uebersicht (S1, S6, S7): Sammler-Status, Versionen, Lagerwert und die Tageswerte fuer den Graphen. Eine Quelle fuer
die Seite (fenster\\karten.py) und das Spiel (Abschnitt "kopf" in Daten.lua, addon_export; beschrieben in
doku\\Kopf-Abschnitt-Daten-2026-12-03.md). Hier wird nur gelesen.
"""

import datetime
import time

from . import VERSION

ZEITRAEUME = (7, 14, 30)          # umschaltbar auf der Uebersicht (?g=14) und im Spiel
KOPF_FASSUNG = 1                  # Fassung des Abschnitts "kopf" in Daten.lua (Feld v)


def gold_tage(con, jetzt, tage=7):
    """Gold aller Charaktere am Ende jedes der letzten `tage` Tage (heute: bisher), gerechnet wie der Tagesabschluss.
    Gibt ([(tagesbeginn, kupfer, datum)], Tage mit Bewegung) zurueck; Tage ohne bekannten Stand fehlen in der Liste."""
    from .auswertung import tagesabschluss
    heute = datetime.date.fromtimestamp(jetzt)
    grenzen = []
    for i in range(tage - 1, -1, -1):
        d = heute - datetime.timedelta(days=i)
        _, von, bis = tagesabschluss._grenzen(jetzt, d.isoformat())
        grenzen.append((d, von, bis))
    je = tagesabschluss.gold_je_tag(con, grenzen)
    punkte, mit = [], 0
    for d, von, _ in grenzen:
        g = je[d]
        if g["ende"] is None:
            continue
        if any(x["bewegt"] for x in g["je_charakter"]):
            mit += 1
        punkte.append((von, g["ende"], d))
    return punkte, mit


def lagerkennzahl(con, konfig, jetzt, lagerdaten=None):
    """Lagerwert jetzt mit der Aenderung seit gestern: dict(wert, frei, posten, preisstand, gestern (Kupfer oder None), aenderung
    (Kupfer oder None), reserviert, posten_res, in_auktion, posten_frei (wie lagerwert.summe)). None ohne Bestandsaufnahme.
    lagerdaten: (markt, posten) aus lager.lagerliste, wenn schon gerechnet."""
    from .auswertung import bestandswahl, lagerwert
    if bestandswahl.juengster_lagerstand(con) is None:
        return None
    s = lagerwert.berechne(con, konfig, jetzt, lagerdaten)
    g = lagerwert.gestern(con, jetzt)
    gestern = g["wert"] if g else None
    return dict(wert=s["wert"], frei=s["frei"], posten=s["posten"], preisstand=s["preisstand"], gestern=gestern,
                aenderung=(s["wert"] - gestern) if gestern is not None else None, reserviert=s.get("reserviert"), posten_res=s.get("posten_res"),
                in_auktion=s.get("in_auktion"), posten_frei=s.get("posten_frei"))


def handelsgold(daten):
    """Freies Handelsgold (kopf.hg in Daten.lua): Grenze des Topfs Handel minus das, was die Engine schon verplant hat.
    daten: Ergebnis von auswertung.empfehlungen.liste. dict(frei, grenze, verplant) in Kupfer oder None, wenn der Topf keine Grenze hat.
    Seit S20 (03.12.2026) zeigen weder die Uebersicht noch das Addon (GrobKopf.lua) diese Zahl; die Felder bleiben fuer aeltere Addons im Export."""
    h = ((daten or {}).get("toepfe") or {}).get("handel") or {}
    if h.get("grenze") is None:
        return None
    verplant = h.get("einsatz") or 0
    return dict(frei=max(0, h["grenze"] - verplant), grenze=h["grenze"], verplant=verplant)


def tageswerte(con, jetzt, tage=7, lager_heute=None, gold=None):
    """Je Tag der letzten `tage` Tage (heute zuletzt): dict(datum, von, gold, lager). gold und lager in Kupfer oder None.
    lager_heute: der live gerechnete Lagerwert (sonst der gespeicherte). gold: fertiges Ergebnis von gold_tage (sonst gerechnet)."""
    from .auswertung import lagerwert
    punkte, _ = gold if gold is not None else gold_tage(con, jetzt, tage)
    je_gold = {d: k for _, k, d in punkte}
    aus = []
    for d, w in lagerwert.verlauf(con, jetzt, tage, lager_heute):
        aus.append(dict(datum=d, von=int(time.mktime(d.timetuple())), gold=je_gold.get(d), lager=w))
    return aus


def versionen(konfig):
    """Programm- und Addon-Version (S6): dict(programm, addon (im Projekt, neu), installiert (im Spielordner), passt)."""
    from . import addon_installation
    v = addon_installation.versionen(konfig)
    return dict(programm=VERSION, addon=v["neu"], installiert=v["installiert"], passt=v["passt"])


def _z(x):
    return -1 if x is None else int(x)


def _handelsgold_export(con, konfig, jetzt, daten):
    """handelsgold fuer den Abschnitt; ohne fertige Engine-Liste wird sie hier gerechnet. Ein Fehler kostet nur diese Felder."""
    try:
        if daten is None:
            from .auswertung import empfehlungen
            daten = empfehlungen.liste(con, konfig, jetzt)
        return handelsgold(daten)
    except Exception:
        return None


def abschnitt(con, konfig, jetzt, lagerdaten=None, daten=None):
    """Der Abschnitt "kopf" fuer Daten.lua (Beschreibung: doku\\Kopf-Abschnitt-Daten-2026-12-03.md). Kompakt, nur Zahlen und kurze
    Texte; Tageswerte als zwei Listen ueber die laengste Spanne (30 Tage), aelteste zuerst, -1 = kein Wert.
    daten: Ergebnis von auswertung.empfehlungen.liste, wenn schon gerechnet (sonst rechnet _handelsgold_export sie)."""
    v = versionen(konfig)
    hg = _handelsgold_export(con, konfig, jetzt, daten) or {}
    lw = lagerkennzahl(con, konfig, jetzt, lagerdaten)
    lang = max(ZEITRAEUME)
    tage = tageswerte(con, jetzt, lang, lw["wert"] if lw else None)
    gold_heute = tage[-1]["gold"] if tage else None
    gold_gestern = tage[-2]["gold"] if len(tage) > 1 else None
    markt = lagerdaten[0] if lagerdaten else None
    preise = (markt.zeit.get("min") if markt is not None else None) or (lw or {}).get("preisstand")
    aus = dict(v=KOPF_FASSUNG, tool=VERSION, addon=v["addon"] or "", preise=_z(preise),
                lw=_z(lw["wert"] if lw else None), lwFrei=_z(lw["frei"] if lw else None), lwPosten=_z(lw["posten"] if lw else None),
                lwGestern=_z(lw["gestern"] if lw else None), lwD=_z(lw["aenderung"] if lw else None),
                # Kachel "Lagerwert" der Lagerseite (lagerwert.summe): reserviert (Kupfer) und Posten, in Auktionen (Kupfer), freie Posten
                lwRes=_z((lw or {}).get("reserviert")), lwResPosten=_z((lw or {}).get("posten_res")), lwAuktion=_z((lw or {}).get("in_auktion")),
                lwFreiPosten=_z((lw or {}).get("posten_frei")),
                gold=_z(gold_heute), goldGestern=_z(gold_gestern),
                hg=_z(hg.get("frei")), hgGrenze=_z(hg.get("grenze")), hgVerplant=_z(hg.get("verplant")),
                tage=dict(von=tage[0]["von"] if tage else 0, n=len(tage), z=list(ZEITRAEUME),
                          g=[_z(t["gold"]) for t in tage], l=[_z(t["lager"]) for t in tage]))
    neu = neue_fassung(con, konfig)
    if neu:
        aus.update(neu=neu)       # nur mit Hinweis: ohne ihn bleibt Daten.lua byte-gleich (Paritaet)
    return aus


def neue_fassung(con, konfig):
    """Die neuere Fassung, die die Update-Pruefung bei GitHub gefunden hat (z. B. "0.36.0"; Feld kopf.neu im Spiel), sonst None.
    Dieselbe Quelle wie der Hinweis auf der Seite (updatepruefung.hinweis). Ein Fehler kostet nur dieses Feld."""
    try:
        from . import updatepruefung
        h = updatepruefung.hinweis(con, konfig)
        f = (h or {}).get("fassung")
        return f if isinstance(f, str) and updatepruefung.als_tupel(f) is not None else None
    except Exception:
        return None
