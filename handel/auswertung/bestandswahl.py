"""Bestandswahl (VT7b): welche Bestandsaufnahme je Charakter gilt. Die eine Stelle dafuer; alle Auswertungen und Seiten fragen hier.

Quellen fuer Bestand und Gold: 'eigen' (eigene Erfassung des Addons RobsHandel) und 'syndicator' (freiwillige Zusatzquelle).
  Aktuell      Je Quelle gilt deren juengste Aufnahme (MAX(id), wie bisher bei Syndicator). Zwischen den Quellen gilt je Charakter
               die neuere, gemessen an COALESCE(datei_mtime, bekannt_seit); bei Gleichstand 'eigen'.
  Stand bis    Wie aktuell, aber nur Aufnahmen mit bekannt_seit <= bis (Wissensstand, Backtest). Eine Aufnahme, deren Zeit nach bis
               liegt (der Backtest nimmt die erste Aufnahme jeder Quelle als immer bekannt an), verliert gegen eine aus der Zeit davor.
  Gold         gold_stand: erst TSM (Rueckfall), dann Syndicator, dann eigen; der juengste Stand (zeit) gewinnt, bei Gleichstand die
               spaetere Quelle in dieser Reihe. Mit nur TSM und Syndicator ist das die bisherige Regel.
  TSM-Bestand  (quelle 'tsm', nur Mengen ohne Plaetze) ist hier nie dabei.

Charakter: Schluessel "Name-Realm" wie bei Syndicator ("Tom Eiche-PvP"). Forever liefert im Spiel keinen Realm; schreibt die eigene
Erfassung deshalb nur den Namen ("Tom Eiche"), gilt sie als derselbe Charakter wie der eine bekannte Schluessel "Tom Eiche-<Realm>"
(aus Syndicator, TSM oder der Tabelle charakter). Schluessel von Syndicator werden nie umgedeutet. So bleibt mit nur Syndicator
alles genau wie vorher.

Verlauf (lagerhueter, rundenerloes): je Charakter eine Kette ohne Hin und Her. Ihr Ende ist die aktuell geltende Aufnahme; deren
Quelle heisst Endquelle. Vor der ersten Aufnahme der Endquelle gelten die Aufnahmen der anderen Quelle, ab da nur die der Endquelle.
So wechselt die Quelle je Charakter hoechstens einmal; die erste Aufnahme nach dem Wechsel traegt wechsel=True. Was sich an dieser
Stelle unterscheidet, kann an den Quellen liegen und ist keine Bewegung: Die Verbraucher zaehlen dort keinen Zu- oder Abgang.
Wo ein Vergleich je Quelle moeglich ist (Ankunft eines Kaufs, kaufbelege), vergleicht man nur Aufnahmen derselben Quelle.
"""

import sqlite3

QUELLEN = ("eigen", "syndicator")          # Reihenfolge = Vorrang bei Gleichstand
EIGEN = "eigen"
NAMEN = {"eigen": "eigener Erfassung", "syndicator": "Syndicator"}     # passt hinter "laut"
_RANG = {"syndicator": 0, "eigen": 1}      # hoeher gewinnt bei gleicher Zeit
_IN = "('eigen','syndicator')"


def _name(schluessel):
    return schluessel.rsplit("-", 1)[0] if "-" in schluessel else schluessel


def schluessel_karte(con):
    """Schluessel der eigenen Erfassung ohne Realm -> der eine bekannte Schluessel "Name-Realm" dieses Namens. Nur Eintraege, die
    sich aendern; ist der Name mehrdeutig oder unbekannt, bleibt der Schluessel, wie er ist."""
    try:
        eigene = {z[0] for z in con.execute("SELECT DISTINCT charakter FROM bestand_aufnahme WHERE quelle='eigen'")}
        eigene |= {z[0] for z in con.execute("SELECT DISTINCT charakter FROM gold_stand WHERE quelle='eigen'")}
    except sqlite3.OperationalError:
        return {}
    ohne = [k for k in eigene if k and "-" not in k]
    if not ohne:
        return {}
    bekannt = set()
    for sql in ("SELECT DISTINCT charakter FROM bestand_aufnahme WHERE quelle<>'eigen'", "SELECT DISTINCT charakter FROM gold_stand WHERE quelle<>'eigen'",
                "SELECT schluessel FROM charakter"):
        try:
            bekannt |= {z[0] for z in con.execute(sql) if z[0] and "-" in z[0]}
        except sqlite3.OperationalError:
            pass
    karte = {}
    for k in ohne:
        treffer = sorted(c for c in bekannt if _name(c) == k)
        if len(treffer) == 1:
            karte[k] = treffer[0]
    return karte


def _kanon(karte, quelle, charakter):
    return karte.get(charakter, charakter) if quelle == EIGEN else charakter


def _besser(a, b, bis=None):
    """True, wenn Aufnahme a gegenueber b gilt (Modulkopf)."""
    def k(x):
        return ((bis is None or x["zeit"] <= bis), x["zeit"], _RANG.get(x["quelle"], -1))
    return k(a) > k(b)


def _juengste_je_quelle(con, bis=None):
    sql = ("SELECT a.id, a.quelle, a.charakter, COALESCE(a.datei_mtime, a.bekannt_seit) zeit, a.datei_mtime, a.bekannt_seit FROM bestand_aufnahme a "
           "WHERE a.id IN (SELECT MAX(id) FROM bestand_aufnahme WHERE quelle IN " + _IN + ("" if bis is None else " AND bekannt_seit<=?") + " GROUP BY quelle, charakter)")
    try:
        return [dict(z) for z in con.execute(sql, () if bis is None else (bis,))]
    except sqlite3.OperationalError:
        return []


def aktuelle(con, bis=None, karte=None):
    """Die geltende Aufnahme je Charakter: schluessel -> dict(id, quelle, charakter, schluessel, zeit, datei_mtime, bekannt_seit).
    charakter ist der Schluessel, wie er in der Aufnahme steht; schluessel der gemeinsame (Modulkopf)."""
    karte = schluessel_karte(con) if karte is None else karte
    aus = {}
    for z in _juengste_je_quelle(con, bis):
        z["schluessel"] = _kanon(karte, z["quelle"], z["charakter"])
        alt = aus.get(z["schluessel"])
        if alt is None or _besser(z, alt, bis):
            aus[z["schluessel"]] = z
    return aus


def aktuelle_ids(con, bis=None):
    """Ids der geltenden Aufnahmen, aufsteigend."""
    return sorted(z["id"] for z in aktuelle(con, bis).values())


def id_liste(con, bis=None):
    """Die geltenden Aufnahme-Ids als SQL-Liste fuer "... IN " + id_liste(con): "(3,7,9)", ohne Aufnahme "(NULL)" (trifft nichts).
    Ersetzt das fruehere "(SELECT MAX(id) FROM bestand_aufnahme WHERE quelle='syndicator' [AND bekannt_seit<=?] GROUP BY charakter)"."""
    ids = aktuelle_ids(con, bis)
    return "(%s)" % (",".join(str(int(i)) for i in ids) if ids else "NULL")


def verlauf(con):
    """Alle geltenden Aufnahmen in Zeitfolge (zeit, id), je Charakter als Kette mit hoechstens einem Quellenwechsel (Modulkopf):
    [dict(id, quelle, charakter, schluessel, zeit, datei_mtime, bekannt_seit, wechsel)]."""
    karte = schluessel_karte(con)
    try:
        alle = [dict(z) for z in con.execute("SELECT id, quelle, charakter, COALESCE(datei_mtime, bekannt_seit) zeit, datei_mtime, bekannt_seit "
                                             "FROM bestand_aufnahme WHERE quelle IN " + _IN + " ORDER BY id")]
    except sqlite3.OperationalError:
        return []
    je = {}
    for z in alle:
        z["schluessel"] = _kanon(karte, z["quelle"], z["charakter"])
        z["wechsel"] = False
        je.setdefault(z["schluessel"], []).append(z)
    jetzt = aktuelle(con, karte=karte)
    aus = []
    for s, liste in je.items():
        quellen = {z["quelle"] for z in liste}
        if len(quellen) > 1 and s in jetzt:
            ende = jetzt[s]["quelle"]
            eigene = [z for z in liste if z["quelle"] == ende]
            start = min((z["zeit"], z["id"]) for z in eigene)
            vorher = [z for z in liste if z["quelle"] != ende and (z["zeit"], z["id"]) < start]
            if vorher:
                erste = min(eigene, key=lambda z: (z["zeit"], z["id"]))
                erste["wechsel"] = True
            liste = vorher + eigene
        aus.extend(liste)
    aus.sort(key=lambda z: (z["zeit"], z["id"]))
    return aus


def je_quelle(con, charakter):
    """Alle Aufnahmen eines Charakters je Quelle, nach id: quelle -> [dict(id, datei_mtime, zeit)]. charakter ist ein Name ohne Realm
    oder ein Schluessel; beides trifft "Name" und "Name-Realm" (wie bisher in kaufbelege)."""
    aus = {}
    for z in con.execute("SELECT id, quelle, datei_mtime, COALESCE(datei_mtime, bekannt_seit) zeit FROM bestand_aufnahme WHERE quelle IN " + _IN +
                         " AND (charakter=? OR charakter LIKE ?) ORDER BY id", (charakter, charakter + "-%")):
        aus.setdefault(z["quelle"], []).append(dict(id=z["id"], datei_mtime=z["datei_mtime"], zeit=z["zeit"]))
    return aus


def gold_je_charakter(con, bis=None):
    """Juengster genauer Goldstand je Charakter: schluessel -> (kupfer, zeit). TSM ist Rueckfall (Modulkopf). bis: nur Staende mit
    bekannt_seit <= bis. Ohne Tabelle gold_stand: OperationalError (wie bisher)."""
    karte = schluessel_karte(con)
    aus = {}
    for quelle in ("tsm", "syndicator", "eigen"):         # spaeter gewinnt bei gleicher Zeit
        if bis is None:
            zz = con.execute("SELECT charakter, kupfer, zeit FROM gold_stand g WHERE quelle=? AND zeit=(SELECT MAX(zeit) FROM gold_stand x "
                             "WHERE x.quelle=g.quelle AND x.charakter=g.charakter)", (quelle,))
        else:
            zz = con.execute("SELECT charakter, kupfer, zeit FROM gold_stand g WHERE quelle=? AND bekannt_seit<=? AND zeit=(SELECT MAX(zeit) FROM gold_stand x "
                             "WHERE x.quelle=g.quelle AND x.charakter=g.charakter AND x.bekannt_seit<=?)", (quelle, bis, bis))
        for z in zz:
            k = _kanon(karte, quelle, z["charakter"])
            if k not in aus or z["zeit"] >= aus[k][1]:
                aus[k] = (z["kupfer"], z["zeit"])
    return aus


def juengster_lagerstand(con):
    """Zeit (datei_mtime) der juengsten Aufnahme aus eigen oder Syndicator, oder None. Mit nur Syndicator wie bisher
    MAX(datei_mtime) ueber dessen Aufnahmen."""
    try:
        return con.execute("SELECT MAX(datei_mtime) FROM bestand_aufnahme WHERE quelle IN " + _IN).fetchone()[0]
    except sqlite3.OperationalError:
        return None


def lagerdatei_zeit(con):
    """Wann eine Datei mit Lager zuletzt fehlerfrei gelesen wurde: Syndicator.lua, und wenn es eigene Aufnahmen gibt, auch die Datei
    des eigenen Addons (dieselbe Quelle in datei_version wie deren Aufnahmen). None, wenn keine."""
    try:
        return con.execute("SELECT MAX(mtime) FROM datei_version WHERE ergebnis='ok' AND (quelle='syndicator' OR quelle IN "
                           "(SELECT d.quelle FROM datei_version d JOIN bestand_aufnahme a ON a.datei_version_id=d.id WHERE a.quelle='eigen'))").fetchone()[0]
    except sqlite3.OperationalError:
        return None


def quellen_aktuell(con):
    """Quellen der geltenden Aufnahmen, in fester Reihenfolge (eigen vor Syndicator)."""
    da = {z["quelle"] for z in aktuelle(con).values()}
    return [q for q in QUELLEN if q in da]


def quelle_text(con, ohne="eigener Erfassung oder Syndicator"):
    """Die tatsaechliche Quelle des aktuellen Bestands fuer Texte nach "laut": "Syndicator", "eigener Erfassung" oder "eigener
    Erfassung und Syndicator"; ohne Aufnahme der Text ohne."""
    qq = quellen_aktuell(con)
    return " und ".join(NAMEN[q] for q in qq) if qq else ohne
