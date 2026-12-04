"""Syntaxpruefung aller Addon-Dateien mit einem echten Lua 5.1 (Robs Entscheidung E4, 02.12.2026): nur zum Testen, nie ausgeliefert.

Gesucht wird der Interpreter so:
  1. Umgebungsvariable GROB_LUA51 (oder wie bisher GROB_LUA): Pfad zu luac5.1/lua5.1 oder einem Ordner, der sie enthaelt,
  2. auf PATH: luac5.1, luac51, lua5.1, lua51, luac, lua,
  3. als letzter Versuch im Ordner %USERPROFILE%\\Tools\\lua51\\ (LuaBinaries).
Diese Suche gilt fuer alle Lua-Tests; lua_interpreter() unten liefert daraus den Interpreter (nicht luac).
Genommen wird nur ein Lua 5.1 (das Spiel nutzt 5.1; 5.2+ erlaubt z. B. goto). Gibt es keins, wird der Test sauber uebersprungen.
Mit luac: "luac -p datei" (nur uebersetzen). Mit lua: ein kleines Pruefskript ruft loadfile je Datei (fuehrt nichts aus).
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PROJEKT = Path(__file__).resolve().parent.parent
ORDNER = (PROJEKT / "addon" / "RobsHandel", PROJEKT / "addon" / "RobsHandelDaten")
WERKZEUG = Path(os.environ.get("USERPROFILE") or Path.home()) / "Tools" / "lua51"     # letzter Versuch, ohne Benutzernamen
UMGEBUNG = ("GROB_LUA51", "GROB_LUA")
NAMEN = ("luac5.1", "luac51", "lua5.1", "lua51", "luac", "lua")

PRUEFSKRIPT = """
local fehler = 0
for i = 1, #arg do
  local f, e = loadfile(arg[i])
  if not f then
    io.stderr:write(tostring(e) .. "\\n")
    fehler = fehler + 1
  end
end
if fehler > 0 then os.exit(1) end
"""


def _version(pfad):
    """Die Versionszeile des Interpreters, oder "" bei einem Fehler."""
    try:
        r = subprocess.run([str(pfad), "-v"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return (r.stdout + r.stderr).strip()


def _kandidaten():
    aus = []
    for name in UMGEBUNG:
        umgebung = os.environ.get(name)
        if umgebung:
            p = Path(umgebung)
            if p.is_dir():
                aus += [p / (n + ".exe") for n in NAMEN] + [p / n for n in NAMEN]
            else:
                aus.append(p)
    for n in NAMEN:
        gefunden = shutil.which(n)
        if gefunden:
            aus.append(Path(gefunden))
    if WERKZEUG.is_dir():
        aus += [WERKZEUG / (n + ".exe") for n in NAMEN]
        aus += sorted(WERKZEUG.glob("lua*.exe"))
    return aus


def finde_lua():
    """(pfad, ist_luac) eines Lua 5.1, oder (None, False)."""
    gesehen = set()
    for p in _kandidaten():
        if p in gesehen or not p.is_file():
            continue
        gesehen.add(p)
        if "5.1" in _version(p):
            return p, p.name.lower().startswith("luac")
    return None, False


def lua_dateien():
    return sorted(p for o in ORDNER if o.is_dir() for p in o.glob("*.lua"))


LUA, IST_LUAC = finde_lua()

_INTERPRETER = []


def lua_interpreter():
    """Pfad (str) eines Lua-5.1-Interpreters (lua5.1, nicht luac) aus derselben Suche, oder None. Einmal je Prozess gesucht."""
    if not _INTERPRETER:
        _INTERPRETER.append(next((str(p) for p in _kandidaten()
                                  if p.is_file() and not p.name.lower().startswith("luac") and "5.1" in _version(p)), None))
    return _INTERPRETER[0]


@unittest.skipUnless(LUA, "kein Lua 5.1 gefunden (GROB_LUA51, PATH oder %USERPROFILE%\\Tools\\lua51)")
class LuaSyntax(unittest.TestCase):
    def test_alle_addon_dateien_uebersetzen(self):
        dateien = lua_dateien()
        self.assertTrue(dateien)
        if IST_LUAC:
            for d in dateien:
                with self.subTest(d.name):
                    r = subprocess.run([str(LUA), "-p", str(d)], capture_output=True, text=True, timeout=60)
                    self.assertEqual(r.returncode, 0, r.stderr or r.stdout)
            return
        with tempfile.TemporaryDirectory() as ordner:
            skript = Path(ordner) / "pruefe.lua"
            skript.write_text(PRUEFSKRIPT, encoding="utf8")
            r = subprocess.run([str(LUA), str(skript)] + [str(d) for d in dateien], capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr or r.stdout)


if __name__ == "__main__":
    unittest.main()
