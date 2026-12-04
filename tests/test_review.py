"""Korrekturen aus dem Review vom 29.11.2026: eine Kaufregel fuer Addon, Papierkonto und Replay; getrennte Zeiten;
reservierte Mengen bis in die Herstellung; Einkauf ueber Preisstufen; Scantiefe; Karten mit Alternative."""

import json
import time
import unittest

from handel.auswertung import besuch, kandidaten, lager, papier, pruefregel
from handel.fenster import karten, marktansicht, produktionseiten
from handel.sammler import addon, preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_kandidaten import MITTAG, Markt, ware

T = hilfe.DL_2 + 300


class EineKaufregelTest(unittest.TestCase):
    """Befund 1: Was die Ingame-Regel ablehnt, darf im Papierkonto keine bestaetigte Position werden."""

    def setUp(self):
        self.k = hilfe.konfig()
        self.z = papier.neuer_zustand(self.k)

    def test_gegenbeispiel_aus_dem_review(self):
        """Normalpreis 10 g, ein Stueck zu 7 g, weitere zu 8 g: Der naechste Preis liegt unter 9 g, also kein Schnaeppchen."""
        m = ware(min=70000)
        zeilen = [(70000, 1, 0), (80000, 20, 0)]
        grenze, _ = kandidaten.kaufgrenze(m, 1, self.k["order"])
        self.assertFalse(pruefregel.kauf(zeilen, grenze, 1, 10**9, 100000, "S3b")[0])                # so entscheidet das Addon
        k, nein = kandidaten.bewerte(m, self.k["order"], MITTAG, True, dict(zeit=MITTAG, zeilen=zeilen))
        self.assertIsNone(k)                                                                         # und so jetzt auch das Programm
        self.assertIn("unter 90 % des Normalpreises", nein["grund"])
        papier.pruefe_nach(self.z, Markt(MITTAG, m), MITTAG, {"i:1": dict(zeit=MITTAG + 60, zeilen=zeilen)}, self.k)
        self.assertEqual(self.z["pruefungen"], dict(bestaetigt=0, abgelehnt=1, ohne_kandidat=0))
        self.assertEqual([p for konto in self.z["konten"].values() for p in konto["positionen"]], [])

    def test_unbestaetigte_position_bleibt_unbestaetigt(self):
        m = ware(min=70000)
        papier.schritt(self.z, Markt(MITTAG, m), 1, MITTAG, self.k, wissen=MITTAG + 500)
        p = self.z["konten"]["normal"]["positionen"][0]
        self.assertEqual((p["bestaetigt"], p["menge"], p["kauf_zeit"], p["beobachtet"]), (False, 1, MITTAG + 500, MITTAG))
        papier.pruefe_nach(self.z, Markt(MITTAG, m), MITTAG, {"i:1": dict(zeit=MITTAG + 600, zeilen=[(70000, 1, 0), (80000, 20, 0)])}, self.k)
        self.assertFalse(p["bestaetigt"])
        self.assertIn("unter 90 %", p["pruefung"])

    def test_bestaetigter_kauf_traegt_die_zeit_der_pruefung(self):
        m = ware(min=70000)
        papier.pruefe_nach(self.z, Markt(MITTAG, m), MITTAG, {"i:1": dict(zeit=MITTAG + 900, zeilen=[(70000, 1, 0), (95000, 20, 0)])}, self.k)
        p = self.z["konten"]["normal"]["positionen"][0]
        self.assertEqual((p["bestaetigt"], p["menge"], p["einstand"], p["kauf_zeit"], p["geprueft"]), (True, 1, 70000, MITTAG + 900, MITTAG + 900))
        self.assertEqual(self.z["konten"]["normal"]["bar"], 2000000 - 70000)

    def test_pruefung_stockt_die_unbestaetigte_position_auf(self):
        m = ware(min=70000, akt=88000, vpt=1000.0)                                                   # Preisdelle, bis zu 1 Stueck ohne eigene Verkaeufe
        papier.schritt(self.z, Markt(MITTAG, m), 1, MITTAG, self.k, verkauft=frozenset(["i:1"]))
        self.assertEqual(self.z["konten"]["normal"]["positionen"][0]["menge"], 1)
        scan = dict(zeit=MITTAG + 300, zeilen=[(70000, 2, 0), (71000, 40, 0), (60000, 5, 1)])
        papier.pruefe_nach(self.z, Markt(MITTAG, m), MITTAG, {"i:1": scan}, self.k, frozenset(["i:1"]))
        for konto in self.z["konten"].values():
            self.assertEqual(len(konto["positionen"]), 1)                                            # dieselbe Gelegenheit, keine zweite Position
            p = konto["positionen"][0]
            self.assertEqual((p["bestaetigt"], p["menge"], p["einstand"]), (True, 4, 2 * 70000 + 2 * 71000))
            self.assertEqual(konto["bar"], 2000000 - 282000)
        papier.pruefe_nach(self.z, Markt(MITTAG, m), MITTAG, {"i:1": scan}, self.k, frozenset(["i:1"]))   # noch einmal: nichts doppelt
        self.assertEqual(self.z["konten"]["normal"]["bar"], 2000000 - 282000)

    def test_ohne_kandidat_keine_position(self):
        papier.pruefe_nach(self.z, Markt(MITTAG, ware()), MITTAG, {"i:1": dict(zeit=MITTAG, zeilen=[(50000, 9, 0)])}, self.k)   # der Stand zeigte keine Delle
        self.assertEqual((self.z["pruefungen"]["ohne_kandidat"], self.z["konten"]["normal"]["positionen"]), (1, []))


class ZeitenTest(unittest.TestCase):
    """Befund 2: Beobachtung, Eingang beim Tool und Entscheidung sind getrennt."""

    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("zeiten")
        self.t1, self.t2 = hilfe.DL_1 + 700, hilfe.DL_2 + 700                                       # der Stand kommt elf Minuten nach seiner Beobachtung an
        hilfe.einlesen(self.con, self.k, schritte=[(tsm, hilfe.TSM_1, self.t1 - 10, "t"), (preisdatei, hilfe.PREIS_1, self.t1, "a")])

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def scan(self, zeit, bekannt, zeilen=((35598, 1, 0), (60000, 5, 0))):
        with self.con:
            c = self.con.execute("INSERT INTO scan (item, zeit, quelle, bekannt_seit) VALUES ('i:19274', ?, 'addon', ?)", (zeit, bekannt))
            self.con.executemany("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,?,?,?,?)", [(c.lastrowid, i, p, m, e) for i, (p, m, e) in enumerate(zeilen)])

    def zweiter_stand(self):
        preisdatei.verarbeite(self.con, self.k, hilfe.gelesen(hilfe.PREIS_2.read_bytes(), self.t2), jetzt=self.t2, pfad="a")
        papier.fuehre_nach(self.con, self.k, self.t2)
        return papier.lade(self.con)

    def test_kauf_frühestens_wenn_das_tool_den_stand_kennt(self):
        papier.fuehre_nach(self.con, self.k, self.t1)
        p = papier.lade(self.con)["konten"]["normal"]["positionen"][0]
        self.assertEqual((p["name"], p["bestaetigt"], p["beobachtet"], p["kauf_zeit"], p["regel"]), ("Seven of Elementals", False, hilfe.DL_1, self.t1, papier.REGEL))

    def test_pruefung_vor_dem_stand_bestaetigt_nichts(self):
        """Abnahmefall: Die Pruefung ist elf Minuten alt, als der Kandidat entsteht."""
        self.scan(self.t1 - 660, self.t1 - 660)
        papier.fuehre_nach(self.con, self.k, self.t1)
        z = self.zweiter_stand()
        self.assertFalse(z["konten"]["normal"]["positionen"][0]["bestaetigt"])
        self.assertEqual(z["pruefungen"]["bestaetigt"], 0)
        f = kandidaten.finde(lager.Markt(self.con, self.k, bis=self.t1), self.k, self.t1, frozenset(), papier.scans_bis(self.con, self.t1))
        k = f["kandidaten"][0]
        self.assertEqual((k["bestaetigt"], k["menge"], k["pruefung_abgelaufen"]), (False, 1, self.t1 - 660))   # sie erzeugt nur die Aufforderung, neu nachzusehen

    def test_spaet_importierte_pruefung_aendert_nichts(self):
        """Abnahmefall: frische Pruefung, die erst nach dem naechsten Stand beim Tool ankommt."""
        papier.fuehre_nach(self.con, self.k, self.t1)
        self.scan(self.t1 + 600, self.t2 + 900)
        z = self.zweiter_stand()
        self.assertFalse(z["konten"]["normal"]["positionen"][0]["bestaetigt"])
        self.assertEqual((z["pruefungen"]["bestaetigt"], z["pruefungen"]["verpasst"]), (0, 1))
        self.assertEqual(json.dumps(papier.replay(self.con, self.k), sort_keys=True), json.dumps(z, sort_keys=True))

    def test_rechtzeitige_pruefung_bestaetigt_und_replay_stimmt(self):
        papier.fuehre_nach(self.con, self.k, self.t1)
        self.scan(self.t1 + 600, self.t1 + 900)
        z = self.zweiter_stand()
        p = z["konten"]["normal"]["positionen"][0]
        self.assertEqual((p["bestaetigt"], p["menge"], p["einstand"], p["kauf_zeit"], p["geprueft"]), (True, 1, 35598, self.t1, self.t1 + 600))
        self.assertEqual(z["pruefungen"]["bestaetigt"], 1)
        self.assertEqual(json.dumps(papier.replay(self.con, self.k), sort_keys=True), json.dumps(z, sort_keys=True))

    def test_pruefung_nach_ablauf_des_preisstands_zaehlt_nicht(self):
        papier.fuehre_nach(self.con, self.k, self.t1)
        self.scan(hilfe.DL_1 + 76 * 60, hilfe.DL_1 + 76 * 60)                                       # der Stand war da schon ueber 75 Minuten alt
        self.assertEqual(self.zweiter_stand()["pruefungen"]["bestaetigt"], 0)


class ReservierungTest(unittest.TestCase):
    """Befund 3: Verkaufbare und verarbeitbare Menge kommen aus demselben freien Bestand."""

    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("reserv")
        hilfe.einlesen(self.con, self.k, schritte=[(preisdatei, hilfe.PREIS_2, T, "a"), (tsm, hilfe.TSM_1, T, "t")])
        with self.con:
            for nr, (charakter, menge) in enumerate((("Anna-PvP", 12), ("Bert-PvP", 8)), 1):       # 20 Thorium Ore auf zwei Charakteren
                c = self.con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_mtime, bekannt_seit, plaetze) VALUES ('syndicator',?,?,?,?,1)", (charakter, "x%d" % nr, T, T))
                self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item_id, item, menge, gebunden) VALUES (?,1,'bank',10620,'i:10620',?,0)", (c.lastrowid, menge))
                self.con.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES ('syndicator',?,?,?,?)", (charakter, T, 10**7, T))
            self.con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16153,'Mining','Smelt Thorium','i:12359',1,1)")
            self.con.execute("INSERT INTO rezept_zutat VALUES (16153,'i:10620',1)")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def lage(self):
        markt, posten = lager.lagerliste(self.con, self.k, T)
        erz = {p["item"]: p for p in posten}["i:10620"]
        schmelzen = [x for x in lager.herstellen(self.con, self.k, markt) if x["zauber"] == 16153]
        b = besuch.bewerte(self.con, self.k, T, posten, markt)
        eingestellt = sum(x["menge"] for c in b["charaktere"] for x in c["einstellungen"] + c["wartet"] if x["item"] == "i:10620")
        return erz, schmelzen, eingestellt, posten

    def test_zwoelf_fuer_den_eigenbedarf_hoechstens_acht_verplanbar(self):
        erz, schmelzen, eingestellt, _ = self.lage()
        self.assertEqual((erz["menge"], schmelzen[0]["mal"]), (20, 20))
        karten.speichere_markierung(self.con, "i:10620", "reserviert", T, "12")
        erz, schmelzen, eingestellt, posten = self.lage()
        self.assertEqual((erz["menge"], erz["gesamt"], erz["reserviert"], erz["markierung"]), (8, 20, 12, None))
        self.assertEqual(schmelzen[0]["mal"], 8)
        self.assertLessEqual(erz.get("einstell_menge") or 0, 8)
        self.assertLessEqual(eingestellt, 8)
        self.assertEqual(sum(tl["menge"] for tl in schmelzen[0]["teile"]), 8)
        # Dieselben freien Stuecke finanzieren nur eine der Aktionen auf der Startseite.
        akt = lager.aktionen(posten, lager.herstellen(self.con, self.k), 3)
        self.assertLessEqual(sum(1 for a in akt if a["art"] == "verarbeiten" and a["daten"]["zauber"] == 16153) +
                             sum(1 for a in akt if a["art"] != "verarbeiten" and a["daten"]["item"] == "i:10620"), 1)
        html = marktansicht.seite_item(self.con, self.k, T, "tok", "", {"s": "i:10620"})
        self.assertIn("Bestand 20 · frei 8 · reserviert 12", html)                                  # seit D-1 als Titel der Bestandstabelle
        self.assertIn("12 Stück reserviert, 8 frei", html)

    def test_markiertes_erz_wird_nicht_eingeschmolzen(self):
        for zustand, menge in (("reserviert", ""), ("behalten", ""), ("reserviert", "25")):          # alles, alles, mehr als da ist
            karten.speichere_markierung(self.con, "i:10620", zustand, T, menge)
            erz, schmelzen, eingestellt, posten = self.lage()
            self.assertEqual((schmelzen, eingestellt), ([], 0), zustand)
            self.assertEqual(lager.aktionen(posten, lager.herstellen(self.con, self.k), 3), [a for a in lager.aktionen(posten, [], 3) if a["daten"].get("item") != "i:10620"])
        karten.speichere_markierung(self.con, "i:10620", "verkaufen", T)
        self.assertEqual(self.lage()[1][0]["mal"], 20)
        for kaputt in ("0", "-3", "abc", "1.5"):
            with self.assertRaises(ValueError, msg=kaputt):
                karten.speichere_markierung(self.con, "i:10620", "reserviert", T, kaputt)

    def test_freie_menge(self):
        self.assertEqual([lager.freie_menge(20, f) for f in (None, ("verkaufen", None), ("behalten", None), ("reserviert", None), ("reserviert", 12), ("reserviert", 30))],
                         [20, 20, 0, 0, 8, 0])


class EinkaufTest(unittest.TestCase):
    """Befund 4: Der Einkauf geht ueber alle noetigen Preisstufen."""

    def test_beispiel_aus_dem_review(self):
        buch = [(1000, 1, 0), (10000, 9, 0)]                                                        # eins zu 10 s, neun zu 1 g
        k = lager.einkauf(10, None, buch)
        self.assertEqual((k["menge"], k["kupfer"], k["rest"], k["quellen"]), (10, 91000, 0, {"AH, geprüft": 10}))   # 9,10 g, nicht 1 g
        k = lager.einkauf(10, None, [(1000, 1, 0), (10000, 8, 0)])
        self.assertEqual((k["menge"], k["rest"]), (9, 1))                                           # nur neun da: ein Stueck bleibt ungedeckt
        self.assertEqual(lager.einkauf(3, None, [(1000, 5, 1), (2000, 5, 2), (3000, 5, 0)])["kupfer"], 9000)   # eigene und unklare Stufen sind nicht kaufbar

    def test_haendler_und_ah_je_stueck_das_billigere(self):
        k = lager.einkauf(10, 5000, [(1000, 1, 0), (10000, 9, 0)])
        self.assertEqual((k["kupfer"], k["quellen"]), (1000 + 9 * 5000, {"AH, geprüft": 1, "Händler": 9}))
        self.assertEqual(lager.einkauf(10, 500, [(1000, 99, 0)])["quellen"], {"Händler": 10})        # der Haendler ist billiger als das AH
        k = lager.einkauf(4, None, None, 700)                                                       # ohne Pruefung: Schaetzung, als solche gekennzeichnet
        self.assertEqual((k["kupfer"], k["geschaetzt"], lager.quellen_text(k["quellen"])), (2800, 4, "AH, Mindestpreis der Preisdatei"))
        self.assertEqual(lager.einkauf(4, None, None, None)["rest"], 4)

    def test_haendlerzutat_begrenzt_die_charge_nicht_und_nur_die_fehlmenge_wird_gekauft(self):
        con, k, ordner = hilfe.neue_db("zutat")
        try:
            preisdatei.verarbeite(con, k, hilfe.gelesen(hilfe.PREIS_2.read_bytes(), T), jetzt=T, pfad="a")
            tsm.verarbeite(con, k, hilfe.gelesen(hilfe.TSM_1.read_bytes(), T), jetzt=T, pfad="t")
            with con:
                con.execute("UPDATE item SET vendor_buy=40 WHERE item_nr=(SELECT nr FROM item_schluessel WHERE schluessel='i:3371')")   # Empty Vial, beim Haendler
                con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (1,'Mining','Probe','i:12359',1,1)")
                con.executemany("INSERT INTO rezept_zutat VALUES (1,?,?)", [("i:10620", 1), ("i:3371", 2)])
            markt = lager.Markt(con, k)
            self.assertEqual(markt.zeile("i:3371")["HE"], 40)
            bestand = {"i:10620": dict(menge=10, orte={}), "i:3371": dict(menge=3, orte={})}        # drei Flaeschchen da, zwanzig noetig
            r = lager.herstellen(con, k, markt, bestand)[0]
            self.assertEqual((r["mal"], r["kauf"]), (10, 17 * 40))
            self.assertEqual(sorted((tl["item"], tl["menge"], tl["weg"][:6]) for tl in r["teile"]), [("i:10620", 10, "sonst "), ("i:3371", 3, "sonst "), ("i:3371", 17, "beim H")])
        finally:
            hilfe.raeume_auf(con, ordner)


class ScantiefeUndKartenTest(unittest.TestCase):
    def test_abgeschnittener_scan(self):
        zeile = [dict(p=100, m=5, e=0)]
        self.assertTrue(addon.scan_gilt(dict(item=1, ware=1, voll=0, teil=1, zeilen=zeile)))          # billigste Stufen der Stapelware genuegen
        self.assertFalse(addon.scan_gilt(dict(item=1, ware=0, voll=0, teil=1, pv=2, zeilen=zeile)))   # Einzelstuecke sind nicht sortiert
        self.assertFalse(addon.scan_gilt(dict(item=1, ware=1, voll=0, teil=0, zeilen=zeile)))
        lua = (hilfe.HIER.parent / "addon" / "RobsHandel" / "Scan.lua").read_text(encoding="utf8")
        for teil in ("local teil = voll and n > MAX_ZEILEN", "e = 2 })", "info.quantity - eigene", "brauchbar = (voll or teil)"):
            self.assertIn(teil, lua, teil)

    def test_abgeschnittener_scan_in_der_datenbank(self):
        con, k, ordner = hilfe.neue_db("tiefe")
        try:
            zeilen = ", ".join('{ ["p"] = %d, ["m"] = 5, ["e"] = %d }' % (1000 + i, 2 if i == 0 else 0) for i in range(50))
            sv = 'RobsHandelDB = { ["version"] = "0.8.0", ["nr"] = 1, ["eintraege"] = { { ["nr"] = 1, ["art"] = "scan", ["zeit"] = %d, ["char"] = "X", ["item"] = 12811, ["ware"] = 1, ["voll"] = 0, ["teil"] = 1, ["anzahl"] = 113, ["zeilen"] = { %s } } } }' % (T, zeilen)
            addon.verarbeite(con, k, hilfe.gelesen(sv.encode("utf8"), T + 400), jetzt=T + 400, pfad="r")
            s = con.execute("SELECT zeit, bekannt_seit, abgeschnitten, anzahl FROM scan").fetchone()
            self.assertEqual(tuple(s), (T, T + 400, 1, 113))                                         # gelesen um T, beim Tool bekannt um T + 400
            self.assertEqual(con.execute("SELECT eigene FROM scan_zeile ORDER BY lfd LIMIT 1").fetchone()[0], 2)
            self.assertEqual(papier.scans_bis(con, T + 100), {})                                     # vor dem Abgleich kennt das Programm ihn nicht
            self.assertIn("i:12811", papier.scans_bis(con, T + 500))
        finally:
            hilfe.raeume_auf(con, ordner)

    def test_karte_nennt_die_alternative(self):
        con, k, ordner = hilfe.neue_db("karte")
        try:
            preisdatei.verarbeite(con, k, hilfe.gelesen(hilfe.PREIS_2.read_bytes(), T), jetzt=T, pfad="a")
            tsm.verarbeite(con, k, hilfe.gelesen(hilfe.TSM_1.read_bytes(), T), jetzt=T, pfad="t")
            syndicator.verarbeite(con, k, hilfe.gelesen(hilfe.SYND_1.read_bytes(), T), jetzt=T, pfad="s")
            with con:
                con.execute("INSERT INTO rezept (zauber, beruf, name, produkt, ausbeute, bekannt_seit) VALUES (16153,'Mining','Smelt Thorium','i:12359',1,1)")
                con.execute("INSERT INTO rezept_zutat VALUES (16153,'i:10620',1)")
            markt = lager.Markt(con, k)
            r = [x for x in lager.herstellen(con, k, markt) if x["zauber"] == 16153][0]
            # seit D-1 ohne die alte Aktionskarte: die Rechnung des Rezepts steht in Produktion › Rezepte und auf der Item-Seite
            rechnung = karten.rezept_warum(r)
            self.assertIn("<td>Thorium Ore</td><td class=z>77</td>", rechnung)                    # die Alternative: 77 Stück Erz direkt verkaufen
            self.assertIn("sonst AH", rechnung)
            self.assertIn(karten.geld(r["vorteil"]), rechnung)
            html = produktionseiten.seite_produktion(con, k, T, "tok", "rezepte", {})
            self.assertIn("77 × „Smelt Thorium“", html)                                              # 77 Herstellungen
            self.assertIn("Tom Eiche: Bank 74", html)                                               # wo die Zutaten liegen
            self.assertIn(karten.geld(r["vorteil"]), html)
            ah = [p for p in lager.lagerliste(con, k, T)[1] if p["aktion"] == "ah"][0]
            html = marktansicht.seite_item(con, k, T, "tok", "", {"s": ah["item"]})                # die Lagerregel des Postens, aufklappbar
            self.assertIn("Modellwert zum Normalpreis", html)
        finally:
            hilfe.raeume_auf(con, ordner)


if __name__ == "__main__":
    unittest.main()
