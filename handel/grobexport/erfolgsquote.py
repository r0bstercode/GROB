"""GROB-Export Welle 7: Erfolgsquote im Spiel (addon\\RobsHandel\\GrobAnalysen.lua, Reiter Analysen › Erfolgsquote).

Die Wahrheit ist die Seite /analysen?r=erfolg (handel\\fenster\\analyseseiten.py, _reiter_erfolg) mit auswertung.erfolgsquote.stand
dahinter; hier wird nichts neu gerechnet, nur abgeschrieben. Gezaehlt werden nur Faelle, deren Zeitfenster vorbei ist (das macht
stand selbst). Die Kacheln der Seite (Arten mit Quote, Abgeschlossen, Noch offen, Engine, Von dir umgesetzt) rechnet das Addon aus
den Zeilen nach denselben Regeln wie _reiter_erfolg.

Ein freiwilliger Abschnitt "erfolg" (schema und addon_ab bleiben; ohne ihn zeigt das Addon einen ruhigen Satz):
  v    Fassung (1)
  t    Tage, die zurueck gezaehlt werden (erfolgsquote.TAGE), mf Mindestzahl abgeschlossener Faelle fuer eine Quote (MIN_FAELLE)
  un   Faelle der Engine ohne Urteil ("unklar")
  a    je Empfehlungsart eine Zeile, Reihenfolge der Seite (erfolgsquote.ARTEN), nur Felder mit Wert:
         k   Schluessel der Art (einstellen, halten, egal, herstellen, wette, haendler, investition, chance, eingestellt)
         n   Name in der Spielsprache (sprache.t; deutsch wie die Seite)
         w   Messweg: engine (7 Tage), inv (Rechnung, 72 Std.), chance (Marktstand, 72 Std.), addon (Addon und Buchhaltung, 4 Tage)
         e   empfohlen (fehlt bei "eingestellt": dort zaehlt nur, was du getan hast)
         f   abgeschlossen und messbar, r davon richtig (beide nur mit e)
         q   Quote in ganzen Prozent wie die Seite (round(q * 100)); fehlt unter mf Faellen ("zu wenig Fälle")
         gf  von dir getan (abgeschlossen), gr davon richtig, gq Quote in Prozent (gf fehlt, wo der Messweg kein Getan kennt)
         o   noch offen (Zeitfenster nicht vorbei), nx fruehestes Ende eines offenen Falls (Unix-Zeit)
         nm  nicht messbar
  u    Umsetzung je Art der Historie (erfolgsquote.umsetzung), hoechstens MAX_UMSETZUNG Zeilen:
         k Schluessel, n Name in der Spielsprache, e empfohlen, j umgesetzt, tw teilweise, nn nicht, o offen, q Anteil in Prozent
  uj, ua, uq  Kachel "Von dir umgesetzt" wie die Seite: umgesetzt (ganz oder teilweise), abgeschlossen, Anteil in Prozent (uq fehlt
       unter mf); hier gerechnet, damit sie auch stimmt, wenn der Deckel Zeilen von u weglaesst
Zahlen werden bei HOECHSTENS gekappt (45 Tage haben nie so viele Faelle; so bleibt der schlimmste Fall klein).
Gleiche Daten und Sprache ergeben dieselben Bytes (keine Uhrzeit im Abschnitt, feste Reihenfolge; "Stand" ist die Zeit des Pakets).
Die Texte sind feste Woerter aus den Tabellen unten (nie Daten), die Zahlen ganze Zahlen: die Groesse ist nach oben begrenzt.
Gedeckelt nach Bytes (BUDGET minus RESERVE): reicht das nicht, fallen zuerst die letzten Zeilen der Umsetzung weg.
Gemessen auf Robs Daten am 04.12.2026 (Client englisch): siehe Bericht der Welle 7; schlimmster Fall in tests\\test_grob_erfolgsquote.py.
"""

BUDGET = {"erfolg": 2000}
RESERVE = 100                     # Luft unter dem Budget
FASSUNG = 1
MAX_UMSETZUNG = 9                 # so viele Arten kennt die Historie (historie.ART_NAME)
NAME = 28                         # Zeichen eines Namens hoechstens (Rueckfall fuer unbekannte Arten)
HOECHSTENS = 9999999              # Faelle je Feld hoechstens (sieben Stellen)

# Name je Art in beiden Sprachen; deutsch wie erfolgsquote.ARTEN (die Seite)
NAMEN = {
    "einstellen": "Post",
    "halten": "Hold",
    "egal": "No difference",
    "herstellen": "Craft and sell",
    "wette": "Buy (bet)",
    "haendler": "To vendor",
    "investition": "Craft (investment)",
    "chance": "Market chance",
    "eingestellt": "Posted and sold",
}
# Name je Art der Historie; deutsch wie historie.ART_NAME
UMSETZUNG_NAMEN = {
    "einstellen": "Post at AH",
    "haendler": "To vendor",
    "verarbeiten": "Process",
    "halten": "Hold (skipped)",
    "kaufen": "Buy",
    "farmen": "Farm",
    "behalten": "Keep",
    "pruefen": "Look up at AH",
    "herstellen": "Craft",
}
MESSWEG = {"engine": "engine", "investition": "inv", "chance": "chance", "einstellen": "addon"}


def _prozent(q):
    """Quote 0..1 -> ganze Prozent wie die Seite ("%d %%" % round(q * 100)); None bleibt None."""
    return None if q is None else int(round(q * 100))


def _n(x):
    """Ganze Zahl, gekappt bei HOECHSTENS."""
    return min(int(x or 0), HOECHSTENS)


def _name(de, en):
    from handel import sprache
    return str(sprache.t(de, en or de) or "")[:NAME]


def zeile(r):
    """Eine Art aus erfolgsquote.stand als flaches dict (Modulkopf)."""
    z = dict(k=str(r["schluessel"])[:20], n=_name(r["name"], NAMEN.get(r["schluessel"])), w=str(MESSWEG.get(r["quelle"], r["quelle"]))[:12])
    if r.get("empfohlen") is not None:
        z["e"] = _n(r["empfohlen"])
        z["f"] = _n(r["faelle"])
        z["r"] = _n(r["richtig"])
        q = _prozent(r.get("quote"))
        if q is not None:
            z["q"] = q
    if r.get("getan_faelle") is not None:
        z["gf"] = _n(r["getan_faelle"])
        z["gr"] = _n(r["getan_richtig"])
        gq = _prozent(r.get("getan_quote"))
        if gq is not None:
            z["gq"] = gq
    if r.get("offen"):
        z["o"] = _n(r["offen"])
        if r.get("naechster"):
            z["nx"] = int(r["naechster"])
    if r.get("nicht_messbar"):
        z["nm"] = _n(r["nicht_messbar"])
    return z


def umsetzung_zeile(x):
    """Eine Zeile aus erfolgsquote.umsetzung (Modulkopf)."""
    z = dict(k=str(x["art"])[:20], n=_name(x["name"], UMSETZUNG_NAMEN.get(x["art"])), e=_n(x["empfohlen"]), j=_n(x["ja"]))
    if x.get("teilweise"):
        z["tw"] = _n(x["teilweise"])
    z["nn"] = _n(x["nein"])
    if x.get("offen"):
        z["o"] = _n(x["offen"])
    q = _prozent(x.get("quote"))
    if q is not None:
        z["q"] = q
    return z


def _groesse(a):
    """Bytes der Zeile des Abschnitts in Daten.lua (wie addon_export.groessen)."""
    from handel import addon_export as ae
    return len(("  erfolg = %s,\n" % ae._lua(a, 2)).encode("utf8"))


def deckel(a):
    """Kuerzt a["u"] von hinten, bis der Abschnitt unter BUDGET - RESERVE bleibt (die Arten bleiben immer ganz)."""
    grenze = BUDGET["erfolg"] - RESERVE
    while a.get("u") and _groesse(a) > grenze:
        a["u"].pop()
    if "u" in a and not a["u"]:
        del a["u"]
    return a


def abschnitt(d):
    """Der Abschnitt aus dem Ergebnis von erfolgsquote.stand; None ohne jede Empfehlung, ohne offenen Fall und ohne Umsetzung."""
    arten = d.get("arten") or []
    um = d.get("umsetzung") or []
    etwas = any(r.get("empfohlen") or r.get("getan_faelle") or r.get("offen") for r in arten) or bool(um)
    if not etwas:
        return None
    from handel.auswertung import erfolgsquote
    a = dict(v=FASSUNG, t=int(d["tage"]), mf=int(d["min_faelle"]), un=_n(d.get("unklar")), a=[zeile(r) for r in arten])
    if um:
        a["u"] = [umsetzung_zeile(x) for x in um[:MAX_UMSETZUNG]]
        ja = sum(x["ja"] + x["teilweise"] for x in um)          # wie _reiter_erfolg (u_ja, u_ab, u_q)
        ab = sum(x["abgeschlossen"] for x in um)
        a["uj"], a["ua"] = _n(ja), _n(ab)
        uq = _prozent(erfolgsquote.quote(ja, ab))
        if uq is not None:
            a["uq"] = uq
    return deckel(a)


def _melde(teil):
    try:
        from handel import protokoll
        protokoll.fehler("GROB-Export Erfolgsquote: %s nicht gebaut" % teil)
    except Exception:
        pass


def abschnitte(con, konfig, jetzt, kontext):
    from handel.auswertung import erfolgsquote
    try:
        a = abschnitt(erfolgsquote.stand(con, konfig, jetzt))
    except Exception:
        _melde("Erfolgsquote")
        return {}
    return {"erfolg": a} if a else {}
