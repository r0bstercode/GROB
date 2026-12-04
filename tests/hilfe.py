"""Gemeinsames fuer die Tests: Beispieldateien, eigene Einstellungen, frische Datenbank unter tests\\tmp."""

import atexit
import fnmatch
import hashlib
import itertools
import os
import shutil
import unittest
from pathlib import Path

from handel import konfig as konfigm
from handel.daten import db as dbm
from handel.sammler import lesen

HIER = Path(__file__).resolve().parent
TMP = HIER / "tmp"

# Was nicht im oeffentlichen Paket liegt (bau\oeffentlich.py): echte Speicherdateien aus Robs Spiel und fremder Programme und
# mitgeschnittene Antworten fremder Dienste unter tests\daten, dazu Robs eigene Dateien im Projektordner (ereignisse.toml …)
# und die meisten Texte unter doku\. Tests, die so etwas lesen, werden dort uebersprungen statt rot.
NICHT_OEFFENTLICH = ("AppData_*.lua", "TradeSkillMaster_*.lua", "Syndicator_*.lua", "FishFry_*.lua", "oeffentlich/*", "vergleich/*")
GRUND_OEFFENTLICH = "Testdaten nicht im öffentlichen Paket"


def braucht(*pfade):
    """Ueberspringt den Test (unittest.SkipTest), wenn eine der Dateien fehlt. Nur fuer Dateien, die im oeffentlichen Paket
    fehlen duerfen; im Arbeitsprojekt sind sie alle da, dort aendert das nichts. Vor dem Ueberspringen raeumt es die Ordner
    unter tests\\tmp weg, die derselbe Test (bzw. dasselbe setUpClass) schon angelegt hat: tearDown laeuft nach einem
    Ueberspringen im setUp nicht, sonst blieben je Lauf einige hundert Datenbanken liegen."""
    fehlt = [Path(p).name for p in pfade if not Path(p).exists()]
    if fehlt:
        _raeume_angelegte(_besitzer())
        raise unittest.SkipTest("%s: %s" % (GRUND_OEFFENTLICH, ", ".join(fehlt)))


_angelegt = []      # (Besitzer, Verbindung oder None, Ordner) aus neuer_ordner/neue_db: fuer braucht und das Aufraeumen am Ende


def _besitzer():
    """Der laufende Test (self) oder, in setUpClass, seine Klasse (cls), gesucht im Aufrufstapel; sonst None."""
    import sys
    f = sys._getframe(1)
    while f is not None:
        s, c = f.f_locals.get("self"), f.f_locals.get("cls")
        if isinstance(s, unittest.TestCase):
            return s
        if isinstance(c, type) and issubclass(c, unittest.TestCase):
            return c
        f = f.f_back
    return None


def _raeume_angelegte(besitzer):
    if besitzer is None:
        return
    for eintrag in [e for e in _angelegt if e[0] is besitzer]:
        _angelegt.remove(eintrag)
        if eintrag[1] is not None:
            eintrag[1].close()
        shutil.rmtree(eintrag[2], ignore_errors=True)


# ---------------------------------------------------------------------------------------------------------------------------
# Aufraeumen von tests\tmp. Viele Tests legen mit neuer_ordner/neue_db einen Ordner an und raeumen ihn nicht weg (oder nur, wenn
# alles gut geht); ueber Tage wuchs tests\tmp so auf ein paar hundert MB. Die Wurzel liegt hier, nicht in jedem einzelnen Test:
#  1. Am Ende jedes Testprozesses (atexit; auch in den Arbeitsprozessen von schnell.py) entfernt hilfe alle Ordner, die dieser
#     Prozess angelegt hat und die noch da sind. Vorher schliesst es die Verbindungen aus neue_db und sammelt verwaiste
#     sqlite3-Verbindungen ein (gc), sonst haelt Windows die Datei offen und rmtree scheitert.
#  2. Beim Laden von hilfe entfernt es Ordner frueherer Laeufe, deren Prozess nicht mehr lebt (Name endet auf _<pid>_<n>, siehe
#     neuer_ordner). Das faengt ab, was nach einem Absturz oder Abbruch liegen blieb. Ordner laufender Prozesse (parallele
#     Laeufe, andere Sitzungen) bleiben unberuehrt, Dateien und Ordner ohne dieses Namensmuster (laufzeiten.json) ebenso.
# Waehrend des Laufs wird nichts weggeraeumt: Manche Tests merken sich einen Ordner ueber mehrere Tests hinweg.
# ---------------------------------------------------------------------------------------------------------------------------

def _prozess_lebt(pid, seit=None):
    """True, wenn ein Prozess mit dieser Nummer laeuft (im Zweifel True: dann bleibt der Ordner liegen). seit: Zeitpunkt (Epoche),
    zu dem der gesuchte Prozess schon lief (Ordner angelegt). Windows vergibt Nummern neu; ein Prozess, der erst danach startete,
    ist ein anderer, und der gesuchte lebt nicht mehr."""
    if pid == os.getpid():
        return True
    if os.name == "nt":
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = ctypes.c_void_p
        h = k32.OpenProcess(0x1000, False, pid)       # PROCESS_QUERY_LIMITED_INFORMATION; nie os.kill: das beendet unter Windows
        if not h:
            return ctypes.get_last_error() != 87      # 87 = ERROR_INVALID_PARAMETER: kein solcher Prozess; sonst (verweigert) lebt er
        try:
            code = ctypes.c_ulong()
            if not k32.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code)):
                return True
            if code.value != 259:                     # STILL_ACTIVE
                return False
            if seit is not None:
                zeiten = [ctypes.c_ulonglong() for _ in range(4)]
                if k32.GetProcessTimes(ctypes.c_void_p(h), *[ctypes.byref(z) for z in zeiten]):
                    start = zeiten[0].value / 1e7 - 11644473600       # FILETIME (100 ns seit 1601) -> Epoche
                    if start > seit + 2:
                        return False
            return True
        finally:
            k32.CloseHandle(ctypes.c_void_p(h))
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _entferne(ordner):
    """rmtree, das unter Windows kurz offene Dateien (Virenscanner, spaet geschlossene SQLite-Datei) ein paar Mal abwartet."""
    import time
    for versuch in range(5):
        shutil.rmtree(ordner, ignore_errors=True)
        if not ordner.exists():
            return True
        time.sleep(0.05 * (versuch + 1))
    return False


def ordner_frueherer_laeufe(tmp=None):
    """Ordner unter tests\\tmp aus neuer_ordner, deren Prozess nicht mehr lebt."""
    import re
    tmp = Path(tmp or TMP)
    if not tmp.is_dir():
        return []
    muster, aus = re.compile(r"^.+_(\d+)_\d+$"), []
    for e in tmp.iterdir():
        m = muster.match(e.name)
        if not m or not e.is_dir():
            continue
        try:
            st = e.stat()
        except OSError:
            continue
        # angelegt: unter Windows st_birthtime (ab 3.12) bzw. st_ctime; sonst die letzte Aenderung als vorsichtige Schaetzung
        angelegt = getattr(st, "st_birthtime", None) or (st.st_ctime if os.name == "nt" else st.st_mtime)
        if not _prozess_lebt(int(m.group(1)), angelegt):
            aus.append(e)
    return aus


def raeume_fruehere_laeufe(tmp=None):
    """Entfernt die Ordner frueherer, beendeter Testlaeufe unter tests\\tmp. Gibt die Zahl der entfernten Ordner zurueck."""
    return sum(1 for e in ordner_frueherer_laeufe(tmp) if _entferne(e))


def _raeume_alles_auf():
    """atexit: alle Ordner, die dieser Prozess angelegt hat und die noch da sind, samt ihren Verbindungen."""
    import gc
    import sqlite3
    gc.collect()                                      # verwaiste sqlite3-Verbindungen schliessen, die Dateien noch offen halten
    # Der Prozess endet: auch noch erreichbare Verbindungen (in Modul- oder Klassenvariablen) schliessen, sonst haelt Windows ihre
    # Dateien fest. Danach braucht sie niemand mehr.
    offen = [o for o in gc.get_objects() if isinstance(o, sqlite3.Connection)]
    offen += [con for _, con, _ in _angelegt if con is not None]
    for con in offen:
        try:
            con.close()
        except Exception:
            pass
    for _, _, ordner in list(_angelegt):
        if ordner.exists():
            _entferne(ordner)
    _angelegt.clear()


atexit.register(_raeume_alles_auf)
try:
    raeume_fruehere_laeufe()
except OSError:
    pass


class _Testdaten(type(Path())):
    """Pfad unter tests\\daten. Liest ein Test eine fehlende Datei aus NICHT_OEFFENTLICH, wird er uebersprungen (braucht);
    fehlt eine andere, scheitert er wie bisher."""

    def _oeffentlich_pruefen(self):
        if not self.exists():
            try:
                rel = self.relative_to(HIER / "daten").as_posix()
            except ValueError:
                return
            if any(fnmatch.fnmatchcase(rel, m) for m in NICHT_OEFFENTLICH):
                braucht(self)

    def read_bytes(self):
        self._oeffentlich_pruefen()
        return _mit_beispielnamen(self.name, super().read_bytes())

    def read_text(self, encoding=None, errors=None, newline=None):
        daten = self.read_bytes()
        if newline is None:
            daten = daten.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        import locale
        return daten.decode(encoding or locale.getpreferredencoding(False), errors or "strict")


# Die echten Speicherdateien (TSM, Syndicator) tragen die Namen der drei Charaktere, mit denen sie aufgenommen wurden. Die Tests
# sprechen sie mit Beispielnamen an: Beim Lesen ueber hilfe (DATEN, einlesen, lies_probe) werden die Namen der Dateien ersetzt, und
# zwar in der Reihenfolge ihrer Sortierung. Die echten Namen stehen nirgends im Quelltext; sie werden aus den Dateien gelesen.
BEISPIELNAMEN = ("Lager Dienst", "Tom Eichenlaub", "Tom Eiche")
_namen_der_proben = {}


def _echte_namen():
    if "namen" not in _namen_der_proben:
        import re
        gefunden = set()
        for p in sorted((HIER / "daten").glob("Syndicator_*.lua")):
            gefunden |= {m.decode("utf8") for m in re.findall(rb'\["character"\] = "([^"]+)"', p.read_bytes())}
        for p in sorted((HIER / "daten").glob("TradeSkillMaster_*.lua")):
            gefunden |= {m.decode("utf8") for m in re.findall(rb'\["s@([^"@]+?) - Horde - PvP@', p.read_bytes())}
        if gefunden and len(gefunden) != len(BEISPIELNAMEN):
            raise AssertionError("Speicherdateien unter tests\\daten: %d Charaktere statt %d" % (len(gefunden), len(BEISPIELNAMEN)))
        _namen_der_proben["namen"] = [(e.encode("utf8"), b.encode("utf8")) for e, b in zip(sorted(gefunden), BEISPIELNAMEN)]
    return _namen_der_proben["namen"]


def _mit_beispielnamen(name, daten):
    if not fnmatch.fnmatchcase(name, "TradeSkillMaster_*.lua") and not fnmatch.fnmatchcase(name, "Syndicator_*.lua"):
        return daten
    for echt, beispiel in sorted(_echte_namen(), key=lambda p: -len(p[0])):
        daten = daten.replace(echt, beispiel)
    return daten


def lies_probe(pfad):
    """Bytes einer Probe unter tests\\daten so, wie die Tests sie sehen (TSM und Syndicator mit Beispielnamen)."""
    return _Testdaten(pfad).read_bytes()


DATEN = _Testdaten(HIER / "daten")
_OEFFENTLICHES_PAKET = not any((HIER / "daten").glob("AppData_*.lua"))     # nur dort merkt sich hilfe angelegte Ordner (braucht)

PREIS_1 = DATEN / "AppData_2026-11-29_0521.lua"     # Preisstand 05:21, DATA 7.107 Zeilen
PREIS_2 = DATEN / "AppData_2026-11-29_0621.lua"     # Preisstand 06:21, DATA 7.079 Zeilen
TSM_1 = DATEN / "TradeSkillMaster_2026-11-29_0421.lua"
TSM_2 = DATEN / "TradeSkillMaster_2026-11-29_0814.lua"
SYND_1 = DATEN / "Syndicator_2026-11-29_0421.lua"
SYND_2 = DATEN / "Syndicator_2026-11-29_0814.lua"

DL_1 = 1795926113   # downloadTime der Stunden-Tags in PREIS_1
DL_2 = 1795929712   # downloadTime der Stunden-Tags in PREIS_2

_zaehler = itertools.count(1)

# Der Markt der Testdaten (die Preis- und SavedVariables-Proben unter tests\daten stammen aus diesem Markt). Die Tests setzen ihn
# ausdruecklich; konfig.STANDARD traegt keinen Markt mehr. Dazu die Frist, mit der die Tests geschrieben wurden.
MARKT = {"realm": "PvP-Horde", "region": "Forever-EU", "tsm_realm": "PvP"}
QUELLEN = {"region": "eu", "ruleset": 2, "haus": 113}
FRIST = "2026-12-07"


def werte_fuer_test(wow, account="TEST"):
    """Die Werte, die eine Testkonfiguration ausdruecklich setzt (statt sich auf Vorgaben zu verlassen)."""
    return {"pfade": {"wow": str(wow), "account": account}, "markt": dict(MARKT), "quellen": dict(QUELLEN), "versorgung": {"frist": FRIST}}


def grund_text(wow="x", account="y"):
    """Kleinste gueltige einstellungen.toml fuer Tests mit aus_text: Pfade, Markt und Haus. Weitere Abschnitte haengt der Test an
    (nicht [pfade], [markt] oder [quellen] noch einmal; TOML erlaubt jeden Abschnitt nur einmal)."""
    return ("[pfade]\nwow = '%s'\naccount = '%s'\n[markt]\n%s[quellen]\n%s" % (
        wow, account, "".join("%s = '%s'\n" % kv for kv in MARKT.items()), "".join("%s = %r\n" % kv for kv in QUELLEN.items())))


def beispiel_text(wow="C:/kein_wow", account="TEST"):
    """einstellungen.beispiel.toml, wie "python -m handel einrichten" sie mit den Testwerten fuellt. Ersetzt in Tests Robs
    einstellungen.toml (die gibt es in einem frischen Checkout nicht)."""
    from handel import einrichtung
    v = {"pfade.wow": wow, "pfade.account": account, **{"markt." + k: w for k, w in MARKT.items()}, **{"quellen." + k: w for k, w in QUELLEN.items()}}
    return einrichtung.baue_text({k: {"wert": w, "herkunft": "Test"} for k, w in v.items()})


def konfig(daten_ordner=None, **sammler):
    """Einstellungen fuer Tests: unabhaengig von Robs einstellungen.toml, WoW-Pfad zeigt ins Leere."""
    werte = konfigm._mische(konfigm.STANDARD, werte_fuer_test(TMP / "kein_wow"))
    werte["sammler"].update(sammler)
    return konfigm.Konfig(werte, "test", TMP / "einstellungen.toml", daten_ordner or TMP)


def neuer_ordner(name):
    ziel = TMP / ("%s_%d_%d" % (name, os.getpid(), next(_zaehler)))
    shutil.rmtree(ziel, ignore_errors=True)
    ziel.mkdir(parents=True)
    _angelegt.append((_besitzer() if _OEFFENTLICHES_PAKET else None, None, ziel))     # Besitzer nur fuer braucht (teuer)
    return ziel


def addon_momentaufnahme(testfall, ordner):
    """Kopiert addon\\RobsHandel nach <ordner>\\momentaufnahme\\RobsHandel und laesst den Kopierschritt (addon_installation.plane,
    installiere, toc_dateien) fuer diesen Test von dort lesen, wenn kein anderer Quellordner genannt ist. Gibt den Pfad zurueck.
    Grund: Tests, die zweimal installieren und "nichts mehr zu tun" erwarten, wurden rot, wenn waehrend des Laufs jemand eine
    Lua-Datei des Addons aenderte (parallele Sitzungen); die Momentaufnahme aendert sich nicht."""
    from unittest import mock
    from handel import addon_installation as ai
    quelle = Path(ordner) / "momentaufnahme" / "RobsHandel"
    shutil.copytree(ai.QUELLE, quelle)
    for funktion, vorgaben in ((ai.plane, (quelle, ai.QUELLE_DATEN)), (ai.installiere, (quelle, None, ai.QUELLE_DATEN, None)),
                               (ai.toc_dateien, (quelle, "RobsHandel.toc"))):
        if len(funktion.__defaults__) != len(vorgaben) or not str(funktion.__defaults__[0]).endswith("RobsHandel"):
            raise AssertionError("hilfe.addon_momentaufnahme: Vorgaben von %s haben sich geaendert" % funktion.__name__)
        muster = mock.patch.object(funktion, "__defaults__", vorgaben)
        muster.start()
        testfall.addCleanup(muster.stop)
    return quelle


def feste_uhr(testfall, zeit):
    """Stellt die Uhr (time.time) fuer diesen Test auf zeit. Fuer Tests mit festen Datumswerten: die Marktquelle misst das Alter
    der Staende gegen die Uhr (z. B. 72 h fuer die oeffentliche Quelle); ohne feste Uhr kippen solche Tests einige Tage spaeter."""
    from unittest import mock
    uhr = mock.patch("time.time", return_value=zeit)
    uhr.start()
    testfall.addCleanup(uhr.stop)


def neue_db(name="test"):
    """Frische Datenbank in einem eigenen Ordner unter tests\\tmp. Gibt (con, konfig, ordner) zurueck."""
    ordner = neuer_ordner(name)
    k = konfig(ordner)
    con = dbm.oeffne(k.db_pfad)
    if _angelegt and _angelegt[-1][2] == ordner:
        _angelegt[-1] = (_angelegt[-1][0], con, ordner)
    return con, k, ordner


def raeume_auf(con, ordner):
    try:
        con.close()
    finally:
        shutil.rmtree(ordner, ignore_errors=True)


_eingelesen = {}      # Schluessel einer Einlesung -> Datenbank im Speicher mit ihrem Ergebnis (je Prozess)
_leer_stand = []


def _zeilenzahl(con):
    namen = [z[0] for z in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return {n: con.execute('SELECT COUNT(*) FROM "%s"' % n).fetchone()[0] for n in namen}


def einlesen(con, k, jetzt=None, schritte=None):
    """Liest Beispieldateien in eine frische Datenbank ein, genau wie die Aufrufe modul.verarbeite(con, k, gelesen(datei, zeit),
    jetzt=zeit, pfad=pfad) nacheinander. Ohne schritte: PREIS_2 (pfad "a"), TSM_1 ("t") und SYND_1 ("s"), alle zu jetzt.
    schritte: Liste von (modul, datei, zeit, pfad).

    Das Einlesen der grossen Dateien kostet fast eine Sekunde, und viele setUp tun es fuer jeden Test gleich. Darum rechnet diese
    Funktion jede Einlesung (gleiche Schritte, gleiche Einstellungen, gleiche .toml-Dateien daneben) nur einmal je Prozess und
    kopiert danach das fertige Ergebnis mit der Sicherungsfunktion von SQLite in die frische Datenbank des Tests. Jeder Test hat so
    weiter seine eigene Datenbank. Die Datenbank muss frisch sein (wie hilfe.neue_db sie liefert); sonst gaebe die Kopie einen
    anderen Stand als das Einlesen, und die Funktion bricht ab."""
    import json
    import sqlite3
    if schritte is None:
        from handel.sammler import preisdatei, syndicator, tsm
        schritte = [(preisdatei, PREIS_2, jetzt, "a"), (tsm, TSM_1, jetzt, "t"), (syndicator, SYND_1, jetzt, "s")]
    braucht(*(d for _, d, _, _ in schritte))
    if not _leer_stand:
        c, _, o = neue_db("leer")
        _leer_stand.append(_zeilenzahl(c))
        raeume_auf(c, o)
    if _zeilenzahl(con) != _leer_stand[0]:
        raise AssertionError("hilfe.einlesen braucht eine frische Datenbank (direkt aus hilfe.neue_db)")
    toml = sorted((p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for d in {k.pfad.parent, k.daten} if d.is_dir() for p in d.glob("*.toml"))
    schluessel = json.dumps([[(m.__name__, str(d), z, p) for m, d, z, p in schritte], k.werte, k.text, toml],
                            sort_keys=True, default=str)
    vorrat = _eingelesen.get(schluessel)
    if vorrat is not None:
        vorrat.backup(con)
        return
    for modul, datei, zeit, pfad in schritte:
        modul.verarbeite(con, k, gelesen(lies_probe(datei), zeit), jetzt=zeit, pfad=pfad)
    con.commit()
    vorrat = sqlite3.connect(":memory:")
    con.backup(vorrat)
    _eingelesen[schluessel] = vorrat


def gelesen(daten, mtime=1795930000):
    """Baut das Ergebnis einer stabilen Lesung aus Bytes."""
    return lesen.Gelesen(daten, hashlib.sha256(daten).hexdigest(), mtime, len(daten))


def zeilen_von(daten):
    """Zerlegt eine Preisdatei in ihre Zeilen (ohne Zeilenende)."""
    return [z for z in daten.split(b"\r\n") if z]


def zeile_mit(daten, tag):
    for z in zeilen_von(daten):
        if b'LoadData("' + tag.encode() + b'"' in z:
            return z
    raise KeyError(tag)


def ersetze_zeile(daten, tag, neu):
    alt = zeile_mit(daten, tag)
    assert daten.count(alt) == 1
    return daten.replace(alt, neu)
