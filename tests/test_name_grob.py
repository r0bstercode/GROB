"""Einheitlich GROB (Plan S5, doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md Abschnitt 6a).

Alles, was der Spieler im Spiel liest, heisst GROB. Der Test liest jede Lua-Datei des Addons, sucht alle Zeichenketten
(keine Kommentare) mit "RobsHandel" und laesst nur interne Namen durch (Ausnahmeliste unten, jede mit Grund).

Fuer Dateien, die in dieser Welle ein anderer Agent bearbeitet, duldet NOCH_OFFEN die heute vorhandenen Fundstellen
(nach Datei und Text, nicht nach Zeile). Neue Fundstellen schlagen fehl; ist eine geduldete Stelle verschwunden,
meldet der Test das ebenfalls, damit die Liste schrumpft.
"""

import re
import unittest
from collections import Counter
from pathlib import Path

PROJEKT = Path(__file__).resolve().parent.parent
ORDNER = PROJEKT / "addon" / "RobsHandel"
TOC = ORDNER / "RobsHandel.toc"

# Interne Namen, die bleiben (Plan 6a "Bleibt intern"): Umbenennen kostet gespeicherte Daten oder bricht die Verstaendigung
# mit aelteren Fassungen bei Gildenkollegen. Gilt nur, wenn die GANZE Zeichenkette genau einer dieser Namen ist.
INTERN = {
    "RobsHandel": "Addon-Ordnername, nur in API-Aufrufen (GetAddOnMetadata, C_AddOns, ADDON_LOADED)",
    "RobsHandelDB": "SavedVariables",
    "RobsHandelDaten": "Datenordner/Addon-Name des Datenaddons in API-Aufrufen",
    "RobsHandelG": "Gilden-Nachrichtenpraefix (aeltere Fassungen bei Gildenkollegen)",
    "RobsHandelMinimapButton": "globaler Frame-Name (MinimapButtonButton sucht 'MinimapButton' im Namen)",
    "RobsHandelMenue": "globaler Frame-Name (UISpecialFrames)",
    "RobsHandelGrob": "globaler Frame-Name des GROB-Fensters (UISpecialFrames)",
}

# Muss ein Hinweis den Ordner nennen, dann genau so (Plan 6a): der Ordnername steht nur in Klammern hinter "GROB-Daten".
ORDNER_HINWEIS = "GROB-Daten (Ordner RobsHandelDaten)"

# Die blanke Zeichenkette "RobsHandel" ist nur in diesen Zusammenhaengen intern (sonst waere es ein sichtbarer Name).
API_ZUSAMMENHANG = re.compile(r"GetAddOnMetadata|C_AddOns|IsAddOnLoaded|LoadAddOn|EnableAddOn|ADDON_LOADED|"
                              r"\b(name|addon|addonName|ladeName|n)\s*[=~]=\s*\"RobsHandel\"")

# Sichtbare Stellen in Dateien, die diese Welle nicht anfasst (Datei, Text der Zeichenkette). Nur abbauen, nie erweitern.
NOCH_OFFEN = [
]


def zeichenketten(quelle):
    """Alle Zeichenketten einer Lua-Quelle als (Zeile, Inhalt, Zeilentext); Kommentare werden uebersprungen."""
    aus = []
    zeilen = quelle.split("\n")
    i, n, zeile = 0, len(quelle), 1

    def lang_klammer(pos):
        """Bei '[' mit '[==[': Laenge der '=' zurueck, sonst None."""
        m = re.match(r"\[(=*)\[", quelle[pos:])
        return len(m.group(1)) if m else None

    while i < n:
        c = quelle[i]
        if c == "\n":
            zeile += 1
            i += 1
        elif quelle.startswith("--", i):
            stufe = lang_klammer(i + 2) if quelle.startswith("[", i + 2) else None
            if stufe is not None:
                ende = quelle.find("]" + "=" * stufe + "]", i)
                ende = n if ende < 0 else ende + stufe + 2
            else:
                ende = quelle.find("\n", i)
                ende = n if ende < 0 else ende
            zeile += quelle.count("\n", i, ende)
            i = ende
        elif c == "[" and lang_klammer(i) is not None:
            stufe = lang_klammer(i)
            start = i + stufe + 2
            ende = quelle.find("]" + "=" * stufe + "]", start)
            ende = n if ende < 0 else ende
            aus.append((zeile, quelle[start:ende], zeilen[zeile - 1]))
            zeile += quelle.count("\n", i, ende)
            i = ende + stufe + 2
        elif c in "\"'":
            j, teile = i + 1, []
            while j < n and quelle[j] != c and quelle[j] != "\n":
                if quelle[j] == "\\":
                    teile.append(quelle[j:j + 2])
                    j += 2
                else:
                    teile.append(quelle[j])
                    j += 1
            aus.append((zeile, "".join(teile), zeilen[zeile - 1]))
            i = j + 1
        else:
            i += 1
    return aus


def ist_intern(text, zeilentext):
    if text not in INTERN:
        return False
    if text == "RobsHandel":
        return bool(API_ZUSAMMENHANG.search(zeilentext))
    return True


def sichtbar(quelle):
    """Sichtbare "RobsHandel" einer Lua-Quelle: Liste von (Zeile, Text)."""
    return [(z, t) for z, t, zt in zeichenketten(quelle)
            if "RobsHandel" in t.replace(ORDNER_HINWEIS, "") and not ist_intern(t, zt)]


def fundstellen(pfad):
    return sichtbar(pfad.read_text(encoding="utf-8", errors="replace"))


class Zerleger(unittest.TestCase):
    def test_kommentare_und_zeichenketten(self):
        quelle = ('-- "RobsHandel" im Kommentar\n'
                  'print("RobsHandel: a") -- "x"\n'
                  '--[[ "RobsHandel" ]] local s = [[RobsHandel lang]]\n'
                  "local e = 'a\\'RobsHandel'\n")
        gefunden = [(z, t) for z, t, _ in zeichenketten(quelle) if "RobsHandel" in t]
        self.assertEqual(gefunden, [(2, "RobsHandel: a"), (3, "RobsHandel lang"), (4, "a\\'RobsHandel")])

    def test_ausnahmen(self):
        self.assertTrue(ist_intern("RobsHandelDB", "local db = RobsHandelDB"))
        self.assertTrue(ist_intern("RobsHandel", 'C_AddOns.GetAddOnMetadata("RobsHandel", "Version")'))
        self.assertFalse(ist_intern("RobsHandel", 'label = "RobsHandel",'))
        self.assertFalse(ist_intern("RobsHandel 0.29.0", 'tt:AddLine("RobsHandel 0.29.0")'))

    def test_ordnerhinweis(self):
        quelle = 'a = "Sind die GROB-Daten (Ordner RobsHandelDaten) an?"\nb = "Ist RobsHandelDaten an?"\n'
        self.assertEqual(sichtbar(quelle), [(2, "Ist RobsHandelDaten an?")])


class NameGrob(unittest.TestCase):
    def test_kein_sichtbares_robshandel(self):
        offen = Counter(NOCH_OFFEN)
        neu, gesehen = [], Counter()
        for pfad in sorted(ORDNER.glob("*.lua")):
            for zeile, text in fundstellen(pfad):
                schluessel = (pfad.name, text)
                if gesehen[schluessel] < offen[schluessel]:
                    gesehen[schluessel] += 1
                else:
                    neu.append(f"{pfad.name}:{zeile}: {text!r}")
        self.assertEqual(neu, [], "sichtbares 'RobsHandel' (GROB schreiben oder begruendete Ausnahme):\n" + "\n".join(neu))
        weg = sorted((offen - gesehen).elements())
        self.assertEqual(weg, [], "geduldete Stellen sind behoben, bitte aus NOCH_OFFEN streichen")

    def test_toc_titel(self):
        titel = [z for z in TOC.read_text(encoding="utf-8").splitlines() if z.startswith("## Title")]
        self.assertEqual(titel, ["## Title: GROB"])


if __name__ == "__main__":
    unittest.main()
