"""TSM-SavedVariables (TradeSkillMaster.lua): Buchhaltung, Gold, Bestaende, Itemtabelle. Plan 6.2 und 6.3.

Die Datei gehoert dem Spiel. Hier wird nur gelesen.

Wiedererkennen der Zeilen: In der Datei stehen gleiche Buchungen aus etwa fuenf Minuten als eine Zeile; Menge bzw.
Betrag sind dort zusammengezaehlt. Der Schluessel einer Zeile
ist deshalb alles ausser der Menge bzw. dem Betrag. Aendert sich nur die Menge, wird die Zeile aktualisiert.
Verschwindet eine Zeile aus der Datei, bleibt sie in der Datenbank und bekommt fehlt_seit.
"""

import hashlib
import json
import re
import time

from ..daten import db as dbm
from . import itemcache, lua_tabelle
from .preisdatei import item_nummern, speichere_roh

QUELLE = "tsm"

KOPF_HANDEL = "itemString,stackSize,quantity,price,otherPlayer,player,time,source"
KOPF_ENDE = "itemString,stackSize,quantity,player,time"
KOPF_GELD = "type,amount,otherPlayer,player,time"

# Liste -> (Kopfzeile, Tabelle, Art)
LISTEN = {
    "csvSales": (KOPF_HANDEL, "buchung", "verkauf"),
    "csvBuys": (KOPF_HANDEL, "buchung", "kauf"),
    "csvExpired": (KOPF_ENDE, "auktion_ende", "abgelaufen"),
    "csvCancelled": (KOPF_ENDE, "auktion_ende", "abgebrochen"),
    "csvIncome": (KOPF_GELD, "geldbewegung", "einnahme"),
    "csvExpense": (KOPF_GELD, "geldbewegung", "ausgabe"),
}

# Tabelle -> (Schluesselspalten in der Reihenfolge der Tabelle, Mengenspalte)
TABELLEN = {
    "buchung": (["item", "stack_size", "price", "other_player", "player", "time", "source"], "quantity"),
    "auktion_ende": (["item", "stack_size", "player", "time"], "quantity"),
    "geldbewegung": (["typ", "other_player", "player", "time"], "amount"),
}

RE_REALM_LISTE = re.compile(r"^r@(.+)@internalData@(csv[A-Za-z]+)$")
RE_FRAKTION = re.compile(r"^s@(.+) - ([^@-]+) - ([^@]+)@internalData@([A-Za-z]+)$")
RE_CHARAKTER = re.compile(r"^c@(.+) - ([^@]+)@internalData@([A-Za-z]+)$")
ORTE = {"bagQuantity": "tasche", "bankQuantity": "bank", "reagentBankQuantity": "bank", "mailQuantity": "post", "auctionQuantity": "auktion"}


class Abgewiesen(Exception):
    pass


def _zeile_zu_schluessel(tabelle, felder):
    """Macht aus den Feldern einer CSV-Zeile (Schluessel-Tupel, Menge). Loest ValueError aus, wenn etwas nicht passt."""
    if tabelle == "buchung":
        item, stack, menge, preis, anderer, spieler, zeit, quelle = felder
        return (item, int(stack), int(preis), anderer, spieler, int(zeit), quelle), int(menge)
    if tabelle == "auktion_ende":
        item, stack, menge, spieler, zeit = felder
        return (item, int(stack), spieler, int(zeit)), int(menge)
    typ, betrag, anderer, spieler, zeit = felder
    return (typ, anderer, spieler, int(zeit)), int(betrag)


def lies_liste(text, kopf, tabelle):
    """Liest eine CSV-Liste von TSM. Gibt (zeilen, unlesbar) zurueck; zeilen ist eine Liste (schluessel, doppel, menge)."""
    zeilen_text = text.split("\n")
    if zeilen_text[0].strip() != kopf:
        raise Abgewiesen("Kopfzeile unerwartet: %r" % zeilen_text[0][:120])
    n_felder = kopf.count(",") + 1
    zaehler = {}
    zeilen = []
    unlesbar = 0
    for z in zeilen_text[1:]:
        if not z.strip():
            continue
        felder = z.split(",")
        try:
            if len(felder) != n_felder:
                raise ValueError
            schluessel, menge = _zeile_zu_schluessel(tabelle, felder)
        except ValueError:
            unlesbar += 1
            continue
        doppel = zaehler.get(schluessel, 0)
        zaehler[schluessel] = doppel + 1
        zeilen.append((schluessel, doppel, menge))
    return zeilen, unlesbar


def _gleiche_ab(con, tabelle, realm, art, zeilen, jetzt):
    """Gleicht die Zeilen einer Liste mit der Datenbank ab. Gibt (neu, geaendert, fehlend, wieder_da) zurueck."""
    spalten, mengenspalte = TABELLEN[tabelle]
    vorhanden = {}
    for z in con.execute("SELECT id, %s, doppel, %s AS menge, fehlt_seit FROM %s WHERE realm=? AND art=? AND quelle='tsm'"
                         % (", ".join(spalten), mengenspalte, tabelle), (realm, art)):
        vorhanden[(tuple(z[s] for s in spalten), z["doppel"])] = (z["id"], z["menge"], z["fehlt_seit"])
    neu = geaendert = wieder_da = 0
    gesehen = set()
    einfuegen = []
    for schluessel, doppel, menge in zeilen:
        k = (schluessel, doppel)
        gesehen.add(k)
        alt = vorhanden.get(k)
        if alt is None:
            einfuegen.append((realm, art) + schluessel + (doppel, menge, jetzt))
            neu += 1
            continue
        zeile_id, alt_menge, fehlt_seit = alt
        if alt_menge != menge:
            con.execute("UPDATE %s SET %s=?, geaendert=? WHERE id=?" % (tabelle, mengenspalte), (menge, jetzt, zeile_id))
            con.execute("INSERT INTO buchung_aenderung (tabelle, zeile_id, zeit, alt, neu) VALUES (?,?,?,?,?)",
                        (tabelle, zeile_id, jetzt, alt_menge, menge))
            geaendert += 1
        if fehlt_seit is not None:
            con.execute("UPDATE %s SET fehlt_seit=NULL WHERE id=?" % tabelle, (zeile_id,))
            wieder_da += 1
    if einfuegen:
        con.executemany(
            "INSERT INTO %s (realm, art, %s, doppel, %s, bekannt_seit) VALUES (%s)"
            % (tabelle, ", ".join(spalten), mengenspalte, ",".join("?" * (len(spalten) + 5))), einfuegen)
    fehlend = [v[0] for k, v in vorhanden.items() if k not in gesehen and v[2] is None]
    if fehlend:
        con.executemany("UPDATE %s SET fehlt_seit=? WHERE id=?" % tabelle, [(jetzt, i) for i in fehlend])
    return neu, geaendert, len(fehlend), wieder_da


def _roh_einmal_am_tag(con, tag, markt, text, jetzt, immer=False):
    """Sichert den Rohtext einer Liste: die erste Fassung jedes Tages, und immer, wenn die Auswertung scheitert."""
    heute = time.strftime("%Y-%m-%d", time.localtime(jetzt))
    merk = "tsm_roh_tag:%s:%s" % (markt, tag)
    if not immer and dbm.meta_lies(con, merk) == heute:
        return
    speichere_roh(con, "liste", tag, markt, 0, lua_tabelle.als_bytes(text), jetzt)
    dbm.meta_setze(con, merk, heute)


def _buchhaltung(con, db_tsm, jetzt, bericht):
    for schluessel in sorted(k for k in db_tsm if isinstance(k, str)):
        m = RE_REALM_LISTE.match(schluessel)
        if not m or m.group(2) not in LISTEN:
            continue
        realm, liste = m.groups()
        text = db_tsm[schluessel]
        if not isinstance(text, str):
            continue
        kopf, tabelle, art = LISTEN[liste]
        sha = hashlib.sha256(lua_tabelle.als_bytes(text)).hexdigest()
        merk = "tsm_liste_sha:%s:%s" % (realm, liste)
        if dbm.meta_lies(con, merk) == sha:
            continue                      # unveraendert seit dem letzten Einlesen
        try:
            zeilen, unlesbar = lies_liste(text, kopf, tabelle)
        except Abgewiesen as e:
            _roh_einmal_am_tag(con, liste, realm, text, jetzt, immer=True)
            dbm.melde(con, QUELLE, "fehler", "Liste %s (%s) nicht ausgewertet: %s. Der Rohtext ist gesichert." % (liste, realm, e), jetzt)
            bericht["fehler"] += 1
            dbm.meta_setze(con, merk, sha)
            continue
        _roh_einmal_am_tag(con, liste, realm, text, jetzt, immer=bool(unlesbar))
        neu, geaendert, fehlend, wieder_da = _gleiche_ab(con, tabelle, realm, art, zeilen, jetzt)
        dbm.meta_setze(con, merk, sha)
        bericht["neu"] += neu
        bericht["geaendert"] += geaendert
        bericht["fehlend"] += fehlend
        if unlesbar:
            dbm.melde(con, QUELLE, "warnung", "Liste %s (%s): %d Zeilen unlesbar. Der Rohtext ist gesichert." % (liste, realm, unlesbar), jetzt)
        if fehlend:
            dbm.melde(con, QUELLE, "hinweis", "Liste %s (%s): %d Zeilen stehen nicht mehr in der TSM-Datei; sie bleiben hier erhalten." % (liste, realm, fehlend), jetzt)


def _gold(con, db_tsm, mtime, jetzt, bericht):
    je_char = {}
    for schluessel, wert in db_tsm.items():
        m = RE_FRAKTION.match(schluessel) if isinstance(schluessel, str) else None
        if m:
            name, _fraktion, realm, feld = m.groups()
            je_char.setdefault("%s-%s" % (name, realm), {})[feld] = wert
    for charakter, felder in sorted(je_char.items()):
        log = felder.get("goldLog")
        if isinstance(log, str) and log:
            sha = hashlib.sha256(lua_tabelle.als_bytes(log)).hexdigest()
            merk = "tsm_goldlog_sha:%s" % charakter
            if dbm.meta_lies(con, merk) != sha:
                zeilen = log.split("\n")
                if zeilen[0].strip() != "minute,copper":
                    _roh_einmal_am_tag(con, "goldLog", charakter, log, jetzt, immer=True)
                    dbm.melde(con, QUELLE, "fehler", "goldLog von %s nicht ausgewertet: Kopfzeile %r" % (charakter, zeilen[0][:60]), jetzt)
                    bericht["fehler"] += 1
                else:
                    _roh_einmal_am_tag(con, "goldLog", charakter, log, jetzt)
                    werte = []
                    for z in zeilen[1:]:
                        teile = z.split(",")
                        if len(teile) == 2 and teile[0].isdigit() and teile[1].lstrip("-").isdigit():
                            werte.append((charakter, int(teile[0]), int(teile[1]), jetzt))
                    con.executemany(
                        "INSERT INTO gold_verlauf (charakter, minute, kupfer, bekannt_seit) VALUES (?,?,?,?) "
                        "ON CONFLICT(charakter, minute) DO UPDATE SET kupfer=excluded.kupfer, bekannt_seit=excluded.bekannt_seit "
                        "WHERE kupfer<>excluded.kupfer", werte)
                dbm.meta_setze(con, merk, sha)
        geld = felder.get("money")
        if isinstance(geld, int):
            zeit = felder.get("goldLogLastUpdate")
            zeit = int(zeit) if isinstance(zeit, (int, float)) and zeit > 0 else mtime
            setze_gold_stand(con, QUELLE, charakter, zeit, geld, jetzt)
    return je_char


def setze_gold_stand(con, quelle, charakter, zeit, kupfer, jetzt):
    """Traegt einen genauen Goldstand ein, wenn er sich gegenueber dem letzten Eintrag geaendert hat."""
    letzter = con.execute("SELECT kupfer, zeit FROM gold_stand WHERE quelle=? AND charakter=? ORDER BY zeit DESC LIMIT 1",
                          (quelle, charakter)).fetchone()
    if letzter is not None and letzter["kupfer"] == kupfer:
        return False
    if letzter is not None and zeit <= letzter["zeit"]:
        zeit = letzter["zeit"] + 1
    con.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES (?,?,?,?,?)",
                (quelle, charakter, zeit, kupfer, jetzt))
    return True


def speichere_aufnahme(con, quelle, charakter, zeilen, dv_id, mtime, jetzt):
    """Legt eine Bestandsaufnahme an, wenn sich der Inhalt gegenueber der letzten Aufnahme geaendert hat.

    zeilen: Liste von dicts mit ort, platz, item_id, item, menge, gebunden, qualitaet, link, ablauf, auktion_id.
    """
    spalten = ["ort", "platz", "item_id", "item", "menge", "gebunden", "qualitaet", "link", "ablauf", "auktion_id"]
    inhalt = [[z.get(s) for s in spalten] for z in zeilen]
    sha = hashlib.sha256(json.dumps(inhalt, ensure_ascii=False, separators=(",", ":")).encode("utf8", "surrogateescape")).hexdigest()
    letzte = con.execute("SELECT sha256 FROM bestand_aufnahme WHERE quelle=? AND charakter=? ORDER BY id DESC LIMIT 1",
                         (quelle, charakter)).fetchone()
    if letzte is not None and letzte["sha256"] == sha:
        return None
    cur = con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_version_id, datei_mtime, bekannt_seit, plaetze) "
                      "VALUES (?,?,?,?,?,?,?)", (quelle, charakter, sha, dv_id, mtime, jetzt, len(inhalt)))
    aufnahme_id = cur.lastrowid
    con.executemany("INSERT INTO bestand (aufnahme_id, lfd, %s) VALUES (?,?,%s)" % (", ".join(spalten), ",".join("?" * len(spalten))),
                    [(aufnahme_id, i) + tuple(z) for i, z in enumerate(inhalt)])
    return aufnahme_id


def _bestand(con, je_char, dv_id, mtime, jetzt, bericht):
    for charakter, felder in sorted(je_char.items()):
        if not any(f in felder for f in ORTE):
            continue
        zeilen = []
        for feld, ort in ORTE.items():
            mengen = felder.get(feld)
            if not isinstance(mengen, dict):
                continue
            for item, menge in sorted(mengen.items(), key=lambda kv: str(kv[0])):
                if not isinstance(item, str) or not isinstance(menge, (int, float)):
                    continue
                m = re.match(r"^i:(\d+)", item)
                zeilen.append(dict(ort=ort, platz=None, item_id=int(m.group(1)) if m else None, item=item, menge=int(menge)))
        if speichere_aufnahme(con, QUELLE, charakter, zeilen, dv_id, mtime, jetzt) is not None:
            bericht["aufnahmen"] += 1


def _auktionspreise(con, db_tsm, jetzt):
    for schluessel, wert in db_tsm.items():
        m = RE_CHARAKTER.match(schluessel) if isinstance(schluessel, str) else None
        if m and m.group(3) == "auctionPrices" and isinstance(wert, dict) and wert:
            charakter = "%s-%s" % (m.group(1), m.group(2))
            text = json.dumps(wert, ensure_ascii=False, sort_keys=True, default=str)
            sha = hashlib.sha256(text.encode("utf8", "surrogateescape")).hexdigest()
            merk = "tsm_auctionprices_sha:%s" % charakter
            if dbm.meta_lies(con, merk) != sha:
                speichere_roh(con, "liste", "auctionPrices", charakter, 0, text.encode("utf8", "surrogateescape"), jetzt)
                dbm.meta_setze(con, merk, sha)


def _zahl(x):
    if isinstance(x, bool):
        return int(x)
    if isinstance(x, (int, float)):
        return int(x)
    return None


def _itemtabelle(con, globale, db_tsm, jetzt, bericht):
    info = globale.get("TSMItemInfoDB")
    haendler = db_tsm.get("g@ @internalData@vendorItems")
    haendler = haendler if isinstance(haendler, dict) else {}
    daten = info.get("data") if isinstance(info, dict) else None
    version = info.get("versionStr") if isinstance(info, dict) else None
    sha_cache = hashlib.sha256(daten.encode("ascii", "replace")).hexdigest() if isinstance(daten, str) else ""
    sha_haendler = hashlib.sha256(json.dumps(haendler, sort_keys=True, default=str).encode()).hexdigest()
    if dbm.meta_lies(con, "tsm_itemcache_sha") == sha_cache and dbm.meta_lies(con, "tsm_vendor_sha") == sha_haendler:
        return
    zeilen = []
    if isinstance(daten, str) and daten:
        try:
            zeilen = itemcache.entpacke(daten)
        except itemcache.CacheFehler as e:
            dbm.melde(con, QUELLE, "fehler", "Itemtabelle nicht aktualisiert: %s" % e, jetzt)
            bericht["fehler"] += 1
            zeilen = None
    if zeilen is None:
        dbm.meta_setze(con, "tsm_itemcache_sha", sha_cache)
        return
    alt_version = dbm.meta_lies(con, "tsm_itemcache_version")
    if version and alt_version and alt_version != version:
        dbm.melde(con, QUELLE, "warnung", "Der Item-Cache von TSM hat eine neue Kennung: %s (vorher %s). Neuer Client-Build?" % (version, alt_version), jetzt)
    schluessel = [z["itemString"] for z in zeilen] + [k for k in haendler if isinstance(k, str)]
    karte = item_nummern(con, schluessel)
    spalten = ["name", "item_level", "min_level", "max_stack", "vendor_sell", "inv_slot", "texture", "class_id",
               "sub_class_id", "quality", "is_bop", "is_crafting_reagent", "expansion_id", "crafted_quality"]
    felder = ["name", "itemLevel", "minLevel", "maxStack", "vendorSell", "invSlotId", "texture", "classId",
              "subClassId", "quality", "isBOP", "isCraftingReagent", "expansionId", "craftedQuality"]
    vorhanden = {z["item_nr"]: tuple(z[s] for s in spalten) + (z["vendor_buy"],)
                 for z in con.execute("SELECT item_nr, vendor_buy, %s FROM item" % ", ".join(spalten))}
    neu = geaendert = 0
    da = []
    for z in zeilen:
        nr = karte[z["itemString"]]
        werte = tuple((z[f] if f == "name" else _zahl(z[f])) for f in felder)
        da.append((jetzt, nr))
        alt = vorhanden.get(nr)
        if alt is None:
            con.execute("INSERT INTO item (item_nr, %s, cache_version, erste_sichtung, letzte_sichtung) VALUES (?,%s,?,?,?)"
                        % (", ".join(spalten), ",".join("?" * len(spalten))), (nr,) + werte + (version, jetzt, jetzt))
            vorhanden[nr] = werte + (None,)
            neu += 1
        elif alt[:-1] != werte:
            con.execute("UPDATE item SET %s, cache_version=?, geaendert=? WHERE item_nr=?" % ", ".join(s + "=?" for s in spalten),
                        werte + (version, jetzt, nr))
            vorhanden[nr] = werte + (alt[-1],)
            geaendert += 1
    con.executemany("UPDATE item SET letzte_sichtung=? WHERE item_nr=?", da)
    for k, preis in haendler.items():
        if not isinstance(k, str) or not isinstance(preis, (int, float)):
            continue
        nr = karte[k]
        alt = vorhanden.get(nr)
        if alt is None:
            con.execute("INSERT INTO item (item_nr, vendor_buy, erste_sichtung, letzte_sichtung) VALUES (?,?,?,?)", (nr, int(preis), jetzt, jetzt))
            vorhanden[nr] = (None,) * len(spalten) + (int(preis),)
        elif alt[-1] != int(preis):
            con.execute("UPDATE item SET vendor_buy=?, geaendert=? WHERE item_nr=?", (int(preis), jetzt, nr))
    dbm.meta_setze(con, "tsm_itemcache_sha", sha_cache)
    dbm.meta_setze(con, "tsm_vendor_sha", sha_haendler)
    if version:
        dbm.meta_setze(con, "tsm_itemcache_version", version)
        if not con.execute("SELECT 1 FROM client_build WHERE quelle='tsm' AND build=?", (str(version),)).fetchone():
            con.execute("INSERT INTO client_build (quelle, build, erstmals) VALUES ('tsm',?,?)", (str(version), jetzt))   # Verlauf; die Warnung steht oben
    bericht["items_neu"] += neu
    bericht["items_geaendert"] += geaendert


def verarbeite(con, konfig, gelesen, jetzt=None, pfad=None):
    """Nimmt eine stabil gelesene Fassung von TradeSkillMaster.lua auf."""
    jetzt = jetzt or dbm.jetzt()
    pfad = str(pfad or konfig.tsm_sv)
    bekannt = con.execute("SELECT id, ergebnis, hinweis FROM datei_version WHERE pfad=? AND sha256=?", (pfad, gelesen.sha256)).fetchone()
    if bekannt is not None:
        with con:
            con.execute("UPDATE datei_version SET zuletzt_gesehen=? WHERE id=?", (jetzt, bekannt["id"]))
        return dict(ergebnis="bekannt" if bekannt["ergebnis"] == "ok" else bekannt["ergebnis"], hinweis=bekannt["hinweis"])
    grund = None
    try:
        globale = lua_tabelle.lies_datei_bytes(gelesen.daten)
        db_tsm = globale.get("TradeSkillMasterDB")
        if not isinstance(db_tsm, dict):
            grund = "Tabelle TradeSkillMasterDB fehlt"
    except lua_tabelle.LuaFehler as e:
        grund = "Datei nicht lesbar: %s" % e
    if grund:
        with con:
            con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis, hinweis) "
                        "VALUES (?,?,?,?,?,?,?,?,?)", (QUELLE, pfad, gelesen.sha256, gelesen.groesse, gelesen.mtime, jetzt, jetzt, "abgewiesen", grund))
            dbm.melde(con, QUELLE, "warnung", "TradeSkillMaster.lua abgewiesen: %s" % grund, jetzt)
        return dict(ergebnis="abgewiesen", hinweis=grund)
    bericht = dict(neu=0, geaendert=0, fehlend=0, aufnahmen=0, items_neu=0, items_geaendert=0, fehler=0)
    with con:
        cur = con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis) "
                          "VALUES (?,?,?,?,?,?,?,?)", (QUELLE, pfad, gelesen.sha256, gelesen.groesse, gelesen.mtime, jetzt, jetzt, "ok"))
        dv_id = cur.lastrowid
        _buchhaltung(con, db_tsm, jetzt, bericht)
        je_char = _gold(con, db_tsm, gelesen.mtime, jetzt, bericht)
        _bestand(con, je_char, dv_id, gelesen.mtime, jetzt, bericht)
        _auktionspreise(con, db_tsm, jetzt)
        _itemtabelle(con, globale, db_tsm, jetzt, bericht)
        hinweis = ("Buchungen: %(neu)d neu, %(geaendert)d geaendert, %(fehlend)d fehlen; Bestand: %(aufnahmen)d Aufnahmen; "
                   "Items: %(items_neu)d neu, %(items_geaendert)d geaendert" % bericht)
        if bericht["fehler"]:
            hinweis += "; %d Teile nicht ausgewertet" % bericht["fehler"]
        con.execute("UPDATE datei_version SET hinweis=? WHERE id=?", (hinweis, dv_id))
    try:
        # Eigene Buchhaltung neu gegen TSM abgrenzen: was TSM jetzt abdeckt, verschwindet aus den gemeinsamen Tabellen.
        from . import eigen_buch
        with con:
            eigen_buch.baue(con, konfig, jetzt)
    except Exception as ex:
        with con:
            dbm.melde(con, QUELLE, "warnung", "Eigene Buchhaltung nach TSM nicht neu abgegrenzt: %s" % ex, jetzt)
    return dict(ergebnis="ok", hinweis=hinweis, bericht=bericht)


# ---------------------------------------------------------------------------
# Abfragen fuer Statusseite und Tests
# ---------------------------------------------------------------------------

def buchungssummen(con, realm=None):
    """Summen der Buchhaltung, wie TSM sie fuehrt: je Art und Quelle Zeilen, Stueck und Kupfer."""
    wo, p = ("WHERE realm=? AND fehlt_seit IS NULL", (realm,)) if realm else ("WHERE fehlt_seit IS NULL", ())
    aus = {}
    for z in con.execute("SELECT art, source, COUNT(*) n, SUM(quantity) stueck, SUM(price*quantity) kupfer FROM buchung %s GROUP BY art, source" % wo, p):
        aus[(z["art"], z["source"])] = dict(zeilen=z["n"], stueck=z["stueck"], kupfer=z["kupfer"])
    for z in con.execute("SELECT art, COUNT(*) n, SUM(quantity) stueck FROM auktion_ende %s GROUP BY art" % wo, p):
        aus[(z["art"], "Auction")] = dict(zeilen=z["n"], stueck=z["stueck"], kupfer=None)
    return aus
