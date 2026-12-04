"""Versorgung, Stufe V2: Buff-Katalog, Profile, Mindest-, Ziel- und Hoechstbestand (Raidvorbereitung-Plan, Abschnitte 7 und 9).

Der Katalog steht in der Vorlage (vorlagen.toml) oder in einer Datei wie versorgung.toml neben einstellungen.toml und wird von Hand gepflegt. Hier wird nur gelesen und gerechnet:

  je Woche     Summe ueber die Profile: Verbrauch je Einheit (Abend, Run, Stunde) x Einheiten je Woche.
  Grenzen      Mindest-, Ziel- und Hoechstbestand = je Woche x mindest_wochen, ziel_wochen, hoechst_wochen (aufgerundet),
               ausser sie stehen ausdruecklich im Katalog.
  Raid         Fehlt ein Verbrauch fuer den Raid und hat das Item eine Wirkdauer, gilt je Abend: Stunden x 60 / Dauer
               (aufgerundet), dazu die erwarteten Tode, wenn der Buff den Tod nicht sicher uebersteht.
  Rang         Profile mit kleinerem Rang bekommen den Bestand zuerst. Das Farmprofil greift so nie in den Raid-Mindestbestand.
  Bestand      alle Charaktere laut Bestandsaufnahme (eigene Erfassung oder Syndicator, bestandswahl), Tasche, Bank und Post, fuer Katalogitems auch gebundene Stapel.
  Reserviert   je Item der Mindestbestand, soweit er im Lager liegt; diese Stueck gehen in keine Verkaufs- oder
               Verarbeitungsliste (lager.raid_bedarf).

  Kosten (V3)  je Abend = Raidverbrauch je Abend x Preis eines Stueck; je Stunde = je Abend / stunden_je_abend; je Woche ueber alle
               Profile. Je Ausschlussgruppe die Alternativen mit ihren Kosten je Raidstunde (aufgerundet 60 / Dauer Stueck x Preis).

Ausschlussgruppen ("diese Buffs stapeln nicht") sind Vermutungen, bis die Buff-Beweise (buffbeweis) ein Paar gesehen haben.
Kaufempfehlungen (V4) stehen in vorratskauf.
Fehler im Katalog loesen keine Ausnahme aus; sie stehen als Saetze in der Liste fehler.

Profile (P1, vorlagen): Die Buff-Plaetze kommen aus der Vorlage (vorlagen.toml), nicht aus dem Code. Welche Vorlage den Vorrat bestimmt,
waehlt vorlagen.wahl ([versorgung] vorlage, sonst das aelteste Profil, sonst die Klasse des Hauptcharakters; passt nichts, kein Vorrat).
Gibt es ein aktives Profil auf dieser Vorlage, rechnet alles mit dessen uebernommenem Katalog, seiner Hauptaktivitaet, seinen Einheiten je Woche und seiner
Reserve; der Bestand zaehlt dann nur, was fuer den Besitzer erreichbar ist (bestand_erreichbar). Die "Raid"-Regel gilt der
Hauptaktivitaet (die des Profils, sonst die erste in Abenden), nicht einer festen Kennung.
"""

import math
import tomllib

from .. import rechenlauf
from . import bestandswahl, lager

EINHEITEN = ("Abend", "Run", "Stunde")
AUTO = object()                   # Profil: das Standardprofil aus der Datenbank, sonst keins
NACH_TOD = ("bleibt", "verloren", "unbekannt")
IM_RAID = ("ja", "nein", "unbekannt")
HERKUNFT = ("ah", "haendler", "herstellen", "farmen", "quest")
BELEG = ("gemessen", "nachgelesen", "vermutet")
ZUSTAENDE = ("fehlt", "unter Mindest", "unter Ziel", "gedeckt", "über Höchst", "kein Bedarf")
# Vorgaben, wenn ein Katalog [allgemein] nicht ganz fuellt. Keine Tode: wer stirbt, traegt tode_je_abend in die Vorlage ein.
ALLGEMEIN = dict(stunden_je_abend=3, tode_je_abend=0, mindest_wochen=1, ziel_wochen=2, hoechst_wochen=4)
# Anzeige der Wirkungen: Schluessel im Katalog -> Name auf der Seite. Unbekannte Schluessel erscheinen, wie sie dastehen;
# der Schluessel text steht als freier Text da ({text = "Feuerschaden bei Treffern"}).
WIRKUNG = dict(hp="HP", ruestung="Rüstung", staerke="Stärke", ausdauer="Ausdauer", beweglichkeit="Beweglichkeit", angriffskraft="Angriffskraft",
               krit_prozent="% Krit", hp5="HP je 5 s", mana5="Mana je 5 s", heilung="HP geheilt", absorbiert="Schaden absorbiert",
               alle_widerstaende="alle Widerstände", schattenwiderstand="Schattenwiderstand", waffenschaden="Waffenschaden", wut="Wut",
               zaubermacht="Zaubermacht", intelligenz="Intelligenz", mana="Mana")
FELDER = {"name", "id", "platz", "wirkung", "dauer_min", "ausschluss", "cooldown", "nach_tod", "im_raid", "herkunft", "gebunden", "beleg", "quelle",
          "verbrauch", "mindest", "ziel", "hoechst", "geprueft", "aus_katalog"}
# Felder aus dem gemeinsamen Katalog (verbrauchsgueter.toml, CA1). Sie stehen nur im Eintrag, wenn sie gesetzt sind, damit die
# Fassung (vorlagen.fassung) alter Kataloge gleich bleibt.
SCHULEN = ("physisch", "arkan", "feuer", "frost", "natur", "schatten", "heilig", "heilung")
WAFFEN = ("Haupthand", "Nebenhand", "Fernkampf", "Waffe")
# Klassen nur als Schreibweise geprueft (GROSSBUCHSTABEN wie im Spiel); der Code kennt keine Klasse (test_listen).
KATALOG_FELDER = {"schule", "wirkt_nur_in", "waffe", "nur_klasse", "selbst_gemacht_von", "stufe"}
# Wahl unter Alternativen (Pakete, CA2): Gruppe "<paket>/<platz>" und Rang (0 = staerkste Wahl); nur im Eintrag, wenn gesetzt.
WAHL_FELDER = {"wahl_gruppe", "wahl_rang"}
FELDER |= KATALOG_FELDER | WAHL_FELDER
GEMEINSAM = "verbrauchsgueter.toml"
# Ohne Vorlage (vorlagen.wahl findet keine): kein Vorrat. Diesen Satz zeigen die Seiten statt der Tabelle.
OHNE_VORLAGE = "Noch kein Vorrat eingerichtet. Lege auf der Seite Listen ein Profil für deinen Charakter an und wähle eine Vorlage."


def pfad(konfig, datei="versorgung.toml"):
    return konfig.pfad.parent / datei


def _zahl(w, ganz=False):
    if isinstance(w, bool) or not isinstance(w, (int, float)) or w < 0:
        return False
    return not ganz or isinstance(w, int)


def lade(konfig, vorlage=None):
    """Liest und prueft den Katalog einer Vorlage aus seiner Datei (ohne Angabe: die Vorlage aus [versorgung] vorlage; ist keine
    gesetzt, ein leerer Katalog, siehe leer). Gibt dict(allgemein, profile[], items[], fehler[], plaetze) zurueck; nie eine Ausnahme.
    plaetze kommen aus der Vorlage.

    Ein fehlerhaftes Profil oder Item faellt weg, ein fehlerhaftes Feld bekommt seinen Standardwert. Jede Abweichung steht in fehler.
    """
    from . import vorlagen
    if vorlage is None:
        vorlage = vorlagen.standard(konfig)
        if vorlage is None:
            return leer(konfig)
    datei = vorlage.get("katalog") or "versorgung.toml"
    plaetze = vorlage.get("plaetze")
    aus = dict(allgemein=dict(ALLGEMEIN), profile=[], items=[], fehler=[], plaetze=list(plaetze or []))
    f = aus["fehler"]
    p = pfad(konfig, datei)
    try:
        text = p.read_text(encoding="utf8")
        if text.startswith("﻿"):
            text = text[1:]
        roh = tomllib.loads(text)
    except FileNotFoundError:
        f.append("Die Datei %s fehlt (erwartet in %s). Ohne sie gibt es keinen Katalog und keine Reservierung." % (datei, p.parent))
        return aus
    except UnicodeDecodeError:
        f.append("%s ist nicht in UTF-8 gespeichert." % datei)
        return aus
    except tomllib.TOMLDecodeError as e:
        f.append("%s ist nicht lesbar: %s" % (datei, e))
        return aus
    except OSError as e:
        f.append("%s lässt sich nicht öffnen: %s" % (datei, e))
        return aus
    return pruefe(roh, plaetze, datei, vorlage, gemeinsam=gemeinsam_fuer(konfig, roh))


def leer(konfig, con=None):
    """Der Katalog, wenn keine Vorlage den Vorrat bestimmt: keine Items, kein Vorrat. Ist [versorgung] vorlage gesetzt, aber unbekannt,
    steht das in fehler; sonst steht in ohne_vorlage der Satz fuer die Seiten (OHNE_VORLAGE)."""
    from . import vorlagen
    w = vorlagen.wahl(konfig, con)
    aus = dict(allgemein=dict(ALLGEMEIN), profile=[], items=[], fehler=[], plaetze=[], ohne_vorlage=OHNE_VORLAGE)
    if w["art"] == "einstellung" and w["vorlage"] is None:
        aus["fehler"].append(w["text"])
    return aus


def gemeinsam_fuer(konfig, roh):
    """Der gemeinsame Katalog (verbrauchsgueter.lade), aber nur, wenn ein Item in roh aus_katalog = true setzt; sonst None."""
    items = roh.get("item", []) if isinstance(roh, dict) else []
    if isinstance(items, list) and any(isinstance(it, dict) and it.get("aus_katalog") is True for it in items):
        from . import verbrauchsgueter
        return verbrauchsgueter.lade(konfig)
    return None


def _erbe(it, gemeinsam, f):
    """Ein Item mit aus_katalog = true: fehlende Felder aus dem gemeinsamen Katalog (nach id, sonst nach Name). Eigene Felder gewinnen."""
    if it.get("aus_katalog") is not True:
        return it
    name = it.get("name") if isinstance(it.get("name"), str) else None
    if gemeinsam is None:
        f.append("%s: aus_katalog ist gesetzt, aber der gemeinsame Katalog fehlt." % (name or it.get("id")))
        return it
    for fe in gemeinsam["fehler"]:
        if fe not in f:
            f.append(fe)
    quelle = None
    if _zahl(it.get("id"), True):
        quelle = gemeinsam["roh_nach_id"].get(it["id"])
    if quelle is None and name:
        quelle = gemeinsam["roh_nach_name"].get(name.strip().lower())
    if quelle is None:
        f.append("%s: steht nicht im gemeinsamen Katalog %s; es gelten nur die eigenen Felder." % (name or it.get("id"), GEMEINSAM))
        return it
    neu = {k: v for k, v in quelle.items()}
    neu.update(it)
    return neu


def _liste_klassen(w):
    return isinstance(w, list) and bool(w) and all(isinstance(k, str) and k.isascii() and k.isalpha() and k.isupper() for k in w)


def pruefe(roh, plaetze, datei="versorgung.toml", vorlage=None, gemeinsam=None):
    """Prueft einen gelesenen Katalog (Tabelle mit allgemein, profil[], item[]). plaetze: die Buff-Plaetze der Vorlage in ihrer
    Reihenfolge; None = jeder Platz gilt (Reihenfolge des ersten Auftretens). gemeinsam: der gemeinsame Katalog fuer Items mit
    aus_katalog = true (verbrauchsgueter.lade). Gibt dasselbe dict wie lade zurueck."""
    aus = dict(allgemein=dict(ALLGEMEIN), profile=[], items=[], fehler=[], plaetze=list(plaetze or []))
    f = aus["fehler"]
    a = roh.get("allgemein", {})
    if not isinstance(a, dict):
        f.append("[allgemein] muss ein Abschnitt sein; es gelten die Standardwerte.")
        a = {}
    for name, standard in ALLGEMEIN.items():
        w = a.get(name, standard)
        if not _zahl(w) or (name.endswith("_wochen") and w <= 0) or w > 1000:
            f.append("[allgemein] %s muss eine Zahl ab 0 sein (Wochen größer 0); es gilt %s." % (name, standard))
            w = standard
        aus["allgemein"][name] = w
    g = aus["allgemein"]
    if not g["mindest_wochen"] <= g["ziel_wochen"] <= g["hoechst_wochen"]:
        f.append("[allgemein] Es muss gelten: mindest_wochen ≤ ziel_wochen ≤ hoechst_wochen.")

    profile = roh.get("profil", [])
    if not isinstance(profile, list):
        f.append("profil muss als [[profil]] geschrieben sein.")
        profile = []
    kennungen = set()
    for i, pr in enumerate(profile, 1):
        if not isinstance(pr, dict):
            continue
        k = pr.get("kennung")
        if not isinstance(k, str) or not k.strip() or " " in k:
            f.append("Profil %d: kennung fehlt oder enthält Leerzeichen; das Profil fällt weg." % i)
            continue
        if k in kennungen:
            f.append("Profil %s steht doppelt im Katalog; nur das erste zählt." % k)
            continue
        fehlt = []
        rang, einheit, je = pr.get("rang"), pr.get("einheit"), pr.get("einheiten_je_woche")
        if not _zahl(rang, True):
            fehlt.append("rang (ganze Zahl)")
        if einheit not in EINHEITEN:
            fehlt.append("einheit (%s)" % ", ".join(EINHEITEN))
        if not _zahl(je):
            fehlt.append("einheiten_je_woche (Zahl ab 0)")
        if fehlt:
            f.append("Profil %s: %s fehlt oder stimmt nicht; das Profil fällt weg." % (k, ", ".join(fehlt)))
            continue
        kennungen.add(k)
        aus["profile"].append(dict(kennung=k, name=str(pr.get("name") or k), rang=rang, einheit=einheit, einheiten_je_woche=je))
    aus["profile"].sort(key=lambda x: (x["rang"], x["kennung"]))
    haupt = _erste_in_abenden(aus["profile"])
    for pr in aus["profile"]:
        pr["haupt"] = pr is haupt

    items = roh.get("item", [])
    if not isinstance(items, list):
        f.append("item muss als [[item]] geschrieben sein.")
        items = []
    namen = set()
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            continue
        it = _erbe(it, gemeinsam, f)
        name = it.get("name")
        if not isinstance(name, str) or not name.strip():
            f.append("Item %d: name fehlt; der Eintrag fällt weg." % i)
            continue
        name = name.strip()
        if name.lower() in namen:
            f.append("%s steht doppelt im Katalog; nur der erste Eintrag zählt." % name)
            continue
        platz = it.get("platz")
        if not isinstance(platz, str) or not platz.strip() or (plaetze and platz not in plaetze):
            f.append("%s: platz muss einer von %s sein; der Eintrag fällt weg." % (name, ", ".join(plaetze) if plaetze else "den Plätzen der Vorlage"))
            continue
        if platz not in aus["plaetze"]:
            aus["plaetze"].append(platz)
        namen.add(name.lower())
        for feld in sorted(set(it) - FELDER):
            f.append("%s: unbekanntes Feld %s wird nicht gelesen." % (name, feld))
        e = dict(name=name, platz=platz, id=None, wirkung={}, dauer_min=0, ausschluss=None, cooldown=None, nach_tod="unbekannt",
                 im_raid="unbekannt", herkunft="ah", gebunden=False, beleg="vermutet", quelle="", verbrauch={}, mindest=None, ziel=None, hoechst=None,
                 geprueft=None)
        if "id" in it:
            if _zahl(it["id"], True) and it["id"] > 0:
                e["id"] = it["id"]
            else:
                f.append("%s: id muss eine Itemnummer sein." % name)
        w = it.get("wirkung", {})
        if isinstance(w, dict) and all(isinstance(v, (int, float, str)) and not isinstance(v, bool) for v in w.values()):
            e["wirkung"] = dict(w)
        else:
            f.append("%s: wirkung muss eine Tabelle aus Werten sein, zum Beispiel {hp = 400, ruestung = 500}." % name)
        if "dauer_min" in it:
            if _zahl(it["dauer_min"]) and it["dauer_min"] <= 100000:
                e["dauer_min"] = it["dauer_min"]
            else:
                f.append("%s: dauer_min muss eine Zahl ab 0 sein (0 = sofort)." % name)
        for feld in ("ausschluss", "cooldown", "quelle"):
            if feld in it:
                if isinstance(it[feld], str):
                    e[feld] = it[feld].strip() or (None if feld != "quelle" else "")
                else:
                    f.append("%s: %s muss ein Text sein." % (name, feld))
        for feld, erlaubt in (("nach_tod", NACH_TOD), ("im_raid", IM_RAID), ("herkunft", HERKUNFT), ("beleg", BELEG)):
            if feld in it:
                if it[feld] in erlaubt:
                    e[feld] = it[feld]
                else:
                    f.append("%s: %s muss einer von %s sein; es gilt %s." % (name, feld, ", ".join(erlaubt), e[feld]))
        for feld in ("gebunden", "geprueft"):
            if feld in it:
                if isinstance(it[feld], bool):
                    e[feld] = it[feld]
                else:
                    f.append("%s: %s muss true oder false sein." % (name, feld))
        if e["geprueft"] is None:
            # ungeprueft, ausser im Spiel gemessen; eine ungepruefte Vorlage macht kein Item geprueft
            e["geprueft"] = e["beleg"] == "gemessen" and not (vorlage and vorlage.get("geprueft") is False)
        v = it.get("verbrauch", {})
        if isinstance(v, dict):
            for k, menge in v.items():
                if k not in kennungen:
                    f.append("%s: verbrauch nennt das Profil %s, das es nicht gibt." % (name, k))
                elif not _zahl(menge) or menge > 100000:
                    f.append("%s: verbrauch %s muss eine Zahl ab 0 sein." % (name, k))
                else:
                    e["verbrauch"][k] = menge
        else:
            f.append("%s: verbrauch muss eine Tabelle sein, zum Beispiel {raid = 12, dungeon = 2}." % name)
        for feld in ("mindest", "ziel", "hoechst"):
            if feld in it:
                if _zahl(it[feld], True) and it[feld] <= 10**6:
                    e[feld] = it[feld]
                else:
                    f.append("%s: %s muss eine ganze Zahl ab 0 sein." % (name, feld))
        _katalog_felder(it, e, name, f)
        aus["items"].append(e)
    return aus


def _katalog_felder(it, e, name, f):
    """Die CA1-Felder und die Wahlfelder (CA2) pruefen und nur gesetzte in den Eintrag e uebernehmen."""
    if "schule" in it:
        if it["schule"] in SCHULEN:
            e["schule"] = it["schule"]
        else:
            f.append("%s: schule muss einer von %s sein." % (name, ", ".join(SCHULEN)))
    if "wirkt_nur_in" in it:
        w = it["wirkt_nur_in"]
        if isinstance(w, list) and all(isinstance(z, str) and z.strip() for z in w):
            e["wirkt_nur_in"] = [z.strip() for z in w]
        else:
            f.append("%s: wirkt_nur_in muss eine Liste von Zonennamen sein." % name)
    if "waffe" in it:
        if it["waffe"] in WAFFEN:
            e["waffe"] = it["waffe"]
        else:
            f.append("%s: waffe muss einer von %s sein." % (name, ", ".join(WAFFEN)))
    for feld in ("nur_klasse", "selbst_gemacht_von"):
        if feld in it:
            if _liste_klassen(it[feld]):
                e[feld] = list(it[feld])
            else:
                f.append("%s: %s muss eine Liste von Klassen in Großbuchstaben sein, wie im Spiel." % (name, feld))
    if "stufe" in it:
        if _zahl(it["stufe"], True) and it["stufe"] <= 100:
            e["stufe"] = it["stufe"]
        else:
            f.append("%s: stufe muss eine ganze Zahl von 0 bis 100 sein." % name)
    if "wahl_gruppe" in it:
        if isinstance(it["wahl_gruppe"], str) and it["wahl_gruppe"].strip():
            e["wahl_gruppe"] = it["wahl_gruppe"].strip()
        else:
            f.append("%s: wahl_gruppe muss ein Text sein." % name)
    if "wahl_rang" in it:
        if _zahl(it["wahl_rang"], True):
            e["wahl_rang"] = it["wahl_rang"]
        else:
            f.append("%s: wahl_rang muss eine ganze Zahl ab 0 sein." % name)


def wirkt_hier(e, zone):
    """Gilt der volle Effekt eines Katalogeintrags in dieser Zone? Ohne wirkt_nur_in immer; zone None = unbekannt = nein."""
    zonen = e.get("wirkt_nur_in")
    if not zonen:
        return True
    return zone is not None and zone.strip().lower() in {z.lower() for z in zonen}


def _erste_in_abenden(profile):
    return next((p for p in profile if p.get("einheit") == "Abend"), profile[0] if profile else None)


def haupt_aktivitaet(profile):
    """Die Hauptaktivitaet: die als haupt markierte (aus dem Profil), sonst die erste in Abenden, sonst die erste. None ohne Aktivitaet."""
    return next((p for p in profile if p.get("haupt")), None) or _erste_in_abenden(profile)


def _mengen(e, allgemein, profile):
    """Verbrauch je Aktivitaet (mit der Abendregel fuer die Hauptaktivitaet), je Woche und die drei Grenzen eines Katalogeintrags."""
    v = dict(e["verbrauch"])
    h = haupt_aktivitaet(profile)
    if h is not None and h["einheit"] == "Abend" and h["kennung"] not in v and e["dauer_min"] > 0 and e["im_raid"] != "nein":
        v[h["kennung"]] = math.ceil(allgemein["stunden_je_abend"] * 60 / e["dauer_min"]) + (allgemein["tode_je_abend"] if e["nach_tod"] != "bleibt" else 0)
    je = {p["kennung"]: v.get(p["kennung"], 0) * p["einheiten_je_woche"] for p in profile}
    woche = float(sum(je.values()))
    grenzen = {}
    for feld in ("mindest", "ziel", "hoechst"):
        grenzen[feld] = e[feld] if e[feld] is not None else int(math.ceil(round(woche * allgemein[feld + "_wochen"], 9)))
    return v, je, woche, grenzen


def _schluessel(con, katalog):
    """Itemschluessel je Katalogeintrag: aus id, sonst aus dem Namen in den Stammdaten, sonst aus einem Taschenlink. Gibt
    {name: (schluessel oder None, stammname oder None)} zurueck und haengt Fehler an katalog['fehler'] an."""
    aus = {}
    stamm = {}
    namen = [e["name"].lower() for e in katalog["items"]]
    ids = ["i:%d" % e["id"] for e in katalog["items"] if e["id"]]
    if namen:
        for z in con.execute("SELECT s.schluessel, i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel NOT LIKE '%%::%%' AND LOWER(i.name) IN (%s)"
                             % ",".join("?" * len(namen)), namen):
            stamm.setdefault(z[1].lower(), []).append(z[0])
    namen_von = {}
    if ids:
        namen_von = {z[0]: z[1] for z in con.execute("SELECT s.schluessel, i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel IN (%s)"
                                                      % ",".join("?" * len(ids)), ids)}
    for e in katalog["items"]:
        if e["id"]:
            s = "i:%d" % e["id"]
            n = namen_von.get(s)
            if n and n.lower() != e["name"].lower():
                katalog["fehler"].append("%s: Die Itemnummer %d heißt in den Stammdaten %s. Bitte id oder Namen prüfen." % (e["name"], e["id"], n))
            aus[e["name"]] = (s, n)
            continue
        treffer = stamm.get(e["name"].lower(), [])
        if len(treffer) == 1:
            aus[e["name"]] = (treffer[0], e["name"])
            continue
        if len(treffer) > 1:
            katalog["fehler"].append("%s: Mehrere Items tragen diesen Namen (%s). Bitte id eintragen." % (e["name"], ", ".join(sorted(treffer))))
            aus[e["name"]] = (None, None)
            continue
        # Gebundenes Item, das die Stammdaten nicht kennen: im Taschenlink suchen ("[Juju Power]").
        z = con.execute("SELECT DISTINCT b.item FROM bestand b WHERE b.aufnahme_id IN " + bestandswahl.id_liste(con) + " "
                        "AND b.link LIKE ? ESCAPE '\\' AND b.item NOT LIKE '%::%'", ("%[" + e["name"].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "]%",)).fetchall()
        if len(z) == 1:
            aus[e["name"]] = (z[0][0], None)
            continue
        katalog["fehler"].append("%s: Item unbekannt. Weder die Stammdaten noch die Taschen kennen diesen Namen; bitte id eintragen." % e["name"])
        aus[e["name"]] = (None, None)
    return aus


def bestand_alle(con, schluessel):
    """Bestand aller Charaktere laut der geltenden Aufnahme je Charakter (eigene Erfassung oder Syndicator, bestandswahl), ohne laufende
    Auktionen, gebundene Stapel eingeschlossen: item -> dict(menge, orte{(charakter, ort): menge}). Nur fuer die genannten Schluessel
    (Varianten zaehlen zur Grundform)."""
    aus = {}
    if not schluessel:
        return aus
    for z in con.execute("SELECT b.item, b.menge, b.ort, a.charakter FROM bestand b JOIN bestand_aufnahme a ON a.id=b.aufnahme_id "
                         "WHERE a.id IN " + bestandswahl.id_liste(con) + " AND b.ort<>'auktion'"):
        s = z["item"] if z["item"] in schluessel else z["item"].split("::")[0]
        if s not in schluessel:
            continue
        d = aus.setdefault(s, dict(menge=0, orte={}))
        d["menge"] += z["menge"]
        k = (z["charakter"], z["ort"])
        d["orte"][k] = d["orte"].get(k, 0) + z["menge"]
    return aus


def bestand_erreichbar(con, schluessel, besitzer="account"):
    """Wie bestand_alle, aber nur, was der Besitzer erreichen kann: beim Account alles (auch Gebundenes), bei einem Charakter
    (Name-Realm) dessen eigene Taschen, Bank und Post und von anderen Charakteren nur Handelbares (per Post zu holen)."""
    if besitzer in (None, "", "account"):
        return bestand_alle(con, schluessel)
    aus = {}
    if not schluessel:
        return aus
    for z in con.execute("SELECT b.item, b.menge, b.ort, b.gebunden, a.charakter FROM bestand b JOIN bestand_aufnahme a ON a.id=b.aufnahme_id "
                         "WHERE a.id IN " + bestandswahl.id_liste(con) + " AND b.ort<>'auktion'"):
        s = z["item"] if z["item"] in schluessel else z["item"].split("::")[0]
        if s not in schluessel or (z["charakter"] != besitzer and z["gebunden"]):
            continue
        d = aus.setdefault(s, dict(menge=0, orte={}))
        d["menge"] += z["menge"]
        k = (z["charakter"], z["ort"])
        d["orte"][k] = d["orte"].get(k, 0) + z["menge"]
    return aus


def katalog_und_profil(con, konfig, profil=AUTO):
    """Der Katalog, mit dem gerechnet wird, und das Profil dazu: (katalog, profil oder None). profil: AUTO (Profil des Vorrats aus der
    Datenbank, vorlagen.standard_profil, sonst keins), None (direkt die Vorlage des Vorrats, vorlagen.standard; ohne Vorlage ein leerer
    Katalog, leer), eine Profilnummer oder ein Profil-dict."""
    from . import vorlagen
    if profil is AUTO:
        profil = vorlagen.standard_profil(con, konfig)
    elif isinstance(profil, int):
        profil = vorlagen.profil(con, profil)
    if profil is None:
        v = vorlagen.standard(konfig, con)
        return (vorlagen.katalog(konfig, v) if v is not None else leer(konfig, con)), None
    kat, _ = vorlagen.profil_katalog(con, konfig, profil)
    return kat, profil


@rechenlauf.gemerkt(kopie=True)
def _grundlage(con, konfig, profil=AUTO):
    """Katalog, Schluessel, Bestand und Mengen je Eintrag: die Rechnung, die stand() und listen teilen. In einem Rechenlauf
    (rechenlauf.einmal) je Profil einmal gerechnet; jeder Aufrufer bekommt eine eigene Kopie."""
    katalog, prof = katalog_und_profil(con, konfig, profil)
    katalog["profil"] = prof
    schl = _schluessel(con, katalog) if katalog["items"] else {}
    bestand = bestand_erreichbar(con, {s for s, _ in schl.values() if s}, prof["besitzer"] if prof else "account")
    zeilen = []
    for e in katalog["items"]:
        s, stammname = schl.get(e["name"], (None, None))
        v, je, woche, grenzen = _mengen(e, katalog["allgemein"], katalog["profile"])
        zeilen.append(dict(e=e, schluessel=s, stammname=stammname, verbrauch=v, je_profil=je, je_woche=woche, grenzen=grenzen,
                           bestand=bestand.get(s, {}).get("menge", 0) if s else 0, orte=bestand.get(s, {}).get("orte", {}) if s else {}))
    return katalog, zeilen


def _liste_des_profils(con, prof, jetzt):
    """Die offene Vorratsliste eines gespeicherten Profils (die erste, wie listen._vorratszeilen) oder None."""
    if not prof or not prof.get("id"):
        return None
    from . import listen
    return next((l for l in listen.offene_listen(con, "vorrat", jetzt) if l["profil_id"] == prof["id"]), None)


def _hand_eintrag(con, schluessel):
    """Ein Katalogeintrag fuer ein Item, das nur von Hand in der Vorratsliste steht (nicht im Katalog), und sein Stammname."""
    z = con.execute("SELECT i.name FROM item i JOIN item_schluessel s ON s.nr=i.item_nr WHERE s.schluessel=?", (schluessel,)).fetchone()
    name = z[0] if z and z[0] else schluessel
    return dict(name=name, id=_nummer(schluessel), platz="", wirkung={}, dauer_min=0, ausschluss=None, cooldown=None, nach_tod="unbekannt",
                im_raid="unbekannt", herkunft="ah", gebunden=False, beleg="vermutet", quelle="Liste", verbrauch={}, mindest=None, ziel=None,
                hoechst=None, geprueft=True), (z[0] if z else None)


def _listenwerte(con, prof, zeilen, jetzt):
    """Die Zeilen der Vorratsliste des Profils gelten (dieselben Regeln wie listen._vorratszeilen): eine eingetragene Zahl (min, ziel,
    max) ersetzt die gerechnete, ein Grabstein nimmt das Item heraus, von Hand ergaenzte Items (nicht im Katalog) kommen dazu, ihre
    Zahlen stehen in der Zeile. Ohne gespeichertes Profil oder ohne Liste: zeilen unveraendert."""
    l = _liste_des_profils(con, prof, jetzt)
    if l is None:
        return zeilen
    from . import listen
    eigene = {}
    for o in listen.zeilen(con, l["id"], mit_grabsteinen=True):
        if o["geloescht"] is None or o["item"] not in eigene:
            eigene[o["item"]] = o
    aus = []
    for z in zeilen:
        o = eigene.get(z["schluessel"]) if z["schluessel"] else None
        if o is None:
            aus.append(z)
            continue
        if o["geloescht"] is not None:
            continue                                            # in dieser Liste geloescht
        g = dict(z["grenzen"])
        for feld, spalte in (("mindest", "min"), ("ziel", "ziel"), ("hoechst", "max")):
            if o[spalte] is not None:
                g[feld] = o[spalte]
        aus.append(dict(z, grenzen=g))
    im_katalog = {z["schluessel"] for z in zeilen if z["schluessel"]}
    extra = [o for s, o in eigene.items() if o["geloescht"] is None and s not in im_katalog]
    if extra:
        bestand = bestand_erreichbar(con, {o["item"] for o in extra}, prof["besitzer"])
        for o in extra:
            e, stammname = _hand_eintrag(con, o["item"])
            mi = o["min"] or 0
            zi = o["ziel"] if o["ziel"] is not None else mi
            g = dict(mindest=mi, ziel=zi, hoechst=o["max"] if o["max"] is not None else (o["ziel"] or o["min"] or 0))
            b = bestand.get(o["item"], {})
            aus.append(dict(e=e, schluessel=o["item"], stammname=stammname, verbrauch={}, je_profil={}, je_woche=0.0, grenzen=g,
                            bestand=b.get("menge", 0), orte=b.get("orte", {})))
    return aus


def reserviert(con, konfig):
    """Was fuer den Vorrat zurueckgelegt ist: {item-schluessel: menge}. Rechnet listen.bedarf (Vorratslisten: je Item der
    groesste Mindestbestand, soweit er fuer den Besitzer erreichbar im Lager liegt)."""
    from . import listen
    return {item: b["vorrat_reserve"] for item, b in listen.bedarf(con, konfig).items() if b["vorrat_reserve"] > 0}


def wirkung_text(wirkung):
    """'+400 HP, +500 Rüstung' aus der Wirkungstabelle des Katalogs."""
    return ", ".join(str(w) if k == "text" else ("%s %s" if isinstance(w, str) else "%+g %s") % (w, WIRKUNG.get(k, k)) for k, w in wirkung.items())


def _zustand(bestand, g):
    if g["mindest"] == 0 and g["ziel"] == 0:
        return "kein Bedarf"
    if bestand == 0:
        return "fehlt"
    if bestand < g["mindest"]:
        return "unter Mindest"
    if bestand < g["ziel"]:
        return "unter Ziel"
    if bestand > g["hoechst"]:
        return "über Höchst"
    return "gedeckt"


@rechenlauf.gemerkt
def buffstand(con, konfig=None):
    """buffbeweis.stand(con), in einem Rechenlauf (rechenlauf.einmal) nur einmal gerechnet. Das Ergebnis wird nur gelesen (_beweise,
    grobexport.luecken.buffliste); wer es aendern will, kopiert es. Mit konfig geht der Katalog als Gegenprobe mit (erwartet:
    Itemnummer -> Katalogeintrag; Dauer, Waffe, Heilung), sonst ohne."""
    from . import buffbeweis
    erwartet = None
    if konfig is not None:
        try:
            _, zeilen = _grundlage(con, konfig)
            erwartet = {_nummer(z["schluessel"]): z["e"] for z in zeilen if _nummer(z["schluessel"])}
        except Exception:
            erwartet = None
    return buffbeweis.stand(con, erwartet)


def _beweise(con, konfig=None):
    """Buff-Beweise je Itemnummer und die gesehenen Paare als {(item_a, item_b) sortiert: urteil}. Ohne Journal leer."""
    try:
        b = buffstand(con, konfig)
    except Exception:
        return {}, {}
    je_item, item_von = {}, {}
    for x in b["buffs"]:
        item_von.setdefault(x["zauber"], set()).add(x["item"])    # ein Buff kann zu mehreren Items gehoeren (zwei Essen, ein Well Fed)
        je_item.setdefault(x["item"], dict(wirkung=x["wirkung"] or None, dauer_min=int(round(x["dauer"] / 60)) if x["dauer"] else None, raid=x["raid"], tod=x["tod"]))
    paare = {}
    for p in b["paare"]:
        for ia in item_von.get(p["a"], ()):
            for ib in item_von.get(p["b"], ()):
                if ia != ib:
                    paare[(min(ia, ib), max(ia, ib))] = p["urteil"]
    return je_item, paare


def _nummer(schluessel):
    try:
        return int(schluessel[2:].split("::")[0]) if schluessel and schluessel.startswith("i:") else None
    except ValueError:
        return None


@rechenlauf.gemerkt(kopie=True)
def stand(con, konfig, jetzt, markt=None, profil=AUTO):
    """Der ganze Stand der Versorgung fuer die Seite. Die Schluessel des Ergebnisses sind die Schnittstelle zur Seite (siehe Modulkopf).
    profil wie bei katalog_und_profil. Dazu plaetze (Reihenfolge der Vorlage), profil (oder None), haupt (Kennung der Hauptaktivitaet),
    ohne_vorlage (Satz fuer die Seite, wenn keine Vorlage den Vorrat bestimmt, sonst None), vorlage (dict(kennung, name, geprueft) der
    Vorlage, mit der gerechnet wird, oder None) und je Item unterwegs (gekauft laut Beleg, noch nicht im Bestand; kaufbelege.unterwegs) und geprueft.
    In einem Rechenlauf (rechenlauf.einmal) je Argumentsatz einmal gerechnet; jeder Aufrufer bekommt eine eigene Kopie."""
    katalog, zeilen = _grundlage(con, konfig, profil)
    # Die Vorratsliste des Profils gilt wie in listen.bedarf (eigene Zahlen, Grabsteine, von Hand ergaenzte Items), damit Seite,
    # Einkaufszettel, Engine und Addon dieselben Grenzen nennen (doku\\Ein-Fenster-Bestand-2026-12-02.md 2.3).
    zeilen = _listenwerte(con, katalog.get("profil"), zeilen, jetzt)
    fehler = katalog["fehler"]
    allgemein, profile = katalog["allgemein"], katalog["profile"]
    plaetze = list(katalog.get("plaetze") or [])
    h = haupt_aktivitaet(profile)
    if zeilen and markt is None:
        markt = lager.Markt(con, konfig)
    gemessen, paare = _beweise(con, konfig)
    try:
        from . import kaufbelege
        unterwegs = kaufbelege.unterwegs(con, jetzt)
    except Exception:
        unterwegs = {}
    items = []
    for z in zeilen:
        e, s, g = z["e"], z["schluessel"], z["grenzen"]
        m = markt.zeile(s) if s else None
        nr = _nummer(s)
        stapel = m["stapel"] if m and m["stapel"] else None
        preis = kosten_mindest = kosten_ziel = None
        if s and not e["gebunden"]:
            scan = lager.neuester_scan(con, s, jetzt)
            zeilen_ah = scan["zeilen"] if scan else None

            def kosten(n):
                if n <= 0:
                    return 0
                k = lager.einkauf(n, m["HE"], zeilen_ah, m["min"])
                return k["kupfer"] if k["rest"] == 0 else None
            preis = kosten(1)
            kosten_mindest, kosten_ziel = kosten(g["mindest"] - z["bestand"]), kosten(g["ziel"] - z["bestand"])
        else:
            kosten_mindest = 0 if z["bestand"] >= g["mindest"] else None
            kosten_ziel = 0 if z["bestand"] >= g["ziel"] else None
        je_abend = float(z["verbrauch"].get(h["kennung"], 0)) if h is not None and h["einheit"] == "Abend" else 0.0
        kosten_abend = int(round(je_abend * preis)) if preis is not None else None
        items.append(dict(schluessel=s, item_id=nr, name=e["name"], qualitaet=m["qualitaet"] if m else None, platz=e["platz"], wirkung_text=wirkung_text(e["wirkung"]),
                          geprueft=bool(e.get("geprueft")), unterwegs=unterwegs.get(s, 0) if s else 0,
                          dauer_min=e["dauer_min"], ausschluss=e["ausschluss"], cooldown=e["cooldown"], nach_tod=e["nach_tod"], im_raid=e["im_raid"],
                          herkunft=e["herkunft"], gebunden=e["gebunden"], beleg=e["beleg"], quelle=e["quelle"], gemessen=gemessen.get(nr) if nr else None,
                          bestand=z["bestand"], orte=z["orte"], mindest=g["mindest"], ziel=g["ziel"], hoechst=g["hoechst"], zustand=_zustand(z["bestand"], g),
                          stapel=stapel, plaetze_ziel=int(math.ceil(g["ziel"] / stapel)) if stapel else None, preis=preis,
                          kosten_mindest=kosten_mindest, kosten_ziel=kosten_ziel, je_woche=z["je_woche"],
                          reicht_wochen=(z["bestand"] / z["je_woche"]) if z["je_woche"] > 0 else None, verbrauch=z["verbrauch"],
                          je_abend=je_abend, kosten_je_abend=kosten_abend,
                          kosten_je_stunde=int(round(kosten_abend / allgemein["stunden_je_abend"])) if kosten_abend is not None and allgemein["stunden_je_abend"] > 0 else None))
        z["aus"] = items[-1]
    items.sort(key=lambda x: (plaetze.index(x["platz"]) if x["platz"] in plaetze else len(plaetze), x["name"]))

    # Profile nach Rang: Jedes nimmt seinen Anteil, bevor das naechste an die Reihe kommt. reicht rechnet mit dem, was nach den
    # Mindestanteilen der vorrangigen Profile uebrig ist; deckung mit dem, was nach ihren Zielanteilen uebrig ist.
    genommen_mindest = {id(z): 0 for z in zeilen}
    genommen_ziel = {id(z): 0 for z in zeilen}
    aus_profile = []
    for p in profile:
        k = p["kennung"]
        reicht, engpass, summe, anzahl = None, None, 0.0, 0
        anteile = []
        for z in zeilen:
            v = z["verbrauch"].get(k, 0)
            if v <= 0 or z["je_woche"] <= 0:
                continue
            anteil = z["je_profil"][k] / z["je_woche"]
            teil_mindest = int(math.ceil(round(z["grenzen"]["mindest"] * anteil, 9)))
            teil_ziel = int(math.ceil(round(z["grenzen"]["ziel"] * anteil, 9)))
            rest = max(0, z["bestand"] - genommen_mindest[id(z)])
            n = rest / v
            if reicht is None or n < reicht:
                reicht, engpass = n, z["e"]["name"]
            if teil_ziel > 0:
                rest_ziel = max(0, z["bestand"] - genommen_ziel[id(z)])
                summe += min(1.0, rest_ziel / teil_ziel)
                anzahl += 1
            anteile.append((z, teil_mindest, teil_ziel))
        for z, tm, tz in anteile:
            genommen_mindest[id(z)] += tm
            genommen_ziel[id(z)] += tz
        aus_profile.append(dict(p, reicht=reicht, engpass=engpass, deckung=(summe / anzahl) if anzahl else 1.0))

    # Ausschlussgruppen mit mindestens zwei Items; gesehene Paare aus den Buff-Beweisen ersetzen die Vermutung.
    gruppen = {}
    for z in zeilen:
        if z["e"]["ausschluss"]:
            gruppen.setdefault(z["e"]["ausschluss"], []).append(z)
    konflikte = []
    for gruppe in sorted(gruppen):
        mitglieder = gruppen[gruppe]
        if len(mitglieder) < 2:
            continue
        nummern = [_nummer(z["schluessel"]) for z in mitglieder]
        urteile = set()
        for i, a in enumerate(nummern):
            for b in nummern[i + 1:]:
                if a and b and a != b and (min(a, b), max(a, b)) in paare:
                    urteile.add(paare[(min(a, b), max(a, b))])
        beleg = "vermutet" if not urteile else ("gemessen: " + urteile.pop()) if len(urteile) == 1 else "gemessen: widersprüchlich"
        konflikte.append(dict(gruppe=gruppe, items=sorted(z["e"]["name"] for z in mitglieder), beleg=beleg))

    # V3: Kosten je Raidstunde je Alternative einer Ausschlussgruppe, wenn man den Buff allein eine Stunde lang haelt:
    # aufgerundet 60 / Dauer Stueck mal Preis. Nur Gruppen mit mindestens zwei bepreisten Items mit Wirkdauer.
    alternativen = []
    for gruppe in sorted(gruppen):
        zeilen_g = [z["aus"] for z in gruppen[gruppe] if z["aus"]["preis"] is not None and z["e"]["dauer_min"] > 0]
        if len(zeilen_g) < 2:
            continue
        zeilen_g = [dict(name=x["name"], item_id=x["item_id"], wirkung_text=x["wirkung_text"], beleg=x["beleg"], dauer_min=x["dauer_min"], preis=x["preis"],
                         kosten_je_stunde=int(math.ceil(60 / x["dauer_min"])) * x["preis"], gewaehlt=x["je_abend"] > 0) for x in zeilen_g]
        zeilen_g.sort(key=lambda x: (x["kosten_je_stunde"], x["name"]))
        alternativen.append(dict(gruppe=gruppe, zeilen=zeilen_g))

    try:
        from . import besuch
        gold = sum(k for k, _ in besuch.gold_je_charakter(con).values())
    except Exception:
        gold = 0
    summe = dict(kosten_mindest=sum(x["kosten_mindest"] or 0 for x in items), kosten_ziel=sum(x["kosten_ziel"] or 0 for x in items),
                 plaetze=sum(x["plaetze_ziel"] or 0 for x in items), gold=gold,
                 unbekannt=[x["name"] for x in items if x["kosten_ziel"] is None or x["kosten_mindest"] is None],
                 kosten_je_abend=sum(x["kosten_je_abend"] for x in items if x["kosten_je_abend"] is not None),
                 kosten_je_woche=int(round(sum(x["je_woche"] * x["preis"] for x in items if x["preis"] is not None))))
    prof = katalog.get("profil")
    from . import vorlagen
    v = vorlagen.finde(konfig, prof["vorlage"]) if prof else (vorlagen.standard(konfig, con) if not katalog.get("ohne_vorlage") else None)
    return dict(fehler=fehler, allgemein=allgemein, profile=aus_profile, items=items, konflikte=konflikte, summe=summe, alternativen=alternativen,
                plaetze=plaetze, haupt=h["kennung"] if h else None, ohne_vorlage=katalog.get("ohne_vorlage"),
                vorlage=dict(kennung=v["kennung"], name=v["name"], geprueft=v["geprueft"]) if v else None,
                profil=dict(id=prof["id"], name=prof["name"], besitzer=prof["besitzer"], vorlage=prof["vorlage"]) if prof else None)
