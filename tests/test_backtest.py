"""Backtest der Wirtschaftsengine (handel\\auswertung\\engine\\backtest.py): kein Blick nach vorn, gekuerzter Horizont, Verkauf durch den
Absatz begrenzt, Basislinien, Kennzahlen auf einer kleinen kuenstlichen Preisreihe mit bekannter Antwort. Frische Datenbank unter tests\\tmp.
Geldbetraege in Kupfer.
"""

import unittest

from handel.auswertung.engine import backtest as bt

from tests import hilfe

T0 = 1796000000
TAG = 86400
STD = 3600
ORB = "i:12811"
LEER = dict(kb=0, f=0, ks=0, xs=0, xh=0, b=0, ys=0, yh=0)


def plan(**x):
    return dict(LEER, **x)


class Basis(unittest.TestCase):
    """Ein Item (Orb, Haendler 1 s), 10 Stueck ab T0 - 20 Tage. Preisreihe je Test: preise(f) mit f(zeit) -> Preis."""

    def setUp(self):
        from handel.sammler import oeffentlich
        self.con, self.k, self.ordner = hilfe.neue_db("backtest")
        self.k.werte["engine"] = dict(self.k.werte["engine"], einheiten=[ORB])
        q = self.k["quellen"]
        kennung = "%s-%d-%d" % (q["region"], q["ruleset"], q["haus"])
        with self.con:
            self.mid = self.con.execute("INSERT INTO oeff_markt (anbieter, schluessel, kennung, name, geprueft, bekannt_seit) VALUES (?,?,?,?,?,?)",
                                        (oeffentlich.ANBIETER, kennung, kennung, "Test", T0 - 40 * TAG, T0 - 40 * TAG)).lastrowid
            self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (12811, ?)", (ORB,))
            self.con.execute("INSERT INTO item (item_nr, name, vendor_sell, erste_sichtung, letzte_sichtung) VALUES (12811, 'Righteous Orb', 100, ?, ?)", (T0, T0))
            a = self.con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_mtime, bekannt_seit, plaetze) "
                                 "VALUES ('syndicator','Tom Eiche-PvP','x',?,?,10)", (T0 - 20 * TAG, T0 - 20 * TAG)).lastrowid
            self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item, menge) VALUES (?,1,'taschen',?,10)", (a, ORB))

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def preise(self, f, von=T0 - 20 * TAG, bis=T0, bekannt=None, menge=50):
        """Stundenpunkte und Tagespunkte nach f(zeit). bekannt: fester bekannt_seit (wie die nachgeholte Historie), sonst die Zeit."""
        with self.con:
            t = von
            while t <= bis:
                self.con.execute("INSERT OR REPLACE INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, menge, herkunft, bekannt_seit) "
                                 "VALUES (?,12811,'h',?,?,?,?,'uebersicht',?)", (self.mid, t, f(t), f(t), menge, bekannt if bekannt is not None else t))
                if (t - von) % TAG == 0:
                    self.con.execute("INSERT OR REPLACE INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, herkunft, bekannt_seit) "
                                     "VALUES (?,12811,'d',?,?,?,'historie',?)", (self.mid, t, f(t), f(t), bekannt if bekannt is not None else t + TAG))
                t += STD

    def entscheidung(self, t, wirkung, alternativen, urteil="sicher", zweitbeste=None, wesentlich=5000, akt=None, vpt=None):
        """Eine Entscheidung von Hand im Format von engine.rechne (nur die Felder, die bewerte liest)."""
        akt = akt or bt.Verlauf(self.con, self.mid).preis(ORB, t)
        alt = [dict(name=n, wert=w, plan=p, mix=[], ausgeschlossen=None) for n, (w, p) in alternativen.items()]
        w, p = alternativen[wirkung]
        return dict(einheit=ORB, zeit=t, bis=t, horizont_bis=t + 7 * TAG, wirkung=wirkung, aktion=wirkung, urteil=urteil, kopf=wirkung,
                    zweitbeste=zweitbeste, qualitaet="ok", wert=w, plan=p, mix=[], alternativen=alt, wesentlich=wesentlich, sigma=1000,
                    schluessel_item=ORB, eingaben=dict(preise={ORB: dict(name="Orb", akt=akt, e_h=akt, sigma=1000, H=100, chance=1.0, vpt=vpt,
                                                                          zeit=t, stand_bis=t, qualitaet="ok")},
                                                       bestand={ORB: dict(bestand=10, bedarf=0, aufnahmen=[])}, gold_zeit=None))

    def bewerte(self, d, daten_ende=T0, anteil=0.1):
        e = dict(kennung=ORB, art="item", name="Orb", item=ORB, zutaten=[])
        return bt.bewerte(self.con, bt.Verlauf(self.con, self.mid), e, d, daten_ende, anteil, dict(aufnahme={}, gold=None))


class KeinVorgriff(Basis):

    def test_spaetere_daten_aendern_fruehere_entscheidungen_nicht(self):
        self.preise(lambda t: 100000)
        von, bis = T0 - 12 * TAG, T0 - 10 * TAG
        vorher = bt.lauf(self.con, self.k, von, bis, schritt=6 * STD)
        s1 = vorher["einheiten"][ORB]["schritte"]
        self.assertEqual(len(s1), 9)
        self.assertEqual(vorher["gesamt"]["vorgriff"], 0)
        # Ein Preissturz ab der Mitte (und alles danach): Schritte davor duerfen nichts davon wissen, die Bewertung im Nachhinein schon
        mitte = T0 - 11 * TAG
        self.preise(lambda t: 1000, von=mitte + STD, bis=T0)
        nachher = bt.lauf(self.con, self.k, von, bis, schritt=6 * STD)
        s2 = nachher["einheiten"][ORB]["schritte"]
        for a, b in zip(s1, s2):
            if a["t"] < mitte:
                self.assertEqual((a["wirkung"], a["urteil"], a["erwartet"]), (b["wirkung"], b["urteil"], b["erwartet"]), a["t"])
                self.assertEqual(a["preis"][ORB]["akt"], b["preis"][ORB]["akt"])
                self.assertNotEqual(a["sim"], b["sim"])                   # der Ausgang sieht den Sturz
        spaeter = [b for b in s2 if b["t"] > mitte + 2 * STD]
        self.assertTrue(spaeter and all(b["preis"][ORB]["akt"] == 1000 for b in spaeter))
        self.assertEqual(nachher["gesamt"]["vorgriff"], 0)

    def test_streng_nur_was_bekannt_war(self):
        # Die Historie kam erst zu T0 (wie die Nachholung am 29.11.): streng sieht die Engine vorher nichts, rekonstruiert schon
        self.preise(lambda t: 100000, bekannt=T0)
        t = T0 - 10 * TAG
        streng = bt.lauf(self.con, self.k, t, t, wissen="bekannt")["einheiten"][ORB]["schritte"][0]
        rek = bt.lauf(self.con, self.k, t, t, wissen="zeit")["einheiten"][ORB]["schritte"][0]
        self.assertNotIn(ORB, streng["preis"])                             # kein Preis bekannt
        self.assertEqual(rek["preis"][ORB]["akt"], 100000)
        self.assertEqual(rek["vorgriff"], [])
        # Die TEMP-Views sind danach wieder weg
        self.assertIsNone(self.con.execute("SELECT name FROM sqlite_temp_master WHERE type='view'").fetchone())

    def test_bestand_vor_der_ersten_aufnahme_ist_annahme(self):
        self.preise(lambda t: 100000)
        with self.con:
            self.con.execute("UPDATE bestand_aufnahme SET bekannt_seit=?", (T0 - 5 * TAG,))
        e = bt.lauf(self.con, self.k, T0 - 6 * TAG, T0 - 4 * TAG, schritt=TAG)
        s = e["einheiten"][ORB]["schritte"]
        self.assertEqual([r["bestand_angenommen"] for r in s], [True, False, False])
        self.assertTrue(any("Bestand vor der ersten" in a for a in e["annahmen"]))


class Horizont(Basis):

    def test_gekuerzter_horizont_markiert(self):
        self.preise(lambda t: 100000)
        e = bt.lauf(self.con, self.k, T0 - 9 * TAG, T0 - 3 * TAG, schritt=3 * TAG)
        s = e["einheiten"][ORB]["schritte"]
        self.assertEqual([r["gekuerzt"] for r in s], [False, True, True])
        self.assertEqual([r["tage"] for r in s], [7.0, 6.0, 3.0])
        self.assertEqual(s[1]["ende"], T0)
        m = e["gesamt"]
        self.assertEqual((m["voll"], m["gekuerzt"]), (1, 2))
        self.assertGreater(e["laufzeit"]["entscheidungen"], 0)


class Simulation(Basis):

    def test_verkauf_durch_absatz_begrenzt(self):
        self.preise(lambda t: 100000)
        v = bt.Verlauf(self.con, self.mid, absatz="engine")
        pb = dict(akt=100000, vpt=10.0, chance=1.0, H=100)
        # 10 je Tag x 10 % = 1 Stueck je Tag: in 7 Tagen 7 von 100
        netto, n = bt.verkaufe(v, ORB, 100, T0 - 10 * TAG, T0 - 3 * TAG, pb, 0.1)
        self.assertEqual(n, 7)
        self.assertEqual(netto, 7 * (100000 - 1 - (100000 - 1) * 5 // 100))
        # gelistete Menge begrenzt die Verkaeufe je Tag (der Anbieter zaehlt Umlisten mit): 1000 je Tag, aber nur 50 gelistet -> 5 je Tag
        _, n = bt.verkaufe(v, ORB, 100, T0 - 10 * TAG, T0 - 3 * TAG, dict(pb, vpt=1000.0), 0.1)
        self.assertEqual(n, 35)
        # Ohne Absatzzahl: hoechstens 1 Stueck je Tag; ein halber Tag: mindestens 1 Stueck
        self.assertEqual(bt.verkaufe(v, ORB, 100, T0 - 10 * TAG, T0 - 7 * TAG, dict(pb, vpt=None), 0.1)[1], 3)
        self.assertEqual(bt.verkaufe(v, ORB, 100, T0 - 10 * TAG, T0 - 10 * TAG + 12 * STD, pb, 0.1)[1], 1)

    def test_verkauf_folgt_dem_echten_preis(self):
        self.preise(lambda t: 100000 if t < T0 - 9 * TAG else 50000)
        v = bt.Verlauf(self.con, self.mid, absatz="engine")
        pb = dict(akt=100000, vpt=10.0, chance=1.0, H=100)
        netto, n = bt.verkaufe(v, ORB, 2, T0 - 10 * TAG, T0 - 3 * TAG, pb, 0.1)
        self.assertEqual(n, 2)
        self.assertEqual(netto, (100000 - 1) - (100000 - 1) * 5 // 100 + (50000 - 1) - (50000 - 1) * 5 // 100)

    def test_basislinien_und_bekannte_antwort_steigender_preis(self):
        # Preis 5 g bis T0 - 10 Tage, dann linear auf 15 g bis T0 - 3 Tage: halten ist im Nachhinein richtig
        def f(t):
            s = T0 - 10 * TAG
            return 50000 if t <= s else min(150000, 50000 + (t - s) * 100000 // (7 * TAG))
        self.preise(f)
        t = T0 - 10 * TAG
        d = self.entscheidung(t, "verkaufen", dict(verkaufen=(450000, plan(xs=10)), halten=(400000, plan())), zweitbeste="halten", vpt=1000.0)
        r = self.bewerte(d)
        self.assertFalse(r["gekuerzt"])
        self.assertEqual(r["beste"], "halten")
        self.assertGreater(r["basis"]["immer_halten"], r["basis"]["immer_verkaufen"])
        self.assertEqual(r["sim"]["halten"], r["basis"]["immer_halten"])
        self.assertEqual(r["basis"]["immer_halten"], 10 * (150000 - 150000 * 5 // 100))     # 10 Stueck zum Endpreis nach Provision
        self.assertEqual(r["sim"]["verkaufen"], r["basis"]["immer_verkaufen"])
        self.assertFalse(r["treffer"])
        self.assertFalse(r["label_richtig"])                    # "sicher verkaufen" war falsch
        self.assertEqual(r["vorteil_erwartet"], 50000)
        self.assertLess(r["vorteil_real"], 0)
        self.assertFalse(r["richtung_richtig"])
        # Die Gegenprobe: halten gewaehlt
        r2 = self.bewerte(self.entscheidung(t, "halten", dict(verkaufen=(450000, plan(xs=10)), halten=(400000, plan())), zweitbeste="verkaufen", vpt=1000.0))
        self.assertTrue(r2["treffer"])
        self.assertTrue(r2["richtung_richtig"])
        m = bt.kennzahlen([r, r2])
        self.assertEqual((m["treffer"], m["bewertet"]), (0.5, 2))
        self.assertEqual(m["gegen_immer_halten"], int((r["gewaehlt_sim"] - r["basis"]["immer_halten"]) / 2))
        self.assertEqual(m["gegen_immer_verkaufen"], int((r2["gewaehlt_sim"] - r2["basis"]["immer_verkaufen"]) / 2))
        self.assertEqual(m["flattern"], 1)
        self.assertEqual(m["urteile"]["sicher"], dict(n=2, richtig=0.5, bewertet=2))
        self.assertEqual(m["beste_im_nachhinein"], {"halten": 2})

    def test_fallender_preis_verkaufen_richtig_und_egal_urteil(self):
        def f(t):
            s = T0 - 10 * TAG
            return 100000 if t <= s else max(50000, 100000 - (t - s) * 50000 // (3 * TAG))
        self.preise(f)
        t = T0 - 10 * TAG
        r = self.bewerte(self.entscheidung(t, "verkaufen", dict(verkaufen=(800000, plan(xs=10)), halten=(700000, plan())), zweitbeste="halten", vpt=1000.0))
        self.assertTrue(r["treffer"])
        self.assertEqual(r["beste"], "verkaufen")
        # "egal" (nichts) ist falsch, wenn der Unterschied im Nachhinein ueber der Wesentlichkeit liegt
        r2 = self.bewerte(self.entscheidung(t, "halten", dict(verkaufen=(800000, plan(xs=10)), halten=(790000, plan())), urteil="nichts",
                                            zweitbeste="verkaufen", vpt=1000.0))
        self.assertFalse(r2["label_richtig"])
        self.assertTrue(r2["treffer_tol"] is False)

    def test_kalibrierung_und_flattern(self):
        schritte = []
        for i, (w, e_, r_) in enumerate((("halten", 0, 0), ("verkaufen", 100, 120), ("halten", 0, -10), ("halten", 0, 5))):
            schritte.append(dict(t=i, wirkung=w, aktion=w, urteil="sicher", qualitaet="ok", gekuerzt=False, treffer=True, treffer_tol=True,
                                 gewaehlt_sim=1000 + r_, beste_sim=1000 + r_, basis=dict(immer_verkaufen=900, immer_halten=1000), vorteil_erwartet=e_,
                                 vorteil_real=r_, preis={}, label_richtig=True, rechnerisch_richtig=None, beste=w, vorgriff=[], belegt={},
                                 gehalten="halten", gehalten_aktion="halten", gehalten_sim=1000))
        m = bt.kennzahlen(schritte)
        self.assertEqual((m["flattern"], m["flattern_mit_hysterese"]), (2, 0))
        self.assertEqual(m["kalibrierung"]["n"], 4)
        self.assertEqual(m["kalibrierung"]["erwartet"], 25)
        self.assertEqual(m["kalibrierung"]["real"], 28)
        self.assertGreater(m["kalibrierung"]["korrelation"], 0.9)
        self.assertEqual(m["gegen_immer_verkaufen"], 128)


class Ende(Basis):

    def test_lauf_und_text(self):
        self.preise(lambda t: 100000 + (t // STD % 24) * 1000)
        e = bt.lauf(self.con, self.k, T0 - 9 * TAG, T0 - 8 * TAG, schritt=12 * STD)
        self.assertEqual(e["fehler"], [])
        s = e["einheiten"][ORB]["schritte"]
        self.assertEqual(len(s), 3)
        for r in s:
            self.assertEqual(set(r["basis"]), {"immer_verkaufen", "immer_halten"})
            self.assertIsNotNone(r["basis"]["immer_halten"])
            self.assertIn("gehalten", r)
        t = bt.text(e)
        self.assertIn("Righteous Orb", t)
        self.assertIn("Treffer", t)
        # nur lesend: keine Entscheidung gespeichert
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM entscheidung").fetchone()[0], 0)

    def test_befehl(self):
        import contextlib
        import io
        import json
        from handel import __main__ as hm
        self.preise(lambda t: 100000)
        self.con.commit()
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            rc = hm.befehl_backtest(self.k, ["--von", str(T0 - 9 * TAG), "--bis", str(T0 - 9 * TAG + 6 * STD), "--schritt", "3",
                                             "--db", str(self.k.db_pfad), "--json", "--engine", "lambda=0.25"])
        self.assertEqual(rc, 0)
        e = json.loads(aus.getvalue())
        self.assertEqual(len(e["einheiten"][ORB]["schritte"]), 3)
        self.assertEqual(e["einstellungen"]["lambda"], 0.25)
        # die neuen Einstellungen des Backtest-Abgleichs gehen durch
        self.assertEqual(e["einstellungen"]["anteil_absatz_zukauf"], 0.05)
        self.assertEqual(e["einstellungen"]["wesentlich_kupfer_auto"], 10000)
        self.assertEqual(e["einstellungen"]["wette_max_einsatz_kupfer"], 250000)


class Abgleich(Basis):
    """Backtest-Abgleich 1.12.2026: Im fallenden Markt hebt der Langzeitwert die Erwartung nicht (Righteous Orb), und der Absatz ist
    hoechstens die gelistete Menge, auch wenn der Anbieter mehr meldet."""

    def test_fallender_markt_erwartung_nicht_ueber_heute(self):
        def f(t):
            return 170000 - (t - (T0 - 20 * TAG)) * 100000 // (20 * TAG)       # 17 g -> 7 g in 20 Tagen
        self.preise(f)
        with self.con:
            self.con.execute("INSERT INTO oeff_kennzahl (markt_id, item_id, zeit, market_value, historical_value, trend_pct, days_seen, sold_per_day, "
                             "bekannt_seit) VALUES (?,12811,?,?,?,?,14,615.0,?)", (self.mid, T0 - 2 * TAG, 90000, 150000, -25.0, T0 - 2 * TAG))
        e = bt.lauf(self.con, self.k, T0 - TAG, T0 - TAG, schritt=STD)
        self.assertEqual(e["fehler"], [])
        r = e["einheiten"][ORB]["schritte"][0]
        p = r["preis"][ORB]
        self.assertLess(p["e_h"], p["akt"])                                      # vorher 0,5 akt + 0,3 mv + 0,2 lang: deutlich darueber
        self.assertLessEqual(p["vpt"], 50)                                       # 615 je Tag vom Anbieter, gelistet 50
        self.assertLess(r["wesentlich"], 10000)                                  # eingetragene Einheit: max(50 s, 2 %), nicht 1 g


if __name__ == "__main__":
    unittest.main()
