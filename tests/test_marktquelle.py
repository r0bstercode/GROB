"""Marktquelle (VT7e): Rangfolge der Quellen, TSM da = heutige Werte, ohne TSM oeffentliche Werte mit Kennzeichen, nichts da = 'fehlt',
Massenabfrage ohne N+1."""

import unittest

from handel.auswertung import lager, marktquelle as mq, rechnen
from tests import hilfe

T0 = 1796000000
TAG = 86400
REALM, REGION = "PvP-Horde", "Forever-EU"


def tsm_stand(con, tag, markt, zeit, tabelle, spalten, werte):
    """Ein ausgewerteter Stand der Preisdatei mit Werten {item_nr: tuple(spalten)}."""
    roh = con.execute("INSERT INTO roh (art, tag, markt, download_time, sha256, laenge, daten, bekannt_seit) VALUES ('preis',?,?,?,?,0,x'',?)",
                      (tag, markt, zeit, "%s%d" % (tag, zeit), zeit)).lastrowid
    sid = con.execute("INSERT INTO stand (tag, markt, download_time, roh_id, takt, pruefung, ausgewertet, abweichend, bekannt_seit) "
                      "VALUES (?,?,?,?,'stunde','ok',1,0,?)", (tag, markt, zeit, roh, zeit)).lastrowid
    for nr, w in werte.items():
        con.execute("INSERT INTO %s (stand_id, item_nr, %s) VALUES (?,?,%s)" % (tabelle, ", ".join(spalten), ",".join("?" * len(spalten))), (sid, nr) + tuple(w))
    return sid


def fuelle_tsm(con, zeit, zeit_tag=None, items=None):
    """TSM-Werte fuer i:100 (und weitere items {nr: (min, n, akt, mv14, h60, rmv, vpt_t, vq_t)})."""
    zeit_tag = zeit_tag if zeit_tag is not None else zeit
    items = items or {100: (9000, 12, 9500, 10000, 11000, 10500, 4000, 350)}
    tsm_stand(con, "AUCTIONDB_NON_COMMODITY_DATA", REALM, zeit, "preis_stunde", ("min_buyout", "num_auctions", "mv_recent"), {k: v[0:3] for k, v in items.items()})
    tsm_stand(con, "AUCTIONDB_NON_COMMODITY_SCAN_STAT", REALM, zeit, "markt_stunde", ("market_value",), {k: v[3:4] for k, v in items.items()})
    tsm_stand(con, "AUCTIONDB_NON_COMMODITY_HISTORICAL", REALM, zeit_tag, "preis_tag", ("historical",), {k: v[4:5] for k, v in items.items()})
    tsm_stand(con, "AUCTIONDB_REGION_STAT", REGION, zeit_tag, "preis_tag", ("region_market_value",), {k: v[5:6] for k, v in items.items()})
    tsm_stand(con, "AUCTIONDB_REGION_SALE", REGION, zeit_tag, "preis_tag", ("region_sale", "region_sold_per_day_t", "region_sale_percent_t"),
              {k: (v[3], v[6], v[7]) for k, v in items.items()})


def oeff_markt(con, k):
    from handel.sammler import oeffentlich
    q = k["quellen"]
    kennung = "%s-%d-%d" % (q["region"], q["ruleset"], q["haus"])
    return con.execute("INSERT INTO oeff_markt (anbieter, schluessel, kennung, name, geprueft, bekannt_seit) VALUES (?,?,?,?,?,?)",
                       (oeffentlich.ANBIETER, kennung, kennung, "Test", T0 - 30 * TAG, T0 - 30 * TAG)).lastrowid


def oeff_stand(con, mid, zeit):
    con.execute("INSERT INTO oeff_stand (markt_id, quellzeit, bekannt_seit, items, vollstaendig, methode) VALUES (?,?,?,1,1,'t')", (mid, zeit, zeit))


def oeff_punkt(con, mid, item, zeit, preis, menge=10, p10=None):
    con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, median_unit, menge, auktionen, herkunft, bekannt_seit) "
                "VALUES (?,?,'h',?,?,?,?,?,?,'uebersicht',?)", (mid, item, zeit, preis, p10 or preis, preis, menge, menge, zeit))


def kennzahl(con, mid, item, zeit, mv, hv, spd, tage=14):
    con.execute("INSERT INTO oeff_kennzahl (markt_id, item_id, zeit, market_value, historical_value, trend_pct, days_seen, sold_per_day, bekannt_seit) "
                "VALUES (?,?,?,?,?,0,?,?,?)", (mid, item, zeit, mv, hv, tage, spd, zeit))


class Grundlagen(unittest.TestCase):
    def test_rechenbausteine(self):
        tage = {(T0 // TAG) - d: 100 for d in range(14)}
        self.assertEqual(mq.normalpreis_14(tage, T0), 100)
        tage[T0 // TAG] = 240                 # heute zaehlt 14 von 105 Gewichten
        self.assertEqual(mq.normalpreis_14(tage, T0), round((14 * 240 + 91 * 100) / 105))
        self.assertEqual(mq.langzeit_60({1: 10, 2: 20}, 3 * TAG), 15)
        self.assertEqual(mq.verschwunden_je_tag([(0, 10), (3600, 7), (7200, 9), (TAG, 9)]), 3.0)
        self.assertIsNone(mq.verschwunden_je_tag([(0, 10)]))
        self.assertEqual(mq.vq_aus_absatz(0.5), 0.06)
        self.assertEqual(mq.vq_aus_absatz(5000), 0.59)
        # mit Angeboten feiner (Paket B): langsames Item mit vielen Angeboten vorsichtiger, ohne Zelle oder Angebote das Band
        self.assertEqual(mq.vq_aus_absatz(2.04), 0.12)
        self.assertEqual(mq.vq_aus_absatz(2.04, 10), 0.083)          # Eggscilloscope Prototype: TSM 0,021
        self.assertLess(rechnen.chance(mq.vq_aus_absatz(2.04, 10)), rechnen.chance(mq.vq_aus_absatz(2.04)))
        self.assertEqual(mq.vq_aus_absatz(2.04, 1), 0.189)            # 2 Verkaeufe auf ein Angebot: es geht weg
        self.assertEqual(mq.vq_aus_absatz(5.0, 500), 0.20)            # Zelle (2, 0) zu klein: Band
        self.assertEqual(mq.vq_aus_absatz(2.04, 0), 0.12)
        self.assertEqual(mq.item_id("i:123::1:2"), 123)
        self.assertIsNone(mq.item_id("x"))
        self.assertEqual(mq.Wert(None, "tsm", "gemessen").guete, "fehlt")


class MitDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("marktquelle")
        hilfe.feste_uhr(self, T0)                    # feste Testdaten um T0: Alter der Staende nicht gegen die echte Uhr
        with self.con:
            for nr in (100, 200, 300, 400):
                self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?, ?)", (nr, "i:%d" % nr))
                self.con.execute("INSERT INTO item (item_nr, name, vendor_sell, erste_sichtung, letzte_sichtung) VALUES (?, ?, 100, ?, ?)", (nr, "Ding %d" % nr, T0, T0))
            self.mid = oeff_markt(self.con, self.k)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def oeff_fuer_100(self, zeit=T0 - 600):
        oeff_stand(self.con, self.mid, zeit)
        oeff_punkt(self.con, self.mid, 100, zeit, 8800, menge=20, p10=9100)
        kennzahl(self.con, self.mid, 100, zeit, 10500, 12100, 33.0)

    def test_tsm_da_gleich_heutigen_werten(self):
        with self.con:
            fuelle_tsm(self.con, T0 - 1800)
            self.oeff_fuer_100()
            self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                             "VALUES ('PvP','verkauf','i:100',1,9000,'x','Rob',?, 'Auction', 1, ?)", (T0 - TAG, T0 - TAG))
        alt = AlterMarkt(self.con, self.k)                    # lager.Markt vor der Umstellung
        for ergaenzen in (False, True):
            m = mq.Marktquelle(self.con, self.k, jetzt=T0, ergaenzen=ergaenzen)
            neu = m.zeile("i:100")
            for key, wert in alt.zeile("i:100").items():
                self.assertEqual(neu[key], wert, key)
            self.assertEqual(set(neu["herkunft"].values()), {"tsm"})
            self.assertEqual(set(neu["guete"].values()), {"gemessen"})
            self.assertEqual(m.zeit, alt.zeit)
        self.assertEqual(neu["N"], 10000)
        self.assertAlmostEqual(neu["vpt"], 4.0)
        self.assertIsInstance(neu["vq"], float)

    def test_ohne_ergaenzen_luecken_wie_heute(self):
        with self.con:
            fuelle_tsm(self.con, T0 - 1800)
            oeff_stand(self.con, self.mid, T0 - 600)
            oeff_punkt(self.con, self.mid, 200, T0 - 600, 5000)
        alt = AlterMarkt(self.con, self.k).zeile("i:200")
        streng = mq.Marktquelle(self.con, self.k, jetzt=T0, ergaenzen=False).zeile("i:200")
        for key, wert in alt.items():
            self.assertEqual(streng[key], wert, key)
        self.assertEqual(streng["guete"]["min"], "fehlt")
        offen = mq.Marktquelle(self.con, self.k, jetzt=T0).zeile("i:200")
        self.assertEqual((offen["min"], offen["herkunft"]["min"]), (5000, "oeffentlich"))

    def test_ohne_tsm_oeffentliche_werte_mit_kennzeichen(self):
        with self.con:
            fuelle_tsm(self.con, T0 - 1800)
            self.oeff_fuer_100()
        for m in (mq.Marktquelle(self.con, self.k, jetzt=T0, ohne_tsm=True), self._mit_schalter()):
            w = m.werte("i:100")
            self.assertEqual((w["min"].wert, w["min"].herkunft, w["min"].guete), (8800, "oeffentlich", "gemessen"))
            self.assertEqual(w["akt"].wert, 9100)
            self.assertEqual(w["n"].wert, 20)
            self.assertEqual((w["mv14"].wert, w["mv14"].guete), (round(10500 / mq.KALIB_MV), "gemessen"))
            self.assertEqual((w["h60"].wert, w["h60"].guete), (round(12100 / mq.KALIB_HV), "geschaetzt"))
            self.assertEqual(w["N"].wert, 10000)
            self.assertEqual((w["vpt"].herkunft, w["vpt"].guete), ("oeffentlich", "geschaetzt"))
            self.assertAlmostEqual(w["vpt"].wert, 33.0 / mq.KALIB_VPT, places=3)
            self.assertIn("TSM fehlt", w["vpt"].grund)
            # 33 Verkaeufe auf 20 Angebote: Band 30-100, Verhaeltnis 1,65 -> Zelle (4, 3) (Paket B; das Band allein waere 0,35)
            self.assertEqual((w["vq"].wert, w["vq"].guete), (0.338, "geschaetzt"))
            self.assertEqual((w["rmv"].guete, w["rmv"].herkunft), ("fehlt", None))
            self.assertIn("TSM", w["rmv"].grund)
            self.assertEqual(m.zeit["min"], T0 - 600)

    def _mit_schalter(self):
        self.k.werte["markt"] = dict(self.k.werte["markt"], ohne_tsm=True)
        try:
            return mq.Marktquelle(self.con, self.k, jetzt=T0)
        finally:
            self.k.werte["markt"].pop("ohne_tsm")

    def test_rangfolge(self):
        with self.con:
            fuelle_tsm(self.con, T0 - 10 * 3600, zeit_tag=T0 - 5 * TAG)     # alter TSM-Stand
            self.oeff_fuer_100(T0 - 600)
            # Scan fuer i:300 (sonst keine Quelle) und i:100
            for item in ("i:300", "i:100"):
                sid = self.con.execute("INSERT INTO scan (item, zeit, quelle, bekannt_seit) VALUES (?,?,'addon',?)", (item, T0 - 300, T0 - 300)).lastrowid
                self.con.execute("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,1,7000,5,0)", (sid,))
                self.con.execute("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,2,6500,1,1)", (sid,))
        m = mq.Marktquelle(self.con, self.k, jetzt=T0)
        w = m.werte("i:100")
        self.assertEqual(w["min"].herkunft, "oeffentlich")       # TSM alt, oeffentlich frisch: oeffentlich vor Scan
        self.assertEqual(w["rmv"].herkunft, "tsm")              # nur TSM kennt ihn; alt heisst geschaetzt
        self.assertEqual(w["rmv"].guete, "geschaetzt")
        self.assertIn("alt", w["rmv"].grund)
        s = m.werte("i:300")
        self.assertEqual((s["min"].wert, s["min"].herkunft), (7000, "scan"))   # eigenes Angebot (6500) zaehlt nicht
        self.assertEqual(s["mv14"].herkunft, "scan")
        self.assertEqual(s["mv14"].guete, "geschaetzt")
        frisch = mq.Marktquelle(self.con, self.k, jetzt=T0 - 10 * 3600 + 60).werte("i:100")
        self.assertEqual(frisch["min"].herkunft, "tsm")

    def test_alter_tsm_stand_wenn_sonst_nichts(self):
        with self.con:
            fuelle_tsm(self.con, T0 - 10 * 3600, zeit_tag=T0 - 5 * TAG)
        w = mq.Marktquelle(self.con, self.k, jetzt=T0).werte("i:100")
        self.assertEqual((w["min"].wert, w["min"].herkunft, w["min"].guete), (9000, "tsm", "geschaetzt"))
        self.assertIn("10 Stunden", w["min"].grund)

    def test_nichts_da_ist_fehlt_ohne_ausnahme(self):
        m = mq.Marktquelle(self.con, self.k, jetzt=T0)
        for s in ("i:400", "i:999999", "i:1::2:3", "x:kaputt"):
            w = m.werte(s)
            self.assertEqual({x.guete for x in w.values()}, {"fehlt"})
            self.assertTrue(all(x.grund for x in w.values()))
            z = m.zeile(s)
            self.assertIsNone(z["N"])
            self.assertFalse(z["im_stand"])

    def test_leere_datenbank_ohne_markt(self):
        con, k, ordner = hilfe.neue_db("marktquelle_leer")
        try:
            m = mq.Marktquelle(con, k, jetzt=T0)
            self.assertEqual(m.werte("i:1")["min"].guete, "fehlt")
            self.assertEqual(m.viele(["i:1", "i:2"], als="zeile")["i:2"]["name"], "i:2")
            self.assertEqual(m.zeit, {})
        finally:
            hilfe.raeume_auf(con, ordner)

    def test_eigener_verlauf_ab_sieben_tagen(self):
        with self.con:
            oeff_stand(self.con, self.mid, T0 - 600)
            for h in range(0, 10 * 24, 3):              # zehn Tage alle drei Stunden, 10. Perzentil 1000
                oeff_punkt(self.con, self.mid, 200, T0 - 600 - h * 3600, 950, menge=40 - (h % 2), p10=1000)
            kennzahl(self.con, self.mid, 200, T0 - 600, 5000, 5000, None)
        w = mq.Marktquelle(self.con, self.k, jetzt=T0, ohne_tsm=True).werte("i:200")
        self.assertEqual((w["mv14"].wert, w["mv14"].guete), (1000, "geschaetzt"))   # 9 von 14 Tagen
        self.assertIn("von 14 Tagen", w["mv14"].grund)
        self.assertEqual(w["h60"].wert, 1000)
        # ohne sold_per_day: verschwundene Angebote mit Abschlag
        self.assertEqual(w["vpt"].herkunft, "oeffentlich")
        self.assertIn("verschwundenen", w["vpt"].grund)

    def test_eigene_verkaeufe_als_letzte_absatzquelle(self):
        with self.con:
            for d in range(6):
                self.con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                                 "VALUES ('PvP','verkauf','i:400',1,900,'x','Rob',?, 'Auction', 5, ?)", (T0 - d * TAG, T0))
        w = mq.Marktquelle(self.con, self.k, jetzt=T0, ohne_tsm=True).werte("i:400")
        self.assertEqual((w["vpt"].herkunft, w["vpt"].guete), ("eigen", "geschaetzt"))
        self.assertAlmostEqual(w["vpt"].wert, 30 / mq.EIGEN_VERKAUF_TAGE)
        self.assertEqual(w["vq"].herkunft, "eigen")               # sechs eigene Verkaeufe tragen die Quote
        self.assertIsNotNone(w["vq"].wert.p)

    def test_massenabfrage_ohne_n_plus_1(self):
        with self.con:
            oeff_stand(self.con, self.mid, T0 - 600)
            for nr in range(1000, 1060):
                self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?, ?)", (nr, "i:%d" % nr))
                for h in range(0, 8 * 24, 6):
                    oeff_punkt(self.con, self.mid, nr, T0 - 600 - h * 3600, 100 + nr, menge=10)
                kennzahl(self.con, self.mid, nr, T0 - 600, 200, 200, 3.0)

        def zaehle(n):
            m = mq.Marktquelle(self.con, self.k, jetzt=T0, ohne_tsm=True)
            abfragen = []
            self.con.set_trace_callback(abfragen.append)
            try:
                erg = m.viele(["i:%d" % nr for nr in range(1000, 1000 + n)], als="zeile")
            finally:
                self.con.set_trace_callback(None)
            self.assertEqual(len(erg), n)
            return len(abfragen), erg
        wenig, _ = zaehle(5)
        viel, erg = zaehle(60)
        self.assertEqual(wenig, viel)
        self.assertLess(viel, 12)
        self.assertEqual(erg["i:1059"]["min"], 1159)
        self.assertEqual(erg["i:1059"]["herkunft"]["mv14"], "oeffentlich")

    def test_ohne_tsm_von_selbst_ohne_tsm_stand(self):
        """Zusatz Paket B: Kennt die Datenbank keinen einzigen TSM-Stand, rechnet die Marktquelle ohne Schalter ohne TSM; sobald es
        einen gibt, gelten wieder die Schalter (Vorgabe: nur die Preisdatei)."""
        with self.con:
            self.oeff_fuer_100()
        self.assertFalse(mq.tsm_da(self.con, self.k))
        self.assertTrue(mq.ohne_tsm_wirksam(self.con, self.k))
        self.assertTrue(mq.erweitert(self.con, self.k))
        m = mq.Marktquelle(self.con, self.k, jetzt=T0)
        self.assertEqual((m.ohne_tsm, m.ohne_tsm_von_selbst), (True, True))
        w = m.werte("i:100")
        self.assertEqual((w["min"].wert, w["min"].herkunft), (8800, "oeffentlich"))     # statt "fehlt" ueberall
        self.assertEqual((w["vpt"].herkunft, w["vq"].herkunft), ("oeffentlich", "oeffentlich"))
        self.assertEqual(lager.Markt(self.con, self.k).zeile("i:100")["min"], 8800)       # auch lager.Markt (Vorgaben) traegt es
        # ausdruecklich mit TSM (z. B. abgleich) bleibt mit TSM
        self.assertFalse(mq.Marktquelle(self.con, self.k, jetzt=T0, ohne_tsm=False).ohne_tsm)
        # ein Stand einer fremden Region zaehlt nicht
        with self.con:
            tsm_stand(self.con, "AUCTIONDB_REGION_STAT", "Anders-US", T0 - 1800, "preis_tag", ("region_market_value",), {100: (1,)})
        self.assertFalse(mq.tsm_da(self.con, self.k))
        # sobald es einen TSM-Stand gibt: wieder die Schalter, mit den Vorgaben also genau die Preisdatei
        with self.con:
            fuelle_tsm(self.con, T0 - 1800)
        self.assertTrue(mq.tsm_da(self.con, self.k))
        self.assertFalse(mq.erweitert(self.con, self.k))
        m = mq.Marktquelle(self.con, self.k, jetzt=T0, ergaenzen=False)
        self.assertEqual((m.ohne_tsm, m.ohne_tsm_von_selbst), (False, False))
        self.assertEqual((m.werte("i:100")["min"].wert, m.werte("i:100")["min"].herkunft), (9000, "tsm"))
        # auch im Rueckblick vor dem ersten Stand bleibt es bei den Schaltern (der Nutzer hat TSM)
        self.assertFalse(mq.Marktquelle(self.con, self.k, bis=T0 - 3600).ohne_tsm)
        # der Schalter ohne_tsm gilt weiter
        self.assertTrue(self._mit_schalter().ohne_tsm)

    def test_rueckblick_nur_frueheres_wissen(self):
        with self.con:
            fuelle_tsm(self.con, T0 - 1800)
            self.oeff_fuer_100(T0 - 600)
        m = mq.Marktquelle(self.con, self.k, bis=T0 - 3600)
        self.assertEqual(m.werte("i:100")["min"].guete, "fehlt")
        self.assertEqual(m.eigen, {})

    def test_abgleich(self):
        with self.con:
            fuelle_tsm(self.con, T0 - 1800)
            self.oeff_fuer_100()
        erg = mq.abgleich(self.con, self.k, jetzt=T0)
        self.assertEqual(erg["items"], 1)
        self.assertEqual(erg["groessen"]["min"]["n"], 1)
        self.assertAlmostEqual(erg["groessen"]["min"]["median"], round(8800 / 9000, 3))
        self.assertEqual(erg["chance_gleich"][1], 1)
        self.assertEqual(erg["herkunft_ohne_tsm"]["rmv"], {"fehlt": 1})


class AlterMarkt:
    """lager.Markt vor der Umstellung auf die Marktquelle (Paket A, Stand 01.12.2026), wortgleich als Massstab fuer die Gleichheit."""

    FELDER = mq.TSM_FELDER

    def __init__(self, con, konfig, bis=None):
        self.werte = {}
        self.zeit = {}
        realm, region = konfig["markt"]["realm"], konfig["markt"]["region"]
        for tag, (tabelle, spalten, namen) in self.FELDER.items():
            markt = realm if "NON_COMMODITY" in tag else region
            s = con.execute("SELECT id, download_time FROM stand WHERE tag=? AND markt=? AND ausgewertet>0 AND abweichend=0 AND bekannt_seit<=? "
                            "ORDER BY download_time DESC, id DESC LIMIT 1", (tag, markt, bis if bis is not None else 1 << 62)).fetchone()
            if s is None:
                continue
            for n in namen:
                self.zeit[n] = s["download_time"]
            for z in con.execute("SELECT item_nr, %s FROM %s WHERE stand_id=?" % (", ".join(spalten), tabelle), (s["id"],)):
                d = self.werte.setdefault(z[0], {})
                for i, n in enumerate(namen):
                    d[n] = z[i + 1]
        self.eigen = lager.eigene_einstellungen(con, konfig) if bis is None else {}
        self.nr = {z[0]: z[1] for z in con.execute("SELECT schluessel, nr FROM item_schluessel")}
        self.item = {}
        for z in con.execute("SELECT item_nr, name, quality, max_stack, vendor_sell, vendor_buy, is_bop, class_id, texture FROM item"):
            self.item[z[0]] = z

    def zeile(self, schluessel):
        nr = self.nr.get(schluessel)
        w = dict(self.werte.get(nr, {})) if nr is not None else {}
        i = self.item.get(nr)
        aus = dict(item=schluessel, name=(i["name"] if i and i["name"] else schluessel), qualitaet=i["quality"] if i else None,
                   stapel=i["max_stack"] if i else None, H=max(0, i["vendor_sell"] or 0) if i else 0, HE=i["vendor_buy"] if i else None,
                   klasse=i["class_id"] if i else None, bop=bool(i["is_bop"]) if i else False, textur=i["texture"] if i else None)
        for n in ("min", "n", "akt", "mv14", "h60", "rmv"):
            aus[n] = w.get(n)
        aus["vpt"] = w["vpt_t"] / 1000 if w.get("vpt_t") is not None else None
        aus["vq"] = w["vq_t"] / 1000 if w.get("vq_t") is not None else None
        eigen = self.eigen.get(schluessel) or self.eigen.get(schluessel.split("::")[0])
        aus["quote_eigen"] = eigen
        if eigen and aus["vq"] is not None:
            aus["vq"] = rechnen.Quote(aus["vq"], eigen[0], eigen[1])
        kandidaten = [x for x in (aus["mv14"], aus["h60"]) if x]
        aus["N"] = min(kandidaten) if kandidaten else None
        aus["im_stand"] = aus["min"] is not None or aus["n"] is not None
        return aus


class LagerMarktGleich(unittest.TestCase):
    """Paket A: lager.Markt ist eine Huelle um die Marktquelle. Mit den Vorgaben (ohne_tsm und ergaenzen aus) liefert zeile() fuer
    alle Items der Testpreisdateien genau die Werte von vorher, auch wenn der TSM-Stand alt ist und es oeffentliche Werte und Scans gibt."""

    @classmethod
    def setUpClass(cls):
        from handel.sammler import preisdatei, tsm
        cls.con, cls.k, cls.ordner = hilfe.neue_db("marktquelle_gleich")
        cls.t1, cls.t2 = hilfe.DL_1 + 300, hilfe.DL_2 + 300
        tsm.verarbeite(cls.con, cls.k, hilfe.gelesen(hilfe.TSM_1.read_bytes(), cls.t1 - 10), jetzt=cls.t1 - 10, pfad="t")
        preisdatei.verarbeite(cls.con, cls.k, hilfe.gelesen(hilfe.PREIS_1.read_bytes(), cls.t1), jetzt=cls.t1, pfad="a")
        preisdatei.verarbeite(cls.con, cls.k, hilfe.gelesen(hilfe.PREIS_2.read_bytes(), cls.t2), jetzt=cls.t2, pfad="a")
        con = cls.con
        with con:
            # Andere Quellen, die im strengen Modus nichts aendern duerfen: oeffentlicher Marktstand, Kennzahl, eigener Scan
            schluessel = con.execute("SELECT s.schluessel FROM item_schluessel s JOIN preis_stunde p ON p.item_nr=s.nr JOIN preis_tag t ON t.item_nr=s.nr "
                                     "WHERE s.schluessel NOT LIKE '%::%' AND p.min_buyout IS NOT NULL AND t.region_sale_percent_t IS NOT NULL LIMIT 1").fetchone()[0]
            cls.mit_tsm = schluessel
            frei = "i:%d" % (max(mq.item_id(s) or 0 for s in cls._alle()) + 1)
            con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES ((SELECT MAX(nr) + 1 FROM item_schluessel), ?)", (frei,))
            cls.ohne_tsm_item = frei
            mid = oeff_markt(con, cls.k)
            jetzt = int(__import__("time").time())
            oeff_stand(con, mid, jetzt - 600)
            for s in (schluessel, frei):
                oeff_punkt(con, mid, mq.item_id(s), jetzt - 600, 7, menge=3)
                kennzahl(con, mid, mq.item_id(s), jetzt - 600, 11, 12, 50.0)
                sid = con.execute("INSERT INTO scan (item, zeit, quelle, bekannt_seit) VALUES (?,?,'addon',?)", (s, jetzt - 60, jetzt - 60)).lastrowid
                con.execute("INSERT INTO scan_zeile (scan_id, lfd, preis, menge, eigene) VALUES (?,1,5,1,0)", (sid,))
            # eine eigene Erfahrung, damit die Quote mit rechnen.Quote dabei ist
            for i in range(6):
                con.execute("INSERT INTO buchung (realm, art, item, stack_size, price, other_player, player, time, source, quantity, bekannt_seit) "
                            "VALUES (?, 'verkauf', ?, 1, ?, 'x', 'Rob', ?, 'Auction', 1, ?)", (cls.k["markt"]["tsm_realm"], schluessel, 9000 + i, cls.t1, cls.t1))

    @classmethod
    def _alle(cls):
        return [z[0] for z in cls.con.execute("SELECT schluessel FROM item_schluessel")]

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    def vergleiche(self, bis):
        alt, neu = AlterMarkt(self.con, self.k, bis=bis), lager.Markt(self.con, self.k, bis=bis)
        self.assertEqual(neu.zeit, alt.zeit)
        self.assertEqual(neu.nr, alt.nr)
        self.assertEqual(neu.eigen, alt.eigen)
        self.assertEqual(neu.werte, alt.werte)
        abweichend, quoten = [], 0
        for s in self._alle():
            a, n = alt.zeile(s), neu.zeile(s)
            if any(n[k] != v or type(n[k]) is not type(v) for k, v in a.items()):
                abweichend.append(s)
            if isinstance(a["vq"], rechnen.Quote):
                quoten += 1
                self.assertEqual((n["vq"].verkauft, n["vq"].abgelaufen, n["vq"].p), (a["vq"].verkauft, a["vq"].abgelaufen, a["vq"].p))
            self.assertEqual(set(n) - set(a), {"herkunft", "guete", "grund", "zeiten"})
        self.assertEqual(abweichend[:5], [], "%d von %d Zeilen anders" % (len(abweichend), len(self._alle())))
        return alt, neu, quoten

    def test_alle_items_gleich_jetzt(self):
        alt, neu, quoten = self.vergleiche(None)
        self.assertGreater(len(neu.nr), 13000)                       # beide Preisdateien, mit Varianten (13.833 Schluessel)
        self.assertGreater(sum(1 for s in neu.nr if neu.zeile(s)["im_stand"]), 7000)
        self.assertGreater(quoten, 0)
        self.assertEqual(neu.zeile(self.ohne_tsm_item)["min"], None)  # oeffentlich und Scan da, aber streng: wie vorher nichts
        z = neu.zeile(self.mit_tsm)
        self.assertEqual(z["herkunft"]["min"], "tsm")
        self.assertEqual(z["guete"]["min"], "geschaetzt")              # TSM-Stand ist alt (29.11.), Wert bleibt trotzdem
        self.assertIn("alt", z["grund"]["min"])

    def test_alle_items_gleich_im_rueckblick(self):
        alt, neu, _ = self.vergleiche(self.t1)
        self.assertEqual(neu.zeit["min"], hilfe.DL_1)
        self.assertEqual(neu.eigen, {})

    def test_neue_zugaenge(self):
        m = lager.Markt(self.con, self.k)
        self.assertIs(m.FELDER, mq.TSM_FELDER)
        w = m.werte_von(self.mit_tsm)
        self.assertEqual(set(w), set(mq.GROESSEN))
        self.assertEqual(w["min"].wert, m.zeile(self.mit_tsm)["min"])
        v = m.viele([self.mit_tsm, self.ohne_tsm_item, self.mit_tsm])
        self.assertEqual(list(v), [self.mit_tsm, self.ohne_tsm_item])
        self.assertEqual(v[self.ohne_tsm_item]["min"].guete, "fehlt")
        self.assertEqual(m.viele([self.mit_tsm], als="zeile")[self.mit_tsm], m.zeile(self.mit_tsm))
        self.assertTrue(m)                                          # engine.preise: "tsm or lager.Markt(...)"

    def test_schalter_aus_der_konfiguration(self):
        try:
            self.k.werte["markt"] = dict(self.k.werte["markt"], ergaenzen=True)
            z = lager.Markt(self.con, self.k).zeile(self.ohne_tsm_item)
            self.assertEqual((z["min"], z["herkunft"]["min"]), (7, "oeffentlich"))
            self.k.werte["markt"] = dict(self.k.werte["markt"], ergaenzen=False, ohne_tsm=True)
            m = lager.Markt(self.con, self.k)
            self.assertEqual(m.werte, {})
            z = m.zeile(self.mit_tsm)
            self.assertEqual((z["min"], z["herkunft"]["min"]), (7, "oeffentlich"))
            self.assertIsNone(z["rmv"])
        finally:
            self.k.werte["markt"] = dict(self.k.werte["markt"], ergaenzen=False, ohne_tsm=False)

    def test_backtest_zwischenspeicher(self):
        """Streng: ein Markt je TSM-Stand. Mit ergaenzen: neu, sobald ein oeffentlicher Stand dazukommt."""
        from handel.auswertung.engine import backtest
        with backtest.markt_zwischenspeicher(self.con) as z:
            a = lager.Markt(self.con, self.k, bis=self.t2)
            b = lager.Markt(self.con, self.k, bis=self.t2 + 7200)
            self.assertIs(a, b)
            self.assertEqual(z, dict(gebaut=1, aus_speicher=1))
        mid = self.con.execute("SELECT id FROM oeff_markt").fetchone()[0]
        try:
            self.k.werte["markt"] = dict(self.k.werte["markt"], ergaenzen=True)
            with backtest.markt_zwischenspeicher(self.con) as z:
                a = lager.Markt(self.con, self.k, bis=self.t2 + 60)
                self.assertIs(lager.Markt(self.con, self.k, bis=self.t2 + 120), a)     # gleiche Stunde, nichts Neues
                with self.con:
                    oeff_stand(self.con, mid, self.t2 + 600)
                b = lager.Markt(self.con, self.k, bis=self.t2 + 900)
                self.assertIsNot(a, b)
                self.assertEqual(z["gebaut"], 2)
        finally:
            self.k.werte["markt"] = dict(self.k.werte["markt"], ergaenzen=False)
            with self.con:
                self.con.execute("DELETE FROM oeff_stand WHERE quellzeit=?", (self.t2 + 600,))
        self.assertEqual(lager.Markt.__name__, "Markt")                              # nach dem Zwischenspeicher wieder die Klasse

    def test_kein_importkreis(self):
        import subprocess
        import sys
        for zuerst in ("lager", "marktquelle"):
            r = subprocess.run([sys.executable, "-c", "import handel.auswertung.%s; from handel.auswertung import lager, marktquelle; "
                                "assert lager.Markt.FELDER is marktquelle.TSM_FELDER" % zuerst],
                               cwd=str(hilfe.HIER.parent), capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
