"""Bekannte Rezepte aus FojjiCore.lua (FojjiCoreDB.professions). Plan 6.3 und 16.2.

Je Charakter und Beruf eine Liste mit Zauber-ID, Name, Produkt, Ausbeute und Zutaten als Paare aus Item-ID und Menge.
Die Datei gehoert dem Spiel. Hier wird nur gelesen.
"""

from ..daten import db as dbm
from . import lua_tabelle

QUELLE = "fojji"


def lies_rezepte(globale):
    """Gibt eine Liste dicts zurueck: zauber, beruf, name, produkt, ausbeute, zutaten{item: menge}, charakter."""
    wurzel = globale.get("FojjiCoreDB")
    berufe = wurzel.get("professions") if isinstance(wurzel, dict) else None
    if not isinstance(berufe, dict):
        return None
    aus = []
    for charakter, je_beruf in berufe.items():
        if not isinstance(je_beruf, dict):
            continue
        for beruf, b in je_beruf.items():
            liste = b.get("list") if isinstance(b, dict) else None
            if not isinstance(liste, dict):
                continue
            for r in liste.values():
                if not isinstance(r, dict) or not isinstance(r.get("spell"), int) or not isinstance(r.get("item"), int):
                    continue
                zutaten = {}
                for z in (r.get("reagents") or {}).values():
                    if isinstance(z, dict) and isinstance(z.get(1), int) and isinstance(z.get(2), int):
                        zutaten["i:%d" % z[1]] = zutaten.get("i:%d" % z[1], 0) + z[2]
                made = r.get("made")
                aus.append(dict(zauber=r["spell"], beruf=str(beruf), name=r.get("name"), produkt="i:%d" % r["item"],
                                ausbeute=made if isinstance(made, int) and made > 0 else 1, zutaten=zutaten, charakter=str(charakter)))
    return aus


def lies_charaktere(globale):
    """Klasse und Berufe je Charakter (P0): [dict(who, klasse, berufe{beruf: (rang, max)})]. FojjiCore schluesselt nach
    "Name-Realm-GUID" oder "Name--GUID"; den vollen Namen nennt profSpecs[...].who. Ein Schluessel aus professions ohne
    Eintrag in profSpecs findet seinen Namen ueber dieselbe GUID (der Teil nach dem letzten Bindestrich)."""
    wurzel = globale.get("FojjiCoreDB")
    if not isinstance(wurzel, dict):
        return []
    specs = wurzel.get("profSpecs") if isinstance(wurzel.get("profSpecs"), dict) else {}
    berufe = wurzel.get("professions") if isinstance(wurzel.get("professions"), dict) else {}
    je_guid = {}
    for k, s in specs.items():
        if isinstance(s, dict) and isinstance(s.get("who"), str):
            je_guid[str(k).rsplit("-", 1)[-1]] = s
    aus = {}
    for k in list(specs) + [k for k in berufe if k not in specs]:
        s = specs.get(k) if isinstance(specs.get(k), dict) else je_guid.get(str(k).rsplit("-", 1)[-1])
        if not isinstance(s, dict) or not isinstance(s.get("who"), str) or not s["who"]:
            continue
        c = aus.setdefault(s["who"], dict(who=s["who"], klasse=s.get("class") if isinstance(s.get("class"), str) else None, berufe={}))
        for beruf, b in (berufe.get(k) or {}).items() if isinstance(berufe.get(k), dict) else ():
            if isinstance(b, dict):
                rang = b.get("rank") if isinstance(b.get("rank"), int) else None
                hoechst = b.get("max") if isinstance(b.get("max"), int) else None
                if rang is not None or hoechst is not None:
                    c["berufe"][str(beruf)] = (rang, hoechst)
    return list(aus.values())


def merke_charaktere(con, globale, jetzt):
    """Schreibt Klasse (nur wo noch keine steht) und Berufsraenge in charakter und charakter_beruf. Der Name aus FojjiCore traegt
    keinen Realm; passt er eindeutig zu einem Charakter aus Syndicator, gilt dessen Schluessel."""
    from . import charaktere
    n = 0
    for c in lies_charaktere(globale):
        s = charaktere.finde(con, c["who"])
        if s is None:
            s = charaktere.merke(con, c["who"], None, jetzt, QUELLE, klasse=c["klasse"])
        else:
            z = con.execute("SELECT name, realm FROM charakter WHERE schluessel=?", (s,)).fetchone()
            charaktere.merke(con, z["name"], z["realm"], jetzt, QUELLE, nur_leere=True, klasse=c["klasse"])
        for beruf, (rang, hoechst) in sorted(c["berufe"].items()):
            charaktere.merke_beruf(con, s, beruf, rang, hoechst, QUELLE, jetzt)
        n += 1
    return n


def verarbeite(con, konfig, gelesen, jetzt=None, pfad=None):
    jetzt = jetzt or dbm.jetzt()
    pfad = str(pfad or konfig.fojji_sv)
    bekannt = con.execute("SELECT id, ergebnis, hinweis FROM datei_version WHERE pfad=? AND sha256=?", (pfad, gelesen.sha256)).fetchone()
    if bekannt is not None:
        with con:
            con.execute("UPDATE datei_version SET zuletzt_gesehen=? WHERE id=?", (jetzt, bekannt["id"]))
        return dict(ergebnis="bekannt" if bekannt["ergebnis"] == "ok" else bekannt["ergebnis"], hinweis=bekannt["hinweis"])
    grund, rezepte, globale = None, None, None
    try:
        globale = lua_tabelle.lies_datei_bytes(gelesen.daten)
        rezepte = lies_rezepte(globale)
        if rezepte is None:
            grund = "FojjiCoreDB.professions fehlt"
    except lua_tabelle.LuaFehler as e:
        grund = "Datei nicht lesbar: %s" % e
    with con:
        cur = con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis, hinweis) "
                          "VALUES (?,?,?,?,?,?,?,?,?)", (QUELLE, pfad, gelesen.sha256, gelesen.groesse, gelesen.mtime, jetzt, jetzt,
                                                         "abgewiesen" if grund else "ok", grund))
        if grund:
            dbm.melde(con, QUELLE, "warnung", "FojjiCore.lua abgewiesen: %s" % grund, jetzt)
            return dict(ergebnis="abgewiesen", hinweis=grund)
        neu = 0
        for r in rezepte:
            alt = con.execute("SELECT beruf, name, produkt, ausbeute FROM rezept WHERE zauber=?", (r["zauber"],)).fetchone()
            alt_zutaten = dict(con.execute("SELECT item, menge FROM rezept_zutat WHERE zauber=?", (r["zauber"],)).fetchall())
            kopf = (r["beruf"], r["name"], r["produkt"], r["ausbeute"])
            if alt is None:
                con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (?,?,?,?,?,?)", (r["zauber"],) + kopf + (jetzt,))
                neu += 1
            elif tuple(alt) != kopf or alt_zutaten != r["zutaten"]:
                con.execute("UPDATE rezept SET beruf=?, name=?, produkt=?, ausbeute=?, geaendert=? WHERE zauber=?", kopf + (jetzt, r["zauber"]))
            if alt is None or alt_zutaten != r["zutaten"]:
                con.execute("DELETE FROM rezept_zutat WHERE zauber=?", (r["zauber"],))
                con.executemany("INSERT INTO rezept_zutat (zauber, item, menge) VALUES (?,?,?)", [(r["zauber"], i, m) for i, m in r["zutaten"].items()])
            con.execute("INSERT OR IGNORE INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (?,?,?)", (r["zauber"], r["charakter"], jetzt))
        merke_charaktere(con, globale, jetzt)
        hinweis = "%d bekannte Rezepte, %d neu" % (len(rezepte), neu)
        con.execute("UPDATE datei_version SET hinweis=? WHERE id=?", (hinweis, cur.lastrowid))
    return dict(ergebnis="ok", hinweis=hinweis)
