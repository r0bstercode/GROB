"""Webserver des Fensters. Lauscht nur auf 127.0.0.1.

Jede Seitenanfrage oeffnet die Datenbank nur lesend. Eingaben (POST, nur mit Token und von 127.0.0.1) schreiben, z. B. eine
Pruefung am AH und eine Festlegung (beide in die Datenbank) und "Claude fragen" (eine Textdatei im Ordner berichte und die
Zwischenablage); die drei Knoepfe der Seite Einrichtung (EINRICHTUNG_WEGE) kopieren das Addon ins Spiel, fragen GitHub nach
einer neuen Fassung bzw. merken den Zweck. Die Seiten laden nichts von fremden Adressen;
eine strikte Inhaltsrichtlinie im Antwortkopf verbietet es dem Browser ausserdem.
"""

import importlib
import json
import socket
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import secrets
from urllib.parse import parse_qs, urlencode, urlsplit

from .. import bericht, netz, protokoll, sammlerstatus
from ..daten import db as dbm
from . import karten, seiten

RE_ICON = re.compile(r"^/icon/(\d{1,10})\.png$")
# Adresse -> (Modul, Funktion) der Arbeitsansichten; spaet geladen, damit ein Fehler in einem Modul die uebrigen Seiten nicht trifft.
ANSICHTEN = {"/handeln": ("handelnseiten", "seite_handeln"), "/lager": ("lagerseiten", "seite_lager"), "/versorgung": ("versorgungseiten", "seite_versorgung"),
             "/produktion": ("produktionseiten", "seite_produktion"), "/markt": ("marktansicht", "seite_markt"), "/kalender": ("kalenderseiten", "seite_kalender"),
             "/aktivitaeten": ("aktivitaetenseiten", "seite_aktivitaeten"), "/analysen": ("analyseseiten", "seite_analysen"),
             "/system": ("analyseseiten", "seite_system"), "/listen": ("listenseiten", "seite_listen"),
             "/datenstand": ("datenstandseiten", "seite_datenstand"),
             "/zeitstrahl": ("zeitstrahlseiten", "seite_zeitstrahl")}         # S12: grosse Historie
RE_ITEM = re.compile(r"^[ip]:\d+[0-9:;i-]{0,60}$")
# Eingaben des Bereichs Listen (listenseiten.WEGE_POST; hier als Liste, damit der Server das Modul erst bei Bedarf laedt)
# Knoepfe der Seite Einrichtung (einrichtungseiten.EINRICHTUNG_WEGE; hier als Liste, damit der Server das Modul erst bei Bedarf laedt)
EINRICHTUNG_WEGE = ("/einrichtung/addon", "/einrichtung/fassung", "/einrichtung/zweck")
LISTEN_WEGE = ("/liste_neu", "/liste_speichern", "/liste_zeile", "/liste_erledigt", "/liste_loeschen", "/profil_vorschau", "/profil_uebernehmen", "/charakter")

# Nur das eine Skript des Rahmens darf laufen (sein Hash, seiten.SKRIPT_QUELLE; UX1, Robs Entscheidung 30.11.2026); sonst nichts.
RICHTLINIE = ("default-src 'none'; style-src 'unsafe-inline'; script-src %s; img-src 'self' data:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
              % seiten.SKRIPT_QUELLE)


def mit_sparks(html, con, konfig, jetzt):
    """Kleine Preisgraphen in die Itemzeilen der fertigen Seite (bausteine.fuelle_sparks: ein Aufruf von preisverlauf.tageswerte je
    Seite). Ein Fehler dabei kostet nur die Graphen, nie die Seite."""
    from . import bausteine
    try:
        return bausteine.fuelle_sparks(html, con, konfig, jetzt)
    except Exception:
        protokoll.fehler("Seite: kleine Preisgraphen nicht eingesetzt")
        return html


class Server(ThreadingHTTPServer):
    allow_reuse_address = False     # der Port gehoert genau einem Prozess
    daemon_threads = True
    konfig = None
    zwischenablage = True      # "Claude fragen" legt den Text auch in die Zwischenablage; Tests schalten das ab

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Anfrage(BaseHTTPRequestHandler):
    server_version = "Handelsassistent"
    sys_version = ""

    def log_message(self, format, *args):
        pass    # kein Zugriffsprotokoll; unter pythonw gibt es auch keine Konsole

    def _antworte(self, code, inhalt, typ="text/html; charset=utf-8"):
        daten = inhalt.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(daten)))
        self.send_header("Content-Security-Policy", RICHTLINIE)
        self.send_header("X-Content-Type-Options", "nosniff")
        # same-origin statt no-referrer: Bei no-referrer schickt Chromium bei einem Formular "Origin: null", und die Herkunftspruefung
        # in do_POST lehnte jede Eingabe ab. Nach aussen geht weiterhin kein Referrer.
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(daten)

    def _antworte_bild(self, daten):
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(daten)))
        self.send_header("Content-Security-Policy", RICHTLINIE)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "max-age=86400")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(daten)

    def _erlaubter_host(self):
        port = self.server.server_address[1]
        return self.headers.get("Host", "") in ("127.0.0.1:%d" % port, "localhost:%d" % port)

    def do_GET(self):
        if not self._erlaubter_host():
            return self._antworte(403, seiten.rahmen("Nicht erlaubt", "<h1>Nicht erlaubt</h1><p>Diese Seite gibt es nur unter 127.0.0.1.</p>", 0))
        teile = urlsplit(self.path)
        konfig = self.server.konfig
        jetzt = int(time.time())
        bild = RE_ICON.match(teile.path)
        if bild:
            # Item-Icons liegen als PNG in daten/icons; ausgeliefert wird nur eine Datei, deren Name eine Zahl ist.
            pfad = konfig.daten / "icons" / ("%d.png" % int(bild.group(1)))
            try:
                return self._antworte_bild(pfad.read_bytes())
            except OSError:
                return self._antworte(404, seiten.rahmen("Nicht gefunden", "<h1>Dieses Bild gibt es nicht</h1>", 0))
        try:
            con = dbm.verbinde(konfig.db_pfad, nur_lesen=True)
            try:
                token = self.server.token
                # Kopfzeile: Alter der Preise mit Ampelpunkt, der zur Statusseite fuehrt. Farbe und Kurzinfo kommen aus derselben
                # Rechnung wie der Sammler-Block oben auf der Uebersicht (sammlerstatus.lage, S1).
                try:
                    seiten.kopf.lage = sammlerstatus.lage(con, konfig, jetzt)
                    seiten.kopf.status = sammlerstatus.kopfpunkt(seiten.kopf.lage, jetzt, seiten.dauer)
                except Exception:
                    protokoll.fehler("Statusseite: Sammler-Status nicht gelesen")
                    seiten.kopf.lage, seiten.kopf.status = None, None
                seiten.kopf.netz = netz.an(konfig)
                # Arbeitsansichten nach dem Umbau (UX3 bis UX6): je Bereich eine Seite mit Reitern. Die alten Adressen leiten weiter
                # und nehmen ihre Angaben mit (Meldung nach einem Formular, Tag, Suche).
                if teile.path in seiten.ALT_ADRESSEN:
                    ziel = seiten.ALT_ADRESSEN[teile.path]
                    if teile.query:
                        ziel += ("&" if "?" in ziel else "?") + teile.query
                    self.send_response(302)
                    self.send_header("Location", ziel)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if teile.path in ANSICHTEN or (teile.path == "/item" and RE_ITEM.match(parse_qs(teile.query).get("s", [""])[0])):
                    q = {k: v[0][:120] for k, v in parse_qs(teile.query).items()}
                    modul, funktion = ANSICHTEN.get(teile.path, ("marktansicht", "seite_item"))
                    seite = getattr(importlib.import_module("." + modul, __package__), funktion)
                    return self._antworte(200, mit_sparks(seite(con, konfig, jetzt, token, q.get("r", ""), q), con, konfig, jetzt))
                if teile.path == "/":
                    # Uebersicht; ?g=7|14|30 waehlt den Zeitraum des Graphen (S7)
                    return self._antworte(200, mit_sparks(karten.seite_jetzt(con, konfig, jetzt, token, q={k: v[0][:8] for k, v in parse_qs(teile.query).items()}),
                                                          con, konfig, jetzt))
                if teile.path == "/aenderungen":
                    return self._antworte(200, seiten.seite_aenderungen(con, konfig, jetzt))
                if teile.path == "/muster":
                    from . import bausteine
                    return self._antworte(200, bausteine.seite_muster(con, konfig, jetzt, token))
                if teile.path == "/einrichtung":
                    # IN2: die Einrichtung des ersten Starts ansehen (abgeschlossen; beim Ansehen wird nichts geschrieben), dazu die
                    # Knoepfe fuer Addon, Fassung und Zweck (Welle 6; Eingaben unten in do_POST, EINRICHTUNG_WEGE)
                    from . import einrichtungseiten
                    return self._antworte(200, einrichtungseiten.seite_ansicht(
                        konfig, con=con, token=token, q={k: v[0][:40] for k, v in parse_qs(teile.query).items()}))
                if teile.path == "/item":
                    # eine gueltige Item-Angabe hat oben die Item-Seite bekommen (marktansicht.seite_item)
                    return self._antworte(404, seiten.rahmen("Nicht gefunden", "<h1>Kein Item angegeben</h1><p><a href='/'>zurück</a></p>", 0))
                if teile.path == "/stand.json":
                    return self._antworte(200, json.dumps(bericht.baue(con, konfig, jetzt), ensure_ascii=False, indent=1), "application/json; charset=utf-8")
            finally:
                con.close()
        except Exception:
            protokoll.fehler("Statusseite: Fehler bei %s" % self.path)
            return self._antworte(500, seiten.rahmen("Fehler", "<h1>Die Seite konnte nicht aufgebaut werden</h1><p>Der Sammler läuft weiter. "
                                                               "Einzelheiten stehen in <code>daten\\protokoll.log</code>.</p><pre>%s</pre>" % seiten.e(traceback.format_exc()[-1500:]), 0))
        return self._antworte(404, seiten.rahmen("Nicht gefunden", "<h1>Diese Seite gibt es nicht</h1><p><a href='/'>zurück zum Status</a></p>", 0))

    do_HEAD = do_GET

    def do_POST(self):
        """Drei Eingaben aus dem Fenster: eine Pruefung am AH, eine Festlegung zu einem Item und "Claude fragen"."""
        port = self.server.server_address[1]
        herkunft = self.headers.get("Origin")
        if not self._erlaubter_host() or (herkunft is not None and herkunft not in ("http://127.0.0.1:%d" % port, "http://localhost:%d" % port)):
            return self._antworte(403, seiten.rahmen("Nicht erlaubt", "<h1>Nicht erlaubt</h1>", 0))
        try:
            laenge = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            laenge = -1
        pfad = urlsplit(self.path).path
        if not 0 <= laenge <= (200000 if pfad in LISTEN_WEGE else 20000):            # Wagen und Listen tragen viele Zeilen
            return self._antworte(400, seiten.rahmen("Fehler", "<h1>Eingabe zu lang</h1>", 0))
        felder = parse_qs(self.rfile.read(laenge).decode("utf-8", "replace"), keep_blank_values=True)
        hole = lambda n: felder.get(n, [""])[0]
        if not secrets.compare_digest(hole("token"), self.server.token):
            return self._antworte(403, seiten.rahmen("Nicht erlaubt", "<h1>Die Seite ist veraltet</h1><p><a href='/'>Bitte neu laden</a> und noch einmal versuchen.</p>", 0))
        item = hole("item")
        if pfad in EINRICHTUNG_WEGE:
            # Seite Einrichtung: Addon ins Spiel kopieren, jetzt nach neuer Fassung suchen, Zweck merken
            try:
                from . import einrichtungseiten
                con = dbm.verbinde(self.server.konfig.db_pfad)
                try:
                    ort = einrichtungseiten.verarbeite(con, self.server.konfig, pfad, felder, int(time.time()))
                finally:
                    con.close()
            except Exception:
                protokoll.fehler("Fenster: Eingabe %s fehlgeschlagen" % pfad)
                ort = "/einrichtung?m=fehler"
            self.send_response(303)
            self.send_header("Location", ort)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if pfad in LISTEN_WEGE:
            # Bereich Listen (P3): Listen, Zeilen, Profile, Vorschau, Charaktere. Die Vorschau antwortet mit der neu gerechneten Seite.
            try:
                from . import listenseiten
                con = dbm.verbinde(self.server.konfig.db_pfad)
                try:
                    art, wert = listenseiten.verarbeite(con, self.server.konfig, pfad, felder, int(time.time()), self.server.token)
                finally:
                    con.close()
            except Exception:
                protokoll.fehler("Fenster: Eingabe %s fehlgeschlagen" % pfad)
                art, wert = "weiter", "/listen?" + urlencode({"m": "Nicht gespeichert: Fehler, Einzelheiten in daten\\protokoll.log"})
            if art == "seite":
                return self._antworte(200, wert)
            self.send_response(303)
            self.send_header("Location", wert)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if pfad == "/radar":
            # Markt-Radar der Uebersicht (S17): ausblenden, nicht mehr beobachten, zurueckholen
            try:
                from ..auswertung import radarwahl
                con = dbm.verbinde(self.server.konfig.db_pfad)
                try:
                    radarwahl.verarbeite(con, self.server.konfig, item, hole("was"), hole("name")[:80], int(time.time()))
                finally:
                    con.close()
            except Exception:
                protokoll.fehler("Fenster: Wahl im Markt-Radar nicht gespeichert")
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if pfad == "/aktivitaeten_kurz":
            # Aktivitaeten: Kurzrunden ausblenden oder alle anzeigen (S22); die Wahl merkt sich das Programm
            try:
                from ..auswertung import aktivitaet
                con = dbm.verbinde(self.server.konfig.db_pfad)
                try:
                    aktivitaet.merke_kurzrunden_zeigen(con, hole("zeigen") == "1")
                finally:
                    con.close()
            except Exception:
                protokoll.fehler("Fenster: Wahl der Kurzrunden nicht gespeichert")
            self.send_response(303)
            self.send_header("Location", "/aktivitaeten")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if pfad == "/runde_korrektur":
            # Grenze einer Journal-Runde von Hand: teilen an der laengsten Pause oder mit der vorigen Runde verbinden
            try:
                from ..auswertung import journal
                con = dbm.verbinde(self.server.konfig.db_pfad)
                try:
                    if not hole("nr").isdigit():
                        raise ValueError("Ereignisnummer fehlt")
                    if hole("art") == "zone":               # Zone von Hand (leer = zuruecknehmen)
                        journal.korrigiere_zone(con, hole("charakter")[:80], int(hole("nr")), hole("zone"), int(time.time()))
                    else:
                        journal.korrigiere(con, hole("art"), hole("charakter")[:80], int(hole("nr")), int(time.time()))
                finally:
                    con.close()
            except Exception:
                protokoll.fehler("Fenster: Korrektur einer Runde fehlgeschlagen")
            self.send_response(303)
            self.send_header("Location", "/aktivitaeten")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if pfad == "/raid_ausnahme":
            # Handeln (S16): "trotzdem jetzt einstellen" je Item setzen (an=1) oder zuruecknehmen (an=0)
            try:
                from . import handelnseiten
                if not RE_ITEM.match(item):
                    raise ValueError("Item fehlt")
                con = dbm.verbinde(self.server.konfig.db_pfad)
                try:
                    meldung = handelnseiten.raid_ausnahme(con, self.server.konfig, item, hole("an") == "1", int(time.time()))
                finally:
                    con.close()
            except ValueError as ex:
                meldung = "Nicht gespeichert: %s" % ex
            except Exception:
                protokoll.fehler("Fenster: Raid-Ausnahme nicht gespeichert")
                meldung = "Nicht gespeichert: Fehler, Einzelheiten in daten\\protokoll.log"
            self.send_response(303)
            self.send_header("Location", "/handeln?" + urlencode([("r", hole("r") if hole("r") in ("alle", "verkaufen") else "verkaufen"), ("meldung", meldung)]))
            self.send_header("Content-Length", "0")
            return self.end_headers()
        raid_wege = ("/raid", "/raid_zeile", "/raid_ende")
        if pfad not in ("/pruefung", "/markierung", "/frage", "/charge", "/charge_storno") + raid_wege or (pfad not in raid_wege and not RE_ITEM.match(item)) \
                or (item and not RE_ITEM.match(item)):
            return self._antworte(404, seiten.rahmen("Nicht gefunden", "<h1>Diese Eingabe gibt es nicht</h1>", 0))
        try:
            con = dbm.verbinde(self.server.konfig.db_pfad)
            try:
                if pfad in raid_wege:
                    from ..auswertung import raidkorb
                    jetzt_ = int(time.time())

                    def ganze(name, leer=None):
                        w = hole(name).strip()
                        if not w and leer is not None:
                            return leer
                        if not w.isdigit():
                            raise ValueError("%s muss eine ganze Zahl sein" % name.capitalize())
                        return int(w)
                    if pfad == "/raid":
                        raidkorb.lege_an(con, hole("name"), hole("frist"), jetzt_)
                        meldung = "Raid angelegt."
                    elif pfad == "/raid_zeile":
                        schluessel, name = (item, None) if item else raidkorb.finde_item(con, hole("name"))
                        raidkorb.setze_zeile(con, ganze("raid"), schluessel, ganze("soll"), ganze("verbrauch", -1) if hole("verbrauch").strip() else None, jetzt=jetzt_)
                        meldung = "Zeile gespeichert%s." % ((": " + name) if name else "")
                    else:
                        nummer = ganze("raid")
                        alt = con.execute("SELECT name, frist FROM liste WHERE id=? AND art='wagen'", (nummer,)).fetchone()
                        ok = raidkorb.schliesse(con, nummer, jetzt_)
                        meldung = "Raid abgeschlossen. Seine Mengen sind wieder frei." if ok else "Nicht abgeschlossen: Diesen offenen Raid gibt es nicht."
                        if ok and hole("kopie") == "1":
                            raidkorb.lege_an(con, alt["name"] + " (nächster)", "", jetzt_, vorlage=nummer)
                            meldung += " Der nächste Raid ist als Kopie angelegt; trag seine Frist ein, indem du ihn neu anlegst, oder lass ihn ohne Frist."
                elif pfad in ("/charge", "/charge_storno"):
                    from ..auswertung import chargen
                    ziel = "/chargen"
                    if pfad == "/charge":
                        if not hole("zauber").isdigit() or not hole("anzahl").strip().isdigit() or not 0 < int(hole("anzahl")) <= 500:
                            raise ValueError("Die Zahl der Herstellungen muss zwischen 1 und 500 liegen")
                        nummer = chargen.lege_an(con, self.server.konfig, int(hole("zauber")), int(hole("anzahl")), int(time.time()))
                        meldung = "Charge %d angelegt. Verkäufe erscheinen hier nach Post holen und /reload." % nummer
                    else:
                        ok = hole("nummer").isdigit() and chargen.storniere(con, int(hole("nummer")), int(time.time()))
                        meldung = "Charge storniert." if ok else "Nicht storniert: Diese Charge gibt es nicht mehr."
                elif pfad == "/frage":
                    datei, kopiert = bericht.schreibe_frage(con, self.server.konfig, item, int(time.time()), self.server.zwischenablage)
                    meldung = "Der Text zu diesem Item liegt im Ordner berichte als %s%s. In eine Claude-Sitzung einfügen und die Frage dazuschreiben." % (
                        datei.name, " und in der Zwischenablage" if kopiert else "")
                elif pfad == "/pruefung":
                    n = karten.speichere_pruefung(con, item, hole("zeilen"), int(time.time()))
                    meldung = "Prüfung gespeichert: %d Preisstufen." % n
                else:
                    karten.speichere_markierung(con, item, hole("zustand"), int(time.time()), hole("menge"))
                    meldung = "Festlegung gespeichert."
            finally:
                con.close()
        except ValueError as ex:
            meldung = "Nicht gespeichert: %s" % ex
        except Exception:
            protokoll.fehler("Fenster: Eingabe %s fehlgeschlagen" % pfad)
            meldung = "Nicht gespeichert: Fehler, Einzelheiten in daten\\protokoll.log"
        self.send_response(303)
        if pfad in ("/raid", "/raid_zeile", "/raid_ende"):
            self.send_header("Location", "/raidkorb?" + urlencode({"m": meldung}))
        elif pfad in ("/charge", "/charge_storno"):
            self.send_header("Location", "/chargen?" + urlencode({"m": meldung}))
        else:
            self.send_header("Location", "/item?" + urlencode({"s": item, "m": meldung}))
        self.send_header("Content-Length", "0")
        self.end_headers()


def starte(konfig, port=None):
    """Startet den Server in einem eigenen Faden und gibt ihn zurueck. Loest OSError aus, wenn der Port belegt ist."""
    server = Server(("127.0.0.1", int(konfig["status"]["port"]) if port is None else port), Anfrage)
    server.konfig = konfig
    server.token = secrets.token_hex(16)     # schuetzt die zwei Eingaben vor fremden Webseiten
    threading.Thread(target=server.serve_forever, name="statusseite", daemon=True).start()
    return server
