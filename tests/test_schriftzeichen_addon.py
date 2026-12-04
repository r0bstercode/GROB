"""Nur Zeichen, die die Spielschrift kennt (Screenshot 03.12.2026: leere Kaestchen statt Haken im Fenster "Am AH").

Die Schrift des Clients (Friz Quadrata, englischer Client "WoW Forever") hat Haken, Kreuze, Uhren, Pausenzeichen und
Rahmenlinien aus Unicode nicht. Der Test zerlegt jede Lua-Datei des Addons in Zeichenketten (Kommentare zaehlen nicht, derselbe
Zerleger wie tests\\test_name_grob.py) und laesst nur den sicheren Vorrat zu. Symbole kommen als Textur im Text:
"{ok}", "{nein}", "{alt}" in Sprachtexten (GB.Symbole) oder GB.SYM_OK usw. (GrobBausteine.lua).
"""

import re
import unittest
from pathlib import Path

from tests.test_name_grob import ORDNER, zeichenketten

# Sicher im Spiel: ASCII und diese Zeichen (Latin-1/Windows-1252; im Spiel dargestellt, ≤ und ≥ nachweislich).
SICHER = set("ÄÖÜäöüß·×±–—…•‹›„“”‚‘’≤≥")


def unsichere(quelle):
    """(Zeile, Zeichen) jedes Zeichens ausserhalb des sicheren Vorrats in Zeichenketten der Quelle."""
    aus = []
    for zeile, text, _ in zeichenketten(quelle):
        for z in text:
            if ord(z) > 126 and z not in SICHER:
                aus.append((zeile, z))
    return aus


def symbolnamen(tabelle):
    roh = (ORDNER / "GrobBausteine.lua").read_text(encoding="utf-8")
    teil = re.search(r"(?m)^local %s = \{([^}]*)\}" % tabelle, roh).group(1)
    return set(re.findall(r"(\w+) =", teil))


class Zerleger(unittest.TestCase):
    def test_nur_zeichenketten(self):
        quelle = '-- ✓ im Kommentar\nlocal a = "✓ ok" -- ✗\nlocal b = [[⏱]]\nlocal c = "ä · ≤ ‹"\n'
        self.assertEqual(unsichere(quelle), [(2, "✓"), (3, "⏱")])


class Schriftzeichen(unittest.TestCase):
    def test_nur_sichere_zeichen(self):
        fehler = []
        for pfad in sorted(ORDNER.glob("*.lua")):
            for zeile, z in unsichere(pfad.read_text(encoding="utf-8")):
                fehler.append("%s:%d: U+%04X %s" % (pfad.name, zeile, ord(z), z))
        self.assertEqual(fehler, [], "Zeichen, die die Spielschrift nicht hat (Textur GB.SYM_* oder {ok}/{nein}/{alt}):\n"
                         + "\n".join(fehler))

    def test_symbolnamen_bekannt(self):
        # Jedes "{name}" in einer Zeichenkette ist ein Symbol aus GB.Symbole, und es gibt dafuer auch die Chat-Fassung.
        bilder, worte = symbolnamen("SYMBOLE"), symbolnamen("SYMBOLE_TEXT")
        self.assertEqual(bilder, worte)
        self.assertEqual(bilder, {"ok", "nein", "alt"})
        fremd = []
        for pfad in sorted(ORDNER.glob("*.lua")):
            for zeile, text, _ in zeichenketten(pfad.read_text(encoding="utf-8")):
                for name in re.findall(r"\{(%?[a-z]+)\}", text):
                    if name not in bilder and not name.startswith("%"):
                        fremd.append("%s:%d: {%s}" % (pfad.name, zeile, name))
        self.assertEqual(fremd, [])

    def test_symbole_nur_lange_bekannte_texturen(self):
        roh = (ORDNER / "GrobBausteine.lua").read_text(encoding="utf-8")
        for name, pfad in (("SYM_OK", "Interface\\\\RaidFrame\\\\ReadyCheck-Ready"),
                           ("SYM_NEIN", "Interface\\\\RaidFrame\\\\ReadyCheck-NotReady"),
                           ("SYM_ALT", "Interface\\\\Icons\\\\INV_Misc_PocketWatch_01")):
            self.assertRegex(roh, r'(?m)^GB\.%s = "\|T%s:0[:0-9]*\|t"' % (name, re.escape(pfad)))
        # Chat und Eingabefelder bekommen keine Texturen: die Ansicht "Am AH" (T() setzt Texturen ein) schreibt nicht in den Chat
        # und hat kein Eingabefeld; Texturpfade stehen nur in GrobBausteine.lua.
        # S13: die Symbole kommen beim Aufruf aus dem einen Symbolsatz ("zustand_ok" usw., GrobSymbole.lua laedt spaeter);
        # GB.SYM_* und die Tabellen oben sind nur der Rueckfall
        for name in ("ok", "nein", "alt"):
            self.assertIn('["zustand_%s"]' % name, (ORDNER / "GrobSymbole.lua").read_text(encoding="utf-8"))
        self.assertIn('pcall(GB.Sym, "zustand_" .. tostring(name), 0)', roh)
        self.assertIn('pcall(GB.SymText, "zustand_" .. tostring(name))', roh)
        teil = roh[roh.index("function GB.Symbole("):roh.index("-- Ein Knopf mit einem der festen Aktionswoerter")]
        self.assertEqual(teil.count("ZustandSym(name) or SYMBOLE[name]"), 1)
        self.assertEqual(teil.count("ZustandSymText(name) or SYMBOLE_TEXT[name]"), 1)
        self.assertIn("local symbol = ZustandSym(art)", teil)                               # GB.Status
        ah = (ORDNER / "GrobAH.lua").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\bprint\(|DEFAULT_CHAT_FRAME|SendChatMessage|EditBox", ah))
        self.assertFalse([t for _, t, _ in zeichenketten(ah) if "|T" in t])


if __name__ == "__main__":
    unittest.main()
