"""S16 (doku\\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md, Abschnitt 6l): Die Engine kennt den Raidtermin. Ein Raid-Verbrauchsgut
wird vor einem Termin aus ereignisse.toml nicht eingestellt, sondern gehalten ("halten bis Raidstart", mit Grund, Beleg und gebundenem
Gold); ab dem Vorabend (Kipp, fall.raid_kipp) heisst es wieder "jetzt einstellen" mit 24 Std. Laufzeit ueber den Raidbeginn. Eigener Bedarf geht vor. Rob kann je Item "trotzdem
jetzt einstellen" waehlen (Tabelle raid_ausnahme, Knopf auf der Seite Handeln). Im Spiel: Aktion "Halten", Grund im Tooltip.
"""

import datetime
import time
import unittest
from pathlib import Path
from unittest import mock

from handel.auswertung import engine
from handel.auswertung.engine import entscheide as ent
from handel.auswertung.engine import fall, halte

from tests import hilfe
from tests import test_engine as te
from tests import test_investition as ti
from tests.test_engine import ORB, T0, TAG, bild, fall_item, ke, teile

WURZEL = Path(__file__).resolve().parent.parent


def _tag(d):
    return int(time.mktime(d.timetuple()))


HEUTE = datetime.date.fromtimestamp(T0)
RAID = HEUTE + datetime.timedelta(days=6)


def _um(d, h, m=0):
    return int(time.mktime(datetime.datetime(d.year, d.month, d.day, h, m).timetuple()))


VORTAG = RAID - datetime.timedelta(days=1)
KIPP = _um(VORTAG, 21)                    # ohne Uhrzeit: Raidbeginn 20:00 angenommen, Kipp am Vortag 21:00


def termin(beginn=RAID):
    rb, kipp, bis = fall.raid_kipp(beginn)
    return dict(kennung="raidoeffnung-test", art="Raidöffnung", titel="Raids öffnen", titel_en="Raids open", beginn=beginn.isoformat(),
                start=_tag(beginn), uhrzeit=None, raidbeginn=rb, kipp=kipp, auktion_bis=bis, ende=_tag(beginn + datetime.timedelta(days=1)),
                sicherheit="bestätigt")


def lage(phase="halten", tage=6, ausnahme=(), beleg=None):
    t = termin()
    return dict(termin=t, tage=tage, phase=phase, items=[ORB], herkunft={ORB: "Katalog"}, ausnahme=list(ausnahme), beleg={ORB: beleg},
                laufzeit=fall.RAID_LAUFZEIT, pruefen_spaetestens=t["kipp"])


def orb():
    # wie test_engine.test_verkaufen_nicht_durch_streuung_aufgeschoben: ohne Termin heisst es "verkaufen" (sicher)
    return {ORB: bild(ORB, "Orb", 72300, H=20000, mv=86800, lang=100500, trend=-0.216, sigma=4000, vpt=3.0)}


class Entscheidung(unittest.TestCase):
    """entscheide._raidtermin auf festen Preisbildern."""

    def test_ohne_termin_verkaufen(self):
        d = ent.entscheide(fall_item(ORB, 2), orb(), ke())
        self.assertEqual(d["wirkung"], "verkaufen")
        self.assertNotIn("raid", d)

    def test_halten_bis_raidstart(self):
        f = dict(fall_item(ORB, 2), raid=lage())
        d = ent.entscheide(f, orb(), ke())
        self.assertEqual((d["wirkung"], d["aktion"]), ("halten", "halten"))
        self.assertEqual(teile(d, "verkaufen"), 0)
        self.assertEqual(teile(d, "halten", ORB), 2)
        r = d["raid"]
        self.assertTrue(r["halten"])
        self.assertEqual(r["menge"], {ORB: 2})
        self.assertEqual(r["gebunden"], 2 * 72299)                 # gehaltene Menge zum Einstellpreis
        self.assertEqual(r["ohne"], "verkaufen")
        self.assertGreater(r["kosten"], 0)                         # laut Rechnung waere Verkaufen vorn (ohne Raideffekt)
        self.assertIn("Halten bis Raidstart (in 6 Tagen", d["grund"])
        self.assertIn("Vermutung", d["grund"])
        self.assertIn("bindet 14g 46s", d["grund"])                 # 1.445,98 s nach der Geldregel
        self.assertEqual(d["pruefen_spaetestens"], termin()["kipp"])
        self.assertIsNone(d["umschlag_preis"])                     # eine Regel mit Termin, kein Umschlagpreis
        self.assertTrue(any("Raidtermin" in a for a in d["annahmen"]))

    def test_beleg_gemessen(self):
        d = ent.entscheide(dict(fall_item(ORB, 2), raid=lage(beleg=dict(prozent=12, termin="2026-11-01"))), orb(), ke())
        self.assertIn("beim letzten Termin +12 %", d["grund"])

    def test_ab_vortag_jetzt_einstellen(self):
        d = ent.entscheide(dict(fall_item(ORB, 2), raid=lage("einstellen", 1)), orb(), ke())
        self.assertEqual(d["wirkung"], "verkaufen")
        self.assertTrue(d["raid"]["einstellen"])
        self.assertTrue(d["grund"].startswith("Jetzt einstellen: Raidstart morgen"))
        self.assertIn("24 Std. Laufzeit, die Auktion läuft bis", d["grund"])
        self.assertEqual(d["raid"]["auktion_bis"], T0 + 24 * 3600)            # jetzt eingestellt: 24 Std. ab jetzt

    def test_halten_sagt_bis_wann_die_auktion_laeuft(self):
        d = ent.entscheide(dict(fall_item(ORB, 2), raid=lage()), orb(), ke())
        self.assertEqual(d["raid"]["auktion_bis"], _um(RAID, 21))
        self.assertIn("ab %d.%d. 21:00: jetzt einstellen (24 Std., läuft bis %d.%d. 21:00)" % (VORTAG.day, VORTAG.month, RAID.day, RAID.month),
                      d["rueckfall"])

    def test_trotzdem_jetzt_einstellen(self):
        d = ent.entscheide(dict(fall_item(ORB, 2), raid=lage(ausnahme=[ORB])), orb(), ke())
        self.assertEqual(d["wirkung"], "verkaufen")
        self.assertTrue(d["raid"]["trotzdem"])
        self.assertFalse(d["raid"]["halten"])
        self.assertIn("Trotzdem jetzt einstellen", d["grund"])

    def test_eigener_bedarf_geht_vor(self):
        # 3 im Lager, 2 fuer den eigenen Raid: gehalten "bis Raidstart" wird nur das eine freie Stueck; der Bedarf bleibt Bedarf
        d = ent.entscheide(dict(fall_item(ORB, 3, bedarf=2), raid=lage()), orb(), ke())
        self.assertEqual(d["raid"]["menge"], {ORB: 1})
        self.assertEqual(teile(d, "behalten", ORB), 2)
        # alles reserviert: nichts zu verkaufen, also auch nichts "bis Raidstart" zu halten
        d = ent.entscheide(dict(fall_item(ORB, 2, bedarf=2), raid=lage()), orb(), ke())
        self.assertFalse(d["raid"]["halten"])
        self.assertEqual(d["raid"]["menge"], {})

    def test_termin_ausserhalb_des_fensters(self):
        l = dict(lage(), phase=None, pruefen_spaetestens=T0 + 3 * TAG)
        d = ent.entscheide(dict(fall_item(ORB, 2), raid=l), orb(), ke())
        self.assertEqual(d["wirkung"], "verkaufen")
        self.assertNotIn("raid", d)
        self.assertEqual(d["pruefen_spaetestens"], T0 + 3 * TAG)

    def test_hysterese_wechselt_sofort(self):
        halten = ent.entscheide(dict(fall_item(ORB, 2), raid=lage()), orb(), ke())
        verkaufen = ent.entscheide(fall_item(ORB, 2), orb(), ke())
        alt = dict(verkaufen, id=1, schwelle=10 ** 9, methode=halte.METHODE)       # die alte Schwelle haette alles gehalten
        h = halte.hysterese(halten, alt)
        self.assertEqual((h["wirkung"], h["beibehalten"]), ("halten", 0))
        self.assertIn("Raidtermin", h["hysterese"])
        h = halte.hysterese(verkaufen, dict(halten, id=2, schwelle=10 ** 9, methode=halte.METHODE))
        self.assertEqual((h["wirkung"], h["beibehalten"]), ("verkaufen", 0))
        self.assertIn("endet", h["hysterese"])


class Lage(unittest.TestCase):
    """fall.raid_lage, die Ausnahmeliste und der Beleg auf einer frischen Datenbank."""

    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("raidtermin")
        self.termin(RAID)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def termin(self, beginn, kennung="raidoeffnung-test", art="Raidöffnung"):
        with self.con:
            self.con.execute("INSERT INTO ereignis (kennung, fassung, art, titel, beginn, ende, uhrzeit, sicherheit, inhalt, sha256, bekannt_seit) "
                             "VALUES (?,1,?,?,?,'','offen','bestätigt','{}','x',?)", (kennung, art, "Raids öffnen", beginn.isoformat(), T0 - 10 * TAG))

    def lage(self, jetzt, items=(ORB,)):
        with mock.patch.object(fall, "raid_items", return_value={12811: "Katalog"}):
            return fall.raid_lage(self.con, self.k, jetzt, list(items), ke())

    def test_kipp_deckt_den_raidbeginn(self):
        # ohne Uhrzeit: Raidbeginn 20:00 angenommen; eine 24-Std.-Auktion vom Kipp laeuft bis eine Stunde nach Raidbeginn
        self.assertEqual(fall.raid_kipp(RAID), (_um(RAID, 20), KIPP, _um(RAID, 21)))
        self.assertEqual(fall.raid_kipp(RAID, "offen"), fall.raid_kipp(RAID))
        # mit Uhrzeit: Beginn minus 23 Std.
        self.assertEqual(fall.raid_kipp(RAID, "19:30"), (_um(RAID, 19, 30), _um(VORTAG, 20, 30), _um(RAID, 20, 30)))
        self.assertEqual(fall.raid_kipp(RAID, "20–24 Uhr")[0], _um(RAID, 20))
        self.assertEqual(fall.raid_kipp(RAID, "8 Uhr")[1], _um(VORTAG, 9))
        for uhr in (None, "19:30", "8 Uhr"):
            rb, kipp, bis = fall.raid_kipp(RAID, uhr)
            self.assertGreater(bis, rb)                                           # die Auktion vom Kipp laeuft ueber den Raidbeginn
            self.assertLessEqual(bis - kipp, fall.RAID_LAUFZEIT * 3600)
        # Termin mit Uhrzeit aus dem Kalender
        self.con.execute("UPDATE ereignis SET uhrzeit='19:30'")
        t = fall.naechster_raidtermin(T0, fall.raidtermine(self.con))
        self.assertEqual((t["uhrzeit"], t["kipp"], t["auktion_bis"]), ("19:30", _um(VORTAG, 20, 30), _um(RAID, 20, 30)))

    def test_phasen(self):
        kipp, ende = KIPP, _tag(RAID + datetime.timedelta(days=1))
        auf = _tag(RAID - datetime.timedelta(days=7))
        self.assertIsNone(self.lage(T0, items=("i:1",)))                         # kein Raid-Verbrauchsgut
        l = self.lage(auf - 3600)                                                  # noch ausserhalb des Fensters (7 Tage)
        self.assertEqual((l["phase"], l["pruefen_spaetestens"]), (None, auf))
        l = self.lage(T0)
        self.assertEqual((l["phase"], l["tage"], l["pruefen_spaetestens"], l["items"]), ("halten", 6, kipp, [ORB]))
        self.assertEqual(l["beleg"], {ORB: None})                                  # noch kein Termin gemessen: Vermutung
        l = self.lage(_tag(VORTAG) + 60)                                          # Vortag 00:01 haelt noch (bis S16: Kipp um Mitternacht)
        self.assertEqual((l["phase"], l["pruefen_spaetestens"]), ("halten", kipp))
        l = self.lage(kipp + 60)
        self.assertEqual((l["phase"], l["pruefen_spaetestens"]), ("einstellen", ende))
        self.assertIsNone(self.lage(ende + 60))                                    # vorbei, kein weiterer Termin

    def test_reset_zaehlt_nicht(self):
        self.con.execute("DELETE FROM ereignis")
        self.termin(RAID, "reset-test", "Reset")
        self.assertIsNone(self.lage(T0))

    def test_ausnahme_setzen_und_loeschen(self):
        self.assertEqual(fall.raid_ausnahmen(self.con, T0), {})                     # ohne Tabelle
        t = fall.setze_raid_ausnahme(self.con, ORB, T0)
        self.assertEqual(t["beginn"], RAID.isoformat())
        self.assertEqual(self.lage(T0)["ausnahme"], [ORB])
        self.assertEqual(fall.raid_ausnahmen(self.con, t["ende"] + 1), {})          # gilt nur bis zum Ende des Termins
        self.assertTrue(fall.loesche_raid_ausnahme(self.con, ORB))
        self.assertEqual(self.lage(T0)["ausnahme"], [])
        self.con.execute("DELETE FROM ereignis")
        with self.assertRaises(ValueError):
            fall.setze_raid_ausnahme(self.con, ORB, T0)

    def test_beleg_beim_letzten_termin(self):
        alt = RAID - datetime.timedelta(days=14)
        self.termin(alt, "raidabend-alt", "Raidabend")
        with self.con:
            mid = self.con.execute("INSERT INTO oeff_markt (anbieter, schluessel, kennung, name, geprueft, bekannt_seit) VALUES ('t','x','x','x',1,1)").lastrowid
            s = _tag(alt)
            for h in range(4):
                for zeit, preis in ((s - 5 * TAG + h * 3600, 10000), (s + h * 3600, 11500)):
                    self.con.execute("INSERT INTO oeff_preis (markt_id, item_id, aufloesung, zeit, min_unit, p10_unit, herkunft, bekannt_seit) "
                                     "VALUES (?,12811,'h',?,?,?,'t',?)", (mid, zeit, preis, preis, zeit))
        b = fall.raid_beleg(self.con, dict(id=mid), ORB, fall.raidtermine(self.con), T0)
        self.assertEqual(b, dict(prozent=15, termin=alt.isoformat()))
        self.assertIsNone(fall.raid_beleg(self.con, dict(id=mid), "i:1", fall.raidtermine(self.con), T0))

    def test_raidwagen_zaehlt(self):
        from handel.auswertung import listen
        n = listen.lege_liste_an(self.con, "wagen", "Raid", T0, zweck="raid", frist=RAID.isoformat())
        listen._neue_zeile(self.con, n, "i:13510", T0, dict(menge=2, fuellt=None))
        self.con.commit()
        self.assertEqual(fall.raid_items(self.con, self.k, T0).get(13510), "Raidkorb")


class Durchgang(unittest.TestCase):
    """Von der Engine bis zur Seite: Righteous Orb (test_engine.MitDatenbank) als Raid-Verbrauchsgut, Raidoeffnung in 6 Tagen."""

    setUp = te.MitDatenbank.setUp

    tearDown = te.MitDatenbank.tearDown
    preis = te.MitDatenbank.preis

    def run(self, result=None):
        with mock.patch.object(fall, "raid_items", return_value={12811: "Katalog"}):
            return super().run(result)

    def termin(self):
        with self.con:
            self.con.execute("INSERT INTO ereignis (kennung, fassung, art, titel, beginn, ende, uhrzeit, sicherheit, inhalt, sha256, bekannt_seit) "
                             "VALUES ('raidoeffnung-test',1,'Raidöffnung','Raids öffnen',?,'','offen','bestätigt','{}','x',?)", (RAID.isoformat(), T0 - 10 * TAG))

    def test_topf_handel_ist_gold_minus_eiserne_reserve(self):
        # S20/S21: kein 300-g-Deckel mehr; der Topf Handel ist das Verfuegbare
        self.k.werte["budget"] = dict(self.k.werte.get("budget") or {}, eiserne_reserve_kupfer=500000)
        with mock.patch.object(fall, "gold", return_value=(2000000, T0)):
            e = engine.rechne(self.con, self.k, self.jetzt, ORB)["eingaben"]
        self.assertEqual((e["gold"], e["verfuegbar"], e["topf_handel"]), (2000000, 1500000, 1500000))
        with mock.patch.object(fall, "gold", return_value=(300000, T0)):
            e = engine.rechne(self.con, self.k, self.jetzt, ORB)["eingaben"]
        self.assertEqual((e["verfuegbar"], e["topf_handel"]), (0, 0))

    def test_fingerabdruck_kleingeld_und_raidlage(self):
        # Kleingeld aendert keinen Fingerabdruck (Topf Handel wie Gold auf ganze Goldstuecke), die Raid-Lage schon
        with mock.patch.object(fall, "gold", return_value=(2000000, T0)):
            a = engine.rechne(self.con, self.k, self.jetzt, ORB)
        with mock.patch.object(fall, "gold", return_value=(2000037, T0)):
            b = engine.rechne(self.con, self.k, self.jetzt, ORB)
        self.assertEqual(a["fingerabdruck"], b["fingerabdruck"])
        with mock.patch.object(fall, "gold", return_value=(2010000, T0)):
            c = engine.rechne(self.con, self.k, self.jetzt, ORB)
        self.assertNotEqual(a["fingerabdruck"], c["fingerabdruck"])               # ein ganzes Goldstueck mehr zaehlt
        self.assertNotIn("raid", a["eingaben"])                                    # ohne Termin wie bisher
        self.termin()
        with mock.patch.object(fall, "gold", return_value=(2000000, T0)):
            t = engine.rechne(self.con, self.k, self.jetzt, ORB)
            self.assertEqual(t["eingaben"]["raid"]["phase"], "halten")
            self.assertNotEqual(a["fingerabdruck"], t["fingerabdruck"])           # neuer Termin: sofort neu
            fall.setze_raid_ausnahme(self.con, ORB, self.jetzt)
            x = engine.rechne(self.con, self.k, self.jetzt, ORB)
            self.assertEqual(x["eingaben"]["raid"]["ausnahme"], [ORB])
            self.assertNotEqual(t["fingerabdruck"], x["fingerabdruck"])           # Ausnahme: sofort neu
            k = engine.rechne(self.con, self.k, KIPP + 60, ORB)
        self.assertEqual(k["eingaben"]["raid"]["phase"], "einstellen")


    def test_ohne_termin_bleibt_es_beim_verkaufen(self):
        self.assertEqual(engine.rechne(self.con, self.k, self.jetzt, ORB)["wirkung"], "verkaufen")

    def test_lauf_empfehlung_seite_und_knopf(self):
        from handel.auswertung import empfehlungen as em
        from handel.fenster import handelnseiten
        self.termin()
        e = engine.lauf(self.con, self.k, self.jetzt)
        self.assertEqual(e["fehler"], [])
        d = halte.letzte(self.con, ORB)
        self.assertEqual((d["wirkung"], d["raid"]["halten"]), ("halten", True))
        self.assertLessEqual(d["naechste_pruefung"], termin()["kipp"])           # spaetestens ab dem Vortag neu rechnen
        x = engine.rechne(self.con, self.k, self.jetzt, ORB)
        x["naechste_pruefung"] = termin()["kipp"] + 5 * TAG                        # spaeter als der Vortag: speichere zieht sie vor
        halte.speichere(self.con, halte.hysterese(x, d), self.jetzt + 1)
        self.assertEqual(halte.letzte(self.con, ORB)["naechste_pruefung"], termin()["kipp"])
        # Zeile "halten bis Raidstart": Aktion behalten, Kennung mit |raid|, nur Felder des Formats, kein Einstellen
        roh, _ = em.sammle(self.con, self.k, self.jetzt)
        liste, weg, _ = em.ordne(roh, self.k, self.jetzt)
        h = [r for r in liste if em.ist_raid_halten(r)]
        self.assertEqual(len(h), 1)
        r = h[0]
        self.assertEqual(set(r), set(em.FELDER))
        self.assertEqual((r["item"], r["menge"], r["zweck"], r["frist"]), (ORB, d["raid"]["menge"][ORB], "lager", RAID.isoformat()))
        self.assertTrue(r["grund"].startswith("Halten bis Raidstart (in 6 Tagen"))
        self.assertIn("Vermutung", r["grund"])
        self.assertTrue(any("bindet" in w for w in r["warum"]))
        self.assertTrue(any("Eigener Bedarf geht vor" in w for w in r["warum"]))
        self.assertLessEqual(r["gueltig_bis"], termin()["kipp"])
        self.assertFalse([x for x in liste if x["aktion"] == "einstellen" and x["item"] == ORB])
        d_z, zahlen = em.liste_mit_zahlen(self.con, self.k, self.jetzt)          # wie die Seite (mit Zahlen) und das Addon
        self.assertTrue([x for x in d_z["empfehlungen"] if em.ist_raid_halten(x)])
        from handel import addon_export
        auftraege, _, _ = addon_export._auftragsliste(self.con, self.k, self.jetzt)
        a = next(x for x in auftraege if "|raid|" in x["id"])
        self.assertEqual((a["a"], a["frist"]), ("behalten", RAID.isoformat()))
        self.assertLessEqual(len(a["grund"]), 120)
        # englisch fuer das Spiel
        from handel import sprache
        with sprache.mit_sprache(sprache.EN):
            roh_en, _ = em.sammle(self.con, self.k, self.jetzt)
        r_en = next(x for x in roh_en if em.ist_raid_halten(x))
        self.assertTrue(r_en["grund"].startswith("Hold until raid start (in 6 days"))
        self.assertIn("guess", r_en["grund"])
        # Seite: im Reiter Verkaufen als "Halten" mit Knopf "trotzdem jetzt einstellen"
        html = handelnseiten.seite_handeln(self.con, self.k, self.jetzt, "tok", "verkaufen", {}, daten=(dict(empfehlungen=liste, verdraengt=weg, toepfe={}), {}))
        self.assertIn("trotzdem jetzt einstellen", html)
        self.assertIn("action='/raid_ausnahme'", html)
        self.assertNotIn(" style=", html)
        # Knopf: Ausnahme setzen, die Engine rechnet sofort neu -> einstellen; zuruecknehmen -> wieder halten
        satz = handelnseiten.raid_ausnahme(self.con, self.k, ORB, True, self.jetzt + 60)
        self.assertIn("Trotzdem jetzt einstellen", satz)
        d = halte.letzte(self.con, ORB)
        self.assertEqual((d["wirkung"], d["raid"]["trotzdem"]), ("verkaufen", True))
        roh, _ = em.sammle(self.con, self.k, self.jetzt + 60)
        liste, weg, _ = em.ordne(roh, self.k, self.jetzt + 60)
        ein = [x for x in liste if x["aktion"] == "einstellen" and x["item"] == ORB]
        self.assertEqual(len(ein), 1)
        self.assertTrue(any("trotzdem jetzt einstellen" in w for w in ein[0]["warum"]))
        html = handelnseiten.seite_handeln(self.con, self.k, self.jetzt + 60, "tok", "verkaufen", {}, daten=(dict(empfehlungen=liste, verdraengt=weg, toepfe={}), {}))
        self.assertIn("wieder halten", html)
        handelnseiten.raid_ausnahme(self.con, self.k, ORB, False, self.jetzt + 120)
        self.assertEqual(halte.letzte(self.con, ORB)["wirkung"], "halten")
        # ab dem Vortag haelt die Regel nicht mehr (die Engine entscheidet wieder selbst; der Satz "jetzt einstellen" steht in
        # Entscheidung.test_ab_vortag_jetzt_einstellen); hier rechnet sie mit fuenf Tage alten Preisen und haelt von sich aus
        engine.lauf(self.con, self.k, termin()["kipp"] + 60)
        d = halte.letzte(self.con, ORB)
        self.assertEqual((d["raid"]["phase"], d["raid"]["halten"]), ("einstellen", False))
        self.assertNotIn("Raidstart", d["grund"])

    def test_reserviertes_zaehlt_nicht_als_halten(self):
        # Mindestbestand der Versorgung (ordne, Schritt 1): die Zeile "halten bis Raidstart" faellt weg wie ein Einstellen
        from handel.auswertung import empfehlungen as em
        self.termin()
        engine.lauf(self.con, self.k, self.jetzt)
        roh, _ = em.sammle(self.con, self.k, self.jetzt)
        roh.append(em.neu("behalten", ORB, "Orb", self.jetzt, "versorgung", "versorgung", "2 Stück behalten", rang=em.FRIST, menge=2, bestand=2))
        liste, weg, _ = em.ordne(roh, self.k, self.jetzt)
        self.assertFalse([r for r in liste if em.ist_raid_halten(r)])
        self.assertTrue([r for r in weg if em.ist_raid_halten(r) and "Mindestbestand" in r["verdraengt_durch"]])


class Investitionszeile(ti.Durchlauf):
    """Handeln › Chancen, Investitionsdurchlauf (Daten und setUp aus test_investition.Durchlauf; deren Tests laufen dort, nicht hier):
    ohne Goldstand sagt die Zeile warum."""

    def seite(self, gold):
        from handel.fenster import handelnseiten
        self.ware(ti.BRATEN, "Testbraten", min_=3000, menge=1000, vpt=500.0, mv=3000)
        self.kochen(990101, "Testbraten", ti.BRATEN, [(ti.FLEISCH, 2), (ti.GEWUERZ, 1)])
        with mock.patch("handel.auswertung.reserve.gold_kupfer", return_value=gold):
            return handelnseiten.seite_handeln(self.con, self.konfig, self.jetzt, "t", "chancen", {})

    def _ohne_goldstand(self):
        html = self.seite(None)
        self.assertIn("Goldstand unbekannt (noch kein Goldstand eines Charakters): darum keine Zukäufe vorgeschlagen", html)
        self.assertNotIn("Verfügbar 0c", html)

    def _mit_goldstand(self):
        html = self.seite(30000)
        self.assertIn("Verfügbar 3g 00s (Gold minus eiserne Reserve 0c)", html)
        self.assertNotIn("Goldstand unbekannt", html)


for _n in [n for n in dir(ti.Durchlauf) if n.startswith("test")]:
    setattr(Investitionszeile, _n, None)                       # nur die eigenen Tests unten
Investitionszeile.test_ohne_goldstand = Investitionszeile._ohne_goldstand
Investitionszeile.test_mit_goldstand = Investitionszeile._mit_goldstand


class Spiel(unittest.TestCase):
    """GrobHandeln.lua: die Zeile heisst "Halten" (de) / "Hold" (en), steht im Reiter Verkaufen, Grund und Raidstart im Tooltip."""

    def test_lua(self):
        text = (WURZEL / "addon" / "RobsHandel" / "GrobHandeln.lua").read_text(encoding="utf8")
        self.assertIn('string.find(r.id, "|raid|", 1, true)', text)
        self.assertIn('aktion_raid_halten = "Halten"', text)
        self.assertIn('aktion_raid_halten = "Hold"', text)
        self.assertIn('tipp_raidstart = "Raid start: %s"', text)
        self.assertIn("filter.einstellen and ansicht ~= \"besuch\" and RaidHalten(r)", text)


if __name__ == "__main__":
    unittest.main()
