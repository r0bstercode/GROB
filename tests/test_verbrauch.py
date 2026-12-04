"""Versorgung, Stufe V7: Raidabende, Runs und Tage draussen aus dem Journal, gemessener Verbrauch gegen den Katalog, Taschencheck, Seite.

Die Ereignisfolgen sind so geschrieben, wie Journal.lua sie schreibt (wie in test_buffbeweis). Itemnummern sind echte, Zauber und
Instanzkennungen Beispiele.
"""

import json
import unittest

from handel import konfig as konfigm
from handel.auswertung import verbrauch
from handel.fenster import versorgungseiten
from tests import hilfe

ROB = "Tom Eiche"
T0 = 1796100000 + 12 * 3600            # 1.12.2026, 17:40 Ortszeit
TAG = 86400
FLASK, PHALANX, STONE, STEW, MONGOOSE, HEIL, BLUT = 13510, 250329, 13455, 250068, 13452, 13446, 3826
DRAUSSEN = dict(inst=0, typ="none", zone="Orgrimmar")
ONY = dict(inst=1, typ="raid", name="Onyxia's Lair", iid=249, zone="Onyxia's Lair")
BARROW = dict(inst=1, typ="raid", name="Barrow Deeps", iid=2001, zone="Barrow Deeps")
DUNGEON = dict(inst=1, typ="party", name="Scholomance", iid=289, zone="Scholomance")


def folge(e, start=T0, charakter=ROB, nr=1):
    return {charakter: [dict(f, e=art, zeit=start + t, nr=nr + i) for i, (t, art, f) in enumerate(e)]}


def nutz(l, rest, **mehr):
    return dict(l=l, s=l + 900000, t=rest, **mehr)


def raidabend():
    """Ein Abend: Onyxia, Tod, Friedhof und zurueck, Reload in der Instanz, kurz in der Stadt, zweiter Raid, AFK, danach draussen."""
    return [
        (0, "ein", dict(DRAUSSEN, login=1, reload=0)),
        (1, "buffs", dict(mit="", api="C_UnitAuras", iz=1)),
        (100, "ein", dict(ONY, login=0, reload=0)),
        (200, "nutz", nutz(FLASK, 3)),
        (300, "nutz", nutz(PHALANX, 9)),
        (900, "tod", dict(mit="1", b=1)),
        (950, "ein", dict(DRAUSSEN, zone="Dustwallow Marsh", login=0, reload=0)),     # Geist am Friedhof
        (1200, "ein", dict(ONY, login=0, reload=0)),
        (2000, "aus", {}),
        (2010, "ein", dict(ONY, login=0, reload=1)),                                   # Reload in der Instanz: 10 s offline
        (2500, "nutz", nutz(PHALANX, 8)),
        (4000, "ein", dict(DRAUSSEN, login=0, reload=0)),
        (4500, "nutz", nutz(STONE, 4)),                                                # kurze Pause in der Stadt gehoert zum Abend
        (5800, "ein", dict(BARROW, login=0, reload=0)),                                # zweiter Raid, 30 Minuten spaeter
        (6000, "nutz", nutz(PHALANX, 7)),
        (6500, "afk", dict(an=1)),
        (7000, "afk", dict(an=0)),
        (9000, "ein", dict(DRAUSSEN, login=0, reload=0)),
        (9500, "nutz", nutz(STEW, 20)),                                                # draussen, nicht im Raid
        (9600, "aus", {}),
    ]


def abend_mit(phalanx, stone, start, flask=2):
    """Ein schlichter Raidabend mit so vielen Benutzungen."""
    e = [(0, "ein", dict(DRAUSSEN, login=1, reload=0)), (1, "buffs", dict(mit="", api="C_UnitAuras", iz=1)), (60, "ein", dict(ONY, login=0, reload=0))]
    t = 100
    for l, n in ((FLASK, flask), (PHALANX, phalanx), (STONE, stone)):
        for i in range(n):
            e.append((t, "nutz", nutz(l, 30 - i)))
            t += 60
    e += [(t + 3600, "ein", dict(DRAUSSEN, login=0, reload=0)), (t + 3700, "aus", {})]
    return [(start - T0 + s, art, f) for s, art, f in e]


def katalog(**mehr):
    """Ein Stand, wie versorgung.stand ihn liefert, nur mit den Feldern, die verbrauch liest."""
    items = [dict(item_id=FLASK, name="Flask of the Titans", platz="Flask", je_abend=2.0, verbrauch={"raid": 2}, preis=250000, orte={}),
             dict(item_id=PHALANX, name="Elixir of the Phalanx", platz="Rüstung/HP", je_abend=12.0, verbrauch={"raid": 12}, preis=13500,
                  orte={("Tom Eiche-PvP", "tasche"): 4, ("Lager Dienst-PvP", "bank"): 6, ("Tom Eiche-PvP", "bank"): 1}),
             dict(item_id=STONE, name="Greater Stoneshield Potion", platz="Kampftrank", je_abend=3.0, verbrauch={"raid": 3}, preis=2500,
                  orte={("Tom Eiche-PvP", "tasche"): 5}),
             dict(item_id=MONGOOSE, name="Elixir of the Mongoose", platz="Beweglichkeit", je_abend=8.0, verbrauch={"raid": 8}, preis=8500, orte={}),
             dict(item_id=STEW, name="Savory Turtle Stew", platz="Speise", je_abend=0.0, verbrauch={"farmen": 1}, preis=1200, orte={}),
             dict(item_id=BLUT, name="Troll's Blood Elixir", platz="Regeneration", je_abend=0.0, verbrauch={"dungeon": 1}, preis=700, orte={})]
    s = dict(items=items, fehler=[], allgemein=dict(stunden_je_abend=3),
             profile=[dict(kennung="raid", name="Raid", einheit="Abend"), dict(kennung="dungeon", name="Dungeon", einheit="Run"),
                      dict(kennung="farmen", name="Farmen", einheit="Stunde")],
             summe=dict(kosten_je_abend=2 * 250000 + 12 * 13500 + 3 * 2500 + 8 * 8500))
    s.update(mehr)
    return s


class Abschnitte(unittest.TestCase):
    def test_ein_abend_trotz_tod_reload_und_zweitem_raid(self):
        s = verbrauch.abende(folge(raidabend()), T0 + 20000)
        raid = [x for x in s if x["art"] == "raid"]
        self.assertEqual(len(raid), 1)
        r = raid[0]
        self.assertEqual((r["name"], r["besuche"], r["tode"], r["alt"]), ("Onyxia's Lair + Barrow Deeps", 3, 1, False))
        self.assertEqual(r["nutzung"], {FLASK: 1, PHALANX: 3, STONE: 1})
        self.assertEqual((r["beginn"], r["ende"]), (T0 + 100, T0 + 9000))
        self.assertEqual(r["dauer_s"], 8900 - 10 - 500)                     # ohne Reload und AFK
        self.assertEqual(r["rest"][PHALANX], 7)
        self.assertEqual(r["verschwunden"], {})
        d = [x for x in s if x["art"] == "draussen"]
        self.assertEqual(len(d), 1)
        self.assertEqual((d[0]["nutzung"], d[0]["dauer_s"]), ({STEW: 1}, 100 + 600))
        self.assertIn("Orgrimmar", d[0]["name"])

    def test_lange_pause_trennt_abende(self):
        e = raidabend()
        e = [x for x in e if x[0] < 4000] + [(4000, "ein", dict(DRAUSSEN, login=0, reload=0)), (4100, "aus", {}),
                                             (4000 + 3 * 3600 + 60, "ein", dict(BARROW, login=1, reload=0)), (4000 + 3 * 3600 + 120, "nutz", nutz(PHALANX, 5)),
                                             (4000 + 3 * 3600 + 900, "aus", {})]
        raid = [x for x in verbrauch.abende(folge(e), T0 + 30000) if x["art"] == "raid"]
        self.assertEqual([(x["name"], x["nutzung"].get(PHALANX)) for x in raid], [("Onyxia's Lair", 2), ("Barrow Deeps", 1)])

    def test_in_der_instanz_ausgeloggt_und_am_naechsten_tag_zurueck(self):
        e = [(0, "ein", dict(DRAUSSEN, login=1, reload=0)), (1, "buffs", dict(mit="")), (60, "ein", dict(ONY, login=0, reload=0)),
             (100, "nutz", nutz(FLASK, 5)), (200, "aus", {}),
             (TAG, "ein", dict(ONY, login=1, reload=0)), (TAG + 100, "nutz", nutz(FLASK, 4)), (TAG + 200, "aus", {})]
        raid = [x for x in verbrauch.abende(folge(e), T0 + 2 * TAG) if x["art"] == "raid"]
        self.assertEqual(len(raid), 2)
        self.assertEqual([x["dauer_s"] for x in raid], [140, 200])          # die Nacht dazwischen ist offline

    def test_absturz_ohne_abmelden_zaehlt_nicht(self):
        e = [(0, "ein", dict(DRAUSSEN, login=1, reload=0)), (1, "buffs", dict(mit="")), (100, "nutz", nutz(STEW, 9)),
             (3700, "ein", dict(DRAUSSEN, login=1, reload=0)), (3800, "aus", {})]
        d = verbrauch.abende(folge(e), T0 + 5000)
        self.assertEqual([x["dauer_s"] for x in d], [100 + 100])            # 100 s bis zum Absturz, 100 s nach dem neuen Login

    def test_dungeon_runs_und_reset(self):
        e = [(0, "ein", dict(DRAUSSEN, login=1, reload=0)), (1, "buffs", dict(mit="")),
             (60, "ein", dict(DUNGEON, login=0, reload=0)), (100, "nutz", nutz(BLUT, 9)), (900, "ein", dict(DRAUSSEN, login=0, reload=0)),
             (1000, "ein", dict(DUNGEON, login=0, reload=0)), (1100, "nutz", nutz(BLUT, 8)), (2000, "ein", dict(DRAUSSEN, login=0, reload=0)),
             (2050, "reset", dict(name="Scholomance")), (2100, "ein", dict(DUNGEON, login=0, reload=0)), (2200, "nutz", nutz(BLUT, 7)),
             (3000, "ein", dict(DRAUSSEN, login=0, reload=0)), (3100, "aus", {})]
        runs = [x for x in verbrauch.abende(folge(e), T0 + 5000) if x["art"] == "dungeon"]
        self.assertEqual([x["nutzung"] for x in runs], [{BLUT: 2}, {BLUT: 1}])

    def test_mehrdeutig_und_verschwunden(self):
        e = [(0, "ein", dict(DRAUSSEN, login=1, reload=0)), (1, "buffs", dict(mit="")), (60, "ein", dict(ONY, login=0, reload=0)),
             (100, "nutz", nutz(HEIL, 4, mehr=1)), (200, "nutz", nutz(PHALANX, 10)), (300, "nutz", nutz(PHALANX, 7)),
             (400, "ein", dict(DRAUSSEN, login=0, reload=0)), (500, "aus", {})]
        r = [x for x in verbrauch.abende(folge(e), T0 + 5000) if x["art"] == "raid"][0]
        self.assertEqual((r["nutzung"], r["mehrdeutig"], r["verschwunden"]), ({PHALANX: 2}, {HEIL: 1}, {PHALANX: 2}))
        a = verbrauch.auswertung(None, None, T0 + 5000, stand=katalog(), je_charakter=folge(e))
        self.assertTrue(any("nicht eindeutig" in u for u in a["unklar"]))
        self.assertTrue(any("ohne gesehene Benutzung" in u and "2 Stück" in u for u in a["unklar"]))

    def test_vor_addon_0_19_zaehlt_nicht(self):
        e = [x for x in raidabend() if x[1] != "buffs"]
        a = verbrauch.auswertung(None, None, T0 + 20000, stand=katalog(), je_charakter=folge(e))
        self.assertTrue(all(s["alt"] for s in a["abende"]))
        self.assertEqual(a["summe"]["abende"], 0)
        self.assertTrue(any("vor Addon 0.19.0" in u for u in a["unklar"]))
        self.assertTrue(any("noch keine Zeile von Addon 0.19.0" in u for u in a["unklar"]))


class Auswertung(unittest.TestCase):
    def zwei_abende(self):
        a = folge(abend_mit(6, 5, T0))
        b = folge(abend_mit(10, 7, T0 + TAG), nr=1000)
        return {ROB: a[ROB] + b[ROB]}

    def test_mittel_vorschlag_urteil(self):
        a = verbrauch.auswertung(None, None, T0 + 3 * TAG, stand=katalog(), je_charakter=self.zwei_abende())
        je = {x["item_id"]: x for x in a["je_item"]}
        p = je[PHALANX]                       # 6 und 10: Mittel 8, Abweichung 2,83, Vorschlag 11; der Katalog sagt 12
        self.assertEqual((p["gemessen_je_abend"], p["spanne"], p["vorschlag"], p["urteil"], p["abende"]), (8, (6, 10), 11, "Katalog zu hoch", 2))
        self.assertIn("Gemessen 8 je Abend, im Katalog stehen 12", p["text"])
        self.assertIn("verbrauch raid = 11", p["text"])
        self.assertEqual((je[FLASK]["vorschlag"], je[FLASK]["urteil"]), (2, "passt"))
        s = je[STONE]                         # 5 und 7 gegen 3 im Katalog
        self.assertEqual((s["gemessen_je_abend"], s["vorschlag"], s["urteil"]), (6, 8, "Katalog zu niedrig"))
        self.assertEqual(je[MONGOOSE]["urteil"], "nie benutzt")
        self.assertNotIn(STEW, je)            # kein Raidverbrauch im Katalog und im Raid nicht benutzt
        kosten = [x["kosten"] for x in a["abende"] if x["art"] == "raid"]
        self.assertEqual(kosten, [2 * 250000 + 6 * 13500 + 5 * 2500, 2 * 250000 + 10 * 13500 + 7 * 2500])
        self.assertEqual(a["summe"], dict(abende=2, kosten_je_abend=int(round(sum(kosten) / 2.0)), katalog_kosten_je_abend=katalog()["summe"]["kosten_je_abend"]))
        z = [x for x in a["abende"] if x["art"] == "raid"][0]["zeilen"]
        self.assertEqual([(x["name"], x["benutzt"], x["kosten"]) for x in z][0], ("Elixir of the Phalanx", 6, 6 * 13500))
        self.assertIsInstance(z[0]["je_stunde"], float)

    def test_ein_abend_reicht_nicht_fuer_einen_vorschlag(self):
        a = verbrauch.auswertung(None, None, T0 + 3 * TAG, stand=katalog(), je_charakter=folge(abend_mit(6, 5, T0)))
        p = {x["item_id"]: x for x in a["je_item"]}[PHALANX]
        self.assertEqual((p["gemessen_je_abend"], p["vorschlag"], p["urteil"]), (6, None, "zu wenig Abende"))

    def test_ohne_abend_und_mit_draussen(self):
        a = verbrauch.auswertung(None, None, T0 + 20000, stand=katalog(), je_charakter=folge([x for x in raidabend() if x[2].get("inst") != 1 or x[0] < 100]))
        self.assertEqual(a["summe"]["abende"], 0)
        self.assertIsNone(a["summe"]["kosten_je_abend"])
        self.assertTrue(all(x["urteil"] == "zu wenig Abende" and x["gemessen_je_abend"] is None for x in a["je_item"]))
        farm = [x for x in a["andere"] if x["art"] == "draussen" and x["item_id"] == STEW][0]
        self.assertEqual((farm["katalog"], farm["benutzt"]), (1, 1))
        self.assertGreater(farm["gemessen"], 0)
        dungeon = [x for x in a["andere"] if x["art"] == "dungeon"]
        self.assertEqual([(x["item_id"], x["katalog"], x["gemessen"]) for x in dungeon], [(BLUT, 1, None)])


class Taschen(unittest.TestCase):
    def test_bestand_auf_anderem_charakter(self):
        t = {x["item_id"]: x for x in verbrauch.fuer_taschen(None, None, T0, stand=katalog(), charakter=ROB)}
        self.assertNotIn(STEW, t)                                           # kein Raidverbrauch
        p = t[PHALANX]
        self.assertEqual((p["je_abend"], p["in_taschen"], p["fehlt"]), (12.0, 4, 8))
        self.assertEqual(p["anderswo"], {("Lager Dienst", "bank"): 6, ("Tom Eiche", "bank"): 1})
        self.assertIn("fehlen 8 Elixir of the Phalanx in den Taschen", p["text"])
        self.assertIn("6 liegen bei Lager Dienst auf der Bank", p["text"])
        self.assertIn("1 liegt auf der Bank", p["text"])
        self.assertIn("fehlen noch 1", p["text"])
        self.assertEqual((t[STONE]["fehlt"], t[STONE]["text"]), (0, "Genug in den Taschen: 5 da, 3 für einen Abend."))
        self.assertIn("Sonst liegt keins da", t[FLASK]["text"])
        self.assertEqual([x["fehlt"] == 0 for x in verbrauch.fuer_taschen(None, None, T0, stand=katalog(), charakter=ROB)], [False, False, False, True])

    def test_raidcharakter(self):
        con, k, ordner = hilfe.neue_db("verbrauch_charakter")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        self.assertEqual(verbrauch.raidcharakter(con, k, je_charakter={}, jetzt=T0)[0], None)
        je = folge(raidabend())
        je["Tom Eichenlaub"] = folge(abend_mit(1, 1, T0), charakter="Tom Eichenlaub", nr=500)["Tom Eichenlaub"] + \
            folge(abend_mit(1, 1, T0 + TAG), charakter="Tom Eichenlaub", nr=900)["Tom Eichenlaub"]
        name, grund = verbrauch.raidcharakter(con, k, je_charakter=je, jetzt=T0 + 2 * TAG)
        self.assertEqual(name, "Tom Eichenlaub")
        self.assertIn("(2)", grund)


class Seite(unittest.TestCase):
    """Seit D-1 auf der Arbeitsansicht Versorgung › Verbrauch (die alte Seite /verbrauch ist entfernt und leitet weiter). Der Fall
    "zwei Abende" steht in test_ux_versorgung.Verbrauch."""

    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("verbrauch_seite")
        self.addCleanup(hilfe.raeume_auf, self.con, self.ordner)
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)

    def daten(self, je):
        s = katalog()
        a = verbrauch.auswertung(None, None, T0 + 3 * TAG, stand=s, je_charakter=je)
        return dict(auswertung=a, taschen=verbrauch.fuer_taschen(None, None, T0, stand=s, charakter=ROB), charakter=ROB, grund="Test", taschen_zeit=T0)

    def seite(self, jetzt, daten=None):
        return versorgungseiten.seite_versorgung(self.con, self.k, jetzt, None, "verbrauch", {}, daten=dict(verbrauch=daten) if daten else None)

    def test_ohne_raidabend(self):
        je = folge([x for x in raidabend() if x[2].get("inst") != 1 or x[0] < 100])
        html = self.seite(T0, self.daten(je))
        self.assertIn("Noch kein Raidabend gemessen. Die Raids öffnen am 9.12.2026.", html)
        self.assertIn("Für einen Abend fehlen 8 Elixir of the Phalanx", html)
        self.assertIn("Erscheint nach dem ersten gemessenen Raidabend", html)
        self.assertIn("Savory Turtle Stew", html)
        self.assertIn("Dungeon und draußen", html)

    def test_aus_der_datenbank_leer_und_mit_journal(self):
        self.k = self.k.mit("versorgung", "vorlage", "krieger-tank")          # Katalog versorgung.toml (ohne Vorlage gibt es keinen)
        html = self.seite(T0)
        self.assertIn("versorgung.toml fehlt", html)
        self.assertIn("Noch kein Raidabend gemessen", html)
        (self.ordner / "versorgung.toml").write_text(
            '[[profil]]\nkennung = "raid"\nrang = 1\neinheit = "Abend"\neinheiten_je_woche = 2\n\n'
            '[[item]]\nname = "Flask of the Titans"\nid = 13510\nplatz = "Flask"\nverbrauch = {raid = 2}\n', encoding="utf8")
        with self.con:
            for x in folge(raidabend())[ROB]:
                self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (?,?,?,?,?,?)",
                                 (x["nr"], "j", x["zeit"], ROB, json.dumps({a: b for a, b in x.items() if a not in ("nr", "zeit")}), T0))
        html = self.seite(T0 + 20000)
        self.assertIn("Onyxia&#x27;s Lair + Barrow Deeps", html)
        self.assertIn("Flask of the Titans", html)
        self.assertIn("Gemessen 1 je Abend, im Katalog stehen 2.", html)
        self.assertIn("Tom Eiche war an den meisten Raidabenden dabei (1)", html)
        self.assertNotIn("lässt sich gerade nicht berechnen", html)

if __name__ == "__main__":
    unittest.main()
