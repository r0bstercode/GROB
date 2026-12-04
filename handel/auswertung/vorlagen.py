"""Vorlagen und Profile (Profile-Listen-Plan P1). Vorlage -> Profil -> Listen.

  Vorlage   steht in vorlagen.toml (neben einstellungen.toml, sonst die mitgelieferte im Projektordner): Klasse, Rolle, Buff-Plaetze,
            Katalog (eine Datei im Aufbau von versorgung.toml oder Items direkt in der Vorlage) und Aktivitaeten. Klassen und Plaetze
            stehen nur in den Daten; der Code kennt keine Klasse.
  Profil    Tabelle profil: die eigene Kopie einer Vorlage fuer einen Charakter oder den Account, mit Hauptaktivitaet, Einheiten je
            Woche, Reserve (Mindestbestand in Wochen), Budget und Alternativgruppe. Der uebernommene Katalog steht im Profil
            (vorlage_stand, vorlage_fassung). Aendert sich die Vorlage, rechnet das Profil mit dem alten Stand weiter und meldet
            "Vorlage geändert – übernehmen?"; uebernimm() holt die neue Fassung.
  Liste     Zu jedem Profil gehoert eine Vorratsliste (liste.art 'vorrat', profil_id). Ihre Zeilen tragen nur Abweichungen von
            den gerechneten Mengen (min, ziel, max) oder einen Grabstein; die Mengen selbst rechnet versorgung aus dem Profil.

Welche Vorlage den Vorrat bestimmt, steht in einstellungen.toml unter [versorgung] vorlage (Kennung oder Name). Leer: die Vorlage des
aeltesten Profils in der Datenbank, sonst die zur Klasse des Hauptcharakters (wahl). Ohne Profil rechnet versorgung direkt aus dieser
Vorlage; passt keine, gibt es keinen Vorrat (versorgung.OHNE_VORLAGE).
"""

import copy
import hashlib
import json
import sqlite3
import tomllib
from pathlib import Path

from .. import rechenlauf

DATEI = "vorlagen.toml"
MITGELIEFERT = Path(__file__).resolve().parents[2] / DATEI
HINWEIS_GEAENDERT = "Vorlage geändert – übernehmen?"


def pfad(konfig):
    """vorlagen.toml neben einstellungen.toml; gibt es dort keine, gilt die mitgelieferte im Projektordner."""
    p = Path(konfig.pfad).parent / DATEI
    return p if p.exists() else MITGELIEFERT


@rechenlauf.gemerkt(kopie=True)
def lade(konfig):
    """Alle Vorlagen: dict(vorlagen=[...], fehler=[...]); nie eine Ausnahme. Je Vorlage kennung, name, klasse, rolle, spezialisierung
    (nur Anzeige, oder None), geprueft, plaetze (Liste oder None = jeder Platz; bei Paketen ohne plaetze gelten die der Pakete),
    pakete (Liste von Paket-Kennungen aus verbrauchsgueter.toml oder None), katalog (Dateiname oder None) und roh (die Tabelle aus der Datei).
    In einem Rechenlauf (rechenlauf.einmal) wird die Datei nur einmal gelesen; jeder Aufrufer bekommt eine eigene Kopie."""
    aus = dict(vorlagen=[], fehler=[])
    p = pfad(konfig)
    try:
        text = p.read_text(encoding="utf8")
        roh = tomllib.loads(text[1:] if text.startswith("﻿") else text)
    except FileNotFoundError:
        return aus
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        aus["fehler"].append("vorlagen.toml ist nicht lesbar: %s" % e)
        return aus
    gesehen = set()
    for i, v in enumerate(roh.get("vorlage") or [], 1):
        k = v.get("kennung") if isinstance(v, dict) else None
        if not isinstance(k, str) or not k.strip() or " " in k or k in gesehen:
            aus["fehler"].append("Vorlage %d: kennung fehlt, ist doppelt oder enthält Leerzeichen; die Vorlage fällt weg." % i)
            continue
        gesehen.add(k)
        plaetze = v.get("plaetze")
        if plaetze is not None and not (isinstance(plaetze, list) and all(isinstance(x, str) for x in plaetze)):
            aus["fehler"].append("Vorlage %s: plaetze muss eine Liste von Texten sein; jeder Platz gilt." % k)
            plaetze = None
        pakete = v.get("pakete")
        if pakete is not None and not (isinstance(pakete, list) and all(isinstance(x, str) and x.strip() for x in pakete)):
            aus["fehler"].append("Vorlage %s: pakete muss eine Liste von Paket-Kennungen sein; die Pakete fallen weg." % k)
            pakete = None
        spez = v.get("spezialisierung")
        aus["vorlagen"].append(dict(kennung=k, name=str(v.get("name") or k), klasse=v.get("klasse") or None, rolle=v.get("rolle") or None,
                                    spezialisierung=spez.strip() or None if isinstance(spez, str) else None,
                                    geprueft=v.get("geprueft") is True, plaetze=plaetze if plaetze else None,
                                    pakete=[x.strip() for x in pakete] if pakete else None,
                                    katalog=v.get("katalog") if isinstance(v.get("katalog"), str) else None, roh=v))
    return aus


def finde(konfig, kennung):
    return next((v for v in lade(konfig)["vorlagen"] if v["kennung"] == kennung), None)


def _gesucht(konfig, text):
    """Eine Vorlage nach Kennung, sonst nach Namen (ohne Gross-/Kleinschreibung), oder None."""
    alle = lade(konfig)["vorlagen"]
    t = text.strip().lower()
    return next((v for v in alle if v["kennung"].lower() == t), None) or next((v for v in alle if v["name"].strip().lower() == t), None)


def hauptcharakter(con, konfig):
    """Der Hauptcharakter fuer die Wahl der Vorlage: [investition] charakter (Name oder Name-Realm), sonst der Charakter mit den
    meisten Bestandszeilen in der geltenden Aufnahme. Gibt dict(schluessel, name, klasse, festgelegt) zurueck oder None."""
    try:
        chars = [dict(schluessel=z[0], name=z[1], klasse=z[2] or None) for z in
                 con.execute("SELECT schluessel, name, COALESCE(NULLIF(hand_klasse, ''), klasse) FROM charakter ORDER BY schluessel")]
    except sqlite3.OperationalError:
        return None
    if not chars:
        return None
    wunsch = str(konfig.werte.get("investition", {}).get("charakter") or "").strip().lower()
    if wunsch:
        c = next((c for c in chars if c["name"].lower() == wunsch or c["schluessel"].lower() == wunsch), None) or \
            next((c for c in chars if c["schluessel"].lower().startswith(wunsch)), None)
        if c is not None:
            return dict(c, festgelegt=True)
    menge = {}
    try:
        from . import bestandswahl
        menge = {z[0]: z[1] for z in con.execute("SELECT a.charakter, COUNT(*) FROM bestand b JOIN bestand_aufnahme a ON a.id=b.aufnahme_id "
                                                 "WHERE a.id IN " + bestandswahl.id_liste(con) + " GROUP BY a.charakter")}
    except sqlite3.OperationalError:
        pass
    c = max(chars, key=lambda c: (menge.get(c["schluessel"], 0), -chars.index(c)))
    return dict(c, festgelegt=False)


def zur_klasse(konfig, klasse):
    """Die Vorlage fuer eine Klasse (Kennung des Spiels, aus der Tabelle charakter): unter allen Vorlagen dieser Klasse die erste
    gepruefte, sonst die erste in vorlagen.toml. None, wenn keine passt."""
    if not klasse:
        return None
    passend = [v for v in lade(konfig)["vorlagen"] if isinstance(v["klasse"], str) and v["klasse"].strip().upper() == str(klasse).strip().upper()]
    return next((v for v in passend if v["geprueft"]), None) or (passend[0] if passend else None)


def wahl(konfig, con=None):
    """Welche Vorlage den Vorrat bestimmt und warum. Gibt dict(vorlage, art, profil, charakter, text) zurueck:

      einstellung  [versorgung] vorlage ist gesetzt (Kennung oder Name aus vorlagen.toml): diese Vorlage, ob es sie gibt oder nicht.
      profil       leer, aber die Datenbank hat schon ein aktives Profil auf einer gepruefen Vorlage: das aelteste gilt (die Datenbank
                   geht der Vorgabe vor).
      klasse       leer und kein solches Profil: die Vorlage zur Klasse des Hauptcharakters (hauptcharakter, zur_klasse). Sie kann
                   ungeprueft sein; dann schlaegt der Einkaufszettel nichts zum Kaufen vor (vorratskauf.zettel, Schluessel ungeprueft).
      None         nichts passt: kein Vorrat (vorlage None).
    Ohne con gibt es nur die Einstellung."""
    gesetzt = str(konfig["versorgung"].get("vorlage", "") or "").strip()
    if gesetzt:
        v = _gesucht(konfig, gesetzt)
        return dict(vorlage=v, art="einstellung", profil=None, charakter=None,
                    text=("Vorlage %s aus den Einstellungen." % v["name"]) if v else
                    "Die Vorlage „%s“ aus einstellungen.toml ([versorgung] vorlage) gibt es in vorlagen.toml nicht." % gesetzt)
    if con is None:
        return dict(vorlage=None, art=None, profil=None, charakter=None, text=None)
    # Nur Profile auf einer gepruefen Vorlage: ein Profil auf einer ungeprueften bleibt eine Liste mit "pruefen" (empfehlungen._ungeprueft).
    for p in profile(con):
        v = finde(konfig, p["vorlage"])
        if v is not None and v["geprueft"]:
            return dict(vorlage=v, art="profil", profil=p, charakter=None, text="Vorlage %s aus dem Profil %s." % (v["name"], p["name"]))
    c = hauptcharakter(con, konfig)
    v = zur_klasse(konfig, c["klasse"]) if c else None
    if v is not None:
        return dict(vorlage=v, art="klasse", profil=None, charakter=c, text="Vorlage %s, passend zur Klasse von %s." % (v["name"], c["name"]))
    return dict(vorlage=None, art=None, profil=None, charakter=c, text=None)


def standard(konfig, con=None):
    """Die Vorlage des Vorrats (wahl): [versorgung] vorlage, sonst (nur mit con) die des aeltesten Profils oder die zur Klasse des
    Hauptcharakters. None: kein Vorrat."""
    return wahl(konfig, con)["vorlage"]


def katalog(konfig, vorlage):
    """Der gepruefte Katalog einer Vorlage im Aufbau von versorgung.lade: dict(allgemein, profile, items, fehler, plaetze).
    Eine Vorlage mit pakete wird aufgeklappt (pakete.aufklappen); ohne plaetze gelten die Plaetze der Pakete in ihrer Reihenfolge."""
    from . import versorgung
    if vorlage is None:
        return versorgung.lade(konfig)          # die Vorlage aus den Einstellungen, sonst ein leerer Katalog
    pakete_ = vorlage.get("pakete")
    if vorlage["katalog"]:
        kat = versorgung.lade(konfig, vorlage)
        if pakete_:
            kat["fehler"].append("Vorlage %s: pakete gelten nur ohne katalog-Datei; sie fallen weg." % vorlage["kennung"])
        return kat
    roh = dict(allgemein=vorlage["roh"].get("allgemein", {}), profil=vorlage["roh"].get("aktivitaet", []), item=vorlage["roh"].get("item", []))
    datei = "vorlagen.toml (Vorlage %s)" % vorlage["kennung"]
    if not pakete_:
        return versorgung.pruefe(roh, vorlage["plaetze"], datei, vorlage, gemeinsam=versorgung.gemeinsam_fuer(konfig, roh))
    # Pakete (CA2): jede Alternative wird ein Item-Eintrag mit aus_katalog, wahl_gruppe und wahl_rang (pakete.aufklappen).
    from . import pakete
    geladen = pakete.lade(konfig)
    auf = pakete.aufklappen(vorlage, geladen)
    plaetze = vorlage["plaetze"]
    if not plaetze:
        plaetze = list(auf["plaetze"])
        for it in auf["items"]:
            if isinstance(it.get("platz"), str) and it["platz"].strip() and it["platz"] not in plaetze:
                plaetze.append(it["platz"])
    roh["item"] = auf["items"]
    kat = versorgung.pruefe(roh, plaetze or None, datei, vorlage, gemeinsam=geladen["gemeinsam"] or versorgung.gemeinsam_fuer(konfig, roh))
    kat["fehler"] = [fe for fe in geladen["fehler"] if fe not in kat["fehler"]] + auf["fehler"] + kat["fehler"]
    return kat


def fassung(kat):
    """SHA-256 eines Katalogs (ohne Fehlertexte): Kennzeichen der Vorlagenfassung."""
    rein = {k: kat.get(k) for k in ("allgemein", "profile", "items", "plaetze")}
    return hashlib.sha256(json.dumps(rein, sort_keys=True, ensure_ascii=False, default=str).encode("utf8")).hexdigest()


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def profile(con, nur_aktive=True):
    """Alle Profile als dicts, aelteste zuerst. Ohne Tabelle (alte Datenbank): []."""
    try:
        sql = "SELECT * FROM profil WHERE geloescht IS NULL" + (" AND aktiv=1" if nur_aktive else "") + " ORDER BY id"
        return [dict(z) for z in con.execute(sql)]
    except sqlite3.OperationalError:
        return []


def profil(con, profil_id):
    try:
        z = con.execute("SELECT * FROM profil WHERE id=?", (profil_id,)).fetchone()
    except sqlite3.OperationalError:
        return None
    return dict(z) if z else None


def standard_profil(con, konfig):
    """Das Profil des Vorrats, oder None (dann rechnet versorgung direkt aus der Vorlage, ohne Vorlage gar nicht). Mit gesetzter
    [versorgung] vorlage das erste aktive Profil auf ihr; ohne das aelteste aktive Profil (die Datenbank gilt)."""
    w = wahl(konfig, con)
    if w["art"] == "profil":
        return w["profil"]
    v = w["vorlage"]
    if v is None or w["art"] != "einstellung":
        return None                     # abgeleitet aus der Klasse: Profile darauf sind ungeprueft und bleiben Listen mit "pruefen"
    return next((p for p in profile(con) if p["vorlage"] == v["kennung"]), None)


def wende_an(kat, p):
    """Der Katalog mit den Werten des Profils: Hauptaktivitaet, ihre Einheiten je Woche, Reserve in Wochen. Gibt eine Kopie zurueck."""
    kat = copy.deepcopy(kat)
    if p is None:
        return kat
    profile_ = kat.get("profile") or []
    if p.get("aktivitaet") and any(a["kennung"] == p["aktivitaet"] for a in profile_):
        for a in profile_:
            a["haupt"] = a["kennung"] == p["aktivitaet"]
            if a["haupt"] and p.get("einheiten_je_woche") is not None:
                a["einheiten_je_woche"] = p["einheiten_je_woche"]
    if p.get("reserve_wochen") is not None:
        g = kat["allgemein"]
        if 0 < p["reserve_wochen"] <= g["ziel_wochen"]:
            g["mindest_wochen"] = p["reserve_wochen"]
        else:
            kat.setdefault("fehler", []).append("Profil %s: Reserve %s Wochen muss größer 0 und höchstens die Zielwochen (%s) sein; es gilt die Vorlage."
                                                % (p["name"], p["reserve_wochen"], g["ziel_wochen"]))
    return kat


def profil_katalog(con, konfig, p):
    """Katalog eines Profils: der uebernommene Stand, mit den Werten des Profils. Gibt (katalog, hinweis) zurueck; hinweis ist
    HINWEIS_GEAENDERT, wenn die Vorlage heute anders aussieht, sonst None. Fehlt der Stand (Profil ohne Uebernahme), gilt die Vorlage.
    Unterscheiden sich Stand und Vorlage nur in Erklaertexten (TEXTFELDER), gilt die heutige Vorlage ohne Hinweis."""
    v = finde(konfig, p["vorlage"])
    aktuell = katalog(konfig, v) if v is not None else None
    hinweis = None
    if p.get("vorlage_stand"):
        kat = json.loads(p["vorlage_stand"])
        kat.setdefault("fehler", [])
        if aktuell is None:
            hinweis = "Die Vorlage %s gibt es nicht mehr; das Profil rechnet mit dem übernommenen Stand." % p["vorlage"]
        elif fassung(aktuell) != p.get("vorlage_fassung"):
            if _ohne_texte(kat) == _ohne_texte(aktuell):
                kat = copy.deepcopy(aktuell)        # nur Erklaertexte (quelle) geaendert: die neuen Texte gelten ohne "übernehmen"
            else:
                hinweis = HINWEIS_GEAENDERT
    else:
        kat = aktuell or dict(allgemein={}, profile=[], items=[], fehler=["Die Vorlage %s gibt es nicht." % p["vorlage"]], plaetze=None)
    kat = wende_an(kat, p)
    if hinweis:
        kat["fehler"] = list(kat.get("fehler") or []) + ["Profil %s: %s" % (p["name"], hinweis)]
    return kat, hinweis


TEXTFELDER = ("quelle",)       # reine Erklaertexte eines Items: aendern keine Menge und keine Wirkung


def _ohne_texte(kat):
    """Der Katalog ohne die Erklaertexte der Items (TEXTFELDER), als vergleichbarer JSON-Text."""
    rein = {k: kat.get(k) for k in ("allgemein", "profile", "items", "plaetze")}
    rein["items"] = [{k: w for k, w in it.items() if k not in TEXTFELDER} if isinstance(it, dict) else it for it in rein["items"] or []]
    return json.dumps(rein, sort_keys=True, ensure_ascii=False, default=str)


def _stand_text(kat):
    rein = {k: kat.get(k) for k in ("allgemein", "profile", "items", "plaetze")}
    return json.dumps(rein, sort_keys=True, ensure_ascii=False, default=str)


def lege_profil_an(con, konfig, vorlage, jetzt, name=None, besitzer="account", aktivitaet=None, einheiten_je_woche=None, reserve_wochen=None,
                   budget_kupfer=None, gruppe=None, herkunft=None, festhalten=True, temp_id=None, _ohne_transaktion=False):
    """Legt ein Profil aus einer Vorlage an, dazu seine Vorratsliste mit einer Zeile je Katalogitem. Gibt die Profilnummer zurueck.
    festhalten=False: das Profil speichert keinen Stand und rechnet immer mit der heutigen Vorlage (so die Uebernahme des
    bisherigen Katalogs: versorgung.toml wirkt weiter sofort, bis die Seite "übernehmen" anbietet, P3).
    temp_id: vorlaeufige Id aus dem Spiel fuer die Vorratsliste (Aenderung neues_profil, Austauschformat). _ohne_transaktion: der
    Aufrufer haelt die Transaktion (Abgleich der Addon-Aenderungen)."""
    from . import listen, versorgung
    v = finde(konfig, vorlage)
    if v is None:
        raise ValueError("Diese Vorlage gibt es nicht: %s" % vorlage)
    kat = katalog(konfig, v)
    if aktivitaet is None:
        haupt = versorgung.haupt_aktivitaet(kat["profile"])
        aktivitaet = haupt["kennung"] if haupt else None
    if _ohne_transaktion:
        return _lege_an(con, v, kat, jetzt, name, besitzer, aktivitaet, einheiten_je_woche, reserve_wochen, budget_kupfer, gruppe, herkunft,
                        festhalten, temp_id)
    with con:
        return _lege_an(con, v, kat, jetzt, name, besitzer, aktivitaet, einheiten_je_woche, reserve_wochen, budget_kupfer, gruppe, herkunft,
                        festhalten, temp_id)


def _lege_an(con, v, kat, jetzt, name, besitzer, aktivitaet, einheiten_je_woche, reserve_wochen, budget_kupfer, gruppe, herkunft, festhalten, temp_id):
    from . import listen
    cur = con.execute("INSERT INTO profil (name, besitzer, vorlage, vorlage_fassung, vorlage_stand, aktivitaet, einheiten_je_woche, reserve_wochen, "
                      "budget_kupfer, gruppe, aktiv, angelegt, geaendert) VALUES (?,?,?,?,?,?,?,?,?,?,1,?,?)",
                      (name or v["name"], besitzer or "account", v["kennung"], fassung(kat) if festhalten else None,
                       _stand_text(kat) if festhalten else None, aktivitaet, einheiten_je_woche,
                       reserve_wochen, budget_kupfer, gruppe, jetzt, jetzt))
    pid = cur.lastrowid
    lid = listen.lege_liste_an(con, "vorrat", "Vorrat: %s" % (name or v["name"]), jetzt, besitzer=besitzer or "account", zweck="versorgung",
                               profil_id=pid, quelle="profil", herkunft=herkunft or "profil:%d" % pid, temp_id=temp_id, _ohne_transaktion=True)
    _zeilen_sicher(con, lid, kat, jetzt)
    return pid


def _zeilen_sicher(con, liste_id, kat, jetzt):
    """Eine Vorratszeile je Katalogitem mit bekanntem Schluessel (ohne Mengen: die rechnet das Profil). Vorhandene und
    geloeschte Zeilen bleiben, wie sie sind."""
    from . import listen, versorgung
    schl = versorgung._schluessel(con, kat)
    da = {z[0] for z in con.execute("SELECT item FROM liste_zeile WHERE liste_id=?", (liste_id,))}
    for e in kat["items"]:
        s = schl.get(e["name"], (None, None))[0]
        if s and s not in da:
            da.add(s)
            listen._neue_zeile(con, liste_id, s, jetzt, dict(herkunft="profil"))


def uebernimm(con, konfig, profil_id, jetzt):
    """Uebernimmt die heutige Fassung der Vorlage in das Profil und ergaenzt fehlende Vorratszeilen. Gibt True zurueck, wenn sich
    etwas geaendert hat."""
    p = profil(con, profil_id)
    v = finde(konfig, p["vorlage"]) if p else None
    if v is None:
        raise ValueError("Profil oder Vorlage gibt es nicht")
    kat = katalog(konfig, v)
    neu = fassung(kat)
    with con:
        if neu == p.get("vorlage_fassung"):
            return False
        con.execute("UPDATE profil SET vorlage_fassung=?, vorlage_stand=?, geaendert=? WHERE id=?", (neu, _stand_text(kat), jetzt, profil_id))
        z = con.execute("SELECT id FROM liste WHERE profil_id=? AND geloescht IS NULL ORDER BY id LIMIT 1", (profil_id,)).fetchone()
        if z:
            _zeilen_sicher(con, z[0], kat, jetzt)
    return True


def _toml_text(s):
    return json.dumps(str(s), ensure_ascii=False)          # ein JSON-Text ist ein gueltiger TOML-Grundtext


def speichere_eigene(konfig, name, items, klasse=None, rolle=None, allgemein=None, aktivitaeten=None):
    """Haengt eine eigene Vorlage an vorlagen.toml neben einstellungen.toml an (gibt es dort keine, zuerst eine Kopie der
    mitgelieferten). items: [dict(name, id, mindest, ziel, hoechst, herkunft)] mit festen Mengen, alle auf dem Platz "Eigen".
    Die Datei wird vorher als Ganzes geprueft; ist sie danach nicht lesbar, bleibt sie unveraendert. Gibt die Kennung zurueck."""
    import re
    from .. import schranke
    name = " ".join(str(name or "").split())[:60]
    if not name:
        raise ValueError("Die Vorlage braucht einen Namen")
    if not items:
        raise ValueError("Die Vorlage braucht mindestens eine Zeile")
    vorhanden = {v["kennung"] for v in lade(konfig)["vorlagen"]}
    grund = "eigen-" + (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "vorlage")
    kennung, n = grund, 2
    while kennung in vorhanden:
        kennung, n = "%s-%d" % (grund, n), n + 1
    t = ["", "# Eigene Vorlage, im Fenster gespeichert. Feste Mengen, keine Wirkungen.", "[[vorlage]]", "kennung = %s" % _toml_text(kennung),
         "name = %s" % _toml_text(name)]
    if klasse:
        t.append("klasse = %s" % _toml_text(klasse))
    if rolle:
        t.append("rolle = %s" % _toml_text(rolle))
    t += ["geprueft = true", 'plaetze = ["Eigen"]', "", "[vorlage.allgemein]"]
    for k, w in (allgemein or dict(stunden_je_abend=3, tode_je_abend=0, mindest_wochen=1, ziel_wochen=2, hoechst_wochen=4)).items():
        t.append("%s = %s" % (k, w))
    for a in aktivitaeten or [dict(kennung="raid", name="Raid", rang=1, einheit="Abend", einheiten_je_woche=0)]:
        t += ["", "[[vorlage.aktivitaet]]", "kennung = %s" % _toml_text(a["kennung"]), "name = %s" % _toml_text(a["name"]), "rang = %d" % int(a["rang"]),
              "einheit = %s" % _toml_text(a["einheit"]), "einheiten_je_woche = %s" % a["einheiten_je_woche"]]
    namen = set()
    for it in items:
        if it["name"].lower() in namen:
            continue
        namen.add(it["name"].lower())
        t += ["", "[[vorlage.item]]", "name = %s" % _toml_text(it["name"])]
        if it.get("id"):
            t.append("id = %d" % int(it["id"]))
        t += ['platz = "Eigen"', "herkunft = %s" % _toml_text(it.get("herkunft") or "ah")]
        for f in ("mindest", "ziel", "hoechst"):
            t.append("%s = %d" % (f, int(it[f])))
    ziel = schranke.erlaubt(Path(konfig.pfad).parent / DATEI)
    alt = ziel.read_text(encoding="utf8") if ziel.exists() else MITGELIEFERT.read_text(encoding="utf8")
    neu = alt.rstrip("\n") + "\n" + "\n".join(t) + "\n"
    tomllib.loads(neu[1:] if neu.startswith("﻿") else neu)          # wirft, wenn die Datei danach nicht lesbar waere
    schranke.schreibe_bytes(ziel, neu.encode("utf8"))
    return kennung


def raidcharakter(con, konfig=None):
    """Der Charakter aus dem Profil, dessen Hauptaktivitaet in Abenden zaehlt (der Raid): Name ohne Realm, oder None."""
    for p in profile(con):
        if p["besitzer"] in (None, "", "account"):
            continue
        if konfig is not None:
            kat, _ = profil_katalog(con, konfig, p)
            haupt = next((a for a in kat.get("profile") or () if a.get("haupt")), None)
            if haupt is None or haupt.get("einheit") != "Abend":
                continue
        return p["besitzer"].split("-", 1)[0]
    return None
