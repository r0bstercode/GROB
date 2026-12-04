"""Bereich Kalender (UX4; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitte 3.1 und 4.3): eine Seite /kalender mit den Reitern
Woche · Termine · Ziele (Reiter in der Adresse: /kalender?r=termine). Nimmt auf: /woche (planseiten.seite_woche), /termine ohne
Versuch und Beobachtung (seiten.block_termine) und /merkliste (planseiten.seite_merkliste). Nur Anzeige: keine Formulare.

  Woche    sieben Spalten, eine je Tag, heute zuerst; darunter "Danach" fuer die drei Wochen danach als Tabelle. Ein Eintrag ist
           eine Zeile: Titel · Art · Uhrzeit · betrifft, der eine erklaerende Satz (Feld kurz) am Info-Zeichen.
  Termine  alle Eintraege als eine Tabelle (Datum · Uhrzeit · Titel · Art · Sicherheit · betrifft), sortierbar; Anmerkung, Quelle,
           Abrufdatum, Bekannt seit und Fassung in der Aufklappzeile.
  Ziele    Robs eigene Ziele aus merkliste.toml (Ziel · Soll · Ist · fehlt · kostet · bis · Tage).

Die Arten eines Eintrags (Plan 4.3): bestätigt, vermutet, eigener Termin, geplante Aktion, beobachtetes Preisfenster. Ein Preismuster
heisst immer "vermutet" und nennt die Zahl der Wochen Daten; es ist nie eine Handlung. Versuchsaufbau und Beobachtungsgruppen
stehen nicht hier, sondern unter Analysen › Versuche; hier bleibt ein Verweis in einer Zeile.
"""

import datetime
import time

from .. import protokoll
from ..auswertung import merkliste, wochenplan
from . import bausteine as b
from . import seiten as s

ADRESSE = "/kalender"
REITER = (("woche", "Woche"), ("termine", "Termine"), ("ziele", "Ziele"))
VERSUCHE_ADRESSE = "/analysen?r=versuche"
NEU_LADEN = 300
TAGE_DANACH = 21                 # "Danach": die drei Wochen nach den sieben Tagen
TERMINE_TAGE = 366               # so weit reicht die Liste der kommenden Fristen und Termine im Reiter Termine
MUSTER_JE_TAG = 3                # Preisfenster je Tag in der Woche; der Rest steht unter Termine
TITEL_LAENGE = 26                # laengere Titel aus ereignisse.toml stehen in der Woche als ihre Art ("Raidreset")
WOCHENTAG_KURZ = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
ART_ANZEIGE = {"Reset": "Raidreset"}
MUSTER = ("wochentag", "tageszeit")

ARTEN_INFO = ("bestätigt: Die Quelle nennt den Tag. vermutet: Tag, Uhrzeit oder Wirkung sind nicht belegt. eigener Termin: von dir eingetragen "
              "(Quelle „Rob“ oder ein Raidabend). geplante Aktion: deine Frist für die Versorgung oder einen Raid. Preisfenster: ein Preismuster der "
              "letzten Wochen; es heißt „vermutet“, bis acht Wochen Preisverlauf da sind, und sagt nur, was war, nicht was zu tun ist.")
WOCHE_INFO = ("Die nächsten sieben Tage, heute zuerst. Hier steht nur, was feststeht: Termine aus deinem Kalender, Fristen und Raidabende. "
              "Ein Muster im Preis steht nur da, wenn die Regel eines zeigt. Ein Wochentag gilt erst nach acht Wochen Preisverlauf als belastbar; "
              "bis dahin ist jedes Muster eine Vermutung und sagt nur, was bisher war.")
TERMINE_INFO = ("Ein Termin ist ein unbestätigter Einfluss, kein Signal: Keine Empfehlung stützt sich darauf. Termine trägst du in ereignisse.toml "
                "im Projektordner ein; der Sammler liest die Datei bei jeder Änderung neu.")
BEKANNT_INFO = ("„Bekannt seit“ ist der Zeitpunkt, zu dem der Sammler den Eintrag zum ersten Mal in der Datei gelesen hat. Die Adresse der Quelle "
                "wird nicht abgerufen.")
ZIELE_INFO = ("Das Programm trägt dort nichts ein; es zeigt nur, wie weit du bist, soweit es das weiß. Die Datei erklärt am Anfang, wie es geht: "
              "je Ziel ein Abschnitt [[ziel]] mit kennung, titel und art (item, gold, ruf, beruf oder text), dazu item, menge, gold, bis und notiz.")


# ---------------------------------------------------------------------------
# Hilfen
# ---------------------------------------------------------------------------

def _teil(name, f, *args):
    """Ein Teil der Seite. Scheitert er, steht der Fehler im Protokoll und an seiner Stelle ein Satz (die Seite bricht nie)."""
    try:
        return f(*args)
    except Exception:
        protokoll.fehler("Kalender: Teil '%s' nicht gebaut" % name)
        return b.leer("%s ließ sich nicht anzeigen; der Fehler steht im Protokoll." % name)


def _datum(iso):
    try:
        return datetime.date.fromisoformat(str(iso)[:10])
    except ValueError:
        return None


def _tag(iso, mit_wochentag=True):
    """'Mi 16.12.' (oder ohne Wochentag '16.12.')."""
    d = _datum(iso)
    if d is None:
        return str(iso or "–")
    return ("%s %d.%d." % (WOCHENTAG_KURZ[d.weekday()], d.day, d.month)) if mit_wochentag else "%d.%d." % (d.day, d.month)


def _art(x):
    """Die Art in einem Wort (Plan 4.3): bestätigt, vermutet, eigener Termin, geplante Aktion oder Preisfenster."""
    if x.get("herkunft") in MUSTER or x.get("art") == "muster":
        return "Preisfenster"
    if x.get("art") == "frist":
        return "geplante Aktion"
    if x.get("sicherheit") != "bestätigt":
        return "vermutet"
    if x.get("art") == "raidabend" or str(x.get("quelle_adresse") or "").strip().lower() == "rob":
        return "eigener Termin"
    return "bestätigt"


def _sicherheit(x):
    """Spalte Sicherheit im Reiter Termine: wie _art, aber ein Preisfenster ist hier 'vermutet' (seine Art steht in der Spalte Art)."""
    a = _art(x)
    return "vermutet" if a == "Preisfenster" else a


def _titel(x):
    """Der kurze Titel fuer die Woche: Muster als 'Item billiger/teurer', lange Kalendertitel als ihre Art."""
    if x.get("herkunft") in MUSTER and x.get("name"):
        return "%s %s" % (x["name"], "billiger" if (x.get("prozent") or 0) < 0 else "teurer")
    if x.get("herkunft") == "versorgung":
        return "Mindestbestand"
    if x.get("herkunft") == "raidkorb" and x.get("raid"):
        return b.kuerze("Raid „%s“" % x["raid"], TITEL_LAENGE)
    titel = str(x.get("titel") or "")
    if x.get("herkunft") == "kalender" and len(titel) > TITEL_LAENGE and x.get("ereignis_art"):
        return ART_ANZEIGE.get(x["ereignis_art"], x["ereignis_art"])
    return b.kuerze(titel, TITEL_LAENGE)


def _uhrzeit(x, offen="Uhrzeit offen"):
    """Uhrzeit, wenn bekannt; bei Kalendereintraegen sonst 'Uhrzeit offen'; Fristen und Wochentagsmuster haben keine."""
    if x.get("uhrzeit"):
        z = x["uhrzeit"]
        return "%s %s" % (z, x["zeitzone"]) if x.get("zeitzone") else z
    return offen if x.get("herkunft") == "kalender" else None


def _kurzinfo(x):
    """Der eine Satz am Info-Zeichen: Feld kurz, sonst der volle Titel."""
    return x.get("kurz") or x.get("titel") or ""


def _kind(x):
    """Das Art-Wort als leises Wort; ein Preisfenster dazu mit 'vermutet' und der Zahl der Wochen Daten."""
    a = _art(x)
    if a == "Preisfenster":
        w = x.get("wochen")
        return b.Html("%s · %s%s" % (b.beleg("Preisfenster"), b.beleg("vermutet"),
                                     ("<span class='beleg'>, %s</span>" % s.e("%d Woche%s" % (w, "" if w == 1 else "n"))) if isinstance(w, int) else ""))
    return b.beleg(a)


# ---------------------------------------------------------------------------
# Reiter Woche
# ---------------------------------------------------------------------------

def _eintrag_woche(x):
    """Ein Eintrag der Woche als eine Zeile: Titel · Art · Uhrzeit · betrifft, der Satz am Info-Zeichen."""
    teile = ["<b>%s</b>" % s.e(_titel(x)), _kind(x)]
    z = _uhrzeit(x)
    if z:
        teile.append("<span class='leise'>%s</span>" % s.e(z))
    if x.get("betrifft_kurz"):
        teile.append("<span class='leise'>betrifft %s</span>" % s.e(x["betrifft_kurz"]))
    return "<li>%s%s</li>" % (" · ".join(teile), b.info(_kurzinfo(x)))


def _tage_spalten(tage, jetzt):
    heute = datetime.date.fromtimestamp(jetzt)
    t = []
    for tag in tage:
        d = _datum(tag["tag"])
        eintraege = tag.get("eintraege") or []
        fest = [x for x in eintraege if x.get("art") != "muster"]
        muster = [x for x in eintraege if x.get("art") == "muster"]
        zeilen = [_eintrag_woche(x) for x in fest + muster[:MUSTER_JE_TAG]]
        if len(muster) > MUSTER_JE_TAG:
            zeilen.append("<li><a href='%s'>+%d Preisfenster</a></li>" % (s.e(ADRESSE + "?r=termine&a=preisfenster"), len(muster) - MUSTER_JE_TAG))
        t.append("<li class='%s'><div class='tag'><b>%s</b>%s%s</div>%s</li>" % (
            "heute" if d == heute else "", WOCHENTAG_KURZ[d.weekday()], s.e(_tag(tag["tag"], False)), " · heute" if d == heute else "",
            ("<ul>%s</ul>" % "".join(zeilen)) if zeilen else "<div class='nichts'>–</div>"))
    return "<ol class='woche'>%s</ol>" % "".join(t)


def _danach(tage):
    """Die drei Wochen nach den sieben Tagen als Tabelle; ein mehrtaegiger Termin steht nur am ersten Tag."""
    zeilen, gesehen = [], set()
    for tag in tage:
        for x in tag.get("eintraege") or ():
            schluessel = x.get("kennung") or (x.get("titel"), tag["tag"])
            if schluessel in gesehen:
                continue
            gesehen.add(schluessel)
            zeilen.append(b.zeile((_tag(tag["tag"]), tag["tag"]), b.Html(s.e(_titel(x)) + b.info(_kurzinfo(x))), _kind(x),
                                  _uhrzeit(x, "offen"), x.get("betrifft_kurz")))
    return b.tabelle([b.spalte("Tag"), b.spalte("Termin"), b.spalte("Art", "zustand", ARTEN_INFO), b.spalte("Uhrzeit"), b.spalte("betrifft")],
                     zeilen, leer_text="In den drei Wochen danach steht nichts fest.", sortierbar=True, kennung="danach")


def _versuch_verweis(con):
    """Eine Zeile: der Marktversuch steht unter Analysen › Versuche (Versuchsaufbau und Beobachtungsgruppen gehoeren nicht in den Kalender)."""
    from .. import abfragen
    try:
        versuche = abfragen.versuche(con)
    except Exception:
        return ""
    if not versuche:
        return ""
    arten = {x.get("kennung"): x.get("ereignis_art") for _, _, x in wochenplan.kalender(con)}
    namen = []
    for v in versuche:
        art = arten.get(v.get("ereignis")) if isinstance(v, dict) else None
        namen.append(("Marktversuch zur %s" % art) if art else ("Marktversuch „%s“" % b.kuerze((v or {}).get("titel") or (v or {}).get("kennung") or "?", 40)))
    text = namen[0] if len(namen) == 1 else "%d Marktversuche" % len(namen)
    return "<p class='unter-tabelle'><a class='weiter' href='%s'>%s → Analysen</a></p>" % (s.e(VERSUCHE_ADRESSE), s.e(text))


def reiter_woche(con, konfig, jetzt, q):
    plan = wochenplan.plan(con, konfig, jetzt, tage=7 + TAGE_DANACH)
    woche, spaeter = plan[:7], plan[7:]
    t = ["<section class='block'><h2>Diese Woche%s</h2>" % b.info(WOCHE_INFO + " " + ARTEN_INFO)]
    if any(d.get("eintraege") for d in woche):
        t.append(_tage_spalten(woche, jetzt))
    else:
        t.append(b.leer("Diese Woche steht nichts fest."))
    t.append("</section><section class='block'><h2>Danach%s</h2>%s</section>" % (
        b.info("Die drei Wochen nach diesen sieben Tagen: Fristen, Raidabende und Termine. Preisfenster gibt es nur für die laufende Woche."),
        _danach(spaeter)))
    t.append(_teil("Versuch", _versuch_verweis, con))
    return "".join(t)


# ---------------------------------------------------------------------------
# Reiter Termine
# ---------------------------------------------------------------------------

FILTER = (("", "alle"), ("kalender", "Kalender"), ("fristen", "Fristen"), ("preisfenster", "Preisfenster"))


def _dl(paare):
    return b.Html("<dl>%s</dl>" % "".join("<dt>%s</dt><dd>%s</dd>" % (s.e(k), v if isinstance(v, b.Html) else s.e(v)) for k, v in paare if v not in (None, "", [])))


def _termin_detail(x):
    """Aufklappzeile: alles, was die alte Seite /termine und /woche zum Eintrag zeigten."""
    if x.get("herkunft") == "kalender":
        paare = [("Titel", x.get("titel")), ("Kurz", x.get("kurz")), ("Anmerkung", x.get("anmerkung")), ("Art in der Datei", x.get("ereignis_art")),
                 ("Gilt für", x.get("markt")), ("Uhrzeit, Zeitzone", "%s, %s" % (x.get("uhrzeit") or "offen", x.get("zeitzone") or "offen")),
                 ("Ende", _tag(x["ende"]) if x.get("ende") else None), ("Sicherheit in der Datei", x.get("sicherheit")),
                 ("Quelle", x.get("quelle_adresse")), ("Abgerufen", x.get("abgerufen")),
                 ("Beobachtungsgruppen", ", ".join(x.get("betrifft_gruppen") or ()) or None),
                 ("Betrifft in der Datei", ", ".join(x.get("betrifft") or ()) or None),
                 ("Bekannt seit", b.Html(s.e(s.uhr(x["erstmals"], True)) + b.info(BEKANNT_INFO)) if x.get("erstmals") else None),
                 ("Fassung", ("%d seit %s" % (x["fassung"], s.uhr(x["bekannt_seit"]))) if (x.get("fassung") or 0) > 1 and x.get("bekannt_seit") else None),
                 ("Kennung", x.get("kennung"))]
    else:
        paare = [("Titel", x.get("titel")), ("Stand", x.get("text")), ("Quelle", x.get("quelle"))]
    return _dl(paare)


def _art_spalte(x):
    if x.get("herkunft") in MUSTER:
        return "Preisfenster"
    if x.get("art") == "frist":
        return "Frist"
    return x.get("ereignis_art") or "Termin"


def _passt(x, a):
    if a == "kalender":
        return x.get("herkunft") == "kalender"
    if a == "fristen":
        return x.get("art") == "frist"
    if a == "preisfenster":
        return x.get("herkunft") in MUSTER
    return True


def _kalender_gelesen(con):
    try:
        z = con.execute("SELECT MAX(bekannt_seit) FROM konfig_version WHERE datei='ereignisse.toml' AND ergebnis='ok'").fetchone()[0]
    except Exception:
        z = None
    return z


def reiter_termine(con, konfig, jetzt, q):
    a = (q or {}).get("a") or ""
    a = a if a in dict(FILTER) else ""
    heute = datetime.date.fromtimestamp(jetzt)
    kalender = wochenplan.kalender(con)
    eintraege = [(beginn, x) for beginn, _, x in kalender]
    # Fristen und Preisfenster aus dem Wochenplan; Kalendereintraege kommen oben schon vollstaendig (auch vergangene)
    for tag in wochenplan.plan(con, konfig, jetzt, tage=TERMINE_TAGE):
        for x in tag.get("eintraege") or ():
            if x.get("herkunft") != "kalender":
                eintraege.append((_datum(tag["tag"]), x))
    kommend = sum(1 for beginn, ende, _ in kalender if ende >= heute)
    zeilen = []
    for beginn, x in sorted(eintraege, key=lambda p: (p[0], p[1].get("art") == "muster", str(p[1].get("titel")))):
        if not _passt(x, a):
            continue
        ende = _datum(x["ende"]) if x.get("ende") else beginn
        datum = _tag(beginn.isoformat()) + ((" – " + _tag(x["ende"])) if x.get("ende") else "")
        zeilen.append(b.zeile((datum, beginn.isoformat()), _uhrzeit(x, "offen"), b.Html("<b>%s</b>%s" % (s.e(b.kuerze(x.get("titel"), 56) if x.get("herkunft") == "kalender" else _titel(x)), b.info(_kurzinfo(x)))),
                              _art_spalte(x), b.beleg(_sicherheit(x)), x.get("betrifft_kurz"), detail=_termin_detail(x), leise=ende < heute))
    gelesen = _kalender_gelesen(con)
    t = ["<section class='block'><h2>Alle Termine%s</h2>" % b.info(TERMINE_INFO)]
    t.append(b.filterleiste([("Art", [(text, ADRESSE + "?r=termine" + (("&a=" + k) if k else ""), k == a) for k, text in FILTER])]))
    zusatz = b.Html("<span class='stand'>%s</span>" % s.e("%d im Kalender, %d %s noch" % (len(kalender), kommend, "kommt" if kommend == 1 else "kommen")))
    t.append(b.tabelle([b.spalte("Datum"), b.spalte("Uhrzeit"), b.spalte("Titel", info="Der Satz am Info-Zeichen erklärt den Termin; alles Weitere unter ▸."),
                        b.spalte("Art", info="Die Art aus ereignisse.toml, eine Frist oder ein beobachtetes Preisfenster (ein Preismuster der letzten Wochen)."),
                        b.spalte("Sicherheit", "zustand", ARTEN_INFO), b.spalte("betrifft")],
                       zeilen, stand=b.datenstand("Kalender gelesen", gelesen, jetzt) if gelesen else None, kopf_zusatz=zusatz,
                       leer_text="Keine Termine." if not a else "Keine Einträge dieser Art.", sortierbar=True, filterbar=True, kennung="termine"))
    t.append("</section>")
    t.append(_teil("Versuch", _versuch_verweis, con))
    return "".join(t)


# ---------------------------------------------------------------------------
# Reiter Ziele
# ---------------------------------------------------------------------------

def _menge(x, wert):
    """Soll, Ist und fehlt: bei Gold ein Betrag, sonst eine Stueckzahl; None bleibt '–'."""
    if wert is None:
        return None
    if x["art"] == "gold":
        return (b.Html(s.e(s.geld(wert))), wert)
    return wert


def reiter_ziele(con, konfig, jetzt, q):
    d = merkliste.stand(con, konfig, jetzt)
    t = ["<section class='block'><h2>Deine Ziele</h2>",
         "<p class='unter-tabelle'><span>Ziele trägst du in <code>merkliste.toml</code> im Projektordner ein.%s%s</span></p>" % (
             b.info(ZIELE_INFO), (" " + b.info(b.Html("<br>".join(s.e(f) for f in d["fehler"])), "%d Hinweis%s zur Datei" % (
                 len(d["fehler"]), "" if len(d["fehler"]) == 1 else "e"))) if d["fehler"] else "")]
    zeilen = []
    for x in d["ziele"]:
        fertig = x["fehlt"] == 0
        detail = [("Art", x["art"]), ("Item", b.item(konfig, x["schluessel"], x["name"], x.get("qualitaet"), x.get("textur")) if x.get("schluessel") else x.get("item")),
                  ("Stand", x["text"]), ("Notiz", x["notiz"])]
        if x["ist"] is None:
            ist = b.beleg("keine Daten", "Den Stand kennt das Programm nicht; du hakst ihn selbst ab.")
        else:
            ist = _menge(x, x["ist"])
        fehlt = (b.Html("<span class='t-gruen'>erreicht</span>"), 0) if fertig else _menge(x, x["fehlt"])
        tage = x["tage"]
        tage_zelle = None if tage is None else ((b.Html("<span class='t-rot'>vorbei</span>"), tage) if tage < 0 else tage)
        zeilen.append(b.zeile(b.Html("<b>%s</b>%s" % (s.e(x["titel"]), b.info(x["notiz"]) if x["notiz"] else "")), _menge(x, x["soll"]), ist, fehlt,
                              x["kosten"] if x["kosten"] is not None else None, (_tag(x["bis"]), x["bis"]) if x["bis"] else None, tage_zelle,
                              detail=_dl(detail), leise=fertig))
    t.append(b.tabelle([b.spalte("Ziel"), b.spalte("Soll", "zahl", "Stückzahl oder Zielwert; bei Gold ein Betrag."),
                        b.spalte("Ist", "zahl", "Bei Items alle Charaktere laut Bestandsaufnahme (eigene Erfassung oder Syndicator), auch Gebundenes; bei Gold alle Charaktere. Ruf, Beruf und Text kennt das Programm nicht."),
                        b.spalte("fehlt", "zahl"),
                        b.spalte("kostet", "geld", "Was der Rest heute kostet, Stück für Stück aus der billigsten Quelle: deine Prüfung am AH, der Händler, "
                                                   "sonst der Mindestpreis der Preisdatei. Leer, wenn das Item gebunden ist oder keinen Preis hat."),
                        b.spalte("bis"), b.spalte("Tage", "zahl", "Tage bis zur Frist.")],
                       zeilen, leer_text="Du hast noch keine Ziele eingetragen.", sortierbar=True, kennung="ziele"))
    t.append("</section>")
    return "".join(t)


# ---------------------------------------------------------------------------
# Die Seite
# ---------------------------------------------------------------------------

BAUER = {"woche": reiter_woche, "termine": reiter_termine, "ziele": reiter_ziele}


def adresse(reiter):
    return ADRESSE if reiter == REITER[0][0] else "%s?r=%s" % (ADRESSE, reiter)


def seite_kalender(con, konfig, jetzt, token=None, reiter="", q=None):
    """Der Bereich Kalender. reiter: woche, termine oder ziele (unbekannt: woche). q: erste Werte der Adressparameter (a: Art im Reiter Termine)."""
    r = reiter if reiter in BAUER else REITER[0][0]
    name = dict(REITER)[r]
    t = ["<h1>Kalender</h1>", b.reiter([(k, titel, adresse(k)) for k, titel in REITER], r), _teil(name, BAUER[r], con, konfig, jetzt, q or {})]
    return s.rahmen("Kalender · %s" % name, "".join(t), neu_laden=NEU_LADEN, nav="kalender")
