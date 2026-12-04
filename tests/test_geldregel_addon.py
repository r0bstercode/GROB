"""Die eine Geldregel im Addon (D-G3, doku\\Gestaltung-Regeln.md Abschnitt 5; Kern.lua RH.Geld, GrobBausteine.lua GB.Geld/GeldGenau/Kurz).

Prueft mit dem echten Lua-Block die Grenzen der Regel (0, 99c, 1s, 99s 99c, 1g, Rundung bei ...99c, negativ, sehr gross),
die genaue Form und die Kurzform, die Muenzbilder im Fenster, Buchstaben im Chat, und dass keine Grob-Datei Geld selbst formatiert.
"""

import re
import subprocess
import unittest
from pathlib import Path

from tests.geld_faelle import FAELLE
from tests.geld_lua import BILD, GELD_LUA, buchstaben
from tests.test_grob_kalender import LUA

ADDON = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel"

# Die Faelle stehen einmal fuer Seite und Spiel in tests/geld_faelle.py (auch tests/test_geldregel_seite.py prueft sie).


def lua(code):
    prog = "local RH = {}\n" + GELD_LUA + "\n" + code
    r = subprocess.run([str(LUA), "-"], input=prog.encode("utf8"), capture_output=True, timeout=30)
    if r.returncode != 0:
        raise AssertionError(r.stderr.decode("utf8", "replace"))
    return r.stdout.decode("utf8")


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Regel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        zeilen = []
        for k, _, _, _ in FAELLE:
            zeilen.append('print(RH.Geld(%r, "regel") .. "|" .. RH.Geld(%r, "genau") .. "|" .. RH.Geld(%r, "kurz"))' % (k, k, k))
        cls.aus = lua("\n".join(zeilen)).splitlines()

    def test_grenzen(self):
        for (k, regel, genau, kurz), zeile in zip(FAELLE, self.aus):
            with self.subTest(k):
                self.assertEqual(zeile, "%s|%s|%s" % (regel, genau, kurz))

    def test_ohne_betrag_ein_strich(self):
        self.assertEqual(lua('print(RH.Geld(nil), RH.Geld("x"), RH.Geld(0/0), RH.Geld(1/0), RH.Gold(nil))').split(),
                         ["-"] * 5)

    def test_gold_ist_die_regel_ohne_bilder(self):
        aus = lua('print(RH.Gold(8934812)) print(RH.GoldGenau(8934812)) print(RH.Gold("1761"))').splitlines()
        self.assertEqual(aus, ["893g 48s", "893g 48s 12c", "17s 61c"])

    def test_bilder_statt_buchstaben(self):
        aus = lua('print(RH.Geld(8934812, "genau", true)) print(RH.Geld(-1761, "regel", true))').splitlines()
        self.assertEqual(aus[0], "893" + BILD["g"] + " 48" + BILD["s"] + " 12" + BILD["c"])
        self.assertEqual(aus[1], "-17" + BILD["s"] + " 61" + BILD["c"])
        self.assertEqual(buchstaben(aus[0]), "893g 48s 12c")
        for bild in BILD.values():
            # Hoehe 0 = Schrifthoehe (passt in kleine Schriften), 2 px Abstand wie GOLD_AMOUNT_TEXTURE des Clients
            self.assertTrue(re.fullmatch(r"\|TInterface\\MoneyFrame\\UI-(Gold|Silver|Copper)Icon:0:0:2:0\|t", bild), bild)


class Quellen(unittest.TestCase):
    def test_nur_eine_regel(self):
        """Keine Grob-Datei rechnet Geld selbst: kein "%dg", kein Abschneiden auf Silber, keine eigene Muenzformel."""
        for p in sorted(ADDON.glob("Grob*.lua")):
            roh = p.read_text(encoding="utf8")
            code = "\n".join(z.split("--")[0] for z in roh.splitlines())
            with self.subTest(p.name):
                self.assertNotRegex(code, r'%d ?g"|"%.?\d?fg"|%02ds|k - k % 100|k % 10000|/ ?10000 \+ 0\.5')
                self.assertNotIn("RH.Gold(", code.replace("RH.GoldGenau(", ""))

    def test_kern_block_und_namen(self):
        kern = (ADDON / "Kern.lua").read_text(encoding="utf8")
        self.assertIn("function RH.Geld(kupfer, art, bilder)", kern)
        gb = (ADDON / "GrobBausteine.lua").read_text(encoding="utf8")
        for name in ("GB.Geld", "GB.GeldGenau", "GB.Kurz"):
            self.assertRegex(gb, r"(?m)^function %s\(kupfer\)" % re.escape(name))
        self.assertRegex(gb, r"(?m)^function GB\.Achse\(kupfer\)\n  return GB\.Kurz\(")

    def test_chat_ohne_bilder(self):
        """Chat (Leiste: /rh runden, Knopftext) und Eingabefelder bekommen Buchstaben, nie Texturen."""
        leiste = (ADDON / "Leiste.lua").read_text(encoding="utf8")
        self.assertNotIn("RH.Geld(", leiste)
        self.assertIn("RH.Gold(", leiste)
        listen = (ADDON / "GrobListen.lua").read_text(encoding="utf8")
        self.assertIn("alt = (tonumber(zz[k.feld]) or 0) > 0 and RH.GoldGenau(", listen)
        self.assertIn("e.limit:SetText(RH.GoldGenau(v))", listen)


class Handelsbetraege(unittest.TestCase):
    """Review 03.12.2026: jeder Betrag, nach dem Rob am AH handelt, steht genau (bis aufs Kupfer)."""

    GENAU = {
        # S2d: Grenze und Einsatz als Tabellenspalten mit geldart "genau" (Zelle "≤/≥ 1g 23s 45c"); im Tooltip ebenso genau
        "GrobHandeln.lua": ['{ "sp_grenze", "geld", 112, geldart = "genau"', '{ "spalte_ab", "geld", 112, geldart = "genau"',
                            '{ "spalte_einsatz", "geld", 100, geldart = "genau"', 'TF("tipp_grenze_verkauf", GB.GeldGenau(grenze))',
                            'TF("tipp_grenze_kauf", GB.GeldGenau(grenze))', 'TF("tipp_grenze_kauf", GB.GeldGenau(tonumber(c.g)))'],
        "GrobListen.lua": ['TF("tipp_schwelle", GB.GeldGenau(tonumber(x.vs)))'],
        "GrobAH.lua": ["local p = GB.GeldGenau(preis)", 'TF("limit_eins", GB.GeldGenau(limit))'],
        "GrobMarkt.lua": ['TF("jetzt", GB.GeldGenau(e.p), GB.Wann(d.stand))', 'TF("jetzt_ohne_zeit", GB.GeldGenau(e.p))',
                          'TF("jetzt_scan", GB.GeldGenau(x.s.preis)', 'TF("jetzt_ohne_zeit", GB.GeldGenau(kz.preis))',
                          'TF("scan", GB.GeldGenau(x.s.preis)', 'TF("verlauf_ohne_scan", GB.GeldGenau(x.s.preis)'],
        "GrobProduktion.lua": ['TF("r_billiger", GB.GeldGenau(tonumber(x.min) or 0), GB.GeldGenau(tonumber(x.ab) or 0))'],
        "GrobLager.lua": ['TF("tipp_bezahlt", GB.GeldGenau(x.einstand))', 'TF("tipp_einstand", GB.GeldGenau(',
                          'GB.GeldGenau(math.floor((tonumber(x.einstand) or 0) / menge))'],
        "Tooltip.lua": ['"Einstand " .. GeldGenau(tonumber(t.e))', '" (null ab " .. GeldGenau(tonumber(t.nb))',
                        '", roh null ab " .. GeldGenau(tonumber(t.nb))', "GeldGenau(t.ab)", "rechts = GeldGenau(tonumber(t.z))"],
    }
    # dieselben Texte duerfen nirgends mehr gerundet stehen
    NIE_GERUNDET = r'TF\("(grenze_hoechstens|grenze_mindestens|tipp_schwelle|r_billiger|jetzt|jetzt_ohne_zeit|jetzt_scan|scan|' \
                   r'verlauf_ohne_scan|tipp_bezahlt|tipp_einstand|limit_eins|tipp_grenze_kauf|tipp_grenze_verkauf)", (GB\.)?(Geld|Kurz)\('

    def test_genau(self):
        for name, stellen in self.GENAU.items():
            roh = (ADDON / name).read_text(encoding="utf8")
            for s in stellen:
                with self.subTest(name, stelle=s):
                    self.assertIn(s, roh)
            self.assertNotRegex(roh, self.NIE_GERUNDET, name)

    @unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
    def test_genau_zeigt_kupfer(self):
        # "max 12g 34s 51c" statt "max 12g 35s" (vorher zu hoch gerundet)
        self.assertEqual(lua('print(RH.Geld(123451, "genau"), RH.Geld(123451, "regel"))').strip().split("\t"), ["12g 34s 51c", "12g 35s"])


if __name__ == "__main__":
    unittest.main()
