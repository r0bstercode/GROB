"""Einrichtung (Verteilung VT3): findet den Spielordner, den Account, Realm, Fraktion, Markt und Charaktere und schlaegt daraus
eine einstellungen.toml vor. Aufruf: python -m handel einrichten [--zeige] [--ja] [--netz] [--probe]

Dieselbe Einrichtung gibt es als Seite im Programmfenster (IN2, handel\\fenster\\einrichtungseiten.py): Ohne gueltige
einstellungen.toml zeigt GROB.exe sie beim ersten Start. --probe zeigt diese Seite zum Ausprobieren; sie schreibt dann nur nach
daten\\einrichtung_probe\\einstellungen.toml und aendert sonst nichts.

Grundsatz: Hier wird nur gelesen (Spielordner, Registry, SavedVariables). Geschrieben wird hoechstens eine neue einstellungen.toml,
und nur, wenn es noch keine gibt. Eine vorhandene Datei bleibt unberuehrt; der Befehl zeigt dann nur die Unterschiede.

Der Vorschlag ist ein dict: je Wert {"wert": ..., "herkunft": "..."}. Herkunft beginnt mit
  "gefunden in ..."      direkt aus einer Datei gelesen
  "abgeleitet aus ..."   aus gelesenen Werten zusammengesetzt (zum Beispiel Realm und Fraktion zum Marktnamen)
  "Vorgabe ..."          kein Fund; ein Standardwert, der fuer jeden passt
  "unbekannt: ..."       nicht ermittelbar; der Befehl fragt danach (wert ist dann None)

Forever liefert im Spiel keinen Realm-Namen (GetRealmName ist leer, siehe sammler\\charaktere.py und eigen_bestand.schluessel_fuer).
Der Realm kommt deshalb aus den TSM-SavedVariables (Schluessel r@<Realm>@internalData@...), aus Syndicator oder aus der Preisdatei
der TSM-App. Die Hausnummer beim Marktanbieter steht nicht in der Haeuserliste des Anbieters (dort heissen die Haeuser nur
"Horde Auction House"); sie kommt aus einer bekannten Zuordnung und laesst sich mit --netz gegen die Haeuserliste pruefen.
"""

import datetime
import os
import re
import string
from pathlib import Path

from . import begruessung, konfig as konfigm

VORLAGE = konfigm.PROJEKT / "einstellungen.beispiel.toml"
UNTERORDNER = "_forever_"          # der Client von WoW Forever liegt in diesem Unterordner der Installation

# Hausnummern beim Marktanbieter (forever-ah.com) je (Region, Realm, Fraktion): (Ruleset, Haus, house_key, Name).
# Quelle: doku\Marktdaten-H1-H9-2026-11-30.md, Abschnitt "Forever AH fuer andere Haeuser". Gegen TSM geprueft ist nur eu PvP Horde
# (Ankerpruefung 29.11.2026); die uebrigen stammen aus der Haeuserliste und den Preisen je Haus. Mit --netz prueft der Befehl,
# ob das Haus beim Anbieter mit dieser Fraktion steht.
BEKANNTE_HAEUSER = {
    ("eu", "PvP", "Horde"): (2, 113, 21, "EU PvP Horde"),
    ("eu", "PvP", "Alliance"): (2, 110, 18, "EU PvP Allianz"),
    ("eu", "Normal", "Horde"): (2, 114, 22, "EU Normal Horde"),
    ("eu", "Normal", "Alliance"): (2, 111, 19, "EU Normal Allianz"),
    ("us", "PvP", "Horde"): (2, 113, 5, "US PvP Horde"),
    ("us", "PvP", "Alliance"): (2, 110, 2, "US PvP Allianz"),
}

# Diese Werte schreibt der Befehl in die neue Datei; ohne sie ist die Datei nicht gueltig (die aus NUR_SCHALTER2 nur mit Schalter 2).
# Reihenfolge = Reihenfolge der Fragen.
PFLICHT = (
    ("pfade", "wow", "Spielordner (der Ordner mit Wow.exe, bei Forever ...\\World of Warcraft\\_forever_)"),
    ("pfade", "account", "Name des Account-Ordners unter WTF\\Account"),
    ("markt", "tsm_realm", "Name des Realms (bei Forever etwa PvP)"),
    ("markt", "realm", "Markt in der TSM-Preisdatei: Realm und Fraktion, etwa PvP-Horde"),
    ("markt", "region", "Region in der TSM-Preisdatei, etwa Forever-EU"),
    ("quellen", "region", "Region beim Marktanbieter, etwa eu"),
    ("quellen", "ruleset", "Ruleset beim Marktanbieter (Zahl, bei Forever 2)"),
    ("quellen", "haus", "Hausnummer beim Marktanbieter (Zahl, etwa 113 fuer EU PvP Horde)"),
)
# Diese Pflichtwerte braucht nur Schalter 2 (oeffentliche_quellen). Die neue Datei hat ihn aus; fehlen sie, schreibt der Befehl
# die Datei trotzdem (die Zeilen der Vorlage bleiben) und sagt, was vor dem Einschalten einzutragen ist.
NUR_SCHALTER2 = {("quellen", "region"), ("quellen", "ruleset"), ("quellen", "haus")}
ZAHLEN = {("quellen", "ruleset"), ("quellen", "haus")}
# Diese Werte schreibt der Befehl mit Herkunft dazu, wenn der Vorschlag sie hat; sie sind keine Pflicht (leer = das Programm leitet sie ab).
ZUSATZ = (("herstellung", "berufe"), ("quellen", "anker_items"), ("versorgung", "vorlage"))

GEFUNDEN, ABGELEITET, VORGABE, UNBEKANNT = "gefunden in ", "abgeleitet aus ", "Vorgabe", "unbekannt: bitte angeben"

# Eiserne Reserve (S21): Abschnitt und Name des Schluessels in einstellungen.toml. Nur hier genannt; den Schluessel selbst (Vorgabe,
# Pruefung) fuehrt handel\\konfig.py.
RESERVE = ("budget", "eiserne_reserve_kupfer")
REALMS = ("PvP", "Normal")             # die Realms von WoW Forever (BEKANNTE_HAEUSER); zur Auswahl, wenn keiner gefunden ist
FRAKTIONEN = ("Horde", "Alliance")


def _w(wert, herkunft):
    return {"wert": wert, "herkunft": herkunft}


def _unbekannt(grund=None):
    return _w(None, UNBEKANNT + ((" (%s)" % grund) if grund else ""))


def _text(pfad):
    try:
        return Path(pfad).read_bytes().decode("utf-8", errors="replace").lstrip("\ufeff")
    except OSError:
        return None


# ---------------------------------------------------------------------------
# Spielordner
# ---------------------------------------------------------------------------

def _laufwerksart(lw):
    """Art eines Laufwerks nach GetDriveTypeW (2 wechselbar, 3 fest, 4 Netz, 5 CD ...) oder None (nicht Windows)."""
    try:
        import ctypes
        f = ctypes.WinDLL("kernel32").GetDriveTypeW
        f.argtypes, f.restype = [ctypes.c_wchar_p], ctypes.c_uint
        return f(str(lw))
    except (ImportError, AttributeError, OSError):
        return None


def _laufwerke():
    """Feste und wechselbare Laufwerke. Netzlaufwerke und CD-Laufwerke bleiben aus: ein getrenntes Netzlaufwerk liesse die Suche
    sonst lange haengen."""
    try:
        alle = [Path(d) for d in os.listdrives()]           # ab Python 3.12 unter Windows
    except (AttributeError, OSError):
        alle = [Path("%s:\\" % b) for b in string.ascii_uppercase[2:] if os.path.exists("%s:\\" % b)]
    return [lw for lw in alle if _laufwerksart(lw) in (None, 2, 3)]


def _registry_orte():
    """Installationsorte aus der Registry, nur lesend. Ohne winreg (nicht Windows) oder ohne Eintrag: leer."""
    try:
        import winreg
    except ImportError:
        return []
    aus = []
    for wurzel, pfad, name in (
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Blizzard Entertainment\World of Warcraft", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Blizzard Entertainment\World of Warcraft", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\World of Warcraft", "InstallLocation"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\World of Warcraft", "InstallLocation")):
        try:
            with winreg.OpenKey(wurzel, pfad) as k:
                wert, _ = winreg.QueryValueEx(k, name)
        except OSError:
            continue
        if isinstance(wert, str) and wert.strip():
            aus.append((Path(wert.strip()), "gefunden in der Registry (%s)" % pfad.split("\\")[-1]))
    return aus


def _battlenet_orte(datei=None):
    """Installationsorte aus der Liste der Battle.net-App (ProgramData\\Battle.net\\Agent\\product.db), nur lesend. Die Datei ist
    binaer; gesucht werden darin Pfade, die auf "World of Warcraft" enden. Ohne Datei: leer."""
    if datei is None:
        datei = Path(os.environ.get("ProgramData") or r"C:\ProgramData") / "Battle.net" / "Agent" / "product.db"
    try:
        roh = Path(datei).read_bytes()[:8_000_000]
    except OSError:
        return []
    aus, gesehen = [], set()
    for m in re.finditer(rb"[A-Za-z]:[\\/][^\x00-\x1f\"*?<>|]{0,240}?World of Warcraft(?![^\x00-\x1f\\/\"])", roh):
        pfad = m.group().decode("utf-8", "replace")
        if pfad.lower() not in gesehen:
            gesehen.add(pfad.lower())
            aus.append((Path(pfad), "gefunden in den Angaben der Battle.net-App"))
    return aus


UEBLICH = ("Program Files (x86)", "Program Files", "", "Games", "Spiele", "Blizzard", "Program Files (x86)\\Blizzard",
           "Program Files\\Blizzard", "Games\\Blizzard", "Blizzard Games", "Battle.net")


def orte_wow():
    """Moegliche Installationsorte: Registry und Battle.net-App zuerst, dann die ueblichen Ordner auf jedem festen Laufwerk:
    [(Pfad, Herkunft)]. Alles nur lesend, ohne Netz."""
    orte = _registry_orte() + _battlenet_orte()
    for lw in _laufwerke():
        for teil in UEBLICH:
            orte.append((lw / teil / "World of Warcraft" if teil else lw / "World of Warcraft", "gefunden am üblichen Installationsort"))
    return orte


def _ist_client(p):
    return (p / "WTF").is_dir() or (p / "Wow.exe").is_file()


def normiere_wow(eingabe):
    """Ein vom Nutzer angegebener Ordner (eingefuegt oder gewaehlt) als Ordner _forever_, oder None, wenn dort kein Spiel liegt.
    Nimmt auch den Ordner World of Warcraft, die Wow.exe selbst oder einen Ordner darunter (etwa _forever_\\Interface)."""
    t = str(eingabe or "").strip().strip('"').strip()
    if not t:
        return None
    p = Path(os.path.expandvars(t))
    if p.suffix.lower() == ".exe":
        p = p.parent
    kandidaten = [p / UNTERORDNER] + [q for q in (p,) + tuple(p.parents) if q.name.lower() == UNTERORDNER] + [p]
    for k in kandidaten:
        try:
            if _ist_client(k):
                return str(k)
        except OSError:
            continue
    return None


def finde_wow(orte=None):
    """Der Ordner _forever_ (mit WTF oder Wow.exe). orte: [(Pfad, Herkunft)], ohne Angabe orte_wow(). Gibt einen Vorschlagswert zurueck."""
    gesehen = set()
    for basis, herkunft in (orte_wow() if orte is None else orte):
        basis = Path(basis)
        for p in ((basis,) if basis.name.lower() == UNTERORDNER else (basis / UNTERORDNER,)):
            schluessel = str(p).lower()
            if schluessel in gesehen:
                continue
            gesehen.add(schluessel)
            try:
                if _ist_client(p):
                    return _w(str(p), herkunft)
            except OSError:
                continue
    return _unbekannt("kein Ordner %s an den üblichen Orten" % UNTERORDNER)


# ---------------------------------------------------------------------------
# Account
# ---------------------------------------------------------------------------

def _juengste(ordner, muster="*.lua"):
    try:
        return max((f.stat().st_mtime for f in ordner.glob(muster) if f.is_file()), default=None)
    except OSError:
        return None


def finde_account(wow):
    """Account-Ordner unter WTF\\Account. Bei mehreren: der mit der juengsten RobsHandel.lua, sonst die juengsten SavedVariables.
    Gibt (Vorschlagswert, alle Namen) zurueck."""
    wurzel = Path(wow) / "WTF" / "Account"
    try:
        kandidaten = [d for d in wurzel.iterdir() if d.is_dir() and d.name.lower() != "savedvariables" and (d / "SavedVariables").is_dir()]
    except OSError:
        return _unbekannt("kein Ordner WTF\\Account"), []
    namen = sorted(d.name for d in kandidaten)
    if not kandidaten:
        return _unbekannt("kein Account-Ordner mit SavedVariables (einmal einloggen)"), namen
    if len(kandidaten) == 1:
        return _w(kandidaten[0].name, GEFUNDEN + "WTF\\Account (einziger Account-Ordner)"), namen
    mit_addon = [(t, d.name) for d in kandidaten for t in (_juengste(d / "SavedVariables", "RobsHandel.lua"),) if t]
    if mit_addon:
        return _w(max(mit_addon)[1], GEFUNDEN + "WTF\\Account (%d Ordner; der mit der jüngsten RobsHandel.lua)" % len(kandidaten)), namen
    alle = [(t, d.name) for d in kandidaten for t in (_juengste(d / "SavedVariables"),) if t]
    if alle:
        return _w(max(alle)[1], GEFUNDEN + "WTF\\Account (%d Ordner; der mit den jüngsten SavedVariables)" % len(kandidaten)), namen
    return _unbekannt("%d Account-Ordner ohne SavedVariables: %s" % (len(kandidaten), ", ".join(namen))), namen


# ---------------------------------------------------------------------------
# Dateien lesen (alles nur lesend; jede Quelle ist freiwillig)
# ---------------------------------------------------------------------------

def lies_config_wtf(wow):
    """SET-Zeilen aus WTF\\Config.wtf: portal (EU, US ...) und textLocale (enUS, deDE ...)."""
    aus = {}
    for z in (_text(Path(wow) / "WTF" / "Config.wtf") or "").splitlines():
        m = re.match(r'\s*SET\s+(\w+)\s+"([^"]*)"', z)
        if m and m.group(1) in ("portal", "textLocale"):
            aus[m.group(1)] = m.group(2)
    return aus


def lies_preisdatei(wow):
    """Marktnamen aus der Preisdatei der TSM-App (AppData.lua): realms (Tag AUCTIONDB_NON_COMMODITY_DATA), regionen (AUCTIONDB_REGION_*)."""
    text = _text(Path(wow) / "Interface" / "AddOns" / "TradeSkillMaster_AppHelper" / "AppData.lua") or ""
    realms, regionen = [], []
    for tag, markt in re.findall(r'LoadData\("(\w+)","([^"]+)"', text):
        if tag == "AUCTIONDB_NON_COMMODITY_DATA" and markt not in realms:
            realms.append(markt)
        elif tag.startswith("AUCTIONDB_REGION_") and markt not in regionen:
            regionen.append(markt)
    return {"realms": realms, "regionen": regionen}


def lies_tsm(sv):
    """Aus TradeSkillMaster.lua: Realms (r@<Realm>@internalData@) und Charaktere mit Fraktion und Realm (s@<Name> - <Fraktion> - <Realm>@)."""
    text = _text(Path(sv) / "TradeSkillMaster.lua") or ""
    realms = sorted(set(re.findall(r'"r@([^@"]+)@internalData@', text)))
    chars = sorted(set(re.findall(r'"s@([^@"]+?) - ([^@"-]+) - ([^@"]+)@internalData@', text)))
    return {"realms": realms, "charaktere": [{"name": n, "fraktion": f, "realm": r} for n, f, r in chars]}


def _globale(pfad, name):
    from .sammler import lua_tabelle
    try:
        daten = Path(pfad).read_bytes()
    except OSError:
        return None
    try:
        return lua_tabelle.lies_datei_bytes(daten).get(name)
    except (lua_tabelle.LuaFehler, RecursionError, ValueError):
        return None


def lies_syndicator(sv):
    """Charaktere aus Syndicator.lua (SYNDICATOR_DATA.Characters, Schluessel "Name-Realm") mit Realm und Fraktion."""
    daten = _globale(Path(sv) / "Syndicator.lua", "SYNDICATOR_DATA")
    chars = daten.get("Characters") if isinstance(daten, dict) else None
    aus = []
    for schluessel, c in sorted((chars or {}).items(), key=lambda kv: str(kv[0])):
        d = c.get("details") if isinstance(c, dict) and isinstance(c.get("details"), dict) else {}
        name = d.get("character") if isinstance(d.get("character"), str) else str(schluessel).rsplit("-", 1)[0]
        realm = d.get("realmNormalized") or d.get("realm") or (str(schluessel).rsplit("-", 1)[1] if "-" in str(schluessel) else None)
        aus.append({"name": name, "realm": realm if isinstance(realm, str) else None,
                    "fraktion": d.get("faction") if isinstance(d.get("faction"), str) else None})
    return {"charaktere": aus}


def lies_robshandel_db(sv):
    """RobsHandelDB aus <sv>\\RobsHandel.lua (dict) oder None. Die Datei kann gross sein; vorschlag() liest sie deshalb nur einmal."""
    return _globale(Path(sv) / "RobsHandel.lua", "RobsHandelDB")


def lies_robshandel(sv, db=None):
    """Charaktere aus RobsHandel.lua (RobsHandelDB.bestand und .berufe); Fraktion aus bestand[Name].ident.f, Realm aus .realm (bei Forever leer).
    Dazu je Charakter die Berufe mit Rezepten (RobsHandelDB.berufe[Name][Beruf].rezepte), nur als Hinweis fuer [herstellung] berufe.
    db: schon gelesene RobsHandelDB (sonst wird die Datei gelesen)."""
    if db is None:
        db = lies_robshandel_db(sv)
    if not isinstance(db, dict):
        return {"charaktere": [], "berufe": {}}
    berufe = {}
    for name, je in (db.get("berufe") or {}).items() if isinstance(db.get("berufe"), dict) else ():
        if isinstance(name, str) and name.strip() and isinstance(je, dict):
            mit = sorted(b for b, d in je.items() if isinstance(b, str) and isinstance(d, dict) and d.get("rezepte"))
            if mit:
                berufe[name.strip()] = mit
    aus = {}
    for name, c in (db.get("bestand") or {}).items() if isinstance(db.get("bestand"), dict) else ():
        if not isinstance(name, str) or not name.strip() or not isinstance(c, dict):
            continue
        ident = c.get("ident") if isinstance(c.get("ident"), dict) else {}
        realm = c.get("realm") if isinstance(c.get("realm"), str) and c.get("realm").strip() else None
        aus[name.strip()] = {"name": name.strip(), "realm": realm, "fraktion": ident.get("f") if isinstance(ident.get("f"), str) else None}
    for name in (db.get("berufe") or {}) if isinstance(db.get("berufe"), dict) else ():
        if isinstance(name, str) and name.strip() and name.strip() not in aus:
            aus[name.strip()] = {"name": name.strip(), "realm": None, "fraktion": None}
    return {"charaktere": [aus[n] for n in sorted(aus)], "berufe": berufe}


def lies_charakterordner(account_ordner):
    """Charakterordner WTF\\Account\\<Account>\\<Realm>\\<Name>. Bei Forever heisst der Realm-Ordner nur nach einer Nummer; Namen
    mit Nachnamen stehen mit Bindestrich ("Rob-Stein"). Ein Bindestrich kommt in Namen nicht vor, er steht also fuer ein Leerzeichen."""
    aus = []
    try:
        for r in sorted(Path(account_ordner).iterdir()):
            if not r.is_dir() or r.name.lower() == "savedvariables":
                continue
            for c in sorted(r.iterdir()):
                if c.is_dir() and ((c / "SavedVariables").is_dir() or (c / "AddOns.txt").is_file()):
                    aus.append({"name": c.name.replace("-", " "), "realm": None, "fraktion": None})
    except OSError:
        pass
    return {"charaktere": aus}


# ---------------------------------------------------------------------------
# Vorschlag
# ---------------------------------------------------------------------------

def _haeufigste(werte):
    werte = [w for w in werte if w]
    if not werte:
        return None, False
    zahl = {w: werte.count(w) for w in werte}
    best = max(zahl.values())
    oben = sorted(w for w, n in zahl.items() if n == best)
    return oben[0], len(zahl) == 1


def vorschlag(orte=None, wow=None, account=None):
    """Ermittelt alle Werte, soweit moeglich. orte: Installationsorte fuer die Suche (Tests); wow/account: schon bekannt (zum
    Beispiel aus einer Antwort des Nutzers). Liest nur."""
    v = {}
    v["pfade.wow"] = _w(str(wow), "angegeben") if wow else finde_wow(orte)
    w = v["pfade.wow"]["wert"]
    if account:
        v["pfade.account"], v["accounts"] = _w(account, "angegeben"), _w([account], "angegeben")
    elif w:
        v["pfade.account"], namen = finde_account(w)
        v["accounts"] = _w(namen, GEFUNDEN + "WTF\\Account" if namen else UNBEKANNT)
    else:
        v["pfade.account"], v["accounts"] = _unbekannt("erst den Spielordner angeben"), _w([], UNBEKANNT)
    a = v["pfade.account"]["wert"]
    sv = Path(w) / "WTF" / "Account" / a / "SavedVariables" if w and a else None

    cfg = lies_config_wtf(w) if w else {}
    preis = lies_preisdatei(w) if w else {"realms": [], "regionen": []}
    tsm = lies_tsm(sv) if sv else {"realms": [], "charaktere": []}
    syn = lies_syndicator(sv) if sv else {"charaktere": []}
    rh_db = lies_robshandel_db(sv) if sv else None
    rh = lies_robshandel(sv, rh_db) if sv else {"charaktere": [], "berufe": {}}
    ordner = lies_charakterordner(sv.parent) if sv else {"charaktere": []}

    # Charaktere: Vereinigung aller Quellen, erste Quelle mit Realm/Fraktion gewinnt
    chars, quellen = {}, []
    for quelle, d in (("RobsHandel.lua", rh), ("Syndicator.lua", syn), ("TradeSkillMaster.lua", tsm), ("Charakterordner", ordner)):
        if d["charaktere"]:
            quellen.append(quelle)
        for c in d["charaktere"]:
            z = chars.setdefault(c["name"], {"name": c["name"], "realm": None, "fraktion": None, "quellen": []})
            z["realm"] = z["realm"] or c.get("realm")
            z["fraktion"] = z["fraktion"] or c.get("fraktion")
            z["quellen"].append(quelle)
    v["charaktere"] = _w([chars[n] for n in sorted(chars)], GEFUNDEN + ", ".join(quellen)) if chars else _w([], UNBEKANNT + " (noch kein Charakter eingeloggt?)")

    # Realm (wie TSM und Syndicator ihn nennen)
    if len(tsm["realms"]) == 1:
        v["markt.tsm_realm"] = _w(tsm["realms"][0], GEFUNDEN + "TradeSkillMaster.lua")
    else:
        r, eindeutig = _haeufigste([c["realm"] for c in chars.values()])
        if r and (eindeutig or not tsm["realms"]):
            v["markt.tsm_realm"] = _w(r, GEFUNDEN + "den SavedVariables der Charaktere (%s)" % ", ".join(q for q in quellen if q != "Charakterordner"))
        elif tsm["realms"]:
            v["markt.tsm_realm"] = _unbekannt("mehrere Realms in TradeSkillMaster.lua: %s" % ", ".join(tsm["realms"]))
        else:
            v["markt.tsm_realm"] = _unbekannt("Forever nennt im Spiel keinen Realm; ohne TSM oder Syndicator nicht lesbar")
    realm = v["markt.tsm_realm"]["wert"]

    # Fraktion: die der Charaktere dieses Realms
    f, eindeutig = _haeufigste([c["fraktion"] for c in chars.values() if not realm or c["realm"] in (None, realm)])
    v["fraktion"] = _w(f, GEFUNDEN + "den SavedVariables der Charaktere" + ("" if eindeutig else " (gemischt; die häufigste)")) if f else _unbekannt()
    fraktion = v["fraktion"]["wert"]

    # Markt und Region in der Preisdatei der TSM-App
    erwartet = "%s-%s" % (realm, fraktion) if realm and fraktion else None
    if erwartet and erwartet in preis["realms"]:
        v["markt.realm"] = _w(erwartet, GEFUNDEN + "AppData.lua (TSM-App)")
    elif len(preis["realms"]) == 1 and not erwartet:
        v["markt.realm"] = _w(preis["realms"][0], GEFUNDEN + "AppData.lua (TSM-App)")
    elif erwartet:
        v["markt.realm"] = _w(erwartet, ABGELEITET + "Realm und Fraktion (so benennt die TSM-App den Markt)")
    else:
        v["markt.realm"] = _unbekannt(("AppData.lua nennt mehrere: %s" % ", ".join(preis["realms"])) if preis["realms"] else None)
    portal = (cfg.get("portal") or "").strip()
    if len(preis["regionen"]) == 1:
        v["markt.region"] = _w(preis["regionen"][0], GEFUNDEN + "AppData.lua (TSM-App)")
    elif portal:
        v["markt.region"] = _w("Forever-%s" % portal.upper(), ABGELEITET + "WTF\\Config.wtf (portal %s)" % portal)
    else:
        v["markt.region"] = _unbekannt()

    # Markt beim Anbieter
    if portal:
        v["quellen.region"] = _w(portal.lower(), GEFUNDEN + "WTF\\Config.wtf (portal)")
    elif v["markt.region"]["wert"] and "-" in v["markt.region"]["wert"]:
        v["quellen.region"] = _w(v["markt.region"]["wert"].rsplit("-", 1)[1].lower(), ABGELEITET + "der Region der TSM-App")
    else:
        v["quellen.region"] = _unbekannt()
    haus = BEKANNTE_HAEUSER.get((v["quellen.region"]["wert"], realm, fraktion))
    if haus:
        herkunft = ABGELEITET + "Region, Realm und Fraktion (bekannte Zuordnung: %s)" % haus[3]
        v["quellen.ruleset"], v["quellen.haus"] = _w(haus[0], herkunft), _w(haus[1], herkunft)
        v["markt_schluessel"] = _w(haus[2], herkunft)
    else:
        grund = "kein bekanntes Haus für %s/%s/%s" % (v["quellen.region"]["wert"] or "?", realm or "?", fraktion or "?")
        v["quellen.ruleset"] = _w(2, VORGABE + " (bei Forever haben alle bekannten Häuser Ruleset 2)")
        v["quellen.haus"] = _unbekannt(grund)
        v["markt_schluessel"] = _unbekannt(grund)

    v["sprache"] = _w(cfg["textLocale"], GEFUNDEN + "WTF\\Config.wtf (textLocale)") if cfg.get("textLocale") else _w("enUS", VORGABE)
    v["investition.charakter"] = _w("", VORGABE + ": leer = der reichste Charakter kauft ein")
    # Neue Schluessel: leer heisst jeweils "das Programm leitet es selbst ab". Die gefundenen Berufe stehen nur als Hinweis dabei.
    gesehen = sorted({b for je in rh["berufe"].values() for b in je})
    v["herstellung.berufe"] = _w([], VORGABE + ": leer = die Herstellungsberufe deiner Charaktere" + (
        " (gefunden in RobsHandel.lua: %s)" % ", ".join(gesehen) if gesehen else ""))
    v["quellen.anker_items"] = _w([], VORGABE + ": leer = dieselben wie [sammler] anker_items")
    v["versorgung.vorlage"] = _w("", VORGABE + ": leer = abgeleitet aus der Klasse des Hauptcharakters")
    # IN3: Antworten der Begruessung im Spiel (nur als Vorbelegung; eine vorhandene einstellungen.toml gewinnt immer)
    spiel = begruessung.vorschlag(db=rh_db) if isinstance(rh_db, dict) else None
    if spiel:                                  # nur mit Antworten (sonst bleibt der Vorschlag wie vor IN3)
        v["spiel"] = _w(spiel, spiel["herkunft"])
    return v


def spiel_antworten(v):
    """Die Antworten der Begruessung im Spiel aus einem Vorschlag (handel\\begruessung.vorschlag) oder None."""
    s = (v or {}).get("spiel") or {}
    return s.get("wert") if isinstance(s.get("wert"), dict) else None


def reserve_vorbelegung(v):
    """Die eiserne Reserve aus dem Spiel als Kupfer oder None (nicht beantwortet)."""
    s = spiel_antworten(v)
    return s.get("reserve_kupfer") if s else None


def pruefe_beim_anbieter(v, con=None):
    """Prueft die Hausnummer gegen die Haeuserliste des Marktanbieters (ein lesender Abruf ueber die Netzschranke). Ist keine Nummer
    bekannt, aber genau ein Haus der Region mit der Fraktion im Namen, wird es vorgeschlagen. Gibt einen Satz zurueck."""
    from . import netz
    from .sammler import oeffentlich
    region, fraktion = v["quellen.region"]["wert"], v["fraktion"]["wert"]
    try:
        haeuser = netz.hole({"schalter": {"oeffentliche_quellen": True}}, con, oeffentlich.ANBIETER, "houses")
    except Exception as e:                      # Netzfehler, Sperre: der Vorschlag bleibt, wie er ist
        return "Die Häuserliste des Anbieters ließ sich nicht holen (%s)." % e
    echt = [h for h in haeuser if isinstance(h, dict) and h.get("house_type") == "real" and h.get("region") == region]
    passend = [h for h in echt if fraktion and fraktion.lower() in str(h.get("name", "")).lower()]
    if v["quellen.haus"]["wert"] is not None:
        treffer = [h for h in echt if h.get("ruleset_id") == v["quellen.ruleset"]["wert"] and h.get("house_id") == v["quellen.haus"]["wert"]]
        if len(treffer) == 1 and _passt(treffer[0], fraktion):
            for k in ("quellen.ruleset", "quellen.haus", "markt_schluessel"):
                v[k]["herkunft"] += "; beim Anbieter geprüft"
            v["markt_schluessel"]["wert"] = treffer[0].get("house_key")
            return "Das Haus %s-%s-%s steht beim Anbieter als „%s“ (Schlüssel %s)." % (
                region, v["quellen.ruleset"]["wert"], v["quellen.haus"]["wert"], treffer[0].get("name"), treffer[0].get("house_key"))
        v["quellen.haus"] = _unbekannt("das vorgeschlagene Haus passt nicht zur Häuserliste des Anbieters")
        return "Das vorgeschlagene Haus passt nicht zur Häuserliste des Anbieters; bitte die Hausnummer angeben."
    if len(passend) == 1:
        h = passend[0]
        herkunft = GEFUNDEN + "der Häuserliste des Anbieters (einziges %s-Haus der Region)" % fraktion
        v["quellen.ruleset"], v["quellen.haus"], v["markt_schluessel"] = _w(h["ruleset_id"], herkunft), _w(h["house_id"], herkunft), _w(h["house_key"], herkunft)
        return "Beim Anbieter gibt es genau ein Haus dieser Fraktion: %s-%s-%s." % (region, h["ruleset_id"], h["house_id"])
    if passend:
        v["quellen.haus"] = _unbekannt("beim Anbieter passen %s" % ", ".join("%s-%s-%s" % (region, h.get("ruleset_id"), h.get("house_id")) for h in passend))
    return "Beim Anbieter passen %d Häuser; welches deins ist, steht dort nicht. Bitte die Hausnummer angeben." % len(passend)


def _passt(h, fraktion):
    return not fraktion or fraktion.lower() in str(h.get("name", "")).lower()


# ---------------------------------------------------------------------------
# Datei bauen, vergleichen, anzeigen
# ---------------------------------------------------------------------------

def _toml_wert(w):
    if isinstance(w, bool):
        return "true" if w else "false"
    if isinstance(w, int):
        return str(w)
    if isinstance(w, (list, tuple)):
        return "[%s]" % ", ".join(_toml_wert(x) for x in w)
    w = str(w)
    if "'" not in w and "\n" not in w:
        return "'%s'" % w                      # Literal: Backslashes in Windows-Pfaden bleiben, wie sie sind
    return '"%s"' % w.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _leer(v, a, n):
    return v.get("%s.%s" % (a, n), {}).get("wert") in (None, "")


def fehlende(v, auch_schalter2=False):
    """Pflichtwerte ohne Wert. Die Werte nur fuer Schalter 2 (NUR_SCHALTER2) zaehlen nur mit auch_schalter2."""
    return [(a, n, frage) for a, n, frage in PFLICHT if _leer(v, a, n) and (auch_schalter2 or (a, n) not in NUR_SCHALTER2)]


def baue_text(v, vorlage=None, jetzt=None, wie=None):
    """Der Text der neuen einstellungen.toml: die Vorlage einstellungen.beispiel.toml, die Pflichtwerte eingesetzt, je Wert die
    Herkunft als Kommentar. Loest KonfigFehler aus, wenn ein Pflichtwert fehlt oder das Ergebnis nicht gueltig ist."""
    if fehlende(v):
        raise konfigm.KonfigFehler("Es fehlen noch: %s" % ", ".join("[%s] %s" % (a, n) for a, n, _ in fehlende(v)))
    text = Path(vorlage or VORLAGE).read_text(encoding="utf8").lstrip("\ufeff")
    if "setzt dieser Befehl ein." in text.split("\n[pfade]")[0]:        # der Kopf der Vorlage richtet sich an Leser der Vorlage
        text = "# Einstellungen des Handelsassistenten.\n" + text.split("setzt dieser Befehl ein.\n", 1)[1]
    werte = {(a, n): v["%s.%s" % (a, n)] for a, n, _ in PFLICHT if not ((a, n) in NUR_SCHALTER2 and _leer(v, a, n))}
    zusatz = {(a, n): v["%s.%s" % (a, n)] for a, n in ZUSATZ if "%s.%s" % (a, n) in v}
    abschnitt, aus, ersetzt = None, [], set()
    for z in text.splitlines():
        m = re.match(r"\[(\w+)\]\s*$", z)
        if m:
            abschnitt = m.group(1)
        m = re.match(r"(\w+)\s*=", z)
        if m and (abschnitt, m.group(1)) in (werte.keys() | zusatz.keys()) and (abschnitt, m.group(1)) not in ersetzt:
            e = werte.get((abschnitt, m.group(1))) or zusatz[(abschnitt, m.group(1))]
            z = "%s = %s      # %s" % (m.group(1), _toml_wert(e["wert"]), e["herkunft"])
            ersetzt.add((abschnitt, m.group(1)))
        aus.append(z)
    if ersetzt != set(werte) | set(zusatz):
        raise konfigm.KonfigFehler("Die Vorlage %s hat keine Zeile für %s" % (Path(vorlage or VORLAGE).name,
                                   ", ".join("[%s] %s" % x for x in sorted(set(werte) | set(zusatz) - ersetzt))))
    datum = datetime.date.fromtimestamp(jetzt).isoformat() if jetzt else datetime.date.today().isoformat()
    wie = wie or konfigm.befehl("einrichten")
    kopf = ["# Angelegt mit %s am %s. Hinter jedem gefundenen Wert steht, woher er kommt." % (wie, datum),
            "# Alles lässt sich hier von Hand ändern; der Sammler liest die Datei bei jeder Änderung neu.", ""]
    text = "\n".join(kopf + aus) + "\n"
    konfigm.aus_text(text)                     # dieselbe Pruefung wie beim Start
    return text


def setze_reserve(text, kupfer):
    """Setzt die eiserne Reserve (RESERVE) im Text einer einstellungen.toml: ersetzt die Zeile, wenn es sie im Abschnitt gibt,
    sonst steht sie gleich unter der Abschnittszeile (fehlt der Abschnitt, kommt er ans Ende). Prueft das Ergebnis wie beim Start."""
    from . import geld
    abschnitt, name = RESERVE
    if isinstance(kupfer, bool) or not isinstance(kupfer, int) or not 0 <= kupfer <= geld.BIS:
        raise konfigm.KonfigFehler("Die eiserne Reserve muss zwischen 0 und 1.000.000 Gold liegen")
    neu = "%s = %d      # eiserne Reserve (%s), gefragt bei der Einrichtung; 0 = keine" % (name, kupfer, geld.text(kupfer, "genau") if kupfer else "keine")
    zeilen, aktuell, kopf = text.splitlines(), None, None
    for i, z in enumerate(zeilen):
        m = re.match(r"\[(\w+)\]\s*(#.*)?$", z)
        if m:
            aktuell = m.group(1)
            if aktuell == abschnitt and kopf is None:
                kopf = i
            continue
        if aktuell == abschnitt and re.match(r"%s\s*=" % name, z):
            zeilen[i] = neu
            break
    else:
        if kopf is None:
            zeilen += ["", "[%s]" % abschnitt, neu]
        else:
            zeilen.insert(kopf + 1, neu)
    text = "\n".join(zeilen) + "\n"
    konfigm.aus_text(text)
    return text


def reserve_aus(eingabe):
    """Die Eingabe "eiserne Reserve in Gold" als Kupfer. Leer = 0. Eine Zahl ohne Einheit ist Gold (geld.lies). ValueError mit einem Satz."""
    from . import geld
    k = geld.lies(eingabe, "Eiserne Reserve")
    return 0 if k is None else k


def waehle(v, realm=None, fraktion=None, region=None):
    """Uebernimmt die Auswahl des Nutzers (Realm, Fraktion, Region) in den Vorschlag und leitet Markt und Haus neu ab. Leere
    Angaben aendern nichts. Gibt v zurueck."""
    if realm and realm != v.get("markt.tsm_realm", {}).get("wert"):
        v["markt.tsm_realm"] = _w(realm, "angegeben")
    if fraktion and fraktion != v.get("fraktion", {}).get("wert"):
        v["fraktion"] = _w(fraktion, "angegeben")
    if region and region.lower() != (v.get("quellen.region", {}).get("wert") or ""):
        v["quellen.region"] = _w(region.lower(), "angegeben")
        v["markt.region"] = _w("Forever-%s" % region.upper(), "abgeleitet aus der angegebenen Region")
    realm, fraktion, reg = v["markt.tsm_realm"]["wert"], v["fraktion"]["wert"], v["quellen.region"]["wert"]
    erwartet = "%s-%s" % (realm, fraktion) if realm and fraktion else None
    if erwartet and v.get("markt.realm", {}).get("wert") != erwartet:
        v["markt.realm"] = _w(erwartet, ABGELEITET + "Realm und Fraktion (so benennt die TSM-App den Markt)")
    haus = BEKANNTE_HAEUSER.get((reg, realm, fraktion))
    if haus and v.get("quellen.haus", {}).get("wert") != haus[1]:
        herkunft = ABGELEITET + "Region, Realm und Fraktion (bekannte Zuordnung: %s)" % haus[3]
        v["quellen.ruleset"], v["quellen.haus"], v["markt_schluessel"] = _w(haus[0], herkunft), _w(haus[1], herkunft), _w(haus[2], herkunft)
    elif not haus and erwartet and reg:
        v["quellen.haus"] = _unbekannt("kein bekanntes Haus für %s/%s/%s" % (reg, realm, fraktion))
        v["markt_schluessel"] = _unbekannt()
    return v


def schreibe(v, pfad, reserve_kupfer=0, vorlage=None, wie="der Einrichtung im Programmfenster", daten_ordner=None):
    """Schreibt die neue einstellungen.toml (nie ueber eine vorhandene: FileExistsError) und gibt die Konfig zurueck.
    KonfigFehler, wenn etwas fehlt; SchreibSperre ausserhalb des Projekts."""
    from . import schranke
    text = setze_reserve(baue_text(v, vorlage, wie=wie), reserve_kupfer)
    k = konfigm.aus_text(text, pfad, daten_ordner)
    with schranke.oeffne(pfad, "x", encoding="utf8", newline="\n") as f:      # "x": nie ueberschreiben
        f.write(text)
    return k


def addon_lage(wow):
    """Ist das GROB-Addon im Spielordner? dict(da, version, ordner_da, daten_da, addons_da). Nur lesend.
    da: der Addon-Ordner hat eine TOC; ordner_da: der Ordner (oder eine Datei dieses Namens) existiert; addons_da: Interface\\AddOns gibt es."""
    from . import addon_installation, schranke
    addons = Path(wow) / "Interface" / "AddOns"
    ordner, daten = addons / schranke.ADDON_NAME, addons / schranke.DATENORDNER_NAME
    return dict(da=(ordner / "RobsHandel.toc").is_file(), version=addon_installation.toc_version(ordner),
                ordner_da=ordner.exists(), daten_da=(daten / addon_installation.DATEN_TOC).is_file(), addons_da=addons.is_dir())


def unterschiede(v, k):
    """Pflichtwerte, in denen die vorhandene Datei vom Vorschlag abweicht: [(Abschnitt, Name, in der Datei, Vorschlag)]."""
    aus = []
    for a, n, _ in PFLICHT:
        neu = v.get("%s.%s" % (a, n), {}).get("wert")
        alt = k[a].get(n)
        if neu is None:
            continue
        if a == "pfade" and n == "wow":
            gleich = os.path.normcase(os.path.normpath(str(alt))) == os.path.normcase(os.path.normpath(str(neu)))
        else:
            gleich = alt == neu
        if not gleich:
            aus.append((a, n, alt, neu))
    return aus


NAMEN = {"pfade.wow": "Spielordner", "pfade.account": "Account-Ordner", "markt.tsm_realm": "Realm", "fraktion": "Fraktion",
         "markt.realm": "Markt (TSM)", "markt.region": "Region (TSM)", "quellen.region": "Region beim Anbieter",
         "quellen.ruleset": "Ruleset beim Anbieter", "quellen.haus": "Haus beim Anbieter", "markt_schluessel": "Schlüssel beim Anbieter",
         "sprache": "Sprache des Spiels", "investition.charakter": "Einkaufender Charakter", "herstellung.berufe": "Berufe für Herstellung",
         "versorgung.vorlage": "Vorlage für den Vorrat", "quellen.anker_items": "Ankeritems beim Anbieter"}


def zeige(v):
    """Der Vorschlag als Zeilen in einfachem Deutsch."""
    z = ["Das habe ich gefunden:"]
    for k, name in NAMEN.items():
        e = v.get(k)
        if e is None:
            continue
        wert = "–" if e["wert"] in (None, "", []) else (", ".join(map(str, e["wert"])) if isinstance(e["wert"], list) else str(e["wert"]))
        z.append("  %-26s %-48s %s" % (name, wert, e["herkunft"]))
    if len(v.get("accounts", {}).get("wert") or []) > 1:
        z.append("  %-26s %s" % ("Weitere Account-Ordner", ", ".join(n for n in v["accounts"]["wert"] if n != v["pfade.account"]["wert"])))
    chars = v.get("charaktere", {}).get("wert") or []
    if chars:
        z.append("  Charaktere (%d, %s):" % (len(chars), v["charaktere"]["herkunft"]))
        for c in chars:
            z.append("    %-24s %-10s %s" % (c["name"], c.get("fraktion") or "", c.get("realm") or ""))
    else:
        z.append("  Charaktere: keine gefunden. Sie kommen von selbst dazu, sobald das Addon im Spiel geladen war.")
    if v.get("sprache", {}).get("wert") not in (None, "enUS", "enGB"):
        z.append("  Hinweis: Das Spiel läuft auf %s. Die Itemnamen in den Katalogen und Listen sind englisch; Namen, die du selbst "
                 "einträgst, bitte englisch schreiben." % v["sprache"]["wert"])
    return z


# ---------------------------------------------------------------------------
# Befehl
# ---------------------------------------------------------------------------

def befehl(args, pfad=None, eingabe=input, ausgabe=print, orte=None, vorlage=None, con=None):
    """python -m handel einrichten [--zeige] [--ja] [--netz]. Gibt den Rueckgabewert des Befehls zurueck.
    --zeige nur anzeigen, nichts fragen, nichts schreiben; --ja nichts fragen (fehlt dann etwas, wird nichts geschrieben);
    --netz die Hausnummer gegen die Haeuserliste des Anbieters pruefen (ein lesender Abruf)."""
    pfad = Path(pfad or konfigm.EINSTELLUNGEN)
    nur_zeigen, ohne_fragen, mit_netz = "--zeige" in args, "--ja" in args, "--netz" in args
    unbekannt = [a for a in args if a not in ("--zeige", "--ja", "--netz", "--probe")]
    if unbekannt:
        ausgabe("Unbekannt: %s. Aufruf: %s" % (" ".join(unbekannt), konfigm.befehl("einrichten [--zeige] [--ja] [--netz] [--probe]")))
        return 1
    if "--probe" in args:
        # Die Einrichtungsseite des ersten Starts zum Ausprobieren: eigenes Fenster, schreibt nur in daten\einrichtung_probe.
        from . import programmfenster
        return programmfenster.befehl_einrichtung([], probe=True)
    v = vorschlag(orte)
    if mit_netz:
        ausgabe(pruefe_beim_anbieter(v, con))
    for zeile in zeige(v):
        ausgabe(zeile)
    ausgabe("")
    if pfad.exists():
        try:
            k = konfigm.lade(pfad)
        except (OSError, konfigm.KonfigFehler) as e:
            ausgabe("Es gibt schon eine %s, sie ist aber nicht lesbar (%s). Ich ändere nichts." % (pfad.name, e))
            return 1
        diff = unterschiede(v, k)
        if not diff:
            ausgabe("Es gibt schon eine %s; sie passt zu dem, was ich gefunden habe. Ich ändere nichts." % pfad.name)
        else:
            ausgabe("Es gibt schon eine %s. Ich ändere nichts; diese Werte weichen ab:" % pfad.name)
            for a, n, alt, neu in diff:
                ausgabe("  [%s] %s: in der Datei %s, gefunden %s" % (a, n, _toml_wert(alt), _toml_wert(neu)))
        for name, datei, spiel in begruessung.abweichungen(spiel_antworten(v), k):
            ausgabe("Hinweis: %s im Spiel %s, in der Datei %s. Es gilt die Datei." % (name, spiel, datei))
        return 0
    if nur_zeigen:
        offen = fehlende(v)
        ausgabe("Nur angezeigt, nichts geschrieben." + (" Offen: %s." % ", ".join("[%s] %s" % (a, n) for a, n, _ in offen) if offen else ""))
        return 0
    if not ohne_fragen:
        v = _frage_nach(v, eingabe, ausgabe, orte)
    offen = fehlende(v)
    if offen:
        ausgabe("Es fehlen noch Angaben, darum habe ich nichts geschrieben:")
        for a, n, frage in offen:
            ausgabe("  [%s] %s: %s" % (a, n, frage))
        ausgabe("Bitte %s ohne --ja aufrufen und die Fragen beantworten." % konfigm.befehl("einrichten"))
        return 1
    try:
        text = baue_text(v, vorlage)
        reserve = reserve_vorbelegung(v)
        if reserve is not None:                    # IN3: die Antwort aus dem Spiel, nur in die neue Datei
            text = setze_reserve(text, reserve)
        from . import schranke
        with schranke.oeffne(pfad, "x", encoding="utf8", newline="\n") as f:      # "x": nie ueberschreiben, auch nicht bei einem Wettlauf
            f.write(text)
    except FileExistsError:
        ausgabe("Inzwischen gibt es eine %s; ich ändere nichts." % pfad.name)
        return 1
    except (OSError, ValueError) as e:            # KonfigFehler, SchreibSperre (ausserhalb des Projekts)
        ausgabe("Die Einstellungen ließen sich nicht schreiben: %s" % e)
        return 1
    ausgabe("Geschrieben: %s" % pfad)
    if reserve is not None:
        from . import geld
        ausgabe("Eiserne Reserve aus der Begrüßung im Spiel übernommen: %s." % (geld.text(reserve, "genau") if reserve else "keine (0)"))
    if fehlende(v, auch_schalter2=True):
        ausgabe("Weiter: %s Die öffentliche Marktquelle ist ausgeschaltet. Zum Einschalten in dieser Datei zuerst "
                "unter [quellen] %s eintragen, dann [schalter] oeffentliche_quellen = true."
                % (weiter_text(), " und ".join(n for a, n, _ in fehlende(v, auch_schalter2=True))))
    else:
        ausgabe("Weiter: %s Die öffentliche Marktquelle ist ausgeschaltet; einschalten mit "
                "[schalter] oeffentliche_quellen = true in dieser Datei." % weiter_text())
    return 0


def weiter_text():
    """Wie GROB nach dem Anlegen der einstellungen.toml startet, je nach Installationsart (konfig.installiert)."""
    return "GROB im Startmenü öffnen." if konfigm.installiert() else "Start.cmd doppelklicken."


def _frage_nach(v, eingabe, ausgabe, orte):
    """Fragt nur, was fehlt. Aendert sich der Spielordner oder Account, wird der Rest neu gesucht."""
    for a, n, frage in PFLICHT:
        k = "%s.%s" % (a, n)
        if v[k]["wert"] not in (None, ""):
            continue
        while True:
            nur2 = (a, n) in NUR_SCHALTER2
            antwort = (eingabe("%s%s: " % (frage, " – nur für die öffentliche Marktquelle, leer lassen geht" if nur2 else "")) or "").strip().strip('"')
            if not antwort:
                ausgabe("  Ohne Angabe bleibt das offen." + (" Die öffentliche Marktquelle bleibt dann aus." if nur2 else ""))
                break
            if k in ("quellen.ruleset", "quellen.haus"):
                if not antwort.isdigit():
                    ausgabe("  Bitte eine Zahl.")
                    continue
                antwort = int(antwort)
            if k == "pfade.wow" and not _ist_client(Path(antwort)):
                if _ist_client(Path(antwort) / UNTERORDNER):
                    antwort = str(Path(antwort) / UNTERORDNER)
                else:
                    ausgabe("  Dort finde ich weder WTF noch Wow.exe. Bitte den Ordner %s angeben." % UNTERORDNER)
                    continue
            if k in ("pfade.wow", "pfade.account"):
                neu = vorschlag(orte, wow=antwort if k == "pfade.wow" else v["pfade.wow"]["wert"], account=antwort if k == "pfade.account" else None)
                neu[k] = _w(antwort, "angegeben")
                for kk, e in neu.items():
                    if v.get(kk, {}).get("herkunft") != "angegeben":
                        v[kk] = e
            else:
                v[k] = _w(antwort, "angegeben")
            break
    return v
