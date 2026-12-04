"""Preisdatei der TSM-App (AppData.lua): zerlegen, Rohtext sichern, auswerten. Plan 6.1.

Aufbau der Datei (geprueft am 29.11.2026): je Tag eine Zeile
    select(2, ...).LoadData("TAG","Markt",[[return {downloadTime=...,fields={...},data={{...},...}}]]) --<TAG,Markt,Zeit[,576]>
Zeilenende CRLF. Die Reihenfolge der Zeilen wechselt. Die Zeile APP_INFO traegt statt downloadTime ein lastSync.

Reihenfolge der Arbeit: erst der Rohtext jeder Zeile unveraendert in die Tabelle roh, dann die Auswertung.
Scheitert die Auswertung an der Formatpruefung, bleibt der Rohtext trotzdem erhalten.
"""

import hashlib
import json
import re
import zlib

from ..daten import db as dbm

QUELLE = "preisdatei"
AUSWERTUNG_VERSION = 1

ZEILE = re.compile(
    rb'select\(2, \.\.\.\)\.LoadData\("([A-Za-z0-9_]+)","([^"\r\n]+)",\[\[return \{(.*)\}\]\]\)(?: --<([^<>\r\n]*)>)?', re.S)
KOPF = re.compile(rb'downloadTime=(\d+),fields=\{([^{}]*)\},data=\{(.*)\}', re.S)
REIHE = re.compile(rb'\{([^{}]*)\}')
B32 = re.compile(rb'[0-9A-Va-v]+')
APP_VERSION = re.compile(rb'version="([^"]*)"')
APP_SYNC = re.compile(rb'lastSync=(\d+)')

# Erwartete Felder je Tag und wohin sie gehen. preis=True: Wert 0 heisst "kein Wert" und wird als NULL gespeichert.
TAGS = {
    "AUCTIONDB_NON_COMMODITY_DATA": dict(
        takt="stunde", felder=["itemString", "minBuyout", "numAuctions", "marketValueRecent"],
        tabelle="preis_stunde", spalten=["min_buyout", "num_auctions", "mv_recent"], preis=[True, False, True]),
    "AUCTIONDB_NON_COMMODITY_SCAN_STAT": dict(
        takt="stunde", felder=["itemString", "marketValue"],
        tabelle="markt_stunde", spalten=["market_value"], preis=[True]),
    "AUCTIONDB_NON_COMMODITY_HISTORICAL": dict(
        takt="tag", felder=["itemString", "historical"],
        tabelle="preis_tag", spalten=["historical"], preis=[True]),
    "AUCTIONDB_REGION_STAT": dict(
        takt="tag", felder=["itemString", "regionMarketValue"],
        tabelle="preis_tag", spalten=["region_market_value"], preis=[True]),
    "AUCTIONDB_REGION_HISTORICAL": dict(
        takt="tag", felder=["itemString", "regionHistorical"],
        tabelle="preis_tag", spalten=["region_historical"], preis=[True]),
    "AUCTIONDB_REGION_SALE": dict(
        takt="tag", felder=["itemString", "regionSale", "regionSoldPerDay", "regionSalePercent"],
        tabelle="preis_tag", spalten=["region_sale", "region_sold_per_day_t", "region_sale_percent_t"],
        preis=[True, False, False]),
    "AUCTIONDB_COMMODITY_HISTORICAL": dict(
        takt="tag", felder=["itemString", "historical"],
        tabelle="preis_tag", spalten=["historical"], preis=[True], leer_erlaubt=True),
}
STUNDEN_TAGS = [t for t, s in TAGS.items() if s["takt"] == "stunde"]
TAGES_TAGS = [t for t, s in TAGS.items() if s["takt"] == "tag"]

BAND = (0.5, 2.0)        # erlaubtes Verhaeltnis der Zeilenzahl zum vorigen Stand
ANKER_BAND = (0.2, 5.0)  # erlaubtes Verhaeltnis eines Ankerwerts zum vorigen Stand
MAX_UNLESBAR = 0.001     # Anteil unlesbarer Zeilen, ab dem nicht ausgewertet wird


class Abgewiesen(Exception):
    """Die Datei ist unvollstaendig oder hat ein unbekanntes Format. Es wird nichts uebernommen."""


class Zeile:
    """Eine Zeile der Preisdatei."""

    __slots__ = ("roh", "eol", "tag", "markt", "inhalt", "anhang", "download_time", "felder", "daten", "app_version")

    def __init__(self, roh, eol=""):
        self.roh = roh
        self.eol = eol
        self.tag = self.markt = self.inhalt = self.anhang = None
        self.download_time = None
        self.felder = None      # Liste der Feldnamen oder None, wenn der Kopf nicht lesbar ist
        self.daten = None       # Bytes des data-Teils
        self.app_version = None

    @property
    def leer(self):
        return self.tag is None


def lies_zeile(roh, eol=""):
    """Zerlegt eine einzelne Zeile. Loest Abgewiesen aus, wenn sie nicht vollstaendig ist."""
    z = Zeile(roh, eol)
    if not roh.strip():
        return z
    m = ZEILE.fullmatch(roh)
    if not m:
        raise Abgewiesen("unvollstaendig oder unbekanntes Format (%d Bytes, Anfang %r, Ende %r)" % (len(roh), roh[:40], roh[-25:]))
    z.tag = m.group(1).decode("ascii")
    z.markt = m.group(2).decode("utf8", "replace")
    z.inhalt = m.group(3)
    z.anhang = m.group(4).decode("utf8", "replace") if m.group(4) is not None else None
    if z.tag == "APP_INFO":
        v = APP_VERSION.search(z.inhalt)
        s = APP_SYNC.search(z.inhalt)
        z.app_version = v.group(1).decode("utf8", "replace") if v else None
        z.download_time = int(s.group(1)) if s else None
        return z
    if z.inhalt.count(b"{") != z.inhalt.count(b"}"):
        raise Abgewiesen("Klammern im Tag %s gehen nicht auf" % z.tag)
    k = KOPF.fullmatch(z.inhalt)
    if k:
        z.download_time = int(k.group(1))
        z.felder = [f.strip().strip(b'"').decode("utf8", "replace") for f in k.group(2).split(b",") if f.strip()]
        z.daten = k.group(3)
    return z


def zerlege(daten):
    """Zerlegt die ganze Datei in Zeilen. Loest Abgewiesen aus, wenn irgendeine Zeile nicht vollstaendig ist."""
    if not daten:
        raise Abgewiesen("Datei ist leer")
    teile = daten.split(b"\n")
    ohne_ende = teile[-1] != b""
    if not ohne_ende:
        teile.pop()
    zeilen = []
    for nr, teil in enumerate(teile):
        if ohne_ende and nr == len(teile) - 1:
            eol = ""
        elif teil.endswith(b"\r"):
            teil, eol = teil[:-1], "rn"
        else:
            eol = "n"
        try:
            zeilen.append(lies_zeile(teil, eol))
        except Abgewiesen as e:
            raise Abgewiesen("Zeile %d von %d: %s" % (nr + 1, len(teile), e)) from None
    if not any(not z.leer for z in zeilen):
        raise Abgewiesen("Datei enthaelt keine Zeile mit LoadData")
    return zeilen


def lies_reihen(zeile):
    """Liest die Itemzeilen eines Tags.

    Gibt (reihen, unlesbar, doppelt) zurueck. reihen ist eine Liste (schluessel, [werte]);
    Werte sind ganze Zahlen (Basis 32 in der Datei). Ein nackter Schluessel n bedeutet i:n.
    """
    if zeile.daten is None or zeile.felder is None:
        return [], 0, 0
    n_felder = len(zeile.felder)
    reihen, gesehen = [], set()
    unlesbar = doppelt = 0
    for m in REIHE.finditer(zeile.daten):
        teile = m.group(1).split(b",")
        if len(teile) != n_felder:
            unlesbar += 1
            continue
        kopf = teile[0]
        if kopf.startswith(b'"') and kopf.endswith(b'"') and len(kopf) > 2:
            schluessel = kopf[1:-1].decode("utf8", "replace")
        elif kopf.isdigit():
            schluessel = "i:" + kopf.decode("ascii")
        else:
            unlesbar += 1
            continue
        if not all(B32.fullmatch(t) for t in teile[1:]):
            unlesbar += 1
            continue
        if schluessel in gesehen:
            doppelt += 1
            continue
        gesehen.add(schluessel)
        reihen.append((schluessel, [int(t, 32) for t in teile[1:]]))
    # Jede oeffnende Klammer im data-Teil ist eine Itemzeile. Was das Muster nicht fand, zaehlt als unlesbar.
    unlesbar += max(0, zeile.daten.count(b"{") - len(reihen) - unlesbar - doppelt)
    return reihen, unlesbar, doppelt


# ---------------------------------------------------------------------------
# Rohtext
# ---------------------------------------------------------------------------

def speichere_roh(con, art, tag, markt, download_time, daten, jetzt):
    """Legt den Rohtext ab, falls er noch nicht da ist. Gibt (id, neu) zurueck."""
    sha = hashlib.sha256(daten).hexdigest()
    z = con.execute("SELECT id FROM roh WHERE art=? AND tag=? AND markt=? AND download_time=? AND sha256=?",
                    (art, tag, markt, download_time, sha)).fetchone()
    if z:
        return z["id"], False
    cur = con.execute("INSERT INTO roh (art, tag, markt, download_time, sha256, laenge, daten, bekannt_seit) VALUES (?,?,?,?,?,?,?,?)",
                      (art, tag, markt, download_time, sha, len(daten), zlib.compress(daten, 9), jetzt))
    return cur.lastrowid, True


def rohtext(con, roh_id):
    """Gibt den Rohtext bytegenau zurueck und prueft ihn gegen die gespeicherte Pruefsumme."""
    z = con.execute("SELECT daten, sha256, laenge FROM roh WHERE id=?", (roh_id,)).fetchone()
    if z is None:
        raise KeyError("roh %s gibt es nicht" % roh_id)
    text = zlib.decompress(z["daten"])
    if len(text) != z["laenge"] or hashlib.sha256(text).hexdigest() != z["sha256"]:
        raise ValueError("Rohtext %s ist beschaedigt" % roh_id)
    return text


def baue_datei(con, datei_version_id):
    """Setzt eine gesehene Fassung der Preisdatei bytegenau wieder zusammen."""
    z = con.execute("SELECT aufbau, sha256 FROM datei_version WHERE id=?", (datei_version_id,)).fetchone()
    if z is None or not z["aufbau"]:
        raise KeyError("Fassung %s hat keinen Aufbau" % datei_version_id)
    enden = {"rn": b"\r\n", "n": b"\n", "": b""}
    teile = []
    for roh_id, eol in json.loads(z["aufbau"])["zeilen"]:
        teile.append((rohtext(con, roh_id) if roh_id is not None else b"") + enden[eol])
    daten = b"".join(teile)
    if hashlib.sha256(daten).hexdigest() != z["sha256"]:
        raise ValueError("Wiederaufbau der Fassung %s stimmt nicht mit der Pruefsumme ueberein" % datei_version_id)
    return daten


# ---------------------------------------------------------------------------
# Auswertung
# ---------------------------------------------------------------------------

def item_nummern(con, schluessel):
    """Gibt zu jedem Schluessel die kurze Nummer zurueck und legt fehlende an."""
    karte = {z[0]: z[1] for z in con.execute("SELECT schluessel, nr FROM item_schluessel")}
    neu = [s for s in dict.fromkeys(schluessel) if s not in karte]
    if neu:
        con.executemany("INSERT INTO item_schluessel (schluessel) VALUES (?)", [(s,) for s in neu])
        karte = {z[0]: z[1] for z in con.execute("SELECT schluessel, nr FROM item_schluessel")}
    return karte


def _vorwert(con, spez, stand_id, schluessel):
    """Erster Wert eines Items in einem frueheren Stand, oder None."""
    z = con.execute("SELECT t.%s FROM %s t JOIN item_schluessel s ON s.nr=t.item_nr WHERE t.stand_id=? AND s.schluessel=?"
                    % (spez["spalten"][0], spez["tabelle"]), (stand_id, schluessel)).fetchone()
    return z[0] if z else None


def pruefe(con, konfig, zeile, reihen, unlesbar, vorgaenger, abweichend):
    """Formatpruefung nach Plan 6.1 Schritt 8. Gibt (grund_oder_None, hinweise) zurueck."""
    hinweise = []
    spez = TAGS.get(zeile.tag)
    if spez is None:
        return "unbekannter Tag", hinweise
    if zeile.felder is None:
        return "Kopf nicht lesbar", hinweise
    if zeile.felder != spez["felder"]:
        return "unerwartete Felder %s" % ",".join(zeile.felder), hinweise
    if abweichend:
        return "gleicher Zeitstempel wie ein frueherer Stand, aber anderer Inhalt", hinweise
    n = len(reihen)
    if n == 0:
        if spez.get("leer_erlaubt") and unlesbar == 0:
            return None, hinweise
        return "leerer Tag", hinweise
    if unlesbar and unlesbar / (n + unlesbar) >= MAX_UNLESBAR:
        return "%d von %d Zeilen unlesbar" % (unlesbar, n + unlesbar), hinweise
    if unlesbar:
        hinweise.append("%d Zeilen unlesbar" % unlesbar)
    if vorgaenger is not None and vorgaenger["zeilen"]:
        v = n / vorgaenger["zeilen"]
        if not BAND[0] <= v <= BAND[1]:
            return "Zeilenzahl %d ausserhalb des Bands (voriger Stand %d)" % (n, vorgaenger["zeilen"]), hinweise
    # Ankerwerte: nur fuer unseren Realm und unsere Region sinnvoll.
    if zeile.markt in (konfig["markt"]["realm"], konfig["markt"]["region"]):
        anker = list(konfig["sammler"]["anker_items"])
        werte = dict(reihen)
        da = [a for a in anker if a in werte]
        if anker and not da:
            return "Ankeritems fehlen (%s)" % ", ".join(anker), hinweise
        if len(da) < len(anker):
            hinweise.append("Anker fehlt: %s" % ", ".join(a for a in anker if a not in werte))
        if all(werte[a][0] <= 0 for a in da):
            return "Ankerwerte sind null", hinweise
        if vorgaenger is not None and vorgaenger["ausgewertet"]:
            schlecht = verglichen = 0
            for a in da:
                alt = _vorwert(con, spez, vorgaenger["id"], a)
                if alt and werte[a][0] > 0:
                    verglichen += 1
                    if not ANKER_BAND[0] <= werte[a][0] / alt <= ANKER_BAND[1]:
                        schlecht += 1
            if verglichen and schlecht == verglichen:
                return "Ankerwerte unplausibel gegenueber dem vorigen Stand", hinweise
            if schlecht:
                hinweise.append("ein Ankerwert weicht stark vom vorigen Stand ab")
    return None, hinweise


def _schreibe_werte(con, stand_id, spez, reihen):
    con.execute("DELETE FROM %s WHERE stand_id=?" % spez["tabelle"], (stand_id,))
    if not reihen:
        return
    karte = item_nummern(con, [r[0] for r in reihen])
    preis = spez["preis"]
    zeilen = []
    for schluessel, werte in reihen:
        zeilen.append((stand_id, karte[schluessel]) + tuple(
            (None if (p and w == 0) else w) for w, p in zip(werte, preis)))
    sql = "INSERT INTO %s (stand_id, item_nr, %s) VALUES (?,?,%s)" % (
        spez["tabelle"], ", ".join(spez["spalten"]), ",".join("?" * len(spez["spalten"])))
    con.executemany(sql, zeilen)


def _schwelle(konfig, takt):
    if takt == "stunde":
        return int(konfig["sammler"]["luecke_minuten"]) * 60
    if takt == "tag":
        return int(konfig["sammler"]["luecke_tag_stunden"]) * 3600
    return None


def dauer_text(sekunden):
    sekunden = int(sekunden)
    if sekunden < 3600:
        return "%d min" % (sekunden // 60)
    if sekunden < 48 * 3600:
        return "%d h %02d min" % (sekunden // 3600, sekunden % 3600 // 60)
    return "%d d %d h" % (sekunden // 86400, sekunden % 86400 // 3600)


def _nimm_stand_auf(con, konfig, zeile, roh_id, datei_version_id, jetzt):
    """Legt den Stand zu einer Datenzeile an (falls neu) und wertet ihn aus. Gibt die stand.id oder None zurueck."""
    spez = TAGS.get(zeile.tag)
    dl = zeile.download_time if zeile.download_time is not None else 0
    gleiche = con.execute("SELECT id, roh_id FROM stand WHERE tag=? AND markt=? AND download_time=? ORDER BY id",
                          (zeile.tag, zeile.markt, dl)).fetchall()
    if any(g["roh_id"] == roh_id for g in gleiche):
        return None
    abweichend = 1 if gleiche else 0
    vorgaenger = con.execute(
        "SELECT id, download_time, zeilen, ausgewertet FROM stand WHERE tag=? AND markt=? AND download_time<? AND abweichend=0 "
        "ORDER BY download_time DESC, id DESC LIMIT 1", (zeile.tag, zeile.markt, dl)).fetchone()
    takt = spez["takt"] if spez else "unbekannt"
    abstand = luecke = None
    if vorgaenger is not None and not abweichend:
        abstand = dl - vorgaenger["download_time"]
        schwelle = _schwelle(konfig, takt)
        if schwelle is not None and abstand > schwelle:
            luecke = abstand
    reihen, unlesbar, doppelt = lies_reihen(zeile)
    grund, hinweise = pruefe(con, konfig, zeile, reihen, unlesbar, vorgaenger, abweichend)
    if doppelt:
        hinweise.append("%d doppelte Schluessel uebergangen" % doppelt)
    if zeile.anhang is not None:
        teile = zeile.anhang.split(",")
        if teile[:2] != [zeile.tag, zeile.markt] or len(teile) < 3 or teile[2] != str(dl):
            hinweise.append("Anhang der Zeile passt nicht zum Kopf (%s)" % zeile.anhang)
    if grund:
        pruefung = "nicht ausgewertet: " + grund
    else:
        pruefung = "ok" + ("; Hinweis: " + "; ".join(hinweise) if hinweise else "")
    cur = con.execute(
        "INSERT INTO stand (tag, markt, download_time, roh_id, takt, zeilen, unlesbar, felder, abstand_s, luecke_s, pruefung, "
        "ausgewertet, abweichend, bekannt_seit, datei_version_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (zeile.tag, zeile.markt, dl, roh_id, takt, len(reihen), unlesbar,
         json.dumps(zeile.felder) if zeile.felder is not None else None, abstand, luecke, pruefung,
         0, abweichend, jetzt, datei_version_id))
    stand_id = cur.lastrowid
    if not grund and spez and spez.get("tabelle"):
        _schreibe_werte(con, stand_id, spez, reihen)
        con.execute("UPDATE stand SET ausgewertet=? WHERE id=?", (AUSWERTUNG_VERSION, stand_id))
    name = "%s %s" % (zeile.tag, zeile.markt)
    if grund:
        dbm.melde(con, QUELLE, "fehler", "%s, Stand %d: %s. Der Rohtext ist gesichert." % (name, dl, pruefung), jetzt)
    elif hinweise:
        dbm.melde(con, QUELLE, "hinweis", "%s, Stand %d: %s" % (name, dl, "; ".join(hinweise)), jetzt)
    if luecke:
        dbm.melde(con, QUELLE, "warnung", "%s: Luecke von %s vor dem Stand %d" % (name, dauer_text(luecke), dl), jetzt)
    return stand_id


def verarbeite(con, konfig, gelesen, jetzt=None, pfad=None):
    """Nimmt eine stabil gelesene Fassung der Preisdatei auf.

    Gibt ein dict zurueck: ergebnis ('ok', 'bekannt', 'abgewiesen'), hinweis, neue_staende (Liste von stand.id).
    """
    jetzt = jetzt or dbm.jetzt()
    pfad = str(pfad or konfig.preisdatei)
    bekannt = con.execute("SELECT id, ergebnis, hinweis FROM datei_version WHERE pfad=? AND sha256=?", (pfad, gelesen.sha256)).fetchone()
    if bekannt is not None:
        with con:
            con.execute("UPDATE datei_version SET zuletzt_gesehen=? WHERE id=?", (jetzt, bekannt["id"]))
        ergebnis = "bekannt" if bekannt["ergebnis"] == "ok" else "abgewiesen"
        return dict(ergebnis=ergebnis, hinweis=bekannt["hinweis"], neue_staende=[], datei_version_id=bekannt["id"])
    try:
        zeilen = zerlege(gelesen.daten)
    except Abgewiesen as e:
        with con:
            cur = con.execute(
                "INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis, hinweis) "
                "VALUES (?,?,?,?,?,?,?,?,?)", (QUELLE, pfad, gelesen.sha256, gelesen.groesse, gelesen.mtime, jetzt, jetzt, "abgewiesen", str(e)))
            dbm.melde(con, QUELLE, "warnung", "Preisdatei abgewiesen: %s" % e, jetzt)
        return dict(ergebnis="abgewiesen", hinweis=str(e), neue_staende=[], datei_version_id=cur.lastrowid)
    neue = []
    with con:
        cur = con.execute(
            "INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis) "
            "VALUES (?,?,?,?,?,?,?,?)", (QUELLE, pfad, gelesen.sha256, gelesen.groesse, gelesen.mtime, jetzt, jetzt, "ok"))
        dv_id = cur.lastrowid
        aufbau = []
        app_version = last_sync = None
        for z in zeilen:
            if z.leer:
                roh_id = None
                if z.roh:
                    roh_id, _ = speichere_roh(con, "preiszeile", "", "", 0, z.roh, jetzt)
                aufbau.append([roh_id, z.eol])
                continue
            dl = z.download_time if z.download_time is not None else 0
            roh_id, _ = speichere_roh(con, "preiszeile", z.tag, z.markt, dl, z.roh, jetzt)
            aufbau.append([roh_id, z.eol])
            if z.tag == "APP_INFO":
                app_version, last_sync = z.app_version, z.download_time
                continue
            stand_id = _nimm_stand_auf(con, konfig, z, roh_id, dv_id, jetzt)
            if stand_id is not None:
                neue.append(stand_id)
        tags = sorted({z.tag for z in zeilen if not z.leer})
        hinweis = "%d Zeilen, %d neue Staende" % (len([z for z in zeilen if not z.leer]), len(neue))
        con.execute("UPDATE datei_version SET aufbau=?, app_version=?, last_sync=?, hinweis=? WHERE id=?",
                    (json.dumps({"zeilen": aufbau, "tags": tags}), app_version, last_sync, hinweis, dv_id))
        alt_version = dbm.meta_lies(con, "tsm_app_version")
        if app_version and alt_version and alt_version != app_version:
            dbm.melde(con, QUELLE, "warnung", "Die TSM-App meldet eine neue Version: %s (vorher %s). Format im Auge behalten." % (app_version, alt_version), jetzt)
        if app_version:
            dbm.meta_setze(con, "tsm_app_version", app_version)
    return dict(ergebnis="ok", hinweis=hinweis, neue_staende=neue, datei_version_id=dv_id)


def sichere_notfall(con, konfig, gelesen, jetzt=None, pfad=None):
    """Sichert eine abgewiesene Fassung als Ganzes, wenn sie lange unveraendert bleibt (z. B. nach einer Formataenderung)."""
    jetzt = jetzt or dbm.jetzt()
    pfad = str(pfad or konfig.preisdatei)
    with con:
        roh_id, neu = speichere_roh(con, "datei", "AppData.lua", "", gelesen.mtime, gelesen.daten, jetzt)
        con.execute("UPDATE datei_version SET ergebnis='abgewiesen, roh gesichert', aufbau=? WHERE pfad=? AND sha256=?",
                    (json.dumps({"ganz": roh_id}), pfad, gelesen.sha256))
        if neu:
            dbm.melde(con, QUELLE, "fehler", "Die Preisdatei wird seit laengerem abgewiesen. Die ganze Datei ist als Rohtext gesichert (roh.id %d)." % roh_id, jetzt)
    return roh_id


def werte_neu_aus(con, konfig, stand_id, erzwingen=False, jetzt=None):
    """Wertet einen gespeicherten Stand erneut aus dem Rohtext aus (z. B. nach einer Korrektur am Parser)."""
    jetzt = jetzt or dbm.jetzt()
    s = con.execute("SELECT * FROM stand WHERE id=?", (stand_id,)).fetchone()
    if s is None:
        raise KeyError("stand %s gibt es nicht" % stand_id)
    zeile = lies_zeile(rohtext(con, s["roh_id"]))
    spez = TAGS.get(zeile.tag)
    reihen, unlesbar, doppelt = lies_reihen(zeile)
    vorgaenger = con.execute(
        "SELECT id, download_time, zeilen, ausgewertet FROM stand WHERE tag=? AND markt=? AND download_time<? AND abweichend=0 "
        "ORDER BY download_time DESC, id DESC LIMIT 1", (s["tag"], s["markt"], s["download_time"])).fetchone()
    grund, hinweise = pruefe(con, konfig, zeile, reihen, unlesbar, vorgaenger, s["abweichend"])
    if grund and erzwingen and spez and zeile.felder == spez["felder"]:
        hinweise.append("von Hand ausgewertet trotz: " + grund)
        grund = None
    with con:
        if grund:
            pruefung = "nicht ausgewertet: " + grund
            if spez and spez.get("tabelle"):
                con.execute("DELETE FROM %s WHERE stand_id=?" % spez["tabelle"], (stand_id,))
            con.execute("UPDATE stand SET pruefung=?, ausgewertet=0, zeilen=?, unlesbar=? WHERE id=?", (pruefung, len(reihen), unlesbar, stand_id))
        else:
            pruefung = "ok" + ("; Hinweis: " + "; ".join(hinweise) if hinweise else "")
            _schreibe_werte(con, stand_id, spez, reihen)
            con.execute("UPDATE stand SET pruefung=?, ausgewertet=?, zeilen=?, unlesbar=? WHERE id=?",
                        (pruefung, AUSWERTUNG_VERSION, len(reihen), unlesbar, stand_id))
    return pruefung
