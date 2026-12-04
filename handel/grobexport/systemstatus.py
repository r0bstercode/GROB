"""GROB-Export (Luecken des Spielfensters, 03.12.2026, Teil H): eine kleine Fassung von System > Status fuer das Spiel, gerechnet wie die
Seite (handel\\fenster\\analyseseiten._reiter_status mit abfragen.letzter_lauf, quellen, luecken, speicher, meldungen). Nur Zahlen und
Schluessel; die Woerter baut das Addon. Beschrieben in doku\\Spielfenster-Exportfelder-2026-12-03.md.

  sysStatus = dict(
    sl    1 = Sammler laeuft (letzter Lauf ohne Ende), 0 = laeuft nicht; ss Start des laufenden Sammlers (Unix-Zeit, nur wenn sl = 1)
    q     Quellen der Preisdatei (Tabelle "Quellen: Alter und Zustand"): [dict(k Kennung (TSM-Kennung ohne "AUCTIONDB_", klein, z. B.
          "non_commodity_data"), t "h" stuendlich / "d" taeglich, z Zeit des neuesten Stands (Unix, fehlt ohne Stand), a Ampel gruen/gelb/rot/
          grau, p Pruefung ok/kein/auff (auffaellig), n Zahl der Staende)]. Das Alter rechnet das Addon aus z und erzeugt.
    app   TSM-App: z letzte Fassung der Preisdatei (Unix, fehlt: nie gelesen), ok 1 = mit Ergebnis ok
    l     Zahl der Luecken in den Stundenstaenden (wie die Kachel), lo 1 = gerade laeuft eine Luecke
    fp    Staende "nicht ausgewertet" (Kachel Formatpruefung), ab abgewiesene Dateifassungen
    db    Groesse der Datenbank in Bytes (Datei und -wal; Kachel Speicher)
    mw    Warnungen und mf Fehler unter den neuesten MELDUNGEN Meldungen (Tabelle Meldungen; fehlen bei 0))
Gleicher Datenstand -> gleiche Bytes: keine Uhrzeit ausser den Zeiten aus der Datenbank (db aendert sich mit dem Datenstand).
"""

import os

BUDGET = {"sysStatus": 1500}
MELDUNGEN = 30


def _pruefung(text):
    t = str(text or "")
    if t.startswith("ok"):
        return "ok"
    if t == "noch kein Stand":
        return "kein"
    return "auff"


def abschnitte(con, konfig, jetzt, kontext):
    from handel import abfragen
    aus = {}
    lauf = abfragen.letzter_lauf(con)
    laeuft = lauf is not None and lauf["ende"] is None
    aus["sl"] = 1 if laeuft else 0
    if laeuft and lauf["start"]:
        aus["ss"] = int(lauf["start"])
    try:
        q = abfragen.quellen(con, konfig, jetzt)
        zeilen = []
        for p in q.get("preis") or ():
            e = dict(k=str(p["name"]).replace("AUCTIONDB_", "").lower()[:40], t="h" if p.get("takt") == "stunde" else "d",
                     a=str(p.get("ampel") or "grau")[:6], p=_pruefung(p.get("pruefung")), n=int(p.get("staende") or 0))
            if p.get("zeit"):
                e["z"] = int(p["zeit"])
            zeilen.append(e)
        if zeilen:
            aus["q"] = zeilen
        app = q.get("app") or {}
        a = {}
        if app.get("letzte_fassung"):
            a["z"] = int(app["letzte_fassung"])
        a["ok"] = 1 if app.get("letzte_ergebnis") == "ok" else 0
        aus["app"] = a
    except Exception:
        pass
    try:
        luecken = abfragen.luecken(con, konfig, jetzt)
        aus["l"] = len({(x["von"], x["bis"]) for x in luecken if not x["offen"] and x["takt"] == "stunde"})
        if any(x["offen"] for x in luecken):
            aus["lo"] = 1
    except Exception:
        pass
    try:
        aus["fp"] = con.execute("SELECT COUNT(*) FROM stand WHERE pruefung LIKE 'nicht ausgewertet%'").fetchone()[0]
        aus["ab"] = con.execute("SELECT COUNT(*) FROM datei_version WHERE ergebnis LIKE 'abgewiesen%'").fetchone()[0]
    except Exception:
        pass
    try:
        pfad = str(konfig.db_pfad)
        aus["db"] = sum(os.path.getsize(pfad + e) for e in ("", "-wal") if os.path.exists(pfad + e))
    except Exception:
        pass
    try:
        stufen = [z["stufe"] for z in abfragen.meldungen(con, MELDUNGEN)]
        if stufen.count("warnung"):
            aus["mw"] = stufen.count("warnung")
        if stufen.count("fehler"):
            aus["mf"] = stufen.count("fehler")
    except Exception:
        pass
    return {"sysStatus": aus}
