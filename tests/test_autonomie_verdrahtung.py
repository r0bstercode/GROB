"""Verdrahtung der eigenen Erfassung (Autonomie, 1.12.2026): addon.verarbeite ruft Bestand, Rezepte und Buchhaltung auf;
eine eigene Aufnahme verdeckt Syndicators Bank und Post nicht, solange das Addon sie nie gelesen hat; das Schema traegt die Quelle."""

import unittest

from handel.daten import db as dbm
from handel.sammler import addon, eigen_bestand, lua_tabelle, syndicator
from tests import hilfe

T = 1796100000
VOLL = '''RobsHandelDB = {
["schema"] = 1, ["nr"] = 0, ["version"] = "0.25.0", ["generation"] = "abc", ["eintraege"] = {},
["bestand"] = { ["Tom Eiche"] = { ["realm"] = "PvP",
%s
["taschen"] = { ["zeit"] = 1796099100, ["p"] = { "0:1;2589;20;1;0", }, },
}, }, }
'''
REST = '''["bank"] = { ["zeit"] = 1796098000, ["p"] = { "-1:1;2592;10;1;0", }, },
["post"] = { ["zeit"] = 1796098500, ["n"] = 0, ["ges"] = 0, ["b"] = {}, },
["auktionen"] = { ["zeit"] = 1796099200, ["p"] = {}, },'''


class Verdrahtung(unittest.TestCase):
    def setUp(self):
        self.con, self.konfig, self.ordner = hilfe.neue_db("autonomie")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def eigene(self):
        return self.con.execute("SELECT COUNT(*) FROM bestand_aufnahme WHERE quelle='eigen'").fetchone()[0]

    def nimm(self, text, mtime=T):
        with self.con:
            return eigen_bestand.uebernimm(self.con, self.konfig, lua_tabelle.lies_globale(text)["RobsHandelDB"], None, mtime, T + 10)

    def test_schema_traegt_die_quelle(self):
        for tabelle in ("buchung", "auktion_ende", "geldbewegung"):
            self.assertIn("quelle", {z[1] for z in self.con.execute("PRAGMA table_info(%s)" % tabelle)}, tabelle)
        tabellen = {z[0] for z in self.con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertLessEqual({"bestand_teil", "eigen_beruf", "eigen_rezept", "eigen_buchung", "eigen_auktion_ende", "eigen_geld", "spiel_item", "spiel_rezept"}, tabellen)
        self.assertEqual(dbm.offene_umbauten(self.con), [])

    def test_ohne_syndicator_gilt_auch_ein_halber_stand(self):
        self.nimm(VOLL % "")
        self.assertEqual(self.eigene(), 1)

    def test_bank_nie_gesehen_verdeckt_syndicator_nicht(self):
        fremd = [dict(ort="tasche", platz="1:1", item_id=2589, item="i:2589", menge=20), dict(ort="bank", platz="1:1", item_id=2592, item="i:2592", menge=10)]
        with self.con:
            syndicator.speichere_aufnahme(self.con, "syndicator", "Tom Eiche-PvP", fremd, None, T - 500, T)
        self.nimm(VOLL % "")                                   # nur Taschen gelesen
        self.assertEqual(self.eigene(), 0)
        from handel.auswertung import bestandswahl
        ids = bestandswahl.aktuelle_ids(self.con)
        orte = {z[0] for z in self.con.execute("SELECT ort FROM bestand WHERE aufnahme_id IN (%s)" % ",".join(str(i) for i in ids))}
        self.assertEqual(orte, {"tasche", "bank"})             # Syndicators Bank bleibt sichtbar
        self.nimm(VOLL % REST)                                 # jetzt alles einmal gelesen
        self.assertEqual(self.eigene(), 1)
        ids = bestandswahl.aktuelle_ids(self.con)
        self.assertEqual({z[0] for z in self.con.execute("SELECT DISTINCT a.quelle FROM bestand_aufnahme a WHERE a.id IN (%s)" % ",".join(str(i) for i in ids))}, {"eigen"})

    def test_addon_datei_fuehrt_zur_eigenen_aufnahme(self):
        e = addon.verarbeite(self.con, self.konfig, hilfe.gelesen((VOLL % REST).encode("utf8"), mtime=T), jetzt=T + 10, pfad="x/RobsHandel.lua")
        self.assertEqual(e["ergebnis"], "ok")
        self.assertIn("Bestand: 1 Charaktere", e["hinweis"])
        self.assertEqual(self.eigene(), 1)
        self.assertIsNone(self.con.execute("SELECT 1 FROM zustand WHERE stufe IN ('warnung','fehler')").fetchone())

    def test_fehler_in_einem_teil_haelt_die_eintraege_nicht_auf(self):
        alt = eigen_bestand.uebernimm
        eigen_bestand.uebernimm = lambda *a, **k: 1 / 0
        try:
            e = addon.verarbeite(self.con, self.konfig, hilfe.gelesen((VOLL % REST).encode("utf8"), mtime=T), jetzt=T + 10, pfad="x/RobsHandel.lua")
        finally:
            eigen_bestand.uebernimm = alt
        self.assertEqual(e["ergebnis"], "ok")
        self.assertEqual(self.eigene(), 0)
        self.assertIn("eigen_bestand", self.con.execute("SELECT text FROM zustand WHERE stufe='warnung'").fetchone()[0])


if __name__ == "__main__":
    unittest.main()
