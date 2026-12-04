"""Bereich "Produktion" (UX5; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 3.1 und 4.2): eine Arbeitsansicht mit vier Reitern.

  Rezepte                 eine Tabelle fuer alle Rezepte (vorher /herstellen: eine Tabelle je Rezept). Zweck Handel: Kosten, Erloes nach
                          Abzug, Potenzial, Menge, fehlende Zutaten, Urteil in einem Wort. Zweck Eigenbedarf (Produkte aus versorgung.toml):
                          Herstellung gegen AH-Kauf je Stueck. Zutaten mit Preisen, Verkaufspreise und Gebuehren im Aufklappen.
  Chargen                 eine Zeile je Charge (vorher /chargen: eine Karte je Produkt mit Absaetzen); die Rechnung beim Anlegen und der
                          Ausgang im Aufklappen. Die Formulare bleiben: POST /charge und /charge_storno mit dem Sitzungsschluessel.
  Kaufen oder herstellen  je Verbrauchsgut die Wege nebeneinander, je Woche (vorher /beschaffung, Tabelle mit Saetzen); der Rechensatz
                          hinter der Kurzinfo, der Wert einer Stunde einmal im Kopf der Tabelle. Das Farm-Radar gehoert zu "Aktivitaeten".
  Rezept oder Beruf       Rezepte, die keiner deiner Charaktere kann: Ersparnis je Woche, Rezeptpreis, bezahlt nach Wochen; je Beruf eine
                          Kennzahl. Was nicht eingerechnet ist, steht einmal am Info-Zeichen der Ueberschrift.

Die Rechnungen kommen aus auswertung.lager, chargen und beschaffung; diese Seite rechnet nur, was fuer Zeilen und Filter noetig ist
(Urteilswort, Mindestverkaufspreis). Reiter und Filter gehen ueber die Adresse: /produktion?r=<reiter>&<filter>=<wert>.
Jeder Reiter steht fuer sich: Scheitert er, steht der Fehler im Protokoll und die Seite sagt es in einem Satz.
Wahl "nur Ordnung" (begruessung.zeigt): Rezepte zeigt dann von selbst den Zweck Eigenbedarf, ohne die Wahl "Handel" und ohne die
Kennzahlen "Lohnt" und "Mit gekauften Zutaten im Plus"; mit zweck=handel in der Adresse steht alles wie bisher da, mit Hinweis oben.
"""

import math
import sqlite3
from urllib.parse import urlencode

from .. import begruessung, protokoll
from ..auswertung import beschaffung, chargen, lager, rechnen
from . import bausteine as b, seiten
from .. import symbole
from .seiten import charge_balken, e, geld, kacheln, rahmen, uhr, zahl

NAV = "produktion"
PFAD = "/produktion"
REITER = (("rezepte", "Rezepte"), ("chargen", "Chargen"), ("wege", "Kaufen oder herstellen"), ("beruf", "Rezept oder Beruf"))
NEU_LADEN = 300                     # Sekunden; Chargen mit Formularen laden nie von selbst neu
MINDEST = (("", "alle"), ("0", "über 0"), ("1", "ab 1g"), ("5", "ab 5g"), ("20", "ab 20g"))
G = 10000
URTEIL_FARBE = {"lohnt": "t-gruen", "lohnt nicht": "leise", "zu klein": "leise", "Verkaufspreis prüfen": "t-gelb",
                "Herstellen": "t-gruen", "Kaufen": "", "Farmen": "t-gruen", "Herstellen lassen": "t-gruen", "offen": "leise"}
STAND_FARBE = {"offen": "t-gelb", "teilweise verkauft": "t-gelb", "verkauft": "t-gruen", "storniert": "leise"}
WEG_SPALTEN = (("kaufen", "Kaufen"), ("herstellen", "Herstellen"), ("herstellen lassen", "Herstellen lassen"), ("farmen", "Farmen"))
WEG_WORT = {"kaufen": "Kaufen", "herstellen": "Herstellen", "herstellen lassen": "Herstellen lassen", "farmen": "Farmen", "offen": "offen"}
HUERDE = ("„lohnt“ heißt: Potenzial mindestens 1 g und 10 % der Kosten, regionale Verkaufsquote mindestens 25 % und mindestens ein Verkauf "
          "je Tag in der Region. Nicht geprüft wird, ob das Rezept eine besondere Schmiede braucht.")


# ---------------------------------------------------------------------------
# Kleine Hilfen
# ---------------------------------------------------------------------------

def _zahlwert(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _komma(x, stellen=1):
    if not _zahlwert(x):
        return "–"
    if float(x).is_integer() or abs(x) >= 100:
        return zahl(int(round(x)))
    return ("%.*f" % (stellen, x)).replace(".", ",")


def _prozent(x):
    return "–" if not _zahlwert(x) else "%.0f %%" % (x * 100)


def _minuten(m):
    if not _zahlwert(m):
        return "–"
    if m < 90:
        return "%d Min." % max(1, round(m))
    return "%s Std." % ("%.1f" % (m / 60)).replace(".", ",").replace(",0", "")


def _buchungen(n):
    return "%s %s" % (zahl(n), "Buchung" if n == 1 else "Buchungen")


def _person(charakter):
    """'Tom--00B1C2D3' -> 'Tom' (die Rezeptdatei kennt nur Name und Kennung)."""
    return str(charakter or "").split("-")[0] or "?"


def _orte(orte):
    """Lagerorte als Text: 'Tom Eiche: Bank 20 · Lager Dienst: Post 1'."""
    namen = {"tasche": "Taschen", "bank": "Bank", "post": "Post"}
    return " · ".join("%s: %s %s" % (c.split("-")[0], namen.get(o, o), zahl(n)) for (c, o), n in sorted((orte or {}).items()))


def _adresse(reiter, q, **neu):
    """Adresse dieses Bereichs mit dem Reiter und den Filtern aus q, ueberschrieben durch neu (None oder '' entfernt)."""
    werte = {k: v for k, v in (q or {}).items() if k not in ("r", "m")}
    werte.update(neu)
    teile = [("r", reiter)] if reiter != REITER[0][0] else []
    teile += [(k, v) for k, v in sorted(werte.items()) if v not in (None, "")]
    return PFAD + ("?" + urlencode(teile) if teile else "")


def _wort(text, farbe=""):
    return b.Html("<span class='%s'>%s</span>" % (e(farbe), e(text))) if farbe else b.html(text)


def _urteil(wort, grund):
    """Urteil einer Zeile; ist es eine Aktion (Kaufen, Herstellen, Farmen), steht ihr Symbol davor (S13, wie GrobProduktion.lua)."""
    begriff = symbole.nach_wort(wort, ("aktion",))
    return (b.Html("%s%s%s" % (b.symbol(begriff) if begriff else "", _wort(wort, URTEIL_FARBE.get(wort, "")), b.info(grund) if grund else "")), wort)


def _fakten(paare):
    """Eine Liste Name: Wert im Aufklappen (dl). Werte sind Html oder Text."""
    return b.Html("<dl>%s</dl>" % "".join("<dt>%s</dt><dd>%s</dd>" % (e(n), w if isinstance(w, b.Html) else e(w)) for n, w in paare if w not in (None, "")))


def _liste(saetze):
    saetze = [s for s in saetze if s]
    return b.Html("<ul>%s</ul>" % "".join("<li>%s</li>" % (s if isinstance(s, b.Html) else e(s)) for s in saetze)) if saetze else b.Html("")


def _teil(name, f, *args):
    try:
        return f(*args)
    except Exception:
        protokoll.fehler("Produktion: Reiter '%s' nicht gebaut" % name)
        return b.leer("%s lässt sich gerade nicht berechnen; Einzelheiten stehen in daten\\protokoll.log." % name)


def _abschnitt(titel, inhalt, erklaerung=None):
    return "<section class='block'><h2>%s%s</h2>%s</section>" % (e(titel), b.info(erklaerung) if erklaerung else "", inhalt)


# ---------------------------------------------------------------------------
# Reiter "Rezepte"
# ---------------------------------------------------------------------------

def _beruf_name(beruf):
    return beschaffung.beruf_name(beruf)


def _mindestpreis(kosten, verloren, stueck):
    """Ab diesem Preis je Stueck bleibt nach 5 % Provision und den erwarteten verlorenen Gebuehren mehr als die Kosten (break-even)."""
    if not _zahlwert(kosten) or not stueck:
        return None
    return int(math.ceil((kosten + (verloren or 0)) / 0.95 / stueck))


def _handel_urteil(z):
    """Ein Wort und ein Satz fuer den Zweck Handel."""
    prod = z["prod"]
    if z["netto"] is None:
        return "Verkaufspreis prüfen", "Für das Produkt fehlt ein Preis oder die Verkaufsquote in der Preisdatei; erst am AH nachsehen."
    if z["potenzial"] is None:
        return None, "Kein Preis für %s: Das Potenzial ist offen." % ", ".join(z["unbekannt"])
    kosten = z["kosten"] or 0
    if z["potenzial"] <= 0:
        return "lohnt nicht", "Das Produkt brächte nach Provision und Gebühren %s, die Zutaten kosten %s." % (geld(z["netto"]), geld(kosten))
    if z["potenzial"] < max(lager.S2_MIN_VORTEIL, kosten // 10):
        return "zu klein", "Nur %s mehr als die Zutaten; gezeigt wird „lohnt“ ab 1 g und 10 %% der Kosten (%s)." % (
            geld(z["potenzial"]), geld(max(lager.S2_MIN_VORTEIL, kosten // 10)))
    if (prod["vq"] or 0) < lager.S2_MIN_VQ or (prod["vpt"] or 0) < lager.S2_MIN_VPT:
        return "lohnt nicht", "Verkauft sich zu selten: regionale Quote %s, %s Stück je Tag (nötig: 25 %% und 1 je Tag)." % (
            _prozent(prod["vq"]), _komma(prod["vpt"]))
    if prod["min"] and z["ab_preis"] and prod["min"] < z["ab_preis"]:
        return "Verkaufspreis prüfen", "Das billigste Angebot heute (%s) liegt unter dem Preis, ab dem sich das Herstellen lohnt (%s je Stück)." % (
            geld(prod["min"]), geld(z["ab_preis"]))
    return "lohnt", "%s mehr als die Zutaten, nach Provision und erwarteten Gebühren." % geld(z["potenzial"])


def _beleg_kosten(z):
    """Belegwort der Kosten: gemessen (alles geprueft, Haendler oder eigener Bestand), geschaetzt (Mindestpreis der Preisdatei), keine Daten."""
    if z["potenzial"] is None and z["netto"] is not None:
        return b.beleg("keine Daten", "Kein Preis für %s." % ", ".join(z["unbekannt"]))
    if z["netto"] is None:
        return b.beleg("keine Daten", "Kein Verkaufspreis in der Preisdatei.")
    if z["geschaetzt"]:
        return b.beleg("geschätzt", "%s Stück der Zutaten mit dem Mindestpreis der Preisdatei: Das Orderbuch ist nicht geprüft." % zahl(z["geschaetzt"]))
    return b.beleg("gemessen", "Zutaten aus dem eigenen Lager, vom Händler oder aus einer Prüfung am AH; der Erlös ist ein Modellwert zum Normalpreis.")


def rezepte_daten(con, konfig, jetzt, markt=None, mit_unbekannten=False, berufe_auswahl=None):
    """Alle Rezepte als Zeilen fuer den Reiter. Bekannte Rezepte (rezept) rechnet chargen.plan: so viele Herstellungen, wie das freie
    Lager hergibt, sonst eine; eigene Zutaten zu dem, was sie sonst brächten, der Rest zum Kaufpreis. Unbekannte Rezepte (rezept_alle)
    nur mit mit_unbekannten, dann eine Herstellung mit gekauften Zutaten, und nur fuer die Berufe in berufe_auswahl (Kennungen)."""
    markt = markt or lager.Markt(con, konfig)
    frei = lager.freier_bestand(con, konfig)
    realm = konfig["markt"]["tsm_realm"]
    kann = {}
    for z in con.execute("SELECT zauber, charakter FROM rezept_kann ORDER BY charakter"):
        kann.setdefault(z[0], []).append(z[1])
    try:
        zukauf = {x["zauber"]: x for x in lager.herstellen_mit_zukauf(con, konfig, markt, jetzt)}
    except Exception:
        protokoll.fehler("Produktion: Rechnung mit gekauften Zutaten")
        zukauf = {}
    try:
        from ..auswertung import versorgung
        katalog = {i["schluessel"]: i for i in versorgung.stand(con, konfig, jetzt, markt).get("items") or () if i.get("schluessel")}
    except Exception:
        katalog = {}
    absatz = {}
    zeilen = []
    for r in con.execute("SELECT zauber, beruf, name, produkt, ausbeute FROM rezept WHERE produkt IS NOT NULL ORDER BY name").fetchall():
        mal = chargen.moeglich(con, r["zauber"], frei, markt)
        p = chargen.plan(con, konfig, markt, r["zauber"], max(1, mal), jetzt, frei)
        if p is None:
            continue
        prod = markt.zeile(r["produkt"])
        if r["produkt"] not in absatz:
            absatz[r["produkt"]] = chargen._absatz(con, realm, r["produkt"])
        kosten = None if p["unbekannt"] else p["alternativ"] + p["zukauf"]
        z = dict(bekannt=True, zauber=r["zauber"], beruf=beschaffung._beruf(r["beruf"]), rezept=r["name"], produkt=r["produkt"], prod=prod,
                 charaktere=kann.get(r["zauber"], []), mal=max(1, mal), aus_lager=mal, stueck=p["stueck"], kosten=kosten, netto=p["netto"],
                 potenzial=p["vorteil"], fehlt=p.get("fehlt_am_ah", 0), unbekannt=p["unbekannt"], geschaetzt=p["geschaetzt"], verloren=p.get("verloren"),
                 gebuehr=p["gebuehr"], plan=p, zukauf=zukauf.get(r["zauber"]), absatz=absatz[r["produkt"]], katalog=katalog.get(r["produkt"]))
        z["ab_preis"] = _mindestpreis(kosten, z["verloren"], p["stueck"]) if p["netto"] is not None else None
        zeilen.append(z)
    if mit_unbekannten:
        bekannt = {z["zauber"] for z in zeilen}
        try:
            alle = con.execute("SELECT zauber, beruf, name, produkt, ausbeute, fertigkeit FROM rezept_alle WHERE produkt IS NOT NULL ORDER BY name").fetchall()
        except sqlite3.OperationalError:
            alle = []
        for r in alle:
            beruf = beschaffung._beruf(r["beruf"])
            if r["zauber"] in bekannt or (berufe_auswahl is not None and beruf not in berufe_auswahl):
                continue
            zeilen.append(_unbekanntes_rezept(con, markt, frei, jetzt, r, beruf, katalog))
    return zeilen


def _unbekanntes_rezept(con, markt, frei, jetzt, r, beruf, katalog):
    """Ein Rezept, das keiner deiner Charaktere kann: eine Herstellung, alle Zutaten gekauft."""
    prod = markt.zeile(r["produkt"])
    stueck = r["ausbeute"] or 1
    teile, kosten, geschaetzt, unbekannt, fehlt = [], 0, 0, [], 0
    for zt in beschaffung._zutaten_alle(con, r["zauber"]):
        mz = markt.zeile(zt["item"])
        scan = lager.neuester_scan(con, zt["item"], jetzt)
        k = lager.einkauf(zt["menge"], mz["HE"], scan["zeilen"] if scan else None, mz["min"])
        if k["rest"]:
            unbekannt.append(mz["name"])
        kosten += k["kupfer"]
        geschaetzt += k["geschaetzt"]
        if frei.get(zt["item"], {}).get("menge", 0) < zt["menge"] and not mz["HE"]:
            fehlt += 1
        teile.append(dict(item=zt["item"], name=mz["name"], bedarf=zt["menge"], eigen=0, fehlt=zt["menge"], orte=frei.get(zt["item"], {}).get("orte", {}),
                          alternativ=0, alternativ_weg="", kauf=k, vorstufe=None))
    netto = verloren = gebuehr = None
    if prod["N"] and prod["vq"] is not None:
        netto, gebuehr, verloren = rechnen.erwartetes_netto(stueck, prod["N"] * rechnen.S_MITTEL, prod["vq"], prod["H"], 24)
    kosten = None if unbekannt else kosten
    potenzial = (netto - kosten) if netto is not None and kosten is not None else None
    z = dict(bekannt=False, zauber=r["zauber"], beruf=beruf, rezept=r["name"], produkt=r["produkt"], prod=prod, charaktere=[], mal=1, aus_lager=0,
             stueck=stueck, kosten=kosten, netto=netto, potenzial=potenzial, fehlt=fehlt, unbekannt=unbekannt, geschaetzt=geschaetzt, verloren=verloren,
             gebuehr=gebuehr, plan=dict(teile=teile, normal=prod["N"]), zukauf=None, absatz=None, katalog=katalog.get(r["produkt"]),
             fertigkeit=r["fertigkeit"])
    z["ab_preis"] = _mindestpreis(kosten, verloren, stueck) if netto is not None else None
    return z


def _zutaten_tabelle(konfig, markt, teile):
    """Die Zutaten einer Rechnung: Bedarf, frei im Lager, was das sonst braechte, Fehlmenge, Zukauf, woher."""
    zeilen = []
    for t in teile:
        k = t.get("kauf")
        if k is None:
            kauf, woher = None, _orte(t["orte"]) or "eigenes Lager"
        elif k["rest"] > 0:
            kauf, woher = b.Html("<span class='t-rot'>kein Preis für %s Stück</span>" % zahl(k["rest"])), lager.quellen_text(k["quellen"]) if k["quellen"] else "unbekannt"
        else:
            kauf = (b.Html(e(geld(k["kupfer"])) + (" " + b.beleg("geschätzt") if k["geschaetzt"] else "")), k["kupfer"])
            woher = lager.quellen_text(k["quellen"])
            if t["eigen"]:
                woher = (_orte(t["orte"]) + " · " if t["orte"] else "") + woher
        zeilen.append(b.zeile(b.item(konfig, t["item"], t["name"], markt=markt), t["bedarf"], t["eigen"],
                              (b.Html("%s %s" % (e(geld(t["alternativ"])), e(t["alternativ_weg"]))), t["alternativ"]) if t["eigen"] else None,
                              t["fehlt"], kauf, woher))
        v = t.get("vorstufe")
        if v:
            zeilen.append(b.zeile("davon selbst hergestellt", v["menge"], None, (v["alternativ"], v["alternativ"]), None, None,
                                  "„%s“ %d-mal aus %s" % (v["rezept"], v["herstellungen"], ", ".join(
                                      "%s × %s (%s)" % (zahl(n), name, _orte(orte) or "–") for _, name, n, _, orte in v["zutaten"]))))
    return b.tabelle([("Zutat", "item"), ("Bedarf", "zahl"), ("frei im Lager", "zahl"), ("sonst verkauft", "geld"), ("fehlt", "zahl"),
                      ("Zukauf", "geld"), ("Woher", "text")], zeilen, leer_text="Keine Zutaten bekannt.")


def _rezept_detail(konfig, markt, z):
    prod, a = z["prod"], z["absatz"]
    t = [_zutaten_tabelle(konfig, markt, z["plan"]["teile"])]
    verkauf = [("Herstellungen", "%s × „%s“ = %s Stück%s" % (zahl(z["mal"]), z["rezept"], zahl(z["stueck"]),
                                                            "" if z["aus_lager"] else (" (aus dem Lager geht keine; gerechnet für eine)" if z["bekannt"] else " (eine, Rezept unbekannt)"))),
               ("Erlös nach Abzug", "%s: Menge × 0,95 × Normalpreis %s, minus 5 %% Provision, minus erwartete verlorene Gebühren %s" % (
                   geld(z["netto"]), geld(prod["N"]), geld(z["verloren"])) if z["netto"] is not None else "kein Preis in der Preisdatei"),
               ("Einstellgebühr", ("%s, kommt beim Verkauf zurück" % geld(z["gebuehr"])) if z["gebuehr"] is not None else None),
               ("Angebot heute", ("%s je Stück (Mindestpreis der Preisdatei), aktueller Wert %s" % (geld(prod["min"]), geld(prod["akt"]))) if prod["min"] else "zurzeit kein Angebot im AH"),
               ("Eigene Verkäufe", ("Mitte %s je Stück, zuletzt %s; %s Stück in %s" % (geld(a["median_preis"]), geld(a["letzter_preis"]), zahl(a["stueck"]), _buchungen(a["buchungen"])))
                if a and a["stueck"] else "noch nie selbst am AH verkauft"),
               ("Verkauf lohnt ab", ("%s je Stück" % geld(z["ab_preis"])) if z["ab_preis"] else None),
               ("Absatz Region", "Quote %s · %s Stück je Tag" % (_prozent(prod["vq"]), _komma(prod["vpt"]))),
               ("Rezept", "%s · %s" % (_beruf_name(z["beruf"]), ", ".join(sorted({_person(c) for c in z["charaktere"]})) or
                                     ("kann keiner deiner Charaktere" + ((", ab Fertigkeit %d" % z["fertigkeit"]) if z.get("fertigkeit") else ""))))]
    k = z.get("zukauf")
    if k:
        verkauf.append(("Alles gekauft", "Zutaten %s, Marge %s (%s), Hürde %s; nur Auskunft, keine Empfehlung" % (
            geld(k["kosten"]), geld(k["marge"]), _prozent(k["anteil"]), "erfüllt" if k["erfuellt"] else "nicht erfüllt")))
    if z["katalog"]:
        kp = z["katalog"].get("preis")
        verkauf.append(("Eigenbedarf", "%s je Woche laut versorgung.toml; am AH kostet ein Stück %s" % (_komma(z["katalog"].get("je_woche")), geld(kp) if kp is not None else "–")))
    t.append(_fakten(verkauf))
    from .listenseiten import plus_link
    t.append("<p>%s</p>" % plus_link(z["produkt"], z["stueck"]))
    return b.Html("".join(t))


def _filter_rezepte(zeilen, q, standard="handel"):
    """(zweck, Zeilen nach den Filtern). zweck aus der Adresse (eigen, handel), sonst standard."""
    zweck = q.get("zweck") if q.get("zweck") in ("eigen", "handel") else standard
    beruf, char = q.get("beruf") or "", q.get("char") or ""
    aus = []
    for z in zeilen:
        if beruf and z["beruf"] != beruf:
            continue
        if char and char not in z["charaktere"]:
            continue
        if q.get("herstellbar") == "1" and (z["fehlt"] or z["unbekannt"]):
            continue
        if zweck == "eigen" and not z["katalog"]:
            continue
        if zweck == "handel" and q.get("min") not in (None, ""):
            try:
                grenze = float(q["min"]) * G
            except ValueError:
                grenze = None
            if grenze is not None:
                pot = z["potenzial"]
                if pot is None or (pot <= 0 if grenze <= 0 else pot < grenze):
                    continue
        aus.append(z)
    return zweck, aus


def _rezepte_zeilen_handel(konfig, markt, liste):
    zeilen = []
    for z in liste:
        wort, grund = _handel_urteil(z)
        urteil = _urteil(wort, grund) if wort else (b.Html(b.beleg("keine Daten", grund)), "")
        zeilen.append(b.zeile(b.item(konfig, z["produkt"], z["prod"]["name"], z["prod"]["qualitaet"], z["prod"]["textur"]), z["kosten"], z["netto"],
                              z["potenzial"], z["stueck"], z["fehlt"], urteil, _beleg_kosten(z), detail=_rezept_detail(konfig, markt, z), leise=not z["bekannt"]))
    return zeilen


def _rezepte_zeilen_eigen(konfig, markt, liste):
    zeilen = []
    for z in liste:
        kp = z["katalog"].get("preis")
        herstellung = int(round(z["kosten"] / z["stueck"])) if z["kosten"] is not None and z["stueck"] else None
        ersparnis = kp - herstellung if kp is not None and herstellung is not None else None
        if herstellung is None:
            aktion = (b.Html(b.beleg("keine Daten", "Kein Preis für %s." % ", ".join(z["unbekannt"]))), "")
        elif kp is None:
            aktion = _urteil("Herstellen", "Fertig zu kaufen gibt es das nicht (gebunden oder zurzeit nicht im AH).")
        elif ersparnis > 0:
            aktion = _urteil("Herstellen", "Selbst herstellen spart %s je Stück gegenüber dem Kauf am AH." % geld(ersparnis))
        else:
            aktion = _urteil("Kaufen", "Am AH kostet es %s je Stück weniger, als die Zutaten sonst bringen oder kosten." % geld(-ersparnis))
        ah = (b.Html(b.beleg("gebunden" if z["katalog"].get("gebunden") else "keine Daten")), None) if kp is None else kp
        zeilen.append(b.zeile(b.item(konfig, z["produkt"], z["prod"]["name"], z["prod"]["qualitaet"], z["prod"]["textur"]), herstellung, ah, ersparnis, aktion,
                              _beleg_kosten(z), detail=_rezept_detail(konfig, markt, z), leise=not z["bekannt"]))
    return zeilen


def _reiter_rezepte(con, konfig, jetzt, token, q, handel=True):
    """Reiter Rezepte. handel=False (Wahl "nur Ordnung"): Voreinstellung Eigenbedarf, ohne den Handelsteil (siehe oben)."""
    markt = lager.Markt(con, konfig)
    n_bekannt = con.execute("SELECT COUNT(*) FROM rezept").fetchone()[0]
    eigene_berufe = sorted({beschaffung._beruf(z[0]) for z in con.execute("SELECT DISTINCT beruf FROM rezept")})
    mit_unbekannten = q.get("bekannt") == "0"
    auswahl = {q["beruf"]} if q.get("beruf") else set(eigene_berufe)
    zeilen = rezepte_daten(con, konfig, jetzt, markt, mit_unbekannten, auswahl)
    bekannte = [z for z in zeilen if z["bekannt"]]
    zweck, liste = _filter_rezepte(zeilen, q, "handel" if handel else "eigen")
    mit_handel = handel or zweck == "handel"                 # direkt aufgerufen: wie bisher, mit Hinweis
    # ---- Kennzahlen (wie bisher auf /herstellen) ----
    aus_lager = [z for z in bekannte if z["aus_lager"] and not z["fehlt"] and not z["unbekannt"]]
    lohnt = [z for z in bekannte if _handel_urteil(z)[0] == "lohnt"]
    zukauf = [z["zukauf"] for z in bekannte if z["zukauf"]]
    plus = [x for x in zukauf if x["marge"] > 0]
    t = [seiten.ausgeblendet_hinweis()] if not handel and zweck == "handel" else []
    t.append(kacheln([
        ("Rezepte bekannt", zahl(n_bekannt), "deiner Charaktere, laut FojjiCore", "", "taetigkeit_herstellen"),      # Symbol wie GrobProduktion.lua
        ("Aus dem Lager herstellbar", zahl(len(aus_lager)), "alle Zutaten liegen frei im Lager")] + ([
        ("Lohnt", zahl(len(lohnt)), ("zusammen %s Potenzial" % geld(sum(z["potenzial"] for z in lohnt), "kurz")) if lohnt else "nach der Regel bei keinem", "gruen" if lohnt else ""),
        ("Mit gekauften Zutaten im Plus", "%s von %s" % (zahl(len(plus)), zahl(len(zukauf))), "nur Auskunft, keine Empfehlung", "gelb")] if mit_handel else [])))
    # ---- Filter ----
    berufe = sorted({z["beruf"] for z in zeilen} | set(eigene_berufe) | ({q["beruf"]} if q.get("beruf") else set()), key=_beruf_name)
    chars = sorted({c for z in bekannte for c in z["charaktere"]})
    namen = {}
    for c in chars:
        namen[c] = _person(c)
    doppelt = {n for n in namen.values() if list(namen.values()).count(n) > 1}
    for c in chars:
        if namen[c] in doppelt:
            namen[c] = "%s (%s)" % (namen[c], c.split("-")[-1][:4])
    gruppen = [("Zweck", ([("Handel", _adresse("rezepte", q, zweck=None if handel else "handel", min=q.get("min")), zweck == "handel")] if mit_handel else [])
                + [("Eigenbedarf", _adresse("rezepte", q, zweck="eigen" if handel else None, min=None), zweck == "eigen")]),
               ("Beruf", [("alle", _adresse("rezepte", q, beruf=None), not q.get("beruf"))] +
                [(b.beruf(konfig, k, _beruf_name(k)), _adresse("rezepte", q, beruf=k), q.get("beruf") == k) for k in berufe]),
               ("Charakter", [("alle", _adresse("rezepte", q, char=None), not q.get("char"))] +
                [(namen[c], _adresse("rezepte", q, char=c), q.get("char") == c) for c in chars]),
               ("Rezepte", [("bekannte", _adresse("rezepte", q, bekannt=None), not mit_unbekannten),
                            ("auch unbekannte", _adresse("rezepte", q, bekannt="0"), mit_unbekannten)]),
               ("Zutaten", [("alle", _adresse("rezepte", q, herstellbar=None), q.get("herstellbar") != "1"),
                            ("nur Herstellbares", _adresse("rezepte", q, herstellbar="1"), q.get("herstellbar") == "1")])]
    if zweck == "handel":
        gruppen.append(("Potenzial", [(text, _adresse("rezepte", q, min=wert or None), (q.get("min") or "") == wert) for wert, text in MINDEST]))
    t.append(b.filterleiste(gruppen))
    stand = b.datenstand("Marktstand", markt.zeit.get("min"), jetzt)
    if not n_bekannt and not mit_unbekannten:
        t.append(b.leer("Noch keine Rezepte gelesen (FojjiCore.lua): Öffne im Spiel einmal das Berufsfenster und lade die Oberfläche neu."))
        return "".join(t)
    unbekannt_hinweis = (" Graue Zeilen: Rezepte, die keiner deiner Charaktere kann, gerechnet mit gekauften Zutaten für eine Herstellung." if mit_unbekannten else "")
    if zweck == "handel":
        liste = sorted(liste, key=lambda z: (not z["bekannt"], z["potenzial"] is None, -(z["potenzial"] or 0), z["prod"]["name"]))
        t.append(b.tabelle(
            [b.spalte("Produkt", "item"),
             b.spalte("Kosten", "geld", "Eigene Zutaten zu dem, was sie sonst brächten (AH oder Händler), fehlende zum Kaufpreis: Händler, geprüftes Orderbuch "
                                        "oder Mindestpreis der Preisdatei."),
             b.spalte("Erlös nach Abzug", "geld", "Modellwert zum Normalpreis: Menge × 0,95 × Normalpreis, minus 5 % Provision, minus erwartete verlorene Gebühren."),
             b.spalte("Potenzial", "geld", "Erlös nach Abzug minus Kosten. Kein Gewinn, solange nichts verkauft ist."),
             b.spalte("Menge", "zahl", "Stück aus so vielen Herstellungen, wie die freien Zutaten im Lager hergeben; sonst aus einer."),
             b.spalte("fehlt", "zahl", "Zutaten, die am AH gekauft werden müssten. Händlerware zählt nicht."),
             b.spalte("Urteil", "zustand", HUERDE), b.spalte("Beleg", "zustand")],
            _rezepte_zeilen_handel(konfig, markt, liste), titel="Rezepte · Handel", stand=stand, sortierbar=True, filterbar=True, kennung="rezepte",
            kopf_zusatz=b.info("Für jedes Rezept, das einer deiner Charaktere kann: Was bringt das Produkt am AH, verglichen mit dem, was die Zutaten "
                               "sonst brächten? Zutaten, die es nur beim Händler gibt, zählen mit ihrem Einkaufspreis. Was als behalten, reserviert oder "
                               "für die Versorgung vorgesehen ist, wird nicht verplant." + unbekannt_hinweis),
            leer_text="Kein Rezept passt zu diesen Filtern."))
    else:
        liste = sorted(liste, key=lambda z: (not z["bekannt"], z["kosten"] is None, z["prod"]["name"]))
        t.append(b.tabelle(
            [b.spalte("Produkt", "item"),
             b.spalte("Herstellung", "geld", "Je Stück: eigene Zutaten zu dem, was sie sonst brächten, fehlende zum Kaufpreis."),
             b.spalte("AH-Kauf", "geld", "Je Stück fertig gekauft: Händler, geprüftes Orderbuch oder Mindestpreis der Preisdatei."),
             b.spalte("Ersparnis", "geld", "AH-Kauf minus Herstellung, je Stück."), b.spalte("Aktion", "aktion"), b.spalte("Beleg", "zustand")],
            _rezepte_zeilen_eigen(konfig, markt, liste), titel="Rezepte · Eigenbedarf", stand=stand, sortierbar=True, filterbar=True, kennung="rezepte",
            kopf_zusatz=b.info("Nur Produkte aus deinem Versorgungskatalog (versorgung.toml). Was ein Weg je Woche kostet, steht unter „Kaufen oder herstellen“."
                               + unbekannt_hinweis),
            leer_text="Kein Rezept für ein Verbrauchsgut aus deinem Katalog passt zu diesen Filtern."))
    if not mit_handel:
        return "".join(t)
    t.append("<p class='unter-tabelle'><span>Mit gekauften Zutaten: nur Auskunft, keine Empfehlung%s</span></p>" % b.info(
        "Die Preisdatei kennt die Menge zum Mindestpreis nicht, und ein Kauf von Zutaten wäre ein Kauf wie jeder andere: Er müsste erst im Probekonto "
        "belegt sein. Von %s Rezepten mit vollständigen Preisen haben %s eine positive Marge; %s erfüllten die Hürde wie beim Verarbeiten. "
        "Die Zahlen je Rezept stehen unter ▸ („Alles gekauft“)." % (zahl(len(zukauf)), zahl(len(plus)), zahl(sum(1 for x in zukauf if x["erfuellt"])))))
    return "".join(t)


# ---------------------------------------------------------------------------
# Reiter "Chargen"
# ---------------------------------------------------------------------------

def _charge_form(token, produkt, zauber, vorschlag):
    return b.Html("<form method='post' action='/charge'><input type='hidden' name='token' value='%s'><input type='hidden' name='item' value='%s'>"
                  "<input type='hidden' name='zauber' value='%d'><input type='number' name='anzahl' value='%d' min='1' max='500' aria-label='Herstellungen'>"
                  " <button>Charge anlegen</button></form>" % (e(token), e(produkt), int(zauber), max(1, int(vorschlag or 1))))


def _storno_form(token, c):
    return b.Html("<form method='post' action='/charge_storno'><input type='hidden' name='token' value='%s'><input type='hidden' name='item' value='%s'>"
                  "<input type='hidden' name='nummer' value='%d'><button>Charge %d stornieren</button></form>" % (e(token), e(c["produkt"]), c["id"], c["id"]))


def _charge_detail(konfig, markt, c, token):
    ent = c["entscheidung"]
    hat = c["verkauft"] > 0
    t = []
    rechnung = [("Rezept", "%d × „%s“ = %s Stück" % (c["anzahl"], c["rezept"], zahl(c["stueck"]))),
                ("Erwartet beim Anlegen", ("%s nach Provision und Gebühren (Normalpreis %s)" % (geld(ent.get("netto")), geld(ent.get("normal")))) if ent.get("netto") is not None else "kein Preis"),
                ("Zutaten damals", "eigene %s (so viel hätten sie sonst gebracht), Zukauf %s%s" % (
                    geld(ent.get("alternativ") or 0), geld(ent.get("zukauf") or 0), ", davon geschätzt" if ent.get("geschaetzt") else "")),
                ("Ohne Preis damals", ", ".join(ent.get("unbekannt") or ()) or None),
                ("Mehr als Rohverkauf, erwartet", geld(ent["vorteil"]) if ent.get("vorteil") is not None else None),
                ("Preisstand damals", uhr(ent.get("preisstand")) if ent.get("preisstand") else None)]
    ausgang = [("Verkauft", "%s von %s Stück" % (zahl(c["verkauft"]), zahl(c["stueck"]))),
               ("Erlös netto", geld(c["erloes"]) if hat else None),
               ("Geldüberschuss", (geld(c["ueberschuss"]) + (" (zu hoch: Einstand offen)" if c["einstand_offen"] else "")) if hat else None),
               ("Mehr als Rohverkauf", geld(c["mehrwert"]) if hat else None),
               ("Tage bis Verkauf", _komma(c["tage_bis_verkauf"]) if c["tage_bis_verkauf"] is not None else None),
               ("Rest, gebunden", ("%s Stück, %s" % (zahl(c["rest"]), geld(c["gebunden"]))) if c["rest"] and not c["storniert"] else None),
               ("Abgelaufen", ("%d, verlorene Gebühren geschätzt %s" % (c["abgelaufen"], geld(c["verlorene"]))) if c["abgelaufen"] else None),
               ("Mehrdeutig", ("beim Anlegen lagen schon %d Stück da; Verkäufe gehen zuerst auf diesen Altbestand" % c["vorbestand"]) if c["mehrdeutig"] else None),
               ("Einstand offen", ", ".join("%d × %s" % (z["menge"], markt.zeile(z["item"])["name"]) for z in c["einstand_offen"]) or None),
               ("Storniert", uhr(c["storniert"]) if c["storniert"] else None)]
    t.append(_fakten(rechnung + ausgang))
    zutaten = [b.zeile(b.item(konfig, z["item"], markt.zeile(z["item"])["name"], markt=markt), z["menge"], chargen.HERKUNFT.get(z["herkunft"], z["herkunft"]),
                       z["einstand"], z["alternativ"]) for z in c["zutaten"]]
    if zutaten:
        t.append(b.tabelle([("Zutat", "item"), ("Menge", "zahl"), ("Herkunft", "text"), ("Einstand", "geld"), ("sonst verkauft", "geld")], zutaten))
    if hat:
        t.append(b.detail("Abrechnung der Charge %d als Bild" % c["id"], b.Html(charge_balken(c))))
    if token and not c["storniert"] and not c["verkauft"]:
        t.append(_storno_form(token, c))
    return b.Html("".join(t))


def _neue_charge_detail(konfig, markt, x, token):
    a, p = x["absatz"], x["plan"]
    t = [_charge_form(token, x["produkt"], x["zauber"], x["vorschlag"]) if token else ""]
    t += [_fakten([("Rezept", "„%s“ · %s" % (x["rezept"], _beruf_name(x["beruf"]))),
                  ("Bisher verkauft", ("%s Stück in %s für %s netto, %s bis %s" % (
                      zahl(a["stueck"]), _buchungen(a["buchungen"]), geld(a["erloes"]), uhr(a["erster"]), uhr(a["letzter"]))) if a["stueck"] else "noch nichts am AH"),
                  ("Preis eigener Verkäufe", ("zuletzt %s, Mitte %s je Stück" % (geld(a["letzter_preis"]), geld(a["median_preis"]))) if a["stueck"] else None),
                  ("Bestand", "%s im Lager, %s in laufenden Auktionen; aus freien Zutaten ohne Zukauf am AH: %s" % (zahl(x["im_lager"]), zahl(x["in_auktion"]), zahl(x["moeglich"]))),
                  ("Ein weiteres Stück", ("%s am AH (Modellwert zum Normalpreis %s, nach Provision und erwarteten Gebühren); eigene Zutaten brächten direkt %s, Zukauf %s%s" % (
                      geld(p["netto"]), geld(p["normal"]), geld(p["alternativ"]), geld(p["zukauf"]),
                      " (davon geschätzt, weil das Orderbuch nicht geprüft ist)" if p["geschaetzt"] else "")) if p and p["netto"] is not None and not p["unbekannt"] else
                   (("nicht berechenbar: kein Preis für %s" % ", ".join(p["unbekannt"])) if p and p["unbekannt"] else "Für das Produkt fehlt ein Preis in der Preisdatei."))])]
    if p:
        t.append(_zutaten_tabelle(konfig, markt, p["teile"]))
    return b.Html("".join(t))


def _reiter_chargen(con, konfig, jetzt, token, q):
    markt = lager.Markt(con, konfig)
    t = []
    if q.get("m"):
        t.append("<p class='banner'>%s</p>" % e(q["m"]))
    try:
        produkte = chargen.produkte(con, konfig, markt, jetzt)
        liste = chargen.liste(con, konfig, markt, jetzt)
    except sqlite3.OperationalError:
        t.append(b.leer("Die Tabellen für Chargen gibt es noch nicht. Sie entstehen beim nächsten Start des Sammlers."))
        return "".join(t)
    laufend = [c for c in liste if not c["storniert"] and c["rest"]]
    mit_verkauf = [c for c in liste if c["verkauft"] > 0 and not c["storniert"]]
    t.append(kacheln([
        ("Produkte", zahl(len(produkte)), "herstellbar und schon selbst verkauft"),
        ("Offene Chargen", zahl(len(laufend)), "von %s angelegten" % zahl(len(liste)), "gelb" if laufend else ""),
        ("Gebunden im Rest", geld(sum(c["gebunden"] or 0 for c in laufend)) if laufend else "–", "%s Stück noch nicht verkauft" % zahl(sum(c["rest"] for c in laufend))),
        ("Geldüberschuss bisher", geld(sum(c["ueberschuss"] for c in mit_verkauf)) if mit_verkauf else "–",
         ("aus %d Chargen mit Verkauf" % len(mit_verkauf)) if mit_verkauf else "noch keine Charge mit Verkauf")]))
    # ---- Deine Chargen: eine Zeile je Charge ----
    zeilen = []
    for c in liste:
        ent = c["entscheidung"]
        einsatz = (ent.get("alternativ") or 0) + (ent.get("zukauf") or 0)
        stand = c["status"]
        zusatz = []
        if c["mehrdeutig"]:
            zusatz.append("mehrdeutig: Verkäufe gehen zuerst auf den Altbestand von %d Stück" % c["vorbestand"])
        if c["einstand_offen"]:
            zusatz.append("Einstand teils offen")
        zelle_stand = (b.Html(_wort(stand, STAND_FARBE.get(stand, "")) + (b.info("; ".join(zusatz)) if zusatz else "")), stand)
        zeilen.append(b.zeile(b.item(konfig, c["produkt"], markt.zeile(c["produkt"])["name"], markt=markt), c["stueck"], einsatz,
                              c["erloes"] if c["verkauft"] else None, zelle_stand, (uhr(c["zeit"]), c["zeit"]),
                              detail=_charge_detail(konfig, markt, c, token), leise=bool(c["storniert"]), kennung="c%d" % c["id"]))
    t.append(_abschnitt("Deine Chargen", b.tabelle(
        [b.spalte("Produkt", "item"), b.spalte("Menge", "zahl"),
         b.spalte("Einsatz", "geld", "Was die Zutaten beim Anlegen wert waren: eigene zu dem, was sie sonst gebracht hätten, plus Zukauf."),
         b.spalte("Erlös bisher", "geld", "Netto aus der TSM-Buchhaltung, nach dem Anlegen verkauft."), b.spalte("Stand", "zustand"), b.spalte("Datum", "text")],
        zeilen, titel="Chargen", stand="Verkäufe aus der TSM-Buchhaltung", sortierbar=True, kennung="chargen",
        leer_text="Noch keine Charge angelegt."),
        "Geldüberschuss: Erlös minus der nachgewiesene Einstand der verkauften Stück minus verlorene Gebühren; ist für einen Teil der Zutaten kein "
        "Einkauf bekannt, ist er zu hoch ausgewiesen. Mehr als Rohverkauf: Erlös minus das, was die Zutaten nach der Rechnung beim Anlegen direkt "
        "gebracht hätten, minus Zukauf und Gebühren. Ein Helm aus eigenem Material kann Gold bringen und trotzdem schlechter gewesen sein als der "
        "Materialverkauf. Verkäufe kommen aus der TSM-Buchhaltung, also erst nach Post holen und /reload."))
    # ---- Charge anlegen: eine Zeile je Produkt mit eigenem Absatz ----
    zeilen = []
    for x in produkte:
        a, p = x["absatz"], x["plan"]
        pot = p["vorteil"] if p else None
        name = p["name"] if p else markt.zeile(x["produkt"])["name"]
        vorschlag = ("Vorschlag %d: klein anfangen, dein bisheriger Absatz stammt aus wenigen Tagen; erst nach dem Abverkauf einer Charge lohnt eine größere."
                     % x["vorschlag"]) if x["vorschlag"] else "Gerade kein Vorschlag: Dein Bestand deckt den Absatz einer Woche."
        zelle = (b.Html(e(zahl(x["vorschlag"])) + b.info(vorschlag)), x["vorschlag"])
        zeilen.append(b.zeile(b.item(konfig, x["produkt"], name, markt=markt), a["stueck"], (_komma(a["je_woche"]), a["je_woche"]), a["median_preis"],
                              x["im_lager"] + x["in_auktion"], x["moeglich"], pot, zelle, detail=_neue_charge_detail(konfig, markt, x, token)))
    t.append(_abschnitt("Charge anlegen", b.tabelle(
        [b.spalte("Produkt", "item"), b.spalte("verkauft", "zahl", "Stück, die du selbst am AH verkauft hast."), b.spalte("je Woche", "zahl"),
         b.spalte("Preis Mitte", "geld", "Mitte deiner eigenen Verkaufspreise je Stück."), b.spalte("Bestand", "zahl", "Im Lager und in laufenden Auktionen."),
         b.spalte("aus Lager", "zahl", "Herstellungen aus freien Zutaten ohne Zukauf am AH."),
         b.spalte("Potenzial", "geld", "Ein weiteres Stück: mehr als der Rohverkauf der Zutaten, nach Provision und erwarteten Gebühren."),
         b.spalte("Vorschlag", "zahl", "Herstellungen für die nächste Charge. Anlegen unter ▸: Leg die Charge an, wenn du herstellst; sie hält die "
                                       "Rechnung von diesem Augenblick fest.")],
        zeilen, titel="Produkte mit eigenem Absatz", stand=b.datenstand("Marktstand", markt.zeit.get("min"), jetzt), sortierbar=True, kennung="neue-charge",
        leer_text="Noch kein herstellbares Produkt mit mindestens drei eigenen Verkäufen am AH."),
        "Für jedes Produkt, das du herstellen kannst und schon selbst verkauft hast. Deine früheren Verkäufe zeigen Absatz und Preis; ein Gewinn lässt "
        "sich aus ihnen nicht ablesen, weil ihr Einstand unbekannt ist."))
    return "".join(t)


# ---------------------------------------------------------------------------
# Reiter "Kaufen oder herstellen"
# ---------------------------------------------------------------------------

def _stunde_kopf(stunde):
    """'Deine Stunde 19g 32s' fuer den Tabellenkopf, mit Quelle und den Werten je Taetigkeit in der Kurzinfo."""
    stunde = stunde if isinstance(stunde, dict) else {}
    wert = stunde.get("wert")
    je = []
    for art, d in (stunde.get("je_art") or {}).items():
        if isinstance(d, dict):
            je.append("%s je Stunde %s (%s %s)" % (beschaffung.ART_TEXT.get(art, art), geld(d["wert"]) if _zahlwert(d.get("wert")) else "–",
                                                    zahl(d.get("runden") or 0), "Runde, zu wenig für eine Aussage" if d.get("runden") == 1 else
                                                    ("Runden" if _zahlwert(d.get("wert")) else "Runden, zu wenig für eine Aussage")))
    if _zahlwert(wert):
        satz = ("%s. Das ist die Beute deiner Runden zum heutigen Preis, kein ausgezahltes Gold; damit wird die Zeit fürs Farmen bewertet "
                "(abzüglich der übrigen Beute in dieser Zeit). Aus %s gewerteten Runden, %s Stunden." % (
                    stunde.get("quelle") or "", zahl(stunde.get("runden") or 0), _komma(stunde.get("stunden"))))
        kopf = "Deine Stunde %s" % geld(wert)
    else:
        satz = ("Deine Zeit lässt sich noch nicht in Gold ausdrücken: Dafür braucht es mindestens drei gewertete Runden (Angeln, Bergbau oder Dungeon, "
                "je mindestens fünf Minuten); erst %s. Bis dahin vergleicht die Tabelle nur Gold, und Farmen bekommt kein Urteil." % zahl(stunde.get("runden") or 0))
        kopf = "Deine Stunde: noch nicht bewertet"
    if je:
        satz += " " + "; ".join(je) + "."
    return b.Html("<span class='stand'>%s</span>%s" % (e(kopf), b.info(satz)))


def _weg_zelle(w):
    """Ein Weg als Zelle: Kosten je Woche (Zeit mit dem Stundenwert bewertet) und das Belegwort. Ohne Goldwert die Zeit."""
    if not isinstance(w, dict):
        return None
    gesamt = w.get("gesamt_je_woche")
    if gesamt is None and "gesamt_je_woche" not in w:
        gesamt = w.get("kosten_je_woche") if not w.get("zeit_je_woche_min") else None
    beleg = b.beleg(w.get("beleg") or "keine Daten")
    if _zahlwert(gesamt):
        return (b.Html("%s %s" % (e(geld(gesamt)), beleg)), gesamt)
    if _zahlwert(w.get("zeit_je_woche_min")):
        teile = [_minuten(w["zeit_je_woche_min"])]
        if _zahlwert(w.get("kosten_je_woche")) and w["kosten_je_woche"]:
            teile.insert(0, geld(w["kosten_je_woche"]) + " +")
        return (b.Html("%s %s" % (e(" ".join(teile)), beleg)), None)
    return (b.Html(beleg), None)


def _wege_detail(x, je):
    saetze = []
    for art, titel in WEG_SPALTEN:
        w = je.get(art)
        if not w:
            continue
        zahlen = []
        if _zahlwert(w.get("kosten_je_woche")):
            zahlen.append("%s je Woche" % geld(w["kosten_je_woche"]))
        if _zahlwert(w.get("zeit_je_woche_min")):
            zahlen.append("%s Zeit" % _minuten(w["zeit_je_woche_min"]))
        if _zahlwert(w.get("gesamt_je_woche")) and w.get("zeit_je_woche_min"):
            zahlen.append("mit Zeit %s" % geld(w["gesamt_je_woche"]))
        saetze.append(b.Html("<b>%s</b> (%s, %s): %s" % (e(titel), e(", ".join(zahlen) or "ohne Zahl"), e(beschaffung_beleg(w.get("beleg"))), e(w.get("text") or ""))))
    if x.get("gebunden"):
        saetze.append("Kaufen: nicht handelbar, das Item ist gebunden.")
    saetze.append(b.Html("<b>Urteil</b>: %s" % e(x.get("grund") or "")))
    return _liste(saetze)


def beschaffung_beleg(wort):
    return b.beleg_wort(wort) or (wort or "keine Daten")


def _reiter_wege(con, konfig, jetzt, token, q, daten=None):
    daten = daten if daten is not None else beschaffung.alles(con, konfig, jetzt)
    daten = daten if isinstance(daten, dict) else {}
    markt = lager.Markt(con, konfig) if con is not None else None
    wege = [w for w in daten.get("wege") or () if isinstance(w, dict)]
    zeilen = []
    for x in wege:
        je = {}
        for w in x.get("wege") or ():
            if isinstance(w, dict) and w.get("art") not in je:
                je[w.get("art")] = w
        zellen = []
        for art, _ in WEG_SPALTEN:
            if art in je:
                zellen.append(_weg_zelle(je[art]))
            elif art == "kaufen" and x.get("gebunden"):
                zellen.append(_wort("gebunden", "leise"))
            else:
                zellen.append(None)
        wort = WEG_WORT.get(x.get("urteil"), x.get("urteil") or "offen")
        schluessel = x.get("schluessel") or ("i:%d" % x["item_id"] if _zahlwert(x.get("item_id")) else None)
        zeilen.append(b.zeile(b.item(konfig, schluessel, x.get("name"), x.get("qualitaet"), markt=markt), (_komma(x.get("je_woche")), x.get("je_woche")),
                              *zellen, _urteil(wort, x.get("grund")), detail=_wege_detail(x, je), leise=x.get("urteil") == "offen"))
    fehler = [f for f in daten.get("fehler") or () if f]
    zusatz = _stunde_kopf(daten.get("stunde"))
    if fehler:
        zusatz = b.Html(zusatz + " " + b.info(b.Html("<br>".join(e(f) for f in fehler)), "Datenlage unvollständig"))
    beleg_info = ("gemessen: aus Preisen und Runden belegt · geschätzt: Preis ohne geprüftes Orderbuch · vermutet: nicht belegt, zum Beispiel ob jemand "
                  "in der Gilde ein Rezept kann oder ein Ort mit weniger als drei Runden. Ein vermuteter Weg wird nie empfohlen.")
    t = [b.tabelle(
        [b.spalte("Item", "item"), b.spalte("je Woche", "zahl", "Verbrauch je Woche laut versorgung.toml."),
         b.spalte("Kaufen", "geld", "Der Wochenverbrauch über die Preisstufen gekauft. " + beleg_info),
         b.spalte("Herstellen", "geld", "Mit einem Rezept, das einer deiner Charaktere kann: eigene Zutaten zu dem, was sie sonst brächten, der Rest gekauft. "
                                        "Die Zeit dafür ist nicht gemessen."),
         b.spalte("Herstellen lassen", "geld", "Du kaufst die Zutaten, jemand anderes stellt her. Ob es so jemanden gibt, weiß das Programm nicht: immer vermutet."),
         b.spalte("Farmen", "geld", "Die Zeit je Woche, bewertet mit dem Wert deiner Stunde, abzüglich der übrigen Beute dieser Zeit; dazu gekaufte Zutaten."),
         b.spalte("Urteil", "zustand", "Der billigste Weg mit Zahlen, die keine Vermutung sind. Die Rechnung steht am Info-Zeichen, alle Wege unter ▸.")],
        zeilen, titel="Kaufen oder herstellen · je Woche", sortierbar=True, filterbar=True, kennung="wege", kopf_zusatz=zusatz,
        leer_text="Noch kein Verbrauchsgut mit Verbrauch je Woche; der Verbrauch kommt aus deinem Profil (Seite Listen).")]
    t.append("<p class='unter-tabelle'>%s</p>" % b.verweis("Farm-Radar: was eine Stunde an jedem Ort bringt", "/aktivitaeten"))
    return "".join(t)


# ---------------------------------------------------------------------------
# Reiter "Rezept oder Beruf"
# ---------------------------------------------------------------------------

def _rezeptpreis(x):
    ri = x.get("rezept_item") if isinstance(x.get("rezept_item"), dict) else None
    if ri is None:
        return (b.Html(b.beleg("keine Daten", "Kein Rezept-Item bekannt: Vermutlich lernt man es beim Lehrer oder aus einer Quest. Was das kostet, ist nicht drin.")), None)
    if not _zahlwert(ri.get("preis")):
        return (b.Html(_wort("nicht im AH", "leise") + b.info("Das Rezept %s liegt zurzeit nicht im AH; sein Preis ist offen." % (ri.get("name") or ""))), None)
    return (b.Html(e(geld(ri["preis"])) + (" " + b.beleg("geschätzt") if x.get("rezept_geschaetzt") else "")), ri["preis"])


def _beruf_detail(x):
    fakten = [("Produkt", x.get("name")), ("Verbrauch je Woche", _komma(x.get("je_woche"))),
              ("Kaufpreis je Stück", geld(x.get("kaufpreis")) if _zahlwert(x.get("kaufpreis")) else None),
              ("Zutaten je Stück", geld(x.get("zutaten_je_stueck")) if _zahlwert(x.get("zutaten_je_stueck")) else None),
              ("Ersparnis je Stück", geld(x.get("ersparnis_je_stueck")) if _zahlwert(x.get("ersparnis_je_stueck")) else None),
              ("Charaktere mit dem Beruf", ", ".join(x.get("charaktere") or ()) or None)]
    return b.Html(_fakten(fakten) + _liste(x.get("hinweise") or ()))


def _reiter_beruf(con, konfig, jetzt, token, q, daten=None):
    if daten is None:
        rez = beschaffung.rezept_lohnt(con, konfig, jetzt)
    else:
        rez = daten.get("rezepte") if isinstance(daten, dict) else None
    rez = rez if isinstance(rez, dict) else {}
    markt = lager.Markt(con, konfig) if con is not None else None
    items = [x for x in rez.get("items") or () if isinstance(x, dict)]
    berufe = [y for y in rez.get("berufe") or () if isinstance(y, dict)]
    t = []
    if berufe:
        reihe = []
        for y in berufe[:5]:
            summe = y.get("ersparnis_je_woche") or 0
            if summe > 0:
                wochen = (y["rezepte_preis"] / summe) if _zahlwert(y.get("rezepte_preis")) and summe else None
                hinweis = "Rezepte %s%s" % (geld(y["rezepte_preis"]) if _zahlwert(y.get("rezepte_preis")) else "–",
                                            (" · %s Wochen" % _komma(wochen)) if wochen is not None else "")
                reihe.append(("%s%s" % (y.get("name") or "?", (" %d" % y["fertigkeit"]) if _zahlwert(y.get("fertigkeit")) else ""),
                              "%s je Woche" % e(geld(summe)), hinweis, "gruen"))
            else:
                reihe.append((y.get("name") or "?", "spart nichts", "bei heutigen Preisen", ""))
        t.append(kacheln(reihe))
    zeilen = []
    for x in items:
        ri = x.get("rezept_item") if isinstance(x.get("rezept_item"), dict) else None
        if ri and _zahlwert(ri.get("item_id")):
            rezept = b.item(konfig, "i:%d" % ri["item_id"], ri.get("name"), markt=markt)
        else:
            rezept = b.item(konfig, x.get("schluessel") or ("i:%d" % x["item_id"] if _zahlwert(x.get("item_id")) else None), x.get("rezept") or x.get("name"),
                            x.get("qualitaet"), markt=markt)
        beruf = b.beruf(konfig, x.get("beruf"), x.get("beruf_name") or x.get("beruf") or "?", ("%d" % x["fertigkeit"]) if _zahlwert(x.get("fertigkeit")) else "")
        spart = x.get("ersparnis_je_woche")
        if not _zahlwert(spart):
            spart_zelle = (b.Html(b.beleg("keine Daten", "Ohne Preis: %s." % ", ".join(x.get("preise_fehlen") or ()) if x.get("preise_fehlen") else
                                          "Das Item selbst hat keinen Kaufpreis.")), None)
        else:
            spart_zelle = (b.Html(e(geld(spart)) + (" " + b.beleg("geschätzt") if x.get("zutaten_geschaetzt") else "")), spart)
        amort = x.get("amortisation_wochen")
        zeilen.append(b.zeile(rezept, beruf, spart_zelle, _rezeptpreis(x), (_komma(amort), amort) if _zahlwert(amort) else None,
                              detail=_beruf_detail(x), leise=not (_zahlwert(spart) and spart > 0)))
    vorbehalt = ("Für Verbrauchsgüter, deren Rezept keiner deiner Charaktere kann: was du je Woche sparen würdest, wenn du es selbst herstellst, und nach "
                 "wie vielen Wochen das Rezept bezahlt ist. Nicht eingerechnet: den Beruf auf die nötige Fertigkeit zu bringen (Zeit und Material), ein Labor, "
                 "falls das Rezept eines braucht, und die nötige Charakterstufe. Was je Rezept sonst fehlt, steht unter ▸.")
    t.append(_abschnitt("Rezept oder Beruf", b.tabelle(
        [b.spalte("Rezept", "item"), b.spalte("Beruf", "text", "Beruf und nötige Fertigkeit."),
         b.spalte("Ersparnis je Woche", "geld", "Kaufpreis minus Zutaten, je Stück, mal Verbrauch je Woche."),
         b.spalte("Rezeptpreis", "geld", "Das Rezept-Item am AH."), b.spalte("bezahlt in Wochen", "zahl", "Rezeptpreis geteilt durch die Ersparnis je Woche.")],
        zeilen, titel="Rezepte, die dir fehlen", stand=b.datenstand("Marktstand", markt.zeit.get("min"), jetzt) if markt is not None else None,
        sortierbar=True, kennung="beruf",
        leer_text="Kein Verbrauchsgut, dessen Rezept dir fehlt: Entweder kennt einer deiner Charaktere jedes Rezept, oder die Rezeptliste aller Berufe ist noch nicht gelesen."),
        vorbehalt))
    saetze = [y.get("satz") for y in berufe if y.get("satz")]
    if saetze:
        t.append("<p class='unter-tabelle'><span>Je Beruf zusammen%s</span></p>" % b.info(b.Html("<br>".join(e(s) for s in saetze))))
    return "".join(t)


# ---------------------------------------------------------------------------
# Die Seite
# ---------------------------------------------------------------------------

def seite_produktion(con, konfig, jetzt, token=None, reiter="", q=None):
    """Bereich Produktion mit vier Reitern. q: erste Werte der Adressparameter (Filter; m: Meldung nach einer Eingabe)."""
    q = dict(q or {})
    reiter = reiter if reiter in dict(REITER) else REITER[0][0]
    titel = dict(REITER)[reiter]
    t = ["<h1 class='unsichtbar'>Produktion · %s</h1>" % e(titel),
         b.reiter([(k, n, _adresse(k, {})) for k, n in REITER], reiter)]
    if reiter == "rezepte":
        t.append(_teil("Rezepte", _reiter_rezepte, con, konfig, jetzt, token, q, begruessung.zeigt(konfig, con, "handel")))
    elif reiter == "chargen":
        t.append(_teil("Chargen", _reiter_chargen, con, konfig, jetzt, token, q))
    elif reiter == "wege":
        t.append(_teil("Kaufen oder herstellen", _reiter_wege, con, konfig, jetzt, token, q))
    else:
        t.append(_teil("Rezept oder Beruf", _reiter_beruf, con, konfig, jetzt, token, q))
    return rahmen("Produktion · %s" % titel, "".join(t), neu_laden=0 if reiter == "chargen" else NEU_LADEN, nav=NAV)
