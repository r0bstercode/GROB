"""Bereich "Listen" (doku\\Profile-Listen-Plan-2026-11-30.md, P3 mit dem Review durch ChatGPT in Abschnitt 6).

Eine Seite /listen mit Reitern (?r=...), dazu die Arbeitsansicht einer Liste (?l=<nummer>):

  uebersicht  alle offenen Listen (Wunsch, Vorrat, Wagen) mit Besitzer, Zweck, offener Menge und was das Auffuellen kostet; die
              Budget-Toepfe; ein kleiner Hinweis, wenn Aenderungen aus dem Spiel nicht uebernommen wurden; "Neue Liste".
  ?l=<n>      eine Liste als Tabelle mit direkt aenderbaren Mengen, Limit, Zielpreis und Prioritaet; Loeschen setzt einen Grabstein,
              "Erledigt" schliesst einen Wagen ab. Jede Bedarfszahl zeigt ihre Herkunft (listen.bedarf), jede Wagenzeile ihren Kaufstand.
  profile     die Profile ("Vorlage geändert – übernehmen?") und "Neues Profil": Charakter, Vorlage, Aktivitaet, Abende, Reserve.
  vorschau    die Soll-Vorschau als echter Einkaufswagen: Zeilen an- und abwaehlen, Mengen und Limits aendern, Items ergaenzen;
              mehrere Profile zusammenfuehren (listen.zusammenfuehren). Speichern als Wagen, als Profil mit Vorratsliste oder als
              eigene Vorlage. Das Skript des Rahmens rechnet Kosten sofort neu; der Server rechnet beim Absenden selbst noch einmal.
  ziel        "Was brauche ich dafür?" (Stufe Z, auswertung\\ziele.py): Was? Wie viele? Ziel-Art. Herstellen und Verkaufen zeigen den
              Bedarf als bearbeitbaren Einkaufswagen (wie die Vorschau) und speichern ihn als Wagen mit Zweck Produktion; Vorrat,
              Wunsch und Klasse fuehren in plus bzw. profile. "Beruf leveln" (auswertung\\berufleveln.py): Beruf, von, bis,
              Charakter, Produkte verkaufen; Schritte als Tabelle, Zutaten als Wagen mit Zweck Beruf (Topf Berufe). Das Formular des Wagens geht an /profil_vorschau mit zg=1 (kein
              neuer Weg im Server).
  beruf       Listen-Vorlage "Für Beruf leveln einkaufen" (S4, Robs Klarstellung zu S20): Charakter und Beruf, Ziel bis 300, +100,
              naechster Lehrer-Rang oder ein Gold-Budget (wie weit es reicht); Vorschau wie im Plan, dann eine Liste mit Zweck beruf.
              Eine solche Liste zeigt oben Budget, ausgegeben, frei und "Rest neu rechnen" (berufleveln.rest_neu). Formulare gehen an
              /profil_vorschau mit bv=anlegen|rest (kein neuer Weg im Server).
  suche       Itemsuche (Tabelle item); "+ Liste" fuehrt zu plus.
  plus        ein Item in eine Liste eintragen: Liste waehlen oder neu anlegen, Menge, Preisgrenze.
  charaktere  Charaktere mit Klasse und Berufen; Korrekturen von Hand (hand_*), die kein Import ueberschreibt.

Kosten kommen aus den Preisstufen des Orderbuchs, wenn eine Pruefung am AH gilt, sonst aus dem Mindestpreis der Preisdatei
(geschaetzt) oder vom Haendler; nur bis zum Limit. Alte oder fehlende Preise stehen als Wort in der Zeile. Gekauft wird nichts.
Eingaben gehen ueber dieselbe Sicherung wie alle Formulare (Token, Herkunft; server.py).
"""

import re
import sqlite3
import time
from urllib.parse import urlencode

from .. import geld as _geld
from .. import protokoll
from ..auswertung import berufleveln as _berufleveln
from . import bausteine as b
from .seiten import e, geld, kacheln, rahmen, uhr, zahl

Html = b.Html

REITER = (("uebersicht", "Übersicht"), ("ziel", "Ziel"), ("profile", "Profile"), ("suche", "Itemsuche"), ("charaktere", "Charaktere"))
ART_WORT = {"wunsch": "Wunsch", "vorrat": "Vorrat", "wagen": "Wagen"}
ART_INFO = {"wunsch": "Nur beobachten: reserviert nichts; gekauft wird erst unter dem Zielpreis.",
            "vorrat": "Dauerhaft halten: Mindest-, Ziel- und Höchstbestand. Mehrere Vorratslisten teilen sich denselben Bestand (es zählt der größte Wert).",
            "wagen": "Einmal kaufen: die Menge ist, was noch gekauft werden soll. Ein Wagen wird nach dem Kauf erledigt, nicht erneuert."}
ZWECKE = ("versorgung", "raid", "produktion", "verkauf", "beruf", "frei")
ZWECK_WORT = {"raid": "Raid", "versorgung": "Versorgung", "produktion": "Produktion", "verkauf": "Verkauf", "beruf": "Beruf", "frei": "frei"}
TOPF_WORT = {"versorgung": "Versorgung", "handel": "Handel", "berufe": "Berufe"}
WEGE = ("kaufen", "herstellen", "farmen", "beobachten")
WEG_WORT = {"kaufen": "Kaufen", "herstellen": "Herstellen", "farmen": "Farmen", "beobachten": "Beobachten"}
KAUF_WORT = {"offen": ("offen", "grau"), "gemeldet": ("gemeldet", "gelb"), "bestaetigt": ("bestätigt", "blau"), "in_post": ("in der Post", "blau"),
             "unbekannt": ("Ankunft unbekannt", "gelb"), "im_bestand": ("im Bestand", "gruen")}
# Klassen und Berufe: die Kennungen des Spiels (klein geschrieben verglichen), die Woerter deutsch
KLASSEN = {"warrior": "Krieger", "paladin": "Paladin", "hunter": "Jäger", "rogue": "Schurke", "priest": "Priester", "shaman": "Schamane",
           "mage": "Magier", "warlock": "Hexenmeister", "druid": "Druide"}
BERUF_WORT = _berufleveln.BERUF_WORT
FEHLER_SATZ = "Dieser Teil lässt sich gerade nicht berechnen. Einzelheiten stehen in daten\\protokoll.log."
VERALTET = 3 * 3600                 # ein Mindestpreis aus der Preisdatei, der aelter ist, heisst "veraltet"
KONFLIKT_TAGE = 14
NEUE_ZEILEN = 3                     # leere Zeilen zum Ergaenzen in der Vorschau
RE_ITEM = re.compile(r"^[ip]:\d+[0-9:;i-]{0,60}$")
RE_BERUF = re.compile(r"([A-Za-z][A-Za-z ]*?)\s+(\d{1,3})(?:\s*/\s*(\d{1,3}))?\s*(?:,|$)")
VORSCHAU_FELDER = ("c", "v", "a", "w", "rw", "bis", "name", "f", "kl", "be")
WEGE_POST = ("/liste_neu", "/liste_speichern", "/liste_zeile", "/liste_erledigt", "/liste_loeschen", "/profil_vorschau", "/profil_uebernehmen", "/charakter")


# ---------------------------------------------------------------------------
# Kleine Hilfen
# ---------------------------------------------------------------------------

def _href(reiter="", **param):
    teile = ([("r", reiter)] if reiter and reiter != REITER[0][0] else []) + [(k, v) for k, v in param.items() if v not in (None, "")]
    return "/listen" + (("?" + urlencode(teile)) if teile else "")


def plus_link(schluessel, menge=None):
    """Der kleine Link "+ Liste" fuer andere Seiten (Item, Lager, Rezepte, Chancen): fuehrt zum Eintragen in eine Liste."""
    if not schluessel or not RE_ITEM.match(str(schluessel)):
        return Html("")
    return Html("<a class='weiter' href='%s' title='In eine Liste eintragen'>+ Liste</a>" % e(_href("plus", s=schluessel, n=menge if menge else None)))


def ziel_link(schluessel, menge=None):
    """Der kleine Link "Herstellen" fuer die Item-Seite: fuehrt in den Zielmodus (Was brauche ich dafuer?)."""
    if not schluessel or not RE_ITEM.match(str(schluessel)):
        return Html("")
    return Html("<a class='weiter' href='%s' title='Was brauche ich, um es herzustellen?'>Herstellen</a>" % e(
        _href("ziel", was=schluessel, st=menge if menge else None, za="herstellen")))


def _versteckt(token, **felder):
    return "".join("<input type='hidden' name='%s' value='%s'>" % (e(k), e(v)) for k, v in (("token", token),) + tuple(felder.items()) if v is not None)


def _teil(name, f, *args, **kw):
    """Ein Reiter oder Block. Scheitert er, steht der Fehler im Protokoll und ein Satz auf der Seite; die Seite bricht nie."""
    try:
        return f(*args, **kw)
    except Exception:
        protokoll.fehler("Listen: Teil '%s' nicht gebaut" % name)
        return b.leer(FEHLER_SATZ)


def _besitzer_wort(besitzer):
    if besitzer in (None, "", "account"):
        return "Account"
    return str(besitzer).split("-", 1)[0]


def _klasse_wort(k):
    return KLASSEN.get(str(k or "").lower(), k) if k else None


def _beruf_wort(beruf):
    return _berufleveln.beruf_wort(beruf)


def _gold_feld(kupfer):
    """Kupfer als Wert fuer ein Geldfeld: genau, mit Buchstaben ("12g 50s 20c"), so wie es der Leser wieder versteht."""
    if kupfer is None:
        return ""
    return geld(kupfer, "genau")


def _kupfer_aus(text, feld="Preis"):
    """Eingabe eines Geldfelds -> Kupfer oder None (leer); gleich wie im Spiel (handel/geld.py lies, ListenEdit.lua LiesGeld):
    "12g 50s", "50s", "75c", "1.234g", eine Zahl ohne Einheit gilt als Gold ("1,25"). Unsinn -> ValueError mit einem Satz."""
    return _geld.lies(text, feld)


def _ganz_aus(text, feld, hoechstens=10 ** 6):
    t = str(text or "").strip()
    if not t:
        return None
    if not t.isdigit() or int(t) > hoechstens:
        raise ValueError("%s muss eine ganze Zahl von 0 bis %s sein" % (feld, zahl(hoechstens)))
    return int(t)


def _kommazahl_aus(text, feld, hoechstens=100):
    t = str(text or "").strip().replace(",", ".")
    if not t:
        return None
    try:
        w = float(t)
    except ValueError:
        raise ValueError("%s muss eine Zahl sein" % feld)
    if not 0 <= w <= hoechstens:
        raise ValueError("%s muss zwischen 0 und %s liegen" % (feld, hoechstens))
    return w


def _komma(x):
    if x is None:
        return "–"
    return ("%g" % x).replace(".", ",")


def _wochen(x):
    return "%s %s" % (_komma(x), "Woche" if x == 1 else "Wochen")


def _dl(paare):
    zeilen = ["<dt>%s</dt><dd>%s</dd>" % (e(k), v if isinstance(v, Html) else e(v)) for k, v in paare if v not in (None, "", [])]
    return Html("<dl>%s</dl>" % "".join(zeilen)) if zeilen else None


def _leise(inhalt):
    return "<p class='leise klein'>%s</p>" % inhalt


def _option(wert, text, gewaehlt):
    return "<option value='%s'%s>%s</option>" % (e(wert), " selected" if gewaehlt else "", e(text))


def _nummer(schluessel):
    try:
        return int(str(schluessel)[2:].split("::")[0]) if str(schluessel or "").startswith("i:") else None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Preise und Kosten
# ---------------------------------------------------------------------------

class Preise:
    """Marktdaten je Item fuer die Kosten: Preisstufen einer geltenden Pruefung am AH (ohne eigene Angebote), Haendlerpreis,
    Mindestpreis der Preisdatei. Je Anfrage einmal gebaut; je Item einmal gelesen."""

    def __init__(self, con, konfig, jetzt, markt=None):
        from ..auswertung import lager
        self.con, self.jetzt, self._lager = con, jetzt, lager
        self.markt = markt if markt is not None else lager.Markt(con, konfig)
        self.zeit = self.markt.zeit.get("min")
        self._je = {}

    def __call__(self, item):
        if item in self._je:
            return self._je[item]
        m = self.markt.zeile(item) if item else {}
        scan = self._lager.neuester_scan(self.con, item, self.jetzt) if item else None
        stufen = sorted((p, n) for p, n, eigene in scan["zeilen"] if eigene == 0 and n > 0) if scan else []
        he, mi = m.get("HE") or None, m.get("min")
        if scan:
            preis, wort = (stufen[0][0], "gemessen") if stufen else (None, "kein Angebot")
        elif mi:
            preis, wort = mi, ("veraltet" if not self.zeit or self.jetzt - self.zeit > VERALTET else "geschätzt")
        else:
            preis, wort = None, "keine Daten"
        if he and (preis is None or he < preis):
            preis, wort = he, "Händler"
        d = dict(name=m.get("name") or item, qualitaet=m.get("qualitaet"), textur=m.get("textur"), stufen=stufen, scan=scan is not None,
                 scan_zeit=scan["zeit"] if scan else None, he=he, mi=mi, preis=preis, wort=wort)
        self._je[item] = d
        return d


def kosten(n, p, limit=None):
    """Was n Stueck kosten (dieselbe Regel wie das Skript in seiten.SKRIPT, kostenFuer): Stufe fuer Stufe aus dem Orderbuch, bis der
    Haendler billiger ist; dann der Haendler; ohne Pruefung am AH der Mindestpreis der Preisdatei (geschaetzt). Nur bis zum Limit
    (Kupfer je Stueck). Gibt (kupfer, rest) zurueck; rest: Stueck, die so nicht zu haben sind."""
    rest, k = max(0, int(n or 0)), 0
    he = p.get("he") or 0
    for preis, menge in p.get("stufen") or ():
        if rest <= 0 or (limit is not None and preis > limit) or (he and he <= preis):
            break
        t = min(rest, menge)
        k += t * preis
        rest -= t
    if rest > 0 and he and (limit is None or he <= limit):
        k, rest = k + rest * he, 0
    if rest > 0 and not p.get("scan") and p.get("mi") and (limit is None or p["mi"] <= limit):
        k, rest = k + rest * p["mi"], 0
    return k, rest


def kosten_nach_weg(con, konfig, jetzt, preise, weg, item, fehlt, limit=None, besitzer="account"):
    """Was die Fehlmenge an Gold kostet, je nach Beschaffungsweg (Gesamtreview B2/B10; dieselbe Regel wie wagenZeile im Skript):
    kaufen: kosten() aus Orderbuch, Haendler, Mindestpreis. herstellen: nur der Zukauf der fehlenden Zutaten (ziele.herstellen; eigene
    Zutaten kosten kein Gold). farmen, beobachten: kein Gold; was es am Markt kosten wuerde, steht als Beschaffungswert (wert)
    daneben. Gibt dict(kosten, rest, ohne, wert, hk, hn, ho) zurueck: ohne heisst, der Posten hat (teilweise) keinen Preis; hk, hn,
    ho sind fuers Skript (Zutatenkosten je Stueck, Herstellung gerechnet, Zutaten ohne Preis)."""
    fehlt = max(0, int(fehlt or 0))
    k, rest = kosten(fehlt, preise(item), limit)
    aus = dict(kosten=k, rest=rest, ohne=rest > 0, wert=0, hk=0, hn=0, ho=0)
    if weg in ("farmen", "beobachten"):
        aus.update(kosten=0, rest=0, ohne=False, wert=k)
    elif weg == "herstellen":
        aus.update(kosten=0, rest=0, ohne=False)
        if fehlt <= 0:
            return aus
        from ..auswertung import ziele
        try:
            h = ziele.herstellen(con, konfig, preise.markt, item, fehlt, jetzt, besitzer=besitzer or "account")
        except Exception:
            protokoll.fehler("Listen: Herstellkosten nicht gerechnet")
            h = None
        if h is None or h["rezept"] is None or not h["teile"]:
            aus.update(ohne=True, ho=1)                         # kein Rezept oder keine Zutaten bekannt: kein Preis
            return aus
        hk = h["zukauf"] / float(max(1, h["stueck"]))
        aus.update(kosten=h["zukauf"] if h["stueck"] == fehlt else int(round(hk * fehlt)), ohne=bool(h["ohne_angebot"]), hk=hk, hn=1,
                   ho=1 if h["ohne_angebot"] else 0)
    return aus


def summe_text(summe, ohne, wert=0):
    """Die Summenzeile (dieselbe wie wagen() im Skript): ohne Preis heisst die Summe "mindestens"."""
    t = ("mindestens " if ohne else "") + geld(summe)
    if ohne:
        t += " · %d Posten ohne Preis" % ohne
    if wert:
        t += " · Beschaffungswert %s" % geld(wert)
    return t


def _weg_kosten_zelle(w, weg):
    """Kostenzelle nach Weg (kosten_nach_weg)."""
    if weg in ("farmen", "beobachten"):
        return (Html("<span class='kosten'>%s</span>" % e("kein Gold · Wert %s" % geld(w["wert"]) if w["wert"] else "kein Gold")), 0)
    if weg == "herstellen":
        if w["ohne"] and not w["hn"]:
            return (Html("<span class='kosten t-rot'>%s</span>" % e("kein Rezept bekannt")), 0)
        text = "Zutaten %s%s" % (geld(w["kosten"]), " + Zutaten ohne Preis" if w["ohne"] else "")
        return (Html("<span class='kosten%s'>%s</span>" % (" t-rot" if w["ohne"] else "", e(text))), w["kosten"])
    return _kosten_zelle(w["kosten"], w["rest"])


def _kosten_zelle(k, rest):
    if rest:
        text = ("%s + " % geld(k, "genau") if k else "") + "%s ohne Angebot" % zahl(rest)
        return (Html("<span class='kosten t-rot'>%s</span>" % e(text)), k)
    return (Html("<span class='kosten'>%s</span>" % e(geld(k, "genau"))), k)


def _markt_zelle(p):
    if p["preis"] is None:
        return (b.beleg(p["wort"] if p["wort"] != "keine Daten" else "keine Daten"), None)
    wort = p["wort"]
    text = {"gemessen": "Orderbuch geprüft %s" % uhr(p["scan_zeit"]), "geschätzt": "Mindestpreis der Preisdatei; die Menge dazu ist nicht geprüft",
            "veraltet": "Mindestpreis der Preisdatei, älter als drei Stunden", "Händler": "Einkaufspreis beim Händler"}.get(wort)
    return (Html("%s %s" % (e(geld(p["preis"], "genau")), b.beleg(wort, text))), p["preis"])


def _soll_feld(name, wert, p, frei, platzhalter=None, titel="Menge", weg=None, w=None):
    """Zahlenfeld der Menge mit allem, was das Skript fuer die Kosten braucht (Preisstufen, Haendler, Mindestpreis, frei; Weg und
    Herstellkosten aus kosten_nach_weg)."""
    stufen = ";".join("%d:%d" % (pr, n) for pr, n in p["stufen"])
    zusatz = ""
    if weg:
        zusatz = " data-weg='%s'" % e(weg)
    if w and w.get("hn"):
        zusatz += " data-hn='1' data-hk='%.4f' data-ho='%d'" % (w["hk"], w["ho"])
    elif w and w.get("ho"):
        zusatz += " data-ho='1'"
    return ("<input type='number' class='soll' name='%s' value='%s' min='0' step='1'%s data-frei='%d' data-stufen='%s' data-he='%d' data-min='%d' "
            "data-scan='%d'%s aria-label='%s' title='%s'>") % (e(name), "" if wert is None else int(wert), (" placeholder='%d'" % platzhalter) if platzhalter is not None else "",
                                                               max(0, int(frei or 0)), e(stufen), p["he"] or 0, 0 if p["scan"] else (p["mi"] or 0), 1 if p["scan"] else 0,
                                                               zusatz, e(titel), e(titel))


def _zahl_feld(name, wert, titel, platzhalter=None):
    return "<input type='number' name='%s' value='%s' min='0' step='1'%s aria-label='%s' title='%s'>" % (
        e(name), "" if wert is None else int(wert), (" placeholder='%d'" % platzhalter) if platzhalter is not None else "", e(titel), e(titel))


GELD_HINWEIS = "Mit Einheiten g s c, z. B. 12g 50s, 50s oder 75c; eine Zahl ohne Einheit gilt als Gold."


def _gold_eingabe(name, kupfer, titel, klasse="", platzhalter=None):
    """Geldfeld: Text statt Zahlenfeld, damit "12g 50s" geht. Der Wert steht genau und mit Buchstaben da (Geldregel)."""
    return "<input type='text' class='geld%s' name='%s' value='%s'%s autocomplete='off' spellcheck='false' aria-label='%s' title='%s'>" % (
        (" " + klasse) if klasse else "", e(name), e(_gold_feld(kupfer)), (" placeholder='%s'" % e(platzhalter)) if platzhalter else "",
        e(titel), e("%s. %s" % (titel, GELD_HINWEIS)))


# ---------------------------------------------------------------------------
# Daten der Listen
# ---------------------------------------------------------------------------

def _bedarf(con, konfig, jetzt):
    from ..auswertung import listen
    try:
        return listen.bedarf(con, konfig, jetzt)
    except Exception:
        protokoll.fehler("Listen: Bedarf nicht gerechnet")
        return {}


def _herkunft_text(bd):
    """Woher eine Bedarfszahl kommt: je beteiligter Liste eine Zeile (listen.bedarf, teile)."""
    if not bd:
        return None
    zeilen = []
    for t in bd["teile"]:
        zeilen.append("%s %s: Ziel %s, zurückgelegt %s – %s" % (ART_WORT.get("wagen" if t["art"] in ("auffuellen", "zusatz") else "vorrat", ""),
                                                                 t["liste"], zahl(t["ziel"]), zahl(t["reserve"]), t["zaehlt"]))
    zeilen.append("Zusammen: Ziel %s, zurückgelegt %s." % (zahl(bd["ziel"]), zahl(bd["reserviert"])))
    return Html("<br>".join(e(z) for z in zeilen))


def _vorratszeilen(con, konfig, jetzt):
    from ..auswertung import listen
    try:
        return listen._vorratszeilen(con, konfig, jetzt)
    except Exception:
        protokoll.fehler("Listen: Vorratszeilen nicht gerechnet")
        return []


def zeilen_der_liste(con, konfig, jetzt, l, preise, vz=None, zut=None):
    """Die Zeilen einer Liste mit allem fuer die Tabelle: item, zeile (die gespeicherte Zeile oder None), min/ziel/max (geltend),
    roh (die eingetragenen Zahlen), menge, hast, fehlt, limit, kosten, rest, gekauft, zustand. Grabsteine erscheinen nicht."""
    from ..auswertung import listen, versorgung
    zz = {z["item"]: z for z in listen.zeilen(con, l["id"])}
    aus = []
    if l["art"] == "vorrat":
        vz = _vorratszeilen(con, konfig, jetzt) if vz is None else vz
        gesehen = set()
        for v in vz:
            if v["liste_id"] != l["id"] or v["item"] in gesehen:
                continue
            gesehen.add(v["item"])
            z = zz.get(v["item"])
            aus.append(dict(item=v["item"], zeile=z, min=v["min"], ziel=v["ziel"], max=v["max"], hast=v["bestand"], fehlt=max(0, v["ziel"] - v["bestand"]),
                            limit=z["kauflimit"] if z else None, gerechnet=l["profil_id"] is not None))
        bestand = versorgung.bestand_erreichbar(con, {s for s in zz if s not in gesehen}, l["besitzer"])
        for s, z in zz.items():                                   # Zeilen ohne bekannten Katalogeintrag (zum Beispiel ohne Konfig)
            if s not in gesehen:
                h = bestand.get(s, {}).get("menge", 0)
                ziel = z["ziel"] if z["ziel"] is not None else (z["min"] or 0)
                aus.append(dict(item=s, zeile=z, min=z["min"] or 0, ziel=ziel, max=z["max"] if z["max"] is not None else ziel, hast=h,
                                fehlt=max(0, ziel - h), limit=z["kauflimit"], gerechnet=False))
    else:
        bestand = versorgung.bestand_erreichbar(con, set(zz), l["besitzer"])
        if l["art"] == "wagen":
            zut = listen.zuteilung(con, jetzt) if zut is None else zut
        for s, z in zz.items():
            h = bestand.get(s, {}).get("menge", 0)
            menge = z["menge"] or 0
            if l["art"] == "wagen":
                k = (zut or {}).get(z["id"]) or dict(gekauft=0, kupfer=0, zustand="offen", belege=[], unsicher=False)
                aus.append(dict(item=s, zeile=z, menge=menge, hast=h, gekauft=k["gekauft"], zustand=k["zustand"], fehlt=max(0, menge - k["gekauft"]),
                                limit=z["kauflimit"], belege=k.get("belege") or [], unsicher=k.get("unsicher", False)))
            else:
                aus.append(dict(item=s, zeile=z, menge=menge, hast=h, fehlt=max(0, menge - h), limit=z["zielpreis"]))
    for x in aus:
        x["preis"] = preise(x["item"])
        x["weg"] = ((x["zeile"] or {}).get("weg") or "kaufen")
        w = kosten_nach_weg(con, konfig, jetzt, preise, x["weg"], x["item"], x["fehlt"], x["limit"], l["besitzer"])
        x["kosten"], x["rest"], x["ohne"], x["wert"], x["wk"] = w["kosten"], w["rest"], w["ohne"], w["wert"], w
    aus.sort(key=lambda x: (-((x["zeile"] or {}).get("prioritaet") or 0), str(x["preis"]["name"]).lower()))
    return aus


# ---------------------------------------------------------------------------
# Uebersicht
# ---------------------------------------------------------------------------

def _konflikt_hinweis(con, jetzt):
    from ..auswertung import listen
    kk = listen.konflikte(con, jetzt - KONFLIKT_TAGE * 86400)
    if not kk:
        return ""
    zeilen = ["%s · %s · %s: %s" % (uhr(k["zeit"]), k["charakter"], {"konflikt": "Konflikt", "abgelehnt": "abgelehnt"}.get(k["ergebnis"], k["ergebnis"]),
                                    k["text"] or k["op"]) for k in kk[:12]]
    return "<p class='banner'>%s %s</p>" % (
        e("%d Änderung%s aus dem Spiel nicht oder anders übernommen (letzte %d Tage)" % (len(kk), "" if len(kk) == 1 else "en", KONFLIKT_TAGE)),
        b.info(Html("<br>".join(e(z) for z in zeilen) + "<br>" + e("Es gilt die neuere Änderung; nichts wird still überschrieben."))))


def _budget(con, konfig, jetzt, daten):
    if "budget" not in daten:
        from ..auswertung import empfehlungen
        try:
            d = empfehlungen.liste(con, konfig, jetzt)
            daten["budget"], daten["budget_empf"] = d.get("budget"), d.get("empfehlungen") or []
        except Exception:
            protokoll.fehler("Listen: Budget nicht gerechnet")
            daten["budget"], daten["budget_empf"] = None, []
    return daten["budget"]


def gold_teilung(bu, empf, items=None):
    """Gesamtreview B8: die offenen Kaeufe geteilt in "bezahlbar mit deinem Gold jetzt" und "zurueckgestellt" (listen.budget).
    items: nur Kaeufe dieser Items (Wagenansicht). Gibt dict(bezahlbar[Zeile], zurueck[(Zeile, fehlt)], summe, fehlt) zurueck oder
    None, wenn das Gold unbekannt ist."""
    if not bu or bu.get("bezahlbar") is None:
        return None
    je = {r.get("kennung"): r for r in empf or ()}
    bez = [je[k] for k in bu["bezahlbar"] if k in je and (items is None or je[k].get("item") in items)]
    zur = [(je[z["kennung"]], z["fehlt"]) for z in bu.get("zurueckgestellt") or () if z["kennung"] in je and (items is None or je[z["kennung"]].get("item") in items)]
    fehlt = max(0, sum(z["einsatz"] for z in bu.get("zurueckgestellt") or ()) - (bu.get("rest") or 0))
    return dict(bezahlbar=bez, zurueck=zur, summe=sum(r.get("einsatz") or 0 for r in bez), fehlt=fehlt)


def _gold_teilung_html(g, titel_zusatz=""):
    if g is None:
        return _leise(e("Bezahlbar mit deinem Gold jetzt: unbekannt, solange kein Goldstand eines Charakters vorliegt."))
    t = ["<p>%s %s</p>" % (b.beleg("bezahlbar mit deinem Gold jetzt"), e("%d Käufe%s für %s (nach der eisernen Reserve; Versorgung vor Berufen vor Handel)." % (
        len(g["bezahlbar"]), titel_zusatz, geld(g["summe"]))))]
    if g["zurueck"]:
        namen = "; ".join("%s (%s, fehlt %s)" % (r.get("name") or r.get("item"), TOPF_WORT.get(r.get("topf"), r.get("topf") or "-"), geld(f))
                          for r, f in g["zurueck"][:12])
        t.append("<p>%s %s</p>" % (b.beleg("zurückgestellt – es fehlen %s" % geld(g["fehlt"])),
                                   e("%d Käufe: %s%s. Nichts wird gestrichen; sie rücken nach, sobald Gold da ist." % (
                                       len(g["zurueck"]), namen, " …" if len(g["zurueck"]) > 12 else ""))))
    return "".join(t)


def _tabelle_budget(bu):
    if not bu:
        return b.tabelle([("Topf", "zustand")], [], titel="Budget", leer_text="Das Budget lässt sich gerade nicht rechnen.")
    zeilen = []
    for name, wort in (("versorgung", "Versorgung"), ("handel", "Handel"), ("berufe", "Berufe")):
        t = bu["toepfe"].get(name) or dict(einsatz=0, grenze=None, ueber=False)
        # frei: was nach allen bezahlbaren Zeilen wirklich uebrig ist (listen.budget, nie negativ); fehlt: bei zurueckgestellten Zeilen
        frei = t.get("frei") if "frei" in t else ((max(0, t["grenze"] - t["einsatz"])) if t["grenze"] is not None else None)
        zelle = None
        if frei is not None:
            html = "<span class='t-gruen'>%s</span>" % e(geld(frei))
            if t.get("fehlt"):
                if t.get("zurueck"):
                    warum = "%s zurückgestellte Zeilen dieses Topfs kosten zusammen %s; frei sind %s, es fehlen %s." % (
                        zahl(t["zurueck"]), geld(t.get("zurueck_kupfer") or 0), geld(frei), geld(t["fehlt"]))
                else:
                    warum = "Verplant ist %s mehr als die Grenze." % geld(t["fehlt"])
                html += " · <span class='t-rot'>fehlt %s</span>%s" % (e(geld(t["fehlt"])), b.info(warum))
            zelle = (Html(html), frei)
        zeilen.append(b.zeile(wort, t["grenze"] if t["grenze"] is not None else ("ohne Grenze", None), t["einsatz"], zelle))
    zeilen.append(b.zeile("Eiserne Reserve", bu["reserve"], None, None))
    kopf = b.info("Offene Kaufempfehlungen der Engine je Topf. Verfügbar ist dein Gold aller Charaktere minus eiserne Reserve; Käufe werden "
                  "nach Rang bedient (Versorgung vor Berufen vor Handel); passt eine Zeile nicht, wird sie zurückgestellt, und eine spätere, "
                  "billigere kann noch passen. Frei ist, was nach allen bezahlbaren Käufen wirklich übrig bleibt (bei einer Grenze höchstens "
                  "der Rest der Grenze); fehlt steht beim Topf, dessen Zeilen zurückgestellt sind. "
                  "Versorgung ohne Grenze ist eine bewusste Einstellung ([budget] in einstellungen.toml). Die eiserne Reserve wird nie verplant.")
    stand = None
    if bu.get("gold") is not None:
        stand = "Gold %s · verplant %s%s" % (geld(bu["gold"]), geld(bu["verplant"]), (" · fehlt %s" % geld(bu["fehlt"])) if bu.get("fehlt") else "")
    return b.tabelle([b.spalte("Topf", "zustand"), b.spalte("Grenze", "geld"), b.spalte("verplant", "geld"), b.spalte("frei", "geld")], zeilen,
                     titel="Budget", stand=stand, kopf_zusatz=kopf, kennung="budget")


def _neue_liste_form(con, token):
    from ..sammler import charaktere
    chars = charaktere.sicht(con)
    return ("<form method='post' action='/liste_neu'>%s<div class='formzeile'><label>Art <select name='art'>%s</select></label>"
            "<label>Name <input type='text' name='name' maxlength='80' placeholder='zum Beispiel Onyxia 9.12.' required></label>"
            "<label>Für <select name='besitzer'>%s</select></label><label>Zweck <select name='zweck'>%s</select></label>"
            "<label>Frist <input type='text' name='frist' placeholder='JJJJ-MM-TT' aria-label='Frist'></label><button>anlegen</button></div></form>") % (
        _versteckt(token), "".join(_option(k, w, k == "wagen") for k, w in ART_WORT.items()),
        _option("account", "Account (alle Charaktere)", True) + "".join(_option(c["schluessel"], c["schluessel"], False) for c in chars),
        "".join(_option(z, ZWECK_WORT[z], z == "versorgung") for z in ZWECKE))


def _reiter_uebersicht(con, konfig, jetzt, q, daten, token):
    from ..auswertung import listen
    preise = Preise(con, konfig, jetzt)
    alle = listen.offene_listen(con, None, jetzt)
    vz = _vorratszeilen(con, konfig, jetzt) if any(l["art"] == "vorrat" for l in alle) else []
    zut = listen.zuteilung(con, jetzt) if any(l["art"] == "wagen" for l in alle) else {}
    t = [_konflikt_hinweis(con, jetzt)]
    zeilen, summen = [], {a: [0, 0, 0] for a in ART_WORT}           # je Art: offene Stueck, Kosten, Zeilen ohne Angebot
    gekauft = post = 0
    for l in alle:
        zz = zeilen_der_liste(con, konfig, jetzt, l, preise, vz, zut)
        offen = sum(x["fehlt"] for x in zz)
        k = sum(x["kosten"] for x in zz)
        ohne = sum(1 for x in zz if x["ohne"])
        s = summen[l["art"]]
        s[0], s[1], s[2] = s[0] + offen, s[1] + k, s[2] + ohne
        if l["art"] == "wagen":
            gekauft += sum(x["gekauft"] for x in zz)
            post += sum(x["gekauft"] for x in zz if x["zustand"] == "in_post")
        kosten_zelle = (Html("%s%s" % (e(("mindestens " if ohne else "") + geld(k)), (" " + b.beleg("%d ohne Preis" % ohne)) if ohne else "")), k)
        zeilen.append(b.zeile(Html("<a href='%s'>%s</a>" % (e(_href(l=l["id"])), e(l["name"]))), ART_WORT.get(l["art"], l["art"]), _besitzer_wort(l["besitzer"]),
                              ZWECK_WORT.get(l["zweck"], l["zweck"]) if l["zweck"] else None, len(zz), offen, kosten_zelle,
                              (l["frist"], l["frist"]) if l["frist"] else None))
    t.append(kacheln([("Offene Listen", zahl(len(alle)), " · ".join("%s %d" % (w, sum(1 for l in alle if l["art"] == a)) for a, w in ART_WORT.items())),
                      ("Wagen auffüllen", e(("mindestens " if summen["wagen"][2] else "") + geld(summen["wagen"][1])), "%s Stück offen%s" % (zahl(summen["wagen"][0]), (" · %d Posten ohne Preis" % summen["wagen"][2])
                                                                                            if summen["wagen"][2] else ""), "gelb" if summen["wagen"][0] else "gruen"),
                      ("Vorrat bis Ziel", e(geld(summen["vorrat"][1])), "%s Stück fehlen" % zahl(summen["vorrat"][0]), "gelb" if summen["vorrat"][0] else "gruen"),
                      ("Gekauft, offene Wagen", zahl(gekauft), ("%s davon in der Post" % zahl(post)) if post else "laut Kaufbelegen")]))
    t.append(b.tabelle([b.spalte("Liste", "aktion"), b.spalte("Art", "zustand", "Wunsch: beobachten. Vorrat: dauerhaft halten. Wagen: einmal kaufen."),
                        b.spalte("Für", "zustand"), b.spalte("Zweck", "zustand"), b.spalte("Zeilen", "zahl"),
                        b.spalte("offen", "zahl", "Stück, die noch fehlen: beim Wagen noch nicht gekauft, beim Vorrat bis zum Ziel, beim Wunsch noch nicht da."),
                        b.spalte("kostet", "geld", "Was das Auffüllen heute kostet: Preisstufen einer Prüfung am AH, sonst Mindestpreis der Preisdatei, "
                                                   "nur bis zum Limit der Zeile."),
                        b.spalte("Frist")], zeilen, titel="Alle Listen", stand=b.datenstand("Preisstand", preise.zeit, jetzt), sortierbar=True,
                       leer_text="Noch keine Liste. Lege unten eine an oder erstelle ein Profil.", kennung="listen"))
    t.append("<h2>Neue Liste</h2>" + _neue_liste_form(con, token) + "<p>%s %s</p>" % (
        b.verweis("Für Beruf leveln einkaufen", _href("beruf")),
        b.info("Vorlage: Charakter und Beruf wählen, dann Ziel-Skill (bis 300, +100, nächster Lehrer-Rang) oder ein Gold-Budget. Das Programm "
               "rechnet Weg und Kosten und legt eine Liste zum Abkaufen am AH an.")))
    bu = _budget(con, konfig, jetzt, daten)
    t.append("<h2>Budget</h2>" + _tabelle_budget(bu) + _gold_teilung_html(gold_teilung(bu, daten.get("budget_empf"))))
    return "".join(t)


# ---------------------------------------------------------------------------
# Arbeitsansicht einer Liste
# ---------------------------------------------------------------------------

def _alter(sek):
    if sek is None:
        return "nie"
    sek = max(0, int(sek))
    if sek < 3600:
        return "vor %d Minuten" % max(1, sek // 60)
    if sek < 2 * 86400:
        return "vor %d Stunden" % (sek // 3600)
    return "vor %d Tagen" % (sek // 86400)


def _kauf_zelle(x, con=None, jetzt=None):
    """Zustand der Kaeufe einer Wagenzeile. "Ankunft unbekannt" (Gesamtreview B3) sagt dazu, wie alt die letzte Bestandsaufnahme und
    der letzte Besuch am Briefkasten des Kaeufers sind; "unsicher" steht bei mehrdeutig zusammengefuehrten Meldungen (B4)."""
    from ..auswertung import kaufbelege
    wort, farbe = KAUF_WORT.get(x["zustand"], (x["zustand"], "grau"))
    titel = []
    if x["zustand"] == "unbekannt" and con is not None:
        ids = [i for i, _ in x.get("belege") or ()]
        kaeufer = sorted({r[0] for r in con.execute("SELECT charakter FROM kauf_beleg WHERE id IN (%s)" % ",".join("?" * len(ids)), ids)}) if ids else []
        for c in kaeufer:
            n = kaufbelege.letzte_nachweise(con, c)
            titel.append("%s: letzte Bestandsaufnahme %s, zuletzt an der Post %s" % (
                c, _alter(jetzt - n["aufnahme"]) if n["aufnahme"] else "nie", _alter(jetzt - n["post"]) if n["post"] else "nie (laut Addon)"))
        titel.append("Älter als %d Tage und noch nicht im Bestand gesehen. Post holen und danach ausloggen oder /reload (dann wird der Bestand gespeichert) klärt es." % kaufbelege.ANKUNFT_TAGE)
    if x.get("unsicher"):
        titel.append("Mehrdeutig zusammengeführte Kaufmeldungen: die Zuordnung ist geschätzt.")
    html = "<span class='zustand %s'>%s</span>" % (farbe, e(wort))
    if x.get("unsicher"):
        html += " " + b.beleg("unsicher")
    if titel:
        html += b.info(Html("<br>".join(e(t) for t in titel)))
    return (Html(html), wort)


def _ansicht_liste(con, konfig, jetzt, q, daten, token):
    from ..auswertung import vorlagen
    try:
        lid = int(q.get("l") or "")
    except ValueError:
        return b.leer("Diese Liste gibt es nicht.")
    l = con.execute("SELECT * FROM liste WHERE id=?", (lid,)).fetchone()
    if l is None or l["geloescht"] is not None:
        return b.leer("Diese Liste gibt es nicht oder sie ist gelöscht.") + "<p>%s</p>" % b.verweis("Alle Listen", _href())
    l = dict(l)
    offen = l["erledigt"] is None and (l["ablauf"] is None or l["ablauf"] > jetzt)
    preise = Preise(con, konfig, jetzt)
    zz = zeilen_der_liste(con, konfig, jetzt, l, preise)
    teilung, zurueck = None, {}
    if offen and l["art"] == "wagen" and zz:
        teilung = gold_teilung(_budget(con, konfig, jetzt, daten), daten.get("budget_empf"), {x["item"] for x in zz})
        zurueck = {r.get("item"): f for r, f in (teilung or {}).get("zurueck", ())}
    bedarf = _bedarf(con, konfig, jetzt)
    profil = vorlagen.profil(con, l["profil_id"]) if l["profil_id"] else None
    teile = [ART_WORT.get(l["art"], l["art"]), _besitzer_wort(l["besitzer"])]
    if l["zweck"]:
        teile.append("Zweck %s" % ZWECK_WORT.get(l["zweck"], l["zweck"]))
    if l["frist"]:
        teile.append("Frist %s" % l["frist"])
    if profil:
        teile.append("aus Profil %s" % profil["name"])
    if not offen:
        teile.append("abgeschlossen %s" % uhr(l["erledigt"]) if l["erledigt"] else "abgelaufen")
    t = ["<p>%s</p>" % b.verweis("Alle Listen", _href()), "<h2>%s</h2>" % e(l["name"]),
         _leise(e(" · ".join(teile)) + b.info(ART_INFO.get(l["art"], ""))), _konflikt_hinweis(con, jetzt)]
    if l["zweck"] == "beruf":
        t.append(_teil("Vorhaben", _vorhaben_block, con, jetzt, l, zz, offen, token))
    art = l["art"]
    spalten = [b.spalte("Item", "item")]
    if art == "vorrat":
        spalten += [b.spalte("Mindest", "zahl"), b.spalte("Ziel", "zahl", "Bis hierhin wird aufgefüllt." + (" Leeres Feld: wie vom Profil gerechnet (graue Zahl)."
                                                                                                       if l["profil_id"] else "")), b.spalte("Höchst", "zahl")]
    else:
        spalten.append(b.spalte("Menge", "zahl", "Beim Wagen: so viel soll gekauft werden. Beim Wunsch: so viel möchtest du haben."))
    spalten.append(b.spalte("hast", "zahl", "Bestand, den der Besitzer der Liste erreichen kann (eigene Orte; von anderen Charakteren nur Handelbares)."))
    if art == "wagen":
        spalten += [b.spalte("gekauft", "zahl", "Laut Kaufbelegen (TSM, Post, Addon), jeder Kauf einmal."), b.spalte("Kauf", "zustand",
                    "offen → gemeldet (Addon) → bestätigt (TSM oder Post) → in der Post → im Bestand. Nie aus einer Bestandsänderung.")]
    spalten += [b.spalte("fehlt", "zahl"), b.spalte("Markt", "geld", "Billigster Preis je Stück: geprüftes Orderbuch, sonst Mindestpreis der Preisdatei."),
                b.spalte("Zielpreis" if art == "wunsch" else "Limit", "zahl", "Gold je Stück, höchstens. Leer: ohne Grenze."),
                b.spalte("Kosten", "geld", "Was die fehlende Menge heute kostet, nur bis zum Limit."),
                b.spalte("Bedarf", "zahl", "Gesamtbedarf dieses Items über alle Listen; woher er kommt, steht am Info-Zeichen."),
                b.spalte("Prio", "zahl", "Höhere Zahl steht weiter oben.")]
    if offen:
        spalten.append(b.spalte("löschen", "aktion", "Haken setzen und speichern: die Zeile wird gelöscht und kommt nicht wieder, auch nicht aus dem Spiel.",
                                sortierbar=False))
    zeilen = []
    for i, x in enumerate(zz):
        z = x["zeile"] or {}
        p = x["preis"]
        zellen = [Html(b.item(konfig, x["item"], p["name"], p["qualitaet"], p["textur"]) + (_versteckt(None, **{"i_%d" % i: x["item"]}) if offen else ""))]
        if art == "vorrat":
            if offen and x["gerechnet"]:
                zellen += [(Html(_zahl_feld("min_%d" % i, z.get("min"), "Mindest", x["min"])), x["min"]),
                           (Html(_soll_feld("ziel_%d" % i, z.get("ziel"), p, x["hast"], x["ziel"], "Ziel", x["weg"], x["wk"])), x["ziel"]),
                           (Html(_zahl_feld("max_%d" % i, z.get("max"), "Höchst", x["max"])), x["max"])]
            elif offen:
                zellen += [(Html(_zahl_feld("min_%d" % i, z.get("min"), "Mindest")), x["min"]),
                           (Html(_soll_feld("ziel_%d" % i, z.get("ziel"), p, x["hast"], None, "Ziel", x["weg"], x["wk"])), x["ziel"]),
                           (Html(_zahl_feld("max_%d" % i, z.get("max"), "Höchst")), x["max"])]
            else:
                zellen += [x["min"], x["ziel"], x["max"]]
        else:
            frei = x["gekauft"] if art == "wagen" else x["hast"]
            zellen.append((Html(_soll_feld("menge_%d" % i, x["menge"], p, frei, weg=x["weg"], w=x["wk"])), x["menge"]) if offen else x["menge"])
        zellen.append(x["hast"])
        if art == "wagen":
            zellen += [x["gekauft"], _kauf_zelle(x, con, jetzt)]
        fehlt_html = "<span class='fehlt'>%s</span>" % zahl(x["fehlt"])
        if x["item"] in zurueck and x["fehlt"]:
            fehlt_html += " " + b.beleg("zurückgestellt", "Es fehlen %s nach der eisernen Reserve; Versorgung vor Berufen vor Handel." % geld(zurueck[x["item"]]))
        zellen += [(Html(fehlt_html), x["fehlt"]), _markt_zelle(p)]
        if offen:
            zellen.append((Html(_gold_eingabe("limit_%d" % i, x["limit"], "Zielpreis" if art == "wunsch" else "Limit", "limit")), x["limit"]))
        else:
            zellen.append((geld(x["limit"], "genau"), x["limit"]) if x["limit"] is not None else None)
        zellen.append(_weg_kosten_zelle(x["wk"], x["weg"]))
        bd = bedarf.get(x["item"])
        zellen.append((Html("%s%s" % (zahl(bd["ziel"]), b.info(_herkunft_text(bd)))), bd["ziel"]) if bd else None)
        prio = z.get("prioritaet") or 0
        zellen.append((Html(_zahl_feld("prio_%d" % i, prio, "Priorität")), prio) if offen else prio)
        if offen:
            zellen.append(Html("<input type='checkbox' name='x_%d' value='1' aria-label='Zeile löschen' title='löschen'>" % i))
        detail = _dl([("Notiz", z.get("notiz")), ("Weg", WEG_WORT.get(z.get("weg"))), ("Herkunft", z.get("herkunft")),
                      ("Aus eigenem Lager eingeplant", zahl(z["aus_lager"]) if z.get("aus_lager") else None),
                      ("Zuletzt geändert", uhr(z["geaendert"]) if z.get("geaendert") else None),
                      ("Preisstufen", ", ".join("%s × %s" % (zahl(n), geld(pr, "genau")) for pr, n in p["stufen"][:8]) if p["stufen"] else None)])
        zeilen.append(b.zeile(*zellen, detail=detail))
    summe = sum(x["kosten"] for x in zz)
    ohne, wert = sum(1 for x in zz if x["ohne"]), sum(x["wert"] for x in zz)
    tab = b.tabelle(spalten, zeilen, titel="Zeilen", stand=b.datenstand("Preisstand", preise.zeit, jetzt), sortierbar=True,
                    leer_text="Noch keine Zeile. Trag unten ein Item ein oder nutze „+ Liste“ in der Itemsuche.", kennung="liste", klasse="wagen")
    fuss = "<p class='knoepfe'>Kosten zusammen: <span class='summe' data-summe='liste'>%s</span>%s</p>" % (
        e(summe_text(summe, ohne, wert)), b.info("Kaufen: was die Fehlmenge am Markt kostet. Herstellen: nur die Zutaten, die gekauft werden müssen. "
                                                 "Farmen und Beobachten kosten kein Gold; ihr Marktwert steht als Beschaffungswert daneben."))
    if teilung is not None or (offen and l["art"] == "wagen" and zz):
        fuss += _gold_teilung_html(teilung, " aus diesem Wagen")
    if offen:
        t.append("<form method='post' action='/liste_speichern'>%s%s%s<p class='knoepfe'><button>Änderungen speichern</button></p></form>" % (
            _versteckt(token, l=l["id"], n=len(zz)), tab, fuss))
        t.append("<h2>Item eintragen</h2><form method='post' action='/liste_zeile'>%s<div class='formzeile'><label>Item <input type='text' name='q' "
                 "placeholder='englischer Name oder i:12345' required></label><label>Menge <input type='number' name='menge' min='1' value='1' required></label>"
                 "<label>Preisgrenze %s</label><button>eintragen</button> %s</div></form>" % (
                     _versteckt(token, liste=l["id"]), _gold_eingabe("grenze", None, "Preisgrenze"), b.verweis("Itemsuche", _href("suche"))))
        knoepfe = []
        if art in ("wagen", "wunsch"):
            knoepfe.append("<form method='post' action='/liste_erledigt'>%s<button>Erledigt</button>%s</form>" % (
                _versteckt(token, l=l["id"]), b.info("Schließt die Liste ab: Ihre Mengen sind wieder frei; sie wird nicht erneuert.")))
        if not l["profil_id"]:
            knoepfe.append("<form method='post' action='/liste_loeschen'>%s<button>Liste löschen</button>%s</form>" % (
                _versteckt(token, l=l["id"]), b.info("Die Liste bleibt als Grabstein gespeichert und kommt nie wieder, auch nicht aus dem Spiel.")))
        if knoepfe:
            t.append("<div class='knoepfe'>%s</div>" % "".join(knoepfe))
    else:
        t.append(tab + fuss)
    return "".join(t)


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def _vorlage_wort(v):
    return v["name"] + ("" if v["geprueft"] else " (ungeprüft)")


def _passende_vorlage(vv, klasse):
    if not klasse:
        return None
    return next((v["kennung"] for v in vv if v["klasse"] and str(v["klasse"]).lower() == str(klasse).lower()), None)


def _aktivitaeten(konfig, vv):
    """Alle Aktivitaeten der Vorlagen: [(kennung, name)] ohne Doppelte."""
    from ..auswertung import vorlagen
    aus = {}
    for v in vv:
        try:
            for a in vorlagen.katalog(konfig, v).get("profile") or ():
                aus.setdefault(a["kennung"], a["name"])
        except Exception:
            continue
    return sorted(aus.items(), key=lambda x: (x[0] != "raid", x[1]))


def _berufe_text(berufe):
    return ", ".join("%s %s%s" % (k, r if r is not None else "", ("/%s" % m) if m is not None else "") for k, (r, m) in sorted(berufe.items()))


def _reiter_profile(con, konfig, jetzt, q, daten, token):
    from ..auswertung import vorlagen
    from ..sammler import charaktere
    vl = vorlagen.lade(konfig)
    vv = vl["vorlagen"]
    t = []
    zeilen = []
    for p in vorlagen.profile(con, nur_aktive=False):
        v = next((x for x in vv if x["kennung"] == p["vorlage"]), None)
        try:
            _, hinweis = vorlagen.profil_katalog(con, konfig, p)
        except Exception:
            hinweis = None
        l = con.execute("SELECT id, name FROM liste WHERE profil_id=? AND geloescht IS NULL ORDER BY id LIMIT 1", (p["id"],)).fetchone()
        zustand = None
        if hinweis == vorlagen.HINWEIS_GEAENDERT:
            zustand = Html("<form method='post' action='/profil_uebernehmen'>%s<button>%s</button></form>" % (_versteckt(token, profil=p["id"]), e(hinweis)))
        elif hinweis:
            zustand = Html(b.beleg("Vorlage fehlt", hinweis))
        elif not p["vorlage_stand"]:
            zustand = Html("%s%s" % (b.beleg("folgt der Vorlage"), b.info("Dieses Profil hält keinen eigenen Stand fest: Änderungen an der Vorlage wirken sofort.")))
        zeilen.append(b.zeile(p["name"], _besitzer_wort(p["besitzer"]), Html(e(_vorlage_wort(v)) if v else e(p["vorlage"])),
                              p["aktivitaet"], (_komma(p["einheiten_je_woche"]), p["einheiten_je_woche"]) if p["einheiten_je_woche"] is not None else None,
                              (_komma(p["reserve_wochen"]), p["reserve_wochen"]) if p["reserve_wochen"] is not None else None,
                              Html("<a href='%s'>%s</a>" % (e(_href(l=l["id"])), e("Vorratsliste"))) if l else None, zustand, leise=not p["aktiv"]))
    t.append(b.tabelle([b.spalte("Profil", "aktion"), b.spalte("Für", "zustand"), b.spalte("Vorlage", "zustand"), b.spalte("Aktivität", "zustand"),
                        b.spalte("je Woche", "zahl", "Abende, Runs oder Stunden je Woche; leer: wie die Vorlage."),
                        b.spalte("Reserve", "zahl", "Mindestbestand in Wochen; leer: wie die Vorlage."), b.spalte("Liste", "aktion"), b.spalte("Stand", "zustand")],
                       zeilen, titel="Profile", leer_text="Noch kein Profil. Lege unten eines an.", kennung="profile"))
    if vl["fehler"]:
        t.append(_leise(b.info(Html("<br>".join(e(f) for f in vl["fehler"])), "Hinweise zu vorlagen.toml: %d" % len(vl["fehler"]))))
    # Neues Profil
    chars = charaktere.sicht(con)
    c = q.get("c") or "account"
    char = next((x for x in chars if x["schluessel"] == c), None)
    gewaehlt = q.get("v") or _passende_vorlage(vv, char["klasse"] if char else None) or (vorlagen.standard(konfig, con) or {}).get("kennung")
    t.append("<h2>Neues Profil</h2>")
    t.append(_leise(e("Erst eine Vorschau: Sie ist ein Einkaufswagen, den du bearbeiten und dann als Profil, Wagen oder eigene Vorlage speichern kannst.")))
    felder = ["<input type='hidden' name='r' value='vorschau'>",
              "<label>Charakter <select name='c'>%s</select></label>" % (_option("account", "Account (alle Charaktere)", c == "account") + "".join(
                  _option(x["schluessel"], "%s%s" % (x["schluessel"], (" · " + _klasse_wort(x["klasse"])) if x["klasse"] else ""), x["schluessel"] == c) for x in chars)),
              "<label>Vorlage <select name='v'>%s</select></label>" % "".join(_option(v["kennung"], _vorlage_wort(v), v["kennung"] == gewaehlt) for v in vv),
              "<label>Aktivität <select name='a'>%s</select></label>" % (_option("", "wie die Vorlage", not q.get("a")) + "".join(
                  _option(k, n, k == q.get("a")) for k, n in _aktivitaeten(konfig, vv))),
              "<label>Abende je Woche <input type='number' name='w' min='0' max='100' step='any' value='%s' placeholder='wie Vorlage'></label>" % e(q.get("w") or ""),
              "<label>Reserve (Wochen) <input type='number' name='rw' min='0' max='100' step='any' value='%s' placeholder='wie Vorlage'></label>" % e(q.get("rw") or ""),
              "<label>auffüllen bis <select name='bis'>%s</select></label>" % (_option("ziel", "Ziel", q.get("bis") != "mindest") + _option("mindest", "Mindest", q.get("bis") == "mindest")),
              "<label>Name <input type='text' name='name' maxlength='60' value='%s' placeholder='wie die Vorlage'></label>" % e(q.get("name") or "")]
    if char:
        felder.append("<label>Klasse <select name='kl'>%s</select></label>" % _klassen_optionen(char["klasse"], char["klasse"]))
        felder.append("<label>Berufe <input type='text' name='be' value='%s' placeholder='Alchemy 300/300, Mining 292'></label>" % e(_berufe_text(char["berufe"])))
    andere = vorlagen.profile(con)
    if andere:
        felder.append("<span class='leise klein'>zusammenführen mit</span> " + " ".join(
            "<label><input type='checkbox' name='pp_%d' value='1'%s> %s</label>" % (p["id"], " checked" if q.get("pp_%d" % p["id"]) else "", e(p["name"])) for p in andere))
    t.append("<form method='get' action='/listen'><div class='formzeile'>%s<button>Vorschau zeigen</button></div></form>" % "".join(felder))
    if not char and chars:
        t.append(_leise("Klasse und Berufe stehen vorausgefüllt, wenn du den Charakter über %s wählst." % b.verweis("Charaktere", _href("charaktere"))))
    return "".join(t)


def _klassen_optionen(gewaehlt, import_wert=None):
    leer = "wie Import" + ((" (%s)" % _klasse_wort(import_wert)) if import_wert else "")
    return _option("", leer, not gewaehlt) + "".join(_option(k.upper(), w, str(gewaehlt or "").lower() == k) for k, w in sorted(KLASSEN.items(), key=lambda x: x[1]))


# ---------------------------------------------------------------------------
# Vorschau: der Einkaufswagen aus Vorlage, Profilen und Handzeilen
# ---------------------------------------------------------------------------

def _profile_aus(q):
    return sorted(int(k[3:]) for k, w in q.items() if re.fullmatch(r"pp_\d{1,9}", k) and w)


def _weg_aus_herkunft(h):
    return {"herstellen": "herstellen", "farmen": "farmen", "quest": "farmen"}.get(h, "kaufen")


def vorschau(con, konfig, jetzt, q, eingaben=None):
    """Die Soll-Vorschau. q: c (Besitzer), v (Vorlage), a, w, rw (Aktivitaet, je Woche, Reserve), bis (ziel|mindest), pp_<id>
    (weitere Profile). eingaben: dict(zeilen[dict(item, an, soll, limit, weg)], neu[(name, soll)]) aus dem Formular; sie gelten vor
    dem Gerechneten. Gibt dict(zeilen, fehler, vorlage, besitzer, summe, ohne, wert, stand) zurueck; summe: Gold nach Weg
    (kosten_nach_weg), ohne: Posten ohne Preis, wert: Beschaffungswert von Farmen und Beobachten. Zeile: item, name, soll, hast,
    reserviert, unterwegs, frei, fehlt, an, limit, weg, kosten, rest, ohne, wert, wk, preis, teile, geprueft, vorlage (min, ziel, max oder None), von_hand."""
    from ..auswertung import kaufbelege, listen, raidkorb, versorgung, vorlagen
    eingaben = eingaben or dict(zeilen=[], neu=[])
    preise = Preise(con, konfig, jetzt)
    c = q.get("c") or "account"
    bis = "mindest" if q.get("bis") == "mindest" else "ziel"
    fehler, teile, info = [], [], {}
    v = vorlagen.finde(konfig, q["v"]) if q.get("v") else None
    if q.get("v") and v is None:
        fehler.append("Diese Vorlage gibt es nicht: %s" % q["v"])
    stand = None
    if v is not None:
        p = dict(id=None, name=q.get("name") or v["name"], besitzer=c, vorlage=v["kennung"], vorlage_stand=None, vorlage_fassung=None,
                 aktivitaet=q.get("a") or None, einheiten_je_woche=_kommazahl_aus(q.get("w"), "Abende je Woche"),
                 reserve_wochen=_kommazahl_aus(q.get("rw"), "Reserve"), gruppe=None, budget_kupfer=None, aktiv=1)
        stand = versorgung.stand(con, konfig, jetzt, preise.markt, profil=p)
        fehler += stand["fehler"]
        for x in stand["items"]:
            if not x["schluessel"]:
                continue
            teile.append(dict(item=x["schluessel"], menge=x["mindest"] if bis == "mindest" else x["ziel"], art="vorrat", quelle="Vorlage %s" % v["name"], besitzer=c))
            info.setdefault(x["schluessel"], dict(name=x["name"], geprueft=x["geprueft"], herkunft=x["herkunft"], vorlage=(x["mindest"], x["ziel"], x["hoechst"])))
    for pid in _profile_aus(q):
        pr = vorlagen.profil(con, pid)
        if not pr or pr["geloescht"]:
            continue
        st = versorgung.stand(con, konfig, jetzt, preise.markt, profil=pid)
        for x in st["items"]:
            if x["schluessel"]:
                teile.append(dict(item=x["schluessel"], menge=x["mindest"] if bis == "mindest" else x["ziel"], art="vorrat", quelle="Profil %s" % pr["name"],
                                  besitzer=pr["besitzer"]))
                info.setdefault(x["schluessel"], dict(name=x["name"], geprueft=x["geprueft"], herkunft=x["herkunft"], vorlage=None))
    bekannt = {t["item"] for t in teile}
    ein = {}
    for z in eingaben["zeilen"]:
        ein[z["item"]] = z
        if z["item"] not in bekannt:
            teile.append(dict(item=z["item"], menge=z["soll"] or 0, art="zusatz", quelle="von Hand", besitzer=c))
            bekannt.add(z["item"])
    for name, soll in eingaben["neu"]:
        try:
            s, _ = raidkorb.finde_item(con, name)
        except ValueError as ex:
            fehler.append("%s: %s" % (name, ex))
            continue
        if s in ein:                                    # steht schon im Formular: die Menge kommt dazu
            ein[s]["soll"] = (ein[s]["soll"] or 0) + (soll or 0)
            ein[s]["an"] = True
            continue
        teile.append(dict(item=s, menge=soll or 1, art="zusatz", quelle="von Hand", besitzer=c))
    zus = listen.zusammenfuehren(teile)
    bestand = versorgung.bestand_erreichbar(con, set(zus), c)
    bedarf = _bedarf(con, konfig, jetzt)
    try:
        unterwegs = kaufbelege.unterwegs(con, jetzt, c)
    except Exception:
        unterwegs = {}
    zeilen = []
    for item, d in zus.items():
        i = info.get(item) or {}
        x = ein.get(item)
        soll = x["soll"] if x and x.get("soll") is not None else d["menge"]
        bd = bedarf.get(item) or {}
        res = (bd.get("exklusiv") or 0) + (bd.get("zusatz") or 0)
        hast = bestand.get(item, {}).get("menge", 0)
        unt = unterwegs.get(item, 0)
        frei = max(0, hast + unt - res)
        fehlt = max(0, soll - frei)
        limit = x["limit"] if x else None
        pr = preise(item)
        weg = x["weg"] if x and x.get("weg") in WEGE else _weg_aus_herkunft(i.get("herkunft"))
        w = kosten_nach_weg(con, konfig, jetzt, preise, weg, item, fehlt, limit, c)
        zeilen.append(dict(item=item, name=i.get("name") or pr["name"], soll=soll, hast=hast, reserviert=res, unterwegs=unt, frei=frei, fehlt=fehlt,
                           an=x["an"] if x else soll > 0, limit=limit, weg=weg, kosten=w["kosten"], rest=w["rest"], ohne=w["ohne"], wert=w["wert"], wk=w, preis=pr, teile=d["teile"], geprueft=i.get("geprueft", True), vorlage=i.get("vorlage"),
                           von_hand=any(t["quelle"] == "von Hand" for t in d["teile"]), bedarf=bd or None))
    gew = [z for z in zeilen if z["an"]]
    return dict(zeilen=zeilen, fehler=fehler, vorlage=v, besitzer=c, bis=bis, stand=stand, preise=preise,
                summe=sum(z["kosten"] for z in gew), ohne=sum(1 for z in gew if z["ohne"]), wert=sum(z["wert"] for z in gew))


def _vorschau_kopf(con, vs, q):
    teile = ["für %s" % _besitzer_wort(vs["besitzer"])]
    if vs["vorlage"]:
        teile.append("Vorlage %s" % _vorlage_wort(vs["vorlage"]))
    st = vs["stand"]
    if st:
        h = next((a for a in st["profile"] if a.get("haupt")), None)
        if h:
            teile.append("%s, %s je Woche" % (h["name"], _komma(h["einheiten_je_woche"])))
        g = st["allgemein"]
        teile.append("Reserve %s, Ziel %s" % (_wochen(g.get("mindest_wochen")), _wochen(g.get("ziel_wochen"))))
    pp = _profile_aus(q)
    if pp:
        namen = [r[0] for r in con.execute("SELECT name FROM profil WHERE id IN (%s) ORDER BY id" % ",".join("?" * len(pp)), pp)]
        teile.append("zusammengeführt mit %s" % ", ".join(namen))
    teile.append("auffüllen bis %s" % ("Mindest" if vs["bis"] == "mindest" else "Ziel"))
    return " · ".join(teile)


def _teile_text(z):
    zeilen = ["%s: %s – %s" % (t["quelle"], zahl(t["menge"]), t["zaehlt"]) for t in z["teile"]]
    if z["reserviert"]:
        zeilen.append("Für andere Listen fest zurückgelegt: %s (exklusiv, Produktion, Verkauf)." % zahl(z["reserviert"]))
    if z["unterwegs"]:
        zeilen.append("Gekauft, noch nicht im Bestand: %s (zählt wie Bestand)." % zahl(z["unterwegs"]))
    if z["bedarf"] and z["bedarf"].get("teile"):
        zeilen.append("Schon in Listen: " + "; ".join("%s %s" % (t["liste"], zahl(t["ziel"])) for t in z["bedarf"]["teile"]))
    return Html("<br>".join(e(x) for x in zeilen))


def _reiter_vorschau(con, konfig, jetzt, q, daten, token):
    ein = daten.get("eingaben") or {}
    if not q.get("v") and not _profile_aus(q) and not ein.get("zeilen") and not ein.get("neu"):
        return b.leer("Wähle unter „Profile“ eine Vorlage oder ein Profil für die Vorschau.") + "<p>%s</p>" % b.verweis("Profile", _href("profile"))
    vs = vorschau(con, konfig, jetzt, q, daten.get("eingaben"))
    t = ["<p>%s</p>" % b.verweis("Profile", _href("profile", c=q.get("c"))), "<h2>Vorschau%s</h2>" % (": " + e(q["name"]) if q.get("name") else ""),
         _leise(e(_vorschau_kopf(con, vs, q)))]
    if vs["fehler"]:
        t.append(_leise(b.info(Html("<br>".join(e(f) for f in vs["fehler"])), "Hinweise: %d" % len(vs["fehler"]))))
    alle_ungeprueft = bool(vs["zeilen"]) and not any(z["geprueft"] for z in vs["zeilen"])
    if (vs["vorlage"] and not vs["vorlage"]["geprueft"]) or alle_ungeprueft:
        t.append(_leise(b.beleg("ungeprüft") + " " + e(("Diese Vorlage ist" if vs["vorlage"] and not vs["vorlage"]["geprueft"] else "Keine Zeile ist")
                                                      + " im Spiel belegt: Wirkungen und Mengen sind Annahmen, keine gesicherte Empfehlung.")))
    zeilen = []
    for i, z in enumerate(vs["zeilen"]):
        p = z["preis"]
        weg = "<select name='weg_%d' aria-label='Kaufen oder herstellen'>%s</select>" % (i, "".join(_option(k, WEG_WORT[k], k == z["weg"]) for k in WEGE))
        name = b.item(konfig, z["item"], z["name"], p["qualitaet"], p["textur"])
        if not z["geprueft"] and not alle_ungeprueft:                   # nur die Abweichler tragen das Wort in der Zeile
            name = Html(name + " " + b.beleg("ungeprüft"))
        zeilen.append(b.zeile(Html("<input type='checkbox' class='an' name='an_%d' value='1'%s aria-label='Zeile übernehmen'><input type='hidden' name='it_%d' value='%s'>" % (
                                  i, " checked" if z["an"] else "", i, e(z["item"]))),
                              Html(name + b.info(_teile_text(z))),
                              (Html(_soll_feld("soll_%d" % i, z["soll"], p, z["frei"], None, "Soll", z["weg"], z["wk"])), z["soll"]), z["hast"], z["reserviert"] or None,
                              (Html("<span class='fehlt'>%s</span>" % zahl(z["fehlt"])), z["fehlt"]), _markt_zelle(p),
                              (Html(_gold_eingabe("lim_%d" % i, z["limit"], "Limit", "limit")), z["limit"]), _weg_kosten_zelle(z["wk"], z["weg"]),
                              Html(weg), leise=not z["an"]))
    spalten = [b.spalte("Mit", "aktion", "Abgewählte Zeilen kommen nicht in den Wagen und nicht ins Profil.", sortierbar=False), b.spalte("Item", "item"),
               b.spalte("Soll", "zahl", "Wie viel du haben willst. Herkunft der Zahl am Info-Zeichen des Items."),
               b.spalte("hast", "zahl", "Bestand, den der Charakter erreichen kann (eigene Orte; von anderen nur Handelbares)."),
               b.spalte("reserviert", "zahl", "Für andere Listen fest zurückgelegt (exklusiv, Produktion, Verkauf); gemeinsamer Vorrat zählt nicht doppelt."),
               b.spalte("fehlt", "zahl", "Soll minus freier Bestand; Gekauftes in der Post zählt wie Bestand."),
               b.spalte("Markt", "geld", "Billigster Preis je Stück: geprüftes Orderbuch, sonst Mindestpreis der Preisdatei. Das Wort sagt, wie sicher er ist."),
               b.spalte("Limit", "zahl", "Gold je Stück, höchstens. Leer: ohne Grenze."), b.spalte("Kosten", "geld", "Gold für die Fehlmenge nach Weg: Kaufen bis zum Limit, Herstellen nur "
                                                                                                    "die fehlenden Zutaten, Farmen und Beobachten kein Gold (Marktwert daneben)."),
               b.spalte("Kaufen/Herstellen", "aktion", sortierbar=False)]
    tab = b.tabelle(spalten, zeilen, titel="Einkaufswagen", stand=b.datenstand("Preisstand", vs["preise"].zeit, jetzt), sortierbar=True,
                    leer_text="Die Vorlage hat keine Zeilen. Ergänze unten Items.", kennung="vorschau", klasse="wagen")
    neu = "".join("<label>Item <input type='text' name='neu_%d' placeholder='englischer Name'></label><label>Soll <input type='number' name='neusoll_%d' min='1'>"
                  "</label>" % (j, j) for j in range(NEUE_ZEILEN))
    versteckt = {k: q.get(k) for k in ("c", "v", "a", "w", "rw", "bis", "kl", "be") if q.get(k)}
    versteckt.update({"pp_%d" % pid: "1" for pid in _profile_aus(q)})
    t.append("<form method='post' action='/profil_vorschau'>%s%s<p class='knoepfe'>Kosten der gewählten Zeilen: <span class='summe' data-summe='vorschau'>%s</span>%s</p>"
             "<h3>Items ergänzen</h3><div class='formzeile'>%s</div><h3>Speichern</h3><div class='formzeile'><label>Name <input type='text' name='name' maxlength='60' "
             "value='%s' placeholder='%s'></label><label>Frist (nur Wagen) <input type='text' name='f' value='%s' placeholder='JJJJ-MM-TT'></label></div>"
             "<div class='knoepfe'><button name='ziel' value='rechnen'>Neu rechnen</button><button name='ziel' value='wagen'>Als Einkaufswagen speichern</button>"
             "<button name='ziel' value='vorrat'>%s</button><button name='ziel' value='vorlage'>Als eigene Vorlage speichern</button>%s</div></form>" % (
                 _versteckt(token, n=len(vs["zeilen"]), **versteckt), tab, e(summe_text(vs["summe"], vs["ohne"], vs["wert"])),
                 "", neu, e(q.get("name") or ""),
                 e(vs["vorlage"]["name"] if vs["vorlage"] else "Name der Liste"), e(q.get("f") or ""),
                 "Als Profil mit Vorratsliste speichern" if vs["vorlage"] else "Als Vorratsliste speichern",
                 b.info("Wagen: kauft einmal die fehlende Menge der gewählten Zeilen. Profil: hält die Mengen dauerhaft als Vorrat (geänderte Mengen "
                        "werden eigene Zahlen, abgewählte Zeilen gelöscht). Eigene Vorlage: die gewählten Zeilen mit festen Mengen in vorlagen.toml. "
                        "Zeilen, die nur aus einem zusammengeführten Profil kommen, bleiben in ihrem Profil.")))
    return "".join(t)


def _eingaben(hole):
    """Die Zeilen der Vorschau aus dem Formular."""
    try:
        n = min(int(hole("n") or 0), 500)
    except ValueError:
        n = 0
    zeilen = []
    for i in range(n):
        item = hole("it_%d" % i)
        if not RE_ITEM.match(item):
            continue
        zeilen.append(dict(item=item, an=hole("an_%d" % i) == "1", soll=_ganz_aus(hole("soll_%d" % i), "Soll"),
                           limit=_kupfer_aus(hole("lim_%d" % i), "Limit"), weg=hole("weg_%d" % i) if hole("weg_%d" % i) in WEGE else None))
    neu = []
    for j in range(NEUE_ZEILEN):
        name = " ".join(hole("neu_%d" % j).split())[:80]
        if name:
            neu.append((name, _ganz_aus(hole("neusoll_%d" % j), "Soll") or 1))
    return dict(zeilen=zeilen, neu=neu)


def _wende_charakter_an(con, q, jetzt):
    """Klasse und Berufe aus dem Profilformular als Korrektur von Hand, wenn sie vom geltenden Wert abweichen."""
    from ..sammler import charaktere
    c = q.get("c") or "account"
    if c == "account" or not (q.get("kl") or q.get("be")):
        return
    char = next((x for x in charaktere.sicht(con) if x["schluessel"] == c), None)
    if char is None:
        return
    roh = con.execute("SELECT * FROM charakter WHERE schluessel=?", (c,)).fetchone()
    werte = {}
    if q.get("kl") and str(q["kl"]).lower() != str(char["klasse"] or "").lower():
        werte["klasse"] = q["kl"] if q["kl"].lower() in KLASSEN else None
    berufe = {}
    for name, (rang, max_) in _berufe_aus(q.get("be") or "").items():
        if char["berufe"].get(name) != (rang, max_):
            berufe[name] = (rang, max_)
    if werte or berufe:
        charaktere.setze_hand(con, c, jetzt, berufe=berufe, **dict({f: roh["hand_" + f] for f in charaktere.HAND}, **werte))


def _berufe_aus(text):
    aus = {}
    for m in RE_BERUF.finditer(str(text or "")):
        aus[" ".join(m.group(1).split())] = (int(m.group(2)), int(m.group(3)) if m.group(3) else None)
    return aus


def _speichere_vorschau(con, konfig, jetzt, q, eingaben, ziel):
    """Speichert die Vorschau (server-seitig neu gerechnet). Gibt (adresse, meldung) zurueck."""
    from ..auswertung import listen, vorlagen
    vs = vorschau(con, konfig, jetzt, q, eingaben)
    c = vs["besitzer"]
    gew = [z for z in vs["zeilen"] if z["an"]]
    name = " ".join(str(q.get("name") or "").split())[:60]
    v = vs["vorlage"]
    if ziel == "wagen":
        rows = [z for z in gew if z["fehlt"] > 0]
        if not rows:
            raise ValueError("Nichts zu kaufen: Alle gewählten Zeilen sind gedeckt")
        lid = listen.lege_liste_an(con, "wagen", name or "Einkauf %s" % time.strftime("%d.%m.", time.localtime(jetzt)), jetzt, besitzer=c, zweck="versorgung",
                                   frist=q.get("f") or None, herkunft="vorschau")
        for z in rows:
            listen.setze_zeile(con, lid, z["item"], jetzt, menge=z["fehlt"], kauflimit=z["limit"], weg=z["weg"], herkunft="vorschau")
        _wende_charakter_an(con, q, jetzt)
        return _href(l=lid), "Wagen mit %d Zeilen gespeichert." % len(rows)
    if ziel == "vorrat":
        if v is not None:
            pid = vorlagen.lege_profil_an(con, konfig, v["kennung"], jetzt, name=name or v["name"], besitzer=c, aktivitaet=q.get("a") or None,
                                          einheiten_je_woche=_kommazahl_aus(q.get("w"), "Abende je Woche"), reserve_wochen=_kommazahl_aus(q.get("rw"), "Reserve"))
            lid = con.execute("SELECT id FROM liste WHERE profil_id=? ORDER BY id LIMIT 1", (pid,)).fetchone()[0]
        else:
            if not name:
                raise ValueError("Die Vorratsliste braucht einen Namen")
            lid = listen.lege_liste_an(con, "vorrat", name, jetzt, besitzer=c, zweck="versorgung", herkunft="vorschau")
        n = 0
        for z in vs["zeilen"]:
            vor = z["vorlage"] if v is not None else None
            if vor is not None:
                if not z["an"]:
                    zid = listen.setze_zeile(con, lid, z["item"], jetzt)
                    listen.loesche_zeile(con, zid, jetzt)
                    continue
                felder = {}
                basis = vor[0] if vs["bis"] == "mindest" else vor[1]
                if z["soll"] != basis:
                    if vs["bis"] == "mindest":
                        felder["min"] = z["soll"]
                        if z["soll"] > vor[1]:
                            felder["ziel"] = z["soll"]
                    else:
                        felder["ziel"] = z["soll"]
                        if z["soll"] < vor[0]:
                            felder["min"] = z["soll"]
                    if z["soll"] > vor[2]:
                        felder["max"] = z["soll"]
                if z["limit"] is not None:
                    felder["kauflimit"] = z["limit"]
                if felder:
                    listen.setze_zeile(con, lid, z["item"], jetzt, **felder)
                n += 1
            elif z["an"] and (z["von_hand"] or v is None) and z["soll"] > 0:
                listen.setze_zeile(con, lid, z["item"], jetzt, min=z["soll"], ziel=z["soll"], kauflimit=z["limit"], weg=z["weg"], herkunft="vorschau")
                n += 1
        _wende_charakter_an(con, q, jetzt)
        return _href(l=lid), ("Profil mit Vorratsliste angelegt (%d Zeilen)." if v is not None else "Vorratsliste angelegt (%d Zeilen).") % n
    if ziel == "vorlage":
        from ..sammler import charaktere
        items = []
        for z in gew:
            if z["soll"] <= 0:
                continue
            vor = z["vorlage"]
            if vs["bis"] == "mindest":
                mindest = z["soll"]
                ziel_ = max(z["soll"], vor[1]) if vor else z["soll"]
            else:
                ziel_ = z["soll"]
                mindest = min(z["soll"], vor[0]) if vor else z["soll"]
            hoechst = max(ziel_, vor[2]) if vor else ziel_ * 2
            items.append(dict(name=z["name"], id=_nummer(z["item"]), mindest=mindest, ziel=ziel_, hoechst=hoechst,
                              herkunft={"herstellen": "herstellen", "farmen": "farmen"}.get(z["weg"], "ah")))
        st = vs["stand"]
        aktiv = [dict(kennung=a["kennung"], name=a["name"], rang=a["rang"], einheit=a["einheit"], einheiten_je_woche=a["einheiten_je_woche"])
                 for a in (st["profile"] if st else [])]
        char = next((x for x in charaktere.sicht(con) if x["schluessel"] == c), None)
        kennung = vorlagen.speichere_eigene(konfig, name, items, klasse=(q.get("kl") or (char["klasse"] if char else None) or (v["klasse"] if v else None)),
                                            rolle=v["rolle"] if v else None, allgemein=dict(st["allgemein"]) if st else None, aktivitaeten=aktiv or None)
        _wende_charakter_an(con, q, jetzt)
        return _href("profile", v=kennung, c=c if c != "account" else None), "Eigene Vorlage %s gespeichert (%d Zeilen)." % (kennung, len(items))
    raise ValueError("Unbekannte Aktion")


# ---------------------------------------------------------------------------
# Ziel: "Was brauche ich dafür?" (Stufe Z)
# ---------------------------------------------------------------------------

ZIEL_FELDER = ("was", "st", "za", "c", "zr", "sv", "name", "f", "be", "von", "bis", "vk")


def _ziel_q(q):
    """Die Angaben des Zielformulars geprueft: dict(was, stueck, art, besitzer, zauber, selbst[items])."""
    from ..auswertung import ziele
    try:
        stueck = int(str(q.get("st") or "1").strip())
    except ValueError:
        raise ValueError("Wie viele: bitte eine ganze Zahl")
    if not 1 <= stueck <= ziele.HOECHSTENS:
        raise ValueError("Wie viele: 1 bis %s" % zahl(ziele.HOECHSTENS))
    zr = str(q.get("zr") or "")
    skill = {}
    for f, wort in (("von", "Von"), ("bis", "Bis")):
        t = str(q.get(f) or "").strip()
        if t and not (t.isdigit() and 1 <= int(t) <= _berufleveln.HOECHSTER_SKILL):
            raise ValueError("%s: bitte ein Skill von 1 bis %d" % (wort, _berufleveln.HOECHSTER_SKILL))
        skill[f] = int(t) if t else None
    return dict(was=" ".join(str(q.get("was") or "").split())[:80], stueck=stueck, art=q.get("za") if q.get("za") in ziele.ARTEN else "herstellen",
                besitzer=q.get("c") or "account", zauber=int(zr) if zr.isdigit() else None,
                selbst=sorted({s for s in str(q.get("sv") or "").split(",") if RE_ITEM.match(s)}),
                beruf=str(q.get("be") or "")[:40], von=skill["von"], bis=skill["bis"], verkaufen=str(q.get("vk") or "") == "1")


def _ziel_href(zq, **anders):
    w = dict(was=zq["was"], st=zq["stueck"], za=zq["art"], c=zq["besitzer"] if zq["besitzer"] != "account" else None, zr=zq["zauber"],
             sv=",".join(zq["selbst"]) or None)
    w.update(anders)
    return _href("ziel", **w)


def _ziel_form(con, zq, rr):
    from ..auswertung import ziele
    from ..sammler import charaktere
    felder = ["<input type='hidden' name='r' value='ziel'>",
              "<label>Was? <input type='text' name='was' value='%s' maxlength='80' placeholder='zum Beispiel Flask of the Titans'></label>" % e(zq["was"]),
              "<label>Wie viele? <input type='number' name='st' min='1' max='%d' value='%d'></label>" % (ziele.HOECHSTENS, zq["stueck"]),
              "<label>Ziel <select name='za'>%s</select></label>" % "".join(_option(k, w, k == zq["art"]) for k, w in ziele.ART_WORT.items()),
              "<label>Für <select name='c'>%s</select></label>" % (_option("account", "Account (alle)", zq["besitzer"] == "account") + "".join(
                  _option(c["schluessel"], c["schluessel"], c["schluessel"] == zq["besitzer"]) for c in charaktere.sicht(con)))]
    if len(rr) > 1:
        felder.append("<label>Rezept <select name='zr'>%s</select></label>" % "".join(
            _option(r["zauber"], "%s (%s)%s" % (r["name"], _beruf_wort(r["beruf"]), "" if r["bekannt"] else ", nicht gelernt"), r["zauber"] == zq["zauber"]) for r in rr))
    if zq["selbst"]:
        felder.append("<input type='hidden' name='sv' value='%s'>" % e(",".join(zq["selbst"])))
    return "<form method='get' action='/listen'><div class='formzeile'>%s<button>Rechnen</button></div></form>" % "".join(felder)


def _ziel_kacheln(erg):
    f = erg["fertig"]
    n = sum(1 for w in erg["wagen"] if w["fehlt"])
    k = [("Zutaten kaufen", e(geld(erg["zukauf"])), "%d Zutat%s%s" % (n, "" if n == 1 else "en", (" · %d ohne Angebot" % erg["ohne_angebot"]) if erg["ohne_angebot"] else ""),
          "gelb" if erg["ohne_angebot"] else None),
         ("Eigene Zutaten", e(geld(erg["alternativ"])), "so viel brächten sie direkt verkauft"),
         ("Fertig kaufen", e(geld(f["kupfer"])) if f["menge"] else "–", "%s%s" % (f["wort"], (" · %s fehlen" % zahl(f["rest"])) if f["rest"] and f["menge"] else ""),
          "gruen" if erg["fertig_billiger"] else None)]
    v = erg.get("verkauf")
    if v and v["netto"] is not None:
        k.append(("Erlös erwartet", e(geld(v["netto"])), "nach Provision und verlorenen Gebühren"))
        if v["gewinn"] is not None:
            k.append(("Potenzial", e(geld(v["gewinn"])), "erwartet; Schwelle %s je Stück" % geld(v["schwelle"], "kurz"), "gruen" if v["gewinn"] > 0 else "rot"))
    return kacheln([tuple(x for x in t if x is not None) for t in k])


def _ziel_verkauf(erg):
    """Der Verkaufsplan als kurze Liste; Geschaetztes ist so gekennzeichnet."""
    v = erg.get("verkauf")
    if not v or v["netto"] is None:
        return ""
    g = b.beleg("geschätzt", "; ".join(v["geschaetzt"])) if v["geschaetzt"] else ""
    eigen = v["eigen"]
    return "<h3>Verkaufsplan</h3>" + (_dl([
        ("Üblicher Preis", "%s je Stück (Spanne netto %s bis %s für alle)" % (geld(v["preis"]), geld(v["spanne"][0]), geld(v["spanne"][1]))),
        ("Einstellgebühr", "%s für 24 Stunden; erwartet verloren %s" % (geld(v["gebuehr"], "genau"), geld(v["verloren"]))),
        ("Je Einstellung", Html("%s %s" % (e(zahl(v["je_einstellung"])) if v["je_einstellung"] else "unbekannt", g))),
        ("Absatz", Html("%s %s" % (e(("etwa %s je Tag, %d Tag%s für alle" % (_komma(round(v["je_tag"], 1)), v["tage"], "" if v["tage"] == 1 else "e"))
                                     if v["je_tag"] else "unbekannt"), g))),
        ("Selbst verkauft", ("%s Stück, %s je Woche, Median %s" % (zahl(eigen["stueck"]), _komma(round(eigen["je_woche"], 1)), geld(eigen["median_preis"])))
         if eigen["stueck"] else "noch nie"),
        ("Gewinnschwelle", ("%s je Stück" % geld(v["schwelle"])) if v["schwelle"] else "unbekannt, Kosten unvollständig")]) or "")


def _ziel_ergebnis(con, konfig, jetzt, zq, erg, ein, token):
    from ..auswertung import ziele
    r = erg["rezept"]
    preise = Preise(con, konfig, jetzt)
    t = ["<h2>%s× %s</h2>" % (zahl(erg["stueck"]), b.item(konfig, erg["produkt"], erg["name"], markt=preise.markt))]
    if r:
        kopf = ["Rezept %s (%s%s)" % (r["name"], _beruf_wort(r["beruf"]), (", Ausbeute %d" % r["ausbeute"]) if r["ausbeute"] > 1 else ""),
                "%s Herstellung%s" % (zahl(erg["herstellungen"]), "" if erg["herstellungen"] == 1 else "en"),
                ("kann: %s" % ", ".join(r["kann"])) if r["kann"] else ("ein eigener Charakter kann es" if r["bekannt"] else "kein eigener Charakter kann es")]
        t.append(_leise(e(" · ".join(kopf))))
    for i, h in enumerate(erg["hinweise"]):
        wichtig = (i == 0 and r is not None and not r["bekannt"]) or r is None or "billiger" in h or "nichts übrig" in h
        t.append("<p class='banner'>%s</p>" % e(h) if wichtig else _leise(e(h)))
    if r is None:
        return "".join(t) + "<p>%s</p>" % b.verweis("Als Wunsch beobachten", _ziel_href(zq, za="wunsch"))
    t.append(_ziel_kacheln(erg))
    selbst = [x for x in erg["teile"] if x["weg"] == "herstellen"]
    if selbst:
        t.append(_leise("Selbst hergestellt: " + "; ".join("%s %s (%s) %s" % (
            e(zahl(x["fehlt"])), e(x["name"]), e(x["herstellbar"]["name"]),
            "<a href='%s'>doch kaufen</a>" % e(_ziel_href(zq, sv=",".join(s for s in zq["selbst"] if s != x["item"]) or None))) for x in selbst)))
    teile_je = {}
    for x in erg["teile"]:
        teile_je.setdefault(x["item"], x)
    ein = {z["item"]: z for z in (ein or {}).get("zeilen") or []}
    zeilen, summe = [], 0
    for i, w in enumerate(erg["wagen"]):
        p = preise(w["item"])
        x = ein.get(w["item"])
        soll = x["soll"] if x and x.get("soll") is not None else w["bedarf"]
        fehlt = max(0, soll - w["eigen"])
        an = x["an"] if x else fehlt > 0
        limit = x["limit"] if x else None
        weg = x["weg"] if x and x.get("weg") in WEGE else "kaufen"
        k, rest = kosten(fehlt, p, limit)
        summe += k if an else 0
        h = teile_je[w["item"]]["herstellbar"]
        name = b.item(konfig, w["item"], w["name"], p["qualitaet"], p["textur"])
        if h and teile_je[w["item"]]["ebene"] < ziele.TIEFE:
            name = Html(name + " <a class='klein' href='%s' title='%s'>selbst herstellen</a>" % (
                e(_ziel_href(zq, sv=",".join(sorted(set(zq["selbst"]) | {w["item"]})))), e("Rezept %s" % h["name"])))
        zeilen.append(b.zeile(Html("<input type='checkbox' class='an' name='an_%d' value='1'%s aria-label='Zeile übernehmen'><input type='hidden' name='it_%d' value='%s'>" % (
                                  i, " checked" if an else "", i, e(w["item"]))), Html(name),
                              (Html(_soll_feld("soll_%d" % i, soll, p, w["eigen"], None, "Bedarf")), soll), w["eigen"],
                              (Html("<span class='fehlt'>%s</span>" % zahl(fehlt)), fehlt), _markt_zelle(p),
                              (Html(_gold_eingabe("lim_%d" % i, limit, "Limit", "limit")), limit), _kosten_zelle(k, rest),
                              Html("<select name='weg_%d' aria-label='Weg'>%s</select>" % (i, "".join(_option(kk, WEG_WORT[kk], kk == weg) for kk in WEGE))),
                              leise=not an))
    spalten = [b.spalte("Mit", "aktion", "Abgewählte Zeilen kommen nicht in den Wagen.", sortierbar=False), b.spalte("Zutat", "item"),
               b.spalte("Bedarf", "zahl", "So viel braucht das Ziel insgesamt."),
               b.spalte("frei", "zahl", "Davon liegt frei im Lager: erreichbar für den gewählten Charakter, ohne was andere Listen (Vorrat, Wagen) zurücklegen."),
               b.spalte("fehlt", "zahl", "Bedarf minus frei; nur das kommt in den Wagen."),
               b.spalte("Markt", "geld", "Billigster Preis je Stück: geprüftes Orderbuch, sonst Mindestpreis der Preisdatei."),
               b.spalte("Limit", "zahl", "Gold je Stück, höchstens. Leer: ohne Grenze."), b.spalte("Kosten", "geld", "Was die Fehlmenge kostet, nur bis zum Limit."),
               b.spalte("Weg", "aktion", sortierbar=False)]
    tab = b.tabelle(spalten, zeilen, titel="Zutaten", stand=b.datenstand("Preisstand", preise.zeit, jetzt), sortierbar=True,
                    leer_text="Das Rezept hat keine bekannten Zutaten.", kennung="ziel", klasse="wagen")
    versteckt = {k: v for k, v in (("was", zq["was"]), ("st", zq["stueck"]), ("za", zq["art"]), ("c", zq["besitzer"]), ("zr", zq["zauber"]),
                                    ("sv", ",".join(zq["selbst"]) or None)) if v is not None}
    t.append("<form method='post' action='/profil_vorschau'>%s%s<p class='knoepfe'>Kosten der gewählten Zeilen: <span class='summe' data-summe='ziel'>%s</span></p>"
             "<div class='formzeile'><label>Name <input type='text' name='name' maxlength='60' placeholder='%s'></label>"
             "<label>Frist <input type='text' name='f' placeholder='JJJJ-MM-TT'></label></div>"
             "<div class='knoepfe'><button name='ziel' value='rechnen'>Neu rechnen</button><button name='ziel' value='wagen'>Als Wagen speichern</button>%s</div></form>" % (
                 _versteckt(token, n=len(erg["wagen"]), zg="1", **versteckt), tab, e(geld(summe)),
                 e("%s %d× %s" % ("Verkaufen" if erg["art"] == "verkaufen" else "Herstellen", erg["stueck"], erg["name"])),
                 b.info("Ein Wagen mit Zweck Produktion: einmal kaufen, was fehlt. Er kommt zum Vorrat dazu, statt ihn aufzufüllen; "
                        "der eigene Bestand, der hier schon verplant ist, steht nicht im Wagen." +
                        (" Das Produkt bekommt eine Zeile ohne Menge mit dem Verkaufsplan als Notiz." if erg["art"] == "verkaufen" else ""))))
    t.append(_ziel_verkauf(erg))
    return "".join(t)


def _reiter_ziel(con, konfig, jetzt, q, daten, token):
    from ..auswertung import raidkorb, ziele
    t = [_leise(e("Ein Ziel eingeben, das Programm rechnet, was dafür fehlt."))]
    try:
        zq = _ziel_q(q)
    except ValueError as ex:
        zq = dict(was=str(q.get("was") or "")[:80], stueck=1, art="herstellen", besitzer="account", zauber=None, selbst=[], beruf="", von=None, bis=None,
                  verkaufen=False)
        if q.get("za") == "beruf":
            zq.update(art="beruf", beruf=str(q.get("be") or "")[:40], besitzer=q.get("c") or "account")
            return "".join(t) + _beruf_form(con, zq) + b.leer(str(ex))
        return "".join(t) + _ziel_form(con, zq, []) + b.leer(str(ex))
    if zq["art"] == "beruf":
        return "".join(t) + _reiter_beruf(con, konfig, jetzt, zq, daten, token)
    if zq["art"] == "klasse":
        return "".join(t) + _ziel_form(con, zq, []) + "<p>%s</p><p>%s</p>" % (
            e("Eine Klasse für %d Raids ist ein Profil aus einer Vorlage: Charakter, Vorlage und Abende je Woche wählen; die Reserve in Wochen "
              "bestimmt, wie viele Abende der Vorrat reicht." % zq["stueck"]), b.verweis("Profil anlegen", _href("profile", c=zq["besitzer"] if zq["besitzer"] != "account" else None)))
    if not zq["was"]:
        return "".join(t) + _ziel_form(con, zq, []) + b.leer("Was soll es sein? Zum Beispiel 20 Flask of the Titans herstellen oder 50 Buff-Foods verkaufen.")
    try:
        s, name = raidkorb.finde_item(con, zq["was"])
    except ValueError as ex:
        return "".join(t) + _ziel_form(con, zq, []) + b.leer(str(ex))
    if zq["art"] in ("vorrat", "wunsch"):
        return "".join(t) + _ziel_form(con, zq, []) + _leise(e({"vorrat": "Vorrat halten ist eine Zeile einer Vorratsliste: Mindest = die Menge.",
                                                                "wunsch": "Ein Wunsch beobachtet nur; die Preisgrenze ist der Zielpreis."}[zq["art"]])) + \
            _reiter_plus(con, konfig, jetzt, dict(s=s, n=str(zq["stueck"]), art=zq["art"]), daten, token)
    rr = ziele.rezepte(con, s)
    t.append(_ziel_form(con, zq, rr))
    erg = ziele.rechne(con, konfig, Preise(con, konfig, jetzt).markt, zq["art"], s, zq["stueck"], jetzt, zauber=zq["zauber"], selbst=zq["selbst"],
                       besitzer=zq["besitzer"])
    t.append(_ziel_ergebnis(con, konfig, jetzt, zq, erg, daten.get("ziel_eingaben"), token))
    return "".join(t)


def _speichere_ziel(con, konfig, jetzt, q, eingaben):
    """Speichert das Ziel als Wagen (Zweck Produktion), server-seitig neu gerechnet. Gibt (adresse, meldung) zurueck."""
    from ..auswertung import lager, raidkorb, ziele
    zq = _ziel_q(q)
    if zq["art"] == "beruf":
        return _speichere_beruf(con, konfig, jetzt, zq, eingaben, q)
    if zq["art"] not in ("herstellen", "verkaufen"):
        raise ValueError("Speichern geht nur beim Herstellen und Verkaufen")
    s, _ = raidkorb.finde_item(con, zq["was"])
    erg = ziele.rechne(con, konfig, lager.Markt(con, konfig), zq["art"], s, zq["stueck"], jetzt, zauber=zq["zauber"], selbst=zq["selbst"], besitzer=zq["besitzer"])
    if erg["rezept"] is None:
        raise ValueError("Für dieses Item kennt das Programm kein Rezept")
    ein = {z["item"]: z for z in eingaben["zeilen"]}
    zeilen = []
    for w in erg["wagen"]:
        x = ein.get(w["item"])
        if x is not None and not x["an"]:
            continue
        soll = x["soll"] if x and x.get("soll") is not None else w["bedarf"]
        zeilen.append(dict(item=w["item"], menge=max(0, soll - w["eigen"]), aus_lager=min(w["eigen"], max(0, soll)), kauflimit=x["limit"] if x else None,
                           weg=x["weg"] if x and x.get("weg") else "kaufen"))
    frist = str(q.get("f") or "").strip() or None
    lid = ziele.speichere(con, erg, zeilen, jetzt, name=q.get("name"), frist=frist)
    n = sum(1 for z in zeilen if z["menge"] > 0)
    return _href(l=lid), "Wagen mit %d Zeile%s gespeichert (Zweck Produktion: kommt zum Vorrat dazu)." % (n, "" if n == 1 else "n")


# ---------------------------------------------------------------------------
# Ziel "Beruf leveln" (auswertung\berufleveln.py)
# ---------------------------------------------------------------------------

LERN_WORT = {"bekannt": "kann er", "lehrer": "Lehrer", "haendler": "Händler", "ah": "im AH kaufen"}
HERKUNFT_KURZ = {"beute": "Beute", "quest": "Quest", "fund": "Fund", "unbekannt": "Herkunft unbekannt", "haendler": "Händler mit Ruf",
                 "lehrer": "Lehrer", "automatisch": "automatisch"}


def _beruf_angaben(con, zq):
    """Ergaenzt fehlende Angaben: Charakter (der mit dem hoechsten Rang im Beruf), von (sein Rang), bis (sein Maximum, sonst von + 75).
    Gibt (beruf, charakter, von, bis) zurueck; ValueError bei unpassenden Angaben."""
    bl = _berufleveln
    kennungen = [k for k, _ in bl.berufe(con)]
    beruf = next((k for k in kennungen if bl.norm(k) == bl.norm(zq["beruf"])), None)
    if beruf is None:
        raise ValueError("Welcher Beruf? Bitte einen aus der Liste wählen")
    c = zq["besitzer"] if zq["besitzer"] not in (None, "", "account") else None
    if c is None:
        mit = bl.mit_beruf(con, beruf)
        c = mit[0] if mit else None
    rang, hoechst = bl.charakter_skill(con, c, beruf) if c else (None, None)
    von = zq["von"] if zq["von"] is not None else (rang or 1)
    bis = zq["bis"] if zq["bis"] is not None else (hoechst if hoechst and hoechst > von else min(bl.HOECHSTER_SKILL, von + 75))
    if bis <= von:
        raise ValueError("Bis muss über Von liegen (%d)" % von)
    return beruf, c, von, bis


def _beruf_form(con, zq, angaben=None):
    from ..auswertung import ziele
    from ..sammler import charaktere
    bl = _berufleveln
    beruf, c, von, bis = angaben or (zq["beruf"], zq["besitzer"], zq["von"], zq["bis"])
    cc = charaktere.sicht(con)
    felder = ["<input type='hidden' name='r' value='ziel'>",
              "<label>Ziel <select name='za'>%s</select></label>" % "".join(_option(k, w, k == "beruf") for k, w in ziele.ART_WORT.items()),
              "<label>Beruf <select name='be'>%s</select></label>" % "".join(
                  _option(k, bl.beruf_wort(k), bl.norm(k) == bl.norm(beruf)) for k, _ in bl.berufe(con)),
              "<label>Von <input type='number' name='von' min='1' max='%d' value='%s'></label>" % (bl.HOECHSTER_SKILL, "" if von is None else int(von)),
              "<label>Bis <input type='number' name='bis' min='2' max='%d' value='%s'></label>" % (bl.HOECHSTER_SKILL, "" if bis is None else int(bis)),
              "<label>Charakter <select name='c'>%s</select></label>" % ("".join(_option(x["schluessel"], x["schluessel"], x["schluessel"] == c) for x in cc)
                                                                          or _option("account", "kein Charakter bekannt", True)),
              "<label><input type='checkbox' name='vk' value='1'%s> Produkte verkaufen</label>" % (" checked" if zq["verkaufen"] else "")]
    return "<form method='get' action='/listen'><div class='formzeile'>%s<button>Rechnen</button></div></form>" % "".join(felder)


def _prozent(p):
    return "%d %%" % int(round(p * 100))


def _beruf_schritte(konfig, erg, preise, jetzt):
    """Der Weg in Stufen als Tabelle (Skill, Rezept, Herstellungen, Farbe, Chance, je Punkt, Lernen)."""
    bl = _berufleveln
    zeilen = []
    for st in erg["schritte"]:
        r = st["rezept"]
        hz = st["herstellungen"]
        lern = LERN_WORT.get(r["weg"], r["weg"])
        if r["weg"] in ("lehrer", "haendler", "ah") and r["fix"]:
            lern += " " + geld(r["fix"])
        lern_info = ("ab Skill %d" % r["orange"]) + (("; " + r["lern_hinweis"]) if r["lern_hinweis"] else "")
        chance = _prozent(st["chance_von"]) if abs(st["chance_von"] - st["chance_bis"]) < 0.005 else "%s → %s" % (_prozent(st["chance_von"]), _prozent(st["chance_bis"]))
        zeilen.append(b.zeile("%d–%d" % (st["von"], st["bis"]),
                              Html(b.item(konfig, r["produkt"], r["name"], markt=preise.markt)) if r["produkt"] else r["name"],
                              (Html("<span title='%s'>~%s</span>" % (e("%s bis %s" % (zahl(hz["gut"]), zahl(hz["schlecht"]))), zahl(hz["erwartet"]))), hz["erwartet"]),
                              (" → ".join(st["farben"]), st["von"]), (chance, st["chance_von"]), st["je_punkt"],
                              Html("%s %s" % (e(lern), b.info(lern_info))) if r["weg"] != "bekannt" else lern))
    spalten = [b.spalte("Skill", "text", "Von Skill bis Skill (der zweite Wert ist erreicht)."), b.spalte("Rezept", "item"),
               b.spalte("Herstellungen", "zahl", "Erwartet; die Spanne steht am Mauszeiger."),
               b.spalte("Farbe", "zustand", bl.FARBE_INFO), b.spalte("Chance", "zahl", bl.FORMEL),
               b.spalte("je Punkt", "geld", "Erwartete Kosten je Skillpunkt: Zutaten je Herstellung durch die Chance" +
                        (", minus Erlös des Produkts." if erg["verkaufen"] else ".")),
               b.spalte("Lernen", "zustand", "Ob der Charakter das Rezept kann oder wo er es bekommt.")]
    return b.tabelle(spalten, zeilen, titel="Schritte", stand=b.datenstand("Preisstand", preise.zeit, jetzt), kennung="beruf")


def _beruf_alternativen(erg):
    return _leise(e("Billiger wären, aber nicht zu kaufen: " + "; ".join("%s (%s, ab %d)" % (
        a["name"], (a["hinweis"] if (a["hinweis"] or "").startswith("Ruf") else HERKUNFT_KURZ.get(a["herkunft"], a["herkunft"])), a["ab"])
        for a in erg["alternativen"]) + "."))


def _beruf_ergebnis(con, konfig, jetzt, zq, erg, ein, token):
    bl = _berufleveln
    preise = Preise(con, konfig, jetzt)
    wort = bl.beruf_wort(erg["beruf"])
    t = ["<h2>%s %d → %d</h2>" % (e(wort), erg["von"], erg["bis"]),
         _leise(e("für %s · Produkte verkaufen: %s · %s" % (_besitzer_wort(erg["charakter"]), "ja" if erg["verkaufen"] else "nein", bl.FARBE_INFO)) + b.info(
             bl.FORMEL + " Gut: jede Herstellung bringt einen Punkt. Schlecht: etwa jeder zwanzigste Durchgang braucht noch mehr."))]
    for h in erg["hinweise"]:
        t.append("<p class='banner'>%s</p>" % e(h) if ("kein erreichbares" in h or "keine Rezepte" in h) else _leise(e(h)))
    if not erg["schritte"]:
        return "".join(t)
    k, n = erg["kosten"], erg["herstellungen"]
    neu = len(erg["lernen"])
    nz = sum(1 for w in erg["wagen"] if w["fehlt"])
    kz = [("Kosten erwartet", e(geld(k["erwartet"])), "Spanne %s bis %s" % (geld(k["gut"], "kurz"), geld(k["schlecht"], "kurz")), "gelb" if erg["ohne_angebot"] else None),
          ("Herstellungen", e("etwa %s" % zahl(n["erwartet"])), "%s bis %s, je nach Glück" % (zahl(n["gut"]), zahl(n["schlecht"]))),
          ("Zutaten kaufen", e(geld(erg["zukauf"])), "%d Zutat%s%s" % (nz, "" if nz == 1 else "en", (" · %d ohne Angebot" % erg["ohne_angebot"]) if erg["ohne_angebot"] else "")),
          ("Rezepte lernen", e(geld(erg["lernkosten"] + erg["rezepte_ah"])), ("%d neu; die aus dem AH stehen bei den Zutaten" % neu) if neu else "alle schon gelernt")]
    if erg["verkaufen"]:
        kz.append(("Erlös Produkte", e(geld(erg["erloes"])), "vorsichtig geschätzt, schon abgezogen"))
    else:
        kz.append(("Eigene Zutaten", e(geld(erg["eigen_wert"])), "so viel brächten sie direkt verkauft"))
    t.append(kacheln([tuple(x for x in z if x is not None) for z in kz]))
    t.append(_beruf_schritte(konfig, erg, preise, jetzt))
    if erg["alternativen"]:
        t.append(_beruf_alternativen(erg))
    # Zutaten als bearbeitbarer Wagen (wie beim Herstellen)
    ein = {z["item"]: z for z in (ein or {}).get("zeilen") or []}
    zeilen, summe = [], 0
    for i, w in enumerate(erg["wagen"]):
        p = preise(w["item"])
        x = ein.get(w["item"])
        soll = x["soll"] if x and x.get("soll") is not None else w["bedarf"]
        fehlt = max(0, soll - w["eigen"])
        an = x["an"] if x else fehlt > 0
        limit = x["limit"] if x else None
        weg = x["weg"] if x and x.get("weg") in WEGE else "kaufen"
        kk, rest = kosten(fehlt, p, limit)
        summe += kk if an else 0
        name = b.item(konfig, w["item"], w["name"], p["qualitaet"], p["textur"])
        if w["rezept"]:
            name = Html(name + " <span class='klein leise'>Rezept</span>")
        zeilen.append(b.zeile(Html("<input type='checkbox' class='an' name='an_%d' value='1'%s aria-label='Zeile übernehmen'><input type='hidden' name='it_%d' value='%s'>" % (
                                  i, " checked" if an else "", i, e(w["item"]))), Html(name),
                              (Html(_soll_feld("soll_%d" % i, soll, p, w["eigen"], None, "Bedarf")), soll), w["eigen"],
                              (Html("<span class='fehlt'>%s</span>" % zahl(fehlt)), fehlt), _markt_zelle(p),
                              (Html(_gold_eingabe("lim_%d" % i, limit, "Limit", "limit")), limit), _kosten_zelle(kk, rest),
                              Html("<select name='weg_%d' aria-label='Weg'>%s</select>" % (i, "".join(_option(kw, WEG_WORT[kw], kw == weg) for kw in WEGE))),
                              leise=not an))
    spalten = [b.spalte("Mit", "aktion", "Abgewählte Zeilen kommen nicht in den Wagen.", sortierbar=False), b.spalte("Zutat", "item"),
               b.spalte("Bedarf", "zahl", "So viel braucht der erwartete Weg insgesamt."),
               b.spalte("frei", "zahl", "Davon liegt frei im Lager: erreichbar für den Charakter, ohne was andere Listen (Vorrat, Wagen) zurücklegen."),
               b.spalte("fehlt", "zahl", "Bedarf minus frei; nur das kommt in den Wagen."),
               b.spalte("Markt", "geld", "Billigster Preis je Stück: geprüftes Orderbuch, sonst Mindestpreis der Preisdatei."),
               b.spalte("Limit", "zahl", "Gold je Stück, höchstens. Leer: ohne Grenze."), b.spalte("Kosten", "geld", "Was die Fehlmenge kostet, nur bis zum Limit."),
               b.spalte("Weg", "aktion", sortierbar=False)]
    tab = b.tabelle(spalten, zeilen, titel="Zutaten", sortierbar=True, leer_text="Keine Zutaten nötig.", kennung="ziel", klasse="wagen")
    versteckt = {k2: v for k2, v in (("za", "beruf"), ("be", erg["beruf"]), ("von", erg["von"]), ("bis", erg["bis"]), ("c", erg["charakter"]),
                                     ("vk", "1" if erg["verkaufen"] else None)) if v is not None}
    t.append("<form method='post' action='/profil_vorschau'>%s%s<p class='knoepfe'>Kosten der gewählten Zeilen: <span class='summe' data-summe='ziel'>%s</span></p>"
             "<div class='formzeile'><label>Name <input type='text' name='name' maxlength='60' placeholder='%s'></label>"
             "<label>Frist <input type='text' name='f' placeholder='JJJJ-MM-TT'></label></div>"
             "<div class='knoepfe'><button name='ziel' value='rechnen'>Neu rechnen</button><button name='ziel' value='wagen'>Als Wagen speichern</button>%s</div></form>" % (
                 _versteckt(token, n=len(erg["wagen"]), zg="1", **versteckt), tab, e(geld(summe)), e("%s %d–%d" % (wort, erg["von"], erg["bis"])),
                 b.info("Ein Wagen mit Zweck Beruf (Budget-Topf Berufe): einmal kaufen, was fehlt; kein Vorrat, er wird nach dem Kauf erledigt. "
                        "Gerechnet ist der erwartete Fall; der eigene Bestand, der hier verplant ist, wird zurückgelegt.")))
    return "".join(t)


def _reiter_beruf(con, konfig, jetzt, zq, daten, token):
    bl = _berufleveln
    if not bl.berufe(con):
        return _beruf_form(con, zq) + b.leer("Noch keine Rezeptdaten: Die Rezeptdatei von FojjiCore wird beim Start des Sammlers gelesen.")
    if not zq["beruf"]:
        return _beruf_form(con, zq) + b.leer("Welcher Beruf, von welchem Skill bis zu welchem? Zum Beispiel Alchemie 150 bis 300.")
    try:
        angaben = _beruf_angaben(con, zq)
    except ValueError as ex:
        return _beruf_form(con, zq) + b.leer(str(ex))
    beruf, c, von, bis = angaben
    erg = bl.rechne(con, konfig, Preise(con, konfig, jetzt).markt, beruf, von, bis, c, jetzt, verkaufen=zq["verkaufen"])
    return _beruf_form(con, zq, angaben) + _beruf_ergebnis(con, konfig, jetzt, zq, erg, daten.get("ziel_eingaben"), token)


def _speichere_beruf(con, konfig, jetzt, zq, eingaben, q):
    """Speichert den Zutatenbedarf als Wagen mit Zweck Beruf, server-seitig neu gerechnet. Gibt (adresse, meldung) zurueck."""
    from ..auswertung import lager
    bl = _berufleveln
    beruf, c, von, bis = _beruf_angaben(con, zq)
    erg = bl.rechne(con, konfig, lager.Markt(con, konfig), beruf, von, bis, c, jetzt, verkaufen=zq["verkaufen"])
    ein = {z["item"]: z for z in eingaben["zeilen"]}
    zeilen = []
    for w in erg["wagen"]:
        x = ein.get(w["item"])
        if x is not None and not x["an"]:
            continue
        soll = x["soll"] if x and x.get("soll") is not None else w["bedarf"]
        zeilen.append(dict(item=w["item"], menge=max(0, soll - w["eigen"]), aus_lager=min(w["eigen"], max(0, soll)), kauflimit=x["limit"] if x else None,
                           weg=x["weg"] if x and x.get("weg") else "kaufen"))
    lid = bl.speichere(con, erg, zeilen, jetzt, name=q.get("name"), frist=str(q.get("f") or "").strip() or None)
    n = sum(1 for z in zeilen if z["menge"] > 0)
    return _href(l=lid), "Wagen mit %d Zeile%s gespeichert (Zweck Beruf: einmal kaufen, Budget-Topf Berufe)." % (n, "" if n == 1 else "n")


# ---------------------------------------------------------------------------
# Listen-Vorlage "Für Beruf leveln einkaufen" (S4 mit Robs Klarstellung zu S20/S21; Reiter beruf)
# ---------------------------------------------------------------------------

BV_FELDER = ("bc", "zl", "gb", "name", "f")
BV_ZIEL_WORT = {"300": "bis 300", "plus100": "+100 Skill", "rang": "bis zum nächsten Lehrer-Rang", "gold": "für ein Gold-Budget"}


def _bv_wahl(con):
    """Charakter und Beruf, die sich leveln lassen: [(wert 'schluessel|kennung', text, schluessel, kennung, rang, max)]. Nur Berufe,
    die der Charakter hat und zu denen es Rezepte gibt."""
    from ..sammler import charaktere
    bl = _berufleveln
    kennungen = [k for k, _ in bl.berufe(con)]
    aus = []
    for c in charaktere.sicht(con):
        for name, (rang, hoechst) in sorted(c["berufe"].items()):
            k = next((x for x in kennungen if bl.norm(x) == bl.norm(name)), None)
            if k is None:
                continue
            text = "%s · %s %s%s" % (_besitzer_wort(c["schluessel"]), bl.beruf_wort(k), rang if rang is not None else "?",
                                     ("/%s" % hoechst) if hoechst else "")
            aus.append(("%s|%s" % (c["schluessel"], k), text, c["schluessel"], k, rang, hoechst))
    return aus


def _bv_q(con, q):
    """Die Angaben der Vorlage geprueft: dict(wahl (Eintrag aus _bv_wahl oder None), ziel, budget (Kupfer oder None), name, frist)."""
    wahl = next((w for w in _bv_wahl(con) if w[0] == q.get("bc")), None)
    ziel = q.get("zl") if q.get("zl") in _berufleveln.ZIELE else "300"
    budget = None
    if ziel == "gold":
        budget = _kupfer_aus(q.get("gb"), "Gold-Budget")
        if not budget:
            raise ValueError("Gold-Budget: wie viel Gold willst du ausgeben? Zum Beispiel 100g")
    return dict(wahl=wahl, ziel=ziel, budget=budget, name=" ".join(str(q.get("name") or "").split())[:60], frist=str(q.get("f") or "").strip() or None)


def _bv_form(con, q, wahl_liste):
    felder = ["<input type='hidden' name='r' value='beruf'>",
              "<label>Charakter und Beruf <select name='bc'>%s</select></label>" % ("".join(_option(w[0], w[1], w[0] == q.get("bc")) for w in wahl_liste)
                                                                               or _option("", "kein Beruf bekannt", True)),
              "<label>Ziel <select name='zl'>%s</select></label>" % "".join(_option(z, BV_ZIEL_WORT[z], z == (q.get("zl") or "300"))
                                                                          for z in _berufleveln.ZIELE),
              "<label>Gold-Budget %s</label>" % _gold_eingabe("gb", None, "Gold-Budget", platzhalter="nur beim Gold-Budget, z. B. 100g").replace(
                  "value=''", "value='%s'" % e(q.get("gb") or ""), 1)]
    return "<form method='get' action='/listen'><div class='formzeile'>%s<button>Vorschau</button></div></form>" % "".join(felder)


def _bv_vorschau_tabelle(v):
    """Die Vorschau wie die Tabelle im Plan (Abschnitt 6): je Ziel eine Spalte."""
    sp = v["spalten"]
    kopf = [b.spalte("", "text", sortierbar=False)]
    for x in sp:
        wort = "%s (%d → %d)" % (x["wort"], x["von"], x["bis"]) if x["ziel"] != "gold" else "%s (bis %d)" % (geld(v["budget"]), x["bis"])
        kopf.append(b.spalte(wort + (" ✓" if x is v["gewaehlt"] else ""), "geld", sortierbar=False))

    def reihe(titel, f, info=None):
        return b.zeile(Html("%s%s" % (e(titel), b.info(info) if info else "")), *[f(x) for x in sp])
    zeilen = [reihe("Gold erwartet", lambda x: x["kosten"]["erwartet"],
                    "Was ausgegeben wird: Zutaten kaufen plus Rezepte lernen und kaufen, eigener Bestand abgezogen."),
              reihe("Spanne gut … schlecht", lambda x: "%s … %s" % (geld(x["kosten"]["gut"]), geld(x["kosten"]["schlecht"])),
                    "Gut: jede Herstellung bringt einen Punkt. Schlecht: etwa jeder zwanzigste Durchgang braucht noch mehr. " + _berufleveln.FARBE_INFO),
              reihe("Mats kaufen (erwartet)", lambda x: geld(x["mats"]) + ((" · %d ohne Angebot" % x["ohne_angebot"]) if x["ohne_angebot"] else "")),
              reihe("Davon schon im Lager", lambda x: x["lager"],
                    "Wert der Zutaten, die frei im Lager liegen und eingeplant sind (so viel brächten sie direkt verkauft). Was andere Listen "
                    "zurücklegen, zählt nicht."),
              reihe("Rezepte kaufen/lernen", lambda x: ("%d (%s)" % (x["rezepte"], geld(x["rezepte_kosten"]))) if x["rezepte"] else "keins"),
              reihe("Rückverkauf der Produkte (vorsichtig)", lambda x: (("− %s" % geld(x["rueckverkauf"])) + _bv_unsicher(x)) if x["rueckverkauf"] else "–",
                    "Was die hergestellten Produkte vorsichtig einbringen: im AH zu 85 %% des Normalpreises, nach 5 %% Provision und den "
                    "erwarteten verfallenen Einstellgebühren, und nur so viele Stück, wie du in %d Tagen absetzt (ein Viertel dessen, was "
                    "ein Auktionshaus in der Zeit verkauft); der Rest zum Händlerpreis. Nicht abgezogen. Welche Produkte das sind, steht "
                    "unter der Tabelle." % _berufleveln.VERKAUF_TAGE),
              reihe("Weg", lambda x: "%d Schritt%s · etwa %s Herstellungen%s" % (x["schritte"], "" if x["schritte"] == 1 else "e", zahl(x["herstellungen"]),
                                                                               (" · %d Punkte ohne Rezept" % x["luecken"]) if x["luecken"] else ""))]
    return b.tabelle(kopf, zeilen, titel="Vorschau", kennung="bv_vorschau")


def _bv_unsicher(x):
    """Zusatz zum Rueckverkauf: wie viele Produkte einen duennen, alten oder geschaetzten Preis haben (dieselben Worte wie im Spiel)."""
    n = sum(1 for p in x.get("rueck_posten") or [] if p["unsicher"])
    return (" · davon %d mit dünnem oder altem Preis" % n) if n else ""


BV_UNSICHER_WORT = {"duenn": "dünner Markt", "alt": "alter Preis", "geschaetzt": "geschätzter Preis"}
BV_QUELLE_WORT = {"tsm": "Preisdatei", "oeffentlich": "öffentliche Quelle", "scan": "deine Prüfung", "eigen": "eigene Verkäufe",
                  "geschaetzt": "geschätzt"}


def _bv_rueck_satz(g, jetzt):
    """Woher der Rueckverkauf kommt: die groessten Produkte mit Menge, Stueck im AH, Normalpreis, Quelle und Alter."""
    posten = [p for p in g.get("rueck_posten") or [] if p["wert"]]
    if not posten:
        return ""
    teile = []
    for p in posten[:5]:
        quelle = [BV_QUELLE_WORT.get(p["quelle"], p["quelle"])] if p["quelle"] else []
        if p["alter"]:
            quelle.append("%d Tag%s alt" % (p["alter"], "" if p["alter"] == 1 else "e"))
        wo = ("%d im AH, Normalpreis %s%s" % (p["ah"], geld(p["preis"]), (" (%s)" % ", ".join(quelle)) if quelle else "")) if p["ah"] else "nur Händler"
        if p["ah"] and p["ah"] < p["menge"]:
            wo += ", %d an den Händler" % (p["menge"] - p["ah"])
        if p["unsicher"]:
            wo += ", unsicher: " + ", ".join(BV_UNSICHER_WORT.get(u, u) for u in p["unsicher"])
        teile.append("%d × %s: %s → %s" % (p["menge"], p["name"] or p["item"], wo, geld(p["wert"])))
    rest = len(posten) - 5
    kurz = ", ".join("%d × %s" % (p["menge"], p["name"] or p["item"]) for p in posten[:3])
    unsicher = sum(1 for p in posten if p["unsicher"])
    return _leise(e("Rückverkauf (%s), größte Posten: %s%s." % (g["wort"], kurz, (" · %d mit dünnem oder altem Preis" % unsicher) if unsicher else "")) +
                  b.info("; ".join(teile) + ((" und %d weitere." % rest) if rest > 0 else ".")))


def _bv_gold_satz(v):
    g = v["gold"]
    if g["verfuegbar"] is None:
        return _leise(e("Verfügbares Gold: unbekannt (noch kein Goldstand eines Charakters)."))
    teile = "Gold aller Charaktere %s minus eiserne Reserve %s" % (geld(g["gold"]), geld(g["reserve"] or 0)) if g.get("gold") is not None else \
        "Gold aller Charaktere minus eiserne Reserve"
    return _leise(e("Verfügbar: %s (%s)." % (geld(g["verfuegbar"]), teile)))


def _reiter_berufsvorlage(con, konfig, jetzt, q, daten, token):
    bl = _berufleveln
    t = ["<p>%s</p>" % b.verweis("Alle Listen", _href()), "<h2>Für Beruf leveln einkaufen</h2>",
         _leise(e("Charakter und Beruf wählen, dann das Ziel: einen Skill (das Programm rechnet, was es kostet) oder ein Gold-Budget (das "
                  "Programm rechnet, wie weit es reicht). Angelegt wird eine Liste, die du am AH abkaufen kannst."))]
    wl = _bv_wahl(con)
    if not wl:
        return "".join(t) + _bv_form(con, q, wl) + b.leer("Kein Charakter mit einem Beruf, zu dem es Rezeptdaten gibt. Die Berufe kommen aus "
                                                          "Berufe.lua/FojjiCore oder von Hand unter „Charaktere“.")
    try:
        bq = _bv_q(con, q)
    except ValueError as ex:
        return "".join(t) + _bv_form(con, q, wl) + b.leer(str(ex))
    t.append(_bv_form(con, q, wl))
    if bq["wahl"] is None:
        return "".join(t) + b.leer("Welcher Charakter und welcher Beruf?")
    _, _, c, beruf, rang, hoechst = bq["wahl"]
    preise = Preise(con, konfig, jetzt)
    v = bl.vorschau(con, konfig, preise.markt, c, beruf, jetzt, bq["ziel"], bq["budget"])
    t.append("<h3>%s für %s, Skill %s%s</h3>" % (e(bl.beruf_wort(beruf)), e(_besitzer_wort(c)), v["rang"] or 1, ("/%s" % v["hoechst"]) if v["hoechst"] else ""))
    for h in v["hinweise"]:
        t.append("<p class='banner'>%s</p>" % e(h))
    if not v["spalten"]:
        return "".join(t) + _bv_gold_satz(v)
    g = v["gewaehlt"]
    if g is not None and g["ziel"] == "gold":
        r = g["reichweite"]
        satz = "%s reichen etwa bis Skill %d" % (geld(r["budget"]), r["bis"])
        satz += (", also bis zum Ziel." if r["ganz"] else " (Spanne %d bis %d, je nach Glück)." % (r["schlecht"], r["gut"]))
        t.append("<p class='banner'>%s</p>" % e(satz))
    t.append(_bv_gold_satz(v))
    t.append(_bv_vorschau_tabelle(v))
    if g is None:
        return "".join(t)
    erg = g["erg"]
    for h in erg.get("warnungen") or []:
        t.append("<p class='banner'>%s</p>" % e(h))
    t.append(_leise(e(bl.FARBE_INFO) + b.info(bl.FORMEL)))
    for h in erg["hinweise"]:
        t.append(_leise(e(h)))
    t.append(_bv_rueck_satz(g, jetzt))
    t.append(_beruf_schritte(konfig, erg, preise, jetzt))
    lernen = [x for x in erg["lernen"] if x["weg"] in ("lehrer", "haendler")]
    if lernen:
        t.append(_leise(e("Beim Lehrer oder Händler lernen (steht nicht in der Liste): " + "; ".join(
            "%s ab %d (%s%s)" % (x["name"], x["ab"], LERN_WORT.get(x["weg"], x["weg"]), (" " + geld(x["kosten"])) if x["kosten"] else "") for x in lernen) + ".")))
    if erg["alternativen"]:
        t.append(_beruf_alternativen(erg))
    if not erg["schritte"]:
        return "".join(t)
    n = sum(1 for w in erg["wagen"] if w["fehlt"])
    nr = sum(1 for w in erg["wagen"] if w["rezept"])
    vorschlag = ("%s für %s (bis etwa %d)" % (bl.beruf_wort(beruf), geld(v["budget"]), erg["bis"])) if g["ziel"] == "gold" else \
        "%s %d–%d" % (bl.beruf_wort(beruf), erg["von"], erg["bis"])
    t.append("<form method='post' action='/profil_vorschau'>%s<div class='formzeile'><label>Name <input type='text' name='name' maxlength='60' "
             "value='%s' placeholder='%s'></label><label>Frist <input type='text' name='f' placeholder='JJJJ-MM-TT'></label>"
             "<button name='bv' value='anlegen'>Liste anlegen</button>%s</div></form>" % (
                 _versteckt(token, bc=q.get("bc"), zl=bq["ziel"], gb=q.get("gb") if bq["ziel"] == "gold" else None), e(bq["name"]), e(vorschlag),
                 b.info("Ein Wagen mit Zweck Beruf: %d Zutat%s zum Kaufen%s, der eingeplante eigene Bestand wird zurückgelegt. %s"
                        "Steigt der Skill, rechnet die Liste mit „Rest neu rechnen“ ab dem neuen Skill weiter." % (
                            n, "" if n == 1 else "en", (", %d Rezept%s aus dem AH als eigene Zeile „Rezept kaufen“" % (nr, "" if nr == 1 else "e")) if nr else "",
                            ("Die Liste trägt das Budget %s und zeigt, wie viel davon ausgegeben ist. " % geld(v["budget"])) if g["ziel"] == "gold" else ""))))
    return "".join(t)


def _speichere_berufsvorlage(con, konfig, jetzt, q):
    """Legt die Liste der Vorlage an, server-seitig neu gerechnet (berufleveln.vorschau, dann speichere). Gibt (adresse, meldung)."""
    from ..auswertung import lager
    bl = _berufleveln
    bq = _bv_q(con, q)
    if bq["wahl"] is None:
        raise ValueError("Welcher Charakter und welcher Beruf?")
    _, _, c, beruf, _, _ = bq["wahl"]
    v = bl.vorschau(con, konfig, lager.Markt(con, konfig), c, beruf, jetzt, bq["ziel"], bq["budget"])
    g = v["gewaehlt"]
    if g is None or not g["erg"]["schritte"]:
        raise ValueError((v["hinweise"] or ["Für dieses Ziel gibt es keinen Weg"])[-1])
    erg = g["erg"]
    budget = v["budget"] if bq["ziel"] == "gold" else None
    lid = bl.speichere(con, erg, bl.zeilen_aus(erg), jetzt, name=bq["name"], frist=bq["frist"], ziel=bq["ziel"], budget=budget)
    n = sum(1 for w in erg["wagen"] if w["fehlt"])
    meldung = "Liste angelegt: %d Zeile%s zum Kaufen, %s erwartet" % (n, "" if n == 1 else "n", geld(erg["kosten"]["erwartet"]))
    if budget:
        meldung += ", Budget %s" % geld(budget)
    gekuerzt = [h for h in v["hinweise"] if h.startswith("Das Budget ist größer")]
    return _href(l=lid), meldung + "." + ((" " + gekuerzt[0]) if gekuerzt else "")


def _speichere_rest(con, konfig, jetzt, lid):
    from ..auswertung import lager
    try:
        lid = int(lid)
    except ValueError:
        raise ValueError("Diese Liste gibt es nicht")
    r = _berufleveln.rest_neu(con, konfig, lager.Markt(con, konfig), lid, jetzt)
    if r["fertig"]:
        return _href(l=lid), "Ziel erreicht: Skill %d. Die Liste kann erledigt werden." % r["von"]
    return _href(l=lid), "Rest ab Skill %d neu gerechnet: %d Zeile%s geändert, erwartet noch %s." % (
        r["von"], r["geaendert"], "" if r["geaendert"] == 1 else "n", geld(r["erg"]["kosten"]["erwartet"]))


def _vorhaben_block(con, jetzt, l, zz, offen, token):
    """Kopf einer Liste mit Berufs-Vorhaben: Budget, ausgegeben, frei (nur mit Gold-Budget), Ziel und Fortschritt, Vorschau damals und
    heute, was beim Lehrer zu lernen ist, "Rest neu rechnen"."""
    from ..auswertung import listen
    bl = _berufleveln
    v = listen.vorhaben(con, l["id"])
    if not v or v.get("art") != "beruf":
        return ""
    t = []
    k = []
    bs = listen.budget_stand(con, l["id"], jetzt)
    if bs:
        k.append(("Budget", e(geld(bs["budget"])), "für dieses Vorhaben"))
        k.append(("Ausgegeben", e(geld(bs["ausgegeben"])), "laut Kaufbelegen dieser Liste"))
        k.append(("Frei", e(geld(bs["frei"])), "Budget aufgebraucht" if bs["frei"] <= 0 else "noch auszugeben", "rot" if bs["frei"] < 0 else ("gelb" if bs["frei"] == 0 else "gruen")))
    rang, _ = bl.charakter_skill(con, v.get("charakter"), v["beruf"]) if v.get("charakter") else (None, None)
    k.append(("Ziel", e("Skill %d" % v["bis"]), "jetzt %s, angelegt bei %d" % (rang if rang is not None else "unbekannt", v["von"])))
    heute = sum(x["kosten"] for x in zz)
    k.append(("Vorschau war", e(geld(v.get("vorschau"))), "offene Zeilen kosten heute %s" % geld(heute)))
    t.append(kacheln(k))
    if bs and bs["frei"] < heute:
        t.append("<p class='banner'>%s</p>" % e("Die offenen Zeilen kosten heute %s, frei sind noch %s." % (geld(heute), geld(max(0, bs["frei"])))))
    lernen = v.get("lernen") or []
    if lernen:
        t.append(_leise(e("Beim Lehrer oder Händler lernen: " + "; ".join(
            "%s ab %d%s" % (x["name"], x["ab"], (" (%s)" % geld(x["kosten"])) if x.get("kosten") else "") for x in lernen) + ".")))
    if v.get("neu_gerechnet"):
        t.append(_leise(e("Rest zuletzt neu gerechnet %s ab Skill %s%s." % (uhr(v["neu_gerechnet"]), v.get("von_neu"),
                                                                           (", erwartet noch %s" % geld(v["rest"])) if v.get("rest") is not None else ""))))
    if offen:
        t.append("<form method='post' action='/profil_vorschau'>%s<div class='knoepfe'><button>Rest neu rechnen</button>%s</div></form>" % (
            _versteckt(token, bv="rest", rest=l["id"]),
            b.info("Rechnet den Weg ab dem heutigen Skill des Charakters neu: Gekauftes und was im Lager liegt, zählt als Bestand; jede Zeile "
                   "behält, was schon gekauft ist, und bekommt dazu, was jetzt noch fehlt.")))
    return "".join(t)


# ---------------------------------------------------------------------------
# Itemsuche und "+ Liste"
# ---------------------------------------------------------------------------

def suche(con, text, grenze=50):
    """Items nach Namen (Tabelle item): [(schluessel, name, qualitaet, textur)], kurze Namen zuerst."""
    text = " ".join(str(text or "").split())[:80]
    if len(text) < 2:
        return []
    if re.fullmatch(r"i:\d{1,9}", text):
        bed, werte = "s.schluessel=?", (text,)
    else:
        bed, werte = "i.name LIKE ? ESCAPE '\\'", ("%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%",)
    return [tuple(z) for z in con.execute("SELECT s.schluessel, i.name, i.quality, i.texture FROM item i JOIN item_schluessel s ON s.nr=i.item_nr "
                                          "WHERE %s AND s.schluessel NOT LIKE '%%::%%' ORDER BY LENGTH(i.name), i.name LIMIT ?" % bed, werte + (grenze,))]


def _reiter_suche(con, konfig, jetzt, q, daten, token):
    from ..auswertung import versorgung
    text = " ".join(str(q.get("q") or "").split())[:80]
    t = ["<form method='get' action='/listen' class='suche'><input type='hidden' name='r' value='suche'><input type='search' name='q' value='%s' "
         "placeholder='Itemname, englisch' aria-label='Item suchen'><button>suchen</button></form>" % e(text)]
    if not text:
        return "".join(t) + b.leer("Gib einen Namen ein, zum Beispiel „Flask“ oder „Thorium“.")
    treffer = suche(con, text)
    preise = Preise(con, konfig, jetzt)
    bestand = versorgung.bestand_alle(con, {s for s, _, _, _ in treffer})
    zeilen = [b.zeile(b.item(konfig, s, n, qu, tx), bestand.get(s, {}).get("menge", 0), _markt_zelle(preise(s)),
                      Html("<a href='%s'>+ Liste</a>" % e(_href("plus", s=s)))) for s, n, qu, tx in treffer]
    t.append(b.tabelle([b.spalte("Item", "item"), b.spalte("Bestand", "zahl", "Alle Charaktere, ohne laufende Auktionen."), b.spalte("Markt", "geld"),
                        b.spalte("eintragen", "aktion", sortierbar=False)], zeilen, titel="Treffer", stand="höchstens 50",
                       leer_text="Kein Item mit diesem Namen. Die Namen sind englisch, wie im Client.", kennung="treffer"))
    return "".join(t)


def _reiter_plus(con, konfig, jetzt, q, daten, token):
    from ..auswertung import listen, raidkorb
    from ..sammler import charaktere
    s = str(q.get("s") or "")
    if not RE_ITEM.match(s):
        return b.leer("Kein Item angegeben. Suche es unter „Itemsuche“.") + "<p>%s</p>" % b.verweis("Itemsuche", _href("suche"))
    s, name = raidkorb.finde_item(con, s) if s.startswith("i:") and s[2:].isdigit() else (s, s)
    p = Preise(con, konfig, jetzt)(s)
    n = q.get("n") if str(q.get("n") or "").isdigit() and 0 < int(q["n"]) <= 100000 else "1"
    offene = listen.offene_listen(con, None, jetzt)
    # art (aus dem Zielmodus): die erste offene Liste dieser Art vorwaehlen, sonst eine neue
    art = q.get("art") if q.get("art") in ART_WORT else None
    erste = next((l["id"] for l in offene if l["art"] == art), None) if art else None
    optionen = "".join(_option(l["id"], "%s · %s" % (ART_WORT[l["art"]], l["name"]), l["id"] == erste) for l in offene)
    optionen += "".join(_option("neu:%s" % a, "Neue Liste: %s" % w, (a == art and erste is None) if art else (not offene and a == "wagen"))
                        for a, w in ART_WORT.items())
    chars = charaktere.sicht(con)
    t = ["<h2>%s</h2>" % b.item(konfig, s, p["name"] or name, p["qualitaet"], p["textur"]),
         _leise("Markt " + _markt_zelle(p)[0] + " · " + b.verweis("Item-Seite", "/item?s=" + s)),
         "<form method='post' action='/liste_zeile'>%s<div class='formzeile'><label>Liste <select name='liste'>%s</select></label>"
         "<label>Menge <input type='number' name='menge' min='1' value='%s' required></label>"
         "<label>Preisgrenze %s</label>%s</div>"
         "<div class='formzeile'><span class='leise klein'>nur für eine neue Liste:</span><label>Name <input type='text' name='name' maxlength='80' "
         "placeholder='zum Beispiel Wunschliste'></label><label>Für <select name='besitzer'>%s</select></label><label>Zweck <select name='zweck'>%s</select></label>"
         "</div><p class='knoepfe'><button>eintragen</button></p></form>" % (
             _versteckt(token, s=s), optionen, e(n), _gold_eingabe("grenze", None, "Preisgrenze", platzhalter="ohne"),
             b.info("Wagen: einmal kaufen, Menge kommt zu einer vorhandenen Zeile dazu. Vorrat: so viel dauerhaft halten (Mindest und Ziel). "
                    "Wunsch: beobachten; die Preisgrenze ist dann der Zielpreis."),
             _option("account", "Account (alle Charaktere)", True) + "".join(_option(c["schluessel"], c["schluessel"], False) for c in chars),
             "".join(_option(z, ZWECK_WORT[z], z == "versorgung") for z in ZWECKE))]
    return "".join(t)


# ---------------------------------------------------------------------------
# Charaktere
# ---------------------------------------------------------------------------

def _reiter_charaktere(con, konfig, jetzt, q, daten, token):
    from ..sammler import charaktere
    chars = charaktere.sicht(con)
    try:
        roh = {z["schluessel"]: dict(z) for z in con.execute("SELECT * FROM charakter")}
        hand_berufe = {}
        for z in con.execute("SELECT * FROM charakter_beruf WHERE hand_rang IS NOT NULL OR hand_max IS NOT NULL"):
            hand_berufe.setdefault(z["charakter"], {})[z["beruf"]] = (z["hand_rang"], z["hand_max"])
        import_berufe = {}
        for z in con.execute("SELECT * FROM charakter_beruf WHERE rang IS NOT NULL OR max IS NOT NULL"):
            import_berufe.setdefault(z["charakter"], {})[z["beruf"]] = (z["rang"], z["max"])
    except sqlite3.OperationalError:
        return b.leer("Die Tabelle der Charaktere gibt es noch nicht. Sie entsteht beim nächsten Start des Sammlers.")
    zeilen = []
    for i, c in enumerate(chars):
        r = roh.get(c["schluessel"], {})
        berufe = " ".join(str(b.beruf(konfig, k.lower(), _beruf_wort(k), "%s/%s" % (rg if rg is not None else "?", mx if mx is not None else "?")))
                          for k, (rg, mx) in sorted(c["berufe"].items()))
        zeilen.append(b.zeile(Html("%s<input type='hidden' name='s_%d' value='%s'>" % (e(c["name"]), i, e(c["schluessel"]))), c["realm"],
                              Html("<select name='kl_%d' aria-label='Klasse'>%s</select>" % (i, _klassen_optionen(r.get("hand_klasse"), r.get("klasse")))),
                              Html("<input type='text' name='ra_%d' value='%s' placeholder='%s' aria-label='Rasse'>" % (i, e(r.get("hand_rasse") or ""), e(r.get("rasse") or ""))),
                              Html("<input type='text' name='fr_%d' value='%s' placeholder='%s' aria-label='Fraktion'>" % (i, e(r.get("hand_fraktion") or ""), e(r.get("fraktion") or ""))),
                              (Html(_zahl_feld("lv_%d" % i, r.get("hand_level"), "Level", r.get("level"))), c["level"]),
                              Html(berufe or "<span class='leise'>–</span>"),
                              Html("<input type='text' name='be_%d' value='%s' placeholder='%s' aria-label='Berufe von Hand'>" % (
                                  i, e(_berufe_text(hand_berufe.get(c["schluessel"], {}))), e(_berufe_text(import_berufe.get(c["schluessel"], {})) or "Alchemy 300/300"))),
                              Html("<a href='%s'>Profil anlegen</a>" % e(_href("profile", c=c["schluessel"]))),
                              detail=_dl([("Klasse", _klasse_wort(c["klasse"])), ("Gilde", c.get("gilde")), ("Quelle", c.get("quelle")),
                                          ("Bekannt seit", uhr(c.get("bekannt_seit"))), ("Von Hand geändert", uhr(r.get("hand_zeit")) if r.get("hand_zeit") else None)])))
    tab = b.tabelle([b.spalte("Charakter", "aktion"), b.spalte("Realm", "zustand"), b.spalte("Klasse", "aktion", sortierbar=False),
                     b.spalte("Rasse", "aktion", sortierbar=False), b.spalte("Fraktion", "aktion", sortierbar=False), b.spalte("Level", "zahl"),
                     b.spalte("Berufe", "aktion", "Geltende Werte: von Hand vor Import."),
                     b.spalte("Berufe von Hand", "aktion", "Korrektur, zum Beispiel „Alchemy 300/300, Mining 292“ (englische Namen). Leer: es gilt der Import.",
                              sortierbar=False),
                     b.spalte("Profil", "aktion", sortierbar=False)], zeilen, titel="Charaktere",
                    kopf_zusatz=b.info("Aus der eigenen Erfassung, Syndicator und FojjiCore. Graue Werte kommen aus dem Import; was du einträgst, gilt davor und wird von keinem Import "
                                       "überschrieben. Leeres Feld: es gilt wieder der Import."),
                    leer_text="Noch kein Charakter bekannt. Sie kommen mit dem nächsten Einlesen (eigenes Addon oder Syndicator).", kennung="charaktere")
    if not zeilen:
        return tab
    return "<form method='post' action='/charakter'>%s%s<p class='knoepfe'><button>Änderungen speichern</button></p></form>" % (_versteckt(token, n=len(chars)), tab)


# ---------------------------------------------------------------------------
# Eingaben (POST)
# ---------------------------------------------------------------------------

def _liste(con, hole, feld="l"):
    try:
        lid = int(hole(feld))
    except ValueError:
        raise ValueError("Diese Liste gibt es nicht")
    l = con.execute("SELECT * FROM liste WHERE id=?", (lid,)).fetchone()
    if l is None or l["geloescht"] is not None:
        raise ValueError("Diese Liste gibt es nicht mehr")
    return dict(l)


def _speichere_liste(con, konfig, hole, jetzt):
    from ..auswertung import listen
    l = _liste(con, hole)
    if l["erledigt"] is not None:
        raise ValueError("Die Liste ist abgeschlossen")
    try:
        n = min(int(hole("n") or 0), 2000)
    except ValueError:
        n = 0
    geloescht = geaendert = 0
    for i in range(n):
        item = hole("i_%d" % i)
        if not RE_ITEM.match(item):
            continue
        z = listen.offene_zeile(con, l["id"], item)
        if hole("x_%d" % i) == "1":
            zid = z["id"] if z is not None else listen.setze_zeile(con, l["id"], item, jetzt)
            geloescht += listen.loesche_zeile(con, zid, jetzt)
            continue
        if l["art"] == "vorrat":
            felder = dict(min=_ganz_aus(hole("min_%d" % i), "Mindest"), ziel=_ganz_aus(hole("ziel_%d" % i), "Ziel"), max=_ganz_aus(hole("max_%d" % i), "Höchst"),
                          kauflimit=_kupfer_aus(hole("limit_%d" % i), "Limit"))
            werte = [w for w in (felder["min"], felder["ziel"], felder["max"]) if w is not None]
            if werte != sorted(werte):
                raise ValueError("Mindest, Ziel und Höchst müssen aufsteigen (%s)" % item)
        else:
            felder = dict(menge=_ganz_aus(hole("menge_%d" % i), "Menge"))
            felder["zielpreis" if l["art"] == "wunsch" else "kauflimit"] = _kupfer_aus(hole("limit_%d" % i), "Preisgrenze")
        felder["prioritaet"] = _ganz_aus(hole("prio_%d" % i), "Priorität", 1000) or 0
        if z is None:
            if all(w in (None, 0) for w in felder.values()):
                continue                       # gerechnete Zeile ohne eigene Zahl: nichts anzulegen
            listen.setze_zeile(con, l["id"], item, jetzt, **felder)
            geaendert += 1
            continue
        if any(z[f] != w for f, w in felder.items()):
            listen.setze_zeile(con, l["id"], item, jetzt, **felder)
            geaendert += 1
    teile = []
    if geaendert:
        teile.append("%d Zeile%s geändert" % (geaendert, "" if geaendert == 1 else "n"))
    if geloescht:
        teile.append("%d gelöscht" % geloescht)
    return _href(l=l["id"]), (", ".join(teile) + ".") if teile else "Nichts geändert."


def _plus(con, konfig, hole, jetzt):
    from ..auswertung import listen, raidkorb
    s = hole("s")
    if s:
        if not RE_ITEM.match(s):
            raise ValueError("Dieses Item gibt es nicht")
        name = raidkorb.finde_item(con, s)[1] if s.startswith("i:") and s[2:].isdigit() else s
    else:
        s, name = raidkorb.finde_item(con, hole("q"))
    menge = _ganz_aus(hole("menge"), "Menge", 100000)
    if not menge:
        raise ValueError("Die Menge muss mindestens 1 sein")
    grenze = _kupfer_aus(hole("grenze"), "Preisgrenze")
    wahl = hole("liste")
    if wahl.startswith("neu:"):
        art = wahl[4:]
        if art not in ART_WORT:
            raise ValueError("Unbekannte Art")
        zweck = hole("zweck") if hole("zweck") in ZWECKE else None
        lid = listen.lege_liste_an(con, art, hole("name") or {"wagen": "Neuer Wagen", "vorrat": "Neuer Vorrat", "wunsch": "Wunschliste"}[art], jetzt,
                                   besitzer=hole("besitzer") or "account", zweck=zweck)
    else:
        lid = _liste(con, hole, "liste")["id"]
    l = _liste(con, lambda f: str(lid))
    z = listen.offene_zeile(con, lid, s)
    if l["art"] == "vorrat":
        felder = dict(min=menge, ziel=max(menge, (z["ziel"] or 0) if z else 0))
        if z and z["max"] is not None and z["max"] < felder["ziel"]:
            felder["max"] = felder["ziel"]
    else:
        felder = dict(menge=((z["menge"] or 0) if z else 0) + menge)
    if grenze is not None:
        felder["zielpreis" if l["art"] == "wunsch" else "kauflimit"] = grenze
    listen.setze_zeile(con, lid, s, jetzt, herkunft="fenster", **felder)
    return _href(l=lid), "%s eingetragen." % name


def _speichere_charaktere(con, hole, jetzt):
    from ..sammler import charaktere
    try:
        n = min(int(hole("n") or 0), 200)
    except ValueError:
        n = 0
    geaendert = 0
    for i in range(n):
        s = hole("s_%d" % i)
        if not s:
            continue
        alt = con.execute("SELECT * FROM charakter_beruf WHERE charakter=? AND (hand_rang IS NOT NULL OR hand_max IS NOT NULL)", (s,)).fetchall()
        berufe = {z["beruf"]: (None, None) for z in alt}                  # nicht mehr genannt: Korrektur aufheben
        berufe.update(_berufe_aus(hole("be_%d" % i)))
        kl = hole("kl_%d" % i)
        geaendert += charaktere.setze_hand(con, s, jetzt, berufe=berufe, klasse=kl if kl.lower() in KLASSEN else None,
                                           rasse=hole("ra_%d" % i).strip()[:40] or None, fraktion=hole("fr_%d" % i).strip()[:40] or None,
                                           level=_ganz_aus(hole("lv_%d" % i), "Level", 100))
    return _href("charaktere"), ("%d Charakter%s geändert." % (geaendert, "" if geaendert == 1 else "e")) if geaendert else "Nichts geändert."


def verarbeite(con, konfig, pfad, felder, jetzt, token):
    """Eine Eingabe des Bereichs (WEGE_POST). felder: parse_qs des Formulars (Token und Herkunft hat der Server geprueft).
    Gibt ("weiter", adresse) oder ("seite", html) zurueck; die Vorschau antwortet mit der neu gerechneten Seite."""
    from ..auswertung import listen, vorlagen

    def hole(n):
        return (felder.get(n) or [""])[0]
    if pfad == "/profil_vorschau" and hole("bv"):
        # Listen-Vorlage "Für Beruf leveln einkaufen": Liste anlegen oder den Rest einer Berufsliste neu rechnen
        q = {k: hole(k)[:120] for k in BV_FELDER if hole(k)}
        try:
            if hole("bv") == "rest":
                adresse, meldung = _speichere_rest(con, konfig, jetzt, hole("rest"))
            else:
                adresse, meldung = _speichere_berufsvorlage(con, konfig, jetzt, q)
        except ValueError as ex:
            if hole("bv") == "rest":
                return "weiter", _href(l=hole("rest")) + "&" + urlencode({"m": "Nicht gespeichert: %s" % ex})
            q["m"] = "Nicht gespeichert: %s" % ex
            return "seite", seite_listen(con, konfig, jetzt, token, "beruf", q)
        return "weiter", adresse + ("&" if "?" in adresse else "?") + urlencode({"m": meldung})
    if pfad == "/profil_vorschau" and hole("zg"):
        # Wagen des Zielmodus (Reiter ziel): neu rechnen oder als Wagen mit Zweck Produktion speichern
        q = {k: hole(k)[:120] for k in ZIEL_FELDER if hole(k)}
        meldung, eingaben = None, None
        try:
            eingaben = _eingaben(hole)
            if hole("ziel") == "wagen":
                adresse, meldung = _speichere_ziel(con, konfig, jetzt, q, eingaben)
                return "weiter", adresse + ("&" if "?" in adresse else "?") + urlencode({"m": meldung})
        except ValueError as ex:
            meldung = "Nicht gespeichert: %s" % ex
        q["m"] = meldung or ""
        return "seite", seite_listen(con, konfig, jetzt, token, "ziel", q, daten=dict(ziel_eingaben=eingaben))
    if pfad == "/profil_vorschau":
        q = {k: hole(k)[:120] for k in VORSCHAU_FELDER if hole(k)}
        q.update({k: "1" for k in felder if re.fullmatch(r"pp_\d{1,9}", k) and hole(k)})
        meldung = None
        try:
            eingaben = _eingaben(hole)
            if hole("ziel") in ("wagen", "vorrat", "vorlage"):
                adresse, meldung = _speichere_vorschau(con, konfig, jetzt, q, eingaben, hole("ziel"))
                return "weiter", adresse + ("&" if "?" in adresse else "?") + urlencode({"m": meldung})
        except ValueError as ex:
            meldung = "Nicht gespeichert: %s" % ex
            try:
                eingaben = _eingaben(hole)
            except ValueError:
                eingaben = None
        q["m"] = meldung or ""
        return "seite", seite_listen(con, konfig, jetzt, token, "vorschau", q, daten=dict(eingaben=eingaben))
    zurueck = _href()
    try:
        if pfad == "/liste_neu":
            art = hole("art")
            if art not in ART_WORT:
                raise ValueError("Unbekannte Art")
            besitzer = hole("besitzer") or "account"
            if besitzer != "account" and con.execute("SELECT 1 FROM charakter WHERE schluessel=?", (besitzer,)).fetchone() is None:
                raise ValueError("Diesen Charakter gibt es nicht")
            lid = listen.lege_liste_an(con, art, hole("name"), jetzt, besitzer=besitzer, zweck=hole("zweck") if hole("zweck") in ZWECKE else None,
                                       frist=hole("frist").strip() or None)
            adresse, meldung = _href(l=lid), "Liste angelegt."
        elif pfad == "/liste_speichern":
            zurueck = _href(l=hole("l"))
            adresse, meldung = _speichere_liste(con, konfig, hole, jetzt)
        elif pfad == "/liste_zeile":
            zurueck = _href(l=hole("liste")) if hole("liste").isdigit() else _href("plus", s=hole("s"))
            adresse, meldung = _plus(con, konfig, hole, jetzt)
        elif pfad == "/liste_erledigt":
            l = _liste(con, hole)
            ok = listen.schliesse_liste(con, l["id"], jetzt)
            adresse, meldung = zurueck, ("%s erledigt. Ihre Mengen sind wieder frei." % l["name"]) if ok else "Die Liste war schon abgeschlossen."
        elif pfad == "/liste_loeschen":
            l = _liste(con, hole)
            if l["profil_id"]:
                raise ValueError("Die Vorratsliste eines Profils lässt sich nicht löschen; lösche einzelne Zeilen")
            listen.loesche_liste(con, l["id"], jetzt)
            adresse, meldung = zurueck, "%s gelöscht." % l["name"]
        elif pfad == "/profil_uebernehmen":
            zurueck = _href("profile")
            if not hole("profil").isdigit():
                raise ValueError("Dieses Profil gibt es nicht")
            ok = vorlagen.uebernimm(con, konfig, int(hole("profil")), jetzt)
            adresse, meldung = zurueck, "Vorlage übernommen." if ok else "Das Profil war schon auf dem Stand der Vorlage."
        elif pfad == "/charakter":
            zurueck = _href("charaktere")
            adresse, meldung = _speichere_charaktere(con, hole, jetzt)
        else:
            raise ValueError("Diese Eingabe gibt es nicht")
    except ValueError as ex:
        adresse, meldung = zurueck, "Nicht gespeichert: %s" % ex
    return "weiter", adresse + ("&" if "?" in adresse else "?") + urlencode({"m": meldung})


# ---------------------------------------------------------------------------
# Die Seite
# ---------------------------------------------------------------------------

def seite_listen(con, konfig, jetzt, token=None, reiter="", q=None, daten=None):
    """Bereich Listen. reiter: uebersicht (erster), ziel, profile, vorschau, suche, plus, charaktere; q["l"]: eine Liste. q["m"]: Meldung.
    daten: fertige Ergebnisse (budget) oder Eingaben der Vorschau (eingaben); fehlt etwas, wird es hier gerechnet."""
    q = q or {}
    daten = daten if daten is not None else {}
    token = token or ""
    if q.get("l"):
        aktiv, inhalt = "uebersicht", _teil("Liste", _ansicht_liste, con, konfig, jetzt, q, daten, token)
    elif reiter == "vorschau":
        aktiv, inhalt = "profile", _teil("Vorschau", _reiter_vorschau, con, konfig, jetzt, q, daten, token)
    elif reiter == "plus":
        aktiv, inhalt = "suche", _teil("Plus", _reiter_plus, con, konfig, jetzt, q, daten, token)
    elif reiter == "beruf":
        aktiv, inhalt = "uebersicht", _teil("Beruf leveln", _reiter_berufsvorlage, con, konfig, jetzt, q, daten, token)
    else:
        aktiv = reiter if reiter in dict(REITER) else REITER[0][0]
        f = {"uebersicht": _reiter_uebersicht, "ziel": _reiter_ziel, "profile": _reiter_profile, "suche": _reiter_suche, "charaktere": _reiter_charaktere}[aktiv]
        inhalt = _teil(dict(REITER)[aktiv], f, con, konfig, jetzt, q, daten, token)
    kopf = "<h1>Listen</h1>" + b.reiter([(k, t, _href(k)) for k, t in REITER], aktiv)
    if q.get("m"):
        kopf += "<p class='banner%s'>%s</p>" % (" rot" if str(q["m"]).startswith("Nicht") else "", e(q["m"]))
    return rahmen("Listen", kopf + inhalt, neu_laden=0, nav="listen")
