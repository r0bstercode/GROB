"""Einrichtung als Seite (IN2, doku\\Installation-fuer-Laien-Plan-2026-12-03.md): der erste Start fuer Laien.

Ohne gueltige einstellungen.toml kann der Sammler nicht laufen. GROB.exe (handel\\programmfenster.py) startet dann statt der
Uebersicht einen kleinen eigenen Server (starte) nur fuer diese Seite und zeigt sie im Programmfenster:

    WoW Forever gefunden · GROB-Addon gefunden          (oder was fehlt, mit dem, was zu tun ist)
    Account, Realm, Fraktion, Charaktere                 zur Bestaetigung; Realm und Fraktion waehlbar
    Eiserne Reserve in Gold                              "0 = keine" (S21)
    [x] GROB-Addon ins Spiel kopieren                    nur, wenn es fehlt; nie ueber ein vorhandenes
    [ ] GROB mit Windows starten                         Voreinstellung aus (D9)
    [Loslegen]

"Loslegen" schreibt einstellungen.toml (handel\\einrichtung.schreibe, nie ueber eine vorhandene), kopiert das Addon nur auf
Wunsch und nur, wenn es fehlt, und meldet das Ergebnis. Das Programmfenster startet dann den Sammler und zeigt nach "Weiter zur
Uebersicht" die gewohnten Seiten. Alles ohne Netz; gelesen wird nur auf diesem PC (Registry nur lesend).

Ist die Einrichtung abgeschlossen (es gibt eine gueltige einstellungen.toml), erscheint die Seite nicht von selbst. Der Sammler
zeigt sie unter /einrichtung (seite_ansicht): was GROB heute finden wuerde und wo es von der Datei abweicht. Die Werte der Datei
aendert die Seite nicht; drei Knoepfe gibt es dort (Welle 6, fuer Nutzer ohne Konsole und Projektordner):
    "Addon installieren / aktualisieren"   derselbe Kopierschritt wie `python -m handel addon installieren`
                                          (addon_installation.aktualisiere; laeuft WoW und kaemen neue Dateien dazu: nichts)
    "Jetzt nach neuer Fassung suchen"      updatepruefung.pruefe_jetzt (Netzschranke, nur mit Schalter, hoechstens 1x je Minute)
    Wofuer nutzt du GROB? [Speichern]      begruessung.merke_zweck (Datenbank; "nur Ordnung" blendet den Handelsteil aus, begruessung.zeigt)
Die Eingaben kommen ueber den Server des Sammlers (server.py, EINRICHTUNG_WEGE -> verarbeite) mit dessen Token und Herkunftspruefung.
Zum Ausprobieren der echten Erst-Seite ohne Folgen: `python -m handel einrichten --probe` (schreibt nur nach
daten\\einrichtung_probe\\einstellungen.toml, installiert nichts, startet nichts).
"""

import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .. import addon_installation, begruessung, einrichtung, geld, konfig as konfigm, protokoll, updatepruefung
from . import seiten

e = seiten.e
ADDON_VORGABE = True        # Haken "GROB-Addon ins Spiel kopieren" ist gesetzt, wenn das Addon fehlt (I3 offen: nur wenn es fehlt)
FRAKTION_NAME = {"Horde": "Horde", "Alliance": "Allianz"}
PROBE_ORDNER = "einrichtung_probe"
RICHTLINIE = "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"

STIL = """
.einr{max-width:860px}
.funde{list-style:none;padding:0;margin:14px 0 6px}
.funde li{padding:5px 0;font-size:var(--s4)}
.funde li small{display:block;color:var(--leise);font-size:var(--s2);margin-left:26px}
.funde .z{display:inline-block;width:22px;font-weight:700}
.funde .ok .z{color:var(--gruen)}.funde .fehlt .z{color:var(--rot)}.funde .offen .z{color:var(--gelb)}
.einr .karte{border-left-color:var(--gold)}
.einr label.zeile{display:flex;gap:10px;align-items:center;margin:8px 0}
.einr label.zeile>span:first-child{min-width:190px;color:var(--leise)}
.einr input.reserve{min-width:0;width:140px}
button.los{background:var(--gold);color:#14161a;border:0;font-weight:600;font-size:var(--s4);padding:9px 26px}
button.los:disabled{opacity:.5;cursor:default}
.meldung{border-left:3px solid var(--gelb)}
"""


# ---------------------------------------------------------------------------
# Zustand der Einrichtung (ein Nutzer, ein Fenster)
# ---------------------------------------------------------------------------

class Einrichtung:
    """Was der Nutzer gewaehlt hat und was nach "Loslegen" herauskam.

    pfad: die einstellungen.toml, die "Loslegen" anlegt (im Probelauf daten\\einrichtung_probe\\einstellungen.toml); daten: der
    Datenordner (Protokoll der Addon-Installation); orte: Installationsorte fuer die Suche (Tests); probe: nichts installieren,
    keinen Autostart, keinen Sammler; konfig_fehler: Text, wenn es eine einstellungen.toml gibt, die nicht lesbar ist (dann nur
    der Hinweis, kein "Loslegen"). Nach "Loslegen" steht die neue Konfig in konfig, das Ergebnis in ergebnis; "Weiter zur
    Uebersicht" setzt weiter."""

    def __init__(self, pfad=None, daten=None, orte=None, vorlage=None, probe=False, konfig_fehler=None, mit_fenster=False,
                 addon_quelle=None, addon_quelle_daten=None, autostart_ablage=None):
        self.pfad = Path(pfad or konfigm.EINSTELLUNGEN)
        self.daten = Path(daten or konfigm.PROJEKT / "daten")
        self.orte, self.vorlage, self.probe, self.konfig_fehler = orte, vorlage, probe, konfig_fehler
        self.mit_fenster = mit_fenster                   # True im Programmfenster: Knopf "Ordner waehlen", "Weiter" als Knopf
        self.addon_quelle, self.addon_quelle_daten, self.autostart_ablage = addon_quelle, addon_quelle_daten, autostart_ablage
        self.ordner_waehlen = None                       # setzt das Programmfenster: () -> Pfad oder None
        self.wow = self.account = None                   # vom Nutzer angegeben
        self.wahl = {}                                   # Realm, Fraktion, Region, Reserve, Haken aus dem letzten Formular
        self.meldung = None
        self.konfig = None
        self.ergebnis = []
        self.weiter = False
        self.adresse = None                              # http://127.0.0.1:<port> des eigenen Servers
        self.token = secrets.token_hex(16)
        self._sperre = threading.RLock()

    def vorschlag(self):
        """Der Vorschlag wie in `handel einrichten`, mit der Auswahl des Nutzers. Liest nur."""
        v = einrichtung.vorschlag(self.orte, wow=self.wow, account=self.account)
        if v["pfade.wow"]["wert"]:
            einrichtung.waehle(v, self.wahl.get("realm"), self.wahl.get("fraktion"), self.wahl.get("region"))
        return v

    # ---- Eingaben ----
    def post(self, pfad, felder):
        """Eine Eingabe der Seite. Gibt die Adresse zurueck, auf die der Browser weitergeht."""
        hole = lambda n: (felder.get(n) or [""])[0]
        with self._sperre:
            if self.konfig is not None:
                if pfad == "/einrichtung/weiter":
                    self.weiter = True
                return "/einrichtung/fertig"
            if self.konfig_fehler:
                return "/einrichtung"
            if pfad == "/einrichtung/ordner":
                return self._ordner(hole("pfad"), "waehlen" in felder)
            if pfad == "/einrichtung/account":
                name = hole("account")
                v = self.vorschlag()
                if name in (v.get("accounts", {}).get("wert") or []):
                    self.account = name
                return "/einrichtung"
            if pfad == "/einrichtung/los":
                return self._los(hole)
        return "/einrichtung"

    def _ordner(self, eingabe, waehlen):
        if waehlen and self.ordner_waehlen is not None:
            try:
                eingabe = self.ordner_waehlen()
            except Exception:
                protokoll.fehler("Einrichtung: Ordnerauswahl ging nicht")
                eingabe = None
            if not eingabe:
                return "/einrichtung"
        wow = einrichtung.normiere_wow(eingabe)
        if not wow:
            self.meldung = ("In „%s“ finde ich WoW Forever nicht. Gemeint ist der Ordner „World of Warcraft“, in dem der Ordner "
                            "„_forever_“ liegt." % str(eingabe or "").strip().strip('"'))
        else:
            self.wow, self.account, self.meldung = wow, None, None
        return "/einrichtung"

    def _los(self, hole):
        self.wahl = dict(realm=hole("realm"), fraktion=hole("fraktion"), region=hole("region"), reserve=hole("reserve"),
                         addon=hole("addon") == "1", autostart=hole("autostart") == "1")
        try:
            reserve = einrichtung.reserve_aus(self.wahl["reserve"])
        except ValueError as ex:
            self.meldung = str(ex)
            return "/einrichtung"
        v = self.vorschlag()
        offen = einrichtung.fehlende(v)
        if offen:
            self.meldung = "Es fehlt noch: %s." % ", ".join(FRAGE.get("%s.%s" % (a, n), "[%s] %s" % (a, n)) for a, n, _ in offen)
            return "/einrichtung"
        if self.probe:
            try:
                from .. import schranke
                schranke.loesche(self.pfad)                  # der Probelauf darf wiederholt werden
            except OSError:
                pass
        try:
            k = einrichtung.schreibe(v, self.pfad, reserve, self.vorlage, daten_ordner=self.daten)
        except FileExistsError:
            self.meldung = "Inzwischen gibt es eine einstellungen.toml; ich ändere nichts. Bitte GROB schließen und neu öffnen."
            return "/einrichtung"
        except (OSError, ValueError) as ex:                  # KonfigFehler, SchreibSperre
            protokoll.fehler("Einrichtung: einstellungen.toml nicht geschrieben")
            self.meldung = "Die Einstellungen ließen sich nicht speichern: %s" % ex
            return "/einrichtung"
        ergebnis = ["Die Einstellungen sind gespeichert%s." % ((" (Probelauf: %s)" % self.pfad) if self.probe else "")]
        if reserve:
            ergebnis.append("Eiserne Reserve: %s. GROB empfiehlt keinen Kauf, der dein Gold darunter drückt." % geld.text(reserve, "genau"))
        lage = einrichtung.addon_lage(k.wow)
        if self.wahl["addon"] and not lage["da"]:
            ergebnis.append("Probelauf: Das Addon wurde nicht kopiert." if self.probe else self._installiere_addon(k, lage))
        if self.wahl["autostart"]:
            ergebnis.append("Probelauf: Der Autostart wurde nicht eingetragen." if self.probe else self._autostart())
        self.ergebnis, self.konfig, self.meldung = ergebnis, k, None
        protokoll.log("Einrichtung abgeschlossen%s: %s" % (" (Probelauf)" if self.probe else "", self.pfad))
        return "/einrichtung/fertig"

    def _installiere_addon(self, k, lage):
        """Kopiert das Addon, aber nur, wenn es ganz fehlt (I3 offen): Liegt schon ein Ordner dieses Namens da, bleibt er."""
        from .. import addon_installation
        if lage["ordner_da"]:
            return "Im Spielordner liegt schon ein Ordner für das GROB-Addon; ich habe nichts daran geändert."
        try:
            kw = {}
            if self.addon_quelle:
                kw = dict(quelle=self.addon_quelle, quelle_daten=self.addon_quelle_daten or addon_installation.QUELLE_DATEN)
            plan = addon_installation.installiere(k, **kw)
        except Exception:
            protokoll.fehler("Einrichtung: Addon nicht installiert")
            return "Das Addon ließ sich nicht kopieren. Einzelheiten stehen in daten\\protokoll.log."
        if plan["fehler"]:
            return "Das Addon ließ sich nicht kopieren: %s" % plan["fehler"]
        return ("GROB-Addon installiert (Fassung %s). WoW sieht ein neues Addon erst nach einem Neustart: Läuft WoW gerade, beende es "
                "ganz und starte es neu." % (addon_installation.toc_version(k.addon_ordner) or "?"))

    def _autostart(self):
        from .. import autostart
        try:
            ablage = self.autostart_ablage or autostart.Registry()
            autostart.an(ablage, autostart.befehlszeile())
            return "GROB startet jetzt mit Windows (im Hintergrund). Abschalten: im Task-Manager unter „Autostart“."
        except Exception:
            protokoll.fehler("Einrichtung: Autostart nicht eingetragen")
            return "Der Autostart ließ sich nicht eintragen; GROB läuft trotzdem."


FRAGE = {"pfade.wow": "der Spielordner", "pfade.account": "der Account (einmal in WoW einloggen)", "markt.tsm_realm": "der Realm",
         "markt.realm": "Realm und Fraktion", "markt.region": "die Region (EU oder US)"}


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

def _h(text):
    """Eine Herkunft fuer die Seite: Die SavedVariables des Addons heissen sichtbar "GROB-Daten" (sichtbare Namen sind GROB)."""
    return e(str(text).replace("RobsHandel.lua", "GROB-Daten"))


def _fund(zustand, text, klein=""):
    zeichen = {"ok": "✓", "fehlt": "✗", "offen": "?"}[zustand]
    return "<li class='%s'><span class='z'>%s</span>%s%s</li>" % (zustand, zeichen, text, ("<small>%s</small>" % klein) if klein else "")


def _auswahl(name, werte, gewaehlt, namen=None, leer=None):
    opt = ["<option value=''>%s</option>" % e(leer)] if leer else []
    for w in werte:
        opt.append("<option value='%s'%s>%s</option>" % (e(w), " selected" if w == gewaehlt else "", e((namen or {}).get(w, w))))
    return "<select name='%s'>%s</select>" % (e(name), "".join(opt))


def _charaktere(v):
    chars = v.get("charaktere", {}).get("wert") or []
    if not chars:
        return ("<p class='leise'>Noch keine Charaktere gefunden. Sie kommen von selbst dazu, sobald du dich mit dem GROB-Addon im Spiel "
                "einloggst.</p>")
    zeilen = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (e(c["name"]), e(FRAKTION_NAME.get(c.get("fraktion"), c.get("fraktion") or "–")),
                                                                    e(c.get("realm") or "–")) for c in chars)
    return ("<table class='tab'><thead><tr><th>Charakter</th><th>Fraktion</th><th>Realm</th></tr></thead><tbody>%s</tbody></table>"
            "<p class='leise klein'>Gefunden in: %s. Weitere Charaktere kommen von selbst dazu.</p>"
            % (zeilen, _h(v["charaktere"]["herkunft"].replace(einrichtung.GEFUNDEN, ""))))


def _einzelheiten(v):
    z = []
    for k, name in einrichtung.NAMEN.items():
        x = v.get(k)
        if x is None:
            continue
        wert = "–" if x["wert"] in (None, "", []) else (", ".join(map(str, x["wert"])) if isinstance(x["wert"], list) else str(x["wert"]))
        z.append("<tr><td>%s</td><td>%s</td><td class='leise'>%s</td></tr>" % (e(name), e(wert), _h(x["herkunft"])))
    return ("<details class='detail'><summary>Was GROB gefunden hat, mit Herkunft</summary><div class='detail-inhalt'><table class='tab'>"
            "<tbody>%s</tbody></table></div></details>" % "".join(z))


def inhalt(einr, v, ansicht=None, con=None, meldung=None):
    """Der Inhalt der Seite. ansicht: die vorhandene Konfig (Werte nur ansehen; Formulare nur fuer Addon, Fassung und Zweck).
    con: lesende Verbindung (Ergebnis der Update-Pruefung, gemerkter Zweck); meldung: Kennwort aus ?m= nach einem Knopf (MELDUNG)."""
    t = einr.token
    nur = ansicht is not None or bool(einr.konfig_fehler)
    wow = v["pfade.wow"]["wert"]
    lage = einrichtung.addon_lage(wow) if wow else None
    teile = ["<div class='einr'>"]
    if ansicht is not None:
        teile.append("<h1>Einrichtung</h1><p class='hinweis'>Die Einrichtung ist abgeschlossen: Es gibt eine gültige einstellungen.toml. "
                     "Diese Seite zeigt, was GROB heute auf diesem PC findet. Mit den Knöpfen weiter unten bringst du das Addon ins Spiel, "
                     "suchst nach einer neuen Fassung und wählst, wofür du GROB nutzt. Die übrigen Werte stehen in einstellungen.toml.</p>")
    else:
        teile.append("<h1>GROB einrichten</h1><p class='leise'>GROB sucht WoW Forever und das GROB-Addon auf diesem PC. Alles bleibt auf "
                     "deinem Rechner; GROB geht dafür nicht ins Internet.%s</p>" % (" <b>Probelauf:</b> Es wird nur eine Probedatei "
                                                                                    "geschrieben, sonst nichts geändert." if einr.probe else ""))
    if einr.konfig_fehler:
        teile.append("<div class='karte rot'><p><b>Deine einstellungen.toml ist nicht lesbar.</b></p><p>%s</p><p class='leise'>Ich ändere "
                     "sie nicht. Bitte die Datei korrigieren oder umbenennen und GROB dann neu öffnen; ohne Datei richtet GROB sich neu "
                     "ein.</p></div>" % e(einr.konfig_fehler))
    if einr.meldung and not nur:
        teile.append("<p class='hinweis meldung'>%s</p>" % e(einr.meldung))

    # ---- Was gefunden ist ----
    funde = []
    if wow:
        funde.append(_fund("ok", "WoW Forever gefunden", e(wow)))
        if lage["da"]:
            funde.append(_fund("ok", "GROB-Addon gefunden" + (" (Fassung %s)" % e(lage["version"]) if lage["version"] else "")))
        else:
            funde.append(_fund("fehlt", "GROB-Addon fehlt", "GROB kann es beim Loslegen ins Spiel kopieren (unten angehakt), oder du "
                                                              "installierst es über CurseForge." if not nur else ""))
        a = v["pfade.account"]["wert"]
        if a:
            funde.append(_fund("ok", "Account %s" % e(a), _h(v["pfade.account"]["herkunft"])))
        else:
            funde.append(_fund("fehlt", "Noch kein Account gefunden", "Starte WoW Forever einmal und logge dich mit einem Charakter ein. "
                                                                       "Dann hier <a href='/einrichtung'>neu suchen</a>."))
    else:
        funde.append(_fund("fehlt", "WoW Forever nicht gefunden", "GROB hat die üblichen Orte auf allen Laufwerken abgesucht. Sag mir "
                                                                   "unten, wo es liegt."))
    teile.append("<ul class='funde'>%s</ul>" % "".join(funde))

    # ---- Spielordner angeben ----
    if not nur:
        knopf = "<button name='waehlen' value='1'>Ordner wählen …</button>" if einr.mit_fenster and einr.ordner_waehlen else ""
        form = ("<form method='post' action='/einrichtung/ordner'><input type='hidden' name='token' value='%s'>"
                "<div class='formzeile'><input type='text' name='pfad' placeholder='C:\\Program Files (x86)\\World of Warcraft'>"
                "<button>Übernehmen</button>%s</div><p class='leise klein'>Den Pfad kannst du im Explorer kopieren: Ordner öffnen, oben in "
                "die Adresszeile klicken, Strg+C, hier Strg+V.</p></form>" % (e(t), knopf))
        if wow:
            teile.append("<details class='detail'><summary>Anderen Spielordner angeben</summary><div class='detail-inhalt'>%s</div></details>" % form)
        else:
            teile.append("<div class='karte'><p><b>Wo liegt WoW Forever?</b> Gemeint ist der Ordner „World of Warcraft“; darin liegt "
                         "„_forever_“.</p>%s</div>" % form)
    if not wow:
        if ansicht is not None:                          # die Knoepfe richten sich nach einstellungen.toml, nicht nach der Suche
            teile.append(_knoepfe(ansicht, t, con, meldung))
        teile.append("</div>")
        return "".join(teile)

    # ---- Account wechseln ----
    accounts = v.get("accounts", {}).get("wert") or []
    if len(accounts) > 1 and not nur:
        teile.append("<form method='post' action='/einrichtung/account' class='formzeile'><input type='hidden' name='token' value='%s'>"
                     "<label>Mehrere Accounts auf diesem PC. Deiner: %s</label><button>Wechseln</button></form>"
                     % (e(t), _auswahl("account", accounts, v["pfade.account"]["wert"])))

    # ---- Realm, Fraktion, Charaktere ----
    realm, fraktion = v["markt.tsm_realm"]["wert"], v["fraktion"]["wert"]
    region = v["quellen.region"]["wert"]
    if nur:
        teile.append("<h2>Dein Markt</h2><dl><dt>Realm</dt><dd>%s</dd><dt>Fraktion</dt><dd>%s</dd><dt>Region</dt><dd>%s</dd></dl>" % (
            e(realm or "–"), e(FRAKTION_NAME.get(fraktion, fraktion or "–")), e((region or "–").upper())))
    teile.append("<h2>Deine Charaktere</h2>" + _charaktere(v))

    if ansicht is not None:
        abschnitt, name = einrichtung.RESERVE
        r = ansicht[abschnitt].get(name) if isinstance(ansicht.werte.get(abschnitt), dict) else None
        teile.append("<h2>Eiserne Reserve</h2><p>%s</p>" % (e(geld.text(r, "genau")) if isinstance(r, int) and r else "keine (0)"))
        teile.append(_knoepfe(ansicht, t, con, meldung))
        teile.append(_spiel_hinweis(v) + _spiel_abweichung(v, ansicht))
        diff = einrichtung.unterschiede(v, ansicht)
        if diff:
            teile.append("<h2>Abweichungen</h2><p class='leise'>Hier weicht deine einstellungen.toml von dem ab, was GROB heute finden würde "
                         "(das ist kein Fehler, wenn du es so eingetragen hast):</p><ul>%s</ul>" % "".join(
                             "<li>[%s] %s: in der Datei <code>%s</code>, gefunden <code>%s</code></li>" % (
                                 e(a), e(n), e(einrichtung._toml_wert(alt)), e(einrichtung._toml_wert(neu))) for a, n, alt, neu in diff))
        else:
            teile.append("<p class='leise'>Deine einstellungen.toml passt zu dem, was GROB heute findet.</p>")
    elif not nur:
        teile.append(_formular(einr, v, lage))
    teile.append(_einzelheiten(v))
    teile.append("</div>")
    return "".join(teile)


# Kennwoerter der Meldung nach einem Knopf (?m=...): feste Saetze, nie Text aus der Adresse. Abschnitt: wo die Meldung steht.
MELDUNG = {
    "addon_reload": ("addon", "gruen", "Kopiert. Im Spiel /reload eingeben, dann ist die neue Fassung da."),
    "addon_neustart": ("addon", "gruen", "Kopiert. Es sind neue Dateien dazugekommen: WoW ganz neu starten (beenden und wieder öffnen); "
                                         "/reload genügt dafür nicht."),
    "addon_wow": ("addon", "gelb", "Nichts kopiert: WoW läuft, und es kommen neue Dateien dazu. Erst WoW ganz beenden, dann noch einmal "
                                   "auf den Knopf drücken."),
    "addon_reload_alt": ("addon", "gruen", "Kopiert. Im Spiel /reload eingeben, dann ist die neue Fassung da. Die alte Datei Daten.lua "
                                            "im Addon-Ordner räumt GROB weg, wenn du bei geschlossenem Spiel noch einmal drückst."),
    "addon_unklar": ("addon", "gelb", "Nichts kopiert: Ich kann nicht feststellen, ob WoW läuft, und es kommen neue Dateien dazu. "
                                      "Bitte WoW ganz beenden und noch einmal auf den Knopf drücken."),
    "addon_laeuft": ("addon", "gelb", "Das Kopieren läuft gerade noch. Einen Moment warten und die Seite neu laden."),
    "addon_nichts": ("addon", "gruen", "Nichts zu tun: Das Addon im Spiel ist schon auf dem Stand des Programms."),
    "addon_fehler": ("addon", "rot", "Nicht kopiert. Der Grund steht unten; Einzelheiten in daten\\protokoll.log."),
    "addon_alt": ("addon", "gelb", "Das Addon ist auf dem Stand. Nur die alte Datei Daten.lua im Addon-Ordner bleibt noch liegen, "
                                   "solange WoW läuft (oder GROB das nicht feststellen kann). Bei geschlossenem Spiel noch einmal auf den "
                                   "Knopf drücken, dann räumt GROB sie weg."),
    "fassung": ("fassung", "gruen", "Nachgesehen."),
    "fassung_zu_oft": ("fassung", "gelb", "Gerade erst nachgesehen. In einer Minute geht es wieder."),
    "fassung_laeuft": ("fassung", "gelb", "Die Suche läuft gerade schon."),
    "fassung_aus": ("fassung", "gelb", "Die Suche nach neuen Fassungen ist ausgeschaltet."),
    "zweck_ok": ("zweck", "gruen", "Gespeichert."),
    "fehler": (None, "rot", "Das ging nicht. Einzelheiten stehen in daten\\protokoll.log."),
}
ADDON_KNOPF = "Addon installieren / aktualisieren"
FASSUNG_KNOPF = "Jetzt nach neuer Fassung suchen"
ZWECK_KNOPF = "Speichern"
EINRICHTUNG_WEGE = ("/einrichtung/addon", "/einrichtung/fassung", "/einrichtung/zweck")


def _knoepfe(konfig, token, con, meldung):
    """Die drei Abschnitte mit Knopf (Welle 6): Addon im Spiel, neue Fassungen, wofuer GROB."""
    return _addon_abschnitt(konfig, token, meldung) + _update_schalter(konfig, con, token, meldung) + _zweck_abschnitt(konfig, con, token, meldung)


def _meldung(meldung, abschnitt):
    """Die Meldung nach einem Knopf, wenn sie in diesen Abschnitt gehoert (sonst "")."""
    m = MELDUNG.get(meldung or "")
    if not m or m[0] != abschnitt:
        return ""
    return "<p class='hinweis meldung t-%s'>%s</p>" % (m[1], e(m[2]))


def _knopf(weg, token, text, felder=""):
    return ("<form method='post' action='%s' class='formzeile'><input type='hidden' name='token' value='%s'>%s<button>%s</button></form>"
            % (e(weg), e(token or ""), felder, e(text)))


def _datei(name):
    """Ein Dateiname fuer die Seite: sichtbar heisst das Addon GROB (keine internen Ordnernamen)."""
    name = str(name).replace(addon_installation.DATEN_TOC, "Inhaltsliste des Datenordners")
    name = name.replace("RobsHandel.toc", "Inhaltsliste des Addons")
    return name.replace("RobsHandelDaten\\", "Datenordner: ")


def _addon_abschnitt(konfig, token, meldung=None, wow_laeuft=None):
    """Abschnitt "GROB-Addon im Spiel": Fassung im Spiel gegen die des Programms, was der Kopierschritt taete, und der Knopf.
    Nur lesend (addon_installation.stand); kopiert wird erst mit dem Knopf (POST /einrichtung/addon)."""
    z = ["<h2 id='addon'>GROB-Addon im Spiel</h2>", _meldung(meldung, "addon")]
    try:
        st = addon_installation.stand(konfig, wow_laeuft=wow_laeuft)
    except Exception:
        protokoll.fehler("Einrichtung: Stand des Addons nicht lesbar")
        z.append("<p class='hinweis'>Der Stand des Addons ließ sich nicht lesen. Einzelheiten stehen in daten\\protokoll.log.</p>")
        return "".join(z)
    z.append("<p>Im Spiel: <b>%s</b> · Dieses Programm bringt Fassung <b>%s</b> mit.</p>" % (
        ("Fassung %s" % e(st["installiert"])) if st["installiert"] else "nicht installiert", e(st["programm"] or "?")))
    plan, art = st["plan"], st["art"]
    if art == "fehler":
        z.append("<p class='hinweis'>Kopieren geht gerade nicht: %s</p>" % _h(plan["fehler"]))
        return "".join(z)
    if art == "nichts":
        z.append("<p class='leise'>Das Addon im Spiel ist auf dem Stand des Programms; es gibt nichts zu kopieren.%s</p>" % (
            " Nur eine alte Datei Daten.lua liegt noch im Addon-Ordner; GROB räumt sie weg, wenn du bei geschlossenem Spiel auf den "
            "Knopf drückst." if st.get("alte_daten_wartet") else ""))
    else:
        dateien = ["%s (%s)" % (_datei(n), a) for n, a in plan["kopieren"]]
        dateien += ["%s (%s)" % (_datei("RobsHandelDaten\\" + n), a) for n, a in plan.get("daten_kopieren", [])]
        dateien += ["%s (entfernen)" % _datei(n) for n in plan["entfernen"]]
        if plan.get("daten_anlegen"):
            dateien.append("Datenordner: Daten.lua (leer angelegt)")
        if plan.get("daten_uebernehmen"):
            dateien.append("Datenordner: Daten.lua (vom alten Ort übernommen)")
        danach = {"reload": "Danach genügt im Spiel /reload.",
                  "neustart": "Es kommen neue Dateien dazu: Danach WoW ganz neu starten; /reload genügt dafür nicht.",
                  "wow_beenden": "<b>WoW läuft, und es kommen neue Dateien dazu – erst WoW beenden</b>, dann auf den Knopf drücken.",
                  "wow_unklar": "Es kommen neue Dateien dazu, und <b>ich kann nicht feststellen, ob WoW läuft – bitte WoW beenden</b> "
                                "und dann auf den Knopf drücken."}[art]
        z.append("<p>Kopiert würden %d Dateien. %s</p>" % (len(dateien), danach))
        if dateien:
            z.append("<details class='detail'><summary>Was kopiert würde</summary><div class='detail-inhalt'><ul>%s</ul></div></details>"
                     % "".join("<li>%s</li>" % e(d) for d in dateien))
    if token:
        z.append(_knopf("/einrichtung/addon", token, ADDON_KNOPF))
    z.append("<p class='leise klein'>GROB kopiert nur seine eigenen Dateien in die Ordner des GROB-Addons im Spiel; liegt dort etwas "
             "Fremdes, ändert es nichts. Deine Daten im Spiel (Einstellungen, Listen) bleiben.</p>")
    return "".join(z)


def _fassung_ergebnis(con):
    """Das zuletzt gemerkte Ergebnis der Update-Pruefung als Absatz, oder "" ohne Datenbank."""
    if con is None:
        return ""
    erg = updatepruefung.ergebnis(updatepruefung.zustand(con))
    wann = (" <span class='leise klein'>(nachgesehen %s)</span>" % e(begruessung.datum(erg["zeit"]))) if erg.get("zeit") else ""
    art = erg["art"]
    if art == "neu":
        return ("<p class='t-gelb'>Neue Fassung %s – <a href='%s' target='_blank' rel='noopener noreferrer' title='Öffnet im Browser'>"
                "Herunterladen</a>%s</p><p class='leise klein'>Du hast Fassung %s. GROB-Setup.exe herunterladen und starten: Es ersetzt das "
                "Programm, bringt das Addon im Spiel auf den neuen Stand (am besten bei geschlossenem Spiel); deine Daten bleiben.</p>"
                % (e(erg["fassung"]), e(erg["adresse"]), wann, e(erg["eigene"] or "?")))
    if art == "aktuell":
        return "<p class='t-gruen'>Du hast die neueste Fassung %s.%s</p>" % (e(erg["eigene"] or "?"), wann)
    if art == "kein_release":
        return "<p>Bei GitHub gibt es noch keine Fassung zum Herunterladen.%s</p>" % wann
    if art == "fehler":
        return "<p class='t-gelb'>GitHub nicht erreichbar.%s Der nächste Versuch kommt von selbst; du kannst es auch gleich noch einmal " \
               "versuchen.</p>" % wann.replace("nachgesehen", "versucht")
    return "<p class='leise'>Noch nicht nachgesehen.</p>"


def _update_schalter(konfig, con=None, token=None, meldung=None):
    """Abschnitt "Neue Fassungen": der Schalter der Update-Pruefung ([schalter] update_pruefung, IN7; geaendert wird er in
    einstellungen.toml), das letzte Ergebnis und der Knopf "Jetzt nach neuer Fassung suchen" (nur mit Schalter an und Token)."""
    from .. import netz
    kopf = "<h2 id='fassung'>Neue Fassungen</h2>" + _meldung(meldung, "fassung")
    if netz.update_an(konfig):
        return (kopf + "<p>An: Einmal am Tag fragt GROB bei GitHub, ob es eine neue Fassung gibt. Wenn ja, steht oben auf "
                "der Übersicht ein Link zum Herunterladen. Gesendet wird nichts von dir, geladen wird nichts von selbst.</p>"
                + _fassung_ergebnis(con) + (_knopf("/einrichtung/fassung", token, FASSUNG_KNOPF) if token else "")
                + "<p class='leise klein'>Abschalten: in einstellungen.toml unter [schalter] <code>update_pruefung = false</code>.</p>")
    return (kopf + "<p>Aus: GROB fragt nicht nach neuen Fassungen.</p><p class='leise klein'>Einschalten: in "
            "einstellungen.toml unter [schalter] <code>update_pruefung = true</code>.</p>")


ZWECK_WAHL = {"ordnung": "Ordnung (AH-Besuch, Raidkorb, Einkaufspreise)", "handel": "Ordnung und Handels-Empfehlungen"}


def _zweck_abschnitt(konfig, con=None, token=None, meldung=None):
    """Abschnitt "Wofuer nutzt du GROB?": die Wahl aus der Begruessung im Spiel (RobsHandelDB.begruessung.zweck) oder von dieser
    Seite, je die juengere (begruessung.wirksamer_zweck), mit Aufklappliste zum Aendern. "Ordnung" blendet auf der Seite den
    Handelsteil aus (begruessung.zeigt); im Spielfenster hat die Wahl noch keine Wirkung."""
    try:
        spiel = begruessung.vorschlag(konfig.sv_ordner)
    except Exception:
        spiel = None
    gemerkt = begruessung.gemerkter_zweck(con) if con is not None else None
    w = begruessung.wirksamer_zweck(spiel, gemerkt)
    z = ["<h2 id='zweck'>Wofür nutzt du GROB?</h2>", _meldung(meldung, "zweck")]
    if w:
        woher = "gewählt %s%s" % ("im Spiel bei der Begrüßung" if w["quelle"] == "spiel" else "hier auf dieser Seite",
                                   (", " + begruessung.datum(w["zeit"])) if w.get("zeit") else "")
        z.append("<p>Gilt: <b>%s</b> <span class='leise klein'>(%s)</span></p>" % (e(ZWECK_WAHL[w["zweck"]]), e(woher)))
    else:
        z.append("<p>Noch nicht gewählt.</p>")
    if token:
        z.append(_knopf("/einrichtung/zweck", token, ZWECK_KNOPF, "<label>Wofür: %s</label>" % _auswahl(
            "zweck", list(ZWECK_WAHL), w["zweck"] if w else None, ZWECK_WAHL, leer=None if w else "– bitte wählen –")))
    z.append("<p class='leise klein'>Bei „Ordnung“ blendet diese Seite den Handelsteil aus: unter Handeln die Reiter Kaufen, Herstellen und "
             "Chancen, auf der Übersicht Markt-Radar und Kaufchancen, unter Analysen die Erfolgsquote, unter Produktion die Rezepte zum Handeln. "
             "Abgeschaltet wird nichts; im Spielfenster ändert die Wahl noch nichts. Im Spiel änderst du die Wahl mit /grob hallo; "
             "sie kommt hier an, sobald WoW sie gespeichert hat (/reload oder Ausloggen). Es gilt die jüngere Wahl.</p>")
    return "".join(z)


def verarbeite(con, konfig, pfad, felder, jetzt, wow_laeuft=None):
    """Ein Knopf der Seite /einrichtung im Sammler (server.py prueft vorher Rechner, Herkunft und Token). Gibt die Adresse zurueck,
    auf die der Browser weitergeht: /einrichtung?m=<Kennwort>#<Abschnitt> (MELDUNG)."""
    hole = lambda n: (felder.get(n) or [""])[0]
    if pfad == "/einrichtung/addon":
        try:
            erg = addon_installation.aktualisiere(konfig, wow_laeuft=wow_laeuft, jetzt=jetzt)
        except Exception:
            protokoll.fehler("Einrichtung: Addon nicht kopiert")
            erg = dict(art="fehler", alte_daten_bleibt=False)
        code = {"reload": "addon_reload", "neustart": "addon_neustart", "wow_beenden": "addon_wow", "wow_unklar": "addon_unklar",
                "nichts": "addon_nichts", "laeuft": "addon_laeuft"}.get(erg["art"], "addon_fehler")
        if erg["art"] != "fehler":
            protokoll.log("Einrichtung: Addon-Knopf: %s (%d Dateien kopiert)" % (erg["art"], erg.get("kopiert", 0)))
        if erg.get("alte_daten_bleibt") and code in ("addon_reload", "addon_nichts"):
            code = "addon_reload_alt" if code == "addon_reload" else "addon_alt"
        return "/einrichtung?m=%s#addon" % code
    if pfad == "/einrichtung/fassung":
        erg = updatepruefung.pruefe_jetzt(con, konfig, jetzt)
        code = "fassung_" + erg["art"] if erg["art"] in ("aus", "laeuft", "zu_oft") else "fassung"
        return "/einrichtung?m=%s#fassung" % code
    if pfad == "/einrichtung/zweck":
        try:
            begruessung.merke_zweck(con, hole("zweck"), jetzt)
        except ValueError:
            return "/einrichtung#zweck"
        return "/einrichtung?m=zweck_ok#zweck"
    return "/einrichtung"


def _spiel_hinweis(v):
    """Ein leiser Satz, was GROB aus der Begruessung im Spiel uebernimmt (IN3), oder "" ohne Antworten."""
    s = einrichtung.spiel_antworten(v)
    if not s:
        return ""
    teile = []
    if s.get("reserve_kupfer") is not None:
        teile.append("eiserne Reserve %s" % (geld.text(s["reserve_kupfer"], "genau") if s["reserve_kupfer"] else "keine (0)"))
    if s.get("zweck"):
        teile.append("wofür: %s" % begruessung.ZWECK_TEXT[s["zweck"]])
    if s.get("programm"):
        teile.append(begruessung.PROGRAMM_TEXT[s["programm"]])
    return "<p class='leise klein'>Aus der Begrüßung im Spiel%s: %s.</p>" % (
        (" (%s)" % e(begruessung.datum(s["zeit"]))) if s.get("zeit") else "", e("; ".join(teile)))


def _spiel_abweichung(v, konfig):
    """Hinweis fuer /einrichtung, wenn die Antwort im Spiel von der vorhandenen einstellungen.toml abweicht. Die Datei gewinnt."""
    ab = begruessung.abweichungen(einrichtung.spiel_antworten(v), konfig)
    if not ab:
        return ""
    return "".join("<p class='hinweis'>Im Spiel hast du bei der Begrüßung als %s „%s“ angegeben; in einstellungen.toml steht „%s“. "
                   "Es gilt die Datei; ändern kannst du den Wert dort.</p>" % (e(name), e(spiel), e(datei)) for name, datei, spiel in ab)


def _formular(einr, v, lage):
    w = einr.wahl
    realm, fraktion = v["markt.tsm_realm"]["wert"], v["fraktion"]["wert"]
    realms = list(einrichtung.REALMS) + [r for r in [realm] if r and r not in einrichtung.REALMS]
    z = ["<form method='post' action='/einrichtung/los' class='karte'><input type='hidden' name='token' value='%s'>%s<h3>Dein Markt</h3>"
         % (e(einr.token), _spiel_hinweis(v))]
    z.append("<label class='zeile'><span>Realm</span>%s</label>" % _auswahl("realm", realms, realm, leer=None if realm else "– bitte wählen –"))
    z.append("<label class='zeile'><span>Fraktion</span>%s</label>" % _auswahl("fraktion", einrichtung.FRAKTIONEN, fraktion, FRAKTION_NAME,
                                                                               leer=None if fraktion else "– bitte wählen –"))
    if not v["markt.region"]["wert"]:
        z.append("<label class='zeile'><span>Region</span>%s</label>" % _auswahl("region", ("eu", "us"), w.get("region"), {"eu": "EU", "us": "US"},
                                                                                 leer="– bitte wählen –"))
    if not realm or not fraktion:
        z.append("<p class='leise klein'>Realm und Fraktion stehen bei WoW Forever nicht in den Spieldateien, wenn TSM fehlt; bitte wählen.</p>")
    reserve_spiel = einrichtung.reserve_vorbelegung(v)
    if "reserve" in w:                                   # schon einmal abgeschickt: was der Nutzer eingegeben hat
        reserve_wert = w.get("reserve") or "0"
    elif reserve_spiel:                                  # IN3: Antwort aus der Begruessung im Spiel als Vorbelegung
        reserve_wert = geld.text(reserve_spiel, "genau")
    else:
        reserve_wert = "0"
    z.append("<h3>Eiserne Reserve</h3><label class='zeile'><span>Gold, das immer übrig bleibt</span>"
             "<input type='text' class='reserve' name='reserve' value='%s'> <span class='leise'>Gold, 0 = keine</span></label>"
             "<p class='leise klein'>GROB empfiehlt keinen Kauf, der dein Gold (alle Charaktere zusammen) unter diesen Betrag drückt. "
             "Später in den Einstellungen änderbar.%s</p>" % (e(reserve_wert), " Vorbelegt mit deiner Antwort aus der Begrüßung im Spiel."
                                                                if reserve_spiel is not None and "reserve" not in w else ""))
    if not lage["da"]:
        an = w.get("addon", ADDON_VORGABE) if w else ADDON_VORGABE
        if lage["ordner_da"]:
            z.append("<p class='leise klein'>Ein Ordner für das GROB-Addon liegt schon im Spiel, ohne lesbare Fassung; GROB ändert ihn nicht.</p>")
        else:
            z.append("<label class='zeile'><input type='checkbox' name='addon' value='1'%s> GROB-Addon ins Spiel kopieren (es fehlt noch)%s</label>"
                     % (" checked" if an else "", " – im Probelauf nicht" if einr.probe else ""))
    z.append("<label class='zeile'><input type='checkbox' name='autostart' value='1'%s> GROB mit Windows starten (still im Hintergrund)%s</label>"
             % (" checked" if w.get("autostart") else "", " – im Probelauf nicht" if einr.probe else ""))
    bereit = v["pfade.account"]["wert"]
    z.append("<div class='knoepfe'><button class='los'%s>Loslegen</button>%s</div></form>" % (
        "" if bereit else " disabled", "" if bereit else "<span class='leise'>Erst einmal in WoW einloggen, dann neu suchen.</span>"))
    return "".join(z)


def fertig_inhalt(einr):
    z = ["<div class='einr'><h1>Fertig</h1><ul>%s</ul>" % "".join("<li>%s</li>" % e(x) for x in einr.ergebnis)]
    if einr.probe:
        z.append("<p class='leise'>Probelauf: Kein Sammler gestartet. Das Fenster kannst du schließen.</p></div>")
        return "".join(z)
    z.append("<h2>So geht es weiter</h2><ol><li>WoW Forever starten und einloggen. GROB sammelt im Hintergrund; das Symbol unten "
             "rechts neben der Uhr zeigt es.</li><li>Im Spiel öffnet das Münzsymbol an der Minikarte das GROB-Fenster.</li></ol>")
    if einr.mit_fenster:
        z.append("<form method='post' action='/einrichtung/weiter'><input type='hidden' name='token' value='%s'>"
                 "<button class='los'>Weiter zur Übersicht</button></form>" % e(einr.token))
    elif einr.konfig is not None:
        z.append("<p><a href='http://127.0.0.1:%d/'>Weiter zur Übersicht</a> <span class='leise'>(GROB startet; das dauert ein paar "
                 "Sekunden)</span></p>" % int(einr.konfig["status"]["port"]))
    z.append("</div>")
    return "".join(z)


def rahmen(titel, inhalt_):
    """Seitengeruest der eigenen Einrichtungsseite: Farben und Schrift wie die uebrigen Seiten (seiten.STIL), ohne Leiste und ohne
    Skript (die Bereiche gibt es vor der Einrichtung noch nicht)."""
    return ("<!doctype html><html lang='de'><head><meta charset='utf-8'><title>%s</title><meta name='viewport' content='width=device-width, "
            "initial-scale=1'><style>%s%s</style></head><body><main>%s<footer>GROB · Einrichtung · keine Verbindung ins Internet</footer>"
            "</main></body></html>" % (e(titel), seiten.STIL, STIL, inhalt_))


def seite(einr):
    """Die Einrichtungsseite (eigener Server). Eine Meldung erscheint einmal."""
    with einr._sperre:
        if einr.konfig is not None:
            return rahmen("GROB · Einrichtung", fertig_inhalt(einr))
        html = rahmen("GROB einrichten", inhalt(einr, einr.vorschlag()))
        einr.meldung = None
        return html


def seite_ansicht(konfig, con=None, token=None, q=None):
    """/einrichtung im laufenden Sammler (seiten.rahmen). Sucht wie beim ersten Start und schreibt beim Ansehen nichts. Mit token
    (dem des Sammler-Servers) erscheinen die Knoepfe fuer Addon, Fassung und Zweck; q: Angaben der Adresse (m = Meldung)."""
    einr = Einrichtung(pfad=konfig.pfad, daten=konfig.daten)
    einr.token = token
    meldung = (q or {}).get("m")
    oben = ""
    if MELDUNG.get(meldung or "", ("x",))[0] is None:
        oben = "<p class='hinweis meldung t-rot'>%s</p>" % e(MELDUNG[meldung][2])
    return seiten.rahmen("Einrichtung", "<style>%s</style>%s%s" % (STIL, oben, inhalt(einr, einr.vorschlag(), ansicht=konfig, con=con,
                                                                                       meldung=meldung)), 0, nav="einrichtung")


# ---------------------------------------------------------------------------
# Eigener kleiner Server (nur vor der Einrichtung)
# ---------------------------------------------------------------------------

class _Server(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True
    einrichtung = None


class _Anfrage(BaseHTTPRequestHandler):
    server_version = "GROB-Einrichtung"
    sys_version = ""

    def log_message(self, format, *args):
        pass

    def _antworte(self, code, html):
        daten = html.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(daten)))
        self.send_header("Content-Security-Policy", RICHTLINIE)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(daten)

    def _weiter(self, ort, code=303):
        self.send_response(code)
        self.send_header("Location", ort)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _host_ok(self):
        port = self.server.server_address[1]
        return self.headers.get("Host", "") in ("127.0.0.1:%d" % port, "localhost:%d" % port)

    def do_GET(self):
        if not self._host_ok():
            return self._antworte(403, rahmen("Nicht erlaubt", "<h1>Nicht erlaubt</h1>"))
        pfad = urlsplit(self.path).path
        einr = self.server.einrichtung
        try:
            if pfad in ("/einrichtung", "/einrichtung/fertig"):
                if pfad == "/einrichtung/fertig" and einr.konfig is None:
                    return self._weiter("/einrichtung", 302)
                return self._antworte(200, seite(einr))
        except Exception:
            protokoll.fehler("Einrichtung: Seite nicht aufgebaut")
            return self._antworte(500, rahmen("Fehler", "<h1>Die Seite konnte nicht aufgebaut werden</h1><p>Einzelheiten stehen in "
                                                        "<code>daten\\protokoll.log</code>.</p><p><a href='/einrichtung'>Noch einmal</a></p>"))
        if pfad == "/favicon.ico":
            return self._antworte(404, "")
        return self._weiter("/einrichtung", 302)

    do_HEAD = do_GET

    def do_POST(self):
        port = self.server.server_address[1]
        try:
            laenge = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            laenge = -1
        if not 0 <= laenge <= 20000:
            self.close_connection = True
            return self._antworte(400, rahmen("Fehler", "<h1>Eingabe zu lang</h1>"))
        roh = self.rfile.read(laenge)                   # erst lesen, dann ablehnen: sonst bricht Windows die Verbindung ab
        herkunft = self.headers.get("Origin")
        if not self._host_ok() or (herkunft is not None and herkunft not in ("http://127.0.0.1:%d" % port, "http://localhost:%d" % port)):
            return self._antworte(403, rahmen("Nicht erlaubt", "<h1>Nicht erlaubt</h1>"))
        felder = parse_qs(roh.decode("utf-8", "replace"), keep_blank_values=True)
        einr = self.server.einrichtung
        if not secrets.compare_digest((felder.get("token") or [""])[0], einr.token):
            return self._antworte(403, rahmen("Nicht erlaubt", "<h1>Die Seite ist veraltet</h1><p><a href='/einrichtung'>Neu laden</a></p>"))
        try:
            ort = einr.post(urlsplit(self.path).path, felder)
        except Exception:
            protokoll.fehler("Einrichtung: Eingabe %s fehlgeschlagen" % urlsplit(self.path).path)
            einr.meldung = "Das ging nicht. Einzelheiten stehen in daten\\protokoll.log."
            ort = "/einrichtung"
        return self._weiter(ort)


def starte(einr, port=0):
    """Startet den Server der Einrichtung auf 127.0.0.1 (freier Port, wenn 0) in einem eigenen Faden. Setzt einr.adresse."""
    server = _Server(("127.0.0.1", port), _Anfrage)
    server.einrichtung = einr
    einr.adresse = "http://127.0.0.1:%d" % server.server_address[1]
    threading.Thread(target=server.serve_forever, kwargs=dict(poll_interval=0.2), name="einrichtung", daemon=True).start()
    return server
