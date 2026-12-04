"""Aktivitaetsjournal, Stufe 1: aus aufgezeichneten Ereignissen des Addons werden Runden.

Der Ablauf der Endabnahme als Ereignisfolge, so wie Journal.lua sie schreibt: Rob betritt BRD ohne Klick, erhaelt Gruppenloot und
Muenzen, stirbt und laeuft zurueck, laedt neu, verlaesst die Instanz, angelt danach und baut nebenher Rich Thorium ab. Die
Beispieldaten stehen nur im Test.
"""

import json
import unittest

from handel.auswertung import aktivitaet, journal
from handel.fenster import aktivitaetenseiten, seiten
from handel.sammler import addon, fishfry
from tests import hilfe

T0 = 1796000000
ROB = "Tom Eiche"
ERZ = "10620::::::::60:1491:::::::::"            # Thorium Ore
AAL = "13422::::::::60:1491:::::::::"            # Stonescale Eel
GRUEN = "9928::::::::60:1491:::1:12751::::::"    # Brigade Breastplate of the Bandit (Variante)
GRAU = "4500::::::::60:1491:::::::::"


def ablauf():
    """(sekunden nach T0, ereignis, felder). Die Nummern vergibt lua() fortlaufend."""
    brd = dict(inst=1, typ="party", name="Blackrock Depths", iid=230, zone="Blackrock Depths")
    draussen = dict(inst=0, zone="Searing Gorge")
    e = [(0, "ein", dict(login=1, reload=0, **draussen)),
         (60, "ein", dict(login=0, reload=0, **brd)),                 # Instanzeintritt eroeffnet den Run
         (300, "loot", dict(l=GRAU, n=2, w="l")),
         (310, "geld", dict(k=12000, w="anteil")),                    # Anteil am Gruppengold
         (900, "loot", dict(l=GRUEN, n=1, w="l")),                    # Gruppenloot, erst beim tatsaechlichen Erhalt
         (1200, "ein", dict(login=0, reload=0, **draussen)),          # gestorben: Friedhof draussen
         (1380, "ein", dict(login=0, reload=0, **brd)),               # nach drei Minuten zurueck: derselbe Run
         (1500, "geld", dict(k=30000, w="anteil")),
         (1800, "aus", {}),                                           # /reload
         (1815, "ein", dict(login=0, reload=1, **brd)),
         (2700, "afk", dict(an=1)),
         (2820, "afk", dict(an=0)),                                   # zwei Minuten AFK zaehlen nicht
         (2940, "ein", dict(login=0, reload=0, **draussen)),          # 48 Minuten nach dem Eintritt verlassen
         (3000, "geld", dict(k=500, w="allein")),                     # Muenzen im Freien: keine Runde
         # Angeln in Azshara, zwei Stunden spaeter
         (10000, "zone", dict(inst=0, zone="Azshara", sub="Bay of Storms"))]
    t = 10060
    for i in range(17):                                               # 17 Auswuerfe, jeder mit Fang
        e += [(t, "wurf", {}), (t + 18, "loot", dict(l=AAL, n=1 + i % 2, w="l", q="angel"))]
        if i == 8:                                                    # zwischendurch ein Rich-Thorium-Vorkommen
            e += [(t + 40, "abbau", {}), (t + 42, "loot", dict(l=ERZ, n=4, w="l", q="abbau"))]
        t += 85
    return e


def lua(ereignisse, start_nr=1, verworfen=0):
    """Die Ereignisse als RobsHandel.lua, wie das Spiel sie speichert."""
    zeilen = []
    for i, (sek, art, felder) in enumerate(ereignisse):
        teile = ['["nr"] = %d' % (start_nr + i), '["art"] = "j"', '["e"] = "%s"' % art, '["zeit"] = %d' % (T0 + sek), '["char"] = "%s"' % ROB]
        teile += ['["%s"] = %s' % (k, json.dumps(v)) for k, v in felder.items()]
        zeilen.append("{ " + ", ".join(teile) + " },")
    kopf = '\nRobsHandelDB = {\n["version"] = "0.11.0",\n["nr"] = %d,\n["eintraege"] = {\n},\n' % (start_nr + len(ereignisse) - 1)
    if verworfen:
        kopf += '["journalVerworfen"] = %d,\n["journalVerworfenBis"] = %d,\n' % (verworfen, start_nr - 1)
    return (kopf + '["journal"] = {\n' + "\n".join(zeilen) + "\n},\n}\n").encode("utf8")


class Journal(unittest.TestCase):
    def setUp(self):
        self.con, self.konfig, self.ordner = hilfe.neue_db("journal")
        self.jetzt = T0 + 20000

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def lies(self, daten, jetzt=None):
        return addon.verarbeite(self.con, self.konfig, hilfe.gelesen(daten), jetzt=jetzt or self.jetzt)

    def runden(self):
        return {r["art"]: r for r in aktivitaet.runden(self.con, self.konfig, self.jetzt)}

    def stand(self):
        return ([tuple(z) for z in self.con.execute("SELECT quell_id, art, beginn, ende, aktiv_s, muenzen, stueck, nebenfunde FROM runde ORDER BY beginn")],
                [tuple(z) for z in self.con.execute("SELECT i.item, i.herkunft, i.menge FROM runde_item i JOIN runde r ON r.id=i.runde_id ORDER BY r.beginn, i.item, i.herkunft")])

    def test_endabnahme_dungeon_dann_angeln_mit_nebenfund(self):
        e = self.lies(lua(ablauf()))
        self.assertIn("2 Runden", e["hinweis"])
        r = self.runden()
        d = r["dungeon"]
        self.assertEqual((d["zone"], d["charakter"], d["beginn"], d["ende"]), ("Blackrock Depths", ROB, T0 + 60, T0 + 2940))
        self.assertEqual(d["spanne_s"], 48 * 60)                                  # 48 Minuten vom Eintritt bis zum Verlassen
        self.assertEqual((d["offline_s"], d["afk_s"]), (15, 120))                 # Reload und AFK zaehlen nicht als Spielzeit
        self.assertEqual(d["dauer_s"], 48 * 60 - 15 - 120)
        self.assertEqual(d["muenzen"], 42000)                                     # 1 g 20 s + 3 g Anteil; die 5 s im Freien gehoeren nicht dazu
        self.assertEqual(sorted((i["item"], i["menge"], i["herkunft"]) for i in d["items"]), [("i:4500", 2, "loot"), ("i:9928::1:12751", 1, "loot")])
        self.assertFalse(d["unsicher"])                                           # der Friedhofslauf von drei Minuten ist kein neuer Run
        a = r["angeln"]
        self.assertEqual((a["zone"], a["unterzone"], a["auswuerfe"], a["faenge"]), ("Azshara", "Bay of Storms", 17, 17))
        self.assertEqual(a["stueck"], 17 + 8)                                     # nur die geangelten Stueck
        self.assertEqual(a["nebenfunde"], 1)
        self.assertEqual({h: x["stueck"] for h, x in a["je_herkunft"].items()}, {"angeln": 25, "bergbau": 4})   # Nebenfund getrennt lesbar
        self.assertEqual(a["muenzen"], 0)
        self.assertNotIn("bergbau", r)                                            # ein einzelnes Vorkommen macht keine Bergbaurunde
        ohne = aktivitaet.ohne_runde(self.con)
        self.assertEqual((ohne["kupfer"], ohne["loot"]), (500, 0))
        # Tagesbilanz: jede Sekunde einmal
        zeit = aktivitaet.einmal_gezaehlt([(x["beginn"], x["beginn"] + x["dauer_s"]) for x in r.values()])
        self.assertEqual(zeit, d["dauer_s"] + a["dauer_s"])

    def test_reload_und_mehrfacher_import_aendern_nichts(self):
        self.lies(lua(ablauf()))
        vorher = self.stand()
        ereignisse = self.con.execute("SELECT COUNT(*) FROM addon_eintrag WHERE art='j'").fetchone()[0]
        self.assertEqual(self.lies(lua(ablauf()))["ergebnis"], "bekannt")                           # dieselbe Datei
        self.lies(lua(ablauf()) + b"\n-- nach einem Reload neu gespeichert\n", jetzt=self.jetzt + 50)  # derselbe Inhalt, andere Datei
        journal.baue_neu(self.con, self.jetzt + 60)
        journal.baue_neu(self.con, self.jetzt + 70)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM addon_eintrag WHERE art='j'").fetchone()[0], ereignisse)
        self.assertEqual(self.stand(), vorher)                                                      # kein Ereignis doppelt, dieselben Kennungen
        # Der Abend in zwei Haelften abgeglichen (das Addon loescht Quittiertes): dasselbe Ergebnis
        con2, k2, ordner2 = hilfe.neue_db("journal2")
        try:
            alle = ablauf()
            addon.verarbeite(con2, k2, hilfe.gelesen(lua(alle[:9])), jetzt=T0 + 1700)
            self.assertEqual([z[0] for z in con2.execute("SELECT ende FROM runde")], [None])        # der Run laeuft beim ersten Abgleich noch
            addon.verarbeite(con2, k2, hilfe.gelesen(lua(alle[9:], start_nr=10)), jetzt=self.jetzt)
            self.assertEqual([tuple(z) for z in con2.execute("SELECT quell_id, art, beginn, ende, aktiv_s, muenzen, stueck, nebenfunde FROM runde ORDER BY beginn")], vorher[0])
        finally:
            hilfe.raeume_auf(con2, ordner2)

    def test_grenzen(self):
        brd = dict(inst=1, typ="party", name="Blackrock Depths", iid=230)
        raus = dict(inst=0, zone="Searing Gorge")
        je = lambda e: {ROB: [dict(f, e=a, zeit=T0 + s, nr=i + 1) for i, (s, a, f) in enumerate(e)]}
        arten = lambda e, jetzt=T0 + 90000, k=(): [(r["art"], r["beginn"] - T0, None if r["ende"] is None else r["ende"] - T0) for r in journal.bilde(je(e), jetzt, k)[0]]
        # nach 40 Minuten draussen ist es ein neuer Durchlauf; ein gemeldeter Reset trennt auch nach zwei Minuten
        e = [(0, "ein", brd), (600, "ein", raus), (600 + 2400, "ein", brd), (4000, "ein", raus)]
        self.assertEqual(arten(e), [("dungeon", 0, 600), ("dungeon", 3000, 4000)])
        e = [(0, "ein", brd), (600, "ein", raus), (660, "reset", dict(name="Blackrock Depths")), (720, "ein", brd), (4000, "ein", raus)]
        self.assertEqual(arten(e), [("dungeon", 0, 600), ("dungeon", 720, 4000)])
        # eine andere Instanz ist immer ein eigener Run
        e = [(0, "ein", brd), (600, "ein", dict(inst=1, typ="party", name="Stratholme", iid=329)), (900, "ein", raus)]
        self.assertEqual([a[0:2] for a in arten(e)], [("dungeon", 0), ("dungeon", 600)])
        # Angeln: nach elf Minuten Pause endet die Runde rueckwirkend am letzten Fang; die naechste beginnt neu
        e = [(0, "wurf", {}), (20, "loot", dict(l=AAL, n=1, w="l", q="angel")), (700, "wurf", {}), (720, "wurf", {})]
        self.assertEqual(arten(e), [("angeln", 0, 20), ("angeln", 700, 720)])
        self.assertEqual(arten(e, jetzt=T0 + 800), [("angeln", 0, 20), ("angeln", 700, None)])     # die zweite laeuft noch
        # Offline-Zeit zaehlt nicht als Pause: ausgeloggt und nach einer Stunde am selben Ort weitergeangelt bleibt eine Runde ohne die Stunde
        e = [(0, "wurf", {}), (100, "aus", {}), (3700, "ein", dict(login=1, inst=0, zone="Azshara")), (3760, "wurf", {})]
        r = journal.bilde(je(e), T0 + 90000)[0]
        self.assertEqual([(x["art"], x["aktiv_s"], x["offline_s"]) for x in r], [("angeln", 160, 3600)])
        # dauerhafter Wechsel: drei Vorkommen in Folge beim Angeln machen einen neuen Abschnitt ab dem ersten davon
        e = [(0, "wurf", {}), (60, "wurf", {}), (120, "abbau", {}), (122, "loot", dict(l=ERZ, n=3, w="l", q="abbau")), (300, "abbau", {}), (500, "abbau", {}), (900, "abbau", {})]
        r = journal.bilde(je(e), T0 + 90000)[0]
        self.assertEqual([(x["art"], x["beginn"] - T0, x["ende"] - T0, x["nebenfunde"]) for x in r], [("angeln", 0, 60, 0), ("bergbau", 120, 900, 0)])
        self.assertEqual(r[1]["items"][0][:3], ("i:10620", "bergbau", 3))
        # Bergbau: die Zeit zwischen Vorkommen gehoert zur Runde, die Anreise davor nicht
        e = [(0, "ein", raus), (1200, "abbau", {}), (1800, "abbau", {}), (2500, "abbau", {})]
        self.assertEqual(arten(e), [("bergbau", 1200, 2500)])

    def test_korrektur_teilen_und_verbinden(self):
        e = [(0, "wurf", {}), (20, "loot", dict(l=AAL, n=1, w="l", q="angel")), (700, "wurf", {}), (720, "wurf", {}), (1000, "wurf", {})]
        self.lies(lua(e))
        zwei = [tuple(z) for z in self.con.execute("SELECT beginn, ende, erste_nr, teilbar_nr FROM runde ORDER BY beginn")]
        self.assertEqual([(a - T0, b - T0) for a, b, _, _ in zwei], [(0, 20), (700, 1000)])
        journal.korrigiere(self.con, "verbinden", ROB, zwei[1][2], self.jetzt)                     # die zweite gehoert doch zur ersten
        self.assertEqual([(z[0] - T0, z[1] - T0) for z in self.con.execute("SELECT beginn, ende FROM runde")], [(0, 1000)])
        journal.korrigiere(self.con, "verbinden", ROB, zwei[1][2], self.jetzt + 1)                 # derselbe Klick noch einmal: zurueckgenommen
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM runde").fetchone()[0], 2)
        journal.korrigiere(self.con, "teilen", ROB, zwei[1][3], self.jetzt + 2)                    # an der laengsten Pause der zweiten Runde teilen
        self.assertEqual([(z[0] - T0, z[1] - T0) for z in self.con.execute("SELECT beginn, ende FROM runde ORDER BY beginn")], [(0, 20), (700, 720), (1000, 1000)])
        with self.assertRaises(ValueError):
            journal.korrigiere(self.con, "loeschen", ROB, 1, self.jetzt)

    def test_fishfry_und_journal_beschreiben_dieselbe_runde_einmal(self):
        daten = (hilfe.DATEN / "FishFry_2026-11-29.lua").read_bytes().replace(b"Testangler", ROB.encode())
        fishfry.verarbeite(self.con, self.konfig, hilfe.gelesen(daten), jetzt=self.jetzt)
        ff = self.con.execute("SELECT beginn, ende FROM runde WHERE quelle='fishfry'").fetchone()
        versatz = ff["beginn"] - T0 + 30
        e = [(versatz + i * 60, "wurf", {}) for i in range(40)] + [(versatz + 45, "loot", dict(l=AAL, n=1, w="l", q="angel"))]
        self.lies(lua(sorted(e, key=lambda x: x[0])))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM runde").fetchone()[0], 2)
        self.assertIsNotNone(self.con.execute("SELECT gehoert_zu FROM runde WHERE quelle='fishfry'").fetchone()[0])
        sichtbar = aktivitaet.runden(self.con, self.konfig, ff["ende"] + 100000)
        self.assertEqual([(r["quelle"], r["auch_in"]) for r in sichtbar], [("robshandel", ["fishfry"])])   # ein Fang aus zwei Quellen bleibt ein Fang

    def test_luecke_im_addon_wird_sichtbar(self):
        self.lies(lua(ablauf()[:5], start_nr=501, verworfen=500))
        text = self.con.execute("SELECT text FROM zustand WHERE quelle='addon' AND stufe='warnung' ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertIn("500 Ereignisse verworfen", text)
        self.lies(lua(ablauf()[:6], start_nr=501, verworfen=500), jetzt=self.jetzt + 10)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM zustand WHERE text LIKE 'Journal-L%'").fetchone()[0], 1)   # einmal gemeldet, nicht bei jedem Abgleich

    def test_seite(self):
        self.lies(lua(ablauf()))
        html = aktivitaetenseiten.seite_aktivitaeten(self.con, self.konfig, self.jetzt, "tok", "runden", {})
        for text in ("Blackrock Depths", "Dungeon", "4g 20s", "4 Bergbaustück als Nebenfund", "17 Fänge", "an der längsten Pause teilen", "mit der vorigen Runde verbinden"):
            self.assertIn(text, html)
        self.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
        self.assertNotIn("<script", seiten.ohne_skript(html))
        self.assertNotIn("onclick", html)
        nur = aktivitaetenseiten.seite_aktivitaeten(self.con, self.konfig, self.jetzt, "tok", "runden", {"a": "dungeon"})
        self.assertIn("<b>Runden</b><span>1</span>", nur)                                  # seit D-1 als Kachel
        self.assertNotIn("17 Fänge", nur)

    def test_echte_aufzeichnung_bergbau_ohne_herkunft_im_loot(self):
        """Aufgezeichnet im Spiel am 29.11.2026 mit Addon 0.11.0: Die Lootmeldungen kamen in derselben Sekunde wie der Abbau, aber ohne
        Herkunft. Sie gehoeren trotzdem zum Vorkommen; der Gegner dazwischen (Loot und Muenzen sechs Sekunden vor dem naechsten Abbau) nicht."""
        loot = lambda item, n: ("loot", dict(l="%d::::::::60:1491:::::::::" % item, n=n, w="l"))
        e = [(0, "zone", dict(inst=0, typ="none", zone="Winterspring", sub="")),
             (236, "abbau", {}), (236,) + loot(3858, 1), (236,) + loot(7912, 2), (240, "abbau", {}), (240,) + loot(3858, 1),
             (620,) + loot(5636, 1), (620,) + loot(12207, 1), (621, "geld", dict(k=555, w="allein")),
             (626, "abbau", {}), (627,) + loot(12365, 3), (627,) + loot(10620, 1), (630, "abbau", {}), (630,) + loot(10620, 1), (679, "aus", {})]
        self.lies(lua(e), jetzt=T0 + 700)
        r = aktivitaet.runden(self.con, self.konfig, T0 + 700)
        self.assertEqual([(x["art"], x["zone"], x["beginn"] - T0) for x in r], [("bergbau", "Winterspring", 236)])
        self.assertEqual(sorted((i["item"], i["menge"], i["herkunft"]) for i in r[0]["items"]),
                         [("i:10620", 2, "bergbau"), ("i:12365", 3, "bergbau"), ("i:3858", 2, "bergbau"), ("i:7912", 2, "bergbau")])
        self.assertEqual((r[0]["stueck"], r[0]["muenzen"]), (9, 0))
        ohne = aktivitaet.ohne_runde(self.con)
        self.assertEqual((ohne["loot"], ohne["kupfer"]), (2, 555))            # der Gegner im Freien gehoert zu keiner Runde

    def test_schluessel(self):
        self.assertEqual(journal.schluessel(GRUEN), "i:9928::1:12751")
        self.assertEqual(journal.schluessel(AAL), "i:13422")
        self.assertIsNone(journal.schluessel("kaputt"))


class Scheinbenutzung(unittest.TestCase):
    """Nachgestellt aus echten Daten (Dezember 2026): Essen loest neben dem eigenen Zauber den allgemeinen Zauber "Food" aus; das
    Addon schrieb dafuer zusaetzlich eine Benutzung des anderen Essens mit diesem Zauber (Dried King Bolete, Alterac Swiss)."""
    EINTOPF, TURTLE, PILZ, KAESE, WASSER, SAFT, BROT = 250068, 21072, 8948, 8932, 2288, 1205, 4605

    def folge(self, e):
        return [dict(f, e="nutz", zeit=T0 + t, nr=i + 1) for i, (t, f) in enumerate(e)]

    def items(self, liste):
        return [(e["zeit"] - T0, e["l"]) for e in journal.ohne_scheinbenutzung(liste)]

    def test_food_neben_eigenem_essen_faellt_weg(self):
        e = self.folge([(0, dict(l=self.EINTOPF, s=1248398, t=27)), (0, dict(l=self.PILZ, s=1131, t=1)),
                        (14, dict(l=self.EINTOPF, s=1248398, t=26)), (14, dict(l=self.PILZ, s=1131, t=1)),          # Zahl blieb: kein Verbrauch
                        (900, dict(l=self.EINTOPF, s=1248398, t=25)), (900, dict(l=self.PILZ, s=1131, t=2)),        # Zahl stieg (gelootet)
                        (2000, dict(l=self.EINTOPF, s=1248398, t=24)), (2000, dict(l=self.KAESE, s=1131, t=1, mehr=1)),  # erste, mehrdeutig
                        (3000, dict(l=self.TURTLE, s=1249504, t=5)), (3001, dict(l=self.BROT, s=434, t=4, mehr=1))])
        # die erste Pilz-Zeile hat keine vorige und war eindeutig: sie bleibt (nichts belegt, dass es kein Verbrauch war)
        self.assertEqual(self.items(e), [(0, self.EINTOPF), (0, self.PILZ), (14, self.EINTOPF), (900, self.EINTOPF), (2000, self.EINTOPF), (3000, self.TURTLE)])

    def test_echtes_trinken_und_essen_allein_bleiben(self):
        e = self.folge([(0, dict(l=self.WASSER, s=431, t=37, mehr=1)),
                        (300, dict(l=self.WASSER, s=431, t=36, mehr=1)), (300, dict(l=self.TURTLE, s=1249504, t=5)),   # Zahl sank: getrunken
                        (1000, dict(l=self.SAFT, s=432, t=31)), (1001, dict(l=self.TURTLE, s=1249504, t=4)),           # eindeutig, ohne Vergleich
                        (2000, dict(l=self.PILZ, s=1131, t=3)), (2000, dict(l=self.WASSER, s=431, t=36)),              # Pilz und Wasser per Makro
                        (3000, dict(l=self.PILZ, s=1131, t=3, beleg="z")), (3000, dict(l=self.EINTOPF, s=1248398, t=9))])  # neues Addon
        self.assertEqual(len(journal.ohne_scheinbenutzung(e)), len(e))

    def test_ereignisse_und_verbrauch_zaehlen_ohne_schein(self):
        from handel.auswertung import verbrauch
        con, _k, ordner = hilfe.neue_db("scheinbenutzung")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        e = [(0, "ein", dict(login=1, reload=0, inst=0, zone="Orgrimmar")), (1, "buffs", dict(mit="", api="C_UnitAuras", iz=1))]
        for i in range(3):
            e += [(100 + 1000 * i, "nutz", dict(l=self.EINTOPF, s=1248398, t=20 - i)), (100 + 1000 * i, "nutz", dict(l=self.PILZ, s=1131, t=1))]
        with con:
            for i, (t, art, f) in enumerate(e):
                con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (?,?,?,?,?,?)",
                            (i + 1, "j", T0 + t, ROB, json.dumps(dict(f, e=art)), T0))
        je = journal.ereignisse(con)
        self.assertEqual([x["l"] for x in je[ROB] if x["e"] == "nutz"], [self.EINTOPF, self.PILZ, self.EINTOPF, self.EINTOPF])
        nutzung = {}
        for s in verbrauch.abende(je, T0 + 10 ** 5):
            for l, n in s["nutzung"].items():
                nutzung[l] = nutzung.get(l, 0) + n
        self.assertEqual(nutzung, {self.EINTOPF: 3, self.PILZ: 1})

    def test_neue_felder_kommen_durch_den_sammler(self):
        """eigen (Buff) und beleg/kand (Benutzung) liest der Sammler ohne eigene Regel mit; buffbeweis sieht eigen = 0."""
        from handel.auswertung import buffbeweis
        con, k, ordner = hilfe.neue_db("neue_felder")
        self.addCleanup(hilfe.raeume_auf, con, ordner)
        e = [(0, "buffs", dict(mit="", api="C_UnitAuras", iz=1)),
             (10, "nutz", dict(l=self.EINTOPF, s=1248398, t=9, beleg="z")),
             (12, "nutz", dict(s=1131, kand="8932,8948", mehr=1)),
             (19, "buff", dict(s=20217, n="Blessing of Kings", d=3600, b=4, k=1, g=0, mit="", eigen=0)),
             (20, "buff", dict(s=1248406, n="Well Fed", d=900, b=5, k=1, g=0, mit="", eigen=1))]
        addon.verarbeite(con, k, hilfe.gelesen(lua(e)), jetzt=T0 + 100)
        je = journal.ereignisse(con)[ROB]
        self.assertEqual([(x["e"], x.get("l"), x.get("beleg"), x.get("kand"), x.get("eigen")) for x in je[1:]],
                         [("nutz", self.EINTOPF, "z", None, None), ("nutz", None, None, "8932,8948", None),
                          ("buff", None, None, None, 0), ("buff", None, None, None, 1)])
        a = buffbeweis.auswertung({ROB: je})
        self.assertEqual(list(a["nutzung"]), [self.EINTOPF])                     # die Zeile ohne Item zaehlt nicht


if __name__ == "__main__":
    unittest.main()
