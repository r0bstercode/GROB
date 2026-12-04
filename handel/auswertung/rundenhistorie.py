"""Runden als Historie: Was bringen Angeln, Bergbau und Dungeons je aktiver Stunde, je Tag, je Zone und im Vergleich?

Baut auf aktivitaet.runden auf. Dort erscheinen zusammengefuehrte Doppel (dieselbe Runde aus FishFry und aus dem Journal)
nicht; hier zaehlt deshalb jede Runde einmal. Laufende Runden (ohne Ende) stehen nicht in der Historie.

Zwei Groessen bleiben getrennt:
  realisiert   Muenzgold plus die Haendler- und AH-Erloese, die der Runde nach Stufe 2 des Journals zugeordnet sind (rundenerloes.py).
               Bis die Beute verkauft ist, waechst diese Zahl nachtraeglich.
  geschaetzt   Muenzgold plus Schaetzwert der Beute zum heutigen Preis (aktivitaet.wert). Kein ausgezahltes Gold.
"Je Stunde" teilt durch die aktive Zeit, jede Sekunde einmal gezaehlt. Runden unter aktivitaet.MIN_DAUER zaehlen dabei nicht:
Ihre Rate waere Zufall. Ein Median ueber die Runden und ein "am meisten" im Vergleich erscheinen erst ab MIN_RUNDEN gewerteten
Runden, eine beste Zone ab MIN_ZONE; darunter heisst es "zu wenig Runden".
"""

import statistics
import time

from . import aktivitaet

ARTEN = ("angeln", "bergbau", "dungeon")
MIN_RUNDEN = 3            # ab so vielen gewerteten Runden gilt ein Median oder ein Vergleich als Aussage
MIN_ZONE = 2              # ab so vielen gewerteten Runden wird eine Zone als beste genannt
FENSTER = (7, 30)         # Tage


def tag(t):
    return time.strftime("%Y-%m-%d", time.localtime(t))


def _gewertet(r):
    return bool(r["dauer_s"]) and r["dauer_s"] >= aktivitaet.MIN_DAUER


def _rate(r):
    """Geschaetztes Gold je Stunde einer Runde (Beute zum Schaetzwert plus Muenzen), oder None unter der Mindestdauer."""
    return int((r["wert"] + r["muenzen"]) * 3600 / r["dauer_s"]) if _gewertet(r) else None


def _real(r):
    """Realisiertes Gold einer Runde: Muenzen, Haendler und AH (aktivitaet.runden); fehlt das Feld, nur die Muenzen."""
    return r.get("realisiert", r["muenzen"])


def summe(runden):
    """Summen ueber eine Menge Runden: dict(runden, gewertet, zeit_s, muenzen, realisiert, wert, je_stunde_real, je_stunde_geschaetzt, median, zu_wenig).

    zeit_s zaehlt jede Sekunde einmal. Die Raten teilen nur die gewerteten Runden durch deren Zeit; ohne eine solche bleiben sie leer.
    median: Median des geschaetzten Golds je Stunde ueber die gewerteten Runden, leer unter MIN_RUNDEN (dann zu_wenig = True).
    """
    runden = list(runden)
    gewertet = [r for r in runden if _gewertet(r)]
    zeit = aktivitaet.einmal_gezaehlt([(r["beginn"], r["beginn"] + r["dauer_s"]) for r in runden if r["dauer_s"]])
    zeit_g = aktivitaet.einmal_gezaehlt([(r["beginn"], r["beginn"] + r["dauer_s"]) for r in gewertet])
    muenzen_g, wert_g, real_g = sum(r["muenzen"] for r in gewertet), sum(r["wert"] for r in gewertet), sum(_real(r) for r in gewertet)
    raten = [_rate(r) for r in gewertet]
    genug = len(gewertet) >= MIN_RUNDEN
    return dict(runden=len(runden), gewertet=len(gewertet), zeit_s=zeit, muenzen=sum(r["muenzen"] for r in runden), wert=sum(r["wert"] for r in runden),
                realisiert=sum(_real(r) for r in runden), je_stunde_real=int(real_g * 3600 / zeit_g) if zeit_g else None,
                je_stunde_geschaetzt=int((muenzen_g + wert_g) * 3600 / zeit_g) if zeit_g else None,
                median=int(statistics.median(raten)) if genug else None, zu_wenig=not genug)


def werte_aus(runden, jetzt):
    """Die ganze Historie aus einer Liste Runden (wie aktivitaet.runden sie liefert). Rein gerechnet, ohne Datenbank.

    Gibt dict(anzahl, laufend, erste, letzte, tage, je_art, zonen, beste_zone, vergleich) zurueck:
      tage        [dict(tag, art, + summe)], neuester Tag zuerst, je Tag in der Reihenfolge von ARTEN
      je_art      art -> dict(7: summe, 30: summe, "gesamt": summe)
      zonen       [dict(art, zone, + summe)], je Art nach geschaetztem Gold je Stunde
      beste_zone  art -> Zone mit dem hoechsten geschaetzten Gold je Stunde unter denen mit mindestens MIN_ZONE gewerteten Runden, sonst None
      vergleich   dict(geschaetzt, realisiert): je eine Liste dict(art, je_stunde, runden, zu_wenig), hoechste Rate zuerst, und
                  bester_geschaetzt / bester_realisiert: die Art an der Spitze, wenn sie und mindestens eine zweite genug Runden haben
    """
    fertig = [r for r in runden if not r["offen"] and r["beginn"]]
    arten = [a for a in ARTEN if any(r["art"] == a for r in fertig)] + sorted({r["art"] for r in fertig} - set(ARTEN))
    je_tag = {}
    for r in fertig:
        je_tag.setdefault((tag(r["beginn"]), r["art"]), []).append(r)
    tage = [dict(tag=t, art=a, **summe(rs)) for (t, a), rs in sorted(je_tag.items(), key=lambda x: (x[0][0], -(arten.index(x[0][1]))), reverse=True)]
    je_art, zonen, beste_zone = {}, [], {}
    for a in arten:
        eigene = [r for r in fertig if r["art"] == a]
        je_art[a] = {n: summe(r for r in eigene if r["beginn"] >= jetzt - n * 86400) for n in FENSTER}
        je_art[a]["gesamt"] = summe(eigene)
        je_zone = {}
        for r in eigene:
            je_zone.setdefault(r["zone"] or "unbekannt", []).append(r)
        zeilen = [dict(art=a, zone=z, **summe(rs)) for z, rs in je_zone.items()]
        zeilen.sort(key=lambda z: (-(z["je_stunde_geschaetzt"] if z["je_stunde_geschaetzt"] is not None else -1), z["zone"]))
        zonen += zeilen
        kandidaten = [z for z in zeilen if z["gewertet"] >= MIN_ZONE and z["je_stunde_geschaetzt"] is not None]
        beste_zone[a] = kandidaten[0]["zone"] if len(zeilen) > 1 and kandidaten else None
    vergleich = {}
    for name, feld in (("geschaetzt", "je_stunde_geschaetzt"), ("realisiert", "je_stunde_real")):
        liste = [dict(art=a, je_stunde=je_art[a]["gesamt"][feld], runden=je_art[a]["gesamt"]["gewertet"], zu_wenig=je_art[a]["gesamt"]["zu_wenig"])
                 for a in arten if je_art[a]["gesamt"][feld] is not None]
        liste.sort(key=lambda x: -x["je_stunde"])
        vergleich[name] = liste
        genug = [x for x in liste if not x["zu_wenig"]]
        vergleich["bester_" + name] = genug[0]["art"] if len(genug) >= 2 and genug[0] is liste[0] else None
    return dict(anzahl=len(fertig), laufend=sum(1 for r in runden if r["offen"]), erste=min((r["beginn"] for r in fertig), default=None),
                letzte=max((r["beginn"] for r in fertig), default=None), arten=arten, tage=tage, je_art=je_art, zonen=zonen, beste_zone=beste_zone, vergleich=vergleich)


def auswertung(con, konfig, jetzt, charakter="", art="", zone="", runden=None):
    """Die Historie aus der Datenbank, wahlweise auf Charakter, Taetigkeit oder Zone begrenzt."""
    runden = aktivitaet.runden(con, konfig, jetzt) if runden is None else runden
    runden = [r for r in runden if (not charakter or r["charakter"] == charakter) and (not art or r["art"] == art) and (not zone or r["zone"] == zone)]
    return werte_aus(runden, jetzt)


def letzte(con, konfig, jetzt, n=5, runden=None):
    """Die letzten n abgeschlossenen Runden, neueste zuerst, kompakt fuer das Addon: nur Zahlen und kurze Texte.
    je_stunde ist das geschaetzte Gold je Stunde (Beute plus Muenzen) und fehlt unter der Mindestdauer. kurz: True, wenn die Runde eine
    Kurzrunde ist, die die Anzeige standardmaessig ausblendet (aktivitaet.kurzrunde, S22); sie zaehlt trotzdem mit."""
    runden = aktivitaet.runden(con, konfig, jetzt) if runden is None else runden
    aus = []
    for r in sorted((r for r in runden if not r["offen"] and r["beginn"]), key=lambda r: -r["beginn"])[:n]:
        aus.append(dict(art=r["art"], zone=(r["zone"] or "")[:40], beginn=int(r["beginn"]), dauer=int(r["dauer_s"] or 0), wert=int(r["wert"]), muenzen=int(r["muenzen"]),
                        je_stunde=_rate(r), kurz=aktivitaet.kurzrunde(r)))
    return aus


def schnitt(con, konfig, jetzt, tage=7, runden=None):
    """Geschaetztes Gold je Stunde je Taetigkeit ueber die letzten Tage: art -> dict(je_stunde, runden). Nur Arten mit gewerteten Runden."""
    h = auswertung(con, konfig, jetzt, runden=runden)
    return {a: dict(je_stunde=d[tage]["je_stunde_geschaetzt"], runden=d[tage]["gewertet"]) for a, d in h["je_art"].items() if d[tage]["je_stunde_geschaetzt"] is not None}
