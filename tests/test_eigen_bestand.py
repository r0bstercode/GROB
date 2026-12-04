"""Eigene Bestandserfassung (VT7b): RobsHandelDB.bestand -> bestand_aufnahme/bestand/gold_stand/charakter mit quelle 'eigen'."""

import re
import unittest
from pathlib import Path

from handel.sammler import charaktere, eigen_bestand, lua_tabelle, syndicator
from tests import hilfe
from tests.test_addon import ohne_text

LUA = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel" / "Bestand.lua"
T = 1796100000

# So schreibt der Client die SavedVariables (gekuerzt): Taschen, Bank, Post und Auktionen fuer Tom Eiche; fuer Lager Dienst
# nur die Taschen (Bank, Post und AH nie geoeffnet).
SV = '''
RobsHandelDB = {
["bestand"] = {
["Tom Eiche"] = {
["realm"] = "",
["ident"] = { ["zeit"] = 1796099000, ["k"] = "KLASSE_X", ["r"] = "Orc", ["f"] = "Horde", ["s"] = 60, ["g"] = "Gilde A", },
["gold"] = { ["zeit"] = 1796099500, ["k"] = 1234567, },
["taschen"] = { ["zeit"] = 1796099100, ["p"] = { "0:1;2589;20;1;0", "0:2;2589;5;1;0", "1:4;6948;1;1;1", "2:1;15211;1;2;0;;;item:15211:0:0:0:0:0:1017:0:60", }, },
["bank"] = { ["zeit"] = 1796098000, ["p"] = { "-1:1;2592;10;1;0", }, },
["post"] = { ["zeit"] = 1796098500, ["n"] = 2, ["ges"] = 2, ["b"] = { { ["a"] = 1796300000, ["p"] = { "1:1;2589;7;1;0", "1:2;4306;3;1;0", }, }, }, },
["auktionen"] = { ["zeit"] = 1796099200, ["p"] = { "1;14047;20;1;0;1796140000;555123", }, },
},
["Lager Dienst"] = {
["realm"] = "PvP",
["taschen"] = { ["zeit"] = 1796090000, ["p"] = {}, },
["bank"] = { ["zeit"] = 1796090000, ["p"] = {}, },
["gold"] = { ["zeit"] = 1796090000, ["k"] = 50, },
},
},
}
'''


def db_aus(text=SV):
    return lua_tabelle.lies_globale(text)["RobsHandelDB"]


class EigenBestandTest(unittest.TestCase):
    def setUp(self):
        self.con, self.konfig, self.ordner = hilfe.neue_db("eigen_bestand")
        with self.con:
            charaktere.merke(self.con, "Tom Eiche", "PvP", T, "syndicator", klasse="KLASSE_X")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def uebernimm(self, db=None, mtime=T, jetzt=T + 10):
        with self.con:
            return eigen_bestand.uebernimm(self.con, self.konfig, db if db is not None else db_aus(), None, mtime, jetzt)

    def zeilen(self, charakter):
        return [dict(z) for z in self.con.execute(syndicator.AKTUELL + " AND a.charakter=? ORDER BY b.lfd", ("eigen", charakter))]

    def test_uebernahme(self):
        hinweis = self.uebernimm()
        self.assertIn("2 Charaktere", hinweis)
        z = self.zeilen("Tom Eiche-PvP")                       # ohne Realm im Spiel: Schluessel aus der Tabelle charakter
        orte = {}
        for x in z:
            orte.setdefault(x["ort"], 0)
            orte[x["ort"]] += x["menge"]
        self.assertEqual(orte, {"tasche": 27, "bank": 10, "post": 10, "auktion": 20})
        zufall = [x for x in z if x["item_id"] == 15211][0]
        self.assertEqual(zufall["link"], "item:15211:0:0:0:0:0:1017:0:60")
        self.assertEqual(zufall["qualitaet"], 2)
        self.assertEqual([x["gebunden"] for x in z if x["item_id"] == 6948], [1])
        self.assertEqual([x["ablauf"] for x in z if x["ort"] == "post"], [1796300000, 1796300000])
        a = [x for x in z if x["ort"] == "auktion"][0]
        self.assertEqual((a["ablauf"], a["auktion_id"], a["platz"]), (1796140000, 555123, "1"))
        g = self.con.execute("SELECT kupfer, zeit FROM gold_stand WHERE quelle='eigen' AND charakter='Tom Eiche-PvP'").fetchone()
        self.assertEqual((g["kupfer"], g["zeit"]), (1234567, 1796099500))
        c = self.con.execute("SELECT * FROM charakter WHERE schluessel='Tom Eiche-PvP'").fetchone()
        self.assertEqual((c["rasse"], c["fraktion"], c["level"], c["gilde"], c["quelle"]), ("Orc", "Horde", 60, "Gilde A-PvP", "eigen"))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM charakter").fetchone()[0], 2)       # kein "Tom Eiche" ohne Realm

    def test_unveraendert_keine_zweite_aufnahme(self):
        self.uebernimm()
        n = self.con.execute("SELECT COUNT(*) FROM bestand_aufnahme WHERE quelle='eigen'").fetchone()[0]
        self.assertIsNotNone(self.uebernimm(mtime=T + 100, jetzt=T + 200))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM bestand_aufnahme WHERE quelle='eigen'").fetchone()[0], n)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM gold_stand WHERE quelle='eigen'").fetchone()[0], 2)
        # eine geaenderte Menge gibt eine neue Aufnahme nur fuer diesen Charakter
        self.uebernimm(db_aus(SV.replace('"0:1;2589;20;1;0"', '"0:1;2589;19;1;0"')), mtime=T + 300, jetzt=T + 300)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM bestand_aufnahme WHERE quelle='eigen'").fetchone()[0], n + 1)

    def test_fehlender_teil_und_leer(self):
        self.uebernimm()
        teile = eigen_bestand.gesehene_teile(self.con)
        self.assertEqual(set(teile["Tom Eiche-PvP"]), {"tasche", "bank", "post", "auktion"})
        self.assertEqual(teile["Lager Dienst-PvP"], {"bank": dict(zeit=1796090000, plaetze=0)})      # leer, aber gesehen; leere Taschen gelten als nie gelesen (Abmelden, 0.25.0)
        self.assertEqual(self.zeilen("Lager Dienst-PvP"), [])
        self.assertEqual(self.con.execute("SELECT plaetze FROM bestand_aufnahme WHERE charakter='Lager Dienst-PvP'").fetchone()[0], 0)
        # Nur Gold und Identitaet, kein gelesener Teil: keine Aufnahme
        with self.con:
            eigen_bestand.uebernimm(self.con, self.konfig, {"bestand": {"Neu Ling": {"realm": "PvP", "gold": {"zeit": T, "k": 5}}}}, None, T, T)
        self.assertIsNone(self.con.execute("SELECT 1 FROM bestand_aufnahme WHERE charakter='Neu Ling-PvP'").fetchone())
        self.assertNotIn("Neu Ling-PvP", eigen_bestand.gesehene_teile(self.con))
        # ohne Bestand im Addon: nichts zu tun
        with self.con:
            self.assertIsNone(eigen_bestand.uebernimm(self.con, self.konfig, {"eintraege": {}}, None, T, T))

    def test_schluessel_ohne_realm(self):
        s = eigen_bestand.schluessel_fuer
        self.assertEqual(s(self.con, self.konfig, "Tom Eiche", "")[0], "Tom Eiche-PvP")             # bekannt
        self.assertEqual(s(self.con, self.konfig, "Tom Eiche", "Anders")[0], "Tom Eiche-Anders")     # Realm aus dem Spiel gilt
        self.assertEqual(s(self.con, self.konfig, "Neu Ling", None), ("Neu Ling-PvP", "Neu Ling", "PvP"))   # [markt] tsm_realm
        with self.con:
            charaktere.merke(self.con, "Tom Eiche", "Zwei", T, "syndicator")
        self.assertEqual(s(self.con, self.konfig, "Tom Eiche", "")[0], "Tom Eiche-PvP")             # nicht eindeutig: Einstellungen

    def test_abgleich(self):
        fremd = [dict(ort="tasche", platz="1:1", item_id=2589, item="i:2589", menge=25), dict(ort="tasche", platz="1:2", item_id=6948, item="i:6948", menge=1),
                 dict(ort="tasche", platz="1:3", item_id=999, item="i:999", menge=1), dict(ort="bank", platz="1:1", item_id=2592, item="i:2592", menge=10)]
        with self.con:
            syndicator.speichere_aufnahme(self.con, "syndicator", "Tom Eiche-PvP", fremd, None, T - 50, T)
        self.uebernimm()
        a = eigen_bestand.abgleich(self.con)
        r = a["Tom Eiche-PvP"]
        self.assertEqual((r["eigen_seit"], r["fremd_seit"]), (T, T - 50))
        t = r["orte"]["tasche"]
        self.assertEqual((t["gleich"], t["nur_eigen"], t["nur_fremd"], t["abweichend"], t["stimmt"]), (2, [(15211, 1)], [(999, 1)], [], False))
        self.assertTrue(r["orte"]["bank"]["stimmt"])
        self.assertEqual(r["orte"]["bank"]["eigen_zeit"], 1796098000)
        self.assertEqual(r["orte"]["post"]["nur_eigen"], [(2589, 7), (4306, 3)])
        self.assertEqual(r["gold_eigen"]["kupfer"], 1234567)
        self.assertIsNone(r["gold_fremd"])
        # Menge weicht ab
        self.uebernimm(db_aus(SV.replace('"0:2;2589;5;1;0", ', '')), mtime=T + 5, jetzt=T + 5)
        t = eigen_bestand.abgleich(self.con)["Tom Eiche-PvP"]["orte"]["tasche"]
        self.assertEqual(t["abweichend"], [(2589, 20, 25)])
        self.uebernimm(db_aus(SV.replace('"0:2;2589;5;1;0"', '"0:2;2589;6;1;0"')), mtime=T + 6, jetzt=T + 6)
        t = eigen_bestand.abgleich(self.con)["Tom Eiche-PvP"]["orte"]["tasche"]
        self.assertEqual(t["abweichend"], [(2589, 26, 25)])
        # nur eigene Daten: Bank gesehen (leer), leere Taschen gelten als nie gelesen
        l = eigen_bestand.abgleich(self.con)["Lager Dienst-PvP"]
        self.assertTrue(l["orte"]["bank"]["eigen_gesehen"])
        self.assertFalse(l["orte"]["tasche"]["eigen_gesehen"])
        self.assertIsNone(l["fremd_seit"])

    def test_neben_syndicator_nichts_doppelt(self):
        """Fremde Quelle bleibt Zusatz: eigene Aufnahmen aendern die Syndicator-Zahlen nicht, und ohne Syndicator traegt 'eigen' allein."""
        self.uebernimm()
        self.assertEqual(syndicator.bestand_summe(self.con), (0, 0))
        self.assertEqual(syndicator.bestand_summe(self.con, quelle="eigen", nur_handelbar=False), (5, 25 + 1 + 1 + 10 + 7 + 3))


class LuaBestandTest(unittest.TestCase):
    """Bestand.lua steht noch nicht in der TOC (traegt die Hauptsitzung ein); darum die Strukturpruefung von test_addon hier."""

    def test_aufbau(self):
        roh = LUA.read_text(encoding="utf8")
        kern = ohne_text(roh)
        woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
        zahl = {w: woerter.count(w) for w in set(woerter)}
        self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0))
        self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0))
        self.assertEqual(zahl.get("do", 0), zahl.get("for", 0) + zahl.get("while", 0))
        for auf, zu in ("()", "{}", "[]"):
            self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")
        self.assertNotRegex(kern, r"RegisterEvent|C_AuctionHouse\s*\.\s*(Query|Send|Post|Cancel|Place|Start|Confirm|Replicate)|TakeInbox|AutoLoot|PickupContainer|UseContainer|\bio\s*\.|\bos\s*\.")
        for name in re.findall(r"\b([A-Z][A-Za-z]+DB)\b", kern):
            self.assertEqual(name, "RobsHandelDB")
        self.assertIn("InCombatLockdown()", kern)
        # Python liest genau die Teile, die Lua schreibt
        for teil, _ in eigen_bestand.TEILE:
            self.assertIn("z.%s = {" % teil, roh)


if __name__ == "__main__":
    unittest.main()
