"""Eiserne Reserve (S21) und das Verfuegbare (S20): handel\\auswertung\\reserve.py, die Einstellung in handel\\konfig.py, der
Investitionsdurchlauf ohne festes Handelsbudget, die Wetten der Engine ohne Deckel, der Einkaufszettel (O10) und der Kopf der
Kaufliste fuer die Live-Pruefung im Spiel (Lua-Seite: tests\\test_kauflage.py, Klasse ReserveLive)."""

import unittest
from unittest import mock

from handel import konfig as konfigm, sprache
from handel.auswertung import reserve, vorratskauf
from handel.auswertung.engine import umfang
from handel.grobexport import kaufliste as kl
from tests import hilfe
from tests.test_oeffentlich import STAND
from tests.test_rechenkorrekturen import Werkzeug

T = 1_764_000_000


class Einstellung(unittest.TestCase):
    def lade(self, budget="", investition=""):
        text = hilfe.grund_text()
        if investition:
            text += "[investition]\n" + investition
        if budget:
            text += "[budget]\n" + budget
        return konfigm.aus_text(text)

    def test_standard_keine_reserve(self):
        k = self.lade()
        self.assertEqual(reserve.reserve_kupfer(k), 0)
        self.assertEqual(k.hinweise, [])
        self.assertEqual(reserve.reserve_kupfer(konfigm.aus_text(hilfe.beispiel_text())), 0)

    def test_neuer_name(self):
        k = self.lade("eiserne_reserve_kupfer = 500000\n")
        self.assertEqual(reserve.reserve_kupfer(k), 500000)
        self.assertEqual(k["budget"]["freie_reserve_kupfer"], 500000)        # alter Name traegt dieselbe Zahl (Leser alter Art)

    def test_alter_name_gilt_weiter(self):
        k = self.lade("freie_reserve_kupfer = 500000\n")                       # wie Robs einstellungen.toml vom 02.12.2026
        self.assertEqual((reserve.reserve_kupfer(k), k["budget"]["eiserne_reserve_kupfer"]), (500000, 500000))
        self.assertTrue(any("eiserne_reserve_kupfer" in h for h in k.hinweise))

    def test_beide_namen_neuer_gewinnt(self):
        k = self.lade("freie_reserve_kupfer = 1\neiserne_reserve_kupfer = 700000\n")
        self.assertEqual((reserve.reserve_kupfer(k), k["budget"]["freie_reserve_kupfer"]), (700000, 700000))
        self.assertTrue(k.hinweise)

    def test_falsche_reserve_scheitert(self):
        for falsch in ("eiserne_reserve_kupfer = -1\n", "eiserne_reserve_kupfer = 'viel'\n", "freie_reserve_kupfer = 1.5\n"):
            with self.assertRaises(konfigm.KonfigFehler):
                self.lade(falsch)

    def test_altes_handelsbudget_wird_geduldet(self):
        for alt in ("budget_kupfer = 3000000\n", "budget_kupfer = 0\n", "budget_kupfer = 'x'\n"):
            k = self.lade(investition=alt)
            self.assertTrue(any("budget_kupfer" in h for h in k.hinweise), alt)
            self.assertIsInstance(k["investition"]["budget_kupfer"], int)     # Leser, die noch nicht umgestellt sind, scheitern nicht
        self.assertNotIn("\nbudget_kupfer =", (konfigm.PROJEKT / "einstellungen.beispiel.toml").read_text(encoding="utf8"))

    def test_hinweise_bleiben_bei_mit(self):
        k = self.lade(investition="budget_kupfer = 1\n")
        self.assertEqual(k.mit("order", "marge_min", 0.2).hinweise, k.hinweise)

    def test_dict_statt_konfig(self):
        self.assertEqual(reserve.reserve_kupfer({"budget": {"eiserne_reserve_kupfer": 5}}), 5)
        self.assertEqual(reserve.reserve_kupfer({"budget": {"freie_reserve_kupfer": 7}}), 7)
        self.assertEqual(reserve.reserve_kupfer({}), 0)


class MitGold(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("reserve")

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def gold(self, charakter, kupfer):
        with self.con:
            self.con.execute("INSERT INTO gold_stand (quelle, charakter, zeit, kupfer, bekannt_seit) VALUES ('syndicator',?,?,?,?)", (charakter, T, kupfer, T))

    def test_ohne_gold_ist_nichts_verfuegbar(self):
        self.assertIsNone(reserve.gold_kupfer(self.con))
        self.assertEqual(reserve.verfuegbar_kupfer(self.con, self.k), 0)
        self.assertEqual(reserve.lage(self.con, self.k), dict(gold=None, reserve=0, verfuegbar=0))

    def test_gold_aller_charaktere_minus_reserve(self):
        self.gold("Rob-PvP", 1_000_000)
        self.gold("Anna-PvP", 430_000)
        self.k.werte["budget"]["eiserne_reserve_kupfer"] = 500_000
        self.assertEqual(reserve.gold_kupfer(self.con), 1_430_000)
        self.assertEqual(reserve.verfuegbar_kupfer(self.con, self.k), 930_000)
        self.k.werte["budget"]["eiserne_reserve_kupfer"] = 2_000_000             # nie unter 0
        self.assertEqual(reserve.verfuegbar_kupfer(self.con, self.k), 0)

    def test_kaufliste_kopf_kennt_die_reserve_auch_ohne_engine(self):
        self.gold("Rob-PvP", 900_000)
        self.k.werte["budget"]["eiserne_reserve_kupfer"] = 500_000
        k = kl.baue(self.con, self.k, T, engine={}, zettel=dict(posten=[]))
        self.assertEqual((k["gold"], k["reserve"]), (400_000, 500_000))

    def test_einkaufszettel_rechnet_nicht_selbst(self):
        self.assertFalse(hasattr(vorratskauf, "_reserve"))                        # eine Rechnung: listen.budget (Pruefer, 03.12.)
        self.assertFalse(hasattr(reserve, "teile_zu"))


def _kz(kennung, topf, einsatz, item=None):
    return dict(kennung=kennung, topf=topf, einsatz=einsatz, aktion="kaufen", item=item, rang=kennung)


class EineRechnung(unittest.TestCase):
    """listen.budget: Zuteilung je Zeile nach Rang durch die ganze Liste (B8, unveraendert); die Anzeige je Topf ist ehrlich:
    frei = gemeinsamer Rest nach allen bezahlbaren Zeilen, nie negativ; fehlt beim Topf mit zurueckgestellten Zeilen (Pruefer, 03.12.)."""

    def setUp(self):
        self.k = konfigm.aus_text(hilfe.grund_text() + "[budget]\neiserne_reserve_kupfer = 500000\n")

    def test_billigere_handelszeile_passt_trotz_zurueckgestellter_versorgung(self):
        from handel.auswertung import listen
        e = [_kz(1, "versorgung", 1_000_000, 11), _kz(2, "handel", 50_000, 12)]
        b = listen.budget(self.k, e, 1_430_000)                                   # verfuegbar 930000, Versorgung braucht 1000000
        self.assertEqual(b["bezahlbar"], [2])                                     # die billigere Handelszeile passt noch
        self.assertEqual([(z["kennung"], z["fehlt"]) for z in b["zurueckgestellt"]], [(1, 70_000)])
        self.assertEqual(b["rest"], 880_000)
        v, h = b["toepfe"]["versorgung"], b["toepfe"]["handel"]
        self.assertEqual(h["grenze"], 930_000)                                     # Handel: das Verfuegbare, nicht 0
        self.assertEqual((v["frei"], h["frei"]), (880_000, 880_000))              # ein gemeinsamer Rest, nie negativ
        self.assertEqual((v["zurueck"], v["zurueck_kupfer"], v["fehlt"]), (1, 1_000_000, 120_000))
        self.assertEqual((h["zurueck"], h["fehlt"]), (0, 0))

    def test_frei_nie_negativ_und_hoechstens_die_eigene_grenze(self):
        from handel.auswertung import listen
        k = konfigm.aus_text(hilfe.grund_text() + "[budget]\neiserne_reserve_kupfer = 500000\nberufe_kupfer = 450000\n")
        e = [_kz(1, "versorgung", 300_000), _kz(2, "berufe", 400_000), _kz(3, "handel", 100_000), _kz(4, "handel", 50_000),
             _kz(5, "berufe", 150_000)]
        b = listen.budget(k, e, 1_000_000)                                        # verfuegbar 500000
        self.assertEqual(b["bezahlbar"], [1, 5, 4])
        self.assertEqual([(z["kennung"], z["fehlt"]) for z in b["zurueckgestellt"]], [(2, 200_000), (3, 50_000)])
        self.assertEqual(b["rest"], 0)
        self.assertEqual([b["toepfe"][n]["frei"] for n in ("versorgung", "berufe", "handel")], [0, 0, 0])
        self.assertEqual([b["toepfe"][n]["fehlt"] for n in ("versorgung", "berufe", "handel")], [0, 400_000, 100_000])
        b = listen.budget(k, [_kz(1, "berufe", 100_000)], 5_000_000)
        self.assertEqual(b["toepfe"]["berufe"]["frei"], 350_000)                  # hoechstens Grenze minus Bezahltes, nicht der ganze Rest

    def test_seite_zeigt_fehlt_statt_negativ(self):
        from handel.auswertung import listen
        from handel.fenster import listenseiten
        b = listen.budget(self.k, [_kz(1, "versorgung", 1_000_000), _kz(2, "handel", 50_000)], 1_430_000)
        html = str(listenseiten._tabelle_budget(b))
        self.assertIn("fehlt 12g 00s", html)
        self.assertIn("1 zurückgestellte Zeilen dieses Topfs kosten zusammen 100g", html)
        self.assertNotRegex(html, r"(t-gruen|t-rot)'>-")                          # kein negatives frei mehr
        self.assertIn("ohne Grenze", html)                                       # Versorgung

    def test_export_traegt_frei_und_fehlt(self):
        from handel import addon_export
        from handel.auswertung import listen
        b = listen.budget(self.k, [_kz(1, "versorgung", 1_000_000), _kz(2, "handel", 50_000)], 1_430_000)
        x = addon_export.listen_budget(dict(daten=dict(budget=b)))
        self.assertEqual(x["t"]["versorgung"], dict(einsatz=1_000_000, f=880_000, fe=120_000))
        self.assertEqual(x["t"]["handel"], dict(einsatz=50_000, grenze=930_000, f=880_000))
        self.assertEqual((x["bz"], x["zr"]), (1, 1))

    def test_ohne_gold_nichts_zurueck(self):
        from handel.auswertung import listen
        b = listen.budget(self.k, [_kz(1, "handel", 5)], None)
        self.assertEqual((b["bezahlbar"], b["zurueckgestellt"], b["toepfe"]["handel"]["frei"]), (None, [], None))

    def test_zurueck_je_item_und_versorgung_zeigt_den_grund(self):
        from handel.auswertung import listen
        from handel.fenster import versorgungseiten
        e = [_kz(1, "versorgung", 600_000, 2589), _kz(2, "versorgung", 100_000, 13510)]
        b = listen.budget(self.k, e, 1_000_000)
        z = reserve.zurueck_je_item(dict(empfehlungen=e, budget=b))
        self.assertEqual(list(z), [2589])
        self.assertEqual(z[2589]["grund"], "Kauf würde eiserne Reserve anbrechen (Rang 1, fehlt 10g 00s)")
        self.assertEqual(reserve.zurueck_je_item(None), {})
        zettel = dict(posten=[dict(schluessel=2589, item=2589, name="Linen", menge=1, kosten=600_000, grenze=600_000, regel="raid"),
                              dict(schluessel=13510, item=13510, name="Flask", menge=1, kosten=100_000, grenze=100_000, regel="raid")])
        html = str(versorgungseiten._tabelle_zettel(self.k, zettel, {}, {}, z, b))
        self.assertIn("Kauf würde eiserne Reserve anbrechen (Rang 1, fehlt 10g 00s)", html)
        self.assertIn("1 zurückgestellt", html)
        self.assertIn("Ein Hinweis, keine Sperre", html)


class Grund(unittest.TestCase):
    def test_grund_in_beiden_sprachen(self):
        self.assertEqual(reserve.grund(), "Kauf würde eiserne Reserve anbrechen")
        self.assertEqual(reserve.grund(25_000, 4, 500_000), "Kauf würde eiserne Reserve anbrechen (Rang 4, fehlt 2g 50s)")
        self.assertEqual(reserve.grund(reserve=0), "Gold reicht nicht")
        with sprache.mit_sprache("en"):
            self.assertEqual(reserve.grund(), "Purchase would break into the iron reserve")
            self.assertEqual(reserve.grund(250, 4), "Purchase would break into the iron reserve (rank 4, 2s 50c missing)")


class Investition(Werkzeug):
    """Der Durchlauf nimmt ohne Angabe das Verfuegbare; ein angegebenes Budget wird auf das Verfuegbare gekappt (nur mit Goldstand).
    Fall wie tests\test_investition.py: Testbraten aus Fleisch (AH) und Gewuerz (Haendler)."""

    def setUp(self):
        super().setUp()
        self.ware(900101, "Testfleisch", min_=500, menge=1040)
        self.orderbuch(900101, [(500, 40), (800, 1000)])
        self.ware(900102, "Testgewuerz")
        with self.con:
            self.con.execute("INSERT INTO item_schluessel (nr, schluessel) VALUES (?,?)", (900102, "i:900102"))
            self.con.execute("INSERT INTO item (item_nr, name, vendor_buy, erste_sichtung, letzte_sichtung) VALUES (?,?,?,?,?)",
                             (900102, "Testgewuerz", 100, STAND, STAND))
        self.ware(900110, "Testbraten", min_=3000, menge=1000, vpt=500.0, mv=3000)
        self.rezept(990101, "Testbraten", 900110, [(900101, 2), (900102, 1)])
        self.konfig.werte["investition"].update(rezepte=["Testbraten"], budget_kupfer=10 ** 9)   # alter Wert: wird nicht gelesen
        self.konfig.werte["budget"]["eiserne_reserve_kupfer"] = 20000

    def inv(self, gold, **kw):
        from handel.auswertung import investition
        with mock.patch("handel.auswertung.reserve.gold_kupfer", return_value=gold):
            return investition.durchlauf(self.con, self.konfig, self.jetzt, **kw)

    def test_verfuegbar_statt_handelsbudget(self):
        d = self.inv(50000)
        self.assertEqual((d["budget"], d["budget_herkunft"], d["reserve"], d["verfuegbar"]), (30000, "verfuegbar", 20000, 30000))
        self.assertEqual(d["gebunden"], 28800)                                     # 24 Herstellungen wie mit 3 g
        self.assertEqual(self.inv(None)["budget"], 0)                             # ohne Goldstand ist nichts verfuegbar

    def test_angegebenes_budget_nie_ueber_dem_verfuegbaren(self):
        d = self.inv(50000, budget=10 ** 6)
        self.assertEqual((d["budget"], d["budget_herkunft"]), (30000, "angegeben, gekappt"))
        d = self.inv(50000, budget=10000)
        self.assertEqual((d["budget"], d["budget_herkunft"]), (10000, "angegeben"))
        d = self.inv(None, budget=10 ** 6)                                         # ohne Goldstand gilt die Angabe (Replay, Test)
        self.assertEqual((d["budget"], d["budget_herkunft"]), (10 ** 6, "angegeben"))


class Wetten(unittest.TestCase):
    def entscheidungen(self):
        def d(einsatz, gewinn):
            return dict(rolle="wette", einheit_def=dict(item="i:%d" % einsatz), wirkung="kaufen_jetzt", urteil="sicher", gewaehlt=dict(einsatz=einsatz, gewinn=gewinn), mix=[])
        return {"a": d(600, 300), "b": d(500, 200)}

    def test_ohne_deckel_und_mit_verfuegbarem(self):
        ke = dict(wetten=10)
        aktiv = umfang.AKTIV
        self.assertIn("sicher", aktiv)
        alle = umfang.zustaendig(self.entscheidungen(), {}, {}, ke, None)
        self.assertEqual(sorted(k for k, d in alle.items() if d.get("wette")), ["a", "b"])
        eins = umfang.zustaendig(self.entscheidungen(), {}, {}, ke, 700)
        self.assertEqual(sorted(k for k, d in eins.items() if d.get("wette")), ["a"])


if __name__ == "__main__":
    unittest.main()
