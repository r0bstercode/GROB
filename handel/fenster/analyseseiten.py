"""Bereiche "Analysen" und "System" (UX6; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 2, 3.1 und 5).

Analysen  /analysen?r=bilanz|tag|historie|erfolg|probe|versuche   Rueckschau: was war, was hat es gebracht, was wird beobachtet.
          erfolg: Erfolgsquote je Empfehlungsart (Roadmap C1, auswertung\\erfolgsquote.py); nur Anzeige, ohne Wirkung auf den Rang.
System    /system?r=status|import|addon                     Technik: Sammler, Datenalter, Speicher, Importprotokoll, Addon.

Nach dem Muster der Startseite: hoechstens fuenf Kennzahlen oben, darunter Tabellen mit einer Zeile je Sache. Was in jeder Zeile
gleich lautete, ist Spaltenkopf; der eine Satz steht am Info-Zeichen, die Rechnung in der Aufklappzeile, Methode und Herleitung in
einem zugeklappten Abschnitt. Realisiert und offen bleiben getrennt: Offenes heisst "Potenzial", nie "Gewinn".
Gerechnet wird in den Modulen unter handel\\auswertung; hier wird nur dargestellt. Jeder Reiter faellt einzeln aus (teil), die
Seite bricht nie. Die alten Seitenfunktionen (karten.seite_bilanz usw.) bleiben unveraendert, bis die Adressen umgeleitet sind.
"""

import datetime
import json
import re
import time
from urllib.parse import urlencode

from .. import abfragen, begruessung, konfig as konfigm, protokoll
from ..auswertung import bestandswahl, bilanz, erfolgsquote, historie, kandidaten, lager, papier, probe, tagesabschluss, versuch
from . import bausteine as b, seiten, vergleichseiten
from .seiten import dauer, e, geld, rahmen, uhr, vor, zahl

NEU_LADEN = 300
ANALYSEN = (("bilanz", "Bilanz"), ("tag", "Tag"), ("historie", "Historie"), ("erfolg", "Erfolgsquote"), ("probe", "Probekonto"), ("versuche", "Versuche"),
            ("vergleich", "Marktvergleich"))
SYSTEM = (("status", "Status"), ("import", "Import"), ("addon", "Addon"))


# ---------------------------------------------------------------------------
# Kleine Hilfen (auch fuer aktivitaetenseiten)
# ---------------------------------------------------------------------------

def _befehl(text):
    """Ein Befehl fuer Hinweise: python -m handel <text> aus dem Quelltext (wie bisher), GROB-Konsole.exe <text> im gebauten Programm."""
    return "%s %s" % ("GROB-Konsole.exe" if konfigm.installiert() else "python -m handel", text)


def adresse(pfad, **werte):
    """Eine Adresse mit Parametern; leere Werte fallen weg. adresse('/analysen', r='historie', a='kaufen')."""
    teile = [(k, str(v)) for k, v in werte.items() if v not in (None, "")]
    return pfad + ("?" + urlencode(teile) if teile else "")


def wahl(q, schluessel, laenge=40):
    """Der Wert eines Adressparameters aus q (erste Werte), gekuerzt; '' wenn er fehlt."""
    w = (q or {}).get(schluessel)
    if isinstance(w, (list, tuple)):
        w = w[0] if w else ""
    return str(w or "").strip()[:laenge]


def wort(text, farbe=""):
    """Ein Zustandswort als Marke (dieselbe Form wie seiten.zustand, aber mit freiem Wort): gruen, gelb, rot, blau, grau."""
    return b.Html("<span class='zustand %s'>%s</span>" % (e(farbe), e(text)))


def fakten(paare):
    """Eckdaten der Aufklappzeile als Liste 'Begriff: Wert'. Werte: Text (wird maskiert) oder Html; leere fallen weg."""
    zeilen = "".join("<dt>%s</dt><dd>%s</dd>" % (e(k), v if isinstance(v, b.Html) else e(v)) for k, v in paare if v not in (None, ""))
    return b.Html("<dl>%s</dl>" % zeilen) if zeilen else b.Html("")


def teil(name, f, *args):
    """Ein Teil einer Seite. Scheitert er, steht der Fehler im Protokoll und an seiner Stelle ein Satz; die Seite bricht nie."""
    try:
        return f(*args)
    except Exception:
        protokoll.fehler("Seite: Teil '%s' nicht gebaut" % name)
        return b.leer("%s lässt sich gerade nicht berechnen. Einzelheiten stehen in daten\\protokoll.log." % name)


def _vorzeichen(kupfer):
    """Ein Betrag mit Farbe: gruen ueber null, rot darunter (Sortierwert bleibt die Zahl)."""
    if kupfer is None:
        return None
    klasse = "rauf" if kupfer > 0 else ("runter" if kupfer < 0 else "leise")
    return (b.Html("<span class='%s'>%s</span>" % (klasse, e(("+" if kupfer > 0 else "") + geld(kupfer)))), kupfer)


def _prozent(x, stellen=0):
    if x is None:
        return None
    return (b.Html(e(("%+.*f %%" % (stellen, x * 100)).replace(".", ",").replace("-", "−"))), x)


def _komma(x, stellen=1):
    return ("%.*f" % (stellen, x)).replace(".", ",") if x is not None else "–"


def _seite(pfad, titel, reiter, aktiv, inhalt, nav, neu_laden=NEU_LADEN, einleitung=""):
    return rahmen("%s · %s" % (titel, dict(reiter)[aktiv]), "<h1>%s</h1>%s%s%s" % (e(titel), einleitung, b.reiter([(k, n, adresse(pfad, r=k)) for k, n in reiter], aktiv),
                                                                                     inhalt or ""), neu_laden=neu_laden, nav=nav)


# ---------------------------------------------------------------------------
# Analysen › Bilanz
# ---------------------------------------------------------------------------

BILANZ_ZEIGE = (("gekauft", "gekauft"), ("ohne-einstand", "ohne Einstand"), ("rest", "Bestand offen"), ("alle", "alle"))
BILANZ_HOECHSTENS = 150


def _bilanz_detail(z):
    f = [("Verkauft beim Händler", ("%s Stück für %s" % (zahl(z["verkauft_haendler"]), geld(z["erloes_haendler"]))) if z["verkauft_haendler"] else None),
         ("Einstand der verkauften", geld(z["einstand_verkauft"]) if z["einstand_verkauft"] else None),
         ("Erlös ohne bekannten Einkauf", ("Gewinn offen für %s Stück (%s Erlös): gefunden, hergestellt oder vor der Aufzeichnung gekauft" % (
             zahl(z["offen_stueck"]), geld(z["offen_erloes"]))) if z["offen"] else None),
         ("Restbestand", ("%s Stück, Einstand %s, heute wert %s (Potenzial, geschätzt)" % (zahl(z["rest_stueck"]), geld(z["rest_einstand"]),
                                                                                     geld(z.get("rest_wert")) if z.get("rest_wert") is not None else "kein Preis"))
          if z["rest_stueck"] else None),
         ("Abgelaufen", ("%s Einstellungen, %s Stück" % (zahl(z["abgelaufen"]), zahl(z["abgelaufen_stueck"]))) if z["abgelaufen"] else None),
         ("Gebühren verloren", (geld(z["gebuehr_geschaetzt"]) + ", geschätzt mit 24 Stunden") if z["gebuehr_geschaetzt"] else None),
         ("AH-Provision", (geld(z.get("provision_geschaetzt")) + ", geschätzt") if z.get("provision_geschaetzt") else None),
         ("Verkäufe am AH", ("%s bis %s" % (uhr(z["erster"]), uhr(z["letzter"]))) if z["erster"] else None)]
    return fakten(f)


def _bilanz_zeile(konfig, markt, z):
    if z["einstand_verkauft"]:
        real = _vorzeichen(z["gewinn"])
        if z["offen"]:
            real = (b.Html(real[0] + b.info("Dazu %s Stück ohne bekannten Einkauf (%s Erlös); ihr Gewinn bleibt offen." % (zahl(z["offen_stueck"]), geld(z["offen_erloes"])))), real[1])
    elif z["offen"]:
        real = b.beleg("offen", "Gewinn offen für %s Stück (%s Erlös): kein Einkauf bekannt, also gefunden, hergestellt oder vor der Aufzeichnung gekauft. "
                                "Die Bilanz rät keinen Einstand." % (zahl(z["offen_stueck"]), geld(z["offen_erloes"])))
    else:
        real = None
    rest_wert = z.get("rest_wert")
    return b.zeile(b.item(konfig, z["item"].split("::")[0], z["name"], markt=markt), z["gekauft"] or None, z["einkauf"] if z["gekauft"] else None,
                   z["verkauft_ah"] or None, z["erloes_ah"] or None, real, z["rest_stueck"] or None,
                   rest_wert if rest_wert is not None else (b.beleg("keine Daten") if z["rest_stueck"] else None),
                   detail=_bilanz_detail(z))


def _bilanz_wochen(con, realm):
    wochen = bilanz.je_woche(con, realm)
    zeilen = [b.zeile(("%d, Woche %d" % (w["jahr"], w["woche"]), w["jahr"] * 100 + w["woche"]), w["erloes_ah"], w["erloes_haendler"], w["einkauf_ah"],
                      w["einkauf_haendler"], _vorzeichen(w["gewinn"]), w["offen_erloes"], w["verkaeufe"], w["abgelaufen"]) for w in wochen]
    return b.tabelle([b.spalte("Woche"), b.spalte("Erlös am AH, netto", "geld"), b.spalte("Erlös bei Händlern", "geld"), b.spalte("Einkauf am AH", "geld"),
                      b.spalte("Einkauf bei Händlern", "geld"),
                      b.spalte("realisiert", "geld", "Erlös der Verkäufe dieser Woche minus deren Einstand, soweit ein Einkauf dazu bekannt ist."),
                      b.spalte("Erlös ohne Einstand", "geld", "Verkauft ohne bekannten Einkauf: Gewinn offen."), b.spalte("Verkaufsbuchungen", "zahl"),
                      b.spalte("Abgelaufen", "zahl")], zeilen, sortierbar=True, kennung="bilanz-wochen",
                     kopf_zusatz=b.info("Eine Trennung nach Flippen, Herstellen und Lagerverkauf und die aktiven Minuten gibt es erst, wenn Empfehlungen und Addon die "
                                        "Geschäfte kennzeichnen. Bisher ist alles Lagerverkauf oder Eigenbedarf."))


def _bilanz_besuche(con, konfig):
    from ..sammler import addon
    try:
        liste = addon.besuche(con)
        zeiten = addon.besuchszeiten(con)
    except Exception:
        return ""
    if not zeiten:
        return ""
    bz = konfig["besuch"]
    f = fakten([("Besuche", "%s, zusammen %s Minuten mit offenem Auktionshaus oder Briefkasten" % (zahl(zeiten["besuche"]), _komma(zeiten["minuten_summe"]))),
                ("Je Besuch", "%s Minuten in der Mitte" % _komma(zeiten["minuten_mitte"])),
                ("Mit Einstellungen", ("%s Besuche, im Mittel %s Minuten je Einstellung" % (zahl(zeiten["mit_einstellungen"]), _komma(zeiten["minuten_je_einstellung"])))
                 if zeiten["mit_einstellungen"] else "eingestellt wurde dabei noch nichts"),
                ("Gerechnet wird mit", "%s Minuten für Wechsel, Post und Blick ins AH, %s je Einstellung (Schätzwerte aus einstellungen.toml); gemessen ist nur die Zeit "
                                       "mit offenem Fenster, ohne Wege und Charakterwechsel; viele der ersten Besuche waren Tests" % (
                                           _komma(bz["minuten_wechsel"] + bz["minuten_post"] + bz["minuten_scan"]), _komma(bz["minuten_je_einstellung"])))])
    zeilen = [b.zeile((e(uhr(g["beginn"])), g["beginn"]), g["charakter"], (e(dauer(g["ah"])), g["ah"]), (e(dauer(g["post"])), g["post"]) if g["post"] else None,
                      g["einstellungen"] or None, g["stueck"] or None, g["wert"] or None, g["gebuehren"] or None) for g in liste[:30]]
    return b.detail("Besuche am Auktionshaus, vom Addon gemessen (%d)" % len(liste), b.Html(f + b.tabelle(
        [b.spalte("Beginn"), b.spalte("Charakter", "item"), b.spalte("Am AH", "zahl"), b.spalte("Am Briefkasten", "zahl"), b.spalte("Einstellungen", "zahl"),
         b.spalte("Stück", "zahl"), b.spalte("Eingestellter Wert", "geld"), b.spalte("Gebühren", "geld")], zeilen,
        stand="die neuesten %d" % len(zeilen), kennung="bilanz-besuche")))


def _bilanz_eichung(con, konfig, realm, markt):
    eich, zus = bilanz.eichung(con, realm, markt)
    if not zus:
        return ""
    f = fakten([("Items", "%d mit mindestens fünf verkauften Stück" % zus["items"]),
                ("Abweichung, nach Erlös gewichtet", "%s %%" % _komma(zus["gewichtet"] * 100)),
                ("Abweichung in der Mitte", "%s %%" % _komma(zus["median_betrag"] * 100)),
                ("Zu hoch, zu tief", "%d Items mehr als 10 %% zu hoch, %d mehr als 10 %% zu tief" % (zus["zu_hoch"], zus["zu_tief"])),
                ("Dein Preis ÷ Normalpreis", "unteres Viertel %s, Mitte %s, oberes Viertel %s; das Programm rechnet mit 0,85, 0,95 und 1,02" % (
                    _komma(zus["faktor_unten"], 2), _komma(zus["faktor_mitte"], 2), _komma(zus["faktor_oben"], 2))),
                ("Methode", "Erzielter Nettopreis je Stück gegen die Schätzung des Programms (95 % des Normalpreises, nach Provision). Der Vergleich geht über zwei "
                            "Zeiträume: Die Verkäufe liegen zurück, der Normalpreis ist von heute. Items mit Varianten sind ausgenommen.")])
    zeilen = [b.zeile(b.item(konfig, z["item"], z["name"], z["qualitaet"], markt=markt), z["stueck"], int(z["erzielt"]), z["schaetzung"],
                      (b.Html("<span class='%s'>%s</span>" % ("t-gelb" if abs(z["abweichung"]) > 0.10 else "", _prozent(z["abweichung"])[0])), z["abweichung"]),
                      (_komma(z["faktor"], 2), z["faktor"]), (e("%s – %s" % (uhr(z["erster"]), uhr(z["letzter"]))), z["erster"])) for z in eich]
    return b.detail("Wie gut trifft die Preisschätzung? (%d Items)" % len(eich), b.Html(f + b.tabelle(
        [b.spalte("Item", "item"), b.spalte("Verkauft", "zahl"), b.spalte("Erzielt je Stück, netto", "geld"), b.spalte("Schätzung", "geld"),
         b.spalte("Abweichung", "zahl"), b.spalte("Dein Preis ÷ Normalpreis", "zahl"), b.spalte("Zeitraum der Verkäufe")], zeilen, sortierbar=True, kennung="bilanz-eichung")))


def _reiter_bilanz(con, konfig, jetzt, q):
    realm = konfig["markt"]["tsm_realm"]
    markt = lager.Markt(con, konfig)
    alle = bilanz.je_item(con, realm, markt)
    if not alle:
        return b.leer("Noch keine Buchhaltung gelesen.")
    s = bilanz.summen(alle)
    t = [seiten.kacheln([
        ("Realisiert", e(geld(s["gewinn"])), "dazu %s Erlös ohne Einstand" % geld(s["offen_erloes"], "kurz"), "gruen" if s["gewinn"] > 0 else ("rot" if s["gewinn"] < 0 else "")),
        ("Erlös am AH, netto", e(geld(s["erloes_ah"])), "nach Provision, wie TSM bucht", "", "aktion_verkaufen"),       # Symbol wie GrobAnalysen.lua
        ("AH-Provision", e(geld(s["provision_geschaetzt"])), "geschätzt: 5 % vom Brutto"),
        ("Gebühren verloren", e(geld(s["gebuehr_geschaetzt"])), "%s abgelaufen, geschätzt mit 24 h" % zahl(s["abgelaufen"])),
        ("Restbestand, Potenzial", e(geld(s["rest_wert"])), "%s Stück, Einstand %s" % (zahl(s["rest_stueck"]), geld(s["rest_einstand"], "kurz")))])]
    zeige = wahl(q, "zeige", 20)
    zeige = zeige if zeige in dict(BILANZ_ZEIGE) else "gekauft"
    teil_ = {"gekauft": [z for z in alle if z["gekauft"]], "ohne-einstand": [z for z in alle if z["offen"]],
             "rest": [z for z in alle if z["rest_stueck"]], "alle": alle}[zeige]
    t.append(b.filterleiste([("Zeige", [("%s (%s)" % (n, zahl(len({"gekauft": [1 for z in alle if z["gekauft"]], "ohne-einstand": [1 for z in alle if z["offen"]],
                                                                       "rest": [1 for z in alle if z["rest_stueck"]], "alle": alle}[k]))), adresse("/analysen", r="bilanz", zeige=k), k == zeige)
                                         for k, n in BILANZ_ZEIGE])]))
    gezeigt = teil_ if wahl(q, "n", 5) == "alle" else teil_[:BILANZ_HOECHSTENS]
    t.append(b.tabelle(
        [b.spalte("Item", "item"), b.spalte("gekauft", "zahl", "Stück, am AH und bei Händlern."),
         b.spalte("Einstand", "geld", "Bezahlt für die gekauften Stück. Welcher Teil den verkauften zugeordnet ist (ältester Einkauf zuerst), steht unter ▸."),
         b.spalte("verkauft", "zahl", "Stück am AH; beim Händler unter ▸."), b.spalte("Erlös", "geld", "Am AH, netto nach Provision, wie TSM bucht."),
         b.spalte("realisiert", "geld", "Erlös minus Einstand der verkauften Stück, nur soweit ein Einkauf bekannt ist. „offen“: kein Einkauf bekannt; die Bilanz rät keinen "
                                        "Einstand. Die geschätzten Gebühren sind nicht abgezogen."),
         b.spalte("offen (Stück)", "zahl", "Gekauft und laut Buchhaltung nicht wieder verkauft. Verarbeitete oder verbrauchte Ware steht hier noch."),
         b.spalte("offener Wert", "geld", "Potenzial, kein Gewinn: der Rest zum heutigen Normalpreis nach Provision oder zum Händlerpreis, was höher ist.")],
        [_bilanz_zeile(konfig, markt, z) for z in gezeigt], titel="Je Item",
        stand=b.Html(e("die %d mit dem höchsten Erlös von %s · " % (len(gezeigt), zahl(len(teil_)))) + "<a href='%s'>alle zeigen</a>" % e(adresse("/analysen", r="bilanz", zeige=zeige, n="alle")))
        if len(teil_) > len(gezeigt) else "%s Items" % zahl(len(teil_)),
        leer_text="Kein Item in dieser Auswahl.", sortierbar=True, filterbar=True, kennung="bilanz",
        kopf_zusatz=b.info("Je Item gehen Käufe und Verkäufe in zeitlicher Folge durch; der älteste Einkauf wird zuerst ausgebucht. Einen Einstand, den niemand kennt, "
                           "rät die Bilanz nicht. Quelle: TSM-Buchhaltung.")))
    t.append("<h2>Weitere Auswertungen</h2>")
    t.append(b.detail("Je Woche", _bilanz_wochen(con, realm)))
    t.append(teil("Besuche", _bilanz_besuche, con, konfig) or "")
    t.append(teil("Eichung", _bilanz_eichung, con, konfig, realm, markt) or "")
    return "".join(str(x) for x in t)


# ---------------------------------------------------------------------------
# Analysen › Tag (Tagesabschluss)
# ---------------------------------------------------------------------------

STATUS_FARBE = {"verkauft": "gruen", "ausgeführt": "gruen", "erledigt": "gruen", "eingestellt": "gelb", "später empfohlen": "gelb", "teilweise": "gelb",
                "offen": "grau", "nicht ausgeführt": "grau", "gehalten": "grau", "verfallen": "grau", "abgelehnt": "grau"}
STATUS_WORT = {"offen": "noch offen", "später empfohlen": "später empfohlen"}
ART_RUNDE = {"angeln": "Angeln", "bergbau": "Bergbau", "dungeon": "Dungeon"}


def _tag_wahl(q, jetzt):
    tag = wahl(q, "tag", 10)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", tag):
        try:
            d = datetime.date.fromisoformat(tag)
            if d <= datetime.date.fromtimestamp(jetzt):
                return d
        except ValueError:
            pass
    return datetime.date.fromtimestamp(jetzt)


def _tag_kurz(d):
    return "%d.%d." % (d.day, d.month)


def _tag_leiste(d, jetzt):
    heute = datetime.date.fromtimestamp(jetzt)
    link = lambda x: adresse("/analysen", r="tag", tag="" if x == heute else x.isoformat())
    tage = [heute - datetime.timedelta(days=i) for i in range(6, -1, -1)]
    if d not in tage:
        tage = [d - datetime.timedelta(days=1), d] + ([d + datetime.timedelta(days=1)] if d < heute else []) + [heute]
    wahl_ = [("‹ früher", link(min(tage) - datetime.timedelta(days=1)), False)]
    wahl_ += [("heute" if x == heute else "%s %s" % (tagesabschluss.wochenplan.WOCHENTAGE[x.weekday()][:2] if hasattr(tagesabschluss, "wochenplan") else "", _tag_kurz(x)),
               link(x), x == d) for x in tage]
    return b.filterleiste([("Tag", [(w.strip(), h, an) for w, h, an in wahl_])])


def _item_dict(konfig, x, markt=None):
    return b.item(konfig, x.get("schluessel") or x.get("item"), x.get("name") or x.get("item"), x.get("qualitaet"), markt=markt)


def _reiter_tag(con, konfig, jetzt, q):
    from ..auswertung import wochenplan
    d = _tag_wahl(q, jetzt)
    a = tagesabschluss.abschluss(con, konfig, jetzt, None if d == datetime.date.fromtimestamp(jetzt) else d.isoformat())
    markt = None
    try:
        markt = lager.Markt(con, konfig)
    except Exception:
        pass
    tag = datetime.date.fromisoformat(a["tag"])
    kopf = "%s %s%s" % (wochenplan.WOCHENTAGE[tag.weekday()], "%d.%d.%d" % (tag.day, tag.month, tag.year),
                        (" · bis jetzt (%s)" % time.strftime("%H:%M", time.localtime(a["bis"]))) if a["laeuft"] else "")
    heute = datetime.date.fromtimestamp(jetzt)
    leiste = [("‹ Vortag", adresse("/analysen", r="tag", tag=(tag - datetime.timedelta(days=1)).isoformat()), False)]
    for i in range(6, -1, -1):
        x = heute - datetime.timedelta(days=i)
        leiste.append(("heute" if x == heute else "%s %s" % (wochenplan.WOCHENTAGE[x.weekday()][:2], _tag_kurz(x)),
                       adresse("/analysen", r="tag", tag="" if x == heute else x.isoformat()), x == tag))
    t = [b.filterleiste([("Tag", leiste)]),
         "<h2>Tagesabschluss %s%s</h2>" % (e(kopf), b.info("Nur Fakten aus deiner TSM-Buchhaltung, den Goldständen und dem Journal. Die Goldstände von TSM sind auf ganze "
                                                          "Gold gerundet. Der Tag läuft von Mitternacht bis Mitternacht. Abgerufen %s." % uhr(jetzt)))]
    g, v, k, geb = a["gold"], a["verkauft"], a["gekauft"], a["gebuehren"]
    leer = g["differenz"] is None and not v["anzahl"] and not a["haendler_verkauf"]["anzahl"] and not (k["versorgung"]["anzahl"] or k["andere"]["anzahl"]) \
        and not geb["abgelaufen"] and not a["runden"] and not a["empfehlungen"]["zeilen"] and not a["zettel"] and not a["verbrauch"]
    if leer:
        t.append(b.leer("Für diesen Tag liegt nichts vor."))
        return "".join(t)
    diff = g["differenz"]
    t.append(seiten.kacheln([
        ("Gold am Abend" if not a["laeuft"] else "Gold jetzt", e(geld(g["ende"])), "am Morgen %s, alle Charaktere" % geld(g["anfang"], "kurz")),
        ("Unterschied", e(("+" if diff and diff > 0 else "") + geld(diff)) if diff is not None else "–", "jetzt minus Morgen" if a["laeuft"] else "Abend minus Morgen",
         "gruen" if diff and diff > 0 else ("rot" if diff and diff < 0 else "")),
        ("Verkauft am AH", e(geld(v["netto"])), "%d Verkäufe, %s Stück, netto" % (v["anzahl"], zahl(v["stueck"])), "", "aktion_verkaufen"),
        ("Gekauft", e(geld(k["kupfer"])), "davon Versorgung %s" % geld(k["versorgung"]["kupfer"], "kurz"), "", "aktion_kaufen"),
        ("Gebühren verloren", e(geld(geb["kupfer"])), "%d abgelaufen, geschätzt" % geb["abgelaufen"])]))
    # Gold je Charakter und woher der Unterschied kommt
    if g["je_charakter"]:
        zeilen = [b.zeile(c["charakter"].split("-")[0] + (" (erster Stand des Tages)" if c["charakter"] in g["ohne_anfang"] else ""), c["anfang"], c["ende"], _vorzeichen(c["differenz"]))
                  for c in g["je_charakter"]]
        t.append(b.tabelle([b.spalte("Charakter", "item"), b.spalte("Morgen", "geld"), b.spalte("jetzt" if a["laeuft"] else "Abend", "geld"), b.spalte("Unterschied", "geld")], zeilen, titel="Gold", kennung="tag-gold"))
        posten = [("Verkauft am AH, nach Provision", v["netto"]), ("Verkauft an Händler", a["haendler_verkauf"]["kupfer"]), ("Geld erhalten (Post)", a["geld"]["einnahmen"]),
                  ("Gekauft", -k["kupfer"]), ("Porto, Reparatur, Überweisungen", -a["geld"]["ausgaben"])]
        zeilen = [b.zeile(n, _vorzeichen(w)) for n, w in posten if w] + [b.zeile(b.Html("<b>Erklärt durch Buchungen</b>"), _vorzeichen(a["erklaert"])),
                                                                         b.zeile(b.Html("Rest" + b.info("Beute, Questgold, nicht gebuchte Einstellgebühren, Rundung und Gold, das zu "
                                                                                                        "einer anderen Zeit gebucht als angekommen ist.")), _vorzeichen(a["rest"]))]
        t.append(b.tabelle([b.spalte("Woher der Unterschied kommt"), b.spalte("Betrag", "geld")], zeilen, kennung="tag-herkunft"))
    else:
        t.append(b.leer("Für diesen Tag ist kein Goldstand bekannt."))
    # Verkauft
    hv = a["haendler_verkauf"]
    stand = "%d Verkäufe, %s Stück · brutto %s, Provision %s, netto %s%s" % (v["anzahl"], zahl(v["stueck"]), geld(v["brutto"]), geld(v["provision"]), geld(v["netto"]),
                                                                             (" · an Händler %s Stück für %s" % (zahl(hv["stueck"]), geld(hv["kupfer"]))) if hv["anzahl"] else "")
    t.append(b.tabelle([b.spalte("Item", "item"), b.spalte("Stück", "zahl"), b.spalte("Netto", "geld")],
                       [b.zeile(_item_dict(konfig, x, markt), x["stueck"], x["netto"]) for x in v["items"]], titel="Verkauft am AH", stand=stand,
                       leer_text="An diesem Tag nichts am AH verkauft.", sortierbar=True, kennung="tag-verkauft"))
    # Gekauft (eine Tabelle, Zweck als Spalte)
    zeilen = [b.zeile(_item_dict(konfig, x, markt), zweck, x["quelle"], x["stueck"], x["kupfer"]) for zweck, teil_ in (("Versorgung", k["versorgung"]), ("anderes", k["andere"]))
              for x in teil_["items"]]
    t.append(b.tabelle([b.spalte("Item", "item"), b.spalte("Zweck"), b.spalte("Wo"), b.spalte("Stück", "zahl"), b.spalte("Bezahlt", "geld")], zeilen, titel="Gekauft",
                       stand="Versorgung %s · anderes %s" % (geld(k["versorgung"]["kupfer"]), geld(k["andere"]["kupfer"])), leer_text="An diesem Tag nichts gekauft.",
                       sortierbar=True, kennung="tag-gekauft"))
    if a["zettel"]:
        t.append(b.tabelle([b.spalte("Item", "item"), b.spalte("Regel"), b.spalte("Auf dem Zettel", "zahl"), b.spalte("Bis je Stück", "geld", geldart="genau"),
                            b.spalte("Am selben Tag gekauft", "zahl")],
                           [b.zeile(_item_dict(konfig, dict(item=z["item"], name=z["name"]), markt), z["regel"], z["menge"], z["grenze"], z["gekauft"]) for z in a["zettel"]],
                           titel="Einkaufszettel der Versorgung", kennung="tag-zettel"))
    if geb["abgelaufen"] or geb["abgebrochen"]:
        t.append("<p class='leise'>Abgelaufen: %d Auktionen%s; ihre Einstellgebühr ist weg, geschätzt %s bei 24 Stunden Laufzeit.</p>" % (
            geb["abgelaufen"], (", %d abgebrochen" % geb["abgebrochen"]) if geb["abgebrochen"] else "", e(geld(geb["kupfer"]))))
    if a["runden"]:
        t.append(b.tabelle([b.spalte("Tätigkeit", symbole=("taetigkeit",)), b.spalte("Runden", "zahl"), b.spalte("Aktive Zeit", "zahl"), b.spalte("Münzgold", "geld"),
                            b.spalte("Beute, geschätzt", "geld", "Zum heutigen Schätzwert; die Beute ist noch nicht verkauft."),
                            b.spalte("Gold je Stunde", "geld", "Münzgold plus Beute zum heutigen Schätzwert, geteilt durch die aktive Zeit.")],
                           [b.zeile(ART_RUNDE.get(r["art"], r["art"]), r["runden"], (e(dauer(r["zeit_s"])), r["zeit_s"]), r["muenzen"], r["wert"],
                                    r["je_stunde_geschaetzt"] if r["je_stunde_geschaetzt"] is not None else b.beleg("zu kurz")) for r in a["runden"]],
                           titel="Runden", kennung="tag-runden"))
    em = a["empfehlungen"]
    if em["zeilen"]:
        t.append(b.detail("Empfehlungen des Tages (%d)" % len(em["zeilen"]), b.tabelle([b.spalte("Aktion", "aktion"), b.spalte("Item", "item"), b.spalte("Menge", "zahl"), b.spalte("Ausgang", "zustand")],
                           [b.zeile(historie.ART_NAME.get(z["art"], z["art"]), _item_dict(konfig, dict(item=z["item"], name=z["name"]), markt), z["menge"],
                                    wort(STATUS_WORT.get(z["status"], z["status"]), STATUS_FARBE.get(z["status"], "grau"))) for z in em["zeilen"]],
                           titel="Empfehlungen des Tages", stand=", ".join("%d %s" % (n, STATUS_WORT.get(s, s)) for s, n in sorted(em["je_status"].items(), key=lambda x: -x[1])),
                           sortierbar=True, kennung="tag-empfehlungen")))
    if a["verbrauch"]:
        t.append(b.tabelle([b.spalte("Item", "item"), b.spalte("Benutzt", "zahl")], [b.zeile(_item_dict(konfig, x, markt), x["anzahl"]) for x in a["verbrauch"]],
                           titel="Verbraucht", stand="laut Journal des Addons", kennung="tag-verbrauch"))
    if a["ungenutzt"]:
        t.append(b.detail("Nachrechnung: nicht genutzte Hinweise (%d)" % len(a["ungenutzt"]), b.Html(
            "<p>Nur Hinweise, die das Programm an diesem Tag selbst gezeigt hat, deren Menge laut Orderbuch kaufbar war und die nach dem späteren Preisverlauf "
            "aufgegangen wären. Das ist eine Nachrechnung, kein echter Verkauf.</p>" + b.tabelle(
                [b.spalte("Item", "item"), b.spalte("Menge", "zahl"), b.spalte("Bis je Stück", "geld", geldart="genau"), b.spalte("Einsatz", "geld", geldart="genau"),
                 b.spalte("Erwartet", "geld")],
                [b.zeile(_item_dict(konfig, dict(item="i:%d" % c["item_id"], name=c["name"]), markt), c["menge"], c["kaufgrenze"], c["einsatz"], c["erwartet"])
                 for c in a["ungenutzt"]], kennung="tag-ungenutzt"))))
    return "".join(str(x) for x in t)


# ---------------------------------------------------------------------------
# Analysen › Historie
# ---------------------------------------------------------------------------

HISTORIE_ZEITRAUM = (("1", "heute"), ("7", "7 Tage"), ("30", "30 Tage"))
HISTORIE_HOECHSTENS = 400


def _historie_ausgefuehrt(z):
    if z["art"] == "einstellen":
        return ("%s Stück eingestellt %s" % (zahl(z["eingestellt"]), uhr(z["ausgefuehrt"]))) if z["eingestellt"] else "nicht beobachtet"
    if z["art"] == "verarbeiten":
        return b.Html("<a href='/chargen#c%d'>Charge %d</a> %s" % (z["charge"], z["charge"], e(uhr(z["ausgefuehrt"])))) if z["charge"] else "keine Charge"
    return None


def _historie_ausgang(z):
    if z["art"] == "einstellen" and z["verkauft"]:
        return "%s Stück für %s netto" % (zahl(z["verkauft"]), geld(z["erloes"]))
    if z["art"] == "haendler" and z["verkauft"]:
        return "%s Stück für %s" % (zahl(z["verkauft"]), geld(z["erloes"]))
    if z["art"] == "halten" and z["spaeter"]:
        return "zum Einstellen empfohlen %s" % uhr(z["spaeter"])
    return None


def _historie_detail(z):
    try:
        warum = [w for w in json.loads(z.get("warum") or "[]") if w]
    except (TypeError, ValueError):
        warum = []
    f = [("Grund", z.get("grund")), ("Zweck", z.get("zweck")), ("Topf", z.get("topf")), ("Quelle", z.get("quelle")),
         ("Erwartet", ("+ " + geld(z["erwartet"])) if z.get("erwartet") is not None else None),
         ("Alternative", ((z.get("alternative") or "") + ((" " + geld(z["alternative_kupfer"])) if z.get("alternative_kupfer") else "")) or None),
         ("Preis je Stück", geld(z["preis"]) if z.get("preis") else None), ("Höchsteinsatz", geld(z["einsatz"]) if z.get("einsatz") else None),
         ("Zielbestand", ("%s Stück%s" % (zahl(z["zielbestand"]), (", Bestand %s" % zahl(z["bestand"])) if z.get("bestand") is not None else "")) if z.get("zielbestand") is not None else None),
         ("Gültig bis", uhr(z["gueltig_bis"]) if z.get("gueltig_bis") else None), ("Beleg", z.get("beleg")),
         ("Ausgeführt", _historie_ausgefuehrt(z)), ("Ausgang", _historie_ausgang(z)),
         ("Zuletzt gesehen", uhr(z["zuletzt"]) if z.get("zuletzt") else None),
         ("Datenstand", uhr(z["datenstand"]) if z.get("datenstand") else None),
         ("Regeln", ("Fassung %s von einstellungen.toml" % z["regel"]) if z.get("regel") else None)]
    return b.Html(("<ul>%s</ul>" % "".join("<li>%s</li>" % e(w) for w in warum) if warum else "") + fakten(f))


def _reiter_historie(con, konfig, jetzt, q):
    zeilen = historie.liste(con, konfig, jetzt)
    if zeilen is None:
        return b.leer("Die Tabelle für die Historie gibt es noch nicht; sie entsteht beim nächsten Start des Sammlers.")
    s = historie.summen(zeilen)
    erste = min((z["erstmals"] for z in zeilen), default=None)
    abw = ""
    if s["erwartet"]:
        d = (s["erzielt"] - s["erwartet"]) / s["erwartet"] * 100
        abw = "%s%.0f %% gegen erwartet %s" % ("+" if d >= 0 else "−", abs(d), geld(s["erwartet"]))
    t = [seiten.kacheln([
        ("Empfehlungen", zahl(s["alle"] - s["uebersprungen"]), ("seit %s, %s übersprungen" % (uhr(erste), zahl(s["uebersprungen"]))) if erste else "noch keine festgehalten"),
        ("Einstellen empfohlen", zahl(s["einstellen"]), "%s eingestellt oder verkauft" % zahl(s["eingestellt"]), "gruen" if s["eingestellt"] else ""),
        ("Davon verkauft", zahl(s["verkauft"]), ("%s Stück" % zahl(s["stueck"])) if s["verkauft"] else "noch kein Verkauf zugeordnet"),
        ("Erzielt, netto", e(geld(s["erzielt"])) if s["verkauft"] else "–", abw or "Vergleich mit dem ersten Verkauf"),
        ("Nicht ausgeführt", zahl(s["nicht"]), "nach vier Tagen ohne Einstellung oder Verkauf")])]
    a, st, zr, zw = wahl(q, "a", 20), wahl(q, "s", 30), wahl(q, "t", 3), wahl(q, "z", 20)
    zr = zr if zr in dict(HISTORIE_ZEITRAUM) else "30"
    arten = sorted({z["art"] for z in zeilen}, key=lambda x: list(historie.ART_NAME).index(x) if x in historie.ART_NAME else 99)
    stati = sorted({z["status"] for z in zeilen})
    zwecke = sorted({z.get("zweck") for z in zeilen if z.get("zweck")})

    def link(**neu):
        w = dict(a=a, s=st, t="" if zr == "30" else zr, z=zw)
        w.update(neu)
        return adresse("/analysen", r="historie", **w)
    gruppen = [("Aktion", [("alle", link(a=""), not a)] + [(historie.ART_NAME.get(x, x), link(a=x), a == x) for x in arten]),
               ("Ausgang", [("alle", link(s=""), not st)] + [(STATUS_WORT.get(x, x), link(s=x), st == x) for x in stati]),
               ("Zeitraum", [(n, link(t="" if k == "30" else k), zr == k) for k, n in HISTORIE_ZEITRAUM])]
    if zwecke:
        gruppen.append(("Zweck", [("alle", link(z=""), not zw)] + [(x, link(z=x), zw == x) for x in zwecke]))
    t.append(b.filterleiste(gruppen))
    seit = jetzt - int(zr) * 86400 if zr != "1" else int(time.mktime(datetime.date.fromtimestamp(jetzt).timetuple()))
    auswahl = [z for z in zeilen if z["erstmals"] >= seit and (not a or z["art"] == a) and (not st or z["status"] == st) and (not zw or z.get("zweck") == zw)]
    markt = None
    try:
        markt = lager.Markt(con, konfig)
    except Exception:
        pass
    reihen = []
    for z in auswahl[:HISTORIE_HOECHSTENS]:
        grenze = z.get("grenze") if z.get("grenze") is not None else z.get("preis")
        reihen.append(b.zeile((e(uhr(z["erstmals"])), z["erstmals"]), historie.ART_NAME.get(z["art"], z["art"]), b.item(konfig, z["item"], z["name"] or z["item"], markt=markt),
                              z["menge"], grenze or None, z["charakter"] or None, wort(STATUS_WORT.get(z["status"], z["status"]), STATUS_FARBE.get(z["status"], "grau")),
                              z["gesehen"], detail=_historie_detail(z)))
    t.append(b.tabelle(
        [b.spalte("Zeit", "text", "Erstes Mal an diesem Tag; die Werte der Zeile sind die von diesem Zeitpunkt."), b.spalte("Aktion", "aktion"), b.spalte("Item", "item"),
         b.spalte("Menge", "zahl"), b.spalte("Grenze", "geld", geldart="genau", info="Je Stück: die Preisgrenze der Empfehlung, bei älteren Zeilen der empfohlene Preis."),
         b.spalte("Charakter", "item"), b.spalte("Ausgang", "zustand", "Aus dem Addon (beobachtete Einstellungen), der TSM-Buchhaltung (Verkäufe) und den Chargen; erst nach "
                                                              "Post holen und /reload. Nicht ausgeführt: nach vier Tagen ohne Einstellung oder Verkauf."),
         b.spalte("gesehen", "zahl", "Wie oft die Empfehlung an diesem Tag erneut berechnet wurde.")],
        reihen, titel="Empfohlen und was daraus wurde",
        stand=("die neuesten %d von %s" % (HISTORIE_HOECHSTENS, zahl(len(auswahl)))) if len(auswahl) > HISTORIE_HOECHSTENS else "%s Zeilen" % zahl(len(auswahl)),
        leer_text="Nichts in dieser Auswahl." if zeilen else "Noch nichts festgehalten. Der Sammler schreibt die erste Zeile, sobald sich Preise, Lager oder eine Prüfung ändern.",
        sortierbar=True, filterbar=True, kennung="historie",
        kopf_zusatz=b.info("So wird zugeordnet: nach Item, Charakter und Zeit, nicht nach einzelner Auktion. Eine Einstellung zählt zur jüngsten Empfehlung der letzten "
                           "36 Stunden, ein Verkauf zur jüngsten der letzten vier Tage; jede Buchung zählt nur einmal. „Nicht beobachtet“ heißt: Das Addon hat keine "
                           "Einstellung gemeldet. „Erwartet“ ist beim Einstellen das Mehr gegenüber dem Händler, beim Verarbeiten das Mehr gegenüber dem Direktverkauf "
                           "der Zutaten, beim Händler der sichere Erlös. „Regeln“ ist die Fassung von einstellungen.toml. Früheres trägt die Historie nicht nach.")))
    t.append("<p class='unter-tabelle'><span>Kaufsignale stehen nicht hier: Das Probekonto hält jede Gelegenheit fest, auch die abgelehnten.</span>%s</p>"
             % b.verweis("Probekonto", "/analysen?r=probe"))
    return "".join(str(x) for x in t)


# ---------------------------------------------------------------------------
# Analysen › Erfolgsquote (Roadmap C1)
# ---------------------------------------------------------------------------

def _datum(t):
    return time.strftime("%d.%m.", time.localtime(t)) if t else "–"


def _zeitraum(r):
    if not r.get("erster"):
        return None
    a, z = _datum(r["erster"]), _datum(r["letzter"])
    return (a if a == z else "%s–%s" % (a, z), r["erster"])


def _quote_zelle(q, richtig, faelle, r, was="richtig"):
    """Quote mit Info-Zeichen (Zaehler, Nenner, Zeitraum); unter der Mindestzahl "zu wenig Fälle"."""
    zr = _zeitraum(r)
    satz = "%s von %s abgeschlossenen Fällen %s" % (zahl(richtig), zahl(faelle), was)
    if zr:
        satz += ", Fälle vom %s" % zr[0]
    if r.get("offen") and r.get("naechster"):
        satz += "; %s noch offen (der nächste schließt am %s)" % (zahl(r["offen"]), _datum(r["naechster"]))
    satz += ". Eine Quote gibt es ab %d abgeschlossenen Fällen; sie wirkt nicht auf den Rang." % erfolgsquote.MIN_FAELLE
    if q is None:
        return b.Html("<span class='leise'>zu wenig Fälle</span>" + b.info(satz)), -1
    return b.Html(e("%d %%" % round(q * 100)) + b.info(satz)), q


def _erfolg_detail(r):
    f = [("Messweg", r["messweg"]), ("Richtig heißt", r["richtig_heisst"]), ("Von dir getan heißt", r["getan_heisst"]),
         ("Empfohlen", ("%s Fälle" % zahl(r["empfohlen"])) if r.get("empfohlen") is not None else None),
         ("Abgeschlossen und messbar", ("%s, davon %s richtig" % (zahl(r["faelle"]), zahl(r["richtig"]))) if r.get("empfohlen") is not None else None),
         ("Von dir getan", ("%s, davon %s richtig" % (zahl(r["getan_faelle"]), zahl(r["getan_richtig"]))) if r.get("getan_faelle") is not None else
          "nicht messbar: Dieser Messweg ordnet keine eigenen Käufe oder Verkäufe zu"),
         ("Nicht messbar", ("%s Fälle" % zahl(r["nicht_messbar"])) if r.get("nicht_messbar") else None),
         ("Noch offen", ("%s Fälle, der nächste schließt am %s" % (zahl(r["offen"]), _datum(r["naechster"]))) if r.get("offen") and r.get("naechster") else
          (("%s Fälle" % zahl(r["offen"])) if r.get("offen") else None)),
         ("Zeitraum", ("%s (Fälle der letzten %d Tage)" % (_zeitraum(r)[0], erfolgsquote.TAGE)) if r.get("erster") else None)]
    return fakten(f)


def _erfolg_methode(d):
    return fakten([
        ("Nur Anzeige", "Die Quote ändert weder den Rang noch eine Empfehlung. Gemessen wird nur mit Ausgängen, die das Programm ohnehin festhält."),
        ("Engine, 7 Tage", "Jede Entscheidung bekommt nach 7 Tagen ihren Ausgang. Ein Fall ist die erste Entscheidung einer Einheit je Tag und Art. Verglichen "
                           "wird der gewählte Plan mit dem Zweitbesten; gehaltene Ware zählt mit dem Angebotspreis (niedrigstes Angebot, kein Verkauf) am Horizont, Kauf und Verkauf wie "
                           "gerechnet. Richtig: höchstens die Wesentlichkeit dahinter (wie im Backtest). Ohne gehaltenen Teil ist nichts Echtes gemessen: "
                           "„nicht messbar“. „Unklar“ hat kein Urteil (%s Fälle)." % zahl(d["unklar"])),
        ("Halten oder Egal", "Die Art folgt dem Urteil, nicht dem angezeigten Wort: Steht „halten“ mit dem Urteil „kein wesentlicher Unterschied“ da, "
                             "zählt die Zeile unter Egal, denn dann ist richtig, dass am Horizont wirklich kein Unterschied war. Unter Halten stehen nur "
                             "Zeilen, in denen Halten klar vorn lag."),
        ("Rechnung, 72 Std.", "Festgehaltene Rechnungen der Investition (ein Fall je Rezept und Tag) mit dem Urteil „lohnt“, gegen die späteren Angebote."),
        ("Marktstand, 72 Std.", "Festgehaltene Marktchancen (ein Fall je Item und Tag), gegen die späteren Angebote. Angebotspreise sind keine Verkäufe."),
        ("Addon und Buchhaltung", "Nur was du eingestellt hast: Einstellung vom Addon gesehen, Verkauf laut Buchhaltung binnen vier Tagen."),
        ("Von dir getan", "Laut Buchhaltung und Kaufbelegen bis zum Horizont, ohne einzelne Auktionen zuzuordnen."),
        ("Umgesetzt", "Der festgehaltene Ausgang der Historie: erledigt, teilweise, verfallen; Herstellen zählt nur angelegte Chargen. Nachsehen und Halten "
                      "hinterlassen keine Spur und fehlen darum.")])


def _reiter_erfolg(con, konfig, jetzt, q):
    d = erfolgsquote.stand(con, konfig, jetzt)
    arten, um = d["arten"], d["umsetzung"]
    mit_quote = [r for r in arten if r["quote"] is not None or r["getan_quote"] is not None]
    abgeschlossen = sum(r["faelle"] for r in arten) + sum(r["getan_faelle"] or 0 for r in arten if r["empfohlen"] is None)
    offen = sum(r["offen"] for r in arten)
    naechster = min((r["naechster"] for r in arten if r["naechster"]), default=None)
    engine = [r for r in arten if r["quelle"] == "engine"]
    e_fertig = sum(r["faelle"] + r["nicht_messbar"] for r in engine)
    e_naechster = min((r["naechster"] for r in engine if r["naechster"]), default=None)
    u_ab = sum(x["abgeschlossen"] for x in um)
    u_ja = sum(x["ja"] + x["teilweise"] for x in um)
    u_q = erfolgsquote.quote(u_ja, u_ab)
    t = ["<p class='leise'>Wie oft lag eine Empfehlung nach ihrem Horizont richtig? Nur zur Ansicht: Die Quote ändert weder Rang noch Empfehlungen. „Halten“ ohne wesentlichen Unterschied steht unter Egal.</p>",
         seiten.kacheln([
             ("Arten mit Quote", "%d von %d" % (len(mit_quote), len(arten)), "ab %d abgeschlossenen Fällen je Art" % d["min_faelle"], "gruen" if mit_quote else ""),
             ("Abgeschlossen", zahl(abgeschlossen), ("%s nicht messbar" % zahl(sum(r["nicht_messbar"] for r in arten))) if any(r["nicht_messbar"] for r in arten)
              else "alle messbar"),
             ("Noch offen", zahl(offen), ("nächster Abschluss %s" % _datum(naechster)) if naechster else "nichts offen"),
             ("Engine", ("%s Fälle fertig" % zahl(e_fertig)) if e_fertig else ("ab %s" % _datum(e_naechster) if e_naechster else "noch nichts"),
              "Ausgang 7 Tage nach der Entscheidung", "" if e_fertig else "gelb"),
             ("Von dir umgesetzt", ("%d %%" % round(u_q * 100)) if u_q is not None else "zu wenig Fälle", "%s von %s abgeschlossenen Empfehlungen" % (zahl(u_ja), zahl(u_ab)))])]
    reihen = []
    for r in arten:
        programm = r["empfohlen"] is not None
        reihen.append(b.zeile(
            r["name"], r["messweg"], r["empfohlen"] if programm else None, r["faelle"] if programm else None,
            _quote_zelle(r["quote"], r["richtig"], r["faelle"], r) if programm else None,
            r["getan_faelle"], _quote_zelle(r["getan_quote"], r["getan_richtig"], r["getan_faelle"], r) if r["getan_faelle"] is not None else None,
            r["offen"] or None, _zeitraum(r), detail=_erfolg_detail(r), leise=not (r["empfohlen"] or r["getan_faelle"] or r["offen"])))
    t.append(b.tabelle(
        [b.spalte("Art", "aktion"), b.spalte("Messweg", "zustand", "Woran gemessen wird und nach welcher Zeit. Einzelheiten unter ▸ und unten."),
         b.spalte("Empfohlen", "zahl", "Fälle, die das Programm empfahl (je Einheit oder Item und Tag einer)."),
         b.spalte("Abgeschlossen", "zahl", "Horizont vorbei und messbar."),
         b.spalte("Richtig", "zahl", "Anteil richtig unter den abgeschlossenen; unter fünf Fällen „zu wenig Fälle“. Zähler und Nenner am Info-Zeichen."),
         b.spalte("Von dir getan", "zahl", "Davon abgeschlossene Fälle, in denen du es laut Buchhaltung, Kaufbelegen oder Addon wirklich getan hast."),
         b.spalte("Richtig, getan", "zahl", "Anteil richtig unter dem, was du getan hast."),
         b.spalte("Offen", "zahl", "Horizont noch nicht vorbei."), b.spalte("Zeitraum", "text", "Erster und letzter Fall.")],
        reihen, titel="Erfolgsquote je Art", stand="Fälle der letzten %d Tage, Stand %s" % (d["tage"], uhr(jetzt)), kennung="erfolg",
        kopf_zusatz=b.info("Vom Programm empfohlen und von dir getan stehen getrennt. Eine Zahl gibt es erst ab %d abgeschlossenen Fällen je Art."
                           % d["min_faelle"])))
    zeilen = [b.zeile(x["name"], x["empfohlen"], x["ja"], x["teilweise"] or None, x["nein"], x["offen"] or None,
                      _quote_zelle(x["quote"], x["ja"] + x["teilweise"], x["abgeschlossen"], x, "umgesetzt"), _zeitraum(x)) for x in um]
    t.append(b.tabelle(
        [b.spalte("Art", "aktion"), b.spalte("Empfohlen", "zahl"), b.spalte("Umgesetzt", "zahl"), b.spalte("Teilweise", "zahl"),
         b.spalte("Nicht", "zahl", "Verfallen, abgelehnt oder nach vier Tagen nicht ausgeführt."), b.spalte("Offen", "zahl"),
         b.spalte("Anteil", "zahl", "Umgesetzt und teilweise je abgeschlossene Empfehlung. Sagt nichts darüber, ob sie richtig war."),
         b.spalte("Zeitraum", "text")],
        zeilen, titel="Was du umgesetzt hast", stand="aus der Historie", kennung="erfolg-umsetzung",
        leer_text="Noch keine Empfehlung in der Historie.",
        kopf_zusatz=b.info("Zugeordnet wie in der Historie: nach Item, Charakter und Zeit.")))
    t.append(b.detail("So wird gemessen", _erfolg_methode(d)))
    return "".join(str(x) for x in t)


# ---------------------------------------------------------------------------
# Analysen › Probekonto
# ---------------------------------------------------------------------------

SIGNAL = {"S3a": "Preisdelle", "S3b": "Ausreißer"}
STATUS_SIGNAL = {"grün": "gruen", "gelb": "gelb", "rot": "rot", "zu wenig Fälle": "grau"}
POSITION = {"wartet": ("wartet", "gelb"), "eingestellt": ("eingestellt", "gelb"), "verkauft": ("verkauft (Modell)", "gruen"), "haendler": ("beim Händler", "rot")}
PROBE_ZEIGE = (("offen", "Kandidaten und Papierkäufe"), ("abgelehnt", "abgelehnt"), ("alle", "alle"))


def _probe_regeln(konfig):
    return ("Das ist keine Kaufempfehlung. Ein Kandidat kommt aus der Preisdatei; sie kennt die Menge zum Mindestpreis nicht. Das Probekonto rechnet mit, was aus "
            "solchen Kandidaten geworden wäre, mit gerechnetem Gold. Kaufempfehlungen gibt es erst, wenn eine Signalart hier „grün“ ist (mindestens 30 abgeschlossene "
            "Fälle über 14 Tage). Gekauft wird auf dem Papier ein Stück zum Mindestpreis (oder die Menge aus deiner Prüfung), eingestellt beim angenommenen Besuch "
            "um %d Uhr. Als verkauft gilt eine Position erst, wenn der Mindestpreis über mehrere Stundenstände in Folge nicht unter dem eigenen Preis lag; ein "
            "verschwundenes Angebot zählt nicht. Nachrechnen: %s rechnet das Konto aus den gespeicherten Stundenständen neu. Die Schwellen "
            "stehen in einstellungen.toml unter [order], [liquide] und [papier]." % (konfig["papier"]["besuch_stunde"], _befehl("replay")))


def _beleg_kandidat(x):
    if x.get("bestaetigt"):
        return b.beleg("gemessen", "Am AH geprüft.")
    return b.beleg("geschätzt", "Unbestätigt: nur die Preisdatei%s." % ("" if x.get("hat_verkauft") else "; nie selbst verkauft"))


def _probe_zeilen(konfig, l, zeige, markt=None):
    f, z = l["funde"], l["zustand"]
    zeilen = []
    if zeige in ("alle", "offen"):
        for x in f["kandidaten"]:
            g = x["eingang"]
            zeilen.append(b.zeile(SIGNAL.get(x["signal"], x["signal"]), b.item(konfig, x["item"], x["name"], x.get("qualitaet"), markt=markt), x["grenze"], g["min"], x["menge"], None,
                                  wort("Kandidat", "gruen"), _beleg_kandidat(x), detail=fakten([
                                      ("Normalpreis", geld(g["N"])), ("Gesichert", "%s Stück; ohne Prüfung am AH genau eines" % zahl(x["menge"])),
                                      ("Bis zu", "%s Stück: 10 %% der regionalen Tagesmenge und die Limits je Item; ob so viel zum Mindestpreis im AH liegt, weiß "
                                                 "die Preisdatei nicht" % zahl(x["wunsch"])),
                                      ("Potenzial, gesicherte Menge", "%s (Spanne %s bis %s), geschätzt" % (geld(x["gewinn"][1]), geld(x["gewinn"][0]), geld(x["gewinn"][2]))),
                                      ("Gebunden", geld(x["gebunden"])), ("Verkäufe je Tag", _komma(g["vpt"])), ("Verkaufsquote", "%.0f %%" % ((g["vq"] or 0) * 100)),
                                      ("Gültig bis", time.strftime("%H:%M", time.localtime(x["gueltig_bis"]))) if x.get("gueltig_bis") else None])))
    if zeige in ("alle", "offen"):
        for p in sorted(z["konten"]["normal"]["positionen"], key=lambda p: -p["kauf_zeit"]):
            fall = z["faelle"].get(p["kennung"]) or {}
            wort_, farbe = POSITION.get(p["status"], (p["status"], "grau"))
            nach = []
            for d in papier.TAGE:
                w = p["wert_nach"].get(str(d))
                nach.append("nach %d: %s" % (d, geld(w) if w is not None else ("kein Angebot" if str(d) in p["wert_nach"] else "–")))
            zeilen.append(b.zeile(SIGNAL.get(p["signal"], p["signal"]), b.item(konfig, p["item"], p["name"], markt=markt), None, fall.get("min"), p["menge"], _vorzeichen(p.get("gewinn")),
                                  wort(wort_, farbe), _beleg_kandidat(p), detail=fakten([
                                      ("Papierkauf", uhr(p["kauf_zeit"])), ("Einstand", geld(p["einstand"])), ("Normalpreis beim Signal", geld(fall.get("N")) if fall.get("N") else None),
                                      ("Eingestellt zu", geld(p.get("preis")) if p.get("preis") else None),
                                      ("Stände in Folge", ("%d von %d" % (p["treffer"], p["noetig"])) if p["status"] == "eingestellt" else None),
                                      ("Verlorene Gebühren", geld(p["verlorene_gebuehren"]) if p["verlorene_gebuehren"] else None),
                                      ("Prüfung", p.get("pruefung")),
                                      ("Wert, hätte man verkauft", "; ".join(nach) + ". Alternative Ausgänge desselben Kaufs zum billigsten Preis minus einem Kupfer, "
                                                                                     "nicht drei Geschäfte.")])))
    if zeige in ("alle", "abgelehnt"):
        for x in f["abgelehnt"]:
            zeilen.append(b.zeile(SIGNAL.get(x["signal"], x["signal"]), b.item(konfig, x["item"], x["name"], x.get("qualitaet"), markt=markt), x.get("grenze"), x["eingang"]["min"],
                                  x.get("menge") or x.get("wunsch"), None, b.Html(wort("abgelehnt", "grau") + b.info(x["grund"])), _beleg_kandidat(x),
                                  detail=fakten([("Grund", x["grund"]), ("Normalpreis", geld(x["eingang"]["N"])), ("Bis zu", "%s Stück" % zahl(x.get("wunsch"))),
                                                 ("Obergrenze, falls alles zum Mindestpreis läge", (geld(x["obergrenze"]) + "; keine Erwartung") if x.get("obergrenze") is not None else None)]),
                                  leise=zeige == "alle"))
    return zeilen


def _probe_konten(l):
    zeilen = []
    for name, titel in (("halb", "halbe Stundenzahl"), ("normal", "normal"), ("doppelt", "doppelte Stundenzahl")):
        u = l["konten"][name]
        zeilen.append(b.zeile(titel, u["bar"], u["gebunden"], u["offen"], u["verkauft"], u["beim_haendler"], _vorzeichen(u["ergebnis"]), u["verlorene_gebuehren"]))
    return b.tabelle([b.spalte("Annahme zur Verkaufsdauer"), b.spalte("Frei", "geld"), b.spalte("Gebunden", "geld"), b.spalte("Offen", "zahl"), b.spalte("Verkauft", "zahl"),
                      b.spalte("Beim Händler beendet", "zahl"), b.spalte("Ergebnis abgeschlossener Fälle", "geld"), b.spalte("Verlorene Gebühren", "geld")], zeilen,
                     kennung="probe-konten")


def _probe_verlauf(konfig, l, markt=None):
    zeilen = []
    for x in l["preisverlauf"][:80]:
        def nach(d):
            w = x["nach"].get(str(d))
            if w is None:
                return None
            if not w["min"]:
                return b.beleg("nicht angeboten")
            p = (w["min"] - x["min"]) / x["min"] if x["min"] else None
            return (b.Html(e(geld(w["min"])) + (" <span class='%s'>%s%.0f %%</span>" % ("rauf" if p > 0 else "runter", "+" if p > 0 else "−", abs(p) * 100) if p is not None else "")), w["min"])
        zeilen.append(b.zeile((e(uhr(x["zeit"])), x["zeit"]), b.item(konfig, x["item"], x["name"], markt=markt), SIGNAL.get(x["signal"], x["signal"]), x["staende"], x["min"], x["N"], x["n"],
                              nach(1), nach(3), nach(7)))
    return b.tabelle([b.spalte("Signal"), b.spalte("Item", "item"), b.spalte("Art"), b.spalte("Stände mit Signal", "zahl"), b.spalte("Mindestpreis", "geld"),
                      b.spalte("Normalpreis", "geld"), b.spalte("Auktionen", "zahl"), b.spalte("nach 1 Tag", "geld"), b.spalte("nach 3", "geld"), b.spalte("nach 7", "geld")],
                     zeilen, sortierbar=True, kennung="probe-verlauf")


def _reiter_probe(con, konfig, jetzt, q):
    if not papier.bereit(con, konfig):          # Rueckblick auf TSM-Staende; ohne einen einzigen gibt es nichts zu zeigen
        return b.leer(papier.NOCH_NICHT + " " + papier.NOCH_NICHT_GRUND)
    l = probe.lage(con, konfig, jetzt)
    f, z, o = l["funde"], l["zustand"], konfig["order"]
    k = l["konten"]["normal"]
    markt = lager.Markt(con, konfig)  # Bild und Qualitaet der Items
    t = ["<p class='leise'>Kaufkandidaten mit gerechnetem Gold, keine Kaufempfehlung.%s</p>" % b.info(_probe_regeln(konfig))]
    reihe = []
    for art in ("S3a", "S3b"):
        s = l["status"][art]
        reihe.append((SIGNAL[art], e(s["status"]), "%s abgeschlossen, %s offen%s" % (zahl(s["faelle"]), zahl(s["offen"]),
                                                                                 (", im Mittel %s" % geld(int(s["mittel"]))) if s["mittel"] is not None else ""),
                      {"grün": "gruen", "gelb": "gelb", "rot": "rot"}.get(s["status"], "")))
    reihe.append(("Probekonto frei", e(geld(k["bar"])), "gebunden %s, Start %s" % (geld(k["gebunden"]), geld(z["start"]))))
    reihe.append(("Ergebnis, abgeschlossen", e(geld(k["ergebnis"])), "%s Stundenstände seit %s%s" % (zahl(z["staende"]), uhr(z["erste_zeit"]),
                                                                                                     (", %d Lücken" % z["luecken"]) if z["luecken"] else ""),
                  "gruen" if k["ergebnis"] > 0 else ("rot" if k["ergebnis"] < 0 else "")))
    reihe.append(("Kandidaten jetzt", zahl(len(f["kandidaten"])), ("Preisstand %s" % uhr(f["stand"])) if not f["alt"] else "Preisstand zu alt", "gelb" if f["alt"] else ""))
    t.append(seiten.kacheln(reihe))
    if not l["gibt_konto"]:
        t.append(b.leer("Das Probekonto ist noch leer; der Sammler legt es beim nächsten Start an."))
    if f["alt"]:
        t.append("<p>%s Der Preisstand ist älter als 75 Minuten; bei alten Daten gibt es keine Kandidaten.</p>" % b.beleg("veraltet"))
    gruende = [s for s in (l["status"]["S3a"]["gruende"] + l["status"]["S3b"]["gruende"]) if s]
    zeige = wahl(q, "zeige", 20)
    zeige = zeige if zeige in dict(PROBE_ZEIGE) else "offen"
    anzahl = {"offen": len(f["kandidaten"]) + len(z["konten"]["normal"]["positionen"]), "abgelehnt": len(f["abgelehnt"])}
    anzahl["alle"] = anzahl["offen"] + anzahl["abgelehnt"]
    t.append(b.filterleiste([("Zeige", [("%s (%s)" % (n, zahl(anzahl[k_])), adresse("/analysen", r="probe", zeige="" if k_ == "offen" else k_), zeige == k_)
                                        for k_, n in PROBE_ZEIGE])]))
    zz = f["zaehler"]
    t.append(b.tabelle(
        [b.spalte("Signal", "text", "Preisdelle: Mindestpreis höchstens %.0f %% des Normalpreises. Ausreißer: ein einzelnes billiges Angebot." % (o["abschlag_delle"] * 100)),
         b.spalte("Item", "item"), b.spalte("Kaufgrenze", "geld", geldart="genau", info="Höchster Preis je Stück, bei dem der Mindestgewinn von %s je Order bleibt." % geld(o["gewinn_je_order_min"])),
         b.spalte("Mindestpreis", "geld", "Billigstes Angebot je Stück beim Signal."), b.spalte("Menge", "zahl", "Gesicherte Menge; ohne Prüfung am AH ein Stück."),
         b.spalte("Ergebnis", "geld", "Nur abgeschlossene Papierkäufe: Erlös im Modell minus Einstand und verlorene Gebühren. Kein echtes Gold."),
         b.spalte("Stand", "zustand", "Kandidat: im neuesten Preisstand. wartet, eingestellt: offener Papierkauf. verkauft (Modell), beim Händler: abgeschlossen. "
                                      "abgelehnt: mit Grund am Info-Zeichen."),
         b.spalte("Beleg", "zustand", "gemessen: am AH geprüft. geschätzt: nur die Preisdatei.")],
        _probe_zeilen(konfig, l, zeige, markt), titel="Signale und Papierkäufe", stand=b.datenstand("Preisstand", f["stand"], jetzt) if f["stand"] else None,
        leer_text="Im Augenblick kein Kandidat und kein Papierkauf.", sortierbar=True, filterbar=True, kennung="probe"))
    weiter = [b.detail("Auswertung 2: das Papierkonto in drei Annahmen", b.Html(
        "<p>Ein Modell, kein Beleg. Die drei Zeilen rechnen mit halber, normaler und doppelter Stundenzahl bis zum Verkauf.</p>" + _probe_konten(l)
        + (("<p>Wartet auf freie Kasse: %d Kandidaten.</p>" % len(z["wartet_auf_kasse"])) if z["wartet_auf_kasse"] else "")))]
    weiter.append(b.detail("Auswertung 1: Preisverlauf nach dem Signal (%d)" % len(l["preisverlauf"]), b.Html(
        "<p>Wohin Mindestpreis und Auktionszahl nach jedem Signal gegangen sind. Das zeigt weder Käufer noch verkaufte Stück. Eine Gelegenheit ist Item plus Art plus "
        "Kalendertag.</p>" + (_probe_verlauf(konfig, l, markt) if l["preisverlauf"] else b.leer("Noch keine Gelegenheit festgehalten.")))))
    if not f["alt"]:
        haengen = [(n, zz.get(kennung, 0)) for kennung, n in kandidaten.FILTER if zz.get(kennung)]
        weiter.append(b.detail("Filter und Gründe der Ablehnung", fakten(
            [("Geprüft", "%s angebotene Items, %s bestehen alle Pflichtfilter" % (zahl(zz["geprueft"]), zahl(zz["bestanden"]))),
             ("Signale", "%s Preisdellen (Mindestpreis höchstens %.0f %% des Normalpreises), %s Ausreißer" % (zahl(zz["S3a"]), o["abschlag_delle"] * 100, zahl(zz["S3b"]))),
             ("Übrig", "%d nach Kaufgrenze und Mindestgewinn von %s je Order" % (len(f["kandidaten"]), geld(o["gewinn_je_order_min"]))),
             ("Abgelehnt", "; ".join("%s: %d" % kv for kv in sorted(probe.gruende(f).items(), key=lambda kv: -kv[1])) or None),
             ("An Pflichtfiltern hängen geblieben", "; ".join("%s: %s" % (n, zahl(a)) for n, a in haengen) or None),
             ("Bis Grün fehlen", "; ".join(gruende) or None)])))
    t.append("<h2>Weitere Auswertungen</h2>" + "".join(weiter))
    t.append("<p class='unter-tabelle'><span>Auswertung 3: Nur echte Käufe und Verkäufe belegen Gewinn. Aus einem Kandidaten ist bisher kein echter Kauf entstanden.</span>%s</p>"
             % b.verweis("Bilanz", "/analysen?r=bilanz"))
    return "".join(str(x) for x in t)


# ---------------------------------------------------------------------------
# Analysen › Versuche (frueher auf der Seite Termine)
# ---------------------------------------------------------------------------

LAGE = {"angeboten": ("angeboten", "gruen"), "verschwunden": ("verschwunden", "gelb"), "nie gesehen": ("nie gesehen", "grau"), "kein Stand": ("kein Stand", "grau")}
VERSUCH_FARBE = {"abgeschlossen": "gruen", "läuft": "gelb", "Grundlinie läuft": "gelb", "Grundlinie zu kurz": "rot", "fehlerhaft": "rot", "keine Daten": "grau"}


def _aenderung(neu, alt):
    if neu is None or not alt:
        return None
    return _prozent(neu / alt - 1, 1)


def _versuch_item_detail(i, verlauf):
    l, vh, lage = i["letzter"], i["vorher"], i["lage"]
    aktuell = lage["status"] == "angeboten"
    f = [("Mindestpreis gegen Vorstand", b.Html(seiten.aenderung(l["min"], vh["min"])) if l and vh and aktuell else None),
         ("Auktionen", ("%s, gegen Vorstand " % zahl(l["n"])) if l and aktuell else None),
         ("Aktueller Wert (TSM)", geld(l["akt"]) if l else None),
         ("Zuletzt angeboten", uhr(lage.get("zuletzt_da")) if lage["status"] == "verschwunden" else None),
         ("Eigene Verkäufe (TSM)", ("%s Stück in %s Buchungen" % (zahl(i["verkaeufe"][1]), zahl(i["verkaeufe"][0]))) if i["verkaeufe"][0] else "keine")]
    if l and vh and aktuell:
        f[1] = ("Auktionen", b.Html("%s, gegen Vorstand %s" % (e(zahl(l["n"])), seiten.aenderung(l["n"], vh["n"]))))
    if verlauf:
        f.append(("Verlauf Mindestpreis", b.Html(seiten.spark(i["reihe"], "min"))))
        f.append(("Verlauf Auktionen", b.Html(seiten.spark(i["reihe"], "n"))))
    return fakten(f)


def _versuch_tabelle(konfig, gruppen, basis, gruppe, markt=None):
    zeilen = []
    for g in gruppen:
        if gruppe and g["gruppe"] != gruppe:
            continue
        for i in g["items"]:
            l, lage = i["letzter"], i["lage"]
            aktuell = lage["status"] == "angeboten"
            vorher = (basis.get(i["item"]) or {}).get("min")
            jetzt_ = l["min"] if l else None
            wort_, farbe = LAGE.get(lage["status"], (lage["status"], "grau"))
            zeilen.append(b.zeile(b.item(konfig, i["item"], i["name"], i.get("qualitaet"), markt=markt), g["gruppe"], vorher,
                                  (jetzt_ if aktuell else (b.Html("<span class='leise'>%s</span>" % e(geld(jetzt_))), jetzt_)) if jetzt_ is not None else None,
                                  _aenderung(jetzt_, vorher) if aktuell else None, wort(wort_, farbe), detail=_versuch_item_detail(i, True)))
    return zeilen


def _versuch_auswertung(v):
    """Die Auswertung je Gruppe (Median der Aenderung gegen die Grundlinie) als kleine Tabelle."""
    zeilen = []
    for g, d in v["gruppen"].items():
        zeilen.append(b.zeile(g, d["items"], d["mit_grundlinie"], *[_prozent(d[f][m]) for f in ("vor", "nach") for m, _ in versuch.MASSE]))
    spalten = [b.spalte("Gruppe"), b.spalte("Items", "zahl"), b.spalte("mit Grundlinie", "zahl")] + [
        b.spalte("%s, %s" % (name, "vorher" if f == "vor" else "nachher"), "zahl") for f in ("vor", "nach") for _, name in versuch.MASSE]
    return b.tabelle(spalten, zeilen, titel="Änderung je Gruppe", stand="Median über die Items, gegen den Median der Grundlinie", kennung="versuch-gruppen",
                     kopf_zusatz=b.info("Vorher: Vorfenster, nachher: Nachfenster. Grundlinie bisher %s Tage." % _komma(v["grundlinie_tage"])))


def _versuch_methode(v, kopf):
    t = []
    f = [("Was beobachtet wird", v.get("titel") or v.get("kennung")), ("Stand", "%s. %s" % (v["status"], v["text"]))]
    if kopf.get("grundlinie_bis"):
        f.append(("Grundlinie bis", kopf["grundlinie_bis"]))
    for name, feld in (("Vorfenster", "vorfenster"), ("Nachfenster", "nachfenster")):
        if isinstance(kopf.get(feld), list) and len(kopf[feld]) == 2:
            f.append((name, "%s bis %s" % tuple(kopf[feld])))
    if kopf.get("festgelegt"):
        f.append(("Festgelegt", kopf["festgelegt"]))
    for g in kopf.get("gruppen") or []:
        f.append(("Gruppe %s%s" % (g.get("kennung"), (": " + g["name"]) if g.get("name") else ""), g.get("regel") or "–"))
    f.append(("Methode", "Gruppen, Zeitfenster und Messgrößen stehen vor dem Ereignis in beobachtung.toml fest. Je Item und Stundenstand werden Auktionszahl, "
                         "Mindestpreis und aktueller Wert durch den Median desselben Items in der Grundlinie geteilt; je Gruppe zählt der Median der Änderung. "
                         "Verglichen wird mit der Gruppe %s. Ein Permutationstest über die Items sagt, ob der Unterschied größer ist als Zufall. Ein Raidstart "
                         "bleibt ein einzelner Fall." % versuch.VERGLEICH))
    f.append(("Übliche Schwankung", "Gruppe %s zwischen zwei Drei-Tage-Blöcken: %s" % (versuch.VERGLEICH, ", ".join(
        "%s %s" % (name, "noch nicht bestimmbar" if v["schwankung"].get(m) is None else ("%.0f %%" % (v["schwankung"][m] * 100))) for m, name in versuch.MASSE))))
    t.append(fakten(f))
    zeilen = []
    for g, fenster in v["vergleich"].items():
        for fe, masse in fenster.items():
            for m, name in versuch.MASSE:
                x = masse.get(m)
                if x:
                    zeilen.append(b.zeile("%s gegen %s" % (g, versuch.VERGLEICH), "vorher" if fe == "vor" else "nachher", name,
                                          (b.Html(e("%+.0f Punkte" % (x["unterschied"] * 100))), x["unterschied"]), _prozent(x["p"]),
                                          None if x["groesser_als_schwankung"] is None else wort("ja" if x["groesser_als_schwankung"] else "nein",
                                                                                                  "gruen" if x["groesser_als_schwankung"] else "grau")))
    if zeilen:
        t.append(b.tabelle([b.spalte("Vergleich"), b.spalte("Fenster"), b.spalte("Messgröße"), b.spalte("Unterschied", "zahl"), b.spalte("Permutationstest", "zahl"),
                            b.spalte("Größer als die übliche Schwankung", "zustand")], zeilen, kennung="versuch-vergleich"))
    return b.Html("".join(t))


def _reiter_versuche(con, konfig, jetzt, q):
    realm = konfig["markt"]["realm"]
    gruppen = abfragen.beobachtungsliste(con, realm, jetzt - 72 * 3600)
    if gruppen:
        qual = seiten._qualitaeten(con, {i["item"] for g in gruppen for i in g["items"]})
        for g in gruppen:
            for i in g["items"]:
                i["qualitaet"] = qual.get(i["item"])
    koepfe = {k.get("kennung"): k for k in abfragen.versuche(con)}
    auswertungen = {v.get("kennung"): v for v in versuch.alle(con, konfig, jetzt)}
    if not gruppen and not auswertungen:
        return b.leer("Noch keine Beobachtungsliste gelesen (Datei beobachtung.toml).")
    items = [i for g in gruppen for i in g["items"]]
    staende = abfragen.stunden_staende(con, realm, jetzt - 72 * 3600)
    alle_staende = abfragen.stunden_staende(con, realm)
    t = []
    versuche_ = list(dict.fromkeys([g["versuch"] for g in gruppen] + list(auswertungen)))
    for kennung in versuche_:
        v = auswertungen.get(kennung) or dict(kennung=kennung, titel=None, status="keine Daten", text="", grundlinie_tage=0.0, gruppen={}, vergleich={}, schwankung={}, items=[])
        kopf = koepfe.get(kennung) or {}
        eigene = [g for g in gruppen if g["versuch"] == kennung]
        e_items = [i for g in eigene for i in g["items"]]
        t.append("<h2>%s %s</h2>" % (e(v.get("titel") or kopf.get("titel") or kennung or "Beobachtung"), wort(v["status"], VERSUCH_FARBE.get(v["status"], "grau"))))
        t.append(seiten.kacheln([
            ("Grundlinie", "%s Tage" % _komma(v["grundlinie_tage"]), "nötig: %d Tage" % versuch.MIN_GRUNDLINIE_TAGE, "" if v["grundlinie_tage"] >= versuch.MIN_GRUNDLINIE_TAGE else "gelb"),
            ("Beobachtete Items", zahl(len(e_items)), "in %d Gruppen" % len(eigene)),
            ("Davon angeboten", zahl(sum(1 for i in e_items if i["lage"]["status"] == "angeboten")), "im neuesten Stundenstand"),
            ("Schon selbst verkauft", zahl(sum(1 for i in e_items if i["verkaeufe"][0])), "Items mit Verkäufen in der TSM-Buchhaltung"),
            ("Fenster", e("%s – %s" % tuple(kopf["vorfenster"])) if isinstance(kopf.get("vorfenster"), list) and len(kopf["vorfenster"]) == 2 else "–",
             ("nachher bis %s" % kopf["nachfenster"][1]) if isinstance(kopf.get("nachfenster"), list) and len(kopf["nachfenster"]) == 2 else "")]))
        basis = {x["item"]: x["basis"] for x in v.get("items") or []}
        gruppe = wahl(q, "g", 10)
        namen = {g.get("kennung"): g.get("name") for g in kopf.get("gruppen") or []}
        kennungen = [g["gruppe"] for g in eigene]
        gruppe = gruppe if gruppe in kennungen else ""
        t.append(b.filterleiste([("Gruppe", [("alle", adresse("/analysen", r="versuche"), not gruppe)] + [
            (("%s: %s" % (k, namen[k])) if namen.get(k) else k, adresse("/analysen", r="versuche", g=k), gruppe == k) for k in kennungen])]))
        t.append(b.tabelle(
            [b.spalte("Item", "item"), b.spalte("Gruppe", "text", "; ".join("%s: %s" % (k, n) for k, n in namen.items() if n) or None),
             b.spalte("Preis vorher", "geld", "Mindestpreis je Stück, Median der Grundlinie bis %s." % (kopf.get("grundlinie_bis") or "–")),
             b.spalte("Preis jetzt", "geld", "Mindestpreis je Stück im neuesten Stundenstand; grau: aus dem letzten Stand, in dem das Item noch angeboten war."),
             b.spalte("Änderung", "zahl", "Preis jetzt gegen Preis vorher."),
             b.spalte("Lage", "zustand", "„Verschwunden“ heißt nur: im neuesten Stand nicht mehr angeboten. Das ist kein Verkauf; als Verkauf zählt allein die TSM-Buchhaltung.")],
            _versuch_tabelle(konfig, eigene, basis, gruppe, lager.Markt(con, konfig)), titel="Beobachtete Items",
            stand="%d Stundenstände in 72 Stunden, insgesamt %d seit %s" % (len(staende), len(alle_staende), uhr(alle_staende[0]["download_time"]) if alle_staende else "–"),
            leer_text="Keine Items in dieser Gruppe.", sortierbar=True, filterbar=True, kennung="versuch-items"))
        if v["gruppen"]:
            t.append(_versuch_auswertung(v))
        t.append(b.detail("Hypothese und Methode", _versuch_methode(v, kopf)))
    return "".join(str(x) for x in t)


# ---------------------------------------------------------------------------
# Seite Analysen
# ---------------------------------------------------------------------------

def seite_analysen(con, konfig, jetzt, token=None, reiter="", q=None):
    """Bereich Analysen: Bilanz, Tag, Historie, Probekonto, Versuche. q: erste Werte der Adressparameter (zeige, tag, a, s, t, z, g)."""
    q = q or {}
    aktiv = reiter if reiter in dict(ANALYSEN) else ANALYSEN[0][0]
    # Wahl "nur Ordnung" (begruessung.zeigt): der Reiter Erfolgsquote fehlt; direkt aufgerufen steht er mit dem Hinweis oben da
    handel = begruessung.zeigt(konfig, con, "handel")
    reiter_liste = tuple((k, n) for k, n in ANALYSEN if handel or k != "erfolg" or k == aktiv)
    f = {"bilanz": _reiter_bilanz, "tag": _reiter_tag, "historie": _reiter_historie, "erfolg": _reiter_erfolg, "probe": _reiter_probe, "versuche": _reiter_versuche,
         "vergleich": vergleichseiten.reiter_vergleich}[aktiv]
    return _seite("/analysen", "Analysen", reiter_liste, aktiv, teil(dict(ANALYSEN)[aktiv], f, con, konfig, jetzt, q), "analysen",
                  einleitung="" if handel or aktiv != "erfolg" else seiten.ausgeblendet_hinweis())


# ---------------------------------------------------------------------------
# System › Status
# ---------------------------------------------------------------------------

def _ampel(farbe, text):
    return wort(text, {"gruen": "gruen", "gelb": "gelb", "rot": "rot"}.get(farbe, "grau"))


def _zeile_vergleich(con, konfig, jetzt):
    """Eine Zeile Vergleichsmaerkte fuer die Tabelle der weiteren Dateien: Zahl der Maerkte, seit wann, letzter Import (Korb)."""
    from ..sammler import vergleich
    v = vergleich.lage(con, konfig, jetzt)
    name = "Vergleichsmärkte (%d, seit %s)" % (v["maerkte"], uhr(v["seit"])) if v["an"] and v["seit"] else "Vergleichsmärkte"
    return [b.zeile(name, (e(uhr(v["letzter"], True)), v["letzter"] or 0), (e(dauer(jetzt - v["letzter"])) if v["letzter"] else "–", (jetzt - v["letzter"]) if v["letzter"] else 0),
                    v["importe"], wort("an", "gruen") if v["an"] else wort("aus", "grau"))]


def _reiter_status(con, konfig, jetzt, q):
    from ..sammler import tsm
    q_ = abfragen.quellen(con, konfig, jetzt)
    lauf = abfragen.letzter_lauf(con)
    luecken = abfragen.luecken(con, konfig, jetzt)
    t = ["<p class='leise'>Auktionshaus %s, Region %s · Stand der Seite %s</p>" % (e(konfig["markt"]["realm"]), e(konfig["markt"]["region"]), e(uhr(jetzt, True)))]
    k = []
    if lauf is not None and lauf["ende"] is None:
        k.append(("Sammler", "läuft", "seit %s, %s" % (uhr(lauf["start"]), dauer(jetzt - lauf["start"])), "gruen"))
    else:
        k.append(("Sammler", "läuft nicht", "GROB im Startmenü öffnen" if konfigm.installiert() else "Start.cmd doppelklicken", "rot"))
    stunde = next((p for p in q_["preis"] if p["name"] == abfragen.DATA), None)
    if stunde and stunde["zeit"]:
        k.append(("Neuester Stundenstand", e(uhr(stunde["zeit"])), vor(stunde["zeit"], jetzt), stunde["ampel"]))
    else:
        k.append(("Neuester Stundenstand", "noch keiner", "Läuft die TSM-App?", "rot"))
    app = q_["app"]
    if app["letzte_fassung"]:
        alt = jetzt - app["letzte_fassung"]
        farbe = "rot" if app["letzte_ergebnis"] != "ok" else ("gruen" if alt < 30 * 60 else ("gelb" if alt < 90 * 60 else "rot"))
        k.append(("TSM-App", e(vor(app["letzte_fassung"], jetzt)), "Preisdatei geschrieben%s" % ("" if app["letzte_ergebnis"] == "ok" else ": " + str(app["letzte_ergebnis"])), farbe))
    else:
        k.append(("TSM-App", "nicht gelesen", str(konfig.preisdatei), "rot"))
    offene = [x for x in luecken if x["offen"]]
    n_luecken = len({(x["von"], x["bis"]) for x in luecken if not x["offen"] and x["takt"] == "stunde"})
    k.append(("Lücken", zahl(n_luecken) if n_luecken else "keine", "gerade läuft eine Lücke" if offene else "in den Stundenständen", "rot" if offene else ("gelb" if n_luecken else "gruen")))
    nicht = con.execute("SELECT COUNT(*) FROM stand WHERE pruefung LIKE 'nicht ausgewertet%'").fetchone()[0]
    abgewiesen = con.execute("SELECT COUNT(*) FROM datei_version WHERE ergebnis LIKE 'abgewiesen%'").fetchone()[0]
    k.append(("Formatprüfung", ("%d nicht ausgewertet" % nicht) if nicht else "alles ausgewertet", "%d abgewiesene Dateifassungen" % abgewiesen, "rot" if nicht else "gruen"))
    t.append(seiten.kacheln(k))
    # Quellen
    t.append(b.tabelle([b.spalte("Inhalt der Preisdatei"), b.spalte("Takt", "zustand"), b.spalte("Stände", "zahl"), b.spalte("Neuester Stand"),
                        b.spalte("Alter", "zustand"), b.spalte("Items", "zahl"), b.spalte("Prüfung", "zustand")],
                       [b.zeile(seiten.TAG_NAME.get(p["name"], p["name"]), wort("stündlich" if p["takt"] == "stunde" else "täglich", "grau"), p["staende"],
                                (e(uhr(p["zeit"])), p["zeit"] or 0), (_ampel(p["ampel"], dauer(p["alter"])), p["alter"] or 0), p["zeilen"],
                                (wort("ok", "gruen") if p["pruefung"].startswith("ok") else (wort("kein Stand", "grau") if p["pruefung"] == "noch kein Stand" else wort("auffällig", "rot")))
                                if p["pruefung"] else None,
                                detail=fakten([("Kennung in der Preisdatei", p["name"]), ("Markt", p["markt"]), ("Prüfung", p["pruefung"])])) for p in q_["preis"]],
                       titel="Quellen: Alter und Zustand", stand="TSM-App %s, letzter Abgleich %s, Client-Build %s" % (app["app_version"] or "–", uhr(app["last_sync"], True), (
                           con.execute("SELECT build FROM client_build WHERE quelle='build_info' ORDER BY erstmals DESC LIMIT 1").fetchone() or ["–"])[0]),
                       kennung="status-quellen",
                       kopf_zusatz=b.info("Die Zeit eines Stands ist der Zeitpunkt, den die TSM-App für die Daten angibt. Die Datei selbst kommt einige Minuten später an.")))
    t.append(b.tabelle([b.spalte("Weitere Datei"), b.spalte("Fassung vom"), b.spalte("Alter", "zahl"), b.spalte("Fassungen", "zahl"), b.spalte("Ergebnis", "zustand")],
                       [b.zeile(b.Html(e(d["titel"]) + (b.info(d["anmerkung"]) if d["anmerkung"] else "")), (e(uhr(d["mtime"], True)), d["mtime"] or 0),
                                (e(dauer(d["alter"])), d["alter"] or 0), d["fassungen"],
                                b.Html(wort(d["ergebnis"], "gruen" if d["ergebnis"] == "ok" else "rot") + (b.info(d["hinweis"]) if d["hinweis"] else "")))
                        for d in q_["dateien"]] + _zeile_vergleich(con, konfig, jetzt), kennung="status-dateien"))
    # Luecken
    t.append(b.tabelle([b.spalte("Inhalt"), b.spalte("Von"), b.spalte("Bis"), b.spalte("Dauer", "zahl"), b.spalte("Ursache")],
                       [b.zeile(seiten.TAG_NAME.get(x["tag"], x["tag"]), (e(uhr(x["von"])), x["von"]), wort("läuft noch", "rot") if x["offen"] else (e(uhr(x["bis"])), x["bis"]),
                                (e(dauer(x["dauer"])), x["dauer"]), x["ursache"]) for x in luecken[:60]],
                       titel="Lücken", stand=("die neuesten 60 von %d" % len(luecken)) if len(luecken) > 60 else None,
                       leer_text="Keine Lücken. Eine Lücke entsteht, wenn zwischen zwei Stundenständen mehr als %d Minuten liegen (bei Tageswerten mehr als %d Stunden)." % (
                           int(konfig["sammler"]["luecke_minuten"]), int(konfig["sammler"]["luecke_tag_stunden"])), sortierbar=True, kennung="status-luecken"))
    # Speicher und Sicherung
    sp = abfragen.speicher(con, konfig)
    zeilen = [b.zeile("Datenbank", "%s MB" % _komma(sp["db_bytes"] / 1e6), None), b.zeile("Gespeicherte Stundenstände", zahl(sp["stundenstaende"]), "24 am Tag"),
              b.zeile("Rohtext je Stundenstand, gepackt", ("%s KB" % zahl(round(sp["roh_je_stand"] / 1000))) if sp["roh_je_stand"] else None,
                      "%s KB" % zahl(round(sp["plan_roh_je_stand"] / 1000)))]
    if sp.get("zuwachs_je_stand"):
        zeilen.append(b.zeile("Zuwachs je Stundenstand (seit %s, %d Stände)" % (uhr(sp["zuwachs_seit"]), sp["zuwachs_staende"]), "%s KB" % zahl(round(sp["zuwachs_je_stand"] / 1000)),
                              "%s KB und die Tageswerte" % zahl(round((sp["plan_roh_je_stand"] + sp["plan_tabellen_je_stand"]) / 1000))))
        zeilen.append(b.zeile("Hochgerechnet auf 30 Tage", "%s MB" % zahl(round(sp["hochrechnung_mb_je_monat"])), "rund %d MB" % sp["plan_mb_je_monat"]))
    else:
        zeilen.append(b.zeile("Zuwachs je Stundenstand und Hochrechnung", "erst nach einigen Stunden Laufzeit", "rund %d MB im Monat" % sp["plan_mb_je_monat"]))
    sich = abfragen.sicherungen(konfig)
    for n, g in sich:
        zeilen.append(b.zeile("Sicherung %s" % n, "%s MB" % _komma(g / 1e6), None))
    t.append(b.tabelle([b.spalte("Speicher"), b.spalte("Gemessen", "zahl"), b.spalte("Schätzung im Plan", "zahl")], zeilen, titel="Speicher und Sicherung",
                       stand="Datenbank %s · es bleiben die letzten %d Sicherungen und die erste der letzten %d Wochen und %d Monate" % (
                           konfig.db_pfad, int(konfig["sicherung"]["staende"]), int(konfig["sicherung"].get("wochen", 0)), int(konfig["sicherung"].get("monate", 0))), kennung="status-speicher",
                       kopf_zusatz=None if sich else b.info("Noch keine Sicherung. Die erste entsteht etwa zehn Minuten nach dem Start, danach eine je Tag.")))
    # Bestand und Gold
    bestand = abfragen.bestand_je_charakter(con)
    zeilen = [b.zeile(x["charakter"], (e(uhr(x["aufnahme"])), x["aufnahme"] or 0), x["gold"], x["gold_tsm"],
                      *[x["orte"].get(o, (0, 0))[0] for o in ("tasche", "bank", "post", "auktion")], x["handelbar_items"], x["handelbar_stueck"]) for x in bestand]
    if bestand:
        summe = con.execute("SELECT COUNT(DISTINCT item_id), COALESCE(SUM(menge),0) FROM (%s) WHERE COALESCE(gebunden,0)=0 AND ort<>'auktion'"
                            % ("SELECT b.* FROM bestand b WHERE b.aufnahme_id IN " + bestandswahl.id_liste(con))).fetchone()
        zeilen.append(b.zeile(b.Html("<b>Zusammen</b>"), None, sum(x["gold"] or 0 for x in bestand), sum(x["gold_tsm"] or 0 for x in bestand), None, None, None, None, summe[0], summe[1]))
    t.append(b.tabelle([b.spalte("Charakter", "item"), b.spalte("Stand von"), b.spalte("Gold (Lager)", "geld"), b.spalte("Gold (TSM)", "geld"), b.spalte("Taschen", "zahl"),
                        b.spalte("Bank", "zahl"), b.spalte("Post", "zahl"), b.spalte("Auktionen", "zahl"), b.spalte("Handelbare Items", "zahl"), b.spalte("Handelbare Stück", "zahl")],
                       zeilen, titel="Bestand und Gold", leer_text="Noch kein Bestand gelesen (eigene Erfassung oder Syndicator).", kennung="status-bestand",
                       kopf_zusatz=b.info("Taschen bis Auktionen: belegte Plätze. Handelbar heißt: nicht gebunden; laufende Auktionen sind nicht mitgezählt. Der Stand jedes "
                                          "Charakters stammt von seinem letzten Ausloggen oder /reload.")))
    # Meldungen
    name = {"ok": ("in Ordnung", "gruen"), "hinweis": ("Hinweis", "grau"), "warnung": ("Warnung", "gelb"), "fehler": ("Fehler", "rot")}
    t.append(b.tabelle([b.spalte("Zeit"), b.spalte("Art", "zustand"), b.spalte("Quelle"), b.spalte("Meldung")],
                       [b.zeile((e(uhr(z["zeit"], True)), z["zeit"]), wort(*name.get(z["stufe"], (z["stufe"], "grau"))), z["quelle"], z["text"]) for z in abfragen.meldungen(con, 30)],
                       titel="Meldungen", stand="die neuesten 30", leer_text="Keine Meldungen.", sortierbar=True, filterbar=True, kennung="status-meldungen"))
    # Buchhaltung
    summen = tsm.buchungssummen(con, konfig["markt"]["tsm_realm"])
    t.append(b.tabelle([b.spalte("Art"), b.spalte("Buchungszeilen", "zahl"), b.spalte("Stück", "zahl"), b.spalte("Summe", "geld")],
                       [b.zeile(seiten.ART_NAME.get(k_, "%s (%s)" % k_), s["zeilen"], s["stueck"], s["kupfer"]) for k_, s in sorted((summen or {}).items(),
                                                                                                                                       key=lambda kv: (kv[0][1] != "Auction", kv[0][0], kv[0][1]))],
                       titel="Buchhaltung aus TSM", leer_text="Noch keine Buchhaltung gelesen (TradeSkillMaster.lua).", kennung="status-buchhaltung",
                       kopf_zusatz=b.info("So führt TSM die Zahlen seit Beginn seiner Aufzeichnung. Verkaufspreise am Auktionshaus sind netto; die Einstellgebühr bucht TSM nicht.")))
    return "".join(str(x) for x in t)


# ---------------------------------------------------------------------------
# System › Import
# ---------------------------------------------------------------------------

def _reiter_import(con, konfig, jetzt, q):
    from ..auswertung import importbericht, marktdaten
    d = dict(import_=importbericht.zahlen(con, konfig, jetzt), erstellt_text=uhr(jetzt))
    z = d["import_"]
    if not z["markt"]:
        return b.leer("Noch nichts importiert. Schalter 2 ist %s; Abruf: %s." % ("an" if z["schalter"] else "aus", _befehl("import")))
    d["fehlende_daten"] = importbericht.fehlende_daten(con, konfig, d)
    s, u, m = z["stunden"], z["uebersichten"], z["markt"]
    p = m["pruefung"] or {}
    alt = z.get("alter_s")
    t = [seiten.kacheln([
        ("Letzter Marktstand", e(uhr(u["letzte"])), vor(u["letzte"], jetzt), "rot" if alt and alt > marktdaten.ALT_AB else "gruen"),
        ("Schalter 2", "an" if z["schalter"] else "aus", "lesende Abrufe bei Forever AH", "" if z["schalter"] else "gelb"),
        ("Markt geprüft", "ja" if m["geprueft"] else "nein", "gegen den zeitgleichen TSM-Stand", "gruen" if m["geprueft"] else "rot"),
        ("Historie", "%d Tage" % s["tage"], "%s Marktstände seit %s" % (zahl(s["marktstaende"]), uhr(s["erster"]))),
        ("Lücken", zahl(s["fehlende_stunden"]), "fehlende Stunden beim Anbieter", "gelb" if s["fehlende_stunden"] else "")])]
    t.append(b.tabelle([b.spalte("Quelle und Markt"), b.spalte("Wert")], [
        b.zeile("Quelle", z["quelle"]), b.zeile("Methodenfassung des Imports", z["methode"]),
        b.zeile("Marktschlüssel", "%s (Region-Ruleset-Haus), beim Anbieter house_key %s, „%s“" % (m["kennung"], m["schluessel_beim_anbieter"], m["name"])),
        b.zeile("Ankerprüfung", b.Html(e(p.get("text") or "noch keine") + " " + (wort("geprüft %s" % uhr(m["geprueft"]), "gruen") if m["geprueft"] else wort("nicht bestanden oder nicht prüfbar", "rot")))),
        b.zeile("Preisdefinition", p.get("einheit") or None)], kennung="import-markt", stand="Stand %s; alle Preise in Kupfer je Stück" % uhr(jetzt)))
    if p.get("anker"):
        t.append(b.tabelle([b.spalte("Ankeritem"), b.spalte("Item-Nummer", "zahl"), b.spalte("öffentlich: Mindestpreis", "geld"), b.spalte("TSM: Mindestpreis", "geld"),
                            b.spalte("Abweichung", "zahl"), b.spalte("öffentlich: Auktionen", "zahl"), b.spalte("TSM: Auktionen", "zahl"), b.spalte("gelistete Stück", "zahl")],
                           [b.zeile(a["name"], (str(a["item"]), a["item"]), a["oeff_min"], a["tsm_min"], a["abweichung"], a["oeff_auktionen"], a["tsm_auktionen"], a["oeff_menge"])
                            for a in p["anker"]], titel="Ankerprüfung", stand="Quellzeit %s" % uhr(p.get("quellzeit")), kennung="import-anker",
                           kopf_zusatz=b.info("Beide Seiten lesen denselben stündlichen Stand von Blizzard: %d Sekunden Abstand zwischen Quellzeit und TSM-downloadTime. "
                                              "Derselbe Stand zählt in Auswertungen einmal; %d der gespeicherten Marktübersichten decken sich mit einem TSM-Stundenstand." % (
                                                  p.get("abstand_s") or 0, z["gleich_tsm"]))))
    sp, tw, ob, ws, ab = z["speicher"], z["tageswerte"], z["orderbuecher"], z["warteschlange"], z["abrufe"]
    t.append(b.tabelle([b.spalte("Was gespeichert ist"), b.spalte("Wert")], [
        b.zeile("Marktübersichten (ganzes AH)", "%d, erste %s, letzte %s, %d unvollständig" % (u["anzahl"], uhr(u["erste"]), uhr(u["letzte"]), u["unvollstaendig"])),
        b.zeile("Items im letzten Marktstand", "%s angeboten" % zahl(z["items_angeboten"])),
        b.zeile("Frühester und letzter Stundenstand", "%s bis %s" % (uhr(s["erster"]), uhr(s["letzter"]))),
        b.zeile("Eindeutige Marktstände", "%d an %d Tagen (erwartet bei lückenloser Stundenfolge: %d)" % (s["marktstaende"], s["tage"], s["erwartet"])),
        b.zeile("Item-Stunden", "%s für %s Items, davon %s nachgeladen" % (zahl(s["item_stunden"]), zahl(s["items"]), zahl(s["nachgeladen"]))),
        b.zeile("Fehlende Stunden beim Anbieter", "%d%s" % (s["fehlende_stunden"], (": " + "; ".join("%s bis %s (%s h)" % (uhr(l["von"]), uhr(l["bis"]), _komma(l["stunden"]))
                                                                                                  for l in s["luecken"])) if s["luecken"] else "")),
        b.zeile("Tageswerte", "%s für %d Items, %s bis %s" % (zahl(tw["anzahl"]), tw["items"], uhr(tw["erster"]), uhr(tw["letzter"]))),
        b.zeile("Orderbücher (Preisstufen mit Stückzahl)", "%s für %d Items, %s Preisstufen, %d abgeschnitten" % (zahl(ob["anzahl"]), ob["items"], zahl(ob["preisstufen"]), ob["abgeschnitten"])),
        b.zeile("Warteschlange", "%d Items, %d mit Historie, %d mit Fehler" % (ws["gesamt"], ws["mit_historie"], ws["mit_fehler"])),
        b.zeile("Abrufe", "%s, davon %d ohne Erfolg, %s MB empfangen" % (zahl(ab["anzahl"]), ab["ohne_erfolg"], _komma(ab["bytes"] / 1e6))),
        b.zeile("Datenbank", ("%s MB" % _komma(sp["db_bytes"] / 1e6) if sp["db_bytes"] else "–") + ((", vor dem ersten Import %s MB" % _komma(sp["db_bytes_vor_import"] / 1e6))
                                                                                                if sp["db_bytes_vor_import"] else ""))], kennung="import-speicher"))
    t.append(b.tabelle([b.spalte("Beginn"), b.spalte("Auslöser"), b.spalte("Laufzeit", "zahl"), b.spalte("Abrufe", "zahl"), b.spalte("MB", "zahl"),
                        b.spalte("neuer Marktstand", "zustand"), b.spalte("Items", "zahl"), b.spalte("neue Stundenpunkte", "zahl"), b.spalte("Orderbücher", "zahl"),
                        b.spalte("Ausfall")],
                       [b.zeile((e(uhr(l["beginn"])), l["beginn"]), l["ausloeser"],
                                ("%.0f s" % l["dauer_s"], l["dauer_s"]) if l["dauer_s"] is not None else (wort("abgebrochen", "rot") if l["abgebrochen"] else None),
                                l["abrufe"], (_komma(l["bytes"] / 1e6), l["bytes"]) if l["bytes"] else None, wort("ja", "gruen") if l["neuer_stand"] else wort("nein", "grau"),
                                l["items"], l["stunden"], l["buecher"], l["ausfall"] or None) for l in z["laeufe"]],
                       titel="Läufe", leer_text="Noch kein Lauf.", sortierbar=True, kennung="import-laeufe"))
    if ab["fehler"]:
        t.append(b.tabelle([b.spalte("Zeit"), b.spalte("Status", "zustand")],
                           [b.zeile((e(uhr(f_["zeit"])), f_["zeit"]), wort(("HTTP %s" % f_["status"]) if f_["status"] is not None else "keine Antwort", "rot"),
                                    detail=fakten([("Antwort", f_["text"]), ("Ziel", f_["ziel"])])) for f_ in ab["fehler"]],
                           titel="Abrufe ohne Erfolg", stand="Antwort und Ziel unter ▸", kennung="import-fehler"))
    if d["fehlende_daten"]:
        t.append(b.detail("Fehlstellen: was der Import noch nicht liefert (%d)" % len(d["fehlende_daten"]),
                          b.Html("<ul>%s</ul>" % "".join("<li>%s</li>" % e(x) for x in d["fehlende_daten"]))))
    return "".join(str(x) for x in t)


# ---------------------------------------------------------------------------
# System › Addon
# ---------------------------------------------------------------------------

def _toc_version(pfad):
    try:
        for zeile in pfad.read_text(encoding="utf8", errors="replace").splitlines():
            if zeile.lower().startswith("## version:"):
                return zeile.split(":", 1)[1].strip()
    except OSError:
        pass
    return None


def _addon_dateien(konfig, jetzt):
    """Installation und Export: was im Addon-Ordner liegt, welche Fassung, wann Daten.lua zuletzt geschrieben wurde, und ob der
    Kopierschritt etwas zu tun haette (addon_installation.plane liest nur)."""
    from .. import addon_installation
    ordner = konfig.addon_ordner
    toc = ordner / "RobsHandel.toc"
    daten = addon_installation.daten_datei(konfig)
    zeilen = [b.zeile("Addon-Ordner", str(ordner), wort("vorhanden", "gruen") if ordner.is_dir() else wort("fehlt", "rot")),
              b.zeile("Fassung im Spiel", _toc_version(toc) or "–", wort("installiert", "gruen") if toc.exists() else wort("nicht installiert", "rot")),
              b.zeile("Fassung im Programm" if konfigm.installiert() else "Fassung im Projekt", _toc_version(addon_installation.QUELLE / "RobsHandel.toc") or "–", None)]
    try:
        st = daten.stat()
        alter = jetzt - int(st.st_mtime)
        zeilen.append(b.zeile("Daten.lua (Export an das Addon)", "geschrieben %s, %s KB" % (uhr(int(st.st_mtime), True), zahl(round(st.st_size / 1000))),
                              wort(vor(int(st.st_mtime), jetzt), "gruen" if alter < 3600 else ("gelb" if alter < 6 * 3600 else "rot"))))
    except OSError:
        zeilen.append(b.zeile("Daten.lua (Export an das Addon)", "noch nicht geschrieben", wort("fehlt", "rot" if toc.exists() else "grau")))
    try:
        plan = addon_installation.plane(konfig)
        if plan.get("fehler"):
            zeilen.append(b.zeile("Kopierschritt", plan["fehler"], b.Html(wort("geht nicht", "rot") + (b.info(
                "Die mitgelieferten Addon-Dateien passen nicht zusammen: GROB-Setup.exe noch einmal starten.") if konfigm.installiert() else ""))))
        elif plan["kopieren"] or plan["entfernen"] or plan["unbekannt"]:
            zeilen.append(b.zeile("Kopierschritt", "%s%s%s" % (", ".join("%s (%s)" % x for x in plan["kopieren"]), ("; entfernen: " + ", ".join(plan["entfernen"])) if plan["entfernen"] else "",
                                                               ("; unbekannt: " + ", ".join(plan["unbekannt"])) if plan["unbekannt"] else ""),
                                  b.Html(wort("veraltet", "gelb") + b.info("%s%s." % (_addon_weg(),
                                      "; danach WoW neu starten" if plan.get("neustart") else "; danach /reload")))))
        else:
            zeilen.append(b.zeile("Kopierschritt", "%d Dateien gleich" % len(plan["gleich"]), wort("aktuell", "gruen")))
    except Exception:
        protokoll.fehler("System: Kopierschritt nicht geprueft")
    try:
        _, eintraege = addon_installation._protokoll(konfig)
        if eintraege:
            x = eintraege[-1]
            zeilen.append(b.zeile("Letzte Installation", "%s, Stand %s, %d Dateien kopiert" % (uhr(x.get("zeit")), x.get("git") or "–", len(x.get("kopiert") or [])), None))
    except Exception:
        pass
    return b.tabelle([b.spalte("Installation und Export"), b.spalte("Wert"), b.spalte("Zustand", "zustand")], zeilen, kennung="addon-dateien")


def _addon_weg():
    """Wie die Fassung des Programms ins Spiel kommt: im gebauten Programm der Knopf auf der Seite Einrichtung, aus dem Quelltext
    das Skript im Projektordner."""
    if konfigm.installiert():
        return "Einrichtung › Addon installieren bringt die Fassung des Programms ins Spiel"
    return "Addon-installieren.cmd bringt die Fassung aus dem Projekt ins Spiel"


def _reiter_addon(con, konfig, jetzt, q):
    from ..sammler import addon
    t = [_addon_dateien(konfig, jetzt)]
    u = addon.uebersicht(con, konfig)
    if u is None:
        t.append(b.leer("Noch keine Tabelle für das Addon; sie entsteht beim nächsten Start des Sammlers."))
        return "".join(str(x) for x in t)
    if not u["installiert"]:
        t.append(b.leer("Das Addon ist nicht installiert: WoW beenden, dann %s." % (
            "auf der Seite Einrichtung › Addon installieren drücken" if konfigm.installiert() else "Addon-installieren.cmd doppelklicken")))
    elif not u["letzter"]:
        t.append(b.leer("Das Addon ist installiert, hat aber noch nichts geliefert: im Spiel am Auktionshaus „Erkundung“ klicken, den Briefkasten öffnen, dann „Abgleichen“."))
    if not u["letzter"]:
        return "".join(str(x) for x in t)
    zz = u["zahlen"]
    zeilen = [b.zeile("Letzter Eintrag", "%s (%s)" % (uhr(u["letzter"], True), vor(u["letzter"], jetzt)), None),
              b.zeile("Bisher geliefert", "%s Scans, %s berechnete Gebühren, %s Abrechnungen, %s Besuche" % (
                  zahl(zz.get("scan", 0)), zahl(zz.get("gebuehr", 0)), zahl(zz.get("rechnung", 0)), zahl(zz.get("besuch", 0))), None)]
    s = u["selbsttest"]
    if s:
        fehlend = s.get("fehlend") or []
        zeilen.append(b.zeile("Selbsttest", "%s, Addon %s, Client %s (Projekt %s): %d Funktionen der Auktionshaus-Schnittstelle vorhanden; unbekannte Ereignisse: %s" % (
            uhr(s["zeit"]), s.get("version"), s.get("client"), s.get("projekt"), len(s.get("funktionen") or []), ", ".join(s.get("ereignisseUnbekannt") or []) or "keine"),
                              b.Html(wort("es fehlen: " + ", ".join(fehlend), "gelb")) if fehlend else wort("keine fehlt", "gruen")))
    r = u["regeltest"]
    if r:
        zeilen.append(b.zeile("Prüfregel im Spiel", "%s: %s von %s gemeinsamen Fällen stimmen mit Python überein" % (uhr(r["zeit"]), zahl(r.get("gut")), zahl(r.get("faelle"))),
                              wort("abweichend: " + ", ".join(r.get("schlecht")), "rot") if r.get("schlecht") else wort("stimmt", "gruen")))
    g = u["gebuehren"]
    if g["geprueft"]:
        zeilen.append(b.zeile("Einstellgebühr", "bei %s von %s Items stimmt die Berechnung des Clients mit der Formel überein (Händlerpreis × Menge × 2,5 %% je Stunde, "
                                                "für 2, 8 und 24 Stunden)" % (zahl(g["stimmt"]), zahl(g["geprueft"])),
                              wort("stimmt", "gruen") if not g["abweichend"] else wort("%d abweichend" % len(g["abweichend"]), "gelb")))
    ei = u["einstellungen"]
    gemessen = [x for x in ei if x["stimmt"] is not None]
    if ei:
        zeilen.append(b.zeile("Echte Einstellungen", "%s beobachtet; bei %s von %s mit bekanntem Händlerpreis stimmt die abgebuchte Gebühr auf den Kupfer" % (
            zahl(len(ei)), zahl(sum(1 for x in gemessen if x["stimmt"])), zahl(len(gemessen))), None))
    re_ = u["rechnungen"]
    markt = lager.Markt(con, konfig) if (g["abweichend"] or ei) else None  # Bild und Qualitaet der Items
    if re_:
        zeilen.append(b.zeile("Abrechnungen der Verkaufspost", "%s gelesen; die Einstellgebühr kam bei %s zurück; Provision im Mittel %s %% des Preises" % (
            zahl(len(re_)), zahl(sum(1 for x in re_ if x["gebuehr_zurueck"])), _komma(sum(x["provision_prozent"] for x in re_) / len(re_), 2)), None))
    bs = u["besuche"]
    if bs:
        ah = [x.get("sekunden") or 0 for x in bs if x.get("ort") == "ah"]
        post = [x.get("sekunden") or 0 for x in bs if x.get("ort") == "post"]
        zeilen.append(b.zeile("Besuchszeiten", "%s am Auktionshaus, im Mittel %s; %s am Briefkasten, im Mittel %s" % (
            zahl(len(ah)), dauer(sum(ah) / len(ah)) if ah else "–", zahl(len(post)), dauer(sum(post) / len(post)) if post else "–"), None))
    t.append(b.tabelle([b.spalte("Was das Addon geliefert hat"), b.spalte("Wert"), b.spalte("Zustand", "zustand")], zeilen, kennung="addon-lieferung"))
    if g["abweichend"]:
        t.append(b.tabelle([b.spalte("Item", "item"), b.spalte("Menge", "zahl"), b.spalte("Händler", "geld"), b.spalte("Client"), b.spalte("Formel")],
                           [b.zeile(b.item(konfig, x["item"], abfragen.item_name(con, x["item"]) or x["item"], markt=markt), x["menge"], x["haendler"],
                                    " / ".join(geld(w) if isinstance(w, int) and w >= 0 else "–" for w in x["ist"]), " / ".join(geld(w) for w in x["soll"]))
                            for x in g["abweichend"][:25]], titel="Einstellgebühr: abweichend", kennung="addon-gebuehr"))
    if ei:
        t.append(b.tabelle([b.spalte("Zeit"), b.spalte("Item", "item"), b.spalte("Menge", "zahl"), b.spalte("Laufzeit", "zahl"), b.spalte("Preis je Stück", "geld", geldart="genau"),
                            b.spalte("Abgebucht", "geld", geldart="genau"), b.spalte("Formel", "geld", geldart="genau"), b.spalte("Stimmt", "zustand")],
                           [b.zeile((e(uhr(x["zeit"], True)), x["zeit"]), b.item(konfig, x["item"], x["name"] or x["item"], markt=markt), x["menge"],
                                    ("%d h" % x["stunden"], x["stunden"]) if x["stunden"] else None, x["preis"], x["abgebucht"], x["formel"],
                                    None if x["stimmt"] is None else wort("ja" if x["stimmt"] else "nein", "gruen" if x["stimmt"] else "rot")) for x in ei[:20]],
                           titel="Echte Einstellungen", stand="die neuesten 20 von %s" % zahl(len(ei)) if len(ei) > 20 else None, sortierbar=True, kennung="addon-einstellungen"))
    if re_:
        t.append(b.tabelle([b.spalte("Gelesen"), b.spalte("Item"), b.spalte("Preis", "geld", geldart="genau"), b.spalte("Einstellgebühr", "geld", geldart="genau"),
                            b.spalte("Provision", "geld", geldart="genau"), b.spalte("in %", "zahl"), b.spalte("Ausgezahlt", "geld", geldart="genau"), b.spalte("Gebühr zurück", "zustand")],
                           [b.zeile((e(uhr(x["zeit"])), x["zeit"]), x["name"], x["preis"], x["einstell"], x["provision"], (_komma(x["provision_prozent"], 2), x["provision_prozent"]),
                                    x["geld"], wort("ja", "gruen") if x["gebuehr_zurueck"] else wort("nein oder anders", "gelb")) for x in re_[:20]],
                           titel="Abrechnungen der Verkaufspost", stand="die neuesten 20 von %s" % zahl(len(re_)) if len(re_) > 20 else None, sortierbar=True,
                           kennung="addon-rechnungen"))
    return "".join(str(x) for x in t)


# ---------------------------------------------------------------------------
# Seite System
# ---------------------------------------------------------------------------

def seite_system(con, konfig, jetzt, token=None, reiter="", q=None):
    """Bereich System: Status, Import, Addon. Technik mit Tabellen; erreichbar ueber den kleinen Eintrag "System" rechts in der Leiste."""
    q = q or {}
    aktiv = reiter if reiter in dict(SYSTEM) else SYSTEM[0][0]
    f = {"status": _reiter_status, "import": _reiter_import, "addon": _reiter_addon}[aktiv]
    return _seite("/system", "System", SYSTEM, aktiv, teil(dict(SYSTEM)[aktiv], f, con, konfig, jetzt, q), "system", neu_laden=60 if aktiv == "status" else 0)
