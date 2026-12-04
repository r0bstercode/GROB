"""Kaufbelege (Profile-Listen-Plan, Abschnitt 6 "Kaufbelege"; Korrekturen aus dem Gesamtreview vom 1.12.2026, B3 und B4): drei
Quellen, ein Kauf zaehlt genau einmal.

  Quellen   TSM-Buchhaltung (buchung, art 'kauf'), Kaeufer-Abrechnungen der Post (addon_eintrag 'rechnung' mit rolle 'buyer'; Item
            ueber den Namen, Menge aus dem Betreff "Auction won: Name (N)", sonst 1; Kaufzeit = Ablauf der Post minus 30 Tage) und das
            Kaufereignis des Addons (addon_eintrag 'kauf_ok': item, menge, kupfer; doku\\Austauschformat-Listen.md). Der Haken auf
            den Kaufaufruf (addon_eintrag 'kauf') ist kein Beleg: er sagt nicht, ob der Kauf gelang. Meldungen des Addons tragen die
            Generation ihrer Datenablage (B6b): addon:<generation>.<nr>, ohne Generation (vor 0.23.1) addon:<nr>.
  Abgleich  paarweise je Charakter und Item (B4): zuerst die verlaesslichste Quelle (TSM, dann Post, dann Addon) als Anker; eine
            Meldung einer anderen Quelle gehoert zu einem Kauf, wenn Menge und (falls beide bekannt) Betrag passen und ihr Zeitpunkt
            zu jeder Meldung des Kaufs einzeln im Fenster liegt (NAH zwischen TSM und Addon, ABSTAND mit der Post, deren Zeit nur
            abgeleitet ist). Keine Ketten: das Fenster waechst nicht mit jeder neuen Meldung. Passen zwei Kaeufe, gilt der naechste
            und der Beleg heisst unsicher. Danach: Ein Kauf, dessen Menge die Summe mehrerer Kaeufe einer anderen Quelle im Fenster
            ist (ein Kauf, mehrere Briefe oder Zeilen; TSM fasst zwei Kaeufe in eine Zeile), wird mit ihnen ein Kauf, auch wenn
            eine Seite schon zwei Quellen hat; bucht TSM zum selben Stueckpreis mehr, als die anderen melden, gilt die TSM-Menge
            (_teile). Was nicht passt, ist ein eigener Kauf. Nie die Summe zweier Quellen fuer denselben Kauf.
  Kennung   die frueheste Meldung des Kaufs; ein schon bekannter Beleg behaelt seine Kennung, solange eine seiner Meldungen dabei ist
            (darauf beruht kauf_zuteilung).
  Zustand   gemeldet (nur das Addon meldet ihn), bestaetigt (TSM oder Abrechnung), in_post (die Abrechnung lag im Briefkasten, die
            Ware also auch), im_bestand nur mit Nachweis: eine spaetere Bestandsaufnahme des Kaeufers (eigene Erfassung oder Syndicator,
            je Quelle verglichen) zeigt mindestens die gekaufte
            Menge mehr als die letzte Aufnahme davor (Taschen, Bank oder geoeffnete Post), oder der Kaeufer war danach am Briefkasten
            und eine Aufnahme folgte (Post geholt). Ohne Nachweis nach ANKUNFT_TAGE: unbekannt
            ("Ankunft unbekannt"); die Ware zaehlt weiter als unterwegs, bis POST_TAGE vorbei sind (dann ist die Post abgelaufen
            oder angekommen, ohne dass es eine Aufnahme zeigt). Eine Bestandsaenderung allein belegt nie einen Kauf.
  unterwegs Kaeufe, die noch nicht im Bestand sind, zaehlen fuer Empfehlungen wie Bestand: Ware in der Post wird nicht erneut empfohlen.
            Was einer exklusiven Wagenzeile eines anderen Besitzers zugeteilt ist, zaehlt fuer andere nicht (B5).
"""

import itertools
import json
import re
import sqlite3

from ..daten import db as dbm
from . import bestandswahl

ABSTAND = 15 * 60             # Fenster, wenn die Post beteiligt ist (ihre Kaufzeit ist aus dem Ablauf abgeleitet)
NAH = 5 * 60                  # Fenster zwischen TSM und Addon: beide schreiben die Uhrzeit des Kaufs
ANKUNFT_TAGE = 3
POST_TAGE = 30
TEILE_HOECHSTENS = 8          # so viele Einzelmeldungen werden hoechstens auf eine Summe geprueft
RE_MENGE = re.compile(r"\((\d+)\)\s*$")
VORRANG = ("tsm", "rechnung", "addon")
MIGRATION = "belege_migration"


def _grund(item):
    return item.split("::")[0] if item else item


def _item_nach_name(con, name, cache):
    if name not in cache:
        z = con.execute("SELECT s.schluessel FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.name=? AND s.schluessel NOT LIKE '%::%'",
                        (name,)).fetchall()
        cache[name] = z[0][0] if len(z) == 1 else None
    return cache[name]


def addon_ref(nr, generation):
    """Bezug einer Meldung des Addons: die nr, mit Generation "<generation>.<nr>" (die nr gilt nur innerhalb einer Generation)."""
    return "%s.%d" % (generation, nr) if generation else nr


def meldungen(con, konfig):
    """Alle Kaufmeldungen der drei Quellen: [dict(quelle, ref, charakter, item, zeit, menge, kupfer)]."""
    aus = []
    try:
        for z in con.execute("SELECT id, item, quantity, price, player, time FROM buchung WHERE art='kauf' AND quelle='tsm' AND fehlt_seit IS NULL AND realm=?",
                             (konfig["markt"]["tsm_realm"],)):
            aus.append(dict(quelle="tsm", ref=z["id"], charakter=z["player"], item=_grund(z["item"]), zeit=z["time"], menge=z["quantity"],
                            kupfer=z["price"] * z["quantity"]))
    except sqlite3.OperationalError:
        pass
    namen, gesehen = {}, set()
    try:
        zeilen = con.execute("SELECT nr, art, zeit, charakter, inhalt, generation FROM addon_eintrag WHERE art IN ('rechnung', 'kauf_ok') ORDER BY zeit, nr").fetchall()
    except sqlite3.OperationalError:
        try:
            zeilen = con.execute("SELECT nr, art, zeit, charakter, inhalt, '' AS generation FROM addon_eintrag WHERE art IN ('rechnung', 'kauf_ok') "
                                 "ORDER BY zeit, nr").fetchall()
        except sqlite3.OperationalError:
            zeilen = []
    for z in zeilen:
        try:
            d = json.loads(z["inhalt"])
        except ValueError:
            continue
        ref = addon_ref(z["nr"], z["generation"] or "")
        if z["art"] == "rechnung":
            if d.get("rolle") != "buyer" or not d.get("name"):
                continue
            item = _item_nach_name(con, d["name"], namen)
            if item is None:
                continue
            ablauf = d.get("ablauf") or 0
            # Dieselbe Post wird bei jedem Oeffnen wieder gelesen (wie addon.rechnungen): Name, Betrag, Ablauf kennzeichnen sie.
            kennung = (z["charakter"], d["name"], d.get("gebot"), round(ablauf / 1800) if ablauf else z["zeit"])
            if kennung in gesehen:
                continue
            gesehen.add(kennung)
            m = RE_MENGE.search(d.get("betreff") or "")
            aus.append(dict(quelle="rechnung", ref=ref, charakter=z["charakter"], item=item, zeit=(ablauf - POST_TAGE * 86400) if ablauf else z["zeit"],
                            menge=int(m.group(1)) if m else 1, kupfer=d.get("gebot") or 0, gelesen=z["zeit"]))
        else:
            if not isinstance(d.get("item"), int) or not isinstance(d.get("menge"), int) or d["menge"] <= 0:
                continue
            aus.append(dict(quelle="addon", ref=ref, charakter=z["charakter"], item="i:%d" % d["item"], zeit=z["zeit"], menge=d["menge"],
                            kupfer=d.get("kupfer") if isinstance(d.get("kupfer"), int) else None))
    return aus


# ---------------------------------------------------------------------------
# Paarweise Zuordnung (B4)
# ---------------------------------------------------------------------------

def fenster(a, b):
    """Hoechster Abstand in Sekunden zwischen zwei Meldungen desselben Kaufs aus den Quellen a und b."""
    return ABSTAND if "rechnung" in (a, b) else NAH


def _betrag_passt(a, b, menge):
    """Betraege zweier Meldungen passen, wenn einer fehlt oder sie bis auf Rundung (je Stueck ein Kupfer, sonst 1 %) gleich sind."""
    if not a or not b:
        return True
    return abs(a - b) <= max(menge, max(a, b) // 100)


def _im_fenster(m, gruppe):
    return all(abs(m["zeit"] - x["zeit"]) <= fenster(m["quelle"], x["quelle"]) for x in gruppe["mitglieder"])


def _schluessel(m):
    return "%s:%s" % (m["quelle"], m["ref"])


def _neue_gruppe(m):
    return dict(charakter=m["charakter"], item=m["item"], menge=m["menge"], mitglieder=[m], unsicher=False)


def _kupfer(gruppe, quelle):
    return sum(x["kupfer"] or 0 for x in gruppe["mitglieder"] if x["quelle"] == quelle) or None


def _paare(ms):
    """Stufe 1: je Meldung (verlaesslichste Quelle zuerst, dann nach Zeit) der passende Kauf ohne Meldung dieser Quelle."""
    gruppen = []
    for m in sorted(ms, key=lambda m: (VORRANG.index(m["quelle"]), m["zeit"], str(m["ref"]))):
        kandidaten = []
        for g in gruppen:
            if any(x["quelle"] == m["quelle"] for x in g["mitglieder"]) or g["menge"] != m["menge"] or not _im_fenster(m, g):
                continue
            if not all(_betrag_passt(m["kupfer"], _kupfer(g, q), m["menge"]) for q in {x["quelle"] for x in g["mitglieder"]}):
                continue
            kandidaten.append((min(abs(m["zeit"] - x["zeit"]) for x in g["mitglieder"]), min(x["zeit"] for x in g["mitglieder"]), g))
        if not kandidaten:
            gruppen.append(_neue_gruppe(m))
            continue
        kandidaten.sort(key=lambda k: (k[0], k[1]))
        g = kandidaten[0][2]
        g["mitglieder"].append(m)
        if len(kandidaten) > 1:
            g["unsicher"] = True
    # Mehrdeutig auch andersherum: Eine allein gebliebene Meldung haette ebenso in eine schon gebildete Gruppe gepasst (zwei gleiche
    # Kaeufe kurz nacheinander, eine Meldung der anderen Quelle). Welche dazugehoert, ist geschaetzt; beide heissen unsicher.
    for h in gruppen:
        if len(h["mitglieder"]) != 1:
            continue
        m = h["mitglieder"][0]
        for g in gruppen:
            andere = [x for x in g["mitglieder"] if x["quelle"] != m["quelle"]]
            if (g is h or len(andere) == len(g["mitglieder"]) or not andere or g["menge"] != m["menge"]
                    or not _im_fenster(m, dict(mitglieder=andere))):
                continue
            if all(_betrag_passt(m["kupfer"], _kupfer(dict(g, mitglieder=andere), q), m["menge"]) for q in {x["quelle"] for x in andere}):
                g["unsicher"] = h["unsicher"] = True
    return gruppen


def _quellen(g):
    return {x["quelle"] for x in g["mitglieder"]}


def _kupfer_vorrang(g):
    """Betrag eines Kaufs aus seiner verlaesslichsten Quelle mit Betrag, sonst None."""
    for q in VORRANG:
        k = _kupfer(g, q)
        if k:
            return k
    return None


def _stueckpreis_gleich(a, b):
    """Stueckpreise zweier Kaeufe (Kupfer, Menge) gleich bis auf Rundung (1 %, mindestens ein Kupfer)."""
    if not a[0] or not b[0]:
        return False
    pa, pb = a[0] / a[1], b[0] / b[1]
    return abs(pa - pb) <= max(1.0, max(pa, pb) / 100)


def _teile(gruppen):
    """Stufe 2: Ein Kauf, dessen Menge die Summe mehrerer Kaeufe ist, die er selbst nicht meldet (ein Kauf, mehrere Briefe oder
    Buchungszeilen; oder TSM fasst zwei Kaeufe in eine Zeile), wird mit ihnen ein Kauf. Das gilt auch, wenn auf einer Seite schon
    zwei Quellen zusammengefunden haben (Addon und Post melden 50, TSM bucht 10 und 40). Die Teile teilen eine Quelle, die der Kauf
    nicht hat, und keine, die er hat; ihre Meldungen dieser Quelle liegen zueinander und zu jeder Meldung des Kaufs im Fenster.
    Mehrere passende Summen: die zeitlich naechste, und der Beleg ist unsicher.
    Teilabdeckung: Bucht TSM mehr Stueck, als die anderen Quellen im Fenster NAH zum selben Stueckpreis melden (TSM fasst Kaeufe
    zusammen, ein Brief ist noch ungelesen), gehoeren diese Meldungen zur TSM-Zeile; die Menge bleibt die von TSM."""
    weg, fertig = set(), set()

    def meldungen_von(h, q):
        return [x for x in h["mitglieder"] if x["quelle"] == q]

    for g in sorted(gruppen, key=lambda g: (-g["menge"], min(VORRANG.index(q) for q in _quellen(g)), min(x["zeit"] for x in g["mitglieder"]))):
        if id(g) in weg:
            continue
        eigene = _quellen(g)
        loesungen, teilweise = [], []
        for q in VORRANG:
            if q in eigene:
                continue
            cand = []
            for h in gruppen:
                if h is g or id(h) in weg or id(h) in fertig or h["menge"] >= g["menge"] or q not in _quellen(h) or _quellen(h) & eigene:
                    continue
                if not all(_im_fenster(x, g) for x in meldungen_von(h, q)):
                    continue
                cand.append(h)
            nah = lambda h: min(abs(x["zeit"] - y["zeit"]) for x in meldungen_von(h, q) for y in g["mitglieder"])
            cand = sorted(cand, key=nah)[:TEILE_HOECHSTENS]
            for n in range(1, len(cand) + 1):
                for teil in itertools.combinations(cand, n):
                    qm = [x for h in teil for x in meldungen_von(h, q)]
                    if not all(abs(a["zeit"] - b["zeit"]) <= fenster(q, q) for a in qm for b in qm):
                        continue
                    summe = sum(h["menge"] for h in teil)
                    abstand = sum(nah(h) for h in teil)
                    if summe == g["menge"] and n >= 2:
                        k = sum(_kupfer(h, q) or 0 for h in teil)
                        if _betrag_passt(_kupfer_vorrang(g), k if all(_kupfer(h, q) for h in teil) else None, g["menge"]):
                            loesungen.append((abstand, teil))
                    elif (summe < g["menge"] and "tsm" in eigene and q != "tsm"
                          and all(abs(x["zeit"] - y["zeit"]) <= NAH for h in teil for x in meldungen_von(h, q) for y in meldungen_von(g, "tsm"))
                          and all(_stueckpreis_gleich((_kupfer(g, "tsm"), g["menge"]), (_kupfer(h, q), h["menge"])) for h in teil)):
                        teilweise.append((-summe, abstand, teil))
        if loesungen:
            loesungen.sort(key=lambda x: x[0])
            teil, unsicher = loesungen[0][1], len(loesungen) > 1
        elif teilweise:
            teilweise.sort(key=lambda x: (x[0], x[1]))
            teil, unsicher = teilweise[0][2], len(teilweise) > 1 and teilweise[1][0] == teilweise[0][0]
        else:
            continue
        for h in teil:
            g["mitglieder"].extend(h["mitglieder"])
            g["unsicher"] = g["unsicher"] or h["unsicher"]
            weg.add(id(h))
        g["unsicher"] = g["unsicher"] or unsicher
        fertig.add(id(g))
    return [g for g in gruppen if id(g) not in weg]


def gruppiere(meldungen_):
    """Fasst die Meldungen zu Kaeufen zusammen (Modulkopf). Gibt [dict(kennung, charakter, item, zeit, menge, kupfer, quellen{quelle:
    dict(menge, kupfer, ids)}, unsicher, mitglieder[Schluessel])] zurueck, nach Charakter, Item und Zeit."""
    je = {}
    for m in meldungen_:
        je.setdefault((m["charakter"], m["item"]), []).append(m)
    aus = []
    for _, ms in sorted(je.items()):
        for g in _teile(_paare(ms)):
            mm = sorted(g["mitglieder"], key=lambda m: (m["zeit"], VORRANG.index(m["quelle"]), str(m["ref"])))
            quellen = {}
            for m in mm:
                q = quellen.setdefault(m["quelle"], dict(menge=0, kupfer=0, ids=[]))
                q["menge"] += m["menge"]
                q["kupfer"] += m["kupfer"] or 0
                q["ids"].append(m["ref"])
            kupfer = next((quellen[q]["kupfer"] for q in VORRANG if q in quellen and quellen[q]["kupfer"]), None)
            aus.append(dict(kennung=_schluessel(mm[0]), charakter=g["charakter"], item=g["item"], zeit=mm[0]["zeit"], menge=g["menge"], kupfer=kupfer,
                            quellen=quellen, unsicher=g["unsicher"], mitglieder=[_schluessel(m) for m in mm]))
    aus.sort(key=lambda g: (g["charakter"], g["item"], g["zeit"], g["kennung"]))
    return aus


# ---------------------------------------------------------------------------
# Ankunft (B3)
# ---------------------------------------------------------------------------

def _angekommen(con, g, jetzt=None):
    """Der Nachweis der Ankunft: die Zeit (datei_mtime) der ersten Bestandsaufnahme des Kaeufers nach dem Kauf, die mindestens die
    gekaufte Menge mehr zeigt als die letzte Aufnahme davor (Taschen, Bank, geoeffnete Post; ohne laufende Auktionen), oder der
    ersten Aufnahme nach einem Besuch des Kaeufers am Briefkasten (Addon-Eintrag besuch, ort post) nach dem Kauf (Post geholt). Sonst None. Eine Zeitregel gibt es
    nicht mehr: ungeoeffnete Post sieht die Bestandsaufnahme nicht.
    Quellen (eigene Erfassung, Syndicator; bestandswahl): verglichen wird nur innerhalb einer Quelle, damit ein Unterschied zwischen den
    Quellen nie als Zugang zaehlt. Belegen beide, gilt der fruehere Nachweis."""
    try:
        je = bestandswahl.je_quelle(con, g["charakter"])
    except sqlite3.OperationalError:
        return None

    def menge(a):
        return con.execute("SELECT COALESCE(SUM(menge),0) FROM bestand WHERE aufnahme_id=? AND ort<>'auktion' AND (item=? OR item LIKE ?)",
                           (a["id"], g["item"], g["item"] + "::%")).fetchone()[0]
    alle_nach, belege = [], []
    for aufnahmen in je.values():
        vor = [a for a in aufnahmen if a["datei_mtime"] <= g["zeit"]]
        nach = [a for a in aufnahmen if a["datei_mtime"] > g["zeit"] and (jetzt is None or a["datei_mtime"] <= jetzt)]
        alle_nach.extend(nach)
        basis = menge(vor[-1]) if vor and nach else 0
        for a in nach:
            if menge(a) >= basis + g["menge"]:
                belege.append(a["datei_mtime"])
                break
    if not alle_nach:
        return None
    if belege:
        return min(belege)
    nach = sorted(alle_nach, key=lambda a: a["id"])
    # Post geholt: Der Kaeufer war nach dem Kauf am Briefkasten (Besuch laut Addon; eine gelesene Abrechnung zaehlt nicht, die Ware
    # kann noch im Brief stecken), und eine Aufnahme danach
    # kennt Taschen, Bank und Post. Was gekauft war, steckt dann im gemessenen Bestand (oder ist schon verbraucht), nicht mehr unterwegs.
    try:
        post = con.execute("SELECT MIN(zeit) FROM addon_eintrag WHERE charakter=? AND zeit>=? AND art='besuch' AND inhalt LIKE ?",
                           (g["charakter"], g["zeit"], '%"ort": "post"%')).fetchone()[0]
    except sqlite3.OperationalError:
        post = None
    if post is not None:
        danach = [a["datei_mtime"] for a in nach if a["datei_mtime"] >= post]
        if danach:
            return danach[0]
    return None


def zustand(quellen, nachweis, zeit, jetzt):
    """Zustand eines Belegs (Modulkopf)."""
    if nachweis:
        return "im_bestand"
    if jetzt - zeit > ANKUNFT_TAGE * 86400:
        return "unbekannt"
    if set(quellen) == {"addon"}:
        return "gemeldet"
    return "in_post" if "rechnung" in quellen else "bestaetigt"


def abgleichen(con, konfig, jetzt=None, festhalten=True):
    """Schreibt kauf_beleg neu aus den Quellen: je Kauf eine Zeile. Ein schon bekannter Kauf behaelt seine Kennung (eine seiner
    Meldungen ist dabei). Danach haelt listen.halte_zuteilung_fest die Verteilung auf Wagen fest (festhalten=False: nicht,
    fuer die Umstellung). Mehrfach ohne Folgen. Gibt die Zahl
    der Belege zurueck."""
    jetzt = jetzt or dbm.jetzt()
    gruppen = gruppiere(meldungen(con, konfig))
    with con:
        alt = {z["kennung"]: dict(z) for z in con.execute("SELECT * FROM kauf_beleg")}
        von = {}                                            # Meldung -> Kennung des bisherigen Belegs
        for k, a in sorted(alt.items(), key=lambda x: x[1]["id"]):
            try:
                for q, d in json.loads(a["quellen"] or "{}").items():
                    for i in d.get("ids") or []:
                        von.setdefault("%s:%s" % (q, i), k)
            except (ValueError, AttributeError):
                continue
        vergeben = set()
        for g in gruppen:
            k = g["kennung"] if g["kennung"] in alt and g["kennung"] not in vergeben else None
            if k is None:
                fruehere = sorted({von[m] for m in g["mitglieder"] if m in von and von[m] not in vergeben}, key=lambda x: alt[x]["id"])
                k = fruehere[0] if fruehere else g["kennung"]
            basis, n = k, 2
            while k in vergeben:                            # zwei Kaeufe mit derselben fruehesten Meldung (alte Nummern ohne Generation)
                k, n = "%s#%d" % (basis, n), n + 1
            vergeben.add(k)
            g["kennung"] = k
            a = alt.pop(k, None)
            nachweis = (a or {}).get("nachweis") or _angekommen(con, g, jetzt)
            z = zustand(g["quellen"], nachweis, g["zeit"], jetzt)
            quellen = json.dumps(g["quellen"], sort_keys=True)
            werte = (g["charakter"], g["item"], g["zeit"], g["menge"], g["kupfer"], z, quellen, 1 if g["unsicher"] else 0, nachweis)
            if a is None:
                con.execute("INSERT INTO kauf_beleg (kennung, charakter, item, zeit, menge, kupfer, zustand, quellen, unsicher, nachweis, geaendert) "
                            "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (k,) + werte + (jetzt,))
            elif (a["charakter"], a["item"], a["zeit"], a["menge"], a["kupfer"], a["zustand"], a["quellen"], a["unsicher"], a["nachweis"]) != werte:
                con.execute("UPDATE kauf_beleg SET charakter=?, item=?, zeit=?, menge=?, kupfer=?, zustand=?, quellen=?, unsicher=?, nachweis=?, geaendert=? "
                            "WHERE kennung=?", werte + (jetzt, k))
        for k in alt:
            con.execute("DELETE FROM kauf_beleg WHERE kennung=?", (k,))
    from . import listen
    if festhalten:
        listen.halte_zuteilung_fest(con, jetzt)
    return len(gruppen)


def migriere(con, konfig, jetzt=None, sichern=True):
    """Einmalige Umstellung (Gesamtreview B1/B3/B4): Belege neu abgleichen (paarweise, Ankunft nur mit Nachweis) und die bisherige
    Verteilung auf Wagen dauerhaft festhalten, auch fuer schon abgeschlossene Wagen (ein Beleg bis zu deren Abschluss), damit ein
    alter Kauf nicht ein zweites Mal einen offenen Wagen fuellt. Vorher eine Sicherung (sichern=True). Der Merker
    meta.belege_migration verhindert eine zweite Umstellung. Gibt dict(getan, belege, zuteilungen, sicherung) zurueck."""
    from . import listen
    jetzt = jetzt or dbm.jetzt()
    aus = dict(getan=False, belege=0, zuteilungen=0, sicherung=None)
    if dbm.meta_lies(con, MIGRATION) == "1":
        return aus
    if sichern:
        from .. import sicherung
        aus["sicherung"] = str(sicherung.sichere(con, konfig, jetzt, name="%svor-belege-%d%s" % (sicherung.VORSILBE, jetzt, sicherung.ENDUNG)))
    aus["belege"] = abgleichen(con, konfig, jetzt, festhalten=False)      # zuerst die abgeschlossenen Wagen, dann erst die offenen
    aus["zuteilungen"] = listen.halte_zuteilung_fest(con, jetzt, auch_erledigte=True)
    with con:
        dbm.meta_setze(con, MIGRATION, "1")
        dbm.melde(con, "belege", "ok", "Kaufbelege umgestellt: %d Belege, %d Zuteilungen festgehalten, Sicherung %s" % (
            aus["belege"], aus["zuteilungen"], aus["sicherung"] or "ohne"), jetzt)
    aus["getan"] = True
    return aus


# ---------------------------------------------------------------------------
# Lesen
# ---------------------------------------------------------------------------

def _gebunden(con, besitzer, jetzt):
    """{kennung: Stueck}, die einer exklusiven Wagenzeile eines anderen bestimmten Besitzers zugeteilt sind, deren Wagen schon
    abgeschlossen oder abgelaufen ist. Bei offenen Wagen reserviert listen.bedarf die Menge ohnehin; doppelt abziehen hiesse, die
    Ware fehlte zweimal."""
    if not besitzer or besitzer == "account":
        return {}
    aus = {}
    try:
        for z in con.execute("SELECT k.beleg_kennung, k.menge, l.besitzer FROM kauf_zuteilung k JOIN liste_zeile z ON z.id=k.zeile_id "
                             "JOIN liste l ON l.id=z.liste_id WHERE z.exklusiv=1 AND z.geloescht IS NULL AND l.geloescht IS NULL "
                             "AND (l.erledigt IS NOT NULL OR (l.ablauf IS NOT NULL AND l.ablauf<=?))", (jetzt or dbm.jetzt(),)):
            if z["besitzer"] not in (None, "", "account", besitzer):
                aus[z["beleg_kennung"]] = aus.get(z["beleg_kennung"], 0) + z["menge"]
    except sqlite3.OperationalError:
        return {}
    return aus


def unterwegs(con, jetzt=None, besitzer=None):
    """Gekauft laut Beleg, aber noch nicht im Bestand: {item: Stueck}. Zaehlt fuer Empfehlungen wie Bestand. jetzt: Belege aelter als
    POST_TAGE zaehlen nicht mehr (die Post ist abgelaufen oder ohne Aufnahme angekommen). besitzer: ohne die Stueck, die einer
    exklusiven Zeile eines anderen Besitzers zugeteilt sind (B5)."""
    aus = {}
    gebunden = _gebunden(con, besitzer, jetzt)
    sql = "SELECT kennung, item, menge FROM kauf_beleg WHERE zustand<>'im_bestand'"
    werte = []
    if jetzt is not None:
        sql += " AND zeit>=?"
        werte.append(jetzt - POST_TAGE * 86400)
    try:
        for z in con.execute(sql, werte):
            n = z["menge"] - min(z["menge"], gebunden.get(z["kennung"], 0))
            if n > 0:
                aus[z["item"]] = aus.get(z["item"], 0) + n
    except sqlite3.OperationalError:
        pass
    return aus


def letzte_nachweise(con, charakter):
    """Fuer "Ankunft unbekannt": wann es zuletzt eine Bestandsaufnahme des Charakters gab (eigene Erfassung oder Syndicator) und wann
    er zuletzt am Briefkasten war (Besuch laut Addon). dict(aufnahme, post), je Zeit oder None."""
    aus = dict(aufnahme=None, post=None)
    try:
        aus["aufnahme"] = con.execute("SELECT MAX(datei_mtime) FROM bestand_aufnahme WHERE quelle IN ('eigen','syndicator') AND (charakter=? OR charakter LIKE ?)",
                                      (charakter, charakter + "-%")).fetchone()[0]
        aus["post"] = con.execute("SELECT MAX(zeit) FROM addon_eintrag WHERE art='besuch' AND charakter=? AND inhalt LIKE '%\"ort\": \"post\"%'",
                                  (charakter,)).fetchone()[0]
    except sqlite3.OperationalError:
        pass
    return aus


def gekauft(con, item, seit, bis=None, charakter=None):
    """Belegte Stueck eines Items seit seit (bis bis), jeder Kauf einmal."""
    sql = "SELECT COALESCE(SUM(menge),0) FROM kauf_beleg WHERE item=? AND zeit>=?"
    werte = [_grund(item), seit]
    if bis is not None:
        sql += " AND zeit<=?"
        werte.append(bis)
    if charakter:
        sql += " AND charakter=?"
        werte.append(charakter)
    try:
        return con.execute(sql, werte).fetchone()[0]
    except sqlite3.OperationalError:
        return 0
