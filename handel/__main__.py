"""Befehle des Handelsassistenten. Aufruf im Projektordner: python -m handel <befehl>

  lauf       Sammler starten und laufen lassen (macht Start.cmd, ohne Fenster)
  stopp      laufenden Sammler sauber beenden (macht Stopp.cmd)
  status     kurz anzeigen, ob der Sammler laeuft und was zuletzt ankam
  oeffne     Seiten oeffnen: im Programmfenster ([fenster] art = "programm") oder im Browser (art = "browser")
  fenster    das Programmfenster GROB: fenster [/pfad] [--edge | --browser] (eigener Prozess, nur ein Fenster; macht das Symbol)
  symbole    Symbolsatz: symbole schreiben | symbole pruefen | symbole bilder (symbole.toml -> GrobSymbole.lua, daten/icons)
  einmal     eine Runde von Hand: alle Quellen einmal lesen (nur wenn der Sammler nicht laeuft)
  pruefe     jeden gespeicherten Rohtext entpacken und gegen seine Pruefsumme pruefen
  auswerten  Staende erneut aus dem Rohtext auswerten: auswerten <stand.id> [--erzwingen] oder auswerten --offene
  stand      Stand.md und stand.json im Ordner berichte schreiben (macht Stand.cmd)
  alarmtest  einmal den Alarmton und die Windows-Benachrichtigung ausloesen
  replay     Probekonto aus den gespeicherten Stundenstaenden neu rechnen und mit dem laufenden Konto vergleichen
  woche      Wochenbericht schreiben: woche [JJJJ WW], ohne Angabe die laufende Woche
  addon      Addon GROB: addon plan | addon installieren | addon testfaelle | addon daten
  import     oeffentliche Marktquelle abrufen (nur mit Schalter 2): import [N | --alle] [--neu] | import status | import bericht
             N = hoechstens so viele Items aus der Warteschlange (ohne Angabe: [quellen] erste_runde), --alle = die ganze Warteschlange,
             --neu = gescheiterte Eintraege wieder zulassen. Laeuft auch neben dem Sammler.
  entscheide Wirtschaftsengine: entscheide [<item|rezept> ...] [--bis ZEIT] [--json] [--db PFAD]; ohne Angabe die Einheiten aus
             [engine] einheiten. Nur lesend; --bis rechnet mit dem damaligen Wissensstand (JJJJ-MM-TT HH:MM).
  einrichten einstellungen.toml anlegen: sucht Spielordner, Account, Realm, Markt und Charaktere und fragt nur, was fehlt.
             einrichten [--zeige] [--ja] [--netz]; --zeige nur anzeigen, --ja ohne Fragen, --netz Haus beim Anbieter pruefen.
             Eine vorhandene einstellungen.toml bleibt unberuehrt (dann nur die Unterschiede).
  autostart  Start mit Windows (nur der eigene Benutzer, Voreinstellung aus): autostart status | autostart an | autostart aus
  backtest   Backtest der Wirtschaftsengine: backtest [--von JJJJ-MM-TT] [--bis ...] [--einheit X ...] [--schritt STUNDEN]
             [--wissen zeit|bekannt] [--absatz vorsichtig|engine] [--engine name=wert ...] [--db PFAD] [--json] [--alle]; ohne Angabe die letzten
             14 Tage stuendlich. Nur lesend; Messlatte neben dem Live-Betrieb, keine Schranke.
"""

import sys
import time

from . import konfig as konfigm


def _zeit(t):
    return time.strftime("%d.%m. %H:%M:%S", time.localtime(t)) if t else "-"


def _alter(t, jetzt=None):
    if not t:
        return "-"
    s = int((jetzt or time.time()) - t)
    if s < 120:
        return "%d s" % s
    if s < 7200:
        return "%d min" % (s // 60)
    return "%d h %02d min" % (s // 3600, s % 3600 // 60)


def befehl_lauf(konfig, args):
    from .dienst import Dienst
    code = Dienst(konfig).lauf()
    if code == 2:
        print("GROB läuft schon; ein zweiter Start ist nicht nötig.")
    return code


def befehl_stopp(konfig, args):
    from .dienst import Dienst
    d = Dienst(konfig)
    if not d.laeuft():
        print("Der Sammler laeuft nicht.")
        return 0
    print("Sammler wird beendet ...")
    if d.fordere_stopp():
        print("Der Sammler ist beendet.")
        return 0
    print("Der Sammler hat nicht rechtzeitig geantwortet. Bitte in einer Minute erneut versuchen.")
    return 1


def befehl_status(konfig, args):
    from .daten import db as dbm
    from .dienst import Dienst
    d = Dienst(konfig)
    laeuft = d.laeuft()
    info = d.lauf_info() if laeuft else {}
    print("Sammler: %s" % ("laeuft seit %s (Prozess %s)" % (_zeit(info.get("start")), info.get("pid")) if laeuft else "laeuft nicht"))
    if laeuft and info.get("port"):
        print("Statusseite: http://127.0.0.1:%s/" % info["port"])
    if not konfig.db_pfad.exists():
        print("Es gibt noch keine Datenbank: %s" % konfig.db_pfad)
        return 0
    con = dbm.verbinde(konfig.db_pfad, nur_lesen=True)
    try:
        print("Datenbank: %s (%.1f MB)" % (konfig.db_pfad, konfig.db_pfad.stat().st_size / 1e6))
        print()
        print("%-36s %-11s %7s %-15s %-9s %s" % ("Tag", "Markt", "Staende", "letzter Stand", "Alter", "Pruefung"))
        for z in con.execute(
                "SELECT s.tag, s.markt, COUNT(*) n, MAX(s.download_time) dl, "
                "(SELECT pruefung FROM stand x WHERE x.tag=s.tag AND x.markt=s.markt ORDER BY download_time DESC, id DESC LIMIT 1) p "
                "FROM stand s GROUP BY s.tag, s.markt ORDER BY s.tag"):
            print("%-36s %-11s %7d %-15s %-9s %s" % (z["tag"], z["markt"], z["n"], _zeit(z["dl"]), _alter(z["dl"]), z["p"]))
        dv = con.execute("SELECT * FROM datei_version WHERE quelle='preisdatei' ORDER BY id DESC LIMIT 1").fetchone()
        if dv:
            print()
            print("Preisdatei zuletzt gelesen: Fassung von %s, Ergebnis %s (%s), lastSync %s" % (
                _zeit(dv["mtime"]), dv["ergebnis"], dv["hinweis"], _zeit(dv["last_sync"])))
        luecken = con.execute("SELECT COUNT(*) FROM stand WHERE luecke_s IS NOT NULL").fetchone()[0]
        print("Luecken: %d" % luecken)
        print()
        print("Letzte Meldungen:")
        for z in reversed(con.execute("SELECT * FROM zustand ORDER BY id DESC LIMIT 12").fetchall()):
            print("  %s  %-8s %-11s %s" % (_zeit(z["zeit"]), z["stufe"], z["quelle"], z["text"]))
    finally:
        con.close()
    return 0


def befehl_oeffne(konfig, args):
    import webbrowser
    from .dienst import Dienst
    if konfig["fenster"].get("seite") is False:
        print("Die Seite ist ausgeschaltet ([fenster] seite = false). GROB läuft im Hintergrund und hält Daten.lua frisch;")
        print("das Symbol im Infobereich zeigt den Stand.")
        return 0
    if konfig["fenster"].get("art", "programm") == "programm":
        from . import programmfenster
        # eigenes Fenster in eigenem Prozess; laeuft der Sammler noch nicht, zeigt es erst einen Hinweis und dann die Seite.
        # Start.cmd startet den Sammler unmittelbar davor: kurz warten, bis er seine Sperre hat (sonst blitzt der Hinweis auf).
        d = Dienst(konfig)
        ende = time.monotonic() + 5
        while not d.laeuft() and time.monotonic() < ende:
            time.sleep(0.25)
        try:
            programmfenster.starte_prozess(*programmfenster.befehl_fenster("/"))
            print("Das Programmfenster GROB öffnet sich.")
            return 0
        except OSError as e:
            print("Das Programmfenster ließ sich nicht starten (%s); die Seite öffnet sich im Browser." % e)
    d = Dienst(konfig)
    info = {}
    ende = time.monotonic() + 15      # der Sammler braucht nach dem Start einen Moment
    while time.monotonic() < ende:
        info = d.lauf_info() if d.laeuft() else {}
        if info.get("port"):
            break
        time.sleep(0.5)
    if not info.get("port"):
        if d.laeuft():
            print("Der Sammler laeuft, aber die Statusseite nicht. Naeheres steht in daten\\protokoll.log.")
        else:
            print("Der Sammler laeuft nicht. Naeheres steht in daten\\protokoll.log.")
        return 1
    adresse = "http://127.0.0.1:%s/" % info["port"]
    print("Statusseite: %s" % adresse)
    webbrowser.open(adresse)
    return 0


def befehl_fenster(konfig, args):
    """fenster [/pfad] [--edge | --browser]: das Programmfenster (handel\\programmfenster.py)."""
    from . import programmfenster
    return programmfenster.befehl(konfig, args)


def befehl_einmal(konfig, args):
    from . import protokoll, schranke, sperre
    from .daten import db as dbm
    from .dienst import quellen
    from .sammler import wache
    schranke.ordner(konfig.daten)
    s = sperre.Sperre(konfig.daten / "sammler.sperre")
    if not s.nimm():
        print("Der Sammler laeuft gerade und liest die Quellen selbst. Nichts zu tun.")
        return 2
    try:
        protokoll.richte_ein(konfig.daten)
        con = dbm.oeffne(konfig.db_pfad)
        w = wache.Wache(konfig, con, quellen(konfig), pause=1.0)
        for name, e in w.runde(sofort=True).items():
            print("%-14s %-11s %s" % (name, e.get("ergebnis"), e.get("hinweis") or ""))
        con.close()
    finally:
        s.gib_frei()
    return 0


def befehl_pruefe(konfig, args):
    from .daten import db as dbm
    from .sammler import preisdatei
    con = dbm.verbinde(konfig.db_pfad, nur_lesen=True)
    fehler = 0
    n = groesse = gepackt = 0
    for z in con.execute("SELECT id, laenge, LENGTH(daten) g FROM roh ORDER BY id").fetchall():
        try:
            preisdatei.rohtext(con, z["id"])
            n += 1
            groesse += z["laenge"]
            gepackt += z["g"]
        except Exception as e:
            fehler += 1
            print("FEHLER roh %d: %s" % (z["id"], e))
    print("Rohtexte: %d geprueft, %.1f MB entpackt, %.1f MB gespeichert, %d Fehler" % (n, groesse / 1e6, gepackt / 1e6, fehler))
    m = 0
    for z in con.execute("SELECT id FROM datei_version WHERE quelle='preisdatei' AND ergebnis='ok' ORDER BY id").fetchall():
        try:
            preisdatei.baue_datei(con, z["id"])
            m += 1
        except Exception as e:
            fehler += 1
            print("FEHLER Fassung %d: %s" % (z["id"], e))
    print("Fassungen der Preisdatei: %d bytegenau wieder zusammengesetzt" % m)
    doppelt = con.execute("SELECT COUNT(*) FROM (SELECT tag, markt, download_time FROM stand GROUP BY 1,2,3 HAVING COUNT(*)>1)").fetchone()[0]
    print("Staende mit mehrfach belegtem Zeitstempel: %d" % doppelt)
    offen = con.execute("SELECT COUNT(*) FROM stand WHERE pruefung LIKE 'nicht ausgewertet%'").fetchone()[0]
    print("Staende ohne Auswertung: %d" % offen)
    con.close()
    return 1 if fehler else 0


def befehl_auswerten(konfig, args):
    from . import sperre
    from .daten import db as dbm
    from .sammler import preisdatei
    if sperre.laeuft(konfig.daten / "sammler.sperre"):
        print("Bitte zuerst den Sammler beenden (Stopp.cmd).")
        return 2
    erzwingen = "--erzwingen" in args
    con = dbm.oeffne(konfig.db_pfad)
    if "--offene" in args:
        ids = [z["id"] for z in con.execute("SELECT id FROM stand WHERE pruefung LIKE 'nicht ausgewertet%' ORDER BY download_time")]
    else:
        ids = [int(a) for a in args if a.isdigit()]
    if not ids:
        print("Nichts auszuwerten. Aufruf: auswerten <stand.id> [--erzwingen] oder auswerten --offene")
    for i in ids:
        print("Stand %d: %s" % (i, preisdatei.werte_neu_aus(con, konfig, i, erzwingen)))
    con.close()
    return 0


def befehl_stand(konfig, args):
    from . import bericht
    from .daten import db as dbm
    if not konfig.db_pfad.exists():
        print("Es gibt noch keine Datenbank. Bitte zuerst Start.cmd doppelklicken.")
        return 1
    con = dbm.verbinde(konfig.db_pfad, nur_lesen=True)
    try:
        md, js = bericht.schreibe(con, konfig, int(time.time()))
    finally:
        con.close()
    print("Geschrieben:")
    print("  %s" % md)
    print("  %s" % js)
    print("Beide enthalten dasselbe. Eine Claude-Sitzung mit Lesezugriff auf den Projektordner kann sie ohne Vorwissen lesen.")
    return 0


def befehl_alarmtest(konfig, args):
    from . import alarm
    ok = alarm.melde("Handelsassistent: Probealarm", "So meldet sich der Alarm, wenn sich ein Gang ans Auktionshaus lohnt.")
    print("Ton und Benachrichtigung ausgeloest." if ok else "Die Benachrichtigung liess sich nicht ausloesen; Naeheres in daten/protokoll.log.")
    print("Der Alarm ist in einstellungen.toml %s." % ("eingeschaltet" if konfig["alarm"]["an"] else "ausgeschaltet"))
    return 0 if ok else 1


def befehl_replay(konfig, args):
    import json
    from .auswertung import papier
    from .daten import db as dbm
    con = dbm.verbinde(konfig.db_pfad, nur_lesen=True)
    try:
        live = papier.lade(con)
        z = papier.replay(con, konfig, bis=live["zeit"] if live else None)
        print("Replay ueber %d Stundenstaende (%d Luecken), Einstellungen %s" % (z["staende"], z["luecken"], konfig.sha256[:12]))
        for name, u in papier.uebersicht(z).items():
            print("  %-8s frei %10.2f g  gebunden %8.2f g  offen %3d  geschlossen %3d  Ergebnis %8.2f g" % (
                name, u["bar"] / 1e4, u["gebunden"] / 1e4, u["offen"], u["geschlossen"], u["ergebnis"] / 1e4))
        for art, s in papier.status_je_signal(z).items():
            print("  %s: %s%s" % (art, s["status"], (" (" + "; ".join(s["gruende"]) + ")") if s["gruende"] else ""))
        if live is None:
            print("Es gibt noch kein laufendes Konto zum Vergleichen.")
            return 0
        gleich = json.dumps(z, sort_keys=True) == json.dumps(live, sort_keys=True)
        print("Vergleich mit dem laufenden Konto: %s" % ("gleich" if gleich else "VERSCHIEDEN"))
        if not gleich:
            print("  Das ist zu erwarten, wenn die Einstellungen seit dem Start des Kontos geaendert wurden.")
        return 0 if gleich else 3
    finally:
        con.close()


def befehl_woche(konfig, args):
    from . import bericht
    from .daten import db as dbm
    con = dbm.verbinde(konfig.db_pfad, nur_lesen=True)
    try:
        zahlen = [int(a) for a in args if a.isdigit()]
        if len(zahlen) == 2:
            jahr, woche = zahlen
        else:
            jahr, woche = (int(x) for x in time.strftime("%G %V").split())
        print("Geschrieben: %s" % bericht.schreibe_woche(con, konfig, jahr, woche, int(time.time())))
    finally:
        con.close()
    return 0


def befehl_addon(konfig, args):
    from . import addon_installation, alarm, schranke
    was = args[0] if args else "plan"
    if was == "testfaelle":
        from .auswertung import pruefregel
        ziel = schranke.schreibe_bytes(addon_installation.QUELLE / "Testfaelle.lua", pruefregel.testfaelle_lua().encode("utf8"))
        print("Geschrieben: %s (%d Faelle)" % (ziel, len(pruefregel.FAELLE)))
        return 0
    if was == "daten":
        from . import addon_export
        from .daten import db as dbm
        con = dbm.verbinde(konfig.db_pfad, nur_lesen=True)
        try:
            pfad = addon_export.schreibe(con, konfig, int(time.time()))
        finally:
            con.close()
        print("Geschrieben: %s" % pfad if pfad else "Das Addon ist nicht installiert; es wurde nichts geschrieben.")
        return 0
    if was not in ("plan", "installieren"):
        print("Aufruf: addon plan | addon installieren | addon testfaelle | addon daten")
        return 1
    plan = addon_installation.plane(konfig)
    print("Quelle: %s" % addon_installation.QUELLE)
    print("Ziel:   %s" % plan["ziel"])
    if plan["fehler"]:
        print("ABBRUCH: %s" % plan["fehler"])
        return 1
    for name, art in plan["kopieren"]:
        print("  %-9s %s" % (art, name))
    for name in plan["gleich"]:
        print("  %-9s %s" % ("gleich", name))
    for name in plan["entfernen"]:
        print("  %-9s %s" % ("entfernen", name))
    print("Datenordner: %s" % plan.get("datenordner"))
    for name, art in plan.get("daten_kopieren", []):
        print("  %-9s %s" % (art, name))
    if plan.get("daten_uebernehmen"):
        print("  Daten.lua: wird aus dem Ordner RobsHandel uebernommen und dort entfernt")
    elif plan["daten_anlegen"]:
        print("  Daten.lua: wird leer angelegt")
    else:
        print("  Daten.lua: vorhanden, bleibt unberuehrt")
    laeuft = addon_installation._wow_laeuft() is not False      # nicht feststellbar gilt als laufend (keine neuen Dateien)
    if was == "plan":
        print("Das war nur die Vorschau. Ausfuehren: python -m handel addon installieren")
        return 0
    if laeuft and plan["neustart"]:
        print("ABBRUCH: WoW laeuft, und es kommen neue Dateien dazu. Bitte WoW beenden und noch einmal versuchen.")
        return 1
    plan = addon_installation.installiere(konfig)
    if plan["fehler"]:
        print("ABBRUCH: %s" % plan["fehler"])
        return 1
    print("Installiert: %d Dateien kopiert, %d entfernt." % (len(plan["kopieren"]), len(plan["entfernen"])))
    if plan.get("alte_daten_entfernt"):
        print("Alte Daten.lua aus RobsHandel entfernt; die Daten liegen jetzt in RobsHandelDaten.")
    if plan.get("alte_daten_bleibt"):
        print("Alte Daten.lua bleibt, weil WoW laeuft; bitte bei geschlossenem Spiel noch einmal installieren.")
    if plan["neustart"]:
        print("Neue Dateien: Das Spiel sieht sie erst nach einem Neustart des Clients.")
    elif plan["kopieren"]:
        print("Nur geaenderte Dateien: Im Spiel genuegt /reload.")
    return 0


def befehl_import(konfig, args):
    import json
    from . import netz, protokoll, schranke
    from .daten import db as dbm
    from .sammler import oeffentlich
    schranke.ordner(konfig.daten)
    protokoll.richte_ein(konfig.daten)
    if args and args[0] in ("status", "bericht"):
        from .auswertung import importbericht
        con = dbm.verbinde(konfig.db_pfad, nur_lesen=True)
        try:
            if args[0] == "status":
                print(importbericht.status_text(con, konfig, int(time.time())))
            else:
                for pfad in importbericht.schreibe(con, konfig, int(time.time())):
                    print("Geschrieben: %s" % pfad)
        finally:
            con.close()
        return 0
    if not netz.an(konfig):
        print("Schalter 2 ist aus: In einstellungen.toml steht [schalter] oeffentliche_quellen = false. Es wurde nichts abgerufen.")
        return 1
    zahlen = [int(a) for a in args if a.isdigit()]
    hoechstens = None if "--alle" in args else (zahlen[0] if zahlen else int(konfig["quellen"]["erste_runde"]))
    con = dbm.oeffne(konfig.db_pfad)
    try:
        if "--neu" in args:
            with con:
                con.execute("UPDATE oeff_warteschlange SET versuche=0, fehler=NULL")
        try:
            from .auswertung import marktdaten
            signale = marktdaten.signale
        except ImportError:
            signale = None
        e = oeffentlich.lauf(con, konfig, hoechstens=hoechstens, ausloeser="hand", signale=signale)
        if signale is not None:
            marktdaten.halte_chancen(con, konfig, int(time.time()))
            from .auswertung import invest_historie
            invest_historie.halte(con, konfig, int(time.time()))
    finally:
        con.close()
    u, w, a = e.get("uebersicht") or {}, e.get("warteschlange") or {}, e.get("anker") or {}
    print("Quelle:   %s" % e["quelle"])
    print("Markt:    %s (%s), Stand des Anbieters %s" % (e.get("kennung"), e.get("haus"), _zeit(e.get("snapshot"))))
    if u:
        print("Uebersicht: %s" % ("neuer Marktstand %s, %d von %d Items, %s s" % (_zeit(u.get("quellzeit")), u.get("items", 0), u.get("erwartet", 0), u.get("dauer_s"))
                                  if u.get("neu") else "kein neuer Stand (%s)" % u.get("grund", "schon gespeichert")))
    if a:
        print("Anker:    %s" % a.get("text"))
        for x in a.get("anker", []):
            print("   %-28s oeffentlich %s / %s Auktionen, TSM %s / %s Auktionen, Abweichung %s" % (
                x["name"], x["oeff_min"], x["oeff_auktionen"], x["tsm_min"], x["tsm_auktionen"], x["abweichung"]))
    if w:
        print("Warteschlange: %d Items bearbeitet, %d neue Stundenpunkte, %d neue Tageswerte, %d Orderbuecher, %d Fehler" % (
            w["bearbeitet"], w["stunden"], w["tage"], w["buecher"], len(w["fehler"])))
        for f in w["fehler"][:10]:
            print("   Item %s: %s" % (f["item"], f["text"]))
    s = e.get("schlange")
    if s:
        print("   in der Schlange %d, davon ohne Historie %d, noch faellig %d, mit Fehler %d" % (s["gesamt"], s["ohne_historie"], s["noch_faellig"], s["mit_fehler"]))
    if (e.get("plan") or {}).get("nicht_gefunden"):
        print("   nicht gefunden: %s" % ", ".join(e["plan"]["nicht_gefunden"]))
    print("Abrufe:   %d (%d ohne Erfolg), %.1f MB, Laufzeit %.1f s" % (e.get("abrufe", 0), e.get("abrufe_fehler", 0), e.get("bytes", 0) / 1e6, e.get("dauer_s", 0)))
    if e.get("ausfall"):
        print("UNVOLLSTAENDIG: %s" % e["ausfall"])
        return 3
    return 0


def _lies_zeit(text):
    """'2026-11-30 12:00', '2026-11-30' (Ortszeit) oder Unix-Sekunden."""
    import datetime
    t = text.strip()
    if t.isdigit():
        return int(t)
    for f in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return int(time.mktime(datetime.datetime.strptime(t, f).timetuple()))
        except ValueError:
            pass
    raise ValueError("Zeit bitte als JJJJ-MM-TT HH:MM oder Unix-Sekunden")


def entscheidung_text(d):
    """Die Entscheidung der Wirtschaftsengine als kurzer Text fuer die Konsole."""
    from .auswertung import marktdaten
    from .auswertung.engine import entscheide
    g = marktdaten.rechnen_geld
    pr = (d.get("eingaben") or {}).get("preise") or {}

    def name(i):
        return (pr.get(i) or {}).get("name") or i
    z = ["%s (%s)%s" % (d["name"], d["einheit"], ("  Rückblick bis %s" % _zeit(d["bis"])) if d.get("bis") else ""),
         "  Entscheidung: %s  [Urteil %s, Daten %s]" % (entscheide.WORT.get(d["aktion"], d["aktion"]), d["urteil"], d["qualitaet"]),
         "  Grund: %s" % d["grund"]]
    for t in d["mix"]:
        extra = []
        if t.get("preis"):
            extra.append("je %s" % g(t["preis"]))
        if t.get("grenze"):
            extra.append("bis %s je Stück" % g(t["grenze"]))
        if t.get("einsatz"):
            extra.append("Einsatz %s" % g(t["einsatz"]))
        if t.get("absetzbar") is not None and t["teil"] == "verkaufen" and t["absetzbar"] < t["menge"]:
            extra.append("bis zum Horizont absetzbar %d" % t["absetzbar"])
        if t.get("erwartet"):
            extra.append("erwartet %s" % g(t["erwartet"]))
        z.append("    %-22s %4d × %s%s" % (t["teil"], t["menge"], name(t["item"]), ("  (" + ", ".join(extra) + ")") if extra else ""))
    gegner = entscheide.WORT.get(d.get("zweitbeste"), d.get("zweitbeste") or "-")
    if (d.get("vorteil") or 0) >= 0:
        z.append("  Vorteil: %s gegen %s; Streuung %s; Wesentlichkeit %s" % (g(d.get("vorteil")), gegner, g(d.get("sigma")), g(d.get("wesentlich"))))
    else:
        z.append("  Rechnerisch %s vorn um %s, aber unter Wesentlichkeit oder Streuung; Streuung %s; Wesentlichkeit %s"
                 % (gegner, g(-d["vorteil"]), g(d.get("sigma")), g(d.get("wesentlich"))))
    if d.get("grenzpreis") or d.get("rueckfall"):
        z.append("  Grenzpreis: %s je Stück %s (Gleichstand); Rückfall: %s" % (g(d.get("grenzpreis")), name(d.get("schluessel_item")),
                 d.get("rueckfall") or "keiner (die Gegenseite liegt bei keinem Preis um die Schwelle %s vorn)" % g(d.get("schwelle"))))
    z.append("  Horizont bis %s, nächste Prüfung %s" % (_zeit(d["horizont_bis"]), _zeit(d.get("naechste_pruefung"))))
    z.append("  Alternativen:")
    for a in d["alternativen"]:
        z.append("    %-28s %s" % (a["wort"], ("ausgeschlossen: " + a["ausgeschlossen"]) if a.get("ausgeschlossen") else (g(a["wert"]) + (("  (" + a["hinweis"] + ")") if a.get("hinweis") else ""))))
    z.append("  Datenqualität je Item: %s" % ", ".join("%s %s" % (name(i), q) for i, q in sorted(d["qualitaet_je_item"].items())))
    if d.get("annahmen"):
        z.append("  Annahmen: " + "; ".join(d["annahmen"]))
    return "\n".join(z)


def befehl_entscheide(konfig, args):
    """entscheide [<item|rezept> ...] [--bis ZEIT] [--json] [--db PFAD]: Entscheidung der Wirtschaftsengine, nur lesend."""
    import json
    from pathlib import Path
    from .auswertung import engine
    from .daten import db as dbm
    bis, als_json, pfad, namen = None, False, konfig.db_pfad, []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--bis" and i + 1 < len(args):
            bis = _lies_zeit(args[i + 1])
            i += 1
        elif a == "--json":
            als_json = True
        elif a == "--db" and i + 1 < len(args):
            pfad = Path(args[i + 1])
            i += 1
        else:
            namen.append(a)
        i += 1
    con = dbm.verbinde(pfad, nur_lesen=True)
    try:
        jetzt = bis if bis is not None else int(time.time())
        if not namen:
            namen = [e["kennung"] for e in engine.einheiten(con, konfig)]
        if not namen:
            print("Keine Einheit angegeben und keine in [engine] einheiten eingetragen.")
            return 1
        ergebnisse = []
        for n in namen:
            d = engine.rechne(con, konfig, jetzt, n, bis=bis)
            if d is None:
                print("Unbekannt: %s (Item i:NNN, Rezept r:NNN oder ein Name)" % n)
                continue
            offen = engine._halte.letzte(con, d["einheit"]) if bis is None else None
            if offen:
                d = engine._halte.hysterese(d, offen)
            ergebnisse.append(d)
        if als_json:
            print(json.dumps(ergebnisse, ensure_ascii=False, indent=1, default=str))
        else:
            print("\n\n".join(entscheidung_text(d) for d in ergebnisse))
    finally:
        con.close()
    return 0 if ergebnisse else 1


def befehl_backtest(konfig, args):
    """backtest [--von JJJJ-MM-TT] [--bis ...] [--einheit X ...] [--schritt STUNDEN] [--wissen zeit|bekannt] [--absatz vorsichtig|engine] [--engine name=wert ...]
    [--db PFAD] [--json] [--alle]: Backtest der Wirtschaftsengine, nur lesend (engine/backtest.py)."""
    import json
    from pathlib import Path
    from .auswertung.engine import backtest
    from .daten import db as dbm
    von = bis = None
    schritt, wissen, absatz, als_json, pfad, einheiten, alle = 3600, "zeit", "vorsichtig", False, konfig.db_pfad, [], False
    i = 0
    while i < len(args):
        a = args[i]
        wert = args[i + 1] if i + 1 < len(args) else None
        if a in ("--von", "--bis", "--einheit", "--schritt", "--wissen", "--absatz", "--engine", "--db") and wert is None:
            print("%s braucht einen Wert" % a)
            return 1
        if a == "--von":
            von = _lies_zeit(wert)
        elif a == "--bis":
            bis = _lies_zeit(wert)
        elif a == "--einheit":
            einheiten.append(wert)
        elif a == "--schritt":
            schritt = int(float(wert) * 3600)
        elif a == "--wissen":
            wissen = wert
        elif a == "--absatz":
            absatz = wert
        elif a == "--engine":
            name, _, w = wert.partition("=")
            konfig.werte.setdefault("engine", {})
            try:
                w = float(w) if "." in w else int(w)
            except ValueError:
                pass
            konfig = konfig.mit("engine", name.strip(), w)
        elif a == "--db":
            pfad = Path(wert)
        elif a in ("--json", "--alle"):
            als_json = als_json or a == "--json"
            alle = alle or a == "--alle"
            i -= 1
        else:
            print("Unbekannt: %s" % a)
            return 1
        i += 2
    con = dbm.verbinde(pfad, nur_lesen=True)
    try:
        if bis is None:
            bis = con.execute("SELECT MAX(zeit) FROM oeff_preis WHERE aufloesung='h'").fetchone()[0] or int(time.time())
            bis -= bis % 3600
        if von is None:
            von = bis - 14 * 86400
        e = backtest.lauf(con, konfig, von, bis, schritt=schritt, einheiten=einheiten or None, wissen=wissen, absatz=absatz)
    finally:
        con.close()
    if als_json:
        print(json.dumps(e, ensure_ascii=False, indent=1, default=str))
    else:
        print(backtest.text(e, alle=alle))
    return 0


def befehl_autostart(konfig, args, ablage=None, zeile=None):
    """autostart status | an | aus: Eintrag unter HKCU\\...\\Run (handel/autostart.py). ablage und zeile nur fuer Tests."""
    from . import autostart
    was = args[0] if args else "status"
    if was not in ("status", "an", "aus"):
        print("Aufruf: autostart status | autostart an | autostart aus")
        return 1
    if ablage is None:
        if sys.platform != "win32":
            print("Autostart gibt es nur unter Windows.")
            return 1
        ablage = autostart.Registry()
    try:
        zeile = zeile or autostart.befehlszeile()
    except ValueError as e:
        print(e)
        return 1
    if was == "an":
        autostart.an(ablage, zeile)
        print("Autostart ist an: Beim Anmelden startet GROB still im Hintergrund (ohne Fenster, ohne Browser).")
        print("Eintrag: %s" % autostart.ORT_TEXT)
        print("Ausschalten: python -m handel autostart aus")
        return 0
    if was == "aus":
        print("Autostart ist aus." if autostart.aus(ablage) else "Autostart war schon aus.")
        return 0
    s = autostart.status(ablage, zeile)
    if not s["an"]:
        print("Autostart: aus. Einschalten: python -m handel autostart an")
    elif s["passt"]:
        print("Autostart: an (%s)." % autostart.ORT_TEXT)
    else:
        print("Autostart: an, aber der Eintrag zeigt auf ein anderes Programm oder einen anderen Ordner:")
        print("  %s" % s["zeile"])
        print("„python -m handel autostart an“ schreibt ihn für diesen Ordner neu, „autostart aus“ entfernt ihn.")
    return 0


def befehl_symbole(konfig, args):
    from . import symbole
    return symbole.befehl(konfig, args)


BEFEHLE = {
    "symbole": befehl_symbole,
    "lauf": befehl_lauf, "stopp": befehl_stopp, "status": befehl_status, "oeffne": befehl_oeffne, "fenster": befehl_fenster,
    "einmal": befehl_einmal, "pruefe": befehl_pruefe, "auswerten": befehl_auswerten, "stand": befehl_stand, "alarmtest": befehl_alarmtest, "replay": befehl_replay, "woche": befehl_woche, "addon": befehl_addon,
    "import": befehl_import, "entscheide": befehl_entscheide, "backtest": befehl_backtest, "autostart": befehl_autostart,
}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "einrichten":            # laeuft ohne einstellungen.toml, legt sie an
        from . import einrichtung
        return einrichtung.befehl(argv[1:])
    if not argv or argv[0] not in BEFEHLE:
        print(__doc__)
        return 1
    try:
        konfig = konfigm.lade()
    except konfigm.KonfigFehler as e:
        if argv[0] in ("fenster", "oeffne"):          # erster Start (IN2): das Programmfenster zeigt die Einrichtung
            from . import programmfenster
            return programmfenster.einrichtung_zeigen(argv[0], argv[1:], e)
        if isinstance(e, konfigm.KonfigFehlt):
            print(e)
            return 1
        print("Einstellungen nicht lesbar: %s" % e)
        return 1
    except OSError as e:
        print("Einstellungen nicht lesbar: %s" % e)
        return 1
    return BEFEHLE[argv[0]](konfig, argv[1:])


if __name__ == "__main__":
    sys.exit(main())
