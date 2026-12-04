"""Eigene Buchhaltung aus Addon-Eintraegen (VT7c): Buchungen, kein Doppel mit TSM, allein ohne TSM, TSM kommt nachtraeglich, idempotent, Abgleich."""

import json
import re
import unittest
from pathlib import Path

from handel.sammler import eigen_buch as eb
from handel.sammler import tsm
from tests import hilfe
from tests.test_addon import ohne_text

T = 1796000000
STEIN = "Tom Eiche"
LUA = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel" / "Buch.lua"


class Basis(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("eigen_buch")
        self.nr = 0

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def eintrag(self, art, zeit, charakter=STEIN, **inhalt):
        self.nr += 1
        with self.con:
            self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit, generation) VALUES (?,?,?,?,?,?,?)",
                             (self.nr, art, zeit, charakter, json.dumps(inhalt), zeit, "g1"))

    def brief(self, art, zeit, tage=30, n=1, **inhalt):
        """Ein gelesener Brief: Ereigniszeit = zeit + (tage - 30) Tage."""
        self.eintrag(art, zeit, tage=tage, k="B|%s|%s" % (art, json.dumps(inhalt, sort_keys=True)), n=n, **inhalt)

    def tsm_zeile(self, art, item, menge, preis, zeit, source="Auction", player=STEIN, anderer="Kaeufer"):
        with self.con:
            eb.richte_ein(self.con)
            self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, doppel, quantity, bekannt_seit) "
                             "VALUES ('PvP',?,?,?,?,?,?,?,?,0,?,?)", (art, item, menge, preis, anderer, player, zeit, source, menge, zeit))

    def baue(self, jetzt=T + 10 ** 6):
        with self.con:
            return eb.baue(self.con, self.k, jetzt)

    def gemeinsam(self, sql, *werte):
        return [tuple(z) for z in self.con.execute(sql, werte)]


class Buchungen(Basis):
    def test_buchungen_aus_eintraegen(self):
        self.eintrag("haendler_verkauf", T, item=2589, menge=5, kupfer=13, gesamt=65)
        self.eintrag("haendler_kauf", T + 10, item=159, menge=20, kupfer=5, gesamt=100)
        self.eintrag("reparatur", T + 20, kupfer=2349)
        # Verkauf: Preis je Stueck nach Abzug der Provision, Zeit aus den Resttagen (wie TSM).
        self.brief("post_verkauf", T + 3600, tage=29.5, name="Truesilver Bar", item=6037, menge=6, gebot=10134, provision=506, einstell=1500, kaeufer="Hezzer")
        # Kauf: Abrechnung und Kaufereignis desselben Kaufs zaehlen einmal.
        self.eintrag("kauf_ok", T + 100, item=12800, menge=2, kupfer=24200)
        self.brief("post_kauf", T + 1000, tage=30 - 900 / 86400, name="Azerothian Diamond", item=12800, menge=2, gebot=24200, verkaeufer="Haendlerin")
        self.brief("post_abgelaufen", T + 5000, tage=29, item=12218, menge=20)
        # Abbruch: Klick (bestaetigt) und Brief desselben Abbruchs zaehlen einmal.
        self.eintrag("ah_abbruch", T + 200, id=77, item=5134, menge=3, preis=900)
        self.brief("post_abgebrochen", T + 260, tage=30, item=5134, menge=3)
        self.brief("post_geld", T + 7000, tage=30, von="Tom Eichenlaub", kupfer=50000)
        self.eintrag("post_versand", T + 300, an="Tom Eichenlaub", geld=10000, porto=30)
        self.eintrag("einstellung", T + 400, item=6037, menge=6, laufzeit=2, abgebucht=1500, goldVorher=99)
        self.eintrag("goldstand", T - 50, kupfer=1000000, anlass="login")
        self.eintrag("goldstand", T + 9000, kupfer=1200000, anlass="logout")
        self.eintrag("goldstand", T + 9500, kupfer=1200000, anlass="login")      # unveraendert: kein neuer Punkt
        b = self.baue()
        self.assertEqual(b["fehlend"], dict(item=0, betrag=0))
        buch = self.gemeinsam("SELECT art, source, item, stack_size, price, quantity, time, other_player FROM eigen_buchung ORDER BY time")
        self.assertEqual(buch, [
            ("verkauf", "Auction", "i:6037", 6, 1605, 6, T + 3600 - 43200, "Hezzer"),
            ("verkauf", "Vendor", "i:2589", 5, 13, 5, T, "Merchant"),
            ("kauf", "Vendor", "i:159", 20, 5, 20, T + 10, "Merchant"),
            ("kauf", "Auction", "i:12800", 2, 12100, 2, T + 100, "Haendlerin"),
        ])
        self.assertEqual(self.gemeinsam("SELECT art, item, quantity, time FROM eigen_auktion_ende ORDER BY time"),
                         [("abgelaufen", "i:12218", 20, T + 5000 - 86400), ("abgebrochen", "i:5134", 3, T + 200)])
        self.assertEqual(self.gemeinsam("SELECT art, typ, amount, other_player FROM eigen_geld ORDER BY time, typ"), [
            ("ausgabe", "Repair Bill", 2349, "Merchant"), ("ausgabe", "Money Transfer", 10000, "Tom Eichenlaub"), ("ausgabe", "Postage", 30, "Tom Eichenlaub"),
            ("ausgabe", "Auction Deposit", 1500, "Auction House"), ("einnahme", "Money Transfer", 50000, "Tom Eichenlaub")])
        self.assertEqual(self.gemeinsam("SELECT charakter, zeit, kupfer FROM gold_stand WHERE quelle='eigen' ORDER BY zeit"),
                         [("Tom Eiche-PvP", T - 50, 1000000), ("Tom Eiche-PvP", T + 9000, 1200000)])

    def test_brief_nur_einmal(self):
        """Derselbe Brief zweimal gelesen (gleiche Kennung und Nummer, kaum andere Zeit) zaehlt einmal; ein zweiter gleicher Brief (n=2) zaehlt."""
        self.brief("post_abgelaufen", T, tage=29, item=12218, menge=20)
        self.brief("post_abgelaufen", T + 900, tage=29 - 900 / 86400, item=12218, menge=20)
        self.brief("post_abgelaufen", T + 900, tage=29 - 900 / 86400, n=2, item=12218, menge=20)
        self.baue()
        self.assertEqual(self.con.execute("SELECT COUNT(*), SUM(quantity) FROM eigen_auktion_ende").fetchone()[:], (2, 40))

    def test_item_ueber_den_namen(self):
        """Ohne Item-ID hilft der Name, auch mit Zufallszusatz; die Menge steht notfalls im Betreff."""
        with self.con:
            self.con.execute("INSERT INTO item_schluessel (schluessel, nr) VALUES ('i:10363', 1)")
            self.con.execute("INSERT INTO item (item_nr, name, erste_sichtung, letzte_sichtung) VALUES (1, 'Engraved Wall', 0, 0)")
        self.brief("post_verkauf", T, name="Engraved Wall of the Whale", gebot=29000, provision=1450, betreff="Auction successful: Engraved Wall of the Whale")
        self.eintrag("rechnung", T - 86400 * 5, charakter="Tom Eiche", rolle="seller", name="Engraved Wall", gebot=1000, provision=50, einstell=1, tage=30,
                     ablauf=T - 86400 * 5 + 30 * 86400, betreff="Auction successful: Engraved Wall (2)")
        self.baue()
        self.assertEqual(self.gemeinsam("SELECT item, quantity, price FROM eigen_buchung ORDER BY time"), [("i:10363", 2, 475), ("i:10363", 1, 27550)])


class MitUndOhneTsm(Basis):
    def summe_verkauf(self):
        return self.con.execute("SELECT COALESCE(SUM(price*quantity),0), COUNT(*) FROM buchung WHERE realm='PvP' AND art='verkauf' AND source='Auction' "
                                "AND fehlt_seit IS NULL").fetchone()[:]

    def test_ohne_tsm_traegt_es_allein(self):
        self.brief("post_verkauf", T, item=6037, menge=6, gebot=10134, provision=506)
        self.brief("post_verkauf", T, item=6037, menge=6, gebot=10134, provision=506, n=2)          # ein zweiter gleicher Brief
        self.eintrag("reparatur", T + 20, kupfer=2349)
        self.eintrag("einstellung", T + 400, item=6037, menge=6, abgebucht=1500)
        self.brief("post_abgelaufen", T + 5000, item=12218, menge=20)
        b = self.baue()
        self.assertEqual(self.summe_verkauf(), (2 * 6 * 1605, 2))
        self.assertEqual(self.gemeinsam("SELECT quelle, doppel FROM buchung ORDER BY doppel"), [("eigen", -2), ("eigen", -1)])    # gleiche Zeile zweimal: doppel -1, -2
        self.assertEqual(self.gemeinsam("SELECT typ, amount, quelle FROM geldbewegung"), [("Repair Bill", 2349, "eigen")])          # die Einstellgebuehr fuehrt TSM nicht
        self.assertEqual(self.gemeinsam("SELECT art, quantity, quelle FROM auktion_ende"), [("abgelaufen", 20, "eigen")])
        self.assertEqual(b["buchung"][2], 2)

    def test_mit_tsm_kein_doppel(self):
        # TSM kennt den Verkauf; das Addon auch. In den gemeinsamen Tabellen steht er einmal, und zwar von TSM.
        self.tsm_zeile("verkauf", "i:6037", 6, 1605, T)
        self.brief("post_verkauf", T + 30, item=6037, menge=6, gebot=10134, provision=506)
        # Ein Haendlerverkauf vor der letzten TSM-Buchung: TSM ist zustaendig. Einer lange danach: TSM hat nichts mehr geliefert.
        self.eintrag("haendler_verkauf", T - 100, item=2589, menge=1, kupfer=13, gesamt=13)
        self.eintrag("haendler_verkauf", T + 5 * 86400, item=2589, menge=2, kupfer=13, gesamt=26)
        self.baue()
        self.assertEqual(self.summe_verkauf(), (6 * 1605, 1))
        self.assertEqual(self.gemeinsam("SELECT quelle, item, quantity FROM buchung ORDER BY time"),
                         [("tsm", "i:6037", 6), ("eigen", "i:2589", 2)])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM eigen_buchung").fetchone()[0], 3)       # die eigene Tabelle hat alles

    def test_tsm_kommt_nachtraeglich(self):
        self.brief("post_verkauf", T, item=6037, menge=6, gebot=10134, provision=506, kaeufer="Kaeufer")
        self.baue()
        self.assertEqual(self.summe_verkauf(), (6 * 1605, 1))
        # Jetzt liest der Sammler die TSM-Datei mit demselben Verkauf (gleicher Schluessel bis auf doppel): kein Zusammenstoss.
        with self.con:
            tsm._gleiche_ab(self.con, "buchung", "PvP", "verkauf", [(("i:6037", 6, 1605, "Kaeufer", STEIN, T, "Auction"), 0, 6)], T + 100)
        self.baue(T + 200)
        self.assertEqual(self.summe_verkauf(), (6 * 1605, 1))
        self.assertEqual(self.gemeinsam("SELECT quelle, doppel, fehlt_seit FROM buchung"), [("tsm", 0, None)])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM eigen_buchung").fetchone()[0], 1)

    def test_tsm_markiert_eigene_zeilen_nicht_dauerhaft(self):
        """tsm._gleiche_ab gleicht alle Zeilen eines realm ab und haelt eigene fuer verschwunden; der naechste Neuaufbau setzt sie zurueck."""
        self.brief("post_verkauf", T + 86400, item=6037, menge=6, gebot=10134, provision=506)
        self.tsm_zeile("verkauf", "i:1", 1, 100, T)
        self.baue()
        with self.con:
            tsm._gleiche_ab(self.con, "buchung", "PvP", "verkauf", [(("i:1", 1, 100, "Kaeufer", STEIN, T, "Auction"), 0, 1)], T + 100)
        self.baue(T + 200)
        self.assertEqual(self.gemeinsam("SELECT quelle, fehlt_seit FROM buchung ORDER BY time"), [("tsm", None), ("eigen", None)])

    def test_zweimal_aendert_nichts(self):
        self.brief("post_verkauf", T, item=6037, menge=6, gebot=10134, provision=506)
        self.eintrag("reparatur", T + 20, kupfer=2349)
        self.eintrag("goldstand", T, kupfer=5)
        self.eintrag("goldstand", T + 50, kupfer=7)
        self.baue()
        vorher = [self.gemeinsam("SELECT * FROM %s ORDER BY 1, 2, 3" % t) for t in ("buchung", "geldbewegung", "eigen_buchung", "eigen_geld", "gold_stand")]
        b = self.baue(T + 10 ** 7)
        nachher = [self.gemeinsam("SELECT * FROM %s ORDER BY 1, 2, 3" % t) for t in ("buchung", "geldbewegung", "eigen_buchung", "eigen_geld", "gold_stand")]
        self.assertEqual(vorher, nachher)
        self.assertEqual((b["eigen_buchung"][:2], b["buchung"][:2], b["gold"]), ((0, 0), (0, 0), 0))

    def test_name_ohne_nachnamen_zaehlt_nicht_mit(self):
        self.tsm_zeile("verkauf", "i:1", 1, 100, T, player="Tom Eiche")
        self.brief("post_verkauf", T + 86400, item=6037, menge=6, gebot=10134, provision=506)
        self.eintrag("haendler_verkauf", T + 86400, charakter="Tom", item=2589, menge=1, kupfer=13, gesamt=13)
        b = self.baue()
        self.assertEqual(b["unklar"], ["Tom"])
        self.assertEqual(self.gemeinsam("SELECT player FROM buchung WHERE quelle='eigen'"), [(STEIN,)])

    def test_uebernimm(self):
        with self.con:
            self.assertIsNone(eb.uebernimm(self.con, self.k, {}, None, 0, T))
        self.eintrag("reparatur", T, kupfer=10)
        with self.con:
            text = eb.uebernimm(self.con, self.k, {}, None, 0, T)
        self.assertIn("1 Geldbewegungen", text)


class Abgleich(Basis):
    def test_abgleich(self):
        self.eintrag("goldstand", T - 1000, kupfer=5)                                   # Buch.lua laeuft ab hier
        # Treffer: TSM fasst zwei Verkaeufe binnen fuenf Minuten zu einer Zeile zusammen.
        self.tsm_zeile("verkauf", "i:6037", 12, 1605, T)
        self.brief("post_verkauf", T + 10, item=6037, menge=6, gebot=10134, provision=506)
        self.brief("post_verkauf", T + 200, item=6037, menge=6, gebot=10134, provision=506, n=2)
        # Treffer bei Abweichung von Sekunden und Rundung, Item mit Variante bei TSM.
        self.tsm_zeile("verkauf", "i:10363::r1", 1, 27550, T + 1000)
        self.brief("post_verkauf", T + 1040, item=10363, menge=1, gebot=29000, provision=1451)
        # Nur TSM und nur eigen.
        self.tsm_zeile("verkauf", "i:999", 1, 500, T + 2000)
        self.brief("post_verkauf", T + 3000, item=888, menge=1, gebot=700, provision=35)
        # Haendler und Reparatur
        self.tsm_zeile("verkauf", "i:2589", 5, 13, T + 4000, source="Vendor", anderer="Merchant")
        self.eintrag("haendler_verkauf", T + 4001, item=2589, menge=5, kupfer=13, gesamt=65)
        with self.con:
            self.con.execute("INSERT INTO geldbewegung (realm, art, typ, other_player, player, time, doppel, amount, bekannt_seit) "
                             "VALUES ('PvP','ausgabe','Repair Bill','Merchant',?,?,0,2349,0)", (STEIN, T + 5000))
        self.eintrag("reparatur", T + 5002, kupfer=2349)
        self.baue()
        a = eb.abgleich(self.con)
        self.assertEqual(a["zeitraum"][STEIN], dict(von=T - 1000, bis=T + 5000))
        je = {(z["art"], z["quelle"]): z for z in a["arten"]}
        v = je[("verkauf", "Auction")]
        self.assertEqual((v["treffer"], v["nur_eigen"], v["nur_tsm"], v["tsm"]["anzahl"], v["eigen"]["anzahl"]), (2, 1, 1, 3, 4))
        self.assertEqual(v["beispiele_nur_tsm"][0]["item"], "i:999")
        self.assertEqual(v["beispiele_nur_eigen"][0]["item"], "i:888")
        self.assertEqual((je[("verkauf", "Vendor")]["treffer"], je[("ausgabe", "Repair Bill")]["treffer"]), (1, 1))
        self.assertEqual((a["gesamt"]["treffer"], a["gesamt"]["nur_tsm"], a["gesamt"]["nur_eigen"], a["gesamt"]["tsm"]), (4, 1, 1, 5))
        self.assertNotIn(("ausgabe", "Auction Deposit"), je)

    def test_ohne_tsm_kein_zeitraum(self):
        self.eintrag("reparatur", T, kupfer=10)
        self.baue()
        a = eb.abgleich(self.con)
        self.assertEqual((a["zeitraum"], a["arten"], a["gesamt"]["anteil"]), ({}, [], None))


class LuaAufbau(unittest.TestCase):
    """Buch.lua steht erst nach dem Verdrahten in der TOC; bis dahin pruefen dieselben Regeln wie in test_addon hier."""

    def test_bloecke_und_verbote(self):
        kern = ohne_text(LUA.read_text(encoding="utf8"))
        woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
        zahl = {w: woerter.count(w) for w in set(woerter)}
        self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0))
        self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0))
        self.assertEqual(zahl.get("do", 0), zahl.get("for", 0) + zahl.get("while", 0))
        for auf, zu in ("()", "{}", "[]"):
            self.assertEqual(kern.count(auf), kern.count(zu), auf)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")
        self.assertNotRegex(kern, r"\b(SendMail|TakeInboxMoney|TakeInboxItem|AutoLootMailItem|UseContainerItem|BuyMerchantItem|BuybackItem|RepairAllItems)\s*\(")
        self.assertNotRegex(kern, r"C_AuctionHouse\s*\.\s*(PostItem|PostCommodity|CancelAuction|PlaceBid)\s*\(")
        for name in re.findall(r"\b([A-Z][A-Za-z]+DB)\b", kern):
            self.assertEqual(name, "RobsHandelDB")
        text = LUA.read_text(encoding="utf8")
        for art in ("haendler_verkauf", "haendler_kauf", "reparatur", "post_verkauf", "post_kauf", "post_abgelaufen", "post_abgebrochen", "post_geld",
                    "post_versand", "ah_abbruch", "goldstand"):
            self.assertIn('"%s"' % art, text)                       # jede Art, die das Addon schreibt, liest das Programm
            self.assertIn(art, eb.ARTEN)


if __name__ == "__main__":
    unittest.main()
