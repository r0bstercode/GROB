"""Gemeinsame Empfehlungen (Plan 12, Cockpit, C1): Konfliktregeln, Toepfe, Kaufzeile ohne Grenze, kaputte Quelle, Kennung, Ausgang, Seite."""

import re
import time
import unittest
from unittest import mock

from handel import konfig as konfigm
from handel.auswertung import empfehlungen as em
from handel.auswertung import vorratskauf
from handel.fenster import handelnseiten
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_vorratskauf import KATALOG

T = hilfe.DL_2 + 300            # 29.11.2026, 06:26 Ortszeit
G = 10000


def kauf(item, rang=em.FRIST, zweck="versorgung", topf="versorgung", menge=10, grenze=100, einsatz=None, name=None, **kw):
    return em.neu("kaufen", item, name or item, T, "versorgung", zweck, "kaufen", rang=rang, topf=topf, menge=menge, grenze=grenze,
                  einsatz=einsatz if einsatz is not None else (menge * grenze if grenze else None), **kw)


def handel(item, einsatz, rang=em.HANDEL, menge=10, grenze=None, **kw):
    return em.neu("pruefen", item, item, T, "pruefliste", "handel", "Chance", rang=rang, topf="handel", menge=menge,
                  grenze=grenze if grenze is not None else einsatz // menge, einsatz=einsatz, **kw)


def behalten(item, menge, bestand):
    return em.neu("behalten", item, item, T, "versorgung", "versorgung", "behalten", rang=em.REST + 40, menge=menge, zielbestand=menge, bestand=bestand)


class Regeln(unittest.TestCase):
    def setUp(self):
        self.k = hilfe.konfig()

    def ordne(self, roh, budget=None):
        return em.ordne(roh, self.k, T, budget)

    def test_format_hat_genau_die_felder(self):
        liste, _, _ = self.ordne([kauf("i:1"), em.neu("haendler", "i:2", "B", T, "lager", "lager", "x", rang=em.VERKAUF)])
        for r in liste:
            self.assertEqual(set(r), set(em.FELDER))
        self.assertEqual([r["rang"] for r in liste], [1, 2])
        self.assertEqual(liste[0]["kennung"], "kaufen|i:1|%s" % em._tag(T))

    def test_regel1_mindestbestand_vor_verkauf(self):
        roh = [behalten("i:1", 10, 15),
               em.neu("einstellen", "i:1", "A", T, "besuch", "lager", "einstellen", rang=em.VERKAUF, menge=8, bestand=15),
               behalten("i:2", 10, 10),
               em.neu("haendler", "i:2", "B", T, "lager", "lager", "Händler", rang=em.VERKAUF, menge=4, bestand=10),
               em.neu("einstellen", "i:3", "C", T, "besuch", "lager", "einstellen", rang=em.VERKAUF, menge=8, bestand=8)]
        h = em.neu("herstellen", "i:9", "Produkt", T, "lager", "lager", "herstellen", rang=em.HERSTELLEN, menge=1)
        h["_zutaten"] = [("i:2", 3)]
        liste, weg, _ = self.ordne(roh + [h])
        je = {(r["aktion"], r["item"]): r for r in liste}
        self.assertEqual(je[("einstellen", "i:1")]["menge"], 5)                     # 15 - 10 reserviert
        self.assertTrue(any("gekürzt" in w for w in je[("einstellen", "i:1")]["warum"]))
        self.assertEqual(je[("einstellen", "i:3")]["menge"], 8)                     # nichts reserviert
        self.assertNotIn(("haendler", "i:2"), je)
        self.assertNotIn(("herstellen", "i:9"), je)
        self.assertEqual(sorted(r["kennung"].split("|")[0] for r in weg), ["haendler", "herstellen"])
        self.assertTrue(all("Mindestbestand" in r["verdraengt_durch"] for r in weg))

    def test_regel2_eine_kaufzeile_je_item(self):
        a = kauf("i:5", rang=em.FRIST, menge=15, zielbestand=20, bestand=5, grenze=100)
        b = kauf("i:5", rang=em.AUFFUELLEN, menge=25, zielbestand=30, bestand=5, grenze=90, kennung="kaufen|i:5|x")
        c = handel("i:5", 2000, menge=10, grenze=200)
        liste, weg, toepfe = self.ordne([c, b, a])
        kaeufe = [r for r in liste if r["item"] == "i:5"]
        self.assertEqual(len(kaeufe), 1)
        r = kaeufe[0]
        self.assertEqual((r["kennung"], r["zweck"], r["grenze"]), (a["kennung"], "versorgung", 100))   # hoechster Rang gewinnt
        self.assertEqual((r["zielbestand"], r["menge"]), (30, 25))                                     # bis zum groesseren Ziel
        self.assertLessEqual(r["einsatz"], r["menge"] * r["grenze"])
        self.assertEqual(len(weg), 2)
        self.assertTrue(all("Eine Kaufzeile je Item" in x["verdraengt_durch"] for x in weg))
        self.assertEqual(toepfe["handel"]["einsatz"], 0)
        self.assertEqual(toepfe["versorgung"]["einsatz"], r["einsatz"])

    def test_regel3_topf_handel_gedeckelt_versorgung_nicht(self):
        roh = [handel("i:%d" % i, 2 * G, rang=em.HANDEL + i) for i in range(1, 4)] + [kauf("i:9", menge=100, grenze=G)]
        liste, weg, toepfe = self.ordne(roh, budget=5 * G)
        self.assertEqual(sorted(r["item"] for r in liste if r["topf"] == "handel"), ["i:1", "i:2"])
        self.assertEqual([r["item"] for r in weg], ["i:3"])
        self.assertIn("Topf Handel voll", weg[0]["verdraengt_durch"])
        self.assertEqual(toepfe["handel"], dict(einsatz=4 * G, grenze=5 * G))
        self.assertEqual(toepfe["versorgung"]["einsatz"], 100 * G)                  # ueber dem Handelsbudget, keine Obergrenze

    def test_topf_handel_ohne_deckel(self):
        # S20/S21: kein 300-g-Deckel mehr; auch ein alter budget_kupfer in den Einstellungen deckelt nichts
        self.k.werte["investition"] = dict(self.k.werte["investition"], budget_kupfer=G)
        roh = [handel("i:%d" % i, 2 * G, rang=em.HANDEL + i) for i in range(1, 4)]
        liste, weg, toepfe = self.ordne(roh)
        self.assertIsNone(toepfe["handel"]["grenze"])
        self.assertEqual(sorted(r["item"] for r in liste), ["i:1", "i:2", "i:3"])
        self.assertFalse(weg)
        self.assertEqual(toepfe["handel"]["einsatz"], 6 * G)

    def test_saetze_nennen_die_eiserne_reserve(self):
        b = dict(fehlt=G, verplant=5 * G, verfuegbar=4 * G, gold=9 * G, reserve=5 * G, bezahlbar=["a"], zeilen_ueber=["b"], toepfe={},
                 zurueckgestellt=[dict(kennung="kaufen|i:1|D", fehlt=G)])
        s = em._budget_saetze(b)
        self.assertIn("eiserne Reserve 5g 00s", s[0])
        self.assertNotIn("freie Reserve", s[0])
        r = kauf("i:1")
        r["kennung"] = "kaufen|i:1|D"
        em._gold_markieren([r], b)
        self.assertFalse(r["bezahlbar"])
        self.assertTrue(r["warum"][-1].startswith("Kauf würde eiserne Reserve anbrechen"))
        self.assertIn("Gold nach der eisernen Reserve (4g 00s)", r["warum"][-1])

    def test_kauf_ohne_grenze_wird_pruefen(self):
        ohne = kauf("i:7", grenze=None, einsatz=None)
        ohne["einsatz"] = None
        liste, weg, toepfe = self.ordne([ohne])
        r = liste[0]
        self.assertEqual((r["aktion"], r["topf"]), ("pruefen", None))
        self.assertTrue(r["kennung"].startswith("pruefen|i:7|"))
        self.assertEqual(toepfe["versorgung"]["einsatz"], 0)
        self.assertFalse([x for x in liste if x["aktion"] == "kaufen"])

    def test_regel4_keine_doppelte_kennung(self):
        a = em.neu("pruefen", "i:4", "D", T, "lager", "lager", "nachsehen", rang=em.REST)
        b = em.neu("pruefen", "i:4", "D", T, "investition", "handel", "Verkaufspreis", rang=em.REST + 10)
        liste, weg, _ = self.ordne([b, a])
        self.assertEqual([r["quelle"] for r in liste], ["lager"])
        self.assertIn("Doppelt", weg[0]["verdraengt_durch"])

    def test_rangfolge_der_stufen(self):
        roh = [em.neu("behalten", "i:1", "a", T, "lager", "lager", "x", rang=em.REST + 50),
               handel("i:2", G),
               em.neu("herstellen", "i:3", "c", T, "lager", "lager", "x", rang=em.HERSTELLEN),
               kauf("i:4", rang=em.AUFFUELLEN),
               em.neu("einstellen", "i:5", "e", T, "besuch", "lager", "x", rang=em.VERKAUF),
               kauf("i:6", rang=em.FRIST)]
        liste, _, _ = self.ordne(roh)
        self.assertEqual([r["item"] for r in liste], ["i:6", "i:5", "i:4", "i:3", "i:2", "i:1"])

    def test_nichts_zu_tun(self):
        liste, weg, toepfe = self.ordne([])
        self.assertEqual((liste, weg), ([], []))
        self.assertEqual(toepfe["versorgung"]["einsatz"], 0)

    def zeile(self, item, wert, zustand=None, rang=em.VERKAUF):
        r = em.neu("einstellen", item, item, T, "besuch", "lager", "x", rang=rang, datenstand=zustand,
                   datenstand_grund="Verkaufszahl geschätzt" if zustand == "eingeschraenkt" else None)
        r["_wert"] = wert
        return r

    def test_datenstand_eingeschraenkt_rueckt_nicht_ueber_gleichwertige_volle(self):
        roh = [self.zeile("i:1", 1000, "eingeschraenkt"), self.zeile("i:2", 950, "voll"), self.zeile("i:3", 500, "voll"),
               self.zeile("i:4", 5000, "eingeschraenkt"), self.zeile("i:5", 960, "voll", rang=em.HANDEL)]
        liste, _, _ = self.ordne(roh)
        self.assertEqual([r["item"] for r in liste], ["i:4", "i:2", "i:1", "i:3", "i:5"])   # deutlich bessere bleibt vorn, nur innerhalb der Stufe
        self.assertEqual([r["datenstand"] for r in liste[:3]], ["eingeschraenkt", "voll", "eingeschraenkt"])
        self.assertEqual(liste[2]["datenstand_grund"], "Verkaufszahl geschätzt")

    def test_datenstand_alle_voll_oder_ohne_angabe_reihenfolge_wie_vorher(self):
        roh = [self.zeile("i:%d" % i, w, z) for i, (w, z) in enumerate([(100, "voll"), (100, None), (300, "voll"), (0, None), (100, "voll")])]
        liste, _, _ = self.ordne(roh)
        vorher = sorted(roh, key=lambda r: (r["rang"], -r["_wert"], r["kennung"]))
        self.assertEqual([r["item"] for r in liste], [r["item"] for r in vorher])

    def test_datenstand_aus_den_marktwerten(self):
        from handel.auswertung import marktquelle as mq

        class Markt:
            def viele(self, items, als="werte"):
                self.gefragt = list(items)
                gut = {g: mq.Wert(1, "tsm", "gemessen", T) for g in ("min", "N", "vpt", "vq")}
                return {s: dict(gut, vpt=mq.Wert(1, "oeffentlich", "geschaetzt", T, "Verkaufszahl geschätzt")) if s == "i:2" else gut for s in items}
        mk = Markt()
        roh = [em.neu("einstellen", "i:1", "a", T, "besuch", "lager", "x"), em.neu("einstellen", "i:2", "b", T, "besuch", "lager", "x"),
               kauf("i:2"), behalten("i:3", 5, 5), em.neu("kaufen", "i:4", "d", T, "engine", "handel", "x", datenstand="noch_nicht", datenstand_grund="g")]
        em._datenstand(None, self.k, roh, T, mk)
        self.assertEqual([(r["datenstand"], r["datenstand_grund"]) for r in roh],
                         [("voll", None), ("eingeschraenkt", "Verkaufszahl geschätzt"), ("voll", None), ("voll", None), ("noch_nicht", "g")])
        self.assertEqual(mk.gefragt, ["i:1", "i:2"])                     # eine Massenabfrage; Behalten der Versorgung braucht keine Marktwerte


class MitDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("empfehlungen")
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        self.k.werte["versorgung"] = dict(konfigm.STANDARD["versorgung"], frist="")
        hilfe.einlesen(self.con, self.k, T)
        (self.ordner / "versorgung.toml").write_text(KATALOG, encoding="utf8")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_liste_gegen_frische_datenbank(self):
        d = em.liste(self.con, self.k, T)
        self.assertEqual(set(d), {"fehler", "empfehlungen", "verdraengt", "toepfe", "erzeugt", "budget"})          # budget seit P2 (listen.budget)
        liste = d["empfehlungen"]
        self.assertTrue(liste)
        self.assertEqual([r["rang"] for r in liste], list(range(1, len(liste) + 1)))
        for r in liste:
            self.assertEqual(set(r), set(em.FELDER))
            self.assertIn(r["aktion"], em.AKTIONEN)
            self.assertIn(r["zweck"], em.ZWECKE)
            self.assertIn(r["quelle"], em.QUELLEN)
            self.assertEqual(r["ausgang"], "offen")
            self.assertEqual(r["datenstand"], "voll", r["kennung"])                  # frische Preisdatei: alles gemessen
            if r["aktion"] == "kaufen":
                self.assertIsNotNone(r["grenze"])
                self.assertIsNotNone(r["einsatz"])
        self.assertEqual(len({r["kennung"] for r in liste}), len(liste))
        quellen = {r["quelle"] for r in liste}
        self.assertTrue({"versorgung", "besuch"} <= quellen, quellen)
        # Greater Stoneshield: 7 im Lager, Mindestbestand 10 -> alle 7 bleiben liegen, keine Verkaufszeile
        stein = [r for r in liste if r["item"] == "i:13455"]
        self.assertIn("behalten", [r["aktion"] for r in stein])
        self.assertFalse([r for r in stein if r["aktion"] in ("einstellen", "haendler")])
        self.assertTrue(any("Marktdaten" in f for f in d["fehler"]))           # ohne oeffentliche Marktdaten

    def test_kennung_bleibt_am_selben_tag(self):
        a = [r["kennung"] for r in em.liste(self.con, self.k, T)["empfehlungen"]]
        b = [r["kennung"] for r in em.liste(self.con, self.k, T + 600)["empfehlungen"]]
        self.assertEqual(a, b)

    def test_kaputte_quelle_leert_die_liste_nicht(self):
        with mock.patch.object(vorratskauf, "zettel", side_effect=RuntimeError("kaputt")):
            d = em.liste(self.con, self.k, T)
        self.assertTrue(any(f.startswith("Einkaufszettel") and "kaputt" in f for f in d["fehler"]))
        self.assertFalse([r for r in d["empfehlungen"] if r["quelle"] == "versorgung"])
        self.assertTrue([r for r in d["empfehlungen"] if r["quelle"] == "besuch"])
        from handel.auswertung import lager
        with mock.patch.object(lager, "lagerliste", side_effect=ValueError("weg")):
            d = em.liste(self.con, self.k, T)
        self.assertTrue(any(f.startswith("Lager") for f in d["fehler"]))
        self.assertTrue([r for r in d["empfehlungen"] if r["quelle"] == "versorgung"])

    def buchung(self, art, item, menge, zeit, quelle="Auction"):
        with self.con:
            self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                             "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (self.k["markt"]["tsm_realm"], art, item, 1, 100, "X", "Rob", zeit, quelle, menge, zeit))

    def test_ausgang_aus_den_fakten(self):
        heute = em._tagesanfang(em._tag(T))
        r = em.neu("kaufen", "i:777", "Test", T, "versorgung", "versorgung", "kaufen", menge=10, zielbestand=10, bestand=0, grenze=100, einsatz=1000, topf="versorgung")
        self.assertEqual(em.ausgang(self.con, self.k, T, r), "offen")
        self.assertEqual(em.ausgang(self.con, self.k, r["gueltig_bis"] + 1, r), "verfallen")
        self.buchung("kauf", "i:777", 4, heute + 60)
        self.buchung("kauf", "i:777", 1, heute - 3600)                             # vom Vortag: zaehlt nicht
        self.assertEqual(em.ausgang(self.con, self.k, T, r), "teilweise")
        self.buchung("kauf", "i:777", 6, heute + 120)
        self.assertEqual(em.ausgang(self.con, self.k, T, r), "erledigt")
        h = em.neu("haendler", "i:778", "Test", T, "lager", "lager", "Händler", menge=5)
        self.buchung("verkauf", "i:778", 5, heute + 60, "Vendor")
        self.assertEqual(em.ausgang(self.con, self.k, T, h), "erledigt")
        e = em.neu("einstellen", "i:779", "Test", T, "besuch", "lager", "einstellen", menge=5, charakter="Rob")
        self.buchung("verkauf", "i:779", 2, heute + 60)
        self.assertEqual(em.ausgang(self.con, self.k, T, e), "teilweise")
        p = em.neu("herstellen", "i:780", "Test", T, "lager", "lager", "herstellen", menge=4)
        with self.con:
            self.con.execute("INSERT INTO charge (zauber, produkt, rezept, zeit, anzahl, stueck, entscheidung, storniert, angelegt) VALUES (1,'i:780','R',?,4,4,'{}',0,?)",
                             (heute + 60, heute + 60))
        self.assertEqual(em.ausgang(self.con, self.k, T, p), "erledigt")
        self.assertEqual(em.ausgang(self.con, self.k, T, dict(r, ausgang="abgelehnt")), "abgelehnt")

    def test_seite_mit_handdaten_und_leer(self):
        liste, weg, toepfe = em.ordne([kauf("i:1", name="Flask <Titan>"), handel("i:2", 2 * G), handel("i:3", 9 * G)], self.k, T, budget=5 * G)
        # seit D-1 auf der Arbeitsansicht Handeln (die alte Seite /empfehlungen leitet dorthin)
        html = handelnseiten.seite_handeln(self.con, self.k, T, None, "", {}, daten=(dict(fehler=["Quelle X ausgefallen"], empfehlungen=liste, verdraengt=weg,
                                                                                         toepfe=toepfe, erzeugt=T), {}))
        self.assertIn("Flask &lt;Titan&gt;", html)
        self.assertIn("Kaufen", html)
        # Die Pruefzeilen (Handelskaeufe) heissen in der Aktionsspalte "Nachsehen" (handelnseiten). Frueher stand hier "Am AH
        # nachsehen": das fand der Test nur in der Symbolliste des Skripts (var SY), nicht an der sichtbaren Stelle. Darum ohne Skript
        # und genau in der Aktionszelle vor dem Item.
        sichtbar = re.sub(r"(?s)<script.*?</script>", "", html)
        zellen = [z.strip() for z in re.sub(r"<[^>]+>", "|", sichtbar).split("|") if z.strip()]
        for item in ("i:2", "i:3"):
            with self.subTest(item):
                stelle = zellen.index(item)
                self.assertIn("Nachsehen", zellen[stelle - 3:stelle], zellen[stelle - 4:stelle + 1])
        self.assertNotIn("Am AH nachsehen", sichtbar)
        self.assertIn("Verdrängt", html)
        self.assertIn("Topf Handel voll", html)
        self.assertIn("Quelle X ausgefallen", html)
        self.assertNotIn("<form", html)
        self.assertNotIn("<button", html)
        leer = handelnseiten.seite_handeln(self.con, self.k, T, None, "", {}, daten=(dict(fehler=[], empfehlungen=[], verdraengt=[], toepfe={}, erzeugt=T), {}))
        self.assertIn("Nichts zu tun", leer)
        echt = handelnseiten.seite_handeln(self.con, self.k, T)
        self.assertIn("<title>Handeln</title>", echt)


if __name__ == "__main__":
    unittest.main()
