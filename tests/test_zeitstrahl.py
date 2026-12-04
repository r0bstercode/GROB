"""Zeitstrahl (S12): Linien je Tag, Marken mit Schwellen aus dem eigenen Verlauf, Buendeln, die Seite /zeitstrahl."""

import datetime
import re
import time
import unittest
from unittest import mock

from handel.auswertung import lagerwert, zeitstrahl as zs
from handel.fenster import seiten, server, zeitstrahlseiten as zsp
from tests import hilfe

G = 10000
HEUTE = datetime.date(2026, 12, 3)
JETZT = int(time.mktime(HEUTE.timetuple())) + 15 * 3600       # 03.12. 15:00 Ortszeit


def t(tag, stunde=12):
    """Zeitpunkt an einem Tag ('2026-12-01') zur Stunde, Ortszeit."""
    return int(time.mktime(datetime.date.fromisoformat(tag).timetuple())) + stunde * 3600


def runde(art, tag, charakter="Tom Eiche", wert=0, muenzen=0, realisiert=0, zone="Winterspring", items=(), dauer=1800, offen=False):
    return dict(art=art, beginn=t(tag), charakter=charakter, wert=wert, muenzen=muenzen, realisiert=realisiert, zone=zone, items=list(items),
                dauer_s=dauer, offen=offen, stueck=10)


def fund(item, menge, kupfer, herkunft="loot", tag=None, textur=None):
    return dict(item=item, name="Item %s" % item, menge=menge, kupfer=kupfer, herkunft=herkunft, erste=t(tag) if tag else None, textur=textur,
                qualitaet=3, realisiert=0, verkauft_stueck=0)


class Rein(unittest.TestCase):
    def test_schwelle(self):
        self.assertEqual(zs.schwelle([], 0.75, 5), 5)
        self.assertEqual(zs.schwelle([100, 200, 300], 0.75, 5), 5)              # unter MIN_WERTE: nur der Mindestwert
        self.assertEqual(zs.schwelle([10, 20, 30, 40, 50], 0.75, 5), 40)         # Quantil linear
        self.assertEqual(zs.schwelle([1, 2, 3, 4, 5], 0.75, 50), 50)             # Mindestwert gewinnt
        self.assertEqual(zs.schwelle([None, 0, 10, 20, 30, 40], 0.5, 1), 25)     # None und 0 zaehlen nicht

    def test_charakter_karte(self):
        k = zs.charakter_karte({"Tom Eiche-PvP", "Tom Eichenlaub-PvP", "Zwilling-A", "Zwilling-B"})
        self.assertEqual(k["Tom Eiche"], "Tom Eiche-PvP")
        self.assertNotIn("Zwilling", k)                                         # mehrdeutig
        self.assertEqual(zs.name_von("Tom Eiche-PvP"), "Tom Eiche")

    def test_sammeltag_ueber_viertel_und_schnitt(self):
        tage = ["2026-11-2%d" % i for i in range(1, 9)]
        werte = [5, 6, 7, 8, 9, 10, 40, 12]
        runden = [runde("bergbau", d, wert=w * G) for d, w in zip(tage, werte)]
        runden.append(runde("bergbau", "2026-11-28", wert=99 * G, offen=True))  # laufend: zaehlt nicht
        m = zs.sammel_marken(runden, {"Tom Eiche": "Tom Eiche-PvP"})
        self.assertEqual([x["tag"] for x in m], ["2026-11-27"])
        x = m[0]
        self.assertEqual((x["art"], x["charakter"], x["symbol"], x["runde_art"], x["geschaetzt"]), ("sammeln", "Tom Eiche-PvP", "taetigkeit_bergbau", "bergbau", 40 * G))
        self.assertIn("Erz", x["titel"])
        self.assertTrue(any("geschätzt" in z for z in x["zeilen"]) and any("ausgezahlt" in z for z in x["zeilen"]))

    def test_sammeltag_wenige_tage_nur_ueber_schnitt_und_mindestwert(self):
        m = zs.sammel_marken([runde("angeln", "2026-11-26", wert=14 * G), runde("angeln", "2026-12-03", wert=52 * G)])
        self.assertEqual([x["tag"] for x in m], ["2026-12-03"])                 # 14 g liegt unter dem Schnitt von 33 g
        self.assertEqual(zs.sammel_marken([runde("angeln", "2026-11-26", wert=9 * G)]), [])   # unter 10 g

    def test_dungeon_je_instanz_mit_laeufen(self):
        daten = dict(instanzen={"scholomance": dict(kennung="scholomance", name="Scholomance", art="Dungeon", zone="Scholomance"),
                                "onyxia": dict(kennung="onyxia", name="Onyxia's Lair", art="Raid", zone="Onyxia's Lair")})
        runden = [runde("dungeon", "2026-12-02", zone="Scholomance", wert=10 * G), runde("dungeon", "2026-12-02", zone="Scholomance", wert=5 * G),
                  runde("dungeon", "2026-12-02", zone="Onyxia's Lair"), runde("dungeon", "2026-12-02", zone="Krol'dok Stronghold")]
        m = {x["titel"]: x for x in zs.dungeon_marken(runden, daten)}
        self.assertEqual(m["Scholomance ×2"]["symbol"], "instanz_scholomance")
        self.assertEqual(m["Scholomance ×2"]["geschaetzt"], 15 * G)
        self.assertEqual(m["Onyxia's Lair"]["symbol"], "instanz_onyxia")
        self.assertEqual(m["Krol'dok Stronghold"]["symbol"], "instanz_dungeon")    # unbekannte Instanz: allgemeines Bild

    def test_drop_nach_stueckwert(self):
        items = [fund("i:1", 40, 40 * G), fund("i:2", 1, 32 * G, textur=134334), fund("i:3", 2, 3 * G), fund("i:4", 1, 50 * G, herkunft="erhalten")]
        m = zs.drop_marken([runde("dungeon", "2026-12-01", items=items)])
        self.assertEqual([x["titel"] for x in m], ["Item i:2"])                  # 40 Erz zu 1 g sind kein Drop, Erhaltenes auch nicht
        self.assertEqual((m[0]["bild"], m[0]["wert"], m[0]["geschaetzt"]), (134334, 32 * G, 32 * G))
        self.assertEqual((m[0]["item"], m[0]["item_name"], m[0]["stueck"], m[0]["titel_en"]), (2, "Item i:2", 1, "Item i:2"))

    def test_item_felder_und_englische_titel(self):
        """Jede Marke, die ein Item betrifft, hat Itemnummer, Itemname und Menge in eigenen Feldern; titel bleibt deutsch (Seite),
        titel_en ist derselbe Titel englisch (Export in der Spielsprache)."""
        m = zs.drop_marken([runde("dungeon", "2026-12-01", items=[fund("i:12811::1", 3, 90 * G)])])[0]
        self.assertEqual((m["item"], m["item_name"], m["stueck"], m["titel"], m["titel_en"]), (12811, "Item i:12811::1", 3, "Item i:12811::1 ×3",
                                                                                          "Item i:12811::1 ×3"))
        s = zs.sammel_marken([runde("angeln", "2026-12-03", wert=52 * G)])[0]
        self.assertEqual((s["titel"], s["titel_en"], s["item"], s["item_name"]), ("Fisch: viel gesammelt", "Fish: big haul", None, None))
        d = zs.dungeon_marken([runde("dungeon", "2026-12-02", zone="Scholomance")] * 2)[0]
        self.assertEqual((d["titel"], d["titel_en"], d["item"]), ("Scholomance ×2", "Scholomance ×2", None))
        self.assertEqual(zs._nummer("i:7080"), 7080)
        self.assertEqual(zs._nummer("x"), None)
        self.assertEqual(zs._nummer(None), None)

    def test_je_tag_buendelt(self):
        def mk(art, n):
            return [dict(art=art, tag="2026-12-02", zeit=i, titel=str(i), name="", zeilen=[], wert=i) for i in range(n)]
        d = zs.je_tag(mk("kauf", 17) + mk("dungeon", 2) + mk("drop", 1), 30)["2026-12-02"]
        self.assertEqual([len(g) for g in d["gruppen"]], [2, 1, 17])            # je Art eine Gruppe, Reihenfolge wie ARTEN
        self.assertFalse(d["gebuendelt"])
        d = zs.je_tag(mk("kauf", 1) + mk("dungeon", 1) + mk("drop", 1) + mk("rezept", 1), 30)["2026-12-02"]
        self.assertTrue(d["gebuendelt"])                                        # mehr als BUENDEL_MAX Gruppen: ein Buendel
        d = zs.je_tag(mk("kauf", 1) + mk("dungeon", 1), 90)["2026-12-02"]
        self.assertEqual(len(d["gruppen"]), 1)                                  # langer Zeitraum
        d = zs.je_tag(mk("kauf", 1), 90)["2026-12-02"]
        self.assertFalse(d["gebuendelt"])


class MitDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("zeitstrahl")
        self.addCleanup(hilfe.raeume_auf, self.con, self.ordner)
        hilfe.feste_uhr(self, JETZT)
        c = self.con
        with c:
            c.execute("INSERT INTO charakter (schluessel, name, realm, bekannt_seit, geaendert) VALUES ('Tom Eiche-PvP', 'Tom Eiche', 'PvP', 0, 0)")
            for ch, tag, k in (("Tom Eiche-PvP", "2026-11-30", 100 * G), ("Tom Eiche-PvP", "2026-12-02", 150 * G), ("Tom Eiche-PvP", "2026-12-03", 120 * G),
                               ("Lager Dienst-PvP", "2026-12-02", 10 * G)):
                c.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES ('syndicator',?,?,?,?)", (ch, t(tag), k, t(tag)))
            lagerwert.schreibe_tag(c, "2026-12-02", 50 * G, None, None, 3, JETZT)
            lagerwert.schreibe_tag(c, "2026-12-03", 70 * G, None, None, 3, JETZT)
            realm = self.k["markt"]["tsm_realm"]
            for art, src, item, menge, preis, tag in (("verkauf", "Auction", "i:10", 5, 10 * G, "2026-12-01"), ("verkauf", "Auction", "i:11", 1, 1 * G, "2026-12-01"),
                                                     ("kauf", "Auction", "i:12", 100, 3000, "2026-12-02"), ("kauf", "Vendor", "i:13", 1, 50, "2026-12-02")):
                c.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                          "VALUES (?,?,?,1,?,'x','Tom Eiche',?,?,?,?)", (realm, art, item, preis, t(tag), src, menge, t(tag)))
            c.execute("INSERT INTO eigen_beruf (charakter, beruf, besitzer, uebernommen) VALUES ('Tom Eiche-PvP', 'Blacksmithing', 'Tom--1', 0)")
            for z, name in ((1, "Alt"), (2, "Neu A"), (3, "Neu B")):
                c.execute("INSERT INTO spiel_rezept (zauber, beruf, name, build) VALUES (?, 'blacksmithing', ?, 'x')", (z, name))
            c.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (1, 'Tom--1', ?)", (t("2026-11-29"),))
            c.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (2, 'Tom--1', ?)", (t("2026-12-03", 1),))
            c.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (3, 'Tom--1', ?)", (t("2026-12-03", 1),))
            c.execute("INSERT INTO charge (zauber, produkt, zeit, anzahl, stueck, entscheidung, angelegt) VALUES (5, 'i:20', ?, 25, 25, 0, ?)", (t("2026-12-01"), t("2026-12-01")))
            c.execute("INSERT INTO charge (zauber, produkt, zeit, anzahl, stueck, entscheidung, angelegt) VALUES (5, 'i:20', ?, 3, 3, 0, ?)", (t("2026-12-02"), t("2026-12-02")))
            for kennung, beginn in (("termin-a", "2026-12-01"), ("termin-b", "2026-12-09")):
                c.execute("INSERT INTO ereignis (kennung, fassung, art, titel, beginn, inhalt, sha256, bekannt_seit) VALUES (?,1,'Raidöffnung','Raids öffnen',?,'','',0)",
                          (kennung, beginn))

    def test_linien_stand_und_gewinn(self):
        tage = zs.tage_fuer(self.con, JETZT, 7)
        self.assertEqual((len(tage), tage[-1]), (7, HEUTE))
        l = zs.linien(self.con, tage)
        self.assertEqual([c["name"] for c in l["charaktere"]], ["Lager Dienst", "Tom Eiche"])
        i = {d.isoformat(): n for n, d in enumerate(tage)}
        stein = l["gold"]["Tom Eiche-PvP"]
        self.assertIsNone(stein[i["2026-11-29"]])                                # vor dem ersten Stand
        self.assertEqual((stein[i["2026-11-30"]], stein[i["2026-12-01"]], stein[i["2026-12-03"]]), (100 * G, 100 * G, 120 * G))
        self.assertEqual(l["gold_gewinn"]["Tom Eiche-PvP"][i["2026-12-02"]], 50 * G)
        self.assertEqual(l["summe"][i["2026-12-02"]], 160 * G)
        self.assertEqual(l["lager"][i["2026-12-03"]], 70 * G)
        self.assertEqual(l["lager_gewinn"][i["2026-12-03"]], 20 * G)
        self.assertIsNone(l["lager_gewinn"][i["2026-12-02"]])                    # kein Vortag
        self.assertEqual(l["vermoegen"][i["2026-12-03"]], 130 * G + 70 * G)
        self.assertIsNone(l["vermoegen"][i["2026-12-01"]])

    def test_alles_ab_dem_ersten_tag(self):
        tage = zs.tage_fuer(self.con, JETZT, 0)
        self.assertEqual(tage[-1], HEUTE)
        self.assertLessEqual(len(tage), 7 + 1)                                  # erster Tag 30.11. ist juenger als 7 Tage: mindestens 7

    def test_handel_rezept_herstellung_termine(self):
        m = zs.alle_marken(self.con, self.k, JETZT, runden=[], markt=None)
        arten = sorted((x["art"], x["tag"]) for x in m)
        self.assertIn(("verkauf", "2026-12-01"), arten)
        self.assertIn(("kauf", "2026-12-02"), arten)
        self.assertNotIn(("kauf", "2026-11-30"), arten)
        self.assertEqual(sum(1 for a, _ in arten if a in ("kauf", "verkauf")), 2)    # unter 20 g: keine Marke
        v = next(x for x in m if x["art"] == "verkauf")
        self.assertEqual((v["gold"], v["charakter"], v["symbol"]), (50 * G, "Tom Eiche-PvP", "aktion_verkaufen"))
        self.assertIsInstance(v["item"], int)
        self.assertEqual((v["item_name"], v["stueck"]), (v["titel"].split(": ", 1)[1].rsplit(" ×", 1)[0], int(v["titel"].rsplit("×", 1)[1])))
        self.assertTrue(v["titel"].startswith("verkauft: ") and v["titel_en"].startswith("sold: "))
        k = next(x for x in m if x["art"] == "kauf")
        self.assertEqual(k["gold"], -30 * G)
        self.assertTrue(k["titel"].startswith("gekauft: ") and k["titel_en"].startswith("bought: "))
        r = next(x for x in m if x["art"] == "rezept")
        self.assertEqual((r["tag"], r["charakter"], r["symbol"], r["titel"]), ("2026-12-03", "Tom Eiche-PvP", "beruf_blacksmithing", "2 Rezepte gelernt"))
        self.assertEqual((r["titel_en"], r["rezepte"], r["item"]), ("2 recipes learned", ["Neu A", "Neu B"], None))
        self.assertIn("Neu A, Neu B", r["zeilen"][0])
        h = [x for x in m if x["art"] == "herstellen"]
        self.assertEqual([x["tag"] for x in h], ["2026-12-01"])                  # 3 Herstellungen sind keine Massenherstellung
        self.assertTrue(h[0]["titel"].startswith("hergestellt: ") and h[0]["titel_en"].startswith("crafted: "))
        self.assertEqual(h[0]["stueck"], int(h[0]["titel"].rsplit("×", 1)[1]))
        d = zs.zeitstrahl(self.con, self.k, JETZT, 7, runden=[])
        self.assertEqual([x["tag"] for x in d["termine"]], ["2026-12-01"])
        self.assertEqual(d["naechster_termin"]["in_tagen"], 6)
        self.assertTrue(all(d["tage"][0].isoformat() <= x["tag"] for x in d["marken"]))

    def test_seite(self):
        runden = [runde("dungeon", "2026-12-02", zone="Scholomance", wert=20 * G, items=[fund("i:2", 1, 30 * G, textur=1)]),
                  runde("bergbau", "2026-12-01", wert=30 * G)]
        with mock.patch("handel.auswertung.aktivitaet.runden", return_value=runden):
            h = zsp.seite_zeitstrahl(self.con, self.k, JETZT, "tok", "", {})
            self.assertIn("<h1>Zeitstrahl", h)
            self.assertNotIn("lässt sich", h)
            self.assertIn("<svg", h)
            self.assertIn("Ereignisse im Zeitraum", h)
            self.assertRegex(h, r"href='/aktivitaeten\?r=runden&amp;a=dungeon&amp;c=Tom\+Eiche&amp;tag=2026-12-02'")
            self.assertIn("href='/analysen?r=tag&amp;tag=2026-12-01'", h)      # Verkauf fuehrt zum Tagesabschluss
            self.assertIn("Raidöffnung", h)                                     # Termin als Linie und naechster Termin
            self.assertIn("Skill-Meilenstein", h)                               # was fehlt, steht dabei
            self.assertNotIn("<script", seiten.ohne_skript(h).split("<main>")[1])
            # Gewinn, nur Summe, nur Dungeons
            h = zsp.seite_zeitstrahl(self.con, self.k, JETZT, "tok", "", {"t": "7", "m": "gewinn", "l": "summe", "k": "dungeon"})
            self.assertIn("Gewinn je Tag", h)
            self.assertNotIn("class='marke verkauf'", h)
            self.assertIn("class='marke dungeon'", h)
            self.assertNotIn("polyline class='lager'", h)
            self.assertEqual(h.count("class='ereignislinie'"), 1)                # eine Ereignislinie am Tag der Marke
            self.assertNotIn("sold:", h)                                         # die Seite bleibt deutsch
            # keine Linie: leerer Zustand statt Fehler
            h = zsp.seite_zeitstrahl(self.con, self.k, JETZT, "tok", "", {"l": "-"})
            self.assertIn("keine Werte", h)

    def test_filter_kippen(self):
        c = [dict(schluessel="A-R", name="A"), dict(schluessel="B-R", name="B")]
        t, tage, m, linien, marken = zsp._zustand({}, c)
        self.assertEqual((t, tage, m, linien, marken), ("30", 30, "stand", {"summe", "lager", "c0", "c1"}, set(zs.ARTEN)))
        self.assertEqual(zsp._adresse(t, m, linien, marken, 2), "/zeitstrahl")
        self.assertEqual(zsp._adresse("alle", "gewinn", linien - {"c1"}, marken - {"kauf"}, 2),
                         "/zeitstrahl?t=alle&m=gewinn&l=c0%2Clager%2Csumme&k=sammeln%2Cdungeon%2Cdrop%2Cverkauf%2Cherstellen%2Crezept")
        self.assertEqual(zsp._zustand({"t": "x", "l": "-", "k": "drop,unsinn"}, c)[1:], (30, "stand", set(), {"drop"}))

    def test_route(self):
        self.assertEqual(server.ANSICHTEN["/zeitstrahl"], ("zeitstrahlseiten", "seite_zeitstrahl"))
        self.assertNotIn("/zeitstrahl", seiten.ALT_ADRESSEN)


if __name__ == "__main__":
    unittest.main()
