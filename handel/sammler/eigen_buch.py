"""Eigene Buchhaltung aus den Eintraegen des Addons (Plan VT7c; doku\\Verteilung-Plan-2026-12-01.md, Abschnitt 10).

Das Addon (Buch.lua, Messung.lua) schreibt Vorgaenge als Eintraege; sie stehen in addon_eintrag. Hier werden daraus Buchungen
im Format der TSM-Buchhaltung (gleiche Spalten, gleiche Bedeutung: Preis je Stueck, bei AH-Verkaeufen nach Abzug der Provision).

  eigene Tabellen   eigen_buchung, eigen_auktion_ende, eigen_geld: immer alles, was das Addon weiss. Jede Zeile traegt ihre Herkunft
                    (Eintrag des Addons); ein Neuaufbau aendert nur, was sich geaendert hat.
  gemeinsame        buchung, auktion_ende, geldbewegung (Spalte quelle: 'tsm' oder 'eigen'). Eigene Zeilen stehen dort je Charakter
  Tabellen          nur fuer Zeiten nach der letzten TSM-Buchung dieses Charakters (plus RAND, weil TSM Buchungen binnen fuenf Minuten
                    in einer Zeile zusammenfasst). Ohne TSM traegt die eigene Buchhaltung allein; kommt TSM nachtraeglich, verschwinden
                    die ueberlappenden eigenen Zeilen beim naechsten Neuaufbau wieder. Eigene Zeilen haben doppel < 0, so stossen sie
                    nie mit einer TSM-Zeile zusammen (UNIQUE). Nur was TSM auch kennt, geht in die gemeinsamen Tabellen; die
                    Einstellgebuehr ("Auction Deposit", TSM fuehrt sie nicht) bleibt in eigen_geld.
  Goldstand         gold_stand mit quelle 'eigen' (Login und Logout); ein Stand ersetzt nichts, er zaehlt nicht doppelt.

Quellen je Art:
  verkauf/Auction   post_verkauf (Buch.lua); davor Messung.lua 'rechnung' (rolle seller), nur fuer Zeiten vor dem ersten
                    post_*-Eintrag des Charakters. Zeit = Lesezeit + (Resttage - 30) Tage (Brief liegt 30 Tage).
  kauf/Auction      kauf_ok (Kaufereignis), post_kauf (Abrechnung), davor 'rechnung' (rolle buyer); zusammengefuehrt mit
                    kaufbelege.gruppiere, ein Kauf zaehlt einmal. Ohne bekannten Betrag keine Buchung.
  verkauf/kauf Vendor  haendler_verkauf, haendler_kauf
  abgelaufen        post_abgelaufen
  abgebrochen       ah_abbruch (Klick, vom Client bestaetigt) und post_abgebrochen (Brief); beide zum selben Abbruch zaehlen einmal.
  Geld              reparatur (Repair Bill), post_versand (Postage, Money Transfer), post_geld (Money Transfer, Einnahme),
                    einstellung (Auction Deposit, nur eigen_geld).
"""

import json
import re
import sqlite3

QUELLE = "eigen"
RAND = 10 * 60               # so lange nach der letzten TSM-Buchung eines Charakters gilt TSM noch als zustaendig
TSM_ZUSAMMEN = 5 * 60        # TSM fasst gleiche Buchungen binnen fuenf Minuten zusammen
TOLERANZ = 10 * 60           # Abgleich: Zeitabstand zwischen eigener und TSM-Buchung
DOPPELT = 30 * 60            # derselbe Brief, zweimal gelesen (z. B. nach Zuruecksetzen der Ablage), liegt naeher beieinander
ABBRUCH_NAH = 15 * 60        # Klick und Brief eines Abbruchs
POST_TAGE = 30
RE_MENGE = re.compile(r"\((\d+)\)\s*$")

ARTEN = ("haendler_verkauf", "haendler_kauf", "reparatur", "post_verkauf", "post_kauf", "post_abgelaufen", "post_abgebrochen",
         "post_geld", "post_versand", "ah_abbruch", "goldstand", "rechnung", "kauf_ok", "einstellung")
POST_ARTEN = ("post_verkauf", "post_kauf", "post_abgelaufen", "post_abgebrochen", "post_geld")
NUR_EIGEN_TYPEN = ("Auction Deposit",)

DDL = """
CREATE TABLE IF NOT EXISTS eigen_buchung (
  id INTEGER PRIMARY KEY,
  herkunft TEXT NOT NULL UNIQUE,
  realm TEXT NOT NULL,
  art TEXT NOT NULL,
  item TEXT NOT NULL,
  stack_size INTEGER NOT NULL,
  price INTEGER NOT NULL,
  other_player TEXT NOT NULL,
  player TEXT NOT NULL,
  time INTEGER NOT NULL,
  source TEXT NOT NULL,
  quantity INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS eigen_buchung_player ON eigen_buchung (player, time);
CREATE TABLE IF NOT EXISTS eigen_auktion_ende (
  id INTEGER PRIMARY KEY,
  herkunft TEXT NOT NULL UNIQUE,
  realm TEXT NOT NULL,
  art TEXT NOT NULL,
  item TEXT NOT NULL,
  stack_size INTEGER NOT NULL,
  player TEXT NOT NULL,
  time INTEGER NOT NULL,
  quantity INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS eigen_auktion_ende_player ON eigen_auktion_ende (player, time);
CREATE TABLE IF NOT EXISTS eigen_geld (
  id INTEGER PRIMARY KEY,
  herkunft TEXT NOT NULL UNIQUE,
  realm TEXT NOT NULL,
  art TEXT NOT NULL,
  typ TEXT NOT NULL,
  other_player TEXT NOT NULL,
  player TEXT NOT NULL,
  time INTEGER NOT NULL,
  amount INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS eigen_geld_player ON eigen_geld (player, time);
"""

# Eigene Tabelle -> (gemeinsame Tabelle, Inhaltsspalten ohne realm)
TABELLEN = {
    "eigen_buchung": ("buchung", ["art", "item", "stack_size", "price", "other_player", "player", "time", "source", "quantity"]),
    "eigen_auktion_ende": ("auktion_ende", ["art", "item", "stack_size", "player", "time", "quantity"]),
    "eigen_geld": ("geldbewegung", ["art", "typ", "other_player", "player", "time", "amount"]),
}
# Spalten der UNIQUE-Bedingung der gemeinsamen Tabellen ohne doppel
EINDEUTIG = {
    "buchung": ["realm", "art", "item", "stack_size", "price", "other_player", "player", "time", "source"],
    "auktion_ende": ["realm", "art", "item", "stack_size", "player", "time"],
    "geldbewegung": ["realm", "art", "typ", "other_player", "player", "time"],
}


def _spalten(con, tabelle):
    return [z[1] for z in con.execute("PRAGMA table_info(%s)" % tabelle)]


def richte_ein(con):
    """Legt die eigenen Tabellen an und gibt den gemeinsamen Tabellen die Spalte quelle ('tsm' fuer alles Bisherige).
    Laeuft auch innerhalb einer offenen Transaktion (kein executescript)."""
    for teil in DDL.split(";"):
        if teil.strip():
            con.execute(teil)
    for tabelle in ("buchung", "auktion_ende", "geldbewegung"):
        spalten = _spalten(con, tabelle)
        if spalten and "quelle" not in spalten:
            con.execute("ALTER TABLE %s ADD COLUMN quelle TEXT NOT NULL DEFAULT 'tsm'" % tabelle)
        if spalten:
            con.execute("CREATE INDEX IF NOT EXISTS %s_quelle ON %s (quelle, player, time)" % (tabelle, tabelle))


# ---------------------------------------------------------------------------
# Eintraege lesen
# ---------------------------------------------------------------------------

def _eintraege(con):
    try:
        zeilen = con.execute("SELECT nr, art, zeit, charakter, inhalt, generation FROM addon_eintrag WHERE art IN (%s) ORDER BY zeit, nr"
                             % ",".join("?" * len(ARTEN)), ARTEN).fetchall()
    except sqlite3.OperationalError:
        zeilen = con.execute("SELECT nr, art, zeit, charakter, inhalt, '' AS generation FROM addon_eintrag WHERE art IN (%s) ORDER BY zeit, nr"
                             % ",".join("?" * len(ARTEN)), ARTEN).fetchall()
    aus = []
    for z in zeilen:
        try:
            d = json.loads(z["inhalt"])
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        gen = z["generation"] or ""
        d["_ref"] = "%s.%d" % (gen, z["nr"]) if gen else str(z["nr"])
        d["_nr"], d["_art"], d["_zeit"], d["_char"] = z["nr"], z["art"], int(z["zeit"] or 0), z["charakter"] or ""
        aus.append(d)
    return aus


def _zahl(x):
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return int(x)
    return None


def _ereigniszeit(d):
    """Zeit des Vorgangs eines Briefs: Lesezeit + (Resttage - 30) Tage (ein Auktionsbrief liegt 30 Tage)."""
    tage = d.get("tage")
    if isinstance(tage, (int, float)) and not isinstance(tage, bool):
        return int(d["_zeit"] + (tage - POST_TAGE) * 86400)
    ablauf = _zahl(d.get("ablauf"))
    return ablauf - POST_TAGE * 86400 if ablauf else d["_zeit"]


def _einmal(eintraege):
    """Briefe, die mehrfach gelesen wurden (Kennung k und Nummer n gleich, Ereigniszeit nah), zaehlen einmal."""
    aus, gesehen = [], {}
    for d in eintraege:
        if d["_art"] not in POST_ARTEN or not d.get("k"):
            aus.append(d)
            continue
        schluessel = (d["_char"], d["_art"], d["k"], d.get("n") or 1)
        t = _ereigniszeit(d)
        if any(abs(t - x) <= DOPPELT for x in gesehen.get(schluessel, [])):
            continue
        gesehen.setdefault(schluessel, []).append(t)
        aus.append(d)
    return aus


class _Items:
    """Item-Schluessel 'i:<id>' aus der ID oder, wenn nur der Name bekannt ist, ueber die Itemtabelle (eindeutiger Name)."""

    def __init__(self, con):
        self.con, self.cache = con, {}

    def __call__(self, d):
        i = _zahl(d.get("item"))
        if i and i > 0:
            return "i:%d" % i
        name = d.get("name")
        if not isinstance(name, str) or not name:
            return None
        if name not in self.cache:
            # Items mit Zufallszusatz ("Engraved Wall of the Whale") stehen unter dem Grundnamen: Woerter von hinten weglassen.
            woerter = name.split(" ")
            self.cache[name] = None
            for n in range(len(woerter), 0, -1):
                try:
                    z = self.con.execute("SELECT s.schluessel FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.name=? AND s.schluessel NOT LIKE '%::%'",
                                         (" ".join(woerter[:n]),)).fetchall()
                except sqlite3.OperationalError:
                    z = []
                if z:
                    self.cache[name] = z[0][0] if len(z) == 1 else None
                    break
        return self.cache[name]


def _menge(d):
    m = _zahl(d.get("menge"))
    if m and m > 0:
        return m
    t = RE_MENGE.search(d.get("betreff") or "")
    return int(t.group(1)) if t else 1


# ---------------------------------------------------------------------------
# Buchungen bauen
# ---------------------------------------------------------------------------

def baue_eigene(con):
    """Alle eigenen Buchungen aus addon_eintrag. Gibt (buchungen, enden, geld, gold, fehlend) zurueck; jede Zeile ein dict mit herkunft
    und den Spalten der Tabellen ohne realm; fehlend zaehlt Eintraege, die ohne Item oder Betrag nicht gebucht werden konnten."""
    from ..auswertung import kaufbelege
    eintraege = _einmal(_eintraege(con))
    item_von = _Items(con)
    fehlend = dict(item=0, betrag=0)
    erster_post = {}
    for d in eintraege:
        if d["_art"] in POST_ARTEN:
            erster_post[d["_char"]] = min(erster_post.get(d["_char"], d["_zeit"]), d["_zeit"])
    buchungen, enden, geld, gold = [], [], [], []
    kauf_meldungen, verkaeufer = [], {}
    abbrueche_klick, abbrueche_post = [], []
    alte_rechnungen = set()
    for d in eintraege:
        art, char, ref = d["_art"], d["_char"], d["_ref"]
        herkunft = "%s:%s" % (art, ref)
        if art in ("haendler_verkauf", "haendler_kauf"):
            item, menge, kupfer = item_von(d), _zahl(d.get("menge")), _zahl(d.get("kupfer"))
            if not item or not menge or menge <= 0 or kupfer is None:
                fehlend["item"] += 1
                continue
            buchungen.append(dict(herkunft=herkunft, art="verkauf" if art == "haendler_verkauf" else "kauf", item=item, stack_size=menge, price=kupfer,
                                  other_player="Merchant", player=char, time=d["_zeit"], source="Vendor", quantity=menge))
        elif art == "post_verkauf" or (art == "rechnung" and d.get("rolle") == "seller" and d["_zeit"] < erster_post.get(char, 1 << 62)):
            gebot, provision = _zahl(d.get("gebot")) or 0, _zahl(d.get("provision")) or 0
            if art == "rechnung":
                # Messung.lua liest dieselbe Post bei jedem Oeffnen: Name, Betraege und Ablauf (halbe Stunde) kennzeichnen sie (wie addon.rechnungen).
                ablauf = round(((_zahl(d.get("ablauf")) or 0) or (d["_zeit"] + (d.get("tage") or 0) * 86400)) / 1800)
                kennung = (char, d.get("name"), gebot, d.get("einstell"), provision)
                if any((kennung, ablauf + x) in alte_rechnungen for x in (-1, 0, 1)):
                    continue
                alte_rechnungen.add((kennung, ablauf))
            item, menge = item_von(d), _menge(d)
            if not item:
                fehlend["item"] += 1
                continue
            if gebot <= 0:
                fehlend["betrag"] += 1
                continue
            buchungen.append(dict(herkunft=herkunft, art="verkauf", item=item, stack_size=menge, price=int((gebot - provision) / menge + 0.5),
                                  other_player=d.get("kaeufer") or "?", player=char, time=_ereigniszeit(d), source="Auction", quantity=menge))
        elif art in ("post_kauf", "kauf_ok") or (art == "rechnung" and d.get("rolle") == "buyer" and d["_zeit"] < erster_post.get(char, 1 << 62)):
            item = item_von(d)
            if not item:
                fehlend["item"] += 1
                continue
            if art == "kauf_ok":
                menge = _zahl(d.get("menge"))
                if not menge or menge <= 0:
                    continue
                kauf_meldungen.append(dict(quelle="addon", ref=ref, charakter=char, item=item, zeit=d["_zeit"], menge=menge,
                                           kupfer=_zahl(d.get("kupfer")) or None))
            else:
                if art == "rechnung":
                    ablauf = _zahl(d.get("ablauf"))
                    kennung = ("alt", char, d.get("name"), d.get("gebot"), round(ablauf / 1800) if ablauf else d["_zeit"])
                    if kennung in alte_rechnungen:
                        continue
                    alte_rechnungen.add(kennung)
                kauf_meldungen.append(dict(quelle="rechnung", ref=ref, charakter=char, item=item, zeit=_ereigniszeit(d), menge=_menge(d),
                                           kupfer=_zahl(d.get("gebot")) or None))
                verkaeufer["rechnung:%s" % ref] = d.get("verkaeufer") or "?"
        elif art == "post_abgelaufen":
            item, menge = item_von(d), _zahl(d.get("menge"))
            if not item or not menge:
                fehlend["item"] += 1
                continue
            enden.append(dict(herkunft=herkunft, art="abgelaufen", item=item, stack_size=menge, player=char, time=_ereigniszeit(d), quantity=menge))
        elif art == "post_abgebrochen":
            item, menge = item_von(d), _zahl(d.get("menge"))
            if not item or not menge:
                fehlend["item"] += 1
                continue
            abbrueche_post.append(dict(herkunft=herkunft, art="abgebrochen", item=item, stack_size=menge, player=char, time=_ereigniszeit(d), quantity=menge))
        elif art == "ah_abbruch":
            item, menge = item_von(d), _zahl(d.get("menge"))
            if item and menge:
                abbrueche_klick.append(dict(herkunft=herkunft, art="abgebrochen", item=item, stack_size=menge, player=char, time=d["_zeit"], quantity=menge))
        elif art == "reparatur":
            kupfer = _zahl(d.get("kupfer"))
            if kupfer and kupfer > 0:
                geld.append(dict(herkunft=herkunft, art="ausgabe", typ="Repair Bill", other_player="Merchant", player=char, time=d["_zeit"], amount=kupfer))
        elif art == "post_versand":
            an = d.get("an") or "?"
            if (_zahl(d.get("geld")) or 0) > 0:
                geld.append(dict(herkunft=herkunft + ":geld", art="ausgabe", typ="Money Transfer", other_player=an, player=char, time=d["_zeit"], amount=_zahl(d["geld"])))
            if (_zahl(d.get("porto")) or 0) > 0:
                geld.append(dict(herkunft=herkunft + ":porto", art="ausgabe", typ="Postage", other_player=an, player=char, time=d["_zeit"], amount=_zahl(d["porto"])))
        elif art == "post_geld":
            kupfer = _zahl(d.get("kupfer"))
            if kupfer and kupfer > 0:
                geld.append(dict(herkunft=herkunft, art="einnahme", typ="Money Transfer", other_player=d.get("von") or "?", player=char, time=_ereigniszeit(d), amount=kupfer))
        elif art == "einstellung":
            betrag = _zahl(d.get("abgebucht")) or 0
            if betrag > 0:
                geld.append(dict(herkunft=herkunft, art="ausgabe", typ="Auction Deposit", other_player="Auction House", player=char, time=d["_zeit"], amount=betrag))
        elif art == "goldstand":
            kupfer = _zahl(d.get("kupfer"))
            if kupfer is not None and kupfer >= 0 and not (kupfer == 0 and d.get("anlass") == "logout"):   # 0 beim Abmelden ist kein Stand (Addon 0.25.0)
                gold.append(dict(charakter=char, zeit=d["_zeit"], kupfer=kupfer))
    # AH-Kaeufe: Kaufereignis und Abrechnung desselben Kaufs zaehlen einmal (kaufbelege, paarweise Zuordnung).
    for g in kaufbelege.gruppiere(kauf_meldungen):
        if not g["kupfer"]:
            fehlend["betrag"] += 1
            continue
        anderer = next((verkaeufer[m] for m in g["mitglieder"] if m in verkaeufer), "?")
        buchungen.append(dict(herkunft="kauf:%s" % g["kennung"], art="kauf", item=g["item"], stack_size=g["menge"], price=int(g["kupfer"] / g["menge"] + 0.5),
                              other_player=anderer, player=g["charakter"], time=g["zeit"], source="Auction", quantity=g["menge"]))
    # Abbrueche: Klick und Brief desselben Abbruchs zaehlen einmal (der Klick traegt die genaue Zeit).
    frei = list(abbrueche_post)
    for k in abbrueche_klick:
        passend = [p for p in frei if p["player"] == k["player"] and p["item"] == k["item"] and p["quantity"] == k["quantity"] and abs(p["time"] - k["time"]) <= ABBRUCH_NAH]
        if passend:
            frei.remove(min(passend, key=lambda p: abs(p["time"] - k["time"])))
        enden.append(k)
    enden.extend(frei)
    return buchungen, enden, geld, gold, fehlend


def _grenzen(con, realm):
    """Je Charakter die Zeit der letzten TSM-Buchung (alle drei Tabellen)."""
    aus = {}
    for tabelle in ("buchung", "auktion_ende", "geldbewegung"):
        for z in con.execute("SELECT player, MAX(time) FROM %s WHERE quelle='tsm' AND realm=? GROUP BY player" % tabelle, (realm,)):
            aus[z[0]] = max(aus.get(z[0], z[1]), z[1])
    return aus


def _gleiche_eigene(con, tabelle, zeilen, realm, jetzt):
    """Bringt eine eigene Tabelle auf den Stand zeilen; unveraenderte Zeilen bleiben (gleiche id). Gibt (neu, weg) zurueck."""
    _, spalten = TABELLEN[tabelle]
    alle = ["realm"] + spalten
    soll = {z["herkunft"]: tuple([realm] + [z[s] for s in spalten]) for z in zeilen}
    ist = {z["herkunft"]: tuple(z[s] for s in alle) for z in con.execute("SELECT herkunft, %s FROM %s" % (", ".join(alle), tabelle))}
    weg = [h for h, w in ist.items() if soll.get(h) != w]
    neu = [(h,) + w + (jetzt,) for h, w in soll.items() if ist.get(h) != w]
    con.executemany("DELETE FROM %s WHERE herkunft=?" % tabelle, [(h,) for h in weg])
    con.executemany("INSERT INTO %s (herkunft, %s, bekannt_seit) VALUES (%s)" % (tabelle, ", ".join(alle), ",".join("?" * (len(alle) + 2))), neu)
    return len(neu), len(weg)


def unklare_namen(con):
    """Charaktere ohne Nachnamen, zu denen es Namen mit Nachnamen gibt ("Tom" neben "Tom Eiche"): Eintraege aelterer Addon-Fassungen,
    die den Nachnamen noch nicht kannten. Welcher Charakter es war, ist offen; ihre Buchungen bleiben in den eigenen Tabellen."""
    namen = set()
    for sql in ("SELECT DISTINCT charakter FROM addon_eintrag", "SELECT DISTINCT player FROM buchung", "SELECT DISTINCT player FROM auktion_ende",
                "SELECT DISTINCT player FROM geldbewegung"):
        try:
            namen.update(z[0] for z in con.execute(sql) if z[0])
        except sqlite3.OperationalError:
            pass
    return {n for n in namen if " " not in n and any(m.startswith(n + " ") for m in namen)}


def _gleiche_gemeinsame(con, tabelle, realm, grenzen, jetzt, unklar=()):
    """Eigene Zeilen in der gemeinsamen Tabelle: genau die aus der eigenen Tabelle, deren Zeit nach der TSM-Grenze des Charakters liegt."""
    ziel, spalten = TABELLEN[tabelle]
    alle = ["realm"] + spalten
    soll = {}
    for z in con.execute("SELECT %s FROM %s WHERE realm=? ORDER BY time, id" % (", ".join(alle), tabelle), (realm,)):
        if z["player"] in unklar:
            continue
        if z["time"] > grenzen.get(z["player"], -1 << 62) + RAND and (tabelle != "eigen_geld" or z["typ"] not in NUR_EIGEN_TYPEN):
            w = tuple(z[s] for s in alle)
            soll[w] = soll.get(w, 0) + 1
    ist = {}
    for z in con.execute("SELECT id, doppel, %s FROM %s WHERE quelle=?" % (", ".join(alle), ziel), (QUELLE,)):
        ist.setdefault(tuple(z[s] for s in alle), []).append((z["id"], z["doppel"]))
    weg, neu, belegt = [], [], {}
    eindeutig = EINDEUTIG[ziel]
    for w, ids in ist.items():
        n = soll.get(w, 0)
        ids.sort(key=lambda x: -x[1])                 # -1, -2, ... zuerst behalten
        for zeile_id, doppel in ids[n:]:
            weg.append(zeile_id)
        for _, doppel in ids[:n]:
            belegt.setdefault(tuple(w[alle.index(s)] for s in eindeutig), set()).add(doppel)
    for w, n in soll.items():
        fehlt = n - min(n, len(ist.get(w, [])))
        u = tuple(w[alle.index(s)] for s in eindeutig)
        frei = belegt.setdefault(u, set())
        for _ in range(fehlt):
            d = -1
            while d in frei:
                d -= 1
            frei.add(d)
            neu.append(w + (d, jetzt, QUELLE))
    con.executemany("DELETE FROM %s WHERE id=?" % ziel, [(i,) for i in weg])
    con.executemany("INSERT INTO %s (%s, doppel, bekannt_seit, quelle) VALUES (%s)" % (ziel, ", ".join(alle), ",".join("?" * (len(alle) + 3))), neu)
    # Haelt TSM eine eigene Zeile fuer verschwunden (tsm.py gleicht alle Zeilen eines realm ab), gilt sie trotzdem.
    con.execute("UPDATE %s SET fehlt_seit=NULL WHERE quelle=? AND fehlt_seit IS NOT NULL" % ziel, (QUELLE,))
    return len(neu), len(weg), sum(soll.values())


def _gold(con, gold, realm, jetzt):
    """Goldstaende (quelle 'eigen'): ein neuer Punkt nur, wenn sich der Betrag gegenueber dem vorigen eigenen Stand geaendert hat."""
    neu = 0
    for g in sorted(gold, key=lambda g: (g["charakter"], g["zeit"])):
        charakter = "%s-%s" % (g["charakter"], realm)
        davor = con.execute("SELECT kupfer FROM gold_stand WHERE quelle=? AND charakter=? AND zeit<? ORDER BY zeit DESC LIMIT 1",
                            (QUELLE, charakter, g["zeit"])).fetchone()
        if davor is not None and davor[0] == g["kupfer"]:
            continue
        c = con.execute("INSERT OR IGNORE INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES (?,?,?,?,?)",
                        (QUELLE, charakter, g["zeit"], g["kupfer"], jetzt))
        neu += c.rowcount
    return neu


def baue(con, konfig, jetzt):
    """Baut die eigene Buchhaltung neu auf und gleicht die gemeinsamen Tabellen ab. Idempotent; laeuft in der Transaktion des Aufrufers.
    Auch nach jedem Einlesen der TSM-Datei aufrufen: dann verschwinden eigene Zeilen, die TSM jetzt selbst abdeckt."""
    richte_ein(con)
    realm = konfig["markt"]["tsm_realm"]
    buchungen, enden, geld, gold, fehlend = baue_eigene(con)
    bericht = dict(fehlend=fehlend)
    for tabelle, zeilen in (("eigen_buchung", buchungen), ("eigen_auktion_ende", enden), ("eigen_geld", geld)):
        bericht[tabelle] = _gleiche_eigene(con, tabelle, zeilen, realm, jetzt) + (len(zeilen),)
    grenzen = _grenzen(con, realm)
    unklar = unklare_namen(con)
    for tabelle in TABELLEN:
        bericht[TABELLEN[tabelle][0]] = _gleiche_gemeinsame(con, tabelle, realm, grenzen, jetzt, unklar)
    bericht["gold"] = _gold(con, [g for g in gold if g["charakter"] not in unklar], realm, jetzt)
    bericht["grenzen"] = grenzen
    bericht["unklar"] = sorted(unklar)
    return bericht


def uebernimm(con, konfig, db, dv_id, mtime, jetzt):
    """Einstieg aus addon.verarbeite (innerhalb der offenen Transaktion). Die Eintraege stehen schon in addon_eintrag; db, dv_id und mtime
    werden nicht gebraucht. Gibt einen kurzen Hinweis zurueck oder None, wenn es nichts Eigenes gibt."""
    b = baue(con, konfig, jetzt)
    gesamt = sum(b[t][2] for t in ("eigen_buchung", "eigen_auktion_ende", "eigen_geld"))
    if not gesamt and not b["gold"]:
        return None
    geteilt = sum(b[t][2] for t in ("buchung", "auktion_ende", "geldbewegung"))
    text = "Eigene Buchhaltung: %d Käufe und Verkäufe, %d zurückgekommene Auktionen, %d Geldbewegungen; %d davon zählen, weil TSM für diese Zeit nichts hat" % (
        b["eigen_buchung"][2], b["eigen_auktion_ende"][2], b["eigen_geld"][2], geteilt)
    if b["fehlend"]["item"] or b["fehlend"]["betrag"]:
        text += "; %d ohne erkennbares Item, %d ohne Betrag" % (b["fehlend"]["item"], b["fehlend"]["betrag"])
    if b["unklar"]:
        text += "; Einträge von %s (ohne Nachnamen) zählen nicht mit" % ", ".join(b["unklar"])
    return text


# ---------------------------------------------------------------------------
# Abgleich mit TSM (Robs Beweis)
# ---------------------------------------------------------------------------

def _grund(item):
    return item.split("::")[0] if item else item


def _preis_passt(a, b):
    return abs(a - b) <= max(1, max(a, b) // 100)


def _ordne_zu(tsm, eigen, nach_menge, fenster_vor, fenster_nach):
    """Greedy: je TSM-Zeile (zeitlich) die freien eigenen Zeilen mit gleichem Item und passendem Preis im Fenster [t - fenster_vor,
    t + fenster_nach], bis ihre Menge die der TSM-Zeile ergibt (TSM fasst Buchungen zusammen). Gibt (treffer, frei_tsm, frei_eigen)."""
    benutzt, treffer, frei_tsm = set(), [], []
    for t in sorted(tsm, key=lambda x: x["zeit"]):
        kand = [i for i, e in enumerate(eigen) if i not in benutzt and e["item"] == t["item"] and _preis_passt(e["preis"], t["preis"])
                and t["zeit"] - fenster_vor <= e["zeit"] <= t["zeit"] + fenster_nach]
        kand.sort(key=lambda i: abs(eigen[i]["zeit"] - t["zeit"]))
        einzel = [i for i in kand if eigen[i][nach_menge] == t[nach_menge]]
        if einzel:
            benutzt.add(einzel[0])
            treffer.append((t, [eigen[einzel[0]]]))
            continue
        summe, teil = 0, []
        for i in sorted(kand, key=lambda i: eigen[i]["zeit"]):
            if summe + eigen[i][nach_menge] > t[nach_menge]:
                continue
            summe += eigen[i][nach_menge]
            teil.append(i)
            if summe == t[nach_menge]:
                break
        if teil and summe == t[nach_menge]:
            benutzt.update(teil)
            treffer.append((t, [eigen[i] for i in teil]))
        else:
            frei_tsm.append(t)
    return treffer, frei_tsm, [e for i, e in enumerate(eigen) if i not in benutzt]


def _summe(zeilen):
    return dict(anzahl=len(zeilen), stueck=sum(z.get("menge") or 0 for z in zeilen), kupfer=sum(z.get("kupfer") or 0 for z in zeilen))


def abgleich(con):
    """Eigene Buchhaltung gegen TSM, je Charakter und Art, im gemeinsamen Zeitraum: vom ersten eigenen Vorgang (Buch.lua) des
    Charakters bis zu seiner letzten TSM-Buchung. Treffer: gleiches Item, Menge (auch als Summe mehrerer eigener Zeilen, weil TSM
    zusammenfasst), Preis je Stueck bis 1 %, Zeit bis TOLERANZ (Geld: gleicher Typ und Betrag). Gibt dict zurueck:
      zeitraum {charakter: {von, bis}}
      arten    [{charakter, art, quelle, eigen{anzahl, stueck, kupfer}, tsm{...}, treffer, nur_eigen, nur_tsm, beispiele_nur_eigen,
               beispiele_nur_tsm}]
      gesamt   {treffer, nur_eigen, nur_tsm, tsm, anteil (Treffer je TSM-Zeile)}
      gold     [{charakter, eigen (zeit, kupfer), tsm (zeit, kupfer)}]: letzter Stand je Quelle
    """
    richte_ein(con)
    aus = dict(zeitraum={}, arten=[], gesamt=dict(treffer=0, nur_eigen=0, nur_tsm=0, tsm=0, anteil=None), gold=[])
    # Buch.lua laeuft seit dem ersten seiner Eintrage (goldstand kommt bei jedem Login); fuer Arten mit aelterer Quelle
    # (Abrechnungen aus Messung.lua, Kaufereignis) beginnt der Zeitraum mit deren erster eigener Buchung.
    neu = POST_ARTEN + ("haendler_verkauf", "haendler_kauf", "reparatur", "goldstand", "post_versand", "ah_abbruch")
    buch_seit = {z[0]: z[1] for z in con.execute("SELECT charakter, MIN(zeit) FROM addon_eintrag WHERE art IN (%s) GROUP BY charakter"
                                                 % ",".join("?" * len(neu)), neu)}
    ende = {}
    for tabelle in ("buchung", "auktion_ende", "geldbewegung"):
        for z in con.execute("SELECT player, MAX(time) FROM %s WHERE quelle='tsm' GROUP BY player" % tabelle):
            ende[z[0]] = max(ende.get(z[0], z[1]), z[1])
    eigene = set()
    for tabelle in TABELLEN:
        eigene.update(z[0] for z in con.execute("SELECT DISTINCT player FROM %s" % tabelle))

    def faelle_von(charakter, art, quelle, tsm_sql, eigen_sql, werte, zeile, extra=0):
        erster = con.execute("SELECT MIN(time) FROM (%s)" % eigen_sql.replace("AND time BETWEEN ? AND ?", ""), werte).fetchone()[0]
        von = min(x for x in (buch_seit.get(charakter), erster) if x is not None) if (buch_seit.get(charakter) or erster) else None
        bis = ende.get(charakter)
        if von is None or bis is None or von > bis:
            return None
        tsm = [zeile(z) for z in con.execute(tsm_sql, werte + (von, bis))]
        eigen = [zeile(z) for z in con.execute(eigen_sql, werte + (von - TOLERANZ - extra, bis + TOLERANZ + extra))]
        zr = aus["zeitraum"].setdefault(charakter, dict(von=von, bis=bis))
        zr["von"] = min(zr["von"], von)
        return art, quelle, tsm, eigen, TOLERANZ + extra, TSM_ZUSAMMEN + TOLERANZ + extra

    def ware(z):
        return dict(item=_grund(z["item"]), menge=z["quantity"], preis=z["price"], kupfer=z["price"] * z["quantity"], zeit=z["time"])

    def ende_(z):
        return dict(item=_grund(z["item"]), menge=z["quantity"], preis=0, zeit=z["time"])

    def betrag(z):
        return dict(item="", menge=z["amount"], kupfer=z["amount"], preis=0, zeit=z["time"])

    for charakter in sorted(eigene & set(ende)):
        faelle = []
        for art, source in (("verkauf", "Auction"), ("kauf", "Auction"), ("verkauf", "Vendor"), ("kauf", "Vendor")):
            faelle.append(faelle_von(charakter, art, source,
                                     "SELECT item, quantity, price, time FROM buchung WHERE quelle='tsm' AND player=? AND art=? AND source=? AND time BETWEEN ? AND ?",
                                     "SELECT item, quantity, price, time FROM eigen_buchung WHERE player=? AND art=? AND source=? AND time BETWEEN ? AND ?",
                                     (charakter, art, source), ware))
        for art in ("abgelaufen", "abgebrochen"):
            faelle.append(faelle_von(charakter, art, None,
                                     "SELECT item, quantity, time FROM auktion_ende WHERE quelle='tsm' AND player=? AND art=? AND time BETWEEN ? AND ?",
                                     "SELECT item, quantity, time FROM eigen_auktion_ende WHERE player=? AND art=? AND time BETWEEN ? AND ?",
                                     (charakter, art), ende_))
        typen = {(z[0], z[1]) for z in con.execute("SELECT art, typ FROM geldbewegung WHERE quelle='tsm' AND player=? UNION SELECT art, typ FROM eigen_geld WHERE player=?",
                                                   (charakter, charakter))}
        for art, typ in sorted(typen):
            if typ in NUR_EIGEN_TYPEN:
                continue
            # TSM datiert Gold aus der Post auf Resttage - 31 (Ledger\Mail.lua); ein Tag Unterschied ist dort derselbe Brief.
            extra = 86400 if (art, typ) == ("einnahme", "Money Transfer") else 0
            faelle.append(faelle_von(charakter, art, typ,
                                     "SELECT amount, time FROM geldbewegung WHERE quelle='tsm' AND player=? AND art=? AND typ=? AND time BETWEEN ? AND ?",
                                     "SELECT amount, time FROM eigen_geld WHERE player=? AND art=? AND typ=? AND time BETWEEN ? AND ?",
                                     (charakter, art, typ), betrag, extra))
        for fall in faelle:
            if fall is None:
                continue
            art, quelle, tsm, eigen, vor, nach = fall
            if not tsm and not eigen:
                continue
            treffer, nur_tsm, nur_eigen = _ordne_zu(tsm, eigen, "menge", vor, nach)
            aus["arten"].append(dict(charakter=charakter, art=art, quelle=quelle, eigen=_summe(eigen), tsm=_summe(tsm), treffer=len(treffer),
                                     nur_eigen=len(nur_eigen), nur_tsm=len(nur_tsm), beispiele_nur_eigen=nur_eigen[:5], beispiele_nur_tsm=nur_tsm[:5]))
            aus["gesamt"]["treffer"] += len(treffer)
            aus["gesamt"]["nur_eigen"] += len(nur_eigen)
            aus["gesamt"]["nur_tsm"] += len(nur_tsm)
            aus["gesamt"]["tsm"] += len(tsm)
    if aus["gesamt"]["tsm"]:
        aus["gesamt"]["anteil"] = aus["gesamt"]["treffer"] / aus["gesamt"]["tsm"]
    letzte = {}
    for z in con.execute("SELECT quelle, charakter, zeit, kupfer FROM gold_stand WHERE quelle IN ('eigen', 'tsm') ORDER BY zeit"):
        letzte.setdefault(z["charakter"], {})[z["quelle"]] = (z["zeit"], z["kupfer"])
    for charakter, q in sorted(letzte.items()):
        if "eigen" in q:
            aus["gold"].append(dict(charakter=charakter, eigen=q.get("eigen"), tsm=q.get("tsm")))
    return aus
