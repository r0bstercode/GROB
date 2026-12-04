"""Liest die SavedVariables des eigenen Addons (RobsHandel.lua, RobsHandelDB). Plan 10.2 und 10.6.

Das Addon fuehrt eine fortlaufend nummerierte Liste von Eintraegen: Scans, berechnete Gebuehren, Abrechnungen der Post,
eigene Auktionen, Besuchszeiten, Selbsttest. Jeder Eintrag landet einmal in addon_eintrag. Ein vollstaendiger Scan wird
ausserdem als Pruefung am AH gespeichert (Tabellen scan und scan_zeile, quelle 'addon') und gilt wie eine Handeingabe.
Die Datei gehoert dem Spiel. Hier wird nur gelesen.
"""

import json

from ..auswertung import rechnen
from ..daten import db as dbm
from . import lua_tabelle

QUELLE = "addon"
STUNDEN = (2, 8, 24)


def _liste(wert):
    """Eine Lua-Liste (dict mit Schluesseln 1..n) als Python-Liste; Unterlisten ebenso."""
    if isinstance(wert, dict):
        if wert and all(isinstance(k, int) for k in wert):
            return [_liste(wert[k]) for k in sorted(wert)]
        return {k: _liste(v) for k, v in wert.items()}
    return wert


def scan_gilt(inhalt):
    """Ob ein Scan-Eintrag als Pruefung am AH zaehlt.

    Nicht, wenn er unvollstaendig ist. Nicht bei Einzelstuecken aus Fassungen vor 0.5.4 (ohne pv = 2): Dort war der Preis faelschlich
    durch die Zahl gleicher Auktionen geteilt. Und nicht bei Einzelstuecken ohne Zeile: Fuer Waffen und Ruestungen mit Varianten
    findet die Suche ueber die Item-ID nichts; "kein fremdes Angebot" waere dort falsch.
    """
    if not isinstance(inhalt.get("item"), int):
        return False
    # Stapelware kommt nach Preis sortiert. Sind nur die billigsten Stufen gespeichert (teil = 1), gilt der Scan trotzdem:
    # fuer den Einstellpreis und fuer Kaeufe, die ganz in den bekannten Stufen liegen. Er wird als abgeschnitten gefuehrt.
    if inhalt.get("voll") != 1 and not (inhalt.get("ware") == 1 and inhalt.get("teil") == 1):
        return False
    if inhalt.get("ware") != 1 and (inhalt.get("pv") != 2 or not inhalt.get("zeilen")):
        return False
    return True


def verarbeite(con, konfig, gelesen, jetzt=None, pfad=None):
    jetzt = jetzt or dbm.jetzt()
    pfad = str(pfad or konfig.addon_sv)
    bekannt = con.execute("SELECT id, ergebnis, hinweis FROM datei_version WHERE pfad=? AND sha256=?", (pfad, gelesen.sha256)).fetchone()
    if bekannt is not None:
        with con:
            con.execute("UPDATE datei_version SET zuletzt_gesehen=? WHERE id=?", (jetzt, bekannt["id"]))
        return dict(ergebnis="bekannt" if bekannt["ergebnis"] == "ok" else bekannt["ergebnis"], hinweis=bekannt["hinweis"])
    grund, db = None, None
    try:
        db = lua_tabelle.lies_datei_bytes(gelesen.daten).get("RobsHandelDB")
        if not isinstance(db, dict) or not isinstance(db.get("eintraege", {}), dict):
            grund = "RobsHandelDB fehlt oder hat keine Liste der Eintraege"
    except lua_tabelle.LuaFehler as e:
        grund = "Datei nicht lesbar: %s" % e
    with con:
        cur = con.execute("INSERT INTO datei_version (quelle, pfad, sha256, groesse, mtime, bekannt_seit, zuletzt_gesehen, ergebnis, hinweis) VALUES (?,?,?,?,?,?,?,?,?)",
                          (QUELLE, pfad, gelesen.sha256, gelesen.groesse, gelesen.mtime, jetzt, jetzt, "abgewiesen" if grund else "ok", grund))
        if grund:
            dbm.melde(con, QUELLE, "warnung", "RobsHandel.lua abgewiesen: %s" % grund, jetzt)
            return dict(ergebnis="abgewiesen", hinweis=grund)
        neu = scans = 0
        hoechste = 0
        journal = db.get("journal") if isinstance(db.get("journal"), dict) else {}
        neu_journal = 0
        listen_neu, kaeufe_neu = 0, 0
        gen = generation(db)
        for e in list((db.get("eintraege") or {}).values()) + list(journal.values()):
            if not isinstance(e, dict) or not isinstance(e.get("nr"), int) or not isinstance(e.get("art"), str):
                continue
            hoechste = max(hoechste, e["nr"])
            inhalt = _liste({k: v for k, v in e.items() if k not in ("nr", "art", "zeit", "char")})
            c = con.execute("INSERT OR IGNORE INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit, generation) VALUES (?,?,?,?,?,?,?)",
                            (e["nr"], e["art"], int(e.get("zeit") or 0), str(e.get("char") or ""), json.dumps(inhalt, ensure_ascii=False, sort_keys=True), jetzt, gen))
            if not c.rowcount:
                continue
            neu += 1
            neu_journal += 1 if e["art"] == "j" else 0
            listen_neu += 1 if e["art"] == ART_LISTE else 0
            kaeufe_neu += 1 if e["art"] in ("rechnung", "kauf_ok") else 0
            if e["art"] == "scan" and scan_gilt(inhalt):
                zeilen = [z for z in (inhalt.get("zeilen") or []) if isinstance(z, dict) and isinstance(z.get("p"), int) and isinstance(z.get("m"), int) and z["p"] > 0 and z["m"] > 0]
                gemeldet = inhalt.get("anzahl") if isinstance(inhalt.get("anzahl"), int) else len(zeilen)
                s = con.execute("INSERT INTO scan (item, zeit, quelle, bekannt_seit, abgeschnitten, anzahl) VALUES (?,?,'addon',?,?,?)",
                                ("i:%d" % inhalt["item"], int(e.get("zeit") or jetzt), jetzt, 1 if (inhalt.get("teil") == 1 or gemeldet > len(inhalt.get("zeilen") or [])) else 0, gemeldet))
                con.executemany("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,?,?,?,?)",
                                [(s.lastrowid, i, z["p"], z["m"], z.get("e") if z.get("e") in (1, 2) else 0) for i, z in enumerate(zeilen)])
                scans += 1
        # Quittung: Bis zu dieser Nummer darf das Addon seine Eintraege loeschen. Nach einem Zuruecksetzen der Datei beginnt sie neu.
        # Sie gilt nur fuer die Generation dieser Datei: das Addon (ab 0.23.1) quittiert nur bei gleicher Generation (B6b).
        dbm.meta_setze(con, "addon_quittung", hoechste)
        dbm.meta_setze(con, "addon_generation", gen)
        # Journal: Hat das Addon an einem langen Abend alte Zeilen verworfen, bevor sie hier ankamen, ist das eine echte Luecke.
        verworfen = db.get("journalVerworfen") if isinstance(db.get("journalVerworfen"), int) else 0
        gemeldet = int(dbm.meta_lies(con, "journal_verworfen", 0) or 0)
        if verworfen > gemeldet:
            dbm.melde(con, QUELLE, "warnung", "Journal-Lücke: Das Addon hat %d Ereignisse verworfen, bevor sie abgeglichen wurden (bis Nummer %s). "
                      "Runden aus dieser Zeit können unvollständig sein." % (verworfen - gemeldet, db.get("journalVerworfenBis", "?")), jetzt)
        if verworfen != gemeldet:
            dbm.meta_setze(con, "journal_verworfen", verworfen)
        fehler = db.get("fehler") if isinstance(db.get("fehler"), dict) else {}
        hinweis = "Version %s, %d neue Einträge, davon %d vollständige Scans%s" % (db.get("version", "?"), neu, scans, (", %d Lua-Fehler" % len(fehler)) if fehler else "")
        # Eigene Erfassung (Addon ab 0.25.0): Bestand, Rezepte, Buchhaltung. Jeder Teil fuer sich; ein Fehler in einem haelt die
        # anderen und die Eintraege nicht auf (Sicherungspunkt), er steht als Warnung im Zustand.
        for teil in ("eigen_bestand", "eigen_rezepte", "eigen_buch"):
            con.execute("SAVEPOINT eigen")
            try:
                modul = __import__("handel.sammler." + teil, fromlist=[teil])
                h = modul.uebernimm(con, konfig, db, cur.lastrowid, gelesen.mtime, jetzt)
                con.execute("RELEASE eigen")
                if h:
                    hinweis += "; " + h
            except Exception as ex:
                con.execute("ROLLBACK TO eigen")
                con.execute("RELEASE eigen")
                dbm.melde(con, QUELLE, "warnung", "Eigene Erfassung (%s) nicht übernommen: %s" % (teil, ex), jetzt)
        con.execute("UPDATE datei_version SET hinweis=? WHERE id=?", (hinweis, cur.lastrowid))
        if fehler:
            letzter = fehler[max(fehler)]
            dbm.melde(con, QUELLE, "warnung", "Das Addon meldet %d Fehler, zuletzt in %s: %s" % (len(fehler), letzter.get("was"), str(letzter.get("text"))[:300]), jetzt)
    if listen_neu:
        try:
            n = wende_offene_an(con, jetzt, konfig)
            hinweis += ", %d Listenänderungen (%s)" % (listen_neu, ", ".join("%d %s" % (z, e) for e, z in sorted(n.items())))
        except Exception as ex:                   # die Eintraege stehen in addon_eintrag; ein spaeterer Lauf kann sie nachholen
            hinweis += ", Listenänderungen nicht angewandt: %s" % ex
            with con:
                dbm.melde(con, QUELLE, "warnung", "Listenänderungen des Addons nicht angewandt: %s" % ex, jetzt)
        with con:
            con.execute("UPDATE datei_version SET hinweis=? WHERE pfad=? AND sha256=?", (hinweis, pfad, gelesen.sha256))
    if kaeufe_neu:
        try:
            from ..auswertung import kaufbelege
            kaufbelege.abgleichen(con, konfig, jetzt)
        except Exception:
            pass                          # die Belege gleicht spaetestens der naechste Lauf des Dienstes ab
    if neu_journal:
        from ..auswertung import journal as journalm
        runden = journalm.baue_neu(con, jetzt)
        hinweis += ", %d Journal-Ereignisse, %d Runden" % (neu_journal, runden)
        with con:
            con.execute("UPDATE datei_version SET hinweis=? WHERE pfad=? AND sha256=?", (hinweis, pfad, gelesen.sha256))
    from ..auswertung import berufsauftrag           # Auftraege "berufsliste" aus dem Spiel (S4): legt die Liste an, wirft nie
    text = berufsauftrag.nach_einlesen(con, konfig, jetzt)
    if text:
        hinweis += text
        with con:
            con.execute("UPDATE datei_version SET hinweis=? WHERE pfad=? AND sha256=?", (hinweis, pfad, gelesen.sha256))
    return dict(ergebnis="ok", hinweis=hinweis)


# ---------------------------------------------------------------------------
# Listenaenderungen aus dem Addon (doku\Austauschformat-Listen.md)
# ---------------------------------------------------------------------------

ART_LISTE = "liste"
OPS = ("neue_liste", "neu", "setze", "loesche", "erledigt", "loesche_liste", "neues_profil", "profil_setze")
PROFIL_OPS = ("neues_profil", "profil_setze")
AUFFUELLEN = "auffuellen:L"           # liste.herkunft eines Wagens, der eine Vorratsliste auffuellt (neue_liste mit fuer)
MAX_POSTEN = 200
ADDON_FELDER = dict(min="zahl", ziel="zahl", max="zahl", menge="zahl", verbraucht="zahl", kauflimit="kupfer", zielpreis="kupfer", prioritaet="zahl",
                    weg="weg", notiz="text", exklusiv="ja")


def generation(db):
    """Die Generation der SavedVariables (RobsHandelDB.generation, ab Addon 0.23.1 einmal beim Anlegen der Datenablage gesetzt):
    ein kurzer Text aus Buchstaben und Ziffern, oder "" (Datenablage von vor 0.23.1 oder ungueltig). Die Nummern nr sind nur
    innerhalb einer Generation eindeutig; Kennungen im Programm tragen sie darum mit (doku\\Austauschformat-Listen.md, Abschnitt 5)."""
    g = db.get("generation") if isinstance(db, dict) else None
    if isinstance(g, str) and 0 < len(g) <= 40 and g.isalnum() and g.isascii():
        return g
    return ""


def temp_id(charakter, nr, gen=""):
    """Vorlaeufige Id einer im Addon angelegten Liste oder Zeile, wenn das Addon keine mitschickt: A|<char>|<nr>, mit Generation
    A|<char>|<nr>|<generation>."""
    return ("A|%s|%d|%s" % (charakter, nr, gen)) if gen else "A|%s|%d" % (charakter, nr)


def _felder(roh):
    """Prueft die Felder einer Aenderung. Gibt (felder, fehler[...]) zurueck; unbekannte oder falsche Felder fallen weg."""
    from ..auswertung import listen
    aus, fehler = {}, []
    for f, w in (roh or {}).items() if isinstance(roh, dict) else ():
        art = ADDON_FELDER.get(f)
        if art is None:
            fehler.append("Feld %s ist unbekannt" % f)
        elif art in ("zahl", "kupfer") and (isinstance(w, bool) or not isinstance(w, int) or not 0 <= w <= (10 ** 10 if art == "kupfer" else 100000)):
            fehler.append("Feld %s muss eine ganze Zahl ab 0 sein" % f)
        elif art == "weg" and w not in listen.WEGE:
            fehler.append("Feld weg muss einer von %s sein" % ", ".join(listen.WEGE))
        elif art == "text" and not isinstance(w, str):
            fehler.append("Feld %s muss ein Text sein" % f)
        else:
            aus[f] = (w[:200] if art == "text" else (1 if w in (True, 1) else 0) if art == "ja" else w)
    return aus, fehler


def _id(con, tabelle, wert, vorsilbe):
    """Id im Programm aus "L12"/"Z45" oder einer vorlaeufigen Id (A|...). None, wenn es sie nicht gibt."""
    if isinstance(wert, str) and wert[:1] == vorsilbe and wert[1:].isdigit():
        return int(wert[1:])
    if isinstance(wert, str) and wert.startswith("A|"):
        z = con.execute("SELECT id FROM %s WHERE temp_id=? ORDER BY id LIMIT 1" % tabelle, (wert,)).fetchone()
        if z:
            return z[0]
        z = con.execute("SELECT ziel FROM liste_aenderung WHERE text LIKE ? AND ziel LIKE ? ORDER BY id LIMIT 1", ("%[" + wert + "]%", vorsilbe + "%")).fetchone()
        return int(z[0][1:]) if z else None
    return None


def _setze_felder(con, z, felder, basis, zeit, jetzt):
    """Feldweise Zusammenfuehrung (Austauschformat, "Abgleich"): ein Feld, das das Programm seit basis nicht geaendert hat, nimmt den
    Wert des Addons. Hat das Programm es danach geaendert, ist es ein Konflikt: die juengere Aenderung gilt, beide Werte stehen im Text.
    Gibt (geaendert[...], konflikte[...]) zurueck."""
    from ..auswertung import listen
    feld_rev = json.loads(z["feld_rev"] or "{}")
    nehmen, konflikte = {}, []
    for f, w in felder.items():
        if z[f] == w:
            continue
        rev_zeit = feld_rev.get(f)
        if rev_zeit is None or rev_zeit[0] <= basis:
            nehmen[f] = w
            continue
        addon_juenger = zeit > rev_zeit[1]
        konflikte.append("%s: Programm %s (%s), Addon %s (%s), es gilt %s" % (f, z[f], _zeit(rev_zeit[1]), w, _zeit(zeit), "Addon" if addon_juenger else "Programm"))
        if addon_juenger:
            nehmen[f] = w
    return listen._aendere(con, z, nehmen, jetzt, zeit=zeit), konflikte


def _zeit(t):
    import time as _t
    return _t.strftime("%d.%m. %H:%M", _t.localtime(t)) if t else "?"


def wende_offene_an(con, jetzt, konfig=None):
    """Wendet alle Listenaenderungen aus addon_eintrag an, die noch nicht in liste_aenderung stehen (auch nach einem Fehler in
    einem frueheren Lauf). konfig braucht es fuer Profilaenderungen (Vorlagen). Gibt {ergebnis: Zahl} zurueck."""
    offen = []
    for z in con.execute("SELECT e.nr, e.zeit, e.charakter, e.inhalt, e.generation FROM addon_eintrag e WHERE e.art=? AND NOT EXISTS "
                         "(SELECT 1 FROM liste_aenderung a WHERE a.nr=e.nr AND a.charakter=e.charakter AND a.zeit=e.zeit) ORDER BY e.zeit, e.nr", (ART_LISTE,)):
        try:
            offen.append((z["zeit"], z["nr"], z["charakter"], json.loads(z["inhalt"]), z["generation"] or ""))
        except ValueError:
            continue
    return wende_listen_an(con, offen, jetzt, konfig) if offen else {}


def _posten(con, lid, d, charakter, zeit, jetzt):
    """Die Zeilen einer Profilaenderung (neues_profil, profil_setze) auf die Vorratsliste lid anwenden. d["ohne"]: Item-IDs, deren
    offene Zeile geloescht wird (Grabstein; nicht gewaehlte Alternativen). d["posten"]: [dict(item, ziel, min, max, eigen, basis)]:
    fehlt die offene Zeile, wird sie angelegt (eigen: mit den Zahlen, sonst ohne: dann rechnet das Profil); bei eigen = 1 werden
    ziel/min/max feldweise zusammengefuehrt wie setze (Regel 3, basis wie geschickt, sonst 0). Gibt (texte, konflikte) zurueck."""
    from ..auswertung import listen
    texte, konflikte = [], []
    posten = d.get("posten") if isinstance(d.get("posten"), list) else []
    ohne = d.get("ohne") if isinstance(d.get("ohne"), list) else []
    gewaehlt = set()
    for p in posten[:MAX_POSTEN]:
        if isinstance(p, dict) and isinstance(p.get("item"), int) and not isinstance(p.get("item"), bool) and p["item"] > 0:
            gewaehlt.add(p["item"])
    weg = 0
    for item in ohne[:MAX_POSTEN]:
        if isinstance(item, bool) or not isinstance(item, int) or item <= 0 or item in gewaehlt:
            continue
        z = listen.offene_zeile(con, lid, "i:%d" % item)
        if z is not None:
            con.execute("UPDATE liste_zeile SET geloescht=?, rev=rev+1, geaendert=? WHERE id=?", (zeit, jetzt, z["id"]))
            weg += 1
    neu = geaendert = 0
    for p in posten[:MAX_POSTEN]:
        if not isinstance(p, dict) or p.get("item") not in gewaehlt:
            texte.append("Posten ohne gültige Item-ID übergangen")
            continue
        eigen = p.get("eigen") in (1, True)
        felder, fehler = _felder({f: p[f] for f in ("min", "ziel", "max") if f in p} if eigen else {})
        texte += fehler
        s = "i:%d" % p["item"]
        z = listen.offene_zeile(con, lid, s)
        if z is None:
            listen._neue_zeile(con, lid, s, zeit, dict(felder, herkunft="addon:%s" % charakter))
            neu += 1
        elif felder:
            basis = p.get("basis") if isinstance(p.get("basis"), int) and not isinstance(p.get("basis"), bool) else 0
            g, k = _setze_felder(con, z, felder, basis, zeit, jetzt)
            geaendert += 1 if g else 0
            konflikte += k
    if weg or neu:
        con.execute("UPDATE liste SET rev=rev+1, geaendert=? WHERE id=?", (jetzt, lid))
    texte.append("%d Zeilen neu, %d geändert, %d entfernt" % (neu, geaendert, weg))
    return texte, konflikte


def _zahl_abende(w):
    """Abende (Runs, Stunden) aus dem Spiel: Zahl ueber 0 bis 100, sonst None."""
    if isinstance(w, bool) or not isinstance(w, (int, float)) or not 0 < w <= 100:
        return None
    return w


def _profil_op(con, konfig, op, d, tid, charakter, zeit, jetzt):
    """neues_profil und profil_setze (doku\\Austauschformat-Listen.md, Abschnitt 2). Gibt (ziel, ergebnis, texte) zurueck; ziel ist
    die Vorratsliste des Profils (L-Id). Die Abende rechnet das Programm in Einheiten je Woche um: abende / ziel_wochen der Vorlage,
    so dass das Ziel der Vorratsliste genau fuer so viele Abende reicht."""
    from ..auswertung import versorgung, vorlagen
    texte = []
    if op == "neues_profil":
        alt = con.execute("SELECT id FROM liste WHERE temp_id=?", (tid,)).fetchone()
        if alt:
            return "L%d" % alt[0], "angenommen", ["schon angelegt"]
        v = vorlagen.finde(konfig, d.get("vorlage")) if isinstance(d.get("vorlage"), str) else None
        if v is None:
            return None, "abgelehnt", ["Vorlage %s gibt es nicht" % d.get("vorlage")]
        kat = vorlagen.katalog(konfig, v)
        aktivitaet = d.get("aktivitaet") if d.get("aktivitaet") in {a["kennung"] for a in kat["profile"]} else None
        if d.get("aktivitaet") and aktivitaet is None:
            texte.append("Aktivität %s kennt die Vorlage nicht; es gilt ihre Hauptaktivität" % d.get("aktivitaet"))
        abende = _zahl_abende(d.get("abende"))
        einheiten = abende / float(kat["allgemein"]["ziel_wochen"]) if abende is not None else None
        name = " ".join(str(d.get("name") or "").split())[:60] if isinstance(d.get("name"), str) else ""
        besitzer = _besitzer(con, d.get("besitzer"))
        pid = vorlagen.lege_profil_an(con, konfig, v["kennung"], zeit, name=name or v["name"], besitzer=besitzer[:80], aktivitaet=aktivitaet,
                                      einheiten_je_woche=einheiten, herkunft="addon:%s" % charakter, temp_id=tid, _ohne_transaktion=True)
        lid = con.execute("SELECT id FROM liste WHERE profil_id=? ORDER BY id LIMIT 1", (pid,)).fetchone()[0]
        t, k = _posten(con, lid, d, charakter, zeit, jetzt)
        return "L%d" % lid, "konflikt" if k else "angenommen", texte + ["Profil P%d angelegt" % pid] + t + k
    # profil_setze
    lid = _id(con, "liste", d.get("liste"), "L")
    l = con.execute("SELECT * FROM liste WHERE id=?", (lid,)).fetchone() if lid else None
    if l is None or l["geloescht"] is not None or not l["profil_id"]:
        return None, "abgelehnt", ["Vorratsliste eines Profils %s gibt es nicht (mehr)" % d.get("liste")]
    p = vorlagen.profil(con, l["profil_id"])
    if p is None or p["geloescht"] is not None:
        return "L%d" % lid, "abgelehnt", ["Das Profil zu dieser Liste ist gelöscht"]
    kat, _ = vorlagen.profil_katalog(con, konfig, p)
    neu = {}
    if d.get("aktivitaet") is not None:
        if d["aktivitaet"] in {a["kennung"] for a in kat["profile"]}:
            neu["aktivitaet"] = d["aktivitaet"]
        else:
            texte.append("Aktivität %s kennt die Vorlage nicht" % d.get("aktivitaet"))
    abende = _zahl_abende(d.get("abende"))
    if abende is not None:
        neu["einheiten_je_woche"] = round(abende / float(kat["allgemein"]["ziel_wochen"]), 6)
    if isinstance(d.get("name"), str) and d["name"].strip():
        neu["name"] = " ".join(d["name"].split())[:60]
    anders = {f: w for f, w in neu.items() if p.get(f) != w}
    ergebnis = "angenommen"
    if anders:
        if (p.get("geaendert") or 0) > zeit:
            # Das Programm hat das Profil nach der Aenderung im Spiel geaendert: die juengere Aenderung gilt (Regel 3), sichtbar als Konflikt.
            ergebnis = "konflikt"
            texte.append("Profil %s: im Programm geändert (%s) nach dem Spiel (%s), es gilt Programm; Spiel wollte %s" % (
                p["name"], _zeit(p.get("geaendert")), _zeit(zeit), ", ".join("%s=%s" % (f, w) for f, w in sorted(anders.items()))))
        else:
            con.execute("UPDATE profil SET %s, geaendert=? WHERE id=?" % ", ".join("%s=?" % f for f in anders), list(anders.values()) + [zeit, p["id"]])
            texte.append("Profil: %s" % ", ".join(sorted(anders)))
    t, k = _posten(con, lid, d, charakter, zeit, jetzt)
    if k:
        ergebnis = "konflikt"
    return "L%d" % lid, ergebnis, texte + t + k


def _besitzer(con, wert):
    """Besitzer aus dem Addon: "account" oder Name-Realm. Liefert GetRealmName im Spiel nichts (Forever, "Tom Eiche-"), wird der
    Name ueber die Charaktertabelle zum vollen Schluessel, wenn er eindeutig ist."""
    if not isinstance(wert, str) or not wert.strip():
        return "account"
    wert = wert.strip()[:80]
    if wert.endswith("-") or "-" not in wert:
        from . import charaktere
        s = charaktere.finde(con, wert.rstrip("-"))
        if s:
            return s
    return wert


def besitzer_reparieren(con):
    """Einmalig je Lauf: Besitzer "Name-" ohne Realm (Addon 0.24.0) auf den vollen Schluessel umstellen."""
    for tabelle in ("profil", "liste"):
        for (b,) in con.execute("SELECT DISTINCT besitzer FROM %s WHERE besitzer LIKE '%%-'" % tabelle).fetchall():
            neu = _besitzer(con, b)
            if neu != b:
                con.execute("UPDATE %s SET besitzer=? WHERE besitzer=?" % tabelle, (neu, b))


def wende_listen_an(con, aenderungen, jetzt, konfig=None):
    """Wendet Listenaenderungen des Addons an, in der Reihenfolge, in der sie im Spiel gemacht wurden. aenderungen: [(zeit, nr,
    charakter, inhalt)]. Jede Aenderung wirkt genau einmal (liste_aenderung, eindeutig je nr, charakter, zeit): eine schon
    angewandte wird uebersprungen, auch wenn sie noch einmal ankommt. Ein fuenftes Element nennt die Generation der Datenablage
    (fuer die vorlaeufige Id, wenn das Addon keine mitschickt). konfig: fuer neues_profil und profil_setze (Vorlagen); ohne sie
    werden diese abgelehnt. Gibt {ergebnis: Zahl} zurueck."""
    from ..auswertung import listen
    try:
        besitzer_reparieren(con)
    except Exception:
        pass
    zaehl = {}
    for x in sorted(aenderungen, key=lambda x: (x[0], x[1])):
        roh_zeit, nr, charakter, d = x[:4]
        gen = x[4] if len(x) > 4 else ""
        zeit = roh_zeit or jetzt                            # ohne Zeit im Spiel gilt der Zeitpunkt des Imports
        with con:
            if con.execute("SELECT 1 FROM liste_aenderung WHERE nr=? AND charakter=? AND zeit=?", (nr, charakter, roh_zeit)).fetchone():
                zaehl["schon da"] = zaehl.get("schon da", 0) + 1
                continue
            op = d.get("op")
            if op in PROFIL_OPS and konfig is None:
                zaehl["wartet"] = zaehl.get("wartet", 0) + 1      # ohne Vorlagen nicht anwendbar; bleibt offen fuer den naechsten Lauf
                continue
            tid = d.get("tid") if isinstance(d.get("tid"), str) and d["tid"].startswith("A|") else temp_id(charakter, nr, gen)
            ziel, ergebnis, texte = None, "angenommen", []
            felder, fehler = _felder(d.get("felder"))
            texte += fehler
            basis = d.get("basis") if isinstance(d.get("basis"), int) and not isinstance(d.get("basis"), bool) else 0
            try:
                if op not in OPS:
                    ergebnis, texte = "abgelehnt", ["unbekannte Aenderung %r" % (op,)]
                elif op == "neue_liste":
                    alt = con.execute("SELECT id FROM liste WHERE temp_id=?", (tid,)).fetchone()
                    if alt:
                        ziel = "L%d" % alt[0]
                        texte.append("schon angelegt")
                    else:
                        typ = d.get("typ") if d.get("typ") in listen.ARTEN else "wunsch"
                        herkunft = "addon:%s" % charakter
                        if d.get("fuer") is not None:
                            # Auffuell-Wagen einer Vorratsliste (Profilassistent im Spiel): die Verbindung steht in der Herkunft.
                            fid = _id(con, "liste", d.get("fuer"), "L")
                            f = con.execute("SELECT art, geloescht FROM liste WHERE id=?", (fid,)).fetchone() if fid else None
                            if typ == "wagen" and f is not None and f["art"] == "vorrat" and f["geloescht"] is None:
                                herkunft = AUFFUELLEN + str(fid)
                            else:
                                texte.append("fuer %s ist keine offene Vorratsliste; der Wagen steht für sich" % d.get("fuer"))
                        lid = listen.lege_liste_an(con, typ, d.get("name") if isinstance(d.get("name"), str) else "", zeit, besitzer=_besitzer(con, d.get("besitzer")),
                                                   zweck=d.get("zweck") if isinstance(d.get("zweck"), str) else None, frist=d.get("frist") if isinstance(d.get("frist"), str) else None,
                                                   quelle="addon", herkunft=herkunft, temp_id=tid, _ohne_transaktion=True)
                        ziel = "L%d" % lid
                elif op in PROFIL_OPS:
                    ziel, ergebnis, mehr = _profil_op(con, konfig, op, d, tid, charakter, zeit, jetzt)
                    texte += mehr
                elif op in ("erledigt", "loesche_liste"):
                    lid = _id(con, "liste", d.get("liste"), "L")
                    l = con.execute("SELECT * FROM liste WHERE id=?", (lid,)).fetchone() if lid else None
                    if l is None:
                        ergebnis, texte = "abgelehnt", ["Liste %s gibt es nicht" % d.get("liste")]
                    else:
                        ziel = "L%d" % lid
                        spalte = "erledigt" if op == "erledigt" else "geloescht"
                        if l[spalte] is None and l["geloescht"] is None:
                            if op == "erledigt":
                                listen.halte_zuteilung_fest(con, jetzt, _ohne_transaktion=True)    # was der Wagen bekam, bleibt ihm
                            con.execute("UPDATE liste SET %s=?, rev=rev+1, geaendert=? WHERE id=?" % spalte, (zeit, jetzt, lid))
                        else:
                            texte.append("war schon %s" % ("abgeschlossen" if spalte == "erledigt" else "gelöscht"))
                elif op == "neu":
                    alt = con.execute("SELECT id FROM liste_zeile WHERE temp_id=?", (tid,)).fetchone()
                    lid = _id(con, "liste", d.get("liste"), "L")
                    l = con.execute("SELECT * FROM liste WHERE id=?", (lid,)).fetchone() if lid else None
                    item = d.get("item")
                    if alt:
                        ziel = "Z%d" % alt[0]
                        texte.append("schon angelegt")
                    elif l is None or l["geloescht"] is not None:
                        ergebnis, texte = "abgelehnt", ["Liste %s gibt es nicht (mehr)" % d.get("liste")]
                    elif l["erledigt"] is not None:
                        ergebnis, texte = "abgelehnt", ["Liste %s ist abgeschlossen" % d.get("liste")]
                    elif isinstance(item, bool) or not isinstance(item, int) or item <= 0:
                        ergebnis, texte = "abgelehnt", ["item muss eine Item-ID sein"]
                    else:
                        z = listen.offene_zeile(con, lid, "i:%d" % item)
                        if z is None:
                            extra = {}
                            if str(l["herkunft"] or "").startswith(AUFFUELLEN) and str(l["herkunft"])[len(AUFFUELLEN):].isdigit():
                                v = listen.offene_zeile(con, int(str(l["herkunft"])[len(AUFFUELLEN):]), "i:%d" % item)
                                if v is not None:
                                    extra["fuellt"] = v["id"]              # fuellt diese Vorratszeile auf: kein zusaetzlicher Bedarf
                            zid = listen._neue_zeile(con, lid, "i:%d" % item, zeit, dict(felder, herkunft="addon:%s" % charakter, **extra), temp_id=tid)
                            con.execute("UPDATE liste SET rev=rev+1, geaendert=? WHERE id=?", (jetzt, lid))
                        else:
                            # Dasselbe Item steht schon offen in der Liste: die Felder werden wie eine Aenderung ohne Grundlage
                            # zusammengefuehrt (die juengere Aenderung je Feld gilt).
                            zid = z["id"]
                            _, k = _setze_felder(con, z, felder, 0, zeit, jetzt)
                            texte.append("Item stand schon in der Liste (Z%d)" % zid)
                            if k:
                                ergebnis, texte = "konflikt", texte + k
                        ziel = "Z%d" % zid
                else:                                       # setze, loesche
                    zid = _id(con, "liste_zeile", d.get("zeile"), "Z")
                    z = con.execute("SELECT * FROM liste_zeile WHERE id=?", (zid,)).fetchone() if zid else None
                    if z is None:
                        ergebnis, texte = "abgelehnt", ["Zeile %s gibt es nicht" % d.get("zeile")]
                    elif z["geloescht"] is not None:
                        ziel = "Z%d" % zid
                        if op == "setze":
                            ergebnis, texte = "abgelehnt", ["Zeile ist gelöscht; sie wird nicht wiederbelebt"]
                        else:
                            texte.append("war schon gelöscht")
                    elif op == "loesche":
                        ziel = "Z%d" % zid
                        if z["rev"] > basis:
                            texte.append("im Programm nach Rev. %d noch geändert; Löschen geht vor" % basis)
                        con.execute("UPDATE liste_zeile SET geloescht=?, rev=rev+1, geaendert=? WHERE id=?", (zeit, jetzt, zid))
                        con.execute("UPDATE liste SET rev=rev+1, geaendert=? WHERE id=?", (jetzt, z["liste_id"]))
                    else:
                        ziel = "Z%d" % zid
                        _, k = _setze_felder(con, z, felder, basis, zeit, jetzt)
                        if k:
                            ergebnis, texte = "konflikt", texte + k
            except ValueError as ex:
                ergebnis, texte = "abgelehnt", [str(ex)]
            if op in ("neu", "neue_liste", "neues_profil"):
                texte.insert(0, "[%s]" % tid)               # die vorlaeufige Id, damit ids sie auch nach einem Loeschen findet
            con.execute("INSERT INTO liste_aenderung (nr, charakter, zeit, op, ziel, ergebnis, text, bekannt_seit) VALUES (?,?,?,?,?,?,?,?)",
                        (nr, charakter, roh_zeit, str(op), ziel, ergebnis, "; ".join(texte) or None, jetzt))
            zaehl[ergebnis] = zaehl.get(ergebnis, 0) + 1
    return zaehl


# ---------------------------------------------------------------------------
# Auswertung der Messungen
# ---------------------------------------------------------------------------

def _eintraege(con, art, anzahl=2000):
    aus = []
    for z in con.execute("SELECT nr, zeit, charakter, inhalt FROM addon_eintrag WHERE art=? ORDER BY zeit DESC, nr DESC LIMIT ?", (art, anzahl)):
        d = json.loads(z["inhalt"])
        d.update(nr=z["nr"], zeit=z["zeit"], charakter=z["charakter"])
        aus.append(d)
    return aus


def gebuehren_pruefung(con):
    """Vergleicht die vom Client berechneten Gebuehren mit der gemessenen Formel (Plan 2.2). Gibt dict(geprueft, stimmt, abweichend[...]) zurueck."""
    gesehen, stimmt, abweichend = set(), 0, []
    for e in _eintraege(con, "gebuehr"):
        schluessel = (e.get("item"), e.get("menge"))
        if schluessel in gesehen or not isinstance(e.get("haendler"), int) or e["haendler"] < 0:
            continue
        gesehen.add(schluessel)
        ist = (e.get("d1"), e.get("d2"), e.get("d3"))
        soll = tuple(rechnen.gebuehr(e["haendler"], e.get("menge") or 1, s) for s in STUNDEN)
        if ist == soll:
            stimmt += 1
        else:
            abweichend.append(dict(item="i:%s" % e.get("item"), menge=e.get("menge"), haendler=e["haendler"], ist=ist, soll=soll))
    return dict(geprueft=len(gesehen), stimmt=stimmt, abweichend=abweichend)


def einstellungen(con):
    """Echte Einstellungen, die das Addon beobachtet hat: abgebuchte Gebuehr gegen die Formel. Laufzeit-Kennzahl 1, 2, 3 = 2, 8, 24 Stunden.

    Fassungen bis 0.5.2 lasen den Goldstand zu frueh ab (abgebucht = 0); dort ergibt sich der Betrag aus dem Goldstand vor der naechsten Einstellung.
    """
    liste = sorted(_eintraege(con, "einstellung"), key=lambda e: (e["zeit"], e["nr"]))
    aus = []
    for i, e in enumerate(liste):
        betrag = e.get("abgebucht") or 0
        if not betrag and i + 1 < len(liste) and liste[i + 1]["charakter"] == e["charakter"] and liste[i + 1]["zeit"] - e["zeit"] < 120:
            betrag = (e.get("goldVorher") or 0) - (liste[i + 1].get("goldVorher") or 0)
        stunden = {1: 2, 2: 8, 3: 24}.get(e.get("laufzeit"))
        z = con.execute("SELECT i.name, i.vendor_sell FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel=?", ("i:%s" % e.get("item"),)).fetchone()
        soll = rechnen.gebuehr(z["vendor_sell"], e.get("menge") or 1, stunden) if z and z["vendor_sell"] and z["vendor_sell"] > 0 and stunden else None
        aus.append(dict(zeit=e["zeit"], charakter=e["charakter"], item="i:%s" % e.get("item"), name=z["name"] if z else None, menge=e.get("menge") or 1, stunden=stunden,
                        preis=e.get("stueck") or e.get("sofort") or 0, abgebucht=betrag if betrag > 0 else None, formel=soll,
                        stimmt=(betrag == soll) if betrag > 0 and soll is not None else None))
    aus.reverse()
    return aus


def rechnungen(con):
    """Abrechnungen der Verkaufspost: Provision in Prozent des Preises und ob die Einstellgebuehr zurueckkam."""
    aus, gesehen = [], set()
    for e in sorted(_eintraege(con, "rechnung"), key=lambda e: (e["zeit"], e["nr"])):
        if e.get("rolle") != "seller":
            continue
        # Der Verkaufspreis steht im Feld "gebot"; "sofort" war bei einem Verkauf 1 Kupfer und ist dafuer nicht verlaesslich.
        preis = e.get("gebot") or e.get("sofort") or 0
        if not preis:
            continue
        # Dieselbe Post wird bei jedem Oeffnen wieder gelesen: Der Ablaufzeitpunkt (auf eine halbe Stunde) kennzeichnet sie.
        ablauf = round((e["zeit"] + (e.get("tage") or 0) * 86400) / 1800)
        kennung = (e.get("name"), preis, e.get("einstell"), e.get("provision"))
        if any((kennung, ablauf + d) in gesehen for d in (-1, 0, 1)):
            continue
        gesehen.add((kennung, ablauf))
        aus.append(dict(zeit=e["zeit"], charakter=e["charakter"], name=e.get("name"), preis=preis, einstell=e.get("einstell") or 0, provision=e.get("provision") or 0,
                        geld=e.get("geld") or 0, provision_prozent=(e.get("provision") or 0) * 100 / preis,
                        gebuehr_zurueck=(e.get("geld") or 0) == preis + (e.get("einstell") or 0) - (e.get("provision") or 0),
                        abgerundet=(e.get("provision") or 0) == preis * 5 // 100))
    aus.reverse()
    return aus


def kaeufe(con, konfig):
    """Kaeufe, die das Addon gesehen hat: Kaeufer-Abrechnungen der Post (rolle buyer; Item ueber den Namen, Menge aus dem Betreff,
    Kaufzeit = Ablauf minus 30 Tage) und das Kaufereignis kauf_ok. Gelesen wie in kaufbelege.meldungen, jede Post einmal.
    Gibt [dict(quelle, ref, charakter, item, zeit, menge, kupfer)] zurueck, aelteste zuerst."""
    from ..auswertung import kaufbelege
    return sorted((m for m in kaufbelege.meldungen(con, konfig) if m["quelle"] in ("rechnung", "addon")), key=lambda m: (m["zeit"], str(m["ref"])))


BESUCH_PAUSE = 10 * 60       # liegen zwei Aufenthalte naeher beieinander, gehoeren sie zum selben Besuch


def besuche(con):
    """Besuche am Auktionshaus und Briefkasten, wie das Addon sie gemessen hat (Plan 8.5), neueste zuerst.

    Ein Besuch sind alle Aufenthalte eines Charakters, zwischen denen hoechstens zehn Minuten liegen. Gezaehlt wird die Zeit mit
    offenem Fenster; Wege und Charakterwechsel sind nicht dabei. Dazu, was in dieser Zeit eingestellt wurde.
    """
    teile = sorted(_eintraege(con, "besuch", 5000), key=lambda e: (e["charakter"], e["zeit"]))
    gruppen = []
    for e in teile:
        sekunden = e.get("sekunden") or 0
        beginn = e["zeit"] - sekunden
        g = gruppen[-1] if gruppen else None
        if g is None or g["charakter"] != e["charakter"] or beginn - g["ende"] > BESUCH_PAUSE:
            g = dict(charakter=e["charakter"], beginn=beginn, ende=e["zeit"], ah=0, post=0, aufenthalte=0, einstellungen=0, stueck=0, gebuehren=0, wert=0)
            gruppen.append(g)
        g["ende"] = max(g["ende"], e["zeit"])
        g["aufenthalte"] += 1
        g["post" if e.get("ort") == "post" else "ah"] += sekunden
    for x in einstellungen(con):
        for g in gruppen:
            if g["charakter"] == x["charakter"] and g["beginn"] - 60 <= x["zeit"] <= g["ende"] + 60:
                g["einstellungen"] += 1
                g["stueck"] += x["menge"]
                g["gebuehren"] += x["abgebucht"] or 0
                g["wert"] += x["preis"] * x["menge"]
                break
    gruppen.sort(key=lambda g: -g["beginn"])
    return gruppen


def besuchszeiten(con):
    """Kennzahlen aus den gemessenen Besuchen: Zahl, mittlere Minuten, Minuten je Einstellung. None ohne Besuche."""
    alle = [g for g in besuche(con) if g["ah"] + g["post"] >= 20]
    if not alle:
        return None
    mit = [g for g in alle if g["einstellungen"]]
    dauer = sorted((g["ah"] + g["post"]) / 60 for g in alle)
    return dict(besuche=len(alle), minuten_mitte=dauer[len(dauer) // 2], minuten_summe=sum(dauer), mit_einstellungen=len(mit),
                einstellungen=sum(g["einstellungen"] for g in mit),
                minuten_je_einstellung=(sum(g["ah"] + g["post"] for g in mit) / 60 / sum(g["einstellungen"] for g in mit)) if mit else None)


def uebersicht(con, konfig):
    """Alles fuer den Block "Addon" auf der Statusseite."""
    try:
        selbsttest = _eintraege(con, "selbsttest", 1)
        zahlen = {z[0]: z[1] for z in con.execute("SELECT art, COUNT(*) FROM addon_eintrag GROUP BY art")}
        besuche = _eintraege(con, "besuch", 200)
        return dict(installiert=(konfig.addon_ordner / "RobsHandel.toc").exists(), selbsttest=selbsttest[0] if selbsttest else None, zahlen=zahlen,
                    gebuehren=gebuehren_pruefung(con), rechnungen=rechnungen(con), einstellungen=einstellungen(con), besuche=besuche,
                    letzter=con.execute("SELECT MAX(zeit) FROM addon_eintrag").fetchone()[0],
                    regeltest=(_eintraege(con, "regeltest", 1) or [None])[0])
    except Exception:
        return None                     # Tabelle fehlt in einer Datenbank, die noch kein neuer Sammler geoeffnet hat
