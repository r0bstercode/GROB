"""Versorgung, Stufe V0: Buff-Beweise und gesehene Benutzungen aus dem Journal des Addons.

Das Addon zeichnet nur auf (addon/RobsHandel/Journal.lua, Ereignisse buffs, buff, buffweg, tod, nutz). Hier entsteht daraus,
was im Spiel tatsaechlich gesehen wurde:

  stapelt        zwei Buffs waren gleichzeitig aktiv. Ein einziger Moment genuegt.
  ueberschreibt  ein Buff verschwand im selben Augenblick, in dem ein anderer kam, obwohl er noch Restdauer hatte, und zwar
                 nicht beim Tod und nicht an einem Ladebildschirm.
  im Raid        ein Buff war in einer Raidinstanz aktiv (haelt), oder er verschwand mit Restdauer beim Betreten (faellt ab).
  Tod            ein Buff war nach dem eigenen Tod noch da (bleibt), oder er verschwand dabei mit Restdauer (geht verloren).
  Wirkung        Unterschied der Werte (HP, Ruestung, Angriffskraft, Staerke, Beweglichkeit, Ausdauer) vor und nach dem Buff,
                 gewertet nur, wenn in dem Augenblick genau dieser eine Buff kam und keiner ging.
  Benutzung      ein Verbrauchsgut wurde benutzt (der Zauber des Items wurde ausgeloest). Eine geaenderte Stueckzahl in den
                 Taschen allein zaehlt nicht.

Zu welchem Verbrauchsgut ein Buff gehoert (zuordnung), braucht einen Beleg, nicht nur einen Zufall. Den Urheber eines Buffs
nennt das Addon erst seit dem Feld eigen (1 = selbst oder Begleiter, 0 = jemand anderes) und auch dann nur, wenn der Client ihn
herausgibt; ein Segen, eine Aura oder ein Reittier, die zufaellig kurz nach einer Benutzung kommen, sehen sonst im Journal aus
wie der Buff des Items. Ein Zugang mit eigen = 0 zaehlt nie als Folge einer Benutzung. Darum gilt nur:

  Zauber    der Buff traegt dieselbe Zaubernummer wie die Benutzung (Elixiere). Ein einziges Mal genuegt.
  Folge     der Buff kam nach (fast) jeder Benutzung des Items (mindestens MIN_TREFFER Mal und in MIN_QUOTE der Benutzungen),
            hat eine Dauer (Auren, Totems und Reittiere haben keine) und kam sonst hoechstens so oft wie nach dem Item. Gezaehlt
            werden nur einzelne Zugaenge (hoechstens EINZELN Buffs in einem Stapel): kommen viele auf einmal, war das ein
            Sammelwechsel (alle Buffs kurz weg und wieder da), kein Beleg. Einen Zugang, der zu mehreren gleichzeitigen
            Benutzungen passt (Essen und Trinken, ein allgemeiner "Food"-Zauber), bekommt nur das Item mit dem staerksten Beleg.

Ohne solchen Beleg lautet das Urteil je Item "kein Buff" (oft benutzt, nie ein passender Buff: Verbaende, Heiltraenke),
"Waffe" (laut Katalog ein Waffenstein oder Oel: wirkt auf die Waffe, nie als Buff sichtbar) oder "unklar". Geraten wird nicht.
Der Katalog (erwartet, optional) dient nur als Gegenprobe: Er schliesst eine Folge aus, deren Dauer nicht passt (nur wenn
dauer_min gesetzt und groesser 0 ist), und nennt Items ohne Buff (Plaetze in OHNE_BUFF, Waffensteine und -oele); er erzeugt selbst
keine Zuordnung. Teilen sich zwei Items einen Buff (zwei Essen mit demselben Well Fed), zaehlen Zugaenge nach dem schon
zugeordneten Item beim anderen nicht als "sonst".
"""

import collections
import time

from . import journal

REST_MIN = 5              # so viele Sekunden Restdauer muss ein verschwundener Buff noch gehabt haben, um als verdraengt zu gelten
NACH_NUTZUNG = 15         # binnen so vieler Sekunden nach einer Benutzung gilt ein neuer Buff als der des Items (Essen dauert zehn)
VOR_NUTZUNG = 3           # das Addon schreibt die Benutzung kurz nach dem Buff: so weit zurueck zaehlt ein Buff noch zur Benutzung
EINZELN = 2               # hoechstens so viele Buffs in einem Stapel gelten als einzelne Zugaenge; mehr ist ein Sammelwechsel
MIN_TREFFER = 2           # Folge: so oft mindestens kam der Buff nach einer Benutzung
MIN_QUOTE = 0.5           # Folge: in mindestens diesem Anteil der Benutzungen
KEIN_BUFF_AB = 4          # "kein Buff": so viele Benutzungen mindestens ...
KEIN_BUFF_QUOTE = 0.25    # ... und kein Buff mit Dauer kam oefter als in diesem Anteil
OHNE_BUFF = {"heilung", "mana", "manatrank", "rune", "munition"}   # Katalogplaetze ohne sichtbaren Buff (Heil- und Manatraenke, Verbaende, Runen)
DAUER_SPIEL = 0.25        # Gegenprobe Katalog: so weit darf die gesehene Dauer von dauer_min abweichen
AM_LADEN = 15             # so nah an einem Ladebildschirm zaehlt ein Verlust als "beim Betreten", nicht als Verdraengen
WERTE = ("HP", "Rüstung", "Angriffskraft", "Stärke", "Beweglichkeit", "Ausdauer")


def _ids(text):
    return [int(x) for x in str(text or "").split(",") if x.strip().isdigit()]


def _werte(text):
    teile = str(text or "").split(",")
    if len(teile) != len(WERTE):
        return None
    try:
        return [float(x) if x != "" else None for x in teile]
    except ValueError:
        return None


def _paar(a, b):
    return (a, b) if a < b else (b, a)


def _vorgabe(erwartet, l):
    """Aus dem Katalogeintrag des Items: (Dauer in Sekunden oder None, kein Buff erwartet, Waffe). dauer_min 0 oder fehlend heisst
    "unbekannt" (der Katalog setzt 0 als Vorgabe), nicht "sofort": kein Buff erwartet nur bei einem Platz aus OHNE_BUFF oder buff = false."""
    e = (erwartet or {}).get(l)
    if not isinstance(e, dict):
        return None, False, False
    platz = str(e.get("platz") or "").strip().lower()
    waffe = platz.startswith("waffe")
    d = e.get("dauer_min")
    d = d * 60 if isinstance(d, (int, float)) and not isinstance(d, bool) and d > 0 else None
    return d, waffe or platz in OHNE_BUFF or e.get("buff") is False, waffe


def _zuordnen(benutzungen, zugaenge, dauer, erwartet):
    """Welcher Buff gehoert zu welchem Item (siehe Modulkopf). Gibt (zuordnung, urteil) zurueck:
    zuordnung {item: [dict(zauber, beleg, treffer, n, sonst)]}, urteil {item: dict(urteil, n, kandidat)}."""
    n = collections.Counter(u["l"] for u in benutzungen)
    erste = {}
    for u in benutzungen:
        erste[u["c"]] = min(erste.get(u["c"], u["t"]), u["t"])
    je_c = collections.defaultdict(list)
    for i, g in enumerate(zugaenge):
        je_c[g["c"]].append(i)
    fenster = [[i for i in je_c[u["c"]] if -VOR_NUTZUNG <= zugaenge[i]["t"] - u["t"] <= NACH_NUTZUNG] for u in benutzungen]
    im_fenster = collections.defaultdict(set)              # item -> Zugaenge nach seinen Benutzungen
    for u, f in zip(benutzungen, fenster):
        im_fenster[u["l"]].update(f)
    # einzelne Zugaenge je Buff, seit der Charakter Benutzungen aufzeichnet: die Grundrate
    einzeln = collections.defaultdict(set)
    for i, g in enumerate(zugaenge):
        if g["k"] <= EINZELN and g["c"] in erste and g["t"] >= erste[g["c"]] - VOR_NUTZUNG:
            einzeln[g["s"]].add(i)

    def zahlen(verbraucht):
        st = {}
        for ui, (u, f) in enumerate(zip(benutzungen, fenster)):
            for gi in f:
                g = zugaenge[gi]
                direkt = g["s"] == u["s"]
                if gi in verbraucht or (not direkt and (g["k"] > EINZELN or g.get("fremd"))):
                    continue
                d = st.setdefault((u["l"], g["s"]), dict(direkt=set(), treffer=set(), zg=set()))
                d["treffer"].add(ui)
                d["zg"].add(gi)
                if direkt:
                    d["direkt"].add(ui)
        for (l, s), d in st.items():
            # Zugaenge nach Benutzungen anderer Items, denen derselbe Buff schon gehoert (zwei Essen, ein Well Fed), sind erklaert
            erklaert = set().union(*(im_fenster[x] for x in traeger[s] if x != l)) if traeger[s] else set()
            d["sonst"] = len(einzeln[s] - im_fenster[l] - erklaert)
            d["quote"] = len(d["treffer"]) / n[l]
        return st

    def folge_moeglich(l, s, d):
        soll, ohne, _ = _vorgabe(erwartet, l)
        if ohne or not dauer.get(s):
            return False
        if soll and abs(dauer[s] - soll) > DAUER_SPIEL * soll:
            return False
        return len(d["treffer"]) >= MIN_TREFFER and d["quote"] >= MIN_QUOTE and d["sonst"] <= len(d["treffer"])

    zuordnung, verbraucht, vergeben = collections.defaultdict(list), set(), set()
    traeger = collections.defaultdict(set)                  # zauber -> Items, denen er schon zugeordnet ist
    while True:
        beste = None
        for (l, s), d in zahlen(verbraucht).items():
            if (l, s) in vergeben:
                continue
            beleg = "Zauber" if d["direkt"] else "Folge" if folge_moeglich(l, s, d) else None
            if not beleg:
                continue
            rang = (beleg == "Zauber", len(d["direkt"]), len(d["treffer"]), d["quote"], -d["sonst"])
            if beste is None or rang > beste[0]:
                beste = (rang, l, s, beleg, d)
        if beste is None:
            break
        _, l, s, beleg, d = beste
        vergeben.add((l, s))
        traeger[s].add(l)
        verbraucht |= d["zg"]
        zuordnung[l].append(dict(zauber=s, beleg=beleg, treffer=len(d["direkt"] if beleg == "Zauber" else d["treffer"]), n=n[l], sonst=d["sonst"]))

    rest = zahlen(verbraucht)
    urteil = {}
    for l in n:
        _, ohne, waffe = _vorgabe(erwartet, l)
        kandidaten = [(len(d["treffer"]), -d["sonst"], s, d) for (x, s), d in rest.items() if x == l and dauer.get(s)]
        k = max(kandidaten, key=lambda x: x[:3])[2:] if kandidaten else None
        kandidat = dict(zauber=k[0], treffer=len(k[1]["treffer"]), n=n[l], sonst=k[1]["sonst"]) if k else None
        if zuordnung.get(l):
            u = "Buff"
        elif waffe:
            u = "Waffe"
        elif ohne or (n[l] >= KEIN_BUFF_AB and (not kandidat or kandidat["treffer"] / n[l] < KEIN_BUFF_QUOTE)):
            u = "kein Buff"
        else:
            u = "unklar"
        urteil[l] = dict(urteil=u, n=n[l], kandidat=kandidat if u in ("unklar", "kein Buff") else None)
    return dict(zuordnung), urteil


def auswertung(je_charakter, erwartet=None):
    """Rechnet aus den Journal-Ereignissen (journal.ereignisse) die Beweise. erwartet (optional): {item_id: Katalogeintrag mit
    dauer_min und platz}, nur als Gegenprobe der Zuordnung. Gibt ein dict zurueck:

    namen      {zauber: name}
    item       {zauber: item_id}: Buff, der zu einem Verbrauchsgut gehoert (bei mehreren Items das mit dem staerksten Beleg)
    zuordnung  {item_id: [dict(zauber, beleg ("Zauber" oder "Folge"), treffer, n, sonst)]}
    urteil     {item_id: dict(urteil ("Buff", "kein Buff", "Waffe", "unklar"), n, kandidat)}: je benutztes Item; kandidat ist
               der staerkste nicht zugeordnete Buff mit Dauer, dict(zauber, treffer, n, sonst) oder None
    dauer      {zauber: sekunden}
    stapelt    {(a, b): dict(n, erst)}
    verdraengt {(weg, neu): dict(n, erst)}
    raid       {zauber: dict(haelt, faellt, erst)}
    tod        {zauber: dict(bleibt, verloren)}
    wirkung    {zauber: dict(n, werte=[(text, anzahl)], haeufig=[delta je Wert])}
    nutzung    {item_id: dict(n, erst, letzt, raid, mehrdeutig, rest)}
    api        dict(aura, item): was der Client liefert, laut der juengsten Meldung des Addons
    ereignisse Zahl der gewerteten Zeilen
    """
    namen, item, dauer = {}, {}, {}
    stapelt, verdraengt = {}, {}
    raid = collections.defaultdict(lambda: dict(haelt=0, faellt=0, erst=None))
    tod = collections.defaultdict(lambda: dict(bleibt=0, verloren=0))
    deltas = collections.defaultdict(collections.Counter)
    nutzung = {}
    api, gewertet = dict(aura=None, item=None), 0
    benutzungen, zugaenge = [], []           # fuer die Zuordnung: dict(c, t, l, s) und dict(c, t, s, k)

    def zusammen(ids, t):
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if a != b:
                    d = stapelt.setdefault(_paar(a, b), dict(n=0, erst=t))
                    d["n"] += 1

    for charakter, liste in je_charakter.items():
        im_raid = False
        laden = -10 ** 9                     # Zeit des letzten Ladebildschirms
        raid_eintritt = -10 ** 9
        stapel = {}                          # nr des Stapels -> dict(weg=[(s, r, tot)], neu=[s], zeit)
        for e in liste:
            art, t = e["e"], e["zeit"]
            if art in ("ein", "zone"):
                war = im_raid
                im_raid = e.get("inst") == 1 and e.get("typ") == "raid"
                if art == "ein":
                    laden = t
                if im_raid and not war:
                    raid_eintritt = t
                continue
            if art not in ("buffs", "buff", "buffweg", "tod", "nutz"):
                continue
            gewertet += 1
            if art == "nutz":
                l = e.get("l")
                if isinstance(l, int):
                    d = nutzung.setdefault(l, dict(n=0, erst=t, letzt=t, raid=0, mehrdeutig=0, rest=None))
                    d["n"] += 1
                    d["letzt"] = t
                    d["raid"] += 1 if im_raid else 0
                    d["mehrdeutig"] += 1 if e.get("mehr") == 1 else 0
                    d["rest"] = e.get("t") if isinstance(e.get("t"), int) else d["rest"]
                    benutzungen.append(dict(c=charakter, t=t, l=l, s=e.get("s")))
                continue
            if art == "buffs":
                ids = _ids(e.get("mit"))
                zusammen(ids, t)
                if e.get("api"):
                    api["aura"], api["item"] = e.get("api"), e.get("iz")
                if im_raid:
                    for s in ids:
                        raid[s]["haelt"] += 1
                        raid[s]["erst"] = raid[s]["erst"] or t
                continue
            if art == "tod":
                for s in _ids(e.get("mit")):
                    tod[s]["bleibt"] += 1
                continue
            s = e.get("s")
            if not isinstance(s, int):
                continue
            if isinstance(e.get("n"), str):
                namen[s] = e["n"]
            st = stapel.setdefault(e.get("b"), dict(weg=[], neu=[], zeit=t))
            if art == "buffweg":
                r = e.get("r") if isinstance(e.get("r"), int) else 0
                beim_tod = e.get("tot") == 1
                am_laden = abs(t - laden) <= AM_LADEN
                if beim_tod and (r >= REST_MIN or r == -1):
                    tod[s]["verloren"] += 1
                elif abs(t - raid_eintritt) <= AM_LADEN and (r >= REST_MIN or r == -1):
                    raid[s]["faellt"] += 1
                    raid[s]["erst"] = raid[s]["erst"] or t
                elif not am_laden and r >= REST_MIN:
                    st["weg"].append(s)
                continue
            # art == "buff"
            if isinstance(e.get("d"), int) and e["d"] > 0:
                dauer[s] = max(dauer.get(s, 0), e["d"])
            zugaenge.append(dict(c=charakter, t=t, s=s, k=e.get("k") if isinstance(e.get("k"), int) else 1,
                                 fremd=e.get("eigen") == 0))                # von jemand anderem gewirkt; ohne Feld: unbekannt
            mit = _ids(e.get("mit"))
            zusammen([s] + mit, t)
            if im_raid:
                for x in [s] + mit:
                    raid[x]["haelt"] += 1
                    raid[x]["erst"] = raid[x]["erst"] or t
            if abs(t - laden) > AM_LADEN:
                st["neu"].append(s)
            if e.get("k") == 1 and e.get("g") == 0:
                v, w = _werte(e.get("v")), _werte(e.get("w"))
                if v and w:
                    delta = tuple(int(round(b - a)) if a is not None and b is not None else 0 for a, b in zip(v, w))
                    deltas[s][delta] += 1
        for st in stapel.values():
            for weg in st["weg"]:
                for neu in st["neu"]:
                    if weg != neu:
                        d = verdraengt.setdefault((weg, neu), dict(n=0, erst=st["zeit"]))
                        d["n"] += 1

    zuordnung, urteil = _zuordnen(benutzungen, zugaenge, dauer, erwartet)
    for l, liste in sorted(zuordnung.items(), key=lambda x: -max(z["treffer"] for z in x[1])):
        for z in liste:
            item.setdefault(z["zauber"], l)
    wirkung = {}
    for s, c in deltas.items():
        haeufig, anzahl = c.most_common(1)[0]
        wirkung[s] = dict(n=sum(c.values()), gleich=anzahl, haeufig=list(haeufig))
    return dict(namen=namen, item=item, zuordnung=zuordnung, urteil=urteil, dauer=dauer, stapelt=stapelt, verdraengt=verdraengt, raid=dict(raid), tod=dict(tod),
                wirkung=wirkung, nutzung=nutzung, api=api, ereignisse=gewertet)


def wirkung_text(haeufig):
    """'+400 HP, +500 Rüstung' aus den sechs Unterschieden; leer, wenn sich nichts geaendert hat."""
    return ", ".join("%+d %s" % (d, name) for d, name in zip(haeufig, WERTE) if d)


def stand(con, erwartet=None):
    """Die Beweise mit Itemnamen, fertig fuer die Seite. Gibt dict(buffs=[...], paare=[...], nutzung=[...], api, ereignisse) zurueck.
    erwartet wie bei auswertung. Je Buff dazu beleg, treffer, nutzungen, sonst; je Benutzung urteil, buff (Name oder None) und
    kandidat (Text zum staerksten nicht zugeordneten Buff, bei "unklar" und "kein Buff")."""
    a = auswertung(journal.ereignisse(con), erwartet)

    def itemname(nummer):
        z = con.execute("SELECT i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel=?", ("i:%d" % nummer,)).fetchone()
        return z[0] if z and z[0] else "Item %d" % nummer

    def buffname(s):
        return a["namen"].get(s) or "Zauber %d" % s

    buffs = []
    for l, liste in a["zuordnung"].items():
        for z in liste:
            s = z["zauber"]
            w, r, t = a["wirkung"].get(s), a["raid"].get(s), a["tod"].get(s)
            buffs.append(dict(zauber=s, item=l, itemname=itemname(l), buff=buffname(s), dauer=a["dauer"].get(s),
                              beleg=z["beleg"], treffer=z["treffer"], nutzungen=z["n"], sonst=z["sonst"],
                              wirkung=wirkung_text(w["haeufig"]) if w else None, wirkung_n=w["n"] if w else 0, wirkung_gleich=w["gleich"] if w else 0,
                              raid=("fällt ab" if r["faellt"] and not r["haelt"] else "hält" if r["haelt"] and not r["faellt"] else "beides gesehen") if r and (r["haelt"] or r["faellt"]) else None,
                              tod=("geht verloren" if t["verloren"] and not t["bleibt"] else "bleibt" if t["bleibt"] and not t["verloren"] else "beides gesehen") if t and (t["bleibt"] or t["verloren"]) else None))
    buffs.sort(key=lambda x: (x["itemname"], -x["treffer"]))
    eigene = set(a["item"])
    paare = {}
    for (x, y), d in a["stapelt"].items():
        if x in eigene and y in eigene:
            paare[(x, y)] = dict(a=x, b=y, stapelt=d["n"], verdraengt=0, erst=d["erst"])
    for (weg, neu), d in a["verdraengt"].items():
        if weg in eigene and neu in eigene:
            p = paare.setdefault(_paar(weg, neu), dict(a=min(weg, neu), b=max(weg, neu), stapelt=0, verdraengt=0, erst=d["erst"]))
            p["verdraengt"] += d["n"]
            p["erst"] = min(p["erst"], d["erst"])
            p["richtung"] = (weg, neu)
    liste = []
    for p in paare.values():
        p["name_a"], p["name_b"] = "%s (%s)" % (itemname(a["item"][p["a"]]), buffname(p["a"])), "%s (%s)" % (itemname(a["item"][p["b"]]), buffname(p["b"]))
        # UX5: dieselben Angaben als Felder (Itemnummer, Itemname, Buff), damit die Seite Item und Buff getrennt zeigen kann
        p["item_a"], p["item_b"] = a["item"][p["a"]], a["item"][p["b"]]
        p["itemname_a"], p["itemname_b"], p["buff_a"], p["buff_b"] = itemname(p["item_a"]), itemname(p["item_b"]), buffname(p["a"]), buffname(p["b"])
        p["urteil"] = "widersprüchlich" if p["stapelt"] and p["verdraengt"] else "stapelt" if p["stapelt"] else "überschreibt"
        if p.get("richtung"):
            p["text"] = "%s verdrängt %s" % (itemname(a["item"][p["richtung"][1]]), itemname(a["item"][p["richtung"][0]]))
        liste.append(p)
    liste.sort(key=lambda p: (p["urteil"] != "überschreibt", p["name_a"], p["name_b"]))
    nutzung = []
    for l, d in a["nutzung"].items():
        u = a["urteil"].get(l) or dict(urteil="unklar", kandidat=None)
        k = u.get("kandidat")
        nutzung.append(dict(item=l, name=itemname(l), urteil=u["urteil"],
                            buff=", ".join(buffname(z["zauber"]) for z in a["zuordnung"].get(l, ())) or None,
                            kandidat="%s nach %d von %d Benutzungen, sonst %d Mal" % (buffname(k["zauber"]), k["treffer"], k["n"], k["sonst"]) if k else None, **d))
    nutzung.sort(key=lambda d: -d["letzt"])
    return dict(buffs=buffs, paare=liste, nutzung=nutzung, api=a["api"], ereignisse=a["ereignisse"],
                andere=len(a["namen"]) - len([s for s in a["namen"] if s in eigene]))


def tag(t):
    return time.strftime("%d.%m. %H:%M", time.localtime(t))
