"""Versorgung, Stufe V4: Einkaufszettel fuer heute nach den zwei Kaufregeln und der Hortregel (Raidvorbereitung-Plan 3.3, 4.3 R4, 7.1, 7.2).

Hier wird nur gelesen und gerechnet; halte() schreibt den Zettel des Tages fest. Das Programm kauft nichts und sagt keine Preise voraus:
Es stellt den heutigen Preis neben den eigenen Verlauf und verteilt den Kauf.

  Preislage    preis = juengstes billigstes Angebot je Stueck (eigene Pruefung am AH, wenn juenger als der Marktstand).
               mitte = Median der Tagesmediane des billigsten Angebots je Stunde ueber die letzten vergleich_tage Tage, ohne heute.
               perzentil = Anteil der Stundenpreise dieser Tage unter dem heutigen Preis (0 bis 100).
               zustand: "zu wenig Daten" unter 3 Tagen, "günstig" ab guenstig_unter darunter, "teuer" ab teuer_ueber darueber, sonst "normal".
  Regeln       je kaufbarem Item, in dieser Reihenfolge und auf denselben Preisstufen nacheinander:
    mindest    bis zum Mindestbestand, wenn die Frist hoechstens frist_nah_tage entfernt (oder vorbei) ist, sonst nur, wenn der Preis
               nicht teuer ist; ohne nahe Frist gilt das auch fuer jedes weitere Stueck (Stufen ueber der Teuer-Grenze warten).
    billig     vom Mindest- bis zum Zielbestand sofort, wenn das zusammen hoechstens billig_grenze_kupfer kostet und der Preis nicht teuer ist.
    günstig    sonst dieser Teil nur bei "günstig", und nur Stufen, die selbst noch guenstig sind.
    horten     ueber das Ziel bis zum Hoechstbestand nur mit mindestens hort_mindesttage Tagen Verlauf und perzentil <= hort_perzentil,
               nur Stufen bis zu diesem Perzentil, nur wenn das Ziel heute erreicht ist, nie bei Ziel 0.
  Ein Item ergibt hoechstens eine Zeile. regel ist die vorderste Regel, die heute etwas kauft; grund nennt alle Teile.
  Reserve      (S21, O10) Ob ein Posten die eiserne Reserve anbrechen wuerde, rechnet nicht der Zettel, sondern listen.budget ueber
               alle Kaeufe zusammen (eine Rechnung); die Seite liest es mit reserve.zurueck_je_item.
  Gefarmte, Quest- und gebundene Items stehen nie auf dem Zettel; unter dem Mindestbestand erscheinen sie unter warten.
  Herstellen  (S10) Kann ein eigener Charakter das Item herstellen, entscheidet herstellweg.vergleiche ueber die Menge des Postens
             (ein wartendes Item unter dem Mindestbestand: ueber die Menge bis zum Mindestbestand): fertig kaufen gegen Zutaten aus dem
             Lager (entgangener Erloes) plus Zukauf plus Herstellzeit, mit Schwelle; ein Weg von Hand in der Liste des Standardprofils
             gilt. Gewinnt herstellen, steht das Item nicht unter posten, sondern unter herstellen (Aufgabe mit zutaten, herstellungen,
             kosten_herstellen, kosten_fertig), und die FEHLENDEN Zutaten stehen als eigene Posten da (fuer: [[stueck, produkt]], kurz
             "für 29 × Heavy Runecloth Bandage"; regel die des Produkts; gibt es das Item schon als Posten, kommt die Menge dazu).
             Bleibt kaufen nach einem Vergleich, nennen grund und kurz ihn ("fertig billiger als herstellen (x gegen y)").
             Gemeinsame Zutaten: Die Aufgaben nehmen das freie Lager der Reihe nach (Reihenfolge des Stands); was eine Aufgabe nimmt,
             ist fuer die naechste nicht mehr frei. verbraucht {item: Stueck} gibt das an die Listen der Engine weiter.

Preisstufen: eine eigene Pruefung am AH (lager.neuester_scan, eine Stunde gueltig), sonst das Orderbuch des juengsten Marktstands
(marktdaten.buch), sonst eine Schaetzung mit dem billigsten Preis (geprueft = None). Der Haendler zaehlt wie in lager.einkauf.
"""

import datetime
import math
import sqlite3
import statistics
import time

from . import lager, marktdaten
from ..sprache import englisch, t

REGELN = ("mindest", "billig", "günstig", "horten")
MIN_TAGE = 3                     # darunter heisst der Preiszustand "zu wenig Daten"
GEBUNDEN_GRUND = dict(farmen="wird gefarmt, nicht gekauft", quest="kommt aus einer Quest, nicht aus dem AH", gebunden="ist gebunden und nicht handelbar")
GEBUNDEN_GRUND_EN = dict(farmen="is farmed, not bought", quest="comes from a quest, not from the AH", gebunden="is bound and cannot be traded")


def _tag(zeit):
    return time.strftime("%Y-%m-%d", time.localtime(zeit))


def _mitternacht(datum):
    return int(time.mktime(datum.timetuple()))


def _geld(kupfer):
    """Betrag nach der Geldregel (handel\\geld.py, wie Seite und Spiel): "893g 48s", "17s 61c"; ohne Betrag "–"."""
    from handel import geld
    return geld.text(kupfer)


def _datum_text(iso):
    from .. import sprache
    return sprache.datum(iso)


def _prozent(x):
    return int(round(abs(x) * 100))


KURZ_MAX = 60                    # wie empfehlungen.KURZ_MAX
REGEL_KURZ = {"mindest": "Mindestbestand", "billig": "Zielbestand", "günstig": "Zielbestand", "horten": "Vorrat", "warten": "wartet"}
WARTEN_KURZ = dict(farmen="wird gefarmt", quest="Questitem", gebunden="gebunden")


def _kurz(*teile):
    """Stichworte, Englisch nach empfehlungen.STICHWORT_EN und LAGE_EN."""
    if englisch():
        from .empfehlungen import LAGE_EN, STICHWORT_EN
        teile = [STICHWORT_EN.get(x, LAGE_EN.get(x, x)) if isinstance(x, str) else x for x in teile]
    s = ", ".join(" ".join(str(x).split()) for x in teile if x and str(x).strip())
    return s if len(s) <= KURZ_MAX else s[:KURZ_MAX - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def kurz_zeile(z):
    """Stichworte zu einer Zeile des Zettels (Feld kurz, hoechstens 60 Zeichen): Regel als ein Wort, dazu die Preislage nur, wenn
    sie etwas sagt ('teuer +14 %', 'günstig −8 %'). Keine Betraege, keine Frist (die steht einmal im Kopf der Seite)."""
    lage = ""
    if z.get("zustand_preis") in ("teuer", "günstig"):
        lage = z["zustand_preis"]
        if englisch():
            from .empfehlungen import LAGE_EN
            lage = LAGE_EN.get(lage, lage)
        if z.get("abstand") is not None:
            lage += " %s%d %%" % ("+" if z["abstand"] >= 0 else "−", _prozent(z["abstand"]))
    return _kurz(REGEL_KURZ.get(z.get("regel"), "Versorgung"), lage)


def preislage(con, konfig, item_id, jetzt, m=None):
    """Preis heute gegen den eigenen Verlauf eines Items. Gibt dict(preis, mitte, abstand, tage, zustand, perzentil) zurueck,
    dazu zeit (des Preises) und hort_grenze (hoechster Preis, bei dem perzentil noch <= hort_perzentil waere; None ohne Verlauf).
    Ohne oeffentliche Marktdaten sind alle Werte None und zustand "zu wenig Daten"."""
    v = konfig["versorgung"]
    aus = dict(preis=None, mitte=None, abstand=None, tage=0, zustand="zu wenig Daten", perzentil=None, zeit=None, hort_grenze=None)
    m = m if m is not None else marktdaten.markt(con, konfig)
    if m is None or not item_id:
        return aus
    heute = datetime.date.fromtimestamp(jetzt)
    bis, seit = _mitternacht(heute), _mitternacht(heute - datetime.timedelta(days=v["vergleich_tage"]))
    z = con.execute("SELECT zeit, min_unit FROM oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='h' AND min_unit IS NOT NULL AND zeit<=? "
                    "ORDER BY zeit DESC LIMIT 1", (m["id"], item_id, jetzt)).fetchone()
    if z:
        aus.update(preis=z["min_unit"], zeit=z["zeit"])
    scan = lager.neuester_scan(con, "i:%d" % item_id, jetzt)
    fremde = [p for p, n, eigene in (scan or {}).get("zeilen", []) if not eigene and n > 0]
    if fremde and (aus["zeit"] is None or scan["zeit"] > aus["zeit"]):
        aus.update(preis=min(fremde), zeit=scan["zeit"])
    fenster = [(r[0], r[1]) for r in con.execute("SELECT zeit, min_unit FROM oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='h' AND min_unit IS NOT NULL "
                                                 "AND zeit>=? AND zeit<? ORDER BY zeit", (m["id"], item_id, seit, bis))]
    je_tag = {}
    for t, p in fenster:
        je_tag.setdefault(_tag(t), []).append(p)
    aus["tage"] = len(je_tag)
    if je_tag:
        aus["mitte"] = int(statistics.median(statistics.median(w) for w in je_tag.values()))
        preise = sorted(p for _, p in fenster)
        k = int(math.floor(v["hort_perzentil"] * len(preise) / 100))
        aus["hort_grenze"] = preise[k] if k < len(preise) else None
        if aus["preis"] is not None:
            aus["perzentil"] = 100.0 * sum(1 for p in preise if p < aus["preis"]) / len(preise)
    if aus["preis"] is not None and aus["mitte"]:
        aus["abstand"] = aus["preis"] / aus["mitte"] - 1
    if aus["tage"] >= MIN_TAGE and aus["abstand"] is not None:
        aus["zustand"] = "günstig" if aus["abstand"] <= -v["guenstig_unter"] else ("teuer" if aus["abstand"] >= v["teuer_ueber"] else "normal")
    return aus


def _lage(pl, neben=False):
    """Halbsatz zum Preis: 'der Preis liegt 8 % unter der Mitte der letzten 14 Tage'; neben=True fuer einen Nebensatz
    ('weil der Preis 8 % unter der Mitte der letzten 14 Tage liegt')."""
    if englisch():
        if pl["zustand"] == "zu wenig Daten" or pl["abstand"] is None:
            n = "%d day%s" % (pl["tage"], "" if pl["tage"] == 1 else "s")
            return ("there are only %s of price history" % n) if neben else ("only %s of price history, no comparison yet" % n)
        wo = ("at the middle of the last %d days" % pl["tage"]) if _prozent(pl["abstand"]) == 0 else (
            "%d %% %s the middle of the last %d days" % (_prozent(pl["abstand"]), "below" if pl["abstand"] < 0 else "above", pl["tage"]))
        return "the price is %s" % wo
    if pl["zustand"] == "zu wenig Daten" or pl["abstand"] is None:
        n = "%d Tag%s" % (pl["tage"], "" if pl["tage"] == 1 else "e")
        return ("es erst %s Preisverlauf gibt" % n) if neben else ("es gibt erst %s Preisverlauf, ein Vergleich ist noch nicht möglich" % n)
    wo = ("bei der Mitte der letzten %d Tage" % pl["tage"]) if _prozent(pl["abstand"]) == 0 else (
        "%d %% %s der Mitte der letzten %d Tage" % (_prozent(pl["abstand"]), "unter" if pl["abstand"] < 0 else "über", pl["tage"]))
    return ("der Preis %s liegt" % wo) if neben else ("der Preis liegt %s" % wo)


def _frist_text(frist):
    if frist["datum"] is None:
        return t("es ist keine Frist gesetzt", "no due date is set")
    if frist["tage"] < 0:
        return t("die Frist am %s ist vorbei", "the due date %s has passed") % _datum_text(frist["datum"])
    n = int(math.floor(frist["tage"]))
    if englisch():
        return "the due date %s is %s away" % (_datum_text(frist["datum"]), "less than a day" if n == 0 else "%d day%s" % (n, "" if n == 1 else "s"))
    return "bis zur Frist am %s sind es %s" % (_datum_text(frist["datum"]), "weniger als ein Tag" if n == 0 else "%d Tag%s" % (n, "" if n == 1 else "e"))


def _zp(zp):
    """Preislage als Wort der geltenden Sprache (teuer, günstig, normal)."""
    if englisch():
        from .empfehlungen import LAGE_EN
        return LAGE_EN.get(zp, zp)
    return zp


class _Stufen:
    """Preisstufen zum Kaufen, billigste zuerst: [preis, stueck]; der Haendler und die Schaetzung haben unbegrenzt Stueck."""

    def __init__(self, zeilen, haendler, schaetzpreis):
        if zeilen is None:
            self.stufen = [[haendler or schaetzpreis, math.inf]]          # wie lager.einkauf: ohne Preisstufen zahlt der Haendler alles
        else:
            self.stufen = [[p, n] for p, n, eigene in sorted(zeilen) if not eigene and n > 0 and not (haendler and haendler <= p)]
            if haendler:
                self.stufen.append([haendler, math.inf])

    def nimm(self, n, grenze=None, nur_sehen=False):
        """Bis n Stueck, keine Stufe ueber grenze. Gibt (stueck, kupfer, letzter preis) zurueck."""
        stueck = kupfer = 0
        letzter = None
        for s in self.stufen:
            if stueck >= n:
                break
            if grenze is not None and s[0] > grenze:
                break
            x = min(n - stueck, s[1])
            if x <= 0:
                continue
            stueck += x
            kupfer += x * s[0]
            letzter = s[0]
            if not nur_sehen:
                s[1] -= x
        return int(stueck), int(kupfer), letzter


def _vendor(con, schluessel):
    z = con.execute("SELECT i.vendor_buy FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel=?", (schluessel,)).fetchone()
    return z[0] if z and z[0] else None


def zettel(con, konfig, jetzt, stand=None):
    """Der Einkaufszettel fuer heute. Gibt dict(fehler, frist, posten, warten, summe, ungeprueft) zurueck; die Schluessel sind die Schnittstelle
    zu Seite und Addon-Export (siehe Modulkopf). ungeprueft: die Posten einer ungeprueften Vorlage, die deshalb nicht unter posten stehen. Nie eine Ausnahme wegen fehlender Daten: Was fehlt, steht in fehler oder im grund."""
    from . import versorgung
    v = konfig["versorgung"]
    stand = stand if stand is not None else versorgung.stand(con, konfig, jetzt)
    fehler = []
    if stand["fehler"]:
        fehler.append("Der Versorgungskatalog hat %d Fehler (siehe Seite Versorgung); betroffene Items fehlen hier oder rechnen mit Standardwerten."
                      % len(stand["fehler"]))
    frist = dict(datum=v["frist"] or None, tage=None)
    if frist["datum"]:
        ende = _mitternacht(datetime.date.fromisoformat(frist["datum"]) + datetime.timedelta(days=1))
        frist["tage"] = (ende - jetzt) / 86400
        if frist["tage"] < 0:
            fehler.append("Die Frist %s ist vorbei. Bis zum Mindestbestand wird weiter ohne Rücksicht auf den Preis gekauft; eine neue Frist "
                          "steht in einstellungen.toml unter [versorgung] frist." % frist["datum"])
    nah = frist["tage"] is not None and frist["tage"] <= v["frist_nah_tage"]
    m = marktdaten.markt(con, konfig)
    if m is None:
        fehler.append("Keine öffentlichen Marktdaten: Preiszustand und Orderbuch fehlen, die Preise sind Schätzungen aus der TSM-Preisdatei.")
    posten, warten, herstellen = [], [], []
    hand = _hand_wege(con, konfig, jetzt)
    weg = dict(mk=None, kf=None, zutaten={}, verbraucht={})        # verbraucht: eigenes Lager, das die Herstell-Aufgaben schon nehmen

    for it in stand["items"]:
        if it["zustand"] == "kein Bedarf":
            continue
        # Gekaufte Ware, die noch in der Post liegt oder unterwegs ist (kaufbelege.unterwegs), zaehlt wie Bestand: sie wird nicht
        # erneut empfohlen. bestand ist hier also Lager plus unterwegs; unterwegs steht daneben.
        unterwegs = it.get("unterwegs") or 0
        b, mi, zi, ho = it["bestand"] + unterwegs, it["mindest"], it["ziel"], it["hoechst"]
        if unterwegs and it["zustand"] != "kein Bedarf":
            it = dict(it, zustand=versorgung._zustand(b, dict(mindest=mi, ziel=zi, hoechst=ho)))
        zeile = dict(item_id=it["item_id"], schluessel=it["schluessel"], name=it["name"], qualitaet=it["qualitaet"], platz=it["platz"], menge=0, grenze=None,
                     kosten=0, regel="warten", grund="", preis=None, mitte=None, abstand=None, tage=0, zustand_preis="zu wenig Daten",
                     tiefe=dict(menge=None, naechster=None), geprueft=None, bestand=b, mindest=mi, ziel=zi, hoechst=ho, zustand=it["zustand"], kurz="",
                     teile=[], wartet=max(0, zi - b), unterwegs=unterwegs)
        # teile und wartet (UX5, Zahlen statt Saetze): je Regel die heute gekauften Stueck, und wie viele Stueck bis zum Ziel heute warten
        art = it["herkunft"] if it["herkunft"] in ("farmen", "quest") else ("gebunden" if it["gebunden"] else None)
        if art or not it["schluessel"]:
            if b < mi:
                zeile["grund"] = (t("%s %s; Bestand %d, Mindestbestand %d.", "%s %s; stock %d, minimum %d.") % (
                    it["name"], (GEBUNDEN_GRUND_EN if englisch() else GEBUNDEN_GRUND)[art], b, mi)) if art else (
                    t("%s ist in den Stammdaten unbekannt, deshalb gibt es keinen Preis; Bestand %d, Mindestbestand %d.",
                      "%s is unknown in the item data, so there is no price; stock %d, minimum %d.") % (it["name"], b, mi))
                zeile["kurz"] = _kurz(WARTEN_KURZ[art] if art else "Item unbekannt")
                warten.append(zeile)
            continue
        pl = preislage(con, konfig, it["item_id"], jetzt, m)
        preis = pl["preis"] if pl["preis"] is not None else it["preis"]
        zeile.update(preis=preis, mitte=pl["mitte"], abstand=pl["abstand"], tage=pl["tage"], zustand_preis=pl["zustand"])
        if preis is None:
            if b < zi:
                zeile["grund"] = t("Für %s ist kein Preis bekannt: Weder der Marktstand noch die Preisdatei nennen ein Angebot; Bestand %d, Ziel %d.",
                                   "No price known for %s: neither the market data nor the price file lists an offer; stock %d, target %d.") % (it["name"], b, zi)
                zeile["kurz"] = _kurz("wartet", "kein Preis")
                warten.append(zeile)
            continue
        zp = pl["zustand"]
        mitte = pl["mitte"] if zp != "zu wenig Daten" else None
        teuer_ab = int(math.ceil(mitte * (1 + v["teuer_ueber"]))) - 1 if mitte else None          # hoechster Preis, der noch nicht teuer ist
        guenstig_bis = int(math.floor(mitte * (1 - v["guenstig_unter"]))) if mitte else None      # hoechster Preis, der noch guenstig ist

        # Preisstufen: eigene Pruefung, sonst Orderbuch des juengsten Marktstands, sonst Schaetzung
        scan = lager.neuester_scan(con, it["schluessel"], jetzt)
        buch = marktdaten.buch(con, m, it["item_id"]) if m and it["item_id"] else None
        if scan:
            zeilen, geprueft = scan["zeilen"], scan["zeit"]
        elif buch and not buch["alt"]:
            zeilen, geprueft = [(z[0], z[1], 0) for z in buch["zeilen"]], buch["quellzeit"]
        else:
            zeilen, geprueft = None, None
        haendler = _vendor(con, it["schluessel"])
        st = _Stufen(zeilen, haendler, preis)
        zeile["geprueft"] = geprueft

        teile, saetze, rest_grund = [], [], None
        n1 = max(0, mi - b)
        n2 = max(0, zi - max(b, mi))
        n4 = max(0, ho - max(b, zi)) if zi > 0 else 0
        letzter = None
        # 1. Mindestbestand
        if n1:
            if nah or zp != "teuer":
                x, k, p = st.nimm(n1, None if nah else teuer_ab)
                if x:
                    teile.append(("mindest", x))
                    letzter = p
                    if zp == "teuer":
                        s = t("Bestand %d, Mindestbestand %d: %d Stück kaufen, obwohl %s (teuer), denn %s",
                              "Stock %d, minimum %d: buy %d although %s (expensive), because %s") % (b, mi, x, _lage(pl, True), _frist_text(frist))
                    elif zp == "zu wenig Daten":
                        s = t("Bestand %d, Mindestbestand %d: %d Stück kaufen; %s", "Stock %d, minimum %d: buy %d; %s") % (b, mi, x, _lage(pl))
                    else:
                        s = t("Bestand %d, Mindestbestand %d: %d Stück kaufen; %s (%s)", "Stock %d, minimum %d: buy %d; %s (%s)") % (b, mi, x, _lage(pl), _zp(zp))
                    if x < n1:
                        s += t("; %d weitere Stück liegen %s nicht im AH", "; %d more are not in the AH %s") % (
                            n1 - x, (t("bis %s je Stück", "up to %s each") % _geld(teuer_ab)) if not nah and teuer_ab else t("laut Orderbuch", "says the order book"))
                    saetze.append(s)
                else:
                    rest_grund = (t("Bestand %d unter dem Mindestbestand %d, aber bis %s je Stück liegt nichts im AH",
                                    "Stock %d below the minimum %d, but nothing in the AH up to %s each") % (b, mi, _geld(teuer_ab))) if not nah and teuer_ab else (
                        t("Bestand %d unter dem Mindestbestand %d, aber laut Orderbuch wird gerade nichts angeboten",
                          "Stock %d below the minimum %d, but the order book shows no offers right now") % (b, mi))
                    zeile["grenze"] = None if nah else teuer_ab
            else:
                rest_grund = t("Bestand %d unter dem Mindestbestand %d, aber %s (teuer), und %s: warten",
                               "Stock %d below the minimum %d, but %s (expensive), and %s: wait") % (b, mi, _lage(pl), _frist_text(frist))
                zeile["grenze"] = teuer_ab
        # 2. billig und 3. guenstig: vom Mindest- bis zum Zielbestand
        if n2 and (not n1 or teile) and zp != "teuer":
            x, k, p = st.nimm(n2, teuer_ab, nur_sehen=True)
            if x == n2 and k <= v["billig_grenze_kupfer"]:
                st.nimm(n2, teuer_ab)
                teile.append(("billig", x))
                letzter = p
                saetze.append((t("dazu %d Stück bis zum Ziel %d, weil das zusammen nur %s kostet (sofort bis %s)",
                                 "plus %d up to the target %d, because together they cost only %s (buy at once up to %s)") % (x, zi, _geld(k), _geld(v["billig_grenze_kupfer"])))
                              if saetze else (t("Bestand %d, Ziel %d: %d Stück kaufen, weil das zusammen nur %s kostet (sofort bis %s); %s%s",
                                                "Stock %d, target %d: buy %d, because together they cost only %s (buy at once up to %s); %s%s")
                                              % (b, zi, x, _geld(k), _geld(v["billig_grenze_kupfer"]), _lage(pl), "" if zp == "zu wenig Daten" else " (%s)" % _zp(zp))))
            elif zp == "günstig":
                x, k, p = st.nimm(n2, guenstig_bis)
                if x:
                    teile.append(("günstig", x))
                    letzter = p
                    saetze.append((t("dazu %d Stück bis zum Ziel %d, weil der Preis günstig ist", "plus %d up to the target %d, because the price is cheap") % (x, zi))
                                  if saetze else (t("Bestand %d, Ziel %d: %d Stück kaufen, weil %s (günstig)", "Stock %d, target %d: buy %d, because %s (cheap)")
                                                  % (b, zi, x, _lage(pl, True))))
                    if x < n2:
                        saetze.append(t("%d weitere Stück kosten mehr als %s je Stück und warten", "%d more cost over %s each and wait") % (n2 - x, _geld(guenstig_bis)))
                else:
                    rest_grund = rest_grund or t("Bestand %d, Ziel %d: bis %s je Stück liegt nichts im AH", "Stock %d, target %d: nothing in the AH up to %s each") % (
                        b, zi, _geld(guenstig_bis))
            else:
                was = t("die fehlenden %d Stück kosten %s, mehr als die Grenze für sofort (%s)", "the missing %d cost %s, more than the buy-at-once limit (%s)") % (
                    n2, _geld(k), _geld(v["billig_grenze_kupfer"])) if x == n2 else (
                    t("bis %s je Stück liegen nur %d der fehlenden %d Stück im AH", "up to %s each, only %d of the missing %d are in the AH") % (_geld(teuer_ab), x, n2)
                    if teuer_ab else t("das Orderbuch deckt nur %d der fehlenden %d Stück", "the order book covers only %d of the missing %d") % (x, n2))
                bedingung = (t("gekauft wird dieser Teil erst, wenn der Preis mindestens %d %% unter der Mitte liegt (bis %s je Stück)",
                               "this part is bought only when the price is at least %d %% below the middle (up to %s each)") % (
                                 _prozent(v["guenstig_unter"]), _geld(guenstig_bis))
                             if guenstig_bis else t("ohne Vergleich mit dem Verlauf wird dieser Teil nicht gekauft", "without a price history this part is not bought"))
                if saetze:
                    saetze.append(t("die übrigen %d Stück bis zum Ziel %d warten: %s, %s", "the other %d up to the target %d wait: %s, %s") % (n2, zi, was, bedingung))
                else:
                    rest_grund = t("Bestand %d, Ziel %d: %s; %s; %s", "Stock %d, target %d: %s; %s; %s") % (b, zi, was, _lage(pl), bedingung)
                    zeile["grenze"] = guenstig_bis
        elif n2 and zp == "teuer" and saetze:
            saetze.append(t("die übrigen %d Stück bis zum Ziel %d warten, weil der Preis teuer ist", "the other %d up to the target %d wait, because the price is high") % (n2, zi))
        elif n2 and zp == "teuer" and not rest_grund:
            rest_grund = t("Bestand %d deckt den Mindestbestand %d; bis zum Ziel %d wird nicht gekauft, weil %s (teuer)",
                           "Stock %d covers the minimum %d; nothing is bought up to the target %d, because %s (expensive)") % (b, mi, zi, _lage(pl, True))
            zeile["grenze"] = teuer_ab
        ziel_erreicht = b + sum(x for _, x in teile) >= zi
        # 4. horten: ueber das Ziel bis zum Hoechstbestand
        if (n4 and ziel_erreicht and zp != "teuer" and pl["tage"] >= v["hort_mindesttage"] and pl["perzentil"] is not None
                and pl["perzentil"] <= v["hort_perzentil"]):
            x, k, p = st.nimm(n4, pl["hort_grenze"])
            if x:
                teile.append(("horten", x))
                letzter = p
                if englisch():
                    anteil = "no hourly price" if pl["perzentil"] == 0 else "only %d %% of hourly prices" % max(1, int(round(pl["perzentil"])))
                    saetze.append(("plus" if saetze else "Stock %d, target %d covered:" % (b, zi)) + " %d beyond the target up to the maximum %d, because in the last %d days %s %s lower"
                                  % (x, ho, pl["tage"], anteil, "was" if pl["perzentil"] == 0 else "were"))
                else:
                    anteil = "kein Stundenpreis" if pl["perzentil"] == 0 else "nur %d %% der Stundenpreise" % max(1, int(round(pl["perzentil"])))
                    saetze.append(("dazu" if saetze else "Bestand %d, Ziel %d gedeckt:" % (b, zi)) + " %d Stück über das Ziel hinaus bis zum Höchstbestand %d, weil in den letzten %d Tagen %s niedriger %s"
                                  % (x, ho, pl["tage"], anteil, "war" if pl["perzentil"] == 0 else "waren"))

        menge = sum(x for _, x in teile)
        if menge:
            k = lager.einkauf(menge, haendler, zeilen, preis)
            satz = "; ".join(saetze)
            zeile.update(menge=menge, grenze=letzter, kosten=k["kupfer"] if k["rest"] == 0 else None, regel=min((r for r, _ in teile), key=REGELN.index),
                         grund=satz[0].upper() + satz[1:] + ".", teile=[dict(regel=r, stueck=x) for r, x in teile],
                         wartet=max(0, zi - b - sum(x for r, x in teile if r != "horten")))
            ziel = posten
        elif b < zi:
            zeile["grund"] = (rest_grund or t("Bestand %d, Ziel %d: heute wird nichts gekauft; %s", "Stock %d, target %d: nothing is bought today; %s") % (b, zi, _lage(pl))) + "."
            ziel = warten
        else:
            continue
        zeile["kurz"] = kurz_zeile(zeile)
        # Tiefe: Stueck bis zur Grenze im benutzten (sonst im juengsten) Orderbuch und die naechste Preisstufe darueber
        quelle = zeilen if zeilen is not None else ([(z[0], z[1], 0) for z in buch["zeilen"]] if buch else None)
        if quelle is not None and zeile["grenze"] is not None:
            fremd = [(p, n) for p, n, eigene in quelle if not eigene]
            hoeher = [p for p, _ in fremd if p > zeile["grenze"]]
            zeile["tiefe"] = dict(menge=sum(n for p, n in fremd if p <= zeile["grenze"]), naechster=min(hoeher) if hoeher else None)
        if _herstellen_statt_kaufen(con, konfig, jetzt, it, zeile, ziel is posten, hand, weg, herstellen):
            continue
        ziel.append(zeile)
    _zutaten_als_posten(con, konfig, jetzt, m, weg, posten)

    posten.sort(key=lambda z: (REGELN.index(z["regel"]), -(z["kosten"] or 0), z["name"]))
    warten.sort(key=lambda z: (z["bestand"] >= z["mindest"], z["name"]))
    # Eine ungepruefte Vorlage (vorlagen.toml geprueft = false) gibt nie eine gesicherte Kaufempfehlung: ihre Posten stehen nur unter ungeprueft.
    vl = stand.get("vorlage")
    ungeprueft = []
    if vl is not None and not vl["geprueft"] and (posten or herstellen):
        ungeprueft, posten, herstellen = posten + herstellen, [], []
        weg["verbraucht"] = {}                                      # ohne Herstell-Aufgabe nimmt der Zettel nichts aus dem Lager
        fehler.append("Die Vorlage %s ist im Spiel nicht geprüft: Ihre Mengen sind Schätzungen. Der Zettel schlägt deshalb nichts zum Kaufen vor; "
                      "%d Items wären fällig. Prüfe sie auf der Seite Versorgung." % (vl["name"], len(ungeprueft)))
    summe = dict(kosten=sum(z["kosten"] or 0 for z in posten), posten=len(posten), stueck=sum(z["menge"] for z in posten), gold=stand["summe"]["gold"])
    return dict(fehler=fehler, frist=frist, posten=posten, warten=warten, summe=summe, ungeprueft=ungeprueft, herstellen=herstellen,
                verbraucht=dict(sorted(weg["verbraucht"].items())))


# ---------------------------------------------------------------------------
# Herstellen statt kaufen (S10, herstellweg)
# ---------------------------------------------------------------------------

def _hand_wege(con, konfig, jetzt):
    """Von Hand eingestellte Wege (kaufen, herstellen) der Vorratsliste des Standardprofils: {item: weg}."""
    try:
        from . import listen, versorgung, vorlagen
        from .herstellweg import WEGE
        l = versorgung._liste_des_profils(con, vorlagen.standard_profil(con, konfig), jetzt)
        return {z["item"]: z["weg"] for z in listen.zeilen(con, l["id"]) if z.get("weg") in WEGE} if l else {}
    except Exception:
        return {}


def _herstellen_statt_kaufen(con, konfig, jetzt, it, zeile, ist_posten, hand, weg, herstellen):
    """Der Vergleich herstellweg.vergleiche fuer eine fertige Zeile des Zettels. Gewinnt herstellen, kommt die Zeile als Aufgabe nach
    herstellen und ihre fehlenden Zutaten nach weg["zutaten"]; Rueckgabe True (die Zeile steht dann nicht unter posten/warten).
    Bleibt kaufen nach einem Vergleich, nennen grund und kurz der Zeile ihn."""
    from . import herstellweg, ziele
    s = it["schluessel"]
    b, mi, zi = zeile["bestand"], zeile["mindest"], zeile["ziel"]
    n = zeile["menge"] if ist_posten else max(0, mi - b)
    if n <= 0 or not s:
        return False
    h = hand.get(s)
    if h != "herstellen" and ziele.eigenes_rezept(con, s) is None:
        return False                                            # kein eigenes Rezept: kaufen wie bisher
    if weg["mk"] is None:
        weg["mk"], weg["kf"] = lager.Markt(con, konfig), herstellweg.Kaeufer(con, konfig)
    v = herstellweg.vergleiche(con, konfig, weg["mk"], s, n, jetzt, basis="herstellen" if it["herkunft"] == "herstellen" else "kaufen",
                               hand=h, fertig_kupfer=zeile["kosten"] if ist_posten else None, kaeufer=weg["kf"], verbraucht=weg["verbraucht"])
    if v["weg"] != "herstellen":
        if ist_posten and v["grund"]:
            zeile["grund"] = zeile["grund"].rstrip(".") + "; " + v["grund"] + "."
            zeile["kurz"] = _kurz(REGEL_KURZ.get(zeile["regel"], "Versorgung"), v["kurz"])
            zeile["vergleich"] = dict(weg="kaufen", fertig=v["fertig"], herstellen=v["herstellen"], grund=v["grund"])
        return False
    regel = zeile["regel"] if ist_posten else "mindest"
    satz = herstellweg.herstell_satz(v)
    a = dict(zeile, menge=n, regel=regel, weg="herstellen", herstellungen=v["herstellungen"], rezept=v["rezept"], zutaten=v["zutaten"],
             kosten_herstellen=v["herstellen"], kosten_fertig=v["fertig"], grenze=None, kosten=v["herstellen"],
             teile=[dict(regel=regel, stueck=n)], wartet=max(0, zi - b - n),
             grund=(satz[0].upper() + satz[1:] + t("; Bestand %d, Mindestbestand %d, Ziel %d.", "; stock %d, minimum %d, target %d.") % (b, mi, zi)),
             kurz=_kurz(REGEL_KURZ.get(regel, "Versorgung"), t("selbst herstellen", "craft yourself")))
    herstellen.append(a)
    for z in v["zutaten"]:
        if z["fehlt"] > 0:
            x = weg["zutaten"].setdefault(z["item"], dict(name=z["name"], menge=0, regel=regel, fuer=[]))
            x["menge"] += z["fehlt"]
            x["fuer"].append([n, v["name"]])
            if REGELN.index(regel) < REGELN.index(x["regel"]):
                x["regel"] = regel
    return True


def _zutaten_als_posten(con, konfig, jetzt, m, weg, posten):
    """Die fehlenden Zutaten der Herstell-Aufgaben als Posten (mit fuer und kurz "für n × Produkt"); ein Item, das schon Posten ist,
    bekommt die Menge dazu. fuer_menge: wie viele Stueck des Postens Zutat sind. Gekauft wird ueber dieselben Preisstufen
    (herstellweg.Kaeufer)."""
    from .herstellweg import fuer_text, zutat_kurz
    je = {p["schluessel"]: p for p in posten}
    for s, x in sorted(weg["zutaten"].items()):
        fuer = ", ".join(fuer_text(n, name) for n, name in x["fuer"])
        p = je.get(s)
        if p is not None:
            k = weg["kf"](con, weg["mk"], s, p["menge"] + x["menge"], jetzt)
            p.update(menge=p["menge"] + x["menge"], kosten=k["kupfer"] if k["rest"] == 0 else None, grenze=max(p["grenze"] or 0, k["grenze"] or 0) or None,
                     fuer=(p.get("fuer") or []) + x["fuer"], fuer_menge=(p.get("fuer_menge") or 0) + x["menge"])
            p["teile"] = list(p["teile"]) + [dict(regel=x["regel"], stueck=x["menge"])]
            p["grund"] = p["grund"].rstrip(".") + t("; dazu %d Stück %s.", "; plus %d %s.") % (x["menge"], fuer)
            continue
        k = weg["kf"](con, weg["mk"], s, x["menge"], jetzt)
        mz = weg["mk"].zeile(s)
        nr = int(s[2:].split("::")[0]) if s.startswith("i:") and s[2:].split("::")[0].isdigit() else None
        pl = preislage(con, konfig, nr, jetzt, m) if nr else dict(mitte=None, abstand=None, tage=0, zustand="zu wenig Daten")
        geld_text = _geld(k["kupfer"]) if k["rest"] == 0 else t("unbekannt", "unknown")
        grund = t("%d Stück kaufen %s (%s)", "Buy %d %s (%s)") % (x["menge"], fuer, geld_text)
        posten.append(dict(item_id=nr, schluessel=s, name=x["name"], qualitaet=mz.get("qualitaet"), platz="", menge=x["menge"], grenze=k["grenze"],
                           kosten=k["kupfer"] if k["rest"] == 0 else None, regel=x["regel"], grund=grund + ".", preis=k.get("preis") or k["grenze"],
                           mitte=pl["mitte"], abstand=pl["abstand"], tage=pl["tage"], zustand_preis=pl["zustand"], tiefe=dict(menge=None, naechster=None),
                           geprueft=k.get("geprueft"), bestand=0, mindest=0, ziel=0, hoechst=0, zustand="", kurz=_kurz(zutat_kurz(sorted({nm for _, nm in x["fuer"]}))),
                           teile=[dict(regel=x["regel"], stueck=x["menge"])], wartet=0, unterwegs=0, fuer=x["fuer"], fuer_menge=x["menge"]))


# ---------------------------------------------------------------------------
# Festhalten und spaeter neben die echten Kaeufe stellen
# ---------------------------------------------------------------------------

def halte(con, zettel, jetzt):
    """Schreibt die Posten des Zettels fuer heute fest (Tabelle vorrat_empfehlung), je Item und Tag genau einmal: Die erste Zeile des
    Tages gilt. Beliebig oft aufrufbar. Fehlt die Tabelle, wird das Schema nachgezogen. Gibt die Zahl neuer Zeilen zurueck."""
    tag = _tag(jetzt)
    zeilen = [(tag, z["schluessel"], z["name"], z["regel"], z["menge"], z["grenze"], z["kosten"], z["preis"], z["mitte"], z["zustand_preis"], jetzt)
              for z in zettel["posten"] if z["schluessel"] and z["menge"] > 0]
    if not zeilen:
        return 0
    sql = ("INSERT OR IGNORE INTO vorrat_empfehlung (tag, item, name, regel, menge, grenze, kosten, preis, mitte, zustand_preis, bekannt_seit) "
           "VALUES (?,?,?,?,?,?,?,?,?,?,?)")
    for versuch in (1, 2):
        try:
            vorher = con.total_changes
            with con:
                con.executemany(sql, zeilen)
            return con.total_changes - vorher
        except sqlite3.OperationalError:
            if versuch == 2:
                raise
            from ..daten import db as dbm          # eine Datenbank von vor dieser Tabelle: das Schema nachziehen und noch einmal
            dbm.richte_ein(con)
    return 0


def verlauf(con, konfig, jetzt, tage=30):
    """Die festgehaltenen Empfehlungen der letzten tage Tage, neueste zuerst, je mit dem, was laut TSM-Buchhaltung seit Beginn jenes Tages
    von diesem Item wirklich gekauft wurde: gekauft=dict(buchungen, stueck, kupfer). Nur Fakten; ob ein Kauf zur Empfehlung gehoert und
    ob er etwas gespart hat, sagt diese Liste nicht."""
    seit = _tag(_mitternacht(datetime.date.fromtimestamp(jetzt) - datetime.timedelta(days=tage)))
    try:
        zeilen = con.execute("SELECT * FROM vorrat_empfehlung WHERE tag>=? ORDER BY tag DESC, id", (seit,)).fetchall()
    except sqlite3.OperationalError:
        return []                                  # Datenbank ohne die Tabelle: noch nichts festgehalten
    realm = konfig["markt"]["tsm_realm"]
    aus = []
    for z in zeilen:
        d = dict(z)
        ab = _mitternacht(datetime.date.fromisoformat(z["tag"]))
        stueck = kupfer = buchungen = 0
        try:
            for b in con.execute("SELECT quantity, price FROM buchung WHERE realm=? AND art='kauf' AND fehlt_seit IS NULL AND (item=? OR item LIKE ?) AND time>=?",
                                 (realm, z["item"], z["item"] + "::%", ab)):
                stueck += b[0]
                kupfer += b[0] * b[1]
                buchungen += 1
        except sqlite3.OperationalError:
            pass
        d["gekauft"] = dict(buchungen=buchungen, stueck=stueck, kupfer=kupfer)
        aus.append(d)
    return aus
