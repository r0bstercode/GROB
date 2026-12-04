"""Versorgung, Stufe V7: gemessener Verbrauch je Raidabend, je Dungeon-Run und je Stunde draussen (Raidvorbereitung-Plan 4.3 R7, 7.1).

Gezaehlt wird nur, was das Addon als Benutzung gesehen hat (Journalzeile nutz: der Zauber eines Items aus den Taschen wurde
ausgeloest). Eine geaenderte Stueckzahl in den Taschen allein ist kein Verbrauch; sie steht als "unklar" da. Das Modul schreibt
nichts: weder in die Datenbank noch in versorgung.toml. Es zeigt "gemessen 9 je Abend, im Katalog stehen 12" und einen Vorschlag,
den Rob selbst in die Datei schreibt.

Abschnitte ("Sitzungen"), gebildet nur aus den Journal-Ereignissen (journal.ereignisse):
  raid      ein Raidabend. Alle Besuche von Raidinstanzen eines Charakters, zwischen denen weniger als ABEND_PAUSE liegt
            (Uhrzeit, Offline-Zeit zaehlt mit), gehoeren zu einem Abend: Verlassen und Zurueckkehren, Reload, ein zweiter Raid.
  dungeon   ein Run: Besuche derselben Instanz, zwischen denen hoechstens journal.RUECKKEHR aktive Zeit liegt und kein Reset.
  draussen  alles ausserhalb von Instanzen, je Charakter und Kalendertag (Ortszeit).
Was in einer kurzen Pause zwischen zwei Besuchen desselben Abends oder Runs geschieht (hoechstens journal.RUECKKEHR ohne
Offline-Zeit: Friedhof, Rueckweg, kurz in die Stadt), gehoert zum Abend. Laengere Pausen zaehlen als draussen.
Aktive Zeit (dauer_s): die Zeit zwischen den Ereignissen des Abschnitts ohne Offline- und AFK-Zeit, nach denselben Regeln wie
journal.py (Offline vom Abmelden bis zum naechsten Betreten, nach einem Absturz ab dem letzten Ereignis). Nach dem letzten
Ereignis der Aufzeichnung wird nichts gezaehlt.

Addon-Stand: Benutzungen schreibt das Addon erst ab 0.19.0. Woran das zu erkennen ist: Dieselbe Version schreibt nach jedem
Laden eine Zeile buffs. Ein Abschnitt, der mehr als eine Minute vor der ersten solchen Zeile eines Charakters beginnt, heisst
"alt" und zaehlt in keinem Mittelwert. Wer in einer Instanz ausloggt und erst nach ABEND_PAUSE dort wieder einloggt, beginnt
einen neuen Besuch (und damit einen neuen Abend oder Run).

Vorschlag je Item: Mittelwert plus eine Standardabweichung (Stichprobe) der Raidabende, aufgerundet, erst ab ZWEI_ABENDE.
Urteil: Katalog zu hoch, wenn er ueber dem Vorschlag liegt; zu niedrig, wenn er unter dem Mittelwert liegt; sonst passt.
"""

import math
import statistics
import time

from .. import rechenlauf
from . import journal

ABEND_PAUSE = 3 * 3600    # Raidbesuche, zwischen denen weniger liegt, gehoeren zu einem Raidabend
ZWEI_ABENDE = 2           # ab so vielen gemessenen Abenden gibt es einen Vorschlag und ein Urteil
EINHEIT_ART = {"Abend": "raid", "Run": "dungeon", "Stunde": "draussen"}


def _tag(t):
    return time.strftime("%Y-%m-%d", time.localtime(t))


def _zeitraeume(liste, jetzt):
    """Offline- und AFK-Zeiten eines Charakters, nach den Regeln aus journal.bilde."""
    offline, afk = [], []
    aus_seit = afk_seit = vorher = None
    for e in liste:
        art, t = e["e"], e["zeit"]
        if art in ("ein", "zone"):
            seit = aus_seit
            if seit is None and art == "ein" and e.get("login") == 1 and vorher is not None and t - vorher > 60:
                seit = vorher
            if seit is not None:
                offline.append((seit, t))
                if afk_seit is not None:
                    afk.append((afk_seit, seit))
                    afk_seit = None
            aus_seit = None
        elif art == "aus":
            aus_seit = t
        elif art == "afk":
            if e.get("an") == 1 and afk_seit is None:
                afk_seit = t
            elif e.get("an") != 1 and afk_seit is not None:
                afk.append((afk_seit, t))
                afk_seit = None
        vorher = t
    if afk_seit is not None:
        afk.append((afk_seit, aus_seit if aus_seit is not None else jetzt))
    if aus_seit is not None:
        offline.append((aus_seit, jetzt))
    return offline, afk


def _besuche(liste):
    """Instanzbesuche: je Ereignis die Nummer des Besuchs (oder None draussen) und die Besuche als dicts."""
    marke, besuche = [], []
    drin = None
    for i, e in enumerate(liste):
        if e["e"] in ("ein", "zone"):
            if e.get("inst") == 1 and e.get("typ") in journal.INSTANZEN:
                kennung = (e.get("typ"), e.get("iid"), e.get("name"))
                lange_weg = i > 0 and e["zeit"] - liste[i - 1]["zeit"] >= ABEND_PAUSE      # in der Instanz ausgeloggt, Stunden spaeter wieder da
                if drin is not None and (besuche[drin]["kennung"] != kennung or lange_weg):
                    besuche[drin]["bis"] = liste[i - 1]["zeit"] if lange_weg else e["zeit"]
                    drin = None
                if drin is None:
                    besuche.append(dict(kennung=kennung, art="raid" if e.get("typ") == "raid" else "dungeon",
                                        name=e.get("name") or e.get("zone") or "Instanz", von=e["zeit"], erst=i, letzt=i, bis=None))
                    drin = len(besuche) - 1
            else:
                if drin is not None:
                    besuche[drin]["bis"] = e["zeit"]
                drin = None
        if drin is not None:
            besuche[drin]["letzt"] = i
        marke.append(drin)
    for b in besuche:
        if b["bis"] is None:
            b["bis"] = liste[b["letzt"]]["zeit"]
    return marke, besuche


def _leere(art, name, charakter, alt):
    return dict(art=art, name=name, charakter=charakter, beginn=None, ende=None, dauer_s=0, tode=0, nutzung={}, mehrdeutig={},
                rest={}, verschwunden={}, besuche=0, alt=alt, namen=[], zonen=[])


@rechenlauf.gemerkt(kopie=True)
def _abende_des_journals(con, jetzt):
    """abende(journal.ereignisse(con), jetzt); in einem Rechenlauf (rechenlauf.einmal) nur einmal gerechnet, jeder Aufrufer bekommt
    eine eigene Kopie (auswertung schreibt in die Abschnitte)."""
    return abende(journal.ereignisse(con), jetzt)


def abende(je_charakter, jetzt):
    """Abschnitte (Raidabende, Runs, Tage draussen) aus den Journal-Ereignissen je Charakter. Liste von dicts:
    art, name, charakter, beginn, ende, dauer_s, tode, nutzung {item: n}, mehrdeutig {item: n}, rest {item: Stueck danach},
    verschwunden {item: Stueck, die ohne gesehene Benutzung aus den Taschen gingen}, besuche, alt (vor Addon 0.19.0)."""
    aus = []
    for charakter, liste in je_charakter.items():
        if not liste:
            continue
        offline, afk = _zeitraeume(liste, jetzt)
        marke, besuche = _besuche(liste)
        erster_buffs = next((e["zeit"] for e in liste if e["e"] == "buffs"), None)
        resets = [e["zeit"] for e in liste if e["e"] == "reset"]

        # Besuche zu Abenden und Runs verbinden. Geprueft wird nur der unmittelbar vorige Besuch.
        sitzung_von = []                   # je Besuch: Nummer der Sitzung
        sitzungen = []
        for n, b in enumerate(besuche):
            v = besuche[n - 1] if n else None
            dazu = False
            if v is not None:
                if b["art"] == "raid" and v["art"] == "raid":
                    dazu = b["von"] - v["bis"] < ABEND_PAUSE
                elif b["art"] == "dungeon" and v["kennung"] == b["kennung"]:
                    weg = b["von"] - v["bis"] - journal._ueberlappung(offline, v["bis"], b["von"])
                    dazu = weg <= journal.RUECKKEHR and b["von"] - v["bis"] < ABEND_PAUSE and not any(v["bis"] <= r <= b["von"] for r in resets)
            if dazu:
                s = sitzung_von[-1]
            else:
                sitzungen.append(_leere(b["art"], b["name"], charakter, erster_buffs is None or erster_buffs > b["von"] + 60))
                s = len(sitzungen) - 1
            sitzung_von.append(s)
            sitzungen[s]["besuche"] += 1
            if b["name"] not in sitzungen[s]["namen"]:
                sitzungen[s]["namen"].append(b["name"])

        # Jedes Ereignis bekommt seine Sitzung: im Besuch dessen Sitzung; in einer kurzen Pause zwischen zwei Besuchen derselben
        # Sitzung ebenfalls; sonst der Tag draussen.
        ziel = [sitzung_von[m] if m is not None else None for m in marke]
        for n in range(1, len(besuche)):
            if sitzung_von[n] == sitzung_von[n - 1]:
                v, b = besuche[n - 1], besuche[n]
                if b["von"] - v["bis"] - journal._ueberlappung(offline, v["bis"], b["von"]) <= journal.RUECKKEHR:
                    for i in range(v["letzt"] + 1, b["erst"]):
                        ziel[i] = sitzung_von[n]
        draussen = {}
        for i, e in enumerate(liste):
            if ziel[i] is None:
                alt = erster_buffs is None or e["zeit"] < erster_buffs - 60
                k = (_tag(e["zeit"]), alt)
                if k not in draussen:
                    sitzungen.append(_leere("draussen", None, charakter, alt))
                    draussen[k] = len(sitzungen) - 1
                ziel[i] = draussen[k]

        # Zeiten, Tode, Benutzungen
        for i, e in enumerate(liste):
            s = sitzungen[ziel[i]]
            t = e["zeit"]
            s["beginn"] = t if s["beginn"] is None else min(s["beginn"], t)
            s["ende"] = t if s["ende"] is None else max(s["ende"], t)
            if i + 1 < len(liste):
                bis = liste[i + 1]["zeit"]
                s["dauer_s"] += max(0, bis - t - journal._ueberlappung(offline, t, bis) - journal._ueberlappung(afk, t, bis))
            if s["art"] == "draussen" and e["e"] in ("ein", "zone") and e.get("zone") and e["zone"] not in s["zonen"]:
                s["zonen"].append(e["zone"])
            if e["e"] == "tod":
                s["tode"] += 1
            elif e["e"] == "nutz" and isinstance(e.get("l"), int) and not isinstance(e.get("l"), bool):
                l, rest = e["l"], e.get("t") if isinstance(e.get("t"), int) else None
                if e.get("mehr") == 1:
                    s["mehrdeutig"][l] = s["mehrdeutig"].get(l, 0) + 1
                else:
                    s["nutzung"][l] = s["nutzung"].get(l, 0) + 1
                    vorher = s["rest"].get(l)
                    if vorher is not None and rest is not None and rest < vorher - 1:
                        s["verschwunden"][l] = s["verschwunden"].get(l, 0) + vorher - 1 - rest
                if rest is not None:
                    s["rest"][l] = rest
        # Das Ende eines Instanzabschnitts ist das Verlassen (das Ereignis danach gehoert schon nach draussen)
        for n, b in enumerate(besuche):
            s = sitzungen[sitzung_von[n]]
            s["ende"] = max(s["ende"], b["bis"])
        for s in sitzungen:
            if s["art"] == "draussen":
                z = s.pop("zonen")
                s["name"] = ", ".join(z[:3]) + (" und weitere" if len(z) > 3 else "") if z else "draußen"
            else:
                s.pop("zonen")
                s["name"] = " + ".join(s["namen"])
            s.pop("namen")
            if s["art"] != "draussen" or s["dauer_s"] > 0 or s["nutzung"] or s["mehrdeutig"] or s["tode"]:
                aus.append(s)
    aus.sort(key=lambda s: (s["beginn"], s["charakter"]))
    return aus


# ---------------------------------------------------------------------------
# Auswertung gegen den Katalog
# ---------------------------------------------------------------------------

def _itemnamen(con, nummern):
    if not nummern:
        return {}
    try:
        return {int(z[0][2:]): z[1] for z in con.execute(
            "SELECT s.schluessel, i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel IN (%s)" % ",".join("?" * len(nummern)),
            ["i:%d" % n for n in nummern]) if z[1]}
    except Exception:
        return {}


def _zahltext(x):
    if x is None:
        return "–"
    return str(int(x)) if float(x).is_integer() else ("%.1f" % x).replace(".", ",")


def _stand(con, konfig, jetzt, stand):
    if stand is not None:
        return stand, []
    from . import versorgung
    try:
        return versorgung.stand(con, konfig, jetzt), []
    except Exception as f:
        return dict(items=[], profile=[], summe={}, allgemein={}, fehler=[]), ["Der Katalog lässt sich gerade nicht lesen (%s). Verbrauch steht ohne Preise da." % f]


def _vergleich(katalog, werte, kennung):
    """Mittelwert, Spanne, Vorschlag, Urteil und Satz aus den gemessenen Werten je Raidabend."""
    n = len(werte)
    mittel = statistics.mean(werte) if n else None
    spanne = (min(werte), max(werte)) if n else None
    vorschlag = int(math.ceil(round(mittel + statistics.stdev(werte), 9))) if n >= ZWEI_ABENDE else None
    eintragen = " Vorschlag: in versorgung.toml unter verbrauch %s = %%d eintragen." % kennung
    if n == 0:
        return mittel, spanne, vorschlag, "zu wenig Abende", "Noch kein Raidabend gemessen. Im Katalog stehen %s je Abend." % _zahltext(katalog)
    if sum(werte) == 0:
        text = "%s nie benutzt. Im Katalog stehen %s je Abend." % ("Am gemessenen Abend" if n == 1 else "An %d gemessenen Abenden" % n, _zahltext(katalog))
        if n >= ZWEI_ABENDE and katalog:
            text += eintragen % 0
        return mittel, spanne, vorschlag, "nie benutzt", text
    satz = "Gemessen %s je Abend, im Katalog stehen %s" % (_zahltext(mittel), _zahltext(katalog))
    if n < ZWEI_ABENDE:
        return mittel, spanne, vorschlag, "zu wenig Abende", satz + ". Für einen Vorschlag braucht es %d gemessene Abende." % ZWEI_ABENDE
    if katalog > vorschlag:
        urteil = "Katalog zu hoch"
    elif katalog < mittel:
        urteil = "Katalog zu niedrig"
    else:
        urteil = "passt"
    text = satz + " (an %d Abenden %d bis %d)." % (n, spanne[0], spanne[1])
    if urteil != "passt":
        text += eintragen % vorschlag
    return mittel, spanne, vorschlag, urteil, text


def auswertung(con, konfig, jetzt, stand=None, je_charakter=None):
    """Gemessener Verbrauch gegen den Katalog. stand: Ergebnis von versorgung.stand; je_charakter: journal.ereignisse.
    Ohne Angabe wird beides hier gelesen. Gibt dict(abende, je_item, andere, summe, unklar, fehler) zurueck; nie eine Ausnahme
    wegen fehlender Daten."""
    stand, fehler = _stand(con, konfig, jetzt, stand)
    fehler = list(stand.get("fehler") or ()) + fehler
    if je_charakter is None:
        je_charakter = journal.ereignisse(con)
        sitzungen = _abende_des_journals(con, jetzt)       # dieselben Ereignisse; im Rechenlauf einmal fuer alle Aufrufer
    else:
        sitzungen = abende(je_charakter, jetzt)
    katalog = {i["item_id"]: i for i in stand.get("items") or () if isinstance(i.get("item_id"), int)}
    benutzt = {l for s in sitzungen for l in list(s["nutzung"]) + list(s["mehrdeutig"])}
    namen = _itemnamen(con, sorted(benutzt - set(katalog)))

    def name(l):
        return katalog[l]["name"] if l in katalog else namen.get(l, "Item %d" % l)

    def preis(l):
        p = katalog.get(l, {}).get("preis")
        return p if isinstance(p, int) else None

    for s in sitzungen:
        zeilen = []
        for l, n in sorted(s["nutzung"].items(), key=lambda x: name(x[0])):
            p = preis(l)
            zeilen.append(dict(item_id=l, name=name(l), benutzt=n, je_stunde=(n * 3600.0 / s["dauer_s"]) if s["dauer_s"] > 0 else None,
                               preis=p, kosten=n * p if p is not None else None, im_katalog=l in katalog))
        s["zeilen"] = zeilen
        s["kosten"] = sum(z["kosten"] for z in zeilen if z["kosten"] is not None)

    raid = [s for s in sitzungen if s["art"] == "raid" and not s["alt"]]
    profile = {}
    for p in stand.get("profile") or ():
        if p.get("einheit") not in profile or p.get("haupt"):
            profile[p.get("einheit")] = p                       # je Einheit die erste, die Hauptaktivitaet geht vor
    raidkennung = profile.get("Abend", {}).get("kennung") or "raid"
    je_item = []
    gesehen_raid = {l for s in raid for l in s["nutzung"]}
    for l in sorted(set(i for i, x in katalog.items() if (x.get("je_abend") or 0) > 0) | gesehen_raid, key=name):
        k = katalog.get(l)
        kat = float(k.get("je_abend") or 0) if k else 0.0
        werte = [s["nutzung"].get(l, 0) for s in raid]
        mittel, spanne, vorschlag, urteil, text = _vergleich(kat, werte, raidkennung)
        if not k:
            text += " Das Item steht nicht im Katalog."
        je_item.append(dict(item_id=l, name=name(l), platz=k.get("platz") if k else None, katalog_je_abend=kat, gemessen_je_abend=mittel,
                            abende=len(werte), spanne=spanne, vorschlag=vorschlag, urteil=urteil, text=text, im_katalog=bool(k)))

    # Dungeon und draussen: gemessen je Run und je Stunde neben dem Katalogwert, ohne Urteil
    andere = []
    for einheit, art in (("Run", "dungeon"), ("Stunde", "draussen")):
        p = profile.get(einheit)
        ss = [s for s in sitzungen if s["art"] == art and not s["alt"]]
        if not ss and not p:
            continue
        einheiten = len(ss) if art == "dungeon" else sum(s["dauer_s"] for s in ss) / 3600.0
        summe = {}
        for s in ss:
            for l, n in s["nutzung"].items():
                summe[l] = summe.get(l, 0) + n
        kennung = p.get("kennung") if p else None
        ids = set(summe) | {l for l, x in katalog.items() if kennung and (x.get("verbrauch") or {}).get(kennung)}
        for l in sorted(ids, key=name):
            kat = (katalog.get(l, {}).get("verbrauch") or {}).get(kennung) if kennung else None
            gemessen = (summe.get(l, 0) / einheiten) if einheiten > 0 else None
            andere.append(dict(art=art, einheit=einheit, profil=p.get("name") if p else None, item_id=l, name=name(l), benutzt=summe.get(l, 0),
                               einheiten=einheiten, gemessen=gemessen, katalog=kat, im_katalog=l in katalog))

    kosten = [s["kosten"] for s in raid]
    summe = dict(abende=len(raid), kosten_je_abend=int(round(statistics.mean(kosten))) if kosten else None,
                 katalog_kosten_je_abend=int((stand.get("summe") or {}).get("kosten_je_abend") or 0))

    # Was das Programm nicht wissen kann
    unklar = []
    mehr = {}
    for s in sitzungen:
        for l, n in s["mehrdeutig"].items():
            mehr[l] = mehr.get(l, 0) + n
    for l, n in sorted(mehr.items(), key=lambda x: name(x[0])):
        unklar.append("%s: %d %s nicht eindeutig. Mehrere Items in den Taschen tragen denselben Zauber; welches benutzt wurde, weiß das Programm nicht. "
                      "Diese Benutzungen zählen nicht mit." % (name(l), n, "Benutzung war" if n == 1 else "Benutzungen waren"))
    weg = {}
    for s in sitzungen:
        for l, n in s["verschwunden"].items():
            weg[l] = weg.get(l, 0) + n
    for l, n in sorted(weg.items(), key=lambda x: name(x[0])):
        unklar.append("%s: %d Stück sind ohne gesehene Benutzung aus den Taschen verschwunden (verkauft, verschickt, gelöscht oder benutzt, "
                      "ohne dass das Addon es sah). Sie zählen nicht als Verbrauch." % (name(l), n))
    alt = [s for s in sitzungen if s["alt"] and s["art"] in ("raid", "dungeon")]
    if alt:
        unklar.append("%d %s vor Addon 0.19.0 aufgezeichnet. Damals schrieb das Addon keine Benutzungen; %s in keinem Mittelwert." % (
            len(alt), "Instanzbesuch wurde" if len(alt) == 1 else "Instanzbesuche wurden", "er steht" if len(alt) == 1 else "sie stehen"))
    if not any(e["e"] == "buffs" for liste in je_charakter.values() for e in liste):
        unklar.append("Das Journal enthält noch keine Zeile von Addon 0.19.0 oder neuer. Benutzungen werden erst ab dieser Version gesehen.")
    if any(s["art"] == "draussen" and not s["alt"] for s in sitzungen):
        unklar.append("Draußen zählt jede Spielstunde außerhalb von Instanzen, auch Zeit in der Stadt. Der Wert je Farmstunde ist deshalb eher zu niedrig.")
    if any(s["nutzung"] for s in raid):
        unklar.append("Was du vor dem Betreten des Raids trinkst (zum Beispiel am Eingang), zählt als draußen, nicht zum Raidabend.")
    return dict(abende=sitzungen, je_item=je_item, andere=andere, summe=summe, unklar=unklar, fehler=fehler)


# ---------------------------------------------------------------------------
# Vor dem Raid: was in die Taschen muss
# ---------------------------------------------------------------------------

def raidcharakter(con, konfig, je_charakter=None, jetzt=None):
    """Der Charakter, der raidet: der mit den meisten Raidabenden im Journal, sonst der reichste (wie investition.gold ohne
    Einstellung; [investition] charakter nennt den, der einkauft, und das ist oft ein Bankcharakter). Gibt (name ohne Realm
    oder None, grund) zurueck."""
    try:
        from . import vorlagen
        name = vorlagen.raidcharakter(con, konfig)
    except Exception:
        name = None
    if name:
        return name, "%s ist Besitzer des Profils mit der Hauptaktivität (Abende)." % name
    jetzt = jetzt or int(time.time())
    zaehl = {}
    for s in (abende(je_charakter, jetzt) if je_charakter is not None else _abende_des_journals(con, jetzt)):
        if s["art"] == "raid":
            zaehl[s["charakter"].split("-")[0]] = zaehl.get(s["charakter"].split("-")[0], 0) + 1
    if zaehl:
        name = max(sorted(zaehl), key=lambda c: zaehl[c])
        return name, "%s war an den meisten Raidabenden dabei (%d)." % (name, zaehl[name])
    try:
        from . import besuch
        je = besuch.gold_je_charakter(con)
    except Exception:
        je = {}
    if je:
        name = max(sorted(je), key=lambda c: je[c][0]).split("-")[0]
        return name, "Noch kein Raidabend gemessen. Genommen ist der Charakter mit dem meisten Gold: %s." % name
    return None, "Kein Charakter bekannt: weder Raidabende noch ein Goldstand."


def fuer_taschen(con, konfig, jetzt, stand=None, charakter=None):
    """Taschencheck vor dem Raid: je Katalogitem mit Raidverbrauch dict(item_id, name, je_abend, in_taschen, anderswo, fehlt, text,
    charakter). Bestand laut der geltenden Aufnahme je Charakter (bestandswahl; versorgung.bestand_alle ueber stand['items'][...]['orte'])."""
    stand, _ = _stand(con, konfig, jetzt, stand)
    if charakter is None:
        charakter, _ = raidcharakter(con, konfig, jetzt=jetzt)
    aus = []
    for i in stand.get("items") or ():
        je = i.get("je_abend") or 0
        if je <= 0:
            continue
        noetig = int(math.ceil(round(je, 9)))
        taschen, anderswo = 0, {}
        for (c, ort), n in (i.get("orte") or {}).items():
            kurz = str(c).split("-")[0]
            if charakter and kurz == charakter and ort == "tasche":
                taschen += n
            elif ort != "auktion":
                anderswo[(kurz, ort)] = anderswo.get((kurz, ort), 0) + n
        fehlt = max(0, noetig - taschen)
        wo = ", ".join("%d %s %s" % (n, "liegt" if n == 1 else "liegen", _ort_text(c, o, charakter)) for (c, o), n in sorted(anderswo.items(), key=lambda x: -x[1]))
        if fehlt == 0:
            text = "Genug in den Taschen: %d da, %d für einen Abend." % (taschen, noetig)
        else:
            text = "Für einen Abend %s %d %s in den Taschen" % ("fehlt" if fehlt == 1 else "fehlen", fehlt, i.get("name"))
            text += ("; " + wo + ".") if wo else ". Sonst liegt keins da: kaufen oder herstellen."
            rest = fehlt - sum(anderswo.values())
            if wo and rest > 0:
                text += " Auch mit allem zusammen fehlen noch %d." % rest
        aus.append(dict(item_id=i.get("item_id"), name=i.get("name"), platz=i.get("platz"), qualitaet=i.get("qualitaet"), je_abend=je, noetig=noetig,
                        in_taschen=taschen, anderswo=anderswo, fehlt=fehlt, text=text, charakter=charakter))
    aus.sort(key=lambda x: (x["fehlt"] == 0, x["name"] or ""))
    return aus


ORT = {"tasche": "in den Taschen", "bank": "auf der Bank", "post": "in der Post"}


def _ort_text(c, ort, selbst):
    wo = ORT.get(ort, ort)
    return wo if c == selbst else "bei %s %s" % (c, wo)


def taschen_zeit(con, charakter):
    """Zeit der neuesten Bestandsaufnahme dieses Charakters (eigene Erfassung oder Syndicator), oder None."""
    if not charakter:
        return None
    try:
        z = con.execute("SELECT MAX(bekannt_seit) FROM bestand_aufnahme WHERE quelle IN ('eigen','syndicator') AND (charakter=? OR charakter LIKE ?)",
                        (charakter, charakter + "-%")).fetchone()
        return z[0] if z else None
    except Exception:
        return None
