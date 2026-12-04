"""Zielmodus "Was brauche ich dafür?" (doku\\Profile-Listen-Plan-2026-11-30.md, Stufe Z: Herstellen und Verkaufen): Bedarf mit
teilweise eigenem Bestand, Zurueckgelegtes bleibt liegen, unbekanntes Rezept, Fertigprodukt billiger, Zahlen des Verkaufsplans,
Speichern als Wagen mit Zweck Produktion (addiert zum Vorrat, nichts doppelt), Reiter Ziel im Fenster."""

import math
import unittest
from urllib.parse import parse_qs, urlsplit

from handel.auswertung import investition, lager, listen, rechnen, ziele
from handel.fenster import listenseiten as ls
from handel.sammler import charaktere
from tests.test_listen import Grundlage, TESTTRANK
from tests import test_listenseiten as tls
from tests.test_versorgung import ELIXIR, ERZ, T, TRANK

REZEPT = 990001            # Testrezept: 1 Greater Stoneshield Potion aus 2 Elixieren und 3 Thorium-Erz
FREMD = 990002             # dasselbe Produkt mit einem Rezept, das kein eigener Charakter kann
VORSTUFE = 990003          # Elixier selbst herstellen: aus 1 Thorium-Erz


class Basis(Grundlage):
    def setUp(self):
        super().setUp()
        with self.con:
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, bekannt_seit) VALUES (?,?,?,?,1,250,?)",
                             (REZEPT, "alchemy", "Testrezept", TRANK, T))
            self.con.executemany("INSERT INTO rezept_alle_zutat VALUES (?,?,?)", [(REZEPT, ELIXIR, 2), (REZEPT, ERZ, 3)])
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (?,?,?)", (REZEPT, "Tom Eiche", T))
        self.markt = lager.Markt(self.con, self.k)

    def rechne(self, art="herstellen", produkt=TRANK, stueck=5, **kw):
        return ziele.rechne(self.con, self.k, self.markt, art, produkt, stueck, T, **kw)


class Ziel(Basis):
    def test_bedarf_mit_teilweise_eigenem_bestand(self):
        erg = self.rechne()
        self.assertEqual((erg["rezept"]["zauber"], erg["herstellungen"]), (REZEPT, 5))
        je = {t["item"]: t for t in erg["teile"]}
        # Elixier: 16 im Lager, 12 liegen fuer den Vorrat zurueck -> 4 frei; 10 gebraucht, 6 fehlen.
        self.assertEqual((je[ELIXIR]["bedarf"], je[ELIXIR]["eigen"], je[ELIXIR]["fehlt"]), (10, 4, 6))
        # Erz: 77 im Lager, 20 fuer den Vorrat -> 57 frei; 15 gebraucht, nichts fehlt.
        self.assertEqual((je[ERZ]["bedarf"], je[ERZ]["eigen"], je[ERZ]["fehlt"], je[ERZ]["kauf"]), (15, 15, 0, None))
        m = self.markt.zeile(ELIXIR)
        kauf = lager.einkauf(6, m["HE"], None, m["min"])
        self.assertEqual(erg["zukauf"], kauf["kupfer"])
        self.assertEqual(erg["alternativ"], lager.bester_direkterloes(m, 4)[0] + lager.bester_direkterloes(self.markt.zeile(ERZ), 15)[0])
        self.assertEqual(erg["kosten"], erg["zukauf"] + erg["alternativ"])
        self.assertEqual([(w["item"], w["fehlt"]) for w in erg["wagen"] if w["fehlt"]], [(ELIXIR, 6)])

    def test_zurueckgelegter_bestand_wird_nicht_verplant(self):
        w = self.wagen("Charge", zweck="produktion")
        listen.setze_zeile(self.con, w, ELIXIR, T, menge=3)            # Zusatzbedarf: 12 Vorrat + 3 -> nur noch 1 frei
        je = {t["item"]: t for t in self.rechne()["teile"]}
        self.assertEqual((je[ELIXIR]["eigen"], je[ELIXIR]["fehlt"]), (1, 9))
        # "behalten" am Item: nichts davon ist frei
        with self.con:
            self.con.execute("INSERT INTO markierung (item, zustand, zeit) VALUES (?, 'behalten', ?)", (ERZ, T))
        je = {t["item"]: t for t in self.rechne()["teile"]}
        self.assertEqual((je[ERZ]["eigen"], je[ERZ]["fehlt"]), (0, 15))

    def test_unbekanntes_rezept_und_wer_es_lernen_koennte(self):
        with self.con:
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, bekannt_seit) VALUES (?,?,?,?,1,290,?)",
                             (FREMD, "alchemy", "Fremdrezept", "i:%d" % TESTTRANK, T))
            self.con.execute("INSERT INTO rezept_alle_zutat VALUES (?,?,1)", (FREMD, ERZ))
        erg = self.rechne(produkt="i:%d" % TESTTRANK, stueck=2)
        self.assertFalse(erg["rezept"]["bekannt"])
        self.assertIn("Kein eigener Charakter kann Fremdrezept, und keiner hat alchemy", erg["hinweise"][0])
        self.assertIn("Fertigprodukt muss gekauft werden", erg["hinweise"][0])
        with self.con:
            s = charaktere.merke(self.con, "Tom Eiche", "PvP", T, "test")
            charaktere.merke_beruf(self.con, s, "Alchemy", 280, 300, "test", T)
        erg = self.rechne(produkt="i:%d" % TESTTRANK, stueck=2)
        self.assertEqual([(x["charakter"], x["reicht"]) for x in erg["lernbar"]], [("Tom Eiche-PvP", False)])
        self.assertIn("Lernen könnte es: Tom Eiche-PvP mit alchemy 280 (braucht 290)", erg["hinweise"][0])
        # Gerechnet wird trotzdem: der Bedarf steht da
        self.assertEqual([(t["item"], t["bedarf"]) for t in erg["teile"]], [(ERZ, 2)])
        # Ganz ohne Rezept: klarer Satz, kein Wagen
        erg = self.rechne(produkt="i:999999", stueck=1)
        self.assertIsNone(erg["rezept"])
        self.assertIn("kennt das Programm kein Rezept", erg["hinweise"][0])
        self.assertEqual(erg["wagen"], [])

    def test_hinweis_fertigprodukt_billiger(self):
        def pruefung(preis):
            with self.con:
                sid = self.con.execute("INSERT INTO scan (item, zeit, quelle, bekannt_seit) VALUES (?,?,'hand',?)", (TRANK, T, T)).lastrowid
                self.con.execute("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,1,?,50,0)", (sid, preis))
        pruefung(10 ** 7)                                                  # 1000 Gold je Stueck: Herstellen ist billiger
        erg = self.rechne()
        self.assertFalse(erg["fertig_billiger"])
        self.assertFalse(any(h.startswith("Fertig kaufen") for h in erg["hinweise"]))
        pruefung(1)
        erg = self.rechne()
        self.assertEqual((erg["fertig"]["kupfer"], erg["fertig"]["wort"]), (5, "gemessen"))
        self.assertTrue(erg["fertig_billiger"])
        self.assertTrue(any(h.startswith("Fertig kaufen ist billiger") for h in erg["hinweise"]))

    def test_verschachtelt_nur_auf_wunsch(self):
        with self.con:
            self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, bekannt_seit) VALUES (?,?,?,?,1,1,?)",
                             (VORSTUFE, "alchemy", "Elixier aus Erz", ELIXIR, T))
            self.con.execute("INSERT INTO rezept_alle_zutat VALUES (?,?,1)", (VORSTUFE, ERZ))
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (?,?,?)", (VORSTUFE, "Tom Eiche", T))
        erg = self.rechne()
        je = {t["item"]: t for t in erg["teile"]}
        self.assertEqual((je[ELIXIR]["weg"], je[ELIXIR]["herstellbar"]["zauber"]), ("kaufen", VORSTUFE))      # Standard: kaufen
        erg = self.rechne(selbst=[ELIXIR])
        el = next(t for t in erg["teile"] if t["item"] == ELIXIR)
        self.assertEqual((el["weg"], el["herstellungen"], el["kauf"]), ("herstellen", 6, None))
        # Erz: 15 fuer das Produkt, 6 fuer die Elixiere, beides aus den 57 freien
        self.assertEqual(sum(t["bedarf"] for t in erg["teile"] if t["item"] == ERZ), 21)
        self.assertEqual((erg["zukauf"], [w["item"] for w in erg["wagen"] if w["fehlt"]]), (0, []))

    def test_zahlen_des_verkaufsplans(self):
        erg = self.rechne("verkaufen", stueck=5)
        m = self.markt.zeile(TRANK)
        v = erg["verkauf"]
        netto, d, verloren = rechnen.erwartetes_netto(5, m["N"] * rechnen.S_MITTEL, m["vq"], m["H"], 24)
        self.assertEqual((v["netto"], v["gebuehr"], v["verloren"], v["preis"]), (netto, d, verloren, int(m["N"] * rechnen.S_MITTEL)))
        self.assertEqual(v["gewinn"], netto - erg["kosten"])
        self.assertEqual(v["schwelle"], investition.mindestpreis(-(-(erg["kosten"] + verloren) // 5)))
        self.assertGreaterEqual(rechnen.netto_aus_brutto(v["schwelle"]) * 5, erg["kosten"] + verloren - 5)
        if m["vpt"]:
            self.assertEqual(v["je_einstellung"], max(1, min(5, int(m["vpt"] * lager.ANTEIL_TAGESMENGE))))
            self.assertTrue(v["geschaetzt"])                                       # Absatzzahlen sind immer als Schaetzung markiert
            self.assertEqual(v["tage"], math.ceil(5 / v["je_tag"]))

    def test_speichern_ist_zusatzbedarf_ohne_doppelzaehlung(self):
        erg = self.rechne("verkaufen")
        zeilen = [dict(item=w["item"], menge=w["fehlt"]) for w in erg["wagen"]]
        lid = ziele.speichere(self.con, erg, zeilen, T)
        l = self.con.execute("SELECT * FROM liste WHERE id=?", (lid,)).fetchone()
        self.assertEqual((l["art"], l["zweck"]), ("wagen", "produktion"))
        zz = {z["item"]: z for z in listen.zeilen(self.con, lid)}
        self.assertEqual((zz[ELIXIR]["menge"], zz[ELIXIR]["aus_lager"]), (6, 4))     # gekauft wird nur die Fehlmenge; 4 aus dem Lager reserviert
        erz = next(w for w in erg["wagen"] if w["item"] == ERZ)
        self.assertEqual((zz[ERZ]["menge"], zz[ERZ]["aus_lager"]), (0, erz["bedarf"]))  # ganz aus dem Lager: nur reserviert (gemeinsame Zutaten)
        self.assertEqual(zz[TRANK]["menge"], 0)                                    # Produkt: nur die Notiz mit dem Plan
        self.assertIn("Verkaufsplan 5 Stück", zz[TRANK]["notiz"])
        b = listen.bedarf(self.con, self.k, T)
        self.assertEqual((b[ELIXIR]["vorrat_reserve"], b[ELIXIR]["zusatz"], b[ELIXIR]["reserviert"]), (12, 10, 22))  # addiert, nicht max
        self.assertEqual(b.get(TRANK, {}).get("zusatz", 0), 0)
        # Ein zweites gleiches Ziel sieht den ersten Wagen: die 4 freien Elixiere sind nicht noch einmal frei
        je = {t["item"]: t for t in self.rechne()["teile"]}
        self.assertEqual(je[ELIXIR]["eigen"], 0)
        with self.assertRaises(ValueError):
            ziele.speichere(self.con, self.rechne("herstellen", stueck=1), [dict(item=ELIXIR, menge=0)], T)


class ZielSeite(Basis):
    seite, pruefe, post = tls.Seiten.seite, tls.Seiten.pruefe, tls.Seiten.post

    def test_reiter_ziel_und_speichern(self):
        self.seite("ziel")
        for za in ("herstellen", "verkaufen", "vorrat", "wunsch", "klasse"):
            html = self.seite("ziel", was="Greater Stoneshield Potion", st="5", za=za)
            if za in ("herstellen", "verkaufen"):
                self.assertIn("data-summe='ziel'", html)
                self.assertIn("name='zg' value='1'", html)
                self.assertIn("Testrezept", html)
        self.assertIn("Kein Item", self.seite("ziel", was="gibtesnichtxyz", za="herstellen"))
        # Neu rechnen mit geaenderter Menge, dann speichern
        html = self.post("/profil_vorschau", zg="1", ziel="rechnen", was=TRANK, st="5", za="herstellen", n="2", it_0=ELIXIR, an_0="1", soll_0="12",
                         it_1=ERZ, soll_1="15")
        self.assertIn("value='12'", html)
        q = self.post("/profil_vorschau", zg="1", ziel="wagen", was=TRANK, st="5", za="herstellen", n="2", it_0=ELIXIR, an_0="1", soll_0="12", it_1=ERZ, soll_1="15")
        lid = int(q["l"])
        self.assertEqual(self.con.execute("SELECT zweck FROM liste WHERE id=?", (lid,)).fetchone()[0], "produktion")
        self.assertEqual({z["item"]: z["menge"] for z in listen.zeilen(self.con, lid)}, {ELIXIR: 8})        # 12 - 4 frei

    def test_item_seite_hat_herstellen_link(self):
        self.assertIn("r=ziel", ls.ziel_link(TRANK))
        self.assertIn("za=herstellen", ls.ziel_link(TRANK, 3))
        self.assertEqual(ls.ziel_link("kaputt"), "")


if __name__ == "__main__":
    unittest.main()
