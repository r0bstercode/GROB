"""Bereich "Aktivitäten" (UX6; doku\\UX-Redesign-Plan-2026-11-30.md, Abschnitt 3.1): Reiter Runden und Farm-Radar.

Arbeitsansicht nach dem Muster der Startseite: eine Tabelle mit einer Zeile je Runde (je Ort beim Farm-Radar), Kennzahlen oben,
der eine Satz am Info-Zeichen, die Rechnung und die Beute in der Aufklappzeile. Geschaetzter Wert (Beute zum heutigen Preis) und
realisiertes Gold (Muenzen, Haendler, AH; Stufe 2 des Journals, auswertung.rundenerloes) stehen immer getrennt. Die Korrektur einer Rundengrenze bleibt ein Formular an /runde_korrektur mit
denselben Feldern (token, charakter, art, nr) wie bisher; die Zone von Hand (S15) geht denselben Weg mit art=zone und dem Feld zone
(leer = Korrektur zuruecknehmen, journal.korrigiere_zone).

Gerechnet wird in auswertung.aktivitaet, auswertung.rundenhistorie und auswertung.beschaffung (Farm-Radar); hier wird nur dargestellt.
Adresse: /aktivitaeten?r=runden|radar, Filter der Runden: a (Taetigkeit), c (Charakter), z (Zone).
Kurzrunden (S22, aktivitaet.kurzrunde) stehen standardmaessig nicht in der Liste; die Zeile darueber nennt ihre Zahl und schaltet ueber
POST /aktivitaeten_kurz (token, zeigen=1|0) auf "alle anzeigen" um. Die Wahl steht in meta (aktivitaet.KURZ_MERKEN).
"""

import re
import time

from ..auswertung import aktivitaet, journal, rundenhistorie
from . import bausteine as b, seiten
from .analyseseiten import adresse, fakten, teil, wahl, wort
from .seiten import dauer, e, geld, rahmen, uhr, zahl

PFAD = "/aktivitaeten"
REITER = (("runden", "Runden"), ("radar", "Farm-Radar"))
ART = {"angeln": "Angeln", "bergbau": "Bergbau", "dungeon": "Dungeon"}
TAETIGKEIT = ("taetigkeit",)          # Spalten "Tätigkeit": Symbol vor dem Wort aus dem Symbolsatz (S13, wie im Spiel taetigkeit_<art>)
INSTANZ = ("instanz",)                # Spalten "Zone"/"Ort": ein Dungeon oder Raid bekommt das Symbol seiner Instanz
HERKUNFT = {"angeln": "geangelt", "bergbau": "abgebaut", "loot": "erbeutet", "erhalten": "erhalten"}
QUELLE = {"robshandel": "Journal (GROB)", "fishfry": "FishFry-Sitzung"}
# Wie ein Fund bewertet ist: ein Wort in der Zeile, die Erklaerung einmal im Spaltenkopf (statt "10. Perzentil nach Provision" je Zeile)
BEWERTUNG = {"ah": "AH", "tsm": "Preisdatei", "haendler": "Händler", "unbekannt": "kein Preis", "gebunden": "gebunden"}
BEWERTUNG_INFO = ("AH: 10. Perzentil des öffentlichen Marktstands nach 5 % Provision. Preisdatei: Normalpreis der TSM-Preisdatei nach Provision, "
                  "wenn es keinen öffentlichen Preis gibt. Händler: Händlerpreis, wenn er höher ist. Varianten und gebundene Items zählen nur zum "
                  "Händlerpreis, denn sie lassen sich nicht am AH verkaufen; gebunden: ohne Händlerpreis, also 0.")
ZUORDNUNG_INFO = ("Verkäufe gehören zum ältesten Fund desselben Items (Regel in doku\\Journal.md, Stufe 2). geschätzt: Die Daten machen die Zuordnung nicht "
                  "eindeutig, weil noch andere Stücke desselben Items da waren, der Bestand vor der Runde unbekannt ist oder Stücke ohne Verkauf "
                  "verschwunden sind.")
RADAR_FARBE = {"am meisten": "gruen", "weniger": "gelb", "kein Vergleich": "", "zu wenig Runden": "grau"}
NEU_LADEN = 300
ART_FARBE = {"angeln": "var(--blau)", "bergbau": "var(--gelb)", "dungeon": "var(--gruen)"}
TAGE_IM_DIAGRAMM = 14


# Balken je Tag fuer den Reiter Runden (vorher im Modul rundenseiten, D-1)
def _tag_text(tag):
    return time.strftime("%a %d.%m.", time.strptime(tag, "%Y-%m-%d"))


def tage_svg(tage, breite=1100, hoehe=220):
    """Balken je Tag und Taetigkeit: Muenzgold plus Schaetzwert der Beute. Die juengsten Tage, aeltester links."""
    namen = sorted({t["tag"] for t in tage})[-TAGE_IM_DIAGRAMM:]
    arten = [a for a in rundenhistorie.ARTEN if any(t["art"] == a for t in tage)] + sorted({t["art"] for t in tage} - set(rundenhistorie.ARTEN))
    werte = {(t["tag"], t["art"]): t["wert"] + t["muenzen"] for t in tage}
    hoch = max([werte.get((n, a), 0) for n in namen for a in arten] or [0])
    if not namen or hoch <= 0:
        return ""
    links, unten, oben = 70, 30, 24
    feld = (breite - links - 10) / len(namen)
    balken = min(46.0, (feld - 10) / max(1, len(arten)))
    t = ["<svg viewBox='0 0 %d %d' width='100%%' role='img' aria-label='Gold je Tag und T&auml;tigkeit' style='max-width:%dpx'>" % (breite, hoehe, breite),
         "<line x1='%d' y1='%d' x2='%d' y2='%d' stroke='var(--rand)'/>" % (links, hoehe - unten, breite - 10, hoehe - unten),
         "<text x='%d' y='%d' fill='var(--leise)' font-size='12' text-anchor='end'>%s</text>" % (links - 8, oben + 4, e(geld(hoch))),
         "<text x='%d' y='%d' fill='var(--leise)' font-size='12' text-anchor='end'>0</text>" % (links - 8, hoehe - unten + 4)]
    for i, n in enumerate(namen):
        x0 = links + i * feld + (feld - balken * len(arten)) / 2
        for j, a in enumerate(arten):
            w = werte.get((n, a), 0)
            if w <= 0:
                continue
            h = max(2.0, (hoehe - unten - oben) * w / hoch)
            t.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s'><title>%s, %s: %s</title></rect>" % (
                x0 + j * balken, hoehe - unten - h, max(2.0, balken - 3), h, ART_FARBE.get(a, "var(--leise)"), e(_tag_text(n)), e(ART.get(a, a)), e(geld(w))))
        t.append("<text x='%.1f' y='%d' fill='var(--leise)' font-size='12' text-anchor='middle'>%s</text>" % (links + i * feld + feld / 2, hoehe - 10, e(_tag_text(n))))
    x = links
    for a in arten:
        t.append("<rect x='%d' y='4' width='12' height='12' fill='%s'/><text x='%d' y='15' fill='var(--leise)' font-size='12'>%s</text>" % (
            x, ART_FARBE.get(a, "var(--leise)"), x + 17, e(ART.get(a, a))))
        x += 110
    t.append("</svg>")
    return "".join(t)


def _je_stunde(r):
    """Muenzgold plus Schaetzwert der Beute je aktiver Stunde (wie rundenhistorie), None unter der Mindestdauer."""
    if not r["dauer_s"] or r["dauer_s"] < aktivitaet.MIN_DAUER:
        return None
    return int((r["wert"] + r["muenzen"]) * 3600 / r["dauer_s"])


def _ort(r):
    return " · ".join(x for x in (r.get("zone"), r.get("unterzone")) if x)


def _zonen_dazu(con, runden):
    """Haengt an jede Journal-Runde die weiteren Zonen mit Anteil (zonen_weitere: [(zone, prozent)], aus journal.zonen_anteile) und die
    Zone von Hand (zone_hand), wenn sie ueber das Formular an der ersten Ereignisnummer gesetzt ist."""
    anteile = journal.zonen_anteile(con)
    hand = {(c, n): z for c, n, z in journal.zonen_hand(con)}
    qid = {z[0]: z[1] for z in con.execute("SELECT id, quell_id FROM runde WHERE quelle=?", (journal.QUELLE,))} if anteile else {}
    for r in runden:
        weitere = anteile.get(qid.get(r.get("id")), [])
        r["zonen_weitere"] = [(z, p) for z, p in weitere if z != r.get("zone")]
        r["zone_hand"] = hand.get((r.get("charakter"), r.get("erste_nr"))) if r.get("quelle") == journal.QUELLE else None


def _ort_text(r):
    """Ort mit Unterzone, dahinter die weiteren Zonen mit Anteil und ob die Zone von Hand gesetzt ist."""
    t = _ort(r) or "unbekannt"
    if r.get("zonen_weitere"):
        t += " (auch %s)" % ", ".join("%s %d %%" % (z, p) for z, p in r["zonen_weitere"])
    if r.get("zone_hand"):
        t += ", von Hand gesetzt"
    return t


# ---------------------------------------------------------------------------
# Runden
# ---------------------------------------------------------------------------

def _filter(alle, a, c, z):
    def link(**neu):
        w = dict(a=a, c=c, z=z)
        w.update(neu)
        return adresse(PFAD, r="runden", **w)
    gruppen = [("Tätigkeit", [("alle", link(a=""), not a)] + [(ART.get(x, x), link(a=x), a == x) for x in sorted({r["art"] for r in alle})])]
    charaktere = sorted({r["charakter"] for r in alle if r["charakter"]})
    if len(charaktere) > 1 or c:
        gruppen.append(("Charakter", [("alle", link(c=""), not c)] + [(x, link(c=x), c == x) for x in charaktere]))
    zonen = sorted({r["zone"] for r in alle if r["zone"]})
    if len(zonen) > 1 or z:
        gruppen.append(("Zone", [("alle", link(z=""), not z)] + [(x, link(z=x), z == x) for x in zonen]))
    return b.filterleiste(gruppen)


def _kacheln(runden):
    zeit = aktivitaet.einmal_gezaehlt([(r["beginn"], r["beginn"] + r["dauer_s"]) for r in runden if r["dauer_s"]])
    realisiert = sum(r["realisiert"] for r in runden)
    offen = sum(r.get("offen_wert", 0) for r in runden)
    genug = zeit >= aktivitaet.MIN_DAUER
    return seiten.kacheln([
        ("Runden", zahl(len(runden)), ("%s bis %s" % (uhr(min(r["beginn"] for r in runden)), uhr(max(r["ende"] or r["beginn"] for r in runden)))) if runden else "keine im Filter"),
        ("Realisiert", e(geld(realisiert)), "Münzen, Händler und AH netto", "" if realisiert else "gelb"),
        ("Noch offen, geschätzt", e(geld(offen)), "unverkaufte Beute zum heutigen Preis: Potenzial"),
        ("Aktive Zeit", e(dauer(zeit)), "ohne Offline und AFK, einmal gezählt"),
        ("Realisiert je Stunde", e(geld(int(realisiert * 3600 / zeit))) if genug else "offen",
         "Münzen, Händler und AH durch aktive Zeit" if genug else "Dauer zu kurz oder unbekannt")])


def _beute(konfig, r):
    """Die Beute einer Runde als kleine Tabelle fuer die Aufklappzeile."""
    if not r["items"]:
        return ""
    zeilen = [b.zeile(b.item(konfig, i["item"], i["name"], i["qualitaet"], i.get("textur")), HERKUNFT.get(i["herkunft"], i["herkunft"]), i["menge"], i["preis"], i["kupfer"],
                      b.beleg(BEWERTUNG.get(i["bewertung"], i["bewertung"])), i.get("verkauft_stueck") or None, i.get("realisiert_haendler") or None,
                      i.get("realisiert_ah") or None, i.get("weg_stueck") or None, i.get("offen_stueck") or None, i.get("offen_wert") or None,
                      b.beleg("geschätzt") if i.get("geschaetzt") else None,
                      (e("%s – %s" % (uhr(i["erste"]), uhr(i["letzte"]))), i["erste"] or 0)) for i in r["items"]]
    return b.tabelle([b.spalte("Item", "item"), b.spalte("Herkunft"), b.spalte("Stück", "zahl"), b.spalte("je Stück", "geld"),
                      b.spalte("Schätzwert", "geld", "Alle Stück zum heutigen Preis, als wäre nichts verkauft."),
                      b.spalte("bewertet", "zustand", BEWERTUNG_INFO), b.spalte("verkauft", "zahl", "Stück dieses Funds, die du beim Händler oder am AH verkauft hast."),
                      b.spalte("Händler", "geld"), b.spalte("AH netto", "geld", "Erlös nach 5 % Provision, wie TSM ihn bucht."),
                      b.spalte("weg", "zahl", "Nicht mehr im Bestand und ohne gebuchten Verkauf: verbraucht, verschickt, zerstört, oder grauer Plunder beim Händler "
                                             "(den bucht TSM nicht)."),
                      b.spalte("offen", "zahl"), b.spalte("offen, geschätzt", "geld", "Unverkaufte Stück zum Schätzwert: Potenzial, kein Gewinn."),
                      b.spalte("Zuordnung", "zustand", ZUORDNUNG_INFO), b.spalte("erster – letzter Fund")],
                     zeilen, titel="Beute", stand="%d Zeilen" % len(r["items"]))


def _korrektur(token, r):
    """Die zwei Knoepfe "verbinden" und "teilen" (POST /runde_korrektur, Felder wie bisher)."""
    if r["quelle"] != "robshandel" or not (r["erste_nr"] or r["teilbar_nr"]):
        return ""
    kopf = ("<form method='post' action='/runde_korrektur'><input type='hidden' name='token' value='%s'><input type='hidden' name='charakter' value='%s'>"
            % (e(token or ""), e(r["charakter"])))
    t = ["<p>Grenze falsch?%s</p>" % b.info("Ein zweiter Klick auf denselben Knopf nimmt die Korrektur zurück.")]
    t.append("%s<input type='hidden' name='art' value='verbinden'><button name='nr' value='%d'>mit der vorigen Runde verbinden</button></form>" % (kopf, r["erste_nr"] or 0))
    if r["teilbar_nr"]:
        t.append("%s<input type='hidden' name='art' value='teilen'><button name='nr' value='%d'>an der längsten Pause teilen</button></form>" % (kopf, r["teilbar_nr"]))
    if r["erste_nr"]:
        t.append("%s<input type='hidden' name='art' value='zone'><label>Zone korrigieren <input type='text' name='zone' maxlength='80' value='%s' "
                 "placeholder='%s'></label><button name='nr' value='%d'>Zone speichern</button>%s</form>" % (
                     kopf, e(r.get("zone_hand") or ""), e(r.get("zone") or "zum Beispiel Mount Hyjal"), r["erste_nr"],
                     b.info("Gilt für diese Runde, auch wenn sie neu berechnet wird. Leer lassen und speichern nimmt die Korrektur zurück.")))
    return "".join(t)


def _runde_detail(konfig, token, r):
    abzug = [x for x in (("%s offline" % dauer(r["offline_s"])) if r["offline_s"] else "", ("%s AFK" % dauer(r["afk_s"])) if r["afk_s"] else "") if x]
    f = [("Ort", _ort_text(r)), ("Charakter", r["charakter"]),
         ("Zeit", "%s bis %s" % (uhr(r["beginn"]), uhr(r["ende"])) if r["ende"] else "%s, läuft noch" % uhr(r["beginn"])),
         ("Dauer", "%s, %s%s" % (dauer(r["dauer_s"]), r["dauer_art"], (", abgezogen: " + ", ".join(abzug)) if abzug else "")),
         ("Quelle", QUELLE.get(r["quelle"], r["quelle"]) + ((", dieselbe Runde auch in %s (zählt einmal)" % ", ".join(QUELLE.get(q, q) for q in r["auch_in"])) if r["auch_in"] else ""))]
    if r["unsicher"]:
        f.append(("Grenze", "unsicher: längere Abwesenheit mitten im Run"))
    if r["art"] == "angeln":
        f.append(("Fang", "%s Auswürfe, %s Fänge, %s Stück" % (zahl(r["auswuerfe"]), zahl(r["faenge"]), zahl(r["stueck"]))))
    elif r["art"] == "bergbau":
        f.append(("Abgebaut", "%s Stück" % zahl(r["stueck"])))
    for h, d in r["je_herkunft"].items():
        if (r["art"], h) in (("angeln", "bergbau"), ("bergbau", "angeln")):
            f.append(("Nebenfund", "%s %s als Nebenfund" % (zahl(d["stueck"]), "Bergbaustück" if h == "bergbau" else "Angelstück")))
    f.append(("Realisiert", "%s: Münzen %s · Händler %s · AH %s" % (geld(r["realisiert"]), geld(r.get("realisiert_muenzen", r["muenzen"])),
                                                                      geld(r.get("realisiert_haendler", 0)), geld(r.get("realisiert_ah", 0)))))
    f.append(("Noch offen", "%s Stück, geschätzt %s" % (zahl(r.get("offen_stueck", 0)), geld(r.get("offen_wert", 0)))))
    if r.get("zuordnung_geschaetzt"):
        f.append(("Zuordnung", b.Html(b.beleg("geschätzt", ZUORDNUNG_INFO))))
    if r.get("weg_plunder_wert"):
        f.append(("Plunder ohne Buchung", "%s zum Händlerpreis, vermutlich verkauft, nicht in „realisiert“" % geld(r["weg_plunder_wert"])))
    if r.get("gebuehren_geschaetzt"):
        f.append(("Verlorene Gebühren", "%s geschätzt (abgelaufene Auktionen, 24 Stunden angenommen), nicht abgezogen" % geld(r["gebuehren_geschaetzt"])))
    f.append(("Beute, geschätzt", "%s, Preisstand %s%s" % (geld(r["wert"]), uhr(r["preisstand"]), (", %d Items ohne Preis" % r["unbekannt"]) if r["unbekannt"] else "")))
    f.append(("Realisiert je Stunde", (geld(r["realisiert_je_stunde"]) + " (Münzen, Händler, AH)") if r["realisiert_je_stunde"] is not None else "offen: Dauer zu kurz, oder Quelle ohne Erlöse"))
    f.append(("Beute je Stunde", geld(r["je_stunde"]) if r["je_stunde"] is not None else "offen"))
    if r["je_stunde_ohne_teuersten"] is not None:
        f.append(("Ohne den teuersten Fund", "%s je Stunde (herausgerechnet: %s)" % (geld(r["je_stunde_ohne_teuersten"]), r["teuerster"]["name"] if r["teuerster"] else "–")))
    if len(r["je_herkunft"]) > 1:
        f.append(("Ertrag je Herkunft", " · ".join("%s %s Stück, %s" % (HERKUNFT.get(h, h), zahl(d["stueck"]), geld(d["kupfer"])) for h, d in r["je_herkunft"].items())))
    return b.Html(fakten(f) + _beute(konfig, r) + _korrektur(token, r))


KURZ_PFAD = "/aktivitaeten_kurz"
KURZ_INFO = ("Kurzrunde: kürzer als %d Sekunden, Ertrag höchstens %s und kein Item ab „selten“, zum Beispiel ein einzelnes Vorkommen unterwegs. "
             "Ausgeblendete Runden zählen weiter in allen Summen, Kacheln und Tabellen darunter.")


def _kurz_zeile(token, kurz, zeigen):
    """Die kleine Zeile über der Liste: "23 Kurzrunden ausgeblendet · alle anzeigen" oder, bei "alle anzeigen", der Weg zurück.
    Die Wahl merkt sich das Programm (POST KURZ_PFAD, aktivitaet.merke_kurzrunden_zeigen)."""
    if not kurz:
        return ""
    info = b.info(KURZ_INFO % (aktivitaet.KURZ_S, geld(aktivitaet.KURZ_WERT)))
    if zeigen:
        text, knopf, wert = "alle Runden angezeigt, darunter %s %s" % (zahl(kurz), "Kurzrunde" if kurz == 1 else "Kurzrunden"), "Kurzrunden ausblenden", "0"
    else:
        text, knopf, wert = "%s %s ausgeblendet" % (zahl(kurz), "Kurzrunde" if kurz == 1 else "Kurzrunden"), "alle anzeigen", "1"
    return ("<form method='post' action='%s' class='suche'><input type='hidden' name='token' value='%s'><input type='hidden' name='zeigen' value='%s'>"
            "<span class='leise'>%s%s ·</span><button>%s</button></form>" % (KURZ_PFAD, e(token or ""), wert, e(text), info, e(knopf)))


def _runden_tabelle(konfig, token, runden):
    mit_stand = any(r["offen"] or r["unsicher"] for r in runden)
    zeilen = []
    for r in runden:
        zellen = [(e(uhr(r["beginn"])), r["beginn"]), ART.get(r["art"], r["art"]), r["zone"] or None, (e(dauer(r["dauer_s"])), r["dauer_s"] or 0),
                  r["wert"], r["realisiert"] or None, _je_stunde(r)]
        if mit_stand:
            zellen.append(wort("läuft", "gelb") if r["offen"] else (b.beleg("vermutet", "Grenze unsicher: längere Abwesenheit mitten im Run.") if r["unsicher"] else None))
        zeilen.append(b.zeile(*zellen, detail=_runde_detail(konfig, token, r)))
    spalten = [b.spalte("Datum"), b.spalte("Tätigkeit", symbole=TAETIGKEIT), b.spalte("Zone", symbole=INSTANZ), b.spalte("Dauer", "zahl", "Aktive Zeit ohne Offline und AFK; bei FishFry die aktive Angelzeit."),
               b.spalte("Ertrag (geschätzt)", "geld", "Beute zum heutigen Preis, als wäre nichts verkauft: Potenzial, kein ausgezahltes Gold. " + BEWERTUNG_INFO),
               b.spalte("realisiert", "geld", "Münzgold plus die Händler- und AH-Erlöse (netto), die den Funden dieser Runde zugeordnet sind; wächst, solange "
                                                "du ihre Beute verkaufst. Die Aufteilung steht in der Aufklappzeile."),
               b.spalte("Gold je Stunde", "geld", "Münzgold plus geschätzte Beute je aktiver Stunde; leer unter %d Minuten." % (aktivitaet.MIN_DAUER // 60))]
    if mit_stand:
        spalten.append(b.spalte("Stand", "zustand", "läuft: die Runde ist noch nicht zu Ende. vermutet: die Grenze ist unsicher."))
    preisstand = next((r["preisstand"] for r in runden if r.get("preisstand")), None)
    return b.tabelle(spalten, zeilen, titel="Runden", stand=b.datenstand("Preisstand", preisstand) if preisstand else None,
                     leer_text="Keine Runde in diesem Filter.", sortierbar=True, filterbar=len(zeilen) > 10, kennung="runden")


def _rate(x):
    return x if x is not None else None


def _je_taetigkeit(h):
    """Die eine kleine Tabelle unter den Runden: je Taetigkeit 7 Tage, 30 Tage, gesamt (rundenhistorie)."""
    v = h["vergleich"]
    zeilen = []
    for a in h["arten"]:
        for schluessel, name in ((7, "7 Tage"), (30, "30 Tage"), ("gesamt", "gesamt")):
            s = h["je_art"][a][schluessel]
            urteil = None
            if schluessel == "gesamt":
                if v.get("bester_geschaetzt") == a:
                    urteil = wort("am meisten", "gruen")
                elif s["zu_wenig"]:
                    urteil = wort("zu wenig Runden", "grau")
            zeilen.append(b.zeile(ART.get(a, a), name, s["runden"], s["gewertet"], (e(dauer(s["zeit_s"])), s["zeit_s"]), s["muenzen"] or None, s["wert"],
                                  _rate(s["je_stunde_real"]), _rate(s["je_stunde_geschaetzt"]), s["median"], urteil))
    saetze = []
    if v["geschaetzt"]:
        if v["bester_geschaetzt"]:
            x = v["geschaetzt"][0]
            saetze.append("Nach den bisherigen Runden bringt %s je aktiver Stunde am meisten: geschätzt %s aus %s gewerteten Runden." % (
                ART.get(x["art"], x["art"]), geld(x["je_stunde"]), zahl(x["runden"])))
        else:
            saetze.append("Für einen Vergleich der Tätigkeiten reichen die Runden noch nicht: Es braucht mindestens %d gewertete Runden in zwei Tätigkeiten." % rundenhistorie.MIN_RUNDEN)
    return b.tabelle([b.spalte("Tätigkeit", symbole=TAETIGKEIT), b.spalte("Zeitraum"), b.spalte("Runden", "zahl"),
                      b.spalte("gewertet", "zahl", "Runden ab %d Minuten; nur sie zählen bei „je Stunde“." % (aktivitaet.MIN_DAUER // 60)),
                      b.spalte("aktive Zeit", "zahl"), b.spalte("Münzgold", "geld"), b.spalte("Beute, geschätzt", "geld"),
                      b.spalte("realisiert je Std.", "geld", "Münzen, Händler und AH netto je aktiver Stunde."),
                      b.spalte("geschätzt je Std.", "geld", "Münzgold plus Schätzwert der Beute je aktiver Stunde, jede Sekunde einmal gezählt."),
                      b.spalte("Median", "geld", "Median des geschätzten Golds je Stunde über die gewerteten Runden, ab %d Runden." % rundenhistorie.MIN_RUNDEN),
                      b.spalte("Vergleich", "zustand", " ".join(saetze) or None)],
                     zeilen, titel="Je Tätigkeit", stand="%s abgeschlossene Runden%s" % (zahl(h["anzahl"]), (", %s läuft noch" % zahl(h["laufend"])) if h["laufend"] else ""),
                     leer_text="Noch keine abgeschlossene Runde.", kennung="je-taetigkeit")


def _je_tag(h):
    zeilen = [b.zeile((e(_tag_text(z["tag"])), z["tag"]), ART.get(z["art"], z["art"]), z["runden"], (e(dauer(z["zeit_s"])), z["zeit_s"]),
                      z["muenzen"] or None, z["wert"], z["je_stunde_real"], z["je_stunde_geschaetzt"]) for z in h["tage"]]
    return b.tabelle([b.spalte("Tag"), b.spalte("Tätigkeit", symbole=TAETIGKEIT), b.spalte("Runden", "zahl"), b.spalte("aktive Zeit", "zahl"), b.spalte("Münzgold", "geld"),
                      b.spalte("Beute, geschätzt", "geld"), b.spalte("realisiert je Std.", "geld"), b.spalte("geschätzt je Std.", "geld")],
                     zeilen, sortierbar=True, kennung="je-tag")


def _je_zone(h):
    zeilen = [b.zeile(ART.get(z["art"], z["art"]), z["zone"], z["runden"], z["gewertet"], (e(dauer(z["zeit_s"])), z["zeit_s"]), z["muenzen"] or None, z["wert"],
                      z["je_stunde_geschaetzt"], wort("beste Zone bisher", "gruen") if h["beste_zone"].get(z["art"]) == z["zone"] else None) for z in h["zonen"]]
    return b.tabelle([b.spalte("Tätigkeit", symbole=TAETIGKEIT), b.spalte("Zone", symbole=INSTANZ), b.spalte("Runden", "zahl"), b.spalte("gewertet", "zahl"), b.spalte("aktive Zeit", "zahl"),
                      b.spalte("Münzgold", "geld"), b.spalte("Beute, geschätzt", "geld"), b.spalte("geschätzt je Std.", "geld"),
                      b.spalte("Urteil", "zustand", "Beste Zone ab %d gewerteten Runden in dieser Zone und nur im Vergleich mit einer zweiten." % rundenhistorie.MIN_ZONE)],
                     zeilen, sortierbar=True, kennung="je-zone")


def _hinweise(con):
    """Was ausserhalb der Runden liegt und wie gerechnet wird (frueher die Absaetze am Seitenende)."""
    t = ["<p>Belegt ist nur, was der Client als eigene Loot- oder Münzmeldung zeigt. Der Schätzwert bewertet die Beute zum heutigen Preis und ist kein ausgezahltes Gold. "
         "Ein Verkauf gehört zum ältesten noch unverkauften Fund desselben Items und Charakters; was du vorher schon besaßt, geht zuerst weg und zählt nicht. "
         "Grauen Plunder bucht TSM beim Händler nicht; er steht deshalb als „weg“ und nicht in „realisiert“.</p>",
         "<p>Zeitgrenzen: Eine Angelrunde endet nach 10 Minuten ohne Auswurf, eine Bergbaurunde nach 15 Minuten ohne Abbau und beginnt mit dem ersten Abbau "
         "(ohne Anreise); in denselben Dungeon-Run kehrt man binnen 30 Minuten zurück.</p>",
         "<p>„Geschätzt“ ist Münzgold plus der Schätzwert der Beute zum heutigen Preis; „realisiert“ ist Münzgold plus die den Funden zugeordneten Händler- und AH-Erlöse. Geteilt wird durch die aktive Zeit, jede "
         "Sekunde einmal. Runden unter %d Minuten zählen bei „je Stunde“ nicht mit. Ein Median erscheint ab %d gewerteten Runden, eine beste Zone ab %d.</p>" % (
             aktivitaet.MIN_DAUER // 60, rundenhistorie.MIN_RUNDEN, rundenhistorie.MIN_ZONE)]
    a = aktivitaet.ausserhalb(con)
    if a and a["stueck_gesamt"] and a["stueck_gesamt"] > a["stueck_in_runden"]:
        t.append("<p>FishFry zählt über alle Zeit %s gefangene Stück%s; in FishFry-Sitzungen stehen davon %s. Der Rest wurde vor dem Journal ohne gestartete Sitzung "
                 "gefangen und hat keine Runde.</p>" % (zahl(a["stueck_gesamt"]), (" in %s Fängen" % zahl(a["faenge_gesamt"])) if a["faenge_gesamt"] else "", zahl(a["stueck_in_runden"])))
    ohne = aktivitaet.ohne_runde(con)
    if ohne and (ohne.get("loot") or ohne.get("kupfer") or ohne.get("geheim")):
        t.append("<p>Außerhalb jeder Runde aufgezeichnet: %s Lootmeldungen und %s Münzgold (zum Beispiel Gegner im Freien).%s</p>" % (
            zahl(ohne.get("loot", 0)), geld(ohne.get("kupfer", 0)),
            (" %s Meldungen waren für Addons nicht lesbar; dort kann Loot fehlen." % zahl(ohne["geheim"])) if ohne.get("geheim") else ""))
    return b.Html("".join(t))


def _reiter_runden(con, konfig, jetzt, token, q, alle):
    a, c, z = wahl(q, "a", 20), wahl(q, "c", 80), wahl(q, "z", 80)
    if not alle:
        return b.leer(b.Html("Noch keine Runde. %s" % b.info("Das Journal im Addon GROB (ab 0.11.0) zeichnet Dungeon, Angeln und Bergbau von selbst auf; "
                                                           "nach dem nächsten /reload oder Ausloggen erscheinen die Runden hier.")))
    tag = wahl(q, "tag", 10)                                 # Sprung vom Zeitstrahl: nur die Runden dieses Tages
    runden = [r for r in alle if (not c or r["charakter"] == c) and (not a or r["art"] == a) and (not z or r["zone"] == z)
              and (not tag or rundenhistorie.tag(r["beginn"]) == tag)]
    _zonen_dazu(con, runden)
    # Kurzrunden (S22) fehlen nur in der Liste; Kacheln und alle Summen darunter rechnen mit allen Runden im Filter.
    zeigen = aktivitaet.kurzrunden_zeigen(con)
    kurz = [r for r in runden if aktivitaet.kurzrunde(r)]
    liste = runden if zeigen else [r for r in runden if not aktivitaet.kurzrunde(r)]
    t = [_filter(alle, a, c, z), _kacheln(runden), _kurz_zeile(token, len(kurz), zeigen), _runden_tabelle(konfig, token, liste)]
    h = rundenhistorie.auswertung(con, konfig, jetzt, c, a, z, alle)
    t.append("<h2>Je Tag und Tätigkeit</h2>")
    t.append(_je_taetigkeit(h))
    if h["tage"]:
        t.append(b.detail("Je Tag (%d Zeilen)" % len(h["tage"]), _je_tag(h)))
        svg = tage_svg(h["tage"])
        if svg:
            # dasselbe Bild wie bisher, ohne die Stilangabe am Element (Gestaltungsregel); die Breite haelt das umgebende Element
            t.append(b.detail("Gold je Tag als Bild", b.Html(re.sub(r" style='[^']*'", "", svg) + "<p>Münzgold plus Schätzwert der Beute je Tag und Tätigkeit, die letzten %d Tage "
                                                                                                    "mit Runden.</p>" % TAGE_IM_DIAGRAMM)))
    if h["zonen"]:
        t.append(b.detail("Je Zone (%d Zeilen)" % len(h["zonen"]), _je_zone(h)))
    t.append(b.detail("So wird gerechnet", _hinweise(con)))
    return "".join(t)


# ---------------------------------------------------------------------------
# Farm-Radar
# ---------------------------------------------------------------------------

def _stunde_kacheln(stunde):
    stunde = stunde if isinstance(stunde, dict) else {}
    wert = stunde.get("wert")
    if isinstance(wert, (int, float)):
        reihe = [("Deine Stunde ist wert", b.Html(e(geld(wert)) + b.info(stunde.get("quelle") or "Münzen plus Beute zum heutigen Schätzwert.")),
                  "geschätzt aus %s gewerteten Runden" % zahl(stunde.get("runden") or 0), "gruen")]
    else:
        reihe = [("Deine Stunde ist wert", "–", "erst %s von %d gewerteten Runden" % (zahl(stunde.get("runden") or 0), rundenhistorie.MIN_RUNDEN), "gelb")]
    for art, d in list((stunde.get("je_art") or {}).items())[:4]:
        w = d.get("wert") if isinstance(d, dict) else None
        reihe.append(("%s je Stunde" % ART.get(art, art), e(geld(w)) if isinstance(w, (int, float)) else "–",
                      "%s %s%s" % (zahl(d.get("runden") or 0), "Runde" if d.get("runden") == 1 else "Runden", "" if isinstance(w, (int, float)) else ", zu wenig"),
                      "", "taetigkeit_%s" % art))                                # Symbol wie im Spiel (GrobAktivitaeten.lua)
    return seiten.kacheln(reihe)


def _radar_detail(z):
    f = [("Stunden", "%s gewertet" % ("%.1f" % (z.get("stunden") or 0)).replace(".", ",")),
         ("Runden", "%s gewertet von %s" % (zahl(z.get("runden")), zahl(z.get("runden_alle", z.get("runden"))))),
         ("Münzen je Stunde", geld(z.get("muenzen_je_stunde")))]
    for g in (z.get("gedeckelt") or [])[:5]:
        f.append(("Gedeckelt", "%s: %s je Stunde gefarmt, der Markt nimmt am Tag %s (%s); der Rest zählt zum Händlerpreis" % (
            g.get("name"), ("%.1f" % g.get("je_stunde", 0)).replace(".", ","), ("%.1f" % g.get("markt_je_tag", 0)).replace(".", ","), g.get("quelle"))))
    if z.get("absatz_quelle"):
        f.append(("Verkäufe je Tag aus", z["absatz_quelle"]))
    if z.get("grund"):
        f.append(("Rechnung", z["grund"]))
    return fakten(f)


def _reiter_radar(con, konfig, jetzt, alle):
    from importlib import import_module
    beschaffung = import_module("..auswertung.beschaffung", __package__)
    stunde = teil("Deine Stunde", beschaffung.gold_je_stunde, con, konfig, jetzt, alle)
    radar = teil("Farm-Radar", beschaffung.farmradar, con, konfig, jetzt, None, None, alle)
    t = [_stunde_kacheln(stunde) if isinstance(stunde, dict) else ""]
    if radar is None or isinstance(radar, b.Html):
        return "".join(t) + (radar or b.leer("Das Farm-Radar lässt sich gerade nicht berechnen."))
    zeilen = []
    for z in radar:
        urteil = z.get("urteil") or "?"
        zeilen.append(b.zeile(ART.get(z.get("art"), z.get("art")), z.get("zone"), z.get("runden"), z.get("gold_je_stunde_heute"), z.get("gold_je_stunde_damals"),
                              z.get("absetzbar_je_stunde"), z.get("eigenbedarf_je_stunde"),
                              b.Html(wort(urteil, RADAR_FARBE.get(urteil, "grau")) + (b.info(z["grund"]) if z.get("grund") else "")),
                              detail=_radar_detail(z)))
    t.append(b.tabelle(
        [b.spalte("Tätigkeit", symbole=TAETIGKEIT), b.spalte("Ort", symbole=INSTANZ), b.spalte("Runden", "zahl", "Gewertete Runden (ab %d Minuten) an diesem Ort." % (aktivitaet.MIN_DAUER // 60)),
         b.spalte("je Stunde heute", "geld", "Beute zum heutigen Preis nach 5 % Provision, je Item aber nur so viel, wie der Markt an einem Tag aufnimmt "
                                              "(angenommen: eine Farmstunde am Tag); der Rest zählt zum Händlerpreis. Dazu Eigenbedarf und Münzen."),
         b.spalte("damals", "geld", "Dieselbe Beute zum Preis zur Zeit der Runden (10. Perzentil des eigenen Markts, höchstens drei Tage alt)."),
         b.spalte("absetzbar", "geld", "Davon Verkauf je Stunde: AH nach Provision bis zur Tagesmenge des Markts, der Rest zum Händlerpreis."),
         b.spalte("Eigenbedarf", "geld", "Davon, was du selbst verbrauchst, zum Kaufpreis, den du sparst, auch wenn das Item gebunden ist."),
         b.spalte("Urteil", "zustand", "Unter %d gewerteten Runden gibt es kein Urteil. Der Grund steht am Info-Zeichen." % rundenhistorie.MIN_RUNDEN)],
        zeilen, titel="Farm-Radar", stand="je Tätigkeit und Ort aus deinen Runden",
        leer_text="Noch keine Runde aufgezeichnet; danach steht hier, was eine Stunde an jedem Ort bringt.", sortierbar=True, kennung="radar"))
    quellen = sorted({z.get("absatz_quelle") for z in radar if z.get("absatz_quelle")})
    if quellen:
        t.append(b.detail("Woher die Verkäufe je Tag stammen", "Verkäufe je Tag aus: %s. „TSM Region“ ist das Mittel je Auktionshaus der Region. "
                                                               "„Marktanbieter, geeicht“ ist die Zahl von Forever AH (verschwundene Auktionen, gekauft oder abgebrochen), geteilt durch 6,6, "
                                                               "weil sie im Vergleich mit TSM um diesen Faktor zu hoch liegt; „geschätzt aus dem Markt“ gilt ohne TSM." % ", ".join(quellen)))
    return "".join(t)


# ---------------------------------------------------------------------------
# Die Seite
# ---------------------------------------------------------------------------

def seite_aktivitaeten(con, konfig, jetzt, token=None, reiter="", q=None):
    """Bereich Aktivitaeten mit den Reitern Runden und Farm-Radar. q: erste Werte der Adressparameter (a, c, z)."""
    q = q or {}
    aktiv = reiter if reiter in dict(REITER) else REITER[0][0]
    alle = teil("Runden", aktivitaet.runden, con, konfig, jetzt)
    alle = alle if isinstance(alle, list) else []
    t = ["<h1>Aktivitäten</h1>", b.reiter([(k, n, adresse(PFAD, r=k)) for k, n in REITER], aktiv)]
    if aktiv == "runden":
        t.append(teil("Runden", _reiter_runden, con, konfig, jetzt, token, q, alle))
    else:
        t.append(teil("Farm-Radar", _reiter_radar, con, konfig, jetzt, alle))
    return rahmen("Aktivitäten · %s" % dict(REITER)[aktiv], "".join(str(x or "") for x in t), neu_laden=0, nav="aktivitaeten")
