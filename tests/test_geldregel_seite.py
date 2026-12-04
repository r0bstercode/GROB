"""Die eine Geldregel auf der Seite (D-G3, doku\\Gestaltung-Regeln.md Abschnitt 5; handel\\geld.py, seiten.geld, das Skript der Seite).

Dieselben Grenzfaelle wie im Spiel (tests\\geld_faelle.py, auch tests\\test_geldregel_addon.py) gegen die Python-Funktion und, mit
node, gegen geldText im Skript; derselbe Leser fuer Eingabefelder wie im Spiel (LESEN gegen handel\\geld.py lies, das Formular der
Listen, geldAus im Skript und mit lua5.1 gegen ListenEdit.lua Liste.LiesGeld). Dazu: keine Seite formatiert Geld selbst.
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from handel import geld
from handel.fenster import bausteine, listenseiten, seiten
from tests.geld_faelle import FAELLE, LESEN
from tests.test_grob_kalender import LUA

PROJEKT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


def skript_geld():
    """Die Geldfunktionen aus dem Skript der Seite (tsd, zw, geldText, geldAus) als eigenes Stueck JavaScript."""
    s = seiten.SKRIPT
    a = s.index("/* Geldregel wie handel/geld.py")
    b = s.index("function kostenFuer(")
    return s[a:b]


def node(code):
    r = subprocess.run([NODE, "-e", skript_geld() + "\n" + code], capture_output=True, timeout=30)
    if r.returncode != 0:
        raise AssertionError(r.stderr.decode("utf8", "replace"))
    return r.stdout.decode("utf8")


class Regel(unittest.TestCase):
    def test_grenzen_wie_im_spiel(self):
        for k, regel, genau, kurz in FAELLE:
            with self.subTest(k):
                self.assertEqual((geld.text(k), geld.text(k, "genau"), geld.text(k, "kurz")), (regel, genau, kurz))
                self.assertEqual((seiten.geld(k), seiten.geld(k, "genau"), seiten.geld(k, "kurz")), (regel, genau, kurz))

    def test_ohne_betrag_und_falsche_art(self):
        for x in (None, "x", float("nan"), float("inf"), True):
            self.assertEqual(seiten.geld(x), "–")
        self.assertEqual(geld.text(None, leer="-"), "-")
        with self.assertRaises(ValueError):
            seiten.geld(100, "rund")
        with self.assertRaises(ValueError):
            bausteine.spalte("Preis", "geld", geldart="rund")

    def test_tabelle_mit_geldart(self):
        html = bausteine.tabelle([bausteine.spalte("Grenze", "geld", geldart="genau"), bausteine.spalte("Wert", "geld"),
                                  bausteine.spalte("Achse", "geld", geldart="kurz")], [bausteine.zeile(8934812, 8934812, 8934812)])
        self.assertIn(">893g 48s 12c<", html)
        self.assertIn(">893g 48s<", html)
        self.assertIn(">893g<", html)
        self.assertIn("data-s='8934812'", html)                 # sortiert wird nach dem Betrag, nicht nach dem Text

    @unittest.skipUnless(NODE, "kein node gefunden")
    def test_skript_rechnet_gleich(self):
        faelle = [k for k, _, _, _ in FAELLE]
        aus = json.loads(node("console.log(JSON.stringify(%s.map(function(k){return [geldText(k),geldText(k,'genau'),geldText(k,'kurz')];})))"
                              % json.dumps(faelle)))
        for (k, regel, genau, kurz), z in zip(FAELLE, aus):
            with self.subTest(k):
                self.assertEqual(z, [regel, genau, kurz])
        self.assertEqual(json.loads(node("console.log(JSON.stringify([geldText(null), geldText(undefined), geldText(NaN)]))")), ["–"] * 3)


class Lesen(unittest.TestCase):
    def test_lies_wie_im_spiel(self):
        for eingabe, kupfer in LESEN:
            with self.subTest(eingabe):
                if kupfer is None:
                    with self.assertRaises(ValueError):
                        geld.lies(eingabe)
                    with self.assertRaises(ValueError):
                        listenseiten._kupfer_aus(eingabe, "Limit")
                else:
                    self.assertEqual(geld.lies(eingabe), kupfer)
                    self.assertEqual(listenseiten._kupfer_aus(eingabe, "Limit"), kupfer)

    def test_leer_ist_kein_wert_und_fehler_nennen_feld_und_einheiten(self):
        self.assertIsNone(listenseiten._kupfer_aus("  ", "Limit"))
        self.assertIsNone(listenseiten._kupfer_aus(None, "Limit"))
        with self.assertRaises(ValueError) as f:
            listenseiten._kupfer_aus("zwölf", "Limit")
        self.assertIn("Limit", str(f.exception))
        self.assertIn("g s c", str(f.exception))
        with self.assertRaises(ValueError) as f:
            listenseiten._kupfer_aus("5g 3g", "Limit")
        self.assertIn("„g“", str(f.exception))

    def test_angezeigter_betrag_laesst_sich_wieder_eingeben(self):
        for k, _, genau, _ in FAELLE:
            if isinstance(k, int) and k >= 0:
                with self.subTest(k):
                    if k <= geld.BIS:
                        self.assertEqual(geld.lies(genau), k)

    def test_formularfeld_genau_mit_buchstaben(self):
        html = listenseiten._gold_eingabe("limit_1", 165020, "Limit", "limit")
        self.assertIn("type='text'", html)
        self.assertIn("value='16g 50s 20c'", html)
        self.assertIn("class='geld limit'", html)
        self.assertEqual(listenseiten._kupfer_aus("16g 50s 20c"), 165020)
        self.assertIn("value=''", listenseiten._gold_eingabe("grenze", None, "Preisgrenze"))

    @unittest.skipUnless(NODE, "kein node gefunden")
    def test_skript_liest_gleich(self):
        aus = json.loads(node("console.log(JSON.stringify(%s.map(function(t){var k=geldAus(t);return k===null?'leer':(isNaN(k)?null:k);})))"
                              % json.dumps([t for t, _ in LESEN] + ["", "  "])))
        for (eingabe, kupfer), z in zip(LESEN, aus):
            with self.subTest(eingabe):
                self.assertEqual(z, kupfer)
        self.assertEqual(aus[-2:], ["leer", "leer"])

    @unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
    def test_addon_liest_gleich(self):
        zeilen = ["local RH = {}", "RH.Gold = function(k) return tostring(k) end", "RH.GoldGenau = RH.Gold",
                  'local chunk = assert(loadfile(%s))' % json.dumps(str(PROJEKT / "addon" / "RobsHandel" / "ListenEdit.lua").replace("\\", "/")),
                  'chunk("RobsHandel", RH)']
        for eingabe, _ in LESEN:
            zeilen.append('print(tostring((RH.Liste.LiesGeld(%s))))' % json.dumps(eingabe))
        r = subprocess.run([str(LUA), "-"], input="\n".join(zeilen).encode("utf8"), capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf8", "replace"))
        aus = r.stdout.decode("utf8").split()
        for (eingabe, kupfer), z in zip(LESEN, aus):
            with self.subTest(eingabe):
                self.assertEqual(z, "nil" if kupfer is None else str(kupfer))


class Quellen(unittest.TestCase):
    def test_keine_seite_formatiert_geld_selbst(self):
        """Seiten-HTML nur ueber seiten.geld: kein "%.2f g", kein Komma-Gold, keine eigene Muenzformel, keine Einheit hinter einer Zahl."""
        for p in sorted((PROJEKT / "handel" / "fenster").glob("*.py")):
            code = p.read_text(encoding="utf8")
            with self.subTest(p.name):
                self.assertNotRegex(code, r'%\.\df g|%d g"|%s g"|,\.2f|toFixed\(2\)')
                if p.name != "seiten.py":                          # dort steht geldText, der Zwilling von handel/geld.py (oben geprueft)
                    self.assertNotRegex(code, r"/ ?10000\.?0?\)\)|// ?10000\b(?! \*)")

    def test_skript_muenzen_kennen_die_neue_schreibweise(self):
        s = seiten.SKRIPT
        self.assertIn("RE=/(\\d)( ?)(g|s|c)", s)                  # "893g 48s" (neu) und "12,34 g" (Texte der Auswertung, alt)
        self.assertIn('closest("script,style,textarea,svg,.mz")', s)  # nichts in SVG-Text (Achsen, Kurzinfos der Graphen)
        self.assertIn("geldAus(l.value)", s)                       # das Limitfeld im Wagen liest wie der Server


if __name__ == "__main__":
    unittest.main()
