"""Einrichtung (VT3): Suche in nachgebauten Spielordnern, mehrere Accounts, nichts gefunden, vorhandene Datei bleibt unberuehrt,
Start ohne einstellungen.toml gibt einen klaren Satz, die Vorlage traegt keine persoenlichen Werte. Kein Zugriff auf den echten
Spielordner, keine Registry, kein Netz (die Haeuserliste kommt aus der Probe ueber die Attrappe von netz.TRANSPORT)."""

import io
import json
import os
import shutil
import unittest
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path

from handel import __main__ as hauptm
from handel import einrichtung, netz
from handel import konfig as konfigm

from tests import hilfe

TSM_TEXT = """TradeSkillMasterDB = {
["r@PvP@internalData@csvSales"] = "itemString,stackSize",
["r@PvP@internalData@csvBuys"] = "itemString,stackSize",
["s@Test Eins - Horde - PvP@internalData@goldLog"] = "minute,copper",
["s@Test Zwei - Horde - PvP@internalData@goldLog"] = "minute,copper",
}
"""
APPDATA_TEXT = ('select(2, ...).LoadData("APP_INFO","Global",[[return {version=1}]])\n'
                'select(2, ...).LoadData("AUCTIONDB_NON_COMMODITY_DATA","PvP-Horde",[[return {downloadTime=1}]])\n'
                'select(2, ...).LoadData("AUCTIONDB_REGION_STAT","Forever-EU",[[return {downloadTime=1}]])\n')
ROBSHANDEL_TEXT = """RobsHandelDB = {
["bestand"] = {
["Test Eins"] = { ["realm"] = "", ["ident"] = { ["k"] = "PALADIN", ["f"] = "Horde" } },
["Test Drei"] = { ["ident"] = { ["f"] = "Horde" } },
},
["berufe"] = { ["Test Vier"] = {} },
}
"""


def _schreibe(pfad, text, mtime=None):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(text, encoding="utf8")
    if mtime:
        os.utime(pfad, (mtime, mtime))
    return pfad


def baue_spiel(wurzel, accounts=("KONTO",), tsm=True, appdata=True, robshandel=True, portal="EU", sprache="enUS"):
    """Ein nachgebauter Spielordner <wurzel>\\World of Warcraft\\_forever_ mit WTF, Config.wtf und SavedVariables."""
    wow = wurzel / "World of Warcraft" / "_forever_"
    (wow / "WTF" / "Account" / "SavedVariables").mkdir(parents=True)          # der kontoübergreifende Ordner ist kein Account
    _schreibe(wow / "WTF" / "Config.wtf", 'SET textLocale "%s"\nSET portal "%s"\n' % (sprache, portal))
    if appdata:
        _schreibe(wow / "Interface" / "AddOns" / "TradeSkillMaster_AppHelper" / "AppData.lua", APPDATA_TEXT)
    for a in accounts:
        sv = wow / "WTF" / "Account" / a / "SavedVariables"
        sv.mkdir(parents=True)
        if tsm:
            _schreibe(sv / "TradeSkillMaster.lua", TSM_TEXT)
        if robshandel:
            _schreibe(sv / "RobsHandel.lua", ROBSHANDEL_TEXT)
        (wow / "WTF" / "Account" / a / "93" / "Test-Fuenf" / "SavedVariables").mkdir(parents=True)
    return wow


class Ohne(unittest.TestCase):
    """Basis: eigener Ordner unter tests\\tmp; Registry und Laufwerke sind gesperrt (ein Zugriff waere ein Fehler)."""

    def setUp(self):
        self.ordner = hilfe.neuer_ordner("einrichtung")
        self.alt = (einrichtung._registry_orte, einrichtung._laufwerke)

        def verboten():
            raise AssertionError("Test darf weder Registry noch echte Laufwerke lesen")
        einrichtung._registry_orte = einrichtung._laufwerke = verboten

    def tearDown(self):
        einrichtung._registry_orte, einrichtung._laufwerke = self.alt
        shutil.rmtree(self.ordner, ignore_errors=True)

    def orte(self, *namen):
        return [(self.ordner / n / "World of Warcraft", "gefunden am üblichen Installationsort") for n in namen]

    def befehl(self, args, pfad, eingaben=(), orte=None):
        aus, antworten = [], list(eingaben)
        code = einrichtung.befehl(args, pfad=pfad, eingabe=lambda frage: antworten.pop(0) if antworten else "", ausgabe=aus.append,
                                  orte=self.orte("D") if orte is None else orte)
        return code, "\n".join(str(z) for z in aus)


class SucheTest(Ohne):
    def test_spielordner_an_zweitem_ort_und_direkt(self):
        wow = baue_spiel(self.ordner / "D")
        v = einrichtung.finde_wow(self.orte("C", "D"))
        self.assertEqual(v, {"wert": str(wow), "herkunft": "gefunden am üblichen Installationsort"})
        v = einrichtung.finde_wow([(wow, "angegeben")])                        # der Ordner _forever_ selbst
        self.assertEqual(v["wert"], str(wow))

    def test_nichts_gefunden(self):
        v = einrichtung.vorschlag(self.orte("C", "D"))
        for k in ("pfade.wow", "pfade.account", "markt.tsm_realm", "markt.realm", "markt.region", "quellen.region", "quellen.haus"):
            self.assertIsNone(v[k]["wert"], k)
            self.assertTrue(v[k]["herkunft"].startswith("unbekannt: bitte angeben"), k)
        self.assertEqual(v["charaktere"]["wert"], [])
        self.assertEqual(len(einrichtung.fehlende(v)), 5)                     # ohne Region und Haus beim Anbieter (nur Schalter 2)
        self.assertEqual(len(einrichtung.fehlende(v, auch_schalter2=True)), 7)    # alles ausser Ruleset (Vorgabe 2)

    def test_voller_vorschlag(self):
        wow = baue_spiel(self.ordner / "D")
        v = einrichtung.vorschlag(self.orte("D"))
        werte = {k: e["wert"] for k, e in v.items() if not isinstance(e["wert"], list)}
        self.assertEqual(werte, {"pfade.wow": str(wow), "pfade.account": "KONTO", "markt.tsm_realm": "PvP", "fraktion": "Horde",
                                 "markt.realm": "PvP-Horde", "markt.region": "Forever-EU", "quellen.region": "eu", "quellen.ruleset": 2,
                                 "quellen.haus": 113, "markt_schluessel": 21, "sprache": "enUS", "investition.charakter": "", "versorgung.vorlage": ""})
        self.assertEqual((v["herstellung.berufe"]["wert"], v["quellen.anker_items"]["wert"]), ([], []))       # leer = das Programm leitet ab
        self.assertEqual(v["markt.tsm_realm"]["herkunft"], "gefunden in TradeSkillMaster.lua")
        self.assertEqual(v["markt.realm"]["herkunft"], "gefunden in AppData.lua (TSM-App)")
        self.assertTrue(v["quellen.haus"]["herkunft"].startswith("abgeleitet aus"))
        chars = {c["name"]: (c["fraktion"], c["realm"]) for c in v["charaktere"]["wert"]}
        self.assertEqual(chars, {"Test Eins": ("Horde", "PvP"), "Test Zwei": ("Horde", "PvP"), "Test Drei": ("Horde", None),
                                 "Test Vier": (None, None), "Test Fuenf": (None, None)})

    def test_ohne_tsm_abgeleitet(self):
        """Ohne TSM und ohne Preisdatei: kein Realm (Forever nennt keinen); Region kommt aus Config.wtf, das Haus bleibt offen."""
        baue_spiel(self.ordner / "D", tsm=False, appdata=False)
        v = einrichtung.vorschlag(self.orte("D"))
        self.assertIsNone(v["markt.tsm_realm"]["wert"])
        self.assertEqual(v["fraktion"]["wert"], "Horde")
        self.assertEqual((v["markt.region"]["wert"], v["quellen.region"]["wert"]), ("Forever-EU", "eu"))
        self.assertTrue(v["markt.region"]["herkunft"].startswith("abgeleitet aus WTF\\Config.wtf"))
        self.assertIsNone(v["quellen.haus"]["wert"])

    def test_mehrere_accounts_juengste_robshandel(self):
        wow = baue_spiel(self.ordner / "D", accounts=("ALT", "NEU", "OHNE"))
        sv = wow / "WTF" / "Account"
        os.utime(sv / "ALT" / "SavedVariables" / "RobsHandel.lua", (1_700_000_000, 1_700_000_000))
        os.utime(sv / "NEU" / "SavedVariables" / "RobsHandel.lua", (1_800_000_000, 1_800_000_000))
        (sv / "OHNE" / "SavedVariables" / "RobsHandel.lua").unlink()
        os.utime(sv / "OHNE" / "SavedVariables" / "TradeSkillMaster.lua", (1_900_000_000, 1_900_000_000))   # jünger, aber ohne Addon
        v, namen = einrichtung.finde_account(wow)
        self.assertEqual((v["wert"], namen), ("NEU", ["ALT", "NEU", "OHNE"]))
        self.assertIn("jüngsten RobsHandel.lua", v["herkunft"])

    def test_mehrere_accounts_ohne_addon_juengste_savedvariables(self):
        wow = baue_spiel(self.ordner / "D", accounts=("A", "B"), robshandel=False)
        sv = wow / "WTF" / "Account"
        os.utime(sv / "A" / "SavedVariables" / "TradeSkillMaster.lua", (1_800_000_000, 1_800_000_000))
        os.utime(sv / "B" / "SavedVariables" / "TradeSkillMaster.lua", (1_700_000_000, 1_700_000_000))
        v, _ = einrichtung.finde_account(wow)
        self.assertEqual(v["wert"], "A")
        self.assertIn("jüngsten SavedVariables", v["herkunft"])

    def test_mehrere_realms_bleiben_offen(self):
        wow = baue_spiel(self.ordner / "D", robshandel=False)
        _schreibe(wow / "WTF" / "Account" / "KONTO" / "SavedVariables" / "TradeSkillMaster.lua", TSM_TEXT + '\n-- ["r@Normal@internalData@csvSales"]\n'
                  'X = { ["r@Normal@internalData@csvSales"] = "", ["s@Test Sechs - Alliance - Normal@internalData@goldLog"] = "" }\n')
        v = einrichtung.vorschlag(self.orte("D"))
        self.assertIsNone(v["markt.tsm_realm"]["wert"])
        self.assertIn("mehrere Realms", v["markt.tsm_realm"]["herkunft"])


class BefehlTest(Ohne):
    def test_schreibt_neue_datei_mit_herkunft(self):
        wow = baue_spiel(self.ordner / "D")
        pfad = self.ordner / "einstellungen.toml"
        code, text = self.befehl(["--ja"], pfad)
        self.assertEqual(code, 0, text)
        self.assertIn("Geschrieben", text)
        k = konfigm.lade(pfad)
        self.assertEqual((str(k.wow), k["pfade"]["account"]), (str(wow), "KONTO"))
        self.assertEqual(dict((n, k["markt"][n]) for n in ("realm", "region", "tsm_realm")), {"realm": "PvP-Horde", "region": "Forever-EU", "tsm_realm": "PvP"})
        self.assertEqual((k["quellen"]["region"], k["quellen"]["ruleset"], k["quellen"]["haus"]), ("eu", 2, 113))
        self.assertFalse(k["schalter"]["oeffentliche_quellen"])
        inhalt = pfad.read_text(encoding="utf8")
        self.assertIn("python -m handel einrichten", inhalt.splitlines()[0])
        self.assertNotIn("Vorlage ohne persönliche Werte", inhalt)                     # der Kopf der Vorlage bleibt draußen
        self.assertIn("tsm_realm = 'PvP'      # gefunden in TradeSkillMaster.lua", inhalt)
        self.assertIn("# Spielordner. Hier wird nur gelesen.", inhalt)                   # die Kommentare der Vorlage bleiben

    def test_vorhandene_datei_bleibt_unberuehrt(self):
        baue_spiel(self.ordner / "D")
        pfad = self.ordner / "einstellungen.toml"
        alt = "[pfade]\nwow = 'X:\\Spiel\\_forever_'\naccount = 'KONTO'\n[markt]\nrealm = 'PvP-Horde'\nregion = 'Forever-EU'\ntsm_realm = 'PvP'\n"
        pfad.write_bytes(alt.encode("utf8"))
        vorher = pfad.stat().st_mtime_ns
        for args in (["--ja"], [], ["--zeige"]):
            code, text = self.befehl(args, pfad)
            self.assertEqual(code, 0, text)
            self.assertIn("Ich ändere nichts", text)
            self.assertIn("[pfade] wow: in der Datei 'X:\\Spiel\\_forever_'", text)
            self.assertNotIn("[markt]", text)                                   # gleiche Werte werden nicht genannt
        self.assertEqual(pfad.read_bytes(), alt.encode("utf8"))
        self.assertEqual(pfad.stat().st_mtime_ns, vorher)

    def test_nichts_gefunden_schreibt_nichts(self):
        pfad = self.ordner / "einstellungen.toml"
        code, text = self.befehl(["--ja"], pfad, orte=self.orte("C"))
        self.assertEqual(code, 1)
        self.assertIn("Es fehlen noch Angaben", text)
        self.assertFalse(pfad.exists())
        code, text = self.befehl(["--zeige"], pfad, orte=self.orte("C"))
        self.assertEqual(code, 0)
        self.assertIn("Nur angezeigt, nichts geschrieben", text)
        self.assertFalse(pfad.exists())

    def test_fragt_nur_was_fehlt(self):
        """Ohne TSM und Preisdatei fehlen Realm, Markt und Haus. Der Spielordner wird nicht gefragt (gefunden)."""
        baue_spiel(self.ordner / "D", tsm=False, appdata=False)
        pfad = self.ordner / "einstellungen.toml"
        gefragt, antworten = [], ["PvP", "PvP-Horde", "keine Zahl", "113"]

        def eingabe(frage):
            gefragt.append(frage)
            return antworten.pop(0)
        aus = []
        code = einrichtung.befehl([], pfad=pfad, eingabe=eingabe, ausgabe=aus.append, orte=self.orte("D"))
        self.assertEqual(code, 0, "\n".join(aus))
        self.assertEqual(len(gefragt), 4)
        self.assertTrue(gefragt[0].startswith("Name des Realms"))
        self.assertIn("  Bitte eine Zahl.", aus)
        k = konfigm.lade(pfad)
        self.assertEqual((k["markt"]["tsm_realm"], k["markt"]["realm"], k["quellen"]["haus"]), ("PvP", "PvP-Horde", 113))

    def test_fragt_spielordner_und_sucht_dann_weiter(self):
        wow = baue_spiel(self.ordner / "Woanders")
        pfad = self.ordner / "einstellungen.toml"
        antworten = [str(wow.parent)]                       # der Nutzer nennt den Ordner darüber; _forever_ wird ergänzt
        aus = []
        code = einrichtung.befehl([], pfad=pfad, eingabe=lambda f: antworten.pop(0), ausgabe=aus.append, orte=self.orte("C"))
        self.assertEqual(code, 0, "\n".join(aus))
        k = konfigm.lade(pfad)
        self.assertEqual((str(k.wow), k["pfade"]["account"], k["quellen"]["haus"]), (str(wow), "KONTO", 113))

    def test_pflichtwerte_kommen_unveraendert_an(self):
        """Bedingung: Die eingesetzten Werte stehen genau so in der neuen Einrichtung (feste Probe; Robs einstellungen.toml liest kein Test)."""
        rob = {"pfade.wow": "C:\\Spiele (x86)\\World of Warcraft\\_forever_", "pfade.account": "KONTO", "markt.tsm_realm": "PvP",
               "markt.realm": "PvP-Horde", "markt.region": "Forever-EU", "quellen.region": "eu", "quellen.ruleset": 2, "quellen.haus": 113}
        self.assertEqual(set(rob), {"%s.%s" % (a, n) for a, n, _ in einrichtung.PFLICHT})
        v = {k: {"wert": w, "herkunft": "Probe"} for k, w in rob.items()}
        k = konfigm.aus_text(einrichtung.baue_text(v))
        self.assertEqual(einrichtung.unterschiede(v, k), [])
        for a, n, _ in einrichtung.PFLICHT:
            self.assertEqual(k[a][n], rob["%s.%s" % (a, n)], (a, n))


class VorlageTest(unittest.TestCase):
    def test_vorlage_ohne_persoenliche_werte(self):
        """Die Vorlage traegt keine Werte eines echten Spielers: keine Beispielnamen der Tests, keine Charakternamen aus den
        Speicherdateien unter tests\\daten und keinen Kontonamen aus der eigenen einstellungen.toml (beides nur, wo es sie gibt;
        die echten Namen stehen absichtlich nicht im Quelltext)."""
        text = einrichtung.VORLAGE.read_text(encoding="utf8")
        woerter = list(hilfe.BEISPIELNAMEN) + ["Program Files", "PvP-Horde", "Forever-EU", "Robs", "2026-12-07"]
        woerter += [echt.decode("utf8") for echt, _ in hilfe._echte_namen()]
        eigene = hilfe.HIER.parent / "einstellungen.toml"
        if eigene.is_file():
            import tomllib
            konto = tomllib.loads(eigene.read_text(encoding="utf8")).get("pfade", {}).get("account")
            if konto:
                woerter.append(konto)
        for wort in woerter:
            self.assertNotIn(wort, text, wort)

    def test_vorlage_kennt_alle_abschnitte(self):
        import tomllib
        roh = tomllib.loads(einrichtung.VORLAGE.read_text(encoding="utf8"))
        self.assertEqual(set(roh), set(konfigm.STANDARD))
        for abschnitt, werte in konfigm.STANDARD.items():
            self.assertEqual(set(roh[abschnitt]) - {"ohne_tsm", "ergaenzen"}, set(werte) - {"ohne_tsm", "ergaenzen"}, abschnitt)


class StartOhneDateiTest(unittest.TestCase):
    def setUp(self):
        self.alt = konfigm.EINSTELLUNGEN
        konfigm.EINSTELLUNGEN = hilfe.TMP / "gibt_es_nicht" / "einstellungen.toml"

    def tearDown(self):
        konfigm.EINSTELLUNGEN = self.alt

    def test_lade_sagt_was_zu_tun_ist(self):
        with self.assertRaises(konfigm.KonfigFehlt) as e:
            konfigm.lade()
        self.assertIn("python -m handel einrichten", str(e.exception))
        self.assertIsInstance(e.exception, konfigm.KonfigFehler)              # wer KonfigFehler faengt, faengt auch diesen

    def test_befehl_gibt_den_satz_ohne_traceback(self):
        puffer = io.StringIO()
        with redirect_stdout(puffer):
            code = hauptm.main(["status"])
        self.assertEqual(code, 1)
        self.assertEqual(puffer.getvalue().strip(), konfigm.FEHLT_TEXT)


class AnbieterTest(Ohne):
    """--netz: die Häuserliste kommt aus der Probe (tests\\daten\\oeffentlich\\houses.json) über die Attrappe, nie aus dem Netz."""

    def setUp(self):
        super().setUp()
        self.anfragen = []
        haeuser = (hilfe.DATEN / "oeffentlich" / "houses.json").read_bytes()

        def transport(url, zeitlimit):
            t = urllib.parse.urlsplit(url)
            self.anfragen.append(t.path)
            assert (t.hostname, t.path) == ("forever-ah.com", "/v1/houses"), url
            return 200, {}, haeuser
        self.netz_alt = (netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND)
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = transport, lambda s: None, 0.0

    def tearDown(self):
        netz.TRANSPORT, netz.SCHLAF, netz.ABSTAND = self.netz_alt
        super().tearDown()

    def test_bekanntes_haus_wird_bestaetigt(self):
        baue_spiel(self.ordner / "D")
        v = einrichtung.vorschlag(self.orte("D"))
        satz = einrichtung.pruefe_beim_anbieter(v)
        self.assertIn("Horde Auction House", satz)
        self.assertEqual((v["quellen.haus"]["wert"], v["markt_schluessel"]["wert"]), (113, 21))
        self.assertTrue(v["quellen.haus"]["herkunft"].endswith("beim Anbieter geprüft"))
        self.assertEqual(self.anfragen, ["/v1/houses"])

    def test_unbekanntes_haus_bleibt_offen_bei_zwei_kandidaten(self):
        baue_spiel(self.ordner / "D", tsm=False, appdata=False)              # ohne Realm keine bekannte Zuordnung
        v = einrichtung.vorschlag(self.orte("D"))
        satz = einrichtung.pruefe_beim_anbieter(v)
        self.assertIn("2 Häuser", satz)                                          # 113 und 114 tragen beide Horde im Namen
        self.assertIsNone(v["quellen.haus"]["wert"])
        self.assertIn("eu-2-113", v["quellen.haus"]["herkunft"])

    def test_probe_ist_wie_erwartet(self):
        h = json.loads((hilfe.DATEN / "oeffentlich" / "houses.json").read_text(encoding="utf8"))
        self.assertEqual({x["house_id"]: x["house_key"] for x in h if x["house_type"] == "real"}, {110: 18, 111: 19, 112: 20, 113: 21, 114: 22})


if __name__ == "__main__":
    unittest.main()
