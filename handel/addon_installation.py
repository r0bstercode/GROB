"""Kopierschritt fuer das Addon (Plan 4.4, VT1): bringt addon\\RobsHandel aus dem Projekt nach Interface\\AddOns\\RobsHandel
und legt daneben den Datenordner Interface\\AddOns\\RobsHandelDaten an.

Kopiert werden genau die Dateien der TOC und die TOC selbst. Entfernt wird nur, was ein frueherer Kopierschritt selbst
dorthin gelegt hat. Liegt in einem der beiden Zielordner etwas Unbekanntes, bricht der Schritt ab. Jede Installation steht
in daten\\addon_installation.json. Geschrieben wird ueber die Schreibschranke, die im Spielordner nur diese beiden Ordner zulaesst.

Datenordner (VT1): Daten.lua liegt nicht mehr im Addon-Ordner (ein Update ueber CurseForge ersetzt ihn), sondern in einem
eigenen kleinen Addon RobsHandelDaten, das RobsHandel als OptionalDeps vor sich laedt. Daten.lua dort entsteht so:
  - gibt es im Addon-Ordner noch eine Daten.lua (Installation bis 0.25.x), wird ihr Inhalt unveraendert uebernommen;
  - sonst wird die leere Fassung aus dem Projekt angelegt, aber nur, wenn es dort noch keine gibt.
Die alte Daten.lua im Addon-Ordner wird erst danach entfernt, und nur, wenn WoW nicht laeuft: Ein laufender Client kennt die
neue TOC erst nach einem Neustart und laedt bei /reload weiter die alte Datei. Bleibt sie stehen, schreibt der Export sie
gleich mit (addon_export.exportziele), und der naechste Kopierschritt bei geschlossenem Spiel raeumt sie weg.
"""

import hashlib
import json
import subprocess
import threading
import time
from pathlib import Path

from . import konfig as konfigm, schranke
from .auswertung import pruefregel

QUELLE = konfigm.PROJEKT / "addon" / "RobsHandel"
QUELLE_DATEN = konfigm.PROJEKT / "addon" / "RobsHandelDaten"
DATEN = "Daten.lua"
DATEN_TOC = "RobsHandelDaten.toc"
DATEN_BEKANNT = (DATEN_TOC, DATEN, DATEN_TOC + ".neu", DATEN + ".neu")     # was im Datenordner liegen darf


def toc_dateien(quelle=QUELLE, toc="RobsHandel.toc"):
    """Die Dateien der TOC in ihrer Reihenfolge, ohne die TOC selbst."""
    aus = []
    for zeile in (Path(quelle) / toc).read_text(encoding="utf8").splitlines():
        zeile = zeile.strip()
        if zeile and not zeile.startswith("#"):
            aus.append(zeile)
    return aus


def toc_version(ordner, toc="RobsHandel.toc"):
    """Die Zeile '## Version:' der TOC in ordner, oder None (keine TOC, keine Versionszeile). Nur lesend."""
    try:
        for zeile in (Path(ordner) / toc).read_text(encoding="utf8", errors="replace").splitlines():
            z = zeile.strip()
            if z.lower().replace(" ", "").startswith("##version:"):
                return z.split(":", 1)[1].strip() or None
    except OSError:
        return None
    return None


def versionen(konfig, quelle=QUELLE):
    """Addon-Fassung im Projekt (neu) und im Spielordner (installiert) fuer den Kopf der Uebersicht (S6):
    dict(neu, installiert, passt). passt ist False nur, wenn beide bekannt und verschieden sind."""
    neu = toc_version(quelle)
    try:
        installiert = toc_version(konfig.addon_ordner)
    except Exception:
        installiert = None
    return dict(neu=neu, installiert=installiert, passt=not (neu and installiert and neu != installiert))


def _inhalt(pfad):
    """Der Inhalt einer Addon-Datei mit einheitlichen Zeilenenden. Git kann sie je nach Einstellung umschreiben; fuer das Spiel ist das gleich."""
    return Path(pfad).read_bytes().replace(b"\r\n", b"\n")


def _sha(pfad):
    return hashlib.sha256(_inhalt(pfad)).hexdigest()


def _toc_wesen(pfad):
    """Was an einer TOC einen Neustart von WoW verlangt: alle Zeilen ausser der Versionszeile (## Version). Die Dateiliste,
    Interface, SavedVariables usw. liest das Spiel nur beim Start; die Versionsnummer zeigt nur die Addon-Liste an."""
    zeilen = _inhalt(pfad).decode("utf8", "replace").splitlines()
    return [z.rstrip() for z in zeilen if not z.lower().replace(" ", "").startswith("##version:")]


def _protokoll(konfig):
    pfad = konfig.daten / "addon_installation.json"
    try:
        return pfad, json.loads(pfad.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return pfad, []


def schranke_kennt_datenordner():
    """True, wenn die Schreibschranke den Datenordner zulaesst (schranke.schreibe_datenordner und entferne_alte_addon_daten)."""
    return all(hasattr(schranke, n) for n in ("datenordner", "schreibe_datenordner", "entferne_alte_addon_daten"))


def daten_datei(konfig):
    """Die Daten.lua, die das Spiel gerade liest bzw. nach dem naechsten Neustart liest: im Datenordner, sobald er installiert ist,
    sonst die alte im Addon-Ordner. Fuer Anzeigen (Seite System); schreiben tut addon_export.schreibe."""
    if (konfig.addon_daten_ordner / DATEN_TOC).is_file():
        return konfig.addon_daten_ordner / DATEN
    return konfig.addon_ordner / DATEN


def plane(konfig, quelle=QUELLE, quelle_daten=QUELLE_DATEN):
    """Was der Kopierschritt taete. Gibt dict zurueck:
    ziel, kopieren[(name, art)], gleich[...], entfernen[...], unbekannt[...], neustart, fehler (Addon-Ordner wie bisher);
    datenordner (Pfad), daten_kopieren[(name, art)] (die TOC des Datenordners), daten_anlegen (leere Daten.lua anlegen),
    daten_uebernehmen (Daten.lua aus dem Addon-Ordner uebernehmen), alte_daten (im Addon-Ordner liegt noch eine Daten.lua),
    addons_anlegen (frischer Client: Interface\\AddOns fehlt und wird im erkannten Spielordner angelegt)."""
    quelle, quelle_daten = Path(quelle), Path(quelle_daten)
    ziel, dziel = konfig.addon_ordner, konfig.addon_daten_ordner
    dateien = ["RobsHandel.toc"] + [d for d in toc_dateien(quelle) if d != DATEN]
    alt, neu = ziel / DATEN, dziel / DATEN
    plan = dict(ziel=ziel, kopieren=[], gleich=[], entfernen=[], unbekannt=[], neustart=False, fehler=None,
                datenordner=dziel, daten_kopieren=[], alte_daten=alt.is_file() or (ziel / (DATEN + ".neu")).is_file(),
                daten_uebernehmen=False, daten_anlegen=False)
    if alt.is_file():
        # Uebernehmen, wenn der Datenordner noch keine hat oder die alte neuer und anders ist (ein Sammler alter Fassung schrieb weiter dorthin).
        plan["daten_uebernehmen"] = not neu.exists() or (alt.stat().st_mtime > neu.stat().st_mtime and alt.read_bytes() != neu.read_bytes())
    else:
        plan["daten_anlegen"] = not neu.exists()
    plan["addons_anlegen"] = False
    if not ziel.parent.is_dir():
        # Frischer Client: Interface\\AddOns fehlt noch. Anlegen nur im erkannten Spielordner (WTF oder Wow.exe), sonst abbrechen.
        interface = ziel.parent.parent
        if (ziel.parent.exists() or (interface.exists() and not interface.is_dir()) or not schranke.ist_spielordner(konfig.wow)
                or Path(konfig.wow).resolve() != interface.parent.resolve()):
            plan["fehler"] = "Den Ordner %s gibt es nicht. Stimmt [pfade] wow in einstellungen.toml?" % ziel.parent
            return plan
        plan["addons_anlegen"] = True
        plan["neustart"] = True
    if not schranke_kennt_datenordner():
        plan["fehler"] = "Die Schreibschranke (handel\\schranke.py) kennt den GROB-Datenordner (Ordner RobsHandelDaten) noch nicht. Es wird nichts verändert."
        return plan
    if (quelle / "Testfaelle.lua").read_text(encoding="utf8") != pruefregel.testfaelle_lua():
        plan["fehler"] = ("Das Addon im Programmordner passt nicht zum Programm (Testfaelle.lua). Bitte GROB-Setup.exe noch einmal starten."
                          if konfigm.installiert() else
                          "Testfaelle.lua passt nicht zur Prüfregel in Python. Zuerst: python -m handel addon testfaelle")
        return plan
    for name in dateien:
        if not (quelle / name).is_file():
            plan["fehler"] = "In der TOC steht %s, die Datei fehlt aber im Projekt." % name
            return plan
        if not (ziel / name).exists():
            plan["kopieren"].append((name, "neu"))
            plan["neustart"] = True
        elif _sha(ziel / name) != _sha(quelle / name):
            plan["kopieren"].append((name, "geändert"))
            if name.endswith(".toc") and _toc_wesen(ziel / name) != _toc_wesen(quelle / name):
                plan["neustart"] = True          # nur die Versionszeile anders: /reload genuegt
        else:
            plan["gleich"].append(name)
    if not (quelle_daten / DATEN_TOC).is_file() or not (quelle_daten / DATEN).is_file():
        plan["fehler"] = "Im Projekt fehlt der Datenordner %s mit %s und %s." % (quelle_daten, DATEN_TOC, DATEN)
        return plan
    if not (dziel / DATEN_TOC).exists():
        plan["daten_kopieren"].append((DATEN_TOC, "neu"))
        plan["neustart"] = True
    elif _sha(dziel / DATEN_TOC) != _sha(quelle_daten / DATEN_TOC):
        plan["daten_kopieren"].append((DATEN_TOC, "geändert"))
        plan["neustart"] = True
    else:
        plan["gleich"].append("%s\\%s" % (dziel.name, DATEN_TOC))
    frueher = set()
    for eintrag in _protokoll(konfig)[1]:
        frueher.update(eintrag.get("dateien", {}))
    if ziel.is_dir():
        for p in sorted(ziel.iterdir()):
            if p.name in dateien or p.name in schranke.ADDON_DATEN:
                continue
            if p.is_file() and p.name in frueher:
                plan["entfernen"].append(p.name)
            else:
                plan["unbekannt"].append(p.name)
    if dziel.exists() and not dziel.is_dir():
        plan["unbekannt"].append(dziel.name)
    elif dziel.is_dir():
        plan["unbekannt"] += ["%s\\%s" % (dziel.name, p.name) for p in sorted(dziel.iterdir()) if p.name not in DATEN_BEKANNT or not p.is_file()]
    if plan["unbekannt"]:
        plan["fehler"] = "Im Zielordner liegt etwas, das nicht von diesem Kopierschritt stammt: %s. Es wird nichts verändert." % ", ".join(plan["unbekannt"])
    return plan


def _git_stand():
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(konfigm.PROJEKT), capture_output=True, text=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.stdout.strip() or None
    except Exception:
        return None


WOW_PROGRAMME = ("wow.exe", "wowclassic.exe")


def _wow_laeuft():
    """Laeuft das Spiel? True, False oder None (nicht feststellbar: die Prozessliste von Windows war nicht lesbar). Wer None
    bekommt, behandelt es wie "laeuft" (dann bleibt die alte Daten.lua stehen und neue Dateien werden nicht kopiert), sagt es
    dem Nutzer aber ehrlich. Eigene Abfrage statt alarm.wow_laeuft, weil jene bei einem Fehler still False meldet. Liest nur
    Prozessnamen."""
    try:
        import ctypes
        from ctypes import wintypes

        class Eintrag(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                        ("szExeFile", ctypes.c_wchar * 260)]
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Eintrag)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        bild = k32.CreateToolhelp32Snapshot(0x2, 0)
        if bild in (None, wintypes.HANDLE(-1).value):
            return None
        try:
            e = Eintrag()
            e.dwSize = ctypes.sizeof(Eintrag)
            ok = k32.Process32FirstW(bild, ctypes.byref(e))
            if not ok:
                return None
            while ok:
                if e.szExeFile.lower() in WOW_PROGRAMME:
                    return True
                ok = k32.Process32NextW(bild, ctypes.byref(e))
        finally:
            k32.CloseHandle(bild)
    except Exception:
        return None
    return False


def installiere(konfig, quelle=QUELLE, jetzt=None, quelle_daten=QUELLE_DATEN, wow_laeuft=None):
    """Fuehrt den Kopierschritt aus. Gibt den Plan zurueck; bei plan["fehler"] wurde nichts veraendert.
    Dazu im Plan: alte_daten_entfernt (die alte Daten.lua im Addon-Ordner ist weg) und alte_daten_bleibt (sie bleibt, weil WoW laeuft;
    der Export schreibt sie bis zum naechsten Kopierschritt gleich mit). wow_laeuft: fuer Tests; ohne Angabe wird nachgesehen."""
    quelle, quelle_daten = Path(quelle), Path(quelle_daten)
    plan = plane(konfig, quelle, quelle_daten)
    if plan["fehler"]:
        return plan
    ziel, dziel = plan["ziel"], plan["datenordner"]
    erlaubt = ["RobsHandel.toc"] + [d for d in toc_dateien(quelle) if d != DATEN]
    # Reihenfolge: zuerst die Daten in den Datenordner, dann seine TOC, dann das Addon, zuletzt die alte Daten.lua weg.
    # Bricht es dazwischen ab, laedt das Spiel weiter die alte TOC mit der alten Daten.lua.
    if plan.get("addons_anlegen"):
        schranke.lege_addons_ordner_an(konfig.wow)          # frischer Client: nur Interface und Interface\\AddOns im Spielordner
    if plan["daten_uebernehmen"]:
        schranke.schreibe_datenordner(dziel, DATEN, (ziel / DATEN).read_bytes(), anlegen=True)          # Inhalt unveraendert
    elif plan["daten_anlegen"]:
        schranke.schreibe_datenordner(dziel, DATEN, _inhalt(quelle_daten / DATEN), anlegen=True)
    for name, _ in plan["daten_kopieren"]:
        schranke.schreibe_datenordner(dziel, name, _inhalt(quelle_daten / name), anlegen=True)
    for name, _ in plan["kopieren"]:
        schranke.installiere_addon_datei(ziel, name, _inhalt(quelle / name), erlaubt)
    for name in plan["entfernen"]:
        schranke.entferne_addon_datei(ziel, name)
    plan["alte_daten_entfernt"] = plan["alte_daten_bleibt"] = False
    if plan["alte_daten"]:
        if (_wow_laeuft() if wow_laeuft is None else wow_laeuft) is not False:          # laeuft oder unbekannt: stehen lassen
            plan["alte_daten_bleibt"] = True
        else:
            schranke.entferne_alte_addon_daten(ziel)
            plan["alte_daten_entfernt"] = True
    pfad, liste = _protokoll(konfig)
    liste.append(dict(zeit=int(jetzt or time.time()), ziel=str(ziel), git=_git_stand(), kopiert=[n for n, _ in plan["kopieren"]], entfernt=plan["entfernen"],
                      daten_angelegt=plan["daten_anlegen"], neustart=plan["neustart"], dateien={n: _sha(quelle / n) for n in erlaubt},
                      datenordner=str(dziel), daten_kopiert=[n for n, _ in plan["daten_kopieren"]], daten_uebernommen=plan["daten_uebernehmen"],
                      alte_daten_entfernt=plan["alte_daten_entfernt"], alte_daten_bleibt=plan["alte_daten_bleibt"],
                      daten_dateien={DATEN_TOC: _sha(quelle_daten / DATEN_TOC)}))
    schranke.schreibe_bytes(pfad, json.dumps(liste, ensure_ascii=False, indent=1).encode("utf8"))
    return plan


# ---------------------------------------------------------------------------
# Fuer die Seite Einrichtung: Stand ansehen und den Kopierschritt per Knopf ausfuehren
# ---------------------------------------------------------------------------

def _zu_tun(plan, wow_laeuft):
    """True, wenn der Kopierschritt etwas veraendern wuerde. Die alte Daten.lua im Addon-Ordner (bis 0.25.x) zaehlt nur bei sicher
    geschlossenem Spiel: Solange WoW laeuft (oder es unbekannt ist), bleibt sie ohnehin stehen (stand meldet das als
    alte_daten_wartet)."""
    return bool(plan["kopieren"] or plan["entfernen"] or plan.get("daten_kopieren") or plan.get("daten_anlegen")
                or plan.get("daten_uebernehmen") or plan.get("addons_anlegen") or (plan.get("alte_daten") and wow_laeuft is False))


def stand(konfig, quelle=None, quelle_daten=None, wow_laeuft=None):
    """Was die Seite Einrichtung zum Addon zeigt (nur lesend): dict(installiert, programm, plan, zu_tun, wow_laeuft, art,
    alte_daten_wartet).
    installiert: Fassung im Spiel (None: fehlt); programm: Fassung, die dieses Programm mitbringt; plan: plane(); zu_tun: es gaebe
    etwas zu kopieren oder zu entfernen; wow_laeuft: True, False oder None (nicht feststellbar); art: was danach noetig waere:
    "fehler", "nichts", "reload", "neustart", "wow_beenden" (WoW laeuft, und es kaemen neue Dateien dazu: dann kopiert der Knopf
    nichts) oder "wow_unklar" (ebenso, aber ob WoW laeuft, war nicht feststellbar). alte_daten_wartet: im Addon-Ordner liegt noch
    die alte Daten.lua (bis 0.25.x), die erst bei geschlossenem Spiel weggeraeumt wird. wow_laeuft (Angabe): fuer Tests."""
    quelle = Path(quelle or plane.__defaults__[0])
    quelle_daten = Path(quelle_daten or plane.__defaults__[1])
    plan = plane(konfig, quelle, quelle_daten)
    try:
        installiert = toc_version(konfig.addon_ordner)
    except Exception:
        installiert = None
    laeuft = (_wow_laeuft() if wow_laeuft is None else wow_laeuft) if not plan["fehler"] else None
    if laeuft is not None:
        laeuft = bool(laeuft)
    zu_tun = _zu_tun(plan, laeuft) if not plan["fehler"] else False
    if plan["fehler"]:
        art = "fehler"
    elif not zu_tun:
        art = "nichts"
    elif plan["neustart"]:
        art = "neustart" if laeuft is False else ("wow_beenden" if laeuft else "wow_unklar")
    else:
        art = "reload"
    return dict(installiert=installiert, programm=toc_version(quelle), plan=plan, zu_tun=zu_tun, wow_laeuft=laeuft, art=art,
                alte_daten_wartet=bool(not plan["fehler"] and plan.get("alte_daten") and laeuft is not False))


_kopier_sperre = threading.Lock()      # hoechstens ein Kopierlauf zugleich (Doppelklick: der Server beantwortet Anfragen parallel)
KOPIER_WARTE = 30                      # Sekunden, die ein zweiter Klick auf den ersten wartet


def aktualisiere(konfig, quelle=None, quelle_daten=None, wow_laeuft=None, jetzt=None, warte=None):
    """Der Knopf "Addon installieren / aktualisieren" (Seite Einrichtung): derselbe Kopierschritt wie `python -m handel addon
    installieren`, mit derselben Sperre: Laeuft WoW (oder ist das nicht feststellbar) und kaemen neue Dateien dazu, wird nichts
    kopiert (der laufende Client saehe sie erst nach einem Neustart und haette bis dahin ein halbes Addon).
    Hoechstens ein Lauf zugleich: Ein zweiter Aufruf wartet bis zu warte (KOPIER_WARTE) Sekunden auf den ersten und meldet dann den
    Stand danach (meist "nichts"); endet der erste nicht rechtzeitig, kommt art "laeuft".
    Gibt dict(art, fassung, kopiert, entfernt, alte_daten_bleibt, fehler) zurueck; art wie in stand() oder "laeuft".
    alte_daten_bleibt: die alte Daten.lua im Addon-Ordner liegt danach noch da (WoW laeuft oder unbekannt)."""
    if not _kopier_sperre.acquire(timeout=KOPIER_WARTE if warte is None else warte):
        return dict(art="laeuft", fassung=None, kopiert=0, entfernt=0, alte_daten_bleibt=False, fehler=None)
    try:
        return _aktualisiere(konfig, quelle, quelle_daten, wow_laeuft, jetzt)
    finally:
        _kopier_sperre.release()


def _aktualisiere(konfig, quelle, quelle_daten, wow_laeuft, jetzt):
    vorher = stand(konfig, quelle, quelle_daten, wow_laeuft)
    aus = dict(art=vorher["art"], fassung=vorher["programm"], kopiert=0, entfernt=0, alte_daten_bleibt=vorher["alte_daten_wartet"],
               fehler=vorher["plan"]["fehler"])
    if vorher["art"] in ("fehler", "nichts", "wow_beenden", "wow_unklar"):
        return aus
    kw = {}
    if quelle is not None:
        kw["quelle"] = Path(quelle)
    if quelle_daten is not None:
        kw["quelle_daten"] = Path(quelle_daten)
    plan = installiere(konfig, jetzt=jetzt, wow_laeuft=vorher["wow_laeuft"] is not False, **kw)        # unbekannt: wie laeuft
    if plan["fehler"]:
        aus.update(art="fehler", fehler=plan["fehler"])
        return aus
    aus.update(art="neustart" if plan["neustart"] else "reload", kopiert=len(plan["kopieren"]) + len(plan.get("daten_kopieren", [])),
               entfernt=len(plan["entfernen"]), alte_daten_bleibt=bool(plan.get("alte_daten_bleibt")))
    return aus
