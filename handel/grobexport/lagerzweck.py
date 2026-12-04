"""GROB-Export (Luecken des Spielfensters, 03.12.2026, Teil C): Zweck und Handelbarkeit je Lager-Item fuer Lager > Bestand im Spiel
(addon\\RobsHandel\\GrobLager.lua). Gerechnet wie die Seite /lager (handel\\fenster\\lagerseiten.daten, _zweck): Bestand je Charakter
laut geltender Aufnahme (lagerwert.orte_alle), reserviert aus der Lagerliste (lagerwert.posten_wert), Festlegungen, Versorgung und
Raidzettel. Beschrieben in doku\\Spielfenster-Exportfelder-2026-12-03.md.

  lagerZweck = dict(e [Item-IDs Eigenbedarf], h [Item-IDs Handelsware], g [Item-IDs mit gebundenen Stueck]), je aufsteigend, leere
               Listen fehlen. Alles uebrige im Lager ist "unbekannt" (die Seite: Zweck unbekannt). Ein Item mit gebundenen und handelbaren
               Stueck steht in g und mit seinem handelbaren Teil in e oder h (die Seite zeigt dafuer zwei Zeilen). Varianten zaehlen mit
               ihrer Grund-ID; hat eine Variante Eigenbedarf, gilt das Item als Eigenbedarf.
Die Kategorie fehlt mit Absicht: Sie ist die Itemklasse des Spiels (TSM class_id = classID) und im Client ohne Datei bekannt
(C_Item.GetItemInfoInstant / GetItemInfoInstant, viertes Ergebnis).
"""

BUDGET = {"lagerZweck": 6000}


def _basis(item):
    teile = str(item).split("::")[0].split(":")
    return int(teile[1]) if len(teile) == 2 and teile[0] == "i" and teile[1].isdigit() else None


def abschnitte(con, konfig, jetzt, kontext):
    from handel.auswertung import lager, lagerwert, versorgung
    from handel.fenster import lagerseiten
    kontext = kontext or {}
    markt, posten = kontext.get("markt"), kontext.get("posten")
    if markt is None or posten is None:
        markt, posten = lager.lagerliste(con, konfig, jetzt)
    orte = lagerwert.orte_alle(con)
    fest = lager.festlegungen(con)
    vers = versorgung.reserviert(con, konfig)
    raid = lager.raid_bedarf(con)
    je_posten = {p["item"]: p for p in posten or ()}
    eigen, handel, gebunden = set(), set(), set()
    for item, handelbar in sorted(set(orte) | {(i, True) for i in je_posten}, key=lambda k: (k[0], not k[1])):
        nummer = _basis(item)
        if nummer is None:
            continue
        p = je_posten.get(item) if handelbar else None
        o = orte.get((item, handelbar)) or (dict(p["orte"]) if p else {})
        if not handelbar:
            if sum(o.values()) > 0:
                gebunden.add(nummer)
            continue
        m = markt.zeile(item) if markt is not None else {}
        w = lagerwert.posten_wert(handelbar, p, o, m)
        if w["menge"] <= 0:
            continue
        zweck, _ = lagerseiten._zweck(item, handelbar, w["reserviert"], fest, vers, raid, m)
        if zweck == "eigen":
            eigen.add(nummer)
        elif zweck == "handel":
            handel.add(nummer)
    handel -= eigen
    aus = {k: sorted(v) for k, v in (("e", eigen), ("h", handel), ("g", gebunden)) if v}
    return {"lagerZweck": aus} if aus else {}
