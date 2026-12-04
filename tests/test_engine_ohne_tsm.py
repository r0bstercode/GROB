"""Wirtschaftsengine ohne TSM (Paket B, doku\\Autonomie-Marktquelle-2026-12-01.md Abschnitt 6): Absatz geeicht, Chance aus der
geschaetzten Quote, Datenstand je Entscheidung, Reihung der Wetten nach Datenstand, Massenabfrage im Kontext. Mit TSM rechnet das
Preisbild wie vorher."""

import unittest

from handel.auswertung import datenstand, engine, lager, rechnen
from handel.auswertung import marktquelle as mq
from handel.auswertung.engine import entscheide as ent
from handel.auswertung.engine import preise, umfang

from tests import hilfe
from tests.test_engine import alternative, bild, d_von, eintrag, fall_kette, fall_item, ke
from tests.test_marktquelle import fuelle_tsm, kennzahl, oeff_markt, oeff_punkt, oeff_stand

T0 = 1796000000
TAG = 86400
EGG = "i:12286"                 # langsam: 2,04 Verkaeufe am Tag (Anbieter, roh) auf 10 Angebote


class MitDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("engine_ohne_tsm")
        hilfe.feste_uhr(self, T0)                    # feste Testdaten um T0: Alter der Staende nicht gegen die echte Uhr
        self.k.werte["engine"] = dict(self.k.werte["engine"], einheiten=[EGG])
        with self.con:
            self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (12286, ?)", (EGG,))
            self.con.execute("INSERT INTO item (item_nr, name, quality, vendor_sell, erste_sichtung, letzte_sichtung) VALUES (12286, 'Eggscilloscope Prototype', 2, 500, ?, ?)",
                             (T0, T0))
            self.mid = oeff_markt(self.con, self.k)
            oeff_stand(self.con, self.mid, T0 - 600)
            oeff_punkt(self.con, self.mid, 12286, T0 - 600, 40000, menge=10, p10=42000)
            kennzahl(self.con, self.mid, 12286, T0 - 600, 45000, 50000, 2.04)
            a = self.con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_mtime, bekannt_seit, plaetze) "
                                 "VALUES ('syndicator','Tom Eiche-PvP','x',?,?,10)", (T0 - 3600, T0 - 3600)).lastrowid
            self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item, menge) VALUES (?,1,'taschen',?,4)", (a, EGG))

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def bild(self):
        tsm = lager.Markt(self.con, self.k)
        return preise.preisbild(self.con, self.k, EGG, T0, tsm=tsm, m=None), tsm

    def test_ohne_tsm_absatz_geeicht_chance_aus_quote(self):
        pb, tsm = self.bild()
        self.assertTrue(tsm.quelle.ohne_tsm_von_selbst)            # kein TSM-Stand: ohne Schalter ohne TSM
        # Absatz: die geeichte Zahl (2,04 / 6,6), nicht der rohe Anbieterwert (2,04) und nicht die gelistete Menge
        self.assertAlmostEqual(pb["vpt"], round(2.04 / mq.KALIB_VPT, 3))
        # Chance aus der geschaetzten Quote (2 Verkaeufe auf 10 Angebote: 0,083 -> 17 %), nicht fest 67 %
        self.assertEqual(pb["chance"], rechnen.chance(0.083))
        self.assertNotEqual(pb["chance"], preise.CHANCE_ERSATZ)
        self.assertTrue(any("TSM fehlt" in a and "Verkaufszahl" in a for a in pb["annahmen"]))
        self.assertTrue(any("Verkaufschance geschätzt" in a for a in pb["annahmen"]))
        self.assertEqual(pb["datenstand"], datenstand.EINGESCHRAENKT)
        self.assertTrue(pb["datenstand_grund"])

    def test_mit_tsm_wie_vorher(self):
        with self.con:
            fuelle_tsm(self.con, T0 - 1800, items={12286: (40000, 10, 41000, 44000, 47000, 46000, 4000, 350)})
        tsm = lager.Markt(self.con, self.k, bis=None)
        tsm.quelle.jetzt = T0                                        # Frische zum Testzeitpunkt (lager.Markt nimmt die Uhr)
        pb = preise.preisbild(self.con, self.k, EGG, T0, tsm=tsm, m=None)
        self.assertFalse(tsm.quelle.erweitern)
        self.assertEqual(tsm.werte_von(EGG)["vpt"].herkunft, "tsm")
        # wie vor Paket B: das Kleinste aus Anbieter (roh 2,04), gelisteter Menge (10) und TSM (4,0); Chance aus der TSM-Quote
        self.assertAlmostEqual(pb["vpt"], 2.04)
        self.assertEqual(pb["chance"], rechnen.chance(0.35))
        self.assertFalse([a for a in pb["annahmen"] if "TSM fehlt" in a])
        self.assertEqual((pb["datenstand"], pb["datenstand_grund"]), (datenstand.VOLL, None))

    def test_rechne_traegt_datenstand_ohne_fingerabdruck(self):
        d = engine.rechne(self.con, self.k, T0, EGG)
        self.assertEqual(d["datenstand"], datenstand.EINGESCHRAENKT)
        self.assertTrue(d["datenstand_grund"])
        stand = d["eingaben"]["datenstand"]
        self.assertEqual((stand["zustand"], stand["grund"]), (d["datenstand"], d["datenstand_grund"]))
        self.assertIn(EGG, stand["je_item"])
        ohne = dict(d["eingaben"])
        ohne.pop("datenstand")
        self.assertEqual(engine.fingerabdruck(ohne, engine.einstellungen(self.k)), d["fingerabdruck"])

    def test_offene_kennt_datenstand(self):
        e = engine.lauf(self.con, self.k, T0)
        self.assertEqual(e["fehler"], [])
        offen = engine.offene(self.con, self.k, T0 + 60)
        self.assertIn(EGG, offen)
        self.assertEqual(offen[EGG]["datenstand"], datenstand.EINGESCHRAENKT)
        self.assertTrue(offen[EGG]["datenstand_grund"])

    def test_kontext_massenabfrage(self):
        with self.con:
            for nr in range(3000, 3040):
                self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?, ?)", (nr, "i:%d" % nr))
                for h in range(0, 3 * 24, 6):
                    oeff_punkt(self.con, self.mid, nr, T0 - 600 - h * 3600, 100 + nr, menge=10)
                kennzahl(self.con, self.mid, nr, T0 - 600, 200, 200, 3.0)
        k = engine.kontext(self.con, self.k, T0)
        items = ["i:%d" % nr for nr in range(3000, 3040)]
        k.vorladen(items)
        abfragen = []
        self.con.set_trace_callback(abfragen.append)
        try:
            werte = [k.werte(i) for i in items]
        finally:
            self.con.set_trace_callback(None)
        self.assertEqual(abfragen, [])                               # nach vorladen keine Einzelabfrage je Item
        self.assertEqual(werte[0]["vpt"].herkunft, "oeffentlich")


class OhneDatenbank(unittest.TestCase):
    def test_datenstand_der_entscheidung_schwaechstes_item(self):
        R, P = "i:13755", "i:13928"
        pb = {R: bild(R, "Raw Winter Squid", 900, H=6), P: bild(P, "Grilled Squid", 2500, H=10)}
        pb[R].update(datenstand=datenstand.VOLL, datenstand_grund=None)
        pb[P].update(datenstand=datenstand.EINGESCHRAENKT, datenstand_grund="Verkaufschance geschätzt: keine Verkaufszahlen der Region (TSM fehlt)")
        d = ent.entscheide(fall_kette(R, P, [(R, 1)], {R: eintrag(R, 20)}), pb, ke())
        self.assertEqual(d["datenstand"], datenstand.EINGESCHRAENKT)
        self.assertEqual(d["datenstand_grund"], "Grilled Squid: Verkaufschance geschätzt: keine Verkaufszahlen der Region (TSM fehlt)")
        # ein Item: Grund ohne Namen; feste Bilder ohne Datenstand (alte Tests): None
        d = ent.entscheide(fall_item(P, 5), {P: pb[P]}, ke())
        self.assertEqual(d["datenstand_grund"], "Verkaufschance geschätzt: keine Verkaufszahlen der Region (TSM fehlt)")
        d = ent.entscheide(fall_item(R, 5), {R: bild(R, "Raw Winter Squid", 900, H=6)}, ke())
        self.assertEqual((d["datenstand"], d["datenstand_grund"]), (None, None))
        self.assertIsNotNone(alternative(d, "verkaufen"))

    def test_wetten_eingeschraenkt_ruecken_nicht_ueber_gleichwertige_volle(self):
        def wette(kenn, gewinn, stand):
            d = d_von(kenn, "wette", "kaufen_jetzt", "sicher", [dict(teil="kaufen_jetzt", item=kenn, menge=5, grenze=1000, einsatz=100000)],
                      gewaehlt=dict(gewinn=gewinn, einsatz=100000, max_verlust=90000))
            d["datenstand"] = stand
            return d
        ent_ = {"i:1": wette("i:1", 52000, datenstand.EINGESCHRAENKT),       # 4 % mehr Gewinn, aber geschaetzte Daten
                "i:2": wette("i:2", 50000, datenstand.VOLL),
                "i:3": wette("i:3", 90000, datenstand.EINGESCHRAENKT)}      # deutlich besser: bleibt vorn
        gewaehlt = lambda z: sorted(k for k, d in z.items() if d.get("wette"))
        # mit TSM und den Vorgaben: wie bisher nur nach Gewinn je Gold
        self.assertEqual(gewaehlt(umfang.zustaendig(ent_, {}, set(), ke(wetten=2), 10 ** 9)), ["i:1", "i:3"])
        # ohne TSM (nach_datenstand): die gleichwertige volle Wette geht vor
        self.assertEqual(gewaehlt(umfang.zustaendig(ent_, {}, set(), ke(wetten=2), 10 ** 9, nach_datenstand=True)), ["i:2", "i:3"])
        self.assertEqual(gewaehlt(umfang.zustaendig(ent_, {}, set(), ke(wetten=1), 10 ** 9, nach_datenstand=True)), ["i:3"])


if __name__ == "__main__":
    unittest.main()
