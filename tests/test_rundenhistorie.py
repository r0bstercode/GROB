"""Runden als Historie: Tagessummen, einmal gezaehlte Zeit, Median, "zu wenig Runden", Zonen, Vergleich, Seite
(Aktivitäten › Runden) und Addon-Export.

Die Zahlen der reinen Rechnung sind von Hand nachgerechnet (siehe Kommentare). Die Runden der Datenbanktests stehen direkt in
den Tabellen runde und runde_item; ohne Preise in der Testdatenbank ist ihr Schaetzwert 0, belegt ist dort nur das Muenzgold.
"""

import time
import unittest

from handel import addon_export
from handel.auswertung import aktivitaet, rundenhistorie
from handel.fenster import aktivitaetenseiten, seiten
from handel.sammler import lua_tabelle
from tests import hilfe

T = int(time.mktime((2026, 11, 20, 12, 0, 0, 0, 0, -1)))      # ein Mittag: Der Kalendertag ist in jeder Zeitzone eindeutig
TAG = 86400
JETZT = T + 2 * TAG


def runde(art, beginn, dauer, wert=0, muenzen=0, zone="Azshara", offen=False, charakter="Rob"):
    """Eine Runde, wie aktivitaet.runden sie liefert (nur die Felder, mit denen die Historie rechnet)."""
    return dict(art=art, beginn=beginn, dauer_s=dauer, wert=wert, muenzen=muenzen, zone=zone, offen=offen, charakter=charakter)


def beispiel():
    return [
        runde("angeln", T, 1800, wert=30000),                             # 60.000 je Stunde
        runde("angeln", T + 900, 1800, wert=10000),                       # ueberlappt die erste um 15 Minuten; 20.000 je Stunde
        runde("angeln", T + 10000, 120, wert=99999),                      # zwei Minuten: zaehlt bei "je Stunde" nicht
        runde("dungeon", T + 20000, 3600, wert=20000, muenzen=40000, zone="Blackrock Depths"),
        runde("angeln", T + TAG, 3600, wert=72000, zone="Feralas"),       # 72.000 je Stunde, aber nur eine Runde in dieser Zone
        runde("bergbau", T - 40 * TAG, 1800, wert=9000, zone="Winterspring"),
        runde("angeln", T + TAG + 20000, None, wert=5000, offen=True),    # laeuft noch
    ]


class Rechnung(unittest.TestCase):
    def setUp(self):
        self.h = rundenhistorie.werte_aus(beispiel(), JETZT)

    def test_tagessummen_und_einmal_gezaehlte_zeit(self):
        self.assertEqual((self.h["anzahl"], self.h["laufend"]), (6, 1))
        self.assertEqual([(t["tag"], t["art"]) for t in self.h["tage"]],
                         [(rundenhistorie.tag(T + TAG), "angeln"), (rundenhistorie.tag(T), "angeln"), (rundenhistorie.tag(T), "dungeon"), (rundenhistorie.tag(T - 40 * TAG), "bergbau")])
        angeln = self.h["tage"][1]
        # drei Runden; aktive Zeit 30 + 30 Minuten mit 15 Minuten Ueberlappung = 2.700 s, dazu die kurze mit 120 s
        self.assertEqual((angeln["runden"], angeln["gewertet"], angeln["zeit_s"], angeln["wert"]), (3, 2, 2820, 139999))
        # gewertet: 40.000 Kupfer in 2.700 s = 53.333 je Stunde; die kurze Runde mit ihren 99.999 bleibt draussen
        self.assertEqual((angeln["je_stunde_geschaetzt"], angeln["je_stunde_real"]), (53333, 0))
        dungeon = self.h["tage"][2]
        self.assertEqual((dungeon["muenzen"], dungeon["je_stunde_real"], dungeon["je_stunde_geschaetzt"]), (40000, 40000, 60000))

    def test_zeitraeume_median_und_zu_wenig_runden(self):
        angeln = self.h["je_art"]["angeln"]
        # Raten der drei gewerteten Angelrunden: 60.000, 20.000, 72.000 -> Median 60.000
        self.assertEqual((angeln["gesamt"]["gewertet"], angeln["gesamt"]["median"], angeln["gesamt"]["zu_wenig"]), (3, 60000, False))
        # 112.000 Kupfer in 2.700 + 3.600 s = 64.000 je Stunde
        self.assertEqual((angeln[7]["je_stunde_geschaetzt"], angeln[7]["runden"]), (64000, 4))
        dungeon = self.h["je_art"]["dungeon"]["gesamt"]
        self.assertEqual((dungeon["gewertet"], dungeon["median"], dungeon["zu_wenig"]), (1, None, True))      # eine Runde ist keine Aussage
        bergbau = self.h["je_art"]["bergbau"]
        self.assertEqual((bergbau[7]["runden"], bergbau[30]["runden"], bergbau["gesamt"]["runden"]), (0, 0, 1))       # 40 Tage alt
        self.assertEqual((bergbau[30]["je_stunde_geschaetzt"], bergbau["gesamt"]["je_stunde_geschaetzt"]), (None, 18000))
        kurz = rundenhistorie.summe([runde("angeln", T, 200, wert=5000)])
        self.assertEqual((kurz["runden"], kurz["gewertet"], kurz["je_stunde_geschaetzt"], kurz["je_stunde_real"]), (1, 0, None, None))

    def test_zonen(self):
        angeln = [z for z in self.h["zonen"] if z["art"] == "angeln"]
        self.assertEqual([(z["zone"], z["gewertet"], z["je_stunde_geschaetzt"]) for z in angeln], [("Feralas", 1, 72000), ("Azshara", 2, 53333)])
        self.assertEqual(self.h["beste_zone"]["angeln"], "Azshara")       # Feralas liegt vorn, hat aber nur eine Runde
        self.assertIsNone(self.h["beste_zone"]["dungeon"])                # eine einzige Zone ist kein Vergleich

    def test_vergleich_der_taetigkeiten(self):
        v = self.h["vergleich"]
        self.assertEqual([(x["art"], x["je_stunde"], x["runden"], x["zu_wenig"]) for x in v["geschaetzt"]],
                         [("angeln", 64000, 3, False), ("dungeon", 60000, 1, True), ("bergbau", 18000, 1, True)])
        self.assertEqual([(x["art"], x["je_stunde"]) for x in v["realisiert"]], [("dungeon", 40000), ("angeln", 0), ("bergbau", 0)])
        self.assertIsNone(v["bester_geschaetzt"])                         # nur eine Taetigkeit hat genug Runden
        mehr = beispiel() + [runde("dungeon", T + TAG + 50000 + i * 5000, 3600, wert=10000, muenzen=10000, zone="Stratholme") for i in range(2)]
        v = rundenhistorie.werte_aus(mehr, JETZT)["vergleich"]
        # Dungeon: 100.000 Kupfer in 3 Stunden = 33.333 je Stunde; Angeln bleibt bei 64.000 und fuehrt jetzt mit Vergleich
        self.assertEqual([(x["art"], x["je_stunde"], x["zu_wenig"]) for x in v["geschaetzt"][:2]], [("angeln", 64000, False), ("dungeon", 33333, False)])
        self.assertEqual((v["bester_geschaetzt"], v["bester_realisiert"]), ("angeln", "dungeon"))

    def test_letzte_und_schnitt(self):
        letzte = rundenhistorie.letzte(None, None, JETZT, 3, beispiel())
        self.assertEqual([(r["art"], r["zone"], r["dauer"], r["je_stunde"]) for r in letzte],
                         [("angeln", "Feralas", 3600, 72000), ("dungeon", "Blackrock Depths", 3600, 60000), ("angeln", "Azshara", 120, None)])      # die laufende fehlt
        self.assertEqual(rundenhistorie.schnitt(None, None, JETZT, 7, beispiel()),
                         {"angeln": dict(je_stunde=64000, runden=3), "dungeon": dict(je_stunde=60000, runden=1)})


class AusDerDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.konfig, self.ordner = hilfe.neue_db("historie")
        self.nr = 0

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def schreibe(self, art, beginn, dauer, muenzen=0, zone="Azshara", charakter="Rob", gehoert_zu=None, offen=False, quelle="robshandel"):
        self.nr += 1
        with self.con:
            return self.con.execute(
                "INSERT INTO runde (quelle, quell_id, art, charakter, zone, beginn, ende, letzte_aktivitaet, aktiv_s, muenzen, gehoert_zu, bekannt_seit) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (quelle, "t%d" % self.nr, art, charakter, zone, beginn, None if offen else beginn + dauer, beginn + dauer, dauer, muenzen, gehoert_zu, beginn)).lastrowid

    def fuelle(self):
        erste = self.schreibe("dungeon", T, 3600, muenzen=40000, zone="Blackrock Depths")
        self.schreibe("dungeon", T + TAG, 1800, muenzen=30000, zone="Blackrock Depths")
        self.schreibe("angeln", T + 20000, 1800, zone="Azshara")
        self.schreibe("angeln", T + 20000, 1800, zone="Azshara", gehoert_zu=erste, quelle="fishfry")       # ein Doppel aus FishFry: zaehlt nicht
        self.schreibe("bergbau", T + TAG + 9000, 900, zone="Un'Goro <Krater>", charakter="Liefer")
        self.schreibe("angeln", T + TAG + 30000, 600, offen=True)
        with self.con:
            self.con.execute("INSERT INTO runde_item (runde_id, item, herkunft, menge, erste, letzte) VALUES (?,?,?,?,?,?)", (erste, "i:4500", "loot", 2, T + 60, T + 90))

    def test_auswertung_zaehlt_jede_runde_einmal(self):
        self.fuelle()
        h = rundenhistorie.auswertung(self.con, self.konfig, JETZT)
        self.assertEqual((h["anzahl"], h["laufend"]), (4, 1))
        dungeon = h["je_art"]["dungeon"]["gesamt"]
        # 70.000 Kupfer Muenzgold in 5.400 s = 46.666 je Stunde, belegt; ohne Preise ist der Schaetzwert derselbe
        self.assertEqual((dungeon["runden"], dungeon["zeit_s"], dungeon["muenzen"], dungeon["je_stunde_real"], dungeon["je_stunde_geschaetzt"]), (2, 5400, 70000, 46666, 46666))
        self.assertEqual(h["je_art"]["angeln"]["gesamt"]["runden"], 1)
        nur = rundenhistorie.auswertung(self.con, self.konfig, JETZT, charakter="Liefer")
        self.assertEqual((nur["anzahl"], nur["arten"]), (1, ["bergbau"]))
        self.assertEqual(rundenhistorie.auswertung(self.con, self.konfig, JETZT, art="dungeon", zone="Blackrock Depths")["anzahl"], 2)

    def test_seite(self):
        """Seit D-1 auf der Arbeitsansicht Aktivitäten › Runden (der alte Block historie_html ist entfernt)."""
        seite = lambda q: aktivitaetenseiten.seite_aktivitaeten(self.con, self.konfig, JETZT, None, "runden", q)
        self.assertNotIn("<svg", seite({}))                                # ohne Runden kein Diagramm
        self.fuelle()
        html = seite({})
        for zeichen in ("<svg", "Dungeon", "Blackrock Depths", "Un&#x27;Goro &lt;Krater&gt;", "zu wenig Runden", "4g 67s", "beste Zone", "reichen die Runden"):
            self.assertIn(zeichen, html, zeichen)
        self.assertNotIn("<Krater>", html)                                # Zonennamen sind escaped
        self.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
        self.assertNotRegex(seiten.ohne_skript(html), r"<script|javascript:")       # nur das Skript des Rahmens
        self.assertEqual(html.count("<table"), html.count("</table>"))
        self.assertNotIn("<svg", seite({"c": "Niemand"}))
        self.assertIn("Bergbau", seite({"c": "Liefer"}))

    def test_addon_export(self):
        self.assertEqual(addon_export.rundenliste(self.con, self.konfig, JETZT), ([], {}))
        self.fuelle()
        for i in range(4):
            self.schreibe("bergbau", T + TAG + 40000 + i * 1000, 600, zone="Winterspring")
        runden, schnitt = addon_export.rundenliste(self.con, self.konfig, JETZT)
        self.assertEqual(len(runden), addon_export.MAX_RUNDEN)
        self.assertEqual([r["beginn"] for r in runden], sorted((r["beginn"] for r in runden), reverse=True))
        self.assertEqual(set(runden[0]) - {"re", "c", "kurz"}, {"art", "zone", "beginn", "dauer", "wert", "muenzen", "jeStunde"})
        for r in runden:                                                   # 03.12.2026: re realisiert (Kupfer), c Charakter, beide freiwillig
            self.assertIsInstance(r.get("re", 0), int)
            self.assertIsInstance(r.get("c", ""), str)
        self.assertEqual(schnitt["dungeon"], dict(jeStunde=46666, runden=2))
        d = addon_export.baue(self.con, self.konfig, JETZT)
        self.assertEqual((d["schema"], d["runden"], d["rundenSchnitt"]), (addon_export.SCHEMA, runden, schnitt))
        zurueck = lua_tabelle.lies_globale(addon_export.als_lua(d))["RobsHandelDaten"]
        self.assertEqual(len(zurueck["runden"]), addon_export.MAX_RUNDEN)
        self.assertEqual((zurueck["runden"][1]["art"], zurueck["runden"][1]["dauer"]), (runden[0]["art"], runden[0]["dauer"]))
        self.assertEqual(zurueck["rundenSchnitt"]["dungeon"]["jeStunde"], 46666)
        self.assertEqual(aktivitaet.MIN_DAUER, 300)                       # die Grenze, unter der eine Runde keine Rate bekommt


if __name__ == "__main__":
    unittest.main()
