"""Pakete und Vorlagen mit Paketen (Consumable-Advisor-Plan, CA2/CA3): Lesen, Pruefen, Aufklappen, Profil anlegen.

Die Tests bauen ihren Katalog und ihre Vorlagen selbst (eigener Einstellungsordner), damit sie nicht von den echten Daten abhaengen.
"""

import tomllib
import unittest

from handel import konfig as konfigm
from handel.auswertung import pakete, verbrauchsgueter, versorgung, vorlagen
from tests import hilfe

T = 1795930000

KATALOG = '''
[[item]]
name = "Flask of the Titans"
id = 13510
platz = "Flask"
wirkung = {hp = 1200}
dauer_min = 120
ausschluss = "flask"
nach_tod = "bleibt"

[[item]]
name = "Flask of Supreme Power"
id = 13512
platz = "Flask"
dauer_min = 120
ausschluss = "flask"
nach_tod = "bleibt"

[[item]]
name = "Elixir of Greater Strength"
id = 9206
platz = "Stärke"
dauer_min = 60

[[item]]
name = "Elixir of Giants Alt"
id = 9207
platz = "Stärke"
dauer_min = 60

[[item]]
name = "Smoked Desert Dumplings"
id = 20452
platz = "Speise"
dauer_min = 15
ausschluss = "well-fed"

[[item]]
name = "Major Healing Potion"
id = 13446
platz = "Heilung"
cooldown = "trank"

[[paket]]
kennung = "nahkampf"
name = "Nahkampf"
rolle = "Schaden"
[[paket.platz]]
platz = "Flask"
alternativen = [13510, 13512]
nur_aktivitaet = ["raid"]
[[paket.platz]]
platz = "Stärke"
alternativen = [9206, 9207]
verbrauch = {dungeon = 1, farmen = 2}
[[paket.platz]]
platz = "Speise"
alternativen = [20452]
verbrauch = {dungeon = 2}
nur_aktivitaet = ["dungeon"]

[[paket]]
kennung = "tank"
name = "Tank"
rolle = "Tank"
[[paket.platz]]
platz = "Flask"
alternativen = [13512, 13510]
verbrauch = {raid = 99}
[[paket.platz]]
platz = "Heilung"
alternativen = [13446]
verbrauch = {raid = 3}
'''

KOPF = '''
[[vorlage]]
kennung = "%s"
name = "Test"
klasse = "ROGUE"
spezialisierung = "Combat"
rolle = "Schaden"
geprueft = false
pakete = %s
%s
[vorlage.allgemein]
stunden_je_abend = 3
tode_je_abend = 2
mindest_wochen = 1
ziel_wochen = 2
hoechst_wochen = 4

[[vorlage.aktivitaet]]
kennung = "raid"
name = "Raid"
rang = 1
einheit = "Abend"
einheiten_je_woche = 2

[[vorlage.aktivitaet]]
kennung = "dungeon"
name = "Dungeon"
rang = 2
einheit = "Run"
einheiten_je_woche = 3
'''


def vorlage_text(kennung="test", pakete_='["nahkampf"]', zusatz="", items=""):
    return KOPF % (kennung, pakete_, zusatz) + items


class Grundlage(unittest.TestCase):

    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("pakete")
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        (self.ordner / "verbrauchsgueter.toml").write_text(KATALOG, encoding="utf8")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def vorlagen(self, text):
        (self.ordner / "vorlagen.toml").write_text(text, encoding="utf8")

    def katalog(self, text, kennung="test"):
        self.vorlagen(text)
        return vorlagen.katalog(self.k, vorlagen.finde(self.k, kennung))

    @staticmethod
    def nach_id(kat):
        return {e["id"]: e for e in kat["items"]}

    def menge(self, kat, iid, aktivitaet):
        e = self.nach_id(kat)[iid]
        return versorgung._mengen(e, kat["allgemein"], kat["profile"])[0].get(aktivitaet, 0)


class Lesen(Grundlage):

    def test_pakete_gelesen(self):
        g = pakete.lade(self.k)
        self.assertEqual(g["fehler"], [])
        self.assertEqual(sorted(g["pakete"]), ["nahkampf", "tank"])
        pl = g["pakete"]["nahkampf"]["plaetze"]
        self.assertEqual([p["platz"] for p in pl], ["Flask", "Stärke", "Speise"])
        self.assertEqual(pl[0], dict(platz="Flask", alternativen=[13510, 13512], verbrauch={}, nur_aktivitaet=["raid"]))
        self.assertIsNone(pl[1]["nur_aktivitaet"])

    def test_katalog_stoert_paket_nicht(self):
        # [[paket]] im gemeinsamen Katalog loest dort keinen Fehler aus
        self.assertEqual(verbrauchsgueter.lade(self.k)["fehler"], [])

    def test_unbekannte_nummer_und_falscher_platz(self):
        roh = tomllib.loads(KATALOG + '''
[[paket]]
kennung = "kaputt"
[[paket.platz]]
platz = "Flask"
alternativen = [999999, 9206, 13510]
[[paket.platz]]
platz = "Leer"
alternativen = [999998]
''')
        g = pakete.pruefe(roh, verbrauchsgueter.pruefe(roh))
        self.assertEqual(g["pakete"]["kaputt"]["plaetze"][0]["alternativen"], [13510])
        self.assertEqual(len(g["pakete"]["kaputt"]["plaetze"]), 1)
        self.assertEqual(len(g["fehler"]), 4)                  # 999999, 9206 (anderer Platz), 999998, Platz Leer ohne Alternative
        self.assertTrue(any("999999" in f for f in g["fehler"]))

    def test_vorlage_felder(self):
        self.vorlagen(vorlage_text())
        v = vorlagen.finde(self.k, "test")
        self.assertEqual(v["pakete"], ["nahkampf"])
        self.assertEqual(v["spezialisierung"], "Combat")
        self.assertIsNone(v["plaetze"])


class Aufklappen(Grundlage):

    def test_rang_null_bekommt_verbrauch(self):
        kat = self.katalog(vorlage_text())
        self.assertEqual(kat["fehler"], [])
        n = self.nach_id(kat)
        self.assertEqual(kat["plaetze"], ["Flask", "Stärke", "Speise"])
        self.assertEqual((n[9206]["wahl_gruppe"], n[9206]["wahl_rang"]), ("nahkampf/Stärke", 0))
        self.assertEqual(n[9206]["verbrauch"], {"dungeon": 1})           # farmen hat die Vorlage nicht: faellt still weg
        self.assertEqual((n[9207]["wahl_rang"], n[9207]["verbrauch"]), (1, {"raid": 0, "dungeon": 0}))
        self.assertEqual(n[9206]["name"], "Elixir of Greater Strength")  # aus dem Katalog geerbt
        self.assertEqual(self.menge(kat, 9207, "raid"), 0)
        self.assertEqual(self.menge(kat, 9207, "dungeon"), 0)

    def test_abendregel_nur_bei_rang_null(self):
        kat = self.katalog(vorlage_text())
        self.assertEqual(self.menge(kat, 9206, "raid"), 5)     # 3 h x 60 / 60 min, + 2 Tode (Elixier bleibt nicht)
        self.assertEqual(self.menge(kat, 13510, "raid"), 2)    # Flask: 180 / 120 aufgerundet, bleibt beim Tod
        self.assertEqual(self.menge(kat, 13512, "raid"), 0)

    def test_nur_aktivitaet(self):
        kat = self.katalog(vorlage_text())
        n = self.nach_id(kat)
        self.assertEqual(n[13510]["verbrauch"], {"dungeon": 0})          # Flask nur im Raid: dort Abendregel, Dungeon 0
        self.assertEqual(n[20452]["verbrauch"], {"dungeon": 2, "raid": 0})
        self.assertEqual(self.menge(kat, 20452, "raid"), 0)

    def test_ausschluss(self):
        n = self.nach_id(self.katalog(vorlage_text()))
        self.assertEqual(n[13510]["ausschluss"], "flask")                # eigener Ausschluss aus dem Katalog bleibt
        self.assertEqual(n[9206]["ausschluss"], "nahkampf/Stärke")       # sonst die Wahlgruppe

    def test_eigener_eintrag_gewinnt(self):
        eigen = '''
[[vorlage.item]]
name = "Elixir of Greater Strength"
id = 9206
platz = "Stärke"
verbrauch = {raid = 7}
'''
        kat = self.katalog(vorlage_text(items=eigen))
        self.assertEqual(kat["fehler"], [])
        n = self.nach_id(kat)
        self.assertEqual(n[9206]["verbrauch"], {"raid": 7})
        self.assertNotIn("wahl_gruppe", n[9206])
        self.assertEqual(n[9207]["wahl_gruppe"], "nahkampf/Stärke")
        self.assertEqual(sum(1 for e in kat["items"] if e["id"] == 9206), 1)

    def test_gleicher_platz_in_zwei_paketen(self):
        kat = self.katalog(vorlage_text(pakete_='["nahkampf", "tank"]'))
        self.assertEqual(kat["fehler"], [])
        flasks = [e for e in kat["items"] if e["platz"] == "Flask"]
        self.assertEqual([(e["id"], e["wahl_rang"], e["wahl_gruppe"]) for e in flasks],
                         [(13510, 0, "nahkampf/Flask"), (13512, 1, "nahkampf/Flask")])
        self.assertEqual(flasks[0]["verbrauch"], {"dungeon": 0})          # verbrauch/nur_aktivitaet vom ersten Paket, nicht raid = 99
        self.assertEqual(kat["plaetze"], ["Flask", "Stärke", "Speise", "Heilung"])

    def test_unbekanntes_paket_und_item(self):
        kat = self.katalog(vorlage_text(pakete_='["gibtsnicht", "nahkampf"]'))
        self.assertEqual(len(kat["fehler"]), 1)
        self.assertIn("gibtsnicht", kat["fehler"][0])
        self.assertEqual(len(kat["items"]), 5)                            # der Rest laeuft weiter
        (self.ordner / "verbrauchsgueter.toml").write_text(KATALOG + '''
[[paket]]
kennung = "loch"
[[paket.platz]]
platz = "Heilung"
alternativen = [424242, 13446]
''', encoding="utf8")
        kat = self.katalog(vorlage_text(pakete_='["loch"]'))
        self.assertTrue(any("424242" in f for f in kat["fehler"]))
        self.assertEqual([e["id"] for e in kat["items"]], [13446])
        self.assertEqual(kat["items"][0]["wahl_rang"], 0)

    def test_plaetze_der_vorlage_gelten(self):
        kat = self.katalog(vorlage_text(zusatz='plaetze = ["Stärke", "Flask"]'))
        self.assertEqual(kat["plaetze"], ["Stärke", "Flask"])
        self.assertNotIn(20452, self.nach_id(kat))
        self.assertTrue(any("Smoked Desert Dumplings" in f for f in kat["fehler"]))

    def test_wahlfelder_geprueft(self):
        kat = versorgung.pruefe({"item": [dict(name="A", platz="X", wahl_gruppe="", wahl_rang=-1), dict(name="B", platz="X")]}, None)
        self.assertEqual(len(kat["fehler"]), 2)
        self.assertNotIn("wahl_gruppe", kat["items"][0])
        self.assertNotIn("wahl_rang", kat["items"][1])


class Profil(Grundlage):

    def test_profil_aus_paket_vorlage(self):
        self.vorlagen(vorlage_text())
        pid = vorlagen.lege_profil_an(self.con, self.k, "test", T)
        p = vorlagen.profil(self.con, pid)
        self.assertEqual(p["aktivitaet"], "raid")
        kat, hinweis = vorlagen.profil_katalog(self.con, self.k, p)
        self.assertIsNone(hinweis)
        self.assertEqual(self.nach_id(kat)[9207]["wahl_rang"], 1)
        zeilen = {z[0] for z in self.con.execute("SELECT z.item FROM liste_zeile z JOIN liste l ON l.id=z.liste_id WHERE l.profil_id=?", (pid,))}
        self.assertEqual(zeilen, {"i:13510", "i:13512", "i:9206", "i:9207", "i:20452"})


class BestehendeVorlagen(unittest.TestCase):
    """Die mitgelieferten Vorlagen ohne Pakete behalten ihre Fassung (Stand vor CA2, 01.12.2026)."""

    FASSUNG = {"krieger-tank": "437f471ec14b5b3b3151ec2bff21adad0325726b0132f8032f418b148ad881ad",      # Welle 4: nur Texte (quelle) neutral
               "leer": "011100fca6232c69b1bcbe153bd1eec2dbc76cf549795146571694b71f61be16",
               "magier-raid": "40e1ca0c2a6133009b55af750667e8e891aacbd2c0d78121bc41c7eac874caa6"}

    def test_fassung_unveraendert(self):
        k = konfigm.Konfig(hilfe.konfig().werte, "test", hilfe.HIER.parent / "einstellungen.toml", hilfe.TMP)
        for kennung, h in self.FASSUNG.items():
            v = vorlagen.finde(k, kennung)
            self.assertIsNone(v["pakete"], kennung)
            self.assertEqual(vorlagen.fassung(vorlagen.katalog(k, v)), h, kennung)


if __name__ == "__main__":
    unittest.main()
