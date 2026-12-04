"""Die Geldregel des Addons fuer Lua-Tests (D-G3, doku\\Gestaltung-Regeln.md Abschnitt 5).

GELD_LUA ist der echte Block aus addon\\RobsHandel\\Kern.lua (zwischen "-- GELD ANFANG" und "-- GELD ENDE"): RH.Geld, RH.Gold,
RH.GoldGenau. Lua-Tests, die nur einzelne Grob-Dateien laden, setzen ihn nach "local RH = {}" ein, statt eine eigene Attrappe
von RH.Gold zu pflegen. buchstaben(text) macht aus den Muenzbildern wieder g/s/c, damit Erwartungen lesbar bleiben.
"""

import re
from pathlib import Path

KERN = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel" / "Kern.lua"

BILD = {
    "g": "|TInterface\\MoneyFrame\\UI-GoldIcon:0:0:2:0|t",
    "s": "|TInterface\\MoneyFrame\\UI-SilverIcon:0:0:2:0|t",
    "c": "|TInterface\\MoneyFrame\\UI-CopperIcon:0:0:2:0|t",
}


def geld_lua():
    roh = KERN.read_text(encoding="utf8")
    m = re.search(r"(?ms)^-- GELD ANFANG.*?^-- GELD ENDE$", roh)
    if not m:
        raise AssertionError("Kern.lua: Block GELD ANFANG/ENDE fehlt")
    return m.group(0)


GELD_LUA = geld_lua()


def buchstaben(text):
    """Muenzbilder -> Buchstaben (auch in verschachtelten Strukturen aus Listen und Dicts)."""
    if isinstance(text, str):
        for b, bild in BILD.items():
            text = text.replace(bild, b)
        return text
    if isinstance(text, dict):
        return {k: buchstaben(v) for k, v in text.items()}
    if isinstance(text, list):
        return [buchstaben(v) for v in text]
    if isinstance(text, tuple):
        return tuple(buchstaben(v) for v in text)
    return text


def mit_bildern(text):
    """"12g 05s" -> derselbe Text mit Muenzbildern (fuer Erwartungen, die die Bilder selbst pruefen)."""
    return re.sub(r"(\d)([gsc])\b", lambda m: m.group(1) + BILD[m.group(2)], text)
