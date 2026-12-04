"""Angelsitzungen aus FishFry.lua (FishFryDB.forever.sessions) und FishFrys Zaehler ueber alle Faenge (FishFryDB.journal).

Die Datei gehoert dem Spiel. Hier wird nur gelesen.

Was FishFry liefert und was nicht (gesichtet am 29.11.2026, Sitzungsschema 5):
  - Eine Sitzung gibt es nur, wenn sie in FishFry gestartet wurde (startReason 'manual'). Faenge ausserhalb einer Sitzung stehen
    nur im Gesamtzaehler je Item. Die Runden hier sind deshalb eine Quelle unter mehreren und nie die einzige Grundlage: Das
    Aktivitaetsjournal soll ohne gestartete Sitzung auskommen.
  - Je Sitzung: Charakter, Zone, Beginn, Ende, letzte Aktivitaet, aktive Angelsekunden, Auswuerfe, Auswuerfe mit Fang, Stueckzahl,
    und je Item Menge, erste und letzte Sichtung und der Itemlink (mit Variante). Einzelne Faenge mit Zeitstempel gibt es nicht.
  - Schwarm oder offenes Wasser steht nicht in der Datei.

Die Tabellen runde und runde_item sind so angelegt, dass spaetere Quellen (das Journal im Addon RobsHandel) dieselben Runden
beschreiben koennen: Jede Zeile traegt ihre Quelle und deren stabile Kennung; ueberlappende Runden desselben Charakters aus zwei
Quellen werden ueber gehoert_zu zu einer zusammengefuehrt und zaehlen einmal.
"""

import re

from ..daten import db as dbm
from . import lua_tabelle

QUELLE = "fishfry"
RE_LINK = re.compile(r"\|Hitem:([0-9:\-]+)\|h")


def schluessel(link, item_id):
    """Item-Schluessel in der Schreibweise des Projekts: 'i:123', mit Zufallsverzauberung 'i:123::1:12751' (wie TSM)."""
    m = RE_LINK.search(link or "")
    if m:
        f = m.group(1).split(":")
        if f[0].isdigit():
            n = int(f[12]) if len(f) > 12 and f[12].isdigit() else 0
            bonus = [x for x in f[13:13 + n] if x.isdigit()]
            if n and len(bonus) == n:
                return "i:%s::%d:%s" % (f[0], n, ":".join(bonus))
            return "i:%s" % f[0]
    return "i:%d" % item_id if isinstance(item_id, int) else None


def _zahl(x):
    return int(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def lies(globale):
    """Gibt (runden, gesamt) zurueck oder None, wenn der erwartete Aufbau fehlt.

    runden: dicts mit quell_id, charakter, zone, unterzone, beginn, ende, letzte, aktiv_s, auswuerfe, faenge, stueck, beendet_durch,
    start_durch, items [(schluessel, menge, beobachtungen, erste, letzte)]. gesamt: dicts je Item aus dem Gesamtzaehler.
    """
    wurzel = globale.get("FishFryDB")
    if not isinstance(wurzel, dict):
        return None
    sitzungen = ((wurzel.get("forever") or {}).get("sessions") or {}) if isinstance(wurzel.get("forever"), dict) else {}
    je_char = sitzungen.get("characters")
    if not isinstance(je_char, dict):
        return None
    runden = []
    for char_key, c in je_char.items():
        if not isinstance(c, dict) or not isinstance(c.get("byID"), dict):
            continue
        for sid, s in c["byID"].items():
            if not isinstance(s, dict) or _zahl(s.get("started") or s.get("created")) is None:
                continue
            items = []
            for i in (s.get("items") or {}).values():
                if not isinstance(i, dict) or _zahl(i.get("quantity")) is None:
                    continue
                k = schluessel(i.get("link"), _zahl(i.get("itemID")))
                if k:
                    items.append((k, _zahl(i["quantity"]), _zahl(i.get("observations")), _zahl(i.get("firstSeen")), _zahl(i.get("lastSeen"))))
            runden.append(dict(quell_id="%s:%s" % (char_key, s.get("id", sid)), charakter=str(s.get("characterName") or c.get("characterName") or char_key),
                               zone=s.get("zone"), unterzone=s.get("subZone"), beginn=_zahl(s.get("started") or s.get("created")), ende=_zahl(s.get("ended")),
                               letzte=_zahl(s.get("lastActivity")), aktiv_s=_zahl(s.get("activeFishingSeconds")), auswuerfe=_zahl(s.get("casts")),
                               faenge=_zahl(s.get("caughtCasts")), stueck=_zahl(s.get("caughtQuantity")), beendet_durch=s.get("endReason"),
                               start_durch=s.get("startReason"), items=sorted(items)))
    gesamt = []
    journal = wurzel.get("journal") if isinstance(wurzel.get("journal"), dict) else {}
    for item_id, h in (journal.get("fishingHistory") or {}).items():
        if isinstance(item_id, int) and isinstance(h, dict) and _zahl(h.get("caught")) is not None:
            gesamt.append(dict(item="i:%d" % item_id, gefangen=_zahl(h["caught"]), geoeffnet=_zahl(h.get("opened")) or 0, erster=_zahl(h.get("firstCaught")),
                               letzter=_zahl(h.get("lastCaught")), zone=h.get("lastZone"), unterzone=h.get("lastSubZone")))
    return runden, gesamt, dict(faenge=_zahl(journal.get("totalCatches")), sekunden=_zahl(journal.get("totalFishingSeconds")))


def verarbeite(con, konfig, gelesen, jetzt=None, pfad=None):
    jetzt = jetzt or dbm.jetzt()
    pfad = str(pfad or konfig.fishfry_sv)
    bekannt = con.execute("SELECT id, ergebnis, hinweis FROM datei_version WHERE pfad=? AND sha256=?", (pfad, gelesen.sha256)).fetchone()
    if bekannt is not None:
        with con:
            con.execute("UPDATE datei_version SET zuletzt_gesehen=? WHERE id=?", (jetzt, bekannt["id"]))
        return dict(ergebnis="bekannt" if bekannt["ergebnis"] == "ok" else bekannt["ergebnis"], hinweis=bekannt["hinweis"])
    grund, e = None, None
    try:
        e = lies(lua_tabelle.lies_datei_bytes(gelesen.daten))
        if e is None:
            grund = "FishFryDB.forever.sessions.characters fehlt"
    except lua_tabelle.LuaFehler as ex:
        grund = "Datei nicht lesbar: %s" % ex
    with con:
        cur = con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis, hinweis) VALUES (?,?,?,?,?,?,?,?,?)",
                          (QUELLE, pfad, gelesen.sha256, gelesen.groesse, gelesen.mtime, jetzt, jetzt, "abgewiesen" if grund else "ok", grund))
        if grund:
            dbm.melde(con, QUELLE, "warnung", "FishFry.lua abgewiesen: %s" % grund, jetzt)
            return dict(ergebnis="abgewiesen", hinweis=grund)
        runden, gesamt, summen = e
        neu = geaendert = 0
        for r in runden:
            kopf = ("angeln", r["charakter"], r["zone"], r["unterzone"], r["beginn"], r["ende"], r["letzte"], r["aktiv_s"], r["auswuerfe"], r["faenge"], r["stueck"],
                    r["beendet_durch"], r["start_durch"])
            alt = con.execute("SELECT id, art, charakter, zone, unterzone, beginn, ende, letzte_aktivitaet, aktiv_s, auswuerfe, faenge, stueck, beendet_durch, start_durch "
                              "FROM runde WHERE quelle=? AND quell_id=?", (QUELLE, r["quell_id"])).fetchone()
            if alt is None:
                rid = con.execute("INSERT INTO runde (quelle, quell_id, art, charakter, zone, unterzone, beginn, ende, letzte_aktivitaet, aktiv_s, auswuerfe, faenge, stueck, "
                                  "beendet_durch, start_durch, bekannt_seit) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (QUELLE, r["quell_id"]) + kopf + (jetzt,)).lastrowid
                neu += 1
            else:
                rid = alt["id"]
                alt_items = sorted(tuple(z) for z in con.execute("SELECT item, menge, beobachtungen, erste, letzte FROM runde_item WHERE runde_id=? AND herkunft='angeln'", (rid,)))
                if tuple(alt)[1:] == kopf and alt_items == r["items"]:
                    continue
                con.execute("UPDATE runde SET art=?, charakter=?, zone=?, unterzone=?, beginn=?, ende=?, letzte_aktivitaet=?, aktiv_s=?, auswuerfe=?, faenge=?, stueck=?, "
                            "beendet_durch=?, start_durch=?, geaendert=? WHERE id=?", kopf + (jetzt, rid))
                con.execute("DELETE FROM runde_item WHERE runde_id=? AND herkunft='angeln'", (rid,))
                geaendert += 1
            con.executemany("INSERT INTO runde_item (runde_id, item, herkunft, menge, beobachtungen, erste, letzte) VALUES (?,?,'angeln',?,?,?,?)",
                            [(rid, i[0], i[1], i[2], i[3], i[4]) for i in r["items"]])
        for g in gesamt:
            con.execute("INSERT INTO fang_gesamt (quelle, item, gefangen, geoeffnet, erster, letzter, zone, unterzone, bekannt_seit) VALUES (?,?,?,?,?,?,?,?,?) "
                        "ON CONFLICT(quelle, item) DO UPDATE SET geaendert=CASE WHEN gefangen<>excluded.gefangen OR geoeffnet<>excluded.geoeffnet THEN excluded.bekannt_seit ELSE geaendert END, "
                        "gefangen=excluded.gefangen, geoeffnet=excluded.geoeffnet, erster=excluded.erster, letzter=excluded.letzter, zone=excluded.zone, unterzone=excluded.unterzone",
                        (QUELLE, g["item"], g["gefangen"], g["geoeffnet"], g["erster"], g["letzter"], g["zone"], g["unterzone"], jetzt))
        if summen["faenge"] is not None:
            dbm.meta_setze(con, "fishfry_faenge_gesamt", summen["faenge"])
        if summen["sekunden"] is not None:
            dbm.meta_setze(con, "fishfry_sekunden_gesamt", summen["sekunden"])
        hinweis = "%d Sitzungen (%d neu, %d geaendert), Gesamtzaehler fuer %d Items" % (len(runden), neu, geaendert, len(gesamt))
        con.execute("UPDATE datei_version SET hinweis=? WHERE id=?", (hinweis, cur.lastrowid))
    if neu or geaendert:
        from ..auswertung import journal
        journal.baue_neu(con, jetzt)          # dieselbe Angelrunde aus FishFry und aus dem Journal zaehlt einmal
    return dict(ergebnis="ok", hinweis=hinweis)
