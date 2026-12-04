"""Raidkorb: je Raid ein Einkaufszettel (Review 2, zweiter Ausbau).

Jede Zeile nennt ein Item mit Sollmenge. Was davon im Lager liegt, ist fuer den Raid vorgesehen und wird weder verkauft noch
verarbeitet (lager.raid_bedarf). Fuer die Fehlmenge stehen vier Wege nebeneinander:

  kaufen       jetzt fertig am AH oder beim Haendler kaufen, ueber alle noetigen Preisstufen (lager.einkauf);
  herstellen   mit einem Rezept, das einer der Charaktere kann, aus freien Zutaten und Zukauf (chargen.plan);
               kann es keiner, steht das Rezept als Vorschau da;
  teilmenge    nur absichern, was laut geprueftem Orderbuch hoechstens zum Normalpreis zu haben ist;
  beobachten   bis zur Frist warten: wie viele Tage bleiben und wie der Preis heute zum Ueblichen steht.

Das Programm sagt nicht voraus, ob der Preis bis zur Frist faellt. Ein Raid-Einkauf ist Eigenbedarf: Er zaehlt nicht als Handel,
nicht als Fehlkauf und nicht als Gewinn. Was der Korb gekostet hat, laesst sich an den Kaeufen seit dem Anlegen ablesen;
eine "Ersparnis durch fruehen Kauf" bleibt offen, solange kein vorab festgelegter Vergleich dazu gemessen ist.

Seit dem Umbau auf Listen (P2) ist ein Raid ein Einkaufswagen (liste.art 'wagen', zweck 'raid'); die Nummer des Raids ist die der
Liste, soll heisst dort menge, verbrauch heisst verbraucht. Eine Zeile mit soll 0 wird ein Grabstein. Die Seite und ihre Adressen
(/raid, /raid_zeile, /raid_ende) bleiben, wie sie waren.
"""

import math
import time

from . import chargen, lager, listen, rechnen


def _frist_zeit(frist):
    """Ende des Fristtages als Zeit, oder None."""
    try:
        t = time.strptime(frist, "%Y-%m-%d")
        return int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 23, 59, 59, 0, 0, -1)))
    except (TypeError, ValueError):
        return None


def lege_an(con, name, frist, jetzt, vorlage=None):
    """Legt einen Raid an. frist: 'JJJJ-MM-TT' oder leer. vorlage: Nummer eines frueheren Raids, dessen Zeilen uebernommen werden
    (Sollmenge = dessen Verbrauch, wo einer eingetragen ist, sonst dessen Sollmenge)."""
    name = (name or "").strip()[:80]
    frist = (frist or "").strip()
    if not name:
        raise ValueError("Der Raid braucht einen Namen")
    if frist and _frist_zeit(frist) is None:
        raise ValueError("Die Frist bitte als JJJJ-MM-TT schreiben, zum Beispiel 2026-12-09")
    with con:
        nummer = listen.lege_liste_an(con, "wagen", name, jetzt, zweck="raid", frist=frist or None, quelle="raidkorb", _ohne_transaktion=True)
        if vorlage:
            for z in listen.zeilen(con, vorlage):
                listen._neue_zeile(con, nummer, z["item"], jetzt, dict(menge=z["verbraucht"] or z["menge"], fuellt=z["fuellt"]))
    return nummer


def _wagen(con, raid):
    return con.execute("SELECT * FROM liste WHERE id=? AND art='wagen' AND geloescht IS NULL", (raid,)).fetchone()


def setze_zeile(con, raid, item, soll, verbrauch=None, jetzt=None):
    """Legt eine Zeile an oder aendert sie. soll = 0 loescht sie (Grabstein). Eine neue Zeile zeigt auf die Vorratszeile desselben
    Items im ersten Profil (fuellt), wenn es eine gibt."""
    if _wagen(con, raid) is None:
        raise ValueError("Diesen Raid gibt es nicht")
    if not 0 <= soll <= 100000 or (verbrauch is not None and not 0 <= verbrauch <= 100000):
        raise ValueError("Mengen müssen zwischen 0 und 100000 liegen")
    jetzt = jetzt or int(time.time())
    z = listen.offene_zeile(con, raid, item)
    if soll == 0:
        if z is not None:
            listen.loesche_zeile(con, z["id"], jetzt)
        return
    felder = dict(menge=soll)
    if verbrauch is not None:
        felder["verbraucht"] = verbrauch
    if z is None:
        f = con.execute("SELECT z.id FROM liste_zeile z JOIN liste l ON l.id=z.liste_id WHERE l.art='vorrat' AND l.profil_id IS NOT NULL AND l.geloescht IS NULL "
                        "AND z.geloescht IS NULL AND z.item=? ORDER BY l.id LIMIT 1", (item,)).fetchone()
        if f:
            felder["fuellt"] = f[0]
    listen.setze_zeile(con, raid, item, jetzt, **felder)


def schliesse(con, raid, jetzt):
    """Schliesst einen Raid ab: Seine Mengen sind danach nicht mehr reserviert."""
    return _wagen(con, raid) is not None and listen.schliesse_liste(con, raid, jetzt)


def finde_item(con, text):
    """Sucht ein Item nach Schluessel ('i:13455') oder Namen. Gibt (schluessel, name) oder eine Liste von Namen bei mehreren Treffern zurueck."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Bitte einen Itemnamen eintragen")
    if text.startswith("i:") and text[2:].isdigit():
        z = con.execute("SELECT i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel=?", (text,)).fetchone()
        return text, (z[0] if z else text)
    genau = con.execute("SELECT s.schluessel, i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.name=? COLLATE NOCASE AND s.schluessel NOT LIKE '%::%'", (text,)).fetchall()
    if len(genau) == 1:
        return genau[0][0], genau[0][1]
    muster = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    treffer = con.execute("SELECT s.schluessel, i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.name LIKE ? ESCAPE '\\' AND s.schluessel NOT LIKE '%::%' "
                          "ORDER BY LENGTH(i.name) LIMIT 9", (muster,)).fetchall()
    if len(treffer) == 1:
        return treffer[0][0], treffer[0][1]
    if not treffer:
        raise ValueError("Kein Item mit diesem Namen gefunden (englischer Name, wie im Client)")
    raise ValueError("Mehrere Items passen: %s. Bitte genauer schreiben." % ", ".join(t[1] for t in treffer))


def _wege(con, konfig, markt, item, fehlt, jetzt, frist_zeit, frei):
    """Die vier Wege fuer eine Fehlmenge."""
    m = markt.zeile(item)
    scan = lager.neuester_scan(con, item, jetzt)
    kaufen = lager.einkauf(fehlt, m["HE"], scan["zeilen"] if scan else None, m["min"])
    kaufen["geprueft"] = scan["zeit"] if scan else None
    # Selbst herstellen: ein Rezept, das einer der Charaktere kann.
    herstellen = None
    r = con.execute("SELECT zauber, name, ausbeute FROM rezept WHERE produkt=? ORDER BY zauber LIMIT 1", (item,)).fetchone()
    if r is not None:
        mal = int(math.ceil(fehlt / r["ausbeute"]))
        p = chargen.plan(con, konfig, markt, r["zauber"], mal, jetzt, frei)
        herstellen = dict(zauber=r["zauber"], rezept=r["name"], herstellungen=mal, stueck=mal * r["ausbeute"], plan=p,
                          kupfer=(p["alternativ"] + p["zukauf"]) if not p["unbekannt"] else None, eigen=p["alternativ"], zukauf=p["zukauf"],
                          geschaetzt=p["geschaetzt"], unbekannt=p["unbekannt"])
    vorschau = None
    if herstellen is None:
        try:
            v = con.execute("SELECT zauber, beruf, name, ausbeute, fertigkeit FROM rezept_alle WHERE produkt=? ORDER BY zauber LIMIT 1", (item,)).fetchone()
        except Exception:
            v = None
        if v is not None:
            mal = int(math.ceil(fehlt / v["ausbeute"]))
            kosten, ok = 0, True
            for z in con.execute("SELECT item, menge FROM rezept_alle_zutat WHERE zauber=?", (v["zauber"],)):
                mz = markt.zeile(z["item"])
                k = lager.einkauf(mal * z["menge"], mz["HE"], None, mz["min"])
                ok = ok and k["rest"] == 0
                kosten += k["kupfer"]
            vorschau = dict(rezept=v["name"], beruf=v["beruf"], fertigkeit=v["fertigkeit"], herstellungen=mal, kupfer=kosten if ok else None)
    # Teilmenge: was das gepruefte Orderbuch hoechstens zum Normalpreis hergibt.
    teil = None
    if scan and m["N"]:
        stufen = [(p, n, e) for p, n, e in scan["zeilen"] if p <= m["N"]]
        t = lager.einkauf(fehlt, m["HE"] if m["HE"] and m["HE"] <= m["N"] else None, stufen, None)
        teil = dict(menge=t["menge"], kupfer=t["kupfer"], grenze=m["N"])
    beobachten = dict(tage=((frist_zeit - jetzt) / 86400) if frist_zeit else None, min=m["min"], normal=m["N"],
                      ueber_normal=((m["min"] / m["N"]) - 1) if m["min"] and m["N"] else None)
    # Der heute guenstigste Weg, der die ganze Fehlmenge deckt.
    moeglich = []
    if kaufen["rest"] == 0:
        moeglich.append((kaufen["kupfer"], "kaufen"))
    if herstellen and herstellen["kupfer"] is not None:
        moeglich.append((herstellen["kupfer"], "herstellen"))
    guenstig = min(moeglich) if moeglich else (None, None)
    return dict(kaufen=kaufen, herstellen=herstellen, vorschau=vorschau, teil=teil, beobachten=beobachten, guenstigster=guenstig[1], kosten=guenstig[0])


def stand(con, konfig, markt, jetzt, mit_erledigten=3):
    """Alle offenen Raids (und die juengsten erledigten) mit ihren Zeilen, gedeckten Mengen, Fehlmengen und Wegen.

    Vorhandene Stueck gehen an den Raid mit der frueheren Frist zuerst. Gibt eine Liste dicts zurueck.
    """
    gesamt = lager.bestand_je_item(con)
    frei = lager.freier_bestand(con, konfig)
    realm = konfig["markt"]["tsm_realm"]
    alle = "SELECT id, name, frist, angelegt, erledigt, zweck, besitzer FROM liste WHERE art='wagen' AND geloescht IS NULL AND erledigt IS %s"
    raids = [dict(z) for z in con.execute(alle % "NULL" + " ORDER BY COALESCE(frist, '9999'), id")]
    erledigt = [dict(z) for z in con.execute(alle % "NOT NULL" + " ORDER BY erledigt DESC LIMIT ?", (mit_erledigten,))]
    uebrig = {item: b["menge"] for item, b in gesamt.items()}
    kaeufe = listen.zuteilung(con, jetzt)
    for r in raids + erledigt:
        offen = r["erledigt"] is None
        r["frist_zeit"] = _frist_zeit(r["frist"])
        r["tage"] = ((r["frist_zeit"] - jetzt) / 86400) if r["frist_zeit"] else None
        r["zeilen"], r["kosten"], r["unbekannt"], r["geschaetzt"] = [], 0, [], False
        for z in listen.zeilen(con, r["id"]):
            z["soll"], z["verbrauch"] = z["menge"] or 0, z["verbraucht"] or 0
            m = markt.zeile(z["item"])
            da = gesamt.get(z["item"], {}).get("menge", 0)
            gedeckt = min(z["soll"], uebrig.get(z["item"], 0)) if offen else 0
            if offen:
                uebrig[z["item"]] = uebrig.get(z["item"], 0) - gedeckt
            fehlt = (z["soll"] - gedeckt) if offen else 0
            k = kaeufe.get(z["id"]) or {}
            e = dict(item=z["item"], name=m["name"], qualitaet=m["qualitaet"], soll=z["soll"], verbrauch=z["verbrauch"], vorhanden=da, gedeckt=gedeckt, fehlt=fehlt,
                     orte=gesamt.get(z["item"], {}).get("orte", {}), wege=None, zeile_id=z["id"], belegt=k.get("gekauft", 0), belege=k.get("belege", []),
                     zustand=k.get("zustand", "offen" if offen else None))
            # Was seit dem Anlegen fuer dieses Item ausgegeben wurde: Das ist messbar.
            k = con.execute("SELECT COALESCE(SUM(quantity),0), COALESCE(SUM(quantity*price),0) FROM buchung WHERE realm=? AND art='kauf' AND fehlt_seit IS NULL AND item=? AND time>=? AND time<=?",
                            (realm, z["item"], r["angelegt"], r["erledigt"] or jetzt)).fetchone()
            e["gekauft"], e["gekauft_kupfer"] = k[0], k[1]
            if fehlt:
                e["wege"] = _wege(con, konfig, markt, z["item"], fehlt, jetzt, r["frist_zeit"], frei)
                if e["wege"]["kosten"] is None:
                    r["unbekannt"].append(m["name"])
                else:
                    r["kosten"] += e["wege"]["kosten"]
                    weg = e["wege"][e["wege"]["guenstigster"]]
                    r["geschaetzt"] = r["geschaetzt"] or bool(weg.get("geschaetzt"))
            r["zeilen"].append(e)
        r["fehlend"] = sum(1 for e in r["zeilen"] if e["fehlt"])
        r["ausgegeben"] = sum(e["gekauft_kupfer"] for e in r["zeilen"])
    return raids + erledigt


def raidkasse(con, konfig, markt, jetzt):
    """Was die Fehlmengen aller offenen Raids heute kosten wuerden (guenstigster Weg). Dieses Gold ist kein Handelskapital.

    Gibt dict(kupfer, unbekannt[...], geschaetzt) zurueck.
    """
    try:
        offen = [r for r in stand(con, konfig, markt, jetzt, 0) if r["erledigt"] is None]
    except Exception:
        return dict(kupfer=0, unbekannt=[], geschaetzt=False, raids=0)
    return dict(kupfer=sum(r["kosten"] for r in offen), unbekannt=[n for r in offen for n in r["unbekannt"]], geschaetzt=any(r["geschaetzt"] for r in offen), raids=len(offen))


def vorschlaege(con, markt, anzahl=12):
    """Verbrauchsgueter aus dem eigenen Lager, die noch in keinem offenen Raid stehen: ein Anfang fuer den Zettel."""
    drin = set(listen.wagen_summe(con))
    aus = []
    for item, b in lager.bestand_je_item(con).items():
        nr = markt.nr.get(item)
        i = markt.item.get(nr)
        if item in drin or i is None or i["class_id"] != 0:
            continue
        aus.append((item, i["name"] or item, b["menge"]))
    aus.sort(key=lambda x: (-x[2], x[1]))
    return aus[:anzahl]
