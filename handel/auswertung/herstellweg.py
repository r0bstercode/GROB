"""Fertig kaufen oder selbst herstellen (S10, doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md Abschnitt 6f): EIN Vergleich fuer
Vorrat (Einkaufszettel, vorratskauf.zettel), Vorlagen und Handlisten (Vorratszeilen der Engine) und Wagen (empfehlungen._eigenbedarf).

Gerechnet wird nur mit dem, was es schon gibt: ziele.herstellen (Rezept eines eigenen Charakters, Zutaten aus dem freien, erreichbaren
Lager zuerst, bewertet mit dem entgangenen Verkaufserloes lager.bester_direkterloes, der Rest gekauft) mit den Preisstufen des
Einkaufszettels (kaufe: eigene Pruefung am AH, sonst das Orderbuch des juengsten Marktstands, sonst eine Schaetzung mit dem billigsten
Preis; der Haendler zaehlt wie in lager.einkauf). Fertigprodukt und Zutaten laufen ueber dieselben Stufen.

    herstellen = Zukauf der fehlenden Zutaten + entgangener Erloes der eigenen Zutaten + Herstellungen x herstellzeit_kupfer
    fertig     = Kauf des Fertigprodukts ueber dieselben Preisstufen (der Einkaufszettel gibt seine eigenen Kosten mit)

Ausgangsweg (basis): "herstellen", wenn der Katalog es so nennt (herkunft = "herstellen"), sonst "kaufen". Der andere Weg gilt nur,
wenn er um mindestens wechsel_anteil (vom teureren Weg) UND mindestens wechsel_kupfer billiger ist ([herstellen_oder_kaufen] in
einstellungen.toml): kleine Unterschiede kippen den Weg nicht hin und her. Ein von Hand eingestellter Weg einer Listenzeile
(liste_zeile.weg "kaufen" oder "herstellen") gilt immer. Ohne Rezept, das ein eigener Charakter kann: kaufen wie bisher (kein Vergleich).
Fehlt fuer eine Zutat das Angebot: kaufen. Ist das Fertigprodukt nicht zu haben: herstellen.

Texte (grund, kurz, fuer) in der geltenden Sprache (handel\\sprache.py). Nichts hier kauft oder stellt her.
"""

from . import lager, marktdaten, ziele
from ..sprache import t

WEGE = ("kaufen", "herstellen")
STANDARD = dict(wechsel_anteil=0.05, wechsel_kupfer=5000, herstellzeit_kupfer=0)


def werte(konfig):
    """Die Einstellungen [herstellen_oder_kaufen] mit ihren Standardwerten."""
    w = dict(STANDARD)
    try:
        w.update(konfig["herstellen_oder_kaufen"] or {})
    except (KeyError, TypeError, AttributeError):
        pass
    return w


def _geld(kupfer):
    from handel import geld
    return geld.text(kupfer)


def _nummer(schluessel):
    try:
        return int(str(schluessel)[2:].split("::")[0]) if str(schluessel).startswith("i:") else None
    except ValueError:
        return None


def stufen(con, schluessel, jetzt, m=None):
    """Preisstufen eines Items wie im Einkaufszettel: (zeilen [(preis, menge, eigene)] oder None, geprueft (Zeit) oder None).
    Eigene Pruefung am AH (lager.neuester_scan), sonst das Orderbuch des juengsten Marktstands (marktdaten.buch, nicht alt), sonst None."""
    scan = lager.neuester_scan(con, schluessel, jetzt)
    if scan:
        return scan["zeilen"], scan["zeit"]
    nr = _nummer(schluessel)
    if m is not None and nr:
        buch = marktdaten.buch(con, m, nr)
        if buch and not buch["alt"]:
            return [(z[0], z[1], 0) for z in buch["zeilen"]], buch["quellzeit"]
    return None, None


class Kaeufer:
    """kaufe(con, markt, item, menge, jetzt) fuer ziele.herstellen: lager.einkauf-artiges Ergebnis ueber die Preisstufen des
    Einkaufszettels (vorratskauf._Stufen), dazu preis (billigste Stufe), grenze (hoechster benutzter Stueckpreis) und geprueft."""

    def __init__(self, con, konfig):
        try:
            self.m = marktdaten.markt(con, konfig)
        except Exception:
            self.m = None

    def __call__(self, con, markt, item, menge, jetzt):
        from .vorratskauf import _Stufen
        mz = markt.zeile(item)
        zeilen, geprueft = stufen(con, item, jetzt, self.m)
        haendler, schaetz = mz.get("HE"), mz.get("min")
        aus = dict(menge=0, kupfer=0, rest=menge, quellen={}, geschaetzt=0, grenze=None, geprueft=geprueft)
        if menge <= 0 or (zeilen is None and not haendler and not schaetz):
            aus["wort"] = "keine Daten" if menge > 0 else "–"
            return aus
        st = _Stufen(zeilen, haendler, schaetz)
        aus["preis"] = st.stufen[0][0] if st.stufen else None
        x, k, letzter = st.nimm(menge)
        aus.update(menge=x, kupfer=k, rest=menge - x, grenze=letzter)
        if zeilen is None and not haendler:
            aus["geschaetzt"] = x
        aus["wort"] = ("kein Angebot" if aus["rest"] else ("geschätzt" if aus["geschaetzt"] else ("Händler" if zeilen is None else "gemessen")))
        return aus


def _zutaten(erg):
    """Die Zutaten der obersten Stufe, die gekauft oder aus dem Lager genommen werden: [dict(item, name, bedarf, eigen, fehlt, kupfer,
    grenze, geschaetzt, wert)] (wert: entgangener Erloes der eigenen Stueck)."""
    aus = []
    for x in erg.get("teile") or ():
        if x.get("weg") != "kaufen":
            continue
        k = x.get("kauf") or {}
        aus.append(dict(item=x["item"], name=x["name"], bedarf=x["bedarf"], eigen=x["eigen"], fehlt=x["fehlt"], kupfer=k.get("kupfer") or 0,
                        grenze=k.get("grenze"), geschaetzt=k.get("geschaetzt") or 0, geprueft=k.get("geprueft"), wert=x.get("alternativ") or 0))
    return aus


def fuer_text(stueck, name):
    """Wofuer eine Zutat gekauft wird: "für 29 × Heavy Runecloth Bandage"."""
    return t("für %d × %s", "for %d × %s") % (stueck, name)


def zutat_kurz(namen):
    """Stichwort ohne Stueckzahl fuer das Feld kurz einer Zutat: "Zutat für Heavy Runecloth Bandage"."""
    return t("Zutat für %s", "reagent for %s") % ", ".join(namen)


def verbrauche(verbraucht, v):
    """Traegt die Zutaten, die eine Herstell-Aufgabe (v["weg"] == "herstellen") aus dem eigenen Lager nimmt, in verbraucht ein."""
    if verbraucht is None or v.get("weg") != "herstellen":
        return
    for z in v.get("zutaten") or ():
        if z["eigen"]:
            verbraucht[z["item"]] = verbraucht.get(z["item"], 0) + z["eigen"]


def vergleiche(con, konfig, markt, item, stueck, jetzt, basis="kaufen", hand=None, besitzer="account", fertig_kupfer=None, kaeufer=None, verbraucht=None):
    """Der eine Vergleich fuer stueck x item. Gibt dict zurueck:
      weg          "kaufen" oder "herstellen"
      verglichen   True, wenn beide Wege gerechnet wurden (eigenes Rezept, Preise bekannt)
      hand         True, wenn ein von Hand eingestellter Weg gilt
      fertig       Kupfer fuer den Kauf des Fertigprodukts (None: nicht zu haben)
      herstellen   Kupfer fuer Zutaten (Zukauf + entgangener Erloes) + Herstellzeit (None: Zutat ohne Angebot oder kein Rezept)
      zukauf, wert, zeit, herstellungen, rezept (Name), zutaten (siehe _zutaten), stueck, name
      grund        ein Halbsatz zum Weg mit den Betraegen ("fertig billiger als herstellen (3g 21s gegen 3g 50s)"), leer ohne Vergleich
      kurz         ein Stichwort ohne Betraege fuer das Feld kurz ("fertig billiger"); beides in der geltenden Sprache
    fertig_kupfer: die Kosten des Fertigprodukts, wenn der Aufrufer sie schon gerechnet hat (Einkaufszettel); sonst ueber kaufe.
    verbraucht: {item: Stueck} des Laufs. Was fruehere Herstell-Aufgaben schon aus dem freien Lager nehmen, ist hier nicht mehr frei;
    gewinnt herstellen, kommen die eigenen Zutaten dieses Vergleichs dazu (verbrauche). Die Aufrufer gehen in fester Reihenfolge vor
    (Einkaufszettel in der Reihenfolge des Stands, danach die Listen nach Item), damit gleiche Daten dasselbe Ergebnis geben."""
    aus = _vergleiche(con, konfig, markt, item, stueck, jetzt, basis, hand, besitzer, fertig_kupfer, kaeufer, verbraucht)
    verbrauche(verbraucht, aus)
    return aus


def _vergleiche(con, konfig, markt, item, stueck, jetzt, basis, hand, besitzer, fertig_kupfer, kaeufer, verbraucht):
    w = werte(konfig)
    name = markt.zeile(item)["name"]
    aus = dict(weg=hand if hand in WEGE else ("herstellen" if basis == "herstellen" else "kaufen"), verglichen=False, hand=hand in WEGE,
               fertig=None, herstellen=None, zukauf=0, wert=0, zeit=0, herstellungen=0, rezept=None, zutaten=[], stueck=stueck, name=name,
               grund="", kurz="")
    if stueck <= 0:
        return aus
    r = ziele.eigenes_rezept(con, item)
    if r is None and hand != "herstellen":
        aus["weg"] = "kaufen" if hand not in WEGE else hand            # kein eigenes Rezept: kaufen wie bisher
        return aus
    kaeufer = kaeufer or Kaeufer(con, konfig)
    erg = ziele.herstellen(con, konfig, markt, item, stueck, jetzt, zauber=r["zauber"] if r else None, besitzer=besitzer, kaufe=kaeufer,
                           verbraucht=verbraucht)
    f = erg["fertig"]
    if fertig_kupfer is not None:
        aus["fertig"] = int(fertig_kupfer)
    elif f["rest"] == 0 and f["kupfer"] > 0:
        aus["fertig"] = int(f["kupfer"])
    aus.update(herstellungen=erg["herstellungen"], rezept=(erg["rezept"] or {}).get("name"), zutaten=_zutaten(erg), zukauf=erg["zukauf"], wert=erg["alternativ"])
    if erg["rezept"] is not None and erg["rezept"]["bekannt"] and erg["kosten"] is not None:
        aus["zeit"] = int(round(erg["herstellungen"] * float(w["herstellzeit_kupfer"] or 0)))
        aus["herstellen"] = int(erg["kosten"]) + aus["zeit"]
    fk, hk = aus["fertig"], aus["herstellen"]
    if hand in WEGE:
        aus["weg"] = hand
        aus["grund"] = t("Weg von Hand: %s", "route set by hand: %s") % (t("herstellen", "craft") if hand == "herstellen" else t("kaufen", "buy"))
        aus["kurz"] = t("Weg von Hand", "route set by hand")
        aus["verglichen"] = fk is not None and hk is not None
        return aus
    if hk is None:
        aus["weg"] = "kaufen"
        return aus
    aus["verglichen"] = fk is not None
    if fk is None:
        aus["weg"] = "herstellen"
        aus["grund"] = t("fertig nicht zu haben, herstellen kostet %s", "not available ready-made, crafting costs %s") % _geld(hk)
        aus["kurz"] = t("fertig nicht zu haben", "not available ready-made")
        return aus
    billiger = "herstellen" if hk < fk else "kaufen"
    if billiger != basis:
        teurer, guenstig = max(fk, hk), min(fk, hk)
        if teurer - guenstig < max(float(w["wechsel_kupfer"] or 0), float(w["wechsel_anteil"] or 0) * teurer):
            billiger = basis                                          # zu kleiner Unterschied: der Ausgangsweg bleibt
    aus["weg"] = billiger
    if billiger == "herstellen" and hk <= fk:
        aus["grund"] = t("herstellen billiger als fertig (%s gegen %s)", "crafting cheaper than ready-made (%s vs %s)") % (_geld(hk), _geld(fk))
        aus["kurz"] = t("herstellen billiger", "crafting cheaper")
    elif billiger == "herstellen":
        aus["grund"] = t("fertig spart zu wenig (fertig %s, herstellen %s)", "ready-made saves too little (ready-made %s, crafting %s)") % (_geld(fk), _geld(hk))
        aus["kurz"] = t("herstellen, kleiner Unterschied", "craft, small difference")
    elif fk <= hk:
        aus["grund"] = t("fertig billiger als herstellen (%s gegen %s)", "ready-made cheaper than crafting (%s vs %s)") % (_geld(fk), _geld(hk))
        aus["kurz"] = t("fertig billiger", "ready-made cheaper")
    else:
        aus["grund"] = t("herstellen spart zu wenig (herstellen %s, fertig %s)", "crafting saves too little (crafting %s, ready-made %s)") % (_geld(hk), _geld(fk))
        aus["kurz"] = t("kaufen, kleiner Unterschied", "buy, small difference")
    return aus


def herstell_satz(v):
    """Der Satz zu einer Herstell-Aufgabe: was herstellen kostet, woraus, und was fertig kaufen kostete."""
    eigen = [z for z in v["zutaten"] if z["eigen"]]
    fehlt = [z for z in v["zutaten"] if z["fehlt"]]
    teile = []
    if eigen:
        teile.append(t("aus dem Lager %s", "from stock %s") % ", ".join("%d %s" % (z["eigen"], z["name"]) for z in eigen))
    if fehlt:
        teile.append(t("kaufen %s", "buy %s") % ", ".join("%d %s" % (z["fehlt"], z["name"]) for z in fehlt))
    s = t("%d × %s herstellen", "craft %d × %s") % (v["stueck"], v["name"])
    if teile:
        s += " (" + "; ".join(teile) + ")"
    if v["grund"]:
        s += ": " + v["grund"]
    return s
