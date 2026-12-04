"""Regressionstests zum Gesamtreview vom 1.12.2026 (doku\\Gesamtreview-Pruefung-2026-12-01.md): je Befund die Reproduktion aus der
Pruefung (B1 Beleg doppelt verteilt, B3 "im_bestand" ohne Nachweis, B4 verschmolzene Kaeufe, B5 Unterwegsware accountweit, B6a/b
Daten.lua und Generation, B9 Nachladen, gemeinsame Zutaten, B2/B10 Kosten nach Weg, B8 Gold) und die Abnahmefaelle: Teilkauf, zweiter
exklusiver Charakter, Auffuellwagen auf vorhandenem Bestand, alter Export, Fehler im Listenblock, dieselbe Aenderung zweimal,
geloeschte Zeile, Umstellung zweimal mit gleichem Ergebnis."""

import json
import re
import shutil
import unittest
from unittest import mock

from handel import addon_export, addon_installation, dienst
from handel.auswertung import empfehlungen as em
from handel.auswertung import kaufbelege, listen, ziele
from handel.daten import db as dbm
from handel.fenster import listenseiten as ls
from handel.fenster import seiten
from handel.sammler import addon, lua_tabelle, vergleich
from tests import hilfe
from tests import test_vergleich as tv
from tests.test_addon import konfig_mit_spiel
from tests.test_addon_listen import QUELLE, dateien
from tests.test_versorgung import ELIXIR, ERZ, T, TRANK
from tests.test_ziele import Basis as ZielBasis

T0 = 1796000000
TAG = 86400


class Leer(unittest.TestCase):
    """Frische Datenbank ohne Beispieldateien."""

    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("review")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def beleg(self, kennung, char, item, zeit, menge, zustand="in_post", kupfer=None):
        with self.con:
            self.con.execute("INSERT INTO kauf_beleg (kennung, charakter, item, zeit, menge, kupfer, zustand, quellen, geaendert) VALUES (?,?,?,?,?,?,?,?,?)",
                             (kennung, char, item, zeit, menge, kupfer, zustand, "{}", zeit))

    def lager(self, char, item, menge, mtime):
        with self.con:
            cur = self.con.execute("INSERT INTO bestand_aufnahme (quelle, charakter, sha256, datei_mtime, bekannt_seit, plaetze) VALUES ('syndicator',?,?,?,?,1)",
                                   (char, "x%d" % mtime, mtime, mtime))
            self.con.execute("INSERT INTO bestand (aufnahme_id, lfd, ort, item, menge, gebunden) VALUES (?,?,?,?,?,0)", (cur.lastrowid, 1, "tasche", item, menge))

    def eintrag(self, nr, art, zeit, inhalt, char="Rob", gen=""):
        with self.con:
            self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit, generation) VALUES (?,?,?,?,?,?,?)",
                             (nr, art, zeit, char, json.dumps(inhalt, sort_keys=True), zeit, gen))

    def zustand(self):
        return self.con.execute("SELECT zustand FROM kauf_beleg").fetchone()[0]

    def tabellen(self):
        return ([tuple(z) for z in self.con.execute("SELECT kennung, charakter, item, zeit, menge, zustand, unsicher FROM kauf_beleg ORDER BY kennung")],
                [tuple(z) for z in self.con.execute("SELECT beleg_kennung, zeile_id, menge FROM kauf_zuteilung ORDER BY 1, 2")])


# ---------------------------------------------------------------------------------------------------------------------
# B1: Zuteilung festhalten
# ---------------------------------------------------------------------------------------------------------------------

class Zuteilung(Leer):
    def test_b1_ein_beleg_fuellt_nicht_zwei_wagen(self):
        a = listen.lege_liste_an(self.con, "wagen", "A", T0, frist="2026-12-05")
        b = listen.lege_liste_an(self.con, "wagen", "B", T0, frist="2026-12-10")
        za = listen.setze_zeile(self.con, a, "i:1", T0, menge=5)
        zb = listen.setze_zeile(self.con, b, "i:1", T0, menge=5)
        self.beleg("tsm:1", "Rob", "i:1", T0 + 100, 5)
        z = listen.zuteilung(self.con, T0 + 200)
        self.assertEqual((z[za]["gekauft"], z[zb]["gekauft"]), (5, 0))
        listen.schliesse_liste(self.con, a, T0 + 300)                       # haelt die Zuteilung vorher fest
        z = listen.zuteilung(self.con, T0 + 400)
        self.assertEqual(z[zb]["gekauft"], 0)                               # vorher: derselbe Beleg ein zweites Mal
        self.assertEqual(z[za]["gekauft"], 5)
        self.assertEqual(self.tabellen()[1], [("tsm:1", za, 5)])

    def test_b1_wunschzeile_behaelt_ihren_kauf(self):
        w = listen.lege_liste_an(self.con, "wunsch", "Merkliste", T0)
        zw = listen.setze_zeile(self.con, w, "i:1", T0, menge=3)
        self.beleg("tsm:1", "Rob", "i:1", T0 + 100, 3)
        listen.halte_zuteilung_fest(self.con, T0 + 150)
        wagen = listen.lege_liste_an(self.con, "wagen", "Spaeter", T0 + 200)
        zg = listen.setze_zeile(self.con, wagen, "i:1", T0 - 50, menge=3)     # angelegt vor dem Kauf: koennte ihn nehmen
        z = listen.zuteilung(self.con, T0 + 300)
        self.assertEqual((z[zw]["gekauft"], z[zw]["art"], z[zg]["gekauft"]), (3, "wunsch", 0))

    def test_teilkauf(self):
        a = listen.lege_liste_an(self.con, "wagen", "A", T0)
        za = listen.setze_zeile(self.con, a, "i:1", T0, menge=10)
        self.beleg("tsm:1", "Rob", "i:1", T0 + 100, 4)
        z = listen.zuteilung(self.con, T0 + 200)[za]
        self.assertEqual((z["gekauft"], z["zustand"]), (4, "offen"))
        self.beleg("tsm:2", "Rob", "i:1", T0 + 300, 6, zustand="bestaetigt")
        z = listen.zuteilung(self.con, T0 + 400)[za]
        self.assertEqual((z["gekauft"], z["zustand"]), (10, "bestaetigt"))   # der schwaechere Zustand der beiden Belege

    def test_zweiter_exklusiver_charakter(self):
        a = listen.lege_liste_an(self.con, "wagen", "Aaa", T0, besitzer="Aaa-Realm")
        b = listen.lege_liste_an(self.con, "wagen", "Bbb", T0, besitzer="Bbb-Realm")
        za = listen.setze_zeile(self.con, a, "i:1", T0, menge=5, exklusiv=1)
        zb = listen.setze_zeile(self.con, b, "i:1", T0, menge=5, exklusiv=1)
        self.beleg("tsm:1", "Aaa", "i:1", T0 + 100, 5)
        z = listen.zuteilung(self.con, T0 + 200)
        self.assertEqual((z[za]["gekauft"], z[zb]["gekauft"]), (5, 0))     # Aaas Kauf nie fuer Bbb
        self.beleg("tsm:2", "Bbb", "i:1", T0 + 300, 5)
        z = listen.zuteilung(self.con, T0 + 400)
        self.assertEqual((z[za]["gekauft"], z[zb]["gekauft"]), (5, 5))
        self.assertEqual(listen.frei_fuer(self.con, None, {"i:1"}, "Ccc-Realm", T0 + 400)["i:1"]["frei"], 0)

    def test_geloeschte_zeile_gibt_frei(self):
        a = listen.lege_liste_an(self.con, "wagen", "A", T0)
        b = listen.lege_liste_an(self.con, "wagen", "B", T0)
        za = listen.setze_zeile(self.con, a, "i:1", T0, menge=5)
        zb = listen.setze_zeile(self.con, b, "i:1", T0 + 1, menge=5)
        self.beleg("tsm:1", "Rob", "i:1", T0 + 100, 5)
        listen.halte_zuteilung_fest(self.con, T0 + 150)
        self.assertEqual(self.tabellen()[1], [("tsm:1", za, 5)])
        listen.loesche_zeile(self.con, za, T0 + 200)
        listen.halte_zuteilung_fest(self.con, T0 + 250)
        self.assertEqual(self.tabellen()[1], [("tsm:1", zb, 5)])           # die Menge ist frei und geht an die naechste Zeile
        self.assertEqual(listen.zuteilung(self.con, T0 + 300)[zb]["gekauft"], 5)


# ---------------------------------------------------------------------------------------------------------------------
# B4: paarweise zusammenfuehren
# ---------------------------------------------------------------------------------------------------------------------

class Paarweise(unittest.TestCase):
    def m(self, quelle, ref, zeit, menge=5, kupfer=500):
        return dict(quelle=quelle, ref=ref, charakter="Rob", item="i:1", zeit=T0 + zeit, menge=menge, kupfer=kupfer)

    def test_zwei_kaeufe_bleiben_zwei(self):
        g = kaufbelege.gruppiere([self.m("tsm", 1, 0), self.m("addon", 2, 700)])
        self.assertEqual(sorted(x["menge"] for x in g), [5, 5])

    def test_kette_wird_nicht_verschmolzen(self):
        g = kaufbelege.gruppiere([self.m("tsm", 1, 0, kupfer=1), self.m("addon", 2, 800, kupfer=1), self.m("tsm", 3, 1600, kupfer=1),
                                  self.m("addon", 4, 2400, kupfer=1)])
        self.assertEqual(sum(x["menge"] for x in g), 20)

    def test_derselbe_kauf_aus_zwei_quellen_einmal(self):
        g = kaufbelege.gruppiere([self.m("tsm", 1, 0, kupfer=1), self.m("addon", 2, 5, kupfer=1)])
        self.assertEqual([x["menge"] for x in g], [5])
        self.assertFalse(g[0]["unsicher"])

    def test_mehrdeutig_heisst_unsicher(self):
        g = kaufbelege.gruppiere([self.m("tsm", 1, 0), self.m("addon", 2, 60), self.m("addon", 3, 120)])
        self.assertEqual(sum(x["menge"] for x in g), 10)
        self.assertTrue(any(x["unsicher"] for x in g))
        paar = next(x for x in g if len(x["mitglieder"]) == 2)
        self.assertEqual(sorted(paar["mitglieder"]), ["addon:2", "tsm:1"])                  # der zeitlich naechste gewinnt

    # Faelle vom 2.12.2026 (Marefoil, Flask of the Titans, Plaguebloom): vorher doppelt gezaehlt.
    def test_zwei_quellen_gegen_geteilte_tsm_zeilen(self):
        g = kaufbelege.gruppiere([self.m("addon", 1, 0, 50, 345000), self.m("tsm", 2, 3, 10, 69000), self.m("tsm", 3, 3, 40, 276000),
                                  self.m("rechnung", 4, 200, 50, 345000)])
        self.assertEqual([x["menge"] for x in g], [50])
        self.assertEqual(g[0]["kupfer"], 345000)

    def test_tsm_fasst_zwei_kaeufe_zusammen(self):
        g = kaufbelege.gruppiere([self.m("addon", 1, 0, 1, 350000), self.m("addon", 2, 3, 1, 350000), self.m("tsm", 3, 7, 2, 700000),
                                  self.m("rechnung", 4, 150, 1, 350000)])
        self.assertEqual([x["menge"] for x in g], [2])
        self.assertEqual(g[0]["kupfer"], 700000)

    def test_tsm_bucht_mehr_zum_selben_stueckpreis(self):
        g = kaufbelege.gruppiere([self.m("addon", 1, 0, 100, 339918), self.m("tsm", 2, 6, 120, 407880), self.m("rechnung", 3, 250, 100, 339918)])
        self.assertEqual([x["menge"] for x in g], [120])

    def test_anderer_stueckpreis_bleibt_eigener_kauf(self):
        g = kaufbelege.gruppiere([self.m("addon", 1, 0, 100, 500000), self.m("tsm", 2, 6, 120, 407880)])
        self.assertEqual(sorted(x["menge"] for x in g), [100, 120])

    def test_teilabdeckung_nur_im_nahen_fenster(self):
        g = kaufbelege.gruppiere([self.m("addon", 1, 0, 100, 339918), self.m("tsm", 2, 900, 120, 407880)])
        self.assertEqual(sorted(x["menge"] for x in g), [100, 120])


# ---------------------------------------------------------------------------------------------------------------------
# B3/B5: Ankunft nur mit Nachweis, Unterwegsware je Besitzer
# ---------------------------------------------------------------------------------------------------------------------

class Ankunft(Leer):
    def test_b3_unbekannt_statt_im_bestand_und_nicht_klebrig(self):
        self.eintrag(1, "kauf_ok", T0, dict(item=1, menge=5, kupfer=500))
        kaufbelege.abgleichen(self.con, self.k, T0 + TAG)
        self.assertEqual((self.zustand(), kaufbelege.unterwegs(self.con, T0 + TAG)), ("gemeldet", {"i:1": 5}))
        kaufbelege.abgleichen(self.con, self.k, T0 + 4 * TAG)
        self.assertEqual((self.zustand(), kaufbelege.unterwegs(self.con, T0 + 4 * TAG)), ("unbekannt", {"i:1": 5}))   # vorher: im_bestand, weg
        self.lager("Rob", "i:99", 1, T0 + 5 * TAG)                         # Aufnahme ohne das Item: kein Nachweis
        kaufbelege.abgleichen(self.con, self.k, T0 + 5 * TAG)
        self.assertEqual(self.zustand(), "unbekannt")
        self.lager("Rob", "i:1", 5, T0 + 6 * TAG)                          # jetzt sichtbar
        kaufbelege.abgleichen(self.con, self.k, T0 + 6 * TAG)
        self.assertEqual((self.zustand(), kaufbelege.unterwegs(self.con, T0 + 6 * TAG)), ("im_bestand", {}))
        self.assertEqual(kaufbelege.unterwegs(self.con, T0 + 40 * TAG), {})

    def test_b3_postbesuch_ist_nachweis(self):
        self.eintrag(1, "kauf_ok", T0, dict(item=1, menge=5, kupfer=500))
        self.eintrag(2, "besuch", T0 + 600, dict(ort="post", sekunden=30))
        self.lager("Rob", "i:99", 1, T0 + 700)                             # danach eine Aufnahme (die Ware schon verbraucht)
        kaufbelege.abgleichen(self.con, self.k, T0 + 800)
        self.assertEqual(self.zustand(), "im_bestand")
        n = kaufbelege.letzte_nachweise(self.con, "Rob")
        self.assertEqual((n["aufnahme"], n["post"]), (T0 + 700, T0 + 600))

    def test_unbekannt_auf_der_seite(self):
        a = listen.lege_liste_an(self.con, "wagen", "A", T0 - 10)
        listen.setze_zeile(self.con, a, "i:1", T0 - 10, menge=5)
        self.eintrag(1, "kauf_ok", T0, dict(item=1, menge=5, kupfer=500))
        kaufbelege.abgleichen(self.con, self.k, T0 + 4 * TAG)
        html = ls.seite_listen(self.con, self.k, T0 + 4 * TAG, "t", q=dict(l=str(a)))
        self.assertIn("Ankunft unbekannt", html)
        self.assertIn("zuletzt an der Post nie", html)

    def test_b5_abgeschlossener_exklusiver_wagen(self):
        self.beleg("tsm:1", "Aaa", "i:1", T0, 5, "in_post")
        ex = listen.lege_liste_an(self.con, "wagen", "Aaa exklusiv", T0 - 10, besitzer="Aaa-Realm")
        listen.setze_zeile(self.con, ex, "i:1", T0 - 10, menge=5, exklusiv=1)
        self.assertEqual(listen.frei_fuer(self.con, None, {"i:1"}, "Bbb-Realm", T0 + 10)["i:1"]["frei"], 0)
        listen.schliesse_liste(self.con, ex, T0 + 20)
        self.assertEqual(listen.frei_fuer(self.con, None, {"i:1"}, "Bbb-Realm", T0 + 30)["i:1"]["frei"], 0)   # vorher: 5
        self.assertEqual(kaufbelege.unterwegs(self.con, T0 + 30, "Aaa-Realm"), {"i:1": 5})

    def test_auffuellwagen_auf_vorhandenem_bestand(self):
        self.lager("Rob", "i:1", 10, T0 - 100)
        w = listen.lege_liste_an(self.con, "wagen", "Auffuellen", T0 - 50, zweck="versorgung")
        zw = listen.setze_zeile(self.con, w, "i:1", T0 - 50, menge=5)
        self.eintrag(1, "kauf_ok", T0, dict(item=1, menge=5, kupfer=500))
        kaufbelege.abgleichen(self.con, self.k, T0 + 60)
        self.assertEqual(kaufbelege.unterwegs(self.con, T0 + 60), {"i:1": 5})
        self.lager("Rob", "i:1", 15, T0 + 3600)                            # 10 vorher + 5 gekauft
        kaufbelege.abgleichen(self.con, self.k, T0 + 3700)
        z = listen.zuteilung(self.con, T0 + 3700)[zw]
        self.assertEqual((z["gekauft"], z["zustand"]), (5, "im_bestand"))
        self.assertEqual(kaufbelege.unterwegs(self.con, T0 + 3700), {})      # nicht doppelt: Bestand 15, nichts mehr unterwegs


# ---------------------------------------------------------------------------------------------------------------------
# Wiederholung und Umstellung
# ---------------------------------------------------------------------------------------------------------------------

class Wiederholung(Leer):
    def test_dieselbe_aenderung_zweimal(self):
        x = (T0, 7, "Rob", dict(op="neue_liste", tid="A|Rob-Realm|7|g1", typ="wagen", name="Einmal"), "g1")
        self.assertEqual(addon.wende_listen_an(self.con, [x], T0), {"angenommen": 1})
        self.assertEqual(addon.wende_listen_an(self.con, [x], T0 + 10), {"schon da": 1})
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM liste").fetchone()[0], 1)

    def test_derselbe_kauf_zweimal_abgeglichen(self):
        a = listen.lege_liste_an(self.con, "wagen", "A", T0 - 10)
        listen.setze_zeile(self.con, a, "i:1", T0 - 10, menge=8)
        self.eintrag(1, "kauf_ok", T0, dict(item=1, menge=5, kupfer=500))
        self.eintrag(2, "kauf_ok", T0 + 30, dict(item=1, menge=3, kupfer=300))
        kaufbelege.abgleichen(self.con, self.k, T0 + 60)
        vorher = self.tabellen()
        kaufbelege.abgleichen(self.con, self.k, T0 + 120)
        listen.halte_zuteilung_fest(self.con, T0 + 130)
        self.assertEqual(self.tabellen(), vorher)
        self.assertEqual(sum(m for _, _, m in vorher[1]), 8)

    def alter_stand(self):
        """Wie vor der Umstellung: ein abgeschlossener und ein offener Wagen desselben Items, Belege ohne festgehaltene Zuteilung."""
        a = listen.lege_liste_an(self.con, "wagen", "A", T0 - 10)
        b = listen.lege_liste_an(self.con, "wagen", "B", T0 - 10)
        za = listen.setze_zeile(self.con, a, "i:1", T0 - 10, menge=5)
        zb = listen.setze_zeile(self.con, b, "i:1", T0 - 10, menge=5)
        self.eintrag(1, "kauf_ok", T0, dict(item=1, menge=5, kupfer=500))
        with self.con:
            self.con.execute("UPDATE liste SET erledigt=? WHERE id=?", (T0 + 100, a))
        return za, zb

    def test_umstellung_zweimal_gleiches_ergebnis(self):
        za, zb = self.alter_stand()
        r = kaufbelege.migriere(self.con, self.k, T0 + 200, sichern=False)
        self.assertTrue(r["getan"])
        erst = self.tabellen()
        self.assertEqual([(z, m) for _, z, m in erst[1]], [(za, 5)])         # der alte Kauf bleibt beim abgeschlossenen Wagen
        self.assertEqual(listen.zuteilung(self.con, T0 + 200)[zb]["gekauft"], 0)
        self.assertFalse(kaufbelege.migriere(self.con, self.k, T0 + 300, sichern=False)["getan"])
        kaufbelege.abgleichen(self.con, self.k, T0 + 300)
        self.assertEqual(self.tabellen(), erst)

    def test_umbau_beim_start_sichert_vorher(self):
        self.alter_stand()
        pfad = self.k.db_pfad
        with self.con:
            self.con.execute("DROP TABLE kauf_zuteilung")
            self.con.execute("DELETE FROM meta WHERE schluessel=?", (kaufbelege.MIGRATION,))
        self.assertEqual(dbm.offene_umbauten(self.con), ["kauf_zuteilung"])
        self.con.close()
        self.con, gesichert = dienst.oeffne_mit_sicherung(self.k, T0 + 400)
        self.assertTrue(gesichert)
        self.assertEqual(dbm.offene_umbauten(self.con), [])
        r = kaufbelege.migriere(self.con, self.k, T0 + 400, sichern=not gesichert)
        self.assertTrue(r["getan"] and r["sicherung"] is None)
        erst = self.tabellen()
        self.con.close()
        self.con, gesichert = dienst.oeffne_mit_sicherung(self.k, T0 + 500)  # zweiter Start: nichts mehr umzubauen
        self.assertFalse(gesichert)
        self.assertFalse(kaufbelege.migriere(self.con, self.k, T0 + 500)["getan"])
        self.assertEqual(self.tabellen(), erst)
        self.assertTrue(list(pfad.parent.rglob("handel-vor-umbau-%d.sqlite" % (T0 + 400))))


# ---------------------------------------------------------------------------------------------------------------------
# B6: Generation und Daten.lua
# ---------------------------------------------------------------------------------------------------------------------

class Generation(Leer):
    def test_kennung_nach_neubeginn_der_nummern(self):
        self.eintrag(3, "kauf_ok", T0, dict(item=1, menge=5, kupfer=100), gen="alt1")
        self.assertEqual(kaufbelege.abgleichen(self.con, self.k, T0 + 10), 1)
        self.eintrag(3, "kauf_ok", T0 + 5 * TAG, dict(item=2, menge=2, kupfer=50), gen="neu2")   # neue Datei, wieder nr 3
        self.assertEqual(kaufbelege.abgleichen(self.con, self.k, T0 + 5 * TAG + 10), 2)          # vorher: IntegrityError
        self.assertEqual(sorted((i, m) for _, _, i, _, m, _, _ in self.tabellen()[0]), [("i:1", 5), ("i:2", 2)])

    def test_vorlaeufige_id_mit_generation(self):
        addon.wende_listen_an(self.con, [(T0, 7, "Rob", dict(op="neue_liste", typ="wagen", name="Alt"), "alt1")], T0)
        listen.schliesse_liste(self.con, 1, T0 + 100)
        addon.wende_listen_an(self.con, [(T0 + 9 * TAG, 7, "Rob", dict(op="neue_liste", typ="wagen", name="Neu"), "neu2")], T0 + 9 * TAG)
        self.assertEqual([tuple(x) for x in self.con.execute("SELECT name, erledigt IS NOT NULL FROM liste ORDER BY id")], [("Alt", 1), ("Neu", 0)])
        self.assertEqual(addon.temp_id("Rob", 7, "neu2"), "A|Rob|7|neu2")
        self.assertEqual(addon.temp_id("Rob", 7), "A|Rob|7")

    def test_generation_wird_geprueft(self):
        self.assertEqual(addon.generation(dict(generation="67a1b2c3")), "67a1b2c3")
        for schlecht in (None, "", "a b", "x" * 41, "ä1", 12):
            self.assertEqual(addon.generation(dict(generation=schlecht)), "", schlecht)

    def test_b6a_fehler_im_listenblock_laesst_daten_lua_stehen(self):
        ordner = hilfe.neuer_ordner("review_addon")
        try:
            k = konfig_mit_spiel(ordner)
            if not addon_installation.schranke_kennt_datenordner():
                self.skipTest("Schreibschranke kennt den Datenordner noch nicht (VT1)")
            addon_installation.installiere(k, wow_laeuft=False)
            with self.con:
                dbm.meta_setze(self.con, "addon_quittung", 7)
                dbm.meta_setze(self.con, "addon_generation", "g1")
            pfad = addon_export.schreibe(self.con, k, T0)
            vorher = pfad.read_bytes()
            d = lua_tabelle.lies_datei_bytes(vorher)["RobsHandelDaten"]
            self.assertEqual((d["quittung"], d["generation"]), (7, "g1"))
            with self.con:
                dbm.meta_setze(self.con, "addon_quittung", 9)
            with mock.patch.object(listen, "zuteilung", side_effect=ZeroDivisionError("kaputt")):
                self.assertIsNone(addon_export.schreibe(self.con, k, T0 + 100))
            self.assertEqual(pfad.read_bytes(), vorher)                     # vorher: leere Listen mit neuer Quittung
            self.assertIn("Daten.lua bleibt", self.con.execute("SELECT text FROM zustand WHERE quelle='addon' ORDER BY id DESC").fetchone()[0])
            self.assertIsNotNone(addon_export.schreibe(self.con, k, T0 + 200))
        finally:
            shutil.rmtree(ordner, ignore_errors=True)

    def test_addon_prueft_generation(self):
        """Alter Export (andere oder keine Generation): keine Quittung, keine Listen. Ohne Lua-Interpreter nur am Aufbau geprueft."""
        kern, journal = dateien()["Kern.lua"], dateien()["Journal.lua"]
        self.assertIn('RH.version = "0.38.0"', kern)
        self.assertIn("## Version: 0.38.0", (QUELLE / "RobsHandel.toc").read_text(encoding="utf8"))
        anlegen = kern.index("db.generation = string.format")
        self.assertLess(kern.index('if type(db.generation) ~= "string" or db.generation == "" then'), anlegen)
        self.assertLess(anlegen, kern.index("db.nr = db.nr or 0"))
        self.assertIn("if gen == db.generation then", kern)
        self.assertIn("local quittung = RH.quittungGilt and (tonumber(daten.quittung) or 0) or 0", kern)
        self.assertRegex(kern, r'or RH\.exportPasst == false then\s+d = \{\}')
        self.assertIn('"|" .. tostring(nr) .. "|" .. gen', kern)
        self.assertIn("RH.quittungGilt and (tonumber(RH.daten and RH.daten.quittung) or 0) or 0", journal)
        self.assertEqual(re.findall(r"tonumber\(\w+(?:\.daten)?(?: and RH\.daten)?\.quittung\)", kern + journal),
                         ["tonumber(daten.quittung)", "tonumber(RH.daten and RH.daten.quittung)"])


# ---------------------------------------------------------------------------------------------------------------------
# B9: Nachladen der Vergleichsmaerkte
# ---------------------------------------------------------------------------------------------------------------------

class Nachladen(tv.Basis):
    def schlange(self):
        return [dict(z) for z in self.con.execute("SELECT * FROM vgl_schlange WHERE hist_geladen IS NULL OR fehler IS NOT NULL ORDER BY markt_id, item_id")]

    def test_ruhe_nach_fehlern_und_wiederversuch_nach_24_stunden(self):
        z = dict(versuche=5, fehler="404", fehler_zeit=T0)
        self.assertTrue(vergleich.ruht(z, T0 + 3600))
        self.assertFalse(vergleich.ruht(z, T0 + vergleich.WIEDER_NACH))
        self.assertFalse(vergleich.ruht(dict(versuche=5, fehler="404", fehler_zeit=None), T0))     # alte Zeile: gleich wieder versuchen
        self.assertFalse(vergleich.ruht(dict(versuche=4, fehler="404", fehler_zeit=T0), T0))

    def test_netzfehler_zaehlen_nicht_echte_schon(self):
        self.netz.stoerung = lambda pfad: OSError("getaddrinfo failed") if pfad.endswith("/history") else None
        self.runde()
        zz = [dict(z) for z in self.con.execute("SELECT * FROM vgl_schlange WHERE fehler IS NOT NULL")]
        self.assertTrue(zz)
        self.assertTrue(all(z["versuche"] == 0 and z["fehler_zeit"] is None for z in zz))
        self.netz.stoerung = lambda pfad: (404, {}, b'{"error": "nicht da"}') if pfad.endswith("/history") else None
        self.runde(self.jetzt + 60)
        zz = [dict(z) for z in self.con.execute("SELECT * FROM vgl_schlange WHERE fehler IS NOT NULL")]
        self.assertTrue(any(z["versuche"] >= 1 and z["fehler_zeit"] for z in zz))
        self.netz.stoerung = None
        self.runde(self.jetzt + 120)
        ok = [dict(z) for z in self.con.execute("SELECT * FROM vgl_schlange WHERE erfolg IS NOT NULL")]
        self.assertTrue(ok)
        self.assertTrue(all(z["versuche"] == 0 and z["fehler"] is None for z in ok))


# ---------------------------------------------------------------------------------------------------------------------
# Gemeinsame Zutaten, B2/B10 Kosten nach Weg
# ---------------------------------------------------------------------------------------------------------------------

class GemeinsameZutaten(ZielBasis):
    def test_zwei_herstellwagen_kaufen_zusammen_nur_die_fehlmenge(self):
        gekauft = 0
        for _ in range(2):
            erg = self.rechne()
            zeilen = [dict(item=w["item"], menge=w["fehlt"]) for w in erg["wagen"]]
            lid = ziele.speichere(self.con, erg, zeilen, T)
            gekauft += sum(z["menge"] or 0 for z in listen.zeilen(self.con, lid) if z["item"] == ELIXIR)
        self.assertEqual(gekauft, 20 - 4)                                     # 2 x 10 Elixiere, 4 frei im Lager: vorher 6 + 6
        self.assertEqual(listen.frei_fuer(self.con, self.k, {ERZ}, "account", T)[ERZ]["frei"], 57 - 30)   # das Erz ist zweimal verplant

    def test_kosten_nach_weg(self):
        p = ls.Preise(self.con, self.k, T)
        kauf = ls.kosten_nach_weg(self.con, self.k, T, p, "kaufen", TRANK, 5)
        self.assertEqual((kauf["kosten"], kauf["rest"]), ls.kosten(5, p(TRANK)))
        for weg in ("farmen", "beobachten"):
            w = ls.kosten_nach_weg(self.con, self.k, T, p, weg, TRANK, 5)
            self.assertEqual((w["kosten"], w["ohne"], w["wert"]), (0, False, kauf["kosten"]))
        h = ls.kosten_nach_weg(self.con, self.k, T, p, "herstellen", TRANK, 5)
        erg = self.rechne()
        self.assertEqual((h["kosten"], h["hn"]), (erg["zukauf"], 1))         # nur die fehlenden Zutaten
        ohne = ls.kosten_nach_weg(self.con, self.k, T, p, "herstellen", ERZ, 5)                    # kein Rezept: kein Preis
        self.assertEqual((ohne["kosten"], ohne["ohne"]), (0, True))
        self.assertEqual(ls.summe_text(10000, 2, 30000), "mindestens 1g 00s · 2 Posten ohne Preis · Beschaffungswert 3g 00s")
        self.assertEqual(ls.summe_text(10000, 0), "1g 00s")
        for wort in ("Posten ohne Preis", "mindestens ", "Beschaffungswert", "data-hk", "select[name^='weg_']"):
            self.assertIn(wort, seiten.SKRIPT)


# ---------------------------------------------------------------------------------------------------------------------
# B8: bezahlbar mit deinem Gold jetzt
# ---------------------------------------------------------------------------------------------------------------------

class Gold(Leer):
    EMPF = [dict(kennung="h", aktion="kaufen", topf="handel", einsatz=50000, item="i:1", name="Handel", warum=[]),
            dict(kennung="v", aktion="kaufen", topf="versorgung", einsatz=60000, item="i:2", name="Trank", warum=[]),
            dict(kennung="b", aktion="pruefen", topf="berufe", einsatz=30000, item="i:3", name="Erz", warum=[]),
            dict(kennung="k", aktion="kaufen", topf="handel", einsatz=5000, item="i:4", name="Klein", warum=[]),
            dict(kennung="e", aktion="einstellen", topf=None, einsatz=None, item="i:5", name="Weg", warum=[])]

    def test_aufteilung_nach_rang(self):
        empf = [dict(r, warum=[]) for r in self.EMPF]
        bu = listen.budget(self.k, empf, 100000)
        self.assertEqual(bu["bezahlbar"], ["v", "b", "k"])                 # Versorgung, Berufe, dann der kleine Handel, der noch passt
        self.assertEqual(bu["zurueckgestellt"], [dict(kennung="h", topf="handel", einsatz=50000, fehlt=40000)])
        self.assertEqual((bu["zeilen_ueber"], bu["rest"], bu["verplant"]), (["h"], 5000, 145000))
        self.assertIsNone(bu["toepfe"]["versorgung"]["grenze"])            # Versorgung bleibt unbegrenzt
        em._gold_markieren(empf, bu)
        je = {r["kennung"]: r for r in empf}
        self.assertEqual([je[k].get("bezahlbar") for k in "hvbke"], [False, True, True, True, None])
        self.assertTrue(any("fehlt 4g 00s" in w for w in je["h"]["warum"]))                 # S20/S21: Grund aus reserve.grund
        self.assertEqual(len(empf), 5)                                       # nichts gestrichen
        html = ls._gold_teilung_html(ls.gold_teilung(bu, empf))
        self.assertIn("bezahlbar mit deinem Gold jetzt", html)
        self.assertIn("zurückgestellt – es fehlen 4g 50s", html)
        ohne = listen.budget(self.k, [dict(r) for r in self.EMPF], None)
        self.assertEqual((ohne["bezahlbar"], ohne["zurueckgestellt"]), (None, []))

    def test_addon_bekommt_den_merker(self):
        empf = [dict(r, warum=[]) for r in self.EMPF]
        em._gold_markieren(empf, listen.budget(self.k, empf, 100000))
        with mock.patch.object(em, "liste", return_value=dict(empfehlungen=empf, erzeugt=T0)):
            auftraege, _ = addon_export.auftragsliste(self.con, self.k, T0)
        je = {a["id"]: a for a in auftraege}
        self.assertEqual((je["h"]["bezahlbar"], je["v"]["bezahlbar"]), (0, 1))
        self.assertNotIn("bezahlbar", je["e"])
        addon_export._lua(auftraege)                                         # darstellbar (kein None)


if __name__ == "__main__":
    unittest.main()
