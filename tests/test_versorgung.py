"""Versorgung, Stufe V2: Katalog aus versorgung.toml, Mengen aus Profilen, Zustaende, gebundener Bestand, Rang der Profile,
Ausschlussgruppen gegen Buff-Beweise, Reservierung des Mindestbestands im Lager, kaputter Katalog."""

import json
import unittest

from handel import konfig as konfigm
from handel.auswertung import lager, versorgung
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_buffbeweis import ablauf, I_DEFENSE, I_PHALANX, I_STAERKE, I_JUJU, ROB

T = hilfe.DL_2 + 300
TRANK = "i:13455"          # Greater Stoneshield Potion: 7 im Lager
ELIXIR = "i:9206"          # Elixir of Greater Strength: 16 im Lager
ERZ = "i:10620"            # Thorium Ore: 77 im Lager
STEIN = "i:12404"          # Dense Sharpening Stone: 38 im Lager

KATALOG = """
[allgemein]
stunden_je_abend = 3
tode_je_abend = 3
mindest_wochen = 1
ziel_wochen = 2
hoechst_wochen = 4

[[profil]]
kennung = "farmen"
name = "Farmen"
rang = 3
einheit = "Stunde"
einheiten_je_woche = 5

[[profil]]
kennung = "raid"
name = "Raid"
rang = 1
einheit = "Abend"
einheiten_je_woche = 2

[[item]]
name = "Greater Stoneshield Potion"
platz = "Kampftrank"
wirkung = {ruestung = 2000}
cooldown = "trank"
verbrauch = {raid = 3, farmen = 1}

[[item]]
name = "Elixir of Greater Strength"
platz = "Stärke"
wirkung = {staerke = 25}
dauer_min = 60
ausschluss = "staerke"
beleg = "nachgelesen"
quelle = "Test"

[[item]]
name = "Juju Power"
id = 12451
platz = "Stärke"
dauer_min = 30
ausschluss = "staerke"
herkunft = "farmen"
gebunden = true
verbrauch = {raid = 0}

[[item]]
name = "Thorium Ore"
platz = "Spezial"
verbrauch = {raid = 10}

[[item]]
name = "Dense Sharpening Stone"
platz = "Waffenstein"
dauer_min = 30
nach_tod = "bleibt"
hoechst = 20

[[item]]
name = "Flask of the Titans"
platz = "Flask"
wirkung = {hp = 1200}
dauer_min = 120
nach_tod = "bleibt"
ausschluss = "flask"

[[item]]
name = "Elixir of the Phalanx"
id = 250329
platz = "Rüstung/HP"
dauer_min = 30
ausschluss = "ruestung-hp"
verbrauch = {raid = 0}

[[item]]
name = "Elixir of Greater Defense"
platz = "Rüstung/HP"
dauer_min = 60
ausschluss = "ruestung-hp"
verbrauch = {raid = 0}
"""


class VersorgungTest(unittest.TestCase):
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("versorgung")
        # Eigener Einstellungsordner: versorgung.toml liegt neben einstellungen.toml, und hilfe.konfig teilt sich tests\tmp.
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        hilfe.einlesen(self.con, self.k, T)
        self.markt = lager.Markt(self.con, self.k)
        self.schreibe(KATALOG)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def schreibe(self, text):
        (self.ordner / "versorgung.toml").write_text(text, encoding="utf8")

    def stand(self):
        return versorgung.stand(self.con, self.k, T + 60, self.markt)

    def je(self, s):
        return {x["name"]: x for x in s["items"]}

    def test_mengen_aus_profilen_und_zustaende(self):
        s = self.stand()
        self.assertEqual(s["fehler"], [])
        self.assertEqual(s["allgemein"]["stunden_je_abend"], 3)
        je = self.je(s)
        t = je["Greater Stoneshield Potion"]                     # 3 × 2 Abende + 1 × 5 Stunden = 11 je Woche
        self.assertEqual((t["je_woche"], t["mindest"], t["ziel"], t["hoechst"], t["bestand"], t["zustand"]), (11.0, 11, 22, 44, 7, "unter Mindest"))
        self.assertEqual((t["schluessel"], t["item_id"], t["stapel"], t["plaetze_ziel"], t["verbrauch"]), (TRANK, 13455, 5, 5, {"raid": 3, "farmen": 1}))
        self.assertEqual(t["wirkung_text"], "+2000 Rüstung")
        self.assertAlmostEqual(t["reicht_wochen"], 7 / 11)
        e = je["Elixir of Greater Strength"]                     # Raid aus der Dauer: 3 h / 1 h + 3 Tode = 6 je Abend
        self.assertEqual((e["verbrauch"], e["mindest"], e["ziel"], e["bestand"], e["zustand"]), ({"raid": 6}, 12, 24, 16, "unter Ziel"))
        st = je["Dense Sharpening Stone"]                        # bleibt beim Tod: nur 6 je Abend; Hoechst fest auf 20
        self.assertEqual((st["mindest"], st["ziel"], st["hoechst"], st["bestand"], st["zustand"]), (12, 24, 20, 38, "über Höchst"))
        self.assertEqual((je["Thorium Ore"]["mindest"], je["Thorium Ore"]["zustand"]), (20, "gedeckt"))
        f = je["Flask of the Titans"]                            # 3 h / 2 h = 2 je Abend
        self.assertEqual((f["mindest"], f["ziel"], f["bestand"], f["zustand"]), (4, 8, 0, "fehlt"))
        self.assertEqual(je["Elixir of the Phalanx"]["zustand"], "kein Bedarf")
        self.assertEqual([x["platz"] for x in s["items"]][:4], ["Flask", "Rüstung/HP", "Rüstung/HP", "Stärke"])
        self.assertEqual([x["name"] for x in s["items"] if x["platz"] == "Stärke"], ["Elixir of Greater Strength", "Juju Power"])
        # Kosten ueber die Preisstufen: ohne Pruefung zum Mindestpreis der Preisdatei
        m = self.markt.zeile(TRANK)
        self.assertEqual((t["preis"], t["kosten_mindest"], t["kosten_ziel"]), (m["min"], 4 * m["min"], 15 * m["min"]))
        self.assertEqual((e["kosten_mindest"], e["kosten_ziel"]), (0, 8 * self.markt.zeile(ELIXIR)["min"]))
        self.assertEqual(s["summe"]["kosten_ziel"], sum(x["kosten_ziel"] or 0 for x in s["items"]))
        self.assertGreater(s["summe"]["gold"], 0)
        self.assertEqual(s["summe"]["plaetze"], sum(x["plaetze_ziel"] or 0 for x in s["items"]))

    def test_kosten_je_abend_und_alternativen(self):
        # V3: Phalanx wird im Raid getrunken (8 je Abend), Greater Defense nicht
        self.schreibe(KATALOG.replace('ausschluss = "ruestung-hp"\nverbrauch = {raid = 0}', 'ausschluss = "ruestung-hp"\nverbrauch = {raid = 8}', 1))
        s = self.stand()
        je = self.je(s)
        phalanx, defense = self.markt.zeile("i:250329")["min"], self.markt.zeile("i:13445")["min"]
        self.assertEqual((phalanx, defense), (11561, 1000))
        p = je["Elixir of the Phalanx"]
        self.assertEqual((p["je_abend"], p["kosten_je_abend"], p["kosten_je_stunde"]), (8.0, 8 * phalanx, int(round(8 * phalanx / 3))))
        t = je["Greater Stoneshield Potion"]
        self.assertEqual((t["je_abend"], t["kosten_je_abend"]), (3.0, 3 * t["preis"]))
        e = je["Elixir of Greater Strength"]                     # aus der Dauer gerechnet: 6 je Abend
        self.assertEqual((e["je_abend"], e["kosten_je_abend"]), (6.0, 6 * e["preis"]))
        self.assertEqual((je["Juju Power"]["je_abend"], je["Juju Power"]["kosten_je_abend"], je["Juju Power"]["kosten_je_stunde"]), (0.0, None, None))
        self.assertEqual(je["Elixir of Greater Defense"]["kosten_je_abend"], 0)
        self.assertIsInstance(t["je_abend"], float)
        self.assertEqual(s["summe"]["kosten_je_abend"], sum(x["kosten_je_abend"] for x in s["items"] if x["kosten_je_abend"] is not None))
        self.assertEqual(s["summe"]["kosten_je_woche"], int(round(sum(x["je_woche"] * x["preis"] for x in s["items"] if x["preis"] is not None))))
        self.assertGreater(s["summe"]["kosten_je_woche"], s["summe"]["kosten_je_abend"])
        # Alternativen: nur ruestung-hp hat zwei bepreiste Items mit Dauer (Juju ist gebunden, Titans allein)
        self.assertEqual([a["gruppe"] for a in s["alternativen"]], ["ruestung-hp"])
        z = s["alternativen"][0]["zeilen"]
        self.assertEqual([(x["name"], x["dauer_min"], x["preis"], x["kosten_je_stunde"], x["gewaehlt"]) for x in z],
                         [("Elixir of Greater Defense", 60, 1000, 1000, False), ("Elixir of the Phalanx", 30, 11561, 2 * 11561, True)])
        self.assertEqual((z[1]["item_id"], z[1]["beleg"], z[1]["wirkung_text"]), (250329, "vermutet", ""))
        # Ohne Aktivitaet in Abenden kostet ein Abend nichts. Seit P1 haengt das an der Hauptaktivitaet (erste in Abenden), nicht
        # mehr an der Kennung "raid": eine umbenannte Abend-Aktivitaet bleibt die Hauptaktivitaet.
        self.schreibe(KATALOG.replace('kennung = "raid"', 'kennung = "raid2"').replace("raid = ", "raid2 = "))
        self.assertEqual(self.je(self.stand())["Elixir of Greater Strength"]["je_abend"], 6.0)
        self.schreibe(KATALOG.replace('einheit = "Abend"', 'einheit = "Stunde"'))
        s = self.stand()
        s = self.stand()
        self.assertEqual(self.je(s)["Elixir of Greater Strength"]["je_abend"], 0.0)

    def test_gebundener_bestand_zaehlt(self):
        vorher = self.je(self.stand())["Juju Power"]["bestand"]
        with self.con:
            a = self.con.execute("SELECT MAX(id) FROM bestand_aufnahme WHERE quelle='syndicator' AND charakter='Tom Eiche-PvP'").fetchone()[0]
            lfd = self.con.execute("SELECT MAX(lfd) FROM bestand WHERE aufnahme_id=?", (a,)).fetchone()[0] + 1
            self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item_id, item, menge, gebunden, link) VALUES (?,?,'tasche',12451,'i:12451',4,1,'|h[Juju Power]|h')", (a, lfd))
            # eine aeltere Aufnahme und die TSM-Aufnahme zaehlen nicht mit
            alt = self.con.execute("SELECT MIN(id) FROM bestand_aufnahme WHERE quelle='syndicator' AND charakter='Tom Eiche-PvP'").fetchone()[0]
            if alt != a:
                self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item_id, item, menge, gebunden, link) VALUES (?,9999,'tasche',12451,'i:12451',50,1,'')", (alt,))
        j = self.je(self.stand())["Juju Power"]
        self.assertEqual(j["bestand"], vorher + 4)
        self.assertEqual(j["orte"][("Tom Eiche-PvP", "tasche")], vorher + 4)
        self.assertNotIn("i:12451", lager.bestand_je_item(self.con))                   # der Handelsbestand kennt es weiter nicht
        self.assertEqual((j["gebunden"], j["preis"], j["kosten_ziel"]), (True, None, 0))
        # Ein gebundenes Item ohne id findet das Programm ueber den Taschenlink.
        self.schreibe(KATALOG.replace("id = 12451\n", ""))
        self.assertEqual(self.je(self.stand())["Juju Power"]["schluessel"], "i:12451")

    def test_rang_raid_vor_farmen(self):
        # Stoneshield: 7 da. Raid (Rang 1) braucht Mindest 6 von 11, Ziel 12 von 22; Farmen bekommt nur den Rest.
        p = {x["kennung"]: x for x in self.stand()["profile"]}
        self.assertEqual([x["kennung"] for x in self.stand()["profile"]], ["raid", "farmen"])
        self.assertEqual((p["raid"]["engpass"], p["raid"]["reicht"]), ("Flask of the Titans", 0.0))
        self.assertEqual((p["farmen"]["engpass"], p["farmen"]["reicht"]), ("Greater Stoneshield Potion", 1.0))      # 7 - 6 = 1 Stueck, 1 je Stunde
        self.assertEqual(p["farmen"]["deckung"], 0.0)            # das Ziel des Raids nimmt alle 7
        self.assertEqual((p["raid"]["einheit"], p["raid"]["einheiten_je_woche"], p["raid"]["rang"]), ("Abend", 2, 1))
        # Raid: Stoneshield 7/12, Staerke 16/24, Erz 1, Stein 1, Flask 0 -> Mittel
        self.assertAlmostEqual(p["raid"]["deckung"], (7 / 12 + 16 / 24 + 1 + 1 + 0) / 5)
        # Ohne Flask und mit vollem Lager reicht der Raid laenger; der Farmer bekommt, was ueber dem Raid liegt.
        self.schreibe(KATALOG.replace("verbrauch = {raid = 3, farmen = 1}", "verbrauch = {raid = 1, farmen = 1}").replace('name = "Flask of the Titans"', 'name = "Flask of the Titans"\nverbrauch = {raid = 0}'))
        p = {x["kennung"]: x for x in self.stand()["profile"]}
        self.assertEqual((p["raid"]["engpass"], p["raid"]["reicht"]), ("Elixir of Greater Strength", 16 / 6))
        self.assertEqual(p["farmen"]["reicht"], 5.0)            # 7 - Raid-Mindest 2 = 5
        self.assertAlmostEqual(p["farmen"]["deckung"], 3 / 10)  # 7 - Raid-Ziel 4 = 3 von 10

    def test_konflikte_vermutet_und_gemessen(self):
        s = self.stand()
        k = {x["gruppe"]: x for x in s["konflikte"]}
        self.assertEqual(sorted(k), ["ruestung-hp", "staerke"])                        # "flask" hat nur ein Item
        self.assertEqual((k["staerke"]["items"], k["staerke"]["beleg"]), (["Elixir of Greater Strength", "Juju Power"], "vermutet"))
        # Die Buff-Beweise: Staerke und Juju stapeln, Phalanx und Greater Defense ueberschreiben sich.
        with self.con:
            for e in ablauf()[ROB]:
                self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (?,?,?,?,?,?)",
                                 (e["nr"], "j", e["zeit"], ROB, json.dumps({x: y for x, y in e.items() if x not in ("nr", "zeit")}), T))
        self.assertEqual((I_STAERKE, I_JUJU, I_PHALANX, I_DEFENSE), (9206, 12451, 250329, 13445))
        s = self.stand()
        k = {x["gruppe"]: x for x in s["konflikte"]}
        self.assertEqual(k["staerke"]["beleg"], "gemessen: stapelt")
        self.assertEqual(k["ruestung-hp"]["beleg"], "gemessen: überschreibt")
        g = self.je(s)["Elixir of Greater Strength"]["gemessen"]
        self.assertEqual((g["wirkung"], g["dauer_min"]), ("+25 Stärke", 60))
        self.assertIsNone(self.je(s)["Thorium Ore"]["gemessen"])

    def test_reservierung_erreicht_das_lager(self):
        self.assertEqual(versorgung.reserviert(self.con, self.k), {TRANK: 7, ELIXIR: 12, ERZ: 20, STEIN: 12})
        frei = lager.freier_bestand(self.con, self.k)
        self.assertEqual((TRANK in frei, frei[ELIXIR]["menge"], frei[ERZ]["menge"], frei[STEIN]["menge"]), (False, 4, 57, 26))
        self.assertEqual(lager.freier_bestand(self.con)[ELIXIR]["menge"], 16)          # ohne Einstellungen wie bisher
        je = {p["item"]: p for p in lager.lagerliste(self.con, self.k, T)[1]}
        self.assertEqual((je[ELIXIR]["menge"], je[ELIXIR]["raid"], je[TRANK]["markierung"]), (4, 12, "reserviert"))
        # Ein Raidzettel fuer dasselbe Item zaehlt nicht doppelt: Es gilt die groessere Menge.
        from handel.auswertung import raidkorb
        r = raidkorb.lege_an(self.con, "Onyxia", "", T)
        raidkorb.setze_zeile(self.con, r, ELIXIR, 14)
        raidkorb.setze_zeile(self.con, r, ERZ, 5)
        self.assertEqual({k: v for k, v in lager.raid_bedarf(self.con, self.k).items() if k in (ELIXIR, ERZ)}, {ELIXIR: 14, ERZ: 20})
        # Ohne Katalog gilt nur der Raidzettel.
        (self.ordner / "versorgung.toml").unlink()
        self.assertEqual(lager.raid_bedarf(self.con, self.k), {ELIXIR: 14, ERZ: 5})
        self.assertEqual(lager.freier_bestand(self.con, self.k)[STEIN]["menge"], 38)

    def test_kaputter_katalog(self):
        self.schreibe("[allgemein\nstunden = 3")
        s = self.stand()
        self.assertEqual((s["items"], s["profile"], len(s["fehler"])), ([], [], 1))
        self.assertIn("nicht lesbar", s["fehler"][0])
        self.assertEqual(versorgung.reserviert(self.con, self.k), {})
        self.assertEqual(lager.freier_bestand(self.con, self.k)[ELIXIR]["menge"], 16)
        (self.ordner / "versorgung.toml").unlink()
        s = self.stand()
        self.assertEqual((s["items"], s["konflikte"], s["summe"]["kosten_ziel"]), ([], [], 0))
        self.assertIn("fehlt", s["fehler"][0])
        # Einzelne falsche Felder: der Rest bleibt lesbar, jeder Fehler steht als Satz da.
        self.schreibe(KATALOG + '\n[[item]]\nname = "Gibtesnicht Elixir"\nplatz = "Stärke"\nverbrauch = {raid = -1, solo = 2}\nnach_tod = "vielleicht"\nfarbe = "rot"\n'
                      '\n[[item]]\nname = "Ohne Platz"\nplatz = "Hut"\n\n[[profil]]\nkennung = "x"\nrang = "eins"\neinheit = "Tag"\neinheiten_je_woche = 1\n')
        s = self.stand()
        text = " ".join(s["fehler"])
        for teil in ("Gibtesnicht Elixir: verbrauch raid", "Profil solo, das es nicht gibt", "nach_tod muss", "unbekanntes Feld farbe", "Ohne Platz: platz muss",
                     "Profil x:", "Gibtesnicht Elixir: Item unbekannt"):
            self.assertIn(teil, text)
        self.assertIn("Gibtesnicht Elixir", self.je(s))
        self.assertEqual(self.je(s)["Gibtesnicht Elixir"]["schluessel"], None)
        self.assertEqual(len(s["profile"]), 2)


class EchterKatalog(unittest.TestCase):
    def test_versorgung_toml_stimmt_mit_plan_abschnitt_9(self):
        k = konfigm.Konfig(hilfe.konfig().werte, "test", hilfe.HIER.parent / "einstellungen.toml", hilfe.TMP).mit("versorgung", "vorlage", "krieger-tank")
        katalog = versorgung.lade(k)
        self.assertEqual(katalog["fehler"], [])
        self.assertEqual([p["kennung"] for p in katalog["profile"]], ["raid", "dungeon", "farmen"])
        mengen = {e["name"]: versorgung._mengen(e, katalog["allgemein"], katalog["profile"])[3] for e in katalog["items"]}
        plan = {"Flask of the Titans": (4, 8), "Elixir of the Phalanx": (16, 32), "Elixir of the Mongoose": (16, 32), "Mighty Rage Potion": (10, 20),
                "Greater Fire Protection Potion": (10, 20), "Greater Stoneshield Potion": (24, 48), "Major Healing Potion": (16, 32),
                "Limited Invulnerability Potion": (5, 10), "Free Action Potion": (5, 10), "Heavy Runecloth Bandage": (20, 40), "Savory Turtle Stew": (28, 56),
                "Elixir of Greater Strength": (12, 24), "Dense Sharpening Stone": (12, 24)}
        for name, (mindest, ziel) in plan.items():
            self.assertEqual((mengen[name]["mindest"], mengen[name]["ziel"]), (mindest, ziel), name)
        je = {e["name"]: e for e in katalog["items"]}
        self.assertEqual(je["Savory Turtle Stew"]["beleg"], "gemessen")
        self.assertEqual((je["Juju Power"]["ausschluss"], je["Elixir of Greater Strength"]["ausschluss"]), ("staerke", "staerke"))
        for name in ("Elixir of the Phalanx", "Elixir of Greater Defense", "Elixir of Greater Fortitude"):
            self.assertEqual(je[name]["ausschluss"], "ruestung-hp", name)
        for name in ("Juju Might", "Winterfall Firewater", "Distilled Firewater"):
            self.assertEqual(je[name]["ausschluss"], "angriffskraft", name)


if __name__ == "__main__":
    unittest.main()
