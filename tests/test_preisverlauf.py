"""Preisgraphen S3 (doku\\Preisverlauf-Daten-2026-12-03.md): Rechnung handel\\auswertung\\preisverlauf.py, Bausteine sparkline und
preisgraph in handel\\fenster\\bausteine.py, Abschnitt preisVerlauf in handel\\grobexport\\verlauf.py.

Rechnung an festen Daten: Tagesmedian und Tagestief, Luecken bleiben None, Tageswert (d) nur fuer den Mindestpreis, Teiltag heute,
Preis aus dem juengsten Stand, Mitte und Lage-Schwellen wie vorratskauf.preislage, zu wenig Tage. SVG: Platzhalter gleicher Groesse,
Luecke bricht die Linie, Farbe nach Lage, Kurzinfo. Export: Feldaufbau, relative Reihe, Budget mit 1.000 Items, gleiche Bytes,
Auswahl umfasst marktSuche, Anmeldung, Lua 5.1 liest den Abschnitt (mit Interpreter, sonst uebersprungen).
"""

import calendar
import datetime
import re
import sqlite3
import subprocess
import tempfile
import time
import unittest
from unittest import mock  # noqa: F401  (unittest.mock)
from pathlib import Path

from handel import addon_export as ae
from handel.auswertung import preisverlauf as pv
from handel.fenster import bausteine as b
from handel.grobexport import markt as gm
from handel.grobexport import verlauf as gv
from tests.test_grob_kalender import lua_interpreter

KONFIG = {"versorgung": {"guenstig_unter": 0.05, "teuer_ueber": 0.10, "vergleich_tage": 14}}
JETZT = int(time.mktime(datetime.datetime(2026, 12, 2, 15, 0).timetuple()))
M = {"id": 1}
LUA = lua_interpreter()


def db():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript("""
        CREATE TABLE oeff_stand (markt_id INTEGER, quellzeit INTEGER, vollstaendig INTEGER);
        CREATE TABLE oeff_preis (markt_id INTEGER, item_id INTEGER, aufloesung TEXT, zeit INTEGER, min_unit INTEGER, herkunft TEXT);
        CREATE TABLE liste (id INTEGER PRIMARY KEY, erledigt INTEGER, geloescht INTEGER);
        CREATE TABLE liste_zeile (id INTEGER PRIMARY KEY, liste_id INTEGER, item TEXT, geloescht INTEGER);
        CREATE TABLE beobachtung (item TEXT, bekannt_seit INTEGER, entfernt_seit INTEGER);
        CREATE TABLE empfehlung (item TEXT, zuletzt INTEGER);
    """)
    return con


def mitternacht(tage_zurueck):
    """0 Uhr Ortszeit vor tage_zurueck Tagen (0 = heute)."""
    d = datetime.date.fromtimestamp(JETZT) - datetime.timedelta(days=tage_zurueck)
    return int(time.mktime(d.timetuple()))


def stunde(con, nr, tage_zurueck, std, preis, herkunft="historie"):
    con.execute("INSERT INTO oeff_preis VALUES (1, ?, 'h', ?, ?, ?)", (nr, mitternacht(tage_zurueck) + std * 3600, preis, herkunft))


def stand(con, zeit):
    con.execute("INSERT INTO oeff_stand VALUES (1, ?, 1)", (zeit,))


class Rechnung(unittest.TestCase):
    def setUp(self):
        pv._SPEICHER.clear()

    def tw(self, con, nummern, **kw):
        return pv.tageswerte(con, KONFIG, JETZT, nummern, m=M, **kw)

    def test_tageswerte_luecken_und_tagestief(self):
        con = db()
        for std, p in ((1, 100), (2, 300), (3, 200), (4, 400)):     # vor 3 Tagen: Median 250, Tief 100
            stunde(con, 7, 3, std, p)
        stunde(con, 7, 1, 5, 120)                                     # gestern ein Wert
        stunde(con, 7, 0, 1, 90)                                      # heute 2 Stundenwerte
        stunde(con, 7, 0, 2, 110)
        con.execute("INSERT INTO oeff_preis VALUES (1, 7, 'h', ?, NULL, 'historie')", (mitternacht(2) + 3600,))   # ohne Preis: zaehlt nicht
        tag5 = datetime.date.fromtimestamp(JETZT) - datetime.timedelta(days=5)
        utc0 = calendar.timegm(tag5.timetuple())                     # Tageswert des Anbieters (0 Uhr UTC) vor 5 Tagen
        con.execute("INSERT INTO oeff_preis VALUES (1, 7, 'd', ?, 77, 'historie')", (utc0,))
        v = self.tw(con, [7, 8])
        self.assertEqual(set(v), {7, 8})
        a = v[7]
        self.assertEqual(len(a["tage"]), pv.TAGE_LANG)
        self.assertEqual(a["tage"][-1], datetime.date.fromtimestamp(JETZT))
        self.assertEqual(a["normal"][-4:], [250, None, 120, 100])
        self.assertEqual(a["mindest"][-4:], [100, None, 120, 90])
        self.assertEqual(a["stunden"][-4:], [4, 0, 1, 2])
        self.assertEqual((a["normal"][-6], a["mindest"][-6]), (None, 77))   # Tageswert nur fuer den Mindestpreis
        self.assertEqual(a["normal"][:20], [None] * 20)
        leer = v[8]
        self.assertEqual((set(leer["normal"]), set(leer["mindest"]), leer["preis"], leer["mitte"], leer["lage"]), ({None}, {None}, None, None, None))
        self.assertEqual(self.tw(con, []), {})
        with unittest.mock.patch("handel.auswertung.marktdaten.markt", return_value=None):
            self.assertEqual(pv.tageswerte(con, KONFIG, JETZT, [7]), {})            # ohne oeffentliche Marktdaten

    def test_ein_wert_und_zu_wenig_tage(self):
        con = db()
        stunde(con, 5, 1, 3, 1000)
        stunde(con, 5, 2, 3, 1000)
        stand(con, JETZT - 600)
        stunde(con, 5, 0, 14, 500, "uebersicht")                     # im Stand (Fenster ohne vorigen Stand: 1 h)
        v = self.tw(con, [5])[5]
        self.assertEqual(v["preis"], 500)
        self.assertEqual((v["mitte"], v["mitte_tage"]), (1000, 2))
        self.assertAlmostEqual(v["abstand"], -0.5)
        self.assertIsNone(v["lage"])                                 # erst ab vorratskauf.MIN_TAGE = 3 Tagen
        k = pv.kurz(v)
        self.assertEqual(len(k["normal"]), pv.TAGE_KURZ)
        self.assertEqual(sum(1 for w in k["normal"] if w is not None), 3)

    def lage_bei(self, preis):
        pv._SPEICHER.clear()
        con = db()
        for t in (1, 2, 3):
            stunde(con, 9, t, 3, 10000)
        return self.tw(con, [9], preise={9: preis})[9]["lage"]

    def test_lage_schwellen_wie_versorgung(self):
        self.assertEqual(self.lage_bei(9500), "günstig")             # genau 5 % darunter
        self.assertEqual(self.lage_bei(9501), "normal")
        self.assertEqual(self.lage_bei(10999), "normal")
        self.assertEqual(self.lage_bei(11000), "teuer")              # genau 10 % darueber
        self.assertEqual(pv.lage_wort(None, KONFIG), None)
        self.assertEqual(pv.lage_wort(-0.2, KONFIG), "günstig")

    def test_mitte_ohne_heute_und_nur_vergleich_tage(self):
        con = db()
        for t in range(1, 21):
            stunde(con, 3, t, 3, 100 if t <= 14 else 900)              # Tage 15 bis 20 liegen ausserhalb der 14 Vergleichstage
        stunde(con, 3, 0, 3, 5000)                                    # heute zaehlt nicht zur Mitte
        v = self.tw(con, [3])[3]
        self.assertEqual((v["mitte"], v["mitte_tage"]), (100, 14))
        self.assertEqual(v["normal"][-1], 5000)
        from handel.fenster import marktansicht
        marktansicht._MITTEN.clear()
        with unittest.mock.patch("handel.auswertung.marktdaten.letzter_stand", return_value=None):
            self.assertEqual(marktansicht.mitten(con, KONFIG, M, JETZT, [3])[3], (v["mitte"], v["mitte_tage"]))

    def test_preis_nur_aus_dem_juengsten_stand(self):
        con = db()
        stand(con, JETZT - 7200)
        stand(con, JETZT - 600)
        stunde(con, 4, 0, 13, 700, "uebersicht")                     # gehoert zum alten Stand
        v = self.tw(con, [4])[4]
        self.assertIsNone(v["preis"])
        pv._SPEICHER.clear()
        con.execute("INSERT INTO oeff_preis VALUES (1, 4, 'h', ?, 650, 'uebersicht')", (JETZT - 900,))
        self.assertEqual(self.tw(con, [4])[4]["preis"], 650)

    def test_viele_items_eine_abfrage_je_teil(self):
        con = db()
        for nr in range(1, 1201):
            stunde(con, nr, 1, 3, nr)
        aufrufe = []
        con.set_trace_callback(lambda sql: aufrufe.append(sql) if "FROM oeff_preis" in sql else None)
        v = self.tw(con, list(range(1, 1201)))
        self.assertEqual(v[1000]["normal"][-2], 1000)
        self.assertLessEqual(len(aufrufe), 3)                         # Stunden, Tageswerte (ab GANZ_AB ohne IN-Liste); ohne Stand kein Preis
        aufrufe.clear()
        self.tw(con, list(range(1, 1201)))
        self.assertEqual(aufrufe, [])                                 # zwischengespeichert


class Sparkline(unittest.TestCase):
    def groesse(self, svg):
        return re.search(r"width='(\d+)' height='(\d+)'", svg).groups()

    def test_platzhalter_gleicher_breite(self):
        voll = b.sparkline([1, 2, 3])
        for leer in (b.sparkline([]), b.sparkline([None, 5, None]), b.sparkline(None)):
            self.assertEqual(self.groesse(leer), self.groesse(voll))
            self.assertEqual(self.groesse(leer), (str(b.SPARK_BREITE), str(b.SPARK_HOEHE)))
            self.assertNotIn("polyline", leer)
            self.assertIn("<title>14 Tage: zu wenig Verlauf</title>", leer)

    def test_luecke_unterbricht_und_letzter_punkt(self):
        s = b.sparkline([100, 110, None, 120, 130, None, 125])
        self.assertEqual(s.count("<polyline"), 2)
        self.assertEqual(s.count("class='letzter'"), 1)
        self.assertEqual(s.count("<circle"), 2)                       # der einzelne letzte Wert und die Hervorhebung
        self.assertNotIn("<script", s)
        self.assertNotIn("style=", s)

    def test_farbe_nach_lage(self):
        for lage, farbe in (("günstig", "#5cc46b"), ("teuer", "#ee6a5f"), ("normal", "#7ab2ff"), (None, "#9aa3ad")):
            s = b.sparkline([1, 2, 3], lage)
            self.assertIn("stroke='%s'" % farbe, s, lage)

    def test_kurzinfo_und_verlauf_als_dict(self):
        v = dict(normal=[None] * 16 + [20000, 25000, 15000], lage="günstig", preis=14500)
        s = b.sparkline(v)
        titel = re.search(r"<title>(.*?)</title>", s).group(1)
        self.assertTrue(titel.startswith("14 Tage: von "), titel)
        self.assertIn(b._s.e(b._s.geld(15000)), titel)
        self.assertIn(b._s.e(b._s.geld(25000)), titel)
        self.assertIn("heute %s" % b._s.e(b._s.geld(14500)), titel)
        self.assertIn("(günstig)", titel)
        self.assertIn("stroke='#5cc46b'", s)
        # nur die letzten 14 Werte zaehlen
        self.assertEqual(b.sparkline([1] * 13 + [None, None, 5]).count("<polyline"), 1)

    def test_gleiche_werte_flache_linie(self):
        s = b.sparkline([500, 500, 500])
        self.assertIn("points='2.5,9.0 32.0,9.0 61.5,9.0'", s)


class Preisgraph(unittest.TestCase):
    def verlauf(self):
        heute = datetime.date.fromtimestamp(JETZT)
        return dict(tage=[heute - datetime.timedelta(days=29 - i) for i in range(30)], normal=[None] * 25 + [2000, 2100, None, 1900, 1800],
                    mindest=[None] * 25 + [1800, 1900, None, 1700, 1600], stunden=[0] * 25 + [24, 24, 0, 24, 15])

    def test_linien_marken_und_tage(self):
        g = b.preisgraph(self.verlauf(), JETZT, 14, marken=[(JETZT - 3600, 1750, "kauf"), (JETZT - 86400 * 40, 99, "verkauf")])
        self.assertEqual(g.count('<polyline class="normal"'), 2)
        self.assertEqual(g.count('<polyline class="mindest"'), 2)
        self.assertEqual(g.count('class="kauf"'), 1)
        self.assertNotIn('class="verkauf"', g)                       # ausserhalb des Zeitraums
        self.assertEqual(g.count('<rect class="tag"'), 14)
        self.assertIn("<ol class='tage n14'>", g)
        self.assertIn("(heute)", g)
        self.assertIn("Normalpreis unbekannt", g)
        self.assertEqual(b.preisgraph(self.verlauf(), JETZT, 30).count('<rect class="tag"'), 30)

    def test_leer(self):
        v = self.verlauf()
        v["normal"] = [None] * 29 + [5]
        v["mindest"] = [None] * 30
        self.assertIn("class='leer'", b.preisgraph(v, JETZT))

    def test_hilfswerte(self):
        self.assertEqual(b.hilfswerte(12000, 38000), [20000, 30000])
        self.assertEqual(b.hilfswerte(1400, 2400), [1500, 2000])
        self.assertEqual(b.hilfswerte(5, 5), [])
        self.assertLessEqual(len(b.hilfswerte(0, 999999)), 3)

    def test_muster_zeigt_beide(self):
        from tests import hilfe
        con, k, ordner = hilfe.neue_db("preisverlauf_muster")
        try:
            seite = b.seite_muster(con, k, JETZT)
        finally:
            hilfe.raeume_auf(con, ordner)
        for teil in ("Kleiner Preisgraph", "Großer Preisgraph", "class='preis-spark'", "class='letzter'", '<polyline class="normal"',
                     '<polyline class="mindest"', 'class="kauf"', 'class="verkauf"', "<ol class='tage n30'>"):
            self.assertIn(teil, seite)


class Export(unittest.TestCase):
    def setUp(self):
        pv._SPEICHER.clear()

    def test_eintrag(self):
        v = dict(normal=[None] * 12 + [1000, 2000], mindest=[None] * 12 + [500, 1500], lage="günstig", abstand=-0.183, preis=1519)
        self.assertEqual(gv.eintrag(v), "g,-18,168,dw,1jk,............kZ,............0F")
        self.assertIsNone(gv.eintrag(dict(normal=[None] * 14, mindest=[1] * 14, lage=None, abstand=None, preis=None)))
        ohne = gv.eintrag(dict(normal=[700] * 14, mindest=[None] * 14, lage=None, abstand=0.5, preis=None))
        self.assertEqual(ohne, ",,," + gv.b36(700) + "," + gv.b36(700) + "," + "0" * 14 + "," + "." * 14)

    def test_reihe_hin_und_zurueck(self):
        werte = [None, 1000, 1234, 99999, None, 50000]
        text = gv.reihe_text(werte, 1000, 99999)
        zurueck = gv.reihe_werte(text, 1000, 99999)
        for a, z in zip(werte, zurueck):
            if a is None:
                self.assertIsNone(z)
            else:
                self.assertLessEqual(abs(a - z), (99999 - 1000) / 61.0 / 2 + 1e-6)

    def baue(self, con, posten=(), zettel=None):
        with unittest.mock.patch("handel.auswertung.marktdaten.markt", return_value=M):
            return gv.abschnitte(con, KONFIG, JETZT, dict(markt=None, posten=list(posten), zettel=zettel))

    def test_abschnitt_und_gleiche_bytes(self):
        con = db()
        con.execute("INSERT INTO liste VALUES (1, NULL, NULL)")
        con.executemany("INSERT INTO liste_zeile (liste_id, item) VALUES (1, ?)", [("i:20",), ("i:10",), ("i:30",)])
        for t in range(14):
            stunde(con, 10, t, 3, 1000 + 10 * t)
            stunde(con, 20, t, 3, 5000)
        stand(con, JETZT - 600)
        stunde(con, 20, 0, 14, 4000, "uebersicht")
        d = self.baue(con)["preisVerlauf"]
        self.assertEqual(set(d), {"v", "ab", "bis", "n", "stand", "items"})
        self.assertEqual((d["v"], d["n"], d["stand"]), (1, 14, JETZT - 600))
        self.assertEqual(d["bis"], datetime.date.fromtimestamp(JETZT).isoformat())
        self.assertEqual(list(d["items"]), [10, 20])                  # 30 ohne Werte faellt weg, aufsteigend
        self.assertTrue(d["items"][20].startswith("g,-20,"))
        eins = ae._lua(self.baue(con))
        pv._SPEICHER.clear()
        self.assertEqual(ae._lua(self.baue(con)), eins)
        self.assertEqual(self.baue(db()), {})

    def test_auswahl_umfasst_marktsuche(self):
        con = db()
        con.execute("INSERT INTO liste VALUES (1, NULL, NULL)")
        con.executemany("INSERT INTO liste_zeile (liste_id, item) VALUES (1, ?)", [("i:%d" % (100 + i),) for i in range(200)])
        con.executemany("INSERT INTO beobachtung VALUES (?, 1, NULL)", [("i:5",), ("i:6",)])
        con.executemany("INSERT INTO empfehlung VALUES (?, ?)", [("i:40", JETZT - 100), ("i:41", JETZT - 10 * 86400)])
        posten = [dict(item="i:%d" % (1000 + i), N=i, gesamt=1) for i in range(100)]
        zettel = dict(posten=[dict(item_id=77), dict(item_id=5)])
        menge = gv.item_menge(con, JETZT, dict(posten=posten, zettel=zettel))
        suche = [nr for nr, _ in gm.kandidaten(con, JETZT, posten)]
        self.assertTrue(set(suche) <= set(menge))
        self.assertEqual(menge[:len(suche)], suche)                   # gleiche Rangfolge
        self.assertIn(77, menge)
        self.assertNotIn(41, menge)
        self.assertEqual(len(menge), len(set(menge)))

    def test_budget_mit_1000_grossen_items(self):
        werte = dict(normal=list(range(9000000, 9000014)), mindest=list(range(8000000, 8000014)), lage="teuer", abstand=12.94, preis=987654321)
        e = gv.eintrag(werte)
        d = dict(v=1, ab="2026-11-20", bis="2026-12-03", n=14, stand=1796269800, items={900000 + i: e for i in range(gv.MAX_ITEMS)})
        zeile = "  preisVerlauf = %s,\n" % ae._lua(d, 2)
        self.assertLess(len(zeile.encode("utf8")), gv.BUDGET["preisVerlauf"])

    def test_angemeldet(self):
        from handel import grobexport
        self.assertIn("verlauf", grobexport.MODULE)
        self.assertEqual(ae.ABSCHNITT_BUDGET.get("preisVerlauf"), gv.BUDGET["preisVerlauf"])
        self.assertLessEqual(sum(ae.ABSCHNITT_BUDGET.values()), ae.BUDGET_WEICH)

    @unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
    def test_lua_liest_den_abschnitt(self):
        items = {
            730: gv.eintrag(dict(normal=[None, 1200, 1300, None] + [1250] * 10, mindest=[1100] * 14, lage="günstig", abstand=-0.08, preis=1199)),
            12359: gv.eintrag(dict(normal=[None] * 13 + [1506], mindest=[None] * 13 + [1400], lage=None, abstand=None, preis=None)),
        }
        d = dict(v=1, ab="2026-11-20", bis="2026-12-03", n=14, stand=1796269800, items=items)
        # Der Leser aus der Doku (doku\Preisverlauf-Daten-2026-12-03.md, "So liest Lua den Abschnitt")
        leser = r'''
local Z = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
local function Reihe(s, lo, hi, n)
  local werte = {}
  for i = 1, n do
    local c = string.sub(s or "", i, i)
    local k = (c ~= "" and c ~= ".") and string.find(Z, c, 1, true) or nil
    if k then werte[i] = lo + (k - 1) * (hi - lo) / 61 else werte[i] = false end
  end
  return werte
end
local function Lies(e, n)
  local f = {}
  for teil in string.gmatch(e .. ",", "([^,]*),") do f[#f + 1] = teil end
  local lo, hi = tonumber(f[4], 36) or 0, tonumber(f[5], 36) or 0
  return { lage = f[1], gegen = tonumber(f[2]), p = tonumber(f[3], 36), lo = lo, hi = hi,
           normal = Reihe(f[6], lo, hi, n), mindest = Reihe(f[7], lo, hi, n) }
end
local pv = RobsHandelDaten.preisVerlauf
local ids = {}
for id in pairs(pv.items) do ids[#ids + 1] = id end
table.sort(ids)
for _, id in ipairs(ids) do
  local t = Lies(pv.items[id], pv.n)
  local teile = { id, t.lage ~= "" and t.lage or "_", tostring(t.gegen), tostring(t.p), t.lo, t.hi }
  for i = 1, pv.n do teile[#teile + 1] = t.normal[i] and string.format("%.2f", t.normal[i]) or "-" end
  for i = 1, pv.n do teile[#teile + 1] = t.mindest[i] and string.format("%.2f", t.mindest[i]) or "-" end
  print(table.concat(teile, " "))
end
print(pv.ab, pv.bis, pv.n, pv.stand)
'''
        with tempfile.TemporaryDirectory() as ordner:
            daten = Path(ordner) / "Daten.lua"
            daten.write_text(ae.als_lua({"schema": 2, "preisVerlauf": d}), encoding="utf8")
            skript = Path(ordner) / "lies.lua"
            skript.write_text('dofile(arg[1])\n' + leser, encoding="utf8")
            r = subprocess.run([str(LUA), str(skript), str(daten)], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        zeilen = r.stdout.strip().splitlines()
        self.assertEqual(zeilen[-1].split(), ["2026-11-20", "2026-12-03", "14", "1796269800"])
        for zeile, (nr, e) in zip(zeilen, sorted(items.items())):
            f = zeile.split()
            teile = e.split(",")
            lo, hi = int(teile[3], 36), int(teile[4], 36)
            self.assertEqual(int(f[0]), nr)
            soll = [None if w is None else "%.2f" % w for w in gv.reihe_werte(teile[5], lo, hi) + gv.reihe_werte(teile[6], lo, hi)]
            self.assertEqual([None if x == "-" else x for x in f[6:]], soll)
        self.assertEqual(zeilen[0].split()[1:4], ["g", "-8", str(int(gv.b36(gm.gerundet(1199)), 36))])
        self.assertEqual(zeilen[1].split()[1:6], ["_", "nil", "nil", "1400", "1506"])   # leere Felder: Lua liefert nil


if __name__ == "__main__":
    unittest.main()
