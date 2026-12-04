"""Importprotokoll und Marktbericht aus den oeffentlichen Marktdaten: echte Zahlen des Imports, die drei Fallrechnungen, die
Pruefliste und ein kompakter Bericht fuer eine Gegenlesung durch Claude oder ChatGPT (lesbar und als JSON, dieselben Zahlen).

Der Bericht wird nur geschrieben, nie gesendet. Er enthaelt keine Account-, Charakter- und Handelspartnernamen.
"""

import json
import sqlite3
import time

from .. import netz, schranke
from ..sammler import oeffentlich
from . import investition, marktdaten

SCHEMA = "handel-marktbericht/1"
ART_NAME = {"haendler": "unter Händlerwert", "breit": "Markt unter Marktwert", "duenn": "billige Einzelangebote"}


def _uhr(t):
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(t)) if t else "–"


def _g(kupfer):
    """Betrag nach der Geldregel (handel\\geld.py, wie Seite und Spiel)."""
    from handel import geld
    return geld.text(kupfer)


def zahlen(con, konfig, jetzt):
    """Die Zahlen des Importprotokolls. Leer, wenn noch nie importiert wurde."""
    m = marktdaten.markt(con, konfig)
    aus = dict(schalter=netz.an(konfig), quelle=netz.QUELLENANGABE[oeffentlich.ANBIETER], methode=oeffentlich.METHODE, markt=None)
    if m is None:
        return aus
    aus["markt"] = dict(kennung=m["kennung"], schluessel_beim_anbieter=m["schluessel"], name=m["name"], geprueft=m["geprueft"], pruefung=m["pruefung"])
    s = con.execute("SELECT COUNT(*), MIN(quellzeit), MAX(quellzeit), SUM(items) FROM oeff_stand WHERE markt_id=? AND vollstaendig=1", (m["id"],)).fetchone()
    aus["uebersichten"] = dict(anzahl=s[0], erste=s[1], letzte=s[2], unvollstaendig=con.execute(
        "SELECT COUNT(*) FROM oeff_stand WHERE markt_id=? AND vollstaendig=0", (m["id"],)).fetchone()[0])
    letzte = marktdaten.letzter_stand(con, m)
    aus["items_angeboten"] = con.execute("SELECT COUNT(*) FROM oeff_preis WHERE markt_id=? AND aufloesung='h' AND zeit BETWEEN ? AND ?",
                                         (m["id"], letzte["quellzeit"] - 5, letzte["quellzeit"] + 5)).fetchone()[0] if letzte else 0
    aus["alter_s"] = jetzt - letzte["quellzeit"] if letzte else None
    h = con.execute("SELECT COUNT(*), COUNT(DISTINCT item_id), MIN(zeit), MAX(zeit), SUM(herkunft='historie') FROM oeff_preis WHERE markt_id=? AND aufloesung='h'", (m["id"],)).fetchone()
    # Eindeutige Marktstaende: Die Zeitstempel eines Stands weichen zwischen Items um Sekunden ab; Zeiten innerhalb von zehn Minuten sind ein Stand.
    zeiten = [z[0] for z in con.execute("SELECT DISTINCT zeit FROM oeff_preis WHERE markt_id=? AND aufloesung='h' ORDER BY zeit", (m["id"],))]
    staende = []
    for z in zeiten:
        if not staende or z - staende[-1] > 600:
            staende.append(z)
    luecken = [(a, b) for a, b in zip(staende, staende[1:]) if b - a > oeffentlich.LUECKE]
    erwartet = int(round((staende[-1] - staende[0]) / 3600)) + 1 if staende else 0
    aus["stunden"] = dict(item_stunden=h[0], items=h[1], erster=h[2], letzter=h[3], nachgeladen=h[4] or 0, marktstaende=len(staende), erwartet=erwartet,
                          fehlende_stunden=max(0, erwartet - len(staende)), luecken=[dict(von=a, bis=b, stunden=round((b - a) / 3600, 1)) for a, b in luecken],
                          tage=len({z // 86400 for z in staende}))
    d = con.execute("SELECT COUNT(*), COUNT(DISTINCT item_id), MIN(zeit), MAX(zeit) FROM oeff_preis WHERE markt_id=? AND aufloesung='d'", (m["id"],)).fetchone()
    aus["tageswerte"] = dict(anzahl=d[0], items=d[1], erster=d[2], letzter=d[3])
    b = con.execute("SELECT COUNT(*), COUNT(DISTINCT item_id), COALESCE(SUM(abgeschnitten),0), (SELECT COUNT(*) FROM oeff_buch_zeile) FROM oeff_buch WHERE markt_id=?", (m["id"],)).fetchone()
    aus["orderbuecher"] = dict(anzahl=b[0], items=b[1], abgeschnitten=b[2], preisstufen=b[3])
    w = con.execute("SELECT COUNT(*), SUM(hist_geladen IS NOT NULL), SUM(fehler IS NOT NULL) FROM oeff_warteschlange WHERE markt_id=?", (m["id"],)).fetchone()
    aus["warteschlange"] = dict(gesamt=w[0], mit_historie=w[1] or 0, mit_fehler=w[2] or 0,
                                fehler=[dict(item=z[0], text=z[1]) for z in con.execute("SELECT item_id, fehler FROM oeff_warteschlange WHERE markt_id=? AND fehler IS NOT NULL LIMIT 20", (m["id"],))],
                                je_rang={z[0]: z[1] for z in con.execute("SELECT prio, COUNT(*) FROM oeff_warteschlange WHERE markt_id=? GROUP BY prio", (m["id"],))})
    # nur die Marktquelle; die Update-Pruefung (anbieter 'github', Antwort 302 ist dort der Normalfall) zaehlt hier nicht
    n = con.execute("SELECT COUNT(*), COALESCE(SUM(bytes),0), SUM(status IS NULL OR status<>200), MIN(zeit), MAX(zeit) FROM netz_abruf "
                    "WHERE anbieter<>'github'").fetchone()
    aus["abrufe"] = dict(anzahl=n[0], bytes=n[1], ohne_erfolg=n[2] or 0, erster=n[3], letzter=n[4],
                         fehler=[dict(zeit=z[0], status=z[1], ziel=z[2], text=z[3]) for z in con.execute(
                             "SELECT zeit, status, ziel, fehler FROM netz_abruf WHERE anbieter<>'github' AND (status IS NULL OR status<>200) "
                             "ORDER BY id DESC LIMIT 10")])
    laeufe = []
    for z in con.execute("SELECT beginn, ende, ausloeser, ergebnis FROM oeff_lauf ORDER BY id"):
        e = json.loads(z["ergebnis"]) if z["ergebnis"] else {}
        w2, u = e.get("warteschlange") or {}, e.get("uebersicht") or {}
        laeufe.append(dict(beginn=z["beginn"], dauer_s=e.get("dauer_s"), ausloeser=z["ausloeser"], abrufe=e.get("abrufe"), bytes=e.get("bytes"),
                           neuer_stand=bool(u.get("neu")), items=w2.get("bearbeitet"), stunden=w2.get("stunden"), buecher=w2.get("buecher"), ausfall=e.get("ausfall"),
                           abgebrochen=z["ende"] is None))
    aus["laeufe"] = laeufe
    # Speicher: Zeilenzahl mal gemessene mittlere Zeilengroesse waere geschaetzt; gemessen wird die Datei vor dem ersten Import und jetzt.
    vorher = con.execute("SELECT wert FROM meta WHERE schluessel='oeff_db_bytes_vorher'").fetchone()
    try:
        jetzt_bytes = konfig.db_pfad.stat().st_size
    except OSError:
        jetzt_bytes = None
    aus["speicher"] = dict(db_bytes=jetzt_bytes, db_bytes_vor_import=int(vorher[0]) if vorher else None)
    aus["gleich_tsm"] = con.execute("SELECT COUNT(*) FROM oeff_stand WHERE markt_id=? AND gleich_tsm IS NOT NULL AND gleich_tsm<=?", (m["id"], oeffentlich.GLEICHER_STAND)).fetchone()[0]
    return aus


def status_text(con, konfig, jetzt):
    z = zahlen(con, konfig, jetzt)
    if z["markt"] is None:
        return "Schalter 2: %s. Es wurde noch nichts importiert. Aufruf: %s" % ("an" if z["schalter"] else "aus", _konfig.befehl("import"))
    s, u = z["stunden"], z["uebersichten"]
    t = ["Schalter 2 (oeffentliche Quellen): %s" % ("an" if z["schalter"] else "aus"),
         "Quelle: %s, Markt %s (%s), Anker geprueft: %s" % (z["quelle"], z["markt"]["kennung"], z["markt"]["name"], _uhr(z["markt"]["geprueft"]) if z["markt"]["geprueft"] else "NEIN"),
         "Marktuebersichten: %d, letzte %s (%d Items angeboten)" % (u["anzahl"], _uhr(u["letzte"]), z["items_angeboten"]),
         "Stundenhistorie: %s bis %s, %d Marktstaende an %d Tagen, %d Item-Stunden fuer %d Items, %d fehlende Stunden" % (
             _uhr(s["erster"]), _uhr(s["letzter"]), s["marktstaende"], s["tage"], s["item_stunden"], s["items"], s["fehlende_stunden"]),
         "Tageswerte: %d fuer %d Items; Orderbuecher: %d mit %d Preisstufen" % (z["tageswerte"]["anzahl"], z["tageswerte"]["items"], z["orderbuecher"]["anzahl"], z["orderbuecher"]["preisstufen"]),
         "Warteschlange: %d Items, %d mit Historie, %d mit Fehler" % (z["warteschlange"]["gesamt"], z["warteschlange"]["mit_historie"], z["warteschlange"]["mit_fehler"]),
         "Abrufe bisher: %d (%d ohne Erfolg), %.1f MB" % (z["abrufe"]["anzahl"], z["abrufe"]["ohne_erfolg"], z["abrufe"]["bytes"] / 1e6)]
    return "\n".join(t)


def baue(con, konfig, jetzt):
    """Alles fuer Importprotokoll und Marktbericht als ein dict (auch der Inhalt von marktbericht.json)."""
    m = marktdaten.markt(con, konfig)
    d = dict(schema=SCHEMA, erstellt=jetzt, erstellt_text=_uhr(jetzt), zeitzone="Ortszeit des Rechners (Deutschland)", einheit="Kupfer je Stück, wenn nichts anderes dasteht",
             import_=zahlen(con, konfig, jetzt), faelle=None, chancen=[], herstellen=[], knappheit=[], pruefliste=[], verworfen={}, hypothese=None)
    if m is None or marktdaten.letzter_stand(con, m) is None:
        return d
    u = marktdaten.uebersicht(con, m)
    liste, verworfen = marktdaten.chancen(con, konfig, jetzt, m, u)
    geprueft = bool(m.get("geprueft"))
    d["geprueft"] = geprueft
    d["chancen"] = liste[:15] if geprueft else []
    d["chancen_gesamt"] = len(liste)
    d["verworfen"] = verworfen
    d["herstellen"] = marktdaten.herstellchancen(con, konfig, m, u, 15)
    d["knappheit"] = marktdaten.knappheit(con, konfig, m, jetzt)
    d["pruefliste"] = marktdaten.pruefliste(con, konfig, jetzt, m, u) if geprueft else []
    d["faelle"] = dict(schmied=marktdaten.fall_schmied(con, konfig, jetzt, None, 1, m, u, alle=True),
                       raidkorb=marktdaten.fall_raidkorb(con, konfig, jetzt, m, u),
                       gelegenheit=marktdaten.fall_gelegenheit(con, konfig, jetzt, m, u))
    korb = d["faelle"]["raidkorb"]
    if korb and korb.get("verlauf"):
        korb = dict(korb)
        korb["verlauf_punkte"] = len(korb["verlauf"])
        korb["verlauf"] = korb["verlauf"][-48:]           # im Bericht nur die letzten zwei Tage; alles steht in der Datenbank
        d["faelle"]["raidkorb"] = korb
    d["investition"] = investition.durchlauf(con, konfig, jetzt, m=m, u=u)
    d["hypothese"] = hypothese(con, konfig, m, jetzt)
    d["ausgang"] = marktdaten.chancen_ausgang(con, konfig, jetzt, m)
    d["fehlende_daten"] = fehlende_daten(con, konfig, d)
    return d


def hypothese(con, konfig, m, jetzt):
    """Eine pruefbare Vermutung fuer die kommende Woche, vorab mit dem, was sie widerlegt. Gerechnet wird spaeter aus denselben Reihen."""
    korb = [i for i, _, _ in marktdaten.raidkorb_liste(con, konfig)[1]]
    if not korb:
        return None
    werte = {}
    for i in korb:
        r = [p for p in marktdaten.reihe(con, m, i, "h", jetzt - 7 * 86400) if p["p10"]]
        if r:
            import statistics
            werte[i] = dict(p10_median_7_tage=int(statistics.median(p["p10"] for p in r)), menge_median_7_tage=int(statistics.median(p["menge"] or 0 for p in r)), punkte=len(r))
    termin = con.execute("SELECT titel, beginn FROM ereignis WHERE entfernt_seit IS NULL ORDER BY beginn LIMIT 1").fetchone()
    return dict(
        text="Bis zum Abend vor der Raidöffnung steigt das 10. Perzentil der Korbwaren im Median um mindestens 15 % gegenüber dem Median der sieben Tage vor diesem Bericht, "
             "und die gelistete Menge fällt. Die Vergleichsgruppe K der Beobachtungsliste steigt im selben Zeitraum um weniger als die Hälfte davon.",
        widerlegt_wenn="der Anstieg der Korbwaren unter 15 % bleibt, die Menge nicht fällt oder die Vergleichsgruppe K ebenso stark steigt. "
                       "Ein gemeinsamer Anstieg allein belegt keine Ursache; ein einzelner Raidstart ist ein einzelner Fall.",
        termin=dict(titel=termin["titel"], beginn=termin["beginn"]) if termin else None, grundlinie=werte, festgehalten=jetzt)


def beruf_wort(beruf):
    """Ein Beruf (Schluessel wie rezept_alle.beruf oder englischer Name) auf Deutsch; unbekannte bleiben, wie sie sind."""
    from .berufleveln import BERUF_WORT
    return BERUF_WORT.get(marktdaten.beruf_schluessel(beruf).replace("-", " "), beruf or "unbekanntem Beruf")


def ungelernte_startrezepte(con, konfig):
    """Rezepte aus [quellen] start_rezepte, die in der Rezeptliste stehen, aber laut rezept_kann kein eigener Charakter kennt:
    [(Name, Beruf)]. Ohne Startrezepte oder ohne die Tabellen leer."""
    aus = []
    for n in konfig["quellen"]["start_rezepte"]:
        try:
            z = con.execute("SELECT r.name, r.beruf, EXISTS (SELECT 1 FROM rezept_kann k JOIN rezept_alle a ON a.zauber=k.zauber WHERE a.name=r.name COLLATE NOCASE) "
                            "FROM rezept_alle r WHERE r.name=? COLLATE NOCASE LIMIT 1", (n,)).fetchone()
        except sqlite3.OperationalError:
            return []             # Datenbank ohne Rezepttabellen
        if z and not z[2]:
            aus.append((z[0], z[1]))
    return aus


def fehlende_daten(con, konfig, d):
    aus = ["Primärquelle „Auction House Open Data“: Unter tk.gg antwortet /api/markets mit HTTP 404 (die Seite ist ein privater Blog). "
           "Die Adresse des Dienstes fehlt; importiert wurde aus der Zweitquelle Forever AH.",
           "Preisstufen rückwirkend: Der Anbieter liefert für die Vergangenheit nur Mindestpreis, 10. Perzentil, Median und Mittel je Stunde. "
           "Mengen je Preisstufe gibt es nur für den Augenblick des Abrufs; frühere Korbpreise sind deshalb mit dem 10. Perzentil genähert.",
           "Fremde Verkäufe: „verkauft je Tag“ ist beim Anbieter geschätzt (verschwundene Auktionen mit mindestens zwei Stunden Restzeit) und enthält Abbrüche und Umlisten.",
           "Varianten: Der Anbieter führt Zufallsverzauberungen unter einer Item-Nummer. Waffen und Rüstung ab „ungewöhnlich“ sind deshalb von Chancen ausgeschlossen."]
    for name, beruf in ungelernte_startrezepte(con, konfig):
        aus.append("%s: Laut den gelesenen Berufsdaten kennt keiner der eigenen Charaktere das Rezept. Der Vergleich „fertig kaufen oder selbst herstellen“ "
                   "bleibt offen, bis ein Charakter mit %s einmal eingeloggt war und das Rezept gelesen ist." % (name, beruf_wort(beruf)))
    s = d["import_"].get("stunden") or {}
    if s.get("fehlende_stunden"):
        aus.append("In der Stundenhistorie des Anbieters fehlen %d Stunden (%s)." % (s["fehlende_stunden"], ", ".join(
            "%s bis %s" % (_uhr(l["von"]), _uhr(l["bis"])) for l in s["luecken"][:5])))
    w = d["import_"].get("warteschlange") or {}
    if w.get("gesamt", 0) > w.get("mit_historie", 0):
        aus.append("%d Items der Warteschlange haben noch keine Einzelhistorie." % (w["gesamt"] - w["mit_historie"]))
    aus.append("Angel- und Farmsitzungen: FishFry.lua ist vorhanden (Felder je Sitzung: zone, created, lastStarted, endFishing, itemOrder mit Item-Nummern). "
               "Ein Parser dafür ist nicht gebaut; Gold je aktiver Stunde aus Sitzungen fehlt deshalb weiterhin.")
    return aus


# ---------------------------------------------------------------------------
# Als Markdown
# ---------------------------------------------------------------------------

def protokoll_md(d):
    z = d["import_"]
    t = ["# Importprotokoll öffentliche Marktdaten", "", "Stand: %s. Alle Zeiten in deutscher Ortszeit, alle Preise in Kupfer je Stück (1 g = 10.000 Kupfer)." % d["erstellt_text"], ""]
    if z["markt"] is None:
        return "\n".join(t + ["Noch nichts importiert. Schalter 2 ist %s." % ("an" if z["schalter"] else "aus")])
    p, s, u = z["markt"]["pruefung"] or {}, z["stunden"], z["uebersichten"]
    t += ["## Quelle und Markt", "",
          "- Quelle: %s. Schalter 2 ist %s. Methodenfassung des Imports: `%s`." % (z["quelle"], "an" if z["schalter"] else "aus", z["methode"]),
          "- Marktschlüssel: `%s` (Region-Ruleset-Haus), beim Anbieter `house_key %s`, „%s“." % (z["markt"]["kennung"], z["markt"]["schluessel_beim_anbieter"], z["markt"]["name"]),
          "- Ankerprüfung: %s. Geprüft: %s." % (p.get("text", "noch keine"), _uhr(z["markt"]["geprueft"]) if z["markt"]["geprueft"] else "**nicht bestanden oder nicht prüfbar**"),
          "- Preisdefinition: %s." % p.get("einheit", "–"), ""]
    if p.get("anker"):
        t += ["| Ankeritem | Quellzeit | öffentlich: Mindestpreis | TSM: Mindestpreis | Abweichung | öffentlich: Auktionen | TSM: Auktionen | gelistete Stück |", "|---|---|---|---|---|---|---|---|"]
        for a in p["anker"]:
            t.append("| %s (%d) | %s | %s | %s | %s | %s | %s | %s |" % (a["name"], a["item"], _uhr(p["quellzeit"]), a["oeff_min"], a["tsm_min"], a["abweichung"], a["oeff_auktionen"],
                                                                    a["tsm_auktionen"], a["oeff_menge"]))
        t += ["", "Beide Seiten lesen denselben stündlichen Stand von Blizzard: %d Sekunden Abstand zwischen Quellzeit und TSM-`downloadTime`. "
              "Derselbe Stand zählt in Auswertungen einmal; %d der gespeicherten Marktübersichten decken sich mit einem TSM-Stundenstand." % (p.get("abstand_s") or 0, z["gleich_tsm"]), ""]
    sp = z["speicher"]
    t += ["## Was gespeichert ist", "",
          "| Größe | Wert |", "|---|---|",
          "| Marktübersichten (ganzes AH) | %d, erste %s, letzte %s, %d unvollständig |" % (u["anzahl"], _uhr(u["erste"]), _uhr(u["letzte"]), u["unvollstaendig"]),
          "| Items im letzten Marktstand | %d angeboten |" % z["items_angeboten"],
          "| Frühester und letzter Stundenstand | %s bis %s |" % (_uhr(s["erster"]), _uhr(s["letzter"])),
          "| Eindeutige Marktstände | %d an %d Tagen (erwartet bei lückenloser Stundenfolge: %d) |" % (s["marktstaende"], s["tage"], s["erwartet"]),
          "| Item-Stunden | %d für %d Items, davon %d nachgeladen |" % (s["item_stunden"], s["items"], s["nachgeladen"]),
          "| Fehlende Stunden beim Anbieter | %d%s |" % (s["fehlende_stunden"], (": " + "; ".join("%s bis %s (%s h)" % (_uhr(l["von"]), _uhr(l["bis"]), l["stunden"]) for l in s["luecken"])) if s["luecken"] else ""),
          "| Tageswerte | %d für %d Items, %s bis %s |" % (z["tageswerte"]["anzahl"], z["tageswerte"]["items"], _uhr(z["tageswerte"]["erster"]), _uhr(z["tageswerte"]["letzter"])),
          "| Orderbücher (Preisstufen mit Stückzahl) | %d für %d Items, %d Preisstufen, %d abgeschnitten |" % (
              z["orderbuecher"]["anzahl"], z["orderbuecher"]["items"], z["orderbuecher"]["preisstufen"], z["orderbuecher"]["abgeschnitten"]),
          "| Warteschlange | %d Items, %d mit Historie, %d mit Fehler |" % (z["warteschlange"]["gesamt"], z["warteschlange"]["mit_historie"], z["warteschlange"]["mit_fehler"]),
          "| Abrufe | %d, davon %d ohne Erfolg, %.1f MB empfangen |" % (z["abrufe"]["anzahl"], z["abrufe"]["ohne_erfolg"], z["abrufe"]["bytes"] / 1e6),
          "| Datenbank | %s%s |" % (("%.1f MB" % (sp["db_bytes"] / 1e6)) if sp["db_bytes"] else "–",
                                 (", vor dem ersten Import %.1f MB" % (sp["db_bytes_vor_import"] / 1e6)) if sp["db_bytes_vor_import"] else ""), ""]
    t += ["## Läufe", "", "| Beginn | Auslöser | Laufzeit | Abrufe | MB | neuer Marktstand | Items | neue Stundenpunkte | Orderbücher | Ausfall |", "|---|---|---|---|---|---|---|---|---|---|"]
    for l in z["laeufe"]:
        t.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            _uhr(l["beginn"]), l["ausloeser"], ("%.0f s" % l["dauer_s"]) if l["dauer_s"] is not None else ("abgebrochen" if l["abgebrochen"] else "–"), l["abrufe"] if l["abrufe"] is not None else "–",
            ("%.1f" % (l["bytes"] / 1e6)) if l["bytes"] else "–", "ja" if l["neuer_stand"] else "nein", l["items"] if l["items"] is not None else "–",
            l["stunden"] if l["stunden"] is not None else "–", l["buecher"] if l["buecher"] is not None else "–", l["ausfall"] or "–"))
    t += [""]
    if z["abrufe"]["fehler"]:
        t += ["## Abrufe ohne Erfolg", ""] + ["- %s: HTTP %s, %s (%s)" % (_uhr(f["zeit"]), f["status"] if f["status"] is not None else "keine Antwort", f["text"], f["ziel"]) for f in z["abrufe"]["fehler"]] + [""]
    t += ["## Fehlstellen", ""] + ["- " + x for x in d.get("fehlende_daten", [])] + [""]
    return "\n".join(t)


def _kauf_md(k, seite=False):
    """Kosten eines Zukaufs mit ihrer Herkunft. seite: Die Herkunft steht in {{...}}; das Fenster macht daraus ein aufklappbares Detail."""
    herkunft = k["text"] + ((", Stand " + _uhr(k["zeit"])) if k.get("zeit") else "")
    if seite:
        return "%s%s {{%s}}" % (_g(k["kupfer"]), " – erneut prüfen" if k.get("alt") else "", herkunft)
    return "%s (%s)" % (_g(k["kupfer"]), herkunft)


URTEIL = {"lohnt": "Herstellen lohnt nach beiden Preisen" , "lohnt_nicht": "Herstellen lohnt nicht", "offen": "nicht rechenbar: kein Verkaufspreis",
          "unvollstaendig": "offen: Die Charge ist nicht vollständig bepreist", "verkaufspreis_pruefen": "Verkaufspreis prüfen: Die beiden Preise widersprechen sich"}


BERICHT_REZEPTE = 12            # so viele Rezepte des Durchlaufs stehen im lesbaren Bericht; alle stehen im JSON
URTEIL_KURZ = {"lohnt": "„geht auf“", "lohnt_nicht": "„geht nicht auf“", "verkaufspreis_pruefen": "„Verkaufspreis prüfen“", "offen": "„kein Verkaufspreis“",
               "unvollstaendig": "„nicht vollständig bepreist“", "budget_zu_klein": "„Budget zu klein“", "nebensache": "„zu klein oder Absatz unglaubwürdig“"}


def kopf_investition(inv):
    """Womit der Durchlauf gerechnet hat: Raidbedarf, Gold, Zahl der Kandidaten. Als Markdown-Zeilen."""
    t = []
    r = inv.get("raid")
    if r and r["echt"] and r["abgezogen"]:
        t.append("- Raidbedarf zuerst: %s für %s gehen vorher vom Budget ab (%s)." % (_g(r["abgezogen"]), ", ".join("%d × %s" % (z["fehlt"], z["name"]) for z in r["zeilen"]) or "nichts", r["herkunft"]))
    elif r and r["echt"]:
        t.append("- Raidbedarf: Für den angelegten Raid %s." % ("fehlt heute nichts" if not r["einkauf"] else "würde der Einkauf %s kosten; abgezogen ist nichts, weil raid_zuerst aus ist" % _g(r["einkauf"])))
    elif r:
        t.append("- Raidbedarf: kein Raid angelegt. Der Beispielkorb aus der Einstellung würde heute %s kosten; abgezogen ist nichts." % _g(r["einkauf"]))
    g = inv.get("gold")
    if g:
        t.append("- Gold laut letzter Lesung: %s hat %s (Stand %s)%s. Alle Charaktere zusammen: %s.%s" % (
            g["charakter"], _g(g["kupfer"]), _uhr(g["zeit"]), "" if g["festgelegt"] else ", der reichste Charakter, weil [investition] charakter leer ist oder nicht passt", _g(g["summe"]),
            (" **Das Budget von %s liegt über diesem Gold.**" % _g(inv["budget"])) if inv["budget"] > g["kupfer"] else ""))
    else:
        t.append("- Gold: kein Goldstand eines Charakters bekannt; das Budget ist nicht gegen echtes Gold geprüft.")
    if inv.get("kandidaten"):
        t.append("- Gerechnet: %d Rezepte, davon %d aus der Vorauswahl der Rezepte eigener Charaktere (%d ms)." % (inv["gerechnet"], inv["kandidaten"], inv.get("dauer_ms", 0)))
    return t + [""]


def wochentag_text(w):
    """Die Wochentage eines Rezepts in einem Satz: was als Muster gilt und was nur eine Hypothese ist."""
    teile = []
    zutat = (w or {}).get("zutat") or {}
    for name, d in (("Produkt", (w or {}).get("produkt")), (zutat.get("name"), zutat.get("muster"))):
        if not name:
            continue
        if not d:
            teile.append("%s: noch kein voller Tag Preisverlauf" % name)
            continue
        muster = ["%s %+.0f %% (%d Tage)" % (x["name"], x["prozent"], x["n"]) for x in d["je"] if x["muster"]]
        staerkste = max(d["je"], key=lambda x: abs(x["prozent"]))
        teile.append("%s über %d Tage: %s" % (name, d["tage"], ("Muster " + ", ".join(muster)) if muster else
                                               "kein Muster; größte Abweichung %s %+.0f %% als Hypothese (%d Tag%s, Streuung ± %.0f %%)" % (
                                                   staerkste["name"], staerkste["prozent"], staerkste["n"], "" if staerkste["n"] == 1 else "e", staerkste["streuung"])))
    return ("Wochentage, Mindestpreis gegen den Median aller Tage – " + "; ".join(teile) + ".") if teile else ""


def erfolg_md(inv):
    """Die Erfolgskontrolle: was aus frueheren Rechnungen wurde, je Urteil."""
    t = ["### Erfolgskontrolle früherer Rechnungen", "",
         "Historische Simulation, kein Abschluss: „aufgegangen“ heißt, dass der Einkauf sich gerechnet hätte, wenn alle Stück zum Median der späteren billigsten Angebote "
         "(minus 1 Kupfer, nach Provision) verkauft worden wären. Angebotspreise sind keine Verkaufspreise. Ein Fall ist ein Rezept an einem Tag.", ""]
    je = inv.get("erfolg") or {}
    if not any(z["faelle"] or z["offen"] or z["ohne_daten"] for z in je.values()):
        return t + ["Noch keine Fälle: Die Rechnungen werden ab jetzt zu jedem Marktstand festgehalten und frühestens nach 24 Stunden gemessen.", ""]
    t += ["| Urteil damals | entschiedene Fälle | später aufgegangen | nicht aufgegangen | noch offen | ohne späteren Preis |", "|---|---|---|---|---|---|"]
    for urteil, z in sorted(je.items()):
        t.append("| %s | %d | %s | %d | %d | %d |" % (URTEIL_KURZ.get(urteil, urteil), z["faelle"],
                                                     ("%d (%d %%)" % (z["aufgegangen"], round(100 * z["aufgegangen"] / z["faelle"]))) if z["faelle"] else "0", z["nicht"], z["offen"], z["ohne_daten"]))
    return t + [""]


def ablauf_text(ab):
    """Robs eigene Erfahrung mit einem Produkt in einem Satz, oder ein leerer Text, wenn er es noch nie eingestellt hat."""
    if not ab or not (ab["verkauft"] or ab["abgelaufen"]):
        return ""
    n = ab["verkauft"] + ab["abgelaufen"]
    if ab["p"] is None:
        return "Deine eigenen Auktionen: %d verkauft, %d abgelaufen; für eine eigene Quote zu wenig (ab %d)." % (ab["verkauft"], ab["abgelaufen"], marktdaten.rechnen.EIGEN_AB)
    return ("Deine eigenen Auktionen: %d von %d verkauft, %d abgelaufen. Gerechnet mit %d %% Verkaufschance je Einstellung; "
            "dafür sind %s verlorene Einstellgebühren abgezogen." % (ab["verkauft"], n, ab["abgelaufen"], round(100 * ab["p"]), _g(ab["verloren"])))


def ablauf_md(ab):
    text = ablauf_text(ab)
    return ("- " + text) if text else ""


def investition_md(inv):
    """Der Investitionsdurchlauf als Abschnitt des Marktberichts."""
    if not inv:
        return []
    t = ["## Investitionsdurchlauf: %s Budget, leeres Inventar" % _g(inv["budget"]), "",
         "Je Rezept für sich mit dem ganzen Budget gerechnet. Zugeteilt: %s, frei: %s. Nichts davon ist eine Kaufempfehlung ohne Prüfung am AH." % (_g(inv["gebunden"]), _g(inv["frei"])), ""]
    t += kopf_investition(inv)
    t += [
         "| Rezept | Urteil | Herstellungen | Einkauf | Einstand je Stück | Verkauf mindestens | billigstes Angebot | Überschuss mit Angebotspreis | mit eigenem Median | begrenzt durch | Historie |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    gezeigt = [x for nr, x in enumerate(inv["rezepte"]) if nr < BERICHT_REZEPTE or x.get("fest")]
    for x in gezeigt:
        if x["urteil"] == "unbekannt":
            t.append("| %s | %s | – | – | – | – | – | – | – | – | – |" % (x["rezept"], investition.URTEIL[x["urteil"]]))
            continue
        t.append("| %s | %s%s | %d | %s | %s | %s | %s | %s | %s | %s | %d Tage, %d Freitage |" % (
            x["rezept"], investition.URTEIL[x["urteil"]], {"gewaehlt": " (im Budget)", "wartet": " (wartet auf freie Kasse)"}.get(x["status"], ""), x["n"], _g(x["kosten"]),
            _g(x["einstand"]), _g(x["mindestpreis"]), _g(x["produkt"].get("min")), _g(x["ueberschuss_markt"]), _g(x["ueberschuss_eigen"]),
            {"budget": "Budget", "orderbuch": "Angebot am AH", "absatz": "vorsichtigen Absatz (%d Stück)" % x["hoechstens"]}[x["begrenzt_durch"]], x["tage"], x["freitage"]))
    t += [""]
    if len(inv["rezepte"]) > len(gezeigt):
        t += ["%d weitere gerechnete Rezepte stehen in `marktbericht.json`." % (len(inv["rezepte"]) - len(gezeigt)), ""]
    for x in gezeigt:
        if x["urteil"] == "unbekannt":
            t += ["- **%s:** %s" % (x["rezept"], x["satz"])]
            continue
        t += ["- **%s:** %s Zutaten: %s.%s%s%s" % (x["rezept"], x["satz"], "; ".join("%d × %s für %s (%s)" % (z["menge"], z["name"], _g(z["kupfer"]), z["text"]) for z in x["teile"]),
                                               " Absatzschätzung unsicher: mehr als das Dreifache des Bestands, Umlisten zählt mit." if x["absatz_unsicher"] else "",
                                               (" " + x["bilanz"]["text"]) if x.get("bilanz") else "", (" " + wochentag_text(x["wochentag"])) if x.get("wochentag") else "")]
    t += [""] + erfolg_md(inv)
    return t + [""]


def bericht_md(d, seite=False):
    """Der Marktbericht als Markdown. seite: fuer das Fenster, mit der Herkunft der Zahlen als aufklappbarem Detail."""
    t = ["# Marktbericht für die Gegenlesung", "", "Stand: %s. Preise und Gewinne hat das Programm gerechnet; ein Modell soll sie nicht neu rechnen, sondern prüfen, "
         "einordnen und widersprechen. Dieselben Zahlen stehen in `marktbericht.json`." % d["erstellt_text"], "",
         "Beispielfrage: „Welche drei Waren sollte Rob beim nächsten AH-Besuch prüfen, für welche Menge und bis zu welchem Stückpreis?“", ""]
    z = d["import_"]
    if z["markt"] is None or not d.get("faelle"):
        return "\n".join(t + ["Es gibt noch keine importierten Marktdaten."])
    s = z["stunden"]
    alt = z.get("alter_s")
    t += ["## Datenlage", "",
          "- Quelle %s, Markt `%s`. Letzter Marktstand %s%s." % (z["quelle"], z["markt"]["kennung"], _uhr(z["uebersichten"]["letzte"]),
                                                               " – **älter als 2,5 Stunden, für Entscheidungen zu alt**" if alt and alt > marktdaten.ALT_AB else ""),
          "- Historie: %d Marktstände an %d Tagen (%s bis %s), %d fehlende Stunden. Einzelhistorie für %d Items, das ganze AH nur für die selbst geholten Marktstände (%d)." % (
              s["marktstaende"], s["tage"], _uhr(s["erster"]), _uhr(s["letzter"]), s["fehlende_stunden"], z["warteschlange"]["mit_historie"], z["uebersichten"]["anzahl"]),
          "- Ankerprüfung gegen TSM: %s." % ((z["markt"]["pruefung"] or {}).get("text", "–")), ""]
    t += investition_md(d.get("investition"))
    f = d["faelle"]
    t += ["## Fall 1: %s gegen Rohverkauf" % ("Schmiedeprodukt" if marktdaten.nur_schmieden([x["beruf"] for x in f["schmied"] or []]) else "Hergestelltes Produkt"), ""]
    for x in f["schmied"] or []:
        p = x["produkt"]
        t += ["### %s (1 Herstellung)" % x["rezept"], "",
              "| Zutat | Bedarf | im Lager frei | Zukauf | Kosten des Zukaufs | Vorstufe selbst |", "|---|---|---|---|---|---|"]
        for zt in x["zutaten"]:
            t.append("| %s | %d | %d | %d | %s | %s |" % (zt["name"], zt["bedarf"], zt["habe"], zt["fehlt"], _kauf_md(zt["kauf"], seite),
                                                       ("%s: %s, spart %s" % (zt["selbst"]["rezept"], _g(zt["selbst"]["kupfer"]), _g(zt["selbst"]["spart"]))) if zt["selbst"] and zt["selbst"]["spart"] > 0 else "–"))
        t += ["",
              "- Zukauf zusammen: **%s**. Eigene Zutaten roh verkauft brächten: **%s** (10. Perzentil minus 5 %% Provision)." % (_g(x["zukauf"]), _g(x["roh"])),
              "- Erlös netto für %d Stück: eigener Verkauf (Median aus %d Stück laut TSM, zuletzt %s) %s · fremde Marktbeobachtung (billigstes Angebot minus 1 Kupfer, Stand %s) %s · Modell (Marktwert des Anbieters) %s." % (
                  x["stueck"], x["verkauf"]["stueck"], _uhr(x["verkauf"]["zuletzt"]), _g(x["erloes"]["eigen"]), _uhr(x["zeit"]), _g(x["erloes"]["markt"]), _g(x["erloes"]["modell"])),
              "- Vorteil des Herstellens gegenüber Rohverkauf: mit dem heutigen Angebotspreis **%s** · mit dem Median deiner eigenen Verkäufe **%s**%s." % (
                  _g(x["vorteil_markt"]), _g(x["vorteil_eigen"]),
                  "" if x["vorteil_eigen"] is not None or not x["vollstaendig"] else " (erst ab %d selbst verkauften Stück, bisher %d)" % (marktdaten.EIGEN_AB, x["verkauf"]["stueck"])),
              "- Urteil: **%s**%s." % (URTEIL[x["urteil"]], (" – es fehlen %s" % ", ".join(x["fehlend"])) if x["fehlend"] else ""),
              "- Risiko: Einstellgebühr %s für 24 Stunden, verloren bei Ablauf. Am AH gelistet: %s Stück in %s Auktionen; geschätzte Verkäufe je Tag %s%s." % (
                  _g(x["gebuehr"]), p.get("menge"), p.get("auktionen"), ("%.0f" % x["absatz"]) if x["absatz"] else "–",
                  " (unsicher: mehr als das Dreifache des Bestands, Umlisten zählt mit)" if x["absatz"] and p.get("menge") and x["absatz"] > 3 * p["menge"] else ""),
              ablauf_md(x.get("ablauf")),
              ("- Offen: " + "; ".join(x["offen"])) if x["offen"] else "- Alle Zutaten sind gedeckt.",
              "- **Zu alt:** Der Marktstand ist älter als 2,5 Stunden." if x["alt"] else "", ""]
    k = f["raidkorb"]
    if k:
        t += ["## Fall 2: Tank-Raidkorb", "", "Korb: %s." % k["herkunft"], "", "| Ware | Soll | Bestand | Einkaufsmenge | Kosten heute |", "|---|---|---|---|---|"]
        for zt in k["zeilen"]:
            t.append("| %s | %d | %d | %d | %s |" % (zt["name"], zt["soll"], zt["habe"], zt["fehlt"], _kauf_md(zt["kauf"], seite)))
        t += ["", "- Einkauf heute zusammen: **%s**%s." % (_g(k["einkauf"]), (" · offen: " + "; ".join(k["offen"])) if k["offen"] else "")]
        if k.get("guenstig"):
            t += ["- Der ganze Korb (volle Sollmengen, 10. Perzentil) kostet heute %s. Über %d Marktstände an %d Tagen: Median %s, am günstigsten %s am %s, am teuersten %s am %s. "
                  "Heute liegt er über %d %% der beobachteten Stände." % (_g(k["soll_wert"]), k["punkte"], k["tage"], _g(k["median"]), _g(k["guenstig"]["kupfer"]), _uhr(k["guenstig"]["zeit"]),
                                                                       _g(k["teuer"]["kupfer"]), _uhr(k["teuer"]["zeit"]), round(100 * k["rang"])),
                  "- Das ist eine Preisersparnis beim Eigenbedarf und kein Handelsgewinn. Frühere Korbpreise sind genähert: Rückwirkend gibt es keine Preisstufen."]
        t += [""]
    gl = f["gelegenheit"]
    t += ["## Fall 3: marktweit entdeckte Gelegenheit", ""]
    if not gl["geprueft"]:
        t += ["Die Ankerprüfung des Markts ist nicht bestanden: keine Hinweise aus diesen Daten.", ""]
    elif gl["chance"] is None:
        t += ["**Verzicht.** Keine Ware übersteht die Regeln. Verworfen wurden: " + "; ".join("%d × %s" % (n, g) for g, n in gl["verworfen"].items()) + ".", ""]
    else:
        c = gl["chance"]
        t += ["**%s** (%s): %s." % (c["name"], ART_NAME[c["art"]], c["grund"]),
              "", "- Menge %d Stück, Kaufgrenze **%s je Stück**, zusammen höchstens **%s**, Einsatz nach heutigem Stand %s, erwarteter Überschuss %s. Absatz: %s." % (
                  c["menge"], _g(c["kaufgrenze"]), _g(c["gesamt"]), _g(c["einsatz"]), _g(c["gold"]), c["absatz"]),
              "- Nächste Handlung: %s." % c["handlung"], "- Grund zu verwerfen: %s." % c["verwerfen"],
              "- Belege (Stand %s): %s." % (_uhr(c["zeit"]), ", ".join("%s %s" % (a, ("%.1f" % b) if isinstance(b, float) else b) for a, b in c["beleg"].items() if a != "orderbuch_alt")),
              "- Markttiefe: %s." % ("aus dem Orderbuch" if c["beleg"].get("orderbuch") else (
                  "**erneut prüfen** – das Orderbuch ist älter als der Marktstand, die Menge ist eine Schätzung" if c["beleg"].get("orderbuch_alt") else
                  "**unbekannt** – die Menge ist aus dem 10. Perzentil geschätzt; erst der Scan am AH zeigt, was wirklich dasteht")),
              "- **Zu alt:** Der Marktstand ist älter als 2,5 Stunden." if gl["alt"] else "",
              "", "Von %d Kandidaten nach den Regeln. Verworfen: %s." % (gl["anzahl"], "; ".join("%d × %s" % (n, g) for g, n in gl["verworfen"].items())), ""]
    if d["chancen"]:
        t += ["## Weitere Chancen, nach erwartetem Überschuss", "", "| Ware | Art | Menge | Kaufgrenze | zusammen höchstens | Einsatz heute | Überschuss | Absatz | Grund zu verwerfen |", "|---|---|---|---|---|---|---|---|---|"]
        for c in d["chancen"]:
            t.append("| %s | %s | %d | %s | %s | %s | %s | %s | %s |" % (c["name"], ART_NAME[c["art"]], c["menge"], _g(c["kaufgrenze"]), _g(c["gesamt"]), _g(c["einsatz"]), _g(c["gold"]), c["absatz"],
                                                                     ("Orderbuch älter als der Marktstand: erneut prüfen. " if c["beleg"].get("orderbuch_alt") else "") + c["verwerfen"]))
        t += [""]
    if d["herstellen"]:
        t += ["## Teure Fertigware bei günstigeren Zutaten", "", "Gerechnet mit dem 10. Perzentil auf beiden Seiten, Verkauf nach Provision. „kann“: Rob kennt das Rezept.", "",
              "Daneben die Spanne mit dem Median deiner eigenen Verkäufe, sobald du mindestens %d Stück verkauft hast." % marktdaten.EIGEN_AB, "",
              "| Rezept | Beruf | kann | Zutaten | Erlös netto | Spanne je Herstellung | Spanne mit eigenem Median | geschätzte Verkäufe je Tag | Hinweis |", "|---|---|---|---|---|---|---|---|---|"]
        for x in d["herstellen"]:
            hinweise = [h for h in ("**Verkaufspreis prüfen**" if x.get("pruefen") else "", "hat vermutlich eine Abklingzeit" if x["abklingzeit"] else "") if h]
            t.append("| %s | %s | %s | %s | %s | %s | %s | %.0f | %s |" % (x["rezept"], x["beruf"], "ja" if x["kann"] else "nein", _g(x["kosten"]), _g(x["erloes"]), _g(x["spanne"]),
                                                                    _g(x.get("spanne_eigen")), x["verkaeufe"], ", ".join(hinweise)))
        t += [""]
    if d["knappheit"]:
        t += ["## Angebot knapp (nur Items mit Einzelhistorie)", ""] + [
            "- %s: gelistet %d gegen Median %d der letzten sieben Tage; Mindestpreis %s gegen Median %s (%d Stundenpunkte)." % (
                x["name"], x["menge"], x["menge_median"], _g(x["min"]), _g(x["min_median"]), x["punkte"]) for x in d["knappheit"]] + [""]
    if d["pruefliste"]:
        t += ["## Prüfliste für den nächsten AH-Besuch", "", "| Item | Menge | bis Stückpreis | zusammen höchstens | wofür | Hinweis |", "|---|---|---|---|---|---|"]
        for p in d["pruefliste"]:
            t.append("| %s | %d | %s | %s | %s | %s |" % (p["name"], p["menge"], _g(p["grenze"]), _g(p.get("gesamt")), p["wofuer"], p["hinweis"]))
        t += [""]
    h = d.get("hypothese")
    if h:
        t += ["## Hypothese für die kommende Woche", "", h["text"], "", "Widerlegt, wenn " + h["widerlegt_wenn"], "",
              "Festgehalten am %s%s. Grundlinie je Ware steht im JSON." % (_uhr(h["festgehalten"]), (", Termin: %s am %s" % (h["termin"]["titel"], h["termin"]["beginn"])) if h["termin"] else ""), ""]
    t += ["## Gegenargumente", "",
          "- Der Marktwert des Anbieters ist ein 14-Tage-Mittel und hinkt bei fallenden Preisen nach; in Robs erster Auswertung blieben 470 von 489 scheinbaren Schnäppchen eine Stunde später stehen.",
          "- Ein Marktstand ist bis zu einer Stunde alt, wenn er ankommt. Ausführbare Preise zeigt erst der Scan am AH mit GROB.",
          "- Angebotspreise sind keine Abschlusspreise. Belegt sind nur Robs eigene Verkäufe.", "",
          "## Was aus früheren Hinweisen wurde", ""] + ausgang_md(d.get("ausgang") or []) + ["",
          "## Fehlende Daten", ""] + ["- " + x for x in d.get("fehlende_daten", [])] + [""]
    return "\n".join(x for x in t if x is not None)


STATUS_NAME = {"erreicht": "Ziel erreicht", "verfehlt": "verfehlt", "offen": "offen", "ohne_daten": "noch kein späterer Stand"}


def ausgang_md(liste):
    """Festgehaltene Chancen gegen den spaeteren Preisverlauf: Summen je Status, dann die einzelnen Faelle."""
    if not liste:
        return ["Noch keine festgehaltenen Hinweise."]
    fertig = [a for a in liste if a["status"] in ("erreicht", "verfehlt")]
    t = ["Historische Simulation aus späteren Marktständen, kein Abschluss und getrennt vom Probekonto und von deinen echten Verkäufen. "
         "„Ziel erreicht“: Das billigste fremde Angebot lag binnen %d Stunden mindestens am Verkaufsziel. Festgehalten sind die zehn größten Hinweise je Marktstand, "
         "so wie das Programm sie damals sah." % marktdaten.AUSGANG_STUNDEN, "",
         "- Hinweise: %d, davon %d entschieden (%d erreicht, %d verfehlt), %d offen." % (
             len(liste), len(fertig), sum(1 for a in fertig if a["status"] == "erreicht"), sum(1 for a in fertig if a["status"] == "verfehlt"),
             sum(1 for a in liste if a["status"] in ("offen", "ohne_daten"))),
         "- Beim nächsten Marktstand noch unter der Kaufgrenze: %d von %d mit späterem Stand." % (
             sum(1 for a in liste if a["noch_da"]), sum(1 for a in liste if a["noch_da"] is not None))]
    if fertig:
        t.append("- Erwartet waren zusammen %s, die Simulation ergibt %s." % (_g(sum(a["erwartet"] for a in fertig)), _g(sum(a["ergebnis"] or 0 for a in fertig))))
        fehl = sorted([a for a in fertig if a["status"] == "verfehlt"], key=lambda a: (a["ergebnis"] or 0) - a["erwartet"])[:3]
        if fehl:
            t.append("- Größte Fehlprognosen: " + "; ".join("%s (erwartet %s, bewertet %s)" % (a["name"], _g(a["erwartet"]), _g(a["ergebnis"])) for a in fehl) + ".")
    t += ["", "| Hinweis vom | Ware | Art | Menge | Kaufgrenze | Ziel | erwartet | nächster Stand | Ausgang | Ergebnis |", "|---|---|---|---|---|---|---|---|---|---|"]
    for a in liste[:25]:
        t.append("| %s | %s | %s | %d | %s | %s | %s | %s | %s%s | %s |" % (
            _uhr(a["quellzeit"]), a["name"], ART_NAME.get(a["art"], a["art"]), a["menge"], _g(a["kaufgrenze"]), _g(a["ziel"]), _g(a["erwartet"]),
            "–" if a["noch_da"] is None else ("noch da" if a["noch_da"] else "weg oder teurer"), STATUS_NAME[a["status"]],
            (" nach %s h" % a["nach_stunden"]) if a["nach_stunden"] is not None else "", _g(a["ergebnis"])))
    return t


def schreibe(con, konfig, jetzt):
    """Schreibt Importprotokoll.md, Marktbericht.md und marktbericht.json in den Ordner berichte. Gibt die Pfade zurueck."""
    d = baue(con, konfig, jetzt)
    ordner = schranke.ordner(konfig.berichte)
    pfade = []
    for name, text in (("Importprotokoll.md", protokoll_md(d)), ("Marktbericht.md", bericht_md(d)),
                       ("marktbericht.json", json.dumps(d, ensure_ascii=False, indent=1, default=str))):
        pfade.append(schranke.schreibe_bytes(ordner / name, text.encode("utf8")))
    return pfade

from .. import konfig as _konfig
