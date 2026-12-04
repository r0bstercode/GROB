"""Rezepte aller Berufe aus FojjiCore_Professions\\Data\\Recipes.lua (Plan 16.2). Die Datei gehoert dem Addon. Hier wird nur gelesen.

Aufbau: unter D.recipes je Beruf ein Block ["alchemy"] = { ... } mit einem Rezept je Zeile:
  {s=<Zauber>,n="<Name>",i=<Produkt>,k={<Fertigkeit, vier Stufen>},m="<Herkunft>",c=<Ausbeute>,rg={<Item>,<Menge>,...},...}
Es ist Lua-Code, keine SavedVariables-Datei; gelesen werden nur diese Zeilen, ausgefuehrt wird nichts.
Die Rezepte stehen in rezept_alle und rezept_alle_zutat. Was Rob selbst kann, steht weiter in rezept (aus FojjiCore.lua).
Ersetzt eine neue Datei die alte, bleibt die alte Fassung mit ihrem Daten-Build in rezept_alle_archiv.
Fuers Berufsleveln bleiben alle vier Skillstufen (k: orange, gelb, gruen, grau) und die Herkunft (m, b, cost, src, rp) erhalten.
"""

import json
import re

from ..daten import db as dbm

QUELLE = "rezeptdatei"
RE_BERUF = re.compile(r'^\s*\["([a-z-]+)"\]\s*=\s*\{\s*$')
RE_REZEPT = re.compile(r'^\s*\{s=(\d+),n="((?:[^"\\]|\\.)*)"(.*)\},?\s*$')
RE_BUILD = re.compile(r'^D\.build\s*=\s*"([^"]+)"')


def lies(text):
    """Gibt (rezepte, build) zurueck. rezepte: Liste dicts zauber, beruf, name, produkt, ausbeute, fertigkeit (orange), gelb, gruen,
    grau, zutaten{item: menge}, herkunft, rezept_item, lernkosten, lern_hinweis (herkunft())."""
    beruf, build, aus = None, None, []
    for zeile in text.splitlines():
        m = RE_REZEPT.match(zeile)
        if m and beruf:
            rest = m.group(3)
            produkt = re.search(r",i=(\d+)", rest)
            ausbeute = re.search(r",c=(\d+)", rest)
            stufen = re.search(r",k=\{([\d,]*)\}", rest)
            k = [int(x) for x in stufen.group(1).split(",") if x] if stufen else []
            k = (k + [None] * 4)[:4]
            rg = re.search(r",rg=\{([\d,]*)\}", rest)
            zahlen = [int(x) for x in rg.group(1).split(",") if x] if rg else []
            zutaten = {}
            for i in range(0, len(zahlen) - 1, 2):
                zutaten["i:%d" % zahlen[i]] = zutaten.get("i:%d" % zahlen[i], 0) + zahlen[i + 1]
            d = dict(zauber=int(m.group(1)), beruf=beruf, name=m.group(2).replace('\\"', '"'), produkt=("i:%s" % produkt.group(1)) if produkt else None,
                     ausbeute=int(ausbeute.group(1)) if ausbeute else 1, fertigkeit=k[0], gelb=k[1], gruen=k[2], grau=k[3], zutaten=zutaten)
            d.update(herkunft(rest))
            aus.append(d)
            continue
        b = RE_BERUF.match(zeile)
        if b:
            beruf = b.group(1)
            continue
        v = RE_BUILD.match(zeile)
        if v:
            build = v.group(1)
    return aus, build


RE_QUELLE = re.compile(r'\{"(vendor|drop|quest|world|object)",([^{}]*)\}')
RE_FELD = re.compile(r'"(?:[^"\\]|\\.)*"|[^,]+')
HERKUNFT_WORT = {"automatisch": "kann jeder mit dem Beruf", "lehrer": "beim Lehrer", "haendler": "beim Händler", "beute": "Beute (Drop)",
                 "quest": "aus einer Quest", "fund": "Fund in der Welt", "unbekannt": "Herkunft unbekannt"}


def herkunft(rest):
    """Herkunft eines Rezepts aus dem Rest seiner Zeile: m="a" automatisch, m="t" beim Lehrer (cost=Kupfer), m="b" ein Rezept als
    Gegenstand (b=<Item>), dessen Quellen in src stehen: vendor (Feld 6: Preis in Kupfer, Feld 9: andere Waehrung), drop/world, quest,
    object. rp={Fraktion,Stufe}: Ruf noetig. Gibt dict(herkunft, rezept_item, lernkosten, lern_hinweis) zurueck."""
    m = re.search(r',m="([a-z])"', rest)
    art = m.group(1) if m else None
    b = re.search(r",b=(\d+)", rest)
    cost = re.search(r",cost=(\d+)", rest)
    aus = dict(herkunft="unbekannt", rezept_item=("i:%s" % b.group(1)) if b else None, lernkosten=None, lern_hinweis=None)
    hinweise = []
    if art == "a":
        aus["herkunft"] = "automatisch"
    elif art == "t":
        aus["herkunft"] = "lehrer"
        aus["lernkosten"] = int(cost.group(1)) if cost else None
    else:
        arten, preise = [], []
        for q in RE_QUELLE.finditer(rest):
            arten.append(q.group(1))
            if q.group(1) == "vendor":
                felder = [f.strip() for f in RE_FELD.findall(q.group(2))]
                if len(felder) > 4 and felder[4].isdigit():
                    preise.append(int(felder[4]))
                if len(felder) > 7 and felder[7].startswith('"'):
                    waehrung = felder[7].strip('"')
                    if waehrung not in hinweise:
                        hinweise.append(waehrung)
        if "vendor" in arten:
            aus["herkunft"] = "haendler"
            aus["lernkosten"] = min(preise) if preise else None
        elif "drop" in arten or "world" in arten:
            aus["herkunft"] = "beute"
        elif "quest" in arten:
            aus["herkunft"] = "quest"
        elif "object" in arten:
            aus["herkunft"] = "fund"
    if re.search(r",rp=\{", rest):
        hinweise.insert(0, "Ruf nötig")
    aus["lern_hinweis"] = "; ".join(hinweise)[:120] or None
    return aus


def archiviere(con, jetzt):
    """Kopiert die heutige Fassung von rezept_alle (mit Zutaten als JSON) nach rezept_alle_archiv. Gibt die Zahl der Rezepte zurueck."""
    zutaten = {}
    for z in con.execute("SELECT zauber, item, menge FROM rezept_alle_zutat"):
        zutaten.setdefault(z[0], {})[z[1]] = z[2]
    zeilen = [(jetzt, z["daten_build"], z["zauber"], z["beruf"], z["name"], z["produkt"], z["ausbeute"], z["fertigkeit"], z["bekannt_seit"],
               json.dumps(zutaten.get(z["zauber"], {}), sort_keys=True)) for z in con.execute("SELECT * FROM rezept_alle")]
    con.executemany("INSERT OR IGNORE INTO rezept_alle_archiv (ersetzt, daten_build, zauber, beruf, name, produkt, ausbeute, fertigkeit, bekannt_seit, zutaten) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)", zeilen)
    return len(zeilen)


def nachlesen_noetig(con):
    """True, wenn rezept_alle Rezepte ohne Herkunft hat: die Spalten fuers Berufsleveln wurden gerade nachgetragen (db.UMBAU_SPALTEN),
    die bekannte Datei muss einmal neu gelesen werden. Danach hat jedes Rezept eine Herkunft (mindestens "unbekannt")."""
    try:
        return con.execute("SELECT 1 FROM rezept_alle WHERE herkunft IS NULL LIMIT 1").fetchone() is not None
    except Exception:
        return False


def verarbeite(con, konfig, gelesen, jetzt=None, pfad=None):
    jetzt = jetzt or dbm.jetzt()
    pfad = str(pfad or konfig.rezeptdatei)
    bekannt = con.execute("SELECT id, ergebnis, hinweis FROM datei_version WHERE pfad=? AND sha256=?", (pfad, gelesen.sha256)).fetchone()
    nachlesen = bekannt is not None and bekannt["ergebnis"] == "ok" and nachlesen_noetig(con)
    if bekannt is not None and not nachlesen:
        with con:
            con.execute("UPDATE datei_version SET zuletzt_gesehen=? WHERE id=?", (jetzt, bekannt["id"]))
        return dict(ergebnis="bekannt" if bekannt["ergebnis"] == "ok" else bekannt["ergebnis"], hinweis=bekannt["hinweis"])
    grund = None
    try:
        rezepte, build = lies(gelesen.daten.decode("utf8"))
        if len(rezepte) < 100:
            grund = "nur %d Rezepte gefunden; die Datei hat vermutlich einen anderen Aufbau" % len(rezepte)
    except UnicodeDecodeError:
        rezepte, build, grund = [], None, "Datei ist nicht in UTF-8"
    if nachlesen and grund:
        # Dieselbe Datei war schon einmal gut; dann bleibt der alte Stand stehen
        dbm.melde(con, QUELLE, "warnung", "Recipes.lua liess sich nicht neu lesen: %s" % grund, jetzt)
        return dict(ergebnis="bekannt", hinweis=bekannt["hinweis"])
    with con:
        if nachlesen:
            con.execute("UPDATE datei_version SET zuletzt_gesehen=? WHERE id=?", (jetzt, bekannt["id"]))
        else:
            con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis, hinweis) VALUES (?,?,?,?,?,?,?,?,?)",
                        (QUELLE, pfad, gelesen.sha256, gelesen.groesse, gelesen.mtime, jetzt, jetzt, "abgewiesen" if grund else "ok",
                         grund or "%d Rezepte, davon %d mit Produkt, Daten-Build %s" % (len(rezepte), sum(1 for r in rezepte if r["produkt"]), build)))
        if grund:
            dbm.melde(con, QUELLE, "warnung", "Recipes.lua abgewiesen: %s" % grund, jetzt)
            return dict(ergebnis="abgewiesen", hinweis=grund)
        # Die Datei ist der ganze Stand: ersetzen. Wann ein Rezept zuerst gesehen wurde, bleibt erhalten. Die bisherige Fassung
        # wandert vorher mit ihrem Build nach rezept_alle_archiv (H9: ein Patch soll alte Rezepte nicht spurlos ersetzen). Beim
        # Nachlesen derselben Datei (neue Spalten) gibt es keine neue Fassung, also nichts zu archivieren.
        if not nachlesen:
            archiviere(con, jetzt)
        alt = {z[0]: z[1] for z in con.execute("SELECT zauber, bekannt_seit FROM rezept_alle")}
        con.execute("DELETE FROM rezept_alle_zutat")
        con.execute("DELETE FROM rezept_alle")
        con.executemany("INSERT OR REPLACE INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, stufe_gelb, stufe_gruen, stufe_grau, herkunft, "
                        "rezept_item, lernkosten, lern_hinweis, daten_build, bekannt_seit) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        [(r["zauber"], r["beruf"], r["name"], r["produkt"], r["ausbeute"], r["fertigkeit"], r["gelb"], r["gruen"], r["grau"], r["herkunft"],
                          r["rezept_item"], r["lernkosten"], r["lern_hinweis"], build, alt.get(r["zauber"], jetzt)) for r in rezepte])
        con.executemany("INSERT OR REPLACE INTO rezept_alle_zutat (zauber, item, menge) VALUES (?,?,?)",
                        [(r["zauber"], item, menge) for r in rezepte for item, menge in r["zutaten"].items()])
    return dict(ergebnis="ok", hinweis="%d Rezepte, Daten-Build %s%s" % (len(rezepte), build, ", neu gelesen fürs Berufsleveln" if nachlesen else ""))


def beziehungen(con, schluessel):
    """Rezeptbeziehungen eines Items: (hergestellt_durch, steckt_in). Je Eintrag zauber, beruf, name, produkt, ausbeute, menge, kann (bool)."""
    kann = {z[0] for z in con.execute("SELECT DISTINCT zauber FROM rezept_kann")}
    her = [dict(zauber=z["zauber"], beruf=z["beruf"], name=z["name"], produkt=z["produkt"], ausbeute=z["ausbeute"], fertigkeit=z["fertigkeit"], kann=z["zauber"] in kann)
           for z in con.execute("SELECT * FROM rezept_alle WHERE produkt=? ORDER BY beruf, name", (schluessel,))]
    drin = [dict(zauber=z["zauber"], beruf=z["beruf"], name=z["name"], produkt=z["produkt"], ausbeute=z["ausbeute"], menge=z["menge"], kann=z["zauber"] in kann)
            for z in con.execute("SELECT r.*, t.menge FROM rezept_alle_zutat t JOIN rezept_alle r ON r.zauber=t.zauber WHERE t.item=? ORDER BY r.beruf, r.name", (schluessel,))]
    return her, drin
