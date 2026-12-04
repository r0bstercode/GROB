"""Preisdatei: echte Beispieldateien, bytegenauer Rohtext, doppeltes Einlesen, beschaedigte Varianten (Plan 6.1, M1)."""

import hashlib
import random
import re
import unittest

from handel.sammler import preisdatei
from tests import hilfe

DATA = "AUCTIONDB_NON_COMMODITY_DATA"
STAT = "AUCTIONDB_NON_COMMODITY_SCAN_STAT"


class PreisdateiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b1 = hilfe.PREIS_1.read_bytes()
        cls.b2 = hilfe.PREIS_2.read_bytes()

    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("preis")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    # ---- Hilfen ----
    def nimm(self, daten, jetzt=1795930000, mtime=None):
        return preisdatei.verarbeite(self.con, self.k, hilfe.gelesen(daten, mtime or jetzt), jetzt=jetzt, pfad="AppData.lua")

    def zahl(self, sql, *p):
        return self.con.execute(sql, p).fetchone()[0]

    def stand(self, tag, dl):
        return self.con.execute("SELECT * FROM stand WHERE tag=? AND download_time=? ORDER BY id", (tag, dl)).fetchall()

    def wert(self, stand_id, schluessel):
        return self.con.execute(
            "SELECT p.min_buyout, p.num_auctions, p.mv_recent FROM preis_stunde p JOIN item_schluessel i ON i.nr=p.item_nr "
            "WHERE p.stand_id=? AND i.schluessel=?", (stand_id, schluessel)).fetchone()

    # ---- echte Dateien ----
    def test_echte_dateien_sollwerte(self):
        e1 = self.nimm(self.b1)
        self.assertEqual(e1["ergebnis"], "ok")
        self.assertEqual(len(e1["neue_staende"]), 7)          # sieben Tags, APP_INFO ist kein Stand
        s1 = self.stand(DATA, hilfe.DL_1)[0]
        self.assertEqual(s1["zeilen"], 7107)
        self.assertEqual(s1["pruefung"], "ok")
        self.assertEqual(s1["markt"], "PvP-Horde")
        self.assertEqual(s1["takt"], "stunde")
        self.assertIsNone(s1["abstand_s"])
        # Arcanite Bar im Stand 05:21: 39,00 g Mindestpreis (genau 38 g 99 s 99 c) bei 120 Auktionen
        self.assertEqual(tuple(self.wert(s1["id"], "i:12360")), (389999, 120, 394864))
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM preis_stunde WHERE stand_id=?", s1["id"]), 7107)

        e2 = self.nimm(self.b2, jetzt=1795933000)
        self.assertEqual(len(e2["neue_staende"]), 2)          # nur die zwei Stunden-Tags sind neu
        s2 = self.stand(DATA, hilfe.DL_2)[0]
        self.assertEqual(s2["zeilen"], 7079)
        self.assertEqual(s2["abstand_s"], hilfe.DL_2 - hilfe.DL_1)
        self.assertIsNone(s2["luecke_s"])
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM stand"), 9)
        # Tages-Tags: je einer, mit Werten in preis_tag
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM stand WHERE takt='tag'"), 5)
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM stand WHERE tag='AUCTIONDB_COMMODITY_HISTORICAL' AND zeilen=0 AND pruefung='ok'"), 1)
        self.assertGreater(self.zahl("SELECT COUNT(*) FROM preis_tag WHERE region_sale_percent_t IS NOT NULL"), 7000)

    def test_basis_32_und_schluessel(self):
        z = preisdatei.lies_zeile(
            b'select(2, ...).LoadData("AUCTIONDB_NON_COMMODITY_DATA","PvP-Horde",[[return {downloadTime=5,'
            b'fields={"itemString","minBuyout","numAuctions","marketValueRecent"},data={{12360,BSRF,3O,C1JG},{"i:285283::i1",V,0,v}}}]])'
            b' --<AUCTIONDB_NON_COMMODITY_DATA,PvP-Horde,5,576>')
        reihen, unlesbar, doppelt = preisdatei.lies_reihen(z)
        self.assertEqual((unlesbar, doppelt), (0, 0))
        self.assertEqual(reihen[0], ("i:12360", [389999, 120, 394864]))
        self.assertEqual(reihen[1], ("i:285283::i1", [31, 0, 31]))     # Gross- und Kleinschreibung gleich

    # ---- Rohtext ----
    def test_rohtext_bytegenau(self):
        e1 = self.nimm(self.b1)
        e2 = self.nimm(self.b2, jetzt=1795933000)
        self.assertEqual(preisdatei.baue_datei(self.con, e1["datei_version_id"]), self.b1)
        self.assertEqual(preisdatei.baue_datei(self.con, e2["datei_version_id"]), self.b2)
        original = {hashlib.sha256(z).hexdigest(): z for z in hilfe.zeilen_von(self.b1) + hilfe.zeilen_von(self.b2)}
        for s in self.con.execute("SELECT s.id, r.id roh_id, r.sha256 FROM stand s JOIN roh r ON r.id=s.roh_id").fetchall():
            self.assertEqual(preisdatei.rohtext(self.con, s["roh_id"]), original[s["sha256"]])
        # jeder Stand genau einmal
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM (SELECT tag, markt, download_time FROM stand GROUP BY 1,2,3 HAVING COUNT(*)>1)"), 0)

    def test_beschaedigter_rohtext_faellt_auf(self):
        self.nimm(self.b1)
        with self.con:
            self.con.execute("UPDATE roh SET sha256='0' WHERE id=1")
        with self.assertRaises(ValueError):
            preisdatei.rohtext(self.con, 1)

    # ---- doppeltes Einlesen ----
    def test_doppeltes_einlesen_ohne_dubletten(self):
        self.nimm(self.b1)
        vorher = [self.zahl("SELECT COUNT(*) FROM %s" % t) for t in ("stand", "roh", "preis_stunde", "markt_stunde", "preis_tag", "datei_version")]
        e = self.nimm(self.b1, jetzt=1795931000)
        self.assertEqual(e["ergebnis"], "bekannt")
        self.assertEqual(e["neue_staende"], [])
        nachher = [self.zahl("SELECT COUNT(*) FROM %s" % t) for t in ("stand", "roh", "preis_stunde", "markt_stunde", "preis_tag", "datei_version")]
        self.assertEqual(vorher, nachher)

    def test_neu_geschriebene_datei_mit_gleichem_stand(self):
        """Die TSM-App schreibt die Datei etwa alle 15 Minuten neu; nur lastSync aendert sich."""
        self.nimm(self.b1)
        neu = self.b1.replace(b"lastSync=1795928623", b"lastSync=1795929523").replace(b"APP_INFO,Global,1795928623", b"APP_INFO,Global,1795929523")
        self.assertNotEqual(neu, self.b1)
        e = self.nimm(neu, jetzt=1795931000)
        self.assertEqual(e["ergebnis"], "ok")
        self.assertEqual(e["neue_staende"], [])
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM stand"), 7)
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM roh"), 9)           # 8 Zeilen + eine zweite APP_INFO-Zeile
        self.assertEqual(preisdatei.baue_datei(self.con, e["datei_version_id"]), neu)
        self.assertEqual(self.zahl("SELECT last_sync FROM datei_version WHERE id=?", e["datei_version_id"]), 1795929523)

    def test_andere_reihenfolge_der_zeilen(self):
        self.nimm(self.b1)
        zeilen = hilfe.zeilen_von(self.b1)
        random.Random(1).shuffle(zeilen)
        neu = b"\r\n".join(zeilen) + b"\r\n"
        e = self.nimm(neu, jetzt=1795931000)
        self.assertEqual((e["ergebnis"], e["neue_staende"]), ("ok", []))
        self.assertEqual(preisdatei.baue_datei(self.con, e["datei_version_id"]), neu)

    # ---- beschaedigte Varianten ----
    def test_halbe_datei_wird_abgewiesen_und_nachgeholt(self):
        halb = self.b1[:len(self.b1) // 2]
        e = self.nimm(halb)
        self.assertEqual(e["ergebnis"], "abgewiesen")
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM stand"), 0)
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM roh"), 0)
        self.assertEqual(self.zahl("SELECT ergebnis FROM datei_version"), "abgewiesen")
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM zustand WHERE stufe='warnung' AND text LIKE 'Preisdatei abgewiesen%'"), 1)
        # dieselbe halbe Datei noch einmal: bleibt abgewiesen, keine zweite Zeile
        self.assertEqual(self.nimm(halb, jetzt=1795930100)["ergebnis"], "abgewiesen")
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM datei_version"), 1)
        # danach die ganze Datei: der Stand wird nachgeholt
        e = self.nimm(self.b1, jetzt=1795930200)
        self.assertEqual(e["ergebnis"], "ok")
        self.assertEqual(len(e["neue_staende"]), 7)
        self.assertEqual(self.stand(DATA, hilfe.DL_1)[0]["zeilen"], 7107)

    def test_jeder_schnitt_ist_entweder_abgewiesen_oder_sauber(self):
        """An keiner Schnittstelle darf ein veraenderter oder halber Rohtext in die Datenbank kommen."""
        ganze = {hashlib.sha256(z).hexdigest() for z in hilfe.zeilen_von(self.b1)}
        grenzen = [m.end() for m in re.finditer(rb"\r\n", self.b1)]
        zufall = random.Random(7)
        schnitte = sorted(set(
            [zufall.randrange(1, len(self.b1)) for _ in range(40)]
            + [g + d for g in grenzen for d in (-3, -2, -1, 0, 1) if 0 < g + d < len(self.b1)]))
        angenommen = 0
        for schnitt in schnitte:
            con, k, ordner = hilfe.neue_db("schnitt")
            try:
                e = preisdatei.verarbeite(con, k, hilfe.gelesen(self.b1[:schnitt]), jetzt=1795930000, pfad="AppData.lua")
                if e["ergebnis"] == "abgewiesen":
                    self.assertEqual(con.execute("SELECT COUNT(*) FROM roh").fetchone()[0], 0, schnitt)
                    self.assertEqual(con.execute("SELECT COUNT(*) FROM stand").fetchone()[0], 0, schnitt)
                else:
                    angenommen += 1
                    for r in con.execute("SELECT id, sha256 FROM roh").fetchall():
                        self.assertIn(r["sha256"], ganze, schnitt)
                    self.assertEqual(preisdatei.baue_datei(con, e["datei_version_id"]), self.b1[:schnitt])
            finally:
                hilfe.raeume_auf(con, ordner)
        # angenommen werden nur Schnitte genau an einer Zeilengrenze (mit oder ohne das Zeilenende)
        self.assertLessEqual(angenommen, 2 * len(grenzen))
        self.assertGreater(angenommen, 0)

    def test_unbekanntes_feld(self):
        alt = hilfe.zeile_mit(self.b1, DATA)
        neu = alt.replace(b'"marketValueRecent"', b'"marketValueNeu"')
        self.assertNotEqual(alt, neu)
        e = self.nimm(hilfe.ersetze_zeile(self.b1, DATA, neu))
        self.assertEqual(e["ergebnis"], "ok")
        s = self.stand(DATA, hilfe.DL_1)[0]
        self.assertTrue(s["pruefung"].startswith("nicht ausgewertet: unerwartete Felder"), s["pruefung"])
        self.assertEqual(s["ausgewertet"], 0)
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM preis_stunde"), 0)
        self.assertEqual(preisdatei.rohtext(self.con, s["roh_id"]), neu)          # Rohtext trotzdem gesichert
        self.assertEqual(self.stand(STAT, hilfe.DL_1)[0]["pruefung"], "ok")       # die anderen Tags sind nicht betroffen
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM zustand WHERE stufe='fehler'"), 1)

    def test_leerer_tag(self):
        alt = hilfe.zeile_mit(self.b1, DATA)
        neu = re.sub(rb"data=\{.*\}\}\]\]\)", b"data={}}]])", alt, flags=re.S)
        self.assertLess(len(neu), 400)
        self.nimm(hilfe.ersetze_zeile(self.b1, DATA, neu))
        s = self.stand(DATA, hilfe.DL_1)[0]
        self.assertEqual(s["pruefung"], "nicht ausgewertet: leerer Tag")
        self.assertEqual(s["zeilen"], 0)
        self.assertEqual(preisdatei.rohtext(self.con, s["roh_id"]), neu)

    def test_unlesbare_zeilen(self):
        alt = hilfe.zeile_mit(self.b1, DATA)
        # 20 von 7.107 Zeilen verderben (0,28 %): ueber der Grenze von 0,1 %
        neu, n = re.subn(rb"\{(\d+),([0-9A-V]+),", rb"{\1,\2!,", alt, count=20)
        self.assertEqual(n, 20)
        self.nimm(hilfe.ersetze_zeile(self.b1, DATA, neu))
        s = self.stand(DATA, hilfe.DL_1)[0]
        self.assertEqual(s["pruefung"], "nicht ausgewertet: 20 von 7107 Zeilen unlesbar")
        self.assertEqual((s["zeilen"], s["unlesbar"]), (7087, 20))

    def test_wenige_unlesbare_zeilen_nur_hinweis(self):
        alt = hilfe.zeile_mit(self.b1, DATA)
        neu, n = re.subn(rb"\{(\d+),([0-9A-V]+),", rb"{\1,\2!,", alt, count=3)
        self.nimm(hilfe.ersetze_zeile(self.b1, DATA, neu))
        s = self.stand(DATA, hilfe.DL_1)[0]
        self.assertEqual(s["pruefung"], "ok; Hinweis: 3 Zeilen unlesbar")
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM preis_stunde"), 7104)

    def test_zeilenzahl_ausserhalb_des_bands(self):
        self.nimm(self.b1)
        alt = hilfe.zeile_mit(self.b2, DATA)
        kopf, rest = alt.split(b"data={", 1)
        reihen = re.findall(rb"\{[^{}]*\}", rest)
        behalten = [r for r in reihen if r.startswith((b"{12360,", b"{14047,"))] + reihen[:3000]
        neu = kopf + b"data={" + b",".join(behalten) + b"}}]]) --<AUCTIONDB_NON_COMMODITY_DATA,PvP-Horde,%d,576>" % hilfe.DL_2
        self.nimm(hilfe.ersetze_zeile(self.b2, DATA, neu), jetzt=1795933000)
        s = self.stand(DATA, hilfe.DL_2)[0]
        self.assertTrue(s["pruefung"].startswith("nicht ausgewertet: Zeilenzahl"), s["pruefung"])

    def test_ankeritems_fehlen(self):
        alt = hilfe.zeile_mit(self.b1, DATA)
        neu = re.sub(rb"\{(12360|14047),[^{}]*\},?", b"", alt)
        self.nimm(hilfe.ersetze_zeile(self.b1, DATA, neu))
        s = self.stand(DATA, hilfe.DL_1)[0]
        self.assertTrue(s["pruefung"].startswith("nicht ausgewertet: Ankeritems fehlen"), s["pruefung"])

    # ---- Luecken und abweichende Staende ----
    def spaeter(self, daten, alt_dl, neu_dl):
        return daten.replace(b"downloadTime=%d" % alt_dl, b"downloadTime=%d" % neu_dl).replace(b",%d,576>" % alt_dl, b",%d,576>" % neu_dl)

    def test_luecke_wird_mit_dauer_vermerkt(self):
        self.nimm(self.b1)
        drei_stunden = hilfe.DL_1 + 3 * 3600 + 120
        self.nimm(self.spaeter(self.b2, hilfe.DL_2, drei_stunden), jetzt=drei_stunden + 300)
        for tag in (DATA, STAT):
            s = self.stand(tag, drei_stunden)[0]
            self.assertEqual(s["abstand_s"], 3 * 3600 + 120)
            self.assertEqual(s["luecke_s"], 3 * 3600 + 120)
            self.assertEqual(s["pruefung"], "ok")
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM zustand WHERE stufe='warnung' AND text LIKE '%Luecke von 3 h 02 min%'"), 2)

    def test_normaler_abstand_ist_keine_luecke(self):
        self.nimm(self.b1)
        self.nimm(self.spaeter(self.b2, hilfe.DL_2, hilfe.DL_1 + 74 * 60), jetzt=1795933000)
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM stand WHERE luecke_s IS NOT NULL"), 0)

    def test_gleicher_zeitstempel_anderer_inhalt(self):
        self.nimm(self.b1)
        s1 = self.stand(DATA, hilfe.DL_1)[0]
        alt = hilfe.zeile_mit(self.b1, DATA)
        neu = alt.replace(b"{12360,BSRF,", b"{12360,BSRG,")
        self.assertNotEqual(alt, neu)
        self.nimm(hilfe.ersetze_zeile(self.b1, DATA, neu), jetzt=1795931000)
        beide = self.stand(DATA, hilfe.DL_1)
        self.assertEqual(len(beide), 2)
        self.assertEqual((beide[1]["abweichend"], beide[1]["ausgewertet"]), (1, 0))
        self.assertTrue(beide[1]["pruefung"].startswith("nicht ausgewertet: gleicher Zeitstempel"))
        self.assertEqual(tuple(self.wert(s1["id"], "i:12360")), (389999, 120, 394864))   # der erste Stand bleibt unberuehrt
        self.assertEqual(preisdatei.rohtext(self.con, beide[1]["roh_id"]), neu)          # beide Rohtexte bleiben erhalten

    # ---- sonstiges ----
    def test_preis_null_wird_zu_kein_wert(self):
        alt = hilfe.zeile_mit(self.b1, DATA)
        neu = alt.replace(b"{12360,BSRF,", b"{12360,0,")
        self.nimm(hilfe.ersetze_zeile(self.b1, DATA, neu))
        s = self.stand(DATA, hilfe.DL_1)[0]
        self.assertEqual(tuple(self.wert(s["id"], "i:12360")), (None, 120, 394864))

    def test_neu_auswerten_aus_dem_rohtext(self):
        self.nimm(self.b1)
        s = self.stand(DATA, hilfe.DL_1)[0]
        with self.con:
            self.con.execute("DELETE FROM preis_stunde WHERE stand_id=?", (s["id"],))
        self.assertEqual(preisdatei.werte_neu_aus(self.con, self.k, s["id"]), "ok")
        self.assertEqual(tuple(self.wert(s["id"], "i:12360")), (389999, 120, 394864))
        self.assertEqual(self.zahl("SELECT COUNT(*) FROM preis_stunde WHERE stand_id=?", s["id"]), 7107)

    def test_notfall_sichert_ganze_datei(self):
        kaputt = self.b1.replace(b"select(2, ...).LoadData(", b"TSM.Neu(")
        e = self.nimm(kaputt)
        self.assertEqual(e["ergebnis"], "abgewiesen")
        roh_id = preisdatei.sichere_notfall(self.con, self.k, hilfe.gelesen(kaputt), jetzt=1795931000, pfad="AppData.lua")
        self.assertEqual(preisdatei.rohtext(self.con, roh_id), kaputt)
        self.assertEqual(self.zahl("SELECT ergebnis FROM datei_version"), "abgewiesen, roh gesichert")


if __name__ == "__main__":
    unittest.main()
