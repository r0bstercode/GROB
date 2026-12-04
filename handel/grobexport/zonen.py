"""GROB-Export (Luecken des Spielfensters, 03.12.2026, Teil F): "Je Zone" fuer Aktivitaeten > Runden im Spiel
(addon\\RobsHandel\\GrobAktivitaeten.lua), gerechnet wie die Seite (handel\\fenster\\aktivitaetenseiten._je_zone, rundenhistorie.auswertung
ueber alle Runden, ohne Filter). Beschrieben in doku\\Spielfenster-Exportfelder-2026-12-03.md.

  rundenZonen = dict(n Zahl aller Zeilen der Seite, z [hoechstens MAX_ZONEN Zeilen, hoechstes geschaetztes Gold je Stunde zuerst, Zeilen
                ohne je Stunde zuletzt: dict(a Taetigkeit (art wie runden.art), z Zone, n Runden, g gewertet, s aktive Zeit in Sekunden,
                m Muenzgold (Kupfer), w Beute geschaetzt (Kupfer), h geschaetzt je Stunde (Kupfer, fehlt unter der Mindestdauer),
                b 1 = beste Zone bisher dieser Taetigkeit)])
"""

BUDGET = {"rundenZonen": 1800}
MAX_ZONEN = 10
ZONE = 40


def abschnitte(con, konfig, jetzt, kontext):
    from handel import addon_export as ae
    from handel.auswertung import aktivitaet, rundenhistorie
    runden = (kontext or {}).get("runden")
    if runden is None:
        runden = aktivitaet.runden(con, konfig, jetzt)
    if not runden:
        return {}
    h = rundenhistorie.auswertung(con, konfig, jetzt, runden=runden)
    zonen = [z for z in h.get("zonen") or () if isinstance(z, dict)]
    if not zonen:
        return {}
    beste = h.get("beste_zone") or {}
    reihe = sorted(zonen, key=lambda z: (z.get("je_stunde_geschaetzt") is None, -(z.get("je_stunde_geschaetzt") or 0), str(z.get("art")), str(z.get("zone"))))
    aus = []
    for z in reihe[:MAX_ZONEN]:
        e = dict(a=ae._text(z.get("art"), 20), z=ae._text(z.get("zone") or "", ZONE), n=ae._zahl(z.get("runden")), g=ae._zahl(z.get("gewertet")),
                 s=ae._zahl(z.get("zeit_s")), m=ae._zahl(z.get("muenzen")), w=ae._zahl(z.get("wert")))
        if z.get("je_stunde_geschaetzt") is not None:
            e["h"] = ae._zahl(z["je_stunde_geschaetzt"])
        if beste.get(z.get("art")) and beste.get(z.get("art")) == z.get("zone"):
            e["b"] = 1
        aus.append(e)
    return {"rundenZonen": dict(n=len(zonen), z=aus)}
