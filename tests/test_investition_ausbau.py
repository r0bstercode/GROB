"""Ausbau des Investitionsdurchlaufs (Plan 12, Stufe 3 und Erfolgskontrolle): Raidbedarf zuerst, Rezepte eigener Charaktere als
Kandidaten, festgehaltene Rechnungen und ihr spaeterer Ausgang, Wochentage, Budget gegen das echte Gold.

Aufbau wie tests\\test_investition.py: Fleisch am AH in zwei Preisstufen (40 Stueck zu 5 s, danach 8 s), Gewuerz beim Haendler (1 s).
"""

import json
import time
import unittest

from handel import konfig as konfigm
from handel.auswertung import importbericht, invest_historie, investition, marktdaten, raidkorb
from handel.daten import db as dbm
from handel.fenster import handelnseiten, marktseiten, seiten
from tests import hilfe
from tests.test_oeffentlich import STAND
from tests.test_investition import BRATEN, FLEISCH, GEWUERZ, SPIESS, SUPPE, Durchlauf

HAPPEN, SCHWERT, STEIN = 900150, 900160, 900170
STUNDE = 3600


class Ausbau(Durchlauf):
    """Erbt Aufbau und Helfer von Durchlauf; dessen Tests laufen hier nicht noch einmal."""

    def braten(self, **kw):
        werte = dict(min_=3000, menge=1000, vpt=500.0, mv=3000)
        werte.update(kw)
        self.ware(BRATEN, "Testbraten", **werte)
        self.kochen(990101, "Testbraten", BRATEN, [(FLEISCH, 2), (GEWUERZ, 1)])

    def kann(self, *zauber):
        with self.con:
            for z in zauber:
                self.con.execute("INSERT INTO rezept_kann (zauber, charakter, bekannt_seit) VALUES (?,?,?)", (z, "Tom Eiche-PvP", STAND))

    def spaeter(self, item_id, preise, ab=STAND, schritt=STUNDE):
        """Spaetere Stundenpunkte eines Items: der i-te Preis liegt i Stunden nach ab."""
        with self.con:
            for i, preis in enumerate(preise, 1):
                self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, herkunft, bekannt_seit) VALUES (?,?,'h',?,?,'historie',?)",
                                 (self.m["id"], item_id, ab + i * schritt, preis, ab + i * schritt))

    # --- 1. Raidbedarf geht vor --------------------------------------------------------------------------------------

    def test_raid_zuerst_nimmt_budget_und_billige_stufen(self):
        self.braten()
        ohne = self.lauf_inv()
        self.assertEqual((ohne["raid"], ohne["rezepte"][0]["n"]), (None, 24))             # kein Raid, kein Beispielkorb
        r = raidkorb.lege_an(self.con, "Testraid", "", STAND)
        raidkorb.setze_zeile(self.con, r, "i:%d" % FLEISCH, 20, jetzt=STAND)
        d = self.lauf_inv()
        r = d["raid"]
        # der Raid braucht 20 Fleisch: 20 x 5 s = 1 g gehen vorher ab, und die billige Stufe hat nur noch 20 Stueck
        self.assertEqual((r["echt"], r["einkauf"], r["abgezogen"]), (True, 10000, 10000))
        self.assertEqual([(z["name"], z["fehlt"], z["kupfer"], z["ah_stueck"]) for z in r["zeilen"]], [("Testfleisch", 20, 10000, 20)])
        x = d["rezepte"][0]
        # 15 Herstellungen: 20 Fleisch zu 5 s, 10 zu 8 s, 15 Gewuerz = 1,95 g; die 16. kaeme auf 2,12 g und passt nicht in die freien 2 g
        self.assertEqual((x["n"], x["kosten"], x["budget"], x["status"]), (15, 20 * 500 + 10 * 800 + 15 * 100, 20000, "gewaehlt"))
        self.assertEqual((d["budget"], d["gebunden"], d["frei"]), (30000, 19500, 500))
        self.konfig.werte["investition"]["raid_zuerst"] = False
        d = self.lauf_inv()
        self.assertEqual((d["raid"]["echt"], d["raid"]["abgezogen"], d["rezepte"][0]["n"]), (True, 0, 24))
        self.assertIn("raid_zuerst", marktseiten._investition_kopf(d))

    def test_beispielkorb_wird_nur_genannt(self):
        self.braten()
        self.konfig.werte["quellen"]["raidkorb_vorschlag"] = [["Testfleisch", 20]]
        d = self.lauf_inv()
        self.assertEqual((d["raid"]["echt"], d["raid"]["einkauf"], d["raid"]["abgezogen"]), (False, 10000, 0))
        self.assertEqual((d["rezepte"][0]["n"], d["frei"]), (24, 1200))                   # nichts abgezogen
        kopf = marktseiten._investition_kopf(d)
        self.assertIn("Es ist kein Raid angelegt, abgezogen ist nichts", kopf)
        self.assertIn("kein Raid angelegt", "\n".join(importbericht.kopf_investition(d)))

    # --- 2. Eigene Rezepte als Kandidaten ----------------------------------------------------------------------------

    def test_eigene_rezepte_kommen_dazu(self):
        self.braten()
        self.ware(SPIESS, "Testspiess", min_=2500, menge=1000, vpt=500.0, mv=2500)
        self.rezept(990102, "Testspiess", SPIESS, [(FLEISCH, 2)])
        self.ware(HAPPEN, "Testhappen", min_=600, menge=50, vpt=500.0)                    # geht auf, bringt aber nur 23 s
        self.rezept(990105, "Testhappen", HAPPEN, [(GEWUERZ, 1)])
        self.ware(SCHWERT, "Testschwert", min_=90000, menge=100, vpt=50.0)                # Waffe mit moeglichen Varianten
        with self.con:
            self.con.execute("UPDATE oeff_item SET class_id=2, quality='RARE' WHERE item_id=?", (SCHWERT,))
        self.rezept(990106, "Testschwert", SCHWERT, [(FLEISCH, 2)])
        self.ware(STEIN, "Teststein", min_=90000, menge=100, vpt=50.0)
        self.rezept(990107, "Transmute: Teststein", STEIN, [(FLEISCH, 2)])
        self.ware(SUPPE, "Testsuppe", min_=5000, menge=1000, vpt=500.0)                   # dieses Rezept kann niemand
        self.rezept(990103, "Testsuppe", SUPPE, [(FLEISCH, 2)])
        self.assertEqual(len(self.lauf_inv()["rezepte"]), 1)                              # ohne rezept_kann bleibt es beim eingetragenen Rezept
        self.kann(990101, 990102, 990105, 990106, 990107)
        d = self.lauf_inv()
        je = {x["rezept"]: x for x in d["rezepte"]}
        self.assertEqual(sorted(je), ["Testbraten", "Testhappen", "Testspiess"])          # Varianten, Abklingzeit und fremde Rezepte fehlen; der Braten steht einmal da
        self.assertEqual((d["kandidaten"], d["gerechnet"]), (2, 3))
        self.assertEqual((je["Testbraten"]["fest"], je["Testspiess"]["fest"], je["Testbraten"]["kann"]), (True, False, ["Tom Eiche"]))
        # der Happen: 5 Stueck (ein Zehntel der 50 gelisteten), 5 s Einkauf, 23 s 46 c Ueberschuss: unter dem Mindestgewinn von 2 g
        h = je["Testhappen"]
        self.assertEqual((h["n"], h["kosten"], h["ueberschuss_markt"]), (5, 500, 599 * 5 - (599 * 5 * 5) // 100 - 500))
        self.assertEqual((h["urteil"], h["auswahl"], h["status"]), ("nebensache", False, "nicht_gewaehlt"))
        self.assertIn("unter dem Mindestgewinn", h["satz"])
        self.assertEqual({x["rezept"]: x["status"] for x in d["rezepte"] if x["auswahl"]}, {"Testbraten": "gewaehlt", "Testspiess": "wartet"})
        self.assertEqual([p["item_id"] for p in d["pruefzeilen"]], [FLEISCH, BRATEN])
        # abschaltbar, und die Vorauswahl ist begrenzt
        self.assertEqual(len(self.lauf_inv(eigene=False)["rezepte"]), 1)
        self.konfig.werte["investition"]["kandidaten_hoechstens"] = 1
        self.assertEqual(self.lauf_inv()["kandidaten"], 1)
        self.konfig.werte["investition"]["kandidaten_hoechstens"] = 40
        # die Signale fuer den Sammler: Produkte und Zutaten, nur was am AH steht (das Gewuerz gibt es nur beim Haendler)
        signale = dict(investition.signale(self.con, self.konfig, self.m))
        self.assertEqual(sorted(signale), sorted([BRATEN, FLEISCH, SPIESS, HAPPEN]))
        self.assertIn(FLEISCH, dict(marktdaten.signale(self.con, self.konfig, self.m)))

    def test_orderbuch_wird_je_durchlauf_einmal_gelesen(self):
        self.braten()
        z = marktdaten.uebersicht(self.con, self.m)[FLEISCH]
        buecher = {}
        mit = marktdaten.einkauf(self.con, self.m, z, 48, buecher=buecher)
        self.assertEqual(mit, marktdaten.einkauf(self.con, self.m, z, 48))
        self.assertEqual(list(buecher), [FLEISCH])
        gelesen = []
        echt = marktdaten.buch
        marktdaten.buch = lambda con, m, i: gelesen.append(i) or echt(con, m, i)
        try:
            self.lauf_inv()
        finally:
            marktdaten.buch = echt
        self.assertEqual(gelesen.count(FLEISCH), 1)

    # --- 3. Erfolgskontrolle -----------------------------------------------------------------------------------------

    def test_rechnungen_festhalten_und_ausgang(self):
        self.braten()
        self.assertEqual(invest_historie.halte(self.con, self.konfig, self.jetzt), 0)     # ungepruefte Marktdaten: nichts festhalten
        self.geprueft()
        self.assertEqual(invest_historie.halte(self.con, self.konfig, self.jetzt), 1)
        self.assertEqual(invest_historie.halte(self.con, self.konfig, self.jetzt + 60), 0)          # derselbe Marktstand: keine zweite Zeile
        z = self.con.execute("SELECT * FROM inv_rechnung").fetchall()
        self.assertEqual(len(z), 1)
        self.assertEqual((z[0]["zauber"], z[0]["quellzeit"], z[0]["n"], z[0]["stueck"], z[0]["kosten"], z[0]["einstand"], z[0]["mindestpreis"], z[0]["preis_markt"],
                          z[0]["urteil"], z[0]["status"], z[0]["geschaetzt"], z[0]["budget"], z[0]["methode"]),
                         (990101, STAND, 24, 24, 28800, 1200, 1263, 2999, "lohnt", "gewaehlt", 0, 30000, investition.METHODE))
        # noch keine 24 Stunden alt
        a = invest_historie.ausgang(self.con, self.konfig, self.jetzt)[0]
        self.assertEqual((a["status"], a["ergebnis"]), ("offen", None))
        # nach 24 Stunden ohne spaeteren Preis
        self.assertEqual(invest_historie.ausgang(self.con, self.konfig, STAND + 25 * STUNDE)[0]["status"], "ohne_daten")
        # spaeter standen 13 s, 13 s und 12 s da: zweimal von drei mindestens beim Mindestpreis von 12 s 63 c; Median 13 s
        self.spaeter(BRATEN, [1300, 1300, 1200])
        a = invest_historie.ausgang(self.con, self.konfig, STAND + 25 * STUNDE)[0]
        f24 = a["fenster"][0]
        self.assertEqual((f24["stunden"], f24["fertig"], f24["punkte"], f24["median"]), (24, True, 3, 1300))
        self.assertAlmostEqual(f24["anteil"], 2 / 3)
        self.assertEqual(f24["ergebnis"], 1299 * 24 - (1299 * 24 * 5) // 100 - 28800)       # 8 s 18 c uebrig
        self.assertEqual((a["status"], a["ergebnis"]), ("aufgegangen", 818))
        self.assertFalse(a["fenster"][1]["fertig"])
        v = invest_historie.verdichtung(self.con, self.konfig, STAND + 25 * STUNDE)
        self.assertEqual(v["je_rezept"][990101]["lohnt"], dict(faelle=1, aufgegangen=1, nicht=0, offen=0, ohne_daten=0))
        self.assertEqual(v["je_urteil"]["lohnt"]["aufgegangen"], 1)
        self.assertIn("Zu wenig Fälle", invest_historie.bilanz_text(v["je_rezept"][990101]["lohnt"]))
        # nach 48 Stunden zaehlt das laengere Fenster: Dort faellt der Preis auf 11 s, und die Rechnung geht nicht mehr auf
        self.spaeter(BRATEN, [1100] * 6, ab=STAND + 24 * STUNDE)
        a = invest_historie.ausgang(self.con, self.konfig, STAND + 49 * STUNDE)[0]
        self.assertEqual((a["fenster"][1]["punkte"], a["fenster"][1]["median"], a["status"]), (9, 1100, "nicht_aufgegangen"))
        self.assertLess(a["ergebnis"], 0)

    def test_ein_fall_je_rezept_und_tag_und_trefferquote(self):
        self.braten()
        self.geprueft()
        invest_historie.halte(self.con, self.konfig, self.jetzt)
        tag = time.strftime("%Y-%m-%d", time.localtime(STAND))
        with self.con:                                                    # dieselbe Rechnung zum naechsten Marktstand desselben Tages
            self.con.execute("INSERT INTO inv_rechnung (markt_id, quellzeit, tag, zauber, rezept, produkt_id, n, stueck, kosten, einstand, mindestpreis, preis_markt, ueberschuss, "
                             "urteil, status, geschaetzt, budget, methode, bekannt_seit) SELECT markt_id, quellzeit+3600, tag, zauber, rezept, produkt_id, n, stueck, kosten, einstand, "
                             "mindestpreis, preis_markt, ueberschuss, urteil, status, geschaetzt, budget, methode, bekannt_seit FROM inv_rechnung")
        self.assertEqual(self.con.execute("SELECT COUNT(*), COUNT(DISTINCT tag) FROM inv_rechnung WHERE tag=?", (tag,)).fetchone()[:], (2, 1))
        spaet = STAND + 30 * STUNDE
        self.assertEqual(len(invest_historie.ausgang(self.con, self.konfig, spaet)), 1)   # ein Fall
        self.assertEqual(len(invest_historie.ausgang(self.con, self.konfig, spaet, alle=True)), 2)
        # fuenf weitere Tage: an vier davon ging es spaeter auf. Es zaehlt das laengste abgelaufene Fenster (24, 48 oder 72 Stunden)
        with self.con:
            for i in range(1, 6):
                q = STAND - i * 86400
                self.con.execute("INSERT INTO inv_rechnung (markt_id, quellzeit, tag, zauber, rezept, produkt_id, n, stueck, kosten, einstand, mindestpreis, preis_markt, ueberschuss, "
                                 "urteil, status, geschaetzt, budget, methode, bekannt_seit) VALUES (?,?,?,990101,'Testbraten',?,24,24,?,1200,1263,2999,39578,'lohnt','gewaehlt',0,30000,'t',?)",
                                 (self.m["id"], q, time.strftime("%Y-%m-%d", time.localtime(q)), BRATEN, 40000 if i == 1 else 28800, q))
                self.spaeter(BRATEN, [1400], ab=q + STUNDE)                           # spaeter standen 14 s da; nur der teure Einkauf von gestern (4 g) geht damit nicht auf
        self.spaeter(BRATEN, [1400], ab=STAND + STUNDE)
        v = invest_historie.verdichtung(self.con, self.konfig, spaet)
        z = v["je_rezept"][990101]["lohnt"]
        self.assertEqual((z["faelle"], z["aufgegangen"], z["nicht"]), (6, 5, 1))
        self.assertEqual(invest_historie.bilanz_text(z), "Bisher 6 Rechnungen „geht auf“, davon 5 später aufgegangen (83 %).")
        self.assertEqual(v["je_rezept"][990101]["seit"], STAND - 5 * 86400)
        # die Karte traegt die Trefferquote
        self.jetzt = spaet
        x = self.lauf_inv()["rezepte"][0]
        self.assertEqual(x["bilanz"]["text"], invest_historie.bilanz_text(z))
        self.assertIn("davon 5 später aufgegangen", handelnseiten.seite_handeln(self.con, self.konfig, spaet, "t", "chancen", {}))

    def test_echte_buchungen_stehen_getrennt_daneben(self):
        self.braten()
        seit = STAND - 86400
        with self.con:
            for art, item, menge, preis, zeit in (("kauf", FLEISCH, 20, 450, STAND - 3600), ("kauf", FLEISCH, 10, 500, STAND - 7200), ("kauf", FLEISCH, 99, 1, seit - 60),
                                                  ("verkauf", BRATEN, 4, 2800, STAND - 600)):
                self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, doppel, quantity, bekannt_seit) "
                                 "VALUES ('t',?,?,1,?,'x','Rob',?,'Auction',0,?,?)", (art, "i:%d" % item, preis, zeit, menge, STAND))
        d = invest_historie.buchungen_danach(self.con, BRATEN, [FLEISCH, GEWUERZ], seit)
        self.assertEqual(d["kaeufe"], dict(buchungen=2, stueck=30, kupfer=20 * 450 + 10 * 500))      # der Kauf von vor der ersten Rechnung zaehlt nicht
        self.assertEqual(d["verkaeufe"], dict(buchungen=1, stueck=4, kupfer=4 * 2800))
        self.assertIn("Ob das zusammengehört, ist nicht belegt", marktseiten._danach_html(d))
        self.assertEqual(marktseiten._danach_html(invest_historie.buchungen_danach(self.con, SPIESS, [], seit)), "")

    def test_datenbank_ohne_die_tabelle(self):
        self.braten()
        self.geprueft()
        with self.con:
            self.con.execute("DROP TABLE inv_rechnung")
        d = self.lauf_inv()                                               # der Lesepfad laeuft, die Erfolgskontrolle ist leer
        self.assertEqual((d["erfolg"], d["erfolg_faelle"], d["rezepte"][0]["bilanz"]["zaehler"]), ({}, 0, None))
        self.assertEqual(invest_historie.ausgang(self.con, self.konfig, self.jetzt), [])
        self.assertIn("Noch keine entschiedenen Fälle", handelnseiten.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {}))
        self.assertEqual(invest_historie.halte(self.con, self.konfig, self.jetzt), 1)     # beim Festhalten wird das Schema nachgezogen
        self.assertIn("inv_rechnung", dbm.SCHEMA)

    # --- 4. Wochentage -----------------------------------------------------------------------------------------------

    def tag(self, item_id, tag_im_november, preis, punkte=12):
        with self.con:
            for h in range(6, 6 + punkte):
                zeit = int(time.mktime((2026, 11, tag_im_november, h, 0, 0, 0, 0, -1)))
                self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, herkunft, bekannt_seit) VALUES (?,?,'h',?,?,'historie',?)",
                                 (self.m["id"], item_id, zeit, preis, zeit))

    def test_wochentag_ist_erst_mit_drei_tagen_ein_muster(self):
        self.ware(BRATEN, "Testbraten")
        self.assertIsNone(investition.wochentage(self.con, self.m, BRATEN))
        for t in range(9, 23):                                            # zwei Wochen, 9. bis 22.11.2026; Freitag ist der 13. und der 20.
            self.tag(BRATEN, t, 1300 if t in (13, 20) else 1000)
        self.tag(BRATEN, 23, 5000, punkte=5)                              # ein Tag mit zu wenigen Punkten zaehlt nicht
        w = investition.wochentage(self.con, self.m, BRATEN)
        self.assertEqual((w["tage"], w["median"], [x["name"] for x in w["je"]]), (14, 1000, list(investition.WOCHENTAGE)))
        fr = w["je"][4]
        self.assertEqual((fr["n"], round(fr["prozent"]), fr["streuung"], fr["muster"]), (2, 30, 0.0, False))        # zwei Freitage: Hypothese
        self.tag(BRATEN, 6, 1300)                                         # der dritte Freitag
        w = investition.wochentage(self.con, self.m, BRATEN)
        fr = w["je"][4]
        self.assertEqual((fr["n"], round(fr["prozent"]), fr["muster"]), (3, 30, True))
        self.assertEqual([x["muster"] for x in w["je"] if x["tag"] != 4], [False] * 6)    # ohne Abweichung kein Muster
        text = importbericht.wochentag_text(dict(produkt=w, zutat=dict(name="Testfleisch", muster=None)))
        self.assertIn("Muster Fr +30 % (3 Tage)", text)
        self.assertIn("Testfleisch: noch kein voller Tag Preisverlauf", text)
        html = marktseiten._wochentage_html(dict(produkt=w, zutat=None), 15)
        self.assertIn("<b>Fr +30 % (3)</b>", html)
        # drei Tage, aber die Abweichung geht in der Streuung unter: kein Muster
        self.ware(SPIESS, "Testspiess")
        for t in range(2, 23):
            self.tag(SPIESS, t, {6: 1500, 13: 700, 20: 1100}.get(t, 1000))
        fr = investition.wochentage(self.con, self.m, SPIESS)["je"][4]
        self.assertEqual((fr["n"], round(fr["prozent"]), fr["muster"]), (3, 10, False))
        self.assertGreater(fr["streuung"], 10)

    def test_karte_traegt_wochentage(self):
        self.braten()
        for t in range(2, 23):
            self.tag(BRATEN, t, 3900 if t in (6, 13, 20) else 3000)
        x = self.lauf_inv()["rezepte"][0]
        self.assertTrue(x["wochentag"]["produkt"]["je"][4]["muster"])
        self.assertEqual(x["wochentag"]["zutat"]["name"], "Testfleisch")                 # die teuerste Zutat
        html = handelnseiten.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {})
        self.assertIn("<b>Fr +30 % (3)</b>", html)
        self.assertNotIn("davon Freitage", html)

    # --- 5. Budget gegen echtes Gold ---------------------------------------------------------------------------------

    def test_budget_gegen_gold(self):
        self.braten()
        d = self.lauf_inv()
        self.assertIsNone(d["gold"])
        self.assertIn("Kein Goldstand bekannt", marktseiten._investition_kopf(d))
        with self.con:
            for quelle, name, kupfer in (("syndicator", "Lager Dienst-PvP", 20000), ("tsm", "Lager Dienst-PvP", 19000), ("syndicator", "Tom Eiche-PvP", 900000)):
                self.con.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES (?,?,?,?,?)", (quelle, name, STAND - (10 if quelle == "tsm" else 0), kupfer, STAND))
        g = self.lauf_inv()["gold"]
        self.assertEqual((g["charakter"], g["kupfer"], g["festgelegt"], g["summe"]), ("Tom Eiche", 900000, False, 920000))       # ohne Angabe der reichste
        self.konfig.werte["investition"]["charakter"] = "Lager Dienst"
        d = self.lauf_inv()
        self.assertEqual((d["gold"]["charakter"], d["gold"]["kupfer"], d["gold"]["festgelegt"]), ("Lager Dienst", 20000, True))
        self.assertEqual(d["rezepte"][0]["n"], 24)                        # das Budget wird nicht von selbst gekuerzt
        self.assertIn("Das Budget liegt darüber", marktseiten._investition_kopf(d))
        self.assertIn("liegt über diesem Gold", "\n".join(importbericht.kopf_investition(d)))
        self.assertNotIn("Das Budget liegt darüber", marktseiten._investition_kopf(self.lauf_inv(budget=15000)))

    # --- Seite, Bericht, Einstellungen -------------------------------------------------------------------------------

    def test_seite_und_bericht_bleiben_darstellbar(self):
        self.braten()
        self.geprueft()
        invest_historie.halte(self.con, self.konfig, self.jetzt)
        html = handelnseiten.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {})
        # seit D-1 stehen Risiko, Wochentage und Herkunft in der Aufklappzeile statt unter einer eigenen Überschrift
        for text in ("Erfolgskontrolle", "Bleibt alles liegen", "kein Wochentag auswertbar", "Orderbuch, 2 Preisstufen", "1 noch keine 24 Stunden alt"):
            self.assertTrue(text in html, text)
        self.assertNotRegex(html, r"(src|href|action)=[\"']?(https?:)?//")
        self.assertNotRegex(seiten.ohne_skript(html), r"<script")
        d = importbericht.baue(self.con, self.konfig, self.jetzt)
        json.dumps(d["investition"])
        md = importbericht.bericht_md(d)
        self.assertIn("### Erfolgskontrolle früherer Rechnungen", md)
        self.assertIn("| „geht auf“ | 0 | 0 | 0 | 1 | 0 |", md)             # eine Rechnung, noch keine 24 Stunden alt
        importbericht.schreibe(self.con, self.konfig, self.jetzt)

    def test_einstellungen(self):
        text = hilfe.grund_text() + "[investition]\n"
        k = konfigm.aus_text(text)
        self.assertEqual((k["investition"]["raid_zuerst"], k["investition"]["eigene_rezepte"], k["investition"]["kandidaten_hoechstens"], k["investition"]["charakter"]), (True, True, 40, ""))
        for falsch in ("raid_zuerst = 'ja'\n", "eigene_rezepte = 1\n", "kandidaten_hoechstens = -1\n", "charakter = 5\n"):
            with self.assertRaises(konfigm.KonfigFehler, msg=falsch):
                konfigm.aus_text(text + falsch)


def load_tests(loader, tests, pattern):
    """Nur die Tests dieser Datei: Die geerbten Faelle von Durchlauf laufen schon in tests.test_investition."""
    eigene = [n for n in loader.getTestCaseNames(Ausbau) if n in Ausbau.__dict__]
    return unittest.TestSuite(Ausbau(n) for n in eigene)


if __name__ == "__main__":
    unittest.main()
