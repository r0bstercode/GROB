"""Der Sammler als laufender Prozess: nur eine Instanz, Hauptschleife, sauberes Beenden.

Der Prozess laeuft, wenn Start.cmd (oder `python -m handel lauf`) ihn gestartet hat, oder beim Anmelden, wenn der Autostart
eingeschaltet ist (`python -m handel autostart an`, handel\\autostart.py; Voreinstellung aus). Ein zweiter Start endet sofort
(Sperre daten\\sammler.sperre). Beendet wird er ueber Stopp.cmd; die legt eine Anforderungsdatei in daten\\ ab, die die Schleife
sieht. Ebenso "Daten jetzt schreiben" im Symbol: daten\\export.anforderung (fordere_export).

Die Seiten im Browser sind wahlweise ([fenster] seite, GS9); ohne sie haelt der Prozess nur Daten.lua frisch.
"""

import json
import os
import threading
import time

from . import VERSION, abfragen, addon_export, alarm, bericht, protokoll, sammlerstatus, schranke, sicherung, sperre, updatepruefung
from .auswertung import besuch, papier, historie
from .daten import db as dbm, verdichtung
from .sammler import preisdatei, wache

SICHERUNG_FRUEHESTENS_NACH = 600   # Sekunden Laufzeit, bevor die erste Sicherung des Tages geschrieben wird
EXPORT_ANFORDERUNG = "export.anforderung"   # "Daten jetzt schreiben": die Hauptschleife schreibt Daten.lua beim naechsten Takt


def fordere_export(daten, wer=""):
    """Bittet den laufenden Prozess, Daten.lua sofort neu zu schreiben (Anforderungsdatei in daten\\, wie beim Stopp)."""
    with schranke.oeffne(daten / EXPORT_ANFORDERUNG, "w", encoding="utf8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S") + ((" (%s)" % wer) if wer else ""))


def quellen(konfig):
    """Die ueberwachten Dateien. Weitere Parser werden hier eingehaengt.

    Keine fremde Datei ist Pflicht (Autonomie, 01.12.2026): Fehlt TSM, Syndicator, FojjiCore oder FishFry, ist das ein ruhiger
    Zustand ohne Meldung; den Stand je Quelle zeigt abfragen.quellen_zustand. Die eigene Quelle ist RobsHandel.lua (addon)."""
    liste = [wache.Quelle("preisdatei", konfig.preisdatei, preisdatei.verarbeite, preisdatei.sichere_notfall, pflicht=False)]
    try:
        from .sammler import tsm
        liste.append(wache.Quelle("tsm", konfig.tsm_sv, tsm.verarbeite, pflicht=False))
    except ImportError:
        pass
    try:
        from .sammler import syndicator
        liste.append(wache.Quelle("syndicator", konfig.syndicator_sv, syndicator.verarbeite, pflicht=False))
    except ImportError:
        pass
    try:
        from .sammler import fojji
        liste.append(wache.Quelle("fojji", konfig.fojji_sv, fojji.verarbeite, pflicht=False))
    except ImportError:
        pass
    try:
        from .sammler import fishfry
        liste.append(wache.Quelle("fishfry", konfig.fishfry_sv, fishfry.verarbeite, pflicht=False))
    except ImportError:
        pass
    try:
        from .sammler import rezeptdatei
        def rezepte_mit_spieldaten(con, konfig_, gelesen, *a, **k):
            # Die Rezeptdatei ersetzt rezept_alle; danach fuellen die Spieldaten ihre Luecken wieder (liest nicht neu, ca. 0,3 s).
            e = rezeptdatei.verarbeite(con, konfig_, gelesen, *a, **k)
            if e.get("ergebnis") == "ok":
                try:
                    from .sammler import spieldaten
                    spieldaten.uebernimm(con, konfig_)
                except Exception:
                    protokoll.fehler("Spieldaten nach der Rezeptdatei nicht nachgetragen")
            return e
        liste.append(wache.Quelle("rezeptdatei", konfig.rezeptdatei, rezepte_mit_spieldaten, pflicht=False))
    except ImportError:
        pass
    try:
        from .sammler import addon
        liste.append(wache.Quelle("addon", konfig.addon_sv, addon.verarbeite, pflicht=False))
    except ImportError:
        pass
    try:
        from .sammler import handdateien
        liste.extend(handdateien.quellen(konfig))
    except ImportError:
        pass
    return liste


def _vergleichsmaerkte(con, konfig, stopp):
    """Vergleichsmaerkte nach dem eigenen Markt (in dessen Faden). Eigenes Zeitbudget in vergleich.runde; jeder Fehler endet hier
    im Protokoll, damit der eigene Import nie davon abhaengt."""
    try:
        from .sammler import vergleich
        vergleich.runde(con, konfig, stopp)
    except Exception:
        protokoll.fehler("Vergleichsmaerkte: Runde mit Fehler beendet; der eigene Markt laeuft weiter")


def oeffne_mit_sicherung(konfig, jetzt):
    """Oeffnet die Datenbank wie dbm.oeffne. Muss richte_ein an einer bestehenden Datenbank etwas nachtragen (dbm.offene_umbauten)
    oder steht die Umstellung der Kaufbelege noch aus, sichert es vorher (sicherung.sichere, eigener Name, bleibt beim Ausduennen).
    Gibt (con, gesichert) zurueck."""
    con = dbm.verbinde(konfig.db_pfad)
    gesichert = False
    try:
        offen = dbm.offene_umbauten(con)
        hat_meta = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone() is not None
        hat_belege = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kauf_beleg'").fetchone() is not None
        if hat_belege and hat_meta and dbm.meta_lies(con, "belege_migration") != "1":
            offen.append("Umstellung der Kaufbelege")
        if offen:
            ziel = sicherung.sichere(con, konfig, jetzt, name="%svor-umbau-%d%s" % (sicherung.VORSILBE, jetzt, sicherung.ENDUNG))
            gesichert = True
            protokoll.log("Vor dem Umbau gesichert (%s): %s" % (", ".join(offen), ziel))
        return dbm.richte_ein(con), gesichert
    except Exception:
        con.close()
        raise


class Dienst:
    def __init__(self, konfig):
        self.konfig = konfig
        self.daten = konfig.daten
        self.sperre = sperre.Sperre(self.daten / "sammler.sperre")
        self.stopp_datei = self.daten / "stopp.anforderung"
        self.lauf_datei = self.daten / "lauf.json"
        self.export_datei = self.daten / EXPORT_ANFORDERUNG
        self.con = None
        self.umbau_gesichert = False
        self.lauf_id = None
        self.server = None
        self.wache = None
        self.tray = None
        self.gestartet = 0
        self.lage_merker = None      # Kennung der Datenlage, zu der Stand.md zuletzt geschrieben wurde
        self.takt = 0                # Nummer des Takts (Herzschlag-Datei, sammlerstatus.py)
        self.herz_fehler = False     # Fehler beim Schreiben des Herzschlags schon gemeldet

    # ---- Abfragen von aussen ----
    def laeuft(self):
        return sperre.laeuft(self.sperre.pfad)

    def lauf_info(self):
        try:
            return json.loads(self.lauf_datei.read_text(encoding="utf8"))
        except (OSError, ValueError):
            return {}

    def fordere_stopp(self, warte=40):
        """Bittet den laufenden Sammler aufzuhoeren und wartet, bis er fertig ist. Gibt True zurueck, wenn er steht."""
        if not self.laeuft():
            return True
        with schranke.oeffne(self.stopp_datei, "w", encoding="utf8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S"))
        ende = time.monotonic() + warte
        while time.monotonic() < ende:
            if not self.laeuft():
                schranke.loesche(self.stopp_datei)
                return True
            time.sleep(0.5)
        return False

    # ---- Lauf ----
    def _stopp_verlangt(self):
        return self.stopp_datei.exists()

    def _export_verlangt(self):
        return self.export_datei.exists()

    def _warte(self, sekunden):
        """Wartet in kleinen Schritten. Gibt True zurueck, wenn ein Stopp verlangt wurde; endet frueher (False), wenn
        "Daten jetzt schreiben" verlangt wurde."""
        ende = time.monotonic() + sekunden
        while True:
            if self._stopp_verlangt():
                return True
            if self._export_verlangt():
                return False
            rest = ende - time.monotonic()
            if rest <= 0:
                return False
            time.sleep(min(0.5, rest))

    def lauf(self):
        """Hauptschleife. Rueckgabe 0 = sauber beendet, 2 = es laeuft schon ein Sammler (zweiter Start, z. B. Autostart und
        Start.cmd): Dann endet dieser Aufruf sofort und beruehrt nichts."""
        schranke.ordner(self.daten)
        protokoll.richte_ein(self.daten)
        if not self.sperre.nimm():
            protokoll.log("Zweiter Start abgelehnt (Prozess %d): GROB läuft schon" % os.getpid())
            return 2
        try:
            schranke.loesche(self.stopp_datei)
            schranke.loesche(self.export_datei)
            self.gestartet = dbm.jetzt()
            for h in getattr(self.konfig, "hinweise", ()):          # alte, geduldete Schluessel der Einstellungen (S20/S21)
                protokoll.log(h)
            self.con, self.umbau_gesichert = oeffne_mit_sicherung(self.konfig, self.gestartet)
            try:
                # Einmalige Uebernahme von Raidkorb, Versorgungskatalog und Merkliste in die Listen (mit Sicherung vorher);
                # danach bei jedem Start nur neue Merkliste-Ziele. Ein Fehler haelt den Sammler nicht an.
                from .auswertung import listen
                e = listen.migriere(self.con, self.konfig, self.gestartet)
                if e["getan"]:
                    protokoll.log("Listen übernommen: %d Raids als Wagen, Profil %s, Sicherung %s" % (e["raids"], e["profil"], e["sicherung"]))
            except Exception:
                protokoll.fehler("Übernahme in die Listen fehlgeschlagen; die Seiten rechnen ohne Profil weiter")
            try:
                # Einmalig: Kaufbelege neu abgleichen und die bisherige Verteilung auf Wagen dauerhaft festhalten (Gesamtreview B1).
                from .auswertung import kaufbelege
                e = kaufbelege.migriere(self.con, self.konfig, self.gestartet, sichern=not self.umbau_gesichert)
                if e["getan"]:
                    protokoll.log("Kaufbelege umgestellt: %d Belege, %d Zuteilungen festgehalten, Sicherung %s" % (e["belege"], e["zuteilungen"], e["sicherung"]))
            except Exception:
                protokoll.fehler("Umstellung der Kaufbelege fehlgeschlagen; sie wird beim nächsten Start wiederholt")
            with self.con:
                # Laeufe, die ohne Abmeldung endeten (Rechner aus, Prozess beendet), abschliessen.
                self.con.execute("UPDATE lauf SET ende=herzschlag, hinweis='ohne Abmeldung beendet' WHERE ende IS NULL")
                cur = self.con.execute("INSERT INTO lauf (start, herzschlag, pid, version) VALUES (?,?,?,?)",
                                       (self.gestartet, self.gestartet, os.getpid(), VERSION))
                self.lauf_id = cur.lastrowid
                dbm.melde(self.con, "sammler", "ok", "Sammler gestartet (Version %s, Prozess %d)" % (VERSION, os.getpid()), self.gestartet)
            protokoll.log("Sammler gestartet, Prozess %d, Datenbank %s" % (os.getpid(), self.konfig.db_pfad))
            self._starte_statusseite()
            self._schreibe_lauf_datei()
            self._starte_tray()
            threading.Thread(target=self._lies_spieldaten, name="spieldaten", daemon=True).start()
            threading.Thread(target=self._lies_icons, name="icons", daemon=True).start()
            threading.Thread(target=self._oeffentliche_quelle, name="oeffentlich", daemon=True).start()
            threading.Thread(target=self._lagerwert_nachfuellen, name="lagerwert", daemon=True).start()
            self.wache = wache.Wache(self.konfig, self.con, quellen(self.konfig))
            self._schleife()
            return 0
        except Exception:
            protokoll.fehler("Sammler mit Fehler beendet")
            raise
        finally:
            self._beende()

    def _schleife(self):
        letzter_herzschlag = 0.0
        while True:
            self.wache.runde()
            self._schreibe_herzschlag()
            jetzt_m = time.monotonic()
            if jetzt_m - letzter_herzschlag >= 60:
                letzter_herzschlag = jetzt_m
                self._herzschlag()
                self._sichere_wenn_faellig()
                # Einmal am Tag, nach der Sicherung: alte Stundenwerte verdichten (handel\daten\verdichtung.py)
                verdichtung.im_takt(self.con, self.konfig, self.gestartet, SICHERUNG_FRUEHESTENS_NACH)
                # Hoechstens einmal je 24 Stunden bei GitHub nach einer neuen Fassung fragen (IN7, eigener Faden, handel\updatepruefung.py)
                updatepruefung.im_takt(self.con, self.konfig, self.gestartet)
                self._werte_lage_aus()
            if self._export_verlangt():
                self._schreibe_jetzt()
            if self._warte(float(self.konfig["sammler"]["takt_sekunden"])):
                return

    def _schreibe_jetzt(self):
        """"Daten jetzt schreiben": Anforderung loeschen und die Auswertung ohne Merker laufen lassen (Engine, Stand.md,
        Daten.lua), auch wenn sich seit dem letzten Mal nichts geaendert hat."""
        try:
            schranke.loesche(self.export_datei)
        except OSError:
            protokoll.fehler("Anforderung zum Schreiben nicht loeschbar")
        protokoll.log("Daten jetzt schreiben verlangt")
        self.lage_merker = None
        self._werte_lage_aus()

    def _herzschlag(self):
        try:
            with self.con:
                self.con.execute("UPDATE lauf SET herzschlag=? WHERE id=?", (dbm.jetzt(), self.lauf_id))
                abfragen.merke_groesse(self.con, self.konfig, dbm.jetzt())
        except Exception:
            protokoll.fehler("Herzschlag konnte nicht gespeichert werden")
        try:
            from . import icons
            if dbm.merke_build(self.con, "build_info", icons.client_version(self.konfig)):          # nur bei neuem Build eine Zeile
                protokoll.log("Client-Build festgehalten: %s" % icons.client_version(self.konfig))
                threading.Thread(target=self._lies_spieldaten, name="spieldaten", daemon=True).start()   # neuer Build: neu lesen
        except Exception:
            protokoll.fehler("Client-Build nicht festgehalten")

    def _schreibe_herzschlag(self):
        """Je Takt daten\\herzschlag.json (sammlerstatus.schreibe): Zeit, Takt-Nummer, Ergebnis je Quelle. Daraus zeigen Uebersicht
        und Seitenkopf, ob der Sammler laeuft. Ein Fehler steht einmal im Protokoll und haelt den Sammler nie an."""
        self.takt += 1
        try:
            sammlerstatus.schreibe(self.daten, self.takt, self.gestartet, self.wache.quellen if self.wache else None)
            self.herz_fehler = False
        except Exception:
            if not self.herz_fehler:
                protokoll.fehler("Herzschlag-Datei nicht geschrieben; die Seite sieht den Herzschlag der Datenbank (jede Minute)")
            self.herz_fehler = True

    def _lagerwert_nachfuellen(self, warte=90):
        """Lagerwert je Tag rueckwirkend aus den gespeicherten Bestandsaufnahmen (auswertung\\lagerwert.nachfuellen): einmal je Start,
        nur fuer Tage ohne Eintrag. Eigener Faden mit eigener Verbindung; ein Fehler steht im Protokoll."""
        con = None
        try:
            from .auswertung import lagerwert
            time.sleep(warte)               # erst die Quellen einlesen lassen
            if self._stopp_verlangt():
                return
            con = dbm.verbinde(self.konfig.db_pfad)
            neu = lagerwert.nachfuellen(con, self.konfig, dbm.jetzt())
            if neu:
                protokoll.log("Lagerwert rückwirkend für %d Tage nachgetragen (%s bis %s)" % (len(neu), neu[0], neu[-1]))
        except Exception:
            protokoll.fehler("Lagerwert liess sich nicht rückwirkend nachtragen; ab heute wird er täglich festgehalten")
        finally:
            if con is not None:
                con.close()

    def _halte_lagerwert_fest(self, jetzt):
        """Den heutigen Lagerwert in lagerwert_tag (der letzte Stand des Tages bleibt). Ein Fehler steht im Protokoll."""
        try:
            from .auswertung import lagerwert
            lagerwert.halte_fest(self.con, self.konfig, jetzt)
        except Exception:
            protokoll.fehler("Lagerwert des Tages nicht festgehalten")

    def _lies_spieldaten(self, warte=10):
        """Itemdaten und alle Rezepte aus den lokalen Spieldaten (sammler/spieldaten.py): fuellt nur Luecken, fremde Werte bleiben.
        Eigener Faden mit eigener Verbindung; ein Fehler steht im Protokoll und haelt den Sammler nie an."""
        con = None
        try:
            from .sammler import spieldaten
            time.sleep(warte)
            con = dbm.verbinde(self.konfig.db_pfad)
            t = spieldaten.uebernimm(con, self.konfig, dbm.jetzt())
            if t:
                protokoll.log("Spieldaten: %s" % t)
        except Exception:
            protokoll.fehler("Spieldaten liessen sich nicht lesen; Items und Rezepte kommen nur aus den anderen Quellen")
        finally:
            if con is not None:
                con.close()

    def _lies_icons(self):
        """Liest fehlende Item-Icons aus den lokalen Spieldaten nach daten/icons. Scheitert das, zeigen die Seiten Platzhalter."""
        try:
            from . import icons
            time.sleep(20)                  # erst die Quellen einlesen lassen
            e = icons.lies_alle(self.konfig)
            if e["neu"]:
                protokoll.log("Icons: %d neu gelesen, %d fehlen lokal (Client-Build %s)" % (e["neu"], e["fehlt"], e["build"]))
        except Exception:
            protokoll.fehler("Icons liessen sich nicht aus den Spieldaten lesen; die Seiten zeigen Platzhalter")

    def _oeffentliche_quelle(self):
        """Oeffentliche Marktquelle (nur mit Schalter 2): nach dem Start zuerst die Luecken schliessen, dann stuendlich den neuen
        Marktstand holen. Eigener Faden mit eigener Datenbankverbindung und kurzen Schreibvorgaengen; faellt die Quelle aus,
        laeuft der Sammler unveraendert weiter."""
        try:
            from .sammler import oeffentlich
            time.sleep(30)                  # erst die lokalen Quellen einlesen lassen
            oeffentlich.schleife(self.konfig, self._stopp_verlangt, danach=_vergleichsmaerkte)
        except Exception:
            protokoll.fehler("Oeffentliche Quelle: Faden mit Fehler beendet; der Sammler laeuft weiter")

    def _werte_lage_aus(self):
        """Einmal je Minute: Alarm pruefen. Bei neuer Datenlage (Preisstand, Lager, Pruefung, Festlegung) Stand.md und stand.json schreiben."""
        try:
            jetzt = dbm.jetzt()
            neu = papier.fuehre_nach(self.con, self.konfig, jetzt)
            if neu:
                protokoll.log("Probekonto: %d Stundenstaende nachgefuehrt" % neu)
            bericht.schreibe_woche_wenn_faellig(self.con, self.konfig, jetzt)
            alarm.lauf(self.con, self.konfig, jetzt, besuch.bewerte(self.con, self.konfig, jetzt))
            merker = tuple(self.con.execute("SELECT COALESCE(MAX(id),0) FROM %s" % tabelle).fetchone()[0]
                           for tabelle in ("stand", "bestand_aufnahme", "scan", "markierung", "konfig_version", "alarm"))
            merker += (self.con.execute("SELECT COALESCE(MAX(geaendert),0) FROM papier_lauf").fetchone()[0],
                       self.con.execute("SELECT COALESCE(MAX(id),0) FROM addon_eintrag").fetchone()[0],
                       self.con.execute("SELECT COALESCE(MAX(id),0) FROM buchung").fetchone()[0],
                       self.con.execute("SELECT COALESCE(MAX(geaendert),0) FROM liste").fetchone()[0])
            merker += self._engine_merker(jetzt)
            if merker != self.lage_merker:
                try:
                    from .auswertung import kaufbelege
                    kaufbelege.abgleichen(self.con, self.konfig, jetzt)          # Kaeufe aus TSM, Post und Addon, jeder einmal
                except Exception:
                    protokoll.fehler("Kaufbelege nicht abgeglichen")
                self._entscheide(jetzt)                                      # Wirtschaftsengine, vor Bericht, Addon und Empfehlungen
                bericht.schreibe(self.con, self.konfig, jetzt)
                addon_export.schreibe(self.con, self.konfig, jetzt)          # nur wenn das Addon installiert ist
                from .auswertung import preisverlauf                         # kleine Preisgraphen der Seite: Speicher fuer den
                preisverlauf.vorwaermen(self.con, self.konfig, jetzt)        # neuen Stand vorab fuellen (rund 2 s, einmal je Stand)
                self._halte_lagerwert_fest(jetzt)                            # Lagerwert des Tages (Uebersicht, Daten.lua)
                historie.halte_fest(self.con, self.konfig, jetzt)            # was das Programm in diesem Augenblick empfiehlt
                self._halte_empfehlungen_fest(jetzt)
                self.lage_merker = merker
        except Exception:
            protokoll.fehler("Auswertung der Lage (Alarm, Stand.md) fehlgeschlagen")

    def _engine_merker(self, jetzt):
        """Was die Wirtschaftsengine ausser den Merkern oben neu rechnen laesst: Goldstand, Kaufbelege und der Tag (Pruefzeit)."""
        aus = []
        for sql in ("SELECT COALESCE(MAX(zeit),0) FROM gold_stand", "SELECT COALESCE(MAX(id),0) FROM kauf_beleg"):
            try:
                aus.append(self.con.execute(sql).fetchone()[0])
            except Exception:
                aus.append(None)
        return tuple(aus) + (time.strftime("%Y-%m-%d", time.localtime(jetzt)),)

    def _entscheide(self, jetzt):
        """Wirtschaftsengine (handel/auswertung/engine): Entscheidungen der eingetragenen Einheiten neu rechnen, wo sich die Eingaben
        geaendert haben, und den Ausgang abgelaufener festhalten. Ein Fehler steht im Protokoll und haelt den Sammler nie an."""
        try:
            from .auswertung import engine
            e = engine.lauf(self.con, self.konfig, jetzt)
            if e["neu"] or e["ausgang"]:
                protokoll.log("Wirtschaftsengine: %d Einheiten, %d neue Entscheidungen, %d unverändert, Ausgang von %d festgehalten (%.1f s)"
                              % (e.get("einheiten", 0), e["neu"], e["gleich"], e["ausgang"], e.get("sekunden", 0.0)))
            for f in e["fehler"]:
                protokoll.log("Wirtschaftsengine: " + f)
        except Exception:
            protokoll.fehler("Wirtschaftsengine nicht gelaufen")

    def _halte_empfehlungen_fest(self, jetzt):
        """Die gemeinsame Liste der Empfehlungen einmal je neuer Datenlage rechnen und in die Historie schreiben (Cockpit C4).
        Ein Fehler steht im Protokoll und haelt den Sammler nie an."""
        try:
            from .auswertung import empfehlungen
            neu = historie.halte_fest_liste(self.con, self.konfig, jetzt, empfehlungen.liste(self.con, self.konfig, jetzt))
            if neu:
                protokoll.log("Historie: %d neue Empfehlungen der gemeinsamen Liste" % neu)
        except Exception:
            protokoll.fehler("Gemeinsame Empfehlungen nicht in die Historie geschrieben")
        try:
            fest = historie.halte_ausgang_fest(self.con, self.konfig, jetzt)
            if fest:
                protokoll.log("Historie: Ausgang von %d Empfehlungen festgehalten" % fest)
        except Exception:
            protokoll.fehler("Ausgang der Empfehlungen nicht festgehalten")

    def _sichere_wenn_faellig(self):
        try:
            if dbm.jetzt() - self.gestartet < SICHERUNG_FRUEHESTENS_NACH:
                return
            if sicherung.faellig(self.konfig):
                ziel = sicherung.sichere(self.con, self.konfig)
                protokoll.log("Sicherung geschrieben: %s" % ziel)
        except Exception as e:
            protokoll.fehler("Sicherung fehlgeschlagen")
            try:
                with self.con:
                    dbm.melde(self.con, "sicherung", "fehler", "Sicherung fehlgeschlagen: %s" % e)
            except Exception:
                pass

    def _seite_an(self):
        return self.konfig["fenster"].get("seite", True) is not False

    def _starte_statusseite(self):
        if not self._seite_an():
            protokoll.log("Seite aus ([fenster] seite = false): kein Port offen; GROB hält im Hintergrund Daten.lua frisch")
            return
        try:
            from .fenster import server
        except ImportError:
            return
        try:
            self.server = server.starte(self.konfig)
            protokoll.log("Statusseite: http://127.0.0.1:%d/" % self.server.server_address[1])
        except OSError as e:
            self.server = None
            protokoll.log("Statusseite konnte nicht starten (%s). Der Sammler laeuft trotzdem." % e, "warnung")
            with self.con:
                dbm.melde(self.con, "statusseite", "warnung", "Die Statusseite konnte nicht starten: %s. Der Sammler laeuft trotzdem." % e)

    def _starte_tray(self, starter=None):
        """Symbol im Infobereich (handel\\tray.py) in eigenem Faden, ausser bei [fenster] tray = false. Ein Fehler steht einmal
        im Protokoll; der Sammler laeuft dann ohne Symbol weiter."""
        try:
            if self.konfig["fenster"].get("tray") is not True:
                return
            if starter is None:
                from . import tray
                starter = tray.starte
            if not self._seite_an():
                port = None                     # Seite aus: das Symbol bietet nichts zum Oeffnen an
            else:
                port = self.server.server_address[1] if self.server else int(self.konfig["status"]["port"])
            self.tray = starter(self.konfig, self._bitte_stopp, port)
        except Exception:
            self.tray = None
            protokoll.fehler("Symbol im Infobereich nicht gestartet; der Sammler laeuft ohne Symbol weiter")

    def _bitte_stopp(self):
        """Fuer "Sammler beenden" im Symbol: dieselbe Anforderungsdatei wie `python -m handel stopp`, ohne zu warten."""
        with schranke.oeffne(self.stopp_datei, "w", encoding="utf8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + " (Symbol im Infobereich)")

    def _schreibe_lauf_datei(self):
        info = dict(pid=os.getpid(), start=self.gestartet, version=VERSION,
                    port=self.server.server_address[1] if self.server else None)
        with schranke.oeffne(self.lauf_datei, "w", encoding="utf8") as f:
            json.dump(info, f)

    def _beende(self):
        try:
            if self.tray is not None:
                self.tray.stoppe()
                self.tray = None
        except Exception:
            protokoll.fehler("Symbol im Infobereich liess sich nicht sauber beenden")
        try:
            if self.server is not None:
                self.server.shutdown()
                self.server.server_close()
        except Exception:
            protokoll.fehler("Statusseite liess sich nicht sauber beenden")
        try:
            if self.con is not None:
                if self.lauf_id is not None:
                    with self.con:
                        self.con.execute("UPDATE lauf SET ende=?, herzschlag=? WHERE id=?", (dbm.jetzt(), dbm.jetzt(), self.lauf_id))
                        dbm.melde(self.con, "sammler", "ok", "Sammler beendet")
                self.con.close()
        except Exception:
            protokoll.fehler("Datenbank liess sich nicht sauber schliessen")
        try:
            schranke.loesche(self.lauf_datei)
            schranke.loesche(self.daten / sammlerstatus.DATEI)
            schranke.loesche(self.stopp_datei)
            schranke.loesche(self.export_datei)
        except OSError:
            pass
        protokoll.log("Sammler beendet")
        self.sperre.gib_frei()
