"""Seite "Datenstand" (/datenstand; VT7f, doku\\Verteilung-Plan-2026-12-01.md Abschnitt 10, Grundsatz "weitgehend autonom").

Drei Fragen auf einer Seite, in drei Ebenen (Kennzahlen oben, darunter je Frage eine Tabelle, Einzelheiten in der Aufklappzeile):
  1. Was weiss das Programm schon?         je Bereich voll / eingeschraenkt / noch nicht (auswertung.datenstand.uebersicht), oben der eine Tipp
  2. Was ist im Spiel noch zu tun?      je Charakter: einloggen, Bank, Briefkasten, Auktionen, Berufsfenster, Haendler (eigene Erfassung)
  3. Ersetzt die eigene Erfassung die fremde?   je Thema der Abgleich (abgleich() der Module) mit einem Urteil in wenigen Worten
  4. Welche Quellen sind da?            abfragen.quellen_zustand: fremde Addons sind freiwillig und haben ihren eigenen Ersatz

Nur lesen: Die Seite laeuft auf der lesenden Verbindung des Servers. Abgleiche, die Tabellen anlegen wuerden, laufen nur, wenn ihre
Tabellen schon da sind; sonst gilt der Leerzustand ("noch keine eigenen Daten"). Jeder Teil faellt einzeln aus (Ausnahme -> "nicht
verfuegbar"), die Seite bricht nie. Der Marktvergleich (marktquelle.abgleich, an echten Daten etwa eine Sekunde) laeuft nur auf
Anforderung: /datenstand?markt=1.
"""

from .. import abfragen, konfig as konfigm, protokoll
from ..auswertung import datenstand as ds
from ..sammler import eigen_bestand, eigen_buch, eigen_rezepte, spieldaten
from ..auswertung import marktquelle
from . import bausteine as b, seiten
from .seiten import e, uhr, vor, zahl

PFAD = "/datenstand"
NAV = "datenstand"
NEU_LADEN = 300

FARBE = {ds.VOLL: "gruen", ds.EINGESCHRAENKT: "gelb", ds.NOCH_NICHT: "grau"}
QUELLE_WORT = {"tsm": "TSM-Preisdatei", "oeffentlich": "öffentliche Marktquelle", "scan": "eigene Besuche am Auktionshaus", "eigen": "eigenes Addon",
               "buchung": "Buchhaltung", "eigen_buchung": "eigene Buchhaltung", "rezept_kann": "gelernte Rezepte", "runde": "eigene Runden",
               "syndicator": "Syndicator", "fojji": "FojjiCore"}
ORTE = (("tasche", "Taschen"), ("bank", "Bank"), ("post", "Post"), ("auktion", "Auktionen"))
ORT_TUN = {"tasche": "Mit %s einloggen", "bank": "Die Bank von %s einmal öffnen", "post": "Den Briefkasten von %s einmal öffnen",
           "auktion": "Bei %s im Auktionshaus den Reiter Auktionen öffnen"}
SCHRITTE = ("Einloggen (Taschen und Gold).", "Die Bank öffnen.", "Den Briefkasten öffnen.", "Im Auktionshaus den Reiter „Auktionen“ öffnen.",
            "Jedes Berufsfenster einmal öffnen.", "Beim Händler etwas verkaufen.",
            "Danach /reload eingeben oder ausloggen: Erst dann schreibt das Spiel die Daten, und das Programm liest sie.")
INSTALLIERT_VORHER = " Ist das Addon noch nicht im Spiel: WoW beenden, dann auf der Seite Einrichtung › Addon installieren drücken."
BERUF_WORT = {"alchemy": "Alchemie", "blacksmithing": "Schmiedekunst", "engineering": "Ingenieurskunst", "enchanting": "Verzauberkunst", "fishing": "Angeln",
              "herbalism": "Kräuterkunde", "leatherworking": "Lederverarbeitung", "mining": "Bergbau", "tailoring": "Schneiderei", "cooking": "Kochen",
              "firstaid": "Erste Hilfe", "skinning": "Kürschnerei", "poisons": "Gifte"}
ITEM_WORT = {"name": "Name", "item_level": "Itemstufe", "min_level": "Mindeststufe", "max_stack": "Stapelgröße", "vendor_sell": "Händlerpreis",
             "inv_slot": "Platz am Körper", "texture": "Bild", "class_id": "Art", "sub_class_id": "Unterart", "quality": "Qualität",
             "is_bop": "beim Aufheben gebunden", "is_crafting_reagent": "Handwerksmaterial", "expansion_id": "Erweiterung"}
REZEPT_WORT = {"name": "Name", "produkt": "Ergebnis", "fertigkeit": "nötige Fertigkeit", "stufe_gelb": "Stufe gelb", "stufe_gruen": "Stufe grün",
               "stufe_grau": "Stufe grau", "rezept_item": "Rezeptgegenstand", "beruf": "Beruf", "ausbeute": "Ausbeute", "zutaten": "Zutaten"}
GROESSE_WORT = {"min": "Mindestpreis", "n": "Angebote", "akt": "aktueller Preis", "mv14": "Normalpreis (14 Tage)", "h60": "Langzeitwert (60 Tage)",
                "N": "Rechenwert", "rmv": "Preis der Region", "vpt": "Verkäufe je Tag", "vq": "Verkaufsquote"}
HERKUNFT_WORT = {"tsm": "TSM", "oeffentlich": "öffentliche Quelle", "scan": "eigene Besuche", "eigen": "eigene Verkäufe", "geschaetzt": "geschätzt", "fehlt": "fehlt"}
GELD_ART = {"einnahme": "Einnahme", "ausgabe": "Ausgabe"}
BEISPIELE = 8


# ---------------------------------------------------------------------------
# Kleine Hilfen
# ---------------------------------------------------------------------------

def _wort(text, farbe=""):
    """Ein Zustandswort als Marke (wie analyseseiten.wort): gruen, gelb, rot, blau, grau."""
    return b.Html("<span class='zustand %s'>%s</span>" % (e(farbe), e(text)))


def _fakten(paare):
    zeilen = "".join("<dt>%s</dt><dd>%s</dd>" % (e(k), v if isinstance(v, b.Html) else e(v)) for k, v in paare if v not in (None, ""))
    return b.Html("<dl>%s</dl>" % zeilen) if zeilen else b.Html("")


def _prozent(x):
    return "–" if x is None else "%d %%" % round(x * 100)


def _anteil(a, n):
    return None if not n else a / n


def _kurz(text, n=70):
    """Ein Satz in einer Zelle: gekuerzt, der volle Satz in der Kurzinfo."""
    if not text:
        return None
    k = b.kuerze(text, n)
    return b.Html(e(k) + (b.info(text) if k != " ".join(str(text).split()) else ""))


def _name(charakter):
    c = str(charakter or "?")
    if "--" in c:
        return c.split("--")[0]
    return c.rsplit("-", 1)[0] if "-" in c else c


def _norm(beruf):
    return ds._norm_beruf(beruf)


def _beruf_wort(beruf):
    return BERUF_WORT.get(_norm(beruf), beruf or "?")


def _tabellen(con):
    try:
        return {z[0] for z in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    except Exception:
        return set()


def _spalten(con, tabelle):
    try:
        return {z[1] for z in con.execute("PRAGMA table_info(%s)" % tabelle)}
    except Exception:
        return set()


def _anzahl(con, sql, args=()):
    try:
        z = con.execute(sql, args).fetchone()
        return (z[0] or 0) if z else 0
    except Exception:
        return 0


def _sicher(name, f, *args, **kw):
    """(Ergebnis, None) oder (None, Name der Ausnahme). Der Fehler steht im Protokoll; die Seite baut weiter."""
    try:
        return f(*args, **kw), None
    except Exception as x:
        protokoll.fehler("Seite Datenstand: Teil '%s' nicht gebaut" % name)
        return None, type(x).__name__


def _nicht_verfuegbar(name, fehler):
    return b.leer("%s lässt sich gerade nicht anzeigen (%s). Einzelheiten stehen in daten\\protokoll.log." % (name, fehler))


def _namen(con, ids):
    """{item_id: (name, qualitaet)} fuer die Beispiele; fehlt die Itemtabelle, bleibt es leer."""
    ids = sorted({int(i) for i in ids if isinstance(i, int) or str(i).isdigit()})[:300]
    if not ids:
        return {}
    try:
        aus = {}
        for z in con.execute("SELECT s.schluessel, i.name, i.quality, i.texture FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel IN (%s)"
                             % ",".join("?" * len(ids)), ["i:%d" % i for i in ids]):
            aus[int(z[0][2:])] = (z[1], z[2], z[3])
        return aus
    except Exception:
        return {}


def _item(konfig, namen, item_id):
    n, q, bild = namen.get(item_id, (None, None, None))
    return b.item(konfig, "i:%d" % item_id, n or "Item %d" % item_id, q if isinstance(q, int) else None, textur=bild)


def _item_aus_text(konfig, namen, text):
    """Ein Item aus 'i:123' oder 'i:123::...' der Buchhaltung."""
    t = str(text or "")
    kern = t.split("::")[0]
    if kern.startswith("i:") and kern[2:].isdigit():
        return _item(konfig, namen, int(kern[2:]))
    return t or "–"


def _block(kennung, titel, info_text, inhalt):
    return "<section class='block' id='%s'><h2>%s%s</h2>%s</section>" % (e(kennung), e(titel), b.info(info_text) if info_text else "", inhalt)


# ---------------------------------------------------------------------------
# Was im Spiel einmal zu tun ist (je Charakter)
# ---------------------------------------------------------------------------

def spielstand(con):
    """Je bekanntem Charakter, was die eigene Erfassung schon gesehen hat. Gibt [dict(charakter, name, orte{ort: zeit|None}, login,
    berufe [(beruf, zeit|None)], haendler)] zurueck. Jede Tabelle darf fehlen."""
    tab = _tabellen(con)
    chars = []
    for sql in ("SELECT schluessel FROM charakter", "SELECT DISTINCT charakter FROM bestand_aufnahme", "SELECT DISTINCT charakter FROM bestand_teil"):
        try:
            chars += [z[0] for z in con.execute(sql) if z[0]]
        except Exception:
            pass
    chars = sorted(set(chars), key=lambda c: (_name(c).lower(), c))
    teile = eigen_bestand.gesehene_teile(con)
    gold = set()
    try:
        gold = {z[0] for z in con.execute("SELECT DISTINCT charakter FROM gold_stand WHERE quelle='eigen'")}
    except Exception:
        pass
    berufe = {}
    try:
        for z in con.execute("SELECT charakter, beruf FROM charakter_beruf ORDER BY beruf"):
            if _norm(z[1]) not in ds.OHNE_REZEPTFENSTER:
                berufe.setdefault(z[0], []).append(z[1])
    except Exception:
        pass
    fenster = {}
    if "eigen_beruf" in tab:
        try:
            for z in con.execute("SELECT charakter, beruf, fenster_zeit FROM eigen_beruf"):
                fenster[(z[0], _norm(z[1]))] = z[2] or 0
                if _norm(z[1]) not in ds.OHNE_REZEPTFENSTER and z[1] not in berufe.get(z[0], []):
                    berufe.setdefault(z[0], []).append(z[1])
        except Exception:
            pass
    haendler = set()
    if "eigen_buchung" in tab:
        try:
            haendler |= {z[0] for z in con.execute("SELECT DISTINCT player FROM eigen_buchung WHERE source='Vendor'")}
        except Exception:
            pass
    try:
        haendler |= {z[0] for z in con.execute("SELECT DISTINCT charakter FROM addon_eintrag WHERE art IN ('haendler_verkauf', 'haendler_kauf')")}
    except Exception:
        pass
    aus = []
    for c in chars:
        t = teile.get(c, {})
        orte = {o: (t[o]["zeit"] if o in t else None) for o, _ in ORTE}
        aus.append(dict(charakter=c, name=_name(c), orte=orte, login=orte["tasche"] or (c in gold) or None,
                        berufe=[(x, fenster.get((c, _norm(x)))) for x in berufe.get(c, [])],
                        haendler=c in haendler or _name(c) in haendler))
    return aus


def offene_schritte(stand):
    """Die offenen Schritte als (charakter, Satz), in der Reihenfolge, in der sie am meisten bringen. Ohne bekannten Charakter: einloggen."""
    if not stand:
        return [(None, "Mit jedem Charakter einmal einloggen")]
    aus = []
    for s in stand:
        n = s["name"]
        if not s["login"]:
            aus.append((s["charakter"], "Mit %s einloggen" % n))
        for o in ("bank", "post", "auktion"):
            if not s["orte"][o]:
                aus.append((s["charakter"], ORT_TUN[o] % n))
        for beruf, zeit in s["berufe"]:
            if not zeit:
                aus.append((s["charakter"], "Bei %s das Berufsfenster %s öffnen" % (n, _beruf_wort(beruf))))
        if not s["haendler"]:
            aus.append((s["charakter"], "Mit %s beim Händler etwas verkaufen" % n))
    reihe = {"einloggen": 0, "Bank": 1, "Briefkasten": 2, "Berufsfenster": 3, "Auktionen": 4, "Händler": 5}
    return sorted(aus, key=lambda x: next((v for k, v in reihe.items() if k in x[1]), 9))


def _bei(schritte):
    chars = {c for c, _ in schritte if c}
    if not chars:
        return "noch kein Charakter bekannt"
    return "bei %d Charakter%s" % (len(chars), "" if len(chars) == 1 else "en")


def tipp_spiel(stand):
    """Der eine Satz fuer den Charakter mit den meisten offenen Schritten: 'Mit X: einloggen, Bank öffnen, …; danach /reload.'"""
    if not stand:
        return "Mit jedem Charakter einmal einloggen, danach /reload."
    teile_je = []
    for s in stand:
        teile = [] if s["login"] else ["einloggen"]
        teile += [w for o, w in (("bank", "Bank öffnen"), ("post", "Briefkasten öffnen"), ("auktion", "im Auktionshaus den Reiter Auktionen öffnen"))
                  if not s["orte"][o]]
        teile += ["Berufsfenster %s öffnen" % _beruf_wort(x) for x, z in s["berufe"] if not z]
        teile += [] if s["haendler"] else ["beim Händler etwas verkaufen"]
        teile_je.append((len(teile), s["name"], teile))
    n, name, teile = sorted(teile_je, key=lambda x: (-x[0], x[1].lower()))[0]
    if not n:
        return "Die eigene Erfassung kennt alles einmal."
    return "Mit %s: %s%s; danach /reload." % (name, ", ".join(teile[:4]), ", …" if n > 4 else "")


def _haken(zeit, jetzt):
    if zeit:
        return b.Html(_wort("✓", "gruen") + (b.info("Zuletzt gelesen %s (%s)." % (uhr(zeit), vor(zeit, jetzt))) if isinstance(zeit, int) and zeit > 1 else ""))
    return _wort("offen", "gelb")


def _addon_tun():
    """Unterzeile der Kachel "Eigenes Addon", solange es nie etwas geliefert hat."""
    return "Einrichtung › Addon installieren, dann einloggen" if konfigm.installiert() else "einloggen, dann /reload"


def _teil_spiel(con, konfig, jetzt, stand):
    leer_ganz = not any(s["login"] or any(s["orte"].values()) or any(z for _, z in s["berufe"]) or s["haendler"] for s in stand)
    t = []
    if leer_ganz:
        t.append("<p>Die eigene Erfassung im Addon ist neu und hat noch keine Daten geliefert.%s Einmal je Charakter:</p><ol>%s</ol>"
                 % (e(INSTALLIERT_VORHER) if konfigm.installiert() else "", "".join("<li>%s</li>" % e(x) for x in SCHRITTE)))
    if not stand:
        t.append(b.leer("Noch kein Charakter bekannt. Mit jedem Charakter einmal einloggen, dann /reload."))
        return "".join(t)
    zeilen = []
    for s in stand:
        if s["berufe"]:
            offen = [_beruf_wort(x) for x, z in s["berufe"] if not z]
            if offen:
                beruf = b.Html(_wort("offen", "gelb") + " " + e(", ".join(offen)))
            else:
                beruf = _haken(max(z for _, z in s["berufe"]), jetzt)
        else:
            beruf = None
        zeilen.append(b.zeile(s["name"], _haken(s["login"], jetzt), _haken(s["orte"]["bank"], jetzt), _haken(s["orte"]["post"], jetzt),
                              _haken(s["orte"]["auktion"], jetzt), beruf, _haken(s["haendler"], jetzt)))
    t.append(b.tabelle([b.spalte("Charakter"), b.spalte("Einloggen", "zustand"), b.spalte("Bank", "zustand"), b.spalte("Briefkasten", "zustand"),
                        b.spalte("Auktionen", "zustand", "Im Auktionshaus den Reiter „Auktionen“ öffnen: So sieht das Addon deine laufenden Angebote."),
                        b.spalte("Berufsfenster", "zustand", "Jedes Berufsfenster mit Rezepten einmal öffnen. Sammelberufe ohne Fenster zählen nicht."),
                        b.spalte("Händler", "zustand", "Einmal beim Händler etwas verkaufen: So prüft das Addon seine eigene Buchhaltung.")],
                       zeilen, titel="Je Charakter", kennung="datenstand-spiel"))
    t.append("<p class='unter-tabelle'><span>Danach /reload eingeben oder ausloggen: Erst dann schreibt das Spiel die Daten, und das Programm liest sie.</span></p>")
    return "".join(t)


# ---------------------------------------------------------------------------
# Was das Programm schon weiss
# ---------------------------------------------------------------------------

def _quellen_text(quellen):
    return ", ".join(QUELLE_WORT.get(q, q) for q in quellen) or None


def _bereich_detail(x, jetzt):
    teile = [("Was am meisten bringt", x["tipp"]), ("Quellen", _quellen_text(x["quellen"]))]
    inhalt = str(_fakten(teile))
    if x["funktion"] == "bestaende" and x["teile"]:
        inhalt += b.tabelle([b.spalte("Charakter")] + [b.spalte(t, "zustand") for _, t in ds.ORTE],
                            [b.zeile(_name(t["charakter"]), *[_haken(t["orte"].get(o), jetzt) for o, _ in ds.ORTE]) for t in x["teile"]])
    if x["funktion"] == "rezepte" and x["teile"]:
        inhalt += b.tabelle([b.spalte("Charakter"), b.spalte("Beruf", symbole=("beruf",)), b.spalte("Berufsfenster", "zustand")],
                            [b.zeile(_name(t["charakter"]), _beruf_wort(t["beruf"]), _wort("gesehen", "gruen") if t["gesehen"] else _wort("offen", "gelb"))
                             for t in x["teile"]])
    return b.Html(inhalt) if inhalt else None


def _teil_bereiche(u, jetzt):
    zeilen = []
    for x in u["bereiche"]:
        f = x["fortschritt"]
        balken = None
        if f:
            wert = f["wert"] or 0
            satz = ("%s %s, genug ab %s" if wert >= (f["ziel"] or 0) else "%s von %s %s")
            satz = satz % ((zahl(wert), f["einheit"] or "", zahl(f["ziel"])) if wert >= (f["ziel"] or 0) else (zahl(wert), zahl(f["ziel"]), f["einheit"] or ""))
            balken = (b.balken(wert, None, f["ziel"], satz, beschriftung=x["titel"]),
                      wert / f["ziel"] if f["ziel"] else 0)
        grund = x["grund"] or ("Alle Daten da." if x["zustand"] == ds.VOLL else None)
        zeilen.append(b.zeile(x["titel"], (_wort(x["text"], FARBE.get(x["zustand"], "grau")), ds.RANG.get(x["zustand"], 2)), _kurz(grund), balken,
                              _kurz(_quellen_text(x["quellen"]), 40), detail=_bereich_detail(x, jetzt)))
    return b.tabelle([b.spalte("Bereich"), b.spalte("Zustand", "zustand"), b.spalte("Grund"), b.spalte("Fortschritt"), b.spalte("Quellen")],
                     zeilen, titel="Je Bereich", kennung="datenstand-bereiche", sortierbar=True)


# ---------------------------------------------------------------------------
# Eigene Erfassung gegen fremde Quelle (Beweis)
# ---------------------------------------------------------------------------

def _ergebnis(thema, gegen, urteil, farbe, fehlt=None, detail=None, eigen=True):
    """Eine Zeile des Beweises. eigen: ob es schon eigene Daten gibt; farbe gruen heisst bestaetigt."""
    return dict(thema=thema, gegen=gegen, urteil=urteil, farbe=farbe, fehlt=fehlt, detail=detail, eigen=eigen)


def _erster_schritt(schritte, wort):
    s = [x for _, x in schritte if wort in x]
    if not s:
        return None
    return "%s%s." % (s[0], (" (und %d weitere)" % (len(s) - 1)) if len(s) > 1 else "")


def beweis_bestand(con, konfig, jetzt, schritte):
    thema, gegen = "Bestand", "Syndicator"
    n_eigen = _anzahl(con, "SELECT COUNT(*) FROM bestand_aufnahme WHERE quelle='eigen'")
    if not n_eigen:
        tun = _erster_schritt(schritte, "Bank") or _erster_schritt(schritte, "einloggen") or "Mit jedem Charakter einloggen und die Bank öffnen, dann /reload."
        return _ergebnis(thema, gegen, "noch keine eigenen Daten", "grau", tun, b.leer(
            "Das Addon hat noch keinen Bestand geliefert. Es liest die Taschen beim Einloggen, die Bank beim Öffnen der Bank, die Post am "
            "Briefkasten und die eigenen Angebote im Reiter Auktionen; danach /reload."), eigen=False)
    ab = eigen_bestand.abgleich(con)
    gleich = anders = orte_n = 0
    beispiele, zeilen, gold = [], [], []
    for c, d in sorted(ab.items(), key=lambda kv: _name(kv[0]).lower()):
        for o, titel in ORTE:
            x = d["orte"][o]
            n_anders = len(x["nur_eigen"]) + len(x["nur_fremd"]) + len(x["abweichend"])
            vergleichbar = x["eigen_gesehen"] and d["fremd_seit"] is not None
            if vergleichbar:
                orte_n += 1
                gleich += x["gleich"]
                anders += n_anders
                for i, m in x["nur_eigen"]:
                    beispiele.append((c, titel, i, m, None))
                for i, m in x["nur_fremd"]:
                    beispiele.append((c, titel, i, None, m))
                for i, m1, m2 in x["abweichend"]:
                    beispiele.append((c, titel, i, m1, m2))
            if x["eigen_gesehen"] or d["fremd_seit"]:
                zeilen.append(b.zeile(_name(c), titel, (e(uhr(x["eigen_zeit"])) if x["eigen_zeit"] else _wort("nicht gesehen", "gelb"), x["eigen_zeit"] or 0),
                                      (e(uhr(x["fremd_zeit"])), x["fremd_zeit"]) if x["fremd_zeit"] else None,
                                      x["gleich"] if vergleichbar else None, n_anders if vergleichbar else None,
                                      (_wort("stimmt", "gruen") if x["stimmt"] else _wort("weicht ab", "gelb")) if vergleichbar else _wort("nur eine Quelle", "grau")))
        if d["gold_eigen"] or d["gold_fremd"]:
            gold.append((_name(c), d["gold_eigen"], d["gold_fremd"]))
    if orte_n == 0:
        urteil, farbe = "nur eigene Daten", "blau"
    elif anders == 0:
        urteil, farbe = "stimmt überein", "gruen"
    else:
        urteil, farbe = "%s von %s Items gleich" % (zahl(gleich), zahl(gleich + anders)), "gelb"
    fehlt_ort = [x for x in schritte if any(w in x[1] for w in ("einloggen", "Bank", "Briefkasten", "Auktionen"))]
    fehlt = ("%s." % fehlt_ort[0][1] + (" Dazu %d weitere Orte." % (len(fehlt_ort) - 1) if len(fehlt_ort) > 1 else "")) if fehlt_ort else None
    if orte_n == 0 and not fehlt:
        fehlt = "Syndicator fehlt oder kennt diese Orte nicht; die eigene Erfassung trägt allein."
    namen = _namen(con, [x[2] for x in beispiele[:BEISPIELE]])
    inhalt = str(b.tabelle([b.spalte("Charakter"), b.spalte("Ort"), b.spalte("Eigen gelesen"), b.spalte("Syndicator vom"), b.spalte("Items gleich", "zahl"),
                            b.spalte("Items anders", "zahl", "Nur in einer Quelle oder mit anderer Menge. Kleine Unterschiede entstehen, wenn beide zu verschiedenen Zeiten gelesen haben."),
                            b.spalte("Urteil", "zustand")], zeilen, leer_text="Noch kein Ort zum Vergleichen."))
    if beispiele:
        inhalt += b.tabelle([b.spalte("Charakter"), b.spalte("Ort"), b.spalte("Item", "item"), b.spalte("Eigen", "zahl"), b.spalte("Syndicator", "zahl")],
                            [b.zeile(_name(c), o, _item(konfig, namen, i), m1, m2) for c, o, i, m1, m2 in beispiele[:BEISPIELE]],
                            titel="Beispiele für Unterschiede", stand=("die ersten %d von %d" % (BEISPIELE, len(beispiele))) if len(beispiele) > BEISPIELE else None)
    if gold:
        inhalt += str(_fakten([("Gold %s" % n, "eigen %s · Syndicator %s" % (seiten.geld(ge["kupfer"]) if ge else "–", seiten.geld(gf["kupfer"]) if gf else "–"))
                               for n, ge, gf in gold]))
    return _ergebnis(thema, gegen, urteil, farbe, fehlt, b.Html(inhalt))


def beweis_rezepte(con, konfig, jetzt, schritte):
    thema, gegen = "Gelernte Rezepte", "FojjiCore"
    tab = _tabellen(con)
    n_eigen = (_anzahl(con, "SELECT COUNT(*) FROM eigen_beruf") if "eigen_beruf" in tab else 0) + (
        _anzahl(con, "SELECT COUNT(*) FROM eigen_rezept") if "eigen_rezept" in tab else 0)
    if not n_eigen:
        tun = _erster_schritt(schritte, "Berufsfenster") or "Bei jedem Charakter jedes Berufsfenster einmal öffnen, dann /reload."
        return _ergebnis(thema, gegen, "noch keine eigenen Daten", "grau", tun, b.leer(
            "Das Addon hat noch kein Berufsfenster gelesen. Es liest Rezepte und Zutaten, sobald ein Berufsfenster offen ist; danach /reload."), eigen=False)
    ab = eigen_rezepte.abgleich(con)
    zz = ab.get("zeilen") or []
    eigen_zz = [z for z in zz if not z["nur_fremder_besitzer"]]
    gleich = sum(z["gleich"] for z in eigen_zz)
    nur_fojji = sum(len(z["nur_fojji"]) for z in eigen_zz)
    nur_eigen = sum(len(z["nur_eigen"]) for z in eigen_zz)
    anders = sum(len(z["zutaten_anders"]) for z in eigen_zz)
    vergleich = gleich + nur_fojji
    if not vergleich:
        urteil, farbe = "nur eigene Daten", "blau"
    elif nur_fojji == 0 and anders == 0:
        urteil, farbe = "stimmt überein", "gruen"
    else:
        urteil, farbe = "%s von %s Rezepten gleich" % (zahl(gleich - anders), zahl(vergleich)), "gelb"
    fremd = [z for z in zz if z["nur_fremder_besitzer"]]
    fehlt = _erster_schritt(schritte, "Berufsfenster")
    if not fehlt and fremd:
        fehlt = "FojjiCore kennt noch %d Beruf%s, die das Addon nicht gelesen hat: %s." % (
            len(fremd), "" if len(fremd) == 1 else "e", ", ".join("%s (%s)" % (_beruf_wort(z["beruf"]), _name(z["besitzer"])) for z in fremd[:3]))
    if not fehlt and nur_fojji:
        fehlt = "%d Rezepte kennt nur FojjiCore: das Berufsfenster noch einmal ganz öffnen (alle Kategorien aufgeklappt)." % nur_fojji
    zeilen = [b.zeile(_name(z["charakter"] or z["besitzer"]), _beruf_wort(z["beruf"]), z["gleich"], len(z["nur_eigen"]), len(z["nur_fojji"]), len(z["zutaten_anders"]),
                      (e(uhr(z["fenster_zeit"])), z["fenster_zeit"]) if z["fenster_zeit"] else _wort("nie", "gelb"),
                      None if z["voll"] is None else (_wort("ganz", "gruen") if z["voll"] else _wort("teilweise", "gelb")), leise=z["nur_fremder_besitzer"])
              for z in zz]
    inhalt = str(b.tabelle([b.spalte("Charakter"), b.spalte("Beruf"), b.spalte("Gleich", "zahl"), b.spalte("Nur eigen", "zahl"), b.spalte("Nur FojjiCore", "zahl"),
                            b.spalte("Zutaten anders", "zahl"), b.spalte("Fenster gelesen"), b.spalte("Gelesen", "zustand", "Ganz: Das Addon hat alle Rezepte des Fensters gesehen.")],
                           zeilen, leer_text="Noch nichts zu vergleichen.", kopf_zusatz=b.info("Graue Zeilen: Berufe, die nur FojjiCore kennt.") if fremd else None))
    nur_f = [(z, r) for z in eigen_zz for r in z["nur_fojji"]]
    if nur_f:
        inhalt += str(_fakten([("Nur FojjiCore", ", ".join("%s (%s)" % (r["name"] or r["zauber"], _beruf_wort(z["beruf"])) for z, r in nur_f[:BEISPIELE])
                                + (" und %d weitere" % (len(nur_f) - BEISPIELE) if len(nur_f) > BEISPIELE else ""))]))
    if nur_eigen:
        inhalt += str(_fakten([("Nur eigen", "%d Rezepte hat erst das Addon gefunden." % nur_eigen)]))
    return _ergebnis(thema, gegen, urteil, farbe, fehlt, b.Html(inhalt))


def _art_name(art, quelle):
    if art in GELD_ART:
        return "%s: %s" % (GELD_ART[art], quelle or "?")
    return seiten.ART_NAME.get((art, quelle or "Auction"), "%s (%s)" % (art, quelle or "–"))


def beweis_buchhaltung(con, konfig, jetzt, schritte):
    thema, gegen = "Buchhaltung", "TSM"
    tab = _tabellen(con)
    eigene = ("eigen_buchung", "eigen_auktion_ende", "eigen_geld")
    n_eigen = sum(_anzahl(con, "SELECT COUNT(*) FROM %s" % t) for t in eigene if t in tab)
    if not n_eigen:
        tun = _erster_schritt(schritte, "Händler") or "Beim Händler etwas verkaufen oder am Auktionshaus etwas kaufen, dann /reload."
        return _ergebnis(thema, gegen, "noch keine eigenen Daten", "grau", tun, b.leer(
            "Das Addon hat noch keine eigene Buchung geliefert. Es schreibt Verkäufe und Käufe beim Händler, am Auktionshaus und aus der Post mit; "
            "danach /reload."), eigen=False)
    if any(t not in tab for t in eigene) or any("quelle" not in _spalten(con, t) for t in ("buchung", "auktion_ende", "geldbewegung")):
        return _ergebnis(thema, gegen, "noch nicht vergleichbar", "grau", "Das Programm richtet die Buchhaltung beim nächsten Lauf des Sammlers ein.",
                         b.leer("%s eigene Buchungen sind da; der Vergleich mit TSM folgt nach dem nächsten Lauf des Sammlers." % zahl(n_eigen)))
    ab = eigen_buch.abgleich(con)
    g = ab["gesamt"]
    if not g["tsm"] and not g["treffer"]:
        urteil, farbe = "nur eigene Daten", "blau"
        fehlt = "TSM hat im selben Zeitraum keine Buchungen; die eigene Buchhaltung trägt allein (%s Einträge)." % zahl(n_eigen)
    elif not g["nur_tsm"] and not g["nur_eigen"]:
        urteil, farbe, fehlt = "stimmt überein", "gruen", None
    else:
        urteil = "%s von %s Buchungen gleich" % (zahl(g["treffer"]), zahl(g["tsm"]))
        farbe = "gelb" if (g["anteil"] or 0) >= 0.5 else "rot"
        teile = []
        if g["nur_tsm"]:
            teile.append("%s nur bei TSM" % zahl(g["nur_tsm"]))
        if g["nur_eigen"]:
            teile.append("%s nur im Addon" % zahl(g["nur_eigen"]))
        fehlt = ", ".join(teile) + "."
    zeilen, beispiele = [], []
    for a in ab["arten"]:
        zeilen.append(b.zeile(_name(a["charakter"]), _art_name(a["art"], a["quelle"]), a["treffer"], a["nur_eigen"], a["nur_tsm"], a["eigen"]["kupfer"] or None,
                              a["tsm"]["kupfer"] or None))
        beispiele += [(a, "nur TSM", x) for x in a["beispiele_nur_tsm"]] + [(a, "nur Addon", x) for x in a["beispiele_nur_eigen"]]
    inhalt = str(b.tabelle([b.spalte("Charakter"), b.spalte("Art"), b.spalte("Gleich", "zahl"), b.spalte("Nur Addon", "zahl"), b.spalte("Nur TSM", "zahl"),
                            b.spalte("Summe Addon", "geld"), b.spalte("Summe TSM", "geld")], zeilen, sortierbar=True,
                           leer_text="Kein gemeinsamer Zeitraum: TSM hat seit dem ersten eigenen Eintrag nichts gebucht.",
                           kopf_zusatz=b.info("Verglichen wird nur der Zeitraum, in dem beide mitgeschrieben haben: vom ersten Eintrag des Addons bis zur letzten "
                                              "Buchung von TSM. Gleich heißt: gleiches Item, gleiche Menge, Preis bis 1 % gleich, Zeit nah beieinander.")))
    if beispiele:
        namen = _namen(con, [str(x.get("item", "")).split("::")[0][2:] for _, _, x in beispiele[:BEISPIELE]])
        inhalt += b.tabelle([b.spalte("Charakter"), b.spalte("Wo"), b.spalte("Art"), b.spalte("Item", "item"), b.spalte("Menge", "zahl"), b.spalte("Zeit")],
                            [b.zeile(_name(a["charakter"]), wo, _art_name(a["art"], a["quelle"]), _item_aus_text(konfig, namen, x.get("item")) if x.get("item") else "–",
                                     x.get("menge"), uhr(x.get("zeit"))) for a, wo, x in beispiele[:BEISPIELE]],
                            titel="Beispiele für Unterschiede", stand=("die ersten %d von %d" % (BEISPIELE, len(beispiele))) if len(beispiele) > BEISPIELE else None)
    if ab.get("gold"):
        inhalt += str(_fakten([("Gold %s" % _name(x["charakter"]), "Addon %s · TSM %s" % (seiten.geld(x["eigen"][1]) if x.get("eigen") else "–",
                                                                                      seiten.geld(x["tsm"][1]) if x.get("tsm") else "–")) for x in ab["gold"]]))
    return _ergebnis(thema, gegen, urteil, farbe, fehlt, b.Html(inhalt))


def _quote(teil):
    """Anteil gleicher Werte ueber alle Spalten eines Abgleichs der Spieldaten."""
    gleich = sum(v["gleich"] for v in teil.values() if isinstance(v, dict) and "gleich" in v and "abweichend" in v)
    alle = gleich + sum(v["abweichend"] for v in teil.values() if isinstance(v, dict) and "gleich" in v and "abweichend" in v)
    return _anteil(gleich, alle)


def beweis_spieldaten(con, konfig, jetzt, schritte):
    thema, gegen = "Items und alle Rezepte aus den Spieldaten", "TSM und FojjiCore_Professions"
    tab = _tabellen(con)
    noetig = ("spiel_item", "spiel_rezept", "spiel_rezept_zutat")
    n = sum(_anzahl(con, "SELECT COUNT(*) FROM %s" % t) for t in noetig[:2] if t in tab)
    if not n or any(t not in tab for t in noetig):
        return _ergebnis(thema, gegen, "noch nicht eingelesen", "grau", "Das Programm liest die Spieldateien selbst; im Spiel ist dafür nichts zu tun.",
                         b.leer("Die Spieldaten sind noch nicht eingelesen. Sie liefern Itemnamen, Qualität, Händlerpreise und alle Rezepte ohne fremde Addons."),
                         eigen=False)
    ab = spieldaten.abgleich(con, beispiele=5)
    it, re_ = ab["items"], ab["rezepte"]
    qi, qr = _quote(it), _quote(re_)
    if not it.get("beide") and not re_.get("beide"):
        urteil, farbe = "nur eigene Daten", "blau"
    else:
        tief = min(q for q in (qi, qr) if q is not None) if (qi is not None or qr is not None) else 1
        urteil = "Items %s gleich, Rezepte %s gleich" % (_prozent(qi), _prozent(qr))
        farbe = "gruen" if tief >= 0.98 else ("gelb" if tief >= 0.9 else "rot")
    teile = []
    if it.get("nur_fremd"):
        teile.append("%s Items nur bei TSM" % zahl(it["nur_fremd"]))
    if re_.get("nur_fremd"):
        teile.append("%s Rezepte nur bei FojjiCore" % zahl(re_["nur_fremd"]))
    fehlt = (", ".join(teile) + ".") if teile else None

    def tabelle(daten, woerter, titel):
        zeilen = [b.zeile(woerter.get(k, k), v["gleich"], v["abweichend"], v.get("fehlt_in_spieldaten"))
                  for k, v in daten.items() if isinstance(v, dict) and "gleich" in v and "abweichend" in v]
        return b.tabelle([b.spalte("Wert"), b.spalte("Gleich", "zahl"), b.spalte("Anders", "zahl"), b.spalte("Fehlt in den Spieldaten", "zahl")], zeilen,
                         titel=titel, stand="%s in beiden, %s nur Spieldaten, %s nur fremd" % (zahl(daten.get("beide")), zahl(daten.get("nur_spiel")), zahl(daten.get("nur_fremd"))),
                         sortierbar=True)
    inhalt = "<div class='zweispaltig'><div>%s</div><div>%s</div></div>" % (tabelle(it, ITEM_WORT, "Items gegen TSM"), tabelle(re_, REZEPT_WORT, "Rezepte gegen FojjiCore"))
    return _ergebnis(thema, gegen, urteil, farbe, fehlt, b.Html(inhalt))


def _tsm_preise_da(con):
    return _anzahl(con, "SELECT COUNT(*) FROM (SELECT 1 FROM stand WHERE ausgewertet>0 LIMIT 1)") > 0


def beweis_markt(con, konfig, jetzt, schritte, rechnen=False):
    thema, gegen = "Marktwerte ohne TSM", "TSM-Preisdatei"
    if not _tsm_preise_da(con):
        return _ergebnis(thema, gegen, "nichts zu vergleichen", "blau", "Ohne TSM-Preisdatei kommen die Marktwerte allein aus der öffentlichen Quelle und deinen Besuchen.",
                         b.leer("Es gibt keine Preise von TSM. Die Werte ohne TSM sind die einzigen; es gibt nichts, womit sie sich vergleichen ließen."))
    if not rechnen:
        return _ergebnis(thema, gegen, "nicht gerechnet", "grau", b.Html(b.verweis("Jetzt vergleichen", PFAD + "?markt=1#beweis") + " " + e("(dauert etwa eine Sekunde)")),
                         b.leer("Der Vergleich rechnet jedes Item zweimal (mit und ohne TSM) und läuft darum nur auf Anforderung."))
    ab = marktquelle.abgleich(con, konfig, jetzt=jetzt)
    gr = ab.get("groessen") or {}
    mv = gr.get("mv14") or {}
    if not mv.get("n"):
        mv = gr.get("N") or {}
    if not mv.get("n"):
        return _ergebnis(thema, gegen, "nichts zu vergleichen", "blau", "Kein Item hat einen Normalpreis aus beiden Quellen.",
                         b.leer("Kein Item hat einen Normalpreis mit und ohne TSM."))
    nah = mv.get("in_25") or 0
    urteil = "Normalpreis: %s nah dran" % _prozent(nah)
    farbe = "gruen" if nah >= 0.8 else ("gelb" if nah >= 0.5 else "rot")
    cg, cn = ab.get("chance_gleich") or (0, 0)
    fehlt = ("Verkaufschance bei %s von %s Items gleich; Verkaufszahlen der Region gibt es nur bei TSM." % (zahl(cg), zahl(cn))) if cn else \
        "Verkaufszahlen der Region gibt es nur bei TSM."
    zeilen = []
    for g in ("min", "akt", "mv14", "h60", "N", "vpt", "vq"):
        v = gr.get(g) or {}
        if not v.get("n"):
            zeilen.append(b.zeile(GROESSE_WORT.get(g, g), 0, None, None, None, None, leise=True))
            continue
        mitte = v["median"] - 1
        zeilen.append(b.zeile(GROESSE_WORT.get(g, g), v["n"], ((("%+d %%" % round(mitte * 100)) if round(mitte * 100) else "±0 %").replace("-", "−"), mitte), (_prozent(v["in_10"]), v["in_10"]),
                              (_prozent(v["in_25"]), v["in_25"]), (_prozent(v["faktor_2"]), v["faktor_2"])))
    inhalt = str(b.tabelle([b.spalte("Wert"), b.spalte("Items", "zahl"), b.spalte("Mitte", "zahl", "Typische Abweichung ohne TSM gegen TSM (Median)."),
                            b.spalte("bis 10 % daneben", "zahl"), b.spalte("bis 25 % daneben", "zahl"), b.spalte("höchstens doppelt oder halb", "zahl")],
                           zeilen, titel="Ohne TSM gegen TSM", stand="%s Items" % zahl(ab.get("items"))))
    herkunft = ab.get("herkunft_ohne_tsm") or {}
    arten = sorted({h for v in herkunft.values() for h in v}, key=lambda h: list(HERKUNFT_WORT).index(h) if h in HERKUNFT_WORT else 99)
    if herkunft:
        inhalt += b.tabelle([b.spalte("Wert ohne TSM")] + [b.spalte(HERKUNFT_WORT.get(h, h), "zahl") for h in arten],
                            [b.zeile(GROESSE_WORT.get(g, g), *[herkunft[g].get(h, 0) for h in arten]) for g in marktquelle.GROESSEN if g in herkunft],
                            titel="Woher die Werte ohne TSM kommen")
    inhalt += str(_fakten([("Reihenfolge Verkäufe je Tag", ("%s (1 heißt: gleiche Reihenfolge wie bei TSM)" % ("%.2f" % ab["vpt_rang"]).replace(".", ","))
                            if isinstance(ab.get("vpt_rang"), (int, float)) else None),
                           ("Verkaufschance", ("bei %s von %s Items gleich" % (zahl(cg), zahl(cn))) if cn else None)]))
    return _ergebnis(thema, gegen, urteil, farbe, fehlt, b.Html(inhalt))


THEMEN = (("bestand", "Bestand", "Syndicator", beweis_bestand), ("rezepte", "Gelernte Rezepte", "FojjiCore", beweis_rezepte),
          ("buchhaltung", "Buchhaltung", "TSM", beweis_buchhaltung),
          ("spieldaten", "Items und alle Rezepte aus den Spieldaten", "TSM und FojjiCore_Professions", beweis_spieldaten),
          ("markt", "Marktwerte ohne TSM", "TSM-Preisdatei", beweis_markt))


def beweise(con, konfig, jetzt, schritte, markt=False):
    """Je Thema ein Ergebnis (dict wie _ergebnis); ein Fehler macht nur dieses Thema 'nicht verfuegbar'."""
    aus = []
    for kennung, thema, gegen, f in THEMEN:
        kw = dict(rechnen=markt) if kennung == "markt" else {}
        r, fehler = _sicher("Abgleich " + thema, f, con, konfig, jetzt, schritte, **kw)
        if fehler:
            r = _ergebnis(thema, gegen, "nicht verfügbar", "grau", "Der Vergleich ist gerade gescheitert (%s)." % fehler,
                          _nicht_verfuegbar("Der Vergleich", fehler), eigen=False)
        r["kennung"] = kennung
        aus.append(r)
    return aus


def _teil_beweis(liste):
    zeilen = [b.zeile(x["thema"], x["gegen"], (_wort(x["urteil"], x["farbe"]), {"gruen": 0, "gelb": 1, "rot": 2, "blau": 3}.get(x["farbe"], 4)),
                      x["fehlt"] if isinstance(x["fehlt"], b.Html) else _kurz(x["fehlt"], 90), detail=x["detail"]) for x in liste]
    return b.tabelle([b.spalte("Thema"), b.spalte("Verglichen mit"), b.spalte("Urteil", "zustand"), b.spalte("Was noch fehlt")], zeilen,
                     titel="Je Thema", kennung="datenstand-beweis")


# ---------------------------------------------------------------------------
# Quellen
# ---------------------------------------------------------------------------

def _quelle_wort(q):
    if q["zustand"] == "da":
        return _wort("da", "gruen")
    if q["zustand"] == "veraltet":
        return _wort("veraltet", "gelb")
    return _wort("noch nicht gesehen", "rot") if q["eigen"] else _wort("nicht vorhanden", "grau")


def _teil_quellen(con, konfig, jetzt):
    liste = abfragen.quellen_zustand(con, konfig, jetzt)
    zeilen = [b.zeile(q["titel"], _wort("eigen", "blau") if q["eigen"] else _wort("Zusatz", "grau"), _quelle_wort(q),
                      (e(vor(q["mtime"], jetzt)), -(q["mtime"] or 0)) if q["mtime"] else None, q["ersatz"] or None,
                      detail=_fakten([("Zustand", q["text"]), ("Datei", q["pfad"]), ("Gelesene Fassungen", zahl(q["fassungen"])),
                                      ("Letztes Ergebnis", q["ergebnis"]), ("Hinweis", q["hinweis"])]))
              for q in liste]
    return liste, b.tabelle([b.spalte("Quelle"), b.spalte("Art", "zustand", "Eigen: das eigene Addon. Zusatz: ein fremdes Addon, freiwillig. Fehlt es, gilt der Ersatz."),
                             b.spalte("Zustand", "zustand"), b.spalte("Stand"), b.spalte("Ersatz, wenn sie fehlt")], zeilen,
                            titel="Dateien, aus denen das Programm liest", kennung="datenstand-quellen")


# ---------------------------------------------------------------------------
# Seite
# ---------------------------------------------------------------------------

def seite_datenstand(con, konfig, jetzt, token=None, reiter="", q=None):
    """Bereich Datenstand. q: erste Werte der Adressparameter; markt=1 rechnet den Marktvergleich mit."""
    q = q or {}
    markt = str(q.get("markt") or "").strip() in ("1", "ja")
    t = ["<h1>Datenstand</h1>"]

    u, fehler_u = _sicher("Übersicht", ds.uebersicht, con, konfig, jetzt)
    stand, fehler_s = _sicher("Spielstand", spielstand, con)
    stand = stand or []
    schritte = offene_schritte(stand)
    liste = beweise(con, konfig, jetzt, schritte, markt)
    quellen = _sicher("Quellen", _teil_quellen, con, konfig, jetzt)

    # Ebene 1: Kennzahlen und der eine Tipp
    if u:
        t.append("<p class='leise'>%s</p>" % e(u["satz"]))
    k = []
    if u:
        z = u["zaehler"]
        k.append(("Was das Programm weiß", "%d von %d voll" % (z[ds.VOLL], len(u["bereiche"])), "%d eingeschränkt, %d noch nicht" % (z[ds.EINGESCHRAENKT], z[ds.NOCH_NICHT]),
                  "gruen" if z[ds.VOLL] == len(u["bereiche"]) else "gelb"))
    bestaetigt = sum(1 for x in liste if x["farbe"] == "gruen")
    ohne = sum(1 for x in liste if not x["eigen"])
    k.append(("Eigene Erfassung", "%d von %d bestätigt" % (bestaetigt, len(liste)), ("%d noch ohne eigene Daten" % ohne) if ohne else "alle Themen mit eigenen Daten",
              "gruen" if bestaetigt == len(liste) else ("gelb" if bestaetigt else "")))
    if quellen[0]:
        ql = quellen[0][0]
        eigen = next((x for x in ql if x["eigen"]), None)
        fremd = [x for x in ql if not x["eigen"]]
        if eigen:
            k.append(("Eigenes Addon", "da" if eigen["zustand"] == "da" else ("veraltet" if eigen["zustand"] == "veraltet" else "noch nicht gesehen"),
                      vor(eigen["mtime"], jetzt) if eigen["mtime"] else _addon_tun(), {"da": "gruen", "veraltet": "gelb"}.get(eigen["zustand"], "rot")))
        k.append(("Fremde Addons", "%d von %d da" % (sum(1 for x in fremd if x["zustand"] == "da"), len(fremd)), "freiwillig, jedes mit eigenem Ersatz"))
    k.append(("Im Spiel offen", ("%d Schritte" % len(schritte)) if schritte else "nichts", _bei(schritte) if schritte else "alles einmal gesehen",
              "gelb" if schritte else "gruen"))
    t.append(seiten.kacheln([(x[0], e(x[1]), x[2], x[3] if len(x) > 3 else "") for x in k]))
    if u and u["tipp"]:
        t.append("<p class='banner'><b>Tipp:</b> %s <span class='leise'>(%s)</span></p>" % (e(u["tipp"]["text"]), e(u["tipp"]["titel"])))
    elif schritte:
        t.append("<p class='banner'><b>Tipp:</b> %s <span class='leise'>(eigene Erfassung)</span></p>" % e(tipp_spiel(stand)))

    # Ebene 2: Arbeitsansicht
    t.append(_block("wissen", "Was das Programm schon weiß", "Je Bereich: voll (alle Quellen da, genug Tage), eingeschränkt (mit Grund) oder noch nicht (mit dem, was fehlt).",
                    _teil_bereiche(u, jetzt) if u else _nicht_verfuegbar("Die Übersicht", fehler_u)))
    if fehler_s:
        spiel = _nicht_verfuegbar("Die Prüfliste", fehler_s)
    else:
        spiel, f = _sicher("Prüfliste", _teil_spiel, con, konfig, jetzt, stand)
        spiel = spiel if f is None else _nicht_verfuegbar("Die Prüfliste", f)
    info_spiel = "Was jeder Charakter einmal tun muss, damit das eigene Addon alles kennt. Danach /reload oder ausloggen."
    if schritte or fehler_s:
        t.append(_block("spiel", "Im Spiel einmal tun", info_spiel, spiel))
    t.append(_block("beweis", "Ersetzt die eigene Erfassung die fremden Addons?",
                    "Je Thema: Sagen das eigene Addon und das fremde dasselbe? Grün heißt: Das fremde Addon ist hier nicht mehr nötig. Einzelheiten in der Aufklappzeile.",
                    _teil_beweis(liste)))
    t.append(_block("quellen", "Quellen", "Das Programm läuft ohne fremde Addons. Sind sie da, liest es sie als Zusatz und rechnet genauer.",
                    quellen[0][1] if quellen[0] else _nicht_verfuegbar("Die Liste der Quellen", quellen[1])))
    if not schritte and not fehler_s:
        t.append(_block("spiel", "Im Spiel einmal tun", info_spiel, b.detail("Alles einmal gesehen. Prüfliste ansehen", spiel)))
    return seiten.rahmen("Datenstand", "".join(str(x) for x in t), neu_laden=0 if markt else NEU_LADEN, nav=NAV)
