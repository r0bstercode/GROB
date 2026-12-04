"""S22: Kurzrunden. Erst die Ursache (ein Vorkommen meldet drei Schlaege; einzelne Vorkommen unterwegs liegen weiter auseinander als
die Pause), dann der Filter: Kurzrunden fehlen unter "Aktivitaeten" in der Liste, zaehlen aber in allen Summen; die Wahl "alle
anzeigen" merkt sich das Programm (meta) bzw. das Addon (RobsHandelDB.kurzrundenZeigen). Beispieldaten nur im Test.
"""

import subprocess
import tempfile
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

from handel.auswertung import aktivitaet, journal, rundenhistorie
from handel.fenster import aktivitaetenseiten, server
from tests import hilfe
from tests.test_listen_edit import LUA
from tests.test_ux_analysen import pruefe

T0 = 1796000000
ROB = "Tom Eiche"
ERZ = "10620::::::::60:1491:::::::::"
AAL = "13422::::::::60:1491:::::::::"
QUELLE = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel"


def je(e):
    return {ROB: [dict(f, e=a, zeit=T0 + s, nr=i + 1) for i, (s, a, f) in enumerate(e)]}


def vorkommen(t, zone=None):
    """Ein Vorkommen, wie der Client es meldet: drei Schlaege im Abstand von vier Sekunden, je mit Beute."""
    z = dict(zone=zone) if zone else {}
    aus = []
    for i in range(3):
        aus += [(t + 4 * i, "abbau", dict(z)), (t + 4 * i + 1, "loot", dict(z, l=ERZ, n=2, w="l", q="abbau"))]
    return aus


def angeln(t, n, zone=None):
    z = dict(zone=zone) if zone else {}
    aus = []
    for i in range(n):
        aus += [(t + 30 * i, "wurf", dict(z)), (t + 30 * i + 15, "loot", dict(z, l=AAL, n=1, w="l", q="angel"))]
    return aus


def bilde(e):
    return journal.bilde(je(sorted(e, key=lambda x: x[0])), T0 + 90000)[0]


class Zusammenfassen(unittest.TestCase):
    def test_ein_vorkommen_beim_angeln_ist_ein_nebenfund(self):
        # So in Robs Aufzeichnung (02.12.2026): angeln, ein Vorkommen mit drei Schlaegen, weiter angeln. Vorher: drei Runden
        # (Angeln, 8 s Bergbau, Angeln), weil jeder Schlag als eigenes Vorkommen zaehlte.
        r = bilde(angeln(0, 10) + vorkommen(320) + angeln(340, 10))
        self.assertEqual([(x["art"], x["nebenfunde"]) for x in r], [("angeln", 1)])
        self.assertEqual(r[0]["aktiv_s"], 340 + 9 * 30 + 15)

    def test_drei_vorkommen_in_folge_sind_ein_wechsel(self):
        r = bilde(angeln(0, 5) + vorkommen(200) + vorkommen(260) + vorkommen(320))
        self.assertEqual([(x["art"], x["beginn"] - T0) for x in r], [("angeln", 0), ("bergbau", 200)])

    def test_wechsel_mit_langen_wegen_nimmt_die_vorkommen_mit(self):
        # Angeln bis 285, dann drei Vorkommen im Abstand von sechs Minuten: Die Pause schliesst die Angelrunde schon vor dem dritten
        # Vorkommen; die Vorkommen gehoeren trotzdem ganz zur Bergbaurunde.
        r = bilde(angeln(0, 10) + vorkommen(400) + vorkommen(760) + vorkommen(1120))
        self.assertEqual([(x["art"], x["beginn"] - T0, x["ende"] - T0, x["nebenfunde"]) for x in r], [("angeln", 0, 285, 0), ("bergbau", 400, 1129, 0)])
        self.assertEqual([i[:3] for i in r[0]["items"]], [("i:13422", "angeln", 10)])
        self.assertEqual([i[:3] for i in r[1]["items"]], [("i:10620", "bergbau", 18)])
        # ein Vorkommen und danach lange nichts: eine eigene (Kurz-)Runde, die Angelrunde endet beim letzten Fang
        r = bilde(angeln(0, 10) + vorkommen(400) + angeln(2000, 2))
        self.assertEqual([(x["art"], x["beginn"] - T0, x["ende"] - T0) for x in r], [("angeln", 0, 285), ("bergbau", 400, 409), ("angeln", 2000, 2045)])
        # am Ende der Aufzeichnung genauso; laeuft die abgespaltene Runde noch, bleibt sie offen
        r = journal.bilde(je(angeln(0, 10) + vorkommen(700) + vorkommen(760)), T0 + 1000)[0]
        self.assertEqual([(x["art"], x["beginn"] - T0, None if x["ende"] is None else x["ende"] - T0) for x in r], [("angeln", 0, 285), ("bergbau", 700, None)])
        # Eintritt in eine Instanz beendet beide
        brd = dict(inst=1, typ="party", name="Blackrock Depths", iid=230)
        r = bilde(angeln(0, 10) + vorkommen(300) + [(500, "ein", brd), (900, "ein", dict(inst=0, zone="Searing Gorge"))])
        self.assertEqual([(x["art"], x["beginn"] - T0) for x in r], [("angeln", 0), ("bergbau", 300), ("dungeon", 500)])

    def test_einsaetze(self):
        e = lambda t, a: dict(e=a, zeit=t)
        self.assertEqual(journal.einsaetze([e(0, "abbau"), e(4, "abbau"), e(8, "abbau"), e(30, "abbau"), e(34, "loot"), e(35, "abbau")]), 2)
        self.assertEqual(journal.einsaetze([e(0, "abbau"), e(4, "wurf"), e(6, "abbau")]), 3)       # ein Auswurf dazwischen trennt
        self.assertEqual(journal.einsaetze([e(0, "abbau"), e(0 + journal.VORKOMMEN + 1, "abbau")]), 2)

    def test_erzroute_mit_kurzen_wegen_ist_eine_runde_auch_ueber_eine_zonengrenze(self):
        e = vorkommen(0, "Winterspring") + vorkommen(200, "Winterspring") + vorkommen(500, "Moonglade") + vorkommen(1100, "Winterspring")
        r = bilde(e)
        self.assertEqual(len(r), 1)                                       # ein Zonenwechsel teilt nicht, die Pause entscheidet
        self.assertEqual((r[0]["zone"], r[0]["zonen"]), ("Winterspring", [("Winterspring", 18), ("Moonglade", 6)]))         # Schlaege und Beute
        self.assertEqual(r[0]["stueck"], 4 * 3 * 2)

    def test_einzelne_vorkommen_unterwegs_bleiben_eigene_kurzrunden(self):
        # Vorkommen 19 und 27 Minuten auseinander, in anderen Zonen: Die Reise ist keine Farmzeit, also eigene Runden (der Filter blendet sie aus)
        r = bilde(vorkommen(0, "Western Plaguelands") + vorkommen(1132, "Hillsbrad Foothills") + vorkommen(2772, "The Barrens"))
        self.assertEqual([(x["art"], x["zone"], x["aktiv_s"]) for x in r],
                         [("bergbau", "Western Plaguelands", 9), ("bergbau", "Hillsbrad Foothills", 9), ("bergbau", "The Barrens", 9)])
        self.assertGreaterEqual(journal.BERGBAU_PAUSE, 300)               # der Abstand zum Zusammenfassen liegt ueber den fuenf Minuten des Plans


def runde(dauer, wert=0, muenzen=0, items=(), offen=False):
    return dict(dauer_s=dauer, wert=wert, muenzen=muenzen, items=[dict(qualitaet=q) for q in items], offen=offen)


class Regel(unittest.TestCase):
    def test_kurzrunde(self):
        self.assertTrue(aktivitaet.kurzrunde(runde(8, wert=5000, items=(1, 1))))
        self.assertTrue(aktivitaet.kurzrunde(runde(0)))
        self.assertTrue(aktivitaet.kurzrunde(runde(59, wert=15000, muenzen=5000)))                 # genau 2 g: noch ausgeblendet
        self.assertFalse(aktivitaet.kurzrunde(runde(60, wert=0)))                                    # ab 60 s sichtbar
        self.assertFalse(aktivitaet.kurzrunde(runde(8, wert=20001)))                                 # ueber 2 g
        self.assertFalse(aktivitaet.kurzrunde(runde(8, wert=100, items=(1, 3))))                     # ein seltenes Item
        self.assertFalse(aktivitaet.kurzrunde(runde(8, offen=True)))                                 # laeuft noch
        self.assertEqual((aktivitaet.KURZ_S, aktivitaet.KURZ_WERT, aktivitaet.KURZ_QUALITAET), (60, 20000, 3))

    def test_letzte_traegt_kurz_und_summen_bleiben(self):
        alle = [dict(runde(8, wert=100), art="bergbau", beginn=T0, zone="X", charakter="Rob"),
                dict(runde(3600, wert=50000), art="angeln", beginn=T0 + 100, zone="Y", charakter="Rob")]
        letzte = rundenhistorie.letzte(None, None, T0 + 9000, 5, alle)
        self.assertEqual([(x["art"], x["kurz"]) for x in letzte], [("angeln", False), ("bergbau", True)])
        self.assertEqual(rundenhistorie.summe(alle)["runden"], 2)        # die Kurzrunde zaehlt weiter mit


class Seite(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("kurzrunden")
        self.nr = 0
        for i, zone in enumerate(("Western Plaguelands", "Hillsbrad Foothills", "The Barrens")):
            self.schreibe("bergbau", T0 + i * 2000, 6, zone=zone)         # drei Kurzrunden ohne Wert
        self.schreibe("bergbau", T0 + 7000, 5, muenzen=30000, zone="Azshara")   # kurz, aber 3 g: bleibt sichtbar
        self.schreibe("angeln", T0 + 9000, 1800, zone="Feralas")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def schreibe(self, art, beginn, dauer, muenzen=0, zone="Western Plaguelands"):
        self.nr += 1
        with self.con:
            self.con.execute("INSERT INTO runde (quelle, quell_id, art, charakter, zone, beginn, ende, letzte_aktivitaet, aktiv_s, muenzen, bekannt_seit) "
                             "VALUES (?,?,?,?,?,?,?,?,?,?,?)", ("robshandel", "t%d" % self.nr, art, ROB, zone, beginn, beginn + dauer, beginn + dauer, dauer, muenzen, beginn))

    def seite(self):
        html = aktivitaetenseiten.seite_aktivitaeten(self.con, self.k, T0 + 20000, "tok", "runden", {})
        pruefe(self, html, "Aktivitäten")
        return html

    def zeilen(self, html):
        tabelle = html[html.index("id='runden'"):]
        return tabelle[:tabelle.index("</table>")].count("<tbody")

    def test_ausgeblendet_und_alle_anzeigen(self):
        html = self.seite()
        self.assertIn("3 Kurzrunden ausgeblendet", html)
        self.assertIn("<button>alle anzeigen</button>", html)
        self.assertIn("action='/aktivitaeten_kurz'", html)
        self.assertIn("name='zeigen' value='1'", html)
        self.assertEqual(self.zeilen(html), 2)                            # die 3-g-Kurzrunde und die Angelrunde
        self.assertRegex(html, r"Runden</[^>]+>\s*<[^>]+>5<")             # die Kachel zaehlt alle fuenf
        aktivitaet.merke_kurzrunden_zeigen(self.con, True)
        html = self.seite()
        self.assertEqual(self.zeilen(html), 5)
        self.assertIn("Kurzrunden ausblenden", html)
        self.assertIn("name='zeigen' value='0'", html)
        aktivitaet.merke_kurzrunden_zeigen(self.con, False)
        self.assertFalse(aktivitaet.kurzrunden_zeigen(self.con))

    def test_ohne_kurzrunden_keine_zeile(self):
        with self.con:
            self.con.execute("DELETE FROM runde WHERE aktiv_s < 60")
        self.assertNotIn("Kurzrunde", self.seite())

    def test_wahl_ueber_den_server(self):
        srv = server.starte(self.k, port=0)
        try:
            basis = "http://127.0.0.1:%d" % srv.server_address[1]

            def sende(zeigen, token=None):
                daten = urllib.parse.urlencode(dict(token=token or srv.token, zeigen=zeigen)).encode()
                return urllib.request.urlopen(urllib.request.Request(basis + "/aktivitaeten_kurz", data=daten, method="POST"), timeout=10).read().decode("utf8")
            antwort = sende("1")
            self.assertIn("<title>Aktivitäten", antwort)
            self.assertTrue(aktivitaet.kurzrunden_zeigen(self.con))
            self.assertIn("Kurzrunden ausblenden", antwort)
            sende("0")
            self.assertFalse(aktivitaet.kurzrunden_zeigen(self.con))
            with self.assertRaises(urllib.error.HTTPError):
                sende("1", token="falsch")
            self.assertFalse(aktivitaet.kurzrunden_zeigen(self.con))
        finally:
            srv.shutdown()
            srv.server_close()


SKRIPT = r'''
local ordner = arg[1]
local function Gleich(a, b, was) if a ~= b then error("FEHLER: " .. tostring(was) .. ": " .. tostring(a) .. " ~= " .. tostring(b), 2) end end
local uhr = 1000
GetTime = function() return uhr end
time = function() return 1796000000 + math.floor(uhr) end
GetRealZoneText = function() return "Azshara" end
GetSubZoneText = function() return "" end
IsInInstance = function() return false, "none" end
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
local function Wurf() uhr = uhr + 25; Feuer("UNIT_SPELLCAST_CHANNEL_START", "player", "guid", 7620) end
LOOT_ITEM_SELF_MULTIPLE = "You receive loot: %sx%d."
local function Vorkommen()
  for i = 1, 3 do
    uhr = uhr + 4; Feuer("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", 2575)
    Feuer("CHAT_MSG_LOOT", "You receive loot: |cffffffff|Hitem:10620::::::::60:::::|h[Thorium Ore]|h|rx2.")
  end
end
for i = 1, 5 do Wurf() end
local erste = RH.runde
Vorkommen()                                           -- ein Vorkommen mit drei Schlaegen beim Angeln: Nebenfund
for i = 1, 3 do Wurf() end
Gleich(RH.runde, erste, "dieselbe Angelrunde")
Gleich(RH.runde.art, "angeln", "Art"); Gleich(RH.runde.abbau, 3, "drei Schlaege"); Gleich(RH.runde.vorkommen, 1, "ein Vorkommen")
Gleich(RH.zaehler.abbau, 3, "Zaehler Schlaege"); Gleich(RH.zaehler.vorkommen, 1, "Zaehler Vorkommen")
uhr = uhr + 20; local erstes = uhr + 4
Vorkommen(); uhr = uhr + 20; Vorkommen(); uhr = uhr + 20; Vorkommen()   -- drei Vorkommen in Folge: Wechsel
Gleich(RH.runde.art, "bergbau", "Wechsel nach drei Vorkommen")
Gleich(RH.runde.vorkommen, 3, "die neue Runde beginnt am ersten Vorkommen"); Gleich(RH.runde.abbau, 9, "mit allen Schlaegen")
Gleich(RH.runde.beginn, time() - uhr + erstes, "Beginn beim ersten Vorkommen")
Gleich(RH.runde.items[10620], 18, "Erz der drei Vorkommen")
-- Wechsel mit langen Wegen: Angeln, dann drei Vorkommen im Abstand von sechs Minuten. Die Pause der Angelrunde laeuft vorher ab;
-- die Vorkommen gehoeren trotzdem ganz zur Bergbaurunde.
uhr = uhr + 2000
for i = 1, 5 do Wurf() end
local angel = RH.runde
Gleich(angel.art, "angeln", "neue Angelrunde")
uhr = uhr + 60; local start = uhr + 4
Vorkommen(); uhr = uhr + 360; Vorkommen()
Gleich(RH.runde, angel, "nach zwei Vorkommen noch die Angelrunde (Nebenfund)")
uhr = uhr + 360; Vorkommen()
Gleich(RH.runde.art, "bergbau", "Bergbau nach Ablauf der Angelpause")
Gleich(RH.runde.beginn, 1796000000 + start, "beginnt beim ersten Vorkommen")
Gleich(RH.runde.vorkommen, 3, "alle drei Vorkommen"); Gleich(RH.runde.items[10620], 18, "alles Erz")
-- ein einzelnes Vorkommen mitten im Angeln bleibt Nebenfund, auch nach Ablauf von dessen Pause, wenn wieder geangelt wird
uhr = uhr + 3000
for i = 1, 3 do Wurf() end
local mitte = RH.runde
Vorkommen(); Wurf(); Wurf()
Gleich(RH.runde, mitte, "Angelrunde bleibt"); Gleich(RH.runde.nf, nil, "kein Nebenfund am Ende")
-- Kurzrunden in der Anzeige
Gleich(RH.RundeKurz({ dauer = 8, wert = 500, muenzen = 0 }), true, "kurz ohne Feld")
Gleich(RH.RundeKurz({ dauer = 8, wert = 30000 }), false, "wertvoll")
Gleich(RH.RundeKurz({ dauer = 120, wert = 0 }), false, "lang")
Gleich(RH.RundeKurz({ dauer = 8, wert = 0, kurz = 0 }), false, "Programm sagt: sichtbar (z. B. seltenes Item)")
Gleich(RH.RundeKurz({ dauer = 600, kurz = 1 }), true, "Programm sagt: kurz")
local liste = { { dauer = 8 }, { dauer = 900, wert = 1 }, { dauer = 5 } }
local sicht, weg = RH.SichtbareRunden(liste)
Gleich(#sicht, 1, "eine sichtbar"); Gleich(weg, 2, "zwei ausgeblendet")
Gleich(RH.KurzrundenZeigen(), false, "Vorgabe: ausblenden")
RH.SetzeKurzrundenZeigen(true)
Gleich(RobsHandelDB.kurzrundenZeigen, true, "in den SavedVariables")
sicht, weg = RH.SichtbareRunden(liste)
Gleich(#sicht, 3, "alle"); Gleich(weg, 0, "keine ausgeblendet")
RH.SetzeKurzrundenZeigen(false)
Gleich(RobsHandelDB.kurzrundenZeigen, nil, "Vorgabe wird nicht gespeichert")
print("ALLES OK")
'''


@unittest.skipUnless(LUA, "kein lua5.1")
class ImSpiel(unittest.TestCase):
    def test_journal_zaehlt_vorkommen_und_blendet_kurzrunden_aus(self):
        with tempfile.TemporaryDirectory() as ordner:
            skript = Path(ordner) / "kurz.lua"
            skript.write_text(SKRIPT, encoding="utf8")
            r = subprocess.run([str(LUA), str(skript), str(QUELLE)], capture_output=True, text=True, timeout=60, encoding="utf8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALLES OK", r.stdout, r.stdout + r.stderr)


class Anzeige(unittest.TestCase):
    def test_grob_aktivitaeten_und_leiste_nutzen_die_regel(self):
        g = (QUELLE / "GrobAktivitaeten.lua").read_text(encoding="utf8")
        for teil in ('kurz_weg = "%d Kurzrunden ausgeblendet · alle anzeigen"', 'kurz_weg = "%d short runs hidden · show all"', "RH.SetzeKurzrundenZeigen(",
                     "KurzVerweis(r.listeKarte, weg, kurz)"):
            self.assertIn(teil, g, teil)
        leiste = (QUELLE / "Leiste.lua").read_text(encoding="utf8")
        self.assertEqual(leiste.count("SichtbareToolRunden()"), 3)        # Definition, /rh runden, Tooltip


if __name__ == "__main__":
    unittest.main()
