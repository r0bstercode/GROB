"""Entscheidungen festhalten (Plan Wirtschaftsengine, Abschnitte 5 und 6): Hysterese gegen Flattern, Speicherung in der Tabelle
entscheidung (nie nachtraeglich geaendert ausser den Ausgangsspalten, die einmal geschrieben werden) und der Ausgang in drei Arten.

Hysterese: Eine neue Wirkung ersetzt die offene erst, wenn
  1. die offene nicht mehr moeglich ist (harte Bedingung kippt: Alternative ausgeschlossen oder ohne Plan),
  2. die neue um mehr als die Schwelle der offenen vorn liegt (max(Wesentlichkeit, hysterese_sigma x sigma, sigma bei Halten)), oder
  3. der Preis des Schluesselitems den Umschlagpreis der offenen ueberschritten hat (Richtung ueber/unter).
Sonst bleibt die offene Wirkung mit neuen Zahlen; Grenzpreis und Umschlag bleiben die der offenen (beibehalten = 1).
Auch das Urteil bei der Wirkung halten (egal, gleichwertig, unklar, halten) wechselt erst, wenn das neue Urteil zwei Pruefungen
hintereinander gilt (Backtest 1.12.2026: bei Lagerposten 1.646 Urteilswechsel, aber nur 91 Wirkungswechsel); das neue steht
bis dahin als urteil_kandidat in der Zeile. Der Umschlag
liegt um die Schwelle hinter dem Gleichstand: Nach einem Wechsel liegt der Rueckweg auf der anderen Seite, ein Preis knapp
um die Grenze wechselt also nicht hin und her.
Ausnahme Raidtermin (S16): "halten bis Raidstart" beginnt und endet sofort (feste Regel mit Termin, entscheide._raidtermin); die
naechste Pruefung liegt spaetestens beim naechsten Wechsel des Termins (pruefen_spaetestens).

Ausgang (getrennt, nie zu einem Gewinn vermischt):
  belegt      echte Verkaeufe (buchung) und Kaeufe (kauf_beleg) der Items der Einheit zwischen Entscheidung und Horizont
  simuliert   der gewaehlte und der zweitbeste Plan, Gehaltenes zum tatsaechlichen Mindestpreis am Horizont statt zum erwarteten
  preis       nur die Bewegung des billigsten Angebots je Item bis zum Horizont
"""

import json
import zlib

METHODE = "engine-2"          # engine-2: Backtest-Abgleich 1.12.2026; eine andere Methode schreibt die offene Zeile einmal neu


def _j(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, default=str)


def _packe(x):
    """JSON fuer die grossen Spalten (eingaben, alternativen, gewaehlt, annahmen): zlib-komprimiert als BLOB (wie Tabelle roh),
    verlustfrei; nur wenn das kuerzer ist, sonst der JSON-Text. Lesen mit _text (unterscheidet am Typ: bytes = komprimiert, str = alt)."""
    t = _j(x)
    b = t.encode("utf8")
    z = zlib.compress(b, 9)
    return z if len(z) < len(b) else t


def _text(v):
    """Der JSON-Text einer Spalte: komprimierte Zeilen (BLOB) entpackt, alte Textzeilen wie sie sind, None bleibt None."""
    if isinstance(v, (bytes, bytearray, memoryview)):
        return zlib.decompress(bytes(v)).decode("utf8")
    return v


def letzte(con, einheit):
    """Die juengste Live-Entscheidung einer Einheit als dict (JSON-Felder gelesen), oder None."""
    try:
        z = con.execute("SELECT * FROM entscheidung WHERE einheit=? AND bis IS NULL ORDER BY id DESC LIMIT 1", (einheit,)).fetchone()
    except Exception:
        return None
    return lies(z) if z else None


def letzte_alle(con, jetzt=None):
    """Die juengste Live-Entscheidung je Einheit: {einheit: dict}. Mit jetzt nur die, deren Horizont noch nicht vorbei ist. Bei einem Fehler {}."""
    try:
        sql = ("SELECT e.* FROM entscheidung e JOIN (SELECT einheit, MAX(id) id FROM entscheidung WHERE bis IS NULL GROUP BY einheit) l ON l.id=e.id"
               + (" WHERE e.horizont_bis>?" if jetzt is not None else ""))
        zeilen = con.execute(sql, (jetzt,) if jetzt is not None else ()).fetchall()
    except Exception:
        return {}
    return {z["einheit"]: lies(z) for z in zeilen}


def lies(z):
    d = dict(z)
    for k in ("eingaben", "alternativen", "gewaehlt", "annahmen"):
        try:
            d[k] = json.loads(_text(d[k])) if d.get(k) else None
        except (ValueError, zlib.error):
            d[k] = None
    g = d.get("gewaehlt") or {}
    d["mix"] = g.get("mix") or []
    d["plan"] = g.get("plan")
    d["wirkung"] = g.get("wirkung") or d.get("aktion")
    d["urteil"] = g.get("urteil")
    d["schwelle"] = g.get("schwelle") or 0
    d["schluessel_item"] = g.get("schluessel_item")
    d["umschlag_richtung"] = g.get("umschlag_richtung")
    d["zweitbeste"] = g.get("zweitbeste")
    for k in ("rolle", "gewinn", "einsatz", "max_verlust", "risiko_einstellung", "lambda_wirksam", "kopf", "urteil_kandidat", "raid"):
        d[k] = g.get(k)
    d["rolle"] = d["rolle"] or "einheit"
    return d


def hysterese(neu, alt):
    """Wendet die Hysterese an (Modulkopf). Gibt die festzuhaltende Entscheidung zurueck (neu oder die beibehaltene alte Wirkung
    mit neuen Zahlen); sie traegt ersetzt_id, beibehalten und den Hysterese-Grund."""
    d = dict(neu)
    d["ersetzt_id"] = alt["id"] if alt else None
    d["beibehalten"] = 0
    d["hysterese"] = None
    d["urteil_kandidat"] = None
    if alt is None:
        return d
    if alt.get("methode") and alt["methode"] != METHODE:
        d["hysterese"] = "Neu gerechnet: andere Methode (%s statt %s)" % (METHODE, alt["methode"])
        return d
    neu_raid, alt_raid = bool((neu.get("raid") or {}).get("halten")), bool((alt.get("raid") or {}).get("halten"))
    if neu_raid or alt_raid:
        # Raidtermin (S16): eine Regel mit festem Zeitpunkt, keine Preisrechnung; sie gilt sofort und ohne Traegheit, in beide Richtungen
        d["hysterese"] = ("Raidtermin: halten bis Raidstart" if alt_raid else "Wechsel: Raidtermin, halten bis Raidstart") if neu_raid else \
            "Wechsel: Raidtermin, halten bis Raidstart endet"
        return d
    if alt.get("wirkung") == "kaufen_jetzt" and neu["wirkung"] != "kaufen_jetzt":
        # Ein Zukauf ist eine neue Handlung, kein Zustand: ohne frisches Urteil faellt er weg (keine Wette aus Traegheit)
        d["hysterese"] = "Wechsel: Zukauf gilt nur mit frischem Urteil"
        return d
    if alt.get("wirkung") == neu["wirkung"]:
        if neu["wirkung"] == "halten" and alt.get("urteil") and neu.get("urteil") != alt.get("urteil"):
            if alt.get("urteil_kandidat") == neu.get("urteil"):
                d["hysterese"] = "Urteil gewechselt: %s gilt die zweite Prüfung in Folge" % neu.get("urteil")
            else:
                d.update(urteil=alt["urteil"], aktion=alt.get("aktion") or d["aktion"], urteil_kandidat=neu.get("urteil"))
                d["hysterese"] = "Urteil beibehalten: %s erst, wenn es auch die nächste Prüfung gilt" % neu.get("urteil")
                d["grund"] = "%s (%s)" % ((alt.get("grund") or d.get("grund") or "").split(" (Urteil beibehalten")[0], d["hysterese"])
        return d
    a = next((x for x in neu["alternativen"] if x["name"] == alt["wirkung"]), None)
    if a is None or a.get("ausgeschlossen") or a.get("wert") is None:
        d["hysterese"] = "Wechsel: %s ist nicht mehr möglich (%s)" % (alt["wirkung"], (a or {}).get("ausgeschlossen") or "kein Plan")
        return d
    vorsprung = neu["wert"] - a["wert"]
    schwelle = alt.get("schwelle") or 0
    if vorsprung > schwelle:
        d["hysterese"] = "Wechsel: %s liegt %d Kupfer vorn, mehr als die Schwelle %d" % (neu["wirkung"], vorsprung, schwelle)
        return d
    item, u, richtung = alt.get("schluessel_item"), alt.get("umschlag_preis"), alt.get("umschlag_richtung")
    akt = ((neu.get("eingaben") or {}).get("preise") or {}).get(item, {}).get("akt") if item else None
    if u and akt and ((richtung == "ueber" and akt > u) or (richtung == "unter" and akt < u)):
        d["hysterese"] = "Wechsel: Preis %d hat den Umschlagpreis %d (%s) überschritten" % (akt, u, richtung)
        return d
    # Beibehalten: die alte Wirkung mit den Zahlen von heute
    d.update(aktion=alt["aktion"], wirkung=alt["wirkung"], urteil=alt.get("urteil") or d["urteil"], mix=a["mix"], plan=a.get("plan"), wert=a["wert"],
             vorteil=a["wert"] - neu["wert"], zweitbeste=neu["wirkung"], grenzpreis=alt.get("grenzpreis"), umschlag_preis=u, umschlag_richtung=richtung,
             schluessel_item=item, schwelle=schwelle, rueckfall=alt.get("rueckfall"), beibehalten=1)
    d["hysterese"] = "Beibehalten: %s nur %d Kupfer vorn (Schwelle %d), Umschlagpreis %s nicht erreicht" % (neu["wirkung"], vorsprung, schwelle, u)
    d["grund"] = "%s (%s)" % (alt.get("grund") or alt["aktion"], d["hysterese"])
    return d


def speichere(con, d, jetzt):
    """Schreibt eine Entscheidung als neue Zeile. Gibt die id zurueck. Braucht eine schreibende Verbindung.
    Die grossen JSON-Spalten gehen komprimiert hinein (_packe); wer die Tabelle liest, nimmt lies (oder _text fuer eine einzelne Spalte)."""
    kennung = "E|%s|%d" % (d["einheit"], jetzt)
    n = 1
    while con.execute("SELECT 1 FROM entscheidung WHERE kennung=?", (kennung,)).fetchone():
        n += 1
        kennung = "E|%s|%d|%d" % (d["einheit"], jetzt, n)
    gewaehlt = dict(mix=d["mix"], plan=d.get("plan"), wirkung=d["wirkung"], urteil=d["urteil"], schwelle=d.get("schwelle"), kopf=d.get("kopf"),
                    schluessel_item=d.get("schluessel_item"), umschlag_richtung=d.get("umschlag_richtung"), zweitbeste=d.get("zweitbeste"),
                    vorteil_kopf=d.get("vorteil_kopf"), wesentlich=d.get("wesentlich"), warteschlange=d.get("warteschlange"),
                    qualitaet_je_item=d.get("qualitaet_je_item"), hysterese=d.get("hysterese"), wert=d.get("wert"),
                    # Rollout: Rolle der Einheit und ihre Definition (fuer offene ohne neues Aufloesen), Risiko und Zahlen einer Wette
                    rolle=d.get("rolle"), einheit_def=d.get("einheit_def"), risiko_einstellung=d.get("risiko_einstellung"), lambda_wirksam=d.get("lambda_wirksam"),
                    gewinn=d.get("gewinn"), einsatz=d.get("einsatz"), max_verlust=d.get("max_verlust"), unsicher_voll=d.get("unsicher_voll"),
                    urteil_kandidat=d.get("urteil_kandidat"),
                    # Raidtermin (S16): Lage und Zahlen von entscheide._raidtermin (halten bis Raidstart, einstellen, trotzdem)
                    raid=d.get("raid"))
    menge = sum(t["menge"] for t in d["mix"] if t["teil"] == d["wirkung"]) or None
    # Ein Wechsel mit festem Zeitpunkt (Raidtermin: Fenster, Vortag, Ende) wird spaetestens dann neu gerechnet
    naechste = d.get("naechste_pruefung")
    spaet = d.get("pruefen_spaetestens")
    if spaet and spaet > jetzt and (naechste is None or spaet < naechste):
        naechste = spaet
        d["naechste_pruefung"] = naechste
    with con:
        cur = con.execute(
            "INSERT INTO entscheidung (kennung, einheit, name, zeit, bis, horizont_bis, fingerabdruck, eingaben, alternativen, gewaehlt, aktion, item, menge, "
            "grenzpreis, umschlag_preis, rueckfall, vorteil, sigma, qualitaet, annahmen, grund, methode, ersetzt_id, beibehalten, naechste_pruefung) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (kennung, d["einheit"], d["name"], jetzt, d.get("bis"), d["horizont_bis"], d["fingerabdruck"], _packe(d.get("eingaben")), _packe(d["alternativen"]),
             _packe(gewaehlt), d["aktion"], d.get("schluessel_item"), menge, d.get("grenzpreis"), d.get("umschlag_preis"), d.get("rueckfall"), d.get("vorteil"),
             d.get("sigma"), d["qualitaet"], _packe(d["annahmen"]), d.get("grund"), METHODE, d.get("ersetzt_id"), d.get("beibehalten") or 0,
             naechste))
    d["id"], d["kennung"] = cur.lastrowid, kennung
    return cur.lastrowid


# ---------------------------------------------------------------------------
# Ausgang
# ---------------------------------------------------------------------------

def _preis_bei(con, m, item_id, zeit):
    z = con.execute("SELECT zeit, min_unit FROM oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='h' AND zeit<=? ORDER BY zeit DESC LIMIT 1",
                    (m["id"], item_id, zeit)).fetchone()
    return (z["min_unit"], z["zeit"]) if z and z["min_unit"] else (None, None)


def ausgang(con, konfig, jetzt):
    """Schreibt den Ausgang aller Live-Entscheidungen, deren Horizont vorbei ist und die noch keinen haben. Gibt die Zahl zurueck."""
    from .. import marktdaten
    from .preise import _id
    m = marktdaten.markt(con, konfig)
    try:
        zeilen = con.execute("SELECT * FROM entscheidung WHERE bis IS NULL AND ausgang_zeit IS NULL AND horizont_bis<=?", (jetzt,)).fetchall()
    except Exception:
        return 0
    n = 0
    for z in zeilen:
        d = lies(z)
        items = sorted(((d.get("eingaben") or {}).get("preise") or {}).keys())
        belegt, preis = {}, {}
        for item in items:
            v = con.execute("SELECT COALESCE(SUM(quantity),0), COALESCE(SUM(price*quantity),0) FROM buchung WHERE art='verkauf' AND fehlt_seit IS NULL "
                            "AND item=? AND time>? AND time<=?", (item, d["zeit"], d["horizont_bis"])).fetchone()
            try:
                k = con.execute("SELECT COALESCE(SUM(menge),0), COALESCE(SUM(kupfer),0) FROM kauf_beleg WHERE item=? AND zeit>? AND zeit<=?",
                                (item, d["zeit"], d["horizont_bis"])).fetchone()
            except Exception:
                k = (0, 0)
            belegt[item] = dict(verkauft=v[0], erloes=v[1], gekauft=k[0], kupfer=k[1])
            if m is not None:
                vorher = (d["eingaben"]["preise"][item] or {}).get("akt")
                nachher, zeit = _preis_bei(con, m, _id(item), d["horizont_bis"])
                preis[item] = dict(vorher=vorher, nachher=nachher, zeit=zeit, prozent=round(100.0 * (nachher - vorher) / vorher, 1) if vorher and nachher else None)
        # Simuliert: Gehaltenes zum tatsaechlichen Preis am Horizont statt zum erwarteten (Verkaeufe jetzt wie gerechnet)
        sim = dict(annahme="Gehaltenes zum Mindestpreis am Horizont verkauft (nach Provision); Verkäufe und Käufe wie gerechnet")
        for name, mix, wert in (("gewaehlt", d["mix"], None), ("zweitbeste", None, None)):
            if name == "zweitbeste":
                a = next((x for x in d.get("alternativen") or [] if x["name"] == d.get("zweitbeste")), None)
                mix = (a or {}).get("mix")
                wert = (a or {}).get("wert")
                sim["zweitbeste_name"] = d.get("zweitbeste")
            else:
                wert = (d.get("gewaehlt") or {}).get("wert")
            if mix is None or wert is None:
                sim[name] = None
                continue
            korrektur = 0
            for t in mix:
                if t["teil"] == "halten" and preis.get(t["item"], {}).get("nachher") and t.get("erwartet"):
                    korrektur += int((preis[t["item"]]["nachher"] - t["erwartet"]) * t["menge"] * 0.95)
            sim[name] = wert + korrektur
        with con:
            con.execute("UPDATE entscheidung SET ausgang_belegt=?, ausgang_simuliert=?, ausgang_preis=?, ausgang_zeit=? WHERE id=? AND ausgang_zeit IS NULL",
                        (_j(belegt), _j(sim), _j(preis), jetzt, d["id"]))
        n += 1
    return n
