"""Zielmodus "Beruf leveln" (doku\\Profile-Listen-Plan-2026-11-30.md, Stufe Z): Skillstufen und Herkunft aus der Rezeptdatei (mit
einmaligem Nachlesen nach dem Umbau), Chance nach der Classic-Formel mit ihren Raendern, billigster Weg, Kennzeichnung von Rezepten,
die gelernt oder gekauft werden muessen, freier eigener Bestand abgezogen, Zurueckgelegtes bleibt liegen, Speichern als Wagen mit
Zweck Beruf, Darstellung im Reiter Ziel."""

import unittest

from handel.auswertung import berufleveln as bl, lager, listen
from handel.daten import db as dbm
from handel.sammler import charaktere, rezeptdatei
from tests import hilfe
from tests import test_listenseiten as tls
from tests.test_listen import Grundlage
from tests.test_rezepte import KOPF, viele
from tests.test_versorgung import ELIXIR, ERZ, T, TRANK

BILLIG, TEUER, BEUTE, LEHRER_TEUER = 991001, 991002, 991003, 991004
REZEPT_ITEM = "i:991903"       # das Rezept zu BEUTE als Gegenstand


class Import(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("berufleveln_import")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def datei(self):
        zeilen = [
            '        {s=994001,n="Lehrerrezept",i=995501,k={12,22,32,42},m="t",cost=170,rg={995601,1}},',
            '        {s=994002,n="Haendlerrezept",i=995501,k={52,62,72,82},m="b",b=995701,rg={995601,1},src={{"vendor",996001,"Händlerin Beispiel","Beispieltal",nil,120,"horde"}}},',
            '        {s=994003,n="Beuterezept",i=995501,k={92,97,102,107},m="b",b=995702,rg={995601,1},src={{"world",nil,nil,nil,nil,nil,nil,996901},{"drop",nil,"Y",nil,0.07}}},',
            '        {s=994004,n="Rufrezept",i=995501,k={211,216,221,226},m="b",b=995703,rp={996801,4},rg={995601,1},src={{"vendor",996002,"Händler Muster","Musterwald",nil,12345,"both"}}},',
            '        {s=994005,n="Waehrung",i=995501,k={66,71,74,77},m="b",b=995704,rg={995601,1},src={{"vendor",996003,"Wirtin Probe","Probensteppe",nil,nil,"horde",nil,"30 Beispielmarken",nil}}},',
            '        {s=994006,n="Automatisch",i=995501,k={1,2,6,11},m="a",rg={995601,1}},',
            '        {s=994007,n="Questrezept",i=995501,k={24,24,24,24},m="t",cost=110,rg={995601,1},src={{"quest",nil,"Erfundene Aufgabe"}}},',
        ]
        return viele().replace('    ["mining"] = {\n', '    ["mining"] = {\n' + "\n".join(zeilen) + "\n", 1)

    def test_vier_stufen_und_herkunft(self):
        e = rezeptdatei.verarbeite(self.con, self.k, hilfe.gelesen(self.datei().encode("utf8"), T), jetzt=T, pfad="r")
        self.assertEqual(e["ergebnis"], "ok")
        je = {z["zauber"]: dict(z) for z in self.con.execute("SELECT * FROM rezept_alle WHERE zauber BETWEEN 994001 AND 994007")}
        self.assertEqual([je[994001][f] for f in ("fertigkeit", "stufe_gelb", "stufe_gruen", "stufe_grau", "herkunft", "lernkosten")], [12, 22, 32, 42, "lehrer", 170])
        self.assertEqual((je[994002]["herkunft"], je[994002]["rezept_item"], je[994002]["lernkosten"], je[994002]["lern_hinweis"]), ("haendler", "i:995701", 120, None))
        self.assertEqual((je[994003]["herkunft"], je[994003]["rezept_item"], je[994003]["lernkosten"]), ("beute", "i:995702", None))
        self.assertEqual((je[994004]["herkunft"], je[994004]["lernkosten"], je[994004]["lern_hinweis"]), ("haendler", 12345, "Ruf nötig"))
        self.assertEqual((je[994005]["herkunft"], je[994005]["lernkosten"], je[994005]["lern_hinweis"]), ("haendler", None, "30 Beispielmarken"))
        self.assertEqual(je[994006]["herkunft"], "automatisch")
        self.assertEqual(je[994007]["herkunft"], "lehrer")                   # m="t" geht vor der Quest in src
        # Ohne src und ohne m bleibt die Herkunft "unbekannt", nie leer
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM rezept_alle WHERE herkunft IS NULL").fetchone()[0], 0)

    def test_umbau_und_einmal_nachlesen(self):
        gelesen = hilfe.gelesen(self.datei().encode("utf8"), T)
        rezeptdatei.verarbeite(self.con, self.k, gelesen, jetzt=T, pfad="r")
        # Zustand einer alten Datenbank: Spalten fehlen; richte_ein traegt sie nach (zweimal ohne Folgen)
        with self.con:
            for name, _ in (("stufe_gelb", 0), ("stufe_gruen", 0), ("stufe_grau", 0), ("herkunft", 0), ("rezept_item", 0), ("lernkosten", 0), ("lern_hinweis", 0)):
                self.con.execute("ALTER TABLE rezept_alle DROP COLUMN %s" % name)
        self.assertIn("rezept_alle.stufe_grau", dbm.offene_umbauten(self.con))
        dbm.richte_ein(self.con)
        dbm.richte_ein(self.con)
        self.assertEqual(dbm.offene_umbauten(self.con), [])
        self.assertTrue(rezeptdatei.nachlesen_noetig(self.con))
        archiv = self.con.execute("SELECT COUNT(*) FROM rezept_alle_archiv").fetchone()[0]
        versionen = self.con.execute("SELECT COUNT(*) FROM datei_version").fetchone()[0]
        e = rezeptdatei.verarbeite(self.con, self.k, gelesen, jetzt=T + 5, pfad="r")         # dieselbe Datei: einmal neu lesen
        self.assertEqual(e["ergebnis"], "ok")
        self.assertIn("neu gelesen", e["hinweis"])
        self.assertEqual(self.con.execute("SELECT stufe_grau, herkunft FROM rezept_alle WHERE zauber=994001").fetchone()[:], (42, "lehrer"))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM rezept_alle_archiv").fetchone()[0], archiv)        # keine neue Fassung
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM datei_version").fetchone()[0], versionen)
        self.assertFalse(rezeptdatei.nachlesen_noetig(self.con))
        self.assertEqual(rezeptdatei.verarbeite(self.con, self.k, gelesen, jetzt=T + 9, pfad="r")["ergebnis"], "bekannt")


class Chance(unittest.TestCase):
    def test_formel_und_raender(self):
        self.assertEqual(bl.chance(10, 20, 40, 5), 1.0)               # orange
        self.assertEqual(bl.chance(20, 20, 40), 1.0)                  # genau gelb: (40-20)/(40-20)
        self.assertEqual(bl.chance(30, 20, 40), 0.5)
        self.assertAlmostEqual(bl.chance(39, 20, 40), 0.05)
        self.assertEqual(bl.chance(40, 20, 40), 0.0)                  # grau
        self.assertEqual(bl.chance(55, 20, 40), 0.0)
        self.assertEqual(bl.chance(4, 20, 40, orange=5), 0.0)         # noch nicht lernbar
        self.assertEqual(bl.chance(19, 20, 20), 1.0)                  # gelb gleich grau: keine Division durch null
        self.assertEqual(bl.chance(20, 20, 20), 0.0)
        self.assertIsNone(bl.chance(20, None, None))
        self.assertEqual([bl.farbe(s, 10, 20, 30, 40) for s in (10, 20, 30, 40)], ["orange", "gelb", "grün", "grau"])


class Basis(Grundlage):
    def setUp(self):
        super().setUp()
        with self.con:
            self.preis(ERZ, 100)
            self.preis(ELIXIR, 3000)
            self.preis(TRANK, 50000)
            # BILLIG: 2 Erz, bekannt. TEUER: 1 Elixier, beim Lehrer. BEUTE: 1 Erz, nur als Beute. LEHRER_TEUER: billig, aber teuer zu lernen.
            for zauber, name, k, herkunft, item, kosten in ((BILLIG, "Billig", (1, 30, 40, 60), "lehrer", None, 0),
                                                          (TEUER, "Teuer", (1, 60, 70, 80), "lehrer", None, 0),
                                                          (BEUTE, "Beute", (1, 30, 40, 60), "beute", REZEPT_ITEM, None)):
                self.con.execute("INSERT INTO rezept_alle (zauber, beruf, name, produkt, ausbeute, fertigkeit, stufe_gelb, stufe_gruen, stufe_grau, herkunft, "
                                 "rezept_item, lernkosten, bekannt_seit) VALUES (?,?,?,?,1,?,?,?,?,?,?,?,?)", (zauber, "alchemy", name, TRANK) + k + (herkunft, item, kosten, T))
            self.con.executemany("INSERT INTO rezept_alle_zutat VALUES (?,?,?)", [(BILLIG, ERZ, 2), (TEUER, ELIXIR, 1), (BEUTE, ERZ, 1)])
            self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (?,?,?)", (BILLIG, "Rob--00B1C2D3", T))
            self.c = charaktere.merke(self.con, "Rob", "PvP", T, "test")
            charaktere.merke_beruf(self.con, self.c, "Alchemy", 1, 75, "test", T)
        self.markt = lager.Markt(self.con, self.k)

    def preis(self, item, kupfer, menge=100000):
        sid = self.con.execute("INSERT INTO scan (item, zeit, quelle, bekannt_seit) VALUES (?,?,'hand',?)", (item, T, T)).lastrowid
        self.con.execute("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,1,?,?,0)", (sid, kupfer, menge))

    def rechne(self, von=1, bis=50, **kw):
        return bl.rechne(self.con, self.k, self.markt, "alchemy", von, bis, self.c, T, **kw)


class Weg(Basis):
    def test_billigster_weg_waehlt_das_billigere_rezept(self):
        erg = self.rechne(1, 30)
        self.assertEqual([(s["von"], s["bis"], s["rezept"]["name"], s["rezept"]["weg"]) for s in erg["schritte"]], [(1, 30, "Billig", "bekannt")])
        self.assertEqual(erg["schritte"][0]["herstellungen"], dict(gut=29, erwartet=29, schlecht=29))       # orange: jeder Versuch ein Punkt
        self.assertEqual(erg["schritte"][0]["farben"], ["orange"])
        # Im gelben und gruenen Bereich sinkt die Chance; ab 58 ist Billig (2 Erz = 200 je Versuch, Chance 2/30) nicht mehr billiger als Teuer (3000)
        erg = self.rechne(1, 60)
        namen = [s["rezept"]["name"] for s in erg["schritte"]]
        self.assertEqual(namen[0], "Billig")
        self.assertIn("Teuer", namen)
        letzt = erg["schritte"][-1]
        self.assertEqual((letzt["rezept"]["name"], letzt["bis"]), ("Teuer", 60))
        self.assertGreater(erg["herstellungen"]["schlecht"], erg["herstellungen"]["erwartet"])
        self.assertGreaterEqual(erg["herstellungen"]["erwartet"], erg["herstellungen"]["gut"])
        self.assertEqual(erg["herstellungen"]["gut"], 59)
        self.assertLess(erg["kosten"]["gut"], erg["kosten"]["erwartet"])
        self.assertLess(erg["kosten"]["erwartet"], erg["kosten"]["schlecht"])

    def test_lernbar_und_beute_gekennzeichnet(self):
        erg = self.rechne(1, 30)
        # BEUTE waere billiger (1 Erz), laesst sich aber nur erbeuten: steht als Hinweis daneben, nicht im Weg
        self.assertEqual([(a["name"], a["herkunft"]) for a in erg["alternativen"]], [("Beute", "beute")])
        self.assertEqual(erg["lernen"], [])
        # Mit einem Preis im AH wird das Rezept kaufbar: Es spart 29 x 100 Kupfer und kostet 500
        with self.con:
            self.preis(REZEPT_ITEM, 500, 1)
        erg = self.rechne(1, 30)
        self.assertEqual([(s["rezept"]["name"], s["rezept"]["weg"]) for s in erg["schritte"]], [("Beute", "ah")])
        self.assertEqual([(x["name"], x["weg"], x["kosten"]) for x in erg["lernen"]], [("Beute", "ah", 500)])
        zeile = next(w for w in erg["wagen"] if w["item"] == REZEPT_ITEM)
        self.assertEqual((zeile["bedarf"], zeile["rezept"]), (1, True))
        self.assertEqual(erg["rezepte_ah"], 500)
        # Spart es weniger, als es kostet, bleibt der bekannte Weg
        with self.con:
            self.preis(REZEPT_ITEM, 10 ** 6, 1)
        erg = self.rechne(1, 30)
        self.assertEqual([s["rezept"]["name"] for s in erg["schritte"]], ["Billig"])

    def test_teurer_lehrer_lohnt_nicht_fuer_wenige_punkte(self):
        with self.con:
            self.con.execute("UPDATE rezept_alle SET lernkosten=? WHERE zauber=?", (10 ** 7, TEUER))
        erg = self.rechne(1, 60)
        self.assertEqual({s["rezept"]["name"] for s in erg["schritte"]}, {"Billig"})
        self.assertEqual(erg["lernkosten"], 0)

    def test_ohne_beruf_nur_lernbare_rezepte(self):
        with self.con:
            self.con.execute("DELETE FROM charakter_beruf")
        erg = self.rechne(1, 30)
        self.assertIn("hat diesen Beruf laut den Charakterdaten nicht", erg["hinweise"][0])
        self.assertEqual([(s["rezept"]["name"], s["rezept"]["weg"]) for s in erg["schritte"]], [("Billig", "lehrer")])
        self.assertEqual([x["name"] for x in erg["lernen"]], ["Billig"])

    def test_luecke_ohne_rezept(self):
        erg = self.rechne(55, 85)                              # ab 80 ist auch Teuer grau
        self.assertEqual(erg["luecken"], list(range(80, 85)))
        self.assertTrue(any("kein erreichbares Rezept" in h for h in erg["hinweise"]))

    def test_produkte_verkaufen_senkt_die_kosten_vorsichtig(self):
        ohne = self.rechne(1, 30)
        mit = self.rechne(1, 30, verkaufen=True)
        self.assertGreaterEqual(mit["erloes"], 29 * (self.markt.zeile(TRANK)["H"] or 0))
        self.assertEqual(mit["kosten"]["erwartet"], ohne["kosten"]["erwartet"] - mit["erloes"])
        # vorsichtig: nie mehr als die uebliche Rechnung mit mittlerem Preis (lager.bester_direkterloes)
        self.assertLessEqual(bl.verkaufswert(self.markt.zeile(TRANK), 29), lager.bester_direkterloes(self.markt.zeile(TRANK), 29)[0])
        self.assertGreater(mit["erloes"], 0)


class Bestand(Basis):
    def test_freier_bestand_abgezogen_zurueckgelegtes_bleibt(self):
        erg = self.rechne(1, 30)                               # 29 x 2 Erz = 58
        f = listen.frei_fuer(self.con, self.k, {ERZ}, self.c, T)[ERZ]
        erz = next(w for w in erg["wagen"] if w["item"] == ERZ)
        self.assertEqual(erz["bedarf"], 58)
        self.assertEqual(erz["eigen"], min(58, f["frei"]))
        self.assertEqual(erz["fehlt"], 58 - erz["eigen"])
        # Was andere Listen zuruecklegen, ist nicht frei
        self.assertLessEqual(erz["eigen"], max(0, f["hast"] + f["unterwegs"] - f["reserviert"]))
        w = self.wagen("Charge", zweck="produktion", besitzer=self.c)
        listen.setze_zeile(self.con, w, ERZ, T, menge=0, aus_lager=10 ** 4)       # alles Erz zurueckgelegt
        erz2 = next(w for w in self.rechne(1, 30)["wagen"] if w["item"] == ERZ)
        self.assertEqual((erz2["eigen"], erz2["fehlt"]), (0, 58))

    def test_speichern_als_berufe_wagen(self):
        erg = self.rechne(1, 30)
        erz = next(w for w in erg["wagen"] if w["item"] == ERZ)
        lid = bl.speichere(self.con, erg, [dict(item=w["item"], menge=w["fehlt"]) for w in erg["wagen"]], T)
        l = self.con.execute("SELECT * FROM liste WHERE id=?", (lid,)).fetchone()
        self.assertEqual((l["art"], l["zweck"], l["besitzer"]), ("wagen", "beruf", self.c))
        self.assertIn("ziel:beruf:alchemy:1:30", l["herkunft"])
        self.assertIn("Alchemie 1–30", l["name"])
        zz = {z["item"]: z for z in listen.zeilen(self.con, lid)}
        self.assertEqual((zz[ERZ]["menge"], zz[ERZ]["aus_lager"]), (erz["fehlt"], erz["eigen"]))
        # Einmaliger Zusatz (kein Vorrat): listen.bedarf zaehlt ihn als Zusatz; ein zweiter Durchgang sieht das Erz nicht mehr frei
        b = listen.bedarf(self.con, self.k, T)[ERZ]
        self.assertGreaterEqual(b["zusatz"], 58)
        if erz["eigen"]:
            self.assertEqual(next(w for w in self.rechne(1, 30)["wagen"] if w["item"] == ERZ)["eigen"], 0)
        with self.assertRaises(ValueError):
            bl.speichere(self.con, erg, [dict(item=ERZ, menge=0, aus_lager=0)], T)


class Seite(Basis):
    seite, pruefe, post = tls.Seiten.seite, tls.Seiten.pruefe, tls.Seiten.post

    def test_reiter_ziel_beruf_leveln(self):
        html = self.seite("ziel", za="beruf")
        self.assertIn("Welcher Beruf", html)
        self.assertIn("<option value='beruf' selected>Beruf leveln</option>", html)
        html = self.seite("ziel", za="beruf", be="alchemy", von="1", bis="60", c=self.c)
        self.assertIn("Alchemie 1 → 60", html)
        self.assertIn("Skillfarbe ist nur eine Wahrscheinlichkeit", html)
        self.assertIn("Schritte", html)
        self.assertIn("1–", html)
        self.assertIn("Billig", html)
        self.assertIn("Teuer", html)
        self.assertIn("Beute (Beute, ab 1)", html.replace("Billiger wären, aber nicht zu kaufen: ", ""))
        self.assertIn("data-summe='ziel'", html)
        self.assertIn("name='za' value='beruf'", html)
        # Ohne Von: der Rang des Charakters; Bis unter Von: klarer Satz
        self.assertIn("name='von' min='1' max='450' value='1'", self.seite("ziel", za="beruf", be="alchemy", c=self.c))
        self.assertIn("Bis muss über Von liegen", self.seite("ziel", za="beruf", be="alchemy", von="50", bis="40", c=self.c))
        self.assertIn("bitte ein Skill", self.seite("ziel", za="beruf", be="alchemy", von="abc"))
        self.assertIn("Bitte einen aus der Liste", self.seite("ziel", za="beruf", be="gibtsnicht"))

    def test_speichern_aus_dem_formular(self):
        html = self.post("/profil_vorschau", zg="1", ziel="rechnen", za="beruf", be="alchemy", von="1", bis="30", c=self.c, vk="1", n="1", it_0=ERZ, an_0="1",
                         soll_0="70")
        self.assertIn("value='70'", html)
        self.assertIn("Produkte verkaufen</label>", html)
        q = self.post("/profil_vorschau", zg="1", ziel="wagen", za="beruf", be="alchemy", von="1", bis="30", c=self.c, n="1", it_0=ERZ, an_0="1", soll_0="70")
        lid = int(q["l"])
        self.assertIn("Zweck Beruf", q["m"])
        self.assertEqual(self.con.execute("SELECT zweck FROM liste WHERE id=?", (lid,)).fetchone()[0], "beruf")
        z = {x["item"]: x for x in listen.zeilen(self.con, lid)}[ERZ]
        self.assertEqual(z["menge"] + z["aus_lager"], 70)


if __name__ == "__main__":
    unittest.main()
