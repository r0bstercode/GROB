"""Jede Item-Zelle auf den Seiten bekommt ihr Bild.

bausteine.item holt Bild und Qualitaet aus markt (lager.Markt). Ein Aufruf ohne markt und ohne textur zeigt immer den Platzhalter
mit Anfangsbuchstaben, auch wenn das Bild in daten/icons liegt (Fehler vom 01.12.2026 in Analysen und Marktvergleich).
"""

import ast
import pathlib
import unittest

FENSTER = pathlib.Path(__file__).resolve().parent.parent / "handel" / "fenster"


def _ohne_bildquelle():
    fehlt = []
    for pfad in sorted(FENSTER.glob("*.py")):
        baum = ast.parse(pfad.read_text(encoding="utf-8"))
        for k in ast.walk(baum):
            if not (isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute) and k.func.attr == "item"
                    and isinstance(k.func.value, ast.Name) and k.func.value.id == "b"):
                continue
            namen = {w.arg for w in k.keywords}
            if k.args and isinstance(k.args[0], ast.Constant) and k.args[0].value is None:
                fehlt.append("%s:%d (konfig None)" % (pfad.name, k.lineno))  # ohne konfig findet icon() den Bildordner nicht
                continue
            if "markt" in namen or "textur" in namen or len(k.args) >= 5 or None in namen:
                continue
            fehlt.append("%s:%d" % (pfad.name, k.lineno))
    return fehlt


class ItemBilder(unittest.TestCase):
    def test_jeder_aufruf_hat_eine_bildquelle(self):
        self.assertEqual(_ohne_bildquelle(), [], "b.item ohne markt= oder textur= zeigt nur den Platzhalter")


if __name__ == "__main__":
    unittest.main()
