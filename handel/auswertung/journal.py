"""Aktivitaetsjournal, Stufe 1: bildet aus den aufgezeichneten Ereignissen des Addons (addon_eintrag, art 'j') Runden.

Das Addon zeichnet nur auf (addon/RobsHandel/Journal.lua). Hier entstehen daraus Dungeon-Runs, Angelrunden und Bergbaurunden mit
persoenlichem Loot und Muenzen. Die Rechnung ist eine reine Funktion der gespeicherten Ereignisse und der Korrekturen: Ein zweiter
Import, ein Reload oder ein erneutes Rechnen ergibt dieselben Runden mit denselben Kennungen.

Regeln (Startwerte, alle in Sekunden, nachvollziehbar und bei Bedarf zu aendern):
  ANGEL_PAUSE     nach so langer Zeit ohne Auswurf oder Fang endet eine Angelrunde, rueckwirkend an der letzten Aktivitaet
  BERGBAU_PAUSE   dasselbe fuer Bergbau; die Zeit zwischen Vorkommen gehoert zur Runde
  WECHSEL         so viele Einsaetze der anderen Taetigkeit in Folge (Auswuerfe, Vorkommen) machen aus einem Nebenfund einen neuen Abschnitt
  VORKOMMEN       Abbau-Ereignisse mit hoechstens so viel Abstand gehoeren zu einem Vorkommen: Der Client meldet jeden Schlag einzeln
                  (meist drei je Vorkommen, im Abstand von drei bis fuenf Sekunden)
  RUECKKEHR       so lange darf man eine Instanz verlassen (Friedhof, Reload, Neustart) und in denselben Run zurueckkehren
Offline-Zeit (zwischen Abmelden und Wiederkommen) und AFK-Zeit zaehlen nicht als aktive Zeit. Eine Bergbaurunde beginnt mit dem
ersten Abbau: Die Anreise davor ist nicht enthalten.

Was als Beleg gilt: fuer Loot nur die eigene Lootmeldung des Clients, fuer Muenzen nur die eigene Muenzmeldung (allein oder Anteil).
Ein geoeffnetes Lootfenster, ein Wuerfelgewinn oder ein geaenderter Goldstand zaehlen nicht.

Zone einer Angel- oder Bergbaurunde (S15): der Ort der Taetigkeit, nicht der Ort, an dem die Runde begann. Neuere Addons schreiben
an jedes Taetigkeits-Ereignis (TAETIGKEIT) die Zone, die der Client in dem Moment meldet (zone, sub). Die Runde bekommt die Zone
mit den meisten solchen Ereignissen (Gleichstand: die zuerst gesehene); alle Zonen stehen mit ihrer Zahl in "zonen", geteilt wird
nicht. Traegt keines ihrer Ereignisse eine Zone (aeltere Aufzeichnung), bleibt es bei der zuletzt gemeldeten Zone vor der Runde,
denn mehr weiss das Programm dann nicht. Eine Zone von Hand (korrigiere_zone) geht immer vor und uebersteht jedes Neurechnen.

Zusammenfassen (S22, 03.12.2026): Abbau- und Angel-Ereignisse derselben Taetigkeit mit kurzem Abstand sind eine Runde; der Abstand ist
die Pause oben (Bergbau 15 Minuten, Angeln 10 Minuten, beide ueber den fuenf Minuten aus dem Plan; kuerzer wuerde mehr Runden
teilen, nicht weniger). Ein Zonenwechsel teilt die Runde nicht: Eine Erzroute laeuft oft ueber eine Zonengrenze, die Zone der Runde
ist die mit den meisten Ereignissen, die anderen stehen mit Anteil daneben. Die 5-Sekunden-Runden in Robs Aufzeichnung hatten zwei
Ursachen: (1) ein Vorkommen beim Angeln zaehlte mit seinen drei Schlaegen wie drei Vorkommen und machte so aus dem Nebenfund einen
Wechsel (Angeln, 8 s Bergbau, Angeln); seit VORKOMMEN zaehlt es einmal. (2) Einzelne Vorkommen unterwegs, mehr als 15 Minuten
auseinander und oft in anderen Zonen: Das sind echte Einzelfaelle, die Reise dazwischen ist keine Farmzeit. Sie bleiben eigene
Runden; die Seite blendet sie aus (aktivitaet.kurzrunde). Weil baue_neu bei jedem Abgleich alle Runden aus den gespeicherten
Ereignissen neu rechnet, gilt die Regel rueckwirkend fuer alles, was gespeichert ist; an den Ereignissen selbst aendert sich nichts.
"""

import json

from ..daten import db as dbm

QUELLE = "robshandel"
ANGEL_PAUSE = 600
BERGBAU_PAUSE = 900
WECHSEL = 3
VORKOMMEN = 10            # Sekunden: Abbau-Schlaege mit hoechstens diesem Abstand sind ein Vorkommen
RUECKKEHR = 1800
PAUSE = {"angeln": ANGEL_PAUSE, "bergbau": BERGBAU_PAUSE}
ART_VON = {"wurf": "angeln", "abbau": "bergbau"}
HERKUNFT = {"angel": "angeln", "abbau": "bergbau"}
INSTANZEN = ("party", "raid")
ABBAU_LOOT = 4            # eine Lootmeldung ohne Herkunft binnen so vieler Sekunden nach einem Abbau stammt aus dem Vorkommen
TAETIGKEIT = ("wurf", "abbau", "loot", "geld")   # Ereignisse, deren Zone die Zone der Runde bestimmt
ZONE_HAND = "runde_zone_korrektur"                # meta: Zonen von Hand, Liste [charakter, nr, zone, zeit]
ZONEN_MEHRERE = "runde_zonen"                     # meta: Runden mit Ereignissen in mehr als einer Zone, quell_id -> [[zone, zahl]]


def schluessel(itemtext):
    """Item-Schluessel aus dem Inhalt eines Itemlinks ('9928::::::::60:1491:::1:12751::::::' -> 'i:9928::1:12751')."""
    f = str(itemtext or "").split(":")
    if not f or not f[0].isdigit():
        return None
    n = int(f[12]) if len(f) > 12 and f[12].isdigit() else 0
    bonus = [x for x in f[13:13 + n] if x.isdigit()]
    return "i:%s::%d:%s" % (f[0], n, ":".join(bonus)) if n and len(bonus) == n else "i:%s" % f[0]


def ereignisse(con):
    """Alle Journal-Ereignisse je Charakter, in der Reihenfolge der Aufzeichnung."""
    je = {}
    for z in con.execute("SELECT nr, zeit, charakter, inhalt FROM addon_eintrag WHERE art='j' ORDER BY zeit, nr"):
        try:
            d = json.loads(z["inhalt"])
        except ValueError:
            continue
        if isinstance(d, dict) and isinstance(d.get("e"), str):
            d.update(nr=z["nr"], zeit=z["zeit"])
            je.setdefault(z["charakter"], []).append(d)
    return {c: ohne_scheinbenutzung(liste) for c, liste in je.items()}


# Allgemeine Ess- und Trinkzauber ("Food", "Drink"), die viele Items tragen. Essen mit eigenem Zauber loest einen davon zusaetzlich
# aus; das Addon vor der Fassung mit beleg schrieb dafuer eine Benutzung des anderen Essens, das diesen Zauber traegt.
ALLGEMEIN = frozenset((
    433, 434, 435, 1127, 1129, 1131, 5004, 5005, 5006, 5007, 6410, 7737, 10256, 10257,       # Food
    18229, 18230, 18231, 18232, 18233, 18234, 22731, 24005, 24707, 25660, 29073,
    430, 431, 432, 1133, 1135, 1137, 10250, 22734, 24355, 29007,                               # Drink
))
GLEICHZEITIG = 1          # so viele Sekunden liegen die Zeilen eines Essens (eigener Zauber und "Food") hoechstens auseinander


def ohne_scheinbenutzung(liste):
    """Die Ereignisse eines Charakters ohne die Scheinbenutzungen, die aeltere Addons beim Essen schrieben.

    Eine Benutzung (nutz) faellt weg, wenn alles zutrifft: Sie traegt einen allgemeinen Ess- oder Trinkzauber (ALLGEMEIN, oder
    mehr = 1), binnen GLEICHZEITIG Sekunden steht eine Benutzung eines anderen Items mit eigenem Zauber, sie hat keinen beleg
    (neues Addon), und ihre Stueckzahl danach (t) belegt keinen Verbrauch: Sie ist nicht kleiner als bei der vorigen Benutzung
    desselben Items, oder es gibt keine vorige und die Zeile ist ausdruecklich mehrdeutig (mehr = 1). Das echte Essen steht in
    derselben Sekunde mit eigenem Zauber im Journal und zaehlt; nichts wird doppelt und nichts geraten. Ein gleichzeitig
    getrunkenes Wasser bleibt, wenn seine Zahl sank (oder ohne Vergleich, solange es eindeutig war)."""
    def item(e):
        return e.get("e") == "nutz" and isinstance(e.get("l"), int) and not isinstance(e.get("l"), bool)

    def allgemein(e):
        return e.get("s") in ALLGEMEIN or e.get("mehr") == 1

    nutz = [i for i, e in enumerate(liste) if item(e)]
    gruppen, gruppe = [], []
    for i in nutz:
        if gruppe and liste[i]["zeit"] - liste[gruppe[-1]]["zeit"] > GLEICHZEITIG:
            gruppen.append(gruppe)
            gruppe = []
        gruppe.append(i)
    if gruppe:
        gruppen.append(gruppe)
    raus, zuletzt = set(), {}                # zuletzt: item -> Stueck danach bei seiner vorigen Benutzung
    for gruppe in gruppen:
        eigene = {liste[i]["l"] for i in gruppe if not allgemein(liste[i])}
        for i in gruppe:
            e = liste[i]
            if not allgemein(e) or e.get("beleg") or not (eigene - {e["l"]}):
                continue
            t, vorher = e.get("t"), zuletzt.get(e["l"])
            zahl = isinstance(t, int) and isinstance(vorher, int)
            if (zahl and t >= vorher) or (not zahl and e.get("mehr") == 1):
                raus.add(i)
        for i in gruppe:
            if isinstance(liste[i].get("t"), int):
                zuletzt[liste[i]["l"]] = liste[i]["t"]
    return [e for i, e in enumerate(liste) if i not in raus] if raus else liste


def einsaetze(liste):
    """Wie viele Einsaetze (Auswuerfe und Vorkommen) die Ereignisse tragen. Ein Auswurf zaehlt einmal; Abbau-Ereignisse, die
    hoechstens VORKOMMEN Sekunden nach dem vorigen Abbau folgen (ohne Auswurf dazwischen), sind Schlaege am selben Vorkommen."""
    n, vorher = 0, None
    for x in liste:
        if x["e"] not in ART_VON:
            continue
        if not (x["e"] == "abbau" and vorher is not None and vorher["e"] == "abbau" and x["zeit"] - vorher["zeit"] <= VORKOMMEN):
            n += 1
        vorher = x
    return n


def _ueberlappung(intervalle, von, bis):
    return sum(max(0, min(b, bis) - max(a, von)) for a, b in intervalle)


class _Runde:
    def __init__(self, art, charakter, e, zone=None, unterzone=None, instanz=None):
        self.art, self.charakter, self.zone, self.unterzone, self.instanz = art, charakter, zone, unterzone, instanz
        self.beginn = self.letzte = self.letzte_eigen = e["zeit"]
        self.erste_nr = e["nr"]
        self.ereignisse = []          # (ereignis, eigen?)
        self.fremd_in_folge = []      # Ereignisse der anderen Taetigkeit seit dem letzten eigenen
        self.verlassen = None         # Dungeon: Zeitpunkt des Verlassens, solange nicht zurueckgekehrt
        self.reset = False
        self.unsicher = False
        self.ende = None

    def nimm(self, e, eigen=True):
        self.ereignisse.append((e, eigen))
        self.letzte = max(self.letzte, e["zeit"])
        if eigen:
            self.letzte_eigen = e["zeit"]
            self.fremd_in_folge = []
        else:
            self.fremd_in_folge.append(e)


def _neu_aus(liste, charakter, zone, unterzone):
    """Eine neue Runde aus Ereignissen, die bisher Nebenfunde einer anderen waren (dauerhafter Wechsel der Taetigkeit)."""
    erste = next(x for x in liste if x["e"] in ART_VON)
    r = _Runde(ART_VON[erste["e"]], charakter, liste[0], zone, unterzone)
    for x in liste:
        r.nimm(x)
    return r


def _abspalten(r, charakter, zone, unterzone):
    """Endet eine Runde (Pause, Teilen, Instanz, Ende der Aufzeichnung), solange am Ende Einsaetze der anderen Taetigkeit stehen, die
    noch keine eigene Runde ergaben: Diese gehoeren zur naechsten Taetigkeit, nicht zur alten Runde. Nimmt sie aus r (r endet dann
    an seinem letzten eigenen oder davor liegenden Ereignis) und gibt die neue Runde aus ihnen zurueck, sonst None. Ein einzelnes
    Vorkommen mitten im Angeln bleibt Nebenfund, denn danach folgt wieder ein eigenes Ereignis und fremd_in_folge ist leer."""
    fremd = r.fremd_in_folge
    if not einsaetze(fremd):
        return None
    weg_nr = {x["nr"] for x in fremd}
    r.ereignisse = [(x, eigen) for x, eigen in r.ereignisse if x["nr"] not in weg_nr]
    r.letzte = max([x["zeit"] for x, _ in r.ereignisse] or [r.beginn])
    r.fremd_in_folge = []
    return _neu_aus(fremd, charakter, zone, unterzone)


def _zone_der_runde(r, hand):
    """(zone, unterzone, zonen, von_hand) einer Runde. zonen: [(zone, zahl)], meiste zuerst. Siehe Kopf der Datei."""
    zahl, sub = {}, {}                    # dicts behalten die Reihenfolge des ersten Auftretens: Gleichstand -> zuerst gesehen
    mit_feld = False
    for e, _ in r.ereignisse:
        if e["e"] not in TAETIGKEIT or "zone" not in e:
            continue
        mit_feld = True
        z = e.get("zone")
        if isinstance(z, str) and z.strip():
            zahl[z] = zahl.get(z, 0) + 1
            s = e.get("sub")
            if isinstance(s, str) and s.strip():
                sub.setdefault(z, {})
                sub[z][s] = sub[z].get(s, 0) + 1
    zonen = sorted(zahl.items(), key=lambda x: -x[1])      # sorted ist stabil: bei Gleichstand bleibt die zuerst gesehene vorn
    von_hand = next((hand[(r.charakter, n)] for n in [r.erste_nr] + [e["nr"] for e, _ in r.ereignisse] if (r.charakter, n) in hand), None)
    if von_hand:
        return von_hand, None, zonen, True
    if r.art == "dungeon":
        return r.zone, r.unterzone, zonen, False
    if zonen:
        z = zonen[0][0]
        subs = sorted((sub.get(z) or {}).items(), key=lambda x: -x[1])
        return z, (subs[0][0] if subs else None), zonen, False
    if mit_feld:
        return None, None, zonen, False   # der Client nannte keine Zone: lieber leer als ein alter Ort
    return r.zone, r.unterzone, zonen, False   # aeltere Aufzeichnung ohne Zone je Ereignis: die zuletzt gemeldete vor der Runde


def bilde(je_charakter, jetzt, korrekturen=(), zonen_hand=()):
    """Bildet aus den Ereignissen die Runden. korrekturen: Folge von (art, charakter, nr) mit art 'teilen' (bei diesem Ereignis beginnt
    zwingend eine neue Runde) oder 'verbinden' (dieses Ereignis setzt die laufende Runde trotz Pause fort). zonen_hand: Folge von
    (charakter, nr, zone): Die Runde, die dieses Ereignis enthaelt, hat diese Zone (spaetere Eintraege gehen vor).
    Gibt (runden, ohne_runde) zurueck; runden als dicts, ohne_runde zaehlt Loot und Muenzen ausserhalb jeder Runde."""
    hand = {(c, n): z for c, n, z in zonen_hand if z}
    teilen = {(c, n) for a, c, n in korrekturen if a == "teilen"}
    verbinden = {(c, n) for a, c, n in korrekturen if a == "verbinden"}
    fertig, ohne = [], dict(loot=0, kupfer=0, geheim=0)
    for charakter, liste in je_charakter.items():
        offline, afk = [], []
        lauf = draussen = None            # offener Dungeon-Run und offene Runde im Freien
        drin = None                       # Instanzkennung, solange der Charakter in einer Instanz ist
        aus_seit = afk_seit = None
        zone = unterzone = None
        vorher = None
        letzter_abbau = None

        def schliesse(r, ende, offline=offline, afk=afk):
            r.ende = ende
            fertig.append((r, offline, afk))

        def beende(r, t, neu_hier=False, offline=offline):
            """Schliesst die Runde im Freien r an ihrer letzten belegten Aktivitaet. Stehen an ihrem Ende Einsaetze der anderen
            Taetigkeit (_abspalten), werden sie eine eigene Runde; sie laeuft weiter, solange ihre Pause bis t nicht abgelaufen ist und
            bei t nicht zwingend Neues beginnt (neu_hier). Gibt die weiterlaufende Runde zurueck oder None."""
            neu = _abspalten(r, charakter, zone, unterzone)
            schliesse(r, r.letzte)
            if neu is None:
                return None
            if neu_hier or t - neu.letzte_eigen - _ueberlappung(offline, neu.letzte_eigen, t) > PAUSE[neu.art]:
                schliesse(neu, neu.letzte)
                return None
            return neu

        for e in liste:
            art, t, k = e["e"], e["zeit"], (charakter, e["nr"])
            if art in ("ein", "zone"):
                # Offline: seit dem Abmelden, oder (Absturz, kein Abmelden aufgezeichnet) seit dem letzten Ereignis vor einem frischen Login
                seit = aus_seit
                if seit is None and art == "ein" and e.get("login") == 1 and vorher is not None and t - vorher > 60:
                    seit = vorher
                if seit is not None:
                    offline.append((seit, t))
                    if afk_seit is not None:
                        afk.append((afk_seit, seit))
                        afk_seit = None
                aus_seit = None
                zone, unterzone = e.get("zone") or zone, e.get("sub")
                in_instanz = e.get("inst") == 1 and e.get("typ") in INSTANZEN
                kennung = (e.get("iid"), e.get("name")) if in_instanz else None
                if in_instanz:
                    if draussen is not None:
                        beende(draussen, t, True)
                        draussen = None
                    if lauf is not None:
                        weg = 0 if lauf.verlassen is None else t - lauf.verlassen - _ueberlappung(offline, lauf.verlassen, t)
                        weiter = lauf.instanz == kennung and not lauf.reset and k not in teilen and (weg <= RUECKKEHR or k in verbinden)
                        if not weiter:
                            schliesse(lauf, lauf.verlassen if lauf.verlassen is not None else lauf.letzte)
                            lauf = None
                        elif weg > 600:
                            lauf.unsicher = True                                          # laengere Abwesenheit: Grenze nicht sicher, Korrektur moeglich
                    if lauf is None:
                        lauf = _Runde("dungeon", charakter, e, e.get("name") or zone, None, kennung)
                    lauf.verlassen = None
                    lauf.nimm(e)
                elif lauf is not None and lauf.verlassen is None:
                    lauf.verlassen = t
                    lauf.letzte = max(lauf.letzte, t)
                drin = kennung
            elif art == "aus":
                aus_seit = t
                if lauf is not None and lauf.verlassen is None:
                    lauf.letzte = max(lauf.letzte, t)
            elif art == "afk":
                if e.get("an") == 1 and afk_seit is None:
                    afk_seit = t
                elif e.get("an") != 1 and afk_seit is not None:
                    afk.append((afk_seit, t))
                    afk_seit = None
            elif art == "reset":
                if lauf is not None and lauf.verlassen is not None:
                    lauf.reset = True
            elif art == "geheim":
                ohne["geheim"] += 1
            elif art in ("wurf", "abbau", "loot", "geld"):
                if art == "abbau":
                    letzter_abbau = t
                elif art == "loot" and not e.get("q") and e.get("w") != "p" and letzter_abbau is not None and t - letzter_abbau <= ABBAU_LOOT:
                    e = dict(e, q="abbau")       # Addon bis 0.11.0 und schnelles Pluendern: Herkunft aus der Zeit seit dem Abbau
                eigen_art = ART_VON.get(art) or (HERKUNFT.get(e.get("q")) if art == "loot" else None)   # Taetigkeit, zu der das Ereignis gehoert
                if drin is not None and lauf is not None:
                    if k in teilen:                                                       # von Hand geteilt: ab hier ein neuer Run derselben Instanz
                        schliesse(lauf, lauf.letzte)
                        lauf = _Runde("dungeon", charakter, e, lauf.zone, None, lauf.instanz)
                    lauf.nimm(e)                                                          # in der Instanz gehoert alles zum Run
                elif eigen_art is None:
                    if art == "geld":
                        ohne["kupfer"] += int(e.get("k") or 0)                            # Muenzen und Loot im Freien ohne Angeln oder Abbau: keine Runde
                    else:
                        ohne["loot"] += 1
                else:
                    if draussen is not None:
                        pause = t - draussen.letzte_eigen - _ueberlappung(offline, draussen.letzte_eigen, t)
                        if k in teilen or (pause > PAUSE[draussen.art] and k not in verbinden):
                            draussen = beende(draussen, t, k in teilen)                   # rueckwirkend an der letzten belegten Aktivitaet
                    if draussen is None:
                        draussen = _Runde(eigen_art, charakter, e, zone, unterzone)
                        draussen.nimm(e)
                    elif eigen_art == draussen.art:
                        draussen.nimm(e)
                    else:
                        draussen.nimm(e, eigen=False)                                     # Nebenfund der laufenden Runde
                        if einsaetze(draussen.fremd_in_folge) >= WECHSEL:                 # Vorkommen, nicht Schlaege
                            neu = _abspalten(draussen, charakter, zone, unterzone)        # dauerhafter Wechsel: neuer Abschnitt ab dem ersten davon
                            schliesse(draussen, draussen.letzte)
                            draussen = neu
            vorher = t
        # Ende der Aufzeichnung
        if afk_seit is not None:
            afk.append((afk_seit, aus_seit if aus_seit is not None else jetzt))
        if aus_seit is not None:
            offline.append((aus_seit, jetzt))
        if lauf is not None:
            if lauf.verlassen is not None:
                schliesse(lauf, lauf.verlassen)       # kehrt Rob binnen RUECKKEHR zurueck, setzt das naechste Rechnen den Run fort
            elif aus_seit is not None and jetzt - aus_seit > RUECKKEHR:
                schliesse(lauf, aus_seit)
            else:
                schliesse(lauf, None)                 # laeuft noch
        if draussen is not None:
            if jetzt - draussen.letzte_eigen - _ueberlappung(offline, draussen.letzte_eigen, jetzt) > PAUSE[draussen.art]:
                rest = beende(draussen, jetzt)
                if rest is not None:
                    schliesse(rest, None)             # die abgespaltenen Einsaetze laufen noch
            else:
                schliesse(draussen, None)
    runden = [_als_dict(r, offline, afk, jetzt, hand) for r, offline, afk in fertig]
    runden.sort(key=lambda r: (r["beginn"], r["erste_nr"]))
    return runden, ohne


def _als_dict(r, offline, afk, jetzt, hand=None):
    zone, unterzone, zonen, von_hand = _zone_der_runde(r, hand or {})
    ende = r.ende
    bis = ende if ende is not None else max(r.letzte, r.beginn)
    weg_offline = _ueberlappung(offline, r.beginn, bis)
    weg_afk = _ueberlappung(afk, r.beginn, bis)
    items, muenzen, wuerfe, abbau = {}, 0, 0, 0
    faenge, letzter_fang = 0, None
    for e, eigen in r.ereignisse:
        if e["e"] == "wurf":
            wuerfe += 1
        elif e["e"] == "abbau":
            abbau += 1
        elif e["e"] == "geld":
            muenzen += int(e.get("k") or 0)
        elif e["e"] == "loot":
            k = schluessel(e.get("l"))
            if not k:
                continue
            herkunft = HERKUNFT.get(e.get("q")) or ("loot" if e.get("w") != "p" else "erhalten")
            d = items.setdefault((k, herkunft), [0, 0, e["zeit"], e["zeit"]])
            d[0] += int(e.get("n") or 1)
            d[1] += 1
            d[3] = e["zeit"]
            if herkunft == "angeln":
                if letzter_fang is None or e["zeit"] - letzter_fang > 3:
                    faenge += 1                   # Meldungen binnen drei Sekunden gehoeren zu einem Fang
                letzter_fang = e["zeit"]
    eigene = {"angeln": "angeln", "bergbau": "bergbau"}.get(r.art)
    stueck = sum(v[0] for (_, h), v in items.items() if eigene is None or h == eigene)
    return dict(quell_id="%s:%d:%d" % (r.charakter, r.beginn, r.erste_nr), erste_nr=r.erste_nr, art=r.art, charakter=r.charakter, zone=zone, unterzone=unterzone,
                zonen=zonen, zone_von_hand=von_hand, beginn=r.beginn, ende=ende, letzte=r.letzte, aktiv_s=max(0, bis - r.beginn - weg_offline - weg_afk), offline_s=weg_offline, afk_s=weg_afk,
                auswuerfe=wuerfe if (wuerfe or r.art == "angeln") else None, faenge=faenge if r.art == "angeln" else None, abbau=abbau, stueck=stueck,
                muenzen=muenzen, nebenfunde=einsaetze([e for e, eigen in r.ereignisse if not eigen]), unsicher=1 if r.unsicher else 0,
                items=sorted((k, h, v[0], v[1], v[2], v[3]) for (k, h), v in items.items()), laengste_pause=_laengste_pause(r))


def _laengste_pause(r):
    """Das Ereignis nach der laengsten Pause der Runde: (nr, sekunden) oder None. Dort setzt 'teilen' an."""
    zeiten = [(e["zeit"], e["nr"]) for e, _ in r.ereignisse if e["e"] in ("wurf", "abbau", "loot", "ein")]
    beste = None
    for (a, _), (b, nr) in zip(zeiten, zeiten[1:]):
        if beste is None or b - a > beste[1]:
            beste = (nr, b - a)
    return beste if beste and beste[1] >= 120 else None


def korrekturen(con):
    try:
        return [(z[0], z[1], z[2]) for z in con.execute("SELECT art, charakter, nr FROM runde_korrektur WHERE zurueckgenommen IS NULL ORDER BY id")]
    except Exception:
        return []


def baue_neu(con, jetzt=None):
    """Rechnet alle Journal-Runden aus den gespeicherten Ereignissen neu und ersetzt sie in einer Transaktion. Verbindet danach
    Runden anderer Quellen (FishFry), die dieselbe Angelrunde beschreiben, damit sie einmal zaehlen. Gibt die Zahl der Runden zurueck."""
    jetzt = jetzt or dbm.jetzt()
    runden, ohne = bilde(ereignisse(con), jetzt, korrekturen(con), zonen_hand(con))
    with con:
        con.execute("UPDATE runde SET gehoert_zu=NULL WHERE gehoert_zu IS NOT NULL")
        alt = {z[0]: z[1] for z in con.execute("SELECT quell_id, bekannt_seit FROM runde WHERE quelle=?", (QUELLE,))}
        con.execute("DELETE FROM runde_item WHERE runde_id IN (SELECT id FROM runde WHERE quelle=?)", (QUELLE,))
        con.execute("DELETE FROM runde WHERE quelle=?", (QUELLE,))
        for r in runden:
            rid = con.execute(
                "INSERT INTO runde (quelle, quell_id, art, charakter, zone, unterzone, beginn, ende, letzte_aktivitaet, aktiv_s, auswuerfe, faenge, stueck, muenzen, nebenfunde, "
                "offline_s, afk_s, unsicher, erste_nr, teilbar_nr, bekannt_seit) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (QUELLE, r["quell_id"], r["art"], r["charakter"], r["zone"], r["unterzone"], r["beginn"], r["ende"], r["letzte"], r["aktiv_s"], r["auswuerfe"], r["faenge"],
                 r["stueck"], r["muenzen"], r["nebenfunde"], r["offline_s"], r["afk_s"], r["unsicher"], r["erste_nr"],
                 r["laengste_pause"][0] if r["laengste_pause"] else None, alt.get(r["quell_id"], jetzt))).lastrowid
            con.executemany("INSERT INTO runde_item (runde_id, item, herkunft, menge, beobachtungen, erste, letzte) VALUES (?,?,?,?,?,?,?)",
                            [(rid,) + i for i in r["items"]])
        # Dieselbe Angelrunde aus zwei Quellen: Die Runde der anderen Quelle haengt sich an die Journal-Runde, mit der sie sich am meisten ueberschneidet.
        for f in con.execute("SELECT id, charakter, beginn, COALESCE(ende, letzte_aktivitaet, beginn) FROM runde WHERE quelle<>? AND art='angeln'", (QUELLE,)).fetchall():
            beste = None
            for j in con.execute("SELECT id, beginn, COALESCE(ende, letzte_aktivitaet, beginn) FROM runde WHERE quelle=? AND art='angeln' AND charakter=?", (QUELLE, f[1])):
                gemeinsam = min(f[3], j[2]) - max(f[2], j[1])
                if gemeinsam > 0 and (beste is None or gemeinsam > beste[1]):
                    beste = (j[0], gemeinsam)
            if beste:
                con.execute("UPDATE runde SET gehoert_zu=? WHERE id=?", (beste[0], f[0]))
        dbm.meta_setze(con, "journal_ohne_runde", json.dumps(ohne))
        dbm.meta_setze(con, ZONEN_MEHRERE, json.dumps({r["quell_id"]: [list(z) for z in r["zonen"]] for r in runden if len(r["zonen"]) > 1}))
    return len(runden)


def zonen_hand(con):
    """Die Zonen von Hand: [(charakter, nr, zone)] in der Reihenfolge der Eingabe."""
    try:
        liste = json.loads(dbm.meta_lies(con, ZONE_HAND, "[]") or "[]")
    except (ValueError, TypeError):
        return []
    return [(x[0], x[1], x[2]) for x in liste if isinstance(x, list) and len(x) >= 3 and isinstance(x[1], int) and isinstance(x[2], str)]


def korrigiere_zone(con, charakter, nr, zone, jetzt):
    """Setzt die Zone der Runde, die Ereignis nr enthaelt (z. B. erste_nr der Runde), von Hand. Eine leere Zone nimmt die Korrektur
    zurueck; dann gilt wieder die Zone aus den Ereignissen. Nichts wird geloescht ausser dem einen Eintrag. Rechnet neu."""
    if not isinstance(nr, int) or not charakter:
        raise ValueError("Unbekannte Runde")
    zone = (zone or "").strip()[:80]
    with con:
        try:
            liste = json.loads(dbm.meta_lies(con, ZONE_HAND, "[]") or "[]")
        except (ValueError, TypeError):
            liste = []
        liste = [x for x in liste if isinstance(x, list) and len(x) >= 3 and not (x[0] == charakter and x[1] == nr)]
        if zone:
            liste.append([charakter, nr, zone, jetzt])
        dbm.meta_setze(con, ZONE_HAND, json.dumps(liste))
    return baue_neu(con, jetzt)


def zonen_anteile(con):
    """Runden mit Ereignissen in mehr als einer Zone: quell_id -> [(zone, anteil in Prozent)], meiste zuerst. Fuer Detail und Tooltip."""
    try:
        roh = json.loads(dbm.meta_lies(con, ZONEN_MEHRERE, "{}") or "{}")
    except (ValueError, TypeError):
        return {}
    aus = {}
    for qid, zonen in roh.items():
        gesamt = sum(n for _, n in zonen) or 1
        aus[qid] = [(z, int(round(n * 100.0 / gesamt))) for z, n in zonen]
    return aus


def korrigiere(con, art, charakter, nr, jetzt):
    """Haelt eine Korrektur fest ('teilen' oder 'verbinden' bei Ereignis nr) und rechnet neu. Dieselbe Korrektur ein zweites Mal
    nimmt sie zurueck."""
    if art not in ("teilen", "verbinden") or not isinstance(nr, int):
        raise ValueError("Unbekannte Korrektur")
    with con:
        alt = con.execute("SELECT id FROM runde_korrektur WHERE art=? AND charakter=? AND nr=? AND zurueckgenommen IS NULL", (art, charakter, nr)).fetchone()
        if alt:
            con.execute("UPDATE runde_korrektur SET zurueckgenommen=? WHERE id=?", (jetzt, alt[0]))
        else:
            con.execute("INSERT INTO runde_korrektur (art, charakter, nr, zeit) VALUES (?,?,?,?)", (art, charakter, nr, jetzt))
    return baue_neu(con, jetzt)
