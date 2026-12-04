"""Persoenliche Listen als Quelle der Engine (doku\\Profile-Listen-Plan-2026-11-30.md P7, doku\\Empfehlungsformat.md Abschnitt 6):
Vorrat unter Mindest, Auffuellen nur bei gutem Preis und nie ueber das Hoechst, Wunsch unter/ueber dem Zielpreis, Wagen mit
Teilkauf und Ware in der Post, ungepruefte Vorlage, zwei Listen auf einem Item, erschoepfter Topf, nichts doppelt verplant."""

import json
import math
import unittest
from unittest import mock

from handel import konfig as konfigm
from handel.auswertung import empfehlungen as em
from handel.auswertung import kaufbelege, listen, vorlagen, vorratskauf
from handel.sammler import preisdatei, syndicator, tsm
from tests import hilfe
from tests.test_versorgung import ELIXIR, KATALOG, T

TAG = 86400
NR = 900500
TRANK = "i:%d" % NR
G = 10000


def lage(preis, zustand="normal", mitte=None, abstand=None):
    """Rueckgabe von vorratskauf.preislage fuer den Testtrank (14 Tage Verlauf)."""
    mitte = mitte if mitte is not None else preis
    return dict(preis=preis, mitte=mitte, abstand=abstand if abstand is not None else preis / mitte - 1, tage=14, zustand=zustand, perzentil=50.0,
                zeit=T - 600, hort_grenze=None)


class Grundlage(unittest.TestCase):
    """Datenbank wie test_listen: Preise, TSM, Syndicator, versorgung.toml; dazu der Testtrank (kein Bestand, Preis aus dem Mock)."""

    def setUp(self):
        self.con, k, self.ordner = hilfe.neue_db("empf_listen")
        self.k = konfigm.Konfig(k.werte, "test", self.ordner / "einstellungen.toml", self.ordner)
        self.k.werte["versorgung"] = dict(konfigm.STANDARD["versorgung"], frist="")
        hilfe.einlesen(self.con, self.k, T)
        (self.ordner / "versorgung.toml").write_text(KATALOG, encoding="utf8")
        with self.con:
            self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?,?)", (NR, TRANK))
            self.con.execute("INSERT INTO item (item_nr, name, erste_sichtung, letzte_sichtung) VALUES (?,?,?,?)", (NR, "Testtrank", T, T))
        self.preis = lage(50000)
        echt = vorratskauf.preislage
        p = mock.patch.object(vorratskauf, "preislage", side_effect=lambda con, konfig, nr, jetzt, m=None: self.preis if nr == NR else echt(con, konfig, nr, jetzt, m))
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def liste(self, art, name, zweck=None, besitzer="account", **zeile):
        lid = listen.lege_liste_an(self.con, art, name, T - 3600, besitzer=besitzer, zweck=zweck)
        if zeile:
            listen.setze_zeile(self.con, lid, zeile.pop("item", TRANK), T - 3600, **zeile)
        return lid

    def quelle(self, item=TRANK):
        aus, beob, _ = em._aus_listen(self.con, self.k, T)
        return [r for r in aus if r["item"] == item], beob

    def kauf(self, nr, art, zeit, inhalt):
        with self.con:
            self.con.execute("INSERT INTO addon_eintrag (nr, art, zeit, charakter, inhalt, bekannt_seit) VALUES (?,?,?,?,?,?)",
                             (nr, art, zeit, "Tom Eiche", json.dumps(inhalt, sort_keys=True), zeit))


class Vorrat(Grundlage):
    def test_unter_mindest_wird_gekauft(self):
        lid = self.liste("vorrat", "Alchemie", min=5, ziel=10, max=20)
        (r,), _ = self.quelle()
        self.assertEqual((r["aktion"], r["quelle"], r["topf"], r["zweck"], r["menge"], r["zielbestand"]), ("kaufen", "listen", "versorgung", "versorgung", 5, 5))
        self.assertEqual(r["grenze"], math.ceil(50000 * (1 + 0.10)) - 1)                                   # hoechster Preis, der noch nicht teuer ist
        self.assertEqual(r["einsatz"], 5 * r["grenze"])
        self.assertEqual([(h["liste_id"], h["art"], h["bedarf"]) for h in r["herkunft"]], [(lid, "vorrat", "vorrat")])
        self.assertEqual((r["fortschritt"]["min"], r["fortschritt"]["ziel"], r["fortschritt"]["max"]), (5, 10, 20))
        self.assertEqual(r["preisstand"], T - 600)
        self.assertIn("Mindestbestand", r["kurz"])
        self.assertTrue(any("aufgefüllt wird nur bei gutem Preis" in w for w in r["warum"]))     # 5 x 5 g ist nicht billig, Preis normal

    def test_auffuellen_nur_bei_gutem_preis_und_nie_ueber_das_hoechst(self):
        self.liste("vorrat", "Alchemie", min=5, ziel=10, max=8)
        self.preis = lage(45000, "günstig", mitte=50000)
        (r,), _ = self.quelle()
        self.assertEqual(r["menge"], 8)                                                             # bis zum Ziel 10, aber hoechstens 8
        self.assertLessEqual(r["zielbestand"], 8)
        self.assertIn("3 bis zum Ziel (günstig)", r["grund"])
        self.assertTrue(any("Auffüllen bis zum Ziel höchstens %s" % em._geld(47500) in w for w in r["warum"]))   # guenstig: 5 % unter der Mitte
        self.preis = lage(55000, "teuer", mitte=50000)
        (r,), _ = self.quelle()
        self.assertEqual(r["menge"], 5)                                                             # teuer: nur bis zum Mindest
        self.preis = lage(100, "zu wenig Daten", mitte=None)
        self.preis.update(mitte=None, abstand=None)
        (r,), _ = self.quelle()
        self.assertEqual((r["menge"], r["grenze"]), (8, 100))                                       # billig: zusammen unter der Grenze fuer sofort

    def test_bestand_deckt_den_wagen_kein_doppelter_bedarf(self):
        # Elixier: Katalog Mindest 12, Ziel 24, im Lager 16; der Einkaufszettel kauft 8 bis zum Ziel (billig). Ein Raid-Wagen ueber 10
        # fuellt den Vorrat auf: durch den Bestand gedeckt, er kommt nicht obendrauf.
        ohne = [r["menge"] for r in em.liste(self.con, self.k, T)["empfehlungen"] if r["item"] == ELIXIR and r["aktion"] == "kaufen"]
        self.liste("wagen", "Raid", zweck="raid", item=ELIXIR, menge=10)
        d = em.liste(self.con, self.k, T)
        mit = [r for r in d["empfehlungen"] if r["item"] == ELIXIR and r["aktion"] == "kaufen"]
        self.assertEqual([r["menge"] for r in mit], ohne)
        self.assertEqual({h["liste"] for h in mit[0]["herkunft"]}, {"Versorgung (versorgung.toml)", "Raid"})


class Wunsch(Grundlage):
    def test_wunsch_unter_und_ueber_dem_zielpreis(self):
        lid = self.liste("wunsch", "Rezepte", item=TRANK, menge=2, zielpreis=40000)
        self.preis = lage(45000)
        rr, beob = self.quelle()
        self.assertEqual(rr, [])                                                                    # nur beobachten, keine Aktion
        self.assertEqual([(b["liste_id"], b["grund"]) for b in beob], [(lid, "über dem Zielpreis")])
        self.assertEqual(em.beobachten(self.con, self.k, T)[0]["zielpreis"], 40000)
        self.preis = lage(35000)
        (r,), beob = self.quelle()
        self.assertEqual((r["aktion"], r["menge"], r["grenze"], r["einsatz"], r["topf"]), ("kaufen", 2, 40000, 80000, "versorgung"))
        self.assertEqual(beob, [])
        self.assertIn("unter Zielpreis", r["kurz"])


class Wagen(Grundlage):
    def test_teilkauf_und_ware_in_der_post(self):
        self.liste("wagen", "Charge Tränke", zweck="produktion", item=TRANK, menge=10, kauflimit=48000)
        self.kauf(1, "kauf_ok", T - 3000, dict(item=NR, menge=3, kupfer=3 * 45000))                 # gemeldet
        self.kauf(2, "rechnung", T - 600, dict(rolle="buyer", name="Testtrank", gebot=90000, betreff="Auction won: Testtrank (2)",
                                               ablauf=T - 1000 + 30 * TAG))                       # liegt in der Post (gekauft T - 1000)
        kaufbelege.abgleichen(self.con, self.k, T)
        (r,), _ = self.quelle()
        self.assertEqual((r["aktion"], r["menge"], r["grenze"], r["topf"]), ("kaufen", 5, 48000, "handel"))   # Kauflimit der Zeile
        f = r["fortschritt"]
        self.assertEqual((f["soll"], f["gekauft"], f["in_post"], f["offen"]), (10, 5, 5, 5))
        self.assertEqual(f["unterwegs"], 5)
        self.assertTrue(any("gekauft 5 (davon 5 in der Post oder unterwegs), offen 5" in w for w in r["warum"]))
        # alles gekauft: keine Zeile mehr, auch wenn die Ware noch in der Post liegt
        self.kauf(3, "kauf_ok", T - 3400, dict(item=NR, menge=5, kupfer=5 * 45000))
        kaufbelege.abgleichen(self.con, self.k, T)
        self.assertEqual(self.quelle()[0], [])

    def test_wiederverkauf_bleibt_pruefen(self):
        self.liste("wagen", "Flip", zweck="verkauf", item=TRANK, menge=4)
        (r,), _ = self.quelle()
        self.assertEqual((r["aktion"], r["topf"], r["menge"]), ("pruefen", "handel", 4))
        self.assertTrue(any("Papierkonto" in w for w in r["warum"]))


class Ungeprueft(Grundlage):
    def test_ungepruefte_vorlage_wird_pruefen(self):
        pid = vorlagen.lege_profil_an(self.con, self.k, "magier-raid", T - 3600, besitzer="Tom Eichenlaub-PvP")
        lid = self.con.execute("SELECT id FROM liste WHERE profil_id=?", (pid,)).fetchone()[0]
        listen.setze_zeile(self.con, lid, TRANK, T - 3600, min=4, ziel=4, max=8)
        rr, _ = self.quelle()
        self.assertEqual([r["aktion"] for r in rr], ["pruefen"])
        r = rr[0]
        self.assertIsNone(r["topf"])                                                                # verplant kein Gold
        self.assertEqual((r["menge"], r["beleg"]), (4, "vermutet"))
        self.assertIn("ungeprüft", r["kurz"])
        liste, _, toepfe = em.ordne(rr, self.k, T)
        self.assertEqual((liste[0]["aktion"], toepfe["versorgung"]["einsatz"]), ("pruefen", 0))
        # Eine eigene Handliste auf dasselbe Item ist geprueft: der gesicherte Teil wird gekauft, nur der Rest bleibt "pruefen"
        self.liste("vorrat", "Eigen", min=2, ziel=2, max=2)
        rr, _ = self.quelle()
        self.assertEqual(sorted((r["aktion"], r["menge"]) for r in rr), [("kaufen", 2), ("pruefen", 2)])


class Zusammen(Grundlage):
    def test_zwei_listen_ein_item_eine_zeile_mit_beiden_herkuenften(self):
        a = self.liste("vorrat", "Alchemie", min=5, ziel=5, max=5)
        b = self.liste("vorrat", "Zweitchar", min=4, ziel=4, max=4)
        w = self.liste("wagen", "Raid", zweck="raid", item=TRANK, menge=3)
        rr, _ = self.quelle()
        self.assertEqual(len(rr), 1)
        r = rr[0]
        self.assertEqual(r["menge"], 5)                                                             # gemeinsamer Vorrat: der groesste, nicht 12
        self.assertEqual({h["liste_id"] for h in r["herkunft"]}, {a, b, w})
        self.assertEqual(r["fortschritt"]["offen"], 3)
        # Ein Produktionswagen ist Zusatzbedarf und wird addiert
        self.liste("wagen", "Charge", zweck="produktion", item=TRANK, menge=2)
        (r,), _ = self.quelle()
        self.assertEqual(r["menge"], 7)

    def test_nichts_doppelt_verplant_ueber_die_ganze_liste(self):
        self.liste("vorrat", "Alchemie", min=5, ziel=5, max=5)
        self.liste("wagen", "Raid", zweck="raid", item=TRANK, menge=3)
        # eine zweite Quelle auf dasselbe Item (wie der Raidkorb der Pruefliste): Regel 2 legt zusammen, beide Herkuenfte bleiben
        fremd = em.neu("kaufen", TRANK, "Testtrank", T, "pruefliste", "versorgung", "Für den Raid", rang=em.AUFFUELLEN - 1, menge=4, zielbestand=4, bestand=0,
                       grenze=50000, einsatz=200000, topf="versorgung", herkunft=[dict(liste_id=99, zeile_id=None, liste="Korb", art="wagen", zweck="raid",
                                                                                         bedarf="auffuellen", menge=4)])
        aus, _, _ = em._aus_listen(self.con, self.k, T)
        liste, weg, toepfe = em.ordne(aus + [fremd], self.k, T)
        kaeufe = [r for r in liste if r["item"] == TRANK and r["aktion"] == "kaufen"]
        self.assertEqual(len(kaeufe), 1)
        r = kaeufe[0]
        self.assertEqual(r["menge"], 5)                                                             # bis zum groesseren Ziel, nicht 5 + 4
        self.assertIn(99, {h["liste_id"] for h in r["herkunft"]})
        self.assertEqual(len({h["liste_id"] for h in r["herkunft"]}), 3)
        self.assertEqual(toepfe["versorgung"]["einsatz"], sum(x["einsatz"] for x in liste if x["topf"] == "versorgung" and x["aktion"] == "kaufen"))
        self.assertEqual(set(r), set(em.FELDER))

    def test_ganze_liste_mit_listen_als_quelle(self):
        lid = self.liste("vorrat", "Alchemie", min=5, ziel=5, max=5)
        d = em.liste(self.con, self.k, T)
        r = next(x for x in d["empfehlungen"] if x["item"] == TRANK)
        self.assertEqual((r["quelle"], r["aktion"], r["menge"]), ("listen", "kaufen", 5))
        self.assertEqual(r["herkunft"][0]["liste_id"], lid)
        self.assertIn("listen", em.QUELLEN)
        for x in d["empfehlungen"]:
            self.assertEqual(set(x), set(em.FELDER))
            self.assertIn(x["zweck"], em.ZWECKE)
        # Die Zeilen der Versorgung tragen die Herkunft ihrer Vorratsliste (ohne Profil: der Katalog)
        v = [x for x in d["empfehlungen"] if x["quelle"] == "versorgung"]
        self.assertTrue(v and all(x["herkunft"] and x["herkunft"][0]["liste"] == "Versorgung (versorgung.toml)" for x in v))


class Budget(Grundlage):
    def test_erschoepfter_topf_ist_sichtbar(self):
        self.k.werte["budget"] = dict(versorgung_kupfer=0, berufe_kupfer=1000, freie_reserve_kupfer=0)
        self.liste("wagen", "Schneidern 300", zweck="beruf", item=TRANK, menge=5)
        d = em.liste(self.con, self.k, T)
        r = next(x for x in d["empfehlungen"] if x["item"] == TRANK)                                 # bleibt in der Liste ...
        self.assertEqual((r["topf"], r["aktion"]), ("berufe", "kaufen"))
        self.assertTrue(any(w.startswith("Topf Beruf erschöpft") for w in r["warum"]))                # ... mit Hinweis
        self.assertTrue(d["toepfe"]["berufe"]["erschoepft"])
        self.assertTrue(any("Topf berufe ist überschritten" in f for f in d["fehler"]))

    def test_alter_handelsdeckel_streicht_nichts(self):
        # S20/S21: budget_kupfer ist veraltet; der Topf Handel hat keinen festen Deckel mehr
        self.k.werte["investition"] = dict(self.k.werte["investition"], budget_kupfer=1000)
        self.liste("wagen", "Charge", zweck="produktion", item=TRANK, menge=5)
        d = em.liste(self.con, self.k, T)
        self.assertTrue([x for x in d["empfehlungen"] if x["item"] == TRANK])
        self.assertFalse([x for x in d["verdraengt"] if x["verdraengt_durch"].startswith("Topf Handel voll")])
        self.assertFalse(any(f.startswith("Topf Handel erschöpft") for f in d["fehler"]))
        self.assertIsNone(d["toepfe"]["handel"]["grenze"])


if __name__ == "__main__":
    unittest.main()
