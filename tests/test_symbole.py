"""Der eine Symbolsatz (S13): symbole.toml, handel\\symbole.py (Seite) und die daraus erzeugte addon\\RobsHandel\\GrobSymbole.lua (Spiel).

- Vollstaendig: jeder Beruf, jede Taetigkeit, jede Aktion, jeder Zustand, jede Instanz und jeder Menuebereich, den der Code kennt,
  hat einen Eintrag.
- Die Lua-Datei im Repo ist genau die erzeugte Fassung (sonst: python -m handel.symbole schreiben).
- Nur Zeichen, die die Spielschrift kennt; Farben nur aus den Gestaltungsregeln.
- Dieselben Texturen wie die Geldregel (RH.Geld) und GB.SYM_OK/SYM_NEIN/SYM_ALT/GB.STATUS.
- Lua (lua5.1, sonst uebersprungen): GB.Sym, GB.SymPfad, GB.SymKoord, GB.SymText; unbekannter Begriff -> "" bzw. nil.
- Seite: symbol() gibt nie einen Fehler; unbekannt oder ohne Bild -> "".
"""

import re
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace

from handel import icons, symbole
from handel.auswertung import berufleveln, empfehlungen, journal, rundenhistorie
from handel.fenster import handelnseiten, karten, seiten
from tests.geld_lua import BILD
from tests.test_grob_kalender import lua_interpreter
from tests.test_schriftzeichen_addon import SICHER, unsichere

PROJEKT = Path(__file__).resolve().parent.parent
ADDON = PROJEKT / "addon" / "RobsHandel"
LUA = lua_interpreter()

# Taetigkeiten und Zustaende, die der Plan nennt (Gedanken-Oberflaeche-Berufslisten 6i), auch wenn der Code sie noch nicht kennt
PLAN_TAETIGKEITEN = ("angeln", "bergbau", "kraeuter", "leder", "dungeon", "raid", "ah", "herstellen", "haendler", "farmen")
PLAN_ZUSTAENDE = ("ok", "warnung", "fehler", "unterwegs", "post", "zurueckgestellt", "alt")
PLAN_AKTIONEN = ("kaufen", "einstellen", "verkaufen", "herstellen", "behalten", "farmen", "pruefen", "haendler")


def lua_text(name):
    return (ADDON / name).read_text(encoding="utf8")


def lua_tabelle(name, tabelle, muster):
    roh = lua_text(name)
    m = re.search(r"(?m)^local %s = \{([^\n]*)\}$" % tabelle, roh) or re.search(r"(?ms)^local %s = \{(.*?)^\}" % tabelle, roh)
    teil = m.group(1)
    return set(re.findall(muster, teil))


def aus_code():
    """{gruppe: {schluessel}} aus dem Code (Python und Lua)."""
    aktionen = set(empfehlungen.AKTIONEN) | set(handelnseiten.AKTION_WORT) | set(karten.AKTION_NAME)
    aktionen |= lua_tabelle("Grob.lua", "AKTIONEN", r"(\w+) = true")
    aktionen |= {k[len("aktion_"):] for k in lua_tabelle("GrobBausteine.lua", "DE", r"(aktion_\w+) =")}
    taetigkeiten = set(rundenhistorie.ARTEN) | set(journal.PAUSE) | set(journal.ART_VON.values()) | set(journal.HERKUNFT.values())
    taetigkeiten |= lua_tabelle("Grob.lua", "ARTEN", r"(\w+) = true")
    status = re.search(r"(?ms)^GB\.STATUS = \{(.*?)^\}", lua_text("GrobBausteine.lua")).group(1)
    zustaende = set(seiten.ZUSTAND) | set(re.findall(r"(?m)^  (\w+) = \{", status))
    bereiche = {b[0] for b in seiten.BEREICHE} | lua_tabelle("Grob.lua", "BEREICHE", r'\{ "(\w+)", \{')
    instanzen = {i["kennung"] for i in tomllib.loads((PROJEKT / "instanzen.toml").read_text(encoding="utf8"))["instanz"]}
    berufe = {symbole.beruf_begriff(b)[len("beruf_"):] for b in list(berufleveln.BERUF_WORT) + list(icons.BERUFE)}
    return dict(beruf=berufe, taetigkeit=taetigkeiten | set(PLAN_TAETIGKEITEN), aktion=aktionen | set(PLAN_AKTIONEN),
                zustand=zustaende | set(PLAN_ZUSTAENDE), instanz=instanzen, bereich=bereiche | {"ah"})


class Liste(unittest.TestCase):
    def test_ohne_fehler(self):
        alle, fehler = symbole.lade()
        self.assertEqual(fehler, [])
        self.assertGreater(len(alle), 60)

    def test_vollstaendig(self):
        alle = symbole.alle()
        for gruppe, schluessel in aus_code().items():
            for k in sorted(schluessel):
                with self.subTest(gruppe=gruppe, k=k):
                    self.assertIn("%s_%s" % (gruppe, k), alle)
        for k in ("geld_gold", "geld_silber", "geld_kupfer", "menue_auf"):
            self.assertIn(k, alle)

    def test_o7_gemischt(self):
        """Spiel-Icons fuer Geld, Berufe, Taetigkeiten und Instanzen; schlicht fuer Menue, Aktionen und Zustaende."""
        for begriff, e in symbole.alle().items():
            with self.subTest(begriff):
                gruppe = begriff.split("_")[0]
                self.assertEqual(e["art"], "spiel" if gruppe in ("geld", "beruf", "taetigkeit", "instanz") else "schlicht")
                if e["art"] == "spiel":
                    self.assertNotIn("zeichen", e)

    def test_zeichen_und_farben(self):
        self.assertEqual(symbole.SICHER, SICHER)
        lua_farben = set(re.findall(r"GB\.(\w+)", re.search(r"(?m)^GB\.GRUEN.*\n.*", lua_text("GrobBausteine.lua")).group(0)))
        css = seiten.STIL if hasattr(seiten, "STIL") else ""
        for name, (var, konst) in symbole.FARBEN.items():
            with self.subTest(name):
                self.assertIn(konst, lua_farben)
                self.assertIn(var + ":", css)
        for begriff, e in symbole.alle().items():
            if "zeichen" in e:
                self.assertTrue(symbole.zeichen_sicher(e["zeichen"]), begriff)

    def test_gleicher_pfad_gleiche_nummer(self):
        nummer = {}
        for begriff, e in symbole.alle().items():
            if "pfad" in e:
                self.assertEqual(nummer.setdefault(e["pfad"].lower(), e["datei"]), e["datei"], begriff)

    def test_wie_bisher_bekannte_nummern(self):
        alle = symbole.alle()
        for k, n in icons.MUENZEN.items():
            self.assertEqual(alle[{"g": "geld_gold", "s": "geld_silber", "c": "geld_kupfer"}[k]]["datei"], n)
        for k, n in icons.BERUFE.items():
            self.assertEqual(alle[symbole.beruf_begriff(k)]["datei"], n, k)
        # die Muenzen der Seite (STIL .mz.g/.s/.c) sind dieselben Bilder
        for k in ("geld_gold", "geld_silber", "geld_kupfer"):
            self.assertIn("/icon/%d.png" % alle[k]["datei"], seiten.STIL)

    def test_pruefung_faengt_fehler(self):
        alle, fehler = symbole.pruefe({
            "aktion_a": {"art": "schlicht", "zeichen": "✓", "farbe": "gruen", "beleg": "nachgelesen"},
            "aktion_b": {"art": "schlicht", "zeichen": "+", "farbe": "lila", "beleg": "nachgelesen"},
            "aktion_c": {"wie": "aktion_d"}, "aktion_d": {"wie": "aktion_c"},
            "quatsch_e": {"art": "spiel", "pfad": "Interface\\Icons\\X", "datei": 1, "beleg": "gemessen"},
            "beruf_f": {"art": "spiel", "pfad": "Interface\\Icons\\X", "beleg": "gemessen"},
            "beruf_g": {"art": "spiel", "pfad": "Interface\\Icons\\X", "datei": 5, "beleg": "gemessen", "farbe": "gelb"},
            "beruf_h": {"wie": "beruf_g", "wort": "H"},
        })
        self.assertEqual(sorted(alle), ["beruf_g", "beruf_h", "quatsch_e"])
        self.assertEqual(alle["beruf_h"]["datei"], 5)
        self.assertEqual(alle["beruf_h"]["quelle"], "beruf_g")
        self.assertEqual(len(fehler), 6, fehler)


class LuaDatei(unittest.TestCase):
    def test_entspricht_der_liste(self):
        self.assertEqual(lua_text("GrobSymbole.lua"), symbole.lua(), "python -m handel.symbole schreiben")

    def test_nur_sichere_zeichen_keine_globalen(self):
        roh = lua_text("GrobSymbole.lua")
        self.assertEqual(unsichere(roh), [])
        self.assertIsNone(re.search(r"(?m)^[A-Za-z_][A-Za-z0-9_]*\s*=", roh))
        self.assertNotRegex(roh, r"[0-9a-fA-F]{6}\"")           # keine Farbe als Zahl; Farben ueber GB.<NAME>
        self.assertNotIn("CreateFrame", roh)

    def test_gleiche_texturen_wie_bausteine(self):
        gb = lua_text("GrobBausteine.lua")
        alle = symbole.alle()
        for konst, begriff in (("SYM_OK", "zustand_ok"), ("SYM_NEIN", "zustand_nein"), ("SYM_ALT", "zustand_alt")):
            pfad = re.search(r'(?m)^GB\.%s = "\|T([^:]+):' % konst, gb).group(1).replace("\\\\", "\\")
            self.assertEqual(pfad, alle[begriff]["pfad"], konst)
        status = re.search(r"(?ms)^GB\.STATUS = \{(.*?)^\}", gb).group(1)
        for art, pfad in re.findall(r'(?m)^  (\w+) = \{ GB\.\w+, "([^"]+)" \}', status):
            self.assertEqual(pfad.replace("\\\\", "\\"), alle["zustand_" + art]["pfad"], art)


HARNESS = r"""
local datei = arg[1]
local GB = { GRUEN = "5cc46b", GELB = "e3b341", ROT = "ee6a5f", GRAU = "9aa3ad", GOLD = "c9a65a", WEISS = "e6e8eb", BLAU = "7ab2ff" }
function GB.Farbig(farbe, text) return "|cff" .. tostring(farbe) .. tostring(text) .. "|r" end
local RH = { GB = GB }
assert(loadfile(datei))("RobsHandel", RH)
local function zeige(name, ...)
  local t = {}
  for i = 1, select("#", ...) do t[#t + 1] = tostring(select(i, ...)) end
  io.write(name, "=", table.concat(t, ","), "\n")
end
zeige("gold", GB.Sym("geld_gold", 0))
zeige("silber", GB.Sym("geld_silber", 0))
zeige("kupfer", GB.Sym("geld_kupfer", 0))
zeige("ok", GB.Sym("zustand_ok", 0))
zeige("alt", GB.Sym("zustand_alt", 14))
zeige("alchemie", GB.Sym("beruf_alchemy", 16))
zeige("hyjal", GB.Sym("instanz_mount-hyjal", 16))
zeige("einstellen", GB.Sym("aktion_einstellen"))
zeige("unbekannt", GB.Sym("gibt_es_nicht", 12))
zeige("nil", GB.Sym(nil))
zeige("pfad", GB.SymPfad("bereich_markt"))
zeige("pfad_zeichen", GB.SymPfad("aktion_einstellen"))
zeige("pfad_unbekannt", GB.SymPfad("x"))
zeige("koord", GB.SymKoord("beruf_alchemy"))
zeige("koord_flach", GB.SymKoord("bereich_uebersicht"))
zeige("koord_unbekannt", GB.SymKoord("x"))
zeige("text", GB.SymText("zustand_ok"), GB.SymText("zustand_nein"), GB.SymText("zustand_alt"), GB.SymText("bereich_lager"), GB.SymText("x"))
"""


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class LuaLauf(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            skript = Path(tmp) / "h.lua"
            skript.write_text(HARNESS, encoding="utf8")
            r = subprocess.run([str(LUA), str(skript), str(ADDON / "GrobSymbole.lua")], capture_output=True, text=True, timeout=60,
                               encoding="utf8")
        if r.returncode != 0:
            raise AssertionError(r.stderr or r.stdout)
        cls.aus = dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z)

    def test_muenzen_wie_geldregel(self):
        self.assertEqual(self.aus["gold"], BILD["g"])
        self.assertEqual(self.aus["silber"], BILD["s"])
        self.assertEqual(self.aus["kupfer"], BILD["c"])

    def test_texturen(self):
        self.assertEqual(self.aus["ok"], "|TInterface\\RaidFrame\\ReadyCheck-Ready:0:0:0:0|t")
        self.assertEqual(self.aus["alt"], "|TInterface\\Icons\\INV_Misc_PocketWatch_01:14:14:0:0:64:64:5:59:5:59|t")
        self.assertEqual(self.aus["alchemie"], "|TInterface\\Icons\\Trade_Alchemy:16:16:0:0:64:64:5:59:5:59|t")
        self.assertEqual(self.aus["hyjal"], "|T409547:16:16:0:0:64:64:5:59:5:59|t")      # Pfad mit Leerzeichen: Dateinummer

    def test_zeichen_in_farbe(self):
        self.assertEqual(self.aus["einstellen"], "|cffe6e8eb›|r")

    def test_unbekannt(self):
        self.assertEqual(self.aus["unbekannt"], "")
        self.assertEqual(self.aus["nil"], "")
        self.assertEqual(self.aus["pfad_zeichen"], "nil")
        self.assertEqual(self.aus["pfad_unbekannt"], "nil")
        self.assertEqual(self.aus["koord_unbekannt"], "nil")

    def test_pfad_koord_text(self):
        self.assertEqual(self.aus["pfad"], "Interface\\Common\\UI-Searchbox-Icon")
        self.assertEqual(self.aus["koord"], "0.0781,0.9219,0.0781,0.9219")
        self.assertEqual(self.aus["koord_flach"], "0,1,0,1")
        self.assertEqual(self.aus["text"], "+,x,~,,")          # wie GrobBausteine SYMBOLE_TEXT


class Seite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.konfig = SimpleNamespace(daten=Path(self.tmp.name))
        (Path(self.tmp.name) / "icons").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_bild_wie_item_bilder(self):
        (Path(self.tmp.name) / "icons" / "237618.png").write_bytes(b"x")
        (Path(self.tmp.name) / "icons" / "136240.png").write_bytes(b"x")
        gold = symbole.symbol("geld_gold", 14, self.konfig)
        self.assertIn("url(/icon/237618.png)", gold)
        self.assertIn("width:14px;height:14px", gold)
        self.assertIn("title='Gold'", gold)
        self.assertIn("center/contain", gold)
        self.assertIn("center/119%", symbole.symbol("beruf_alchemy", 22, self.konfig))     # Rahmen des Icons abgeschnitten
    def test_ohne_bild_leer(self):
        self.assertEqual(symbole.symbol("geld_gold", 16, self.konfig), "")

    def test_zeichen(self):
        z = symbole.symbol("zustand_fehlt", 14, self.konfig)
        self.assertIn("color:var(--leise)", z)
        self.assertIn(">–</span>", z)

    def test_nie_ein_fehler(self):
        for b in ("gibt_es_nicht", None, 12, "", "geld_gold"):
            self.assertIsInstance(symbole.symbol(b, "kaputt", self.konfig), str)
        self.assertEqual(symbole.symbol("gibt_es_nicht"), "")
        self.assertEqual(symbole.symbol(None), "")


if __name__ == "__main__":
    unittest.main()
