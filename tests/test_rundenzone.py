"""S15: Die Zone einer Runde ist der Ort der Taetigkeit, nicht der Ort, an dem die Runde begann.

Fall vom 03.12.2026: Rob loggt in Orgrimmar ein (der Client meldet Orgrimmar), nimmt das Portal nach Mount Hyjal (keine neue Zone im
Journal) und angelt dort. Bisher hiess die Runde "Orgrimmar". Neuere Addons schreiben die Zone an jeden Auswurf, Abbau und jede
Beute; die Runde bekommt die Zone mit den meisten dieser Ereignisse. Beispieldaten nur im Test.
"""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from handel.auswertung import journal
from tests import hilfe
from tests.test_journal import AAL, ERZ, ROB, T0, lua
from tests.test_listen_edit import LUA

QUELLE = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel"

ORG = dict(inst=0, typ="none", zone="Orgrimmar", sub="Valley of Strength")
HYJAL = dict(zone="Mount Hyjal", sub="Nordrassil")


def je(e):
    return {ROB: [dict(f, e=a, zeit=T0 + s, nr=i + 1) for i, (s, a, f) in enumerate(e)]}


def angeln(t, n, ort, abstand=20):
    """n Auswuerfe mit Fang ab Sekunde t, jedes Ereignis mit seinem Ort (ort = {} wie bei aelteren Addons)."""
    aus = []
    for i in range(n):
        aus += [(t + i * abstand, "wurf", dict(ort)), (t + i * abstand + 12, "loot", dict(ort, l=AAL, n=1, w="l", q="angel"))]
    return aus


class Regel(unittest.TestCase):
    def runde(self, e, **k):
        runden = journal.bilde(je(e), T0 + 90000, **k)[0]
        self.assertEqual(len(runden), 1)
        return runden[0]

    def test_start_in_der_stadt_taetigkeit_woanders(self):
        e = [(0, "ein", dict(ORG, login=1))] + angeln(1200, 10, HYJAL)       # Portal ohne Zonenmeldung, dann geangelt
        r = self.runde(e)
        self.assertEqual((r["art"], r["zone"], r["unterzone"]), ("angeln", "Mount Hyjal", "Nordrassil"))
        self.assertEqual(r["zonen"], [("Mount Hyjal", 20)])
        self.assertFalse(r["zone_von_hand"])

    def test_aeltere_aufzeichnung_ohne_zone_je_ereignis_bleibt_beim_letzten_ort(self):
        r = self.runde([(0, "ein", dict(ORG, login=1))] + angeln(1200, 5, {}))
        self.assertEqual((r["zone"], r["unterzone"], r["zonen"]), ("Orgrimmar", "Valley of Strength", []))

    def test_zwei_zonen_die_meisten_gewinnen_nicht_geteilt(self):
        e = [(0, "ein", dict(ORG, login=1))] + angeln(100, 2, dict(zone="Orgrimmar", sub="Valley of Honor")) + angeln(400, 6, HYJAL)
        r = self.runde(e)
        self.assertEqual(r["zone"], "Mount Hyjal")
        self.assertEqual(r["zonen"], [("Mount Hyjal", 12), ("Orgrimmar", 4)])
        self.assertEqual(r["auswuerfe"], 8)                                      # eine Runde, nicht am Wechsel geteilt
        # Gleichstand: die zuerst gesehene Zone
        r = self.runde(angeln(0, 3, dict(zone="Azshara")) + angeln(100, 3, HYJAL))
        self.assertEqual(r["zone"], "Azshara")

    def test_unbekanntes_gebiet_zeigt_den_namen_des_clients(self):
        neu = dict(zone="Brandneues Gebiet", sub="")
        r = self.runde([(0, "ein", dict(ORG, login=1))] + angeln(100, 4, neu))
        self.assertEqual((r["zone"], r["unterzone"]), ("Brandneues Gebiet", None))
        # Das Addon laesst eine leere Unterzone weg: fehlend gilt wie leer
        r = self.runde([(0, "ein", dict(ORG, login=1))] + angeln(100, 4, dict(zone="Brandneues Gebiet")))
        self.assertEqual((r["zone"], r["unterzone"]), ("Brandneues Gebiet", None))
        # Meldet der Client gar keinen Namen (leer), steht nichts da, nie der alte Ort
        r = self.runde([(0, "ein", dict(ORG, login=1))] + angeln(100, 4, dict(zone="", sub="")))
        self.assertIsNone(r["zone"])

    def test_bergbau_und_nebenfund(self):
        e = [(0, "ein", dict(ORG, login=1)), (500, "abbau", dict(zone="Winterspring")), (502, "loot", dict(zone="Winterspring", l=ERZ, n=3, w="l", q="abbau")),
             (900, "abbau", dict(zone="Winterspring")), (1000, "wurf", HYJAL), (1100, "abbau", dict(zone="Winterspring"))]
        r = self.runde(e)       # der Auswurf mitten in der Runde ist Nebenfund (S22: am Ende der Runde gehoerte er zur naechsten)
        self.assertEqual((r["art"], r["zone"], r["zonen"]), ("bergbau", "Winterspring", [("Winterspring", 4), ("Mount Hyjal", 1)]))

    def test_dungeon_heisst_weiter_wie_die_instanz(self):
        brd = dict(inst=1, typ="party", name="Blackrock Depths", iid=230, zone="Blackrock Depths")
        e = [(0, "ein", brd), (60, "geld", dict(k=100, w="anteil", zone="Blackrock Depths")), (600, "ein", dict(inst=0, zone="Searing Gorge"))]
        self.assertEqual(self.runde(e)["zone"], "Blackrock Depths")

    def test_hand_geht_vor(self):
        e = angeln(0, 3, HYJAL)
        r = self.runde(e, zonen_hand=[(ROB, 3, "Ashenvale")])                  # irgendein Ereignis der Runde
        self.assertEqual((r["zone"], r["unterzone"], r["zone_von_hand"]), ("Ashenvale", None, True))
        r = self.runde(e, zonen_hand=[("Anderer", 3, "Ashenvale")])            # anderer Charakter: gilt nicht
        self.assertEqual(r["zone"], "Mount Hyjal")


class MitDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.konfig, self.ordner = hilfe.neue_db("rundenzone")
        self.jetzt = T0 + 20000

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def zonen(self):
        return [tuple(z) for z in self.con.execute("SELECT zone, unterzone FROM runde ORDER BY beginn")]

    def test_rueckwirkend_beim_neurechnen_und_handkorrektur_bleibt(self):
        from handel.sammler import addon
        e = [(0, "ein", dict(ORG, login=1))] + angeln(1200, 2, dict(zone="Orgrimmar")) + angeln(1300, 6, HYJAL)
        addon.verarbeite(self.con, self.konfig, hilfe.gelesen(lua(e)), jetzt=self.jetzt)
        self.assertEqual(self.zonen(), [("Mount Hyjal", "Nordrassil")])
        qid, erste = self.con.execute("SELECT quell_id, erste_nr FROM runde").fetchone()
        self.assertEqual(journal.zonen_anteile(self.con), {qid: [("Mount Hyjal", 75), ("Orgrimmar", 25)]})
        # von Hand: bleibt bei jedem Neurechnen
        journal.korrigiere_zone(self.con, ROB, erste, "Ashenvale", self.jetzt)
        self.assertEqual(self.zonen(), [("Ashenvale", None)])
        journal.baue_neu(self.con, self.jetzt + 60)
        self.assertEqual(self.zonen(), [("Ashenvale", None)])
        # eine Teilung danach: die Korrektur gilt fuer die Runde, die ihr Ereignis enthaelt
        journal.korrigiere(self.con, "teilen", ROB, erste + 10, self.jetzt + 70)
        self.assertEqual(self.zonen(), [("Ashenvale", None), ("Mount Hyjal", "Nordrassil")])
        journal.korrigiere(self.con, "teilen", ROB, erste + 10, self.jetzt + 80)               # zurueckgenommen
        # leere Zone nimmt die Korrektur zurueck
        journal.korrigiere_zone(self.con, ROB, erste, "", self.jetzt + 90)
        self.assertEqual(self.zonen(), [("Mount Hyjal", "Nordrassil")])
        self.assertEqual(json.loads(self.con.execute("SELECT wert FROM meta WHERE schluessel=?", (journal.ZONE_HAND,)).fetchone()[0]), [])
        with self.assertRaises(ValueError):
            journal.korrigiere_zone(self.con, ROB, "1", "X", self.jetzt)


SKRIPT = r'''
local ordner = arg[1]
local function Gleich(a, b, was) if a ~= b then error("FEHLER: " .. tostring(was) .. ": " .. tostring(a) .. " ~= " .. tostring(b), 2) end end
local uhr = 1000
GetTime = function() return uhr end
time = function() return 1796000000 + math.floor(uhr) end
local zone, sub = "Orgrimmar", "Valley of Strength"
GetRealZoneText = function() return zone end
GetSubZoneText = function() return sub end
IsInInstance = function() return false, "none" end
LOOT_ITEM_SELF = "You receive loot: %s."
local RH = { zeitgeber = {}, ereignisse = {} }
function RH.Bei(e, f) RH.ereignisse[e] = RH.ereignisse[e] or {}; table.insert(RH.ereignisse[e], f) end
function RH.Spaeter() end
function RH.Fehler(was, text) error("Fehler " .. tostring(was) .. ": " .. tostring(text)) end
function RH.Sicher(was, f, ...) local ok, e = pcall(f, ...) if not ok then RH.Fehler(was, e) end end
function RH.Name() return "Tom Eiche" end
local function Feuer(e, ...) for _, f in ipairs(RH.ereignisse[e] or {}) do f(...) end end
RobsHandelDB = { nr = 0, journal = {} }
assert(loadfile(ordner .. "/Journal.lua"))("RobsHandel", RH)
Feuer("ADDON_LOADED", "RobsHandel")
Feuer("PLAYER_ENTERING_WORLD", true, false)                       -- Login in Orgrimmar
-- Portal nach Mount Hyjal: der Client meldet keine neue Zone
zone, sub = "Mount Hyjal", "Nordrassil"
local function Wurf() uhr = uhr + 20; Feuer("UNIT_SPELLCAST_CHANNEL_START", "player", "guid", 7620) end
local function Fang() uhr = uhr + 12; Feuer("LOOT_OPENED"); Feuer("CHAT_MSG_LOOT", "You receive loot: |cff9d9d9d|Hitem:13422::::::::60:::::|h[Eel]|h|r.") end
for i = 1, 3 do Wurf(); Fang() end
local j = RobsHandelDB.journal
Gleich(j[1].e, "ein", "Login"); Gleich(j[1].zone, "Orgrimmar", "Login-Zone")
local wurf, loot = 0, 0
for _, e in ipairs(j) do
  if e.e == "wurf" then wurf = wurf + 1; Gleich(e.zone, "Mount Hyjal", "Zone am Wurf"); Gleich(e.sub, "Nordrassil", "Unterzone am Wurf") end
  if e.e == "loot" then loot = loot + 1; Gleich(e.zone, "Mount Hyjal", "Zone an der Beute") end
end
Gleich(wurf, 3, "drei Wuerfe"); Gleich(loot, 3, "drei Faenge")
local z, zweite = RH.RundeZone()
Gleich(z, "Mount Hyjal", "laufende Runde"); Gleich(zweite, nil, "nur eine Zone")
-- zwei Zonen: die meisten gewinnen, die zweite mit Anteil
zone = "Azshara"
Wurf(); Fang()
local z2, zw, anteil = RH.RundeZone()
Gleich(z2, "Mount Hyjal", "meiste Ereignisse"); Gleich(zw, "Azshara", "zweite Zone"); Gleich(anteil, 25, "Anteil")
-- ein unbekanntes Gebiet: der Name, den der Client meldet
zone, sub = "Brandneues Gebiet", ""
for i = 1, 5 do Wurf(); Fang() end
Gleich((RH.RundeZone()), "Brandneues Gebiet", "unbekanntes Gebiet")
local letzte = RobsHandelDB.journal[#RobsHandelDB.journal]
Gleich(letzte.zone, "Brandneues Gebiet", "Zone geschrieben"); Gleich(letzte.sub, nil, "leere Unterzone nicht geschrieben")
print("ALLES OK")
'''


@unittest.skipUnless(LUA, "kein lua5.1")
class ImSpiel(unittest.TestCase):
    def test_journal_schreibt_zone_je_ereignis_und_laufende_runde(self):
        with tempfile.TemporaryDirectory() as ordner:
            skript = Path(ordner) / "zone.lua"
            skript.write_text(SKRIPT, encoding="utf8")
            r = subprocess.run([str(LUA), str(skript), str(QUELLE)], capture_output=True, text=True, timeout=60, encoding="utf8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALLES OK", r.stdout, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
