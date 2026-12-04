"""Bestaende aus Syndicator (Syndicator.lua -> SYNDICATOR_DATA.Characters). Plan 6.3.

Je Charakter: Taschen, Bank, Post und laufende Auktionen mit Itemlink, Bindung und Ablaufzeit.
Angelegte Ausruestung, Waehrungen und Leerplaetze werden nicht uebernommen.
Die Datei gehoert dem Spiel. Hier wird nur gelesen.
"""

from ..daten import db as dbm
from . import charaktere, lua_tabelle
from .tsm import setze_gold_stand, speichere_aufnahme

QUELLE = "syndicator"


def _platz(ort, platz, s):
    """Macht aus einem Platz von Syndicator eine Bestandszeile, oder None, wenn der Platz leer ist."""
    if not isinstance(s, dict):
        return None
    item_id = s.get("itemID")
    if not isinstance(item_id, int):
        return None
    menge = s.get("itemCount")
    gebunden = s.get("isBound")
    return dict(
        ort=ort, platz=platz, item_id=item_id, item="i:%d" % item_id,
        menge=int(menge) if isinstance(menge, (int, float)) else 1,
        gebunden=None if gebunden is None else int(bool(gebunden)),
        qualitaet=s.get("quality") if isinstance(s.get("quality"), int) else None,
        link=s.get("itemLink") if isinstance(s.get("itemLink"), str) else None,
        ablauf=int(s["expirationTime"]) if isinstance(s.get("expirationTime"), (int, float)) else None,
        auktion_id=s.get("auctionID") if isinstance(s.get("auctionID"), int) else None)


def _sortiert(d):
    return sorted(d.items(), key=lambda kv: (0, kv[0]) if isinstance(kv[0], int) else (1, str(kv[0]))) if isinstance(d, dict) else []


def lies_charakter(c):
    """Gibt die Bestandszeilen eines Charakters zurueck."""
    zeilen = []
    for tasche, inhalt in _sortiert(c.get("bags")):
        for platz, s in _sortiert(inhalt):
            z = _platz("tasche", "%s:%s" % (tasche, platz), s)
            if z:
                zeilen.append(z)
    bank = []
    for fach, inhalt in _sortiert(c.get("bankTabs")):
        for platz, s in _sortiert(inhalt.get("slots") if isinstance(inhalt, dict) else None):
            z = _platz("bank", "%s:%s" % (fach, platz), s)
            if z:
                bank.append(z)
    if not bank:
        # aeltere Form ohne Bankfaecher
        for tasche, inhalt in _sortiert(c.get("bank")):
            for platz, s in _sortiert(inhalt):
                z = _platz("bank", "b%s:%s" % (tasche, platz), s)
                if z:
                    bank.append(z)
    zeilen.extend(bank)
    for nr, s in _sortiert(c.get("mail")):
        z = _platz("post", str(nr), s)
        if z:
            zeilen.append(z)
    for nr, s in _sortiert(c.get("auctions")):
        z = _platz("auktion", str(nr), s)
        if z:
            zeilen.append(z)
    return zeilen


def merke_identitaet(con, schluessel, c, jetzt):
    """Charakter-Identitaet aus details (P0): Klasse, Rasse, Fraktion, Gilde. Von Hand gesetzte Werte bleiben (charaktere)."""
    d = c.get("details") if isinstance(c.get("details"), dict) else {}

    def text(k):
        return d.get(k) if isinstance(d.get(k), str) and d.get(k) else None
    # Der Schluessel von Syndicator ("Name-Realm") ist die Identitaet; details.character und details.realm nur, wenn sie dazu passen.
    name, realm = schluessel.rsplit("-", 1) if "-" in schluessel else (schluessel, text("realm"))
    if text("character") and text("realm") and charaktere.schluessel(text("character"), text("realm")) == schluessel:
        name, realm = text("character"), text("realm")
    level = d.get("level") if isinstance(d.get("level"), int) and not isinstance(d.get("level"), bool) else None
    charaktere.merke(con, name, realm, jetzt, QUELLE, klasse=text("className"), rasse=text("race"), fraktion=text("faction"), gilde=text("guild"), level=level)


def verarbeite(con, konfig, gelesen, jetzt=None, pfad=None):
    """Nimmt eine stabil gelesene Fassung von Syndicator.lua auf."""
    jetzt = jetzt or dbm.jetzt()
    pfad = str(pfad or konfig.syndicator_sv)
    bekannt = con.execute("SELECT id, ergebnis, hinweis FROM datei_version WHERE pfad=? AND sha256=?", (pfad, gelesen.sha256)).fetchone()
    if bekannt is not None:
        with con:
            con.execute("UPDATE datei_version SET zuletzt_gesehen=? WHERE id=?", (jetzt, bekannt["id"]))
        return dict(ergebnis="bekannt" if bekannt["ergebnis"] == "ok" else bekannt["ergebnis"], hinweis=bekannt["hinweis"])
    grund = None
    chars = None
    try:
        globale = lua_tabelle.lies_datei_bytes(gelesen.daten)
        daten = globale.get("SYNDICATOR_DATA")
        chars = daten.get("Characters") if isinstance(daten, dict) else None
        if not isinstance(chars, dict):
            grund = "SYNDICATOR_DATA.Characters fehlt"
    except lua_tabelle.LuaFehler as e:
        grund = "Datei nicht lesbar: %s" % e
    if grund:
        with con:
            con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis, hinweis) "
                        "VALUES (?,?,?,?,?,?,?,?,?)", (QUELLE, pfad, gelesen.sha256, gelesen.groesse, gelesen.mtime, jetzt, jetzt, "abgewiesen", grund))
            dbm.melde(con, QUELLE, "warnung", "Syndicator.lua abgewiesen: %s" % grund, jetzt)
        return dict(ergebnis="abgewiesen", hinweis=grund)
    neu = 0
    with con:
        cur = con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis) "
                          "VALUES (?,?,?,?,?,?,?,?)", (QUELLE, pfad, gelesen.sha256, gelesen.groesse, gelesen.mtime, jetzt, jetzt, "ok"))
        dv_id = cur.lastrowid
        version = daten.get("Version")
        alt = dbm.meta_lies(con, "syndicator_version")
        if alt is not None and str(version) != alt:
            dbm.melde(con, QUELLE, "warnung", "Syndicator meldet eine neue Datenversion: %s (vorher %s). Aufbau im Auge behalten." % (version, alt), jetzt)
        dbm.meta_setze(con, "syndicator_version", version)
        for name, c in sorted(chars.items(), key=lambda kv: str(kv[0])):
            if not isinstance(c, dict) or not isinstance(name, str):
                continue
            if speichere_aufnahme(con, QUELLE, name, lies_charakter(c), dv_id, gelesen.mtime, jetzt) is not None:
                neu += 1
            if isinstance(c.get("money"), int):
                setze_gold_stand(con, QUELLE, name, gelesen.mtime, c["money"], jetzt)
            merke_identitaet(con, name, c, jetzt)
        hinweis = "%d Charaktere, %d mit geaendertem Bestand" % (len(chars), neu)
        con.execute("UPDATE datei_version SET hinweis=? WHERE id=?", (hinweis, dv_id))
    return dict(ergebnis="ok", hinweis=hinweis)


# ---------------------------------------------------------------------------
# Abfragen fuer Statusseite und Tests
# ---------------------------------------------------------------------------

AKTUELL = ("SELECT b.*, a.charakter FROM bestand b JOIN bestand_aufnahme a ON a.id=b.aufnahme_id "
           "WHERE a.id IN (SELECT MAX(id) FROM bestand_aufnahme WHERE quelle=? GROUP BY charakter)")


def bestand_summe(con, quelle=QUELLE, nur_handelbar=True, mit_auktionen=False):
    """Zahl verschiedener Items und Stueckzahl im aktuellen Bestand aller Charaktere.

    Handelbar heisst: nicht als gebunden markiert. Laufende Auktionen zaehlen nur mit, wenn mit_auktionen gesetzt ist.
    """
    sql = "SELECT COUNT(DISTINCT item_id), COALESCE(SUM(menge), 0) FROM (%s) WHERE 1=1" % AKTUELL
    if nur_handelbar:
        sql += " AND COALESCE(gebunden, 0)=0"
    if not mit_auktionen:
        sql += " AND ort<>'auktion'"
    z = con.execute(sql, (quelle,)).fetchone()
    return z[0], z[1]
