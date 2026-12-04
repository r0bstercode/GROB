"""Zielmodus "Beruf leveln" (doku\\Profile-Listen-Plan-2026-11-30.md, Stufe Z, letzter Teil): von Skill A bis B in einem Beruf.

  rechne      Fuer jeden Skillpunkt das Rezept mit den kleinsten erwarteten Kosten je Skillpunkt: Kosten einer Herstellung geteilt
              durch die Chance auf einen Punkt. Die Chance ist eine Schaetzung (Plan Abschnitt 6: die Skillfarbe ist nur eine
              Wahrscheinlichkeit, kein garantierter Punkt), nach der ueblichen Classic-Formel:
                  orange (Skill unter gelb)          1
                  gelb und gruen (gelb bis unter grau) (grau - Skill) / (grau - gelb)
                  grau (Skill ab grau)               0
              Kosten einer Herstellung: die Zutaten zum billigsten Stueckpreis (Orderbuch, Haendler, sonst Mindestpreis der
              Preisdatei), auf Wunsch minus dem vorsichtigen Wiederverkaufswert des Produkts (verkaufswert). In Frage kommen nur
              Rezepte, die der Charakter kann oder bei diesem Skill lernen kann: beim Lehrer, beim Haendler (ohne Ruf), oder als
              Rezept-Gegenstand mit einem Preis im AH. Lernkosten zaehlen einmal: Ein Rezept, das nicht genug spart, um sie
              hereinzuholen, faellt weg. Rezepte, die erst erbeutet werden muessten, stehen als Hinweis daneben.
              Ergebnis: Schritte "Skill X-Y: etwa N x Rezept (Farbe)", der Zutatenbedarf (freier eigener Bestand abgezogen,
              listen.frei_fuer: was andere Listen zuruecklegen, bleibt liegen), die Kosten als Spanne (gut, erwartet, schlecht).
              Welle 5 (04.12.2026): Rezepte mit Abklingzeit (ABKLINGZEIT, z. B. Mooncloth) zaehlen nicht fuer den Weg; der
              Rueckverkauf nimmt im AH nur den eigenen Anteil am Wochenabsatz (MARKT_ANTEIL) und kennzeichnet duenne, alte und
              geschaetzte Preise (rueck_posten); die noetigen Lehrer-Raenge stehen mit vermuteter Charakterstufe dabei (RAENGE,
              nicht aus den Daten), mit Warnung, wenn die bekannte Stufe nicht reicht. Rangkosten kennen die Daten nicht.
              Welle 6: Die Daten kennen keine Abklingzeit (ABKLINGZEIT bleibt eine Liste ueber Rezeptnamen, vermutet).
              Rezepte einer Spezialisierung nur, wenn der Charakter sie laut den Daten hat oder schon ein Rezept davon kann;
              sonst nennt sie ein Hinweis. Welche Rezepte eine brauchen (Welle 7): zuerst aus den Spieldaten (spiel_rezept.
              verlangt_zauber: was das Rezept als Gegenstand verlangt, belegt), dann zur Laufzeit aus der Specs.lua des Nutzers,
              sonst vermutet ueber Rezeptnamen (SPEZ_REZEPTE_VERMUTET, SPEZ_ANFANG; nur noch fuer Rezepte ohne Gegenstand, z. B.
              vom Lehrer). Ob der Charakter eine hat: zuerst das eigene Addon (eigen_spezialisierung, Berufe.lua), dann
              FojjiCore.lua (profSpecs). Ein Rezept aus dem AH nennt immer ein Hinweis
              "Rezept muss gekauft oder gefunden werden" mit Preis und Herkunft; ein gebundenes gilt nie als im AH zu haben.
  speichere   den Zutatenbedarf als Wagen mit Zweck beruf (Budget-Topf Berufe): ein einmaliger Auftrag, kein Vorrat.

Nichts hier kauft oder stellt ein.
"""

import math
import os
import re
import threading
from pathlib import Path

from . import lager, listen, rechnen

Z_SCHLECHT = 1.645            # schlechter Fall: etwa 1 von 20 Durchgaengen braucht noch mehr Herstellungen
VERKAUF_TAGE = 7              # vorsichtig: im AH nur, was in einer Woche abgeht; der Rest an den Haendler
MARKT_ANTEIL = 0.25           # ... und davon nur der eigene Anteil: wie lager.ANTEIL_TAGESMENGE je Tag ein Viertel der Tagesverkaeufe
                              # eines Auktionshauses (vpt). Ohne diesen Deckel galt jeder Verkauf der Woche als eigener (03.12.2026:
                              # 78 Mooncloth zu je 64g = 4.000g "Rueckverkauf" bei 357g Kosten).
PREIS_ALT_TAGE = 7            # aelter: der Rueckverkauf eines Produkts gilt als unsicher
DUENN_VPT = 1.0               # weniger Verkaeufe je Tag (Mittel je Auktionshaus): duenner Markt, unsicher
HOECHSTER_SKILL = 450
LEHRER_RAENGE = (75, 150, 225, 300)   # Grenzen der Lehrer-Raenge; das Ziel "bis 300" ist der letzte

# Lehrer-Raenge nach den ueblichen Classic-Regeln. VERMUTET, nicht aus den Daten (die Rezeptdatei kennt weder Rangkosten noch
# Stufen) und nicht geprueft: (ab Skill noetig, Name, englischer Name, Charakterstufe). "ab 150" heisst: ueber 150 hinaus braucht
# der Charakter den Rang Experte. Bei Nebenberufen (Kochen, Erste Hilfe, Angeln) kommen hohe Raenge aus Buch oder Quest.
RAENGE = ((0, "Lehrling", "Apprentice", 5), (75, "Geselle", "Journeyman", 10), (150, "Experte", "Expert", 20), (225, "Fachmann", "Artisan", 35))
RANG_VERMUTET = "vermutet nach den Classic-Regeln, ungeprüft"

# Rezepte mit Abklingzeit (Classic, vermutet, nach allgemeinem Spielwissen): eine Herstellung alle paar Tage, zum Leveln nicht in
# Serie zu machen. Die Daten kennen keine Abklingzeit (Welle 6, 04.12.2026 geprueft): Die Rezeptdatei hat je Rezept keine, die
# Spieldaten (sammler\spieldaten.py) lesen weder SpellCooldowns noch SpellCategories, und ItemEffect kennt nur Abklingzeiten von
# Gegenstaenden. Erkannt wird ueber den englischen Rezeptnamen (wie in der Rezeptdatei und den Spieldaten). Ohne diese Liste
# waehlte die Rechnung 78 x Mooncloth fuer Schneiderei 250-296.
ABKLINGZEIT = {"Mooncloth", "Cured Rugged Hide",
               "Refined Deeprock Salt"}                     # kommt aus dem Salzstreuer, falls es je als Rezept erscheint
ABKLINGZEIT_ANFANG = ("Transmute", "Transmutieren", "Transmutation")

# Spezialisierungen (Welle 6, Welle 7). Fest hinterlegt ist hier nur selbst geschriebenes, allgemein bekanntes Spielwissen (deutsche
# Namen, vermutete Rezepte ueber den Namen), keine Kennungen. Belegt kommen sie aus den Spieldaten (spiel_spezialisierung,
# spiel_rezept.verlangt_zauber; sammler\spieldaten.py) und, ob ein Charakter eine hat, aus dem eigenen Addon
# (eigen_spezialisierung). Als Rueckfall liest das Programm zur Laufzeit die Dateien des Nutzers, wenn es sie gibt (nur
# gelesen): Specs.lua neben der Rezeptdatei, FojjiCore.lua (profSpecs). Die Listen hier gelten nur noch fuer Rezepte, zu denen
# die Spieldaten nichts sagen (Rezepte ohne Gegenstand, z. B. vom Lehrer).
SPEZ_DE = {"Armorsmith": "Rüstungsschmied", "Weaponsmith": "Waffenschmied", "Master Swordsmith": "Schwertschmiedemeister",
           "Master Hammersmith": "Hammerschmiedemeister", "Master Axesmith": "Axtschmiedemeister",
           "Gnomish Engineer": "Gnomeningenieur", "Goblin Engineer": "Gobliningenieur",
           "Dragonscale Leatherworking": "Drachenschuppenlederer", "Elemental Leatherworking": "Elementarlederer",
           "Tribal Leatherworking": "Stammeslederer"}
# VERMUTET nach allgemeinem Spielwissen (Classic), nicht aus den Daten, ungeprueft; englische Rezeptnamen. Schmiedekunst und
# Lederverarbeitung: Rezepte der Spezialisierungslehrer und bekannte Muster. Die Zweige der Waffenschmiede (Schwert, Hammer, Axt)
# sind nicht erfasst; ihre Rezepte sind Beute oder Fund und kommen ohnehin nicht in den Weg. Ingenieurskunst: SPEZ_ANFANG.
SPEZ_REZEPTE_VERMUTET = {
    "Armorsmith": ("Truesilver Gauntlets", "Truesilver Breastplate", "Stronghold Gauntlets", "Invulnerable Mail"),
    "Weaponsmith": ("The Shatterer", "Phantom Blade", "Blight", "Truesilver Champion"),
    "Dragonscale Leatherworking": ("Dragonscale Gauntlets", "Dragonscale Breastplate", "Black Dragonscale Breastplate",
                                   "Black Dragonscale Leggings", "Black Dragonscale Shoulders", "Black Dragonscale Boots",
                                   "Blue Dragonscale Shoulders", "Blue Dragonscale Leggings", "Red Dragonscale Breastplate",
                                   "Green Dragonscale Gauntlets"),
    "Elemental Leatherworking": ("Helm of Fire", "Gauntlets of the Sea", "Primal Batskin Jerkin", "Primal Batskin Gloves",
                                 "Primal Batskin Bracers"),
    "Tribal Leatherworking": ("Wolfshead Helm", "Feathered Breastplate", "Blood Tiger Breastplate", "Blood Tiger Shoulders"),
    "Gnomish Engineer": ("World Enlarger", "Ultrasafe Transporter: Gadgetzan"),
    "Goblin Engineer": ("Dimensional Ripper - Everlook", "The Big One"),
}
# Ingenieurskunst (vermutet): Rezepte, deren Name so anfaengt, brauchen die Spezialisierung; ausser den allgemeinen in SPEZ_AUSSER.
SPEZ_ANFANG = {"engineering": (("Gnomish ", "Gnomish Engineer"), ("Goblin ", "Goblin Engineer"))}
SPEZ_AUSSER = {"Gnomish Universal Remote", "Gnomish Cloaking Device", "Gnomish Army Knife", "Goblin Jumper Cables", "Goblin Land Mine"}
SPEZ_GROESSE_MAX = 20 * 1024 * 1024     # groessere Dateien liest die Rechnung nicht (sie soll Seite und Export nicht aufhalten)
FARBEN = ("orange", "gelb", "grün", "grau")
FARBE_INFO = "Skillfarbe ist nur eine Wahrscheinlichkeit, kein garantierter Skillpunkt."
FORMEL = "Chance geschätzt: orange sicher, gelb und grün (grau − Skill) ÷ (grau − gelb), grau nie."


BERUF_WORT = {"alchemy": "Alchemie", "blacksmithing": "Schmiedekunst", "engineering": "Ingenieurskunst", "enchanting": "Verzauberkunst", "fishing": "Angeln",
              "herbalism": "Kräuterkunde", "leatherworking": "Lederverarbeitung", "mining": "Bergbau", "tailoring": "Schneiderei", "cooking": "Kochen",
              "first aid": "Erste Hilfe", "skinning": "Kürschnerei"}


def beruf_wort(beruf):
    return BERUF_WORT.get(norm(beruf), beruf)


def norm(beruf):
    """'First Aid', 'first-aid' -> 'first aid'."""
    return " ".join(str(beruf or "").lower().replace("-", " ").split())


def chance(skill, gelb, grau, orange=None):
    """Geschaetzte Chance auf einen Skillpunkt (0..1) bei diesem Skill; None, wenn die Stufen fehlen. Unter orange laesst sich
    das Rezept noch nicht lernen: 0."""
    if orange is not None and skill < orange:
        return 0.0
    if gelb is None or grau is None:
        return None
    if skill >= grau:
        return 0.0
    if skill < gelb:
        return 1.0
    return (grau - skill) / float(grau - gelb)


def farbe(skill, orange, gelb, gruen, grau):
    if grau is not None and skill >= grau:
        return "grau"
    if gruen is not None and skill >= gruen:
        return "grün"
    if gelb is not None and skill >= gelb:
        return "gelb"
    return "orange"


def hat_abklingzeit(r):
    """Rezept mit Abklingzeit (ABKLINGZEIT, vermutet, ueber den Namen): nicht in Serie herzustellen."""
    name = str(r.get("name") or "")
    return name in ABKLINGZEIT or name.startswith(ABKLINGZEIT_ANFANG)


_DATEI_CACHE = {}             # (Art, Pfad, mtime, Groesse) -> Gelesenes; je Art nur der letzte Stand
_DATEI_ZU_GROSS = set()       # Pfade, die zuletzt ueber der Groessengrenze lagen (fuer den Hinweis)
_DATEI_SPERRE = threading.Lock()   # Seite und Export rechnen in verschiedenen Faeden


def _gelesen(art, pfad, lies, groesse_max=None):
    """Gelesenes aus einer Datei des Spielordners, solange sie sich nicht aendert; None ohne Datei, bei einem Lesefehler oder wenn
    sie groesser als groesse_max ist. Threadsicher; ein zweiter Faden wartet, statt dieselbe Datei noch einmal zu lesen."""
    try:
        s = os.stat(str(pfad))
    except (OSError, TypeError, ValueError):
        return None
    schluessel = (art, str(pfad), s.st_mtime_ns, s.st_size)
    with _DATEI_SPERRE:
        if schluessel in _DATEI_CACHE:
            return _DATEI_CACHE[schluessel]
        for k in [k for k in _DATEI_CACHE if k[0] == art]:
            _DATEI_CACHE.pop(k, None)
        if groesse_max is not None and s.st_size > groesse_max:
            _DATEI_ZU_GROSS.add(str(pfad))
            wert = None
        else:
            _DATEI_ZU_GROSS.discard(str(pfad))
            try:
                wert = lies(pfad)
            except Exception:
                wert = None
        _DATEI_CACHE[schluessel] = wert
        return wert


def _lies_specs_lua(pfad):
    """Aus der Specs.lua des Nutzers (zur Laufzeit, nur gelesen): dict(ids={Zauber der Spezialisierung: (englischer Name, Beruf)},
    unlocks={Zauber der Spezialisierung: {Rezept-Zauber}}) oder None."""
    with open(str(pfad), encoding="utf8", errors="replace") as f:
        text = f.read()
    ids, beruf = {}, None
    for m in re.finditer(r'slug\s*=\s*"([^"]+)"|spell\s*=\s*(\d+)\s*,\s*name\s*=\s*"([^"]+)"', text):
        if m.group(1):
            beruf = m.group(1)
        else:
            ids[int(m.group(2))] = (m.group(3), beruf)
    unlocks = {}
    i = text.find("specUnlocks")
    if i >= 0:
        ende = text.find("\n}", i)
        for m in re.finditer(r"\[(\d+)\]\s*=\s*\{([\d,\s]*)\}", text[i:ende if ende > 0 else len(text)]):
            unlocks[int(m.group(1))] = {int(x) for x in m.group(2).replace(" ", "").split(",") if x.strip()}
    return dict(ids=ids, unlocks=unlocks) if ids or unlocks else None


def _specs_pfad(konfig):
    try:
        return Path(str(konfig.rezeptdatei)).parent / "Specs.lua"
    except Exception:
        return None


def specs_lua(konfig):
    """_lies_specs_lua fuer die Specs.lua neben der Rezeptdatei (zwischengespeichert); None ohne Datei."""
    pfad = _specs_pfad(konfig)
    return _gelesen("specs", pfad, _lies_specs_lua, SPEZ_GROESSE_MAX) if pfad else None


def spez_spieldaten(con):
    """Aus den Spieldaten (sammler/spieldaten.py, Welle 7): dict(rezepte={Rezept-Zauber: Spezialisierung oder None}, ids={Zauber
    der Spezialisierung: Name}). In rezepte steht nur, wozu die Spieldaten etwas sagen (das Rezept als Gegenstand): None heisst
    belegt "verlangt keine Spezialisierung". Leer ohne Verbindung oder wenn die Datenbank die Spalten noch nicht hat (die
    Spieldaten werden nach dem naechsten Start des Sammlers neu gelesen)."""
    aus = dict(rezepte={}, ids={})
    if con is None:
        return aus
    try:
        aus["ids"] = {z[0]: z[1] for z in con.execute("SELECT zauber, name FROM spiel_spezialisierung") if z[1]}
        for z in con.execute("SELECT zauber, verlangt_zauber FROM spiel_rezept WHERE verlangt_zauber IS NOT NULL"):
            aus["rezepte"][z[0]] = aus["ids"].get(z[1])
    except Exception:                       # alte Datenbank ohne die Spalte oder Tabelle
        return dict(rezepte={}, ids={})
    return aus


def spez_rezepte(konfig=None, beruf=None, con=None):
    """Welche Rezepte eine Spezialisierung brauchen (Spezialisierung = Name wie im Client, beim englischen Client englisch): dict(belegt={Rezept-
    Zauber: Spez oder None} aus den Spieldaten (spez_spieldaten), zauber={Rezept-Zauber: Spez} aus der Specs.lua des Nutzers,
    namen={englischer Rezeptname: Spez} und anfang=((Namensanfang, Spez), ...) aus dem vermuteten Wissen, vermutet={Spezialisierungen,
    deren Rezepte nur vermutet sind}). Reihenfolge in spez_quelle: Spieldaten, Specs.lua, Vermutung. Was die Datei des Nutzers sicher
    zuordnet, ersetzt die Vermutung fuer diese Spezialisierung."""
    belegt = spez_spieldaten(con)["rezepte"]
    d = specs_lua(konfig) or {}
    ids = d.get("ids") or {}
    zauber = {}
    for s, zz in (d.get("unlocks") or {}).items():
        if s in ids:
            for z in zz:
                zauber[z] = ids[s][0]
    sicher = set(zauber.values())
    namen = {n: s for s, nn in SPEZ_REZEPTE_VERMUTET.items() if s not in sicher for n in nn}
    anfang = tuple(x for x in SPEZ_ANFANG.get(norm(beruf), ()) if x[1] not in sicher) if beruf is not None else ()
    return dict(belegt=belegt, zauber=zauber, namen=namen, anfang=anfang, vermutet=set(namen.values()) | {s for _, s in anfang})


def spez_quelle(r, sr):
    """(Spezialisierung oder None, Quelle) fuer das Rezept r. Quelle: "spieldaten" (belegt, auch fuer None), "specs" (Specs.lua des
    Nutzers), "vermutet" (ueber den Namen) oder None (nichts bekannt). sr: spez_rezepte."""
    belegt = sr.get("belegt") or {}
    if r["zauber"] in belegt:
        return belegt[r["zauber"]], "spieldaten"
    if r["zauber"] in sr["zauber"]:
        return sr["zauber"][r["zauber"]], "specs"
    name = str(r.get("name") or "")
    if name in sr["namen"]:
        return sr["namen"][name], "vermutet"
    if name not in SPEZ_AUSSER:
        for anfang, s in sr.get("anfang") or ():
            if name.startswith(anfang):
                return s, "vermutet"
    return None, None


def spez_von(r, sr):
    """Die Spezialisierung, die das Rezept r braucht, sonst None. sr: spez_rezepte."""
    return spez_quelle(r, sr)[0]


def _lies_prof_specs(pfad):
    from ..sammler import lua_tabelle
    with open(str(pfad), "rb") as f:
        globale = lua_tabelle.lies_datei_bytes(f.read())
    wurzel = globale.get("FojjiCoreDB") if isinstance(globale, dict) else None
    specs = wurzel.get("profSpecs") if isinstance(wurzel, dict) else None
    if not isinstance(specs, dict):
        return None
    aus = {}
    for k, s in specs.items():
        if isinstance(s, dict):
            bekannt = s.get("known") if isinstance(s.get("known"), dict) else {}
            aus[str(k)] = (s.get("who") if isinstance(s.get("who"), str) else None,
                           {int(z) for z, ja in bekannt.items() if ja and str(z).isdigit()})
    return aus


def _fojji_pfad(konfig):
    try:
        return konfig.fojji_sv
    except Exception:
        return None


def prof_specs(konfig):
    """FojjiCoreDB.profSpecs aus FojjiCore.lua (nur gelesen, zwischengespeichert, solange die Datei gleich bleibt; ueber
    SPEZ_GROESSE_MAX nicht gelesen): {Besitzer wie rezept_kann ("Tom--00B1C2D3"): (voller Name oder None, {Zauber der
    Spezialisierungen})}; None ohne Datei oder Eintrag."""
    pfad = _fojji_pfad(konfig)
    return _gelesen("profspecs", pfad, _lies_prof_specs, SPEZ_GROESSE_MAX) if pfad else None


def spez_zu_gross(konfig):
    """Der Name der Datei, die fuer die Spezialisierungen zu gross war (SPEZ_GROESSE_MAX), sonst None."""
    for pfad in (_fojji_pfad(konfig), _specs_pfad(konfig)):
        if pfad is not None and str(pfad) in _DATEI_ZU_GROSS:
            return Path(str(pfad)).name
    return None


def _spez_namen(con, konfig, kennungen):
    """Zauber der Spezialisierungen -> Namen: ueber die Spieldaten (spiel_spezialisierung), sonst die Specs.lua des Nutzers. set (leer
    ohne Kennungen) oder None, wenn sich keine der Kennungen deuten laesst."""
    if not kennungen:
        return set()
    ids = dict(((specs_lua(konfig) or {}).get("ids") or {}))
    namen = {z: v[0] for z, v in ids.items()}
    namen.update(spez_spieldaten(con)["ids"])
    aus = {namen[z] for z in kennungen if z in namen}
    return aus or None


def addon_spezialisierungen(con, charakter):
    """Die Zauber der Spezialisierungen des Charakters laut dem eigenen Addon (eigen_spezialisierung, Berufe.lua): set (leer: er
    hat keine), None: das Addon hat es (noch) nicht gelesen."""
    from ..sammler import eigen_rezepte
    try:
        return eigen_rezepte.spezialisierungen(con, charakter)
    except (TypeError, ValueError):
        return None


def charakter_spezialisierungen(con, konfig, charakter):
    """Die Spezialisierungen des Charakters (Namen): set (leer: er hat keine), None: die Daten sagen nichts ueber ihn oder die
    Kennungen lassen sich nicht deuten. Zuerst das eigene Addon (addon_spezialisierungen), dann FojjiCore.lua: zugeordnet ueber
    den vollen Namen (who) oder wie die Rezepte (rezeptbesitzer)."""
    if not charakter:
        return None
    eigen = addon_spezialisierungen(con, charakter)
    if eigen is not None:
        namen = _spez_namen(con, konfig, eigen)
        if namen is not None:
            return namen
    specs = prof_specs(konfig)
    if not specs:
        return None
    from ..sammler import charaktere
    name = next((c.get("name") for c in charaktere.sicht(con) if c["schluessel"] == charakter), None)
    bekannt = None
    for _, (who, kennungen) in sorted(specs.items()):
        if who and (who == charakter or (name and who == name) or charaktere.finde(con, who) == charakter):
            bekannt = kennungen
            break
    if bekannt is None:
        besitzer = rezeptbesitzer(con, konfig)
        bekannt = next((kennungen for k, (_, kennungen) in sorted(specs.items()) if besitzer.get(k) == charakter), None)
    if bekannt is None:
        return None
    return _spez_namen(con, konfig, bekannt)


def spez_name(spez):
    return SPEZ_DE.get(spez, str(spez))


def raenge_noetig(von, bis, hoechst=None, gelernt=True):
    """Die Lehrer-Raenge, die der Weg von von bis bis braucht (RAENGE, vermutet): [dict(ab, name, en, stufe)]. hoechst: die
    Hoechststufe des Charakters im Beruf (der Rang, den er schon hat); ohne den Beruf (gelernt False) auch der Lehrling."""
    unten = max(von, hoechst or 0)
    aus = [dict(ab=ab, name=name, en=en, stufe=stufe) for ab, name, en, stufe in RAENGE if ab and unten <= ab < bis]
    if not gelernt:
        aus.insert(0, dict(ab=0, name=RAENGE[0][1], en=RAENGE[0][2], stufe=RAENGE[0][3]))
    return aus


RANG_KOSTEN = "Rangkosten beim Lehrer nicht eingerechnet"


def rang_zeile(raenge):
    """Die Raenge des Wegs in einer Zeile, wie das Spiel sie zeigt (GrobListen.lua bv_raenge): "Ränge (vermutet): Geselle ab 75
    (Level 10), Experte ab 150 (Level 20)"; "" ohne Rang."""
    if not raenge:
        return ""
    return "Ränge (vermutet): " + ", ".join(("%s ab %d (Level %d)" % (r["name"], r["ab"], r["stufe"])) if r["ab"] else
                                             ("%s (Level %d)" % (r["name"], r["stufe"])) for r in raenge)


def rang_text(raenge):
    """Der Hinweis zu den Raengen auf der Seite: die Zeile des Spiels, dazu woher die Tabelle kommt und dass die Kosten fehlen."""
    if not raenge:
        return ""
    return "%s – %s. %s." % (rang_zeile(raenge), RANG_VERMUTET, RANG_KOSTEN)


def stufe_warnung(raenge, stufe):
    """Warnung, wenn die Charakterstufe (falls bekannt) fuer einen noetigen Rang nicht reicht; sonst "". Dieselben Worte im Spiel
    (GrobListen.lua bv_stufe)."""
    if not stufe or not raenge:
        return ""
    zu_hoch = [r for r in raenge if r["stufe"] > int(stufe)]
    if not zu_hoch:
        return ""
    r = zu_hoch[0]
    return "Achtung: Level %d reicht nicht. Rang %s ab Skill %d braucht vermutlich Level %d." % (int(stufe), r["name"], r["ab"], r["stufe"])


def charakter_stufe(con, charakter):
    """Charakterstufe (von Hand vor Import) oder None."""
    if not charakter:
        return None
    from ..sammler import charaktere
    for c in charaktere.sicht(con):
        if c["schluessel"] == charakter:
            try:
                return int(c.get("level")) if c.get("level") else None
            except (TypeError, ValueError):
                return None
    return None


def berufe(con):
    """Berufe mit Rezepten: [(kennung wie in rezept_alle, Anzahl)]."""
    return [(z[0], z[1]) for z in con.execute("SELECT beruf, COUNT(*) FROM rezept_alle GROUP BY beruf ORDER BY beruf")]


def charakter_skill(con, charakter, beruf):
    """(rang, max) des Charakters im Beruf, sonst (None, None)."""
    from ..sammler import charaktere
    for c in charaktere.sicht(con):
        if c["schluessel"] == charakter:
            for name, wert in c["berufe"].items():
                if norm(name) == norm(beruf):
                    return wert
    return None, None


def mit_beruf(con, beruf):
    """Schluessel der eigenen Charaktere mit diesem Beruf, hoechster Rang zuerst."""
    from ..sammler import charaktere
    aus = []
    for c in charaktere.sicht(con):
        for name, (rang, _) in c["berufe"].items():
            if norm(name) == norm(beruf):
                aus.append((-(rang or 0), c["schluessel"]))
    return [s for _, s in sorted(aus)]


def rezeptbesitzer(con, konfig=None):
    """{Rezeptbesitzer aus FojjiCore ('Tom--00B1C2D3'): Charakter-Schluessel oder None}. FojjiCore nennt nur das erste Wort des
    Namens; zwei eigene Charaktere 'Tom Eiche' und 'Tom Eichenlaub' heissen dort beide 'Tom'. Zugeordnet wird darum wie die Engine
    (engine\\fall.rezeptbesitzer): zuerst [engine] rezept_besitzer, dann ein gleicher Schluessel, dann der eine Charakter, dessen Name
    oder erstes Wort passt; passen mehrere, der eine davon, der alle Berufe dieses Besitzers hat (charakter_beruf). Sonst None:
    seine Rezepte zaehlen dann fuer keinen Charakter."""
    from ..sammler import charaktere
    try:
        hand = dict(konfig["engine"].get("rezept_besitzer") or {}) if konfig is not None else {}
    except Exception:
        hand = {}
    cc = charaktere.sicht(con)
    berufe_c = {c["schluessel"]: {norm(b) for b in c["berufe"]} for c in cc}
    je = {}
    for z in con.execute("SELECT DISTINCT k.charakter, r.beruf FROM rezept_kann k JOIN rezept_alle r ON r.zauber=k.zauber"):
        je.setdefault(z[0], set()).add(norm(z[1]))
    aus = {}
    for roh, bb in je.items():
        if roh in hand:
            aus[roh] = hand[roh]
            continue
        if roh in berufe_c:
            aus[roh] = roh
            continue
        name = str(roh).split("--", 1)[0]
        kand = [c["schluessel"] for c in cc if c.get("name") and (c["name"] == name or c["name"].split()[0] == name)]
        if len(kand) > 1:
            kand = [s for s in kand if bb <= berufe_c[s]]
        if len(kand) > 1:                           # bleiben mehrere: der eine, der genau so heisst
            genau = [s for s in kand if next(c["name"] for c in cc if c["schluessel"] == s) == name]
            kand = genau if len(genau) == 1 else kand
        aus[roh] = kand[0] if len(kand) == 1 else None
    return aus


def bekannte(con, charakter, beruf, konfig=None):
    """Rezepte (zauber) des Berufs, die der Charakter kann: rezept_kann ueber die Zuordnung rezeptbesitzer. Die Tabelle rezept (eigene
    Berufsfenster, ohne Charakter) zaehlt, wenn er der einzige eigene Charakter mit dem Beruf ist."""
    slugs = {r[0] for r in con.execute("SELECT DISTINCT beruf FROM rezept_alle") if norm(r[0]) == norm(beruf)} or {beruf}
    marke = ",".join("?" * len(slugs))
    besitzer = rezeptbesitzer(con, konfig)
    aus = set()
    for k in con.execute("SELECT k.zauber, k.charakter FROM rezept_kann k JOIN rezept_alle r ON r.zauber=k.zauber WHERE r.beruf IN (%s)" % marke, tuple(slugs)):
        if besitzer.get(k[1]) == charakter:
            aus.add(k[0])
    if mit_beruf(con, beruf) == [charakter]:
        aus |= {r[0] for r in con.execute("SELECT zauber, beruf FROM rezept").fetchall() if norm(r[1]) == norm(beruf)}
    return aus


class Preise:
    """Stueckpreis je Item fuer die Wahl der Rezepte: billigste Stufe einer geltenden Pruefung am AH (ohne eigene Angebote), der
    Haendler, sonst der Mindestpreis der Preisdatei (geschaetzt). None: kein Preis."""

    def __init__(self, con, markt, jetzt):
        self.con, self.markt, self.jetzt, self._je, self._quelle = con, markt, jetzt, {}, {}

    def __call__(self, item):
        if item not in self._je:
            m = self.markt.zeile(item)
            scan = lager.neuester_scan(self.con, item, self.jetzt)
            preis, quelle = None, None
            if scan:
                stufen = [p for p, n, eigene in scan["zeilen"] if eigene == 0 and n > 0]
                preis, quelle = (min(stufen), "angebot") if stufen else (None, None)
            elif m["min"]:
                # Ohne eigene Pruefung: der Mindestpreis der Preisdatei ist selbst ein Angebot ("preisdatei"); nur wenn sie gerade
                # kein Angebot zaehlt, ist er ein Schaetzwert ("kein_angebot"), und ein alter Stand ist "geschaetzt"
                if m.get("n") == 0:
                    quelle = "kein_angebot"
                elif (m.get("guete") or {}).get("min", "gemessen") == "gemessen":
                    quelle = "preisdatei"
                else:
                    quelle = "geschaetzt"
                preis = m["min"]
            if m["HE"] and (preis is None or m["HE"] < preis):
                preis, quelle = m["HE"], "haendler"
            self._je[item], self._quelle[item] = preis, quelle
        return self._je[item]

    def quelle(self, item):
        """Woher der Preis kommt (Welle 6): "angebot" (Angebot bei der eigenen Pruefung am AH), "preisdatei" (Mindestpreis der
        Preisdatei, ein Angebot), "geschaetzt" (Mindestpreis aus einem alten Stand), "kein_angebot" (die Preisdatei zaehlt gerade
        kein Angebot), "haendler" oder None."""
        self(item)
        return self._quelle.get(item)


def ah_menge(m, stueck):
    """Wie viele von stueck Produkten vorsichtig im AH verkauft werden: hoechstens der eigene Anteil (MARKT_ANTEIL) an dem, was
    ein Auktionshaus in VERKAUF_TAGE Tagen verkauft (vpt). 0 ohne Preis, Verkaufsquote oder Tageszahl, oder wenn es gebunden ist."""
    stueck = max(0, int(stueck))
    if not stueck or m["bop"] or not m["N"] or m["vq"] is None or not m["vpt"]:
        return 0
    return min(stueck, int(m["vpt"] * VERKAUF_TAGE * MARKT_ANTEIL))


def verkaufswert(m, stueck):
    """Vorsichtiger Erloes fuer stueck Produkte (dieselbe Rechnung wie lager.bester_direkterloes, aber mit dem niedrigen
    Preisfaktor 0,85, 5 % Provision und den erwarteten verfallenen Einstellgebuehren): im AH hoechstens ah_menge, der Rest an
    den Haendler. Ohne Preis, Verkaufsquote oder Tageszahl, oder wenn es seelengebunden ist: nur der Haendler."""
    stueck = max(0, int(stueck))
    haendler = stueck * (m["H"] or 0)
    ah = ah_menge(m, stueck)
    if not ah:
        return haendler
    netto = rechnen.erwartetes_netto(ah, m["N"] * rechnen.S_NIEDRIG, m["vq"], m["H"], 24)[0] + (stueck - ah) * (m["H"] or 0)
    return max(netto, haendler)


def rueck_posten(m, stueck, jetzt=None):
    """Ein Produkt im Rueckverkauf, nachvollziehbar: dict(item, name, menge, ah (Stueck im AH), preis (Normalpreis N je Stueck),
    quelle (Herkunft von N), alter (Tage, None unbekannt), vpt, wert (verkaufswert), haendler (Wert beim Haendler),
    unsicher [Gruende: "duenn", "alt", "geschaetzt"])."""
    ah = ah_menge(m, stueck)
    wert = verkaufswert(m, stueck)
    zeiten, guete, herkunft = m.get("zeiten") or {}, m.get("guete") or {}, m.get("herkunft") or {}
    alter = None
    if jetzt and zeiten.get("N"):
        alter = max(0, int((jetzt - zeiten["N"]) // 86400))
    unsicher = []
    if ah or (m["N"] and not m["bop"]):
        if not m["vpt"] or m["vpt"] < DUENN_VPT:
            unsicher.append("duenn")
        if alter is not None and alter > PREIS_ALT_TAGE:
            unsicher.append("alt")
        if guete.get("N") == "geschaetzt" or guete.get("vpt") == "geschaetzt":
            unsicher.append("geschaetzt")
    return dict(item=m.get("item"), name=m.get("name"), menge=int(stueck), ah=ah, preis=m["N"], quelle=herkunft.get("N"), alter=alter,
                vpt=m["vpt"], wert=wert, haendler=int(stueck) * (m["H"] or 0), unsicher=unsicher if wert > int(stueck) * (m["H"] or 0) else [])


def _rezepte(con, beruf, bekannt, von, bis):
    slugs = {r[0] for r in con.execute("SELECT DISTINCT beruf FROM rezept_alle") if norm(r[0]) == norm(beruf)}
    aus = []
    for r in con.execute("SELECT * FROM rezept_alle WHERE beruf IN (%s) ORDER BY zauber" % ",".join("?" * len(slugs)), tuple(slugs)).fetchall():
        if r["fertigkeit"] is None or r["stufe_grau"] is None or r["fertigkeit"] >= bis or r["stufe_grau"] <= von:
            continue
        zz = [(z[0], z[1]) for z in con.execute("SELECT item, menge FROM rezept_alle_zutat WHERE zauber=? ORDER BY item", (r["zauber"],)) if z[1] > 0]
        if not zz:
            continue
        aus.append(dict(zauber=r["zauber"], name=r["name"], produkt=r["produkt"], ausbeute=max(1, r["ausbeute"] or 1), orange=r["fertigkeit"],
                        gelb=r["stufe_gelb"], gruen=r["stufe_gruen"], grau=r["stufe_grau"], herkunft=r["herkunft"] or "unbekannt",
                        rezept_item=r["rezept_item"], lernkosten=r["lernkosten"], lern_hinweis=r["lern_hinweis"],
                        bekannt=r["zauber"] in bekannt or r["herkunft"] == "automatisch", zutaten=zz))
    return aus


def _weg(r, preise):
    """Wie der Charakter an das Rezept kommt: (weg, einmalige Kosten in Kupfer) oder (None, None), wenn es so nicht zu haben ist.
    weg: bekannt, lehrer, haendler, ah."""
    if r["bekannt"]:
        return "bekannt", 0
    if r["herkunft"] == "lehrer":
        return "lehrer", r["lernkosten"] or 0
    if r["herkunft"] == "haendler" and not (r["lern_hinweis"] or "").startswith("Ruf"):
        return "haendler", r["lernkosten"] or 0
    if r["rezept_item"] and not preise.markt.zeile(r["rezept_item"])["bop"]:      # gebunden: nie im AH
        p = preise(r["rezept_item"])
        if p:
            return "ah", p
    return None, None


def rezept_kauf_text(x):
    """Ein Rezept aus dem AH im Hinweis: "Name (AH 5g)", aus der Preisdatei "Name (AH-Preis aus der Preisdatei 5g)", aus altem Stand
    "Name (AH-Preis geschätzt 5g)", ohne Angebot "Name (AH-Preis geschätzt 5g, gerade kein Angebot)"."""
    q = x.get("quelle")
    if q == "preisdatei":
        return "%s (AH-Preis aus der Preisdatei %s)" % (x["name"], geld_text(x["kosten"] or 0))
    if q in ("geschaetzt", "kein_angebot"):
        return "%s (AH-Preis geschätzt %s%s)" % (x["name"], geld_text(x["kosten"] or 0), ", gerade kein Angebot" if q == "kein_angebot" else "")
    if x.get("quelle") == "haendler":
        return "%s (beim Händler %s)" % (x["name"], geld_text(x["kosten"] or 0))
    if x.get("kosten"):
        return "%s (AH %s)" % (x["name"], geld_text(x["kosten"]))
    return str(x["name"])


def _rangliste(punkte, kandidaten):
    """Je Skillpunkt alle Rezepte mit Chance, billigste zuerst: {skill: [(kosten je Punkt, rezept, chance)]}. Bringt eine Herstellung
    mehr ein, als sie kostet (Produkte verkaufen), zaehlt sie als kostenlos: Sonst waere ein Rezept mit kleiner Chance besser, nur
    weil es mehr Herstellungen braucht, und der Markt nimmt nicht beliebig viel ab. Bei gleichen Kosten gewinnt die hoehere Chance,
    dann die Reihenfolge der Kandidaten."""
    aus = {}
    for s in punkte:
        zz = []
        for i, r in enumerate(kandidaten):
            p = chance(s, r["gelb"], r["grau"], r["orange"])
            if p:
                zz.append((max(0, r["netto"]) / p, -p, i, r))
        zz.sort(key=lambda x: (x[0], x[1], x[2]))
        aus[s] = [(k, r, -mp) for k, mp, _, r in zz]
    return aus


def _wahl(punkte, rangliste, verboten):
    """Je Skillpunkt das billigste erlaubte Rezept: {skill: (kosten je Punkt, rezept, chance)}; fehlt ein Punkt, gibt es kein Rezept."""
    aus = {}
    for s in punkte:
        for w in rangliste.get(s, ()):
            if w[1]["zauber"] not in verboten:
                aus[s] = w
                break
    return aus


def rechne(con, konfig, markt, beruf, von, bis, charakter, jetzt, verkaufen=False, ohne_liste=None, bd=None):
    """Der Weg von Skill von bis Skill bis. Gibt dict zurueck: beruf, von, bis, charakter, verkaufen, schritte [dict(von, bis, punkte,
    rezept, farben, chance_von, chance_bis, herstellungen{gut, erwartet, schlecht}, je_punkt)], luecken [Skill ohne Rezept],
    lernen [Rezepte mit weg und Kosten], wagen [dict(item, name, bedarf, eigen, fehlt, kauf, rezept)], kosten{gut, erwartet,
    schlecht} (Gold, das ausgegeben wird: Zukauf plus Lernen minus Erloes), zukauf, lernkosten (Lehrer, Haendler), rezepte_ah
    (Rezepte aus dem AH, stehen im Wagen und im Zukauf), erloes, eigen_wert, ohne_angebot,
    herstellungen{...}, alternativen [billigere Rezepte, die erst erbeutet werden muessten], hinweise, besitzer, preisstand.
    ohne_liste: was diese Liste zuruecklegt, zaehlt als frei (die Liste rechnet ihren eigenen Rest neu, rest_neu). bd: fertiges
    listen.bedarf (mehrere Rechnungen hintereinander, vorschau)."""
    von, bis = int(von), int(bis)
    preise = Preise(con, markt, jetzt)
    aus = dict(art="beruf", beruf=beruf, von=von, bis=bis, charakter=charakter, besitzer=charakter or "account", verkaufen=bool(verkaufen), schritte=[],
               luecken=[], lernen=[], wagen=[], kosten=None, zukauf=0, lernkosten=0, rezepte_ah=0, erloes=0, eigen_wert=0, ohne_angebot=0, herstellungen=None,
               alternativen=[], hinweise=[], raenge=[], stufe=None, warnungen=[], preisstand=markt.zeit.get("min"), ohne_liste=ohne_liste, _bd=bd)
    rang, hoechst = charakter_skill(con, charakter, beruf) if charakter else (None, None)
    if charakter and rang is None:
        aus["hinweise"].append("%s hat diesen Beruf laut den Charakterdaten nicht. Gerechnet ist, als würde er ihn lernen." % str(charakter).split("-")[0])
    elif rang is not None and rang > von:
        aus["hinweise"].append("%s steht schon bei %d, gerechnet ist ab %d." % (str(charakter).split("-")[0], rang, von))
    # Lehrer-Raenge (vermutet, RAENGE) und die Charakterstufe dazu
    aus["raenge"] = raenge_noetig(von, bis, hoechst, gelernt=not (charakter and rang is None))
    aus["stufe"] = charakter_stufe(con, charakter)
    aus["warnungen"] = []
    if aus["raenge"]:
        aus["hinweise"].append(rang_text(aus["raenge"]))
        w = stufe_warnung(aus["raenge"], aus["stufe"])
        if w:
            aus["warnungen"].append(w)
    # Ohne den Beruf kann der Charakter kein Rezept daraus (nur die, die jeder mit dem Beruf bekommt)
    alle = _rezepte(con, beruf, bekannte(con, charakter, beruf, konfig) if charakter and rang is not None else set(), von, bis)
    if not alle:
        aus["hinweise"].append("Für diesen Beruf und Bereich kennt das Programm keine Rezepte mit Skillstufen. Die Rezeptdatei wird beim nächsten "
                               "Start des Sammlers neu gelesen.")
        aus.pop("_bd", None)
        return aus
    # Spezialisierungen (Welle 6, 7): ein Rezept, das eine braucht, nur, wenn der Charakter sie laut den Daten hat (Addon, FojjiCore) oder
    # schon ein Rezept dieser Spezialisierung kann; sonst nur im Hinweis
    sr = spez_rezepte(konfig, beruf, con)
    for r in alle:
        r["spez"], r["spez_quelle"] = spez_quelle(r, sr)
    hat = None
    if any(r["spez"] for r in alle):
        hat = charakter_spezialisierungen(con, konfig, charakter) if charakter and rang is not None else None
        abgeleitet = {r["spez"] for r in alle if r["spez"] and r["bekannt"] and r["herkunft"] != "automatisch"}
        if abgeleitet:
            hat = (hat or set()) | abgeleitet
    kandidaten, fern, abkling, gesperrt = [], [], [], []
    for r in alle:
        k, ohne = 0, False
        for item, menge in r["zutaten"]:
            p = preise(item)
            if p is None:
                ohne = True
                break
            k += p * menge
        if ohne:
            continue
        r["kosten"] = k
        r["erloes"] = verkaufswert(markt.zeile(r["produkt"]), r["ausbeute"]) if verkaufen and r["produkt"] else 0
        r["netto"] = k - r["erloes"]
        r["weg"], r["fix"] = _weg(r, preise)
        if hat_abklingzeit(r):
            abkling.append(r)              # eine Herstellung alle paar Tage: nicht fuer den Weg
        elif r["spez"] and not r["bekannt"] and r["spez"] not in (hat or ()):
            gesperrt.append(r)             # braucht eine Spezialisierung, die der Charakter laut den Daten nicht hat
        else:
            (kandidaten if r["weg"] else fern).append(r)
    punkte = list(range(von, bis))
    verboten = set()
    rl = _rangliste(punkte, kandidaten)
    # Lernkosten zaehlen einmal: Spart ein neues Rezept auf seinen Punkten weniger, als es kostet, faellt es weg (hoechstens so oft,
    # wie es Rezepte gibt; meist reichen wenige Runden).
    for _ in range(len(kandidaten) + 1):
        wahl = _wahl(punkte, rl, verboten)
        schlecht = None
        for r in {id(w[1]): w[1] for w in wahl.values()}.values():
            if not r["fix"]:
                continue
            ohne = _wahl([s for s, w in wahl.items() if w[1] is r], rl, verboten | {r["zauber"]})
            ersparnis = sum((ohne[s][0] if s in ohne else float("inf")) - w[0] for s, w in wahl.items() if w[1] is r)
            if ersparnis < r["fix"] and (schlecht is None or ersparnis - r["fix"] < schlecht[0]):
                schlecht = (ersparnis - r["fix"], r)
        if schlecht is None:
            break
        verboten.add(schlecht[1]["zauber"])
    # Schritte: aufeinanderfolgende Punkte mit demselben Rezept
    schritt = None
    for s in punkte:
        w = wahl.get(s)
        if w is None:
            aus["luecken"].append(s)
            schritt = None
            continue
        k, r, p = w
        if schritt is None or schritt["rezept"] is not r or schritt["bis"] != s:
            schritt = dict(von=s, bis=s, punkte=0, rezept=r, farben=[], chance_von=p, chance_bis=p, mu=0.0, var=0.0, kosten=0.0)
            aus["schritte"].append(schritt)
        schritt["bis"] = s + 1
        schritt["punkte"] += 1
        schritt["chance_bis"] = p
        schritt["mu"] += 1 / p
        schritt["var"] += (1 - p) / (p * p)
        schritt["kosten"] += r["netto"] / p
        f = farbe(s, r["orange"], r["gelb"], r["gruen"], r["grau"])
        if f not in schritt["farben"]:
            schritt["farben"].append(f)
    for st in aus["schritte"]:
        st["herstellungen"] = dict(gut=st["punkte"], erwartet=max(st["punkte"], int(math.ceil(st["mu"] - 1e-9))),
                                   schlecht=max(st["punkte"], int(math.ceil(st["mu"] + Z_SCHLECHT * math.sqrt(st["var"]) - 1e-9))))
        st["je_punkt"] = int(round(st["kosten"] / st["punkte"]))
    if aus["luecken"]:
        aus["hinweise"].append("Für %d Skillpunkt%s (ab %d) gibt es kein erreichbares Rezept mit Preisen; dort fehlt der Weg." % (
            len(aus["luecken"]), "" if len(aus["luecken"]) == 1 else "e", aus["luecken"][0]))
    # Lernen: jedes genutzte Rezept, das der Charakter noch nicht kann
    genutzt = []
    for st in aus["schritte"]:
        if st["rezept"] not in genutzt:
            genutzt.append(st["rezept"])
    aus["lernen"] = [dict(zauber=r["zauber"], name=r["name"], weg=r["weg"], kosten=r["fix"], rezept_item=r["rezept_item"], hinweis=r["lern_hinweis"],
                          ab=r["orange"], quelle=preise.quelle(r["rezept_item"]) if r["weg"] == "ah" else None)
                     for r in genutzt if r["weg"] != "bekannt"]
    unbekannt = [r["name"] for r in genutzt if r["weg"] in ("lehrer", "haendler") and r["lernkosten"] is None]
    if unbekannt:
        aus["hinweise"].append("Was %s beim Lehrer oder Händler kostet, steht nicht in der Rezeptdatei; gerechnet ist mit 0." % ", ".join(unbekannt[:4]))
    # Welle 6: Ein Rezept, das es nur als Gegenstand gibt, setzt der Weg nie stillschweigend voraus
    kaufen = [x for x in aus["lernen"] if x["weg"] == "ah"]
    if kaufen:
        aus["hinweise"].append("Rezept muss gekauft oder gefunden werden: %s." % ", ".join(rezept_kauf_text(x) for x in kaufen[:4]) +
                               (" Dazu %d weitere." % (len(kaufen) - 4) if len(kaufen) > 4 else ""))

    def billiger_als_weg(r):
        p_best = min((wahl[s][0] for s in punkte if s in wahl and chance(s, r["gelb"], r["grau"], r["orange"])), default=None)
        p = max(((chance(s, r["gelb"], r["grau"], r["orange"]) or 0) for s in range(max(von, r["orange"]), min(bis, r["grau"]))), default=0)
        return bool(p) and (p_best is None or r["netto"] / p < p_best)
    # Billigere Rezepte, die so nicht zu haben sind (erbeuten, Quest, Ruf): nur als Hinweis
    for r in fern:
        if billiger_als_weg(r):
            aus["alternativen"].append(dict(zauber=r["zauber"], name=r["name"], herkunft=r["herkunft"], hinweis=r["lern_hinweis"], ab=r["orange"],
                                            rezept_item=r["rezept_item"]))
    aus["alternativen"] = aus["alternativen"][:5]
    # Rezepte mit Abklingzeit, die billiger waeren: nur nennen
    billiger = [r["name"] for r in abkling if billiger_als_weg(r)]
    if billiger:
        aus["hinweise"].append("Nicht eingerechnet, weil nur eine Herstellung alle paar Tage geht (Abklingzeit, vermutet): %s." % ", ".join(billiger[:4]))
    # Rezepte einer fehlenden Spezialisierung, die billiger waeren: nur nennen
    je_spez, spez_vermutet = {}, set()
    for r in gesperrt:
        if billiger_als_weg(r):
            je_spez.setdefault(r["spez"], []).append(r["name"])
            if r.get("spez_quelle") == "vermutet":
                spez_vermutet.add(r["spez"])
    if je_spez:
        wer = str(charakter).split("-")[0] if charakter else "der Charakter"
        zu_gross = spez_zu_gross(konfig)
        if hat is not None:
            grund = "laut den Daten hat %s sie nicht" % wer
        elif zu_gross:
            grund = "ob %s sie hat, ist nicht gelesen (%s ist größer als %d MB)" % (wer, zu_gross, SPEZ_GROESSE_MAX // (1024 * 1024))
        else:
            grund = "ob %s sie hat, steht nicht in den Daten (das Addon merkt es beim nächsten Einloggen)" % wer
        teile = ["%s%s: %s" % (spez_name(s), " (Zuordnung vermutet)" if s in spez_vermutet else "", ", ".join(nn[:3]))
                 for s, nn in sorted(je_spez.items(), key=lambda x: spez_name(x[0]))]
        aus["hinweise"].append("Nicht eingerechnet, weil eine Spezialisierung nötig ist und %s: %s." % (grund, "; ".join(teile)))
    aus["spezialisierungen"] = sorted(hat) if hat is not None else None
    _summen(con, konfig, markt, aus, jetzt)
    aus.pop("_bd", None)
    return aus


def _bedarf(aus, fall):
    """Zutatenbedarf und uebrige Produkte des Wegs im Fall fall. Ein Produkt eines frueheren Schritts, das ein spaeterer Schritt als
    Zutat braucht (z. B. Stoffballen), wird zuerst verbraucht und nicht noch einmal gekauft."""
    bedarf, produkte = {}, {}
    for st in aus["schritte"]:
        n = st["herstellungen"][fall]
        for item, menge in st["rezept"]["zutaten"]:
            brauche = n * menge
            eigen = min(brauche, produkte.get(item, 0))
            if eigen:
                produkte[item] -= eigen
            if brauche > eigen:
                bedarf[item] = bedarf.get(item, 0) + brauche - eigen
        if st["rezept"]["produkt"]:
            produkte[st["rezept"]["produkt"]] = produkte.get(st["rezept"]["produkt"], 0) + n * st["rezept"]["ausbeute"]
    return bedarf, {p: n for p, n in produkte.items() if n > 0}


def _summen(con, konfig, markt, aus, jetzt):
    from .ziele import kauf
    rezept_items = [x for x in aus["lernen"] if x["weg"] == "ah" and x["rezept_item"]]
    items = set()
    for fall in ("gut", "erwartet", "schlecht"):
        items |= set(_bedarf(aus, fall)[0])
    items |= {x["rezept_item"] for x in rezept_items}
    frei = {i: f["frei"] for i, f in listen.frei_fuer(con, konfig, items, aus["besitzer"], jetzt, bd=aus.pop("_bd", None), ohne_liste=aus.get("ohne_liste")).items()} if items else {}
    aus["lernkosten"] = sum(x["kosten"] or 0 for x in aus["lernen"] if x["weg"] in ("lehrer", "haendler"))
    aus["rezepte_ah"] = sum(x["kosten"] or 0 for x in rezept_items)          # Schaetzung; gekauft wird ueber den Wagen (im Zukauf)
    aus["kosten"], aus["herstellungen"] = {}, {}
    for fall in ("gut", "erwartet", "schlecht"):
        bedarf, produkte = _bedarf(aus, fall)
        for x in rezept_items:
            bedarf[x["rezept_item"]] = bedarf.get(x["rezept_item"], 0) + 1
        zukauf, ohne, wagen, eigen_wert = 0, 0, [], 0
        for item in sorted(bedarf, key=lambda i: (markt.zeile(i)["name"] or i)):
            m = markt.zeile(item)
            eigen = min(bedarf[item], frei.get(item, 0))
            fehlt = bedarf[item] - eigen
            k = kauf(con, markt, item, fehlt, jetzt) if fehlt else None
            if k:
                zukauf += k["kupfer"]
                ohne += 1 if k["rest"] else 0
            if eigen:
                eigen_wert += lager.bester_direkterloes(m, eigen)[0]
            wagen.append(dict(item=item, name=m["name"], bedarf=bedarf[item], eigen=eigen, fehlt=fehlt, kauf=k,
                              rezept=any(x["rezept_item"] == item for x in rezept_items)))
        erloes = sum(verkaufswert(markt.zeile(p), n) for p, n in produkte.items()) if aus["verkaufen"] else 0
        aus["kosten"][fall] = zukauf + aus["lernkosten"] - erloes
        aus["herstellungen"][fall] = sum(st["herstellungen"][fall] for st in aus["schritte"])
        if fall == "erwartet":
            aus.update(wagen=wagen, zukauf=zukauf, ohne_angebot=ohne, erloes=erloes, eigen_wert=eigen_wert)
    if aus["ohne_angebot"]:
        aus["hinweise"].append("Für %d Zutat%s gibt es nicht genug Angebot; die Kosten sind unvollständig." % (
            aus["ohne_angebot"], "" if aus["ohne_angebot"] == 1 else "en"))


def speichere(con, erg, zeilen, jetzt, name=None, frist=None, ziel=None, budget=None):
    """Speichert den Zutatenbedarf als Wagen mit Zweck beruf (Topf Berufe): einmal kaufen, kein Vorrat. zeilen: [dict(item, menge,
    kauflimit, weg, aus_lager)] wie im Formular; aus_lager fehlt: der eingeplante eigene Bestand aus erg. Eine Zeile mit Menge 0 bleibt
    nur, wenn sie eigenen Bestand reserviert. Ein Rezept aus dem AH ist eine eigene Zeile mit der Notiz "Rezept kaufen".
    Dazu das Vorhaben der Liste (listen.setze_vorhaben): Beruf, Charakter, von, bis, ziel (ZIELE), budget (Kupfer, nur beim
    Gold-Budget), die erwarteten Kosten beim Anlegen und was beim Lehrer oder Haendler zu lernen ist. Gibt die Nummer der Liste
    zurueck; ValueError, wenn nichts zu kaufen oder zu reservieren ist."""
    eigen = {w["item"]: w["eigen"] for w in erg.get("wagen") or []}
    rezept = {w["item"] for w in erg.get("wagen") or [] if w.get("rezept")}
    rows = []
    for z in zeilen:
        z = dict(z, aus_lager=max(0, int(z["aus_lager"] if z.get("aus_lager") is not None else eigen.get(z["item"], 0))))
        if (z.get("menge") or 0) > 0 or z["aus_lager"] > 0:
            rows.append(z)
    if not rows:
        raise ValueError("Nichts zu kaufen: Alle Zutaten liegen frei im Lager")
    wort = beruf_wort(erg["beruf"])
    if budget:
        vorschlag = "%s für %s (bis etwa %d)" % (wort, geld_text(budget), erg["bis"])
    else:
        vorschlag = "%s %d–%d" % (wort, erg["von"], erg["bis"])
    name = " ".join(str(name or "").split())[:60] or vorschlag[:60]
    lid = listen.lege_liste_an(con, "wagen", name, jetzt, besitzer=erg.get("besitzer") or "account", zweck="beruf", frist=frist or None,
                               herkunft="ziel:beruf:%s:%d:%d" % (erg["beruf"], erg["von"], erg["bis"]))
    fuer = "für %s %d–%d" % (wort, erg["von"], erg["bis"])
    for z in rows:
        listen.setze_zeile(con, lid, z["item"], jetzt, menge=z.get("menge") or 0, aus_lager=z["aus_lager"], kauflimit=z.get("kauflimit"),
                           weg=z.get("weg") or "kaufen", herkunft="ziel", notiz=("Rezept kaufen " + fuer) if z["item"] in rezept else fuer)
    listen.setze_vorhaben(con, lid, dict(art="beruf", beruf=erg["beruf"], charakter=erg.get("charakter"), von=erg["von"], bis=erg["bis"],
                                         ziel=ziel, budget=int(budget) if budget else None, vorschau=(erg.get("kosten") or {}).get("erwartet"),
                                         lernen=_lernen_kurz(erg), angelegt=jetzt))
    return lid


def _lernen_kurz(erg):
    """Was beim Lehrer oder Haendler zu lernen ist (ohne Item im AH): [dict(name, weg, kosten, ab)]."""
    return [dict(name=x["name"], weg=x["weg"], kosten=x["kosten"] or 0, ab=x["ab"]) for x in erg.get("lernen") or [] if x["weg"] in ("lehrer", "haendler")]


def geld_text(kupfer):
    from .. import geld
    return geld.text(kupfer)


def zeilen_aus(erg):
    """Die Zeilen fuer speichere aus einem Ergebnis von rechne: je Zutat die Fehlmenge, der eingeplante eigene Bestand bleibt
    zurueckgelegt."""
    return [dict(item=w["item"], menge=w["fehlt"], aus_lager=w["eigen"]) for w in erg.get("wagen") or []]


# ---------------------------------------------------------------------------
# Listen-Vorlage "Für Beruf leveln einkaufen" (S4 mit Robs Klarstellung zu S20/S21): Ziel-Skill oder Gold-Budget
# ---------------------------------------------------------------------------

ZIELE = ("300", "plus100", "rang", "gold")
ZIEL_WORT = {"300": "bis 300", "plus100": "+100", "rang": "bis zum nächsten Lehrer-Rang", "gold": "Gold-Budget"}
OBEN = LEHRER_RAENGE[-1]
BUDGET_SUCHE = 9              # hoechstens so viele Rechnungen, um zu finden, wie weit ein Gold-Budget reicht


def ziel_bis(ziel, rang):
    """Der Ziel-Skill zu einer Vorlage: "300", "plus100" (hoechstens 300), "rang" (naechster Lehrer-Rang ueber dem Skill)."""
    rang = int(rang or 1)
    if ziel == "plus100":
        return min(OBEN, rang + 100)
    if ziel == "rang":
        return next((r for r in LEHRER_RAENGE if r > rang), OBEN)
    return OBEN


def verfuegbar(con, konfig):
    """Gold fuer Kaeufe: Gold aller Charaktere minus eiserne Reserve (auswertung\\reserve.py). Gibt dict(verfuegbar, gold, reserve)
    zurueck; verfuegbar None, wenn kein Goldstand bekannt ist oder das Modul fehlt."""
    try:
        from . import reserve
    except ImportError:
        return dict(verfuegbar=None, gold=None, reserve=None)
    try:
        if hasattr(reserve, "lage"):
            d = reserve.lage(con, konfig)
            return dict(verfuegbar=None if d.get("gold") is None else int(d["verfuegbar"]), gold=d.get("gold"), reserve=d.get("reserve"))
        return dict(verfuegbar=int(reserve.verfuegbar_kupfer(con, konfig)), gold=None, reserve=reserve.reserve_kupfer(konfig))
    except Exception:
        return dict(verfuegbar=None, gold=None, reserve=None)


def kostenkurve(erg):
    """Geschaetzte Kosten bis zu jedem Skill des Wegs: {erreichter Skill: (gut, erwartet, schlecht)} in Kupfer, mit dem billigsten
    Stueckpreis, ohne eigenen Bestand, Lernkosten beim ersten Gebrauch. Nur fuer die Suche, wie weit ein Budget reicht (reicht_bis);
    die Kosten selbst rechnet rechne. Endet am ersten Skill ohne Rezept."""
    aus, gut, erw, fest = {}, 0.0, 0.0, 0.0
    gelernt = set()
    weiter = erg["von"]
    for st in erg["schritte"]:
        if st["von"] != weiter:
            break                                   # Luecke: weiter geht es nicht
        r = st["rezept"]
        netto = max(0, r["netto"])
        if r["weg"] != "bekannt" and r["zauber"] not in gelernt:
            gelernt.add(r["zauber"])
            gut, erw, fest = gut + (r["fix"] or 0), erw + (r["fix"] or 0), fest + (r["fix"] or 0)
        mu = var = 0.0
        for s in range(st["von"], st["bis"]):
            p = chance(s, r["gelb"], r["grau"], r["orange"]) or 1.0
            mu, var = mu + 1 / p, var + (1 - p) / (p * p)
            gut, erw = gut + netto, erw + netto / p
            n = s - st["von"] + 1
            aus[s + 1] = (int(gut), int(erw), int(fest + netto * max(n, math.ceil(mu + Z_SCHLECHT * math.sqrt(var) - 1e-9))))
        fest += netto * st["herstellungen"]["schlecht"]
        weiter = st["bis"]
    return aus


def _aus_kurve(kurve, i, budget, faktor, von):
    best = von
    for s in sorted(kurve):
        if kurve[s][i] * faktor <= budget:
            best = s
        else:
            break
    return best


def reicht_bis(con, konfig, markt, beruf, von, charakter, jetzt, budget, oben=OBEN, voll=None, bd=None):
    """Wie weit ein Gold-Budget reicht (Klarstellung zu S20, Punkt 3): der hoechste Skill, dessen erwartete Kosten (rechne: Zukauf
    plus Lernen, eigener Bestand abgezogen) ins Budget passen, gesucht mit hoechstens BUDGET_SUCHE Rechnungen. Die Spanne (gut,
    schlecht: viele bzw. wenige Punkte je Herstellung) kommt aus der Kostenkurve, auf die echten Kosten bis oben umgerechnet.
    voll: fertiges rechne(von, oben); bd: fertiges listen.bedarf. Gibt dict(bis, gut, schlecht, erg, ganz, budget) zurueck: erg ist rechne fuer bis (None,
    wenn nicht ein Punkt ins Budget passt), ganz: das Budget reicht bis oben."""
    budget = max(0, int(budget))
    bd = listen.bedarf(con, konfig, jetzt) if bd is None else bd
    voll = voll if voll is not None else rechne(con, konfig, markt, beruf, von, oben, charakter, jetzt, bd=bd)
    kurve = kostenkurve(voll)
    if voll["luecken"]:
        oben = min(oben, voll["luecken"][0])
    ende = max(kurve) if kurve else None
    faktor = [1.0, 1.0, 1.0]
    if ende is not None and voll["kosten"]:
        for i, fall in enumerate(("gut", "erwartet", "schlecht")):
            if kurve[ende][i] > 0 and voll["kosten"][fall] > 0:
                faktor[i] = voll["kosten"][fall] / float(kurve[ende][i])

    def spanne(bis, erg=None):
        f = list(faktor)
        if erg is not None and erg["kosten"] and bis in kurve:       # am gefundenen Ergebnis umrechnen (eigener Bestand dort)
            for i, fall in enumerate(("gut", "erwartet", "schlecht")):
                if kurve[bis][i] > 0 and erg["kosten"][fall] > 0:
                    f[i] = erg["kosten"][fall] / float(kurve[bis][i])
        gut = max(bis, min(oben, _aus_kurve(kurve, 0, budget, f[0], von)))
        schlecht = min(bis, _aus_kurve(kurve, 2, budget, f[2], von))
        return gut, schlecht
    if not voll["schritte"] or ende is None:
        return dict(bis=von, gut=von, schlecht=von, erg=None, ganz=False, budget=budget)
    if not voll["luecken"] and voll["kosten"]["erwartet"] <= budget:
        return dict(bis=oben, gut=oben, schlecht=oben if voll["kosten"]["schlecht"] <= budget else spanne(oben, voll)[1], erg=voll, ganz=True, budget=budget)
    cache = {}

    def passt(b):
        if b not in cache:
            e = voll if (b == voll["bis"]) else rechne(con, konfig, markt, beruf, von, b, charakter, jetzt, bd=bd)
            cache[b] = (e, bool(e["schritte"]) and not e["luecken"] and e["kosten"]["erwartet"] <= budget)
        return cache[b]
    lo, hi = von, (oben + 1 if voll["luecken"] else oben)       # lo passt (kein Punkt), hi passt nicht
    probe = min(hi - 1, max(lo + 1, _aus_kurve(kurve, 1, budget, faktor[1], von)))
    schritt = max(2, (oben - von) // 25)
    rufe = 0
    # Erst einklammern: vom geschaetzten Skill aus mit wachsenden Schritten, bis ein Ergebnis passt und eins nicht ...
    ok = passt(probe)[1]
    rufe += 1
    if ok:
        lo = probe
    else:
        hi = probe
    richtung = ok
    while rufe < BUDGET_SUCHE and hi - lo > 1:
        probe = probe + schritt if richtung else probe - schritt
        if probe <= lo or probe >= hi:
            break
        schritt *= 2
        ok = passt(probe)[1]
        rufe += 1
        if ok:
            lo = probe
        else:
            hi = probe
        if ok != richtung:
            break
    # ... dann halbieren
    while rufe < BUDGET_SUCHE and hi - lo > 1:
        mitte = (lo + hi) // 2
        if passt(mitte)[1]:
            lo = mitte
        else:
            hi = mitte
        rufe += 1
    # Flache Stellen (Punkte aus eigenem Bestand kosten nichts): ein paar Punkte weiter kann es noch passen
    for _ in range(3):
        if lo + 1 >= hi or not passt(lo + 1)[1]:
            break
        lo += 1
    erg = cache[lo][0] if lo in cache else None
    gut, schlecht = spanne(lo, erg)
    return dict(bis=lo, gut=gut, schlecht=schlecht, erg=erg, ganz=False, budget=budget)


def rueckverkauf_posten(markt, erg, jetzt=None):
    """Die Produkte, die auf dem erwarteten Weg uebrig bleiben, je mit rueck_posten; groesster Wert zuerst."""
    if not erg or not erg.get("schritte"):
        return []
    aus = []
    for p, n in _bedarf(erg, "erwartet")[1].items():
        x = rueck_posten(markt.zeile(p), n, jetzt)
        x["item"] = x.get("item") or p
        aus.append(x)
    return sorted(aus, key=lambda x: (-x["wert"], str(x["item"])))


def rueckverkauf(markt, erg):
    """Vorsichtiger Erloes der Produkte, die auf dem erwarteten Weg uebrig bleiben (O5: eigene Zeile, nicht abgezogen): im AH
    hoechstens der eigene Anteil an dem, was in VERKAUF_TAGE Tagen verkauft wird, der Rest an den Haendler (verkaufswert)."""
    return sum(x["wert"] for x in rueckverkauf_posten(markt, erg))


def spalte(markt, ziel, erg, reichweite=None, jetzt=None):
    """Eine Spalte der Vorschau (Tabelle im Plan, Abschnitt 6) aus einem Ergebnis von rechne. rueck_posten: die Produkte im
    Rueckverkauf (rueck_posten), rueck_unsicher: der Teil davon mit duennem, altem oder geschaetztem Preis (ueber dem Haendlerwert)."""
    k = erg.get("kosten") or dict(gut=0, erwartet=0, schlecht=0)
    rezepte = len(erg.get("lernen") or [])
    posten = rueckverkauf_posten(markt, erg, jetzt)
    return dict(ziel=ziel, wort=ZIEL_WORT.get(ziel, ziel), von=erg["von"], bis=erg["bis"], erg=erg, kosten=k,
                mats=max(0, (erg.get("zukauf") or 0) - (erg.get("rezepte_ah") or 0)), lager=erg.get("eigen_wert") or 0, rezepte=rezepte,
                rezepte_kosten=(erg.get("lernkosten") or 0) + (erg.get("rezepte_ah") or 0), rueckverkauf=sum(x["wert"] for x in posten),
                rueck_posten=posten, rueck_unsicher=sum(x["wert"] - x["haendler"] for x in posten if x["unsicher"]),
                schritte=len(erg.get("schritte") or []), herstellungen=(erg.get("herstellungen") or {}).get("erwartet") or 0,
                luecken=len(erg.get("luecken") or []), ohne_angebot=erg.get("ohne_angebot") or 0, reichweite=reichweite)


def vorschau(con, konfig, markt, charakter, beruf, jetzt, ziel="300", budget=None):
    """Die Vorschau vor dem Anlegen: fuer den Charakter im Beruf die Ziele "bis 300", "+100" und "bis zum naechsten Lehrer-Rang"
    nebeneinander (gleiche Ziele nur einmal), beim Gold-Budget dazu, wie weit es reicht. Ein Gold-Budget ist nie groesser als das
    Verfuegbare (Gold minus eiserne Reserve): Es wird darauf gekuerzt, und die Hinweise sagen es. Gibt dict(rang, hoechst, von,
    spalten[spalte], gewaehlt (die Spalte des gewaehlten Ziels oder None), gold (verfuegbar), budget (das geltende), hinweise) zurueck."""
    rang, hoechst = charakter_skill(con, charakter, beruf)
    von = int(rang or 1)
    gold = verfuegbar(con, konfig)
    aus = dict(rang=rang, hoechst=hoechst, von=von, spalten=[], gewaehlt=None, gold=gold, budget=None, hinweise=[])
    if von >= OBEN:
        aus["hinweise"].append("Der Beruf steht schon bei %d; es gibt nichts mehr zu leveln." % von)
        return aus
    bd = listen.bedarf(con, konfig, jetzt)
    voll = rechne(con, konfig, markt, beruf, von, OBEN, charakter, jetzt, bd=bd)
    gesehen = {}
    for z in ("300", "plus100", "rang"):
        b = ziel_bis(z, von)
        if b in gesehen:
            if z == ziel:
                aus["gewaehlt"] = gesehen[b]
            continue
        sp = spalte(markt, z, voll if b == OBEN else rechne(con, konfig, markt, beruf, von, b, charakter, jetzt, bd=bd), jetzt=jetzt)
        gesehen[b] = sp
        aus["spalten"].append(sp)
        if z == ziel:
            aus["gewaehlt"] = sp
    if ziel == "gold":
        b = max(0, int(budget or 0))
        if gold["verfuegbar"] is not None and b > gold["verfuegbar"]:
            aus["hinweise"].append("Das Budget ist größer als dein verfügbares Gold (%s: Gold aller Charaktere minus eiserne Reserve). "
                                   "Gerechnet ist mit %s." % (geld_text(gold["verfuegbar"]), geld_text(gold["verfuegbar"])))
            b = gold["verfuegbar"]
        aus["budget"] = b
        if b <= 0:
            aus["hinweise"].append("Ohne Gold-Budget lässt sich nichts einkaufen.")
        else:
            r = reicht_bis(con, konfig, markt, beruf, von, charakter, jetzt, b, voll=voll, bd=bd)
            if r["erg"] is not None:
                sp = spalte(markt, "gold", r["erg"], reichweite=r, jetzt=jetzt)
                aus["spalten"].append(sp)
                aus["gewaehlt"] = sp
            else:
                aus["hinweise"].append("%s reichen nicht für einen Skillpunkt." % geld_text(b))
    g = aus["gewaehlt"]
    if g is not None and ziel != "gold" and gold["verfuegbar"] is not None and g["kosten"]["erwartet"] > gold["verfuegbar"]:
        aus["hinweise"].append("Dein verfügbares Gold reicht dafür nicht: erwartet %s, verfügbar %s (Gold aller Charaktere minus eiserne "
                               "Reserve). Es fehlen %s." % (geld_text(g["kosten"]["erwartet"]), geld_text(gold["verfuegbar"]),
                                                          geld_text(g["kosten"]["erwartet"] - gold["verfuegbar"])))
    return aus


def rest_neu(con, konfig, markt, liste_id, jetzt):
    """Fortschritt (S4 Punkt 4): Die Liste eines Berufs-Vorhabens rechnet den Rest ab dem heutigen Skill neu (Skill aus den
    Charakterdaten, Berufe.lua/FojjiCore). Was die Liste schon zuruecklegt, zaehlt dabei als frei (rechne ohne_liste), gekaufte und
    im Lager liegende Zutaten also als Bestand. Je Zeile: menge = schon gekauft + was jetzt noch fehlt (die Zuteilung der Kaeufe
    bleibt), aus_lager = eingeplanter Bestand ohne das Gekaufte; Zeilen, die der Rest nicht mehr braucht, behalten nur das
    Gekaufte; neue Zutaten kommen als Zeilen dazu. Das Vorhaben merkt von (neu), rest (erwartete Kosten) und neu_gerechnet.
    Gibt dict(von, bis, fertig, erg, geaendert) zurueck; ValueError ohne Vorhaben."""
    v = listen.vorhaben(con, liste_id)
    l = con.execute("SELECT * FROM liste WHERE id=?", (int(liste_id),)).fetchone()
    if not v or l is None or l["geloescht"] is not None or v.get("art") != "beruf":
        raise ValueError("Diese Liste hat kein Berufs-Vorhaben")
    rang, _ = charakter_skill(con, v.get("charakter"), v["beruf"]) if v.get("charakter") else (None, None)
    von = max(int(v.get("von_neu") or v["von"]), int(rang or 0))
    bis = int(v["bis"])
    if von >= bis:
        v.update(von_neu=von, rest=0, neu_gerechnet=jetzt)
        listen.setze_vorhaben(con, liste_id, v)
        return dict(von=von, bis=bis, fertig=True, erg=None, geaendert=0)
    erg = rechne(con, konfig, markt, v["beruf"], von, bis, v.get("charakter"), jetzt, ohne_liste=int(liste_id))
    zut = listen.zuteilung(con, jetzt)
    alte = {z["item"]: z for z in listen.zeilen(con, liste_id)}
    wort = beruf_wort(v["beruf"])
    fuer = "für %s %d–%d" % (wort, v["von"], bis)
    geaendert = 0
    neu = {w["item"]: w for w in erg["wagen"]}
    for item, w in neu.items():
        z = alte.get(item)
        gek = int(((zut.get(z["id"]) or {}).get("gekauft") or 0)) if z else 0
        felder = dict(menge=gek + w["fehlt"], aus_lager=max(0, w["eigen"] - gek))
        if z is None:
            if not felder["menge"] and not felder["aus_lager"]:
                continue
            felder.update(weg="kaufen", herkunft="ziel", notiz=("Rezept kaufen " + fuer) if w.get("rezept") else fuer)
        elif (z["menge"] or 0) == felder["menge"] and (z["aus_lager"] or 0) == felder["aus_lager"]:
            continue
        listen.setze_zeile(con, liste_id, item, jetzt, **felder)
        geaendert += 1
    for item, z in alte.items():
        if item in neu:
            continue
        gek = int(((zut.get(z["id"]) or {}).get("gekauft") or 0))
        if (z["menge"] or 0) != gek or (z["aus_lager"] or 0):
            listen.setze_zeile(con, liste_id, item, jetzt, menge=gek, aus_lager=0)
            geaendert += 1
    v.update(von_neu=von, rest=(erg.get("kosten") or {}).get("erwartet"), neu_gerechnet=jetzt, lernen=_lernen_kurz(erg))
    listen.setze_vorhaben(con, liste_id, v)
    return dict(von=von, bis=bis, fertig=False, erg=erg, geaendert=geaendert)
