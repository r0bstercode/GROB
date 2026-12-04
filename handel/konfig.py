"""Einstellungen laden. Pfade stehen nur in einstellungen.toml, nicht im Code."""

import hashlib
import tomllib
from pathlib import Path

PROJEKT = Path(__file__).resolve().parent.parent
EINSTELLUNGEN = PROJEKT / "einstellungen.toml"


def installiert():
    """Wahr im gebauten Programm (Setup-Installation, PyInstaller: sys.frozen); falsch beim Start aus dem Quelltext. Die eine
    Quelle fuer Hinweise nach Installationsart: Installierte Nutzer haben keine Konsole und keinen Projektordner, ihnen zeigen
    die Texte das Startmenue, das Setup und die Knoepfe der Seite Einrichtung statt Entwicklerbefehlen."""
    import sys
    return bool(getattr(sys, "frozen", False))


def befehl(text):
    """Ein Befehl fuer Hinweise, je nach Installationsart: „python -m handel <text>“ aus dem Quelltext, „GROB-Konsole.exe <text>“
    im gebauten Programm (dort gibt es kein python)."""
    return "„%s %s“" % ("GROB-Konsole.exe" if installiert() else "python -m handel", text)

# Vorgaben fuer jeden Spieler: nur allgemeine Rechenschwellen, kein Markt, kein Haus, keine Frist und kein Beruf eines bestimmten
# Spielers. Was zum eigenen Markt gehoert ([pfade], [markt], bei Schalter 2 auch [quellen] region/haus), traegt
# "python -m handel einrichten" in einstellungen.toml ein; fehlt es, sagt aus_text das in einem Satz.
STANDARD = {
    "pfade": {"wow": "", "account": ""},
    "markt": {"realm": "", "region": "", "tsm_realm": "", "ohne_tsm": False, "ergaenzen": False},
    "sammler": {
        "takt_sekunden": 5,
        "ruhe_sekunden": 2,
        "luecke_minuten": 75,
        "luecke_tag_stunden": 26,
        "anker_items": ["i:14047", "i:12360"],
    },
    "status": {"port": 8765},
    "sicherung": {"staende": 3, "wochen": 0, "monate": 0, "umbau_tage": 14},
    # Verdichtung alter Stundenwerte (handel\daten\verdichtung.py), einmal am Tag im Sammler.
    "verdichtung": {"an": True, "tage": 90},
    "besuch": {
        "schwelle_kupfer_je_minute": 5000,
        "mindestwert_kupfer": 30000,
        "minuten_wechsel": 1.0,
        "minuten_post": 1.0,
        "minuten_scan": 0.5,
        "minuten_je_einstellung": 0.3,
        "minuten_haendler": 2.0,
        "sekunden_je_herstellung": 3.0,
    },
    "liquide": {"verkaeufe_pro_tag_min": 5, "verkaufsquote_min": 0.40},
    "order": {
        "abschlag_delle": 0.85,
        "ausreisser": 0.75,
        "akt_min": 0.90,
        "marge_min": 0.10,
        "gewinn_je_order_min": 20000,
        "anteil_tagesmenge": 0.10,
        "auktionen_min": 5,
        "je_item_hoechstens": 300000,
        "einsatz_ohne_eigene_verkaeufe": 100000,
        "realm_region_min": 0.60,
        "realm_region_max": 1.55,
    },
    "papier": {"startkapital": 2000000, "besuch_stunde": 19, "raus_nach_tagen": 10},
    "alarm": {
        "an": False,
        "nur_wenn_wow_laeuft": False,
        "hoechstens_je_tag": 3,
        "abstand_minuten": 60,
        "preis_hoechstens_minuten": 75,
        "ruhezeiten": [],
    },
    # update_pruefung (IN7): einmal am Tag bei GitHub nach einer neuen Fassung von GROB fragen (handel\updatepruefung.py, nur
    # die eine Adresse netz.UPDATE_ADRESSE); unabhaengig von Schalter 2.
    "schalter": {"lokale_ki": False, "oeffentliche_quellen": False, "cloud_anbieter": False, "update_pruefung": True},
    "quellen": {
        "anbieter": "foreverah",
        "region": "",          # Pflicht nur mit Schalter 2 (oeffentliche_quellen), wie haus
        "ruleset": 2,          # bei Forever haben alle bekannten Haeuser Ruleset 2
        "haus": 0,
        "uebersicht_minuten": 55,
        "orderbuch_tage": 30,
        "erste_runde": 30,
        "start_items": [],
        "start_rezepte": [],
        "raidkorb_vorschlag": [],
        "vorrat_items": [],
        # Ankeritems fuer die Plausibilitaetspruefung der oeffentlichen Marktdaten. Leer: wie [sammler] anker_items.
        "anker_items": [],
    },
    # Berufe, fuer die das Programm Herstellung rechnet (englische Namen wie im Spiel). Leer: die Herstellungsberufe der eigenen Charaktere.
    "herstellung": {"berufe": []},
    # Kein budget_kupfer mehr (S20/S21, 03.12.2026): verfuegbar ist das Gold aller Charaktere minus eiserne Reserve
    # (handel\auswertung\reserve.py). Alte Dateien mit budget_kupfer scheitern nicht (VERALTET, _veraltet).
    "investition": {"rezepte": [], "raid_zuerst": True, "eigene_rezepte": True, "kandidaten_hoechstens": 40, "charakter": ""},
    # vorlage: Name aus vorlagen.toml. Leer: abgeleitet aus der Klasse des Hauptcharakters; passt nichts, gibt es keinen Vorrat.
    "versorgung": {"frist": "", "vorlage": "", "frist_nah_tage": 10, "billig_grenze_kupfer": 100000, "guenstig_unter": 0.05, "teuer_ueber": 0.10, "vergleich_tage": 14,
                   "hort_perzentil": 10, "hort_mindesttage": 7},
    # Fertig kaufen oder selbst herstellen (handel\auswertung\herstellweg.py, S10): der andere Weg gilt erst, wenn er um mindestens
    # wechsel_anteil (vom teureren Weg) und mindestens wechsel_kupfer billiger ist; herstellzeit_kupfer: Wert der Zeit je Herstellung.
    "herstellen_oder_kaufen": {"wechsel_anteil": 0.05, "wechsel_kupfer": 5000, "herstellzeit_kupfer": 0},
    # Budget-Toepfe (handel\auswertung\listen.budget), je optional: 0 = ohne Obergrenze. Standard: Versorgung unbegrenzt.
    # eiserne_reserve_kupfer (S21): Gold aller Charaktere zusammen, unter das keine Kaufempfehlung fuehrt, auch nicht fuer den
    # Raidvorrat (O10); 0 = keine. freie_reserve_kupfer ist der alte Name derselben Zahl (VERALTET): Steht nur er in der Datei,
    # gilt sein Wert; nach dem Laden tragen beide Schluessel denselben Wert (handel\auswertung\reserve.py liest die Reserve).
    "budget": {"versorgung_kupfer": 0, "berufe_kupfer": 0, "eiserne_reserve_kupfer": 0},
    # Vergleichsmaerkte (handel\sammler\vergleich.py). Ohne eingetragene Maerkte wird nichts geholt.
    "vergleich": {"an": True, "maerkte": [], "items_zusatz": [], "buch_items": [], "referenz_tage": 7, "sekunden_je_runde": 150,
                  "erinnern_nach_tagen": 28},
    # Symbol im Infobereich von Windows (handel\tray.py), solange der Sammler laeuft.
    # seite: die Seiten im Browser (127.0.0.1:[status] port); false = kein Port offen, GROB haelt im Hintergrund nur Daten.lua
    # frisch (GS9). Voreinstellung wie bisher an.
    # art: womit die Seiten aufgehen (Symbol im Infobereich, Start.cmd): "programm" = eigenes Fenster (handel\programmfenster.py,
    # O1 vom 03.12.2026), "browser" = Standardbrowser wie bisher.
    "fenster": {"tray": True, "seite": True, "art": "programm"},
    # Sprache der Texte in Daten.lua (handel\sprache.py): "auto" = wie der Client (textLocale in WTF\Config.wtf; deDE deutsch,
    # sonst englisch), "de" oder "en" fest. Die Seite bleibt deutsch.
    "spiel": {"sprache": "auto"},
    # Wirtschaftsengine (handel/auswertung/engine). umfang "alles": jedes Item im Bestand, jedes eigene Rezept, die besten Wetten
    # (Rollout 1.12.2026); "einheiten": nur die eingetragenen (MVP). risiko "mutig" halbiert lambda und erlaubt unsichere kleine Empfehlungen.
    "engine": {"an": True, "horizont_tage": 7, "lambda": 1.0, "wesentlich_kupfer": 5000, "wesentlich_kupfer_auto": 10000, "wesentlich_anteil": 0.02, "hysterese_sigma": 0.5,
               "anteil_absatz": 0.10, "einheiten": [], "rezept_besitzer": {}, "risiko": "mutig", "umfang": "alles", "wetten": 10,
               "wette_kandidaten": 40, "wette_min_absatz": 3.0, "unsicher_anteil": 0.34,
               "wette_anteil_topf": 0.25, "wette_anteil_markt": 0.10, "anteil_absatz_zukauf": 0.05, "wette_max_einsatz_kupfer": 250000},
}

# Alte Schluessel, die nicht mehr in der Vorlage stehen, aber in alten Dateien geduldet werden und nach dem Laden immer da sind
# (fuer Leser, die noch nicht auf handel\auswertung\reserve.py umgestellt sind). Wert = Vorgabe, wenn die Datei ihn nicht nennt.
VERALTET = {"investition": {"budget_kupfer": 300000}, "budget": {"freie_reserve_kupfer": 0}}

RE_KENNUNG =r"[a-z]{2}-\d{1,2}-\d{1,4}"


class KonfigFehler(ValueError):
    pass


class KonfigFehlt(KonfigFehler):
    """Es gibt noch keine einstellungen.toml (neuer Nutzer). Der Text sagt, was zu tun ist."""


FEHLT_TEXT = ("Es gibt noch keine einstellungen.toml. Bitte einmal „python -m handel einrichten“ ausführen: Das Programm sucht dann "
              "den Spielordner, den Account und den Markt und legt die Datei an.")
FEHLT_TEXT_INSTALLIERT = ("Es gibt noch keine einstellungen.toml. Bitte GROB im Startmenü öffnen: Beim ersten Start sucht GROB den "
                          "Spielordner, den Account und den Markt und legt die Datei an.")


def fehlt_text():
    """Der Satz fuer eine fehlende einstellungen.toml, je nach Installationsart (installiert)."""
    return FEHLT_TEXT_INSTALLIERT if installiert() else FEHLT_TEXT


def _zeige_text():
    """Wo man sieht, welche Werte GROB im Spielordner findet: der Befehl aus dem Quelltext, die Seite im gebauten Programm."""
    if installiert():
        return "Die Seite Einrichtung (GROB im Startmenü öffnen) zeigt"
    return "„python -m handel einrichten --zeige“ zeigt"


class Konfig:
    def __init__(self, werte, text, pfad, daten_ordner=None):
        self.werte = werte
        self.text = text
        self.sha256 = hashlib.sha256(text.encode("utf8")).hexdigest()
        self.pfad = Path(pfad)
        self.daten = Path(daten_ordner) if daten_ordner else PROJEKT / "daten"
        self.hinweise = []           # Saetze zu alten Schluesseln, die geduldet werden (aus_text, _veraltet)

    def __getitem__(self, abschnitt):
        return self.werte[abschnitt]

    def mit(self, abschnitt, name, wert):
        """Eine Kopie mit einem geaenderten Wert, fuer ein Replay mit anderer Schwelle. Die Fassung traegt die Aenderung im Kennzeichen."""
        import copy
        k = Konfig(copy.deepcopy(self.werte), self.text + "\n# Replay: [%s] %s = %r\n" % (abschnitt, name, wert), self.pfad, self.daten)
        k.werte[abschnitt][name] = wert
        k.hinweise = list(self.hinweise)
        return k

    def uebernimm(self, andere):
        """Uebernimmt die Werte einer neu gelesenen Fassung. Pfade und Port wirken erst nach einem Neustart."""
        self.werte = andere.werte
        self.text = andere.text
        self.sha256 = andere.sha256
        self.hinweise = list(getattr(andere, "hinweise", []))

    # ---- abgeleitete Pfade ----
    @property
    def db_pfad(self):
        return self.daten / "handel.sqlite"

    @property
    def berichte(self):
        """Ordner fuer Stand.md, stand.json und Fragen. Im Betrieb der Ordner berichte im Projekt, in Tests neben der Testdatenbank."""
        return PROJEKT / "berichte" if self.daten == PROJEKT / "daten" else self.daten / "berichte"

    @property
    def wow(self):
        return Path(self.werte["pfade"]["wow"])

    @property
    def preisdatei(self):
        return self.wow / "Interface" / "AddOns" / "TradeSkillMaster_AppHelper" / "AppData.lua"

    @property
    def sv_ordner(self):
        return self.wow / "WTF" / "Account" / self.werte["pfade"]["account"] / "SavedVariables"

    @property
    def tsm_sv(self):
        return self.sv_ordner / "TradeSkillMaster.lua"

    @property
    def syndicator_sv(self):
        return self.sv_ordner / "Syndicator.lua"

    @property
    def fojji_sv(self):
        return self.sv_ordner / "FojjiCore.lua"

    @property
    def fishfry_sv(self):
        return self.sv_ordner / "FishFry.lua"

    @property
    def rezeptdatei(self):
        return self.wow / "Interface" / "AddOns" / "FojjiCore_Professions" / "Data" / "Recipes.lua"

    @property
    def addon_ordner(self):
        return self.wow / "Interface" / "AddOns" / "RobsHandel"

    @property
    def addon_daten_ordner(self):
        """Der Datenordner des Addons (VT1): Hier schreibt nur das Programm seine Daten.lua; ein Update des Addons fasst ihn nicht an."""
        return self.wow / "Interface" / "AddOns" / "RobsHandelDaten"

    @property
    def addon_sv(self):
        return self.sv_ordner / "RobsHandel.lua"

    @property
    def ereignisse(self):
        return self.pfad.parent / "ereignisse.toml"

    @property
    def beobachtung(self):
        return self.pfad.parent / "beobachtung.toml"


def _mische(standard, werte):
    """standard mit werte darueber. Fuer STANDARD kommen die veralteten Schluessel (VERALTET) als Vorgabe dazu, damit jede Konfig
    sie traegt, auch eine ohne aus_text gebaute (Tests)."""
    aus = _mische_rek(standard, werte)
    if standard is STANDARD:
        for abschnitt, alt in VERALTET.items():
            if isinstance(aus.get(abschnitt), dict):
                for k, v in alt.items():
                    aus[abschnitt].setdefault(k, v)
    return aus


def _mische_rek(standard, werte):
    aus = {}
    for k, v in standard.items():
        if isinstance(v, dict):
            aus[k] = _mische_rek(v, werte.get(k, {}) if isinstance(werte.get(k, {}), dict) else {})
        else:
            aus[k] = werte.get(k, v)
    for k, v in werte.items():
        if k not in aus:
            aus[k] = v
    return aus


def _ganze_zahl(werte, abschnitt, name, von, bis):
    w = werte[abschnitt][name]
    if isinstance(w, bool) or not isinstance(w, int) or not von <= w <= bis:
        raise KonfigFehler("[%s] %s muss eine ganze Zahl zwischen %d und %d sein" % (abschnitt, name, von, bis))


def ruhezeit(text):
    """Liest '23:00-07:00' als (Startminute, Endminute) des Tages. Gibt None zurueck, wenn der Text nicht passt."""
    import re
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*", text)
    if not m:
        return None
    h1, m1, h2, m2 = (int(x) for x in m.groups())
    if h1 > 24 or h2 > 24 or m1 > 59 or m2 > 59:
        return None
    return h1 * 60 + m1, h2 * 60 + m2


def frist_gueltig(text):
    """True, wenn text ein Datum JJJJ-MM-TT ist."""
    import datetime
    import re
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return False
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def aus_text(text, pfad=None, daten_ordner=None):
    """Prueft den Text einer einstellungen.toml und macht daraus eine Konfig."""
    try:
        roh = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise KonfigFehler("einstellungen.toml ist nicht lesbar: %s" % e) from None
    werte = _mische(STANDARD, roh)
    for abschnitt, standard in STANDARD.items():
        if not isinstance(werte[abschnitt], dict):
            raise KonfigFehler("[%s] muss ein Abschnitt sein" % abschnitt)
    for name in ("wow", "account"):
        if not isinstance(werte["pfade"][name], str) or not werte["pfade"][name]:
            raise KonfigFehler("In einstellungen.toml fehlt [pfade] %s" % name)
    fehlt = [name for name in ("realm", "region", "tsm_realm") if not isinstance(werte["markt"][name], str) or not werte["markt"][name].strip()]
    if fehlt:
        raise KonfigFehler("In einstellungen.toml fehlt der eigene Markt ([markt] %s). %s, "
                           "welche Werte das Programm in deinem Spielordner findet; bitte dort eintragen." % (", ".join(fehlt), _zeige_text()))
    _ganze_zahl(werte, "sammler", "takt_sekunden", 1, 3600)
    _ganze_zahl(werte, "sammler", "ruhe_sekunden", 0, 600)
    _ganze_zahl(werte, "sammler", "luecke_minuten", 61, 100000)
    _ganze_zahl(werte, "sammler", "luecke_tag_stunden", 25, 100000)
    _ganze_zahl(werte, "status", "port", 1024, 65535)
    _ganze_zahl(werte, "sicherung", "staende", 1, 365)
    _ganze_zahl(werte, "sicherung", "wochen", 0, 520)
    _ganze_zahl(werte, "sicherung", "monate", 0, 240)
    _ganze_zahl(werte, "sicherung", "umbau_tage", 0, 3650)
    _ganze_zahl(werte, "verdichtung", "tage", 75, 36500)
    if not isinstance(werte["verdichtung"]["an"], bool):
        raise KonfigFehler("[verdichtung] an muss true oder false sein")
    _ganze_zahl(werte, "besuch", "schwelle_kupfer_je_minute", 0, 10**9)
    _ganze_zahl(werte, "besuch", "mindestwert_kupfer", 0, 10**9)
    for name in ("minuten_wechsel", "minuten_post", "minuten_scan", "minuten_je_einstellung", "minuten_haendler", "sekunden_je_herstellung"):
        w = werte["besuch"][name]
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not 0 <= w <= 600:
            raise KonfigFehler("[besuch] %s muss eine Zahl zwischen 0 und 600 sein" % name)
    for name in ("an", "nur_wenn_wow_laeuft"):
        if not isinstance(werte["alarm"][name], bool):
            raise KonfigFehler("[alarm] %s muss true oder false sein" % name)
    _ganze_zahl(werte, "alarm", "hoechstens_je_tag", 0, 1000)
    _ganze_zahl(werte, "alarm", "abstand_minuten", 0, 100000)
    _ganze_zahl(werte, "alarm", "preis_hoechstens_minuten", 1, 100000)
    for abschnitt in ("liquide", "order", "papier"):
        for name, w in werte[abschnitt].items():
            if isinstance(w, bool) or not isinstance(w, (int, float)) or w < 0:
                raise KonfigFehler("[%s] %s muss eine Zahl ab 0 sein" % (abschnitt, name))
    for name in ("abschlag_delle", "ausreisser", "akt_min", "anteil_tagesmenge"):
        if not 0 < werte["order"][name] <= 1:
            raise KonfigFehler("[order] %s muss zwischen 0 und 1 liegen" % name)
    _ganze_zahl(werte, "order", "gewinn_je_order_min", 0, 10**9)
    _ganze_zahl(werte, "order", "je_item_hoechstens", 1, 10**9)
    _ganze_zahl(werte, "order", "einsatz_ohne_eigene_verkaeufe", 1, 10**9)
    _ganze_zahl(werte, "papier", "startkapital", 1, 10**10)
    _ganze_zahl(werte, "papier", "besuch_stunde", 0, 23)
    _ganze_zahl(werte, "papier", "raus_nach_tagen", 1, 365)
    ruhe = werte["alarm"]["ruhezeiten"]
    if not isinstance(ruhe, list) or not all(isinstance(r, str) and ruhezeit(r) is not None for r in ruhe):
        raise KonfigFehler("[alarm] ruhezeiten muss eine Liste von Zeitspannen sein, zum Beispiel ['23:00-07:00']")
    anker = werte["sammler"]["anker_items"]
    if not isinstance(anker, list) or not all(isinstance(a, str) for a in anker):
        raise KonfigFehler("[sammler] anker_items muss eine Liste von Item-Schluesseln sein")
    for name, w in werte["schalter"].items():
        if not isinstance(w, bool):
            raise KonfigFehler("[schalter] %s muss true oder false sein" % name)
    if werte["schalter"]["lokale_ki"] or werte["schalter"]["cloud_anbieter"]:
        # Fuer diese beiden Schalter gibt es keinen Code. Ein eingeschalteter Schalter waere wirkungslos und irrefuehrend.
        raise KonfigFehler("Die Schalter lokale_ki und cloud_anbieter muessen auf false stehen; nur oeffentliche_quellen ist gebaut")
    q = werte["quellen"]
    for name, von, bis in (("ruleset", 0, 99), ("haus", 0, 9999), ("uebersicht_minuten", 55, 100000), ("orderbuch_tage", 1, 3650), ("erste_runde", 1, 5000)):
        _ganze_zahl(werte, "quellen", name, von, bis)
    if q["anbieter"] != "foreverah" or not isinstance(q["region"], str) or (q["region"] and not q["region"].isalpha()):
        raise KonfigFehler("[quellen] anbieter muss 'foreverah' sein und region ein Kuerzel wie 'eu'")
    if werte["schalter"]["oeffentliche_quellen"] and (not q["region"] or not q["haus"]):
        # Ohne eigenes Haus wuessten die Abrufe nicht, welchen Markt sie holen sollen (frueher stand hier still ein fester Markt).
        raise KonfigFehler("Schalter 2 (oeffentliche_quellen) ist an, aber in einstellungen.toml fehlt das eigene Auktionshaus beim Anbieter "
                           "([quellen] %s). %s, welches Haus das Programm findet; bitte dort eintragen "
                           "oder den Schalter auf false stellen." % (", ".join(n for n in ("region", "haus") if not q[n]), _zeige_text()))
    for name in ("start_items", "start_rezepte", "vorrat_items"):
        if not isinstance(q[name], list) or not all(isinstance(x, str) for x in q[name]):
            raise KonfigFehler("[quellen] %s muss eine Liste von Namen sein" % name)
    if not isinstance(q["anker_items"], list) or not all(isinstance(x, str) for x in q["anker_items"]):
        raise KonfigFehler("[quellen] anker_items muss eine Liste von Item-Schluesseln sein, zum Beispiel ['i:12359']")
    berufe = werte["herstellung"]["berufe"]
    if not isinstance(berufe, list) or not all(isinstance(x, str) and x.strip() for x in berufe):
        raise KonfigFehler("[herstellung] berufe muss eine Liste von Berufsnamen sein, zum Beispiel ['Blacksmithing'], oder leer ([])")
    if not isinstance(q["raidkorb_vorschlag"], list) or not all(
            isinstance(x, list) and len(x) == 2 and isinstance(x[0], str) and isinstance(x[1], int) and not isinstance(x[1], bool) and x[1] > 0 for x in q["raidkorb_vorschlag"]):
        raise KonfigFehler("[quellen] raidkorb_vorschlag muss eine Liste aus [Name, Menge] sein")
    hinweise = _veraltet(roh, werte)
    if not isinstance(werte["investition"]["rezepte"], list) or not all(isinstance(x, str) for x in werte["investition"]["rezepte"]):
        raise KonfigFehler("[investition] rezepte muss eine Liste von Rezeptnamen sein")
    for name in ("raid_zuerst", "eigene_rezepte"):
        if not isinstance(werte["investition"][name], bool):
            raise KonfigFehler("[investition] %s muss true oder false sein" % name)
    _ganze_zahl(werte, "investition", "kandidaten_hoechstens", 0, 500)
    if not isinstance(werte["investition"]["charakter"], str):
        raise KonfigFehler("[investition] charakter muss ein Name sein")
    v = werte["versorgung"]
    if not isinstance(v["frist"], str) or (v["frist"] and not frist_gueltig(v["frist"])):
        raise KonfigFehler("[versorgung] frist muss ein Datum JJJJ-MM-TT sein, zum Beispiel '2026-12-07', oder leer ('')")
    if not isinstance(v["vorlage"], str):
        raise KonfigFehler("[versorgung] vorlage muss ein Name aus vorlagen.toml sein oder leer ('')")
    _ganze_zahl(werte, "versorgung", "frist_nah_tage", 0, 3650)
    _ganze_zahl(werte, "versorgung", "billig_grenze_kupfer", 0, 10**9)
    _ganze_zahl(werte, "versorgung", "vergleich_tage", 3, 365)
    _ganze_zahl(werte, "versorgung", "hort_perzentil", 0, 100)
    _ganze_zahl(werte, "versorgung", "hort_mindesttage", 1, 365)
    for name, bis in (("guenstig_unter", 1), ("teuer_ueber", 10)):
        w = v[name]
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not 0 <= w <= bis:
            raise KonfigFehler("[versorgung] %s muss eine Zahl zwischen 0 und %d sein (0,05 = 5 %%)" % (name, bis))
    hk = werte["herstellen_oder_kaufen"]
    if isinstance(hk["wechsel_anteil"], bool) or not isinstance(hk["wechsel_anteil"], (int, float)) or not 0 <= hk["wechsel_anteil"] <= 1:
        raise KonfigFehler("[herstellen_oder_kaufen] wechsel_anteil muss eine Zahl zwischen 0 und 1 sein (0,05 = 5 %)")
    _ganze_zahl(werte, "herstellen_oder_kaufen", "wechsel_kupfer", 0, 10**9)
    _ganze_zahl(werte, "herstellen_oder_kaufen", "herstellzeit_kupfer", 0, 10**9)
    for name in ("versorgung_kupfer", "berufe_kupfer", "eiserne_reserve_kupfer"):
        _ganze_zahl(werte, "budget", name, 0, 10**10)
    werte["budget"]["freie_reserve_kupfer"] = werte["budget"]["eiserne_reserve_kupfer"]
    _pruefe_vergleich(werte)
    _pruefe_engine(werte)
    for name in ("tray", "seite"):
        if not isinstance(werte["fenster"][name], bool):
            raise KonfigFehler("[fenster] %s muss true oder false sein" % name)
    if werte["fenster"]["art"] not in ("programm", "browser"):
        raise KonfigFehler("[fenster] art muss \"programm\" oder \"browser\" sein")
    if not isinstance(werte["spiel"], dict) or werte["spiel"].get("sprache") not in ("auto", "de", "en"):
        raise KonfigFehler("[spiel] sprache muss \"auto\", \"de\" oder \"en\" sein")
    k = Konfig(werte, text, pfad or EINSTELLUNGEN, daten_ordner)
    k.hinweise = hinweise
    return k


def _veraltet(roh, werte):
    """Alte Schluessel, die nicht scheitern duerfen (S20/S21). Gibt die Hinweise als Saetze zurueck (Konfig.hinweise).
    - [investition] budget_kupfer: geduldet und von der Rechnung nicht mehr gelesen (verfuegbar = Gold minus eiserne Reserve). Ein
      unbrauchbarer Wert wird durch die Vorgabe ersetzt, damit Leser, die noch nicht umgestellt sind, nicht scheitern.
    - [budget] freie_reserve_kupfer: alter Name der eisernen Reserve; steht nur er da, gilt sein Wert."""
    aus = []
    inv = roh.get("investition") if isinstance(roh.get("investition"), dict) else {}
    if "budget_kupfer" in inv:
        aus.append("[investition] budget_kupfer wird nicht mehr verwendet: Verfügbar ist das Gold aller Charaktere minus eiserne Reserve "
                   "([budget] eiserne_reserve_kupfer). Die Zeile kann weg.")
        w = werte["investition"]["budget_kupfer"]
        if isinstance(w, bool) or not isinstance(w, int) or w < 1:
            werte["investition"]["budget_kupfer"] = VERALTET["investition"]["budget_kupfer"]
    else:
        werte["investition"]["budget_kupfer"] = VERALTET["investition"]["budget_kupfer"]
    b = roh.get("budget") if isinstance(roh.get("budget"), dict) else {}
    if "freie_reserve_kupfer" in b:
        _ganze_zahl(werte, "budget", "freie_reserve_kupfer", 0, 10**10)
        if "eiserne_reserve_kupfer" not in b:
            werte["budget"]["eiserne_reserve_kupfer"] = werte["budget"]["freie_reserve_kupfer"]
            aus.append("[budget] freie_reserve_kupfer heißt jetzt eiserne_reserve_kupfer; der Wert gilt weiter.")
        elif b["freie_reserve_kupfer"] != b["eiserne_reserve_kupfer"]:
            aus.append("[budget] freie_reserve_kupfer und eiserne_reserve_kupfer stehen beide da; es gilt eiserne_reserve_kupfer.")
    return aus


def _pruefe_engine(werte):
    """[engine]: Zahlen in sinnvollen Bereichen, Einheiten als Liste von Namen, Rezeptbesitzer als Tabelle von Namen."""
    e = werte["engine"]
    if not isinstance(e["an"], bool):
        raise KonfigFehler("[engine] an muss true oder false sein")
    for name, von, bis in (("horizont_tage", 0.1, 60), ("lambda", 0, 5), ("wesentlich_anteil", 0, 1), ("hysterese_sigma", 0, 5), ("anteil_absatz", 0.001, 1),
                           ("anteil_absatz_zukauf", 0.001, 1)):
        w = e[name]
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not von <= w <= bis:
            raise KonfigFehler("[engine] %s muss eine Zahl zwischen %s und %s sein" % (name, von, bis))
    _ganze_zahl(werte, "engine", "wesentlich_kupfer", 0, 10**9)
    _ganze_zahl(werte, "engine", "wesentlich_kupfer_auto", 0, 10**9)
    _ganze_zahl(werte, "engine", "wette_max_einsatz_kupfer", 0, 10**10)
    for name, von, bis in (("wette_min_absatz", 0, 10**6), ("unsicher_anteil", 0.01, 1), ("wette_anteil_topf", 0.01, 1), ("wette_anteil_markt", 0.001, 1)):
        w = e[name]
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not von <= w <= bis:
            raise KonfigFehler("[engine] %s muss eine Zahl zwischen %s und %s sein" % (name, von, bis))
    _ganze_zahl(werte, "engine", "wetten", 0, 1000)
    _ganze_zahl(werte, "engine", "wette_kandidaten", 0, 5000)
    if e["risiko"] not in ("mutig", "vorsichtig"):
        raise KonfigFehler("[engine] risiko muss \"mutig\" oder \"vorsichtig\" sein")
    if e["umfang"] not in ("alles", "einheiten"):
        raise KonfigFehler("[engine] umfang muss \"alles\" oder \"einheiten\" sein")
    if not isinstance(e["einheiten"], list) or not all(isinstance(x, str) and x.strip() for x in e["einheiten"]):
        raise KonfigFehler("[engine] einheiten muss eine Liste von Rezept- oder Itemnamen sein (oder i:Nummer, r:Zauber)")
    if not isinstance(e["rezept_besitzer"], dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in e["rezept_besitzer"].items()):
        raise KonfigFehler("[engine] rezept_besitzer muss eine Tabelle { 'Name--GUID' = 'Name-Realm' } sein")


def _pruefe_vergleich(werte):
    """[vergleich]: jeder Markt ein echtes, fremdes Haus mit Schluessel, Kennung und Kurzname; Itemlisten aus Nummern."""
    import re
    v = werte["vergleich"]
    if not isinstance(v["an"], bool):
        raise KonfigFehler("[vergleich] an muss true oder false sein")
    _ganze_zahl(werte, "vergleich", "referenz_tage", 1, 60)
    _ganze_zahl(werte, "vergleich", "sekunden_je_runde", 30, 240)
    _ganze_zahl(werte, "vergleich", "erinnern_nach_tagen", 0, 3650)
    q = werte["quellen"]
    eigen = "%s-%s-%s" % (q["region"], q["ruleset"], q["haus"])
    if not isinstance(v["maerkte"], list):
        raise KonfigFehler("[vergleich] maerkte muss eine Liste sein")
    gesehen = set()
    for m in v["maerkte"]:
        if not (isinstance(m, dict) and isinstance(m.get("schluessel"), int) and not isinstance(m.get("schluessel"), bool) and m["schluessel"] > 0
                and isinstance(m.get("kennung"), str) and re.fullmatch(RE_KENNUNG, m["kennung"]) and isinstance(m.get("name"), str) and 0 < len(m["name"]) <= 24):
            raise KonfigFehler("[vergleich] maerkte: jeder Eintrag braucht schluessel (Zahl), kennung (wie 'eu-2-110') und name (hoechstens 24 Zeichen)")
        if m["kennung"] == eigen:
            raise KonfigFehler("[vergleich] maerkte: %s ist der eigene Markt und kein Vergleich" % eigen)
        if m["schluessel"] in gesehen:
            raise KonfigFehler("[vergleich] maerkte: Schluessel %d steht doppelt" % m["schluessel"])
        gesehen.add(m["schluessel"])
    for name in ("items_zusatz", "buch_items"):
        if not isinstance(v[name], list) or not all(isinstance(x, int) and not isinstance(x, bool) and x > 0 for x in v[name]):
            raise KonfigFehler("[vergleich] %s muss eine Liste von Item-Nummern sein" % name)


def lade(pfad=None, daten_ordner=None):
    pfad = Path(pfad or EINSTELLUNGEN)
    try:
        text = pfad.read_text(encoding="utf8")
    except FileNotFoundError:
        raise KonfigFehlt(fehlt_text()) from None
    except UnicodeDecodeError:
        raise KonfigFehler("einstellungen.toml ist nicht in UTF-8 gespeichert") from None
    if text.startswith("﻿"):
        text = text[1:]
    return aus_text(text, pfad, daten_ordner)
