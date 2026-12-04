"""Abfragen fuer die Statusseite, den Befehl status und die Tests. Hier wird nur gelesen.

Wichtig fuer die Beobachtungsliste: Fehlt ein Item im neuesten Stand, heisst das "verschwunden".
Das ist kein Verkauf. Als bestaetigter lokaler Verkauf zaehlt nur, was in der TSM-Buchhaltung steht.
"""

import json
import os

from .sammler import lesen, preisdatei

DATA ="AUCTIONDB_NON_COMMODITY_DATA"
STAT = "AUCTIONDB_NON_COMMODITY_SCAN_STAT"

# Schaetzung aus Plan Abschnitt 5, je Stundenstand: Rohtext DATA + SCAN_STAT und die zwei Stundentabellen
PLAN_ROH_JE_STAND = 62_600 + 39_300
PLAN_TABELLEN_JE_STAND = 230_000
PLAN_MB_JE_MONAT = 250


# ---------------------------------------------------------------------------
# Staende und Verlauf
# ---------------------------------------------------------------------------

def stunden_staende(con, realm, seit=None, tag=DATA):
    """Stundenstaende unseres Realms, aelteste zuerst."""
    return con.execute(
        "SELECT id, download_time, zeilen, abstand_s, luecke_s, pruefung, ausgewertet, bekannt_seit FROM stand "
        "WHERE tag=? AND markt=? AND abweichend=0 AND download_time>=? ORDER BY download_time, id",
        (tag, realm, seit or 0)).fetchall()


def item_nr(con, schluessel):
    z = con.execute("SELECT nr FROM item_schluessel WHERE schluessel=?", (schluessel,)).fetchone()
    return z[0] if z else None


def item_name(con, schluessel):
    z = con.execute("SELECT i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel=?", (schluessel,)).fetchone()
    return z[0] if z and z[0] else None


def tsm_staende_da(con, realm):
    """True, wenn es fuer unseren Realm mindestens einen Stundenstand der TSM-Preisdatei gibt (egal wie alt)."""
    try:
        return con.execute("SELECT 1 FROM stand WHERE tag=? AND markt=? AND abweichend=0 LIMIT 1", (DATA, realm)).fetchone() is not None
    except Exception:
        return False


def _oeff_markt_id(con, realm, konfig=None):
    """Id des eigenen Markts der oeffentlichen Quelle: aus den Einstellungen, sonst der einzige bzw. der mit der Fraktion des Realms."""
    if konfig is not None:
        try:
            from .sammler import oeffentlich
            m = oeffentlich.markt_lokal(con, konfig)
            return m["id"] if m else None
        except Exception:
            return None
    try:
        zeilen = con.execute("SELECT id, name FROM oeff_markt ORDER BY id").fetchall()
    except Exception:
        return None
    if len(zeilen) == 1:
        return zeilen[0]["id"]
    fraktion = str(realm or "").split("-")[-1].lower()
    passend = [z["id"] for z in zeilen if fraktion and fraktion in str(z["name"] or "").lower()]
    return passend[0] if len(passend) == 1 else None


def verlauf_oeffentlich(con, realm, schluessel, seit=None, konfig=None):
    """Stundenpunkte der oeffentlichen Marktquelle (oeff_preis) im Format von verlauf: min = billigstes Angebot, n = Auktionen,
    akt = 10. Perzentil (wie marktquelle). stand_id ist None, quelle 'oeffentlich'. Leer, wenn es keinen eigenen Markt gibt."""
    from .auswertung import marktquelle
    iid = marktquelle.item_id(schluessel)
    mid = _oeff_markt_id(con, realm, konfig)
    if iid is None or mid is None:
        return []
    try:
        zeilen = con.execute("SELECT zeit, min_unit, auktionen, p10_unit FROM oeff_preis WHERE markt_id=? AND item_id=? AND aufloesung='h' AND zeit>=? "
                             "ORDER BY zeit", (mid, iid, seit or 0)).fetchall()
    except Exception:
        return []
    return [dict(zeit=z["zeit"], stand_id=None, ausgewertet=True, da=z["min_unit"] is not None, min=z["min_unit"], n=z["auktionen"], akt=z["p10_unit"],
                 quelle="oeffentlich") for z in zeilen]


def verlauf(con, realm, schluessel, seit=None, konfig=None):
    """Je Stundenstand die Werte eines Items, aelteste zuerst.

    Jeder Eintrag: zeit, stand_id, ausgewertet (bool), da (bool), min, n, akt.
    Gibt es keinen einzigen Stundenstand der TSM-Preisdatei, kommt die Reihe aus der oeffentlichen Marktquelle (verlauf_oeffentlich,
    Eintraege dann mit quelle='oeffentlich'), damit Preisverlaeufe ohne TSM nicht leer sind.
    """
    if not tsm_staende_da(con, realm):
        return verlauf_oeffentlich(con, realm, schluessel, seit, konfig)
    nr = item_nr(con, schluessel)
    aus = []
    for z in con.execute(
            "SELECT s.id, s.download_time, s.ausgewertet, p.item_nr, p.min_buyout, p.num_auctions, p.mv_recent "
            "FROM stand s LEFT JOIN preis_stunde p ON p.stand_id=s.id AND p.item_nr=? "
            "WHERE s.tag=? AND s.markt=? AND s.abweichend=0 AND s.download_time>=? ORDER BY s.download_time, s.id",
            (nr if nr is not None else -1, DATA, realm, seit or 0)):
        aus.append(dict(zeit=z["download_time"], stand_id=z["id"], ausgewertet=bool(z["ausgewertet"]),
                        da=z["item_nr"] is not None, min=z["min_buyout"], n=z["num_auctions"], akt=z["mv_recent"]))
    return aus


# Herkunft eines Marktwerts (marktquelle.HERKUENFTE) als Wort fuer die Seiten
QUELLE_NAME = {"tsm": "TSM", "oeffentlich": "Marktanbieter", "scan": "deine Prüfung", "eigen": "eigene Verkäufe", "geschaetzt": "geschätzt"}


def herkunft(zeile, groesse, tsm_da=True):
    """Woher ein Wert einer Marktzeile (lager.Markt.zeile) kommt: (name, geschaetzt, grund).

    name: "TSM", "Marktanbieter", "deine Prüfung", "eigene Verkäufe" oder None (Wert fehlt und es gibt keine Preisdatei).
    geschaetzt: True, wenn die Guete 'geschaetzt' ist und der Wert nicht aus TSM kommt (ein alter TSM-Stand zeigt sein Alter
    schon am Stand; so bleibt mit TSM alles wie bisher). grund: der Satz dazu (fuer den Titeltext) oder None.
    Zeilen ohne Herkunft (alte Form) gelten als TSM. groesse: min, n, akt, mv14, h60, N, rmv, vpt, vq."""
    h = zeile.get("herkunft") if isinstance(zeile, dict) else None
    if not isinstance(h, dict):
        return "TSM", False, None
    art = h.get(groesse)
    grund = (zeile.get("grund") or {}).get(groesse)
    if art is None:
        return ("TSM" if tsm_da else None), False, grund
    geschaetzt = art != "tsm" and (zeile.get("guete") or {}).get(groesse) == "geschaetzt"
    return QUELLE_NAME.get(art, art), geschaetzt, grund


def ist_tsm(zeile, groesse, tsm_da=True):
    """True, wenn der Wert aus der Preisdatei kommt (oder fehlt, waehrend es eine Preisdatei gibt): dann bleiben die alten Texte."""
    return herkunft(zeile, groesse, tsm_da)[0] == "TSM"


def herkunft_text(zeile, groesse, tsm_da=True):
    """Kurzer Text fuer Berichte: 'TSM', 'Marktanbieter, geschätzt' oder '' (unbekannt)."""
    name, geschaetzt, _ = herkunft(zeile, groesse, tsm_da)
    return (name or "") + (", geschätzt" if geschaetzt and name else "")


def markt_tsm_da(markt):
    """True, wenn ein lager.Markt Werte aus einem TSM-Stand traegt. Ein Markt ohne Quelle (alte Form, Testattrappe) gilt als TSM."""
    quelle = getattr(markt, "quelle", None)
    if quelle is None:
        return True
    return bool(getattr(quelle, "zeit_tsm", None))


def lage(reihe):
    """Wie ein Item nach seinem Verlauf dasteht.

    status: 'kein Stand' | 'angeboten' | 'verschwunden' | 'nie gesehen'
    Ein verschwundenes Angebot ist kein Verkauf: Es kann verkauft, abgelaufen oder zurueckgezogen sein.
    """
    gewertet = [r for r in reihe if r["ausgewertet"]]
    if not gewertet:
        return dict(status="kein Stand")
    letzter = gewertet[-1]
    if letzter["da"]:
        return dict(status="angeboten", zeit=letzter["zeit"])
    zuletzt = None
    seit = None
    for r in gewertet:
        if r["da"]:
            zuletzt, seit = r, None
        elif zuletzt is not None and seit is None:
            seit = r
    if zuletzt is None:
        return dict(status="nie gesehen")
    return dict(status="verschwunden", zuletzt_da=zuletzt["zeit"], seit=seit["zeit"])


def bestaetigte_verkaeufe(con, schluessel, seit=None):
    """Eigene Verkaeufe am Auktionshaus laut TSM-Buchhaltung: (Zeilen, Stueck).

    Nur das zaehlt als bestaetigter lokaler Verkauf. Aus dem Verschwinden eines Angebots wird nie ein Verkauf abgeleitet.
    """
    z = con.execute(
        "SELECT COUNT(*), COALESCE(SUM(quantity), 0) FROM buchung WHERE art='verkauf' AND source='Auction' AND fehlt_seit IS NULL "
        "AND (item=? OR item LIKE ?) AND time>=?", (schluessel, schluessel + "::%", seit or 0)).fetchone()
    return z[0], z[1]


def beobachtungsliste(con, realm, seit=None):
    """Die Beobachtungsgruppen mit dem Verlauf jedes Items.

    Gibt eine Liste von Gruppen zurueck: versuch, gruppe, items=[{item, name, reihe, lage, letzter, vorher, verkaeufe}].
    """
    staende = stunden_staende(con, realm, seit)
    ids = [s["id"] for s in staende]
    zeilen = con.execute("SELECT versuch, gruppe, item, name FROM beobachtung WHERE entfernt_seit IS NULL ORDER BY versuch, gruppe, name, item").fetchall()
    nummern = {}
    for z in zeilen:
        nummern[z["item"]] = item_nr(con, z["item"])
    werte = {}
    nrs = [n for n in nummern.values() if n is not None]
    if ids and nrs:
        for teil in range(0, len(ids), 400):
            stueck = ids[teil:teil + 400]
            sql = ("SELECT stand_id, item_nr, min_buyout, num_auctions, mv_recent FROM preis_stunde WHERE stand_id IN (%s) AND item_nr IN (%s)"
                   % (",".join("?" * len(stueck)), ",".join("?" * len(nrs))))
            for w in con.execute(sql, stueck + nrs):
                werte[(w["stand_id"], w["item_nr"])] = (w["min_buyout"], w["num_auctions"], w["mv_recent"])
    gruppen = []
    for z in zeilen:
        nr = nummern[z["item"]]
        reihe = []
        for s in staende:
            w = werte.get((s["id"], nr))
            reihe.append(dict(zeit=s["download_time"], stand_id=s["id"], ausgewertet=bool(s["ausgewertet"]), da=w is not None,
                              min=w[0] if w else None, n=w[1] if w else None, akt=w[2] if w else None))
        da = [r for r in reihe if r["da"]]
        eintrag = dict(item=z["item"], name=z["name"] or item_name(con, z["item"]) or z["item"], reihe=reihe, lage=lage(reihe),
                       letzter=da[-1] if da else None, vorher=da[-2] if len(da) > 1 else None,
                       verkaeufe=bestaetigte_verkaeufe(con, z["item"]))
        if not gruppen or (gruppen[-1]["versuch"], gruppen[-1]["gruppe"]) != (z["versuch"], z["gruppe"]):
            gruppen.append(dict(versuch=z["versuch"], gruppe=z["gruppe"], items=[]))
        gruppen[-1]["items"].append(eintrag)
    return gruppen


def versuche(con):
    """Kopfdaten der Versuche aus beobachtung.toml (Titel, Zeitfenster, Regeln je Gruppe steht in der Datei)."""
    z = con.execute("SELECT wert FROM meta WHERE schluessel='beobachtung_versuche'").fetchone()
    try:
        return json.loads(z[0]) if z else []
    except ValueError:
        return []


# ---------------------------------------------------------------------------
# Quellen, Luecken, Laeufe
# ---------------------------------------------------------------------------

def letzter_lauf(con):
    return con.execute("SELECT * FROM lauf ORDER BY id DESC LIMIT 1").fetchone()


def quellen(con, konfig, jetzt):
    """Stand jeder Quelle: was zuletzt gelesen wurde und wie alt es ist."""
    aus = []
    realm, region = konfig["markt"]["realm"], konfig["markt"]["region"]
    dv = con.execute("SELECT * FROM datei_version WHERE quelle='preisdatei' ORDER BY id DESC LIMIT 1").fetchone()
    ok = con.execute("SELECT * FROM datei_version WHERE quelle='preisdatei' AND ergebnis='ok' ORDER BY id DESC LIMIT 1").fetchone()
    for tag, spez in preisdatei.TAGS.items():
        markt = realm if "NON_COMMODITY" in tag else region
        s = con.execute("SELECT * FROM stand WHERE tag=? AND markt=? AND abweichend=0 ORDER BY download_time DESC, id DESC LIMIT 1", (tag, markt)).fetchone()
        n = con.execute("SELECT COUNT(*) FROM stand WHERE tag=? AND markt=? AND abweichend=0", (tag, markt)).fetchone()[0]
        schwelle = int(konfig["sammler"]["luecke_minuten"]) * 60 if spez["takt"] == "stunde" else int(konfig["sammler"]["luecke_tag_stunden"]) * 3600
        alter = jetzt - s["download_time"] if s else None
        if s is None and dv is None:
            ampel = "grau"         # TSM-Preisdatei nie gesehen: freiwillige Quelle, kein Fehler (quellen_zustand)
        elif s is None:
            ampel = "rot"
        elif not s["pruefung"].startswith("ok"):
            ampel = "rot"
        elif alter > 2 * schwelle:
            ampel = "rot"
        elif alter > schwelle:
            ampel = "gelb"
        else:
            ampel = "gruen"
        aus.append(dict(art="preis", name=tag, markt=markt, takt=spez["takt"], staende=n, zeit=s["download_time"] if s else None, alter=alter,
                        zeilen=s["zeilen"] if s else None, pruefung=s["pruefung"] if s else "noch kein Stand", ampel=ampel, schwelle=schwelle))
    app = dict(letzte_fassung=dv["mtime"] if dv else None, letzte_ergebnis=dv["ergebnis"] if dv else None,
               letzte_hinweis=dv["hinweis"] if dv else None, last_sync=ok["last_sync"] if ok else None,
               app_version=ok["app_version"] if ok else None, gelesen=dv["zuletzt_gesehen"] if dv else None)
    dateien = []
    for quelle, titel, anmerkung in (
            ("tsm", "TradeSkillMaster.lua (Buchhaltung, Gold, Bestand, Itemtabelle)", "Das Spiel schreibt sie beim Ausloggen und bei /reload."),
            ("syndicator", "Syndicator.lua (Taschen, Bank, Post, Auktionen)", "Das Spiel schreibt sie beim Ausloggen und bei /reload.")):
        d = con.execute("SELECT * FROM datei_version WHERE quelle=? ORDER BY id DESC LIMIT 1", (quelle,)).fetchone()
        n = con.execute("SELECT COUNT(*) FROM datei_version WHERE quelle=?", (quelle,)).fetchone()[0]
        dateien.append(dict(quelle=quelle, titel=titel, anmerkung=anmerkung, fassungen=n, mtime=d["mtime"] if d else None,
                            alter=jetzt - d["mtime"] if d else None, ergebnis=d["ergebnis"] if d else "noch nicht gelesen",
                            hinweis=d["hinweis"] if d else None))
    for datei in ("ereignisse.toml", "beobachtung.toml", "einstellungen.toml"):
        d = con.execute("SELECT * FROM konfig_version WHERE datei=? ORDER BY id DESC LIMIT 1", (datei,)).fetchone()
        n = con.execute("SELECT COUNT(*) FROM konfig_version WHERE datei=?", (datei,)).fetchone()[0]
        dateien.append(dict(quelle=datei, titel=datei + " (von Hand gepflegt)", anmerkung="", fassungen=n, mtime=d["bekannt_seit"] if d else None,
                            alter=jetzt - d["bekannt_seit"] if d else None, ergebnis=d["ergebnis"] if d else "noch nicht gelesen", hinweis=None))
    return dict(preis=aus, app=app, dateien=dateien, zustand=quellen_zustand(con, konfig, jetzt))


# Alle Dateien anderer Programme sind freiwillige Zusatzquellen (Autonomie, 01.12.2026). Je Quelle: Name in datei_version,
# Titel, Pfad-Eigenschaft der Konfig, eigen (True nur fuer RobsHandel.lua), takt ("stunde": die TSM-App schreibt stuendlich,
# sonst schreibt das Spiel beim Ausloggen und bei /reload, "fest": Datei eines Addons, aendert sich nur mit dessen Update)
# und der eigene Ersatz, wenn die Quelle fehlt.
QUELLEN = (
    dict(quelle="addon", titel="GROB (eigenes Addon, RobsHandel.lua)", pfad="addon_sv", eigen=True, takt="spiel", ersatz=None),
    dict(quelle="preisdatei", titel="TSM-Preisdatei (TSM-App, AppData.lua)", pfad="preisdatei", eigen=False, takt="stunde",
         ersatz="öffentliche Marktquelle (forever-ah.com) und eigene Preisverläufe"),
    dict(quelle="tsm", titel="TSM-Buchhaltung (TradeSkillMaster.lua)", pfad="tsm_sv", eigen=False, takt="spiel",
         ersatz="eigene Buchhaltung des Addons (Verkäufe, Käufe, Gold)"),
    dict(quelle="syndicator", titel="Syndicator (Taschen, Bank, Post, Auktionen)", pfad="syndicator_sv", eigen=False, takt="spiel",
         ersatz="eigene Bestandserfassung des Addons"),
    dict(quelle="fojji", titel="FojjiCore (gelernte Rezepte)", pfad="fojji_sv", eigen=False, takt="spiel",
         ersatz="eigene Rezepterfassung des Addons (Berufsfenster einmal öffnen)"),
    dict(quelle="rezeptdatei", titel="FojjiCore_Professions (alle Rezepte)", pfad="rezeptdatei", eigen=False, takt="fest",
         ersatz="eigene Rezepterfassung des Addons; alle Rezepte aus den Spieldaten sind geplant"),
    dict(quelle="fishfry", titel="FishFry (alte Angelsitzungen)", pfad="fishfry_sv", eigen=False, takt="spiel",
         ersatz="eigenes Journal des Addons (erkennt Angeln selbst)"),
)

# Eine Datei, die das Spiel schreibt, gilt als veraltet, wenn RobsHandel.lua um so viel neuer ist: Alle SavedVariables
# entstehen beim selben Ausloggen. Spielraum, weil ein Addon fuer einzelne Charaktere ausgeschaltet sein kann.
SPIEL_VERALTET_S = 3 * 86400


def quellen_zustand(con, konfig, jetzt, kennzeichen=lesen.kennzeichen):
    """Stand jeder Datei, aus der das Programm liest. zustand ist einer von:
    da: Die Datei ist da und aktuell.
    veraltet: Sie war schon da, ist aber nicht mehr da oder wird nicht mehr geschrieben. Bisher Gelesenes bleibt.
    nie_gesehen: Nie da gewesen. Bei fremden Quellen (freiwillig=True) ist das kein Fehler; es gilt der Ersatz.
    Nur lesend: os.stat je Pfad und die letzte Zeile in datei_version."""
    stunde_s = 2 * int(konfig["sammler"]["luecke_minuten"]) * 60
    roh = []
    for q in QUELLEN:
        try:
            pfad = getattr(konfig, q["pfad"])
        except Exception:      # Pfad laesst sich nicht bilden: wie eine fehlende Datei
            pfad = None
        k = kennzeichen(pfad) if pfad is not None else None
        d = con.execute("SELECT mtime, ergebnis, hinweis FROM datei_version WHERE quelle=? ORDER BY id DESC LIMIT 1", (q["quelle"],)).fetchone()
        n = con.execute("SELECT COUNT(*) FROM datei_version WHERE quelle=?", (q["quelle"],)).fetchone()[0]
        mtime = k[0] // 1_000_000_000 if k else (d["mtime"] if d else None)
        roh.append((q, pfad, k, d, n, mtime))
    eigen_mtime = next((m for q, _, k, _, _, m in roh if q["quelle"] == "addon" and k), None)
    aus = []
    for q, pfad, k, d, n, mtime in roh:
        alter = jetzt - mtime if mtime is not None else None
        if k is None and d is None:
            zustand = "nie_gesehen"
            if q["eigen"]:
                text = "Noch nicht gesehen: Addon installieren, einloggen, dann /reload oder ausloggen."
            else:
                text = "Nicht vorhanden. Freiwillig, kein Fehler. Ersatz: %s." % q["ersatz"]
        elif k is None:
            zustand = "veraltet"
            text = "War schon da, ist jetzt nicht mehr da. Bisher Gelesenes bleibt." + (" Ersatz: %s." % q["ersatz"] if q["ersatz"] else "")
        elif q["takt"] == "stunde" and alter is not None and alter > stunde_s:
            zustand = "veraltet"
            text = "Seit %d Minuten kein neuer Stand. Läuft die TSM-App?" % (alter // 60)
        elif q["takt"] == "spiel" and not q["eigen"] and eigen_mtime is not None and mtime is not None and eigen_mtime - mtime > SPIEL_VERALTET_S:
            zustand = "veraltet"
            text = ("Wird seit %d Tagen nicht mehr geschrieben (Addon ausgeschaltet oder entfernt?). Bisher Gelesenes bleibt. Ersatz: %s."
                    % ((eigen_mtime - mtime) // 86400, q["ersatz"]))
        else:
            zustand = "da"
            text = "Da." if q["eigen"] else "Da, wird als Zusatz gelesen."
        aus.append(dict(quelle=q["quelle"], titel=q["titel"], eigen=q["eigen"], pfad=str(pfad) if pfad is not None else None,
                        vorhanden=k is not None, zustand=zustand, freiwillig=not q["eigen"], mtime=mtime, alter=alter, fassungen=n,
                        ergebnis=d["ergebnis"] if d else None, hinweis=d["hinweis"] if d else None, ersatz=q["ersatz"], text=text))
    return aus


def _abdeckung(laeufe, von, bis):
    """Sekunden des Zeitraums, in denen der Sammler lief."""
    summe = 0
    for l in laeufe:
        a = max(von, l["start"])
        b = min(bis, l["ende"] if l["ende"] is not None else l["herzschlag"])
        if b > a:
            summe += b - a
    return summe


def luecken(con, konfig, jetzt):
    """Alle vermerkten Luecken mit Dauer und Ursache, dazu eine laufende Luecke, falls der neueste Stand zu alt ist."""
    laeufe = con.execute("SELECT start, herzschlag, ende FROM lauf ORDER BY id").fetchall()
    aus = []
    for s in con.execute("SELECT tag, markt, takt, download_time, abstand_s, luecke_s FROM stand WHERE luecke_s IS NOT NULL ORDER BY download_time DESC, tag"):
        von, bis = s["download_time"] - s["luecke_s"], s["download_time"]
        lief = _abdeckung(laeufe, von, bis)
        aus.append(dict(tag=s["tag"], markt=s["markt"], takt=s["takt"], von=von, bis=bis, dauer=s["luecke_s"], sammler_lief=lief, offen=False,
                        ursache="Der Sammler lief nicht durchgehend." if lief < 0.95 * s["luecke_s"] else "Der Sammler lief; die TSM-App hat keinen neuen Stand geliefert."))
    realm = konfig["markt"]["realm"]
    for tag in preisdatei.STUNDEN_TAGS:
        s = con.execute("SELECT download_time FROM stand WHERE tag=? AND markt=? AND abweichend=0 ORDER BY download_time DESC LIMIT 1", (tag, realm)).fetchone()
        schwelle = int(konfig["sammler"]["luecke_minuten"]) * 60
        if s is not None and jetzt - s["download_time"] > schwelle:
            aus.insert(0, dict(tag=tag, markt=realm, takt="stunde", von=s["download_time"], bis=None, dauer=jetzt - s["download_time"],
                               sammler_lief=_abdeckung(laeufe, s["download_time"], jetzt), offen=True,
                               ursache="Seit dem letzten Stand ist mehr Zeit vergangen als ueblich. Laeuft die TSM-App?"))
    return aus


# ---------------------------------------------------------------------------
# Bestand, Gold, Buchhaltung, Termine, Meldungen, Speicher
# ---------------------------------------------------------------------------

def bestand_je_charakter(con):
    aus = []
    from .auswertung import bestandswahl          # je Charakter die neuere Aufnahme aus eigener Erfassung und Syndicator
    for a in con.execute("SELECT * FROM bestand_aufnahme WHERE id IN %s ORDER BY charakter" % bestandswahl.id_liste(con)):
        orte = {z["ort"]: (z["n"], z["stueck"]) for z in con.execute(
            "SELECT ort, COUNT(*) n, SUM(menge) stueck FROM bestand WHERE aufnahme_id=? GROUP BY ort", (a["id"],))}
        frei = con.execute("SELECT COUNT(DISTINCT item_id), COALESCE(SUM(menge),0) FROM bestand WHERE aufnahme_id=? AND COALESCE(gebunden,0)=0 AND ort<>'auktion'", (a["id"],)).fetchone()
        gold = con.execute("SELECT kupfer, zeit FROM gold_stand WHERE quelle IN ('syndicator','eigen') AND charakter=? ORDER BY zeit DESC LIMIT 1", (a["charakter"],)).fetchone()
        gold_tsm = con.execute("SELECT kupfer, zeit FROM gold_stand WHERE quelle='tsm' AND charakter=? ORDER BY zeit DESC LIMIT 1", (a["charakter"],)).fetchone()
        aus.append(dict(charakter=a["charakter"], quelle=a["quelle"], aufnahme=a["datei_mtime"], bekannt_seit=a["bekannt_seit"], plaetze=a["plaetze"], orte=orte,
                        handelbar_items=frei[0], handelbar_stueck=frei[1],
                        gold=gold["kupfer"] if gold else None, gold_tsm=gold_tsm["kupfer"] if gold_tsm else None))
    return aus


def termine(con):
    return con.execute(
        "SELECT e.*, (SELECT MIN(bekannt_seit) FROM ereignis x WHERE x.kennung=e.kennung) AS erstmals FROM ereignis e "
        "WHERE e.fassung=(SELECT MAX(fassung) FROM ereignis y WHERE y.kennung=e.kennung) AND e.entfernt_seit IS NULL ORDER BY e.beginn, e.kennung").fetchall()


def meldungen(con, anzahl=40, nur_wichtige=False):
    wo = "WHERE stufe IN ('warnung','fehler')" if nur_wichtige else ""
    return con.execute("SELECT * FROM zustand %s ORDER BY id DESC LIMIT ?" % wo, (anzahl,)).fetchall()


def speicher(con, konfig):
    """Speicherverbrauch und Hochrechnung gegen die Schaetzung aus Plan Abschnitt 5."""
    pfad = str(konfig.db_pfad)
    groesse = sum(os.path.getsize(pfad + e) for e in ("", "-wal") if os.path.exists(pfad + e))
    realm = konfig["markt"]["realm"]
    n_stunde = con.execute("SELECT COUNT(*) FROM stand WHERE tag=? AND markt=? AND abweichend=0", (DATA, realm)).fetchone()[0]
    roh = con.execute("SELECT COALESCE(SUM(LENGTH(r.daten)),0) FROM stand s JOIN roh r ON r.id=s.roh_id WHERE s.takt='stunde'").fetchone()[0]
    roh_alles = con.execute("SELECT COUNT(*), COALESCE(SUM(LENGTH(daten)),0), COALESCE(SUM(laenge),0) FROM roh").fetchone()
    aus = dict(db_bytes=groesse, stundenstaende=n_stunde, roh_anzahl=roh_alles[0], roh_bytes=roh_alles[1], roh_entpackt=roh_alles[2],
               roh_je_stand=roh / n_stunde if n_stunde else None,
               plan_roh_je_stand=PLAN_ROH_JE_STAND, plan_tabellen_je_stand=PLAN_TABELLEN_JE_STAND, plan_mb_je_monat=PLAN_MB_JE_MONAT)
    # Zuwachs: Der Sammler notiert nach jedem neuen Stundenstand die belegte Groesse der Datenbank (Tabelle groesse).
    # Der erste Punkt liegt nach dem ersten Einlesen von Itemtabelle und Buchhaltung; der Zuwachs danach ist der laufende Bedarf.
    punkte = con.execute("SELECT zeit, db_bytes, stundenstaende FROM groesse ORDER BY zeit").fetchall()
    if len(punkte) >= 2 and punkte[-1]["stundenstaende"] - punkte[0]["stundenstaende"] >= 3:
        d = punkte[-1]["stundenstaende"] - punkte[0]["stundenstaende"]
        aus["zuwachs_je_stand"] = (punkte[-1]["db_bytes"] - punkte[0]["db_bytes"]) / d
        aus["zuwachs_staende"] = d
        aus["zuwachs_seit"] = punkte[0]["zeit"]
        aus["hochrechnung_mb_je_monat"] = aus["zuwachs_je_stand"] * 24 * 30 / 1e6
    return aus


def merke_groesse(con, konfig, jetzt):
    """Notiert die belegte Groesse der Datenbank, wenn seit der letzten Notiz ein Stundenstand dazugekommen ist. Nur fuer den Sammler."""
    n = con.execute("SELECT COUNT(*) FROM stand WHERE tag=? AND markt=? AND abweichend=0", (DATA, konfig["markt"]["realm"])).fetchone()[0]
    letzte = con.execute("SELECT stundenstaende FROM groesse ORDER BY zeit DESC LIMIT 1").fetchone()
    if letzte is not None and letzte["stundenstaende"] == n:
        return False
    seiten = con.execute("PRAGMA page_count").fetchone()[0] - con.execute("PRAGMA freelist_count").fetchone()[0]
    con.execute("INSERT OR REPLACE INTO groesse (zeit, db_bytes, stundenstaende) VALUES (?,?,?)",
                (jetzt, seiten * con.execute("PRAGMA page_size").fetchone()[0], n))
    return True


def sicherungen(konfig):
    """Vorhandene Sicherungen als Liste (Name, Bytes), aelteste zuerst."""
    from . import sicherung
    return [(p.name, p.stat().st_size) for p in sicherung.vorhandene(konfig)]
