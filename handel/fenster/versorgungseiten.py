"""Bereich "Versorgung" als Arbeitsansicht mit Reitern (UX5; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 3.1 und 4.4).

Eine Seite /versorgung, die Reiter stehen in der Adresse (?r=...):

  vorrat      der Vorrat je Item: Bestand mit Balken, Mindest, Ziel, Hoechst, was fehlt, was zu tun ist; Profile als Filter (?p=raid).
              Darunter, was eine Raidstunde je Alternative einer Ausschlussgruppe kostet.
  einkauf     der Einkaufszettel fuer heute als Tabelle ohne Saetze, "Herstellen" (Herstell-Aufgaben des Zettels mit Kosten gegen
              fertig kaufen, S10), "Noch warten", der Verlauf "empfohlen und gekauft".
  verbrauch   Taschencheck, gemessen gegen Katalog, Dungeon und draussen, Abende.
  buffs       die Buff-Beweise: Paare, Verbrauchsgueter und ihr Buff, Benutzungen.
  raidzettel  der alte Raidkorb mit seinen Formularen (dieselben Adressen /raid, /raid_zeile, /raid_ende und derselbe Token).

Abgeloest wurden vorratseiten.seite_versorgung, vorratseiten.seite_buffs, verbrauchseiten.seite_verbrauch und
karten.seite_raidkorb; die alten Seiten sind entfernt (D-1, 03.12.2026), aus vorratseiten werden nur kleine Hilfen geliehen.
Nichts ging verloren: Jede Begruendung, Rechnung und Quelle der alten Seiten steht hier in einer Kurzinfo oder einer Aufklappzeile. Gekauft wird nichts; die einzigen Knoepfe sind die des Raidzettels.
"""

import math
import sqlite3
from importlib import import_module

from .. import protokoll
from . import bausteine as b
from . import vorratseiten as alt
from .seiten import dauer, e, geld, kacheln, rahmen, uhr, zahl

Html = b.Html

REITER = (("vorrat", "Vorrat"), ("einkauf", "Einkauf"), ("verbrauch", "Verbrauch"), ("buffs", "Buffs"), ("raidzettel", "Raidzettel"))
NEU_LADEN = {"vorrat": 300, "einkauf": 300}           # die uebrigen Reiter laden nicht neu (Formulare, Messungen aendern sich selten)
REGEL_WORT = {"mindest": "Mindest", "billig": "Billig", "günstig": "Günstig", "horten": "Horten"}
PREIS_FARBE = {"günstig": "gruen", "normal": "", "teuer": "rot", "zu wenig Daten": "grau"}
EINHEIT = {"Abend": "je Abend", "Run": "je Run", "Stunde": "je Stunde"}
ART_WORT = {"raid": "Raidabend", "dungeon": "Dungeon-Run", "draussen": "draußen"}
URTEIL_FARBE = {"passt": "gruen", "Katalog zu hoch": "gelb", "Katalog zu niedrig": "rot", "zu wenig Abende": "grau", "nie benutzt": "blau",
                "stapelt": "gruen", "überschreibt": "rot", "widersprüchlich": "gelb"}
ORT = {"tasche": "Taschen", "bank": "Bank", "post": "Post", "auktion": "Auktionen"}
RAIDSTART = 1796770800      # 9.12.2026, 00:00 Ortszeit (Winterzeit): bis dahin sagt der Reiter Verbrauch, warum noch kein Abend da ist
FEHLER_SATZ = "Dieser Teil lässt sich gerade nicht berechnen. Einzelheiten stehen in daten\\protokoll.log."


# ---------------------------------------------------------------------------
# Kleine Hilfen
# ---------------------------------------------------------------------------

def _ganz(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _zahlwert(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _href(reiter, **param):
    """Adresse eines Reiters mit Filtern; der erste Reiter ohne r=."""
    teile = [] if reiter == REITER[0][0] else ["r=%s" % reiter]
    teile += ["%s=%s" % (k, v) for k, v in param.items() if v]
    return "/versorgung" + (("?" + "&".join(teile)) if teile else "")


def _dl(paare):
    """Aufklappzeile als Liste 'Begriff: Wert'. Werte: Html oder Text (wird maskiert); leere Werte fallen weg."""
    zeilen = ["<dt>%s</dt><dd>%s</dd>" % (e(k), v if isinstance(v, Html) else e(v)) for k, v in paare if v not in (None, "", [])]
    return Html("<dl>%s</dl>" % "".join(zeilen)) if zeilen else None


def _liste(saetze):
    saetze = [s for s in saetze if s]
    return Html("<br>".join(e(s) for s in saetze)) if saetze else None


def _leise_zeile(inhalt):
    """Eine leise Zeile ueber einer Tabelle, z. B. Katalogfehler hinter einer Kurzinfo."""
    return "<p class='leise klein'>%s</p>" % inhalt


def _hinweis_info(saetze, wort):
    """Viele Saetze (Katalogfehler, Grenzen der Messung) als ein Wort mit Zahl und Kurzinfo; ohne Saetze leer."""
    saetze = [s for s in saetze or () if s]
    return b.info(_liste(saetze), "%s: %d" % (wort, len(saetze))) if saetze else ""


def _hinweise(saetze, wort):
    """Dieselben Saetze als EINE leise Zeile."""
    i = _hinweis_info(saetze, wort)
    return _leise_zeile(i) if i else ""


def _prozent(abstand):
    """'+14 %', '−8 %', '±0 %' (Abstand zur Mitte der letzten Tage)."""
    if not _zahlwert(abstand):
        return ""
    p = int(round(abs(abstand) * 100))
    return "±0 %" if p == 0 else "%s%d %%" % ("+" if abstand > 0 else "−", p)


def _preislage(z):
    """Wort und Prozent: 'teuer +14 %'. Sortiert nach dem Abstand."""
    wort = z.get("zustand_preis")
    if not wort:
        return None
    marke = "<span class='zustand %s'>%s</span>" % (PREIS_FARBE.get(wort, "grau"), e(wort))
    p = _prozent(z.get("abstand")) if wort != "zu wenig Daten" else ""
    return (Html(marke + ((" " + e(p)) if p else "")), z.get("abstand") if _zahlwert(z.get("abstand")) else None)


def _menge(x):
    """Stueckzahl mit hoechstens einer Nachkommastelle."""
    if not _zahlwert(x):
        return None
    return int(x) if float(x).is_integer() else round(float(x), 1)


def _orte(orte):
    """'Rob: Taschen 4 · Bank 5' aus {(charakter, ort): n} oder {ort: n}."""
    je = {}
    for k, n in sorted((orte or {}).items(), key=lambda x: str(x[0])):
        if isinstance(k, tuple):
            je.setdefault(str(k[0]).split("-")[0], []).append("%s %s" % (ORT.get(k[1], k[1]), zahl(n)))
        else:
            je.setdefault("", []).append("%s %s" % (ORT.get(k, k), zahl(n)))
    return " · ".join(("%s: %s" % (c, ", ".join(t))) if c else ", ".join(t) for c, t in je.items())


def _item(konfig, z, tex=None, name=None):
    """Item aus einer Zeile mit schluessel oder item_id, name, qualitaet."""
    s = z.get("schluessel") or z.get("item") if isinstance(z.get("schluessel") or z.get("item"), str) else None
    if not s and _ganz(z.get("item_id")):
        s = "i:%d" % z["item_id"]
    q = z.get("qualitaet") if _ganz(z.get("qualitaet")) else None
    return b.item(konfig, s, name or z.get("name"), q, textur=(tex or {}).get(z.get("item_id")))


def _nummer(schluessel):
    """Itemnummer aus 'i:13510' (auch mit Variante); sonst None."""
    try:
        return int(str(schluessel)[2:].split("::")[0]) if str(schluessel or "").startswith("i:") else None
    except ValueError:
        return None


def _tag_frist(frist):
    """('7.12.', 'noch 7 Tage') aus der Frist des Zettels; ohne Frist (None, None)."""
    frist = frist if isinstance(frist, dict) else {}
    if not frist.get("datum"):
        return None, None
    tage = frist.get("tage")
    if not _zahlwert(tage):
        return alt._tag(frist["datum"]), None
    if tage < 0:
        return alt._tag(frist["datum"]), "vorbei"
    n = int(math.floor(tage))
    return alt._tag(frist["datum"]), "noch weniger als ein Tag" if n == 0 else ("noch 1 Tag" if n == 1 else "noch %d Tage" % n)


def _teil(name, f, *args):
    """Ein Reiter oder Block. Scheitert er, steht der Fehler im Protokoll und ein Satz auf der Seite; die Seite bricht nie."""
    try:
        return f(*args)
    except Exception:
        protokoll.fehler("Versorgung: Teil '%s' nicht gebaut" % name)
        return b.leer(FEHLER_SATZ)


# ---------------------------------------------------------------------------
# Daten (einmal je Anfrage; Tests geben sie fertig mit)
# ---------------------------------------------------------------------------

def _stand(con, konfig, jetzt, daten):
    if daten.get("stand") is None:
        daten["stand"] = import_module("..auswertung.versorgung", __package__).stand(con, konfig, jetzt)
    return daten["stand"]


def _zettel_und_verlauf(con, konfig, jetzt, daten, stand, mit_verlauf=False):
    """Einkaufszettel (vorratskauf.zettel) und Verlauf; fehlt das Modul oder scheitert es, None und []."""
    if "zettel" not in daten or (mit_verlauf and "verlauf" not in daten):
        modul = alt._lade_vorratskauf()
        if "zettel" not in daten:
            daten["zettel"] = alt._zettel(modul, con, konfig, jetzt, stand)
        if mit_verlauf and "verlauf" not in daten:
            daten["verlauf"] = alt._verlauf(modul, con, konfig, jetzt)
    return daten.get("zettel"), daten.get("verlauf") or []


# ---------------------------------------------------------------------------
# Reiter "Vorrat"
# ---------------------------------------------------------------------------

def _kachel_posten(items):
    posten = [i for i in items if i.get("zustand") != "kein Bedarf"]
    fehlt = [i for i in posten if (i.get("bestand") or 0) < (i.get("mindest") or 0)]
    return ("Posten gedeckt", "%d von %d" % (len(posten) - len(fehlt), len(posten)),
            ("unter Mindest: %d" % len(fehlt)) if fehlt else "nichts fehlt", "gelb" if fehlt else "gruen", "bereich_versorgung")    # Symbol wie GrobVersorgung.lua


def _kachel_rest(summe):
    ohne = len(summe.get("unbekannt") or [])
    return ("Rest kostet", e(geld(summe.get("kosten_mindest") or 0)),
            "bis Ziel %s%s" % (geld(summe.get("kosten_ziel") or 0, "kurz"), (", %d ohne Preis" % ohne) if ohne else ""),
            "gelb" if summe.get("kosten_mindest") else "gruen")


def _kachel_profil(p, allgemein):
    """Wie lange der Bestand fuer ein Profil reicht; gruen ab dem Ziel, gelb ab dem Mindestbestand, sonst rot (wie bisher)."""
    titel = "%s reicht für" % (p.get("name") or p.get("kennung") or "Profil")
    if not _zahlwert(p.get("reicht")):
        return (titel, "–", "noch kein Verbrauch eingetragen", "")
    r = p["reicht"]
    einheit = p.get("einheit") or "Abend"
    wert = "%s %s" % (alt._komma(max(0, r)), einheit if r == 1 else alt.EINHEIT_MEHRZAHL.get(einheit, einheit))
    je = p.get("einheiten_je_woche") or 0
    farbe = ""
    if je:
        farbe = "gruen" if r >= je * (allgemein.get("ziel_wochen") or 2) else ("gelb" if r >= je * (allgemein.get("mindest_wochen") or 1) else "rot")
    return (titel, e(wert), ("knapp: %s" % p["engpass"]) if p.get("engpass") else "kein Engpass", farbe, "instanz_raid" if einheit == "Abend" else None)


def _kachel_abend(stand):
    summe = stand.get("summe") or {}
    if not _ganz(summe.get("kosten_je_abend")):
        return None
    profile = stand.get("profile") or ()
    raid = [p for p in profile if p.get("haupt") and p.get("einheit") == "Abend"] or [p for p in profile if p.get("einheit") == "Abend"]
    abende = raid[0].get("einheiten_je_woche") if raid else None
    hinweis = "zu heutigen Preisen"
    if _ganz(summe.get("kosten_je_woche")):
        hinweis = "je Woche %s%s" % (geld(summe["kosten_je_woche"], "kurz"), (" bei %s Abenden" % alt._komma(abende)) if abende else "")
    return ("Ein Raidabend kostet", e(geld(summe["kosten_je_abend"])), hinweis)


def _aktion(i, posten, warten):
    """Was mit dem Item zu tun ist, als ein Wort (mit Link zum Einkauf, wenn es auf dem Zettel steht)."""
    schl = [i.get("item_id"), i.get("schluessel"), i.get("name")]
    if posten is not None and any(k is not None and k in posten for k in schl):
        return (Html("%s<a href='%s'>Kaufen</a>" % (b.symbol("aktion_kaufen"), _href("einkauf"))), "1")
    unter = i.get("zustand") in ("fehlt", "unter Mindest", "unter Ziel")
    selbst = {"farmen": "Farmen", "quest": "Quest"}.get(i.get("herkunft"))
    if selbst and (unter or any(k is not None and k in warten for k in schl)):
        return (selbst, "2")
    if any(k is not None and k in warten for k in schl):
        return (Html("%s<a href='%s'>Warten</a>" % (b.symbol("zustand_warten"), _href("einkauf"))), "3")
    if unter and posten is None:                               # ohne Einkaufszettel: was fehlt, ist zu kaufen
        return ("Kaufen", "1")
    if i.get("zustand") == "über Höchst":
        return ("Überschuss", "4")
    return None


def _je_schluessel(zeilen):
    aus = {}
    for z in zeilen:
        for k in (z.get("item_id"), z.get("schluessel"), z.get("name")):
            if k is not None:
                aus[k] = z
    return aus


def _wirkung(i):
    g = i.get("gemessen") or {}
    if g.get("wirkung"):
        return Html("%s %s" % (e(g["wirkung"]), b.beleg("gemessen")))
    if i.get("wirkung_text"):
        return Html("%s %s" % (e(i["wirkung_text"]), b.beleg(i.get("beleg") or "keine Daten")))
    return None


def _dauer_min(i):
    g = i.get("gemessen") or {}
    if g.get("dauer_min"):
        return Html("%s %s" % (e(alt._minuten(g["dauer_min"])), b.beleg("gemessen")))
    return alt._minuten(i.get("dauer_min")) if i.get("dauer_min") else None


def _haelt(i, wo):
    """'hält', 'fällt ab', 'bleibt', 'geht verloren' mit Beleg; nur wo bekannt oder gemessen (wie bisher)."""
    g = i.get("gemessen") or {}
    gemessen, katalog, ja, nein = (g.get("raid"), i.get("im_raid"), "hält", "fällt ab") if wo == "raid" else (g.get("tod"), i.get("nach_tod"), "bleibt", "geht verloren")
    if gemessen:
        return Html("%s %s" % (e(gemessen), b.beleg("gemessen")))
    if isinstance(katalog, str) and katalog and katalog != "unbekannt":
        return Html("%s %s" % (e({"ja": ja, "nein": nein, "verloren": "geht verloren"}.get(katalog, katalog)), b.beleg(i.get("beleg") or "keine Daten")))
    if isinstance(katalog, bool):
        return Html("%s %s" % (ja if katalog else nein, b.beleg(i.get("beleg") or "keine Daten")))
    return None


def _konflikt(i, konflikte):
    """Ausschlussgruppe des Items mit den anderen Items und dem Beleg (gemessen oder vermutet)."""
    for k in konflikte:
        if i.get("name") in (k.get("items") or ()):
            andere = [n for n in k.get("items") or () if n != i.get("name")]
            beleg = k.get("beleg") or "vermutet"
            if beleg == "gemessen: stapelt":
                wort = b.beleg("gemessen", "Im Spiel gesehen: wirken zusammen.")
                text = "wirken zusammen"
            elif beleg == "gemessen: überschreibt":
                wort = b.beleg("gemessen", "Im Spiel gesehen: nur eines wirkt.")
                text = "nur eines wirkt"
            else:
                wort = b.beleg(beleg, "Noch nicht im Spiel gesehen. Benutzt du zwei davon nacheinander, sieht das Addon, ob beide Buffs bleiben.")
                text = "überschreiben sich wahrscheinlich"
            return Html("%s: %s mit %s %s" % (e(k.get("gruppe") or i.get("ausschluss") or "Gruppe"), e(text), e(", ".join(andere)), wort))
    if i.get("ausschluss"):
        return Html("%s %s" % (e(i["ausschluss"]), b.info("Kein zweites Item dieser Gruppe im Katalog.")))
    return None


def _verbrauch_text(i, profile):
    teile = []
    for p in profile:
        v = (i.get("verbrauch") or {}).get(p.get("kennung"))
        if v:
            teile.append("%s %s %s" % (p.get("name") or p.get("kennung"), alt._komma(v), EINHEIT.get(p.get("einheit"), "")))
    return " · ".join(teile)


def _vorrat_detail(i, profile, konflikte):
    herkunft = alt.HERKUNFT.get(i.get("herkunft"), i.get("herkunft")) if i.get("herkunft") else None
    if i.get("gebunden"):
        herkunft = ("%s, gebunden" % herkunft) if herkunft else "gebunden"
    stapel = None
    if i.get("stapel"):
        stapel = "Stapel %s%s" % (zahl(i["stapel"]), (" · %s für das Ziel" % ("1 Platz" if i.get("plaetze_ziel") == 1 else "%s Plätze" % zahl(i["plaetze_ziel"]))) if i.get("plaetze_ziel") else "")
    je_abend = None
    if _zahlwert(i.get("je_abend")) and i["je_abend"] > 0:
        je_abend = "%s Stück%s%s" % (alt._komma(i["je_abend"]), (", %s" % geld(i["kosten_je_abend"])) if _ganz(i.get("kosten_je_abend")) else "",
                                     (", je Raidstunde %s" % geld(i["kosten_je_stunde"])) if _ganz(i.get("kosten_je_stunde")) else "")
    reicht = None
    if _zahlwert(i.get("reicht_wochen")):
        reicht = "%s Wochen bei %s je Woche" % (alt._komma(i["reicht_wochen"]), alt._komma(i.get("je_woche")))
    beleg = None
    if i.get("beleg") or i.get("quelle"):
        beleg = Html("%s%s" % (b.beleg(i.get("beleg") or "keine Daten"), (" " + e(i["quelle"])) if i.get("quelle") else ""))
    return _dl([("Wirkung", _wirkung(i)), ("Dauer", _dauer_min(i)), ("im Raid", _haelt(i, "raid")), ("nach dem Tod", _haelt(i, "tod")),
                ("Ausschluss", _konflikt(i, konflikte)), ("Abklingzeit", i.get("cooldown")), ("Verbrauch", _verbrauch_text(i, profile)),
                ("reicht", reicht), ("je Abend", je_abend),
                ("Preis je Stück", geld(i["preis"]) if _ganz(i.get("preis")) else "kein Preis"),
                ("bis Mindest", geld(i["kosten_mindest"]) if _ganz(i.get("kosten_mindest")) and i["kosten_mindest"] else None),
                ("Herkunft", herkunft), ("Lager", _orte(i.get("orte"))), ("Plätze", stapel), ("Beleg", beleg)])


def _tabelle_vorrat(konfig, stand, items, zettel, tex, profil):
    posten = _je_schluessel(alt._zeilen(zettel, "posten")) if zettel is not None else None
    warten = _je_schluessel(alt._zeilen(zettel, "warten")) if zettel is not None else {}
    profile = [p for p in stand.get("profile") or () if isinstance(p, dict)]
    konflikte = [k for k in stand.get("konflikte") or () if isinstance(k, dict)]
    summe = stand.get("summe") or {}
    plaetze = list(stand.get("plaetze") or ())                 # Reihenfolge der Plaetze aus der Vorlage
    zeilen = []
    for i in items:
        bestand, mindest, ziel = i.get("bestand") or 0, i.get("mindest"), i.get("ziel")
        fehlt = max(0, (ziel or 0) - bestand)
        if fehlt and not _ganz(i.get("kosten_ziel")):
            bis_ziel = b.beleg("keine Daten", "Kein Preis bekannt: Weder der Marktstand noch die Preisdatei nennen ein Angebot, oder das Item ist gebunden.")
        else:
            bis_ziel = i.get("kosten_ziel") or None
        platz = i.get("platz") or "ohne Platz"
        zeilen.append(b.zeile(
            (platz, "%02d" % (plaetze.index(platz) if platz in plaetze else 99)), _item(konfig, i, tex),
            (b.balken(bestand, mindest, ziel, zahl(bestand)), bestand), mindest, ziel, i.get("hoechst"), fehlt or None, bis_ziel,
            (Html(alt._marke(i.get("zustand"))), str(list(alt.V_ZUSTAND).index(i["zustand"])) if i.get("zustand") in alt.V_ZUSTAND else "9"),
            _aktion(i, posten, warten),
            detail=_vorrat_detail(i, profile, konflikte), leise=i.get("zustand") == "kein Bedarf"))
    gold = summe.get("gold")
    rest = (" Von deinem Gold (%s) bleiben danach %s." % (geld(gold), geld(gold - (summe.get("kosten_ziel") or 0)))) if _ganz(gold) and gold > 0 else ""
    titel = "Vorrat" + ((" · %s" % profil["name"]) if profil else "")
    return b.tabelle(
        [b.spalte("Platz", "zustand", "Der Buff-Platz. Items desselben Platzes ersetzen sich meist; welche genau, steht unter ▸ bei Ausschluss."),
         b.spalte("Item", "item"),
         b.spalte("Bestand", "zahl", "Alle Charaktere laut Bestandsaufnahme (eigene Erfassung oder Syndicator): Taschen, Bank, Post. Der Balken zeigt den Bestand gegen Mindest (Strich) und Ziel (Strich): "
                                     "rot unter Mindest, gelb unter Ziel, sonst grün."),
         b.spalte("Min.", "zahl", "Mindestbestand: reicht für eine Raidwoche. So viel ist reserviert und geht in keine Verkaufsliste."),
         b.spalte("Ziel", "zahl", "Zielbestand: reicht für zwei Raidwochen."),
         b.spalte("Max.", "zahl", "Höchstbestand: bis hierher wird nur bei sehr niedrigem Preis gehortet."),
         b.spalte("fehlt", "zahl", "Stück bis zum Ziel."),
         b.spalte("bis Ziel", "geld", "Was die fehlenden Stück bis zum Ziel heute am AH kosten (Orderbuch oder Preisdatei)." + rest),
         b.spalte("Zustand", "zustand", "Gegen die Grenzen: Fehlt, Unter Mindest, Unter Ziel, Gedeckt, Über Höchst, Kein Bedarf (grau, am Ende)."),
         b.spalte("Aktion", "aktion", "Kaufen: steht heute auf dem Einkaufszettel. Warten: fehlt, aber heute nicht kaufen. Farmen, Quest: nicht vom AH.")],
        zeilen, titel=titel, stand="%d Items" % len(zeilen),
        kopf_zusatz=b.info("Hinter einer Angabe unter ▸ steht, woher sie stammt: gemessen heißt vom Addon im Spiel gesehen, nachgelesen heißt aus einer "
                           "Datenbank, vermutet heißt noch nicht belegt. Mindestbestand heißt: reicht für eine Raidwoche. Ziel heißt: reicht für zwei."),
        leer_text="Kein Item in diesem Profil.", sortierbar=True, filterbar=True, kennung="vorrat")


def _tabelle_raidstunde(konfig, stand, tex):
    """Je Ausschlussgruppe die Alternativen mit ihren Kosten je Raidstunde. Nur Zahlen, keine Empfehlung."""
    gruppen = [g for g in stand.get("alternativen") or () if isinstance(g, dict) and g.get("zeilen")]
    if not gruppen:
        return ""
    belege = {k.get("gruppe"): k.get("beleg") or "vermutet" for k in stand.get("konflikte") or () if isinstance(k, dict)}
    zeilen = []
    for n, g in enumerate(gruppen):
        name = g.get("gruppe") or "ohne Namen"
        beleg = belege.get(g.get("gruppe"), "vermutet")
        wort = {"gemessen: stapelt": "stapelt", "gemessen: überschreibt": "überschreibt", "gemessen: widersprüchlich": "widersprüchlich"}.get(beleg)
        gruppe_beleg = (Html("<span class='zustand %s'>%s</span>" % (URTEIL_FARBE.get(wort, "grau"), e(wort))) if wort else b.beleg(beleg))
        for z in g["zeilen"]:
            if not isinstance(z, dict):
                continue
            wirkung = Html("%s %s" % (e(z["wirkung_text"]), b.beleg(z.get("beleg")))) if z.get("wirkung_text") and z.get("beleg") else (z.get("wirkung_text") or None)
            zeilen.append(b.zeile((name, "%03d" % n), _item(konfig, z, tex), wirkung,
                                  (alt._minuten(z.get("dauer_min")), z.get("dauer_min")) if z.get("dauer_min") else None,
                                  z["preis"] if _ganz(z.get("preis")) else b.beleg("keine Daten"),
                                  z["kosten_je_stunde"] if _ganz(z.get("kosten_je_stunde")) else b.beleg("keine Daten"),
                                  Html("<span class='zustand blau'>✓ geplant</span>") if z.get("gewaehlt") else None, gruppe_beleg))
    return ("<h2>Was eine Raidstunde kostet%s</h2>" % b.info(
        "Diese Buffs ersetzen sich wahrscheinlich gegenseitig. Du zahlst also nur für einen. Der billigere kann genügen. Hier, unter Vorrat, weil es "
        "um die Wahl des Buffs für den Vorrat geht, nicht um den Einkauf von heute.")) + b.tabelle(
        [b.spalte("Gruppe", "zustand", "Ausschlussgruppe aus versorgung.toml: Buffs, die nicht zusammen wirken."), b.spalte("Item", "item"),
         b.spalte("Wirkung", "text", "Laut Katalog, mit Beleg."), b.spalte("Dauer", "zahl"), b.spalte("Preis", "geld", "Je Stück, heute."),
         b.spalte("je Raidstunde", "geld", "Aufgerundet 60 / Dauer Stück mal Preis: was es kostet, den Buff eine Raidstunde lang zu halten."),
         b.spalte("geplant", "zustand", "✓ geplant: Der Katalog sieht dieses Item für den Raid vor (Verbrauch je Abend über 0)."),
         b.spalte("Gruppe belegt", "zustand", "vermutet: noch nicht im Spiel gesehen. stapelt oder überschreibt: vom Addon gesehen, siehe Reiter Buffs.")],
        zeilen, sortierbar=True, kennung="raidstunde")


def _reiter_vorrat(con, konfig, jetzt, q, daten):
    try:
        stand = _stand(con, konfig, jetzt, daten)
    except Exception:
        protokoll.fehler("Versorgung: Stand nicht berechnet")
        return b.leer("Die Versorgung lässt sich gerade nicht berechnen. Einzelheiten stehen in daten\\protokoll.log.")
    items = [i for i in stand.get("items") or () if isinstance(i, dict)]
    t = [_hinweise(stand.get("fehler"), "Katalog, Hinweise")]
    if not items:
        t.append(b.leer(stand.get("ohne_vorlage") or Html("Noch kein Item in der Versorgung. Lege auf der Seite Listen ein Profil für deinen Charakter an und wähle eine Vorlage.")))
        return "".join(t)
    zettel, _ = _zettel_und_verlauf(con, konfig, jetzt, daten, stand)
    profile = [p for p in stand.get("profile") or () if isinstance(p, dict)]
    profil = next((p for p in profile if p.get("kennung") == (q.get("p") or "")), None)
    zeige = profil or next((p for p in profile if p.get("haupt")), None) or next((p for p in profile if p.get("einheit") == "Abend"), None) \
        or (profile[0] if profile else None)
    reihe = [_kachel_posten(items), _kachel_rest(stand.get("summe") or {})]
    if zeige:
        reihe.append(_kachel_profil(zeige, stand.get("allgemein") or {}))
    reihe.append(_kachel_abend(stand))
    reihe.append(("Plätze", zahl((stand.get("summe") or {}).get("plaetze")), "Taschen und Bank für das Ziel"))
    t.insert(0, kacheln([k for k in reihe if k][:5]))
    if profile:
        t.append(b.filterleiste([("Profil", [("alle", _href("vorrat"), profil is None)] + [
            (p.get("name") or p.get("kennung"), _href("vorrat", p=p.get("kennung")), p is profil) for p in profile])]))
    if profil is not None:
        items = [i for i in items if ((i.get("verbrauch") or {}).get(profil.get("kennung")) or 0) > 0]
    alternativen = [z for g in stand.get("alternativen") or () if isinstance(g, dict) for z in g.get("zeilen") or () if isinstance(z, dict)]
    tex = alt._texturen(con, list(stand.get("items") or []) + alternativen)
    t.append(_tabelle_vorrat(konfig, stand, items, zettel, tex, profil))
    t.append(_tabelle_raidstunde(konfig, stand, tex))
    return "".join(t)


# ---------------------------------------------------------------------------
# Reiter "Einkauf"
# ---------------------------------------------------------------------------

def _beleg_kauf(z):
    if z.get("geprueft") is None:
        return b.beleg("geschätzt", "Das Orderbuch ist nicht geprüft: Kosten aus dem billigsten Preis. Vor dem Kauf zeigt das AH, was es wirklich kostet.")
    if _ganz(z.get("geprueft")):
        return b.beleg("geprüft", "Orderbuch vom %s." % uhr(z["geprueft"]))
    return b.beleg("geprüft")


def _tiefe(z):
    """Stueck im Orderbuch bis zur Grenze und die naechste Preisstufe, als Zahlen; Warnung, wenn es nicht reicht."""
    tiefe = z.get("tiefe") if isinstance(z.get("tiefe"), dict) else {}
    n = tiefe.get("menge")
    if not _ganz(n):
        return None
    naechster = ("nächste Stufe %s je Stück" % geld(tiefe["naechster"], "genau")) if _ganz(tiefe.get("naechster")) else "nächste Stufe unbekannt"
    text = "%s Stück bis zur Grenze · %s" % (zahl(n), naechster)
    if n < (z.get("menge") or 0) and z.get("geprueft") is not None:
        return Html("%s %s" % (e(text), b.beleg("zu dünn", "Im Orderbuch liegen zu diesem Preis nur %s Stück. %s" % (
            zahl(n), ("Das nächste kostet %s je Stück." % geld(tiefe["naechster"], "genau")) if _ganz(tiefe.get("naechster")) else "Was danach kommt, ist nicht bekannt."))))
    return text


def _einkauf_detail(z):
    teile = " · ".join("%s %s" % (REGEL_WORT.get(t.get("regel"), t.get("regel")), zahl(t.get("stueck"))) for t in z.get("teile") or () if isinstance(t, dict))
    lage = None
    if _ganz(z.get("preis")):
        lage = "heute %s je Stück%s" % (geld(z["preis"], "genau"), (" · Mitte der letzten %s Tage %s (%s)" % (zahl(z.get("tage")), geld(z["mitte"]), _prozent(z.get("abstand"))))
                                       if _ganz(z.get("mitte")) else (" · %s Tage Verlauf" % zahl(z.get("tage") or 0)))
    return _dl([("Bestand", "hast %s · Mindest %s · Ziel %s%s" % (zahl(z.get("bestand")), zahl(z.get("mindest")), zahl(z.get("ziel")),
                                                                    (" · Höchst %s" % zahl(z["hoechst"])) if _ganz(z.get("hoechst")) else "")),
                ("Regeln", teile), ("wartet", ("%s Stück bis zum Ziel" % zahl(z["wartet"])) if _ganz(z.get("wartet")) and z["wartet"] else None),
                ("Preis", lage), ("Orderbuch", _tiefe(z))])


def _warum_wort(z, i):
    """Warum ein Posten wartet, als ein Wort; der ganze Satz steht in der Kurzinfo."""
    if i.get("herkunft") == "farmen":
        return "farmen"
    if i.get("herkunft") == "quest":
        return "Quest"
    if i.get("gebunden"):
        return "gebunden"
    if (not z.get("schluessel") and not z.get("item_id")) or str(z.get("kurz") or "").startswith("Item unbekannt"):
        return "unbekannt"
    if "kein Preis" in str(z.get("kurz") or ""):
        return "kein Preis"
    if z.get("zustand_preis") == "teuer":
        return "teuer"
    return "abwarten"


def _reserve_stand(con, konfig, jetzt, daten):
    """Eiserne Reserve (S21, O10) aus der EINEN Rechnung ueber alle Kaeufe (empfehlungen.liste -> listen.budget): (zurueck je Item,
    budget). Scheitert die Liste, ({}, None): dann steht nichts zurueckgestellt da."""
    if "reserve_je_item" not in daten:
        try:
            from ..auswertung import empfehlungen, reserve
            d = empfehlungen.liste(con, konfig, jetzt)
            daten["reserve_je_item"], daten["reserve_budget"] = reserve.zurueck_je_item(d), d.get("budget")
        except Exception:
            protokoll.fehler("Versorgung: Budget nicht gerechnet")
            daten["reserve_je_item"], daten["reserve_budget"] = {}, None
    return daten["reserve_je_item"], daten["reserve_budget"]


def _tabelle_zettel(konfig, zettel, stand, tex, zurueck=None, bu=None):
    je_item = alt._je_item(stand.get("items") or [])
    summe = zettel.get("summe") if isinstance(zettel.get("summe"), dict) else {}
    posten = alt._zeilen(zettel, "posten")
    zeilen, geschaetzt = [], False
    for z in posten:
        i = alt._aus_stand(je_item, z)
        selbst = i.get("herkunft") in ("farmen", "quest")
        if selbst:
            grenze = kosten = lage = None
            beleg = None
        else:
            grenze = (Html("≤ " + e(geld(z["grenze"], "genau"))), z["grenze"]) if _ganz(z.get("grenze")) else None
            kosten = z["kosten"] if _ganz(z.get("kosten")) else b.beleg("keine Daten", "Kein Preis für die ganze Menge.")
            lage = _preislage(z)
            beleg = _beleg_kauf(z)
            geschaetzt = geschaetzt or z.get("geprueft") is None
        regel = {"farmen": "Farmen", "quest": "Quest"}.get(i.get("herkunft")) or REGEL_WORT.get(z.get("regel"), z.get("regel") or "–")
        zr = (zurueck or {}).get(z.get("schluessel"))
        regel_html = e(regel) + (b.info(z["grund"]) if z.get("grund") else "")
        if zr and not selbst:
            regel_html += " " + b.beleg("zurückgestellt", zr["grund"] + ". Ein Hinweis, keine Sperre: Kaufen geht trotzdem.")
        zeilen.append(b.zeile(_item(konfig, alt._bild(z, i), tex), z.get("menge"), grenze, kosten, lage,
                              Html(regel_html), beleg, detail=_einkauf_detail(z)))
    gesamt = summe["kosten"] if _ganz(summe.get("kosten")) else sum(z["kosten"] for z in posten if _ganz(z.get("kosten")))
    n_posten = summe["posten"] if _ganz(summe.get("posten")) else len(posten)
    stueck = summe["stueck"] if _ganz(summe.get("stueck")) else sum(z.get("menge") or 0 for z in posten)
    gold = summe["gold"] if _ganz(summe.get("gold")) else (stand.get("summe") or {}).get("gold")
    datum, noch = _tag_frist(zettel.get("frist"))
    kopf = []
    if posten:
        kopf.append("<span class='stand'>Zusammen %s · %s Posten · %s Stück</span>" % (e(geld(gesamt)), zahl(n_posten), zahl(stueck)))
        if geschaetzt:
            kopf.append(b.beleg("teils geschätzt"))
        n_zurueck = sum(1 for z in posten if (zurueck or {}).get(z.get("schluessel")))
        if n_zurueck:
            kopf.append("<span class='t-gelb'>%s zurückgestellt</span>%s" % (zahl(n_zurueck), b.info(
                "Kauf würde eiserne Reserve anbrechen: Nach der Rangfolge aller Käufe (Versorgung vor Berufen vor Handel) reicht das Gold "
                "ohne die eiserne Reserve (%s) für diese Posten gerade nicht. Nichts wird gestrichen; sie rücken nach, sobald Gold da ist."
                % geld((bu or {}).get("reserve")))))
        if isinstance(bu, dict) and _ganz(bu.get("verfuegbar")) and _ganz(bu.get("gold")) and bu["gold"] > 0:   # nur mit bekanntem Gold
            rest = bu["verfuegbar"] - gesamt
            if rest >= 0:
                kopf.append(b.info("Verfügbar sind %s (Gold %s minus eiserne Reserve %s); danach bleiben %s." % (
                    geld(bu["verfuegbar"]), geld(bu.get("gold")), geld(bu.get("reserve")), geld(rest))))
            else:
                kopf.append("<span class='t-rot'>Gold fehlt %s</span>%s" % (e(geld(-rest)), b.info(
                    "Verfügbar sind %s (Gold %s minus eiserne Reserve %s); für alle Posten fehlen %s." % (
                        geld(bu["verfuegbar"]), geld(bu.get("gold")), geld(bu.get("reserve")), geld(-rest)))))
        elif _ganz(gold) and gold > 0:
            rest = gold - gesamt
            if rest >= 0:
                kopf.append(b.info("Von deinem Gold (%s) bleiben danach %s." % (geld(gold), geld(rest))))
            else:
                kopf.append("<span class='t-rot'>Gold fehlt %s</span>%s" % (e(geld(-rest)), b.info("Dein Gold (%s) reicht dafür nicht; es fehlen %s." % (geld(gold), geld(-rest)))))
    kopf.append(b.info("Das Programm kauft nichts. Kaufen tust du im Spiel. Dieselbe Liste steht im Addon GROB am Auktionshaus.", "kauft nichts"))
    if zettel.get("fehler"):
        kopf.append(b.info(_liste(zettel["fehler"]), "Datenlage unvollständig"))
    frist = None
    if datum:
        frist = "Frist Mindestbestand %s%s" % (datum, (", %s" % noch) if noch else "")
    return b.tabelle(
        [b.spalte("Item", "item"), b.spalte("Menge", "zahl"),
         b.spalte("Grenze", "geld", "Höchstpreis je Stück. Eine Preisgrenze ist eine Grenze, kein Preis von jetzt.", geldart="genau"),
         b.spalte("Kosten", "geld", "Für die ganze Menge, nach dem Orderbuch.", geldart="genau"),
         b.spalte("Preislage", "zustand", "Heutiger Preis gegen die Mitte der letzten Tage (Median der Tagesmediane): günstig, normal, teuer; "
                                         "zu wenig Daten unter 3 Tagen Verlauf. Die Zahl ist der Abstand zur Mitte."),
         b.spalte("Regel", "text", "Mindest: bis zum Mindestbestand. Billig: bis zum Ziel, weil es wenig kostet. Günstig: bis zum Ziel, weil der Preis "
                                   "günstig ist. Horten: über das Ziel, weil der Preis sehr niedrig ist. Der Grund steht am Info-Zeichen."),
         b.spalte("Beleg", "zustand", "geprüft: Orderbuch gesehen (eigene Prüfung oder Marktstand). geschätzt: aus dem billigsten Preis.")],
        zeilen, titel="Heute kaufen", stand=frist, kopf_zusatz=Html(" ".join(kopf)), leer_text="Heute ist nichts zu kaufen.",
        sortierbar=True, filterbar=len(zeilen) > 8, kennung="einkauf")


def _herstell_detail(z):
    """Aufklappzeile einer Herstell-Aufgabe: Zutaten (aus dem Lager, zu kaufen) und die Zahl der Herstellungen."""
    zutaten = []
    for x in z.get("zutaten") or ():
        if not isinstance(x, dict):
            continue
        teile = []
        if _ganz(x.get("eigen")) and x["eigen"]:
            teile.append("%s aus dem Lager (entgangener Erlös %s)" % (zahl(x["eigen"]), geld(x.get("wert"), "genau")))
        if _ganz(x.get("fehlt")) and x["fehlt"]:
            teile.append("%s kaufen (%s)" % (zahl(x["fehlt"]), geld(x.get("kupfer"), "genau")))
        zutaten.append("%s %s: %s" % (zahl(x.get("bedarf")), x.get("name") or "?", ", ".join(teile) or "–"))
    return _dl([("Rezept", z.get("rezept")), ("Herstellungen", zahl(z["herstellungen"]) if _ganz(z.get("herstellungen")) else None),
                ("Zutaten", _liste(zutaten)),
                ("Bestand", "hast %s · Mindest %s · Ziel %s" % (zahl(z.get("bestand")), zahl(z.get("mindest")), zahl(z.get("ziel"))))])


def _tabelle_herstellen(konfig, zettel, stand, tex):
    """Herstell-Aufgaben des Zettels (S10, herstellweg): selbst herstellen ist billiger als fertig kaufen. Ihre fehlenden Zutaten stehen
    oben unter "Heute kaufen" ("für n × Produkt")."""
    je_item = alt._je_item(stand.get("items") or [])
    aufgaben = alt._zeilen(zettel, "herstellen")
    if not aufgaben:
        return ""
    zeilen = []
    for z in aufgaben:
        i = alt._aus_stand(je_item, z)
        kosten = z["kosten_herstellen"] if _ganz(z.get("kosten_herstellen")) else b.beleg("keine Daten")
        fertig = z["kosten_fertig"] if _ganz(z.get("kosten_fertig")) else b.beleg("nicht zu haben", "Das Fertigprodukt liegt gerade nicht im AH.")
        zeilen.append(b.zeile(_item(konfig, alt._bild(z, i), tex), z.get("menge"), kosten, fertig,
                              Html(e(REGEL_WORT.get(z.get("regel"), z.get("regel") or "–")) + (b.info(z["grund"]) if z.get("grund") else "")),
                              detail=_herstell_detail(z)))
    return b.tabelle([b.spalte("Produkt", "item"), b.spalte("Menge", "zahl"),
                      b.spalte("Kosten", "geld", "Zutaten kaufen plus entgangener Erlös der Zutaten aus dem Lager (was sie beim Verkauf brächten), "
                                                 "plus Herstellzeit, wenn eingestellt.", geldart="genau"),
                      b.spalte("gegen fertig kaufen", "geld", "Was dieselbe Menge fertig am AH kostete, nach dem Orderbuch.", geldart="genau"),
                      b.spalte("Regel", "text", "Wofür die Menge gebraucht wird (Mindest, Billig, Günstig, Horten). Der Grund steht am Info-Zeichen.")],
                     zeilen, kopf_zusatz=b.info("Selbst herstellen ist hier billiger als fertig kaufen. Die fehlenden Zutaten stehen oben unter "
                                                "„Heute kaufen“. Ein Weg, den du in der Liste von Hand einstellst, gilt immer."),
                     sortierbar=True, kennung="herstellen")


def _tabelle_warten(konfig, zettel, stand, tex):
    je_item = alt._je_item(stand.get("items") or [])
    warten = alt._zeilen(zettel, "warten")
    if not warten:
        return ""
    zeilen = []
    for z in warten:
        i = alt._aus_stand(je_item, z)
        selbst = i.get("herkunft") in ("farmen", "quest")
        fehlt = max(0, (z.get("ziel") or 0) - (z.get("bestand") or 0))
        zeilen.append(b.zeile(_item(konfig, alt._bild(z, i), tex), z.get("bestand"), z.get("mindest"), z.get("ziel"), fehlt or None,
                              None if selbst else _preislage(z), Html(e(_warum_wort(z, i)) + (b.info(z["grund"]) if z.get("grund") else "")),
                              detail=_dl([("Preis", "heute %s je Stück" % geld(z["preis"], "genau") if _ganz(z.get("preis")) else None),
                                          ("Mitte", ("%s, letzte %s Tage" % (geld(z["mitte"]), zahl(z.get("tage")))) if _ganz(z.get("mitte")) else None),
                                          ("Weg", alt._weg(i) if selbst else None)])))
    return b.tabelle([b.spalte("Item", "item"), b.spalte("Bestand", "zahl"), b.spalte("Min.", "zahl"), b.spalte("Ziel", "zahl"),
                      b.spalte("fehlt", "zahl", "Stück bis zum Ziel."), b.spalte("Preislage", "zustand"),
                      b.spalte("Warum", "text", "teuer: der Preis liegt über der Grenze. abwarten: der Rest bis zum Ziel kostet mehr als die Grenze für "
                                                "sofort. kein Preis, unbekannt: es gibt keinen Preis. farmen, Quest, gebunden: nicht vom AH.")],
                     zeilen, kopf_zusatz=b.info("Diese Items fehlen noch. Heute lohnt der Kauf aber nicht, oder sie kommen nicht vom Auktionshaus."),
                     sortierbar=True, kennung="warten")


def _block_verlauf(konfig, verlauf, con=None):
    """Was der Zettel an welchem Tag empfohlen hat und was danach gekauft wurde: zugeklappt."""
    if not verlauf:
        return ""
    zeilen = []
    tex = alt._texturen(con, [dict(item_id=_nummer(v.get("item")) or v.get("item_id")) for v in verlauf])
    for v in verlauf:
        g = v.get("gekauft") if isinstance(v.get("gekauft"), dict) else {}
        stueck = g.get("stueck") if _ganz(g.get("stueck")) else v.get("gekauft_stueck")
        kupfer = g.get("kupfer") if _ganz(g.get("kupfer")) else v.get("gekauft_kupfer")
        schl = v.get("item") if isinstance(v.get("item"), str) else (("i:%d" % v["item_id"]) if _ganz(v.get("item_id")) else None)
        zeilen.append(b.zeile((alt._tag(v["tag"]) if v.get("tag") else None, str(v.get("tag") or "")),
                              b.item(konfig, schl, v.get("name") or "–", textur=tex.get(_nummer(schl))),
                              v["menge"] if _ganz(v.get("menge")) else None, v["grenze"] if _ganz(v.get("grenze")) else None,
                              v["preis"] if _ganz(v.get("preis")) else None, stueck if _ganz(stueck) else None,
                              kupfer if _ganz(kupfer) and kupfer else None))
    tab = b.tabelle([b.spalte("Tag", "text"), b.spalte("Item", "item"), b.spalte("empfohlen", "zahl"), b.spalte("Grenze", "geld", geldart="genau"),
                     b.spalte("Preis damals", "geld", geldart="genau"), b.spalte("gekauft", "zahl"), b.spalte("bezahlt", "geld", geldart="genau")],
                    zeilen, kopf_zusatz=b.info("Gekauft heißt: laut TSM-Buchhaltung am Auktionshaus gekauft, nachdem der Zettel das Item genannt hat. "
                                               "Ob ein Kauf zur Empfehlung gehört und ob er etwas gespart hat, sagt diese Liste nicht."),
                    sortierbar=True, kennung="verlauf")
    return b.detail("Was empfohlen und was gekauft wurde · %d Zeilen, 30 Tage" % len(zeilen), tab)


def _tabelle_ohne_zettel(konfig, items, tex):
    """Ohne Rechenmodul des Zettels: was unter Mindest oder Ziel liegt (wie die alte einfache Liste)."""
    zeilen = []
    for i in items:
        if i.get("zustand") not in ("fehlt", "unter Mindest", "unter Ziel"):
            continue
        bis = "mindest" if i["zustand"] != "unter Ziel" else "ziel"
        fehlt = max(0, (i.get(bis) or 0) - (i.get("bestand") or 0))
        selbst = i.get("herkunft") in ("farmen", "quest")
        kosten = None if selbst else (i.get("kosten_" + bis) if _ganz(i.get("kosten_" + bis)) else b.beleg("keine Daten"))
        zeilen.append(b.zeile(_item(konfig, i, tex), Html(alt._marke(i["zustand"])), fehlt, "Mindest" if bis == "mindest" else "Ziel", kosten,
                              {"farmen": "Farmen", "quest": "Quest"}.get(i.get("herkunft"), "Kaufen")))
    return b.tabelle([b.spalte("Item", "item"), b.spalte("Zustand", "zustand"), b.spalte("fehlt", "zahl"), b.spalte("bis", "zustand"),
                      b.spalte("kostet", "geld"), b.spalte("Aktion", "aktion")],
                     zeilen, titel="Heute zu tun", kopf_zusatz=b.info("Der Einkaufszettel lässt sich gerade nicht rechnen; das ist die einfache Liste. "
                                                                      "Zuerst die roten Zeilen: Sie fehlen schon für eine Raidwoche.", "ohne Zettel"),
                     leer_text="Nichts. Jedes Item liegt mindestens beim Ziel.", sortierbar=True, kennung="einkauf")


def _reiter_einkauf(con, konfig, jetzt, q, daten):
    try:
        stand = _stand(con, konfig, jetzt, daten)
    except Exception:
        protokoll.fehler("Versorgung: Stand nicht berechnet")
        return b.leer("Die Versorgung lässt sich gerade nicht berechnen. Einzelheiten stehen in daten\\protokoll.log.")
    items = [i for i in stand.get("items") or () if isinstance(i, dict)]
    if not items:
        return _hinweise(stand.get("fehler"), "Katalog, Hinweise") + b.leer(stand.get("ohne_vorlage") or Html(
            "Noch kein Item in der Versorgung. Lege auf der Seite Listen ein Profil für deinen Charakter an und wähle eine Vorlage."))
    zettel, verlauf = _zettel_und_verlauf(con, konfig, jetzt, daten, stand, mit_verlauf=True)
    tex = alt._texturen(con, items + alt._zeilen(zettel, "posten") + alt._zeilen(zettel, "warten") + alt._zeilen(zettel, "herstellen"))
    if zettel is None:
        return _tabelle_ohne_zettel(konfig, items, tex)
    zurueck, bu = _reserve_stand(con, konfig, jetzt, daten)
    t = [_tabelle_zettel(konfig, zettel, stand, tex, zurueck, bu)]
    herstellen = _tabelle_herstellen(konfig, zettel, stand, tex)
    if herstellen:
        t.append("<h2>Herstellen</h2>" + herstellen)
    warten = _tabelle_warten(konfig, zettel, stand, tex)
    if warten:
        t.append("<h2>Noch warten</h2>" + warten)
    t.append(_block_verlauf(konfig, verlauf, con))
    return "".join(t)


# ---------------------------------------------------------------------------
# Reiter "Verbrauch"
# ---------------------------------------------------------------------------

def _wo(anderswo):
    return " · ".join("%s: %s %s" % (c, ORT.get(o, o), zahl(n)) for (c, o), n in sorted((anderswo or {}).items(), key=lambda x: -x[1]))


def _tabelle_taschen(konfig, daten, tex):
    taschen = [x for x in daten.get("taschen") or () if isinstance(x, dict)]
    c = daten.get("charakter")
    zeilen = []
    for x in taschen:
        sonst = sum((x.get("anderswo") or {}).values())
        rest = max(0, (x.get("fehlt") or 0) - sonst)
        fehlt = (Html("<span class='t-rot'>%s</span>" % zahl(x["fehlt"])), x["fehlt"]) if x.get("fehlt") else (Html("<span class='t-gruen'>✓</span>"), 0)
        zeilen.append(b.zeile(_item(konfig, x, tex), _menge(x.get("je_abend")), x.get("in_taschen"), fehlt, sonst or None,
                              detail=_dl([("Taschencheck", x.get("text")), ("liegt sonst", _wo(x.get("anderswo"))),
                                          ("fehlt insgesamt", ("%s Stück, auch mit allem zusammen" % zahl(rest)) if rest and sonst else None)])))
    fehlen = sum(1 for x in taschen if x.get("fehlt"))
    stand = None
    if c:
        stand = "%s%s" % (c, (" · Stand %s" % uhr(daten["taschen_zeit"])) if daten.get("taschen_zeit") else "")
    zusatz = []
    if taschen:
        zusatz.append("<span class='stand'>%s</span>" % (("fehlt bei %d von %d" % (fehlen, len(taschen))) if fehlen else "alles für einen Abend da"))
    zusatz.append(b.info(" ".join(s for s in (daten.get("grund") or "", "Je Abend ist der Wert aus dem Katalog. Der Bestand stammt aus der letzten Bestandsaufnahme "
                                                                        "(eigene Erfassung oder Syndicator); was du seitdem gekauft oder verschoben hast, fehlt noch.") if s)))
    return b.tabelle([b.spalte("Item", "item"), b.spalte("je Abend", "zahl", "Laut Katalog, Stück je Raidabend."), b.spalte("in den Taschen", "zahl"),
                      b.spalte("fehlt", "zahl", "Stück, die für einen Abend in den Taschen fehlen; ✓ heißt genug."),
                      b.spalte("liegt sonst wo", "zahl", "Stück auf Bank, Post oder bei anderen Charakteren; wo genau, steht unter ▸.")],
                     zeilen, titel="Vor dem Raid: Taschencheck", stand=stand, kopf_zusatz=Html(" ".join(zusatz)),
                     leer_text="Im Katalog steht kein Item mit Verbrauch im Raid.", sortierbar=True, kennung="taschen")


def _tabelle_gemessen(konfig, a, n, jetzt, tex):
    je_item = [x for x in a.get("je_item") or () if isinstance(x, dict)] if n else []
    zeilen = []
    for x in je_item:
        sp = x.get("spanne")
        urteil = x.get("urteil") or "–"
        zeilen.append(b.zeile(_item(konfig, x, tex), _menge(x.get("katalog_je_abend")), _menge(x.get("gemessen_je_abend")),
                              (("%s–%s" % (zahl(sp[0]), zahl(sp[1]))) if sp else None, sp[0] if sp else None), x.get("abende"), x.get("vorschlag"),
                              Html("<span class='zustand %s'>%s</span>%s" % (URTEIL_FARBE.get(urteil, "grau"), e(urteil), b.info(x["text"]) if x.get("text") else ""))))
    leer_text = "Erscheint nach dem ersten gemessenen Raidabend."
    if not n:
        leer_text = Html(e("Noch kein Raidabend gemessen.%s" % (" Die Raids öffnen am 9.12.2026." if jetzt < RAIDSTART else "")) + b.info(
            "Nach dem ersten Abend steht hier, was du wirklich verbraucht hast. Bis dahin siehst du den Taschencheck und was du draußen oder in Dungeons benutzt hast. "
            "Erscheint nach dem ersten gemessenen Raidabend."))
    from ..auswertung import verbrauch
    return b.tabelle([b.spalte("Item", "item"), b.spalte("Katalog", "zahl", "Was versorgung.toml je Abend annimmt."),
                      b.spalte("gemessen", "zahl", "Mittel der gemessenen Raidabende."), b.spalte("Spanne", "text"), b.spalte("Abende", "zahl"),
                      b.spalte("Vorschlag", "zahl", "Mittel der Abende plus eine Standardabweichung, aufgerundet; erst ab %d Abenden. So reicht der Vorrat "
                                                    "auch an einem schlechten Abend. Übernehmen kannst du ihn als eigene Menge in deiner Vorratsliste (Seite Listen)." % verbrauch.ZWEI_ABENDE),
                      b.spalte("Urteil", "zustand")],
                     zeilen, leer_text=leer_text, sortierbar=True, kennung="gemessen")


def _tabelle_andere(konfig, a, tex):
    andere = [x for x in a.get("andere") or () if isinstance(x, dict) and (x.get("benutzt") or x.get("katalog"))]
    if not andere:
        return ""
    zeilen = []
    for x in andere:
        run = x.get("einheit") == "Run"
        einheiten = ("%s Runs" % zahl(x.get("einheiten") or 0)) if run else ("%s Std." % alt._komma(round(x.get("einheiten") or 0, 1)))
        zeilen.append(b.zeile(_item(konfig, x, tex), "Dungeon" if x.get("art") == "dungeon" else "draußen", x.get("benutzt"), (einheiten, x.get("einheiten")),
                              _menge(round(x["gemessen"], 1)) if _zahlwert(x.get("gemessen")) else None, _menge(x.get("katalog")),
                              "je Run" if run else "je Stunde"))
    return "<h2>Dungeon und draußen</h2>" + b.tabelle(
        [b.spalte("Item", "item"), b.spalte("wo", "zustand", symbole=("taetigkeit",)), b.spalte("benutzt", "zahl"), b.spalte("in", "zahl", "Gemessene Runs oder Spielstunden."),
         b.spalte("gemessen", "zahl"), b.spalte("Katalog", "zahl"), b.spalte("Einheit", "zustand")], zeilen, sortierbar=True, kennung="andere")


def _tabelle_abende(konfig, a):
    from ..auswertung import verbrauch
    sitzungen = [s for s in a.get("abende") or () if isinstance(s, dict) and (s.get("art") != "draussen" or s.get("zeilen"))]
    charaktere = sorted({str(s.get("charakter") or "") for s in sitzungen})
    eins = len(charaktere) == 1
    zeilen = []
    for s in sorted(sitzungen, key=lambda s: -(s.get("beginn") or 0)):
        benutzt = [z for z in s.get("zeilen") or () if isinstance(z, dict)]
        zellen = [(uhr(s.get("beginn")), s.get("beginn") or 0), ART_WORT.get(s.get("art"), s.get("art")), s.get("name")]
        if not eins:
            zellen.append(s.get("charakter"))
        zellen += [(dauer(s.get("dauer_s")), s.get("dauer_s") or 0), s.get("tode"), sum(z.get("benutzt") or 0 for z in benutzt) or None,
                   s["kosten"] if s.get("kosten") else None,
                   b.beleg("veraltet", "Vor Addon 0.19.0 aufgezeichnet: Damals schrieb das Addon keine Benutzungen; zählt in keinem Mittelwert.") if s.get("alt") else None]
        zeilen.append(b.zeile(*zellen, detail=_dl([("benutzt", ", ".join("%s× %s" % (zahl(z.get("benutzt")), z.get("name")) for z in benutzt) or "nichts")]),
                              leise=bool(s.get("alt"))))
    spalten = [b.spalte("Wann", "text"), b.spalte("Art", "zustand", symbole=("taetigkeit",)), b.spalte("Wo", "zustand", "Instanz oder Zonen.", symbole=("instanz",))]
    if not eins:
        spalten.append(b.spalte("Charakter", "zustand"))
    spalten += [b.spalte("aktiv", "zahl", "Ohne Offline- und AFK-Zeit."), b.spalte("Tode", "zahl"), b.spalte("benutzt", "zahl", "Benutzungen; welche, steht unter ▸."),
                b.spalte("Kosten", "geld", "Zu heutigen Preisen, nur für Items aus dem Katalog."), b.spalte("zählt", "zustand")]
    return "<h2>Abende, Runs und Tage</h2>" + b.tabelle(
        spalten, zeilen, stand=("Charakter %s" % charaktere[0]) if eins and charaktere[0] else None,
        kopf_zusatz=b.info("Kosten zu heutigen Preisen, nur für Items aus dem Katalog. Aktiv heißt: ohne Offline- und AFK-Zeit. Besuche von Raids, zwischen "
                           "denen weniger als %d Stunden liegen, sind ein Abend." % (verbrauch.ABEND_PAUSE // 3600)),
        leer_text="Noch nichts aufgezeichnet.", sortierbar=True, kennung="abende")


def _verbrauch_daten(con, konfig, jetzt):
    """Alles fuer den Reiter Verbrauch: Auswertung, Taschencheck des Raidcharakters und seine Herkunft (vorher verbrauchseiten._daten)."""
    from ..auswertung import verbrauch, versorgung
    ereignisse = verbrauch.journal.ereignisse(con)
    stand = versorgung.stand(con, konfig, jetzt)
    a = verbrauch.auswertung(con, konfig, jetzt, stand=stand, je_charakter=ereignisse)
    charakter, grund = verbrauch.raidcharakter(con, konfig, je_charakter=ereignisse, jetzt=jetzt)
    return dict(auswertung=a, taschen=verbrauch.fuer_taschen(con, konfig, jetzt, stand=stand, charakter=charakter),
                charakter=charakter, grund=grund, taschen_zeit=verbrauch.taschen_zeit(con, charakter))


def _reiter_verbrauch(con, konfig, jetzt, q, daten):
    d = daten.get("verbrauch")
    if d is None:
        try:
            d = _verbrauch_daten(con, konfig, jetzt)
        except Exception:
            protokoll.fehler("Verbrauch: nicht berechnet")
            return b.leer("Der Verbrauch lässt sich gerade nicht berechnen. Einzelheiten stehen in daten\\protokoll.log.")
    a = d.get("auswertung") or {}
    summe = a.get("summe") or {}
    n = summe.get("abende") or 0
    runs = sum(1 for s in a.get("abende") or () if s.get("art") == "dungeon" and not s.get("alt"))
    gemessen, katalog = summe.get("kosten_je_abend"), summe.get("katalog_kosten_je_abend")
    farbe = ("gruen" if gemessen <= katalog else "gelb") if gemessen is not None and katalog else ""
    t = [kacheln([("Raidabende gemessen", zahl(n), "ab Addon 0.19.0"),
                  ("Ein Abend kostet, gemessen", e(geld(gemessen)) if gemessen is not None else "–",
                   "Mittel, zu heutigen Preisen" if gemessen is not None else "noch kein Abend gemessen", farbe),
                  ("Laut Katalog", e(geld(katalog)) if katalog else "–", "was versorgung.toml annimmt"),
                  ("Dungeon-Runs gemessen", zahl(runs), "ab Addon 0.19.0")])]
    hinweis = b.info("Hier zählt nur, was das Addon GROB als Benutzung gesehen hat. Eine geänderte Stückzahl in den Taschen allein ist kein Verbrauch. "
                     "Das Programm ändert deinen Vorrat nicht von selbst; einen Vorschlag trägst du als eigene Menge in deiner Vorratsliste ein (Seite Listen).", "Was zählt")
    t.append(_leise_zeile(" ".join(x for x in (hinweis, _hinweis_info(a.get("unklar"), "Was das Programm nicht wissen kann"),
                                                 _hinweis_info(a.get("fehler"), "Katalog, Hinweise")) if x)))
    if d.get("grund") and not d.get("charakter"):
        t.append(b.leer(d["grund"]))
    tex = alt._texturen(con, [x for x in list(d.get("taschen") or []) + list(a.get("je_item") or []) + list(a.get("andere") or []) if isinstance(x, dict)])
    t.append(_tabelle_taschen(konfig, d, tex))
    t.append("<h2>Gemessen gegen Katalog</h2>" + _tabelle_gemessen(konfig, a, n, jetzt, tex))
    t.append(_tabelle_andere(konfig, a, tex))
    t.append(_tabelle_abende(konfig, a))
    return "".join(t)


# ---------------------------------------------------------------------------
# Reiter "Buffs"
# ---------------------------------------------------------------------------

def _reiter_buffs(con, konfig, jetzt, q, daten):
    from ..auswertung import buffbeweis, versorgung
    d = daten.get("buffs")
    if d is None:
        d = versorgung.buffstand(con, konfig)          # mit Katalog als Gegenprobe (Waffe, Dauer)
    vorweg = b.info("Hier steht nur, was das Addon GROB (ab 0.19.0) im Spiel selbst gesehen hat. Nichts ist nachgelesen oder angenommen. "
                    "Ein Paar, das nie zusammen aktiv war, fehlt in der Liste und bleibt offen.", "Nur Gesehenes")
    if not d.get("ereignisse"):
        return _leise_zeile(vorweg) + b.leer(Html(e("Noch keine Aufzeichnung vom Addon.") + b.info(Html(
            "Nach dem nächsten <code>/reload</code> mit Addon 0.19.0 zeichnet das Journal Buffs und benutzte Verbrauchsgüter von selbst auf; nach einem "
            "weiteren <code>/reload</code> oder Ausloggen erscheinen sie hier."))))
    api = d.get("api") or {}
    client = []
    if api.get("aura") in (None, "keine"):
        client.append("Der Client liefert dem Addon keine Buffliste. Stapelregeln lassen sich so nicht belegen.")
    if api.get("item") == 0 and not d.get("nutzung"):
        client.append("Der Client nennt dem Addon bisher zu keinem Item in den Taschen einen Zauber. Benutzungen werden dann nicht erkannt, "
                      "und Buffs lassen sich keinem Verbrauchsgut zuordnen.")
    stand = "%s Zeilen ausgewertet" % zahl(d.get("ereignisse"))
    tex = alt._texturen(con, [dict(item_id=n) for n in [p.get("item_a") for p in d.get("paare") or ()] + [p.get("item_b") for p in d.get("paare") or ()]
                              + [x.get("item") for x in list(d.get("buffs") or []) + list(d.get("nutzung") or [])] if _ganz(n)])
    t = [_leise_zeile(" ".join(x for x in (vorweg, _hinweis_info(client, "Grenzen des Clients")) if x))]

    zeilen = []
    for p in d.get("paare") or ():
        urteil = p.get("urteil") or "–"
        a_ = dict(item_id=p.get("item_a"), name=p.get("name_a"))
        b_ = dict(item_id=p.get("item_b"), name=p.get("name_b"))
        zeilen.append(b.zeile(_item(konfig, a_, tex), _item(konfig, b_, tex),
                              Html("<span class='zustand %s'>%s</span>%s" % (URTEIL_FARBE.get(urteil, "grau"), e(urteil), b.info(p["text"]) if p.get("text") else "")),
                              p.get("stapelt"), p.get("verdraengt"), (buffbeweis.tag(p["erst"]), p["erst"]) if p.get("erst") else None))
    t.append("<h2>Paare: stapelt oder überschreibt</h2>" + b.tabelle(
        [b.spalte("Verbrauchsgut", "item"), b.spalte("zusammen mit", "item"), b.spalte("Urteil", "zustand", "stapelt: beide gleichzeitig aktiv gesehen. "
                                                                                   "überschreibt: einer verschwand mit Restdauer, als der andere kam."),
         b.spalte("gleichzeitig", "zahl", "So oft gleichzeitig gesehen."), b.spalte("verdrängt", "zahl", "So oft verdrängt gesehen."), b.spalte("zuerst", "text")],
        zeilen, stand=stand, leer_text="Noch kein Paar aus zwei Verbrauchsgütern gesehen. Dafür müssen beide einmal benutzt worden sein, während das Addon lief.",
        sortierbar=True, kennung="paare"))

    zeilen = []
    for x in d.get("buffs") or ():
        if x.get("wirkung_n"):
            wirkung = x.get("wirkung") or Html("keine" + b.info("Keine Änderung der gemessenen Werte."))
        else:
            wirkung = None
        zeilen.append(b.zeile(_item(konfig, dict(item_id=x.get("item"), name=x.get("itemname")), tex), x.get("buff"),
                              (alt._dauer(x.get("dauer")), x.get("dauer") or 0) if x.get("dauer") else None, wirkung,
                              (Html("%s von %s" % (zahl(x["wirkung_gleich"]), zahl(x["wirkung_n"]))), x["wirkung_n"]) if x.get("wirkung_n") else None,
                              x.get("raid") or Html("<span class='leise'>nicht gesehen</span>"), x.get("tod") or Html("<span class='leise'>nicht gesehen</span>")))
    t.append("<h2>Verbrauchsgüter und ihr Buff</h2>" + b.tabelle(
        [b.spalte("Verbrauchsgut", "item"), b.spalte("Buff", "text"), b.spalte("Dauer", "zahl"),
         b.spalte("Wirkung", "text", "Gemessen: der Unterschied der eigenen Werte unmittelbar vor und nach dem Buff, gewertet nur, wenn in dem Augenblick "
                                     "kein anderer Buff kam oder ging. Prozentwerte (Krit, Ausweichen) misst das Addon nicht."),
         b.spalte("Messungen gleich", "zahl", "So viele Messungen ergaben dieselbe Wirkung, von allen."),
         b.spalte("im Raid", "zustand"), b.spalte("nach dem Tod", "zustand")],
        zeilen, leer_text="Noch kein Buff einem Verbrauchsgut zugeordnet. Die Zuordnung braucht einen Beleg: dieselbe Zaubernummer oder derselbe eigene Buff nach den meisten Benutzungen (mindestens zwei).",
        sortierbar=True, kennung="buffs"))

    zeilen = []
    for x in d.get("nutzung") or ():
        zeilen.append(b.zeile(_item(konfig, dict(item_id=x.get("item"), name=x.get("name")), tex), x.get("n"), x.get("raid"),
                              x.get("rest") if x.get("rest") is not None else None, (buffbeweis.tag(x["letzt"]), x["letzt"]) if x.get("letzt") else None,
                              b.beleg("vermutet", "Zuordnung unsicher: mehrere Items mit demselben Zauber.") if x.get("mehrdeutig") else None))
    t.append("<h2>Gesehene Benutzungen</h2>" + b.tabelle(
        [b.spalte("Verbrauchsgut", "item"), b.spalte("benutzt", "zahl"), b.spalte("davon im Raid", "zahl"), b.spalte("in den Taschen danach", "zahl"),
         b.spalte("zuletzt", "text"), b.spalte("Zuordnung", "zustand")],
        zeilen, kopf_zusatz=b.info("%s weitere Buffs ohne Verbrauchsgut (Klassenbuffs, Auren) sind nicht aufgeführt." % zahl(max(0, d.get("andere") or 0))),
        leer_text="Noch keine Benutzung gesehen.", sortierbar=True, kennung="nutzung"))
    return "".join(t)


# ---------------------------------------------------------------------------
# Reiter "Raidzettel" (der alte Raidkorb; dieselben Formulare und Adressen)
# ---------------------------------------------------------------------------

def _versteckt(token, **felder):
    return "".join("<input type='hidden' name='%s' value='%s'>" % (e(k), e(v)) for k, v in (("token", token),) + tuple(felder.items()))


def _wege(w, fehlt):
    """Die vier Wege fuer eine Fehlmenge als Liste (wie karten._wege_tabelle, ohne eigene Tabelle in der Aufklappzeile)."""
    from . import karten
    k, h, v, tl, bb = w["kaufen"], w["herstellen"], w["vorschau"], w["teil"], w["beobachten"]
    teile = []

    def weg(name, deckt, kostet, text, bester=False):
        teile.append(("%s%s" % (name, " · heute am günstigsten" if bester else ""), Html("%s · %s · %s" % (e(deckt), e(kostet), text))))
    text = e(karten.lager.quellen_text(k["quellen"])) if k.get("quellen") else "kein Angebot bekannt"
    if k.get("geprueft"):
        text += " · Orderbuch geprüft %s" % uhr(k["geprueft"])
    elif k.get("geschaetzt"):
        text += " · geschätzt: Die Menge zum Mindestpreis ist nicht geprüft"
    if k.get("rest"):
        text += " · <span class='t-rot'>%s Stück sind nicht zu haben</span>" % zahl(k["rest"])
    weg("Jetzt fertig kaufen", "deckt %s von %s" % (zahl(k.get("menge")), zahl(fehlt)), geld(k["kupfer"], "genau") if k.get("menge") else "–", text, w.get("guenstigster") == "kaufen")
    if h:
        if h.get("unbekannt"):
            weg("Selbst herstellen", "–", "–", e("Rezept „%s“: kein Preis für %s" % (h["rezept"], ", ".join(h["unbekannt"]))))
        else:
            weg("Selbst herstellen", "deckt %s von %s" % (zahl(min(h["stueck"], fehlt)), zahl(fehlt)), geld(h["kupfer"]),
                e("Rezept „%s“, %d Herstellungen: eigene Zutaten (direkt verkauft %s wert) plus Zukauf %s%s" % (
                    h["rezept"], h["herstellungen"], geld(h["eigen"]), geld(h["zukauf"]), ", davon geschätzt" if h.get("geschaetzt") else "")), w.get("guenstigster") == "herstellen")
    elif v:
        weg("Selbst herstellen", "–", ("etwa " + geld(v["kupfer"])) if v.get("kupfer") is not None else "–",
            e("Vorschau: Rezept „%s“ (%s%s) kann keiner deiner Charaktere. Die Zahl sind nur die Zutaten zum Mindestpreis der Preisdatei." % (
                v["rezept"], v["beruf"], (", ab Fertigkeit %d" % v["fertigkeit"]) if v.get("fertigkeit") else "")))
    else:
        weg("Selbst herstellen", "–", "–", "kein Rezept bekannt")
    if tl:
        weg("Teilmenge absichern", "deckt %s von %s" % (zahl(tl["menge"]), zahl(fehlt)), geld(tl["kupfer"], "genau") if tl.get("menge") else "–",
            e("nur was laut geprüftem Orderbuch höchstens zum Normalpreis (%s) zu haben ist" % geld(tl["grenze"], "genau")))
    else:
        weg("Teilmenge absichern", "–", "–", "erst das Orderbuch prüfen (im Addon scannen oder auf der Itemseite eintippen)")
    text = []
    if bb.get("tage") is not None:
        text.append("noch %s Tage bis zur Frist" % ("%.1f" % max(0, bb["tage"])).replace(".", ","))
    if bb.get("ueber_normal") is not None:
        text.append("Mindestpreis heute %s, das sind %+.0f %% gegen den Normalpreis %s" % (geld(bb["min"]), bb["ueber_normal"] * 100, geld(bb["normal"])))
    text.append("ob der Preis bis dahin fällt, sagt das Programm nicht voraus")
    weg("Bis zur Frist beobachten", "–", "–", e(" · ".join(text)))
    return teile


def _raid_tabelle(konfig, markt, r, token):
    from . import karten
    fertig = r.get("erledigt") is not None
    zeilen = []
    for z in r.get("zeilen") or ():
        w = z.get("wege")
        weg = None
        if w:
            weg = ({"kaufen": "kaufen", "herstellen": "herstellen"}[w["guenstigster"]], w["guenstigster"]) if w.get("guenstigster") else (
                Html("<span class='t-rot'>kein Preis</span>"), "~")
        form = None
        if not fertig:
            form = Html("<form method='post' action='/raid_zeile'>%s<input type='number' name='soll' value='%d' min='0' aria-label='Soll' title='Soll'> "
                        "<input type='number' name='verbrauch' value='%d' min='0' aria-label='Verbrauch' title='Verbrauch'> <button>speichern</button></form>"
                        % (_versteckt(token, raid=r["id"], item=z["item"]), z["soll"], z["verbrauch"] or 0))
        detail = [("Im Lager", karten.wo(z.get("orte") or {}) or "nicht im Lager")]
        if w:
            detail.append(("Vier Wege für %s × %s" % (zahl(z["fehlt"]), z["name"]), ""))
            detail += _wege(w, z["fehlt"])
        zeilen.append(b.zeile(b.item(konfig, z["item"], z["name"], z.get("qualitaet"), markt=markt), z["soll"], z["vorhanden"],
                              None if fertig else z["gedeckt"], None if fertig else (Html("<span class='%s'>%s</span>" % ("t-rot" if z["fehlt"] else "t-gruen", zahl(z["fehlt"]))), z["fehlt"]),
                              weg, w["kosten"] if w and _ganz(w.get("kosten")) else None, z.get("gekauft") or None,
                              z["gekauft_kupfer"] if z.get("gekauft") else None, z.get("verbrauch") or None, form,
                              detail=Html("<dl>%s</dl>" % "".join("<dt>%s</dt><dd>%s</dd>" % (e(k), v if isinstance(v, Html) else e(v)) for k, v in detail))))
    if fertig:
        stand = "abgeschlossen %s" % uhr(r["erledigt"])
    else:
        stand = ("Frist %s" % r["frist"]) if r.get("frist") else "ohne Frist"
        if r.get("tage") is not None:
            stand += ", noch %s Tage" % ("%.1f" % max(0, r["tage"])).replace(".", ",")
    zusatz = Html("<span class='stand'>heute %s%s · ausgegeben %s</span>%s" % (
        e(geld(r.get("kosten") or 0)), " teils geschätzt" if r.get("geschaetzt") else "", e(geld(r.get("ausgegeben") or 0)),
        b.info("Fehlmengen heute beschaffen: %s%s%s. Seit dem Anlegen für diese Items ausgegeben: %s (gemessen, aus der TSM-Buchhaltung). Ob ein früher "
               "Kauf etwas gespart hat, bleibt offen: Dafür gibt es noch keinen festgelegten Vergleich." % (
                   geld(r.get("kosten") or 0), " (teils geschätzt)" if r.get("geschaetzt") else "",
                   (", ohne " + ", ".join(r["unbekannt"])) if r.get("unbekannt") else "", geld(r.get("ausgegeben") or 0)))))
    spalten = [b.spalte("Item", "item"), b.spalte("Soll", "zahl"), b.spalte("Im Lager", "zahl"), b.spalte("Für diesen Raid", "zahl"),
               b.spalte("Fehlt", "zahl"), b.spalte("Weg", "zustand", "Der heute günstigste Weg, der die ganze Fehlmenge deckt; alle vier Wege unter ▸."),
               b.spalte("Kosten", "geld"), b.spalte("gekauft", "zahl", "Seit dem Anlegen gekauft, laut TSM-Buchhaltung."), b.spalte("bezahlt", "geld"),
               b.spalte("Verbrauch", "zahl")]
    if not fertig:
        spalten.append(b.spalte("Ändern", "aktion", "Soll und Verbrauch, dann speichern. Soll 0 entfernt die Zeile.", sortierbar=False))
    t = [b.tabelle(spalten, zeilen, titel=r["name"], stand=stand, kopf_zusatz=zusatz, leer_text="Noch keine Zeile.", kennung="raid%d" % r["id"])]
    if not fertig:
        t.append("<form method='post' action='/raid_zeile'>%s<p>Zeile hinzufügen: <input type='text' name='name' placeholder='Itemname, englisch' "
                 "aria-label='Itemname'> Soll <input type='number' name='soll' min='0' aria-label='Soll'> <button>hinzufügen</button></p></form>"
                 % _versteckt(token, raid=r["id"]))
        t.append("<form method='post' action='/raid_ende'>%s<p><button name='kopie' value='0'>Raid abschließen</button> "
                 "<button name='kopie' value='1'>abschließen und als nächsten Raid kopieren</button>%s</p></form>" % (
                     _versteckt(token, raid=r["id"]), b.info("Abschließen gibt die vorgesehenen Mengen wieder frei. Die Kopie nimmt als Sollmenge den "
                                                            "eingetragenen Verbrauch, sonst die alte Sollmenge.")))
    return "".join(t)


def _reiter_raidzettel(con, konfig, jetzt, q, daten, token):
    from ..auswertung import besuch, lager, raidkorb
    token = token or ""
    t = [_leise_zeile("Der Vorrat ersetzt den Raidzettel weitgehend: Er reserviert den Mindestbestand von selbst; hier bleiben Zettel mit eigener Sollmenge je Raid.")]
    if q.get("m"):
        t.append("<p class='banner'>%s</p>" % e(q["m"]))
    markt = lager.Markt(con, konfig)
    try:
        raids = raidkorb.stand(con, konfig, markt, jetzt)
    except sqlite3.OperationalError:
        t.append(b.leer("Die Tabellen für den Raidkorb gibt es noch nicht. Sie entstehen beim nächsten Start des Sammlers."))
        return "".join(t)
    offen = [r for r in raids if r["erledigt"] is None]
    kasse = sum(r["kosten"] for r in offen)
    unbekannt = [n for r in offen for n in r["unbekannt"]]
    gold = sum(k for k, _ in besuch.gold_je_charakter(con).values())
    t.append(kacheln([("Offene Raids", zahl(len(offen)), "%d Zeilen mit Fehlmenge" % sum(r["fehlend"] for r in offen)),
                      ("Raidkasse", e(geld(kasse)), "günstigster Weg je Zeile%s%s" % (" · teils geschätzt" if any(r["geschaetzt"] for r in offen) else "",
                                                                                     (" · ohne Preis: " + ", ".join(unbekannt)) if unbekannt else ""), "gelb" if kasse else ""),
                      ("Danach frei", e(geld(gold - kasse)), "von %s, Gold aller Charaktere" % geld(gold, "kurz"))]))
    t.append(_leise_zeile(b.info("Je Raid ein Einkaufszettel. Was davon im Lager liegt, ist für den Raid vorgesehen und wird weder verkauft noch verarbeitet. "
                                 "Für jede Fehlmenge stehen vier Wege nebeneinander. Ein Raid-Einkauf ist Eigenbedarf: kein Handel, kein Fehlkauf, kein Gewinn. "
                                 "Die Raidkasse ist kein Handelskapital: Erst das Gold danach steht für anderes zur Verfügung.", "So funktioniert der Zettel")
                          + " " + e(b.datenstand("Preisstand", markt.zeit.get("min"), jetzt))))
    for r in raids:
        t.append("<h2>%s</h2>" % e(r["name"]))
        t.append(_raid_tabelle(konfig, markt, r, token))
    t.append("<h2>Neuer Raid</h2><form method='post' action='/raid'>%s<p>Name <input type='text' name='name' placeholder='zum Beispiel Onyxia, 9.12.' "
             "aria-label='Name'> Frist <input type='text' name='frist' placeholder='JJJJ-MM-TT' aria-label='Frist'> <button>anlegen</button></p></form>" % _versteckt(token))
    if offen:
        v = raidkorb.vorschlaege(con, markt)
        if v:
            zeilen = [b.zeile(b.item(konfig, item, name, markt=markt), menge,
                              Html("<form method='post' action='/raid_zeile'>%s<button>+ %s (%s)</button></form>" % (
                                  _versteckt(token, raid=offen[0]["id"], item=item, soll=menge), e(name), zahl(menge))))
                      for item, name, menge in v]
            t.append(b.tabelle([b.spalte("Item", "item"), b.spalte("Bestand", "zahl"), b.spalte("eintragen", "aktion", sortierbar=False)], zeilen,
                               titel="Aus deinem Lager, noch auf keinem Zettel",
                               kopf_zusatz=b.info("Verbrauchsgüter aus deinem Lager, die noch auf keinem Zettel stehen. Die Zahl ist dein Bestand; die Sollmenge legst "
                                                  "du fest. Ein Klick trägt das Item mit deinem ganzen Bestand als Sollmenge in „%s“ ein. Buffauswahl und Verbrauch "
                                                  "bestimmst du." % offen[0]["name"]), kennung="vorschlaege"))
    return "".join(t)


# ---------------------------------------------------------------------------
# Die Seite
# ---------------------------------------------------------------------------

def seite_versorgung(con, konfig, jetzt, token=None, reiter="", q=None, daten=None):
    """Bereich Versorgung. reiter: vorrat (erster), einkauf, verbrauch, buffs, raidzettel; unbekannt heisst vorrat.
    q: erste Werte der Adressparameter (p: Profil im Vorrat, m: Meldung nach einem Formular des Raidzettels).
    daten: fertige Ergebnisse fuer Tests (stand, zettel, verlauf, verbrauch, buffs); fehlt etwas, wird es hier gerechnet."""
    q = q or {}
    daten = daten if daten is not None else {}
    aktiv = reiter if reiter in dict(REITER) else REITER[0][0]
    kopf = "<h1>Versorgung</h1>" + b.reiter([(k, t, _href(k)) for k, t in REITER], aktiv)
    if aktiv == "vorrat":
        inhalt = _teil("Vorrat", _reiter_vorrat, con, konfig, jetzt, q, daten)
    elif aktiv == "einkauf":
        inhalt = _teil("Einkauf", _reiter_einkauf, con, konfig, jetzt, q, daten)
    elif aktiv == "verbrauch":
        inhalt = _teil("Verbrauch", _reiter_verbrauch, con, konfig, jetzt, q, daten)
    elif aktiv == "buffs":
        inhalt = _teil("Buffs", _reiter_buffs, con, konfig, jetzt, q, daten)
    else:
        inhalt = _teil("Raidzettel", _reiter_raidzettel, con, konfig, jetzt, q, daten, token)
    return rahmen("Versorgung", kopf + inhalt, neu_laden=NEU_LADEN.get(aktiv, 0), nav="versorgung")
