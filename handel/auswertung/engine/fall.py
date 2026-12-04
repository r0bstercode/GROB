"""Der Fall einer Entscheidungseinheit (Plan Wirtschaftsengine, Abschnitt 2): Items, Rezept, Bestand, Bedarf, Gold, Topf, Horizont.

Eine Einheit ist ein Item ("i:12811") oder eine Warenkette Rohstoff -> Produkt ueber ein Rezept ("r:18240" oder der Rezeptname).
Gelesen wird aus den bestehenden Tabellen: Bestand wie lager.bestand_je_item (mit Wissensstand bis), unterwegs aus den Kaufbelegen
(kaufbelege.unterwegs), Festlegungen (lager.festlegungen), Bedarf aus den Listen (listen.mindestmengen), Gold wie
besuch.gold_je_charakter, eiserne Reserve aus [budget] (reserve.reserve_kupfer); Topf Handel = Gold minus Reserve (S20/S21, kein
festes Handelsbudget mehr).

Rezeptbesitzer: FojjiCore schreibt "Name--GUID" (rezept_kann.charakter), Syndicator "Name-Realm" (charakter.schluessel). Die Bruecke
nimmt zuerst [engine] rezept_besitzer, dann einen gleichen Schluessel, dann den einen Charakter, dessen Name mit dem Namen beginnt
und der alle Berufe dieses Besitzers hat (charakter_beruf). Sonst bleibt der Charakter offen und steht in den Annahmen.

Raidtermin (S16): raid_lage gibt dem Fall den naechsten Raidtermin mit, wenn die Einheit ein Raid-Verbrauchsgut enthaelt (Abschnitt
"Raidtermin" weiter unten); dort auch die Ausnahmeliste "trotzdem jetzt einstellen" (Tabelle raid_ausnahme).
"""

import datetime
import re
import time

from .. import bestandswahl


def einheit(con, text):
    """Loest eine Einheit auf: 'i:123', 'r:18240', ein Rezeptname (rezept, sonst rezept_alle) oder ein Itemname.
    Gibt dict(kennung, art 'item'|'kette', name, item?, zauber?, produkt?, ausbeute?, zutaten [(item, menge)]) oder None zurueck."""
    t = (text or "").strip()
    if t.isdigit():                                  # eine Zahl: Zauber eines bekannten Rezepts, sonst Item-Nummer
        t = ("r:" if _ist_zauber(con, int(t)) else "i:") + t
    m = re.fullmatch(r"i:(\d+)", t)
    if m:
        item = "i:%s" % m.group(1)
        return dict(kennung=item, art="item", name=_name(con, item), item=item, zutaten=[])
    z = re.fullmatch(r"r:(\d+)", t)
    r = None
    for tabelle in ("rezept", "rezept_alle"):
        if r is not None:
            break
        if z:
            r = con.execute("SELECT zauber, name, produkt, ausbeute FROM %s WHERE zauber=?" % tabelle, (int(z.group(1)),)).fetchone()
        else:
            r = con.execute("SELECT zauber, name, produkt, ausbeute FROM %s WHERE name=? COLLATE NOCASE ORDER BY zauber" % tabelle, (t,)).fetchone()
        if r is not None:
            zt = "rezept_zutat" if tabelle == "rezept" else "rezept_alle_zutat"
            zutaten = [(x["item"], x["menge"]) for x in con.execute("SELECT item, menge FROM %s WHERE zauber=? ORDER BY menge DESC, item" % zt, (r["zauber"],))]
            if r["produkt"] and zutaten:
                return dict(kennung="r:%d" % r["zauber"], art="kette", name=r["name"] or _name(con, r["produkt"]), zauber=r["zauber"],
                            produkt=r["produkt"], ausbeute=r["ausbeute"] or 1, zutaten=zutaten)
            r = None
    if not z:
        i = con.execute("SELECT s.schluessel FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE i.name=? COLLATE NOCASE ORDER BY LENGTH(s.schluessel)",
                        (t,)).fetchone()
        if i is None:
            i = con.execute("SELECT 'i:' || item_id FROM oeff_item WHERE name=? COLLATE NOCASE", (t,)).fetchone()
        if i is not None:
            return dict(kennung=i[0], art="item", name=_name(con, i[0]), item=i[0], zutaten=[])
    return None


def _ist_zauber(con, n):
    return con.execute("SELECT 1 FROM rezept WHERE zauber=?", (n,)).fetchone() is not None


def _name(con, item):
    z = con.execute("SELECT i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel=?", (item,)).fetchone()
    if z and z[0]:
        return z[0]
    try:
        z = con.execute("SELECT name FROM oeff_item WHERE item_id=?", (int(item[2:].split("::")[0]),)).fetchone()
    except (ValueError, TypeError):
        z = None
    return z[0] if z and z[0] else item


def rezeptbesitzer(con, konfig_engine, roh):
    """Charakter-Schluessel ('Tom Eiche-PvP') zu einem Rezeptbesitzer aus FojjiCore ('Tom--00B1C2D3'), oder None (Modulkopf)."""
    hand = konfig_engine.get("rezept_besitzer") or {}
    if roh in hand:
        return hand[roh]
    if con.execute("SELECT 1 FROM charakter WHERE schluessel=?", (roh,)).fetchone():
        return roh
    name = roh.split("--")[0] if "--" in roh else roh.rsplit("-", 1)[0]
    berufe = {z[0] for z in con.execute("SELECT DISTINCT r.beruf FROM rezept_kann k JOIN rezept r ON r.zauber=k.zauber WHERE k.charakter=?", (roh,))}
    passend = []
    for c in con.execute("SELECT schluessel, name FROM charakter WHERE name LIKE ?", (name + "%",)).fetchall():
        hat = {z[0] for z in con.execute("SELECT beruf FROM charakter_beruf WHERE charakter=?", (c["schluessel"],))}
        if berufe and berufe <= hat:
            passend.append(c["schluessel"])
    return passend[0] if len(passend) == 1 else None


def bestand(con, items, bis=None):
    """Bestand je Item aller Charaktere laut der geltenden Aufnahme je Charakter bis zum Wissensstand (bestandswahl), ohne laufende
    Auktionen und Gebundenes (wie lager.bestand_je_item): {item: dict(menge, orte{(charakter, ort): menge}, aufnahmen[id])}."""
    grenze = bis if bis is not None else 1 << 62
    aus = {i: dict(menge=0, orte={}, aufnahmen=[]) for i in items}
    for z in con.execute("SELECT b.item, b.menge, b.ort, a.charakter, a.id FROM bestand b JOIN bestand_aufnahme a ON a.id=b.aufnahme_id "
                         "WHERE a.id IN " + bestandswahl.id_liste(con, grenze) + " "
                         "AND COALESCE(b.gebunden,0)=0 AND b.ort<>'auktion'"):
        if z["item"] not in aus:
            continue
        d = aus[z["item"]]
        d["menge"] += z["menge"]
        k = (z["charakter"], z["ort"])
        d["orte"][k] = d["orte"].get(k, 0) + z["menge"]
        if z["id"] not in d["aufnahmen"]:
            d["aufnahmen"].append(z["id"])
    return aus


def gold(con, bis=None):
    """Gold aller Charaktere (juengster genauer Stand je Charakter bis zum Wissensstand, eigene Erfassung oder Syndicator vor TSM wie
    besuch.gold_je_charakter; bestandswahl)."""
    grenze = bis if bis is not None else 1 << 62
    try:
        je = bestandswahl.gold_je_charakter(con, grenze)
    except Exception:
        return None, None
    if not je:
        return None, None
    return sum(k for k, _ in je.values()), max(t for _, t in je.values())


def _frist_ende(frist):
    try:
        d = datetime.date.fromisoformat(frist) + datetime.timedelta(days=1)
        return int(time.mktime(d.timetuple()))
    except (TypeError, ValueError):
        return None


def zwischenstufen(con, e, kontext=None):
    """Zweite Stufe (ziele.TIEFE): Zutaten einer Kette, die ein eigener Charakter selbst herstellen kann. {zutat: dict(zauber,
    ausbeute, zutaten[(item, menge)], name)}. Nur Rezepte aus rezept_kann; die Vorstufe selbst wird nicht weiter zerlegt."""
    if e["art"] != "kette":
        return {}
    if kontext is not None:
        eigen = kontext.eigene_rezepte()
    else:
        eigen = {}
        try:
            for i, _ in e["zutaten"]:
                r = con.execute("SELECT r.zauber, r.ausbeute, r.name FROM rezept r WHERE r.produkt=? AND r.zauber IN (SELECT zauber FROM rezept_kann) "
                                "ORDER BY r.zauber LIMIT 1", (i,)).fetchone()
                if r is not None:
                    z = [(x["item"], x["menge"]) for x in con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=?", (r["zauber"],))]
                    if z:
                        eigen[i] = dict(zauber=r["zauber"], ausbeute=r["ausbeute"] or 1, zutaten=z, name=r["name"])
        except Exception:
            eigen = {}
    aus = {}
    for i, _ in e["zutaten"]:
        r = eigen.get(i)
        if r and r["zauber"] != e.get("zauber") and all(z != e["produkt"] for z, _ in r["zutaten"]):
            aus[i] = r
    return aus


def baue_fall(con, konfig, jetzt, e, ke, bis=None, kontext=None):
    """Der Fall einer Einheit e (aus einheit()) mit den Einstellungen ke ([engine]). Gibt ein dict zurueck (Modulkopf).
    kontext: ein umfang.Kontext desselben Zeitpunkts; Bestand, Listen, Festlegungen und Gold kommen dann aus seinem Zwischenspeicher."""
    from .. import kaufbelege, lager, listen
    t0 = bis if bis is not None else jetzt
    annahmen = []
    if e["art"] == "kette":
        haupt = [i for i, _ in e["zutaten"]]
        items = [e["produkt"]] + haupt
    else:
        items = [e["item"]]
    if kontext is not None:
        b = kontext.bestand(items)
        unterwegs = kontext.unterwegs()
        fest = kontext.fest()
        mindest, fehler = kontext.mindest()
        if fehler:
            annahmen.append(fehler)
    else:
        b = bestand(con, items, bis)
        unterwegs = {}
        if bis is None:
            try:
                unterwegs = kaufbelege.unterwegs(con, jetzt)
            except Exception:
                unterwegs = {}
        fest = lager.festlegungen(con) if bis is None else {}
        try:
            mindest = listen.mindestmengen(con, konfig, jetzt)
        except Exception:
            mindest = {}
            annahmen.append("Listen nicht lesbar: kein Bedarf angenommen")
    if bis is not None:
        annahmen.append("Rückblick: Bedarf und Festlegungen nach heutigem Stand der Listen")
    je = {}
    horizont = t0 + int(ke["horizont_tage"] * 86400)
    for i in items:
        menge = b[i]["menge"] + unterwegs.get(i, 0)
        f = fest.get(i)
        festgelegt = menge - lager.freie_menge(menge, f) if f else 0
        md = mindest.get(i) or {}
        bedarf = max(int(md.get("menge") or 0), festgelegt)
        ende = _frist_ende(md.get("frist"))
        if bedarf and ende and ende < horizont:
            horizont = max(t0 + 3600, ende)
        je[i] = dict(item=i, bestand=menge, im_lager=b[i]["menge"], unterwegs=unterwegs.get(i, 0), orte=b[i]["orte"], aufnahmen=b[i]["aufnahmen"],
                     festgelegt=festgelegt, bedarf=bedarf, frist=md.get("frist"), bedarf_teile=md.get("teile") or [])
    kann, wer = False, []
    if e["art"] == "kette":
        roh = [z[0] for z in con.execute("SELECT charakter FROM rezept_kann WHERE zauber=? ORDER BY charakter", (e["zauber"],))]
        kann = bool(roh)
        for r in roh:
            if kontext is not None:
                c = kontext._einmal(("besitzer", r), lambda: rezeptbesitzer(con, ke, r))
            else:
                c = rezeptbesitzer(con, ke, r)
            if c:
                wer.append(c)
            else:
                annahmen.append("Rezeptbesitzer %s keinem Charakter zugeordnet ([engine] rezept_besitzer)" % r)
    g, g_zeit = kontext.gold() if kontext is not None else gold(con, bis)
    from .. import reserve as reserve_m
    reserve = reserve_m.reserve_kupfer(konfig)                 # eiserne Reserve (S21)
    if g is None:
        annahmen.append("Gold unbekannt: keine Zukäufe")
    # Raidtermin (S16): nur live; der Rueckblick (Backtest) rechnet wie bisher ohne Termin
    raid = raid_lage(con, konfig, jetzt, items, ke, kontext) if bis is None else None
    return dict(einheit=e, items=items, je=je, kann=kann, wer=wer, gold=g, gold_zeit=g_zeit, verfuegbar=max(0, g - reserve) if g is not None else 0,
                topf_handel=max(0, g - reserve) if g is not None else 0, horizont_bis=horizont, tage=max(1 / 24, (horizont - t0) / 86400),
                jetzt=jetzt, bis=bis, annahmen=annahmen, zwischen=zwischenstufen(con, e, kontext) if kann else {}, raid=raid)


# ---------------------------------------------------------------------------
# Raidtermin (S16, doku\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md Abschnitt 6l)
#
# Ein Raid-Verbrauchsgut (gemeinsamer Katalog verbrauchsgueter.toml oder eine Zeile eines offenen Raidwagens) wird vor einem
# Raidtermin aus ereignisse.toml (Art "Raidöffnung" oder "Raidabend") nicht eingestellt, sondern gehalten (entscheide._raidtermin).
#   Fenster   gehalten wird nur, wenn der Termin innerhalb des Horizonts der Engine liegt ([engine] horizont_tage, 7 Tage): nur dort
#             kennt die Rechnung den Preis, zu dem das Gehaltene am Ende zaehlt, und das Gold ist hoechstens so lange gebunden.
#   Kipp      ab dem Kippzeitpunkt bis zum Ende des Termintags heisst es wieder "jetzt einstellen", mit der laengsten Laufzeit
#             (RAID_LAUFZEIT). Gekauft wird vor allem kurz vor dem Raid; die erste Auktion, die nach dem Kipp eingestellt wird, soll
#             deshalb bis nach dem Raidbeginn laufen: Kipp = Raidbeginn + RAID_NACHLAUF - RAID_LAUFZEIT (eine 24-Std.-Auktion vom Kipp
#             laeuft bis eine Stunde nach Raidbeginn). Raidbeginn ist die Uhrzeit des Termins (ereignisse.toml uhrzeit), ohne Uhrzeit
#             der uebliche Raidabend RAID_ABEND (20:00 Ortszeit): Kipp am Vortag 21:00, Auktion bis Raidtag 21:00. Ein Kipp am Vortag
#             00:00 (bis S16) liess die Auktion am Raidtag 00:00 auslaufen, vor Raidoeffnung und Raidabend; noch spaeter einzustellen
#             verpasst die Einkaeufe am Abend davor.
#   Beleg     "Vermutung", bis ein eigener Termin gemessen ist (raid_beleg: Preis um den letzten vergangenen Termin gegen die Woche davor).
#   Ausnahme  Rob kann je Item "trotzdem jetzt einstellen" waehlen (Tabelle raid_ausnahme, gilt bis zum Ende des Termins).
# Eigener Bedarf (Listen, Raidwagen, Festlegungen) ist schon im Bedarf des Falls; gehalten wird nur, was die Engine verkaufen wuerde.
# ---------------------------------------------------------------------------

RAID_ARTEN = ("raidöffnung", "raidabend")     # Arten aus ereignisse.toml (klein); "Reset" zaehlt nicht (woechentlich, Wochentag vermutet)
RAID_LAUFZEIT = 24                            # Stunden: die laengste Laufzeit am AH (rechnen.laufzeit kennt 8 und 24)
RAID_ABEND = (20, 0)                          # angenommener Raidbeginn (Ortszeit), wenn der Termin keine Uhrzeit hat
RAID_NACHLAUF = 1                             # Stunden: so lange laeuft die erste Auktion nach dem Kipp noch nach Raidbeginn
RAID_BELEG_MIN_PUNKTE = 3                     # so viele Stundenstaende je Fenster braucht eine Messung
_RAID_TABELLE = ("CREATE TABLE IF NOT EXISTS raid_ausnahme (item TEXT PRIMARY KEY, termin TEXT, bis INTEGER NOT NULL, seit INTEGER NOT NULL)")


def _tagesbeginn(d):
    return int(time.mktime(d.timetuple()))


def raidtermine(con):
    """Die Raidtermine des Kalenders (wochenplan.kalender, Arten RAID_ARTEN), auch vergangene: [(beginn, ende, eintrag)] nach Beginn."""
    from .. import wochenplan
    try:
        alle = wochenplan.kalender(con)
    except Exception:
        return []
    aus = [(b, e, x) for b, e, x in alle if str(x.get("ereignis_art") or "").strip().lower() in RAID_ARTEN]
    return sorted(aus, key=lambda z: (z[0], str(z[2].get("kennung") or "")))


def _uhrzeit(text):
    """(Stunde, Minute) aus der Uhrzeit eines Termins ("20:00", "20 Uhr", "20–24 Uhr": der Beginn), sonst None."""
    m = re.search(r"(\d{1,2})(?:[:.](\d{2}))?", str(text or ""))
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    return (h, mi) if h < 24 and mi < 60 else None


def raid_kipp(b, uhrzeit=None):
    """(raidbeginn, kipp, auktion_bis) als Zeitstempel fuer einen Termin am Tag b (datetime.date) mit der Uhrzeit des Kalenders
    (oder None: RAID_ABEND). Begruendung im Modulkopf (Kipp)."""
    h, mi = _uhrzeit(uhrzeit) or RAID_ABEND
    beginn = int(time.mktime(datetime.datetime(b.year, b.month, b.day, h, mi).timetuple()))
    kipp = beginn + (RAID_NACHLAUF - RAID_LAUFZEIT) * 3600
    return beginn, kipp, kipp + RAID_LAUFZEIT * 3600


def naechster_raidtermin(jetzt, termine):
    """Der naechste Raidtermin, dessen letzter Tag noch nicht vorbei ist, oder None: dict(kennung, art, titel, titel_en, beginn (JJJJ-MM-TT),
    start (Tagesbeginn), uhrzeit (aus dem Kalender oder None), raidbeginn (Zeitstempel, ohne Uhrzeit RAID_ABEND), kipp (ab hier
    einstellen), auktion_bis (so lange laeuft eine 24-Std.-Auktion vom Kipp), ende (Ende des letzten Tags), sicherheit)."""
    for b, e, x in termine:
        ende = _tagesbeginn(e + datetime.timedelta(days=1))
        if ende <= jetzt:
            continue
        raidbeginn, kipp, bis = raid_kipp(b, x.get("uhrzeit"))
        return dict(kennung=x.get("kennung"), art=x.get("ereignis_art"), titel=x.get("titel"), titel_en=x.get("titel_en"), beginn=b.isoformat(),
                    start=_tagesbeginn(b), uhrzeit=x.get("uhrzeit"), raidbeginn=raidbeginn, kipp=kipp, auktion_bis=bis, ende=ende,
                    sicherheit=x.get("sicherheit"))
    return None


def _item_nr(schluessel):
    try:
        return int(str(schluessel)[2:].split("::")[0]) if str(schluessel)[:2] in ("i:", "p:") else None
    except ValueError:
        return None


def raid_items(con, konfig, jetzt):
    """Raid-Verbrauchsgueter: {item_id: herkunft}. Herkunft "Katalog" (verbrauchsgueter.toml) oder "Raidkorb" (Zeile eines offenen
    Raidwagens). Bei einem Fehler fehlt der Teil."""
    from .. import listen, verbrauchsgueter
    aus = {}
    try:
        for iid in verbrauchsgueter.lade(konfig)["nach_id"]:
            aus[int(iid)] = "Katalog"
    except Exception:
        pass
    try:
        for l in listen.offene_listen(con, "wagen", jetzt):
            if l.get("zweck") == "raid":
                for z in listen.zeilen(con, l["id"]):
                    n = _item_nr(z.get("item"))
                    if n:
                        aus.setdefault(n, "Raidkorb")
    except Exception:
        pass
    return aus


def raid_ausnahmen(con, jetzt):
    """Items, fuer die Rob "trotzdem jetzt einstellen" gewaehlt hat und deren Termin noch laeuft: {item: dict(termin, bis, seit)}.
    Ohne Tabelle {}."""
    try:
        return {z[0]: dict(termin=z[1], bis=z[2], seit=z[3]) for z in con.execute("SELECT item, termin, bis, seit FROM raid_ausnahme WHERE bis>?", (jetzt,))}
    except Exception:
        return {}


def setze_raid_ausnahme(con, item, jetzt, termin=None):
    """"Trotzdem jetzt einstellen" fuer ein Item: gilt bis zum Ende des naechsten Raidtermins (oder des gegebenen termin-dicts).
    Legt die Tabelle an, wenn es sie nicht gibt. Schreibende Verbindung. ValueError ohne Raidtermin. Gibt den Termin zurueck."""
    termin = termin or naechster_raidtermin(jetzt, raidtermine(con))
    if termin is None:
        raise ValueError("Im Kalender steht kein kommender Raidtermin")
    with con:
        con.execute(_RAID_TABELLE)
        con.execute("INSERT OR REPLACE INTO raid_ausnahme (item, termin, bis, seit) VALUES (?,?,?,?)", (item, termin.get("kennung"), termin["ende"], jetzt))
    return termin


def loesche_raid_ausnahme(con, item):
    """Nimmt "trotzdem jetzt einstellen" fuer ein Item zurueck (wieder halten bis Raidstart). Gibt True zurueck, wenn es eine gab."""
    try:
        with con:
            return con.execute("DELETE FROM raid_ausnahme WHERE item=?", (item,)).rowcount > 0
    except Exception:
        return False


def raid_beleg(con, m, item, termine, jetzt):
    """Gemessen beim letzten vergangenen Raidtermin: Mindestpreis (oeffentliche Stundenstaende) vom Vortag bis Ende des Termintags gegen
    die Tage 8 bis 2 davor, als Median. dict(prozent, termin) oder None (dann ist "teurer zum Raidstart" eine Vermutung)."""
    from statistics import median
    iid = _item_nr(item)
    vergangen = [b for b, e, _ in termine if _tagesbeginn(e + datetime.timedelta(days=1)) <= jetzt]
    if not vergangen or m is None or not iid:
        return None
    b = max(vergangen)
    s = _tagesbeginn(b)

    def werte(von, bis):
        try:
            return [z[0] for z in con.execute("SELECT min_unit FROM oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='h' AND zeit>=? AND zeit<? "
                                              "AND min_unit>0", (m["id"], iid, von, bis))]
        except Exception:
            return []
    vor = werte(_tagesbeginn(b - datetime.timedelta(days=8)), _tagesbeginn(b - datetime.timedelta(days=2)))
    um = werte(_tagesbeginn(b - datetime.timedelta(days=1)), _tagesbeginn(b + datetime.timedelta(days=1)))
    if len(vor) < RAID_BELEG_MIN_PUNKTE or len(um) < RAID_BELEG_MIN_PUNKTE:
        return None
    basis = median(vor)
    return dict(prozent=int(round(100.0 * (median(um) - basis) / basis)), termin=b.isoformat()) if basis else None


def raid_lage(con, konfig, jetzt, items, ke, kontext=None):
    """Die Lage einer Einheit zum naechsten Raidtermin (Abschnitt oben) oder None (kein Raid-Verbrauchsgut, kein Termin, Fehler):
    dict(termin (naechster_raidtermin), tage (Kalendertage bis zum Beginn), phase "halten" | "einstellen" | None (Termin noch ausserhalb
    des Fensters), items (Raid-Verbrauchsgueter der Einheit), herkunft {item: Katalog|Raidkorb}, ausnahme [Items mit "trotzdem jetzt
    einstellen"], beleg {item: dict(prozent, termin) | None}, laufzeit, pruefen_spaetestens (naechster Wechsel: Fenster, Kipp, Ende))."""
    def einmal(name, f):
        return kontext._einmal(("raid", name), f) if kontext is not None else f()
    try:
        termine = einmal("termine", lambda: raidtermine(con))
        t = naechster_raidtermin(jetzt, termine)
        if t is None:
            return None
        katalog = einmal("items", lambda: raid_items(con, konfig, jetzt))
        eigen = [i for i in items if _item_nr(i) in katalog]
        if not eigen:
            return None
        beginn = datetime.date.fromisoformat(t["beginn"])
        tage = (beginn - datetime.date.fromtimestamp(jetzt)).days
        fenster = int(float(ke.get("horizont_tage") or 7))
        auf = _tagesbeginn(beginn - datetime.timedelta(days=fenster))           # ab hier liegt der Termin im Fenster
        if jetzt >= t["kipp"]:
            phase = "einstellen"
        elif jetzt >= auf:
            phase = "halten"
        else:
            phase = None
        ausnahmen = einmal("ausnahmen", lambda: raid_ausnahmen(con, jetzt))
        beleg = {}
        if phase:
            from .. import marktdaten
            m = kontext.m if kontext is not None else marktdaten.markt(con, konfig)
            beleg = {i: einmal(("beleg", i), lambda i=i: raid_beleg(con, m, i, termine, jetzt)) for i in eigen}
        naechst = [x for x in (auf, t["kipp"], t["ende"]) if x > jetzt]
        return dict(termin=t, tage=tage, phase=phase, items=eigen, herkunft={i: katalog[_item_nr(i)] for i in eigen},
                    ausnahme=[i for i in eigen if i in ausnahmen], beleg=beleg, laufzeit=RAID_LAUFZEIT, pruefen_spaetestens=min(naechst) if naechst else None)
    except Exception:
        return None
