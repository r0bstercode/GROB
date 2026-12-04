"""Kein sichtbares "Companion" im Addon (O12, doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md Abschnitt 6a Nachtrag).

Gemeint ist immer das Programm: deutsch "Programm", englisch "program" ("Program data from 14:05" / "Daten vom Programm, 14:05").
Der Test liest jede Lua-Datei des Addons, nimmt alle Zeichenketten (Sprachtabellen, print, Tooltips; keine Kommentare, Zerleger aus
test_name_grob) und laesst "companion" in jeder Schreibweise scheitern. Erlaubt sind nur interne Schluessel: Zeichenketten, die ganz
aus Kleinbuchstaben und "_" bestehen (Sprachschluessel wie "seit_companion", Filterschluessel "companion"); die liest kein Spieler.
Seit Welle 4 ebenso "Tool" als ganzes Wort (nicht "Tooltip"), ausser in den Dateien auf TOOL_SPAETER.
"""

import re
import unittest
from pathlib import Path

from tests.test_name_grob import ORDNER, zeichenketten

SCHLUESSEL = re.compile(r"^[a-z_]+$")

# Begruendete Ausnahmen (Datei, ganzer Text). Nur mit Grund erweitern.
AUSNAHMEN = {
}


def sichtbar(quelle):
    """Sichtbare "Companion" einer Lua-Quelle: Liste von (Zeile, Text)."""
    return [(z, t) for z, t, _ in zeichenketten(quelle)
            if "companion" in t.lower() and not SCHLUESSEL.match(t)]


# "Tool" als ganzes Wort (nicht "Tooltip", "ToolRunden"); gleiche Regel fuer interne Schluessel wie bei "Companion".
TOOL = re.compile(r"\btools?\b", re.I)
# Dateien, die in Welle 4 einem anderen Agenten gehoerten: dort wird "Tool" erst spaeter ersetzt und der Test dann scharf
# geschaltet (Eintrag streichen). Stand 03.12.2026: sichtbares "Tool" nur noch in GrobAnalysen.lua und GrobListen.lua.
TOOL_SPAETER = set()


def sichtbar_tool(quelle):
    """Sichtbare "Tool" einer Lua-Quelle: Liste von (Zeile, Text)."""
    return [(z, t) for z, t, _ in zeichenketten(quelle) if TOOL.search(t) and not SCHLUESSEL.match(t)]


class Erkennung(unittest.TestCase):
    def test_schluessel_bleiben_texte_nicht(self):
        quelle = ('-- der Companion im Kommentar\n'
                  'L = { seit_companion = "Erfasst seit %s", q_companion = "Companion" }\n'
                  'local s = TF("seit_companion", x); wahl = "companion"\n'
                  'print("GROB: companion fehlt")\n'
                  'tt:AddLine([[Daten vom Companion]])\n')
        self.assertEqual(sichtbar(quelle), [(2, "Companion"), (4, "GROB: companion fehlt"), (5, "Daten vom Companion")])


class NameProgramm(unittest.TestCase):
    def test_kein_sichtbares_companion(self):
        funde, benutzt = [], set()
        for pfad in sorted(ORDNER.glob("*.lua")):
            for zeile, text in sichtbar(pfad.read_text(encoding="utf-8", errors="replace")):
                if (pfad.name, text) in AUSNAHMEN:
                    benutzt.add((pfad.name, text))
                else:
                    funde.append(f"{pfad.name}:{zeile}: {text!r}")
        self.assertEqual(funde, [], "sichtbares 'Companion' (\"Programm\"/\"program\" schreiben):\n" + "\n".join(funde))
        self.assertEqual(sorted(set(AUSNAHMEN) - benutzt), [], "Ausnahme nicht mehr noetig, bitte streichen")

    def test_kein_sichtbares_tool(self):
        """O12 auch fuer "Tool" (Welle 4): in allen Lua-Dateien ausser TOOL_SPAETER kein sichtbares "Tool"/"tool"."""
        funde, spaeter = [], []
        for pfad in sorted(ORDNER.glob("*.lua")):
            for zeile, text in sichtbar_tool(pfad.read_text(encoding="utf-8", errors="replace")):
                (spaeter if pfad.name in TOOL_SPAETER else funde).append(f"{pfad.name}:{zeile}: {text!r}")
        self.assertEqual(funde, [], "sichtbares 'Tool' (\"Programm\"/\"program\" schreiben):\n" + "\n".join(funde))

    def test_tool_erkennung(self):
        quelle = ('-- das Tool im Kommentar\n'
                  'L = { tipp = "Tooltip", a = "Daten vom Tool", b = "the tool knows" }\n'
                  'local x = ToolRunden(); k = "tool"\n')
        self.assertEqual(sichtbar_tool(quelle), [(2, "Daten vom Tool"), (2, "the tool knows")])


if __name__ == "__main__":
    unittest.main()
